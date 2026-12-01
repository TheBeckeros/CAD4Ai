"""python viewer/tests/test_motion_loop.py : a server whose tools changed on disk must not regenerate motion forever."""
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/ (the tests live in viewer/tests/)
sys.path.insert(0, HERE)
import server as S  # noqa: E402
from cadtools import motion as mo  # noqa: E402

runs = []


class Now:  # runs the background job at once, in this thread
    def __init__(self, target, daemon=None):
        self.start = target


with tempfile.TemporaryDirectory() as t:
    step = os.path.join(t, "m.step")
    out = mo.motion_file(step)
    writes = [True]

    def fake_run(cmd, *a, **k):
        runs.append(cmd)
        if writes[0]:
            open(out, "w").close()

    mo.needed = lambda s: True  # what a stale server sees: its key never matches the child's
    key = ["k1"]
    mo._key = lambda s: key[0]
    import srv_base  # auto_motion lives here since the server split
    srv_base.subprocess = S.subprocess = types.SimpleNamespace(run=fake_run)
    srv_base.threading = S.threading = types.SimpleNamespace(Thread=Now)

    def polls(n=5):
        before = len(runs)
        for _ in range(n):
            S.auto_motion(step)
        return len(runs) - before

    assert polls() == 1, "same model: one regeneration, not one per poll"
    key[0] = "k2"
    assert polls() == 1, "a rebuilt model regenerates once"
    os.remove(out)
    assert polls() == 1, "a deleted motion file comes back"
    os.remove(out)
    writes[0], key[0] = False, "k3"
    assert polls() == 1, "a model that yields no motion file is not retried on every poll"

print("OK")
