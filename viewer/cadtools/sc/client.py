"""One connection to SolidCraft through its own MCP server (`solidcraft-cli mcp --structured`, stdio).

    with Client(headless=True) as c: c.call("file.insert_step", {...})
    with Client() as c:              # the running app when "Let AI agents connect" is on, else Unavailable

Without `headless` the server itself finds the running app; when it finds none it would quietly work in a hidden
design of its own, so `Client` checks that it really talks to the window (`assistant_list` exists only there)."""
import contextlib
import json
import os
import queue
import shutil
import subprocess
import threading
import time

MIN_VERSION = (0, 62, 0)
TIMEOUT = 600.0


class ScError(RuntimeError):
    """SolidCraft refused a command; the text is its own message."""


class Unavailable(ScError):
    """SolidCraft is not installed, not running or does not let agents connect."""


# its documentation says 16 connections; measured with 0.62: full with 8 clients like this one
BUSY = "SolidCraft has no free connection (every open chat with its MCP server holds one): close chats you do not use"


class Busy(Unavailable):
    """SolidCraft runs, but all its connections are taken."""


def find_cli():
    """Path of solidcraft-cli, or None. CAD4AI_SOLIDCRAFT overrides ("0" switches the bridge off)."""
    own = os.environ.get("CAD4AI_SOLIDCRAFT")
    if own is not None:
        return own if os.path.isfile(own) else None
    exe = "solidcraft-cli.exe" if os.name == "nt" else "solidcraft-cli"
    places = [os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "SolidCraft", exe),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "SolidCraft", exe)] if os.name == "nt" else []
    return next((p for p in places if os.path.isfile(p)), None) or shutil.which("solidcraft-cli")


class Client:
    def __init__(self, headless=False, allow=(), timeout=TIMEOUT):
        cli = find_cli()
        if not cli:
            raise Unavailable("SolidCraft is not installed (solidcraft-cli not found)")
        cmd = [cli, "mcp", "--structured"] + (["--headless"] if headless else [])
        if not headless and os.environ.get("CAD4AI_SC_CONNECT"):   # one certain window: 127.0.0.1:PORT (tests)
            cmd += ["--connect", os.environ["CAD4AI_SC_CONNECT"]]
        for d in allow:
            cmd += ["--allow-path", os.path.abspath(d)]
        self.timeout, self._n, self._lines = timeout, 0, queue.Queue()
        self._p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   text=True, encoding="utf-8", errors="replace",
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._read, daemon=True).start()
        try:
            r = self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                         "clientInfo": {"name": "CAD4Ai", "version": "1"}})
            self.version = (r.get("serverInfo") or {}).get("version", "")
            self._send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
            if not headless and not self._window():
                raise self._no_window()
        except BaseException:
            self.close()
            raise

    def _window(self):
        return any(t["name"] == "assistant_list" for t in self._rpc("tools/list", {}).get("tools", []))

    def _no_window(self):
        """Why this is not the window: a full SolidCraft lists its tools without the window's own and refuses every call."""
        try:
            self.call("document.list")
        except ScError as e:
            if "as many connections as it takes" in str(e):
                return Busy(BUSY)
        return Unavailable("SolidCraft is not running, or Preferences > AI > 'Let AI agents connect' is off")

    def alive(self):
        """The window still answers on this connection."""
        try:
            return self._window()
        except ScError:
            return False

    def _read(self):
        for line in self._p.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def _send(self, msg):
        try:
            self._p.stdin.write(json.dumps(msg) + "\n")
            self._p.stdin.flush()
        except OSError as e:
            raise ScError(f"the connection to SolidCraft ended: {e}") from e

    def _rpc(self, method, params):
        self._n += 1
        self._send({"jsonrpc": "2.0", "id": self._n, "method": method, "params": params})
        while True:
            try:
                line = self._lines.get(timeout=self.timeout)
            except queue.Empty:
                raise ScError(f"SolidCraft did not answer within {self.timeout:g} s ({method})") from None
            if line is None:
                raise ScError("the connection to SolidCraft ended")
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("id") != self._n:
                continue
            if "error" in r:
                raise ScError(str(r["error"].get("message", r["error"])))
            return r.get("result") or {}

    def tool(self, name, args=None):
        until = time.time() + 90
        while True:
            r = self._rpc("tools/call", {"name": name, "arguments": args or {}})
            text = " ".join(c.get("text", "") for c in r.get("content", []))
            # SolidCraft saves in the background and refuses commands meanwhile (a house: 6 s)
            if not (r.get("isError") and "a file operation is in progress" in text) or time.time() > until:
                break
            time.sleep(0.1)
        if r.get("isError"):
            raise ScError(text.strip()[:1500])
        s = r.get("structuredContent")
        if isinstance(s, dict):
            return s.get("result", s)
        try:
            return json.loads(text)
        except ValueError:
            return text

    def call(self, command, params=None, document=None):
        """Run one SolidCraft command; `document` = id of the tab it must act on."""
        args = {"id": command, "params": params or {}}
        if document is not None:
            args["document"] = document
        return self.tool("call_command", args)

    def close(self):
        with contextlib.suppress(OSError):
            self._p.stdin.close()   # the server ends with its input
        try:
            self._p.wait(5)
        except subprocess.TimeoutExpired:
            self._p.kill()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class Shared:
    """One connection to the window, kept by a process that lives long (SolidCraft has few of them). `with use(folders)`
    gives it to one thread at a time. The folders a connection may touch are fixed when it starts, so a new folder opens
    it again with all of them so far; so does a SolidCraft that was closed meanwhile."""

    def __init__(self, opener=Client):
        self._open, self._lock = opener, threading.RLock()
        self._c, self._allow, self._depth = None, [], 0

    @contextlib.contextmanager
    def use(self, folders):
        folders = [os.path.abspath(f) for f in folders]
        with self._lock:
            new = [f for f in folders if f not in self._allow]
            if self._depth and new:    # the kept one is in use right now, further up in this thread
                with contextlib.closing(self._open(allow=folders)) as c:
                    yield c
                return
            if not self._depth and (new or not self._c or not self._c.alive()):
                self.close()           # first: its place may be the only free one
                self._c = self._open(allow=self._allow + new)
                self._allow += new
            self._depth += 1
            try:
                yield self._c
            finally:
                self._depth -= 1

    def close(self):
        with self._lock:
            if self._c:
                self._c.close()
                self._c = None
