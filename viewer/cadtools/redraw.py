"""A reading of a foreign part (retrace.py) written down as a CadQuery script a person can change, and the few helpers such
a script uses. Coordinates near a side are written from that side (`L / 2 - 8`), equal holes are one parameter and one
pattern, steps are thicknesses on top of each other: a changed size takes along what a person expects it to."""
import math
import re

from .retrace import TOL, _area, _box, _dot, _key, _r

MANY = 9      # more levels than this are a list, not parameters


def _num(v):
    """Three decimals when that is the value, all of it when not: faces 0.000001 to 0.0001 mm apart are what OCCT's booleans fail on."""
    s = f"{_r(v, 3 if abs(v - round(v, 3)) < 2e-7 else 9):.9f}".rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


# ---------------------------------------------------------------- used by the scripts

def at(plane, x=0.0, y=0.0, z=0.0, x_dir=None, normal=None):
    """The plane moved to a point given in its own coordinates, turned to other directions of the model when asked."""
    import cadquery as cq
    return cq.Plane(origin=plane.toWorldCoords((x, y, z)), xDir=x_dir or plane.xDir, normal=normal or plane.zDir)


def outline(plane, start, *steps):
    """A closed outline on a plane: points are lines, ((x, y), (x, y)) an arc through the first to the second, a longer
    tuple a smooth curve through all."""
    import cadquery as cq
    w = cq.Workplane(plane).moveTo(*start)
    for k, s in enumerate(steps):
        last = k == len(steps) - 1
        if not isinstance(s[0], (tuple, list)):
            if not (last and math.dist(s, start) < 1e-6):
                w = w.lineTo(*s)
        elif len(s) == 2:
            w = w.threePointArc(*s)
        else:
            w = w.spline(s, includeCurrent=True)
    return w.close()


def edges_at(body, plane, points):
    """The edges of the body that run nearest to these points (coordinates of the plane), as a Workplane selection."""
    import cadquery as cq
    es, out = body.val().Edges(), []
    for p in points:
        q = plane.toWorldCoords(p)
        v = cq.Vertex.makeVertex(*q.toTuple())
        e = min(es, key=lambda x: (round(x.distance(v), 4), 0 if x.IsClosed() else (x.positionAt(.5) - q).Length))
        if not any(e.isSame(x) for x in out):
            out.append(e)
    return body.newObject(out)


def cone_trim(plane, x, y, z0, r0, z1, r1):
    """What a turning tool takes off the corners of an outline: all outside the cone from radius r0 at z0 to r1 at z1."""
    import cadquery as cq
    far = max(r0, r1)
    side = cq.Plane(origin=plane.toWorldCoords((x, y, 0)), xDir=plane.xDir, normal=tuple(-c for c in plane.yDir.toTuple()))
    pts = [(r0, z0), (r1, z1), (far, z0) if r1 > r0 else (far, z1)]
    return cq.Workplane(side).polyline(pts).close().revolve(360, (0, 0), (0, 1))


# ---------------------------------------------------------------- the writer

def hole_note(d):
    """What a hole of this diameter usually is."""
    from .std import THREAD
    out = [f"tapping hole of {m}" for m, row in THREAD.items() if abs(row[1] - d) < .011]
    out += [f"clearance for {m}" for m, row in THREAD.items() if any(abs(v - d) < .011 for v in row[2:5])]
    return " or ".join(out[:2])


class Script:
    def __init__(self):
        self.params, self.lines, self.n = [], [], {}

    def par(self, name, value, what):
        """A parameter; the same name again gets a number. -> its name"""
        k = self.n[name] = self.n.get(name, 0) + 1
        nm = name if k == 1 else f"{name}{'_' if name[-1].isdigit() else ''}{k}"
        while any(p[0] == nm for p in self.params):
            k += 1
            self.n[name] = k
            nm = f"{name}{'_' if name[-1].isdigit() else ''}{k}"
        self.params.append((nm, _r(value, 9), what))
        return nm

    def say(self, line):
        self.lines.append(line)


