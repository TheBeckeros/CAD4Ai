"""Automatic motion: <model>.motion.json generated from one word per part in <model>.parts.json.

    "parts": {"BTN_CAP_": {"motion": "press"},              # buttons: the CAP strokes into the panel
              "KNOB":  {"motion": "rotate"},                # knobs, wheels: spin about their own axis
              "LID":   {"motion": "hinge"},                 # door / lid: swing until it hits something
              "DRAWER":{"motion": "slide"},                 # drawer, carriage: free travel along a rail
              "DOOR":  {"motion": {"type": "door", "home": 80, "with": ["DOOR_"]}},
              "WHEEL": {"motion": {"type": "rotate", "range": [-90, 90], "on": "ARM"}},
              "BALL":  {"motion": "free"}}                   # loose part, not held at all: drag and turn it freely

Kinds: press|button, rotate|knob|wheel|spin, hinge|door|lid|lever, slide|drawer|rail, free|loose, crank, linkage.
linkage = any flat closed loop (toggle clamp, scissors, a lid on two arms): the moving bodies are named, the pivots found (linkage.py).
crank = a linkage crank - rod - slider: {"type": "crank", "rod": "ROD", "slider": "PISTON"} on the crank's key. The
pins, the rod length and the slide axis come from the cylinders the three parts share; parts of the same
subassembly (or "with", "rod_with", "slider_with") move along. The viewer solves the linkage while any of the three
is dragged. No animations are written unless parts.json has "animations": true at the top level.
Fasteners (screws, nuts, rivets, pins) never get a joint of their own when the key reaches them only as a name
prefix: they move with what they hold ("with" / subassembly) or stay put.
Optional dict keys (override what is detected): axis ("X", "-Z" or [x,y,z]), origin [x,y,z], range [min,max]
(used as is, no collision search), max (furthest opening / travel to search), travel (mm, press),
home (joint value of the STEP pose, e.g. a door exported 80 deg open), with [names or name prefixes] (parts
carried along: hinge leaf, screws, lock, seal...), ignore [names or prefixes] (fixed parts left out of the
collision search), pin (name prefix of the fixed pin / axle that gives the axis), on (part that carries it),
drive {"part": name, "ratio": r}, group (animation name).

One joint per STEP instance: all its solids (name#1, name#2 ...) move together on the axis of the largest one.
A fixed part fitted into a bore of exactly one moving part (pin, bushing, bearing, screw) is carried with it by
itself (note "inferred"); "with" on the part's own entry counts for every motion type, a crank's rod and slider
included; unknown motion keys and a "with" nobody reads are reported.
Parts are also carried when their parts.json "subassembly" equals the moving part's (unless that subassembly
holds half the model or more, i.e. it is the whole machine). Flexible parts (cables, straps) never stop a motion.

Everything else is computed from the geometry on this PC:
- hinge axis: the line where a cylinder of the moving group (knuckle bore, pin) is coaxial with a cylinder of a
  fixed part nearby (pin, axle, frame-side knuckle); several pins on one line and pin-like names win, so a lock
  or screw hole does not. The part's own largest cylinder is only the fallback. Fixed parts on that axis that
  touch the group (pin, frame leaf) are hinge hardware and are left out of the collision search.
- press: the moving part should be the cap (the bit the finger pushes), not the whole switch. A fixed coaxial
  shank or plunger the cap sits on is left out of the collision search; the rest (bezel, housing) stops it.
- limits: the group is stepped from home in both directions until it collides with the rest (exact boolean,
  home overlaps such as a shaft fit are subtracted). A rotate (knob, wheel) turns round and round ("wrap") unless it
  drives another joint by a ratio.
- speed: a joint whose geometry within reach did not change since the last build comes from a cache; a cold build
  shares its joints with worker processes (CAD4AI_MOTION_WORKERS).
The result is keyed to the STEP version, so a rebuild (Claude's export or the user's Parameters tab)
regenerates it without any AI step. A hand-written motion.json (without "generated") is never overwritten.
"""
import hashlib
import json
import math
import os
import re
import time

import numpy as np

from . import core

# seconds one joint's free-travel search may take: every step is an exact boolean, and on freeform parts (a mouse
# key with a spline top, a ribbed wheel) one boolean takes seconds - the export hook hung for over 10 minutes.
# Past the budget the search keeps what it found so far and says so.
JOINT_BUDGET = float(os.environ.get("CAD4AI_MOTION_BUDGET", "60"))


class _Timeout(Exception):
    pass

KINDS = {"press": "press", "button": "press", "push": "press",
         "rotate": "rotate", "knob": "rotate", "wheel": "rotate", "spin": "rotate", "dial": "rotate",
         "hinge": "hinge", "door": "hinge", "lid": "hinge", "lever": "hinge", "flap": "hinge",
         "slide": "slide", "drawer": "slide", "rail": "slide", "slider": "slide", "prismatic": "slide", "linear": "slide", "revolute": "hinge",
         "free": "free", "loose": "free", "crank": "crank", "linkage": "linkage"}
AX = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1), "-X": (-1, 0, 0), "-Y": (0, -1, 0), "-Z": (0, 0, -1)}
TOL = 0.5  # mm3 of new overlap that counts as a collision
PIN_WORD = re.compile(r"pin|cep|čep|axle|shaft|hinge|pant|osa|osick|osičk|pivot|knuckle|bolzen|achse", re.I)


def motion_file(step):
    return core.side_base(step) + ".motion.json"


def _base(name):
    return name.split("#", 1)[0]


def _hit(name, pats):
    """name (or its STEP instance base) equals one of pats or starts with it (parts.json key style)."""
    b = _base(name)
    return any(b == p or name == p or b.startswith(p) for p in pats)


def _key_for(info, name):
    """The parts.json key that applies to a STEP instance name (exact, else longest prefix)."""
    if name in info:
        return name
    best = None
    for k in info:
        if name.startswith(k) and (best is None or len(k) > len(best)):
            best = k
    return best


def specs(step):
    """[(solids of one STEP instance, spec dict, parts.json key)] for parts that carry a "motion" key."""
    info = core.parts_info(step)
    groups = {}
    _LOOSE[step] = {}
    for i in core.load(step):
        m = (i.info or {}).get("motion")
        if not m:
            continue
        if isinstance(m, str):
            m = {"type": m}
        key = _key_for(info, i.owner)
        # "axis", "range"... written next to "motion" instead of inside it: read them, and say so (U2)
        loose = {k: v for k, v in (i.info or {}).items() if k in LOOSE_KEYS and k not in m}
        if loose:
            m = dict(m, **loose)
            _LOOSE[step][key] = sorted(loose)
        kind = KINDS.get(str(m.get("type", "")).lower())
        if kind and i.type == "fastener" and key not in (i.owner, _base(i.owner)):
            continue  # "KNOB" must not spin the KNOB_SCREW_M3 that holds it
        if kind:
            g = groups.setdefault(i.owner, [[], dict(m, type=kind), _key_for(info, i.owner)])
            g[0].append(i)
    from .belt import drives
    for wheel, (first, ratio, axis) in drives(info).items():       # the wheels of a belt turn together (parts.json "belt", from cadtools.belt)
        if wheel in groups and groups[wheel][1]["type"] == "rotate":
            sp = groups[wheel][1]
            sp.setdefault("axis", axis)
            if wheel != first and first in groups:
                sp.setdefault("drive", {"part": first, "ratio": ratio})
    turning = {o: v for o, v in groups.items() if v[1]["type"] == "rotate"}
    if len(turning) > 1 and any(str((v or {}).get("standard") or "").upper().startswith("GEAR") for v in info.values()):
        from . import geartrain
        every = sorted({i.owner for i in core.load(step)})
        with_ = {o: [o] + [p for p in every for w in [v[1].get("with") or []] if p != o and _hit(p, [w] if isinstance(w, str) else list(w))] for o, v in turning.items()}
        try:
            mesh, axes = geartrain.drives(step, with_)        # library gears in mesh turn together, with nothing said about it
        except Exception:  # noqa: BLE001 - then each turns by itself
            mesh, axes = {}, {}
        for o, ax in axes.items():
            groups[o][1].setdefault("axis", ax)
        for o, (by, ratio) in mesh.items():
            if not groups[o][1].get("drive"):
                groups[o][1]["drive"] = {"part": by, "ratio": ratio}
    # a part another moving part carries ("with") moves with it, even when its name inherits the motion key
    # by prefix (key "DOOR" also matches "DOOR_LEAF")
    carried = set()
    for owner, (_, sp, _) in groups.items():
        pats = [sp["with"]] if isinstance(sp.get("with"), str) else list(sp.get("with") or [])
        carried |= {o for o in groups if o != owner and _hit(o, pats)}
    _DROPPED[step] = sorted(o for o in groups if o in carried)
    return [tuple(g) for o, g in groups.items() if o not in carried]


_DROPPED = {}   # step -> moving parts swallowed by another part's "with" (reported by build)
LOOSE_KEYS = ("axis", "range", "with", "on", "home", "origin", "stroke")
_LOOSE = {}     # step -> {parts.json key: motion keys found next to "motion" instead of inside it}


def needed(step):
    """True when the motion file is missing or stale for this STEP and the parts ask for motion, or when a generated
    file is left over after the last "motion" key was taken out of parts.json (it is then removed)."""
    pi = core.parts_info(step)
    asks = bool(pi) and any("motion" in (v or {}) for v in pi.values())
    f = motion_file(step)
    try:
        with open(f, encoding="utf-8") as fh:
            cur = json.load(fh)
    except (OSError, ValueError):
        return asks
    if not cur.get("generated"):
        return False  # hand-written: leave alone
    if not asks:
        return True   # generated from definitions that no longer exist
    return cur.get("source_key") != _key(step)


def _key(step):
    pj = core.variant_base(core.side_base(step)) + ".parts.json"
    k = core.file_key(step)
    try:
        k += f":{os.path.getmtime(pj):.0f}"
    except OSError:
        pass
    return k + ":" + core.module_version(__name__)


# ---------------------------------------------------------------- geometry helpers
def _vol(shape):
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, g)
    return abs(g.Mass())


