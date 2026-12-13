"""Smoke test of the viewer in a real (headless) browser: the page and the windows load a model without an uncaught
error in the console. Born from the app.js split (log 7): the split passed every syntax check and the viewer was dead.
Skipped when no Chrome / Edge is installed. Run: python tests/test_viewer_smoke.py"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading

HOME = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = HOME          # the Self-enhance window must read a scratch log, not the real one
os.environ["CAD4AI_SC_SERVE"] = "0"       # the dashboard starts no process that looks for SolidCraft
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def find_browser():
    for k in ("CAD4AI_BROWSER", "CHROME", "CHROME_BIN"):
        if os.environ.get(k) and os.path.isfile(os.environ[k]):
            return os.environ[k]
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium",
              "/usr/bin/chromium-browser", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        if os.path.isfile(p):
            return p
    return shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chrome")


browser = find_browser()
if not browser:
    print("test_viewer_smoke: skipped (no Chrome / Edge on this computer)")
    sys.exit(0)

import cadquery as cq  # noqa: E402
from cadtools import native, selfenhance  # noqa: E402
import server as S  # noqa: E402

selfenhance.add("check", "smoke entry", cause="c", proposal="p", target="check", cost=3, sev="high", theme="smoke")
selfenhance.add("method", "smoke entry 2", proposal="p", target="lint", theme="smoke")
tmp = tempfile.mkdtemp()
a = cq.Assembly(name="m")
a.add(cq.Workplane("XY").box(20, 20, 5), name="PLATE")
a.add(cq.Workplane("XY").cylinder(10, 3).translate((0, 0, 8)), name="PIN_M6x10")
S.STATE["data"] = tempfile.mkdtemp()
S.PROJ.vendor([], offline=True)
S.STATE["vendor_ok"] = True
S.open_model(native.save(a, os.path.join(tmp, "smoke.cad4ai")))
srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}/"


def load(hash_):
    p = subprocess.run([browser, "--headless=new", "--disable-gpu", "--enable-unsafe-swiftshader", "--use-angle=swiftshader",
                        "--no-sandbox", "--enable-logging=stderr", "--v=0", "--virtual-time-budget=12000",
                        "--user-data-dir=" + tempfile.mkdtemp(), "--dump-dom", base + hash_],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    console = [l for l in p.stderr.splitlines() if "CONSOLE" in l and "GL Driver Message" not in l]
    return p, console


asked = []
keep_get = S.Handler.do_GET


def do_get(self):
    asked.append(self.path)
    keep_get(self)


S.Handler.do_GET = do_get
# ?dash=1: the dashboard beside SolidCraft, the same page without 3D: parts and parameters, and never the mesh
for hash_, expect in (("", "PLATE"), ("#selfenhance", "new ideas"), ("#system", "This computer and the plugin"),
                      ("?dash=1", "PIN_M6x10"), ("?dash=1#system", "This computer and the plugin")):
    asked.clear()
    p, console = load(hash_)
    assert p.returncode == 0 and len(p.stdout) > 5000, (hash_, p.returncode, p.stderr[-400:])
    errs = [l for l in console if "Uncaught" in l or "is not defined" in l or "SyntaxError" in l or "TypeError" in l]
    assert not errs, (hash_, errs[:3])
    drawn = any(a.startswith("/api/meshcache") for a in asked)
    assert drawn != hash_.startswith("?dash"), (hash_, "mesh asked for: " + str(drawn), console[:3])
    assert ("<body class=\"dash\">" in p.stdout) == hash_.startswith("?dash"), hash_
    assert expect in p.stdout, (hash_, "not in the page: " + expect)
    print(f"{hash_ or '/'}: ok")
srv.shutdown()
print("OK")
