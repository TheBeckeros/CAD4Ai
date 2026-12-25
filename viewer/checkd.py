"""Warm check process: `cad4ai` commands (mostly `after`) run here instead of a fresh Python each time.

CadQuery / OCP are imported once, and shapes read by their hash stay in memory (native._BY_HASH), so the
measurements remembered per shape (core bbox / props) carry over to the next version of the model: a rebuild that
changed one part measures one part. Started on demand by the hook (cc_hook.job); it writes its port to
<CAD4AI_HOME>/cache/checkd.json, exits after IDLE seconds without work, or when its code changes (a new process
with the new code is started by the next request).

Protocol: POST /run {"args": [...], "cwd": "..."} -> {"code": exit code, "out": stdout text}. Requests run one at a
time (the tools are not thread safe); localhost only.
"""
import contextlib
import io
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
APP_HOME = os.environ.get("CAD4AI_HOME") or os.path.join(os.path.expanduser("~"), ".CAD4Ai")
INFO = os.path.join(APP_HOME, "cache", "checkd.json")
IDLE = 30 * 60
LOCK = threading.Lock()
STATE = {"last": time.time()}
LAST = {}   # timing of the last call() answered by a warm process (a development aid)


def code_stamp():
    newest = 0.0
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d == "cadtools" or root != HERE and not d.startswith((".", "__"))]
        for f in files:
            if f.endswith(".py") and not f.startswith("test_"):
                with contextlib.suppress(OSError):
                    newest = max(newest, os.path.getmtime(os.path.join(root, f)))
    return newest


def run(args, cwd, profile=None):
    import cad4ai
    if profile:   # dump cProfile stats of this one request to the given file (a development aid)
        import cProfile
        pr = cProfile.Profile()
        try:
            return pr.runcall(run, args, cwd)
        finally:
            pr.dump_stats(profile)
    out = io.StringIO()
    code = 0
    old = os.getcwd()
    try:
        if cwd and os.path.isdir(cwd):
            os.chdir(cwd)
        with contextlib.redirect_stdout(out):
            try:
                cad4ai.main(list(args))
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
            except Exception as e:  # noqa: BLE001
                print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}))
                code = 1
    finally:
        os.chdir(old)
    return code, out.getvalue()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        if self.path != "/run" or self.headers.get("Origin"):
            self.send_error(403)
            return
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        t0, c0 = time.time(), time.process_time()
        if os.environ.get("CAD4AI_CHECKD_TRACE"):   # a development aid: every 15 s the stacks of all threads
            import faulthandler
            faulthandler.dump_traceback_later(float(os.environ.get("CAD4AI_CHECKD_TRACE_EVERY", "15")), repeat=True, file=open(os.environ["CAD4AI_CHECKD_TRACE"], "a"))
        with LOCK:
            waited = time.time() - t0
            STATE["last"] = time.time()
            code, out = run(req.get("args") or [], req.get("cwd"), req.get("profile"))
            STATE["last"] = time.time()
        if os.environ.get("CAD4AI_CHECKD_TRACE"):
            import faulthandler
            faulthandler.cancel_dump_traceback_later()
        body = json.dumps({"code": code, "out": out, "ms": round((time.time() - t0) * 1000), "waited_ms": round(waited * 1000),
                           "cpu_ms": round((time.process_time() - c0) * 1000)}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    import cc_hook
    cc_hook.below_normal()   # checks never slow down the viewer or a build
    import cadquery  # noqa: F401 - the expensive import, done once
    from cadtools import core, native  # noqa: F401
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    srv.timeout = 5
    stamp = code_stamp()
    os.makedirs(os.path.dirname(INFO), exist_ok=True)
    tmp = f"{INFO}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"port": srv.server_address[1], "pid": os.getpid(), "code": stamp}, f)
    os.replace(tmp, INFO)
    checked = time.time()
    while time.time() - STATE["last"] < IDLE:
        srv.handle_request()
        if time.time() - checked > 2:
            checked = time.time()
            if code_stamp() != stamp:
                break
    with contextlib.suppress(OSError, ValueError):
        with open(INFO, encoding="utf-8") as f:
            if json.load(f).get("pid") == os.getpid():
                os.remove(INFO)


def call(args, cwd=None, timeout=3600, profile=None):
    """Run a cad4ai command in the warm process: (code, stdout) or None when there is none (the caller runs it
    itself). Starts one for next time when none is running or its code is outdated."""
    import urllib.request
    try:
        with open(INFO, encoding="utf-8") as f:
            info = json.load(f)
        if info.get("code") != code_stamp():
            raise OSError("outdated")
        r = urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{info['port']}/run", data=json.dumps({"args": args, "cwd": cwd, "profile": profile}).encode(),
            headers={"Content-Type": "application/json"}), timeout=timeout)
        d = json.loads(r.read())
        LAST.update(ms=d.get("ms"), waited_ms=d.get("waited_ms"), cpu_ms=d.get("cpu_ms"))
        return d["code"], d["out"]
    except (OSError, ValueError, KeyError):
        start()
        return None


def start():
    import subprocess
    kw = {"creationflags": 0x08000000 | 0x00000200 | 0x00000008} if os.name == "nt" else {"start_new_session": True}
    with contextlib.suppress(OSError):
        subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **kw)


if __name__ == "__main__":
    main()