def _common(a, b):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    try:
        c = BRepAlgoAPI_Common(a, b)
        return _vol(c.Shape()) if c.IsDone() else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def _moved(shape, kind, origin, axis, v):
    from OCP.gp import gp_Trsf, gp_Ax1, gp_Pnt, gp_Dir, gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    t = gp_Trsf()
    if kind in ("hinge", "rotate"):
        t.SetRotation(gp_Ax1(gp_Pnt(*origin), gp_Dir(*axis)), math.radians(v))
    else:
        t.SetTranslation(gp_Vec(*(np.array(axis) * v)))
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def _rot_pt(p, origin, axis, deg):
    a = math.radians(deg)
    v = np.asarray(p, float) - origin
    return origin + v * math.cos(a) + np.cross(axis, v) * math.sin(a) + axis * np.dot(axis, v) * (1 - math.cos(a))


def _overlap(a, b, pad=0.0):
    return all(a[k] - pad <= b[k + 3] and b[k] - pad <= a[k + 3] for k in range(3))


def _cyls(shape, min_ang=1.9 * math.pi, convex_only=False):
    from .digest import _cyl_features
    return [f for f in _cyl_features(shape) if f["ang"] > min_ang and not (convex_only and f["concave"])]


def _union_bb(bbs):
    a = np.array(bbs, float)
    return list(a[:, :3].min(0)) + list(a[:, 3:].max(0))


def _center(bb):
    return (np.array(bb[:3], float) + bb[3:]) / 2


def _line_dist(f, origin, axis):
    """Distance between a cylinder feature's axis line and the line (origin, axis); inf when not parallel."""
    d = np.array(f["dir"], float)
    if abs(abs(np.dot(d, axis)) - 1) > 1e-4:
        return math.inf
    return float(np.linalg.norm(np.cross(np.array(f["foot"], float) - origin, axis)))


class _Geo:
    """Per-build caches: tight bounding boxes and cylinder features of solids."""

    def __init__(self, insts, boxes=None):
        self.insts = insts
        self.by = {i.name: i for i in insts}
        self._bb, self._cy = {}, {}
        # native.boxes: a box the manifest knows is exact for most solids, and holds the others - a house of 4600
        # solids measured its every box (16 s) only to find the few near a moving part
        self._known = boxes or {}

    def bb(self, i):
        if i.name not in self._bb:
            k = self._known.get(i.name)
            self._bb[i.name] = list(k[0]) if k and k[1] else core.bbox(i.shape)
        return self._bb[i.name]

    def near(self, i):
        """A box that holds the solid, without measuring when the manifest knows one (for near / far tests only)."""
        if i.name in self._bb:
            return self._bb[i.name]
        k = self._known.get(i.name)
        return k[0] if k else self.bb(i)

    def held(self, i):
        """Like near, but the same box whatever was measured before (a cache key must not depend on the order)."""
        k = self._known.get(i.name)
        return k[0] if k else self.bb(i)

    def cyl(self, i):
        if i.name not in self._cy:
            try:
                self._cy[i.name] = _cyls(i.shape, 0.9 * math.pi)
            except Exception:  # noqa: BLE001
                self._cy[i.name] = []
        return self._cy[i.name]

    def touching(self, movers, cands, pad=0.5):
        """Candidates whose box touches the box of any mover (cheap near-contact test)."""
        mbs = [self.bb(m) for m in movers]
        return [o for o in cands if self.near(o) and any(_overlap(mb, self.near(o), pad) for mb in mbs if mb)
                and self.bb(o) and any(_overlap(mb, self.bb(o), pad) for mb in mbs if mb)]


def _obb(shape):
    """(centre, axes 3x3 as rows, half sizes) of the oriented box of a solid that is NOT aligned with the world, else
    None: a turned carriage or lid gets its own axes (the world box gave it a world axis); an aligned part keeps the
    old answers exactly."""
    from OCP.Bnd import Bnd_OBB
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_OBB()
    BRepBndLib.AddOBB_s(shape, b, True, True, False)
    if b.IsVoid():
        return None
    ax = np.array([[d.X(), d.Y(), d.Z()] for d in (b.XDirection(), b.YDirection(), b.ZDirection())], float)
    if all(np.max(np.abs(a)) > 0.9999 for a in ax):
        return None
    c = b.Center()
    return np.array([c.X(), c.Y(), c.Z()]), ax, np.array([b.XHSize(), b.YHSize(), b.ZHSize()], float)


def _obb_any(shape):
    """(centre, axes as rows, half sizes) of a solid's oriented box, aligned with the world or not; None if empty."""
    from OCP.Bnd import Bnd_OBB
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_OBB()
    BRepBndLib.AddOBB_s(shape, b, True, True, False)
    if b.IsVoid():
        return None
    c = b.Center()
    ax = np.array([[d.X(), d.Y(), d.Z()] for d in (b.XDirection(), b.YDirection(), b.ZDirection())], float)
    return np.array([c.X(), c.Y(), c.Z()]), ax, np.array([b.XHSize(), b.YHSize(), b.ZHSize()], float)


def _own_axis(main, hinge=False):
    """Dominant rotation axis of one solid: the cylinder line with most area. Hinges: knuckles need not be full."""
    feats = _cyls(main.shape, 0.9 * math.pi) if hinge else _cyls(main.shape)
    if feats:
        groups = []
        for f in feats:
            for g in groups:
                if abs(abs(np.dot(g["dir"], f["dir"])) - 1) < 1e-4 and \
                        np.linalg.norm(np.cross(np.array(f["foot"]) - g["foot"], g["dir"])) < 0.05:
                    g["area"] += f["area"]
                    g["t"] += [f["t0"], f["t1"]]
                    break
            else:
                groups.append({"dir": np.array(f["dir"], float), "foot": np.array(f["foot"], float),
                               "area": f["area"], "t": [f["t0"], f["t1"]]})
        g = max(groups, key=lambda g: g["area"])
        tm = (min(g["t"]) + max(g["t"])) / 2
        return g["dir"], g["foot"] + tm * g["dir"], "own largest cylinder"
    ob = _obb(main.shape)
    if ob is not None:   # a turned part: its own box axes
        c, ax, half = ob
        if not hinge:
            return ax[int(np.argmin(half))], c, "thinnest direction (own box)"
        return ax[int(np.argmax(half))], c, "long edge (own box)"
    bb = core.bbox(main.shape)
    size = np.array(bb[3:]) - bb[:3]
    c = (np.array(bb[:3]) + bb[3:]) / 2
    d = np.zeros(3)
    if not hinge:
        d[int(np.argmin(size))] = 1
        return d, c, "thinnest direction"
    # hinge without a knuckle: the longest edge, on the side towards the assembly centre is tried by the caller
    k, th = int(np.argmax(size)), int(np.argmin(size))
    d[k] = 1
    return d, c, f"long edge {'XYZ'[k]}|thin {'XYZ'[th]}"


def _pin_axis(geo, movers, fixed):
    """Hinge line from coaxial cylinder pairs between the moving group and fixed parts touching it (knuckle
    bore on a pin, pin in a frame bore, knuckle next to knuckle). Returns (dir, origin, source) or None."""
    lines = []
    for m in movers:
        fm = geo.cyl(m)
        if not fm:
            continue
        for o in geo.touching([m], fixed):
            for b in geo.cyl(o):
                bd, bf = np.array(b["dir"], float), np.array(b["foot"], float)
                for a in fm:
                    if _line_dist(a, bf, bd) > max(0.05, 0.02 * max(a["r"], b["r"])):
                        continue
                    if abs(a["r"] - b["r"]) > max(0.3, 0.1 * max(a["r"], b["r"])):
                        continue
                    if a["t0"] > b["t1"] + 1.0 or b["t0"] > a["t1"] + 1.0:
                        continue  # same line but apart along it
                    for ln in lines:
                        if _line_dist(b, ln["foot"], ln["dir"]) < 0.1:
                            break
                    else:
                        ln = {"dir": bd, "foot": bf, "w": 0.0, "fixed": set(), "t": []}
                        lines.append(ln)
                    ln["w"] += min(a["area"], b["area"])
                    ln["fixed"].add(o.name)
                    ln["t"] += [a["t0"], a["t1"], b["t0"], b["t1"]]
    if not lines:
        return None
    for ln in lines:
        named = any(PIN_WORD.search(_base(n)) for n in ln["fixed"])
        ln["score"] = ln["w"] * len(ln["fixed"]) * (3 if named else 1)
    ln = max(lines, key=lambda x: x["score"])
    tm = (min(ln["t"]) + max(ln["t"])) / 2
    d = ln["dir"] / np.linalg.norm(ln["dir"])
    pins = sorted({_base(n) for n in ln["fixed"]})
    return d, ln["foot"] + tm * d, "pin " + ", ".join(pins[:3])


def _given_pin(geo, prefix):
    """Axis from the largest cylinder of the named pin / axle parts."""
    best = None
    for i in geo.insts:
        if _hit(i.name, [prefix]):
            for f in geo.cyl(i):
                if best is None or f["area"] > best["area"]:
                    best = f
    if not best:
        return None
    d = np.array(best["dir"], float)
    d /= np.linalg.norm(d)
    return d, np.array(best["foot"], float) + (best["t0"] + best["t1"]) / 2 * d, f"pin {prefix} (given)"


def _on_axis(geo, movers, fixed, origin, axis, convex_only=False, pad=0.5):
    """Fixed parts touching the group that have a cylinder on the joint axis (hinge pin, frame leaf, shank)."""
    out = []
    for o in geo.touching(movers, fixed, pad):
        if any(_line_dist(f, origin, axis) < 0.2 and not (convex_only and f["concave"]) for f in geo.cyl(o)):
            out.append(o.name)
    return out


def _parse_axis(a):
    if isinstance(a, str):
        return np.array(AX[a.upper()], float)
    v = np.array(a, float)
    return v / np.linalg.norm(v)


