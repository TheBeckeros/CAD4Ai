"""python viewer/tests/test_false_alarms.py : split shells, pressed bushes, dowels across a parting, a pin in two bosses of
one part and a piston in its bore are correct designs; the same checks still flag the real fault next to each."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai_fa_")
import cadquery as cq  # noqa: E402
from cadtools import attach, joints, native, retain  # noqa: E402

tmp = tempfile.mkdtemp()


def cx(r, a, b, y=0, z=0):
    return cq.Workplane("YZ", origin=(a, y, z)).circle(r).extrude(b - a)


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def model(name, parts, info, motion=None):
    a = cq.Assembly(name="m")
    for n, w in parts.items():
        a.add(w, name=n)
    p = native.save(a, os.path.join(tmp, name + ".cad4ai"))
    with open(os.path.join(tmp, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": info}, f)
    if motion:
        with open(os.path.join(tmp, name + ".motion.json"), "w", encoding="utf-8") as f:
            json.dump({"joints": motion}, f)
    return p


BRG, PIN = {"type": "bearing"}, {"type": "fastener", "standard": "ISO 8734 6x16"}

# bearing shells on a pin between two webs: halves go on from the side, a full ring cannot
shaft = cx(10, -10, 10).union(cx(30, -20, -10)).union(cx(30, 10, 20))
ring = cx(12, -9.9, 9.9).cut(cx(10, -20, 20))
up, low = ring.intersect(box(-30, 30, -30, 30, 0, 30)), ring.intersect(box(-30, 30, -30, 30, -30, 0))
r = retain.retain(model("half", {"SHAFT": shaft, "SH_U": up, "SH_L": low}, {"SH_U": BRG, "SH_L": BRG}))
assert not [i for i in r["issues"] if i["kind"] == "mount"], r
r = retain.retain(model("ring", {"SHAFT": shaft, "FULLRING": ring}, {"FULLRING": BRG}))
assert [i for i in r["issues"] if i["kind"] == "mount"], r

# plain bush: same size as its bore = pressed in; with play = loose
eye = cx(15, -10, 10).cut(cx(9.5, -20, 20))
for rb, loose in ((9.5, False), (9.45, True)):
    bush = cx(rb, -10, 10).cut(cx(8, -20, 20))
    r = retain.retain(model(f"bush{loose}", {"EYE": eye, "POUZDRO": bush}, {"POUZDRO": BRG}))
    assert bool([i for i in r["issues"] if i["kind"] == "loose"]) == loose, (rb, r)

# dowel in two halves = fine; in a closed pocket of one half = never comes out
hole = cx(3, -8.5, 8.5)
left, right = box(-20, 0, -15, 15, -15, 15).cut(hole), box(0, 20, -15, 15, -15, 15).cut(hole)
acc = attach.access(model("dowel", {"L": left, "R": right, "KOLIK_6x16": cx(3, -8, 8)}, {"KOLIK_6x16": PIN}))
assert acc["design"] == 0, acc
one = box(-20, 20, -15, 15, -15, 15).cut(hole)
acc = attach.access(model("buried", {"B": one, "KOLIK_6x16": cx(3, -8, 8)}, {"KOLIK_6x16": PIN}))
assert acc["design"] == 1, acc
# a pin shut in by one half alone, the other half only touching it, is still a fault
cage = box(-20, 8.6, -15, 15, -15, 15).cut(hole).union(box(8.5, 20, -15, 15, -15, 0))
acc = attach.access(model("cage", {"B": cage, "C": box(8.5, 20, -15, 15, 0, 15), "KOLIK_6x16": cx(3, -8, 8)},
                          {"KOLIK_6x16": PIN}))
assert acc["design"] == 1, acc

# pin through two bosses of one part with the rod between them; one boss only is single shear
hinge = [{"name": "ROD", "type": "revolute", "parts": ["ROD"], "origin": [0, 0, 0], "axis": [1, 0, 0], "min": -20, "max": 20}]
rod = cx(10, -9, 9).union(box(-5, 5, -5, 5, -40, 0)).cut(cx(5, -20, 20))
for name, w, bad in (("two", box(-25, 25, -15, 15, -12, 20).cut(box(-10, 10, -30, 30, -30, 12)), False),
                     ("one", box(10, 25, -15, 15, -12, 20), True)):
    p = model("pin" + name, {"FORK": w.cut(cx(5, -40, 40)), "ROD": rod, "PIN": cx(5, -24, 24)}, {}, hinge)
    res = joints.check(p)
    assert bool([i for i in res["issues"] if i["check"] == "shear"]) == bad, (name, res)

# piston and ring sliding in their bore = a guide; a plate bolted flat on the moving part is not
slide = [{"name": "PISTON", "type": "prismatic", "parts": ["PISTON"], "origin": [0, 0, 0], "axis": [1, 0, 0], "min": -5, "max": 5}]
cyl = cx(30, -30, 30).cut(cx(20, -40, 40))
at = attach.attach(model("bore", {"CYL": cyl, "PISTON": cx(20, -10, 10)}, {}, slide))
assert not at["cross"] and not at["misgroup"], at
at = attach.attach(model("plate", {"PLATE": box(10, 15, -30, 30, -30, 30), "PISTON": cx(20, -10, 10)}, {}, slide))
assert at["cross"] or at["misgroup"], at

# a hinge on a pin with a head, washer and split pin (pin_joint): the pin is the interface of the joint, and it comes out once the split pin is out
from cadtools.parts import pin_joint  # noqa: E402
j = pin_joint(6, grip=20, at=(-10, 0, 0), up=(-1, 0, 0), play=0.1)
fork = j.cut(box(-10, 10, -10, 10, -40, 10).cut(box(-5, 5, -30, 30, -20, 30)))
arm = j.cut(box(-4.9, 4.9, -8, 8, -8, 60))
parts, info = {"FORK": fork, "ARM": arm}, {}
for role, (code, w) in j.parts.items():
    parts[role], info[role] = w, {"standard": code, "type": "fastener"}
turn = [{"name": "ARM", "type": "revolute", "parts": ["ARM"], "origin": [0, 0, 0], "axis": [1, 0, 0], "min": -20, "max": 20}]
p = model("split", parts, info, turn)
at, acc = attach.attach(p), attach.access(p)
assert not at["cross"] and not at["misgroup"], at
assert acc["design"] == 0, acc
turn[0]["origin"] = [0, 0, 30]                               # the same pin beside the axis does hold the arm
at = attach.attach(model("beside", parts, info, turn))
assert at["cross"], at

# a washer between a plate and its nut comes off after the nut, also a nut of two solids (a nylon ring)
from cadtools.parts import place  # noqa: E402
w = {"PLATE": box(-20, 20, -20, 20, -10, 0).cut(cq.Workplane().circle(3.3).extrude(-10)), "S_M6x30": place("ISO 4017 M6x30", (0, 0, 0), (0, 0, 1)),
     "WASHER": place("ISO 7089 M6", (0, 0, -10), (0, 0, -1)), "NUT_M6": place("ISO 7040 M6", (0, 0, -11.6), (0, 0, -1))}
acc = attach.access(model("washer", w, {"S_M6x30": {"type": "fastener", "standard": "ISO 4017 M6x30"}, "WASHER": {"type": "fastener", "standard": "ISO 7089 M6"},
                                        "NUT_M6": {"type": "fastener", "standard": "ISO 7040 M6"}}))
assert acc["design"] == 0, acc
# library gears in mesh are a moving interface; a shaft with a cone is no dowel pin, nor is a d14 shaft a bad 12 mm one
from cadtools import standard  # noqa: E402
from cadtools.lib_gears import gear_pair  # noqa: E402
g = gear_pair(2, 18, 45, 10, 8, 8)
j = [{"name": n, "type": "revolute", "parts": [n], "origin": [x, 0, 0], "axis": [0, 0, 1], "min": 0, "max": 90} for n, x in (("G1", 0), ("G2", g["a"]))]
at = attach.attach(model("gears", {"G1": g["gear1"], "G2": g["gear2"]}, {"G1": {"standard": "GEAR m2 z18 b10 d8"}, "G2": {"standard": "GEAR m2 z45 b10 d8"}}, j))
assert not at["cross"] and not at["misgroup"], at
shade = cq.Workplane().circle(5).extrude(30).union(cq.Workplane("XZ").polyline([(0, -70), (60, -70), (14, 0), (0, 0)]).close().revolve(360, (0, 0, 0), (0, 1, 0)))
r = standard.check(model("pins", {"SHADE": shade, "SHAFT": cq.Workplane(origin=(200, 0, 0)).circle(7).extrude(70), "PIN": cq.Workplane(origin=(300, 0, 0)).circle(3).extrude(30)}, {}))
assert [x["part"] for x in r["findings"]] == ["PIN"], r["findings"]
print("OK")
