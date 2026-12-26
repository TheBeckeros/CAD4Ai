"""Counterbores and countersinks judged by the screw that sits in them (called by standard.check).

findings(model) -> [{part, kind "screw seat", standard, text}]
    narrow   a counterbore the head only just enters: a knurled head is wider than its nominal size
    proud    a head that was to be sunk stands out of its counterbore or countersink
    angle    a countersunk head in a cone of another angle: it rests on a line
    no seat  a flat head over a countersink as wide as the head: it rests on an edge
The older checks (collide, attach, access, retain, joints) say the same about such a seat as about a right one.
The head is measured on the part itself; what the hole should be comes from the tables (lib_screws.recess, strojtab)."""
import math

import numpy as np

from . import core

MIN_SUNK = 0.55     # a recess shallower than this share of the head is a spot face, not a counterbore


def _play(dk):
    """The narrowest counterbore for a cylindrical head: knurled heads reach dk 10.22 for M6, 30.33 for M20 (ISO 4762)."""
    return 1.01 * dk + 0.15


def _cones(shape):
    """Hollow conical faces: [{dir, foot, semi (degrees), r0, r1, t0, t1}], r0 at t0 along dir."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepLProp import BRepLProp_SLProps
    from OCP.GeomAbs import GeomAbs_Cone
    from OCP.TopAbs import TopAbs_REVERSED, TopAbs_VERTEX
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    out = []
    for f in core.faces(shape):
        s = BRepAdaptor_Surface(f)
        if s.GetType() != GeomAbs_Cone:
            continue
        ax = s.Cone().Axis()
        d, o = ax.Direction(), ax.Location()
        d, o = np.array([d.X(), d.Y(), d.Z()]), np.array([o.X(), o.Y(), o.Z()])
        pr = BRepLProp_SLProps(s, (s.FirstUParameter() + s.LastUParameter()) / 2, (s.FirstVParameter() + s.LastVParameter()) / 2, 1, 1e-6)
        if not pr.IsNormalDefined():
            continue
        n, p = pr.Normal(), pr.Value()
        n, p = np.array([n.X(), n.Y(), n.Z()]), np.array([p.X(), p.Y(), p.Z()]) - o
        if f.Orientation() == TopAbs_REVERSED:
            n = -n
        if n @ (p - (p @ d) * d) >= 0:      # the outside of a cone
            continue
        rows, e = [], TopExp_Explorer(f, TopAbs_VERTEX)
        while e.More():
            q = BRep_Tool.Pnt_s(TopoDS.Vertex_s(e.Current()))
            v = np.array([q.X(), q.Y(), q.Z()]) - o
            rows.append((float(v @ d), float(np.linalg.norm(v - (v @ d) * d))))
            e.Next()
        if len(rows) > 1 and max(rows)[0] - min(rows)[0] > 1e-3:
            (t0, r0), (t1, r1) = min(rows), max(rows)
            out.append({"dir": d, "foot": o, "semi": abs(math.degrees(s.Cone().SemiAngle())), "r0": r0, "r1": r1, "t0": t0, "t1": t1})
    return out


def _coaxial(feats, o, u):
    """The features on the axis (o, u): [(feature, lo, hi, towards u?)], lo < hi measured from o along u."""
    out = []
    for f in feats:
        d, p = np.array(f["dir"], float), np.array(f["foot"], float) - o
        if abs(abs(d @ u) - 1) > 1e-4 or np.linalg.norm(p - (p @ u) * u) > 0.1:
            continue
        sg = 1.0 if d @ u > 0 else -1.0
        a, b = float(p @ u) + sg * f["t0"], float(p @ u) + sg * f["t1"]
        out.append((f, min(a, b), max(a, b), sg > 0))
    return out


def _screws(model):
    """[(instance, sizes of its code, axis point at the middle of the shank, direction to the head, height of the head's top;
    for a countersunk one of its widest circle)]"""
    from . import famreg
    from .digest import _cyl_features
    rows, out = {}, []
    for i in model:
        code = str((i.info or {}).get("standard") or "")
        if code not in rows:
            try:
                fam, d = famreg.lookup(code)
                rows[code] = d if d and fam.path.startswith("Šrouby/") and d.get("k") and d.get("dk") else None
            except Exception:  # noqa: BLE001 - not a code of the library
                rows[code] = None
        d = rows[code]
        if not d:
            continue
        shank = [c for c in _cyl_features(i.shape) if not c["concave"] and 0.75 * d["d"] < 2 * c["r"] < d["d"] + 0.1]
        if not shank:
            continue
        c = max(shank, key=lambda x: x["t1"] - x["t0"])
        u = np.array(c["dir"], float)
        o = np.array(c["foot"], float) + u * (c["t0"] + c["t1"]) / 2
        from OCP.BRep import BRep_Tool
        from OCP.TopAbs import TopAbs_VERTEX
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
        ts, e = [], TopExp_Explorer(i.shape, TopAbs_VERTEX)
        while e.More():
            q = BRep_Tool.Pnt_s(TopoDS.Vertex_s(e.Current()))
            v = np.array([q.X(), q.Y(), q.Z()]) - o
            ts.append((float(v @ u), float(np.linalg.norm(v - (v @ u) * u))))
            e.Next()
        lo, hi = min(ts)[0], max(ts)[0]
        if -lo > hi:
            u, hi, ts = -u, -lo, [(-t, r) for t, r in ts]
        if d.get("csk"):      # flush is its widest circle; a raised head goes on above it
            wide = max(r for _, r in ts)
            hi = max(t for t, r in ts if r > wide - 0.01)
        out.append((i, d, o, u, hi))
    return out


def _upto(hi, r, bores):
    """The recess goes on through the parts above it: the height where it really opens."""
    more = True
    while more:
        more = False
        for f, a, b, _ in bores:
            if f["r"] >= r - 0.01 and a < hi + 0.5 and b > hi + 0.01:
                hi, more = b, True
    return hi


def _judge(d, top, cyl, cone, bores):
    """(what is wrong, what the table says) of one screw in one part, or None. cyl / cone: the part's features on the axis."""
    from .lib_screws import recess
    k, dk, code = d["k"], d["dk"], d["std_code"].split("x")[0]
    if d.get("csk"):
        seats = [(f, a, b) for f, a, b, same in cone if a < top and b > top - k and (f["r1"] > f["r0"]) == same
                 and 2 * max(f["r0"], f["r1"]) > 0.6 * dk]
        if not seats:
            return None
        f, a, b = max(seats, key=lambda s: max(s[0]["r0"], s[0]["r1"]))
        if abs(2 * f["semi"] - 90) > 1.5:
            return f"the countersink is {2 * f['semi']:.3g}°, the head of {code} 90°: it rests on a line", "a countersink of 90°"
        out = top - _upto(b, max(f["r0"], f["r1"]), bores)
        if out > max(0.15, 0.1 * k):
            return f"the countersunk head of {code} stands {out:.2g} mm out", f"a countersink d{dk + 0.4:.4g} x 90°"
        return None
    seat = top - k
    D, deep = recess(d)
    want = f"a counterbore d{D:g} x {deep:g}"
    for f, a, b, same in cone:
        if (f["r1"] > f["r0"]) == same and abs(b - seat) < 0.3 and 2 * max(f["r0"], f["r1"]) > 0.9 * dk:
            return (f"the flat head of {code} (d{dk:g}) sits over a countersink d{2 * max(f['r0'], f['r1']):.3g}: it has no seat",
                    want + " (or a countersunk screw)")
    wide = 2.6 if d.get("wrench") else 1.6
    rec = [(f, a, b) for f, a, b, _ in cyl if f["ang"] > 3.2 and dk - 0.3 < 2 * f["r"] < wide * dk
           and seat - 0.35 * d["d"] < a < seat + 0.3 and b > seat + 0.3]
    if not rec:
        return None
    f, a, b = min(rec, key=lambda s: s[0]["r"])
    high = _upto(b, f["r"], bores) - seat
    if high < MIN_SUNK * k:
        return None
    if not d.get("wrench") and 2 * f["r"] < _play(dk) - 0.005:
        return f"the counterbore d{2 * f['r']:.4g} is too narrow for the head of {code} (d{dk:g}, knurled up to d{_play(dk):.4g})", want
    if high < k - 0.05:
        return f"the counterbore is {high:.3g} mm deep, the head of {code} {k:g} mm high: it stands {k - high:.2g} mm out", want
    return None


