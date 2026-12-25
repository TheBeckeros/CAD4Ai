"""A thread mark belongs to its hole: it survives a chamfer, a later cut and a placement, and a plain hole of the same size in
another part gets none (audit 2026-12-25: a chamfered M8 hole lost its thread in the viewer, a plain 6.8 hole got one).
Run: python tests/test_thread_marks.py"""
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai-marks-")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
import cadtools  # noqa: E402,F401
import cadquery as cq  # noqa: E402
from cadtools import threads  # noqa: E402
from cadtools.parts import cut, drill, place  # noqa: E402

bad = []


def n(w):
    return sorted((round(x[4].Radius(), 2), x[5]) for x in threads.find(w.val()))


def want(what, w, count, r=3.4, P=1.25):
    got = n(w)
    if len(got) != count or any(g != (r, P) for g in got):
        bad.append(f"{what}: expected {count} thread face(s) r{r} P{P}, got {got}")


def block():
    return cq.Workplane().box(60, 60, 30, centered=(True, True, False)).translate((0, 0, -30))


edge = cq.selectors.NearestToPointSelector((3.4, 0, 0))
t = cut(block(), "ISO 4762 M8x25", "tap")
want("tapped", t, 1)
want("chamfered", t.edges(edge).chamfer(0.5), 1)
want("chamfered after a move", t.rotate((0, 0, 0), (1, 0, 0), 90).edges(cq.selectors.NearestToPointSelector((3.4, 0, 0))).chamfer(0.5), 1)
want("cut across", t.cut(cq.Workplane().box(60, 60, 4).translate((0, 0, -8))), 2)
want("moved and cut", t.translate((5, 0, 0)).cut(cq.Workplane().box(60, 60, 4).translate((0, 0, -8))), 2)
want("bored out", t.cut(cq.Workplane().circle(5).extrude(-30)), 0)
want("second hole", drill(t, (20, 0, 0), 5.0, 12), 1)
want("plain hole of the same size", drill(block(), (0, 0, 0), 6.8, t and 27.5), 0)
want("plain hole, then chamfered", drill(block(), (0, 0, 0), 6.8, 27.5).edges(edge).chamfer(0.5), 0)
want("tapped by drill(P)", drill(block(), (0, 0, 0), 6.8, 20, P=1.25), 1)
# (a partly threaded screw needs cut(.., clean=False): cleaning joins the thread with the plain shank of the same diameter)
off = cq.Workplane().box(20, 20, 20).translate((0, 0, -40))
want("a screw shortened", place("ISO 4762 M8x40").cut(off, clean=False), 1, r=4.0)
want("a fully threaded screw shortened", place("ISO 4017 M8x40").cut(off, clean=False), 1, r=4.0)

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK thread marks stay with their hole")
