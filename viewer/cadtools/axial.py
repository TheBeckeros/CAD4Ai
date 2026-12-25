"""Two faults of a bearing unit that no part shows alone (called by retain.py):

floats - the shaft with everything on it slides out of the housing: each bearing is held on the shaft, but nothing holds
         them in the housing. The shaft is pushed TRAVEL mm along its axis; what it runs into goes with it (a shoulder takes the
         bearing, the bearing a ring, the ring its groove), and what is screwed or pressed together moves together. If that chain
         does not end at the part around the bearings, the shaft is free that way. Seals hold nothing.
seal   - a shaft seal DIN 3760 with its lip (the side of the garter spring) turned away from the bearings: it keeps dirt out and
         lets the oil go. Not judged with bearings on both sides, nor beside a second seal that faces them.
"""
import hashlib
import re
import time

import numpy as np

from . import core

TRAVEL = 3.0        # [mm] more than any end play, less than a bearing is wide
BUDGET = 15.0       # [s] for all shafts of a model; the rest is named as not judged
MANY = 60           # a push that moves this many parts has reached the frame
SPLIT = re.compile(r"\b(?:NU|N|HK)\s?\d{3,4}\b")          # rings that slide in each other: each solid by itself
CLAMPED = re.compile(r"\bJAW\b|coupl|spojk|clamp|sv[ěe]rn", re.I)
SEAL = re.compile(r"DIN ?3760|ISO ?6194|gufer|simmerring", re.I)


def _cyl(shape):
    from .digest import _cyl_features
    try:
        return _cyl_features(shape)
    except Exception:  # noqa: BLE001 - a shape without readable cylinders carries no bearing
        return []


def _coaxial(f, o, d, off=0.05):
    a = np.array(f["dir"], float)
    return abs(abs(a @ d) - 1) < 1e-4 and np.linalg.norm(np.cross(np.array(f["foot"], float) - o, d)) < off


def _along(f, o, d):
    """Interval of a coaxial cylinder on the axis (o, d)."""
    base = float((np.array(f["foot"], float) - o) @ d)
    s = 1.0 if np.array(f["dir"], float) @ d > 0 else -1.0
    return tuple(sorted((base + s * f["t0"], base + s * f["t1"])))


def units(owners, kinds, axis_of, span, box):
    """[{shaft, o, d, bearings, grounds}]: made shafts that run in bearings, with the parts around those bearings."""
    out = {}
    feats = {}
    brg = {}
    for own, sols in owners.items():
        if kinds.get(own) == "bearing":
            cyl = [c for s in sols for c in _cyl(s.shape)]
            ax = axis_of(own)
            if not ax or not cyl:
                continue
            o, d = np.array(ax[0], float), np.array(ax[1], float)
            co = [c for c in cyl if _coaxial(c, o, d)]
            bore, outer = [c["r"] for c in co if c["concave"]], [c["r"] for c in co if not c["concave"]]
            if bore and outer:
                ts = [span(s.shape, o, d) for s in sols]
                brg[own] = (o, d, min(bore), max(outer), min(t[0] for t in ts), max(t[1] for t in ts))
    if not brg:
        return []
    at = [box(s.shape) for b in brg for s in owners[b]]
    for own, sols in owners.items():
        if own not in brg and not SEAL.search(str((sols[0].info or {}).get("standard") or "")):
            feats[own] = [c for s in sols if any(all(b[k] - 0.2 <= e[k + 3] and e[k] - 0.2 <= b[k + 3] for k in range(3))
                                                 for b in [box(s.shape)] for e in at) for c in _cyl(s.shape)]      # only what stands at a bearing
    for b, (o, d, r_in, r_out, t0, t1) in brg.items():
        shafts, grounds = [], []
        for own, cyl in feats.items():
            for c in cyl:
                if not _coaxial(c, o, d):
                    continue
                a, e = _along(c, o, d)
                if min(e, t1) - max(a, t0) < 0.3 * (t1 - t0):
                    continue
                if not c["concave"] and abs(c["r"] - r_in) < 0.1:
                    shafts.append(own)
                elif c["concave"] and abs(c["r"] - r_out) < 0.1:
                    grounds.append(own)
        for s in dict.fromkeys(shafts):
            u = out.setdefault(s, {"shaft": s, "o": o, "d": d, "bearings": [], "grounds": set()})
            if np.linalg.norm(np.cross(o - u["o"], u["d"])) < 0.1 and abs(abs(d @ u["d"]) - 1) < 1e-4:
                u["bearings"].append(b)
                u["grounds"] |= set(grounds)
    return [u for u in out.values() if u["grounds"] and u["shaft"] not in u["grounds"]]


