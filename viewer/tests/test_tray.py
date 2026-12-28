"""Folded boxes (cadtools/tray.py): the shape is one sheet of constant thickness, and the blank worked out by the formulas is the one the finished shape
unfolds to (cadtools/unfold.py follows the skin and knows nothing of tray.py)."""
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import collide, core, make, native, tray, unfold  # noqa: E402


def main():
    for k, bends in (({}, 4), ({"lip": 15}, 8), ({"walls": ("front", "back")}, 2), ({"walls": ("front", "back", "left"), "lip": 14}, 6), ({"lips": {"front": 15}}, 5), ({"t": 2, "material": "AlMg3", "lip": 20}, 8)):
        b = tray.Tray(220, 140, 60, **k)
        s = b.shape()
        assert s.val().isValid() and len(s.solids().vals()) == 1 and not b.why, (k, b.why)
        bb = core.bbox(s.val().wrapped)
        assert max(abs(x - y) for x, y in zip(bb, (0, 0, 0, 220, 140, 60))) < .01, (k, bb)                                    # the outside sizes that were asked for
        u = unfold.unfold(s.solids().val().wrapped, b.material)
        assert len(u["bends"]) == bends and abs(u["t"] - b.t) < .01, (k, len(u["bends"]), u["t"])
        assert max(abs(x - y) for x, y in zip(sorted(u["size"]), sorted(b.blank()))) < .05, (k, u["size"], b.blank())
    # openings stay on their wall, seen from outside: 60 from the left end of the back wall is x = 300 - 60
    b = tray.Tray(300, 200, 90, t=1.5, lip=15)
    b.hole("back", 60, 45, 22.5).window("front", 150, 45, 80, 40).vents("left", 100, 45, 120, 50).hole("floor", 40, 40, 6)
    s = b.shape()
    assert not b.why, b.why
    inside = lambda x, y, z: s.solids().val().isInside(cq.Vector(x, y, z), 1e-4)  # noqa: E731
    assert not inside(240, 199.2, 45) and inside(60, 199.2, 45) and not inside(150, .7, 45) and inside(150, .7, 70) and inside(299.3, 100, 45), "each hole in its own wall"
    assert 15 < b.open_mm2 / 100 < 30 and "vents" in b.text(), b.open_mm2
    # a cover goes over it with play all round
    c = tray.lid(b, 20)
    a = cq.Assembly(name="t")
    a.add(s, name="BOX")
    a.add(tray.place(b, c), name="LID")
    d = tempfile.mkdtemp()
    m = native.save(a, os.path.join(d, "t.cad4ai"))
    with open(os.path.join(d, "t.parts.json"), "w", encoding="utf-8") as f:
        f.write('{"parts": {"BOX": {"material": "DC01"}, "LID": {"material": "DC01"}}}')
    r = collide.check(m)
    assert not r["collisions"] and "BOX | LID" in r["touching"], r
    p = {x["part"]: x for x in make.check(m)["parts"]}
    assert p["BOX"]["process"] == "bend" and p["BOX"]["ok"] and p["LID"]["process"] == "bend", p
    # what the brake cannot do is said
    assert any("die needs" in x for x in tray.Tray(200, 100, 4, t=2).why) and any("punch does not come out" in x for x in tray.Tray(200, 60, 50, t=1, lip=20).why)
    assert any("goes oval" in x for x in tray.Tray(200, 100, 50, t=1.5).hole("front", 50, 5, 6).why)
    try:
        tray.Tray(200, 100, 50, walls=("front", "back")).hole("left", 50, 25, 6)
        raise SystemExit("a hole in a wall that is not there")
    except ValueError as e:
        assert "no wall left" in str(e)
    print("test_tray: OK")


if __name__ == "__main__":
    main()
