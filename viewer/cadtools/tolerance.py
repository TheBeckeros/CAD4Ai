"""Does a gap survive the tolerances: `cad4ai gap M "COVER zmin" "BEARING zmax"` - the chain of sizes between two faces, found through the parts that
touch each other, its worst case and what is likely.

A face is a part and its side (xmin .. zmax), or a part and a place on the axis ("COVER z=12.5"). The chain is the one with the least tolerance from
one face to the other. Every size gets the tolerance it is made with: what the drawing says (parts.json "drawing": {"tolerance": "ISO 2768-fH"}, medium
without it), a print, a sheet's thickness, bearings, washers and rings by what their standards leave open; one that matters is said in parts.json:
"tol": {"12": 0.05, "40": [-0.1, 0]} (size: plus-minus, or both limits)."""
import fnmatch
import heapq
import math
import re

import numpy as np

from . import core

UPTO = (3, 6, 30, 120, 400, 1000, 2000, 4000)
ISO2768 = {"f": (.05, .05, .1, .15, .2, .3, .5, .5), "m": (.1, .1, .2, .3, .5, .8, 1.2, 2.0), "c": (.2, .3, .5, .8, 1.2, 2.0, 3.0, 4.0), "v": (.5, .5, 1.0, 1.5, 2.5, 4.0, 6.0, 8.0)}
HAND = 0.5              # [mm] a part put in its place by a ruler or a square before it is welded or glued
SAME = 0.021            # [mm] two faces this near touch
SIDE = re.compile(r"^(.*\S)\s+([xyz])(min|max|\s*=\s*(-?[\d.]+))$", re.I)


def _tolerance(size, d, name, how):
    """((lower, upper), where it comes from) of one size of a part."""
    for k, v in (d.get("tol") or {}).items():
        if abs(float(k) - size) < .02:
            lo, hi = (v if isinstance(v, (list, tuple)) else (-abs(float(v)), abs(float(v))))
            return (float(lo), float(hi)), "stated"
    code = str(d.get("standard") or "")
    if code:
        if d.get("type") == "bearing" or re.match(r"(6|7|N|NU|NJ|3|2|1|5)\d{2,4}\b", code):
            return (-.12 if size <= 50 else -.2, 0.0), "bearing width"
        if re.search(r"ISO ?70(89|9[0-3])|DIN ?12[57]|DIN ?433", code):
            return (-.2, .2) if size <= 2.5 else (-.3, .3), "washer"
        if re.search(r"DIN ?47[12]|DIN ?988|DIN ?6799", code):
            return (-.06, 0.0), "ring"
        return (-.2, .2), "bought, assumed"
    process = str(d.get("process") or "")
    if how == "print":
        t = max(.2, .004 * size)
        return (-t, t), "printed"
    if how in ("laser", "bend") and size <= 12:
        t = .1 if size <= 2.5 else .2 if size <= 6 else .3
        return (-t, t), "sheet thickness"
    said = str((d.get("drawing") or {}).get("tolerance") or process)
    m = re.search(r"2768\s*-?\s*([fmcv])", said, re.I)
    row = ISO2768[m.group(1).lower() if m else "m"]
    t = next((x for u, x in zip(UPTO, row) if size <= u), row[-1])
    return (-t, t), f"ISO 2768-{m.group(1).lower() if m else 'm'}" + ("" if m else " assumed")


def _faces(step, k):
    """{part: sorted places along the axis k of its flat faces across it}"""
    from . import drawing
    out = {}
    for i in core.load(step):
        if i.flexible:
            continue
        at = out.setdefault(i.owner, [])
        for kind, a, n, p, _, _ in drawing._surfaces(i.shape):
            if kind == "plane" and n is not None and abs(n[k]) > .99999:
                at.append(float(p[k]))
    return {n: sorted({round(v, 3) for v in at}) for n, at in out.items() if at}


def _place(words, faces, step):
    m = SIDE.match(words.strip())
    if not m:
        raise ValueError(f"\"{words}\": a face is \"PART zmax\" or \"PART z=12.5\"")
    name, k, side, at = m.group(1), "xyz".index(m.group(2).lower()), m.group(3).lower(), m.group(4)
    f = faces(k)
    hit = name if name in f else next((n for n in sorted(f) if n.startswith(name)), None)
    if hit is None:
        raise ValueError(f"no part {name} with a flat face across {m.group(2).lower()}")
    v = min(f[hit], key=lambda x: abs(x - float(at))) if at else f[hit][0] if side == "min" else f[hit][-1]
    if at and abs(v - float(at)) > .5:
        raise ValueError(f"{hit} has no flat face at {m.group(2)}={at} (nearest {v:g})")
    return k, hit, v


