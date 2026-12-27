"""Any flat linkage that moves in one way: toggle clamps, scissors, four and six bars, a lid on two arms (motion kind "linkage").

    "HANDLE": {"motion": {"type": "linkage", "links": ["ARM_", ["LINK_", "KNOB"], {"part": "SLED", "slide": [1, 0, 0]}]}}

Only the bodies are named, a list is one body of several parts. The pivots are found from the holes and pins the bodies share;
what is not named and holds a pivot stands still. The closed loop is then followed step by step both ways (the poses of all
bodies at once, along the curve and not along one angle: a clamp passes its dead centre), until something collides, a range
ends or the loop has closed. The result is ordinary joints: one drives, the others follow it by a table

    "drive": {"joint": "LINK_L", "table": [[driver value, own value], ...]}

which the viewer, the checks and `value()` below read between its lines."""
import math

import numpy as np

from . import core

SAME = 0.1          # [mm] two axes this near are one pivot
STEP = 1.5          # [deg] the fastest body turns at most this much from one pose to the next
CHECK = 4.0         # [deg] between two collision tests
MAX_TURN = 400.0    # [deg]


def value(table, x):
    """The follower's value at the driver value x."""
    xs, ys = zip(*table)
    return float(np.interp(x, xs, ys))


def follow(drive, x, home=0.0):
    """The value of a joint with this "drive" when its driver is at x (a crank's own solve is not here: it stays at home)."""
    if drive.get("table"):
        return value(drive["table"], x)
    if drive.get("crank"):
        return home
    return x * float(drive.get("ratio", 1)) + float(drive.get("offset") or 0)


def poses(joints, driver, x):
    """{joint name: 4x4} of a driver at value x and of all that follow it (joints of one motion.json)."""
    from .stand import _matrix
    by = {j["name"]: j for j in joints}
    out = {}

    def at(n, deep=0):
        if n in out:
            return out[n]
        j, d = by[n], by[n].get("drive") or {}
        v = x if n == driver else follow(d, x, float(j.get("home") or 0)) if d.get("joint") == driver else float(j.get("home") or 0)
        T = np.array(_matrix(j, v - float(j.get("home") or 0)), float)
        if j.get("parent") in by and deep < 16:
            T = at(j["parent"], deep + 1) @ T
        out[n] = T
        return T
    goes = {j["name"] for j in joints if j["name"] == driver or (j.get("drive") or {}).get("joint") == driver}
    while True:                                   # what sits on a moving joint goes with it
        more = {j["name"] for j in joints if j.get("parent") in goes} - goes
        if not more:
            break
        goes |= more
    for n in sorted(goes):
        at(n)
    return out


class _Bad(ValueError):
    pass


def _names(e):
    if isinstance(e, dict):
        e = e.get("part")
    return [e] if isinstance(e, str) else list(e or [])


def _foot(f, d, u, v):
    p = np.array(f["foot"], float)
    return np.array([p @ u, p @ v])


def _span(f, d, bb):
    """How far along the axis a part reaches: pivots of two mechanisms on one line are not one."""
    lo = [min(bb[k] * d[k], bb[k + 3] * d[k]) for k in range(3)]
    hi = [max(bb[k] * d[k], bb[k + 3] * d[k]) for k in range(3)]
    return sum(lo), sum(hi)


