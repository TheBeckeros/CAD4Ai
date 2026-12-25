"""Does it stand, and what tips it over: support, centre of mass, tilt, a push at the top, a weight on the edge, doors open and drawers out.

Everything is one rigid body on a level floor, +Z up, not fixed to anything; it tips over the edge of the hull of its lowest points. Masses come
from volumes and materials, so a missing material (counted as steel) or an empty shell drawn solid moves the answer.
"""
import json
import math

import numpy as np

from . import core

G = 9.81
FLOOR = .05         # [mm] this close to the lowest point stands on the floor
TILT = 10.0         # [deg] IEC 60335-1, 20.1: a household appliance must stand on a plane inclined by this much


def _hull(P):
    """Convex hull of 2D points, anticlockwise (Andrew's chain)."""
    P = sorted({(round(float(x), 3), round(float(y), 3)) for x, y in P})
    if len(P) < 3:
        return P

    def half(pts):
        out = []
        for p in pts:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 1e-9:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(P) + half(P[::-1])


def _edges(H):
    """[(point, outward normal)] of the hull."""
    out = []
    for a, b in zip(H, H[1:] + H[:1]):
        d = np.array(b) - a
        n = np.linalg.norm(d)
        if n > 1e-6:
            out.append((np.array(a), np.array([d[1], -d[0]]) / n))
    return out


def _two(x):
    """Two digits that count: 0.23, 4.1, 820."""
    return float(f"{x:.2g}") if x else 0.0


def _side(n):
    a = math.degrees(math.atan2(n[1], n[0]))
    return ("+X", "+X+Y", "+Y", "-X+Y", "-X", "-X-Y", "-Y", "+X-Y")[int(round(a / 45)) % 8]


def _judge(mass, com, H, pts):
    """The worst edge: margin, tilt, push at the top, weight on the overhang. pts: all points of the model (x, y, z above the floor)."""
    edges = _edges(H)
    worst = None
    top = float(pts[:, 2].max())
    for a, n in edges:
        m = float((a - com[:2]) @ n)      # how far inside the edge the centre of mass is
        out = pts[:, :2] @ n - a @ n
        e = float(out.max())
        r = {"over": _side(n), "margin": round(m, 1), "tilt": round(math.degrees(math.atan2(m, com[2])), 1), "push_N": _two(mass * G * m / top),
             "overhang": round(max(e, 0), 1), "weight_kg": _two(mass * m / e) if e > 5 else None}
        if worst is None or r["margin"] / max(com[2], 1) < worst["margin"] / max(com[2], 1):
            worst = r
        if r["weight_kg"] is not None and (worst.get("least_kg") is None or r["weight_kg"] < worst["least_kg"]):
            worst["least_kg"], worst["least_at"] = r["weight_kg"], r["over"]
    return worst