class Sizes:
    """Coordinates in one frame as expressions: +-L/2 at the sides, `L / 2 - 8` near them, a number near the middle."""

    def __init__(self, half=(), names=()):
        self.ax = list(zip(half, names))

    def x(self, v, k=0):
        if k >= len(self.ax) or not self.ax[k][1]:
            return _num(v)
        half, name = self.ax[k]
        s, d = ("-" if v < 0 else ""), half - abs(v)
        if abs(d) < 2 * TOL:
            return f"{s}{name} / 2"
        if 0 < d < .5 * half:
            return f"-({name} / 2 - {_num(d)})" if s else f"{name} / 2 - {_num(d)}"
        return _num(v)

    def p(self, q):
        return f"({self.x(q[0], 0)}, {self.x(q[1], 1)})"


def _kind(segs):
    """What a person would call the outline: ("circle", c, r) ("rect", c, l, w, r) ("slot", c, l, d, angle) ("polygon", c, d, n, angle) or None."""
    if segs[0][0] == "circle":
        return ("circle", segs[0][1], segs[0][2])
    lines, arcs = [s for s in segs if s[0] == "line"], [s for s in segs if s[0] == "arc"]
    if len(lines) + len(arcs) != len(segs):
        return None
    x0, y0, x1, y1 = _box(segs)
    c, lx, ly = ((x0 + x1) / 2, (y0 + y1) / 2), x1 - x0, y1 - y0
    flat = all(abs(s[1][0] - s[2][0]) < TOL or abs(s[1][1] - s[2][1]) < TOL for s in lines)
    if flat and len(lines) == 4 and len(arcs) in (0, 4):
        r = arcs[0][5] if arcs else 0.0
        full = lx * ly - (4 - math.pi) * r * r
        if all(abs(a[5] - r) < TOL for a in arcs) and abs(_true_area(segs) - full) < 1e-4 * full:
            return ("rect", c, lx, ly, r)
    if len(lines) == 2 and len(arcs) == 2 and abs(arcs[0][5] - arcs[1][5]) < TOL:
        a, b, r = arcs[0][4], arcs[1][4], arcs[0][5]
        if abs(math.dist(lines[0][1], lines[0][2]) - math.dist(a, b)) < 5 * TOL and abs(math.dist(a, arcs[0][2]) - r) < 5 * TOL:
            full = math.pi * r * r + 2 * r * math.dist(a, b)
            if abs(_true_area(segs) - full) < 1e-3 * full:
                return ("slot", ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.dist(a, b) + 2 * r, 2 * r, math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180)
    if not arcs and len(lines) in (3, 5, 6, 8):
        n = len(lines)
        m = tuple(sum(s[1][k] for s in lines) / n for k in (0, 1))
        rs = [math.dist(m, s[1]) for s in lines]
        ls = [math.dist(s[1], s[2]) for s in lines]
        if max(rs) - min(rs) < 5 * TOL and max(ls) - min(ls) < 5 * TOL:
            return ("polygon", m, 2 * rs[0], n, min(math.degrees(math.atan2(s[1][1] - m[1], s[1][0] - m[0])) % (360 / n) for s in lines))
    return None


def _true_area(segs):
    """With the bulges of the arcs."""
    if segs[0][0] == "circle":
        return _area(segs)
    pts = [s[1] for s in segs]
    a = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1])) / 2
    for s in segs:
        if s[0] == "arc":
            c, r = s[4], s[5]
            t0, tm, t1 = (math.atan2(p[1] - c[1], p[0] - c[0]) for p in (s[1], s[2], s[3]))
            ccw = (tm - t0) % (2 * math.pi) < (t1 - t0) % (2 * math.pi)
            w = (t1 - t0) % (2 * math.pi) if ccw else -((t0 - t1) % (2 * math.pi))
            a += r * r * (w - math.sin(w)) / 2
    return abs(a)


def _vec(v):
    return "(" + ", ".join(repr(_r(c, 12)) for c in v) + ")"


