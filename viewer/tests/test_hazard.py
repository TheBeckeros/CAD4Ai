"""hazard: a gap that a motion closes on a finger or a hand, and gaps that are none. Run: python tests/test_hazard.py"""
import json
import math
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
import numpy as np  # noqa: E402
from cadtools import hazard, native  # noqa: E402

B = lambda x, y, z, at=(0, 0, 0): cq.Workplane().box(x, y, z).translate(at)  # noqa: E731


def model(parts, joint, info=None):
    d, a = tempfile.mkdtemp(), cq.Assembly(name="m")
    for n, w in parts.items():
        a.add(w, name=n)
    p = native.save(a, os.path.join(d, "m.cad4ai"))
    with open(os.path.join(d, "m.motion.json"), "w", encoding="utf-8") as f:
        json.dump({"joints": [{"name": "J", "origin": [0, 0, 0], "home": 0, **joint}]}, f)
    if info:
        with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
            json.dump({"parts": info}, f)
    return hazard.check(p)["traps"]


def press(opens, closes, **info):
    """A plate coming down on a table from `opens` to `closes`."""
    return model({"TABLE": B(200, 200, 20, (0, 0, -10)), "RAM": B(80, 80, 20, (0, 0, opens + 10))},
                 {"type": "prismatic", "parts": ["RAM"], "axis": [0, 0, -1], "min": 0, "max": opens - closes}, {"RAM": info} if info else None)


def test_press():
    t = press(40, 2, driven=True)
    assert [x["what"] for x in t] == ["finger"] and t[0]["closes"] < 6 and t[0]["by"] == "TABLE" and t[0]["driven"], t
    assert "crushed" in hazard.text({"traps": t})[0] and "pinched" in hazard.text({"traps": press(40, 2)})[0]
    assert {x["what"] for x in press(150, 5)} == {"hand"}              # a finger is caught there too: said once
    assert {x["what"] for x in press(60, 30)} == {"hand"}          # wide enough for a finger to the end, not for the hand
    assert press(8, 1) == []                         # nothing gets in
    assert press(5, 0.5) == []


def test_shut_in():
    """The same ram inside a closed housing: nobody gets there."""
    box = B(140, 140, 120, (0, 0, 30)).cut(B(100, 100, 100, (0, 0, 40 - 5)))
    t = model({"HOUSING": box, "RAM": B(80, 80, 20, (0, 0, 40))}, {"type": "prismatic", "parts": ["RAM"], "axis": [0, 0, -1], "min": 0, "max": 40})
    assert t == [], t


def test_lid():
    """A lid that shuts on its box pinches at the rim; one that only turns away from everything does not."""
    box = B(200, 150, 80, (100, 0, -40)).cut(B(180, 130, 80, (100, 0, -30)))
    t = model({"BOX": box, "LID": B(200, 150, 6, (100, 0, 3))}, {"type": "revolute", "parts": ["LID"], "axis": [0, -1, 0], "min": 0, "max": 80})
    assert t and t[0]["part"] == "LID" and t[0]["by"] == "BOX", t
    t = model({"POST": B(10, 10, 60, (-8, 0, -90)), "ARM": B(200, 20, 20, (100, 0, 0))}, {"type": "revolute", "parts": ["ARM"], "axis": [0, -1, 0], "min": 0, "max": 40})
    assert t == [], t


def test_linkage():
    """A part that moves by its own joint is no obstacle, and a crank with its rod is not judged."""
    d, a = tempfile.mkdtemp(), cq.Assembly(name="m")
    for n, w in {"RAM": B(80, 80, 20, (0, 0, 50)), "SLED": B(200, 200, 20, (0, 0, -10)), "BASE": B(10, 10, 10, (900, 0, 0))}.items():
        a.add(w, name=n)
    p = native.save(a, os.path.join(d, "m.cad4ai"))
    j = [{"name": "R", "type": "prismatic", "parts": ["RAM"], "axis": [0, 0, -1], "origin": [0, 0, 0], "min": 0, "max": 38},
         {"name": "S", "type": "prismatic", "parts": ["SLED"], "axis": [1, 0, 0], "origin": [0, 0, 0], "min": 0, "max": 50, "drive": {"crank": {"pin": [0, 0, 25]}, "joint": "R"}}]
    with open(os.path.join(d, "m.motion.json"), "w", encoding="utf-8") as f:
        json.dump({"joints": j}, f)
    r = hazard.check(p)
    assert r["traps"] == [] and r["not_judged"] == ["R", "S"] and "not judged" in hazard.text(r)[0], r


