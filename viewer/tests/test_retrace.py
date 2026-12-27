"""A foreign part back as a parametric script (cadtools/retrace.py, redraw.py): parts of known sizes are exported without any
history, read, and the script must give the same solid AND have found the sizes a person would dimension."""
import os
import subprocess
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ.update(CAD4AI_LIVE="0", CAD4AI_ASIDE="0", CAD4AI_STEP="1")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import cadquery as cq  # noqa: E402
from cadtools import lib_shaft, native, parts, redraw, retrace  # noqa: E402


def bare(w):
    """The solid as another program would send it: turned and moved, through STEP text."""
    s = w.val().moved(cq.Location(cq.Vector(31, -12, 7), cq.Vector(0, 1, 0), 90))
    f = os.path.join(tempfile.mkdtemp(), "x.step")
    cq.exporters.export(cq.Workplane(obj=s), f)
    return cq.importers.importStep(f).val().Solids()[0]


def read(w, *sizes, lines=None):
    s = bare(w)
    t = retrace.read(s)
    params, src = redraw.piece(t)
    b = redraw.run_piece(params, src)
    off = sum(retrace._diff(s, b)) / s.Volume()
    assert off < 2e-4, (off, t["why"])
    have = [v for _, v, _ in params]
    miss = [v for v in sizes if not any(abs(v - h) < 2e-3 for h in have)]
    assert not miss, ("sizes not found", miss, params)
    return s, t, params, src


# a milled plate: outline, holes as a pattern, a counterbore, a pocket, a chamfer all round
plate = (cq.Workplane().box(80, 50, 12, centered=(True, True, False)).edges("|Z").fillet(6).faces(">Z").edges().chamfer(1)
         .faces(">Z").workplane(origin=(0, 0, 0)).rarray(60, 30, 2, 2).hole(6.6).faces(">Z").workplane(origin=(0, 0, 0)).rect(20, 16).cutBlind(-4))
s, t, params, src = read(plate, 80, 50, 6, 6.6, 60, 30, 20, 16, 4, 1)
names = {n: v for n, v, _ in params}
assert any("clearance for M6" in w for _, _, w in params), params
assert "rarray(" in "\n".join(src) and names["CHAMFER"] == 1
wide = redraw.run_piece(params, src, {"L": 100.0})     # the pattern keeps its spacing, the plate grows
assert wide.isValid() and abs(wide.BoundingBox().DiagonalLength ** 2 - (100 ** 2 + 50 ** 2 + 12 ** 2)) < 1, wide.BoundingBox().DiagonalLength

# a countersunk hole stays at its distance from the edge when the part grows
strip = cq.Workplane().box(70, 20, 5).faces(">Z").workplane().pushPoints([(-25, 0), (25, 0)]).cskHole(4.5, 9, 90)
s, t, params, src = read(strip, 70, 20, 5, 4.5)
assert "L / 2 - 10" in "\n".join(src), src
assert sum(line.startswith("for ") for line in src) == 1, "two equal holes are one"

# turned: diameters and lengths, chamfers, a groove, a cross hole with round ends
shaft = (cq.Workplane().circle(12.5).extrude(30).faces(">Z").workplane().circle(10).extrude(25).faces("<Z").chamfer(1)
         .cut(cq.Workplane().workplane(offset=20).circle(20).circle(11).extrude(2)).cut(cq.Workplane("XZ").workplane(offset=-40).center(0, 8).circle(2).extrude(80)))
s, t, params, src = read(shaft, 25, 20, 22, 4)
assert t["type"] == "turned" and len(t["lumps"]) == 1, t["type"]

# a key: rounded ends, chamfered all round; a hexagon worked off by a cone
key = cq.Workplane().slot2D(20, 6).extrude(6).faces("<Z or >Z").edges().chamfer(.25)
s, t, params, src = read(key, 20, 6, .25)
assert not t["cones"] and [(e["kind"], e["size"]) for e in t["edges"]] == [("chamfer", .25)], t["edges"]
hexa = cq.Workplane().polygon(6, 20 / .8660254).extrude(8)
tool = cq.Workplane("XZ").polyline([(9.5, 0), (13, 0), (13, 2.0)]).close().revolve(360, (0, 0), (0, 1))
s, t, params, src = read(hexa.cut(tool), 20, 8)
assert len(t["cones"]) == 1, t["cones"]