def _pattern(pts):
    """("grid", dx, dy, nx, ny, centre) / ("ring", r, start, n, centre) / None for equally spaced points."""
    if len(pts) < 2:
        return None
    cx, cy = ((min(p[k] for p in pts) + max(p[k] for p in pts)) / 2 for k in (0, 1))

    def places(k):      # the different coordinates, equal ones averaged: not rounded
        out = []
        for v in sorted(p[k] for p in pts):
            if out and v - out[-1][-1] < .01:
                out[-1].append(v)
            else:
                out.append([v])
        return [sum(v) / len(v) for v in out]
    xs, ys = places(0), places(1)

    def step(v):
        d = [b - a for a, b in zip(v, v[1:])]
        return (d[0] if d else 0.0) if not d or max(d) - min(d) < .015 else None
    dx, dy = step(xs), step(ys)
    if dx is not None and dy is not None and len(xs) * len(ys) == len(pts):
        return ("grid", dx, dy, len(xs), len(ys), (cx, cy))
    if len(pts) >= 3:
        m = tuple(sum(p[k] for p in pts) / len(pts) for k in (0, 1))
        r = [math.dist(m, p) for p in pts]
        t = sorted(math.degrees(math.atan2(p[1] - m[1], p[0] - m[0])) % 360 for p in pts)
        d = [b - a for a, b in zip(t, t[1:] + [t[0] + 360])]
        if max(r) - min(r) < .01 and max(d) - min(d) < .05:
            return ("ring", sum(r) / len(r), t[0], len(pts), m)
    return None


def _points(sc, sz, pts, pre):
    """Equal things at several points as a Workplane call: a pattern with its spacing as a parameter, or the list."""
    p = _pattern(pts)
    if p and p[0] == "grid":
        _, dx, dy, nx, ny, c = p
        a = sc.par(f"{pre}PITCH_X" if ny > 1 else f"{pre}PITCH", dx, "spacing of the holes along the length") if nx > 1 else "1"
        b = sc.par(f"{pre}PITCH_Y" if nx > 1 else f"{pre}PITCH", dy, "spacing of the holes across") if ny > 1 else "1"
        mid = "" if max(abs(c[0]), abs(c[1])) < TOL else f".center({sz.x(c[0], 0)}, {sz.x(c[1], 1)})"
        return f"{mid}.rarray({a}, {b}, {nx}, {ny})"
    if p:
        _, r, t0, n, c = p
        a = sc.par(f"{pre}PCD", 2 * r, "pitch circle of the holes")
        mid = "" if max(abs(c[0]), abs(c[1])) < TOL else f".center({sz.x(c[0], 0)}, {sz.x(c[1], 1)})"
        return f"{mid}.polarArray({a} / 2, {_num(t0)}, 360, {n})"
    if len(pts) == 1 and max(abs(c) for c in pts[0]) < TOL:
        return ""
    return f".pushPoints([{', '.join(sz.p(q) for q in pts)}])"


def _solid(sc, sz, plane, segs, z0, h, pre, what, own=None):
    """`own`: (length name, width name) when the outline is the one the frame is measured by."""
    k = _kind(segs)
    wp = f"cq.Workplane({plane if z0 == '0' else f'at({plane}, z={z0})'})"
    if k is None:
        out, last = [sz.p(segs[0][1])], None
        for s in segs:
            if s[0] == "line":
                last = sz.p(s[2])
            elif s[0] == "arc":
                last = f"({sz.p(s[2])}, {sz.p(s[3])})"
            else:
                last = "(" + ", ".join(sz.p(p) for p in [*s[2], s[3]]) + ")"
            out.append(last)
        return f"outline({plane if z0 == '0' else f'at({plane}, z={z0})'}, {', '.join(out)}).extrude({h})"
    c = k[1]
    mid = "" if max(abs(c[0]), abs(c[1])) < TOL else f".center({sz.x(c[0], 0)}, {sz.x(c[1], 1)})"
    if k[0] == "circle":
        d = own[0] if own else sc.par(f"{pre}D", 2 * k[2], f"diameter of a step of the {what}")
        return f"{wp}{mid}.circle({d} / 2).extrude({h})"
    if k[0] == "rect":
        a, b = own or (sc.par(f"{pre}L", k[2], f"length of the {what}"), sc.par(f"{pre}W", k[3], f"width of the {what}"))
        if k[4]:
            r = sc.par(f"{pre}R", k[4], f"corner radius of the {what}")
            return f"{wp}{mid}.placeSketch(cq.Sketch().rect({a}, {b}).vertices().fillet({r})).extrude({h})"
        return f"{wp}{mid}.rect({a}, {b}).extrude({h})"
    if k[0] == "slot":
        a, b = sc.par(f"{pre}L", k[2], f"length of the {what}"), sc.par(f"{pre}W", k[3], f"width of the {what}")
        return f"{wp}{mid}.slot2D({a}, {b}, {_num(k[4])}).extrude({h})"
    af = sc.par(f"{pre}AF", k[2] * math.cos(math.pi / k[3]), f"across flats of the {what}")
    return f"{wp}{mid}.transformed((0, 0, {_num(k[4])})).polygon({k[3]}, {af} / math.cos(math.pi / {k[3]})).extrude({h})"