def pivots(geo, bodies, rest):
    """(axis, plane x, plane y, [(point, body a, body b)], {body: [carried parts]}). Body -1 stands still."""
    votes = {}
    for k, b in enumerate(bodies):
        for i in b:
            for f in geo.cyl(i):
                d = np.array(f["dir"], float)
                d = d / np.linalg.norm(d)
                d = d if d[int(np.argmax(np.abs(d)))] > 0 else -d
                key = tuple(np.round(d, 3))
                votes.setdefault(key, [d, set()])[1].add(k)
    if not votes:
        raise _Bad("the links have no round holes or pins")
    best, found = None, None
    for d, _ in sorted(votes.values(), key=lambda v: -len(v[1]))[:4]:
        u = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < .9 else np.array([1.0, 0, 0])
        u = u / np.linalg.norm(u)
        v = np.cross(d, u)
        lines = []          # [point, {body: (lo, hi)}, [rest parts on it]]
        def put(i, k):
            for f in geo.cyl(i):
                if abs(abs(np.dot(f["dir"], d)) - 1) > 1e-4:
                    continue
                p = _foot(f, d, u, v)
                ln = next((x for x in lines if np.linalg.norm(x[0] - p) < SAME), None)
                if ln is None:
                    if k < 0:
                        continue            # a line only parts that stand still have is no pivot
                    ln = [p, {}, []]
                    lines.append(ln)
                if k >= 0:
                    ln[1][k] = True
                elif i.name not in ln[2]:
                    ln[2].append(i.name)
        for k, b in enumerate(bodies):
            for i in b:
                put(i, k)
        for i in rest:
            put(i, -1)
        pins, carried, ground = [], {}, set()
        for p, on, others in lines:
            ks = sorted(on)
            if len(ks) >= 2:
                pins += [(p, a, b) for a, b in zip(ks, ks[1:])]
            if others and len(ks) == 1:
                ground.update(others)
        for p, on, others in lines:         # a ring or pin on a pivot of two links goes with the first of them, a frame does not
            ks = sorted(on)
            stay = [n for n in others if n in ground]
            if len(ks) >= 2:
                for n in others:
                    if n not in ground:
                        carried.setdefault(ks[0], []).append(n)
                if any(not _loose(geo, n) for n in stay):      # the frame holds this pivot too
                    pins.append((p, ks[0], -1))
            elif len(ks) == 1 and stay and any(not _loose(geo, n) for n in stay):
                pins.append((p, ks[0], -1))
        if best is None or len(pins) > best:
            best, found = len(pins), (d, u, v, pins, carried)
    return found


def _loose(geo, name):
    """A fastener or washer: it sits on a pivot but does not make it stand still by itself."""
    i = next(i for i in geo.insts if i.name == name)
    return i.type in ("fastener", "seal", "spring")


class Plane:
    """The bodies as flat rigid bodies: pose (x, y, turn) each, pivots two equations, a slide two."""

    def __init__(self, n, pins, slides):
        self.n, self.pins, self.slides = n, pins, slides

    def f(self, q):
        out = []

        def at(k, p):
            if k < 0:
                return p
            x, y, t = q[3 * k:3 * k + 3]
            c, s = math.cos(t), math.sin(t)
            return np.array([c * p[0] - s * p[1] + x, s * p[0] + c * p[1] + y])
        for p, a, b in self.pins:
            out += list(at(a, p) - at(b, p))
        for k, d in self.slides:
            out += [q[3 * k + 2] * self.size, -d[1] * q[3 * k] + d[0] * q[3 * k + 1]]
        return np.array(out)

    def jac(self, q):
        m, h = len(self.f(q)), 1e-6
        J = np.zeros((m, len(q)))
        for c in range(len(q)):
            e = np.zeros(len(q))
            e[c] = h
            J[:, c] = (self.f(q + e) - self.f(q - e)) / (2 * h)
        return J

    def tangent(self, q, like):
        _, s, vt = np.linalg.svd(self.jac(q) / self.scale[None, :])
        t = vt[-1] / self.scale
        t = t / max(abs(t[2::3]).max(), abs(t.reshape(-1, 3)[:, :2]).max() / self.size, 1e-12)
        return -t if like is not None and (t * self.scale) @ (like * self.scale) < 0 else t

    def close(self, q, t):
        """Back onto the curve, square to the tangent t."""
        for _ in range(12):
            r = self.f(q)
            if abs(r).max() < 1e-9 * self.size:
                return q
            A = np.vstack([self.jac(q), (t * self.scale ** 2)[None, :]])
            q = q - np.linalg.lstsq(A, np.append(r, 0.0), rcond=None)[0]
        return q if abs(self.f(q)).max() < 1e-5 * self.size else None


def _moved(shape, T):
    from OCP.gp import gp_Trsf
    from OCP.TopLoc import TopLoc_Location
    t = gp_Trsf()
    t.SetValues(*T[0], *T[1], *T[2])
    return shape.Moved(TopLoc_Location(t))


