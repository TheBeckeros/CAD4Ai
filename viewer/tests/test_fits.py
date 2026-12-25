"""fits: the seat of a bearing, pin, seal, key or ring gets its usual fit, only where it sits. Run: python tests/test_fits.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import drawing, fits, native  # noqa: E402
from cadtools.parts import part  # noqa: E402

cyl = lambda d, z0, z1: cq.Workplane("XY", origin=(0, 0, z0)).circle(d / 2).extrude(z1 - z0)  # noqa: E731
at = lambda s, x, y, z: cq.Workplane(obj=getattr(s, "val", lambda: s)()).translate((x, y, z))  # noqa: E731

# bearing 6206 (30 x 62 x 16) at z 20..36 against a shoulder; another 30 mm journal with nothing on it; a hub of 25 mm with a key
shaft = cyl(38, 0, 20).union(cyl(30, 20, 60)).union(cyl(25, 60, 100)).union(cyl(30, -40, 0))
key = cq.Workplane("XY").box(7, 8, 25).translate((12.5, 0, 80))
shaft = shaft.cut(cq.Workplane("XY").box(4, 8, 25).translate((11, 0, 80)))
hub = cyl(50, 65, 95).cut(cyl(25, 65, 95)).cut(cq.Workplane("XY").box(8, 8, 40).translate((12.3, 0, 80)))
house = cyl(90, 18, 40).cut(cyl(62, 20, 40)).cut(cyl(54, 18, 40)).cut(cyl(6, 18, 40).translate((38, 0, 0)))
sleeve = cyl(36, -30, -10).cut(cyl(30, -30, -10))
a, d = cq.Assembly(name="m"), tempfile.mkdtemp()
for n, s in (("SHAFT", shaft), ("HUB", hub), ("HOUSE", house), ("SLEEVE", sleeve), ("BRG", at(part("6206"), 0, 0, 20)), ("KEY", key), ("PIN", cyl(6, 24, 40).translate((38, 0, 0)))):
    a.add(s, name=n, loc=cq.Location((10, 20, 30), (0, 1, 1), 50))
m = native.save(a, os.path.join(d, "m.cad4ai"))
info = {"BRG": {"type": "bearing", "standard": "6206"}, "KEY": {"type": "fastener", "standard": "DIN 6885 A 8x7x25"}, "PIN": {"type": "fastener", "standard": "ISO 8734 6x16"}}


def write(extra=()):
    with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": {**info, **dict(extra)}}, f)


write()
r = fits.report(m)
got = {(p, x["d"], x["on"], x["fit"], x["by"]) for p, v in r["proposed"].items() for x in v}
assert got == {("SHAFT", 30.0, "shaft", "k6", "BRG"), ("HOUSE", 62.0, "bore", "H7", "BRG"), ("HOUSE", 6.0, "bore", "H7", "PIN"),
               ("SHAFT", 25.0, "shaft", "k6", "HUB"), ("HUB", 25.0, "bore", "H7", "SHAFT")}, got
assert r["grooves"] == {"SHAFT": ["keyway for DIN 6885 A 8x7x25: width 8 N9"], "HUB": ["keyway for DIN 6885 A 8x7x25: width 8 JS9"]}, r["grooves"]
assert len(r["ask"]) == 1 and "SHAFT and SLEEVE" in r["ask"][0], r["ask"]
assert "inner ring turns" in next(x["why"] for x in r["proposed"]["SHAFT"] if x["fit"] == "k6" and x["by"] == "BRG")

texts = lambda n: [v[2] for t, _, v in drawing.drawing(m, n)[0].items if t == "text"]  # noqa: E731
t = texts("SHAFT")
assert "⌀30 (k6)" in t and "⌀30" in t and "⌀25 (k6)" in t and "Fits in brackets are proposals" in t, t      # the free journal has none
write({"SHAFT": {"type": "custom", "material": "C45", "drawing": {"fits": {"30": "m6", "25": "h6"}}}})
t = texts("SHAFT")
assert "2× ⌀30 m6" in t and "⌀25 h6" in t and not any("(" in x and "6)" in x for x in t), t                 # what a person says wins
print("test_fits: ok")