def _write_stack(sc, t, plane, pre, name, top):
    big = max((o for _, _, ls in t["layers"] for o, _ in ls), key=_area)
    x0, y0, x1, y1 = _box(big)
    round_ = big[0][0] == "circle"
    what = "part" if top else name.replace("_", " ")
    if round_:
        L = W = sc.par(f"{pre}D", x1 - x0, f"diameter of the {what}")
    elif abs((x1 - x0) - (y1 - y0)) < TOL:
        L = W = sc.par(f"{pre}L", x1 - x0, f"side of the {what}")
    else:
        a, b = sorted((x1 - x0, y1 - y0), reverse=True)
        L, W = sc.par(f"{pre}L", a, f"length of the {what}"), sc.par(f"{pre}W", b, f"width of the {what}")
        if x1 - x0 < y1 - y0:
            L, W = W, L
    sz = Sizes(((x1 - x0) / 2, (y1 - y0) / 2), (L, W))
    zs = [0.0] + [b for _, b, _ in t["layers"]]
    if len(zs) == 2:
        T = [sc.par(f"{pre}T", zs[1], f"thickness of the {what}")]
    elif len(zs) <= MANY:
        T = [sc.par(f"{pre}T{i + 1}", b - a, f"height of step {i + 1} of the {what}") for i, (a, b) in enumerate(zip(zs, zs[1:]))]
    else:
        T = [_num(b - a) for a, b in zip(zs, zs[1:])]
    lvl = lambda z: min(range(len(zs)), key=lambda i: abs(zs[i] - z))  # noqa: E731

    def level(i):
        if not i:
            return "0"
        return " + ".join(T[:i]) if len(zs) <= MANY else _num(zs[i])

    def between(i, j):
        if i > j:
            return f"-({between(j, i)})"
        return " + ".join(T[i:j]) if len(zs) <= MANY else _num(zs[j] - zs[i])
    # outlines in the order in which they can be made: what holds another one first
    feats, open_ = [], {}
    for i, (_, _, ls) in enumerate(t["layers"]):
        now = {}
        loops = [("pad", o) for o, _ in ls] + [("cut", q) for _, inner in ls for q in inner]
        for kind, seg in loops:
            b = _box(seg)
            deep = sum(1 for k2, s2 in loops if s2 is not seg and _inside(b, _box(s2)) and _area(s2) > _area(seg))
            now[(kind, deep, _key(seg))] = seg
        for k in [k for k in open_ if k not in now]:
            feats.append(open_.pop(k))
        for k, seg in now.items():
            if k in open_:
                open_[k][3] = i + 1
            else:
                open_[k] = [k, seg, i, i + 1]
    feats += open_.values()
    feats.sort(key=lambda f: (f[0][1], f[0][0] == "cut", -_area(f[1]) * (zs[f[3]] - zs[f[2]])))
    groups, sizes = [], {}
    for (kind, deep, key), seg, a, b in feats:
        k = _kind(seg)
        same = (kind, deep, a, b, k[0], *(_r(v, 2) for v in k[2:])) if k and k[0] == "circle" else None
        g = next((g for g in groups if same and g[0] == same), None)
        if g:
            g[4].append(k[1])
        else:
            groups.append([same, kind, seg, (a, b), [k[1]] if same else None])
            sizes[id(groups[-1])] = k[2] if same else None
    first, nth = True, 0
    for gr in groups:
        same, kind, seg, (a, b), pts = gr
        z0, h = level(a), between(a, b)
        own = (L, W) if seg is big or _key(seg) == _key(big) else None
        if first:
            sc.say(f"{name} = {_solid(sc, sz, plane, seg, z0, h, pre, what, own)}")
            first = False
            continue
        op = "union" if kind == "pad" else "cut"
        blind = "" if kind == "pad" else " through" if (a, b) == (0, len(zs) - 1) else ", blind" if a == 0 or b == len(zs) - 1 else ""
        nth += 1
        if same:
            r = sizes[id(gr)]
            word = "boss" if kind == "pad" else "hole"
            note = hole_note(2 * r) if kind == "cut" else ""
            d = own[0] if own and kind == "pad" else sc.par(f"{pre}{word.upper()}_D", 2 * r, f"diameter of the {word}{'s' if len(pts) > 1 else ''}{blind}{': ' + note if note else ''}")
            wp = f"cq.Workplane({plane if z0 == '0' else f'at({plane}, z={z0})'})"
            sc.say(f"{name} = {name}.{op}({wp}{_points(sc, sz, pts, f'{pre}{word.upper()}_')}.circle({d} / 2).extrude({h}))")
        else:
            word = "pad" if kind == "pad" else "pocket"
            sc.say(f"{name} = {name}.{op}({_solid(sc, sz, plane, seg, z0, h, f'{pre}{word.upper()}{nth}_', word, own)})")
    lv = [(z, level(i)) for i, z in enumerate(zs)]
    for c in t.get("cones", []):
        off = _dot(t["frame"].o, t["n"])
        x, y, _ = t["frame"].local(c["at"])
        r1 = c["r0"] + c["k"] * (c["z1"] - c["z0"])
        sc.say(f"{name} = {name}.cut(cone_trim({plane}, {_num(x)}, {_num(y)}, {_z(lv, c['z0'] - off)}, {_num(c['r0'])}, {_z(lv, c['z1'] - off)}, {_num(r1)}))")
    return sz, lv


