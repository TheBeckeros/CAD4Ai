"""Scenario models for the motion speed benchmark: CadQuery assemblies + parts.json with a KNOWN answer.

    python benchmark/motion_speed/scenarios.py [names...] [--force]     # writes models/<name>.cad4ai, .parts.json, .answer.json

Every model is placed by this script, so the right joint is known without running cadtools.motion: hinge stops are
computed in 2D (the moving and the fixed solids are prisms along the hinge axis) by a 0.02 deg sweep of the polygons,
slide travel and press stroke are differences of coordinates. A whole model may be turned, moved and mirrored
(`Place`): the answer is turned with it.

answer.json: {"joints": {name: {"type", "axis", "signed", "origin" (a point on the axis line, revolute), "min", "max",
"tol", "parts" (exact set, optional), "parent", "drive", "wrap", "why"}}}. `why` says where a number comes from.
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
# outside the project: the export hook checks models it sees changed in the background, beside a measurement
MODELS = os.environ.get("CAD4AI_MOTION_BENCH") or os.path.join(os.environ.get("TEMP") or "/tmp", "cad4ai_motion_speed")
# CAD4AI_MOTION_PLUGIN: another checkout of the plugin to measure (an earlier commit as a baseline)
sys.path.insert(0, os.path.join(os.environ.get("CAD4AI_MOTION_PLUGIN") or os.path.dirname(os.path.dirname(HERE)), "viewer"))
import cadquery as cq  # noqa: E402
from cadtools import native  # noqa: E402

TOL_DEG = 0.35      # a hinge search ends within 5/64 deg of the contact; 0.35 also covers the 0.5 mm3 overlap rule


# ---------------------------------------------------------------- 2D contact of polygons turning about a point
def _clip(subject, clip):
    """Sutherland-Hodgman: subject (any simple polygon) clipped by a convex CCW polygon."""
    out = list(subject)
    n = len(clip)
    for i in range(n):
        a, b = clip[i], clip[(i + 1) % n]
        inp, out = out, []
        if not inp:
            break

        def side(p):
            return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        s = inp[-1]
        for e in inp:
            if side(e) >= 0:
                if side(s) < 0:
                    out.append(_cross(s, e, a, b))
                out.append(e)
            elif side(s) >= 0:
                out.append(_cross(s, e, a, b))
            s = e
    return out


def _cross(p, q, a, b):
    x1, y1, x2, y2 = p[0], p[1], q[0], q[1]
    x3, y3, x4, y4 = a[0], a[1], b[0], b[1]
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(d) < 1e-15:
        return q
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


def _area(p):
    return 0.5 * abs(sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))) if len(p) > 2 else 0.0


def rect(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def circle(cx, cy, r, n=96):
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _rot(poly, deg, c):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(c[0] + (x - c[0]) * ca - (y - c[1]) * sa, c[1] + (x - c[0]) * sa + (y - c[1]) * ca) for x, y in poly]


def contact(movers, obstacles, sense, pivot=(0.0, 0.0), top=180.0, step=0.02, eps=1e-3):
    """First angle (deg, 0..top) at which any mover polygon turned by sense*angle about pivot overlaps an obstacle by
    more than eps mm2; top when none. Obstacles must be convex and CCW (a fine sweep: no thin part is skipped)."""
    n = int(round(top / step))
    for k in range(1, n + 1):
        a = k * step
        for m in movers:
            mp = _rot(m, sense * a, pivot)
            for o in obstacles:
                if _area(_clip(mp, o)) > eps:
                    return a - step
    return top


# ---------------------------------------------------------------- placement of a whole model (turned / mirrored)
def _rodrigues(axis, deg):
    k = np.array(axis, float) / np.linalg.norm(axis)
    a = math.radians(deg)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


class Place:
    """x -> R (S x) + t; S mirrors x when mirror. The answer goes through the same map."""

    def __init__(self, axis=(0, 0, 1), deg=0.0, t=(0, 0, 0), mirror=False):
        self.axis, self.deg, self.t, self.mirror = axis, deg, np.array(t, float), mirror
        self.R = _rodrigues(axis, deg)
        self.S = np.diag([-1.0, 1, 1]) if mirror else np.eye(3)

    def p(self, x):
        return [float(v) for v in self.R @ (self.S @ np.array(x, float)) + self.t]

    def d(self, x):
        return [float(v) for v in self.R @ (self.S @ np.array(x, float))]

    def rot_axis(self, x):     # a mirror turns a rotation the other way round
        return [float(v) * (-1 if self.mirror else 1) for v in self.d(x)]

    def loc(self, local=None):
        """cq.Location of a part placed by `local` (a cq.Location in the model's own frame) and then by this map."""
        g = cq.Location(cq.Vector(*self.t), cq.Vector(*self.axis), self.deg)
        return g * local if local is not None else g


class Model:
    def __init__(self, name, place=None):
        self.a = cq.Assembly(name=name)
        self.pl = place or Place()
        self.parts, self.joints = {}, {}

    def add(self, shape, name, local=None):
        s = shape.val() if isinstance(shape, cq.Workplane) else shape
        if isinstance(shape, cq.Workplane) and len(shape.vals()) > 1:
            s = cq.Compound.makeCompound(shape.vals())
        if self.pl.mirror:          # the local placement is applied before the mirror
            if local is not None:
                s = s.moved(local)
                local = None
            s = s.mirror("YZ", (0, 0, 0))
        self.a.add(s, name=name, loc=self.pl.loc(local))

    def revolute(self, name, axis, origin, lo, hi, why, **kw):
        kw.setdefault("signed", True)
        self.joints[name] = dict(type="revolute", axis=self.pl.rot_axis(axis), origin=self.pl.p(origin),
                                 min=lo, max=hi, tol=TOL_DEG, why=why, **kw)

    def prismatic(self, name, axis, lo, hi, tol, why, signed=True, **kw):
        self.joints[name] = dict(type="prismatic", axis=self.pl.d(axis), signed=signed, min=lo, max=hi, tol=tol,
                                 why=why, **kw)

    def save(self, folder=MODELS):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, self.a.name + ".cad4ai")
        os.environ["CAD4AI_SC_SYNC"] = "0"
        native.save(self.a, path)
        with open(os.path.join(folder, self.a.name + ".parts.json"), "w", encoding="utf-8") as fh:
            json.dump({"parts": self.parts}, fh, indent=1)
        with open(os.path.join(folder, self.a.name + ".answer.json"), "w", encoding="utf-8") as fh:
            json.dump({"joints": self.joints}, fh, indent=1)
        return path


