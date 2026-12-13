"""After an edit of the plugin the viewer server starts a successor with the new code - except in a test or a demo
(CAD4AI_NO_RESPAWN=1): a successor of a test's server once survived the test and answered instead of the real
dashboard (self-enhance #84). Run: python tests/test_server_respawn.py"""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
import server as S  # noqa: E402

bad = []
started = []
keep = S.subprocess.Popen
S.subprocess.Popen = lambda args, **k: started.append(args)
try:
    os.environ["CAD4AI_NO_RESPAWN"] = "1"
    r = S.restart_after_code_change(8999, "data")
    if r or started:
        bad.append(f"with CAD4AI_NO_RESPAWN=1 a successor was started: {started}")
    os.environ.pop("CAD4AI_NO_RESPAWN")
    r = S.restart_after_code_change(8999, "data")
    if not r or len(started) != 1 or "--port" not in started[0] or "8999" not in started[0]:
        bad.append(f"without the switch exactly one successor on the same port: {started}")
finally:
    S.subprocess.Popen = keep

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK server respawn")
