"""stand: tipping against hand calculation, a drawer that throws its cabinet over. Run: python tests/test_stand.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import core, native, stand  # noqa: E402

D = tempfile.mkdtemp()


def model(name, parts, joints=None, mat="S235"):
    a = cq.Assembly(name=name)
    for n, s in parts:
        a.add(s, name=n)
    m = native.save(a, os.path.join(D, name + ".cad4ai"))
    with open(os.path.join(D, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": {n: {"material": mat} for n, _ in parts}}, f)
    if joints:
        with open(os.path.join(D, name + ".motion.json"), "w", encoding="utf-8") as f:
            json.dump({"joints": joints}, f)
    return m


def box(x, y, z, at=(0, 0, 0)):
    return cq.Workplane("XY").box(x, y, z, centered=(True, True, False)).translate(at)


def near(a, b, tol=.03):
    assert abs(a - b) <= tol * abs(b) + .01, (a, b)


def main():
    rho = core.density_of("S235")
    # a block 100 x 200 x 400 off the origin: half the short side against half the height
    r = stand.check(model("block", [("BLOCK", box(100, 200, 400, (500, 0, 70)))]))
    kg = 100 * 200 * 400 * rho / 1e6
    h = r["home"]
    near(r["mass_kg"], kg), near(h["tilt"], 14.04), near(h["push_N"], kg * 9.81 * 50 / 400)
    assert h["margin"] == 50 and h["over"] in ("+X", "-X") and h["weight_kg"] is None and not r["assumed"], h

    # a table: a plate 600 square on a foot 200 square; a weight on the overhang of 200 mm tips it at mass * 100 / 200
    r = stand.check(model("table", [("FOOT", box(200, 200, 20)), ("POST", box(40, 40, 700, (0, 0, 20))), ("TOP", box(600, 600, 20, (0, 0, 720)))]))
    near(r["home"]["least_kg"], r["mass_kg"] * 100 / 200)
    assert any("kg on the edge" in x for x in stand.text(r))

    # a cabinet with a heavy drawer: in it stands, out it falls towards +X, and only that is worth a word after an export
    slide = [{"name": "SLIDE", "type": "prismatic", "parts": ["DRAWER"], "axis": [1, 0, 0], "min": 0, "max": 380, "home": 0}]
    parts = [("BODY", box(400, 400, 500).cut(box(390, 390, 480, (5, 0, 10)))), ("DRAWER", box(380, 380, 150, (0, 0, 320)))]
    m = model("cabinet", parts, slide)
    r = stand.check(m)
    assert r["home"]["margin"] > 0 and r["poses"][0]["at"] == 380 and r["poses"][0]["margin"] < 0 and r["poses"][0]["over"] == "+X", r
    assert len(stand.fault(m)) == 1 and "FALLS over to +X" in stand.fault(m)[0]
    # the same with a door on a hinge: worst somewhere on its way, mass moved by the joint and put back
    door = [{"name": "DOOR", "type": "revolute", "parts": ["LEAF"], "origin": [200, -200, 0], "axis": [0, 0, 1], "min": -90, "max": 0}]
    r = stand.check(model("door", [("BODY", box(400, 400, 500)), ("LEAF", box(20, 400, 500, (210, 0, 0)))], door))
    assert r["poses"][0]["margin"] > 0 and stand.fault(os.path.join(D, "door.cad4ai")) == []

    # a full drawer weighs more: the load moves with it
    light = model("light", [("BODY", box(400, 400, 500)), ("DRAWER", box(380, 380, 10, (0, 0, 500)))], slide)
    assert stand.check(light)["poses"][0]["margin"] > 0 > stand.check(light, {"DRAWER": 900.0})["poses"][0]["margin"]
    # a ball stands on a point, no numbers
    assert "point or a line" in stand.text(stand.check(model("ball", [("B", cq.Workplane().sphere(20))])))[0]
    print("test_stand: ok")


if __name__ == "__main__":
    main()