def _pose(q, k, d, u, v):
    """4x4 of body k: turn about the plane's normal, shift in the plane."""
    x, y, t = q[3 * k:3 * k + 3]
    c, s = math.cos(t), math.sin(t)
    B = np.array([u, v, d]).T
    R = B @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]]) @ B.T
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = R, u * x + v * y
    return T


class _Clash:
    """Do moving bodies meet each other or what stands still, more than they did at home?"""

    def __init__(self, geo, bodies, still, d, u, v):
        self.geo, self.bodies, self.d, self.u, self.v = geo, bodies, d, u, v
        self.home, self.pairs = {}, []
        solid = lambda ps: [i for i in ps if not i.flexible]  # noqa: E731
        B = [solid(b) for b in bodies]
        for a in range(len(B)):
            for i in B[a]:
                for b in range(a + 1, len(B)):
                    self.pairs += [(i, a, j, b) for j in B[b]]
                self.pairs += [(i, a, j, -1) for j in still if not j.flexible]
        # along the axis nothing ever moves: parts in different layers cannot meet
        self.pairs = [p for p in self.pairs if self._layer(p[0], p[2])]

    def _layer(self, i, j):
        (a0, a1), (b0, b1) = _span(None, self.d, self.geo.bb(i)), _span(None, self.d, self.geo.bb(j))
        return min(a1, b1) - max(a0, b0) > .02

    def at(self, q):
        from .motion import TOL, _common
        T = [_pose(q, k, self.d, self.u, self.v) for k in range(len(self.bodies))]
        moved, boxes = {}, {}

        def get(i, k):
            if k < 0:
                return i.shape, self.geo.bb(i)
            if i.name not in moved:
                moved[i.name] = _moved(i.shape, T[k])
                boxes[i.name] = core.bbox(moved[i.name], False)
            return moved[i.name], boxes[i.name]
        for i, a, j, b in self.pairs:
            (s1, b1), (s2, b2) = get(i, a), get(j, b)
            if any(b1[k + 3] < b2[k] or b2[k + 3] < b1[k] for k in range(3)):
                continue
            key = (i.name, j.name)
            if key not in self.home:
                x, y = self.geo.bb(i), self.geo.bb(j)
                self.home[key] = 0.0 if any(x[k + 3] < y[k] or y[k + 3] < x[k] for k in range(3)) else _common(i.shape, j.shape)
            if _common(s1, s2) > self.home[key] + max(TOL, .02):
                return f"{i.name} meets {j.name}"
        return None