def _is_freeform(inst):
    """Does the solid have a B-spline / offset / other non-analytic face (where a boolean costs seconds)? Kept on the
    instance (an id() of OCP's wrapper objects is new on every call and is reused: no cache key)."""
    ff = getattr(inst, "_cad4ai_freeform", None)
    if ff is None:
        try:
            ff = bool(core._freeform(inst.shape))
        except Exception:  # noqa: BLE001
            ff = False
        try:
            inst._cad4ai_freeform = ff
        except AttributeError:
            pass
    return ff


def _dist(a, b):
    """Exact distance of two shapes (0 when they touch or overlap)."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    try:
        d = BRepExtrema_DistShapeShape(a, b)
        return float(d.Value()) if d.IsDone() else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def _box_gap(a, b):
    """Distance between two boxes [x0,y0,z0,x1,y1,z1] (0 when they meet): a lower bound of the shapes' distance."""
    return math.sqrt(sum(max(0.0, b[k] - a[k + 3], a[k] - b[k + 3]) ** 2 for k in range(3)))


def _box_common(a, b):
    """Volume of the intersection of two boxes: an upper bound of the common volume of what they hold."""
    v = 1.0
    for k in range(3):
        e = min(a[k + 3], b[k + 3]) - max(a[k], b[k])
        if e <= 0:
            return 0.0
        v *= e
    return v


class _Scene:
    """Fixed parts near a moving solid, with their home overlaps (so press fits are not collisions). lazy: a home
    overlap is measured the first time a pose needs that part's boolean (most parts in reach never do)."""

    def __init__(self, geo, mover, exclude, reach, lazy=False):
        if not isinstance(geo, _Geo):  # older scripts pass the instance list (panel_motion.py)
            geo = _Geo(geo)
        bb = geo.bb(mover)
        self.mover, self.bb, self.near = mover, bb, []
        for o in geo.insts:
            if o is mover or o.name in exclude or o.owner == mover.owner:
                continue
            nb = geo.near(o)
            if not nb or not _overlap(bb, nb, reach) or o.flexible:
                continue
            ob = geo.bb(o)
            if ob and _overlap(bb, ob, reach):
                self.near.append([o, ob, None if lazy else self._home(o, ob)])
        if bb:   # the moved box comes from the 8 corners of the home box, padded (a freeform box is read off a mesh)
            self.corners = np.array([[bb[i], bb[j + 1], bb[k + 2]] for i in (0, 3) for j in (0, 3) for k in (0, 3)], float)
            self.pad = 0.01 + 1e-4 * float(max(np.array(bb[3:]) - bb[:3]))

    def _home(self, o, ob):
        return _common(self.mover.shape, o.shape) if _overlap(self.bb, ob, 0.01) else 0.0

    def hits(self, shape):
        b = core.bbox(shape)
        for e in self.near:
            o, ob = e[0], e[1]
            if _overlap(b, ob):
                if e[2] is None:
                    e[2] = self._home(o, ob)
                if _common(shape, o.shape) > e[2] + TOL:
                    return o.name
        return None

    def moved_box(self, kind, origin, axis, v):
        """A box that holds the mover at joint value v, without moving or measuring the shape."""
        if kind in ("hinge", "rotate"):
            a = math.radians(v)
            o, ax = np.asarray(origin, float), np.asarray(axis, float)
            p = self.corners - o
            r = o + p * math.cos(a) + np.cross(ax, p) * math.sin(a) + np.outer(p @ ax, ax) * (1 - math.cos(a))
            lo, hi = r.min(0), r.max(0)
        else:
            d = np.asarray(axis, float) * v
            lo, hi = self.corners[0] + d, self.corners[-1] + d
        return [float(x) - self.pad for x in lo] + [float(x) + self.pad for x in hi]

    def obb_meets(self, kind, origin, axis, v, box):
        """Does the mover's own oriented box, moved to joint value v, meet the world box `box`? (separating axis test:
        the 3 + 3 face axes and their 9 cross products)"""
        if not hasattr(self, "_obb"):
            self._obb = _obb_any(self.mover.shape)
        if self._obb is None:
            return False
        c, ax, half = self._obb
        if kind in ("hinge", "rotate"):
            a_ = math.radians(v)
            o, k = np.asarray(origin, float), np.asarray(axis, float) / np.linalg.norm(axis)

            def rot(p, vec=False):
                q = p if vec else p - o
                r = q * math.cos(a_) + np.cross(k, q) * math.sin(a_) + k * np.dot(k, q) * (1 - math.cos(a_))
                return r if vec else r + o
            c2, ax2 = rot(c), np.array([rot(x, True) for x in ax])
        else:
            c2, ax2 = c + np.asarray(axis, float) * v, ax
        bc = (np.array(box[:3]) + box[3:]) / 2
        bh = (np.array(box[3:]) - box[:3]) / 2
        world = np.eye(3)
        axes = list(ax2) + list(world) + [np.cross(x, y) for x in ax2 for y in world]
        d = bc - c2
        for L in axes:
            n = np.linalg.norm(L)
            if n < 1e-9:
                continue
            L = L / n
            ra = sum(half[i] * abs(np.dot(ax2[i], L)) for i in range(3))
            rb = sum(bh[i] * abs(L[i]) for i in range(3))
            if abs(np.dot(d, L)) > ra + rb + TOL:
                return False
        return True

    def hits_at(self, kind, origin, axis, v, only=None):
        """hits() of the mover at joint value v. A part whose box meets the moved box by no more than TOL cannot
        overlap it by more (the common volume is at most the box intersection), so most poses need no boolean and
        no moved copy of the shape: a long slide past parts it never reaches, a door whose frame it only touches.
        only: test just these part names (the thin parts a fine step looks for)."""
        self.clear = 0.0
        if not self.bb:
            return self.hits(_moved(self.mover.shape, kind, origin, axis, v))
        mb = self.moved_box(kind, origin, axis, v)
        cand = [e for e in self.near if _box_common(mb, e[1]) > TOL and (only is None or e[0].name in only)]
        slide = kind in ("slide", "press") and only is None
        clear = math.inf
        if cand:
            shape = _moved(self.mover.shape, kind, origin, axis, v)
            for e in cand:
                if e[2] is None:
                    e[2] = self._home(e[0], e[1])
                if slide and e[2] <= TOL and (_is_freeform(self.mover) or _is_freeform(e[0])):
                    # no overlap at home: a positive distance proves no overlap now, without the boolean (a button in
                    # its hole in a freeform shell: 1.8 s instead of 5.4 s), and it is room the mover can travel.
                    # Freeform only: between planes and cylinders the boolean is cheaper than the distance
                    d = _dist(shape, e[0].shape)
                    if d > 1e-6:
                        clear = min(clear, d)
                        continue
                if _common(shape, e[0].shape) > e[2] + TOL:
                    return e[0].name
                clear = 0.0
        if slide:   # the parts whose box the mover's does not meet are at least their box gap away
            for e in self.near:
                if e not in cand:
                    clear = min(clear, _box_gap(mb, e[1]))
            self.clear = 0.0 if clear == math.inf else clear
        return None


class _Group:
    """The solids that move together (joint part + carried parts), each with its own scene."""

    def __init__(self, geo, movers, exclude, reach):
        self.deadline = time.monotonic() + JOINT_BUDGET
        self.sc = [(m, _Scene(geo, m, exclude, reach(m), lazy=True)) for m in movers]
        self._thin = None

    def _thickness(self):
        """The thinnest mover's thickness 2V/A (a plate's thickness, a rod's half diameter)."""
        if self._thin is None:
            from OCP.BRepGProp import BRepGProp
            from OCP.GProp import GProp_GProps
            t = []
            for m, _ in self.sc:   # OCCT's quick integration: an estimate is enough (core.props refines freeform)
                gv, ga = GProp_GProps(), GProp_GProps()
                BRepGProp.VolumeProperties_s(m.shape, gv)
                BRepGProp.SurfaceProperties_s(m.shape, ga)
                vol, area = abs(gv.Mass()), ga.Mass()
                if vol > 0 and area > 0:
                    t.append(2 * vol / area)
            self._thin = max(0.2, min(t)) if t else 1.0
        return self._thin

    def _radius(self, origin, axis):
        o, ax = np.asarray(origin, float), np.asarray(axis, float)
        return max((float(np.linalg.norm(np.cross(sc.corners - o, ax), axis=1).max()) for _, sc in self.sc if sc.bb),
                   default=0.0)

    def fine_step(self, kind, origin, axis):
        """A step in which no point of any mover travels further than the thinnest mover is thick: a coarse step of
        5 deg jumped over a 1 mm rod 150 mm from the hinge."""
        if kind in ("hinge", "rotate"):
            r = self._radius(origin, axis)
            return math.degrees(self._thickness() / r) if r > 0 else 1.0
        return self._thickness()

    def near_between(self, kind, origin, axis, a, b):
        """Could a step from a to b jump over a part? Only a part thinner than the step's travel minus the mover's
        thickness can sit between two collision-free poses unseen (a door frame cannot); and only one whose box meets
        what the movers sweep (the moved boxes at a, between and b). Boxes only, no boolean."""
        travel = (self._radius(origin, axis) * math.radians(abs(b - a)) if kind in ("hinge", "rotate") else abs(b - a))
        gap = travel - self._thickness()
        out = set()
        if gap <= 0:
            return out
        for _, sc in self.sc:
            if not sc.bb or not sc.near:
                continue
            boxes = [sc.moved_box(kind, origin, axis, v) for v in (a, (a + b) / 2, b)]
            ub = [min(x[i] for x in boxes) for i in range(3)] + [max(x[i] for x in boxes) for i in range(3, 6)]
            for e in sc.near:
                ob = e[1]
                # (excluding parts whose WORLD box meets the mover's world box at both poses does NOT work: the box of
                # a turned door holds a thin rod at both poses, and the door went through it again - measured
                # 2026-12-14). The mover's own oriented box is tight on a door or a plate: a thin part it meets at
                # both poses was tested by the boolean at both (a house of thin boards: 163 -> s, see README R7)
                if min(ob[3 + k] - ob[k] for k in range(3)) < gap and _box_common(ub, ob) > TOL \
                        and not (sc.obb_meets(kind, origin, axis, a, ob) and sc.obb_meets(kind, origin, axis, b, ob)):
                    out.add(e[0].name)
        return out   # the names of the thin parts a step could jump over (empty: none)

    def hits(self, kind, origin, axis, v, only=None):
        """The first fixed part the movers hit at joint value v (only: test just these part names)."""
        if time.monotonic() > self.deadline:
            raise _Timeout()
        self.clear = math.inf
        for m, sc in self.sc:
            h = sc.hits_at(kind, origin, axis, v, only)
            if h:
                self.clear = 0.0
                return h
            self.clear = min(self.clear, getattr(sc, "clear", 0.0))
        return None