# ---------------------------------------------------------------- building blocks
def zbox(x0, x1, y0, y1, z0, z1):
    return cq.Workplane().box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


DOOR_POLYS = {"door": rect(20, 200, 2, 4), "leaf": rect(3, 20, 2, 4), "lock": rect(174, 186, -2, 5)}


def door_unit(m, p="", home=0.0, stop=("box", -40), knob=False, body=True, off=(0, 0, 0), carry_child=False):
    """The door of test_motion (hinge line = Z through `off`, closed along +X at y 2..4, body behind at y > 6),
    with a stop: ("box", x) a 10x20 block at y -120..-100, ("rod", r, deg, radius) a thin round post (deg measured
    clockwise from +X, the way the door opens), None. Returns the opening angle (contact of the door, leaf and lock)."""
    o = cq.Location(cq.Vector(*off))
    m.add(cq.Workplane().circle(2).extrude(100), p + "PIN", o)
    fl = (cq.Workplane().workplane(offset=20).circle(4).circle(2).extrude(20)
          .union(cq.Workplane().workplane(offset=60).circle(4).circle(2).extrude(20))
          .union(zbox(-20, -3, 2, 4, 20, 80)))
    m.add(fl, p + "FRAME_LEAF", o)
    obst = []
    if body:
        m.add(zbox(0, 200, 6, 100, 0, 100), p + "BODY", o)
    if stop and stop[0] == "box":
        m.add(zbox(stop[1], stop[1] + 10, -120, -100, 0, 100), p + "STOP", o)
        obst.append(rect(stop[1], stop[1] + 10, -120, -100))
    elif stop and stop[0] == "rod":
        _, r, deg, rad = stop
        cx, cy = rad * math.cos(math.radians(-deg)), rad * math.sin(math.radians(-deg))
        m.add(cq.Workplane().center(cx, cy).circle(r).extrude(100), p + "STOP_ROD", o)
        obst.append(circle(cx, cy, r))
    lock_bore = cq.Workplane("XZ", origin=(0, 10, 0)).center(180, 50).circle(6).extrude(20)
    door = zbox(20, 200, 2, 4, 0, 100).cut(lock_bore)
    leaf = cq.Workplane().workplane(offset=40).circle(4).circle(2).extrude(20).union(zbox(3, 20, 2, 4, 40, 60))
    lock = cq.Workplane("XZ", origin=(0, 5, 0)).center(180, 50).circle(6).extrude(7)
    rot = cq.Location(cq.Vector(*off)) * cq.Location(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), -home)
    m.add(door, p + "DOOR", rot)
    m.add(leaf, p + "DOOR_LEAF", rot)
    m.add(lock, p + "DOOR_LOCK", rot)
    movers = list(DOOR_POLYS.values())
    if knob:   # a knob on the door's outer face (it sticks out 20 mm towards -y): moves with the door when it swings
        m.add(cq.Workplane("XZ", origin=(0, 2, 0)).center(120, 50).circle(8).extrude(20), p + "KNOB", rot)
        if carry_child:
            movers = movers + [rect(112, 128, -18, 2)]
    return contact(movers, obst, -1.0, top=180.0)


