"""Is a part a piece of bought section: hollow square, tube, angle, sawn to length - also when it has holes or slanted ends? Used by make and bom:
such a part is sawn, not milled out of a block."""
import math

import numpy as np

from . import core


def _cut(shape, d, at):
    """The faces of the part's section across d."""
    import cadquery as cq
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.gp import gp_Dir, gp_Pln, gp_Pnt
    f = BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(*[float(x) for x in at]), gp_Dir(*[float(x) for x in d])), -1e4, 1e4, -1e4, 1e4).Face()
    return [q for q in cq.Shape.cast(BRepAlgoAPI_Common(shape, f).Shape()).Faces()] if shape else []


def section(shape):
    """{"kind": "hollow" | "tube" | "angle" | "bar", "size": [..], "length", "axis", "name", "plain": nothing else done to it, "why"} or None."""
    from . import drawing
    sf = drawing._surfaces(shape)
    if len(sf) > 120:
        return None
    vol, _, _ = core.props(shape)
    P = np.array([v.toTuple() for v in __import__("cadquery").Shape.cast(shape).Vertices()], float)
    if len(P) < 2:
        return None
    dirs = []
    for kind, a, n, p, _, _ in sorted(sf, key=lambda x: -x[1]):
        if kind not in ("plane", "cyl") or n is None:
            continue
        cand = [n] if kind == "cyl" else [np.cross(n, m) for _, _, m, _, _, _ in sf if m is not None and abs(m @ n) < 1e-6][:6]
        for c in cand:
            c = c / np.linalg.norm(c)
            if not any(abs(c @ q) > .9999 for q in dirs):
                dirs.append(c)
        if len(dirs) >= 6:
            break
    dirs.sort(key=lambda d: -float(np.ptp(P @ d)))
    box = core.bbox(shape)
    mid = (np.array(box[:3]) + box[3:]) / 2
    for d in dirs[:3]:
        lo, hi = float((P @ d).min()), float((P @ d).max())
        L, got = hi - lo, []
        for q in (.12, .31, .5, .69, .88):
            fs = _cut(shape, d, mid + d * (lo + q * L - mid @ d))
            got.append(fs[0] if len(fs) == 1 else None)
        areas = [g.Area() if g is not None else 0 for g in got]
        k = int(np.argmax(areas))
        if sum(abs(a - areas[k]) < .004 * areas[k] for a in areas) < 2 or areas[k] <= 0:
            continue
        if not .45 * areas[k] * L < vol < 1.003 * areas[k] * L:
            continue
        s = _shape(got[k], d, L)
        if s:
            s.update(length=round(L, 2), axis=core.r(d.tolist(), 4), plain=bool(abs(vol - areas[k] * L) < 5e-5 * vol))
            s["why"] = _known(s)
            return s
    return None


def _flat(w, d):
    """(points of a wire in the plane across d, sizes in its own best frame, is it a circle)"""
    es = w.Edges()
    P = np.array([p.toTuple() for e in es for p in e.positions(np.linspace(0, 1, 9))], float)
    lines = [(e.endPoint() - e.startPoint()) for e in es if e.geomType() == "LINE"]
    if not lines:
        c = P.mean(0) if len(es) > 1 else np.array(es[0].arcCenter().toTuple())
        r = np.linalg.norm(P - c, axis=1)
        return (P, [2 * float(r.mean())], True, None) if np.ptp(r) < .02 else None
    x = np.array(max(lines, key=lambda v: v.Length).toTuple())
    x /= np.linalg.norm(x)
    y = np.cross(d, x)
    if any(min(abs(np.array(v.toTuple()) @ x), abs(np.array(v.toTuple()) @ y)) > 1e-3 * v.Length for v in lines):
        return None                                            # slanted sides: no common section
    return P, [float(np.ptp(P @ x)), float(np.ptp(P @ y))], False, (x, y)