def findings(model):
    from .digest import _cyl_features
    screws = _screws(model)
    if not screws:
        return []
    mine = {i.owner for i, *_ in screws}
    others = [(i, core.bbox(i.shape, False)) for i in model if i.owner not in mine and not (i.info or {}).get("standard")]
    feats, by = {}, {}

    def of(j):
        if j.name not in feats:
            cyl = [c for c in _cyl_features(j.shape) if c["concave"]]
            feats[j.name] = cyl, _cones(j.shape)
        return feats[j.name]
    for i, d, o, u, top in screws:
        p = o + u * (top - d["k"])           # under the head; for a countersunk one the end of its cone
        near = [j for j, b in others if all(b[n] - 0.5 <= p[n] <= b[n + 3] + 0.5 for n in range(3))]
        on = [(j, _coaxial(of(j)[0], o, u), _coaxial(of(j)[1], o, u)) for j in near]
        q = o + u * top
        above = [j for j, b in others if j not in near and all(b[n] - 0.5 <= q[n] <= b[n + 3] + 0.5 for n in range(3))]
        bores = [x for _, cyl, _ in on for x in cyl] + [x for j in above for x in _coaxial(of(j)[0], o, u)]
        for j, cyl, cone in on:
            r = _judge(d, top, cyl, cone, bores)
            if r:
                by.setdefault((j.owner, r), []).append(i.owner)
    return [{"part": part, "kind": "screw seat", "standard": want,
             "text": f"{part}: {what} ({who[0]}{f' and {len(who) - 1} more' if len(who) > 1 else ''}); the table says {want}: "
                     "parts.cut(.., the screw's code, \"cbore\" | \"csk\")"} for (part, (what, want)), who in by.items()]