def _z(levels, z):
    v, e = min(levels, key=lambda q: abs(q[0] - z))
    d = z - v
    if abs(d) < 2 * TOL:
        return e
    if e == "0":
        return _num(z)
    return f"{e} {'+' if d > 0 else '-'} {_num(abs(d))}"


def _inside(a, b):
    return a[0] >= b[0] - TOL and a[1] >= b[1] - TOL and a[2] <= b[2] + TOL and a[3] <= b[3] + TOL


def _write_turned(sc, t, plane, pre, name, top):
    what = "part" if top else name.replace("_", " ")
    segs = [s for o, inner in t["profiles"] for w in (o, *inner) for s in w]
    ends = lambda s: (s[1], s[3] if s[0] in ("arc", "spline") else s[2])  # noqa: E731

    def different(vals):        # not rounded: 7.528 beside 7.5282 leaves a skin between two cuts
        out = []
        for v in sorted(vals):
            if not out or v - out[-1] > 2 * TOL:
                out.append(v)
        return out
    rs = different(s[1][0] for s in segs if s[0] == "line" and abs(s[1][0] - s[2][0]) < TOL and s[1][0] > TOL)[::-1]
    pts = [p for s in segs if s[0] != "circle" for p in ends(s)]
    if not rs:
        rs = [max(p[0] for p in pts)]
    zs = different([s[1][1] for s in segs if s[0] == "line" and abs(s[1][1] - s[2][1]) < TOL] + [min(p[1] for p in pts), max(p[1] for p in pts)])
    D = {r: sc.par(f"{pre}D{i + 1}" if len(rs) > 1 else f"{pre}D", 2 * r, f"diameter{' ' + str(i + 1) if len(rs) > 1 else ''} of the {what}" + (f": {hole_note(2 * r)}" if not top and hole_note(2 * r) else ""))
         for i, r in enumerate(rs)}
    if len(zs) <= MANY + 6:
        T = [sc.par(f"{pre}L{i + 1}" if len(zs) > 2 else f"{pre}L", b - a, f"length{' of step ' + str(i + 1) if len(zs) > 2 else ''} of the {what}") for i, (a, b) in enumerate(zip(zs, zs[1:]))]
        lv = [(z, " + ".join(T[:i]) if i else "0") for i, z in enumerate(zs)]
    else:
        lv = [(z, _num(z)) for z in zs]
    if zs[0] and abs(zs[0]) > TOL:
        lv = [(z, f"{_num(zs[0])} + {e}" if e != "0" else _num(zs[0])) for z, e in lv]

    def rad(x):
        if x < TOL:
            return "0"
        r = min(rs, key=lambda q: abs(q - x))
        d = x - r
        if abs(d) < 2 * TOL:
            return f"{D[r]} / 2"
        return f"{D[r]} / 2 {'+' if d > 0 else '-'} {_num(abs(d))}" if abs(d) < .3 * r else _num(x)
    p = lambda q: f"({rad(q[0])}, {_z(lv, q[1])})"  # noqa: E731
    out = []
    for o, inner in t["profiles"]:
        for w, hole in ((o, False), *((i, True) for i in inner)):
            if w[0][0] == "circle":
                e = f"cq.Workplane({plane}).center({rad(w[0][1][0])}, {_z(lv, w[0][1][1])}).circle({_num(w[0][2])}).revolve(360, (-({rad(w[0][1][0])}), 0), (-({rad(w[0][1][0])}), 1))"
            else:
                steps = [p(s[2]) if s[0] == "line" else f"({p(s[2])}, {p(s[3])})" if s[0] == "arc" else "(" + ", ".join(p(q) for q in [*s[2], s[3]]) + ")" for s in w]
                e = f"outline({plane}, {', '.join([p(w[0][1]), *steps])}).revolve(360, (0, 0), (0, 1))"
            out.append(("cut" if hole else "union", e))
    sc.say(f"{name} = {out[0][1]}")
    for op, e in out[1:]:
        sc.say(f"{name} = {name}.{op}({e})")
    return Sizes(), lv