def build(geo, solids, sp, taken):
    """(joints, note) of one linkage; ValueError with the reason when it does not move in one way."""
    from .motion import _hit
    insts = geo.insts
    bodies, slides, used = [list(solids)], [], {i.name for i in solids}

    def of(pats):
        got = [i for i in insts if i.name not in used and i.name not in taken and _hit(i.name, pats)]
        used.update(i.name for i in got)
        return got
    own = [sp["with"]] if isinstance(sp.get("with"), str) else list(sp.get("with") or [])
    if own:
        bodies[0] += of(own)
    links = sp.get("links") or []
    links = [links] if isinstance(links, (str, dict)) else links
    if not links:
        raise _Bad("\"links\" is missing: the other moving bodies, each a name prefix or a list of them")
    for e in links:
        got = of(_names(e))
        if not got:
            raise _Bad(f"no part is called {_names(e)}")
        if isinstance(e, dict) and e.get("slide"):
            slides.append((len(bodies), np.array(e["slide"], float)))
        bodies.append(got)
    still = [i for i in insts if i.name not in used and i.name not in taken]
    d, u, v, pins, carried = pivots(geo, bodies, still)
    for k, names in carried.items():
        bodies[k] += [i for i in still if i.name in names]
        still = [i for i in still if i.name not in names]
    grew = True
    while grew:         # a split pin sits across its pin, a nut's washer on the nut: small parts go with the only thing they touch
        grew = False
        for i in [i for i in still if _loose(geo, i.name)]:
            near = lambda j: all(geo.bb(i)[k] - .1 <= geo.bb(j)[k + 3] and geo.bb(j)[k] - .1 <= geo.bb(i)[k + 3] for k in range(3))  # noqa: B023,E731
            on = {k for k, b in enumerate(bodies) for j in b if _loose(geo, j.name) and near(j)}
            if len(on) == 1 and not any(j is not i and _loose(geo, j.name) and near(j) for j in still):
                bodies[on.pop()].append(i)
                still.remove(i)
                grew = True
    n = len(bodies)
    flat = []
    for k, s in slides:
        w = np.array([s @ u, s @ v])
        if np.linalg.norm(w) < .99 * np.linalg.norm(s):
            raise _Bad("a slide has to lie in the plane of the linkage")
        flat.append((k, w / np.linalg.norm(w)))
    free = 3 * n - 2 * (len(pins) + len(flat))
    names = [b[0].owner for b in bodies]
    where = "; ".join(f"{names[a]} - {'the frame' if b < 0 else names[b]}" for _, a, b in pins)
    P = Plane(n, pins, flat)
    P.size = max([np.linalg.norm(p - pins[0][0]) for p, _, _ in pins] + [1.0]) if pins else 1.0
    P.scale = np.array([1.0 / P.size, 1.0 / P.size, 1.0] * n)
    if not pins or not (any(b < 0 for _, _, b in pins) or flat):
        raise _Bad(f"no link is held by a part that stands still (pivots found: {where or 'none'})")
    rank = np.linalg.matrix_rank(P.jac(np.zeros(3 * n)) / P.scale[None, :], tol=1e-5)
    if 3 * n - rank != 1:
        raise _Bad(f"{3 * n - rank} ways to move instead of one (by count {free}): {n} bodies, pivots {where}"
                   + ("; name more links or let one of them slide" if 3 * n - rank > 1 else "; a pivot too many, or two on one line"))
    clash = _Clash(geo, bodies, still, d, u, v)
    lo_hi = sp.get("range")
    ends, why = [], []
    t0 = P.tangent(np.zeros(3 * n), None)
    for way in (1, -1):
        q, t, path, turned, since = np.zeros(3 * n), way * t0, [np.zeros(3 * n)], 0.0, 0.0
        reason = "limit of the search"
        while turned < MAX_TURN:
            q2 = P.close(q + t * math.radians(STEP), t)
            if q2 is None:
                reason = "the links cannot go further"
                break
            t = P.tangent(q2, t)
            step = math.degrees(abs((q2 - q)[2::3]).max())
            since += step
            turned += step
            if since >= CHECK:
                hit = clash.at(q2)
                if hit:
                    b = q2
                    while len(path) > 1 and clash.at(path[-1]):         # back to the last free pose, then between the two
                        b = path.pop()
                    a = path[-1]
                    for _ in range(6):
                        m = P.close((a + b) / 2, t)
                        if m is None:
                            break
                        a, b = (a, m) if clash.at(m) else (m, b)
                    path.append(a)
                    reason = hit
                    break
                since = 0.0
            q = q2
            path.append(q)
            if turned > 350 and abs(np.sin((q[2::3]) / 2)).max() < .02:
                reason = "goes round"
                break
        ends.append(path)
        why.append(reason)
        if reason == "goes round":
            break
    path = [p for p in reversed(ends[1])][:-1] + ends[0] if len(ends) > 1 else ends[0]
    round_ = why[-1] == "goes round"
    path = [p for i, p in enumerate(path) if not i or abs(p - path[i - 1]).max() > 1e-7]
    Q = np.array(path)
    zero = next(i for i, p in enumerate(path) if not p.any())
    return _joints(P, Q, zero, bodies, names, pins, flat, d, u, v, round_, why, lo_hi, sp)