def add_door_answer(m, p, theta, home=0.0, off=(0, 0, 0), why="", extra=()):
    m.parts[p + "DOOR"] = {"motion": {"type": "door", "with": [p + "DOOR_"], **({"home": home} if home else {})}}
    m.revolute(p + "DOOR", (0, 0, -1), off, 0, round(home + min(theta - home, 180 - home), 2) if home else round(theta, 2),
               why or "2D sweep of door, leaf and lock against the stop",
               parts=sorted([p + "DOOR", p + "DOOR_LEAF", p + "DOOR_LOCK", *extra]))


# ---------------------------------------------------------------- scenarios
def door(name, place=None, home=0.0, variant=None):
    m = Model(name, place)
    sx = -40 if variant != "near" else -70          # near: the stop moved within the sweep
    th = door_unit(m, home=home, stop=("box", sx))
    m.add(zbox(3000, 3050, 0, 50, 0, 50) if variant != "far" else zbox(3010, 3060, 0, 50, 0, 50), "FAR_BOX")
    add_door_answer(m, "", th, home)
    return m


def lid_nopin(name, place=None):
    """A plate lid on a block, no knuckle: the hinge is the back-bottom long edge; it swings over the top until it
    meets a block behind. In the (y, z) plane the lid turns about (100, 100), axis -X."""
    m = Model(name, place)
    m.add(zbox(0, 200, 0, 100, 0, 100), "BOX")
    m.add(zbox(0, 200, -10, 0, 100, 130), "FRONT_BAR")
    m.add(zbox(0, 200, 150, 300, 0, 150), "REAR_BLOCK")
    m.add(zbox(0, 200, 0, 100, 100, 105), "LID")
    obst = [rect(0, 100, 0, 100), rect(-10, 0, 100, 130), rect(150, 300, 0, 150)]
    th = contact([rect(0, 100, 100, 105)], obst, -1.0, pivot=(100.0, 100.0))
    m.parts["LID"] = {"motion": "lid"}
    m.revolute("LID", (-1, 0, 0), (0, 100, 100), 0, round(th, 2), "2D sweep of the lid about its back-bottom edge",
               parts=["LID"])
    return m


