"""Standard first (docs/design-rules.md, rule 21): custom parts compared by their SHAPE with the library and the tables.

check(step) -> {"ok", "checked": n custom parts, "findings": [{part, kind, standard, text}]}
    ring  (two coaxial cylinders, flat)  -> nearest ISO 7089 washer
    pin   (one solid cylinder, long)     -> nearest ISO 2338 dowel pin (d series, ISO length series)
    hex   (six faces round an axis)      -> nearest ISO 4032 nut
    plate (flat, planes and holes only)  -> nearest standard sheet thickness (strojtab.light.sheet)
A part is left alone when it is a library part (a standard in parts.json, a purchased type, a name the library
reads) or has "custom_reason" in parts.json. The check names the standard; the design decides (rule 21: adapt the
design around the standard size, or give the reason)."""
import math

import numpy as np

from . import core

PURCHASED = {"fastener", "bearing", "seal", "spring", "purchased", "electrical", "cable", "hose"}
PIN_D = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 40, 50]                     # ISO 2338 diameters
PIN_L = [2, 3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80,
         85, 90, 95, 100, 120, 140, 160, 180, 200]                                           # ISO 2338 lengths
NEAR = 0.35   # relative difference up to which a custom part "is" the standard one, only in an odd size
import re  # noqa: E402
METAL = re.compile(r"s235|s355|dc0|ocel|steel|nerez|stainless|1\.4\d{3}|alu|hlin|en aw|aw-|\b(al|cu)\b|mosaz|brass|měď|copper|zinc|zinek")
METAL_NAME = re.compile(r"plech|sheet|blech|metal", re.I)


def _is_library(name, info):
    if info.get("custom_reason") or info.get("standard") or info.get("type") in PURCHASED:
        return True
    try:
        from . import std
        from .scaffold import base_name
        return bool(std.dims(base_name(name)))
    except Exception:  # noqa: BLE001
        return False


def _surface_kinds(shape):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone
    planes, other = [], 0
    for f in core.faces(shape):
        s = BRepAdaptor_Surface(f)
        t = s.GetType()
        if t == GeomAbs_Plane:
            n = s.Plane().Axis().Direction()
            planes.append(np.array([n.X(), n.Y(), n.Z()]))
        elif t not in (GeomAbs_Cylinder, GeomAbs_Cone):   # cones: chamfers
            other += 1
    return planes, other


def _span(shape, d):
    """Extent of the shape along unit direction d (from its bounding box corners)."""
    b = core.bbox(shape)
    c = np.array([[b[i], b[j + 1], b[k + 2]] for i in (0, 3) for j in (0, 3) for k in (0, 3)])
    p = c @ d
    return float(p.max() - p.min())


def _washer(D, d, h):
    from . import std
    best = min(std.ISO7089.items(), key=lambda kv: abs(kv[1][0] - d) + abs(kv[1][1] - D) + abs(kv[1][2] - h))
    return best


def _classify(shape):
    """(kind, sizes) of a custom solid, or None."""
    from .digest import _cyl_features
    planes, other = _surface_kinds(shape)
    if other:
        return None
    cyl = _cyl_features(shape)
    convex = [c for c in cyl if not c["concave"]]
    concave = [c for c in cyl if c["concave"]]
    if len(convex) == 1 and len(concave) <= 1:
        ax = np.array(convex[0]["dir"], float)
        ax /= np.linalg.norm(ax)
        L = _span(shape, ax)
        D = 2 * convex[0]["r"]
        if concave and abs(abs(np.dot(np.array(concave[0]["dir"], float), ax)) - 1) < 1e-4:
            d = 2 * concave[0]["r"]
            if L <= 0.4 * D:
                return "ring", {"D": D, "d": d, "h": L}
            return None   # a thick ring / bushing: no table here yet
        if not concave and L >= 1.5 * D and D <= 50:
            return "pin", {"d": D, "L": L}
        return None
    # hex: six side planes round one axis (+ two caps), maybe one bore
    if len(planes) >= 8 and not convex and len(concave) <= 1:
        for cap in planes:
            sides = [n for n in planes if abs(np.dot(n, cap)) < 1e-6]
            if len(sides) == 6:
                angs = sorted(round(math.degrees(math.acos(max(-1, min(1, abs(np.dot(sides[0], n)))))) % 180)
                              for n in sides)
                if set(angs) <= {0, 60, 120}:
                    s = min(_span(shape, n) for n in sides)
                    return "hex", {"s": s, "m": _span(shape, cap)}
    # plate: planes (and holes) only, one thin direction
    if not convex:
        b = core.bbox(shape)
        ext = sorted(b[i + 3] - b[i] for i in range(3))
        if ext[0] <= 20 and ext[0] <= 0.15 * ext[1]:
            return "plate", {"t": ext[0]}
    return None