def _shape(face, d, L):
    out, ins = _flat(face.outerWire(), d), [_flat(w, d) for w in face.innerWires()]
    if out is None or None in ins or len(ins) > 1:
        return None
    n = lambda v: f"{round(v, 2):g}"  # noqa: E731
    A = face.Area()
    if out[2]:
        D = out[1][0]
        if not ins or not ins[0][2] or np.linalg.norm(out[0].mean(0) - ins[0][0].mean(0)) > .05 + .1 * D:
            return None
        t = (D - ins[0][1][0]) / 2
        if t > .15 * D or L < 1.2 * D or abs(A - math.pi * (D - t) * t) > .01 * A:      # a bush is turned
            return None
        return {"kind": "tube", "size": [round(D, 2), round(t, 2)], "name": f"tube {n(D)}x{n(t)}"}
    w, h = out[1]
    if ins:
        if ins[0][2]:
            return None
        t = [(w - ins[0][1][0]) / 2, (h - ins[0][1][1]) / 2] if abs(ins[0][3][0] @ out[3][0]) > .5 else [(w - ins[0][1][1]) / 2, (h - ins[0][1][0]) / 2]
        if abs(t[0] - t[1]) > .03 or min(t) < .3 or max(t) > .3 * min(w, h) or L < 1.2 * max(w, h):
            return None
        a, b = max(w, h), min(w, h)
        return {"kind": "hollow", "size": [round(a, 2), round(b, 2), round(t[0], 2)], "name": f"hollow section {n(a)}x{n(b)}x{n(t[0])}"}
    lines = sum(e.geomType() == "LINE" for e in face.outerWire().Edges())
    if lines == 6 and L > 1.2 * max(w, h):                         # an angle: both legs of one thickness
        s = w + h
        t = (s - math.sqrt(max(0, s * s - 4 * A))) / 2
        x, y = out[3]
        P = out[0] - (out[0].min(0) + out[0].max(0)) / 2
        inner = [q for q in ((sx, sy) for sx in (-1, 1) for sy in (-1, 1)) if not ((P @ x * q[0] > w / 2 - 1.05 * t) & (P @ y * q[1] > h / 2 - 1.05 * t)).any()]
        if .5 < t < .3 * min(w, h) and len(inner) == 1:
            a, b = max(w, h), min(w, h)
            return {"kind": "angle", "size": [round(a, 2), round(b, 2), round(t, 1)], "name": f"angle {n(a)}x{n(b)}x{n(round(t, 1))}"}
    return None


def _known(s):
    """[] for a size of the tables, else what is nearest."""
    from .strojtab.full import profiles as PR
    whole = lambda v: int(v) if float(v).is_integer() else v  # noqa: E731
    z = [whole(x) for x in s["size"]]
    try:
        if s["kind"] == "tube":
            PR.tube(z[0], z[1])
        elif s["kind"] == "hollow":
            PR.hollow(z[0], z[1], z[2])
        else:
            PR.angle(z[0], z[1], z[2])
        return []
    except (LookupError, ValueError):
        pass
    if s["kind"] == "tube":
        near = sorted({(D, t) for D in {**PR.TUBE_WELDED, **PR.TUBE_SEAMLESS} for t in {*PR.TUBE_WELDED_T, *PR.TUBE_SEAMLESS_T} if _is(PR.tube, D, t)}, key=lambda k: abs(k[0] - z[0]) + 3 * abs(k[1] - z[1]))[:3]
    elif s["kind"] == "hollow":
        near = sorted((k for k in PR.HOLLOW), key=lambda k: abs(k[0] - z[0]) + abs(k[1] - z[1]) + 3 * abs(k[2] - z[2]))[:3]
    else:
        near = sorted([(a, a, t) for a, t in PR.L_EQ] + list(PR.L_UNEQ), key=lambda k: abs(k[0] - z[0]) + abs(k[1] - z[1]) + 3 * abs(k[2] - z[2]))[:3]
    return [f"{s['name']} is not in the tables: " + ", ".join("x".join(f"{v:g}" for v in k) for k in near)]


def _is(f, *a):
    try:
        f(*a)
        return True
    except (LookupError, ValueError):
        return False