def slide(name, travel=2000.0, place=None, length=800.0, brackets=30):
    """Gantry carriage (longest along X) on a rail with end stops: + travel 70 %, - travel 30 %. The motion search
    goes 3 x its length at most (top = 3 * msize): length 800 holds 2100 mm."""
    m = Model(name, place)
    lo, hi = -0.3 * travel, 0.7 * travel
    x0 = 0.0
    m.add(zbox(lo - 100, x0 + length + hi + 100, -20, 20, 0, 40), "RAIL")
    m.add(zbox(lo - 100, lo, -100, 100, 40, 100), "STOP_A")
    m.add(zbox(x0 + length + hi, x0 + length + hi + 100, -100, 100, 40, 100), "STOP_B")
    span = (x0 + length + hi + 100) - (lo - 100)
    for k in range(brackets):   # fixed parts along the rail, under it: in reach, never hit
        x = lo - 100 + (k + 0.5) * span / brackets
        m.add(zbox(x - 15, x + 15, -60, 60, -30, 0), f"BRACKET_{k:02d}")
    m.add(zbox(x0, x0 + length, -100, 100, 40, 190), "CARRIAGE")
    m.add(zbox(x0 + 100, x0 + 300, -50, 50, 190, 290), "CARRIAGE_MOTOR")
    m.parts["CARRIAGE"] = {"motion": {"type": "slide", "with": ["CARRIAGE_"]}}
    m.prismatic("CARRIAGE", (1, 0, 0), round(lo, 2), round(hi, 2), max(1.0, length / 40 / 50),
                "stops placed at -30 % / +70 % of the travel", signed=False, parts=["CARRIAGE", "CARRIAGE_MOTOR"])
    return m


def sliding_door(name, width=1380.0, place=None):
    """Lift-and-slide door: a panel taller than wide, so the axis is given (X); it slides from closed (against the
    jamb) to a stop at width - 80."""
    m = Model(name, place)
    h = 2200.0
    m.add(zbox(-200, 2 * width + 200, -60, 60, -40, 0), "TRACK_BOTTOM")
    m.add(zbox(-200, 2 * width + 200, -60, 60, h, h + 40), "TRACK_TOP")
    m.add(zbox(-200, 0, -60, 60, 0, h), "JAMB")
    m.add(zbox(2 * width - 80, 2 * width + 200, -60, 60, 0, h), "STOP_POST")
    m.add(zbox(0, width, -20, 20, 0, h), "HS_PANEL")
    m.add(zbox(width - 60, width - 40, -60, -20, 900, 1300), "HS_PANEL_HANDLE")
    m.parts["HS_PANEL"] = {"motion": {"type": "slide", "axis": "X", "with": ["HS_PANEL_"]}}
    m.prismatic("HS_PANEL", (1, 0, 0), 0.0, round(width - 80, 2), 1.0, "against the jamb at 0, stop post at width - 80",
                signed=False, parts=["HS_PANEL", "HS_PANEL_HANDLE"])
    return m


def drawer_wide(name):
    """A drawer wider than deep (the common case): it slides along Y, out of its cabinet, until its back lip meets the
    cabinet's front rail. The detector takes the longest extent (X) when no axis is given."""
    m = Model(name)
    m.add(zbox(-10, 510, 0, 400, -10, 0), "CAB_FLOOR")
    m.add(zbox(-10, 0, 0, 400, 0, 160), "CAB_LEFT")
    m.add(zbox(500, 510, 0, 400, 0, 160), "CAB_RIGHT")
    m.add(zbox(-10, 510, 400, 410, -10, 160), "CAB_BACK")
    m.add(zbox(-10, 510, 0, 10, 150, 160), "CAB_FRONT_RAIL")
    m.add(zbox(0, 500, 10, 390, 0, 140), "DRAWER")
    m.add(zbox(0, 500, 380, 390, 140, 155), "DRAWER_BACK_LIP")
    m.parts["DRAWER"] = {"motion": {"type": "drawer", "with": ["DRAWER_"]}}
    # out (-Y) until the lip (y 380..390) meets the rail (y 0..10): 370; in: the back wall at 400 is 10 away
    m.prismatic("DRAWER", (0, -1, 0), -10.0, 370.0, 1.0, "lip vs front rail; drawer back vs cabinet back",
                signed=False, parts=["DRAWER", "DRAWER_BACK_LIP"])
    return m