def _free_way(u, sgn, bodies, boxes, faces, common, volume, setscrews, deadline):
    """(names moved along when the shaft is pushed along sgn * d and nothing at the housing stops it, else None; the boxes the
    moved parts swept: the answer depends on nothing outside them)."""
    import cadquery as cq
    step = cq.Location(cq.Vector(*(float(sgn * TRAVEL * x) for x in u["d"])))
    shift = sgn * TRAVEL * u["d"]
    own_of = [b[0] for b in bodies]
    todo = [i for i, o in enumerate(own_of) if o == u["shaft"]]
    moved = set(todo)

    def near(i, j, by=0.0):
        a, b = boxes[i], boxes[j]
        return all(a[k] + min(0, by * shift[k]) - 0.05 <= b[k + 3] and b[k] <= a[k + 3] + max(0, by * shift[k]) + 0.05 for k in range(3))
    # the housing first: one hit there ends the search; then the small parts, whose overlaps cost little
    order = sorted(range(len(bodies)), key=lambda j: (own_of[j] not in u["grounds"], faces[j]))
    region = []
    while todo:
        i = todo.pop()
        a = boxes[i]
        region.append([round(a[k] + min(0, shift[k]) - 0.05, 3) for k in range(3)] + [round(a[k + 3] + max(0, shift[k]) + 0.05, 3) for k in range(3)])
        if len(moved) > MANY:
            return None, region
        sh = cq.Shape.cast(bodies[i][1])
        mv = sh.moved(step)
        for j in order:
            if j in moved or not near(i, j, 1.0):
                continue
            if time.monotonic() > deadline:
                raise TimeoutError
            tol = max(2e-2, 2e-5 * min(volume(bodies[i][1]), volume(bodies[j][1])))
            # a set screw on the shaft holds its hub, a clamping hub holds itself
            grip = own_of[i] == u["shaft"] and near(i, j) and (own_of[j] in setscrews or CLAMPED.search(bodies[j][2]))
            # what stands in the way is pushed; what overlaps at rest (a thread, a press fit) still does and moves as one with it
            if grip or common(mv, bodies[j][1]) > tol:
                if own_of[j] in u["grounds"]:
                    return None, region
                moved.add(j)
                todo.append(j)
    return sorted({own_of[i] for i in moved} - {u["shaft"]}), region


def floats(owners, kinds, axis_of, span, common, volume, box, label, fingerprint, known):
    """[{part, kind "floats", axis, note}], the number of shafts judged, and those the time was too short for. `known` {shaft: its
    last result with the region it depends on} is used while every part in that region is the same, and brought up to date."""
    import cadquery as cq
    us = units(owners, kinds, axis_of, span, box)
    if not us:
        return [], 0, []
    bodies = []
    for own, sols in owners.items():
        lab = label(sols[0])
        if SEAL.search(lab) or (sols[0].info or {}).get("type") == "seal" or sols[0].flexible:
            continue
        if len(sols) > 1 and not SPLIT.search(lab):
            bodies.append((own, cq.Compound.makeCompound([cq.Shape.cast(s.shape) for s in sols]).wrapped, lab))
        else:
            bodies += [(own, s.shape, lab) for s in sols]
    boxes = [box(b[1]) for b in bodies]
    screws = {o for o, k in kinds.items() if k == "setscrew"}
    faces = [sum(1 for _ in core.faces(b[1])) for b in bodies]
    prints = [f"{own}|{lab}|{kinds.get(own)}|{sorted(fingerprint(s) for s in owners[own])}" for own, _, lab in bodies]

    def state(u, region):
        """Digest of the unit and of every part inside the region."""
        inside = [p for p, b in zip(prints, boxes) if any(all(r[k] <= b[k + 3] and b[k] <= r[k + 3] for k in range(3)) for r in region)]
        return hashlib.sha1("\n".join([u["shaft"], *sorted(u["bearings"]), *sorted(u["grounds"]), *sorted(inside)]).encode()).hexdigest()
    out, deadline, late = [], time.monotonic() + BUDGET, []
    for u in us:
        old = known.get(u["shaft"])
        if old and old["state"] == state(u, old["region"]):
            out += old["issues"]
            continue
        try:
            ways = [_free_way(u, sgn, bodies, boxes, faces, common, volume, screws, deadline) for sgn in (1, -1)]
        except TimeoutError:
            late.append(u["shaft"])
            continue
        mine = []
        for sgn, (free, _) in zip((1, -1), ways):
            if free is None:
                continue
            d = [round(float(sgn * x), 4) + 0.0 for x in u["d"]]
            mine.append({"part": u["shaft"], "kind": "floats", "axis": [round(float(x), 6) for x in u["d"]],
                         "note": f"slides out of {', '.join(sorted(u['grounds'])[:3])} along {d}"
                                 f"{' with ' + ', '.join(free[:5]) if free else ''}: nothing there stops it (a seal holds no shaft)"})
        region = ways[0][1] + ways[1][1]
        known[u["shaft"]] = {"state": state(u, region), "region": region, "issues": mine}
        out += mine
    return out, len(us) - len(late), late