def test_crank():
    """Crank, rod and slider move together: the slider comes down on the frame and catches; the moving parts are no trap for themselves by standing still."""
    sl = np.eye(4)
    c = {"center": [0, 0, 0], "axis": [1, 0, 0], "pin": [0, 0, 30], "wrist": [0, 0, 130], "slide": [0, 0, 1]}
    for v in (0, 60, 180, 290):
        sl, rod = hazard._crank(c, v)
        pin = np.array([0, -30 * math.sin(math.radians(v)), 30 * math.cos(math.radians(v))])
        assert np.allclose((rod @ [0, 0, 30, 1])[:3], pin) and np.allclose((rod @ [0, 0, 130, 1])[:3], (sl @ [0, 0, 130, 1])[:3]), v
    assert abs(sl[2, 3]) < 60 and np.allclose(hazard._crank(c, 180)[0][:3, 3], [0, 0, -60])
    parts = {"CRANK": cq.Workplane("YZ").circle(12).extrude(10).union(B(10, 14, 40, (5, 0, 15))), "ROD": B(8, 12, 100, (16, 0, 80)), "SLIDER": B(40, 40, 20, (16, 0, 140)),
             "FRAME": B(60, 120, 10, (16, 0, 62)).cut(B(70, 74, 10, (16, 0, 62)))}
    j = [{"name": "CRANK", "type": "revolute", "parts": ["CRANK"], "axis": [1, 0, 0], "origin": [0, 0, 0], "min": 0, "max": 360, "driven": True},
         {"name": "SLIDER", "type": "prismatic", "parts": ["SLIDER"], "axis": [0, 0, 1], "origin": [0, 0, 0], "min": -60, "max": 0, "drive": {"joint": "CRANK", "crank": c, "out": "slider"}},
         {"name": "ROD", "type": "revolute", "parts": ["ROD"], "axis": [1, 0, 0], "origin": [0, 0, 130], "min": -20, "max": 20, "drive": {"joint": "CRANK", "crank": c, "out": "rod"}}]
    wide = {**parts, "SLIDER": B(40, 110, 20, (16, 0, 140))}        # as wide as the frame: it comes down on it to 3 mm
    for p, caught in ((parts, False), (wide, True)):
        d, a = tempfile.mkdtemp(), cq.Assembly(name="m")
        for n, w in p.items():
            a.add(w, name=n)
        m = native.save(a, os.path.join(d, "m.cad4ai"))
        with open(os.path.join(d, "m.motion.json"), "w", encoding="utf-8") as f:
            json.dump({"joints": j}, f)
        r = hazard.check(m)
        on = [x for x in r["traps"] if {x["part"], x["by"]} == {"SLIDER", "FRAME"}]
        assert r["not_judged"] == [] and bool(on) == caught, r
        assert not caught or on[0]["driven"] and on[0]["closes"] < 12, on


def test_a_wheel_is_no_jaw():
    """A toothed wheel turning beside a post sweeps no gap shut; a peg that sticks out of it does."""
    import math
    wheel = cq.Workplane().circle(40).extrude(15)
    for k in range(20):
        a = 2 * math.pi * k / 20
        wheel = wheel.cut(cq.Workplane(origin=(41 * math.cos(a), 41 * math.sin(a), 0)).circle(3).extrude(15))
    post = cq.Workplane().box(20, 200, 60).translate((75, 0, 10))
    joint = [{"name": "W", "type": "revolute", "parts": ["WHEEL"], "origin": [0, 0, 0], "axis": [0, 0, 1], "min": -180, "max": 180}]
    peg = wheel.union(cq.Workplane().box(60, 14, 15).translate((30, 0, 7)))
    got = []
    for w in (wheel, peg):
        d = tempfile.mkdtemp()
        a = cq.Assembly(name="w")
        a.add(w, name="WHEEL")
        a.add(post, name="POST")
        m = native.save(a, os.path.join(d, "w.cad4ai"))
        with open(os.path.join(d, "w.motion.json"), "w", encoding="utf-8") as f:
            json.dump({"joints": joint}, f)
        got.append(len(hazard.check(m)["traps"]))
    assert got[0] == 0 and got[1] > 0, got


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
