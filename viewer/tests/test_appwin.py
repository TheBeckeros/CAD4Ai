"""`cad4ai app`: the server of the app starts without a Claude session, a second call finds it, the shortcut leads to a
launcher outside the plugin's versioned folder. No window is opened. Run: python tests/test_appwin.py"""
import os
import socket
import sys
import tempfile
import time

HOME = tempfile.mkdtemp()
os.environ.update(CAD4AI_HOME=HOME, CAD4AI_NO_RESPAWN="1")
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    os.environ["CAD4AI_APP_PORT"] = str(s.getsockname()[1])
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cadtools import appwin, install  # noqa: E402

try:
    a, b = appwin.show(window=False), appwin.show(window=False)
    assert a["server"] == "started" and b["server"] == "was running" and a["url"].endswith("#home"), (a, b)
    assert os.path.normcase(appwin._call("/api/ping")["data"]) == os.path.normcase(os.path.join(HOME, "app"))
    try:
        appwin.show(os.path.join(HOME, "nothing.cad4ai"), window=False)
        raise SystemExit("a missing model must be refused")
    except ValueError:
        pass
    if os.name == "nt":
        lnk = appwin.shortcut(HOME)
        assert os.path.isfile(lnk) and os.path.isfile(os.path.join(install.APP_HOME, "app.pyw"))
        compile(appwin.LAUNCH, "app.pyw", "exec")
finally:
    if os.name == "nt":   # end the server this test started, found by its port
        import subprocess
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
        for line in out.splitlines():
            w = line.split()
            if len(w) == 5 and w[1].endswith(f":{appwin.PORT}") and w[2].endswith(":0"):
                subprocess.run(["taskkill", "/F", "/PID", w[4]], capture_output=True)
    time.sleep(0.2)
print("test_appwin: ok")
