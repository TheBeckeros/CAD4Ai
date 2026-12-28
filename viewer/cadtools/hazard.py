"""Where a moving part closes on a finger, a hand or a body: every joint moved over its range, the gaps in front of it measured.

A place is a trap when the gap is wide enough at some moment for the finger (hand, body) to go in, one gets there from outside, and the motion
then closes it below the gap that ISO 13854 leaves for that part of the body. What drives the joint decides how bad it is: say it in motion.json
or parts.json as "force_N" (or "driven": true for a motor); a lid that a person closes by hand still pinches, only softly.
A joint is moved alone, so a part that moves by another joint is no obstacle; a crank, its rod and its slider move together. A linkage of another
kind is named as not judged.
A belt (cadtools.belt) draws a finger in where it runs onto its pulleys: said once for a belt whose run is open to the side.
Not seen here: shearing between edges that pass each other closely, gears drawing in, heat, sharp edges.
"""
import json

import numpy as np

from . import core

# (what, its thickness [mm]: goes in when the gap is at least this, the gap that is left free for it by ISO 13854, table 1)
BODY = (("finger", 12.0, 25.0), ("hand", 45.0, 100.0), ("body", 300.0, 500.0))
STEPS = 13
LEAST = 6.0            # [mm] a travel or closing smaller than this is a button, not a trap


def _groups(step):
    from . import motion
    try:
        with open(motion.motion_file(step), encoding="utf-8") as f:
            js = json.load(f).get("joints") or []
    except (OSError, ValueError):
        return []
    return [j for j in js if j.get("type") in ("prismatic", "revolute") and j.get("axis") and j.get("parts")]


def _soup(insts):
    """(triangles, their owner) of some parts."""
    T, who = [], []
    for i in insts:
        V, F = core.fine(i)
        if len(F):
            T.append(np.asarray(V, float)[np.asarray(F)])
            who += [i.owner] * len(F)
    return (np.concatenate(T), np.array(who)) if T else (np.zeros((0, 3, 3)), np.array([]))


def _points(T, n):
    """n points spread over the surface, with outward normals and the triangle each lies on."""
    c = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    a = np.linalg.norm(c, axis=1)
    k = np.nonzero(a > 1e-9)[0]
    rng = np.random.default_rng(0)
    k = rng.choice(k, n, p=a[k] / a[k].sum())
    u, v = rng.random(n), rng.random(n)
    m = u + v > 1
    u[m], v[m] = 1 - u[m], 1 - v[m]
    return T[k, 0] + (T[k, 1] - T[k, 0]) * u[:, None] + (T[k, 2] - T[k, 0]) * v[:, None], c[k] / a[k, None], k


def _round(P, j):
    """Which points of a turning part have others at their radius and height all round the axis?"""
    z = np.array(j["axis"], float)
    z /= np.linalg.norm(z)
    w = P - np.array(j.get("origin") or [0, 0, 0], float)
    h = w @ z
    r = w - h[:, None] * z
    x = np.cross(z, np.eye(3)[int(np.argmin(np.abs(z)))])
    x /= np.linalg.norm(x)
    rad = np.linalg.norm(r, axis=1)
    a = np.floor((np.arctan2(r @ np.cross(z, x), r @ x) + np.pi) / (np.pi / 5)).astype(int) % 10
    s = max(4.0, .12 * float(rad.max()))
    out = np.zeros(len(P), bool)
    for k in range(len(P)):
        near = (np.abs(rad - rad[k]) < s) & (np.abs(h - h[k]) < 2 * s)
        out[k] = len(np.unique(a[near])) >= 9
    return out


def _reachable(rays, p, d, thick):
    """Does something `thick` get to p from outside, across the closing direction d?"""
    x = np.cross(d, np.eye(3)[int(np.argmin(np.abs(d)))])
    x /= np.linalg.norm(x)
    y = np.cross(d, x)
    for t in np.arange(12) * np.pi / 6:
        w = np.cos(t) * x + np.sin(t) * y
        side = np.cross(d, w)
        if all(not rays.hits(p + s * 0.45 * thick * side + r * 0.35 * thick * d, w) for s in (-1, 0, 1) for r in (-1, 1)):
            return True
    return False