def check(step, a, b):
    """{"gap", "min", "max", "likely": [lo, hi], "chain": [{part, size, tol, by}], "text"}"""
    from . import loads, make, weld
    kept = {}

    def faces(k):
        if k not in kept:
            kept[k] = _faces(step, k)
        return kept[k]
    ka, pa, va = _place(a, faces, step)
    kb, pb, vb = _place(b, faces, step)
    if ka != kb:
        raise ValueError("both faces have to lie across the same axis")
    F, info = faces(ka), core.parts_info(step)
    c = loads.contacts(step)
    how = {p["part"]: p["process"] for p in make.check(step)["parts"]}
    data = {}
    for i in core.load(step):
        data.setdefault(i.owner, {**(i.info or {}), **core._info_for(info, i.owner)})
    touch, set_ = {}, {}
    try:                                                       # welded or glued where nothing stops them: put there by hand
        said = [(g, h) for g, h, _ in map(weld.parse, (loads.read(step) or {}).get("joined", []))]
    except ValueError:
        said = []
    for r in c["pairs"]:
        if any(fnmatch.fnmatchcase(r["a"], x) and fnmatch.fnmatchcase(r["b"], y) for g, _ in said for x in g for y in g if x != y or r["a"] != r["b"]):
            set_.setdefault(r["a"], set()).add(r["b"])
            set_.setdefault(r["b"], set()).add(r["a"])
    direct = {(pa, va), (pb, vb)}
    for r in c["pairs"]:
        if c["parts"][r["a"]]["screw"] or c["parts"][r["b"]]["screw"] or r["a"] not in F or r["b"] not in F:
            continue
        on = np.abs(np.array(r["n"])[:, ka]) > .999
        for v in sorted(set(np.round(np.array(r["p"])[on][:, ka], 2))):
            x, y = (min(F[n], key=lambda q: abs(q - v)) for n in (r["a"], r["b"]))
            if {(r["a"], x), (r["b"], y)} == direct:           # they touch as drawn: asked is what the rest of the chain does to them
                continue
            if abs(x - y) < SAME and abs(x - v) < .1:
                touch.setdefault((r["a"], x), set()).add((r["b"], y))
                touch.setdefault((r["b"], y), set()).add((r["a"], x))
    for (p, _), qs in touch.items():                           # where faces meet along the axis they say the place, not the ruler
        for q, _ in qs:
            set_.get(p, set()).discard(q)
    start, goal = (pa, va), (pb, vb)
    best, come, heap = {start: 0.0}, {}, [(0.0, start)]
    while heap:
        w, n = heapq.heappop(heap)
        if n == goal:
            break
        if w > best[n]:
            continue
        part, at = n
        steps = [((part, v), abs(v - at)) for v in F[part] if v != at] + [(q, None) for q in touch.get(n, ())] + [((o, v), "set") for o in set_.get(part, ()) for v in F.get(o, ())]
        for q, size in steps:
            cost = 0.0 if size is None else HAND if size == "set" else sum(map(abs, _tolerance(size, data.get(part, {}), part, how.get(part))[0])) / 2 + 1e-4
            if w + cost < best.get(q, math.inf) - 1e-12:
                best[q], come[q] = w + cost, n
                heapq.heappush(heap, (w + cost, q))
    if goal not in come and goal != start:
        near = sorted({n for n, _ in best})
        raise ValueError(f"no chain of touching faces along {'xyz'[ka]} leads from {pa} to {pb}: from {pa} one gets to {', '.join(near[:8])}")
    way, n = [goal], goal
    while n != start:
        n = come[n]
        way.append(n)
    way.reverse()
    chain, lo, hi, mid, sq = [], 0.0, 0.0, 0.0, 0.0
    sign = 1.0 if vb >= va else -1.0                         # the gap counts from the first face to the second
    for (p, x), (q, y) in zip(way, way[1:]):
        if p != q and (q, y) in touch.get((p, x), ()):
            continue
        s = 1.0 if (y - x) * sign > 0 else -1.0              # a size that opens the gap, or one that closes it
        (l, u), by = _tolerance(abs(y - x), data.get(p, {}), p, how.get(p)) if p == q else ((-HAND, HAND), "set by hand when joined")
        chain.append({"part": p if p == q else f"{p} on {q}", "size": round(abs(y - x), 3), "tol": [round(l, 3), round(u, 3)], "way": "+" if s > 0 else "-", "by": by, "from": x, "to": y})
        lo += l if s > 0 else -u
        hi += u if s > 0 else -l
        mid += s * (l + u) / 2
        sq += ((u - l) / 2) ** 2
    gap = abs(vb - va)
    r = {"ok": True, "axis": "xyz"[ka], "gap": round(gap, 3), "min": round(gap + lo, 3), "max": round(gap + hi, 3),
         "likely": [round(gap + mid - math.sqrt(sq), 3), round(gap + mid + math.sqrt(sq), 3)], "chain": chain}
    r["text"] = text(r, pa, pb)
    return r


