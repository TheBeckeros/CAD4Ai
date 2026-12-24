"""CAD4Ai as a program of its own: `cad4ai app [MODEL] [--shortcut]`.

The viewer is a local page, so its window needs no second copy of a browser: Edge or Chrome opens it without tabs and
address bar (--app), with the same graphics as before. The server is the viewer's own, on a port and with a data folder of
the app, so the window works without a Claude session and opens on the start page (recent projects). --shortcut puts an
icon on the desktop; only when a person asks for it."""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

from . import install, native

PORT = int(os.environ.get("CAD4AI_APP_PORT", "8767"))


def data_dir():
    return os.path.join(install.APP_HOME, "app")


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


def start_server():
    if _up():
        return False
    from .sc.serve import VIEWER   # the installed plugin, also when this runs from its copy in ~/.CAD4Ai/lib
    os.makedirs(data_dir(), exist_ok=True)
    subprocess.Popen([sys.executable, "-B", os.path.join(VIEWER, "server.py"), "--port", str(PORT), "--data", data_dir(), "--detach"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    until = time.time() + 30
    while not _up():
        if time.time() > until:
            raise ValueError(f"the app's server did not start (port {PORT})")
        time.sleep(0.15)
    return True


def show(model=None, window=True):
    model = os.path.abspath(model) if model else None
    if model and not os.path.exists(model):
        raise ValueError(f"not found: {model}")
    started = start_server()
    if model:
        _call("/api/open", {"path": native.folder_of(model) if native.is_native(model) else model})
    url = f"http://127.0.0.1:{PORT}/" + ("" if model else "#home")
    if window:
        from .sc.dash import _browser
        exe = _browser()
        if exe:
            subprocess.Popen([exe, f"--app={url}", "--window-size=1500,950"], close_fds=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            webbrowser.open(url)
    return {"url": url, "server": "started" if started else "was running"}


# ---------------------------------------------------------------- the icon and the shortcut

LAUNCH = '''"""Starts CAD4Ai from its desktop icon: finds the installed plugin of today, whatever its version is."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
from cadtools import appwin
appwin.show(sys.argv[1] if len(sys.argv) > 1 else None)
'''


def make_icon(path):
    """The cube of the start page as a Windows icon (needs Pillow; without it the shortcut has Python's icon)."""
    from PIL import Image, ImageDraw
    k = 4
    im = Image.new("RGBA", (256 * k, 256 * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    p = lambda *xy: [(x * k, y * k) for x, y in xy]  # noqa: E731
    d.rounded_rectangle([8 * k, 8 * k, 248 * k, 248 * k], 48 * k, fill=(38, 42, 51, 255))
    d.polygon(p((128, 44), (204, 86), (128, 128), (52, 86)), fill=(176, 213, 254, 255))
    d.polygon(p((52, 86), (128, 128), (128, 212), (52, 170)), fill=(54, 137, 239, 255))
    d.polygon(p((204, 86), (128, 128), (128, 212), (204, 170)), fill=(35, 92, 170, 255))
    im.resize((256, 256), Image.LANCZOS).save(path, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])


def shortcut(folder=None):
    """A desktop icon (Windows). It starts a small launcher in the app folder, so it survives plugin updates."""
    if os.name != "nt":
        raise ValueError("the shortcut is for Windows; elsewhere run `cad4ai app`")
    launcher = os.path.join(install.APP_HOME, "app.pyw")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCH)
    icon = os.path.join(install.APP_HOME, "app.ico")
    try:
        make_icon(icon)
    except ImportError:
        icon = ""
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    env = {**os.environ, "C4_DIR": folder or "", "C4_PY": pyw if os.path.isfile(pyw) else sys.executable, "C4_APP": launcher, "C4_ICON": icon}
    ps = ("$d = if ($env:C4_DIR) { $env:C4_DIR } else { [Environment]::GetFolderPath('Desktop') }; "
          "$l = Join-Path $d 'CAD4Ai.lnk'; $s = (New-Object -ComObject WScript.Shell).CreateShortcut($l); "
          "$s.TargetPath = $env:C4_PY; $s.Arguments = '\"' + $env:C4_APP + '\"'; "
          "if ($env:C4_ICON) { $s.IconLocation = $env:C4_ICON }; $s.Description = 'CAD4Ai'; $s.Save(); $l")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, capture_output=True, text=True, timeout=60,
                       creationflags=0x08000000)
    if r.returncode:
        raise ValueError("could not make the shortcut: " + r.stderr.strip()[-300:])
    return r.stdout.strip()