def _same_shape(t):
    """What two lumps have in common when they are the same thing at two places."""
    if t["type"] == "turned":
        body = tuple(sorted(_key(o) for o, _ in t["profiles"]))
    else:
        body = tuple((_r(a, 2), _r(b, 2), tuple(sorted((_key(o), tuple(sorted(map(_key, inner)))) for o, inner in ls))) for a, b, ls in t["layers"])
    return (t["type"], tuple(_r(c, 5) for c in t["frame"].x), tuple(_r(c, 5) for c in t["frame"].n), body,
            tuple(tuple(_r(c, 3) for c in (*x["at"], x["size"])) for x in ()), len(t["lumps"]), len(t["edges"]), len(t["cones"]), _r(t["made"].Volume(), 3))


def _tree(sc, t, plane, pre, name, top=False):
    sz, lv = (_write_stack if t["type"] == "stack" else _write_turned)(sc, t, plane, pre, name, top)
    fr = t["frame"]

    def place(p):
        x, y, z = fr.local(p)
        if t["type"] == "turned":
            return f"{_num(x)}, {_z(lv, y) if t['type'] == 'turned' else _num(y)}, {_num(z)}"
        return f"{sz.x(x, 0)}, {sz.x(y, 1)}, {_z(lv, z)}"
    for w in t.get("edges", []):
        s = sc.par(f"{pre}{w['kind'].upper()}", w["size"], f"{'rounding' if w['kind'] == 'fillet' else 'chamfer'} of {len(w['at'])} edge{'s' if len(w['at']) > 1 else ''}")
        sc.say(f"{name} = edges_at({name}, {plane}, [{', '.join('(' + place(p) + ')' for p in w['at'])}]).{w['kind']}({s})")
    groups = []
    for sign, x in t.get("lumps", []):
        k = (sign, _same_shape(x))
        g = next((g for g in groups if g[0] == k), None)
        if g:
            g[2].append(x["frame"].o)
        else:
            groups.append((k, x, [x["frame"].o]))
    for (sign, _), x, where in groups:
        word = ("bore" if x["type"] == "turned" else "recess") if sign < 0 else ("collar" if x["type"] == "turned" else "rib")
        i = sc.n[f"#{word}"] = sc.n.get(f"#{word}", 0) + 1
        nm = f"{word}{i}"
        sc.say("")
        sc.say(f"# {word} {i}" + (f", {len(where)}x" if len(where) > 1 else ""))
        op = "cut" if sign < 0 else "union"
        f = x["frame"]
        tail = f"x_dir={_vec(f.x)}, normal={_vec(f.n)}"
        if len(where) > 1:
            sc.say(f"for x, y, z in [{', '.join('(' + place(p) + ')' for p in where)}]:")
            keep, sc.lines = sc.lines, []
            sc.say(f"{nm}_at = at({plane}, x, y, z, {tail})")
            _tree(sc, x, f"{nm}_at", f"{nm.upper()}_", nm)
            sc.say(f"{name} = {name}.{op}({nm})")
            sc.lines = keep + ["    " + q if q else q for q in sc.lines]
        else:
            sc.say(f"{nm}_at = at({plane}, {place(where[0])}, {tail})")
            _tree(sc, x, f"{nm}_at", f"{nm.upper()}_", nm)
            sc.say(f"{name} = {name}.{op}({nm})")


