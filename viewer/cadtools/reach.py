"""Can the tool get at every screw and nut: the hex key in the socket, the socket or the spanner on the hex, with room to turn it.

`access` asks whether a screw comes out along its axis; this asks whether anyone can tighten it. A tool is a chain of balls with the sizes of
real ones (hex keys ISO 2936, open spanner with R = 7/8 s of ČSN 23 0605, sockets as sold), tried in every direction round the axis. One way that works is enough. What is in
the way counts as a fault only when it is a part the screw itself holds (it is there whenever the screw is tightened); any other part is
"later": tighten before that part goes on, and it has to come off for service.
"""
import math
import re

import numpy as np

from . import alike, bom, core, std

# ISO 2936 hex key: across flats -> (short leg, long leg) [mm]
KEY = {.9: (11, 33), 1.3: (13, 41), 1.5: (15.5, 46.5), 2: (18, 52), 2.5: (20.5, 58.5), 3: (23, 66), 4: (29, 74), 5: (33, 85), 6: (38, 96), 8: (44, 108), 10: (50, 122),
       12: (57, 137), 14: (70, 154), 17: (80, 177), 19: (89, 199)}
NO_TOOL = re.compile(r"washer|podlo[zž]|\bpin\b|kol[ií]k|circlip|pojist|seeger|rivet|n[yý]t|stud|závit.*ty[cč]|key(?!way)|pero|slot|t-?nut|insert|"
                     r"DIN ?(12[5-7]|47[12]|6799|6885|508|7)\b|ISO ?(70\d\d|2338|8734|8752|464)", re.I)      # not turned by a tool
SLACK = .15         # [mm] a touch is no obstacle
STEP = 10           # [deg] directions tried round the axis
FREE = {"key": 60, "ratchet": 30, "spanner": 30}      # [deg] of free turn to grip again (a spanner is turned over: 30)