def _joints(P, Q, zero, bodies, names, pins, slides, d, u, v, round_, why, lo_hi, sp):
    n = len(bodies)
    held, tied = {}, set()      # body -> (kind, parent, point): the tree of joints, from the frame outwards
    for n_, (p, a, b) in enumerate(pins):
        if b < 0 and a not in held:
            held[a] = ("turn", -1, p)
            tied.add(n_)
    for k, w in slides:
        held.setdefault(k, ("slide", -1, w))
    while len(held) < n:
        more = [(n_, p, a, b) for n_, (p, a, b) in enumerate(pins) if b >= 0 and (a in held) != (b in held)]
        if not more:
            raise _Bad("a link hangs on nothing")
        n_, p, a, b = more[0]
        tied.add(n_)
        held[b if a in held else a] = ("turn", a if a in held else b, p)
    turn = np.degrees(Q[:, 2::3])
    val = {}
    for k, (kind, parent, p) in held.items():
        val[k] = Q[:, 3 * k:3 * k + 2] @ p if kind == "slide" else turn[:, k] - (turn[:, parent] if parent >= 0 else 0)

    def steady(k):
        s = np.diff(val[k])
        return len(s) and (s > 1e-6).all() or (s < -1e-6).all()
    roots = [k for k, h in held.items() if h[1] < 0 and steady(k)]
    if not roots:
        raise _Bad("no link on the frame moves one way all along; start the drawing nearer to the middle of the travel, or give \"range\"")
    key = 0 if 0 in roots else max(roots, key=lambda k: abs(val[k][-1] - val[k][0]) / (1 if held[k][0] == "turn" else P.size / 57.3))
    x = val[key]
    if x[-1] < x[0]:
        x, Q, turn, why = x[::-1], Q[::-1], turn[::-1], why[::-1]
        val = {k: w[::-1] for k, w in val.items()}
    r4 = lambda w: [round(float(c), 4) + 0.0 for c in w]  # noqa: E731
    mid = (_span(None, d, core.bbox(bodies[key][0].shape, False)))
    off = d * sum(mid) / 2
    point = lambda p: r4(u * p[0] + v * p[1] + off)  # noqa: E731
    lo, hi = float(x[0]), float(x[-1])
    if lo_hi:
        lo, hi = max(lo, float(lo_hi[0])), min(hi, float(lo_hi[1]))
    joints, order = [], [key] + [k for k in held if k != key]
    for k in sorted(order, key=lambda k: (k != key, _depth(held, k))):
        kind, parent, p = held[k]
        j = {"name": names[k], "type": "revolute" if kind == "turn" else "prismatic", "parts": [i.name for i in bodies[k]],
             "origin": point(p if kind == "turn" else np.zeros(2)),
             "axis": r4(d) if kind == "turn" else r4(u * p[0] + v * p[1]), "home": 0, "_group": "Linkage"}
        if parent >= 0:
            j["parent"] = names[parent]
        if k == key:
            j.update(min=round(lo, 3), max=round(hi, 3), note="auto (linkage): drives; " + ("goes round" if round_ else f"ends: {why[1] if len(why) > 1 else ''} / {why[0]}"))
            if round_:
                j["wrap"] = True
        else:
            tab = [[round(float(a), 4), round(float(b), 4)] for a, b in zip(x, val[k])]
            inside = [b for a, b in tab if lo - 1e-6 <= a <= hi + 1e-6] or [0]
            j.update(min=round(min(inside), 3), max=round(max(inside), 3), drive={"joint": names[key], "table": tab}, note="auto (linkage): follows")
        # the pivots that close the loop: an application with real joints needs them, a table does not
        shut = [{"with": names[b] if b >= 0 else None, "at": point(p)} for n_, (p, a, b) in enumerate(pins) if n_ not in tied and a == k]
        if shut:
            j["closes"] = shut
        joints.append(j)
    return joints, (f"{names[key]}: linkage of {n} bodies, {len(pins)} pivots, {names[key]} {lo:.1f} .. {hi:.1f}, "
                    + ", ".join(f"{j['name']} {j['min']:.0f} .. {j['max']:.0f}" for j in joints[1:]) + ("" if round_ else f"; ends: {' / '.join(why[::-1])}"))


def _depth(held, k):
    n = 0
    while held[k][1] >= 0:
        k, n = held[k][1], n + 1
    return n