HEAD = '''"""{title}
Read from {source} by `cad4ai retrace`: {verdict}.
The sizes are read off the shape. What they are for (a fit, a thread, a gap) the shape does not say: put it into the comments."""
import math  # noqa: F401
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadquery as cq  # noqa: E402
import cadtools  # noqa: E402,F401
from cadtools.parts import place  # noqa: E402,F401
from cadtools.redraw import at, cone_trim, edges_at, original, outline, placed  # noqa: E402,F401
'''


def piece(tree, pre=""):
    """The script of one part: ([(parameter, value, what it is)], [lines that make `body`])."""
    sc = Script()
    f = tree["frame"]
    _tree(sc, tree, "base", pre, "body", top=True)
    used = set(re.findall(r"[A-Za-z_]\w*", "\n".join(sc.lines)))
    return [p for p in sc.params if p[0] in used], [f"base = cq.Plane(origin={_vec(f.o)}, xDir={_vec(f.x)}, normal={_vec(f.n)})", *sc.lines]


def block(params, name="Sizes"):
    """The parameters as source lines."""
    wide = max((len(f"{n} = {_num(v)}") for n, v, _ in params), default=0) + 2
    out = [f"# --- {name} ---"] if params else []
    for n, v, what in params:
        out.append(f"{n} = {_num(v) if '.' in _num(v) else _num(v) + '.0'}".ljust(wide) + f"  # {what} [mm]")
    return out


def run_piece(params, lines, change=None):
    """The solid the lines of a piece make, a size changed on the way when asked."""
    import cadquery as cq
    g = {"cq": cq, "math": math, "at": at, "cone_trim": cone_trim, "edges_at": edges_at, "outline": outline}
    g.update({n: float(_num(v)) for n, v, _ in params})
    g.update(change or {})
    exec(compile("\n".join(lines), "<retrace>", "exec"), g)  # noqa: S102 - lines written above, from numbers
    return g["body"].val()


def original(path, name):
    """A part as it is in the file it came from, in its own coordinates."""
    import cadquery as cq
    from . import native
    folder = native.folder_of(path) if native.is_native(path) else native.from_step(path)
    i = next(i for i in native.read_manifest(folder)["instances"] if i["name"] == name)
    return cq.Workplane(obj=cq.Shape.cast(native._shape_by_hash(folder, i["shape"])))


def placed(*m):
    """A place in the model from its 3x4 matrix, row by row; none: where the part was drawn."""
    import cadquery as cq
    from OCP.gp import gp_Trsf
    t = gp_Trsf()
    if m:
        t.SetValues(*m)
    return cq.Location(t)
