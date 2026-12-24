"""A killed process does not block others by the lock it left; a living one still does (cadtools.core.lock). Run: python tests/test_lock.py"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
from cadtools import core  # noqa: E402

p = os.path.join(tempfile.mkdtemp(), "x.lock")
code = f"import sys, time; sys.path.insert(0, r'{HERE}'); from cadtools import core; core.lock(r'{p}', lambda: None); print('held', flush=True); time.sleep(60)"
h = subprocess.Popen([sys.executable, "-B", "-c", code], stdout=subprocess.PIPE, text=True)
assert h.stdout.readline().strip() == "held"
t = time.time()
fd, res = core.lock(p, lambda: "waited" if time.time() - t > 2 else None)
assert (fd, res) == (None, "waited"), f"a living process lost its lock: {fd}, {res}"
h.kill()
h.wait()
assert os.path.exists(p), "the killed process should have left its lock"
t = time.time()
fd, res = core.lock(p, lambda: None)
assert fd is not None and time.time() - t < 3, f"the lock of a dead process held for {time.time() - t:.1f} s"
core.unlock(fd, p)
assert not os.path.exists(p)
print("OK")