def press(name, place=None, freeform=False):
    """Cap R10.5 on a shank R10 (left out), housing ring R11..15, stop ring R10.2..11 at z 0..6.5 under the cap
    (z 8..12): stroke 1.5. A freeform cap has a lofted top above z 12."""
    m = Model(name, place)
    m.add(zbox(-60, 60, -60, 60, -10, 0), "DESK")
    m.add(cq.Workplane().circle(15).circle(11).extrude(12), "BTN_HOUSING")
    m.add(cq.Workplane().circle(10).extrude(8), "BTN_SHANK")
    m.add(cq.Workplane().circle(11).circle(10.2).extrude(6.5), "BTN_STOP_RING")
    cap = cq.Workplane().workplane(offset=8).circle(10.5).extrude(4)
    if freeform:
        top = (cq.Workplane().workplane(offset=12).circle(10.5).workplane(offset=2.5)
               .spline([(-9, 0), (0, 6), (9, 0), (0, -7)], periodic=True).close()
               .workplane(offset=1.5).ellipse(5, 3).loft(combine=True))
        cap = cap.union(top)
    m.add(cap, "BTN_CAP")
    m.parts["BTN_CAP"] = {"motion": "press"}
    m.prismatic("BTN_CAP", (0, 0, -1), 0, 1.5, 0.05, "cap bottom z 8 to stop ring top z 6.5")
    return m


def knob(name, drive=False):
    m = Model(name)
    m.add(zbox(-100, 300, -100, 100, -10, 0), "DESK")
    m.add(cq.Workplane().circle(4).extrude(30).translate((-50, 0, -10)), "SHAFT")
    hub = cq.Workplane().circle(20).circle(4).extrude(15)
    grip = cq.Workplane().center(14, 0).circle(3).extrude(15).translate((0, 0, 15))
    m.add(cq.Workplane().add(cq.Compound.makeCompound([hub.val(), grip.val()])), "KNOB", cq.Location(cq.Vector(-50, 0, 0)))
    m.parts["KNOB"] = {"motion": "knob"}
    m.revolute("KNOB", (0, 0, 1), (-50, 0, 0), -180, 180, "a knob turns round and round", wrap=not drive,
               parts=["KNOB#1", "KNOB#2"], signed=False)
    if drive:   # the knob drives a slide by a ratio: it keeps its limits (no wrap)
        m.add(zbox(20, 280, -15, 15, 0, 10), "SL_RAIL")
        m.add(zbox(10, 20, -30, 30, 10, 40), "SL_STOP_A")
        m.add(zbox(270, 280, -30, 30, 10, 40), "SL_STOP_B")
        m.add(zbox(100, 160, -25, 25, 10, 35), "SLIDER")
        m.parts["SLIDER"] = {"motion": {"type": "slide", "drive": {"part": "KNOB", "ratio": 0.5}}}
        m.prismatic("SLIDER", (1, 0, 0), -80.0, 110.0, 0.5, "stops at x 20 and 270", signed=False,
                    drive={"joint": "KNOB", "ratio": 0.5})
    return m