def check(step, points=700):
    """{"joints": n, "traps": [{joint, part, by, what, opens, closes, needs, at, travel, driven}]}"""
    def go():
        from . import dfm, stand
        model = [i for i in core.load(step) if not i.flexible and i.type not in ("fastener", "bearing", "seal", "spring")]
        info, traps, joints = core.parts_info(step), [], _groups(step)
        moving = {str(p).split("#")[0] for j in joints for p in j["parts"]}
        tied = lambda j: set(j.get("drive") or {}) & {"crank", "table"}  # noqa: E731
        linked = {str(j.get("name")) for j in joints if tied(j)}
        linked |= {str((j.get("drive") or {}).get("joint") or (j.get("drive") or {}).get("by") or "") for j in joints if str(j.get("name")) in linked} - {""}
        done = set()
        for j in joints:
            follow = [f for f in joints if tied(f) and (f["drive"].get("joint") or f["drive"].get("by")) == j.get("name")]
            if follow and _linkage(traps, j, follow, model, info, points):
                linked -= {str(x.get("name")) for x in (j, *follow)}
                done |= {str(x.get("name")) for x in (j, *follow)}
        belts = {n: d["belt"] for n, d in info.items() if isinstance((d or {}).get("belt"), dict)}
        round_ = {i.owner for i in model if i.owner in belts}
        model = [i for i in model if i.owner not in round_]    # it runs with its wheels: no wall they close on
        for j in joints:
            if str(j.get("name")) in linked | done:
                continue
            names = {str(p).split("#")[0] for p in j["parts"]}
            lo, hi, home = float(j.get("min") or 0), float(j.get("max") or 0), float(j.get("home") or 0)
            mover, rest = [i for i in model if i.owner in names], [i for i in model if i.owner not in moving]
            if not mover or not rest or hi - lo < (LEAST if j["type"] == "prismatic" else 3):
                continue
            if j["type"] == "revolute" and hi - lo >= 359:
                hi = lo + 330.0
            (M, mw), (R, rw) = _soup(mover), _soup(rest)
            if not len(M) or not len(R):
                continue
            P, N, K = _points(M, points)
            if j["type"] == "revolute":                        # what is as round as a wheel sweeps no gap shut: only what sticks out of it does
                out_ = ~_round(P, j)
                if out_.sum() < 10:
                    continue
                P, N, K = P[out_], N[out_], K[out_]
            poses = [stand._matrix(j, v - home) for v in np.linspace(lo, hi, STEPS)]
            at = np.array([P @ T[:3, :3].T + T[:3, 3] for T in poses])
            nor = np.array([N @ T[:3, :3].T for T in poses])
            still = dfm._Rays(R)
            face = np.cross(R[:, 1] - R[:, 0], R[:, 2] - R[:, 0])
            face /= np.maximum(np.linalg.norm(face, axis=1), 1e-12)[:, None]
            speed = np.gradient(at, axis=0)
            speed /= np.maximum(np.linalg.norm(speed, axis=2), 1e-9)[:, :, None]
            gap, hit = np.full((STEPS, len(P)), np.inf), np.full((STEPS, len(P)), -1)
            for way in (1, -1):                                  # closing one way, then the other
                for s in range(STEPS):
                    d = way * speed[s]
                    for k in np.nonzero((d * nor[s]).sum(1) > 0.5)[0]:      # the face looks where it goes
                        h = still.hits(at[s, k] + 0.01 * nor[s, k], d[k])
                        if h and h[0][0] < 600:
                            gap[s, k], hit[s, k] = h[0][0] * abs(float(face[h[0][1]] @ d[k])), h[0][1]       # across the gap, not along the way
                order = range(STEPS) if way == 1 else range(STEPS - 1, -1, -1)
                _closing(traps, j, gap, hit, at, speed * way, list(order), mw[K], rw,
                         lambda s, poses=poses, R=R, M=M: dfm._Rays(np.concatenate([R, M @ poses[s][:3, :3].T + poses[s][:3, 3]])), info)
                gap[:], hit[:] = np.inf, -1
        best, rank = {}, {b[0]: k for k, b in enumerate(BODY)}
        for t in traps:                                        # one line for a joint, a neighbour and a part of the body
            key = (t["joint"], t["by"], t["what"])
            if key not in best or t["closes"] < best[key]["closes"]:
                best[key] = t
        for t in list(best.values()):                          # where a hand is caught, a finger is too: said once
            if any(b["joint"] == t["joint"] and b["by"] == t["by"] and rank[b["what"]] > rank[t["what"]] and b["closes"] <= t["closes"] + 5 for b in best.values()):
                del best[(t["joint"], t["by"], t["what"])]
        out = sorted(best.values(), key=lambda t: (not t["driven"], -rank[t["what"]], t["closes"]))
        return {"ok": True, "joints": len(joints), "traps": out, "not_judged": sorted(linked), "nips": _nips(step, belts, joints)}
    return core.cached(step, "hazard", f"{points}|{core.side_stamp(step, '.motion.json')}|{core.side_stamp(step, '.parts.json')}", go)


