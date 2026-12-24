"""Live steps: each operation of a script shows as it is computed, a result replaces what it was made from, selections
and checks after the export are no steps, the setting switches it, and the geometry is the same with it and without."""
import json
import os
import subprocess
import sys
import tempfile
import time

V = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, V)
from cadtools import live  # noqa: E402

SRC = f'''import json, os, sys, time
sys.path.insert(0, {V!r})
import cadtools
import cadquery as cq
from cadtools import live
L = live._LIVE
live.GAP = 0; live.SHARE = 1e9
seen = []
def at(tag):
    seen.append([tag, [i["name"].split(" ", 2)[2] for i in L.bench.items] if L else None])
box = cq.Workplane().box(20, 20, 10); at("box")
tool = cq.Workplane().circle(3).extrude(30, both=True).translate((2, 0, 0)); at("tool")
cut = box.cut(tool); at("cut")
top = cut.faces(">Z").edges(); one = cut.val().Solids(); at("select")
if L and L.bench.proc:   # the helper process shows the bench
    m, t = os.path.join(L.dir, "live.cad4ai", "manifest.json"), time.time()
    def shown():
        try: return [i["name"].split(" ", 2)[2] for i in json.load(open(m))["instances"]]
        except (OSError, ValueError): return None
    while shown() != seen[-1][1] and time.time() - t < 40: time.sleep(.05)
    seen.append(["shown", shown()])
    assert L.bench.proc.poll() is None, open(os.path.join(L.dir, "helper.log")).read()
    from cadtools import native
    assert native.pack(os.path.dirname(m), cached_only=True), "the helper wrote the meshes the server needs"
body = cut.edges("|Z").fillet(2); at("fillet")
face = cq.Face.makeSplineApprox([[cq.Vector(x, y, 20 + x * y / 50) for y in (0, 5, 10)] for x in (0, 5, 10)]); at("surface")
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
raw = cq.Shape.cast(BRepPrimAPI_MakeBox(1, 2, 3).Shape()); at("kernel")
a = cq.Assembly(name="m"); a.add(body, name="BODY"); at("add")
a.add(raw, name="RAW"); at("add2")
live.show(cq.Workplane().box(3, 3, 3), "DRAFT"); at("draft")
tool.translate((9, 9, 0))
def names():
    try: return sorted(i["name"].split(" ")[0] for i in json.load(open(os.path.join(L.dir, "live.cad4ai", "manifest.json")))["instances"])
    except (OSError, ValueError): return None
t = time.time()
while L and L.bench.proc and names() != ["BODY", "DRAFT", "RAW", "step"] and time.time() - t < 40: time.sleep(.05)
seen.append(["both", names() if L else None])
if os.environ.get("CRASH"):
    print(json.dumps({{"seen": seen, "helper": L.bench.proc.pid}}), flush=True); os._exit(3)
w = L and L.bench.sent
a.export(os.path.join(os.path.dirname(os.path.abspath(__file__)), "m.cad4ai"))
box.cut(tool); at("after")
print(json.dumps({{"seen": seen, "writes": w, "alive": live._LIVE is not None, "vol": body.val().Volume()}}))
'''


def main():
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as d:
        script = os.path.join(d, "m.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(SRC)
        env = {k: v for k, v in os.environ.items() if k not in ("CAD4AI_OUT", "CAD4AI_LIVE", "CAD4AI_STEP")}
        env["CAD4AI_HOME"] = home

        def run(mode=None, **kw):
            with open(os.path.join(home, "settings.json"), "w", encoding="utf-8") as f:
                json.dump({"live.steps": mode} if mode else {}, f)
            r = subprocess.run([sys.executable, script], env={**env, **kw}, capture_output=True, text=True, timeout=120)
            assert r.returncode == (3 if kw else 0), r.stderr[-2000:]
            out = json.loads(next(x for x in r.stdout.splitlines() if x.startswith("{")))
            return out, dict(out["seen"])

        out, s = run()
        assert out["alive"], "the live view stopped on an error"
        assert len(s["box"]) == 1 and len(s["tool"]) == 2, s
        assert len(s["cut"]) == 1, ("the cut takes the place of the box and of the cutter", s)
        assert s["select"] == s["cut"], ("a selection is no step", s)
        assert s["shown"] == s["cut"], ("the viewer gets the bench", s)
        assert s["fillet"] == ["fillet"] or len(s["fillet"]) == 1, s
        assert s["surface"][-1] == "surface" and len(s["surface"]) == 2, s
        assert "surface" not in s["kernel"] and "kernel shape" in s["kernel"], ("a surface stays until the next body", s)
        assert "kernel shape" in s["add"] and len(s["add"]) == 1 and s["add2"] == [], ("a part leaves the bench", s)
        assert s["after"] == [], ("what is computed after the export is not the model", s)
        assert out["writes"] >= 6, out
        assert s["draft"] == [], ("a draft of show() is not there twice", s)
        assert s["both"] == ["BODY", "DRAFT", "RAW", "step"], ("the finished parts stand beside the steps", s)
        ref = out["vol"]
        out, s = run()   # the model is saved now: a rebuild keeps it on screen
        assert not any(v for k, v in s.items() if k != "both") and not out["writes"], s
        out, s = run("always")
        assert len(s["cut"]) == 1 and out["writes"], s
        out, s = run("always", CRASH="1")
        t = time.time()
        while live._alive(out["helper"]) and time.time() - t < 20:
            time.sleep(.05)
        assert not live._alive(out["helper"]), "the helper ends with a script that crashed"
        out, s = run("off")
        assert not any(v for k, v in s.items() if k != "both"), s
        assert abs(out["vol"] - ref) < 1e-9
    print("OK live steps")


if __name__ == "__main__":
    main()
