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
    hit = tris.hits(P, R, G, n + 1, always=n)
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


def _bar(p, r):
    """A chain of balls for the picture: [[x, y, z] ..., radius]; a straight one by its ends."""
    a, b = p[0], p[-1]
    d = np.linalg.norm(b - a)
    straight = d > 1e-9 and np.linalg.norm(np.cross(p - a, (b - a) / d), axis=1).max() < 1e-6
    return {"p": np.round([a, b] if straight else p, 2).tolist(), "r": round(float(r[0]), 2), "rod": bool(straight)}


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
        self.T, self.lo, self.hi, self.who, self.skip, self.shown = T[m], lo[m], hi[m], who[m], skip, None

    def hits(self, P, R, G, n, always=-1):
        """always: the group of the balls that are there in every direction."""
        hit = self._hits(P, R, G, n)
        if self.shown is None:      # the first tool tried, in the direction with the most room: to be drawn
            turns = [k for k in range(n) if hit[k] < 0 and k != always] or [0]
            k = turns[len(turns) // 2]
            self.shown = [_bar(p, r) for p, r, g in zip(P, R, G) if g[0] in (k, always)]
        return hit

    def _hits(self, P, R, G, n):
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
    if s == "CONFIRMAT":
        return "socket", 4.0, None
    if s in ("WOODSCREW", "ISO 7045", "ISO 7046", "ISO 14580", "ISO 14581", "ISO 14583", "ISO 7049", "ISO 7050", "ISO 1207", "ISO 1580", "ISO 2009", "ISO 2010"):
        return "driver", max(3.0, .55 * float(d["d"]) if d.get("d") else 4.0), None      # a bit: cross, star or slot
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
    if kind == "driver":
        for name, a, b, r in (("screwdriver", 90, 195, 15), ("stubby screwdriver", 28, 85, 16)):
            if ask(name, s, a, 0.01, s, 0, extra=[_rod(o + z * (a + r), o + z * b, r)]):
                return name, {}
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
        V, F = core.fine(i)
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
            why, seen_by = {}, None
            for o, z in ends:
                near = _Near(scene, skip, o, 14 * s + 260)
                way, by = _tools(kind, s, k, o, z, near)
                seen_by = seen_by or near.shown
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
            blocked.append({"part": i.owner, "by": names[:4], "kind": "later" if free else "design", "show": seen_by})
        return {"ok": True, "checked": n, "ways": ways, "blocked": blocked, "other": other}
    return core.cached(step, "reach", "v4", go)


# a large adult hand without a glove [mm], rounded; not a table of a standard
FINGER = 8.0        # radius of a finger tip
FINGERS = 11.0      # radius of the fingers round a bar
PALM = 80.0         # width of four fingers
BITE = 4.0          # a knob is held by this much of its height
WRAP = 230          # [deg] free round a bar
CONTROL = [("button", re.compile(r"button|btn|tla[cč][ií]t|(?<![a-z])key_?cap|kl[aá]vesa", re.I)),
           ("knob", re.compile(r"knob|knofl[ií]k|dial(?![a-z])|to[cč][ií]tko|thumb.?wheel|handwheel|ru[cč]n[ií].?kolo", re.I)),
           ("handle", re.compile(r"handle|madlo|dr[zž]adlo|(?<![a-z])grip(?!per)", re.I))]
NOT_CONTROL = re.compile(r"screw|[sš]roub|bolt|(?<![a-z])nut|matic|washer|podlo[zž]|spring|pru[zž]in|pcb|cap_?screw|holder|dr[zž][aá]k|mount|base|housing|case|hole|M\d", re.I)


def _free_run(ok):
    run = best = 0
    for v in np.r_[ok, ok]:
        run = run + 1 if v else 0
        best = max(best, run)
    return min(best, len(ok)) * 360 / len(ok)


def _button(V, near, axes):
    """A finger tip on the button, coming from where it is pressed: (works, blockers)."""
    why = {}
    for d in axes:
        h = V @ d
        c = V[h > h.max() - .3]
        o = (c.min(0) + c.max(0)) / 2
        o = o + d * (h.max() - o @ d)
        p, r = _rod(o + d * FINGER, o + d * 60, FINGER)
        hit = near(o, 80).hits([p], [r], [np.zeros(len(p))], 1)[0]
        if hit < 0:
            return True, {}
        why[int(hit)] = why.get(int(hit), 0) + 1
    return False, why


def _axis(V):
    """Middle, main axes (longest first) and half sizes of a cloud of points."""
    c = (V.min(0) + V.max(0)) / 2
    lo_hi = V.max(0) - V.min(0)
    order = np.argsort(-lo_hi)
    return c, np.eye(3)[order], lo_hi[order] / 2


def _knob(shape, V, near):
    """Thumb and finger on opposite sides, with room to turn 60 degrees."""
    g = alike.signature(shape)
    if not g:
        return None, {}
    o, z = np.array(g["o"]), np.array(g["z"])
    h, w = (V - o) @ z, None
    w = np.linalg.norm(V - o - h[:, None] * z, axis=1).max()
    x, y = _frame(z)
    why, n = {}, 360 // STEP
    for end, d in ((h.max(), z), (h.min(), -z)):
        P, R, G = [], [], []
        for k in range(n):
            a = math.radians(k * STEP)
            q = o + (x * math.cos(a) + y * math.sin(a)) * (w + FINGER)
            p, r = _rod(q + z * end + d * (FINGER - BITE), q + z * end + d * 50, FINGER)
            P.append(p), R.append(r), G.append(np.full(len(p), k))
        hit = near(o + z * end, w + 90).hits(P, R, G, n)
        ok = hit < 0
        if _free_run(ok & np.roll(ok, n // 2)) >= 60:
            return True, {}
        for v in hit[~ok]:
            why[int(v)] = why.get(int(v), 0) + 1
    return False, why


def _handle(V, near):
    """Four fingers round the bar at one place along it: enough of the way round must be free (the palm or a rail's support takes the rest)."""
    c0, ax, half = _axis(V)
    if half[0] * 2 < PALM + 10:
        return None, {}      # two fingers' work, not judged
    n, why = 360 // STEP, {}
    room = half[0] - PALM / 2
    for s in np.linspace(-room, room, max(3, min(9, int(half[0] * 2 / PALM)))):
        c = c0 + ax[0] * s
        t = (V - c) @ ax[0]
        m = V[np.abs(t) < PALM / 2 + 1]
        if len(m) < 3:
            m = V      # a straight bar has points at its ends only
        u, v = (m - c) @ ax[1], (m - c) @ ax[2]
        c = c + ax[1] * (u.max() + u.min()) / 2 + ax[2] * (v.max() + v.min()) / 2
        e1, e2 = (u.max() - u.min()) / 2, (v.max() - v.min()) / 2
        P, R, G = [], [], []
        for k in range(n):
            a = math.radians(k * STEP)
            q = c + ax[1] * math.cos(a) * (e1 + FINGERS) + ax[2] * math.sin(a) * (e2 + FINGERS)
            w = PALM / 2 - FINGERS
            p, r = _rod(q - ax[0] * w, q + ax[0] * w, FINGERS)
            P.append(p), R.append(r), G.append(np.full(len(p), k))
        hit = near(c, 200).hits(P, R, G, n)
        if _free_run(hit < 0) >= WRAP:
            return True, {}
        for b in hit[hit >= 0]:
            why[int(b)] = why.get(int(b), 0) + 1
    return False, why


def hands(step):
    """{"checked": {kind: n}, "blocked": [{part, kind, by}]} for the controls, known by their names; one inside its own body counts by its other parts."""
    def go():
        from . import motion
        info, scene = alike.info(step), None
        press = {}
        try:
            import json
            with open(motion.motion_file(step), encoding="utf-8") as f:
                for j in json.load(f).get("joints") or []:
                    if j.get("type") == "prismatic" and j.get("axis"):
                        a = np.array(j["axis"], float)
                        a = a / np.linalg.norm(a) * (1 if (j.get("max") or 0) >= -(j.get("min") or 0) else -1)      # the way it goes in
                        press.update({p: [-a] for p in j.get("parts") or []})
        except (OSError, ValueError, KeyError):
            pass
        done, blocked, seen = {}, [], set()
        for i in core.load(step):
            kind = next((k for k, w in CONTROL if w.search(i.owner)), None)
            if not kind or i.owner in seen or NOT_CONTROL.search(i.owner) or (info.get(i.owner) or {}).get("type") in ("fastener", "bearing", "spring", "seal"):
                continue
            seen.add(i.owner)
            if scene is None:
                scene, at = _scene(step)
            skip = np.zeros(len(at), bool)
            skip[at[i.owner]] = True
            tried = []

            def near(o, size, skip=skip, tried=tried):
                tried.append(_Near(scene, skip, o, size))
                return tried[-1]
            V = np.asarray(core.fine(i)[0], float)
            if kind == "button":
                ok, by = _button(V, near, press.get(i.owner) or [d * s for d in np.eye(3)[::-1] for s in (1, -1)])
            else:
                ok, by = _knob(i.shape, V, near) if kind == "knob" else _handle(V, near)
            if ok is None:
                continue
            done[kind] = done.get(kind, 0) + 1
            if not ok:
                blocked.append({"part": i.owner, "kind": kind, "by": [scene[4][p] for p in sorted(by, key=lambda p: -by[p])][:3], "show": tried[0].shown})
        return {"ok": True, "checked": done, "blocked": blocked}
    return core.cached(step, "hands", f"v3:{core.side_stamp(step, '.motion.json')}", go)


HAND = {"button": f"a finger tip ({2 * FINGER:g} mm) does not get to it", "knob": "thumb and finger do not get round it far enough to turn it",
        "handle": f"no room for the fingers round it ({2 * FINGERS:g} mm)"}


def hand_text(r):
    if not r["checked"]:
        return []
    if not r["blocked"]:
        return ["hands: OK (" + ", ".join(f"{n} {k}{'s' if n > 1 else ''}" for k, n in r["checked"].items()) + ": fingers get there)"]
    return [f"hands: {len(r['blocked'])} control(s) out of reach"] + [f"  {b['part']}: {HAND[b['kind']]}, in the way {', '.join(b['by'])}" for b in r["blocked"][:6]]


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