def _free(grp, kind, origin, axis, limit, step0):
    """Largest v in (0, limit] reachable from home without a collision (coarse steps + bisection)."""
    if limit <= 0:
        return 0.0, None
    last, v = 0.0, min(step0, limit)
    lo = 0.0
    fine = None
    proved = False   # the step last -> v is no longer than the clearance measured at last: nothing can be in it
    try:
        while True:
            hit = grp.hits(kind, origin, axis, v)
            room = getattr(grp, "clear", 0.0) if not hit else 0.0
            thin = grp.near_between(kind, origin, axis, last, v) \
                if not hit and not proved and hasattr(grp, "near_between") else None
            if thin:
                # a part thinner than this step's travel lies in its sweep: it may sit between the two poses unseen;
                # look again in fine steps, at those parts only (a thicker one is caught by the coarse poses)
                fine = fine or grp.fine_step(kind, origin, axis)
                u = last + fine
                while u < v - 1e-9 and not hit:
                    hit = grp.hits(kind, origin, axis, u, thin)
                    if hit:
                        v = u
                    else:
                        last = u
                    u += fine
            if hit:
                lo, hi = last, v
                for _ in range(6):
                    mid = (lo + hi) / 2
                    if grp.hits(kind, origin, axis, mid):
                        hi = mid
                    else:
                        lo = mid
                return lo, hit
            if v >= limit - 1e-9:
                return limit, None
            # conservative advancement (slides and presses): the mover is `room` away from everything near, so it
            # can travel that far without a collision - one pose instead of room / step0 poses
            jump = 0.98 * room if kind in ("slide", "press") and room not in (None, math.inf) else 0.0
            proved = jump > step0
            last, v = v, min(v + max(step0, jump), limit)
    except _Timeout:   # keep what is known collision-free; the caller reports it as a capped stroke
        return max(last, lo), f"time budget {JOINT_BUDGET:g} s (CAD4AI_MOTION_BUDGET)"


