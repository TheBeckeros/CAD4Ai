"""A pivot in one call (parts.pin_joint): stock pin, washer and split pin that fit each other in every direction, a hole that turns,
and a check that says when the keeper of a pin is missing - in words about a pin, not about a screw (cadtools/joints.py)."""
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import collide, core, joints, native  # noqa: E402
from cadtools.parts import pin_joint  # noqa: E402

for d, grip in ((4, 9), (6, 19.8), (8, 30), (10, 40), (20, 60)):
    for up in ((0, 0, 1), (0, -1, 0), (1, 0, 0), (.6, 0, .8)):
        for spin in (0, 35):
            j = pin_joint(d, grip, at=(3, -4, 5), up=up, spin=spin)
            pin, washer, split = (j.parts[k][1].val() for k in ("PIN", "WASHER", "SPLIT"))
            for a, b in ((pin, washer), (pin, split), (washer, split)):
                v = a.intersect(b).Volume()
                assert v < 1e-3, (d, grip, up, spin, v)
            assert 0 <= j.info["float"] < 6, j.info
            hole = j.cut(cq.Workplane("XY").box(200, 200, 200))
            assert hole.val().intersect(pin).Volume() < pin.Volume() * .75, "the shank runs free in its hole"
try:
    pin_joint(7, 10)
    raise SystemExit("7 mm is no stock pin")
except ValueError as e:
    assert "ISO 2341" in str(e)

d = tempfile.mkdtemp()


def lever(keeper, name="PIN_A"):
    a = cq.Assembly(name="m")
    j = pin_joint(6, 12, at=(0, 0, 12))
    for i, z in enumerate((0, 4, 8)):
        a.add(j.cut(cq.Workplane().box(40, 16, 4, centered=(True, True, False)).translate((0, 0, z))), name=f"PLATE_{i}")
    for role, (code, w) in j.parts.items():
        if keeper or role == "PIN":
            a.add(w, name=name if role == "PIN" else f"KEEP_{role}")
    return native.save(a, os.path.join(d, f"m{keeper}.cad4ai"))


kept, loose = lever(True), lever(False)
assert not [c for c in collide.check(kept)["collisions"]], collide.check(kept)["collisions"]
assert not [i for i in joints.reach(core.load(kept))[0]], joints.reach(core.load(kept))
r = joints.reach(core.load(loose))[0]
assert len(r) == 1 and "split pin" in r[0]["why"] and "thread" not in r[0]["why"], r
print("test_pin_joint: OK")