def _finding(name, kind, z):
    if kind == "ring":
        m, (d1, d2, h) = _washer(z["D"], z["d"], z["h"])
        # a washer only when BOTH diameters fit (15 %) and the thickness is near: a 51 x 56 sealing ring is no M24
        # washer (25 x 44); rings the washer table does not hold are not reported rather than reported wrong
        if abs(d1 - z["d"]) > 0.15 * d1 or abs(d2 - z["D"]) > 0.15 * d2 or abs(h - z["h"]) > 0.5 * h + 0.3:
            return None
        same = abs(d1 - z["d"]) < 0.05 and abs(d2 - z["D"]) < 0.05 and abs(h - z["h"]) < 0.05
        code = f"ISO 7089 {m}"
        what = (f"{name} is a washer {z['d']:.4g} x {z['D']:.4g} x {z['h']:.3g}: " +
                ("exactly " + code + " - place it from the library (parts.json, bill of materials, colour)" if same
                 else f"nearest {code} ({d1:g} x {d2:g} x {h:g}): use it and adapt the parts around it"))
        return code, what
    if kind == "pin":
        d = min(PIN_D, key=lambda x: abs(x - z["d"]))
        L = min(PIN_L, key=lambda x: abs(x - z["L"]))
        if abs(d - z["d"]) > NEAR * d:
            return None
        code = f"ISO 2338 {d:g}m6x{L:g}"
        same = abs(d - z["d"]) < 0.02 and abs(L - z["L"]) < 0.05
        return code, (f"{name} is a pin d{z['d']:.3g} x {z['L']:.4g}: " +
                      ("exactly " + code + " - place it from the library" if same else
                       f"nearest {code}: use it (a dowel pin is bought, hardened and ground; the hole is d H7)"))
    if kind == "hex":
        from . import std
        m, (s, mh) = min(std.ISO4032.items(), key=lambda kv: abs(kv[1][0] - z["s"]) + 0.3 * abs(kv[1][1] - z["m"]))
        if abs(s - z["s"]) > NEAR * s:
            return None
        code = f"ISO 4032 {m}"
        return code, (f"{name} is a hex s{z['s']:.3g} x {z['m']:.3g}: nearest {code} (s {s:g}, m {mh:g}) - a nut from "
                      f"the library, or a hex of a standard wrench size")
    if kind == "plate":
        from .strojtab import light as st
        if not z.get("metal"):   # wood, OSB, plasterboard: other series, not the steel sheet table
            return None
        t = z["t"]
        try:
            ts = float(st.sheet(t))
        except Exception:  # noqa: BLE001
            return None
        if abs(ts - t) < 1e-3:
            return None
        lower = [x for x in (getattr(st, "SHEETS", None) or []) if x < t]
        return f"sheet {ts:g} mm", (f"{name} is a plate {t:.3g} mm thick, not a standard sheet: use {ts:g} mm "
                                    f"(st.sheet({t:.3g})) or a thinner standard one, and adapt the parts around it")
    return None


