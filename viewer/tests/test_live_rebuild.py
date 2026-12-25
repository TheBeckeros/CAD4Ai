"""A rebuild shows the saved model with the changed parts swapped in as they are built. Run: python tests/test_live_rebuild.py"""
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
    script, model, go = (os.path.join(d, n) for n in ("m.py", "m.cad4ai", "go"))
    with open(script, "w", encoding="utf-8") as f:
        f.write(f'''import os, sys, time
sys.path.insert(0, {V!r})
import cadtools
import cadquery as cq
from cadtools import live
live.GAP = 0; live.SHARE = 1e9; live._LIVE and setattr(live._LIVE, "wait", 0)
B, NEW = float(os.environ.get("B", 4)), os.environ.get("NEW")
def step(n):
    open({go!r} + f".at{{n}}", "w").close()
    while not os.path.exists({go!r} + str(n)): time.sleep(.02)
a = cq.Assembly(name="m")
a.add(cq.Workplane().box(1, 2, 3), name="A"); step(0)
s = cq.Assembly(name="SUB")
s.add(cq.Workplane().box(4, 4, B), name="B", loc=cq.Location(cq.Vector(9, 0, 0))); step(1)
a.add(s, loc=cq.Location(cq.Vector(0, 5, 0))); step(2)
if NEW: a.add(cq.Workplane().sphere(2), name="C")
step(3)
if os.environ.get("CRASH"): os._exit(3)
a.add(cq.Workplane().box(9, 9, 1), name="D")
for o in a.traverse(): o[1].color = cq.Color(1, 0, 0)      # as many scripts do: only at the end
a.export({model!r}); step(4)
''')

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

    def let(n):
        open(go + str(n), "w").close()

    def by(m):
        return {i["name"]: i for i in native.read_manifest(m)["instances"]}

    p = run(CAD4AI_LIVE="0")
    for n in range(5):
        let(n)
    assert p.wait(120) == 0
    saved = by(model)
    assert sorted(saved) == ["A", "B", "D"]
    assert native.pack(model), "someone looked at it: its meshes are there"
    files = {n: os.path.getsize(os.path.join(model, "shapes", n)) for n in os.listdir(os.path.join(model, "shapes"))}

    # nothing differs: nothing is shown
    p = run()
    for n in range(4):
        at(p, n)
        assert live.active(script) is None, "the saved model stays while the parts come out as saved"
        let(n)
    at(p, 4); let(4)
    assert p.wait(60) == 0 and by(model)["B"] == saved["B"]

    # one part changed, one new
    native.pack(model)
    p = run(B="6", NEW="1", CRASH="1")
    at(p, 0)
    assert live.active(script) is None
    let(0); at(p, 1)
    lv = live.active(script)
    now = by(lv["model"])
    assert lv["over"] == 1 and sorted(now) == ["A", "B", "D"] and now["A"] == saved["A"] and now["D"] == saved["D"]
    assert now["B"]["shape"] != saved["B"]["shape"] and now["B"]["m"] == saved["B"]["m"] and now["B"]["color"], "its assembly has no place yet: where the saved one stands"
    assert now["B"]["path"] == saved["B"]["path"]
    assert native.pack(lv["model"], cached_only=True), "the server needs no process to mesh it"
    cur = {"path": model, "script": script, "mtimeMs": 1, "step": model, "motion": "x"}
    srv_runner.show_live(cur)
    assert cur["step"] == lv["model"] and cur["live"]["over"] == 1 and cur["motion"] == "x", cur
    let(1); at(p, 2)
    assert [r[3] for r in by(live.active(script)["model"])["B"]["m"]][:3] == [9, 5, 0]
    let(2); at(p, 3)
    lv = live.active(script)
    assert sorted(by(lv["model"])) == ["A", "B", "C", "D"] and lv["over"] == 2, lv
    let(3)
    assert p.wait(60) == 3
    assert live.active(script) is None and by(model) == saved, "a crashed run leaves the saved model"
    assert files == {n: os.path.getsize(os.path.join(model, "shapes", n)) for n in os.listdir(os.path.join(model, "shapes"))}
print("OK live rebuild")
