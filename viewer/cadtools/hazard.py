"""Where a moving part closes on a finger, a hand or a body: every joint moved over its range, the gaps in front of it measured.

A place is a trap when the gap is wide enough at some moment for the finger (hand, body) to go in, one gets there from outside, and the motion
then closes it below the gap that ISO 13854 leaves for that part of the body. What drives the joint decides how bad it is: say it in motion.json
or parts.json as "force_N" (or "driven": true for a motor); a lid that a person closes by hand still pinches, only softly.
A joint is moved alone, so a part that moves by another joint is no obstacle, and a linkage (a crank with its rod) is named as not judged.
Not seen here: shearing between edges that pass each other closely, belts and gears drawing in, heat, sharp edges.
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
        linked = {str(j.get("name")) for j in joints if (j.get("drive") or {}).get("crank")}
        linked |= {str((j.get("drive") or {}).get("joint") or (j.get("drive") or {}).get("by") or "") for j in joints if str(j.get("name")) in linked} - {""}
        for j in joints:
            if str(j.get("name")) in linked:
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
                _closing(traps, j, gap, hit, at, speed * way, list(order), mw[K], rw, M, R, poses, info, dfm)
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
        return {"ok": True, "joints": len(joints), "traps": out, "not_judged": sorted(linked)}
    return core.cached(step, "hazard", f"{points}|{core.side_stamp(step, '.motion.json')}|{core.side_stamp(step, '.parts.json')}", go)


def _closing(traps, j, gap, hit, at, way, order, mover, still, M, R, poses, info, dfm):
    """The places where a gap wide enough to go in shrinks below what the body needs."""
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
            T = poses[si]
            rays = dfm._Rays(np.concatenate([R, M @ T[:3, :3].T + T[:3, 3]]))
            if not _reachable(rays, mid, way[si, k], thick):
                continue
            part = str(mover[k])
            q = {**core._info_for(info, part), **{x: j[x] for x in ("driven", "force_N") if x in j}}
            traps.append({"joint": j.get("name"), "part": part, "by": str(still[hit[se, k]]), "what": what, "opens": round(float(v[a])), "closes": round(float(v[b]), 1),
                          "needs": needs, "at": core.r(at[se, k].tolist(), 1), "driven": bool(q.get("driven") or q.get("motor")), "force_N": q.get("force_N")})
            break                                              # the first place says it; the next part of the body


def text(r, limit=6):
    L = []
    for t in r["traps"][:limit]:
        L.append(f"hazard: {t['part']} (joint {t['joint']}) closes on {t['by']} from {t['opens']} to {t['closes']:g} mm at {t['at']}: a {t['what']} fits in and is "
                 f"{'crushed' if t['driven'] else 'pinched'}; leave {t['needs']:g} mm, or keep it below {dict((b[0], b[1]) for b in BODY)[t['what']]:g}, cover it, or limit the force")
    if len(r["traps"]) > limit:
        L.append(f"hazard: {len(r['traps']) - limit} more: cad4ai hazard M")
    if r.get("not_judged"):
        L.append(f"hazard: not judged, they move as a linkage: {', '.join(r['not_judged'][:6])}")
    return L