def nested(name):
    """A knob on a door ("on": the door): the knob is the door's child. It sticks out of the door's face, so the
    door stops when the knob hits the stop, not the door leaf (the child moves with its parent)."""
    m = Model(name)
    th = door_unit(m, knob=True, carry_child=True)
    add_door_answer(m, "", th, why="2D sweep of door, leaf, lock AND the knob riding on it")
    m.parts["KNOB"] = {"motion": {"type": "knob", "on": "DOOR"}}
    m.revolute("KNOB", (0, -1, 0), (120, 0, 50), -180, 180, "knob axis = its cylinder", parent="DOOR", signed=False,
               parts=["KNOB"])
    return m


def crank(name):
    def cyl(r, x0, x1, z):
        return cq.Workplane("YZ", origin=(x0, 0, z)).circle(r).extrude(x1 - x0)
    m = Model(name)
    rod_len = 80
    m.add(cyl(10, -40, -8, 0).union(cyl(32, -12, -8, 0)).union(cyl(8, -8, 8, 20)), "CRANK")
    zw = 20 + rod_len
    rod = (cyl(14, -6, 6, 20).union(cyl(9, -6, 6, zw)).union(cq.Workplane().box(8, 8, rod_len).translate((0, 0, 20 + rod_len / 2)))
           .cut(cyl(8.02, -9, 9, 20)).cut(cyl(5.02, -9, 9, zw)))
    m.add(rod, "ROD")
    m.add(cq.Workplane("XY", origin=(0, 0, zw - 8)).circle(20).extrude(30).cut(cq.Workplane().box(14, 60, 40).translate((0, 0, zw - 5)))
          .cut(cyl(5.01, -30, 30, zw)), "PISTON")
    m.add(cyl(5, -18, 18, zw), "GUDGEON")
    m.parts = {"CRANK": {"motion": {"type": "crank", "rod": "ROD", "slider": "PISTON"}},
               "PISTON": {"subassembly": "P"}, "GUDGEON": {"subassembly": "P"}}
    m.revolute("CRANK", (1, 0, 0), (0, 0, 0), 0, 360, "crank main axis", wrap=True, signed=False)
    m.prismatic("PISTON", (0, 0, 1), 0.0, 0.0, 0.01, "stroke 2 r = 40 (checked as max - min)", parts=["GUDGEON", "PISTON"],
                stroke=40.0)
    m.revolute("ROD", (1, 0, 0), (0, 0, zw), -29.0, 29.0, "rod swing 2 asin(r/l)", parent="PISTON", signed=False,
               parts=["ROD"])
    m.joints["ROD"]["tol"] = 0.1
    m.joints["ROD"]["min"] = -round(2 * math.degrees(math.asin(20 / 80)), 2)
    m.joints["ROD"]["max"] = round(2 * math.degrees(math.asin(20 / 80)), 2)
    return m