def pinched(step):
    """[{shaft, bearings, housings, result of check}]: two bearings pushed apart by their shaft and held together by the housings, with no play drawn:
    any error in the lengths presses on their balls. One of them has to float, or a play (0.2 to 0.5 mm), a wave washer or a shim is needed."""
    from . import loads
    c = loads.contacts(step)
    balls = [n for n, q in c["parts"].items() if q["type"] == "bearing" and re.match(r"(6|7|1|2)\d{2,4}\b", q["standard"]) and not re.match(r"(NU|N|HK)", q["standard"])]
    seats = {n: [] for n in balls}
    for r in c["pairs"]:
        for me, other, s in ((r["a"], r["b"], 1), (r["b"], r["a"], -1)):
            if me not in seats:
                continue
            lo, hi = (np.array(c["parts"][me]["box"][i:i + 3]) for i in (0, 3))
            k = int(np.argmin(hi - lo))
            P, N = np.array(r["p"], float), s * np.array(r["n"], float)
            on = np.abs(N[:, k]) > .999
            if not on.any():
                continue
            mid = (lo + hi) / 2
            rad = np.linalg.norm(np.delete(P[on] - mid, k, 1), axis=1).mean()
            seats[me].append((k, "outer" if rad > .38 * float(np.delete(hi - lo, k).mean()) else "inner", 1 if N[on][:, k].mean() > 0 else -1, other, mid))
    out = []
    for i, a in enumerate(balls):
        for b in balls[i + 1:]:
            ka = {x[0] for x in seats[a]}
            if len(ka) != 1 or ka != {x[0] for x in seats[b]}:
                continue
            k = ka.pop()
            d = seats[b][0][4] - seats[a][0][4]
            if np.linalg.norm(np.delete(d, k)) > .5 or abs(d[k]) < 1:
                continue
            way = 1 if d[k] > 0 else -1
            of = lambda n, ring, w: {x[3] for x in seats[n] if x[1] == ring and x[2] == w}  # noqa: E731
            shaft = of(a, "inner", way) & of(b, "inner", -way)       # its shoulders push them apart ..
            Ha, Hb = of(a, "outer", -way), of(b, "outer", way)       # .. and the housings hold them from outside
            if not (shaft and Ha and Hb):
                continue
            x = "xyz"[k]
            try:
                r = check(step, f"{a} {x}{'min' if way > 0 else 'max'}", f"{sorted(Ha)[0]} {x}={c['parts'][a]['box'][k if way > 0 else k + 3]:.3f}")
            except ValueError:
                continue
            if r["min"] < -.02:
                out.append({"shaft": sorted(shaft)[0], "bearings": [a, b], "housings": sorted(Ha | Hb), "worst": round(-r["min"], 2), "likely": round(max(0.0, -r["likely"][0]), 2), "chain": r["chain"]})
    return out


def after(step):
    """After an export: shafts whose bearings are pinched."""
    return [f"tolerance: {p['shaft']} is held at both ends, its bearings {p['bearings'][0]} and {p['bearings'][1]} have no play drawn: with the usual tolerances they are pressed together by up to "
            f"{p['worst']:g} mm. Let one outer ring float in its bore, or leave 0.2 to 0.5 mm and a wave washer (the sizes: cad4ai gap M)" for p in pinched(step)][:3]


def text(r, a, b):
    f = lambda t: f"±{t[1]:g}" if t[0] == -t[1] else f"{t[0]:+g}/{t[1]:+g}"  # noqa: E731
    L = [f"gap: {a} to {b} along {r['axis']}: {r['gap']:g} mm as drawn, {r['min']:g} .. {r['max']:g} at the worst, {r['likely'][0]:g} .. {r['likely'][1]:g} in nearly all of them"]
    L += [f"  {c['way']} {c['size']:g} {f(c['tol'])} {c['part']} ({c['by']})" for c in r["chain"]]
    big = max(r["chain"], key=lambda c: c["tol"][1] - c["tol"][0], default=None)
    if r["min"] < 0 and r["gap"] >= 0:
        L.append(f"  {'IT CLOSES' if r['likely'][0] < 0 else 'it can close'}: {-r['min']:.2g} mm of overlap at the worst" + (f"; {big['part']} {big['size']:g} gives most: a closer tolerance there (parts.json \"tol\": {{\"{big['size']:g}\": 0.05}}), "
                 "fewer sizes in the chain, a shim, or more play" if big else ""))
    return L

