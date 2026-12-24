"""Live view: parts of a running script are shown part by part, the saved model is not touched, a crash ends it."""
import os
import subprocess
import sys
import tempfile
import time

V = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, V)

with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as d:
    os.environ["CAD4AI_HOME"] = home
    for k in ("CAD4AI_OUT", "CAD4AI_LIVE", "CAD4AI_STEP"):
        os.environ.pop(k, None)
    from cadtools import live, native  # noqa: E402
    import srv_runner  # noqa: E402

    with open(os.path.join(home, "settings.json"), "w") as f:   # the steps of a part: test_live_steps.py
        f.write('{"live.steps": "off"}')
    script, model, go = (os.path.join(d, n) for n in ("m.py", "m.cad4ai", "go"))
    SRC = f'''import os, sys, time
sys.path.insert(0, {V!r})
import cadtools
import cadquery as cq
from cadtools import live
live.GAP = 0; live.SHARE = 1e9; live._LIVE and setattr(live._LIVE, "wait", 0)
def step(n):
    open({go!r} + f".at{{n}}", "w").close()
    while not os.path.exists({go!r} + str(n)): time.sleep(.02)
a = cq.Assembly(name="m")
live.show(cq.Workplane().box(1, 1, 1), "A"); step(0)
a.add(cq.Workplane().box(1, 2, 3), name="A"); step(1)
s = cq.Assembly(name="SUB")
s.add(cq.Workplane().box(4, 4, 4), name="B", loc=cq.Location(cq.Vector(9, 0, 0))); step(2)
a.add(s, loc=cq.Location(cq.Vector(0, 5, 0))); step(3)
if os.environ.get("CRASH"): os._exit(3)
a.export({model!r}); step(4)
'''
    with open(script, "w", encoding="utf-8") as f:
        f.write(SRC)

    def run(**env):
        for n in os.listdir(d):
            if n.startswith("go"):
                os.remove(os.path.join(d, n))
        return subprocess.Popen([sys.executable, script], env=dict(os.environ, **env))

    def at(p, n):
        t = time.time()
        while not os.path.exists(f"{go}.at{n}"):
            assert p.poll() is None and time.time() - t < 120, f"step {n} not reached"
            time.sleep(.02)

    def names(lv):
        return sorted(i["name"] for i in native.read_manifest(lv["model"])["instances"])

    def let(n):
        open(go + str(n), "w").close()

    p = run()
    at(p, 0)
    lv = live.active(None, d)
    assert lv and lv["new"] and names(lv) == ["A"], lv
    let(0); at(p, 1)
    lv = live.active(script)
    assert names(lv) == ["A"] and lv["part"] == "A", "the added part replaces its draft"
    assert len(native.read_manifest(lv["model"])["shapes"]) == 1
    let(1); at(p, 2)
    assert names(live.active(script)) == ["A", "B"]
    let(2); at(p, 3)
    lv = live.active(script)
    assert names(lv) == ["A", "B"], "a nested assembly is shown once"
    b = next(i for i in native.read_manifest(lv["model"])["instances"] if i["name"] == "B")
    assert [r[3] for r in b["m"][:3]] == [9, 5, 0], b["m"]
    assert native.pack(lv["model"], cached_only=True), "the script wrote the meshes the server needs"
    assert not os.path.exists(model)
    other = os.path.join(d, "other.cad4ai")
    cur = {"path": other, "mtimeMs": 1, "motion": "x"}
    srv_runner.show_live(cur)
    assert cur["path"] == lv["model"] and cur["live"]["n"] == 2 and "motion" not in cur and cur["name"] == "m.cad4ai"
    let(3); at(p, 4)
    assert live.active(script) is None, "the export ends the live view"
    assert sorted(i["name"] for i in native.read_manifest(model)["instances"]) == ["A", "B"]
    let(4)
    assert p.wait(60) == 0

    p = run(CRASH="1")
    for n in range(3):
        at(p, n); let(n)
    at(p, 3)
    cur = {"path": model, "script": script, "mtimeMs": 1, "step": model}
    srv_runner.show_live(cur)
    assert cur["path"] == model and cur["step"] != model and cur["live"]["n"] == 2, cur
    let(3)
    assert p.wait(60) == 3
    cur = {"path": model, "script": script, "mtimeMs": 1, "step": model}
    srv_runner.show_live(cur)
    assert cur["step"] == model and "live" not in cur, "a crashed run shows the saved model again"

    p = run(CAD4AI_LIVE="0")
    at(p, 0)
    assert live.active(script, d) is None
    for n in range(5):
        let(n)
    assert p.wait(60) == 0
print("OK live view")