def _closed_score(geo, main, fixed, exclude, origin, axis, home, size):
    """How well the main solid sits against the model when turned back by -home about axis: fixed solids
    within a few mm (a closed door lies on its frame, a wrongly turned one floats), then closeness to the
    median of the fixed parts as a tie-break."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    shp = _moved(main.shape, "hinge", origin, axis, -home)
    bb = core.bbox(shp)
    tol = max(3.0, 0.02 * size)
    n = 0
    for o in fixed:
        if o.name in exclude or not geo.near(o) or not _overlap(bb, geo.near(o), tol) or not _overlap(bb, geo.bb(o), tol):
            continue
        try:
            d = BRepExtrema_DistShapeShape(shp, o.shape)
            if d.IsDone() and d.Value() <= tol:
                n += 1
        except Exception:  # noqa: BLE001
            pass
    cs = [_center(geo.near(o)) for o in fixed if geo.near(o)]
    rest = np.median(cs, axis=0) if cs else _center(bb)
    return n, -float(np.linalg.norm(_center(bb) - rest))


def _sweep_reach(geo, origin, axis):
    """Box padding that holds everything a solid sweeps rotating about the axis."""
    def reach(m):
        bb = geo.bb(m)
        corners = np.array([[bb[i], bb[j + 1], bb[k + 2]] for i in (0, 3) for j in (0, 3) for k in (0, 3)], float)
        r = max(np.linalg.norm(np.cross(c - origin, axis)) for c in corners)
        return 2 * r + 1
    return reach


# ---------------------------------------------------------------- crank - rod - slider
def _same_line(f, g):
    return _line_dist(f, np.array(g["foot"], float), np.array(g["dir"], float)) < 0.1


def _crank(geo, solids, sp, taken):
    """The three joints of one crank linkage: (joints, note). Raises ValueError with the reason when it is not one."""
    insts = geo.insts

    def solids_of(ref, what):
        hit = [i for i in insts if i.owner == ref or _base(i.name) == ref] or [i for i in insts if ref and _hit(i.name, [ref])]
        if not hit:
            raise ValueError(f"{what} '{ref}' is not a part")
        return [i for i in insts if i.owner == hit[0].owner]

    def sub_of(sol):
        return (sol[0].info or {}).get("subassembly")

    def group(sol, pats):
        sub = sub_of(sol)
        pats = [pats] if isinstance(pats, str) else list(pats or [])
        same = [i for i in insts if sub and (i.info or {}).get("subassembly") == sub]
        # half the model or more in one subassembly = the whole machine, not a unit; but when crank, rod and slider
        # each have a subassembly of their own, it is the unit (a built-up crankshaft holds most of an engine's parts)
        three = {sub_of(solids), sub_of(rod), sub_of(slider)}
        if len(same) >= 0.5 * len(insts) and not (None not in three and len(three) == 3):
            same = []
        return [i.name for i in insts if i in sol or i in same or _hit(i.name, pats)]

    rod, slider = solids_of(sp.get("rod"), "rod"), solids_of(sp.get("slider"), "slider")
    groups = []

    def pats_of(sol, *keys):   # one rule: a "with" on the part's own parts.json entry counts like the linkage keys
        out = []
        for v in [sp.get(k) for k in keys] + [(sol[0].info or {}).get("with")]:
            out += [v] if isinstance(v, str) else list(v or [])
        return out
    for sol, pats in ((solids, pats_of(solids, "with")), (slider, pats_of(slider, "slider_with")),
                      (rod, pats_of(rod, "rod_with"))):
        g = [n for n in group(sol, pats) if n not in taken]
        g = [n for n in g if n in {s.name for s in sol} or n not in {s.name for x in (solids, slider, rod) for s in x}]
        taken |= set(g)
        groups.append(g)
    fc, fs, fr = ([f for s in sol for f in geo.cyl(s)] for sol in (solids, slider, rod))
    big = [f for f in fr if any(_same_line(f, c) for c in fc)]
    small = [f for f in fr if any(_same_line(f, s) for s in fs) and not any(_same_line(f, c) for c in fc)]
    if not big or not small:
        raise ValueError("no pin axis shared by " + ("the rod and the crank" if not big else "the rod and the slider"))
    pin, wrist = max(big, key=lambda f: f["area"]), max(small, key=lambda f: f["area"])
    d = np.array(pin["dir"], float)
    d /= np.linalg.norm(d)
    if d[int(np.argmax(np.abs(d)))] < 0:
        d = -d
    mains = {}
    for f in fc:
        if abs(abs(np.dot(f["dir"], d)) - 1) < 1e-4 and not _same_line(f, pin):
            k = next((k for k in mains if _same_line(f, mains[k][0])), len(mains))
            mains.setdefault(k, []).append(f)
    if not mains:
        raise ValueError("the crank has no main axis parallel to its pin")
    main = max(mains.values(), key=lambda fs_: sum(f["area"] for f in fs_))[0]

    def on_mid(f):          # the axes as points in one plane normal to the crank axis
        p = np.array(f["foot"], float)
        return p - d * np.dot(p, d)
    ob = geo.bb(max(rod, key=lambda s: _vol(s.shape)))
    mid = d * float(np.dot(_center(ob), d))
    c, p, w = (on_mid(f) + mid for f in (main, pin, wrist))
    slide = [f for f in fs if abs(np.dot(f["dir"], d)) < 1e-3]
    a = _parse_axis(sp["axis"]) if sp.get("axis") else (max(slide, key=lambda f: f["area"])["dir"] if slide else w - c)
    a = np.array(a, float) / np.linalg.norm(a)
    if np.dot(a, w - c) < 0:
        a = -a
    r, length = float(np.linalg.norm(p - c)), float(np.linalg.norm(p - w))
    off = abs(float(np.dot(w - c, np.cross(d, a))))
    if length <= r + off:
        raise ValueError(f"rod {length:.2f} mm is too short for crank radius {r:.2f} + offset {off:.2f}: no full turn")
    h = float(np.dot(w - c, a))
    top, low = math.sqrt((length + r) ** 2 - off ** 2) - h, math.sqrt((length - r) ** 2 - off ** 2) - h
    swing = math.degrees(math.asin(min(1.0, (r + off) / length)))

    def pt(v):
        return [round(float(x), 4) + 0.0 for x in v]
    link = {"center": pt(c), "axis": pt(d), "pin": pt(p), "wrist": pt(w), "slide": pt(a)}
    cn, sn, rn = solids[0].owner, slider[0].owner, rod[0].owner
    joints = [
        {"name": cn, "type": "revolute", "parts": groups[0], "origin": pt(c), "axis": pt(d), "min": 0, "max": 360, "home": 0,
         "wrap": True, "note": "auto (rotate): crank, main axis and pin from its cylinders"},
        {"name": sn, "type": "prismatic", "parts": groups[1], "origin": pt(w), "axis": pt(a), "min": round(low, 4),
         "max": round(top, 4), "home": 0, "drive": {"joint": cn, "crank": link, "out": "slider"}, "note": "auto (crank): slider"},
        {"name": rn, "type": "revolute", "parts": groups[2], "origin": pt(w), "axis": pt(d), "min": -round(2 * swing, 2),
         "max": round(2 * swing, 2), "home": 0, "parent": sn, "drive": {"joint": cn, "crank": link, "out": "rod"},
         "note": "auto (crank): rod"}]
    for j in joints:
        j["_group"] = "Crank"
    return joints, f"{cn}: crank, radius {r:.2f}, rod {sn} - {rn} {length:.2f} mm, stroke {top - low:.2f} mm"


# ---------------------------------------------------------------- joints
class _JointCache:
    """One joint's result over exports: its key is everything the search reads - the spec, the moving solids and
    every solid that the sweep can reach (name, placed shape `fp`, left out or not), the code version. A house
    exported again after a change in its kitchen searches the kitchen's doors only (it searched all 42 each time,
    50-120 s in the export hook). A result cut short by the time budget is not kept."""

    def __init__(self, step, geo):
        self.geo, self.new, self.everything = geo, {}, None
        self.path = os.path.join(core.CACHE, "motion",
                                 hashlib.sha1(os.path.abspath(core.side_base(step)).lower().encode()).hexdigest()[:20] + ".json")
        try:
            with open(self.path, encoding="utf-8") as fh:
                self.old = json.load(fh)
        except (OSError, ValueError):
            self.old = {}
        self.ok = all(i.fp for i in geo.insts)

    def _all(self):
        if self.everything is None:
            h = hashlib.sha1()
            for i in self.geo.insts:
                h.update(f"{i.name}|{i.fp}|{i.flexible}|{i.type}\n".encode())
            self.everything = h.hexdigest()
        return self.everything

    def key(self, sp, group, gbb, exclude, why, home):
        if not self.ok:
            return None
        box = list(gbb)
        if "origin" in sp:   # a given axis may lie away from the part: the sweep is around it
            o = [float(x) for x in sp["origin"]]
            box = [min(box[k], o[k]) for k in range(3)] + [max(box[k + 3], o[k]) for k in range(3)]
        pad = 3 * float(np.linalg.norm(np.array(box[3:]) - box[:3])) + 6
        names = {i.name for i in group}
        h = hashlib.sha1(json.dumps([core.module_version(__name__), sp, why, sorted(f"{i.name}|{i.fp}" for i in group)],
                                    sort_keys=True, default=str).encode())
        for i in self.geo.insts:
            nb = self.geo.held(i)
            if i.name not in names and nb and _overlap(box, nb, pad):
                h.update(f"{i.name}|{i.fp}|{i.name in exclude}|{i.flexible}|{i.type}\n".encode())
        if sp.get("pin"):
            h.update(("pin " + "|".join(f"{i.name}{i.fp}" for i in self.geo.insts if _hit(i.name, [sp["pin"]]))).encode())
        if home or (sp["type"] == "press" and "axis" not in sp):   # these read the whole model (where it closes / presses to)
            h.update(self._all().encode())
        return h.hexdigest()

    def get(self, k):
        e = self.old.get(k) if k else None
        if not e:
            return None
        self.new[k] = e
        return json.loads(e[0]), e[1]

    def put(self, k, j, note):
        if k and "time budget" not in note:
            self.new[k] = [json.dumps(j, default=float), note]

    def save(self):
        if not self.ok or self.new == self.old:
            return
        try:
            from . import fsutil
            d = os.path.dirname(self.path)
            os.makedirs(d, exist_ok=True)
            fsutil.atomic_write(self.path, json.dumps(self.new))
            old = time.time() - 60 * 86400   # models not built for two months (a test's temporary ones) go
            for f in os.listdir(d):
                p = os.path.join(d, f)
                if f.endswith(".json") and os.path.getmtime(p) < old:
                    os.remove(p)
        except OSError:
            pass


_WORKER = {}   # step -> the plan entry solver of a worker process (it serves one model)


def _pack(j, note):
    return [json.dumps(j, default=float), note]


WORKERS = int(os.environ["CAD4AI_MOTION_WORKERS"]) if os.environ.get("CAD4AI_MOTION_WORKERS", "").strip().isdigit() \
    else max(1, min(6, (os.cpu_count() or 2) // 2))   # CAD4AI_MOTION_WORKERS=0: this process only (it was read as "default")


def _parallel(step, todo, local):
    """{plan index: (joint, note)} of the joints `todo`. This process searches them one after another (`local`) from a
    queue; worker processes (python -c, no multiprocessing: the hook's and the viewer's main modules are not
    import-safe) start beside it and take from the same queue once they have read the model. A small model is done
    before a worker is ready (the workers then go without a joint), a house or a few slow freeform parts are shared.
    A worker that fails leaves its joint to the caller: a failure costs time, never a joint."""
    import subprocess
    import sys
    n = min(WORKERS, len(todo) - 1)
    if n < 1 or os.environ.get("CAD4AI_MOTION_WORKER"):
        return {k: local(k) for k in todo}
    import queue
    import threading
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # a worker reads the model once, then takes one plan index a line and answers it on one line: the joints are
    # handed out as workers free up (one door of a house takes 0.1 s, another 15 s)
    code = ("import sys,json;sys.path.insert(0,sys.argv[1]);from cadtools import motion;motion.build(sys.argv[2],only=[])\n"
            "print('@@ready',flush=True)\n"
            "for line in sys.stdin:\n"
            " print('@@'+json.dumps(motion.build(sys.argv[2],only=[int(line)])[0]),flush=True)")
    env = dict(os.environ, CAD4AI_MOTION_WORKER="1", PYTHONIOENCODING="utf-8")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    jobs, out = queue.Queue(), {}
    for k in todo:
        jobs.put(k)
    deadline = time.monotonic() + JOINT_BUDGET * len(todo) + 300

    idle = []   # workers that have not taken a joint yet: ended as soon as this process has emptied the queue
    lock = threading.Lock()

    def run():
        try:
            p = subprocess.Popen([sys.executable, "-c", code, here, os.path.abspath(step)], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, creationflags=flags,
                                 text=True, encoding="utf-8")
        except OSError:
            return
        with lock:
            idle.append(p)
        took = False
        try:
            line = p.stdout.readline()   # the model read: only now does it take a joint from this process
            while line and not line.startswith("@@ready"):
                line = p.stdout.readline()
            while line and time.monotonic() < deadline:
                with lock:
                    try:
                        k = jobs.get_nowait()
                    except queue.Empty:
                        break
                    if p in idle:
                        idle.remove(p)
                took = True
                p.stdin.write(f"{k}\n")
                p.stdin.flush()
                line = p.stdout.readline()
                while line and not line.startswith("@@"):
                    line = p.stdout.readline()
                if not line:
                    jobs.put(k)   # the worker died: another one (or the caller) takes it
                    return
                i, j, note = json.loads(line[2:])
                out[int(i)] = (json.loads(j), note)
        except Exception:  # noqa: BLE001 - the caller searches what is missing
            pass
        finally:
            try:
                p.stdin.close()
                p.wait(timeout=5 if took else 0)
            except Exception:  # noqa: BLE001
                p.kill()

    threads = [threading.Thread(target=run, daemon=True) for _ in range(n)]
    for t in threads:
        t.start()
    while True:   # this process works the queue too
        try:
            k = jobs.get_nowait()
        except queue.Empty:
            break
        out[k] = local(k)
    with lock:   # a worker still reading the model has nothing left to do
        for p in idle:
            try:
                p.kill()
            except OSError:
                pass
        idle.clear()
    for t in threads:
        t.join()
    return out


def build(step, only=None):
    """(joints, notes) of the model's motion keys. A joint the last builds searched with the same geometry around it
    comes from the cache; a cold build of many joints is shared by worker processes. `only`: plan indices for a worker."""
    if only is not None and step in _WORKER:   # a worker's next joint: the plan made for its first one
        return [[k, *_pack(*_WORKER[step](k))] for k in only]
    insts = core.load(step)
    from . import native
    geo = _Geo(insts, native.boxes(step) if native.is_native(step) else None)
    cache = _JointCache(step, geo)
    items = specs(step)
    linked, linked_notes, taken = [], [], set()
    for solids, sp, _ in [it for it in items if it[1]["type"] == "crank"]:
        try:
            js, note = _crank(geo, solids, sp, taken)
            linked += js
            linked_notes.append(note)
        except ValueError as e:
            linked_notes.append(f"WARNING {solids[0].owner}: crank linkage not built: {e}")
    for solids, sp, _ in [it for it in items if it[1]["type"] == "linkage"]:
        from . import linkage
        try:
            js, note = linkage.build(geo, solids, sp, taken)
            taken |= {n for j in js for n in j["parts"]}
            linked += js
            linked_notes.append(note)
        except ValueError as e:
            linked_notes.append(f"WARNING {solids[0].owner}: linkage not built: {e}")
    items = [it for it in items if it[1]["type"] not in ("crank", "linkage") and not any(s.name in taken for s in it[0])]
    moving_owner = {g[0].owner for g, _, _ in items} | {i.owner for i in insts if i.name in taken}
    n_all = len(insts)
    plan = []
    for solids, sp, key in items:
        main = max(solids, key=lambda s: _vol(s.shape))
        info = main.info or {}
        carried, why = [], []
        if sp.get("with"):
            pats = [sp["with"]] if isinstance(sp["with"], str) else list(sp["with"])
            carried += [i for i in insts if i.owner not in moving_owner and _hit(i.name, pats)]
            why.append("with " + ", ".join(pats))
        sub = info.get("subassembly")
        if sub:
            same = [i for i in insts if (i.info or {}).get("subassembly") == sub]
            if len(same) < 0.5 * n_all:
                extra = [i for i in same if i.owner not in moving_owner and i not in carried]
                if extra:
                    carried += extra
                    why.append(f"subassembly {sub}")
        plan.append((solids, sp, main, carried, why))
    # riders: the solids of joints that sit on this one ("on": a part of it), and theirs: they move with it, so its
    # collision search carries them at home (a knob on a door hit the stop 9 deg before the door alone did). They stay
    # out of the joint's parts (they have their own joint) and out of its axis detection.
    children = {k: [q for q, (_, sq, _, _, _) in enumerate(plan) if q != k and sq.get("on") and
                    any(_hit(i.name, [sq["on"]]) for i in s + c)] for k, (s, _, _, c, _) in enumerate(plan)}

    def riders_of(k, seen=()):
        out = []
        for q in children[k]:
            if q not in seen:
                out += plan[q][0] + plan[q][3] + riders_of(q, seen + (k,))
        return out
    plan = [(s, sp, m, c, w, riders_of(k)) for k, (s, sp, m, c, w) in enumerate(plan)]
    all_moving = {i.name for s, _, _, c, _, _ in plan for i in s + c} | taken

    give = {*_springs(insts), *(i.owner for i in insts if (i.info or {}).get("belt") or (i.info or {}).get("spring_rod"))}      # a spring gives way, a belt runs with its wheels: they stop nothing
    joints, notes = linked, linked_notes
    for o in _DROPPED.get(step, []):
        notes.append(f"WARNING {o}: has its own 'motion' but another part's 'with' carries it, so it gets no joint; "
                     f"chain nested axes with 'on' and keep it out of the carrier's 'with'")
    for k, keys in _LOOSE.get(step, {}).items():
        notes.append(f"parts.json {k}: {', '.join(keys)} next to \"motion\" read as part of it; write them inside "
                     f"\"motion\": {{\"type\": ..., {', '.join(repr(x) for x in keys)}}}")
    def excluded(sp):
        ignore = [sp["ignore"]] if isinstance(sp.get("ignore"), str) else list(sp.get("ignore") or [])
        return ignore, set(all_moving) | {o.name for o in insts if _hit(o.name, ignore)}

    def one(solids, sp, main, carried, why, riders=()):
        """The joint of one plan entry and its note: the collision searches (the slow part)."""
        kind = sp["type"]
        home = float(sp.get("home", 0) or 0)
        group = solids + carried
        movers = [i for i in group if not i.flexible]
        search = movers + [i for i in riders if not i.flexible and i not in movers]   # what the searches move
        ignore, exclude = excluded(sp)
        fixed = [o for o in insts if o.name not in all_moving and not o.flexible and not _hit(o.name, ignore) and o.owner not in give]
        fixed_pins = [o for o in fixed if o.type != "fastener"]
        gbb = _union_bb([geo.bb(i) for i in group])
        size = float(max(np.array(gbb[3:]) - gbb[:3]))
        center = _center(gbb)
        mbb = geo.bb(main)
        msize = float(max(np.array(mbb[3:]) - mbb[:3]))
        how = []
        if carried:
            how.append(f"carries {len(carried)} solid(s) ({'; '.join(why)})")
        j = {"name": main.owner, "parts": [i.name for i in group]}
        if kind == "free":  # loose part: the viewer drags and turns it, nothing to compute
            j.update(type="free", origin=[round(float(x), 3) + 0.0 for x in center],
                     note="auto (free): drag to move, right-drag to turn", _group="Free")
            if sp.get("on"):
                j["parent"] = sp["on"]
            return j, f"{j['name']}: free" + (f" ({'; '.join(how)})" if how else "")
        if kind in ("rotate", "hinge"):
            j["type"] = "revolute"
            src = None
            if "axis" in sp:
                axis, origin, src = _parse_axis(sp["axis"]), _center(mbb), "given"
            else:
                r = None
                if sp.get("pin"):
                    r = _given_pin(geo, sp["pin"])
                if r is None and kind == "hinge":
                    r = _pin_axis(geo, movers, fixed_pins)
                if r is None:
                    r = _own_axis(main, hinge=kind == "hinge")
                axis, origin, src = r
            axis = np.array(axis, float) / np.linalg.norm(axis)
            if kind == "hinge" and src.startswith("long edge") and "origin" not in sp:
                # no knuckle: try the 4 long edges of the box, keep the one that opens furthest
                ob = _obb(main.shape) if src.endswith("(own box)") else None
                if ob is not None:   # a turned lid: the long edges of its own box
                    c_, ax_, half_ = ob
                    k_ = int(np.argmax(half_))
                    th_ = int(np.argmin(half_))
                    o_ = [a for a in range(3) if a not in (k_, th_)][0]
                    edges = [c_ + so * half_[o_] * ax_[o_] + st_ * half_[th_] * ax_[th_] for so in (-1, 1) for st_ in (-1, 1)]
                else:
                    th = "XYZ".index(src[-1])
                    k = int(np.argmax(np.abs(axis)))
                    o = [a for a in range(3) if a not in (k, th)][0]
                    edges = []
                    for so in (0, 1):
                        for st_ in (0, 1):
                            org = _center(mbb)
                            org[o] = mbb[o + 3 * so]
                            org[th] = mbb[th + 3 * st_]
                            edges.append(org)
                best = None
                for org in edges:
                    grp = _Group(geo, search, exclude, _sweep_reach(geo, org, axis))
                    for sg in (1, -1):
                        v, h = _free(grp, "hinge", org, sg * axis, 120, 10)
                        if best is None or v > best[0] + 1e-6:
                            best = (v, org, sg * axis)
                origin, axis = best[1], best[2]
                src = "long edge (no knuckle found)"
            if "origin" in sp:
                origin = np.array(sp["origin"], float)
            how.append(f"axis from {src}")
            if "range" in sp:
                lo, hi = sp["range"]
            elif kind == "rotate":   # a knob or wheel turns round and round (it stopped at half a turn in the viewer and SC)
                lo, hi = home - 180, home + 180
                j["wrap"] = True
            else:
                hw = _on_axis(geo, movers, fixed, origin, axis)
                if hw:
                    exclude |= set(hw)
                    how.append("hinge hardware not checked: " + ", ".join(sorted({_base(n) for n in hw})[:4]))
                grp = _Group(geo, search, exclude, _sweep_reach(geo, origin, axis))
                top = float(sp.get("max", 180))
                if abs(home) < 1e-9:
                    a, ha = _free(grp, "hinge", origin, axis, top, 5)
                    b, hb = _free(grp, "hinge", origin, -axis, top, 5)
                    if b > a:  # open the free way round as positive
                        axis, a, b, ha, hb = -axis, b, a, hb, ha
                    lo, hi = 0, round(a, 1)
                    how.append(f"opens {hi} deg" + (f" until it hits {ha}" if ha else " (free)"))
                else:
                    # exported open: closing (joint -> 0) lays the part back against the rest of the model
                    if _closed_score(geo, main, fixed, exclude, origin, axis, home, size) < \
                            _closed_score(geo, main, fixed, exclude, origin, -axis, home, size):
                        axis = -axis
                    up, hu = _free(grp, "hinge", origin, axis, max(0.0, top - home), 5)
                    dn, hd = _free(grp, "hinge", origin, -axis, max(0.0, home), 5)
                    lo, hi = round(home - dn, 1), round(home + up, 1)
                    how.append(f"home {home:g} deg, closes to {lo:g}" + (f" (hits {hd})" if hd else "")
                               + f", opens to {hi:g}" + (f" (hits {hu})" if hu else " (free)"))
        else:
            j["type"] = "prismatic"
            origin = center
            if "axis" in sp:
                axis = _parse_axis(sp["axis"])
                line_o = _center(mbb)
            elif kind == "press":
                if _cyls(main.shape):
                    axis, line_o, _ = _own_axis(main)
                elif _obb(main.shape) is not None:   # a turned cap: its own thinnest direction
                    axis, line_o, _ = _own_axis(main)
                else:
                    axis = np.zeros(3)
                    axis[int(np.argmin(np.array(mbb[3:]) - mbb[:3]))] = 1
                    line_o = _center(mbb)
            else:
                ob = _obb(main.shape)
                if ob is not None:   # a turned carriage / drawer slides along its own longest side
                    axis, line_o = ob[1][int(np.argmax(ob[2]))], ob[0]
                else:
                    ext = np.array(mbb[3:]) - mbb[:3]
                    axis = np.zeros(3)
                    axis[int(np.argmax(ext))] = 1
                    line_o = _center(mbb)
            axis = np.array(axis, float) / np.linalg.norm(axis)
            if kind == "press":
                # the cap's own cylinder on the axis: its radius and axial length
                own = [f for f in geo.cyl(main) if _line_dist(f, line_o, axis) < 0.2]
                r_cap = max((f["r"] for f in own if not f["concave"]), default=0.0)
                cap_len = max((f["t1"] - f["t0"] for f in own), default=0.0)
                # a fixed coaxial shank / plunger the cap sits on (not a housing: no wider than the cap)
                shank = [n for n in _on_axis(geo, movers, fixed, line_o, axis, convex_only=True, pad=0.05)
                         if r_cap and any(_line_dist(f, line_o, axis) < 0.2 and not f["concave"]
                                          and f["r"] <= 1.15 * r_cap for f in geo.cyl(geo.by[n]))]
                if shank:
                    exclude |= set(shank)
                    how.append("coaxial shank not checked: " + ", ".join(sorted({_base(n) for n in shank})[:3]))
            grp = _Group(geo, search, exclude, lambda m: size * (0.6 if kind == "press" else 3))
            if kind == "press":
                if "axis" not in sp:
                    # press into the assembly: towards the centre of the parts around it
                    pts = [(np.array(ob[:3]) + ob[3:]) / 2 for _, sc in grp.sc for _, ob, _ in sc.near] or \
                          [_center(geo.bb(o)) for o in fixed[:50]]
                    if not (pts and np.dot(np.mean(pts, axis=0) - center, axis) > 0):
                        axis = -axis
                if "travel" in sp:
                    t = float(sp["travel"])
                    how.append("travel given")
                else:
                    ext = cap_len or float(np.dot(np.array(mbb[3:]) - mbb[:3], np.abs(axis)))
                    lim = float(sp.get("max", max(0.5, min(5.0, 0.6 * ext))))
                    t, hit = _free(grp, "press", origin, axis, lim, 0.1)
                    if t < 0.2:
                        t = min(1.5, 0.3 * ext)
                        how.append(f"no free stroke found, {t:.1f} mm assumed")
                    else:
                        how.append(f"stroke {t:.2f} mm" + (f" to {hit}" if hit else " (free, capped)"))
                lo, hi = home, round(home + t, 2)
            else:
                if "range" in sp:
                    lo, hi = sp["range"]
                else:
                    top = float(sp.get("max", 3 * msize))
                    a, ha = _free(grp, "slide", origin, axis, top, msize / 40)
                    b, hb = _free(grp, "slide", origin, -axis, top, msize / 40)
                    if "axis" not in sp and a + b < 0.02 * msize:
                        # the longest side is blocked both ways (a drawer wider than deep, between the cabinet's
                        # sides): it slides along the side it is free along, longest first
                        ob = _obb(main.shape)
                        if ob is not None:
                            cands = [ob[1][i] for i in np.argsort(-ob[2])]
                        else:
                            cands = [np.eye(3)[i] for i in np.argsort(-(np.array(mbb[3:]) - mbb[:3]))]
                        for c in cands:
                            c = np.asarray(c, float)
                            if abs(abs(float(np.dot(c, axis))) - 1) < 1e-6:
                                continue
                            a2, ha2 = _free(grp, "slide", origin, c, top, msize / 40)
                            b2, hb2 = _free(grp, "slide", origin, -c, top, msize / 40)
                            if a2 + b2 >= 0.02 * msize:
                                axis, a, ha, b, hb = c, a2, ha2, b2, hb2
                                how.append("its longest side is blocked both ways: slides along the free side")
                                break
                    lo, hi = round(home - b, 2), round(home + a, 2)
                    how.append(f"travel {lo}..{hi} mm" + (f" (stops: {ha or '-'} / {hb or '-'})"))
        j.update(origin=[round(float(x), 3) + 0.0 for x in origin], axis=[round(float(x), 6) + 0.0 for x in axis],
                 min=lo, max=hi, home=home)
        if sp.get("on"):
            j["parent"] = sp["on"]
        if isinstance(sp.get("drive"), dict) and sp["drive"].get("part"):
            j["drive"] = {"joint": sp["drive"]["part"], "ratio": float(sp["drive"].get("ratio", 1))}
        j["note"] = f"auto ({kind}): " + ", ".join(how)
        j["_group"] = sp.get("group") or {"press": "Buttons", "rotate": "Knobs", "hinge": "Doors",
                                          "slide": "Slides"}[kind]
        return j, f"{j['name']}: {j['type']} {lo}..{hi} ({', '.join(how)})"

    if only is not None:   # a worker of _parallel: these entries only, as JSON
        _WORKER[step] = lambda k: one(*plan[k])
        return [[k, *_pack(*one(*plan[k]))] for k in only]
    keys, done = [], {}
    for k, (solids, sp, main, carried, why, riders) in enumerate(plan):
        group = solids + carried
        ck = None if sp["type"] == "free" else \
            cache.key(sp, group + list(riders), _union_bb([geo.bb(i) for i in group]), excluded(sp)[1],
                      why + [f"riders {len(riders)}"], float(sp.get("home", 0) or 0))
        keys.append(ck)
        hit = cache.get(ck)
        if hit:
            done[k] = hit
    todo = [k for k in range(len(plan)) if k not in done]

    def cost(k):   # the long searches first, so the last worker does not start one at the end (a sliding house door: 15 s)
        b = _union_bb([geo.bb(i) for i in plan[k][0] + plan[k][3]])
        return (plan[k][1]["type"] == "slide", float(np.linalg.norm(np.array(b[3:]) - b[:3])))
    done.update(_parallel(step, sorted((k for k in todo if plan[k][1]["type"] != "free"), key=cost, reverse=True),
                          lambda k: one(*plan[k])))
    for k in todo:
        if k not in done:
            done[k] = one(*plan[k])
    for k in range(len(plan)):
        j, note = done[k]
        joints.append(j)
        notes.append(note)
        cache.put(keys[k], j, note)
    cache.save()

    # parents / drives refer to a part name or prefix: map it to the joint that moves that part
    def joint_of(ref):
        for j in joints:
            if j["name"] == ref or ref in j["parts"]:
                return j["name"]
        for j in joints:
            if _hit(j["name"], [ref]):
                return j["name"]
        return None

    for j in joints:
        if j.get("parent"):
            p = joint_of(j["parent"])
            if p and p != j["name"]:
                j["parent"] = p
            else:
                notes.append(f"{j['name']}: 'on' {j['parent']} is not a moving part, ignored")
                j.pop("parent")
        if j.get("drive"):
            d = joint_of(j["drive"]["joint"])
            if d and d != j["name"]:
                j["drive"]["joint"] = d
            else:
                j.pop("drive")
    # a screw that drives a carriage by a ratio keeps its limits: turned round and round its value would jump back
    # by 360 deg and the carriage with it (a crank's loop is solved, not driven by a ratio, and keeps turning)
    geared = {j["drive"]["joint"] for j in joints if "ratio" in (j.get("drive") or {})}
    for j in joints:
        if j["name"] in geared:
            j.pop("wrap", None)
    _carry_inferred(geo, insts, joints, notes)
    _check_keys(insts, joints, notes)
    return joints, notes


MOTION_KEYS = {"type", "axis", "range", "with", "on", "home", "origin", "stroke", "pin", "max", "travel", "ignore",
               "drive", "group", "rod", "slider", "slider_with", "rod_with", "links"}


def _check_keys(insts, joints, notes):
    """Say when a parts.json key is not read, with the key that would be: a silent no-op leaves parts behind."""
    linked = {n for j in joints for n in j["parts"]}
    seen = set()
    for i in insts:
        info = i.info or {}
        k = _base(i.owner)
        if k in seen:
            continue
        seen.add(k)
        m = info.get("motion")
        if isinstance(m, dict):
            bad = sorted(set(m) - MOTION_KEYS)
            if bad:
                notes.append(f"WARNING parts.json {k}: motion key(s) {', '.join(bad)} not known (known: "
                             f"{', '.join(sorted(MOTION_KEYS))})")
        for key in ("with", "slider_with", "rod_with"):
            if info.get(key) and not m and i.name not in linked:
                notes.append(f"WARNING parts.json {k}: \"{key}\" on a part that does not move is not read; put "
                             f"\"with\" on the moving part (inside its \"motion\", or on a crank's slider / rod entry)")


def _carry_inferred(geo, insts, joints, notes):
    """A fixed part fitted into a bore of exactly one moving part (pin, bushing, bearing, screw, insert): its coaxial
    cylinder lies inside that part's box and no fixed part holds it the same way. It moves with that part; the note
    names it so a wrong guess is seen (keep it fixed with that joint's "ignore")."""
    owner_joint = {n: j for j in joints for n in j["parts"]}
    if not owner_joint:
        return
    tol = 0.5

    def inside(a, b):
        return all(a[k] >= b[k] - tol for k in range(3)) and all(a[k + 3] <= b[k + 3] + tol for k in range(3))

    def holds(m, i):
        if not inside(geo.bb(i), geo.bb(m)) or _vol(i.shape) >= _vol(m.shape):
            return False
        return any(_same_line(f, g) for f in geo.cyl(i) for g in geo.cyl(m))

    moving = [i for i in insts if i.name in owner_joint]
    # a part with parts.json "role": "anchor" holds the design (a main bearing in a case that is not modelled): it is
    # never carried, else nothing may stand still and SolidCraft has nothing to join the first joint to
    springs = {*_springs(insts), *(i.owner for i in insts if (i.info or {}).get("belt") or (i.info or {}).get("spring_rod"))}      # squeezed between two parts, or round them: carried by neither
    fixed = [i for i in insts if i.name not in owner_joint and not i.flexible and i.owner not in springs
             and (i.info or {}).get("role") != "anchor"]
    # only a part whose (held) box reaches into a moving part's box can lie inside it: the rest is not measured
    # (a house of 4600 solids: 355 000 box pairs before)
    for i in fixed:
        near = [m for m in moving if geo.near(i) and _overlap(geo.near(i), geo.bb(m), tol)]
        if not near:
            continue
        if not geo.cyl(i):
            # no bore to go by: a fixed part wholly inside a moving one would be left behind; say so
            hosts = sorted({owner_joint[m.name]["name"] for m in near
                            if inside(geo.bb(i), geo.bb(m)) and _vol(i.shape) < 0.5 * _vol(m.shape)})
            if hosts:
                notes.append(f"WARNING {i.name}: lies inside moving {', '.join(hosts)} but stays fixed; add it to "
                             f"that part's \"with\" if it belongs to it")
            continue
        js = {owner_joint[m.name]["name"]: owner_joint[m.name] for m in near if holds(m, i)}
        if len(js) != 1 or any(holds(o, i) for o in fixed
                               if o is not i and geo.near(o) and _overlap(geo.near(o), geo.bb(i), tol)):
            continue
        j = next(iter(js.values()))
        j["parts"].append(i.name)
        owner_joint[i.name] = j
        notes.append(f"{j['name']}: carries {i.name} (fitted in its bore, inferred)")


def _animations(joints):
    anims, groups = [], {}
    for j in joints:
        if "drive" not in j and j["type"] != "free":
            groups.setdefault(j["_group"], []).append(j)

    def h(j):
        return j.get("home", 0)

    def full(j):
        return j["max"] if abs(j["max"] - h(j)) >= abs(j["min"] - h(j)) else j["min"]

    for g, js in groups.items():
        n = len(js)
        if g == "Buttons" and n > 1:  # press one after another
            kf = [{"t": 0, "values": {j["name"]: h(j) for j in js}}]
            for k, j in enumerate(js):
                a, b = k / n, (k + 0.5) / n
                kf += [{"t": round(a, 4), "values": {j["name"]: h(j)}},
                       {"t": round((a + b) / 2, 4), "values": {j["name"]: full(j)}},
                       {"t": round(b, 4), "values": {j["name"]: h(j)}}]
            kf.append({"t": 1, "values": {j["name"]: h(j) for j in js}})
        else:
            # home -> max -> min -> home for a joint that can go both ways from home, else home -> end -> home
            two = [j for j in js if j["min"] < h(j) - 1e-6 and j["max"] > h(j) + 1e-6 and g != "Knobs"]
            one = [j for j in js if j not in two]
            kf = [{"t": 0, "values": {j["name"]: h(j) for j in js}}]
            if two:
                kf += [{"t": round(1 / 3, 4), "values": {j["name"]: j["max"] for j in two}},
                       {"t": round(2 / 3, 4), "values": {j["name"]: j["min"] for j in two}}]
            if one:
                kf.append({"t": 0.5, "values": {j["name"]: full(j) for j in one}})
            kf.append({"t": 1, "values": {j["name"]: h(j) for j in js}})
            kf.sort(key=lambda k: k["t"])
        if g == "Crank":    # one turn
            kf = [{"t": t, "values": {j["name"]: 360 * t for j in js}} for t in (0, 1)]
        anims.append({"name": g, "duration": max(2, min(12, 0.8 * n)) if g == "Buttons" else 4, "keyframes": kf})
    return anims


def _wants_animations(step):
    """Animations only on request: "animations": true at the top level of parts.json (kept over every rebuild)."""
    try:
        with open(core.variant_base(core.side_base(step)) + ".parts.json", encoding="utf-8") as fh:
            return json.load(fh).get("animations") is True
    except (OSError, ValueError):
        return False


def _chains(step, joints):
    """Energy chains from parts.json "chains" (the model script knows their path; the PC cannot guess it):
    [{"name", "drive": joint moving the moving end, "carrier": joint carrying the whole chain or null,
      "O", "U", "W": path frame in the exported pose, "R", "pitch", "n", "u_f", "u_m", "links": [[parts of link 1], ...],
      "cables": [parts]}]. Kept when the drive (and carrier) joint exists; the viewer lays the links out again."""
    pj = core.variant_base(core.side_base(step)) + ".parts.json"
    try:
        with open(pj, encoding="utf-8") as fh:
            chains = json.load(fh).get("chains") or []
    except (OSError, ValueError):
        return []
    names = {j["name"] for j in joints}
    return [c for c in chains if isinstance(c, dict) and c.get("drive") in names and (not c.get("carrier") or c["carrier"] in names)]


def _springs(insts):
    """{part: what cadtools.spring wrote about it} of the springs whose ends ride on two parts."""
    return {i.owner: i.info["spring"] for i in insts if isinstance((i.info or {}).get("spring"), dict) and len(i.info["spring"].get("ends") or []) == 2}


def spring_travel(step, joints):
    """([springs for the viewer], [what each does over the travel of the joint that squeezes it]): its length, its force, and when it is pressed
    solid, pulled too far or left loose."""
    from .linkage import poses
    insts = core.load(step)
    out, notes = [], []
    of = {p.split("#")[0]: j["name"] for j in joints for p in j.get("parts", [])}
    owners = {i.owner for i in insts}
    for name, s in _springs(insts).items():
        ends = [next((o for o in sorted(owners) if o == e), None) or next((o for o in sorted(owners) if o.startswith(e)), None) for e in s["ends"]]
        if None in ends:
            notes.append(f"WARNING {name}: no part {s['ends'][ends.index(None)]!r} for its end")
            continue
        a, b = (np.array([*s[k], 1.0]) for k in ("at", "to"))
        z = (b - a)[:3] / np.linalg.norm((b - a)[:3])
        x = np.array(s["x"], float)
        moved, best = [of.get(e) for e in ends], None
        for j in joints:
            if j.get("drive") or j.get("type") not in ("prismatic", "revolute") or j.get("min") is None or j.get("max") is None:
                continue
            rows, turn = [], 0.0
            home = float(j.get("home") or 0)
            grid = np.linspace(float(j["min"]), float(j["max"]), 73)
            for v in sorted({home, *grid.tolist()}, key=lambda v: (v < home, abs(v - home))):      # from home outwards, both ways
                T = poses(joints, j["name"], v)
                A, B = (T.get(m, np.eye(4)) if m else np.eye(4) for m in moved)
                if s["kind"] == "torsion":
                    if v == home or (rows and (rows[-1][0] >= home) and v < home):
                        turn = 0.0
                    q = (np.linalg.inv(A) @ B)[:3, :3] @ x
                    t = math.degrees(math.atan2(q @ np.cross(z, x), q @ x))
                    turn = t + 360 * round((turn - t) / 360)
                    rows.append((v, turn))
                else:
                    rows.append((v, float(np.linalg.norm((B @ b - A @ a)[:3]))))
            span = max(r[1] for r in rows) - min(r[1] for r in rows)
            if span > .01 and (best is None or span > best[0]):
                best = (span, j["name"], sorted(rows))
        out.append({**s, "part": name, "ends": ends})
        if best is None:
            notes.append(f"{name}: nothing moves its ends")
            continue
        _, jn, rows = best
        push = {"gas": lambda L: s["F0"] + s["R"] * (s["L0"] - L) if L <= s["L0"] + .01 else 0.0, "compression": lambda L: max(0.0, s["R"] * (s["L0"] - L)), "extension": lambda L: s["F0"] + s["R"] * (L - s["L0"]) if L > s["L0"] else 0.0,
                "torsion": lambda t: s["M1"] + s["R"] * t}[s["kind"]]
        lo, hi = min(rows, key=lambda r: r[1]), max(rows, key=lambda r: r[1])
        u, f = ("deg", "Nmm") if s["kind"] == "torsion" else ("mm", "N")
        notes.append(f"{name}: over {jn} {rows[0][0]:g} .. {rows[-1][0]:g} it goes {lo[1]:.4g} .. {hi[1]:.4g} {u}, {push(lo[1]):.3g} .. {push(hi[1]):.3g} {f}")
        if s["kind"] == "gas" and (lo[1] < s["Ln"] - .3 or hi[1] > s["L0"] + .3):
            notes.append(f"WARNING {name}: the studs go from {lo[1]:.4g} to {hi[1]:.4g} mm, the gas spring from {s['Ln']:g} to {s['L0']:g}: it stops the motion or tears out")
        if s["kind"] == "compression" and lo[1] < s["Ln"] - .01:
            notes.append(f"WARNING {name}: pressed to {lo[1]:.4g} mm at {jn} = {lo[0]:.4g}, its turns touch below {s['Ln']:g} (solid at {s['Lc']:g}): a stop before that, or a spring with fewer turns")
        if s["kind"] == "compression" and hi[1] > s["L0"] + .01:
            notes.append(f"WARNING {name}: loose at {jn} = {hi[0]:.4g}: {hi[1]:.4g} mm of room, {s['L0']:g} mm long when free")
        if s["kind"] == "extension" and hi[1] > s["Ln"] + .01:
            notes.append(f"WARNING {name}: pulled to {hi[1]:.4g} mm at {jn} = {hi[0]:.4g}, it stays stretched beyond {s['Ln']:g}")
        if s["kind"] == "torsion" and push(hi[1]) > s["Mn"] * 1.001:
            notes.append(f"WARNING {name}: turned to {push(hi[1]):.4g} Nmm at {jn} = {hi[0]:.4g}, it takes {s['Mn']:g}")
        if s["kind"] == "torsion" and push(lo[1]) < -1e-6:
            notes.append(f"WARNING {name}: turned open at {jn} = {lo[0]:.4g}: a torsion spring works in the way that closes its turns (wind it the other way, or change its ends)")
    return out, notes


def generate(step, force=False):
    f = motion_file(step)
    if not force:
        try:
            with open(f, encoding="utf-8") as fh:
                if not json.load(fh).get("generated"):
                    return {"ok": False, "skipped": "hand-written motion.json exists (use --force)"}
        except (OSError, ValueError):
            pass
    try:                                       # springs and belts say how they move: what the script placed has to be in parts.json first
        from .scaffold import fill_parts_json
        fill_parts_json(step)
    except Exception:  # noqa: BLE001 - then the model moves without them
        pass
    joints, notes = build(step)
    odd = {_key_for(core.parts_info(step), i.owner): t for i in core.load(step) for m in [(i.info or {}).get("motion")] if m
           for t in [str(m if isinstance(m, str) else m.get("type", ""))] if t.lower() not in KINDS}
    notes = [f"WARNING parts.json {k}: motion type {t!r} not known (known: {', '.join(sorted(set(KINDS.values())))})" for k, t in odd.items()] + notes
    if not joints:
        try:
            with open(f, encoding="utf-8") as fh:
                generated = bool(json.load(fh).get("generated"))
        except (OSError, ValueError):
            generated = False
        if generated:   # our own output of definitions that are gone: do not leave an animation of parts that no longer move
            os.remove(f)
            return {"ok": True, "removed": f}
        return {"ok": False, "skipped": "no joint could be made", "notes": notes} if notes else {"ok": False, "skipped": "no part has a 'motion' key in parts.json"}
    anims = _animations(joints) if _wants_animations(step) else []
    for j in joints:
        j.pop("_group", None)
    data = {"generated": "cad4ai motion (from parts.json motion keys; regenerated on every rebuild)",
            "source_key": _key(step), "joints": joints}
    if anims:
        data["animations"] = anims
    chains = _chains(step, joints)
    if chains:
        data["chains"] = chains
    springs, said = spring_travel(step, joints)
    notes += said
    if springs:
        data["springs"] = springs
    belts = [{**d["belt"], "part": n} for n, d in core.parts_info(step).items() if isinstance((d or {}).get("belt"), dict)]
    if belts:
        data["belts"] = belts
    from . import fsutil
    text = json.dumps(data, indent=1)
    try:
        with open(f, encoding="utf-8") as fh:
            was = json.load(fh)
        same = {**was, "source_key": ""} == {**json.loads(text), "source_key": ""}
    except (OSError, ValueError, TypeError):
        same = False
    fsutil.atomic_write(f, text)
    return {"ok": True, "file": f, "joints": len(joints), "notes": notes, "same": same}   # same: nothing moves otherwise


def ensure(step):
    """Regenerate when stale; quiet no-op otherwise. Used by the hook and the viewer server."""
    try:
        if not needed(step):
            return None
        # one build at a time per model (the export hook and SolidCraft's own rebuild both ask): the second one waits
        # and finds the file up to date, instead of searching every joint again beside it with its own workers
        lk = os.path.join(core.CACHE, "motion", hashlib.sha1(os.path.abspath(motion_file(step)).lower().encode())
                          .hexdigest()[:20] + ".lock")   # not beside the model: nothing in the person's folder
        os.makedirs(os.path.dirname(lk), exist_ok=True)
        fd, res = core.lock(lk, lambda: None if needed(step) else {"ok": True, "same": True, "waited": True}, stale=600)
        if res is not None:
            return res
        try:
            return generate(step) if needed(step) else None
        finally:
            core.unlock(fd, lk)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
