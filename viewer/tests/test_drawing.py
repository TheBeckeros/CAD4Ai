"""drawing: every number on a workshop drawing is the one of the shape. Run: python tests/test_drawing.py"""
import json
import os
import re
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import drawing as D  # noqa: E402
from cadtools import native  # noqa: E402
from cadtools.parts import cut  # noqa: E402

plate = cq.Workplane("XY").box(100, 60, 20).edges("|Z").fillet(6).faces(">Z").workplane().rect(80, 40, forConstruction=True).vertices().cboreHole(9, 15, 9)
plate = plate.faces(">Z").workplane().center(-15, 0).hole(30).faces(">X").workplane(centerOption="CenterOfBoundBox").hole(6, 25)
plate = cut(plate, "ISO 4762 M6x20", "tap", at=(20, 0, 10), up=(0, 0, 1))
shaft = cq.Workplane("YZ").circle(12.5).extrude(40).faces(">X").workplane().circle(15).extrude(30).faces(">X").workplane().circle(12).extrude(35).faces(">X").chamfer(1).faces("<X").chamfer(1)
flange = cq.Workplane("XY").circle(55).extrude(12).faces(">Z").workplane().circle(30).extrude(20).faces("<Z").workplane().hole(25).faces("<Z").workplane().polarArray(42, 0, 360, 6).hole(9, 12)
wheel = cq.Workplane("XY").circle(70).extrude(20).cut(cq.Workplane("XY").circle(12.5).extrude(20)).cut(cq.Workplane("XY").box(8, 8, 60).translate((13, 0, 0)))
wedge = cq.Workplane("XY").polyline([(0, 0), (50, 0), (30, 40), (0, 40)]).close().extrude(12)
a, d = cq.Assembly(name="m"), tempfile.mkdtemp()
turn = cq.Location((0, 0, 0), (1, 2, 3), 37)      # as it lies in some assembly: the drawing finds the part's own axes
for i, (n, s) in enumerate((("PLATE", plate), ("SHAFT", shaft), ("FLANGE", flange), ("WHEEL", wheel), ("WEDGE", wedge), ("WEDGE_2", wedge))):
    a.add(s, name=n, loc=cq.Location((0, 200 * i, 0)) * turn)
m = native.save(a, os.path.join(d, "m.cad4ai"))
with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": {"SHAFT": {"material": "C45", "drawing": {"fits": {"30": "k6"}, "ra": 1.6, "tolerance": "ISO 2768-mK", "edges": "0.2-0.5"}}}}, f)


def texts(name, **k):
    sh, r = D.drawing(m, name, **k)
    return [v[2] for t, _, v in sh.items if t == "text"], r, sh


t, r, _ = texts("PLATE")
assert r["scale"] == "1:1" and r["sheet"] == "A4" and not r["turned"], r
assert {"0", "10", "35", "90", "100", "60", "50", "30", "20", "11"} <= set(t), t                        # edges, holes, depth of the counterbore
assert "4× ⌀9, ⌀15 ↧9 through" in t and "⌀30 through" in t and "⌀6 ↧25" in t and "4× R6" in t, t
assert "M6 through" in t and not any(re.match(r"⌀5 ", x) for x in t), t                                                          # the tapped hole is a thread, not a bore of 5 mm
assert any("material" in x for x in r["ask"]) and any("fits" in x for x in r["ask"]) and "?" in t

t, r, sh = texts("SHAFT", lang="cs")
assert r["turned"] and r["views"] == ["front"] and {"0", "40", "70", "105"} <= set(t) and "104" not in t, t
assert {"⌀25", "⌀30 k6", "⌀24", "2× 1×45°", "C45", "Ra 1,6", "ISO 2768-mK"} <= set(t) and not r["ask"], (t, r["ask"])

t, r, sh = texts("FLANGE")
assert "section" in r["views"] and any(k == "hatch" for k, _, _ in sh.items) and "6× ⌀9 through, ⌀84" in t and {"⌀110", "⌀60", "⌀25", "12", "32"} <= set(t), t

t, _, _ = texts("WHEEL")      # its size comes from the exact shape, not from the triangles (139.72 once)
assert "140" in t and "⌀140" in t and not any(x.startswith("139") for x in t), t

t, r, _ = texts("WEDGE")
assert any("slanted" in x for x in r["ask"]) and "2" in t, (t, r["ask"])                                      # two pieces

big, r2, _ = texts("PLATE", sheet="A3")
assert r2["sheet"] == "A3" and r2["scale"] == "2:1", r2
for n in ("PLATE", "SHAFT", "FLANGE", "WHEEL"):      # nothing leaves the paper
    _, _, sh = texts(n)
    for k, _, v in sh.items:
        if k == "line":
            assert v.min() >= 9.9 and v[:, 0].max() <= sh.w - 9.9 and v[:, 1].max() <= sh.h - 9.9, (n, v)

svg = D.write(m, ["SHAFT"], os.path.join(d, "s.svg"))["file"]
with open(svg, encoding="utf-8") as f:
    assert f.read().startswith("<svg")
D.write(m, ["PLATE"], os.path.join(d, "p.dxf"))
import ezdxf  # noqa: E402
doc = ezdxf.readfile(os.path.join(d, "p.dxf"))
assert {e.dxftype() for e in doc.modelspace()} >= {"LWPOLYLINE", "TEXT"} and "HIDDEN" in doc.layers
D.write(m, ["PLATE", "SHAFT"], os.path.join(d, "all.html"))
with open(os.path.join(d, "all.html"), encoding="utf-8") as f:
    assert f.read().count("<svg") == 2
for bad in (lambda: D.write(m, ["PLATE", "SHAFT"], "x.svg"), lambda: D.write(m, ["PLATE"], "x.pdf")):
    try:
        bad()
        raise SystemExit("not refused")
    except ValueError:
        pass
print("test_drawing: ok")
