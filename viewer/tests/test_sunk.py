"""A counterbore or countersink fits the screw in it (cadtools/sunk.py, 3.43): seats cut with the library's own tools are never
reported, for every screw family and size; a narrow, shallow, wrongly angled or missing seat is.
Run: python tests/test_sunk.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai-sunk-")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
import cadquery as cq  # noqa: E402
import cadtools  # noqa: E402,F401
from cadtools import core, famreg, native, standard, std, sunk  # noqa: E402
from cadtools.parts import cut, place  # noqa: E402

bad = []
UP = (0.6, 0, 0.8)      # not along an axis: the world box of a head is no measure here


def inst(name, shape, info=None):
    return core.Inst(name, shape.val().wrapped if hasattr(shape, "val") else shape, name, info or {}, "", name)


def solid(w):
    return cq.Workplane(obj=max(w.solids().vals(), key=lambda s: s.Volume()))


def seat(code, plate, at=(0, 0, 0), up=(0, 0, 1), anchor=None):
    scr = place(code, at=at, up=up, anchor=anchor)
    return sunk.findings([inst("PLATE", solid(plate)), inst("SCREW", solid(scr), {"type": "fastener", "standard": code})])


# every family and size in the seat its own tool cuts
n = 0
famreg.load()
for f in famreg.FAMILIES.values():
    if not f.path.startswith("Šrouby/"):
        continue
    kind = next((k for k in ("cbore", "csk") if k in (f.tools or {})), None)
    if not kind:
        continue
    for row in (f.rows[0], f.rows[len(f.rows) // 2], f.rows[-1]):
        size = str(row[0])
        d = float(size.replace("ST", "").replace("M", "").split("x")[0])
        code = f"{f.id} {size}x{max(10, round(4 * d))}"
        try:
            _, dims = famreg.lookup(code)
        except (ValueError, KeyError):
            continue
        if not dims or not dims.get("k"):
            continue
        anchor = "flush" if kind == "cbore" else None
        R, T = 4 * d + 10, 3 * d + 5
        plate = place(cq.Workplane().circle(R).extrude(-T), at=(5, 7, 9), up=UP)
        plate = cut(plate, code, kind, at=(5, 7, 9), up=UP, anchor=anchor)
        r = seat(code, plate, (5, 7, 9), UP, anchor)
        n += 1
        if r:
            bad.append(f"{code} in its own {kind}: {r[0]['text']}")
if n < 30:
    bad.append(f"only {n} library seats tried")


def plate(*cuts):
    p = cq.Workplane().box(60, 60, 20).translate((0, 0, -10))      # its top is Z = 0
    for c in cuts:
        p = p.cut(c)
    return p


def bore(d, z0, z1):
    return cq.Workplane().workplane(offset=z0).circle(d / 2).extrude(z1 - z0)


def cone(d, angle):
    import math
    return cq.Workplane(obj=cq.Solid.makeCone(d / 2, 0, d / 2 / math.tan(math.radians(angle / 2)), cq.Vector(0, 0, 0), cq.Vector(0, 0, -1)))


HOLE, S6, C6 = bore(6.6, -20, 0), "ISO 4762 M6x30", "ISO 10642 M6x30"
cases = [   # what, screw, seat height, cutters, word of the finding (None: right)
    ("head stands out", S6, -4, [HOLE, bore(11, -4, 0)], "2 mm out"),
    ("no room for the knurled head", S6, -6.8, [HOLE, bore(10, -6.8, 0)], "too narrow"),
    ("flush to the hair", S6, -6, [HOLE, bore(11, -6, 0)], None),
    ("a spot face", S6, -1, [HOLE, bore(14, -1, 0)], None),
    ("on the surface", S6, 0, [HOLE], None),
    ("in a big pocket", S6, -4, [HOLE, bore(40, -4, 0)], None),
    ("a washer under the head", S6, -8.4, [HOLE, bore(13, -10, 0)], None),
    ("a hexagon head stands out", "ISO 4017 M8x30", -4, [bore(9, -20, 0), bore(24, -4, 0)], "mm out"),
    ("a flat head over a countersink", S6, 0, [HOLE, cone(13.4, 90)], "no seat"),
    ("a chamfered hole", S6, 0, [HOLE, cone(7.6, 90)], None),
    ("a countersink of 120°", C6, 0, [HOLE, cone(13.8, 120)], "120°"),
    ("a countersink too small", C6, 1.2, [HOLE, cone(11, 90)], "1.2 mm out"),
    ("a countersink that fits", C6, 0, [HOLE, cone(13.8, 90)], None),
]
for what, code, z, cuts, word in cases:
    r = seat(code, plate(*cuts), (0, 0, z))
    if bool(r) != bool(word) or (word and word not in r[0]["text"]):
        bad.append(f"{what}: expected {word!r}, got {[x['text'] for x in r]}")

# a second plate continues the counterbore: the head ends in it
both = [inst("LOW", solid(plate(HOLE, bore(11, -4, 0)))), inst("HIGH", solid(cq.Workplane().box(60, 60, 5).translate((0, 0, 2.5)).cut(bore(11, 0, 5)))),
        inst("S", solid(place(S6, at=(0, 0, -4))), {"standard": S6})]
if sunk.findings(both):
    bad.append(f"a counterbore through two plates: {sunk.findings(both)[0]['text']}")

# through the whole check, once for several screws; a custom_reason settles it
d = tempfile.mkdtemp(prefix="sunk-")
a = cq.Assembly()
p = cq.Workplane().box(120, 60, 20).translate((0, 0, -10))
for x in (-30, 30):
    p = p.cut(HOLE.translate((x, 0, 0))).cut(bore(11, -4, 0).translate((x, 0, 0)))
    a.add(place(S6, at=(x, 0, -4)), name=f"SCR_{x}")
a.add(p, name="PLATE")
m = native.save(a, os.path.join(d, "sunk.cad4ai"))
info = {"SCR_": {"type": "fastener", "standard": S6}}
for reason, want in ((None, 1), ("the heads are a stop on purpose", 0)):
    with open(os.path.join(d, "sunk.parts.json"), "w", encoding="utf-8") as fh:
        json.dump({"parts": {**info, **({"PLATE": {"custom_reason": reason}} if reason else {})}}, fh)
    core._LOADED.clear()
    r = [x for x in standard.check(m)["findings"] if x["kind"] == "screw seat"]
    if len(r) != want or (want and ("1 more" not in r[0]["text"] or r[0]["part"] != "PLATE")):
        bad.append(f"standard.check with reason {reason!r}: {r}")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print(f"OK {n} library seats and {len(cases) + 1} hand-made ones")
