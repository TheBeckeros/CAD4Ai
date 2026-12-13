"""The dashboard beside SolidCraft (the viewer's page with ?dash=1): which design is in front, what is selected, and the
window itself.

The viewer's server and the process that holds the one connection (`serve`) are two processes; they meet in
~/.CAD4Ai/sc-live, outside the folder the plugin may touch:

    want.json     {"t"}                      a page asks (it does so every second); nobody asks = SolidCraft is left alone
    state.json    {"t", "ok", "reason"?, "design"?, "model"?, "selected": [part]}
    select.json   {"parts": [part]}          select these in the design in front"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

from .. import core, native
from . import bridge, client, serve, writer

LIVE = os.path.join(core.APP_HOME, "sc-live")
PORT = 8768              # the dashboard's own server: it follows SolidCraft and leaves the chats' viewers alone
WANTED = 10.0            # [s] a page that stopped asking is gone
EVERY, PAUSE_MAX = 1.0, 15.0
MAX_PARTS = 2000
_next, _pause, _ensured, _asked = 0.0, EVERY, 0.0, 0.0


def _file(name):
    return os.path.join(LIVE, name)


# ---------------------------------------------------------------- the viewer's server

def ask():
    """A page wants to know: note it and answer with the last state."""
    global _ensured, _asked
    now = time.time()
    if now - _asked > 2:
        _asked = now
        serve._write(_file("want.json"), {"t": now})
    if now - _ensured > 20:      # (a new process needs a few seconds before it says it runs)
        _ensured = now
        serve.ensure()
    s = serve._read(_file("state.json"), {}) or {}
    if now - s.get("t", 0) > 60:
        return {"ok": False, "reason": "connecting to SolidCraft ...", "selected": []}
    return s


def select(parts):
    serve._write(_file("select.json"), {"parts": [str(p) for p in parts][:MAX_PARTS]})


def data_dir(model):
    """Where the dashboard's server keeps its state for a model: the folder of the chat that works on it, so that notes
    reach that chat; without one a folder of its own."""
    box = serve.inbox(model) if model else None
    return os.path.dirname(box) if box else os.path.join(core.APP_HOME, "dashboard")


# ---------------------------------------------------------------- the process with the connection

def wanted():
    return time.time() - (serve._read(_file("want.json"), {}) or {}).get("t", 0) < WANTED


def model_of(design):
    """The .cad4ai model a design file was made from, or None."""
    folder = os.path.dirname(design or "")
    model = folder[:-3] + native.EXT
    return model if folder.endswith("_sc") and bridge._same(bridge.design_path(model), design) and native.is_native(model) else None


def part_names(c, doc):
    """Names of the selected parts; a face or an edge counts as its part, a component as the part it is."""
    items = c.call("selection.get", {"detail": False}, doc)["items"]
    if any(i.get("type") in ("occurrence", "feature") for i in items):
        items = c.call("selection.get", {}, doc)["items"]
    out = []
    for i in items[:MAX_PARTS]:
        n = i.get("body") or (i.get("name") if i.get("type") == "body" else None) or (i.get("component") or {}).get("name")
        if n and n not in out:
            out.append(n)
    return out


def folders():
    """The design folders of every model once shown. SolidCraft hides the path of an open design (document.list gives
    null) that lies outside the folders of the connection."""
    found = [writer.sc_folder(m) for m in (serve._read(serve.MODELS, {}) or {}).values()]
    return [serve.ROOT, *sorted(f for f in set(found) if os.path.isdir(f))]


def look():
    """One look at SolidCraft; a waiting selection is made first."""
    os.makedirs(serve.ROOT, exist_ok=True)
    with bridge.connect(folders()) as c:
        docs = c.call("document.list")["documents"]
        front = next((d for d in docs if d.get("active")), None)
        if not front:
            return {"ok": True, "selected": []}
        model = model_of(front.get("path"))
        req = serve._read(_file("select.json"))
        if req is not None:
            os.remove(_file("select.json"))
            if model:
                c.call("select.set", {"items": [{"type": "body", "name": n} for n in req.get("parts") or []]}, front["document_id"])
        return {"ok": True, "design": front.get("name"), "model": model,
                "selected": part_names(c, front["document_id"]) if model else []}


def step(now=None):
    """Called by the process all the time. True while a page is open."""
    global _next, _pause
    now = time.time() if now is None else now
    if not wanted():
        return False
    if now < _next and not (_pause == EVERY and os.path.isfile(_file("select.json"))):
        return True
    try:
        state, _pause = look(), EVERY
    except client.ScError as e:
        state = {"ok": False, "reason": str(e), "selected": []}
        _pause = EVERY if not isinstance(e, client.Unavailable) else min(PAUSE_MAX, max(3.0, _pause * 2))
    serve._write(_file("state.json"), {**state, "t": time.time()})
    _next = now + _pause
    return True


# ---------------------------------------------------------------- the window

def _call(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=20) as f:
        return json.load(f)


def _up():
    try:
        return "data" in _call("/api/ping")
    except (OSError, ValueError, urllib.error.URLError):
        return False


def _browser():
    pf = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for tail in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for p in pf:
            if p and os.path.isfile(os.path.join(p, tail)):
                return os.path.join(p, tail)
    return shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("microsoft-edge")


def show(model=None):
    """The dashboard with `model` in it: start its server when none runs, open a narrow window unless one is open."""
    model = os.path.abspath(native.folder_of(model)) if model else None
    open_now = wanted()
    if not _up():
        subprocess.Popen([sys.executable, "-B", os.path.join(serve.VIEWER, "server.py"), "--port", str(PORT),
                          "--data", data_dir(model), "--detach"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        until = time.time() + 30
        while not _up():
            if time.time() > until:
                raise ValueError(f"the dashboard's server did not start (port {PORT})")
            time.sleep(0.2)
    if model:
        _call("/api/sc/follow", {"path": model})
    url = f"http://127.0.0.1:{PORT}/?dash=1"
    if not open_now:
        exe = _browser()
        if exe:
            subprocess.Popen([exe, f"--app={url}", "--window-size=460,1100"], close_fds=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            webbrowser.open(url)
    return {"url": url, "opened": not open_now}