def _nips(step, belts, joints):
    """[{belt, wheels, at, open}] of belts a hand gets to where they run onto a wheel: nothing covers the place from most sides."""
    from . import belt, dfm
    moving, out = {str(p).split("#")[0] for j in joints for p in j["parts"]}, []
    for n, b in belts.items():
        if not set(b["wheels"]) & moving:
            continue
        T, _ = _soup([i for i in core.load(step) if i.owner != n and i.owner not in b["wheels"] and not i.flexible])
        o, u, a = (np.array(b[k], float) for k in ("o", "u", "axis"))
        v = np.cross(a, u)
        segs, L = belt.path([(*c, r) for c, r in zip(b["c"], b["r"])])
        rays, bad = dfm._Rays(T) if len(T) else None, []
        for w, g in zip(b["wheels"], segs[::2]):
            for s in (g[1] - 6, g[1] + abs(g[4] * g[6]) + 6):      # a little before the belt meets the wheel, on either side of it
                x, y = belt.point(segs, L, s, -4 if g[4] > 0 else 4)
                p = o + x * u + y * v
                ways = [np.cos(q) * c * u + np.sin(q) * c * v + h * a for q in np.arange(12) * np.pi / 6 for h, c in ((.3, .954), (-.3, .954), (.8, .6), (-.8, .6), (.99, .14), (-.99, .14))]
                free = float(np.mean([not rays.hits(p, d) for d in ways])) if rays else 1.0
                if free > .15:
                    bad.append((free, w, core.r(p.tolist(), 1)))
        if bad:
            out.append({"belt": n, "wheels": sorted({w for _, w, _ in bad}), "at": max(bad)[2], "open": round(max(bad)[0], 2)})
    return out


def _closing(traps, j, gap, hit, at, way, order, mover, still, world, info):
    """The places where a gap wide enough to go in shrinks below what the body needs. world(s): the rays of everything at pose s."""
    g = gap[order]
    for what, thick, needs in BODY:
        for k in np.nonzero(np.isfinite(g).sum(0) >= 2)[0]:
            s = np.nonzero(np.isfinite(g[:, k]))[0]
            v = g[s, k]
            a = int(v.argmax())
            if v[a] < thick or a == len(v) - 1:
                continue
            b = a + int(v[a:].argmin())
            if v[b] >= min(needs, 0.75 * v[a]) or v[a] - v[b] < LEAST:
                continue
            si, se = order[s[a]], order[s[b]]
            mid = at[si, k] + way[si, k] * min(v[a] / 2, thick)
            if not _reachable(world(si), mid, way[si, k], thick):
                continue
            part = str(mover[k])
            q = {**core._info_for(info, part), **{x: j[x] for x in ("driven", "force_N") if x in j}}
            traps.append({"joint": j.get("name"), "part": part, "by": str(still[hit[se, k]]), "what": what, "opens": round(float(v[a])), "closes": round(float(v[b]), 1),
                          "needs": needs, "at": core.r(at[se, k].tolist(), 1), "driven": bool(q.get("driven") or q.get("motor")), "force_N": q.get("force_N")})
            break                                              # the first place says it; the next part of the body


def _crank(c, deg):
    """4x4 of the slider and of the rod when the crank has turned by `deg`: the pin goes round, the wrist stays on its line, the rod keeps its length."""
    from .stand import _matrix
    o, ax, pin, wrist, line = (np.array(c[k], float) for k in ("center", "axis", "pin", "wrist", "slide"))
    ax, line = ax / np.linalg.norm(ax), line / np.linalg.norm(line)
    T = _matrix({"type": "revolute", "axis": ax, "origin": o.tolist()}, deg)
    p, long = T[:3, :3] @ pin + T[:3, 3], np.linalg.norm(wrist - pin)
    d = wrist - p
    b = d @ line
    q = b * b - (d @ d - long * long)
    if q < 0:
        return None                                            # it does not go round
    x = -b + np.sqrt(q) * (1 if (wrist - pin) @ line >= 0 else -1)
    slider = np.eye(4)
    slider[:3, 3] = line * x
    e, f = wrist - pin, wrist + line * x - p
    turn = np.degrees(np.arctan2(np.cross(e, f) @ ax, e @ f))
    rod = _matrix({"type": "revolute", "axis": ax, "origin": pin.tolist()}, turn)
    rod[:3, 3] += p - pin
    return slider, rod