# library parts, and what no direction explains is refused instead of guessed
read(parts.part("ISO 4762 M8x20"), 8, 13, 6)
try:
    retrace.read(cq.Workplane().sphere(10).val())
    raise SystemExit("a ball has no outline")
except retrace.NoTrace:
    pass

# the command: an assembly, equal parts once, a part that cannot be read stays as it came, the original is not touched
d = tempfile.mkdtemp()
a = cq.Assembly(name="m")
a.add(plate, name="PLATE", color=cq.Color(.5, .6, .7))
pin = cq.Workplane().circle(3).extrude(20)
for i, x in enumerate((-30, 30)):
    a.add(pin, name=f"PIN_{i + 1}", loc=cq.Location(cq.Vector(x, 15, 0)))
a.add(cq.Workplane().sphere(5), name="BALL", loc=cq.Location(cq.Vector(0, 0, 30)))
model = native.save(a, os.path.join(d, "unit.cad4ai"))
before = open(os.path.join(model, "manifest.json"), "rb").read()
r = retrace.retrace(model)
by = {p["part"]: p for p in r["parts"]}
assert by["PIN_1"]["n"] == 2 and by["PIN_1"]["off"] < 2e-4 and by["PLATE"]["off"] < 2e-4 and by["BALL"]["off"] is None, r["parts"]
assert "BALL: stays as it came" in "\n".join(retrace.text(r))
p = subprocess.run([sys.executable, "-B", "-c", f"import sys; sys.path.insert(0, {os.path.dirname(HERE)!r}); import runpy; runpy.run_path({r['out']!r}, run_name='__' + 'main' + '__')"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
assert p.returncode == 0, p.stderr[-900:]
from cadtools import core  # noqa: E402
A, B = ({i.name: core.props(i.shape) if hasattr(core, "props") else cq.Shape.cast(i.shape).Volume() for i in core.load(m)} for m in (model, r["model"]))
assert set(A) == set(B) and open(os.path.join(model, "manifest.json"), "rb").read() == before, (A, B)
one = retrace.retrace(model, "PIN_1", os.path.join(d, "pin.py"))
assert len(one["parts"]) == 1 and one["parts"][0]["sizes"] == 2, one
try:
    retrace.retrace(model, "NOBODY")
    raise SystemExit("an unknown part must be said")
except retrace.NoTrace as e:
    assert "PLATE" in str(e)

# a vendor's assembly without names: the screws come from the library, in their place and turned as they were
v = cq.Assembly(name="v")
v.add(cq.Workplane().box(60, 40, 10, centered=(True, True, False)).faces(">Z").workplane(origin=(0, 0, 0)).rarray(40, 20, 2, 2).hole(6.6), name="Part1")
for i, (x, y) in enumerate(((-20, -10), (20, 10))):
    v.add(cq.Workplane(obj=parts.place("ISO 4762 M6x20", at=(x, y, 10), spin=17).val()), name=f"Part{i + 2}")
v.add(cq.Workplane(obj=parts.place("ISO 4017 M8x25", at=(0, 0, 30), up=(1, 0, 0)).val()), name="Part4")
f = os.path.join(d, "vendor.step")
native.write_step(v, f)
r = retrace.retrace(f)
code = open(r["out"], encoding="utf-8").read()
assert [p["part"] for p in r["parts"] if p["library"]] == ["Part2", "Part3", "Part4"], r["parts"]
assert "place('ISO 4762 M6x20', at=(20.0, 10.0, 10.0), up=(0.0, 0.0, 1.0), spin=17.0)" in code and "up=(1.0, 0.0, 0.0)" in code, code[-900:]

# found on the way: every circlip of the library has a gap that goes right through (91 of 112 were closed rings)
for std, table in (("DIN 471", lib_shaft.D471), ("DIN 472", lib_shaft.D472)):
    for size in table:
        w = parts.part(f"{std} {size}")
        v = w.val() if hasattr(w, "val") else w
        assert max(len(f.innerWires()) for f in v.Faces()) == 2, f"{std} {size} is a closed ring"
print("test_retrace: OK")
