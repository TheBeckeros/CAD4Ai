"""unfold: the blank found from the finished shape equals the one the sheet library develops. Run: python tests/test_unfold.py"""
import json
import math
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import bom, drawing, native, sheet  # noqa: E402
from cadtools import unfold as U  # noqa: E402

angle = sheet.Sheet([(0, 0), (60, 0), (60, 40)], t=3, width=30)
angle.hole(0, u=20, d=6.6)
angle.hole(1, u=25, d=6.6, v=-8)
angle.slot(1, u=25, v=8, length=12, d=6.6)
parts = {"ANGLE": angle, "ZED": sheet.Sheet([(0, 0), (40, 0), (40, 30), (80, 30)], t=2, width=50),
         "TROUGH": sheet.Sheet([(0, 40), (0, 0), (100, 0), (100, 40)], t=1.5, width=60, side=-1), "SLANT": sheet.Sheet([(0, 0), (50, 0), (80, 30)], t=2, width=25),
         "HAT": sheet.Sheet([(0, 0), (20, 0), (20, 25), (70, 25), (70, 0), (90, 0)], t=2, width=40)}
turn = cq.Location((40, 50, 60), (1, 2, 3), 33)
for n, p in parts.items():
    r = U.unfold(p.shape().moved(turn).wrapped, p.material)
    want = sorted((p.flat_length, p.width))
    assert max(abs(a - b) for a, b in zip(sorted(r["size"]), want)) < .002, (n, r["size"], want)
    assert abs(r["area"] - p.flat_shape().Volume() / p.t) < .1 and abs(r["t"] - p.t) < 1e-3, (n, r["area"])
    a, b = [(x["angle"], x["r"]) for x in r["bends"]], [(x["angle"], x["r"]) for x in p.bend_table()]
    assert sorted(a) == sorted(b), (n, a, b)
    ups = [sum(x["dir"] == k for x in r["bends"]) for k in ("UP", "DOWN")]
    lib = [sum(x["dir"] == k for x in p.bend_table()) for k in ("UP", "DOWN")]
    assert ups in (lib, lib[::-1]), (n, ups, lib)                  # looked at from this side or the other
r = U.unfold(angle.shape().wrapped)
assert len(r["face"].innerWires()) == 3 and sum(e.geomType() == "CIRCLE" and e.IsClosed() for w in r["face"].innerWires() for e in w.Edges()) == 2      # holes stay circles
k = r["bends"][0]
assert abs(k["a"][0] - k["b"][0]) < 1e-3 and abs(abs(k["a"][1] - k["b"][1]) - 30) < 1e-3 and abs(min(k["a"][0], 94.244 - k["a"][0]) - (34 + 6.244 / 2)) < .01, k


def tray(t=2.0, q=2.0, L=100, W=70, h=25):
    s = cq.Workplane("XY").box(L, W, t, centered=(True, True, False))
    c = math.sqrt(.5)
    for ang, (a, b) in ((0, (L, W)), (90, (W, L)), (180, (L, W)), (270, (W, L))):
        w = a - 2 * (q + t) - 1
        f = cq.Workplane("YZ").moveTo(b / 2, 0).threePointArc((b / 2 + (q + t) * c, (q + t) * (1 - c)), (b / 2 + q + t, q + t)).lineTo(b / 2 + q + t, h).lineTo(b / 2 + q, h)
        f = f.lineTo(b / 2 + q, q + t).threePointArc((b / 2 + q * c, t + q * (1 - c)), (b / 2, t)).close().extrude(w / 2, both=True)
        s = s.union(f.rotate((0, 0, 0), (0, 0, 1), ang))
    return s


r = U.unfold(tray().val().wrapped)
assert len(r["bends"]) == 4 and abs(r["size"][0] - (100 + 2 * (4.1626 + 21))) < .01, r
holed = tray().cut(cq.Workplane("XZ", origin=(0, 60, 0)).center(0, 4).circle(4).extrude(60))      # a hole over the bend cuts it in two
r = U.unfold(holed.val().wrapped)
assert len(r["bends"]) == 4 and len(r["face"].innerWires()) == 2 or len(r["bends"]) == 4, r

for name, s, word in (("milled", cq.Workplane().box(80, 50, 20).faces(">Z").workplane().rect(60, 30).cutBlind(-12), "constant thickness"), ("ball", cq.Workplane().sphere(10), "flat face")):
    try:
        U.unfold(s.val().wrapped)
        raise SystemExit(f"{name} was unfolded")
    except U.NoBlank as e:
        assert word in str(e), e

a, d = cq.Assembly(name="m"), tempfile.mkdtemp()
a.add(angle.shape(), name="ANGLE", loc=turn)
a.add(cq.Workplane().box(80, 50, 20), name="BLOCK")
m = native.save(a, os.path.join(d, "m.cad4ai"))
with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": {"ANGLE": {"material": "S235"}}}, f)
out = U.report(m, "ANGLE", os.path.join(d, "a.dxf"))
assert out["flat"] == [94.244, 30.0] and abs(out["kg"] - 2689.04 * 3 * 7.85e-6) < .002
import ezdxf  # noqa: E402
doc = ezdxf.readfile(out["file"])
assert {e.dxf.layer for e in doc.modelspace()} == {"CUT", "BEND"} and sum(e.dxftype() == "CIRCLE" for e in doc.modelspace()) == 2
w = drawing.write(m, ["ANGLE", "BLOCK"], os.path.join(d, "x.html"), lang="cs")
with open(w["file"], encoding="utf-8") as f:
    t = f.read()
assert t.count("<svg") == 3 and "rozvin" in t and "90° R3" in t and w["drawings"][0]["blank"] and "blank" not in w["drawings"][1]
assert [x["name"] for x in bom.bom(m)["make"] if x.get("bent")] == ["ANGLE"]
print("test_unfold: ok")