def _linkage(traps, driver, followers, model, info, points, steps=24):
    """A crank with what hangs on it, all moving at once; every part against all that do not move with it. False when it is of another kind."""
    from . import dfm, stand
    table = all(f["drive"].get("table") for f in followers)
    if not table and (driver.get("type") != "revolute" or any(not (f["drive"].get("crank") or {}).get("wrist") for f in followers)):
        return False
    role = {str(p).split("#")[0]: 0 for p in driver["parts"]}
    for k, f in enumerate(followers, 1):
        role.update({str(p).split("#")[0]: k for p in f["parts"]})
    span = min(float(driver.get("max") or 360) - float(driver.get("min") or 0), 360.0)
    poses = []
    if table:                                                  # any flat linkage: every body at every pose
        from . import linkage
        for v in np.linspace(float(driver["min"]), float(driver["max"]), steps):
            at_ = linkage.poses([driver, *followers], driver["name"], v)
            poses.append([at_[driver["name"]], *(at_[f["name"]] for f in followers), np.eye(4)])
    for v in np.linspace(0, span, steps, endpoint=span < 359) if not table else ():
        T = [stand._matrix(driver, v)]
        for f in followers:
            two = _crank(f["drive"]["crank"], v)
            if two is None:
                return False
            T.append(two[1 if f["drive"].get("out") == "rod" else 0])
        poses.append([*T, np.eye(4)])                          # the last one stands still
    if poses and span >= 359 and not table:
        poses.append(poses[0])
    A, who = _soup(model)
    kind = np.array([role.get(n, len(followers) + 1) for n in who])
    P, N, K = _points(A[kind <= len(followers)], points)
    own, pk = who[kind <= len(followers)][K], kind[kind <= len(followers)][K]
    put = lambda X, k, T: np.einsum("nij,nj->ni", np.array([t[:3, :3] for t in T])[k], X) + np.array([t[:3, 3] for t in T])[k]  # noqa: E731
    at, nor = np.array([put(P, pk, T) for T in poses]), np.array([np.einsum("nij,nj->ni", np.array([t[:3, :3] for t in T])[pk], N) for T in poses])
    world, face = [], []
    for T in poses:
        W = np.stack([put(A[:, c], kind, T) for c in range(3)], 1)
        n = np.cross(W[:, 1] - W[:, 0], W[:, 2] - W[:, 0])
        world.append(dfm._Rays(W))
        face.append(n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None])
    gap, hit = np.full(at.shape[:2], np.inf), np.full(at.shape[:2], -1)
    move = np.gradient(at, axis=0)
    size = np.linalg.norm(move, axis=2)
    d = move / np.maximum(size, 1e-9)[:, :, None]
    for way in (1, -1):
        for s in range(len(poses)):
            for k in np.nonzero(((way * d[s] * nor[s]).sum(1) > 0.5) & (size[s] > 1e-6))[0]:
                for far, t in world[s].hits(at[s, k] + 0.01 * nor[s, k], way * d[s, k]):
                    if far > 600:
                        break
                    if kind[t] != pk[k]:
                        gap[s, k], hit[s, k] = far * abs(float(face[s][t] @ d[s, k])), t
                        break
        order = list(range(len(poses))) if way == 1 else list(range(len(poses) - 1, -1, -1))
        _closing(traps, driver, gap, hit, at, d * way, order, own, who, lambda s: world[s], info)
        gap[:], hit[:] = np.inf, -1
    return True


def text(r, limit=6):
    L = []
    for t in r["traps"][:limit]:
        L.append(f"hazard: {t['part']} (joint {t['joint']}) closes on {t['by']} from {t['opens']} to {t['closes']:g} mm at {t['at']}: a {t['what']} fits in and is "
                 f"{'crushed' if t['driven'] else 'pinched'}; leave {t['needs']:g} mm, or keep it below {dict((b[0], b[1]) for b in BODY)[t['what']]:g}, cover it, or limit the force")
    for n in r.get("nips") or []:
        L.append(f"hazard: {n['belt']} draws a finger in where it runs onto {', '.join(n['wheels'][:4])} (at {n['at']}): a guard over it, or a drive too weak to hurt")
    if len(r["traps"]) > limit:
        L.append(f"hazard: {len(r['traps']) - limit} more: cad4ai hazard M")
    if r.get("not_judged"):
        L.append(f"hazard: not judged, they move as a linkage: {', '.join(r['not_judged'][:6])}")
    return L