def freeform_door(name):
    """A wavy door: a 2 mm band about a spline, extruded 100 mm (B-spline faces, slow booleans), on the test door's
    pin and leaf; body behind at y > 14, a round post in front."""
    m = Model(name)
    m.add(cq.Workplane().circle(2).extrude(100), "PIN")
    fl = (cq.Workplane().workplane(offset=20).circle(4).circle(2).extrude(20)
          .union(cq.Workplane().workplane(offset=60).circle(4).circle(2).extrude(20))
          .union(zbox(-20, -3, 2, 4, 20, 80)))
    m.add(fl, "FRAME_LEAF")
    m.add(zbox(0, 200, 14, 100, 0, 100), "BODY")
    cx, cy, r = 150 * math.cos(math.radians(-70)), 150 * math.sin(math.radians(-70)), 6
    m.add(cq.Workplane().center(cx, cy).circle(r).extrude(100), "POST")
    xs = [20, 60, 100, 140, 180, 200]
    ys = [3, 7, 2, 9, 5, 3]
    up = [(x, y + 1) for x, y in zip(xs, ys)]
    dn = [(x, y - 1) for x, y in zip(xs, ys)][::-1]
    edges = [cq.Edge.makeSpline([cq.Vector(*p) for p in up]), cq.Edge.makeLine(cq.Vector(*up[-1]), cq.Vector(*dn[0])),
             cq.Edge.makeSpline([cq.Vector(*p) for p in dn]), cq.Edge.makeLine(cq.Vector(*dn[-1]), cq.Vector(*up[0]))]
    door = cq.Workplane().add(cq.Solid.extrudeLinear(cq.Wire.assembleEdges(edges), [], cq.Vector(0, 0, 100)))
    m.add(door, "DOOR")
    leaf = cq.Workplane().workplane(offset=40).circle(4).circle(2).extrude(20).union(zbox(3, 20, 2, 4, 40, 60))
    m.add(leaf, "DOOR_LEAF")
    # the 2D outline: the same edges, each sampled finely in its own (head to tail) direction
    pts = []
    for e in edges:
        for t in np.linspace(0, 1, 200, endpoint=False):
            v = e.positionAt(t)
            pts.append((v.x, v.y))
    th = contact([pts, rect(3, 20, 2, 4)], [circle(cx, cy, r)], -1.0)
    m.parts["DOOR"] = {"motion": {"type": "door", "with": ["DOOR_"]}}
    m.revolute("DOOR", (0, 0, -1), (0, 0, 0), 0, round(th, 2), "2D sweep of the spline section against the post",
               parts=["DOOR", "DOOR_LEAF"])
    return m