def _rod(a, b, r):
    """Balls along a rod."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = max(2, int(math.ceil(np.linalg.norm(b - a) / r)) + 1)
    return a + (b - a) * np.linspace(0, 1, n)[:, None], np.full(n, float(r))


def _frame(z):
    x = np.cross(z, np.eye(3)[int(np.argmin(np.abs(z)))])
    x /= np.linalg.norm(x)
    return x, np.cross(z, x)


def _swing(tris, o, z, r_shank, h, arm, r_arm, turn, extra=None):
    """A tool standing h above o along z with an arm turned round z: (works, blockers {part: directions}). extra: more balls that must be free."""
    x, y = _frame(z)
    fixed = [_rod(o + z * (r_shank + .3), o + z * h, r_shank)] if h > r_shank + .3 else []
    fixed += extra or []
    n = 360 // STEP
    P, R, G = [], [], []
    for p, r in fixed:
        P.append(p), R.append(r), G.append(np.full(len(p), n))
    for k in range(n):
        a = math.radians(k * STEP)
        d = x * math.cos(a) + y * math.sin(a)
        p, r = _rod(o + z * h, o + z * h + d * arm, r_arm)
        P.append(p), R.append(r), G.append(np.full(len(p), k))
    hit = tris.hits(P, R, G, n + 1)
    if hit[n] >= 0:
        return False, {int(hit[n]): n}
    free = hit[:n] < 0
    run = best = 0
    for v in np.r_[free, free]:
        run = run + 1 if v else 0
        best = max(best, run)
    if min(best, n) * STEP > turn or best >= n:
        return True, {}
    by = {}
    for v in hit[:n][~free]:
        by[int(v)] = by.get(int(v), 0) + 1
    return False, by


class _Near:
    """The triangles of the other parts in the reach of one tool."""

    def __init__(self, scene, skip, o, size):
        T, lo, hi, who, _, runs = scene
        a, b = o - size, o + size
        near = []
        for (i, j), blo, bhi in zip(*runs):      # whole bodies first: a big machine has millions of triangles
            if not skip[who[i]] and (bhi >= a).all() and (blo <= b).all():
                near.append(i + np.flatnonzero(((hi[i:j] >= a) & (lo[i:j] <= b)).all(1)))
        m = np.concatenate(near) if near else np.zeros(0, int)
        self.T, self.lo, self.hi, self.who, self.skip = T[m], lo[m], hi[m], who[m], skip

    def hits(self, P, R, G, n):
        from . import _near
        return _near.hits(np.concatenate(P), np.concatenate(R) - SLACK, np.concatenate(G).astype(np.int64), n, self.T, self.lo, self.hi, self.who, self.skip)


def _drive(code):
    """(kind, across flats) from the designation of a screw or nut, or None: another head, not judged."""
    try:
        d = std.dims(code) if code else None
    except (ValueError, KeyError):
        d = None
    if not d or not d.get("size") or not d.get("std"):
        return None
    s, m = d["std"], str(d["size"]).split("x")[0]      # M16x1.5: the hex of M16
    for name, table, at in (("ISO 4762", std.ISO4762, 2), ("ISO 10642", std.ISO10642, 2), ("ISO 7380", std.ISO7380, 2)):
        if s == name and m in table:
            return "socket", table[m][at], None
    if s in ("ISO 4026", "ISO 4027", "ISO 4028", "ISO 4029") and m in std.SETSCREW:
        return "set", std.SETSCREW[m], None
    if s in ("ISO 4017", "ISO 4014") and m in std.ISO4017:
        return "hex", *std.ISO4017[m][:2]
    if s in ("ISO 4032", "ISO 4035", "ISO 7040", "ISO 10511", "ISO 8673", "ISO 8675") and m in std.ISO4032:
        return "nut", std.ISO4032[m][0], None
    return None


def _ends(shape, kind):
    """[(point on the axis at the end, direction out, length of the head)] where a tool can go on."""
    g = alike.signature(shape)
    if not g:
        return []
    o, z = np.array(g["o"]), np.array(g["z"])
    a, b = g["span"]
    if kind in ("set", "nut"):
        return [(o + z * b, z), (o + z * a, -z)]
    V = np.asarray(core.mesh(shape, .1)[0], float) - o      # the head is where the widest points are
    h = V @ z
    w = np.linalg.norm(V - h[:, None] * z, axis=1)
    return [(o + z * b, z)] if h[w > .9 * w.max()].mean() > (a + b) / 2 else [(o + z * a, -z)]


def _tools(kind, s, k, o, z, near):
    """Try the tools for one end: (works with, blockers)."""
    why = {}

    def ask(name, *a, **kw):
        ok, by = _swing(near, o, z, *a, **kw)
        if ok:
            return name
        for p, n in by.items():
            why[p] = why.get(p, 0) + n
        return None
    if kind in ("socket", "set"):
        short, long_ = KEY.get(s) or (6 * s + 8, 14 * s + 20)
        r, deep = s * .577, .5 * s
        for name, h, arm in (("hex key", short - deep, long_), ("hex key, long leg in the screw", long_ - deep, short)):
            if ask(name, r, h, arm, r, FREE["key"]):
                return name, {}
        grip = _rod(o + z * (long_ + 25), o + z * (long_ + 105), 14)
        if ask("hex driver with a handle", r, long_ + 10, 0.01, r, 0, extra=[grip]):
            return "hex driver with a handle", {}
        return None, why
    R, x, y = .7 * s + 1.2, *_frame(z)
    ring = [(x * math.cos(a) + y * math.sin(a)) * (R - 1) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
    top = max(26, 1.6 * s)
    deep = k or .8 * s
    wall = np.array([o + q + z * h for q in ring for h in np.r_[np.arange(1.4 - deep, top, 2.0), top]])
    sock = [(wall, np.full(len(wall), 1.0))]
    arm = 9 * s + 60
    for name, h in (("socket and ratchet", top + 12), ("socket, extension and ratchet", top + 120)):
        if ask(name, 7, h, arm, 9, FREE["ratchet"], extra=sock):
            return name, {}
    mid, n = o - z * deep / 2, 360 // STEP      # an open spanner from the side, halfway up the head
    r = min(.2 * s, deep * .45)
    P, Q, G = [], [], []
    for i in range(n):
        t = math.radians(i * STEP)
        d = lambda u: x * math.cos(t + u) + y * math.sin(t + u)      # noqa: E731
        jaw = np.array([mid + d(u) * (.875 * s - r) for u in np.linspace(-2.1, 2.1, 15)])
        p, q = _rod(mid + d(0) * s, mid + d(0) * (8 * s + 50), r)
        P += [jaw, p]
        Q += [np.full(len(jaw), r), q]
        G += [np.full(len(jaw) + len(p), i)]
    hit = near.hits(P, Q, G, n)
    free = hit < 0
    run = best = 0
    for v in np.r_[free, free]:
        run = run + 1 if v else 0
        best = max(best, run)
    if min(best, n) * STEP > FREE["spanner"]:
        return "open spanner", {}
    for v in hit[~free]:
        why[int(v)] = why.get(int(v), 0) + 1
    return None, why


def _scene(step):
    model = core.load(step)
    names = sorted({i.owner for i in model})
    at = {n: k for k, n in enumerate(names)}
    T, who = [], []
    for i in model:
        if i.flexible:
            continue
        V, F = core.mesh(i.shape, .1)
        if len(F):
            T.append(np.asarray(V, float)[np.asarray(F)])
            who.append(np.full(len(F), at[i.owner]))
    ends = np.r_[0, np.cumsum([len(t) for t in T])]
    runs = [(int(a), int(b)) for a, b in zip(ends, ends[1:])], [t.min((0, 1)) for t in T], [t.max((0, 1)) for t in T]
    T = np.ascontiguousarray(np.concatenate(T))
    return (T, T.min(1), T.max(1), np.concatenate(who).astype(np.int64), names, runs), at


def check(step):
    """{"checked", "ways" {tool: screws}, "blocked": [{part, by, kind: design | later}], "other": heads not judged}"""
    def go():
        from .attach import contacts
        info, model = alike.info(step), core.load(step)
        scene, at = _scene(step)
        chain = bom._chains(step)
        touch = {}
        for a, b, _, _ in contacts(step):
            touch.setdefault(a, set()).add(b)
            touch.setdefault(b, set()).add(a)
        ways, blocked, other, seen, n = {}, [], [], set(), 0
        for i in model:
            if i.owner in seen or i.type != "fastener":
                continue
            seen.add(i.owner)
            e = info.get(i.owner) or i.info or {}
            d = _drive(e.get("standard") or alike.scaffold.known(i.owner).get("standard"))
            if not d:
                if not NO_TOOL.search(f"{i.owner} {e.get('standard', '')}"):
                    other.append(i.owner)
                continue
            kind, s, k = d
            ends = _ends(i.shape, kind)
            if not ends:
                other.append(i.owner)
                continue
            n += 1
            skip = np.zeros(len(at), bool)
            skip[at[i.owner]] = True
            why = {}
            for o, z in ends:
                way, by = _tools(kind, s, k, o, z, _Near(scene, skip, o, 14 * s + 260))
                if way:
                    break
                for p, c in by.items():
                    why[p] = why.get(p, 0) + c
            if way:
                ways[way] = ways.get(way, 0) + 1
                continue
            names = [scene[4][p] for p in sorted(why, key=lambda p: -why[p])]
            # without the parts that can be put on later: does the tool fit then?
            held = {at[x] for x in touch.get(i.owner, ()) if x in at and x not in chain}      # an energy chain only lies there, it is put in last
            only = np.ones(len(at), bool)
            only[list(held)] = False
            only[at[i.owner]] = True
            tries = [_tools(kind, s, k, o, z, _Near(scene, only, o, 14 * s + 260)) for o, z in ends]
            free = any(w for w, _ in tries)
            if not free:
                names = [scene[4][p] for p in sorted({p for _, by in tries for p in by}, key=lambda p: -sum(by.get(p, 0) for _, by in tries))]
            blocked.append({"part": i.owner, "by": names[:4], "kind": "later" if free else "design"})
        return {"ok": True, "checked": n, "ways": ways, "blocked": blocked, "other": other}
    return core.cached(step, "reach", "v2", go)


def text(r, limit=6):
    des, later = [b for b in r["blocked"] if b["kind"] == "design"], [b for b in r["blocked"] if b["kind"] == "later"]
    L = []
    if des:
        L.append(f"reach: {len(des)} screw(s) / nut(s) no tool can turn: move them, give the tool a pocket or a hole, or take another head")
        L += [f"  {b['part']}: in the way {', '.join(b['by'][:3])}" for b in des[:limit]]
    if later:
        L.append(f"reach: {len(later)} can be tightened only before another part goes on, e.g. " + "; ".join(f"{b['part']} before {b['by'][0]}" for b in later[:3]))
    if not L:
        L.append(f"reach: OK (a tool fits and turns on all {r['checked']} screws and nuts)" if r["checked"] else "reach: nothing checked (no screw or nut with a known head)")
    if r["other"]:
        L.append(f"reach: {len(r['other'])} not judged, their head is not known: {', '.join(r['other'][:4])}{' …' if len(r['other']) > 4 else ''}")
    return L


def warm():
    """Compile the kernel (once per version, assemble.warm() asks for it)."""
    T = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], float)
    scene = (T, T.min(1), T.max(1), np.zeros(1, np.int64), ["a"], ([(0, 1)], [T.min((0, 1))], [T.max((0, 1))]))
    _swing(_Near(scene, np.zeros(1, bool), np.zeros(3), 50), np.zeros(3), np.array([0, 0, 1.0]), 1, 5, 9, 1, 60)