def _lip(sols, o, d):
    """Side of the garter spring of a DIN 3760 seal: +1 / -1 along d, 0 when the shape does not tell."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Torus
    case = max((c for s in sols for c in _cyl(s.shape) if not c["concave"] and _coaxial(c, o, d)), key=lambda c: c["r"], default=None)
    if case is None:
        return 0, 0.0, 0.0
    t0, t1 = _along(case, o, d)      # from the case itself: the box of a tilted seal is far longer than the seal
    for s in sols:
        for f in core.faces(s.shape):
            a = BRepAdaptor_Surface(f)
            if a.GetType() == GeomAbs_Torus:
                p = a.Torus().Location()
                off = float((np.array([p.X(), p.Y(), p.Z()]) - o) @ d) - (t0 + t1) / 2
                return (0 if abs(off) < 0.04 * (t1 - t0) else 1 if off > 0 else -1), t0, t1
    return 0, t0, t1


def seals(owners, kinds, axis_of, span, label):
    """[{part, kind "seal", note}] of seals whose lip looks away from the bearings, and the number judged."""
    brg = [(own, *axis_of(own)) for own in owners if kinds.get(own) == "bearing" and axis_of(own)]
    found = []
    for own, sols in owners.items():
        if not SEAL.search(label(sols[0])) or not axis_of(own):
            continue
        o, d = (np.array(x, float) for x in axis_of(own))
        lip, t0, t1 = _lip(sols, o, d)
        side = set()
        for b, bo, bd in brg:
            bo, bd = np.array(bo, float), np.array(bd, float)
            if abs(abs(bd @ d) - 1) < 1e-4 and np.linalg.norm(np.cross(bo - o, d)) < 0.1:
                mid = sum(sum(span(s.shape, o, d)) / 2 for s in owners[b]) / len(owners[b])     # (the middle of a tilted box is right, its ends are not)
                side.add((1 if mid > (t0 + t1) / 2 else -1, b))
        ways = {s for s, _ in side}
        if lip and len(ways) == 1:
            found.append({"own": own, "o": o, "d": d, "mid": o + d * (t0 + t1) / 2, "w": t1 - t0, "right": lip == next(iter(ways)), "b": sorted(b for _, b in side)[0],
                          "ok": bool((sols[0].info or {}).get("custom_reason"))})
    out = []
    for x in found:
        pair = any(y is not x and y["right"] and np.linalg.norm(np.cross(y["mid"] - x["mid"], x["d"])) < 0.1
                   and np.linalg.norm(y["mid"] - x["mid"]) < 3 * x["w"] for y in found)
        if not x["right"] and not x["ok"] and not pair:
            out.append({"part": x["own"], "kind": "seal",
                        "note": f"its lip (the side with the spring) looks away from bearing {x['b']}: it keeps dirt out, but lets the oil go"})
    return out, len(found), []