def many_doors(name, n=100):
    m = Model(name)
    th = None
    for k in range(n):
        p = f"U{k:03d}_"
        off = ((k % 10) * 600.0, (k // 10) * 600.0, 0.0)
        th = door_unit(m, p, off=off)
        add_door_answer(m, p, th, off=off)
    return m


def thin_obstacle(name):
    """A 1 mm rod in the door's way, where a 5 deg step jumps over it: the door stops at the rod (the 2D sweep),
    not at 180 deg."""
    m = Model(name)
    th = door_unit(m, stop=("rod", 0.5, 42.5, 150.0))
    add_door_answer(m, "", th, why="2D sweep (0.02 deg) against a 1 mm rod at 42.5 deg, radius 150")
    return m


def big(name, n_fixed=3000, variant=None):
    """~3000 fixed bricks (a far field, and a layer above the doors inside their reach) + 3 doors, a slide, 2 buttons.
    far: one far brick moves; near: the first door's stop moves within its sweep (its answer changes)."""
    m = Model(name)
    for k in range(3):
        p = f"D{k}_"
        off = (k * 700.0, 0.0, 0.0)
        sx = -70 if (variant == "near" and k == 0) else -40
        th = door_unit(m, p, stop=("box", sx), off=off)
        add_door_answer(m, p, th, off=off)
    # a layer of bricks at z 200..240 over the doors (in their reach, never hit), then a far field of bricks
    k = 0
    for ix in range(-2, 22):
        for iy in range(-3, 3):
            x, y = ix * 100.0, iy * 100.0
            m.add(zbox(x, x + 40, y, y + 40, 200, 240), f"BRICK_N{k:04d}")
            k += 1
    nf = n_fixed - k
    side = int(math.ceil(nf ** (1 / 3)))
    c = 0
    for ix in range(side):
        for iy in range(side):
            for iz in range(side):
                if c >= nf:
                    break
                x, y, z = 4000 + ix * 100.0, 2000 + iy * 100.0, iz * 100.0
                if variant == "far" and c == nf - 1:
                    x += 10
                m.add(zbox(x, x + 40, y, y + 40, z, z + 40), f"BRICK_F{c:04d}")
                c += 1
    return _big_rest(m, np.array((0.0, -2000.0, 0.0)))


def _big_rest(m, dx):
    """The slide (travel 1000) and two buttons of the big model, moved by dx (part of the same assembly)."""
    def merge(sub, pre, shift):
        for ch in sub.a.children:
            m.a.add(ch.obj, name=pre + ch.name, loc=cq.Location(cq.Vector(*shift)) * ch.loc)
        for nm, sp in sub.parts.items():
            m.parts[pre + nm] = json.loads(json.dumps(sp).replace('"' + nm, '"' + pre + nm))
        for nm, j in sub.joints.items():
            j = dict(j)
            if "parts" in j:
                j["parts"] = sorted(pre + n for n in j["parts"])
            m.joints[pre + nm] = j
    merge(slide("big_slide", travel=1000.0, length=400.0, brackets=10), "S_", dx)
    for b in range(2):
        merge(press(f"big_btn{b}"), f"B{b}_", (dx[0] + 1500 + 200 * b, dx[1], 0))
    return m


SCENARIOS = {
    "door_z": lambda v=None: door("door_z", variant=v),
    "door_x": lambda v=None: door("door_x", Place((0, 1, 0), 90)),
    "door_tilt": lambda v=None: door("door_tilt", Place((1, 1, 0.3), 37, (500, -300, 200))),
    "door_mirror": lambda v=None: door("door_mirror", Place((1, 1, 0.3), 37, (500, -300, 200), mirror=True)),
    "door_home60": lambda v=None: door("door_home60", home=60.0),
    "door_home60_tilt": lambda v=None: door("door_home60_tilt", Place((0.2, -1, 0.5), 113, (-50, 80, 10)), home=60.0),
    "lid_nopin": lambda v=None: lid_nopin("lid_nopin"),
    "lid_nopin_tilt": lambda v=None: lid_nopin("lid_nopin_tilt", Place((0, 0, 1), 30, (100, 0, 0))),
    "slide_1m": lambda v=None: slide("slide_1m", 1000.0),
    "slide_2m": lambda v=None: slide("slide_2m", 2000.0),
    "slide_3m": lambda v=None: slide("slide_3m", 3000.0, length=1100.0),
    "slide_2m_tilt": lambda v=None: slide("slide_2m_tilt", 2000.0, Place((0.3, 0.4, 1), 25, (40, -70, 300))),
    "sliding_door_hs": lambda v=None: sliding_door("sliding_door_hs"),
    "drawer_wide": lambda v=None: drawer_wide("drawer_wide"),
    "press": lambda v=None: press("press"),
    "press_tilt": lambda v=None: press("press_tilt", Place((1, 0, 0), 90, (0, 50, 0))),
    "press_freeform": lambda v=None: press("press_freeform", freeform=True),
    "knob": lambda v=None: knob("knob"),
    "knob_drive": lambda v=None: knob("knob_drive", drive=True),
    "nested": lambda v=None: nested("nested"),
    "crank": lambda v=None: crank("crank"),
    "freeform_door": lambda v=None: freeform_door("freeform_door"),
    "thin_obstacle": lambda v=None: thin_obstacle("thin_obstacle"),
    "many_doors": lambda v=None: many_doors("many_doors", 100),
    "big": lambda v=None: big("big", 3000, variant=v),
}
CHANGES = {"door_z", "big"}   # the runner also times a far and a near local change of these


def build(name, variant=None, force=False):
    """Write the scenario model (variant None / "far" / "near") unless it is already there; returns its path."""
    path = os.path.join(MODELS, name + ".cad4ai")
    mark = os.path.join(MODELS, name + ".variant")
    cur = open(mark).read() if os.path.isfile(mark) else None
    if not force and os.path.isdir(path) and os.path.isfile(os.path.join(MODELS, name + ".answer.json")) \
            and cur == str(variant):
        return path
    SCENARIOS[name](variant).save()
    with open(mark, "w") as fh:
        fh.write(str(variant))
    return path


if __name__ == "__main__":
    import time
    names = [a for a in sys.argv[1:] if not a.startswith("--")] or list(SCENARIOS)
    for n in names:
        t = time.perf_counter()
        build(n, force="--force" in sys.argv)
        print(f"{n}: {time.perf_counter() - t:.1f} s", flush=True)
