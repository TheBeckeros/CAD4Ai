"""A thread is known by the part, not by an "M8" in its name: a shoulder screw, a bearing lock nut, a sensor's nut, a sheet metal
screw, a heat-set insert and a marked hole of an own part overlap by their thread ring and are no collision (audit
2026-12-25: all six were reported). A screw through solid material stays a collision.
Run: python tests/test_own_threads.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai-thr-")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
import cadtools  # noqa: E402,F401
import cadquery as cq  # noqa: E402
from cadtools import collide  # noqa: E402
from cadtools.parts import cut, drill, place  # noqa: E402

bad, tmp = [], tempfile.mkdtemp(prefix="thr-")


def block(t=30):
    return cq.Workplane().box(60, 60, t, centered=(True, True, False)).translate((0, 0, -t))


def rod(d, h):
    return cq.Workplane().circle(d / 2).extrude(h)


def check(name, parts, clash):
    a = cq.Assembly()
    std = {}
    for n, w in parts.items():
        a.add(w, name=n)
        if getattr(w, "_cad4ai_std", None):
            std[n] = w._cad4ai_std
    m = os.path.join(tmp, name + ".cad4ai")
    a.export(m)
    with open(os.path.join(tmp, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": std}, f)
    got = [(c["a"], c["b"], c["overlap_mm3"]) for c in collide.check(m, parallel=False)["collisions"]]
    if bool(got) != clash:
        bad.append(f"{name}: expected {'a collision' if clash else 'none'}, got {got}")


seat = drill(drill(block(60), (0, 0, 0), 10, 40), (0, 0, -40), 6.8, 20, P=1.25)
check("shoulder", {"PLATE": seat, "PIVOT": place("ISO 7379 10x40")}, False)
check("km", {"SHAFT": rod(20, 40), "LOCK": place("KM4", at=(0, 0, 10))}, False)
check("sensor", {"EYE": place("SENSOR M12x60"), "RING": place("SNUT M12x1", at=(0, 0, 20))}, False)
check("own", {"ROD": rod(16, 40), "BLOCK": drill(cq.Workplane().box(40, 40, 20), (0, 0, 10), 14, P=2)}, False)
check("sheet", {"PANEL": drill(block(3), (0, 0, 0), 3.2), "FIX": place("ISO 7049 ST4.2x16")}, False)
check("insert", {"PRINT": drill(block(), (0, 0, 0), 4.0, 8), "BUSH": place("insert M3", at=(0, 0, -5.7))}, False)
check("stud", {"CAST": cut(block(), "DIN 938 M10x40", "tap"), "STUD": place("DIN 938 M10x40")}, False)
check("no_hole", {"PLATE": block(60), "PIVOT": place("ISO 7379 10x40")}, True)
check("small_hole", {"PLATE": drill(block(), (0, 0, 0), 4), "SCR": place("ISO 4762 M8x20")}, True)
check("two_rods", {"ROD": rod(16, 40), "ROD_B": rod(16, 40).translate((3, 0, 0))}, True)

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK threads are known by the part")