def _grooves(shape):
    """Circlip-like grooves: a short coaxial cylinder of smaller (shaft) / larger (bore) radius next to the main one.
    -> [(bore, d, groove_d, groove_w)]"""
    from .digest import _cyl_features
    feats = _cyl_features(shape)
    groups = []
    for f in feats:
        d_, o_ = np.array(f["dir"], float), np.array(f["foot"], float)
        for g in groups:
            if g["concave"] == f["concave"] and abs(abs(np.dot(g["dir"], d_)) - 1) < 1e-4 and \
                    np.linalg.norm(np.cross(o_ - g["foot"], g["dir"])) < 0.01:
                g["cyl"].append(f)
                break
        else:
            groups.append({"dir": d_, "foot": o_, "concave": f["concave"], "cyl": [f]})
    out = []
    for g in groups:
        if len(g["cyl"]) < 2:
            continue
        main_r = max(c["r"] for c in g["cyl"]) if not g["concave"] else min(c["r"] for c in g["cyl"])
        d = 2 * main_r
        for c in g["cyl"]:
            w = abs(c["t1"] - c["t0"])
            depth = (main_r - c["r"]) if not g["concave"] else (c["r"] - main_r)
            if 0 < depth <= 0.12 * main_r + 0.2 and 0 < w <= max(0.15 * d, 1.0) and w < 6:
                out.append((g["concave"], d, 2 * c["r"], w))
    return out


def _groove_findings(name, shape):
    from .strojtab import light as st
    out = []
    for bore, d, gd, gw in _grooves(shape):
        try:
            t = st.circlip(round(d, 3), bore=bore)
        except Exception:  # noqa: BLE001 - not a table size: not a circlip groove we can judge
            continue
        if abs(t.groove_d - gd) <= 0.05 and abs(t.groove_w - gw) <= 0.05:
            continue
        where = "bore" if bore else "shaft"
        out.append({"part": name, "kind": "groove", "standard": f"circlip groove d{d:g} ({t.std})",
                    "text": f"{name}: a circlip groove on the {where} d{d:g} is {gd:.4g} x {gw:.3g}; the table "
                            f"({t.designation}) says {t.groove_d:g} x {t.groove_w:g}, edge >= {t.edge_min:g} - cut it with "
                            f"st.cut_circlip_groove({d:g}, ...) / parts.cut(.., \"DIN {472 if bore else 471} {d:g}\", "
                            "\"groove\")"})
    return out


def check(step):
    def go():
        model = core.load(step)
        owners, seen = {}, set()
        for i in model:
            owners.setdefault(i.owner, []).append(i)
        out, n = [], 0
        for owner, sols in owners.items():
            info = sols[0].info or {}
            lib = _is_library(owner, {k: v for k, v in info.items() if k != "custom_reason"})
            if not lib:   # features by the tables: also on a part that is custom for a reason
                for s in sols:
                    try:
                        out += _groove_findings(owner, s.shape)
                    except Exception:  # noqa: BLE001
                        pass
            if len(sols) != 1 or _is_library(owner, info):
                continue
            n += 1
            try:
                c = _classify(sols[0].shape)
            except Exception:  # noqa: BLE001 - a part the classifier cannot read is simply not compared
                c = None
            if not c:
                continue
            if c[0] == "plate":
                mat = str(info.get("material") or "").lower()
                c[1]["metal"] = bool(METAL.search(mat) or METAL_NAME.search(owner))
            f = _finding(owner, *c)
            if f and owner not in seen:
                seen.add(owner)
                out.append({"part": owner, "kind": c[0], "standard": f[0], "text": f[1]})
        return {"ok": True, "checked": n, "findings": out}
    import hashlib
    import json
    pj = hashlib.sha1(json.dumps(core.parts_info(step), sort_keys=True, default=str).encode()).hexdigest()[:12]
    return core.cached(step, "standard", f"v1|{pj}", go)   # a custom_reason added in parts.json counts at once


def text(r, limit=6):
    """Lines for the after-export report."""
    f = r.get("findings") or []
    if not f:
        return []
    out = [f"  standard: {len(f)} custom part(s) or feature(s) match a standard one (design rule 21: use the library "
           "or the table; a custom part for a real reason: \"custom_reason\" in parts.json)"]
    out += ["    - " + x["text"] for x in f[:limit]]
    if len(f) > limit:
        out.append(f"    ... {len(f) - limit} more: cad4ai standard M")
    return out
