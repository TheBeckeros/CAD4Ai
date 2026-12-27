"""Equal parts and mirror images (cadtools/same.py), and what the lists for the workshop say of them: "2x like this" for a left and a right
bracket makes two left ones."""
import os
import re
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import bom, drawing, guide, make, native, parts, same  # noqa: E402

V, L = cq.Vector, cq.Location


def angle(holes=((-20, 20), (15, 30))):
    """A bent angle with holes that are not symmetrical."""
    w = cq.Workplane("YZ").polyline([(0, 0), (30, 0), (30, 4), (4, 4), (4, 45), (0, 45)]).close().extrude(28, both=True)
    for x, z in holes:
        w = w.cut(cq.Workplane("XZ", origin=(0, 10, 0)).center(x, z).circle(3).extrude(20))
    return w


turn = lambda w, k: cq.Workplane(obj=w.val().moved(L(V(50 + 7 * k, -9 * k, 3), V(1, 2 + k, .4), 40 + 31 * k)))  # noqa: E731
A = angle()
M = A.mirror("YZ")
for k in range(3):
    assert same.compare(A.val().wrapped, turn(A, k).val().wrapped) == "same", k
    assert same.compare(A.val().wrapped, turn(M, k).val().wrapped) == "mirror", k
assert same.compare(A.val().wrapped, angle(((-20, 20), (15, 31))).val().wrapped) is None, "a hole 1 mm away is another part"
even = angle(((-18, 25), (18, 25)))                              # symmetrical: its mirror image is the part itself
assert same.compare(even.val().wrapped, turn(even.mirror("YZ"), 1).val().wrapped) == "same"
flat = cq.Workplane().polyline([(0, 0), (50, 0), (30, 20), (0, 12)]).close().extrude(5)
assert same.compare(flat.val().wrapped, turn(flat.mirror("YZ"), 1).val().wrapped) == "same", "a plate is turned over"
for w in (cq.Workplane().circle(5).extrude(30).faces(">Z").chamfer(1), cq.Workplane().box(10, 10, 10), cq.Workplane().sphere(5), parts.part("ISO 4762 M6x20")):
    assert same.compare(w.val().wrapped, turn(w, 2).val().wrapped) == "same"
assert same.compare(cq.Workplane().circle(5).extrude(30).faces(">Z").chamfer(1).val().wrapped, cq.Workplane().circle(5).extrude(30).faces(">Z").chamfer(1.2).val().wrapped) is None

a = cq.Assembly(name="m")
a.add(A, name="BRACKET_L")
a.add(turn(M, 0), name="BRACKET_R")
a.add(turn(flat, 1), name="PLATE_1")
a.add(turn(flat.mirror("YZ"), 2), name="PLATE_2")
d = tempfile.mkdtemp()
m = native.save(a, os.path.join(d, "m.cad4ai"))
with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
    f.write('{"parts": {"BRACKET_": {"material": "S235"}, "PLATE_": {"material": "S235"}}}')
tw = same.twins(m)
assert tw["BRACKET_R"] == ["BRACKET_L", "mirror"] and tw["PLATE_2"] == ["PLATE_1", "same"], tw
rows = {p["part"]: p for p in make.check(m)["parts"]}
assert set(rows) == {"BRACKET_L", "PLATE_1"} and rows["BRACKET_L"]["n"] == 1 and rows["BRACKET_L"]["mirror"] == ["BRACKET_R"] and rows["PLATE_1"]["n"] == 2, rows
assert rows["PLATE_1"]["process"] == "laser", "a plate has no bends"
assert "mirrored: BRACKET_R" in "\n".join(make.text(make.check(m)))
b = {x["name"]: x for x in bom.bom(m)["make"]}
assert b["BRACKET"]["n"] == 2 and b["BRACKET"]["mirror"] == ["BRACKET_R"] and b["PLATE"]["n"] == 2 and "mirror" not in b["PLATE"], b
page = guide.build(m, "cs")
page = page if isinstance(page, str) else str(page)
assert "1x ZRCADLOVĚ: BRACKET_R" in page and "2x takhle" in page and "zrcadlově: BRACKET_R" in page, "the guide says which is the mirrored one"

# every corner of a slanted outline has its place in the drawing: nothing is left to be asked about it
sh, r = drawing.drawing(m, "PLATE_1")
assert not any("slanted" in q for q in r["ask"]), r["ask"]
words = set(re.findall(r">([\d.]+)<", sh.svg()))
assert {"50", "20", "12"} <= words or {"50", "20", "8"} <= words, (words, "a corner without its dimension")
print("test_same: OK")