def check(step, loads=None):
    """loads: {part: kg} put on top of a part. -> {"mass_kg", "com", "support", "home": {...}, "poses": [{joint, at, ...}], "assumed": parts counted as steel}"""
    from . import motion
    loads = loads or {}

    def go():
        P, M, C, owner, no_mat = [], [], [], [], set()
        info = core.parts_info(step)
        for i in core.load(step):
            V, F = core.fine(i)
            if not len(V):
                continue
            mat = (core._info_for(info, i.owner) or i.info or {}).get("material")
            if not mat:
                no_mat.add(i.owner)
            vol, _, com = core.props(i.shape)
            P.append(np.asarray(V, float))
            M.append(vol * core.density_of(mat) / 1e6)      # kg
            C.append(com)
            owner.append(i.owner)
        for n, kg in loads.items():
            k = [q for q, o in enumerate(owner) if o == n]
            if not k:
                raise ValueError(f"no part {n}")
            V = np.concatenate([P[q] for q in k])
            P.append(np.zeros((0, 3))), M.append(kg), owner.append(n)
            C.append([*(V.min(0) + V.max(0))[:2] / 2, V[:, 2].max()])
        M, C = np.array(M), np.array(C, float)
        floor = min(p[:, 2].min() for p in P if len(p))
        feet = np.concatenate([p[p[:, 2] < floor + FLOOR][:, :2] for p in P if len(p)])
        H = _hull(feet)
        area = abs(sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(H, H[1:] + H[:1]))) / 2 if len(H) > 2 else 0.0
        every = np.concatenate(P)
        box = np.prod(np.ptp(every[:, :2], axis=0))
        out = {"ok": True, "mass_kg": round(float(M.sum()), 3), "com": [round(float(x), 1) for x in M @ C / M.sum()], "support_mm2": round(area),
               "support_share": round(float(area / box), 3) if box else 0, "poses": [], "assumed": sorted(no_mat)}

        def pose(moved):
            """moved: {index: 4x4}"""
            c, pts = C.copy(), []
            for k, p in enumerate(P):
                if k in moved:
                    T = moved[k]
                    c[k] = T[:3, :3] @ c[k] + T[:3, 3]
                    p = p @ T[:3, :3].T + T[:3, 3]
                pts.append(p)
            com, pts = M @ c / M.sum() - [0, 0, floor], np.concatenate(pts) - [0, 0, floor]
            return _judge(float(M.sum()), com, H, pts) if area > max(1, .005 * box) else None
        out["home"] = pose({})
        try:
            with open(motion.motion_file(step), encoding="utf-8") as f:
                joints = json.load(f).get("joints") or []
        except (OSError, ValueError):
            joints = []
        if out["home"]:
            for j in joints:
                parts = {str(p).split("#")[0] for p in j.get("parts") or []} | set(j.get("parts") or [])
                k = [q for q, o in enumerate(owner) if o in parts]
                if not k or j.get("type") not in ("prismatic", "revolute") or not j.get("axis"):
                    continue
                lo, hi = j.get("min") or 0, j.get("max") or 0
                if j["type"] == "revolute" and hi - lo >= 359:
                    lo, hi = 0, 270
                at = [lo, hi] if j["type"] == "prismatic" else list(np.linspace(lo, hi, max(2, int((hi - lo) / 30) + 1)))
                worst = None
                for v in at:
                    r = pose(dict.fromkeys(k, _matrix(j, float(v) - float(j.get("home") or 0))))
                    if worst is None or r["tilt"] < worst["tilt"]:
                        worst = {"joint": j.get("name"), "at": round(float(v), 1), **r}
                out["poses"].append(worst)
        out["poses"].sort(key=lambda r: r["tilt"])
        return out
    return core.cached(step, "stand", f"v2:{sorted(loads.items())}:{core.side_stamp(step, '.motion.json')}", go)


def _matrix(j, v):
    """4x4 of a joint moved by v (mm or degrees)."""
    a = np.array(j["axis"], float)
    a /= np.linalg.norm(a)
    T = np.eye(4)
    if j["type"] == "prismatic":
        T[:3, 3] = a * v
        return T
    t = math.radians(v)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    R = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K
    o = np.array(j.get("origin") or [0, 0, 0], float)
    T[:3, :3], T[:3, 3] = R, o - R @ o
    return T


def _say(r, what):
    if r["margin"] <= 0:
        return f"stand: {what} it FALLS over to {r['over']}: the centre of mass is {-r['margin']:g} mm outside its feet"
    s = f"stand: {what} it tips to {r['over']} at a tilt of {r['tilt']:g} deg or a push of {r['push_N']:g} N at the top"
    if r.get("least_kg") is not None:
        s += f", or with {r['least_kg']:g} kg on the edge at {r['least_at']}"
    return s + (f" (less than {TILT:g} deg: easily knocked over)" if r["tilt"] < TILT else "")


def text(r):
    if not r["home"]:
        return ["stand: it touches the floor only in a point or a line: held by something else, or feet are missing"]
    L = [_say(r["home"], "as modelled")]
    L += [_say(p, f"with {p['joint']} at {p['at']:g}") for p in r["poses"][:3] if p["tilt"] < min(r["home"]["tilt"] - .5, 25)]
    if r["assumed"]:
        a = r["assumed"]
        L.append(f"stand: {len(a)} part(s) without a material were counted as steel: {', '.join(a[:4])}{' …' if len(a) > 4 else ''}")
    return L


def fault(step):
    """For the report after an export: only what surely is wrong. It stands on real feet, and one of its own movements throws it over."""
    r = check(step)
    if not r["home"] or r["support_share"] < .15 or r["home"]["margin"] <= 0:
        return []
    bad = [p for p in r["poses"] if p["margin"] <= 0]
    return [_say(p, f"with {p['joint']} at {p['at']:g}") + "; fix it to the wall or floor, widen the feet, or limit the travel" for p in bad[:3]]
