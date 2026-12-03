"""python viewer/tests/test_prim.py : cadtools.prim (the machine helpers that were fz_common.py / lp_common.py):
frames, one prototype per key, the Builder's parts.json records, tapped holes with thread marks, one boolean for
many tools, revolve, prism, T-slot tool, hole tables M3..M20."""
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ.setdefault("CAD4AI_HOME", tempfile.mkdtemp(prefix="cad4ai_prim_"))
from cadtools import prim as P  # noqa: E402

loc = P.frame((10, 0, 0), (0, 1, 0), (1, 0, 0))            # local X = world Y, local Z = world X
p = loc * P.move((0, 0, 5))
t = p.toTuple()[0]
assert all(abs(a - b) < 1e-9 for a, b in zip(t, (15, 0, 0))), t
assert abs(sum(c * c for c in P.perp((0, 0, 1))) - 1) < 1e-12 and P.unit((0, 0, 0)) == (0.0, 0.0, 0.0)

calls = []
a1 = P.proto("k", lambda: calls.append(1) or object())
assert P.proto("k", lambda: calls.append(1) or object()) is a1 and len(calls) == 1

b = P.Builder("m")
b.add("PLATE", P.box(0, 100, 0, 50, 0, 10), color="alu", sub="Frame", typ="custom", mat="EN AW-6082")
n = b.std("ISO 4762 M5x16", at=(20, 25, 10), up=(0, 0, 1), sub="Frame")
assert n == "ISO4762M5x16_01" and b.info[n] == {"type": "fastener", "subassembly": "Frame", "standard": "ISO 4762 M5x16"}
assert b.std("ISO 4762 M5x16", at=(60, 25, 10)) == "ISO4762M5x16_02"
try:
    b.add("PLATE", P.box(0, 1, 0, 1, 0, 1))
    raise AssertionError("duplicate name accepted")
except ValueError:
    pass
assert P.std_type("6204") == "bearing" and P.std_type("DIN 3760 20x35x7") == "seal" and P.std_type("ISO 4032 M5") == "fastener"

assert set(P.TAP) == set(P._M) and "M20" in P.CB and P.TAP["M5"] == 4.2 and P.CLR["M5"] == 5.5
tapped = P.hole_tools([(20, 25, 10)], P.TAP["M5"], 8, (0, 0, -1))
plain = P.hole_tools([(60, 25, 10)], P.CLR["M5"], 10, (0, 0, -1), cb_d=P.CB["M5"][0], cb_h=P.CB["M5"][1])
assert getattr(tapped[0], "_thread", False) and len(plain) == 2

# a tapped hole is one smooth face marked with its pitch; a library part's marks belong to it only
import cadquery as cq  # noqa: E402
from cadtools import digest, parts as PT, std as SD, threads as TH  # noqa: E402
for q in (PT.cut(P.box(0, 40, 0, 40, 0, 10), "ISO 4762 M6x16", "tap", at=(20, 20, 10)),
          PT.drill(P.box(0, 40, 0, 40, 0, 10), (20, 20, 10), 5.0, P=1.0)):
    found = TH.find(q.val().rotate(cq.Vector(0, 0, 0), cq.Vector(1, 1, 0), 33))     # found again after a move
    assert [x[-1] for x in found] == [1.0], found
    holes, _, _ = digest.holes_and_shafts(q.val().wrapped, None)
    assert len(holes) == 1 and holes[0]["through"] and abs(holes[0]["len"] - 10) < 1e-3, holes
TH.MARKS.clear()
for code, pitches in (("ISO 4762 M8x50", [1.25]), ("ISO 4032 M8", [1.25]), ("DIN 938 M10x40", [1.5, 1.5]), ("ISO 8734 8x40", []),
                      ("BF12", []), ("HGH20CA", [0.8] * 4), ("HGW25CB", []), ("NEMA17 x48", [0.5] * 4), ("KM4", [1.0]),
                      ("ISO 4766 M5x8", None), ("SNUT M12x1", [1.0]), ("DIN 71752 M8", [1.25]), ("insert M3", [0.5])):
    got = [x[-1] for s in SD.part(code).vals() for x in TH.find(s)]
    assert got == pitches if pitches is not None else got, (code, got)
d = cq.Workplane("XY").circle(4).extrude(28)                                        # a plain pin of the same diameter
assert not TH.find(d.val())
h = TH.dump(SD.part("ISO 4762 M8x50").val())                                        # a cached part brings its marks back
TH.SCOPED.clear()
TH.load(h)
assert [x[-1] for x in TH.find(SD.part("ISO 4762 M8x50").val())] == [1.25]
body = P.cut_all(P.box(0, 100, 0, 50, 0, 10), tapped + plain)
v0 = 100 * 50 * 10
assert v0 - body.val().Volume() > math.pi * 2.1 ** 2 * 8 * 0.8          # the holes are cut
assert P.cut_all(P.box(0, 1, 0, 1, 0, 1), []).val().Volume() > 0.99

ring = P.revolve_z([(5, 0), (10, 0), (10, 20), (5, 20)])
assert abs(ring.Volume() - math.pi * (100 - 25) * 20) < 1.0
pr = P.prism([(0, 0), (10, 0), (0, 10)], (0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), 5)
assert abs(pr.Volume() - 250) < 1e-6
ts = P.tslot_tool((1, 0, 0), 50, (0, 0, 0), (0, 0, -1), (0, 1, 0))
assert ts.isValid() and ts.Volume() > 0
print("test_prim ok")
