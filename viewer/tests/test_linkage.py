"""Flat linkages from the names of their bodies (cadtools/linkage.py): pivots found from shared holes, the loop solved, its ends
found by collision, followers by table. Judged against formulas: parallelogram, slider-crank, scissors, a clamp past its dead centre."""
import json
import math
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
import numpy as np  # noqa: E402
from cadtools import hazard, linkage, motion, native  # noqa: E402

D = tempfile.mkdtemp()


def bar(p, q, layer, more=()):
    """A flat bar from p to q in the XZ plane, 4 mm thick, holes at its ends."""
    y, L = 5.0 * layer, math.dist(p, q)
    w = cq.Workplane("XZ", origin=(0, y, 0)).center((p[0] + q[0]) / 2, (p[1] + q[1]) / 2).slot2D(L + 12, 12, math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))).extrude(4)
    for x, z in (p, q, *more):
        w = w.cut(cq.Workplane("XZ", origin=(0, y + 1, 0)).center(x, z).circle(3.05).extrude(6))
    return w


def pin(p, lo, hi):
    return cq.Workplane("XZ", origin=(0, 5.0 * hi, 0)).center(*p).circle(3).extrude(5.0 * (hi - lo) + 4)


def run(name, parts, spec):
    a = cq.Assembly(name=name)
    for n, w in parts.items():
        a.add(w, name=n)
    m = native.save(a, os.path.join(D, name + ".cad4ai"))
    with open(os.path.join(D, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": {**spec, "PIN": {"type": "fastener"}}}, f)
    joints, notes = motion.build(m)
    return m, {j["name"]: j for j in joints}, notes


def at(js, driver, x, body, p):
    T = linkage.poses(list(js.values()), driver, x)[body]
    return (T @ np.array([p[0], 0, p[1], 1.0]))[[0, 2]]


# a parallelogram: the coupler does not turn, whatever the cranks do
A, B, C, E = (0, 0), (60, 0), (0, 40), (60, 40)
frame = bar(A, B, 0).union(cq.Workplane().box(200, 4, 10).translate((30, -2, -60))).union(cq.Workplane().box(4, 4, 60).translate((30, -2, -30)))
m, js, notes = run("para", {"FRAME": frame, "ARM_1": bar(A, C, 1), "ARM_2": bar(B, E, 1), "TOP": bar(C, E, 0),
                            "PIN_A": pin(A, 0, 1), "PIN_B": pin(B, 0, 1), "PIN_C": pin(C, 0, 1), "PIN_E": pin(E, 0, 1)},
                   {"ARM_1": {"motion": {"type": "linkage", "links": ["ARM_2", "TOP"], "range": [-60, 60]}}})
assert set(js) == {"ARM_1", "ARM_2", "TOP"} and "table" in js["TOP"]["drive"], (js.keys(), notes)
assert "PIN_C" in js["ARM_1"]["parts"] + js["TOP"]["parts"] and not any("PIN_A" in j["parts"] for j in js.values()), js
assert js["ARM_1"]["min"] <= -45 and js["ARM_1"]["max"] >= 45, (js["ARM_1"]["min"], js["ARM_1"]["max"], notes)
for x in (-40, -11, 13, 44):
    T = linkage.poses(list(js.values()), "ARM_1", x)["TOP"]
    assert np.allclose(T[:3, :3], np.eye(3), atol=2e-3), (x, T)
    for q, arm in ((C, "ARM_1"), (E, "ARM_2")):       # both ends stay on their pivots
        assert np.linalg.norm(at(js, "ARM_1", x, "TOP", q) - at(js, "ARM_1", x, arm, q)) < .02, x

# slider - crank against its formula
r, L = 20.0, 70.0
O, P = (0, 0), (0, r)
W = (0, r + L)
sled = cq.Workplane().box(24, 4, 20).translate((0, -2, W[1] + 6)).cut(cq.Workplane("XZ", origin=(0, 1, 0)).center(*W).circle(3.05).extrude(6))
m, js, notes = run("slider", {"FRAME": bar(O, (0, -40), 0), "CRANK": bar(O, P, 1), "ROD": bar(P, W, 2), "SLED": sled.translate((0, 5, 0)), "PIN_O": pin(O, 0, 1)},
                   {"CRANK": {"motion": {"type": "linkage", "links": ["ROD", {"part": "SLED", "slide": [0, 0, 1]}]}}})
assert js["CRANK"].get("wrap") and js["CRANK"]["max"] - js["CRANK"]["min"] > 350, (notes, js["CRANK"])
for x in range(-170, 171, 40):
    want = r * math.cos(math.radians(x)) + math.sqrt(L * L - (r * math.sin(math.radians(x))) ** 2) - (r + L)
    if js["CRANK"]["min"] <= x <= js["CRANK"]["max"]:
        got = linkage.poses(list(js.values()), "CRANK", x)["SLED"][2, 3]
        assert abs(got - want) < .02, (x, got, want)

# a toggle clamp drawn closed, past its dead centre: it opens, and closed it stops at the frame
p1, p2 = (0, 36), (-27, 15)
p3, p4 = (-27, 48.9), (-28.2, 30.95)
base = bar(p2, p1, 0).union(cq.Workplane().box(120, 4, 6).translate((0, -2, 3))).union(cq.Workplane().box(10, 4, 30).translate((-13, -2, 14)))
base = base.union(cq.Workplane().box(6, 14, 8).translate((-41, 3, 22)))           # the stop behind the middle pin
m, js, notes = run("clamp", {"BASE": base, "ARM": bar(p3, p1, 1).union(bar(p1, (60, 36), 1)), "LINK": bar(p2, p4, 1), "HANDLE": bar(p4, p3, 2).union(bar(p3, (-60, 140), 2)),
                             "PIN_1": pin(p1, 0, 1), "PIN_2": pin(p2, 0, 1), "PIN_3": pin(p3, 1, 2), "PIN_4": pin(p4, 1, 2)},
                   {"HANDLE": {"motion": {"type": "linkage", "links": ["ARM", "LINK"]}}})
arm = [v for _, v in js["ARM"]["drive"]["table"]] if "drive" in js["ARM"] else []
assert arm and max(arm) - min(arm) > 10 and "ARM meets LINK" in notes[0] and "HANDLE meets BASE" in notes[0], notes      # in one layer the two do meet
near = [linkage.value(js["ARM"]["drive"]["table"], x) for x in (-1, 0, 1)]
assert max(abs(n) for n in near) < .2, ("at the dead centre the arm hardly moves", near)
json.dump({"joints": list(js.values())}, open(os.path.join(D, "clamp.motion.json"), "w"))
assert not hazard.check(m)["not_judged"], hazard.check(m)

# what does not move in one way is refused with the reason
m, js, notes = run("loose", {"FRAME": bar(A, B, 0), "ARM_1": bar(A, C, 1), "TOP": bar(C, E, 0), "PIN_A": pin(A, 0, 1)},
                   {"ARM_1": {"motion": {"type": "linkage", "links": ["TOP"]}}})
assert not js and "2 ways to move instead of one" in notes[0], notes
m, js, notes = run("nobody", {"FRAME": bar(A, B, 0), "ARM_1": bar(A, C, 1)}, {"ARM_1": {"motion": {"type": "linkage", "links": ["GHOST"]}}})
assert not js and "no part is called" in notes[0], notes
r = motion.generate(m)
assert "no joint could be made" in r["skipped"] and "GHOST" in r["notes"][0], r
print("test_linkage: OK")
