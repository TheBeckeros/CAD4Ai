"""Standard first (docs/design-rules.md, rule 21): custom parts compared by their SHAPE with the library and the tables.

check(step) -> {"ok", "checked": n custom parts, "findings": [{part, kind, standard, text}]}
    ring  (two coaxial cylinders, flat)  -> nearest ISO 7089 washer
    pin   (one solid cylinder, long)     -> nearest ISO 2338 dowel pin (d series, ISO length series)
    hex   (six faces round an axis)      -> nearest ISO 4032 nut
    plate (flat, planes and holes only)  -> nearest standard sheet thickness (strojtab.light.sheet)
Features by the tables: circlip grooves, keyseats (right by DIN or by ČSN), undercuts, seats and shoulders of bearings,
groups of screw holes with no screw, library screws, pins and keys in a length nobody sells.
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


BAND = re.compile(r"belt|[řr]emen", re.I)
NO_BAND = re.compile(r"clip|guard|cover|kryt|tension|nap[ií]n|pulley|[řr]emenic|wheel|kladk|roller|v[aá]l|clamp|buckle|p[řr]ezk|frame|holder|dr[zž][aá]k|screw|motor|housing|deck", re.I)
COIL = re.compile(r"spring|pru[zž]in", re.I)
NO_COIL = re.compile(r"pin(?![a-z])|kol[ií]k|washer|podlo[zž]|plunger|seat|cup|guide|rod|holder|retain|clip|(?<!sp)ring|leaf|blade|flat|disc|tal[ií][rř]|list|housing|box|cap|tube|pouzdr|dr[zž][aá]k|vod[ií]t", re.I)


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


BUILDING = 5000.0      # [mm] in a model this large a short rod of unknown material is a pipe or a cable, not a dowel pin


def _no_pin(inst, info, building):
    """A plain cylinder that is no dowel pin: something flexible, a threaded stud, in a building anything not said to be metal."""
    if inst.flexible or info.get("type") in ("pipe", "cable", "hose"):
        return True
    if building and not METAL.search(str(info.get("material") or "").lower()):
        return True
    import cadquery as cq
    from . import threads
    if threads.find(cq.Shape.cast(inst.shape)):
        return True
    return bool(re.search(r"z[áa]vit|thread|stud|tyc|tyč|pipe|trubk|kabel|cable|wire|hadic|vodi[čc]", inst.owner, re.I))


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
        # a pin has flat faces only at its ends (a shaft with a keyseat or a flat is no pin)
        if not concave and L >= 1.5 * D and D <= 50 and all(abs(abs(np.dot(n, ax)) - 1) < 1e-3 for n in planes) \
                and abs(core.props(shape)[0] - math.pi * D * D / 4 * L) < .1 * math.pi * D * D / 4 * L:      # and nothing but that cylinder: no cone, no head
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
        if z["L"] > 1.05 * PIN_L[-1] or z.get("other"):      # longer than any pin; a cable, a pipe, a rod, a threaded stud
            return None
        d = min(PIN_D, key=lambda x: abs(x - z["d"]))
        L = min(PIN_L, key=lambda x: abs(x - z["L"]))
        if abs(d - z["d"]) > max(.05, min(.04 * d, .3)):       # a d14 is a shaft somebody chose, no bad 12 mm pin
            return None
        code = f"ISO 2338 {d:g}m6x{L:g}"
        same = abs(d - z["d"]) < 0.02 and abs(L - z["L"]) < 0.05
        return code, (f"{name} is a pin d{z['d']:.3g} x {z['L']:.4g}: " +
                      ("exactly " + code + " - place it from the library" if same else
                       f"nearest {code}: use it (a dowel pin is bought, hardened and ground; the hole is d H7)"))
    if kind == "hex":
        from . import std
        m, (s, mh) = min(std.ISO4032.items(), key=lambda kv: abs(kv[1][0] - z["s"]) + 0.3 * abs(kv[1][1] - z["m"]))
        if abs(s - z["s"]) > NEAR * s or z["m"] > 1.6 * mh:      # a long hexagon is a spacer or a bar, no nut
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


def _axis_groups(feats, concave=None):
    """Cylinder features grouped by axis line; each with its interval [s0, s1] along the group's direction."""
    groups = []
    for f in feats:
        if concave is not None and f["concave"] != concave:
            continue
        d_, o_ = np.array(f["dir"], float), np.array(f["foot"], float)
        for g in groups:
            if abs(abs(np.dot(g["dir"], d_)) - 1) < 1e-4 and np.linalg.norm(np.cross(o_ - g["foot"], g["dir"])) < 0.01:
                break
        else:
            g = {"dir": d_ / np.linalg.norm(d_), "foot": o_, "cyl": []}
            groups.append(g)
        base = float(np.dot(o_ - g["foot"], g["dir"]))
        sg = 1.0 if np.dot(d_, g["dir"]) > 0 else -1.0
        a, b = base + sg * f["t0"], base + sg * f["t1"]
        g["cyl"].append(dict(f, s0=min(a, b), s1=max(a, b)))
    return groups


def _grooves(shape):
    """Short coaxial cylinders cut into a shaft (convex) or a bore (concave), judged by their neighbours on the axis:
    the same diameter on both sides = a circlip groove; the diameter on one side and a shoulder on the other = an
    undercut. -> [(kind "circlip" | "undercut", bore, d, groove_d, groove_w)]"""
    from .digest import _cyl_features
    out = []
    for g in _axis_groups(_cyl_features(shape)):
        cyl = g["cyl"]
        for c in cyl:
            w = c["s1"] - c["s0"]
            if w <= 0 or w >= 6:
                continue
            bore = c["concave"]
            # neighbours of the same kind touching its ends
            nb = {}
            for side, s in (("lo", c["s0"]), ("hi", c["s1"])):
                for o in cyl:
                    if o is not c and o["concave"] == bore and abs((o["s1"] if side == "lo" else o["s0"]) - s) < 0.05:
                        nb[side] = o
            deeper = (lambda o: o["r"] > c["r"]) if not bore else (lambda o: o["r"] < c["r"])
            ends = [o for o in nb.values() if deeper(o)]
            if len(ends) == 2 and abs(ends[0]["r"] - ends[1]["r"]) < 0.01:
                R = ends[0]["r"]
                if bore and abs((ends[0]["s1"] - ends[0]["s0"]) - (ends[1]["s1"] - ends[1]["s0"])) < 0.2:
                    continue           # in the middle of a bush: an oil groove
                if abs(R - c["r"]) <= 0.12 * R + 0.2 and w <= max(0.15 * 2 * R, 1.0):
                    out.append(("circlip", bore, 2 * R, 2 * c["r"], w))
            elif len(ends) == 2:   # the journal on one side, the shoulder on the other: an undercut
                R = min(o["r"] for o in ends) if not bore else max(o["r"] for o in ends)
                if abs(R - c["r"]) <= 1.0:
                    out.append(("undercut", bore, 2 * R, 2 * c["r"], w))
            elif len(ends) == 1:
                R = ends[0]["r"]
                side = "hi" if nb.get("lo") is ends[0] else "lo"
                edge = c["s1"] if side == "hi" else c["s0"]
                # a shoulder beyond the other end: a cylinder of the other size starting within 3 mm
                shoulder = any(o is not c and o["concave"] == bore and not deeper(o) and o["r"] != c["r"] and
                               (o["s0"] - edge if side == "hi" else edge - o["s1"]) >= -0.05 and
                               (o["s0"] - edge if side == "hi" else edge - o["s1"]) <= 3 for o in cyl)
                if shoulder and abs(R - c["r"]) <= 1.0:
                    out.append(("undercut", bore, 2 * R, 2 * c["r"], w))
    return out


def _planes(shape):
    """[(unit normal, point)] of the planar faces."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    out = []
    for f in core.faces(shape):
        s = BRepAdaptor_Surface(f)
        if s.GetType() == GeomAbs_Plane:
            pl = s.Plane()
            n, p = pl.Axis().Direction(), pl.Location()
            out.append((np.array([n.X(), n.Y(), n.Z()]), np.array([p.X(), p.Y(), p.Z()])))
    return out


def _middles(shape):
    """[(normal, middle)] of the flat faces."""
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from . import drawing
    out = []
    for kind, _, n, _, _, f in drawing._surfaces(shape):
        if kind == "plane" and n is not None:
            g = GProp_GProps()
            BRepGProp.SurfaceProperties_s(f, g)
            c = g.CentreOfMass()
            out.append((np.array(n, float), np.array([c.X(), c.Y(), c.Z()])))
    return out


def _keyseats(shape):
    """Keyseats in a shaft: two opposite side walls parallel to the axis, symmetric about it, and a bottom plane
    between them. -> [(d, b, t)] with t measured from the shaft surface (as the table gives it)."""
    from .digest import _cyl_features
    convex = [f for f in _cyl_features(shape) if not f["concave"]]
    if not convex:
        return []
    main = max(convex, key=lambda f: f["area"])
    ax = np.array(main["dir"], float)
    ax /= np.linalg.norm(ax)
    o = np.array(main["foot"], float)
    if _span(shape, ax) < 3 * main["r"]:   # a shaft is long; a piston or a hub with pockets is not
        return []
    par = [(n, p) for n, p in _middles(shape) if abs(np.dot(n, ax)) < 1e-4]
    steps = [(f["r"], *sorted(float(np.dot(np.array(f["foot"], float) + np.array(f["dir"], float) * t - o, ax)) for t in (f["t0"], f["t1"]))) for f in convex
             if abs(abs(np.dot(np.array(f["dir"], float), ax)) - 1) < 1e-4 and np.linalg.norm(np.cross(np.array(f["foot"], float) - o, ax)) < .05]
    out = []
    for i, (n1, p1) in enumerate(par):
        at = float(np.dot(p1 - o, ax))
        R = max((r for r, a, b in steps if a - .1 <= at <= b + .1), default=main["r"])      # the step this keyseat is in, not the largest one
        for n2, p2 in par[i + 1:]:
            if abs(float(np.dot(p2 - p1, ax))) > .5:
                continue
            if abs(np.dot(n1, n2)) < 0.9999:   # parallel walls (a plane's normal is not the face's orientation)
                continue
            b = abs(float(np.dot(n1, p2 - p1)))
            if not 0.5 < b < R or abs(float(np.dot(n1, o - (p1 + p2) / 2))) > 0.05:
                continue
            for n3, p3 in par:
                if abs(np.dot(n3, n1)) < 1e-4 and abs(float(np.dot(p3 - p1, ax))) < .5:
                    rb = abs(float(np.dot(n3, o - p3)))
                    if 0.2 < R - rb < 0.6 * R:
                        out.append((round(2 * R, 3), round(b, 3), round(R - rb, 3)))
    return sorted(set(out))


def _keyseat_findings(name, shape):
    from .strojtab import light as st
    out = []
    for d, b, t in _keyseats(shape):
        try:
            k, csn = st.key(d), st.key(d, std="CSN")
        except Exception:  # noqa: BLE001 - not a table shaft size
            continue
        if any(abs(x.b - b) <= 0.05 and abs(x.t - t) <= 0.05 for x in (k, csn)):   # right by either standard
            continue
        if abs(k.b - b) > 0.2 * k.b or not 0.5 * k.t <= t <= 1.6 * k.t:
            continue   # far from any key of this shaft: a slot or a pocket, not a keyseat in an odd size
        out.append({"part": name, "kind": "keyseat", "standard": f"key {k.designation}",
                    "text": f"{name}: a keyseat in the shaft d{d:g} is {b:g} wide x {t:g} deep; the table ({k.designation}) "
                            f"says b {k.b:g}, t {k.t:g} (hub t1 {k.t1:g}) - cut it with st.keyseat_cutter({d:g}, L, z0) "
                            f"or parts.cut(.., \"DIN 6885 A {k.b:g}x{k.h:g}x<L>\", \"shaft\")"})
    return out


def _bearing_findings(model):
    """Shoulders next to library bearings: the shaft shoulder must reach the table's minimum (the inner ring rests on
    it), the housing shoulder must not open beyond the table's maximum (the outer ring rests on it)."""
    import re as _re
    from .digest import _cyl_features
    from .strojtab import light as st
    out = []
    feats = {}

    def cyls(i):
        if i.name not in feats:
            try:
                feats[i.name] = _cyl_features(i.shape)
            except Exception:  # noqa: BLE001
                feats[i.name] = []
        return feats[i.name]
    brgs = [i for i in model if (i.info or {}).get("type") == "bearing" and (i.info or {}).get("standard")]
    for bi in brgs:
        m = _re.search(r"\b(NU|NJ|N)?\s?(\d{3,5})\b", str(bi.info["standard"]))
        if not m:
            continue
        try:
            t = st.bearing((m.group(1) or "") + m.group(2))
        except Exception:  # noqa: BLE001
            continue
        bore = [f for f in cyls(bi) if f["concave"] and abs(2 * f["r"] - t.d) < 0.1]
        if not bore:
            continue
        ax = np.array(bore[0]["dir"], float)
        ax /= np.linalg.norm(ax)
        o = np.array(bore[0]["foot"], float)
        bb = core.bbox(bi.shape)
        corners = np.array([[bb[i], bb[j + 1], bb[k + 2]] for i in (0, 3) for j in (0, 3) for k in (0, 3)])
        s = (corners - o) @ ax
        b0, b1 = float(s.min()), float(s.max())
        for oi in model:
            if oi.owner == bi.owner:
                continue
            co = [f for f in cyls(oi) if abs(abs(np.dot(np.array(f["dir"]) / np.linalg.norm(f["dir"]), ax)) - 1) < 1e-4
                  and np.linalg.norm(np.cross(np.array(f["foot"], float) - o, ax)) < 0.05]
            if not co:
                continue
            for f in co:
                base = float(np.dot(np.array(f["foot"], float) - o, ax))
                sg = 1.0 if np.dot(np.array(f["dir"], float), ax) > 0 else -1.0
                f["_s"] = sorted((base + sg * f["t0"], base + sg * f["t1"]))
            seat = lambda f, r: abs(2 * f["r"] - r) < 0.1 and f["_s"][1] > b0 + 0.5 and f["_s"][0] < b1 - 0.5  # noqa: E731
            beside = lambda f: abs(f["_s"][1] - b0) < 1.0 or abs(f["_s"][0] - b1) < 1.0  # noqa: E731
            for hollow, want, word in ((False, t.d, "shaft"), (True, t.D, "housing bore")):
                near = [f for f in co if f["concave"] == hollow and min(f["_s"][1], b1) - max(f["_s"][0], b0) > 0.5 * (b1 - b0)
                        and abs(2 * f["r"] - want) < 0.06 * want]
                if near and not any(seat(f, want) for f in near):       # it runs through the bearing, but in another size
                    got = 2 * min(near, key=lambda f: abs(2 * f["r"] - want))["r"]
                    out.append({"part": oi.owner, "kind": "bearing seat", "standard": f"{word} d{want:g}",
                                "text": f"{oi.owner}: the {word} at bearing {bi.owner} ({t.code}) is d{got:.4g}; the bearing needs "
                                        f"d{want:g} there (its fit is a tolerance, not a gap in the model)"})
            if any(not f["concave"] and seat(f, t.d) for f in co):
                sh = [f for f in co if not f["concave"] and 2 * f["r"] > t.d + 0.1 and beside(f)]
                if sh and min(2 * f["r"] for f in sh) < t.shaft_shoulder_d - 0.05:
                    ds = min(2 * f["r"] for f in sh)
                    out.append({"part": oi.owner, "kind": "bearing seat", "standard": f"shaft shoulder >= {t.shaft_shoulder_d:g}",
                                "text": f"{oi.owner}: the shoulder beside bearing {bi.owner} ({t.code}) is d{ds:g}; the table "
                                        f"({t.designation}) wants at least d{t.shaft_shoulder_d:g}, fillet <= {t.fillet_max:g} - "
                                        "the inner ring is not supported (st.bearing gives the seat)"})
            if any(f["concave"] and seat(f, t.D) for f in co):
                sh = [f for f in co if f["concave"] and 2 * f["r"] < t.D - 0.1 and beside(f)]
                if sh and max(2 * f["r"] for f in sh) > t.housing_shoulder_D + 0.05:
                    dh = max(2 * f["r"] for f in sh)
                    out.append({"part": oi.owner, "kind": "bearing seat",
                                "standard": f"housing shoulder <= {t.housing_shoulder_D:g}",
                                "text": f"{oi.owner}: the housing shoulder beside bearing {bi.owner} ({t.code}) is D{dh:g}; the "
                                        f"table ({t.designation}) allows at most D{t.housing_shoulder_D:g} - the outer ring is "
                                        "not supported"})
    return out


def _empty_screw_holes(model):
    """Three or more equal clearance holes (ISO 273) of a made part with nothing in any of them, in a model that does have
    fasteners: the screws were forgotten, or the part is bolted to something outside the model."""
    import cadquery as cq
    from . import std
    from .digest import _cyl_features

    def filled(shape, p):
        return any(so.isInside(cq.Vector(*p), 1e-4) for so in cq.Shape.cast(shape).Solids())
    if not any(i.type == "fastener" for i in model):
        return []
    dia = {round(x, 2): m for m, row in std.THREAD.items() if float(m[1:]) >= 3 for x in row[2:5]}
    out, boxes, seen = [], [core.bbox(i.shape, False) for i in model], set()
    for i in model:
        if i.owner in seen or (i.info or {}).get("standard") or i.type in PURCHASED:
            continue
        groups = {}
        # the narrowest cylinder of each axis: a counterbore d8.4 round an M4 hole is no hole for an M8
        for c in (min(g["cyl"], key=lambda x: x["r"]) for g in _axis_groups(_cyl_features(i.shape), concave=True)):
            d = round(2 * c["r"], 2)
            n = c["t1"] - c["t0"]
            if c["concave"] and d in dia and c.get("ang", 0) > 6.2 and 0.3 * d < n < 8 * d:
                a = np.array(c["dir"], float)
                k = (d, tuple(np.round(a if tuple(np.round(a, 3)) >= tuple(np.round(-a, 3)) else -a, 2)))
                groups.setdefault(k, []).append(np.array(c["foot"], float) + a * (c["t0"] + c["t1"]) / 2)
        for (d, _), pts in groups.items():
            if len(pts) < 3:
                continue
            if any(j.owner != i.owner and all(b[k] <= p[k] <= b[k + 3] for k in range(3)) and filled(j.shape, p)
                   for p in pts for j, b in zip(model, boxes)):
                continue
            seen.add(i.owner)
            out.append({"part": i.owner, "kind": "empty screw holes", "standard": f"{dia[d]} screws",
                        "text": f"{i.owner}: {len(pts)} holes d{d:g} (clearance for {dia[d]}) have no screw in them: add the screws "
                                f"(parts.bolt_joint / place), or say in parts.json \"custom_reason\" what they are for"})
    return out


SHOULDER_L = [10, 12, 16, 20, 25, 30, 35, 40, 50, 60, 70, 80, 90, 100, 120]       # ISO 7379


def lengths_of(family, path):
    """The lengths a screw, pin or key of this family is sold in, or None (rods and profiles are cut to length)."""
    from .strojtab.full import fasteners2, keys, pins
    if family == "ISO 7379":
        return SHOULDER_L
    if family == "DIN 6885":
        return sorted({6, *keys.LENGTHS})
    if family in ("ISO 7049", "ISO 7050", "ISO 1479", "DIN 580"):
        return None                       # self-tapping: another series (9.5, 13, 16, 19 ...); an eye bolt has one length
    if path.startswith("Šrouby/") and family != "DIN 976":
        return fasteners2.SCREW_LENGTHS
    if family in ("ISO 2338", "ISO 8734", "ISO 8735"):
        return pins.PIN_LENGTHS
    if family in ("ISO 8752", "ISO 13337"):
        return pins.SPRING_PIN_LENGTHS
    if family.startswith("ISO 2341"):
        return pins.CLEVIS_LENGTHS
    return None


def _length_findings(model):
    """Library screws, pins and keys in a length nobody sells (M8x33): once for each designation."""
    from . import famreg
    parts = {}
    for i in model:
        code = (i.info or {}).get("standard")
        if code and not (i.info or {}).get("custom_reason"):
            parts.setdefault(str(code), {})[i.owner] = 1
    out = []
    for code, names in parts.items():
        try:
            f, d = famreg.lookup(code)
        except (ValueError, KeyError):
            continue
        L = d and (d.get("ls") or d.get("L"))
        row = lengths_of(f.id, f.path) if L else None
        if not row or L > row[-1] or any(abs(x - L) < 1e-6 for x in row):
            continue
        near = [str(f"{x:g}") for x in (max([x for x in row if x < L], default=None), min(x for x in row if x > L)) if x]
        name = next(iter(names))
        out.append({"part": name, "kind": "length", "standard": f"{f.id} length {' or '.join(near)}",
                    "text": f"{name}{f' and {len(names) - 1} more' if len(names) > 1 else ''}: {code} is not sold {L:g} mm long: "
                            f"take {' or '.join(near)} mm, or say in parts.json \"custom_reason\" that it is cut to length"})
    return out


def _groove_findings(name, shape):
    from .strojtab import light as st
    out = []
    for kind, bore, d, gd, gw in _grooves(shape):
        if kind == "undercut":
            if bore or abs(2 * d - round(2 * d)) > 0.04:
                continue   # undercuts in bores: no table here; d75.92 is a piston's land, not a shaft
            try:
                t = st.undercut(round(d, 3))
            except Exception:  # noqa: BLE001
                continue
            h = (d - gd) / 2
            if abs(h - t.h) <= 0.05 and gw <= t.b + 0.2:
                continue
            out.append({"part": name, "kind": "undercut", "standard": f"undercut {t.designation}",
                        "text": f"{name}: an undercut at the shoulder of d{d:g} is {h:.2g} deep x {gw:.3g} wide; the "
                                f"table says form {t.form} {t.designation} (depth {t.h:g}, width {t.b:g}, R {t.R:g}) - "
                                f"cut it with st.undercut_cutter({d:g}, z_shoulder)"})
            continue
        dn = round(d)                  # a bore modelled with its running clearance (20.03) is still a 20 mm bore
        if abs(d - dn) > 0.1:
            continue
        rows = []
        for norm in ("DIN", "CSN"):
            try:
                rows.append(st.circlip(dn, bore=bore, std=norm))
            except Exception:  # noqa: BLE001 - not a size of this table
                pass
        if not rows or any(abs(t.groove_d - gd) <= 0.05 and abs(t.groove_w - gw) <= 0.05 for t in rows):
            continue
        t = rows[0]
        deep = abs(d - gd) / max(1e-6, abs(dn - t.groove_d))
        if abs(d - dn) > 0.005 and not (0.6 <= deep <= 1.6 and 0.6 <= gw / t.groove_w <= 1.6):
            continue                   # a piston ring's or an oil groove
        d = dn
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
        bbs = [core.bbox(i.shape, False) for i in model]
        building = bool(bbs) and max(max(b[k + 3] for b in bbs) - min(b[k] for b in bbs) for k in range(3)) > BUILDING
        # a shaft with a bearing lock washer has a slot for its inner tab: no keyseat in an odd size
        tabs = any(re.match(r"MB\d|DIN 5406", str((i.info or {}).get("standard") or "")) for i in model)
        for owner, sols in owners.items():
            info = sols[0].info or {}
            if info.get("read") == "shape":      # shaped like a standard part, not taken from the library: that is what this check is for
                info = {k: v for k, v in info.items() if k not in ("type", "standard", "read")}
            if COIL.search(owner) and not NO_COIL.search(owner) and not any(info.get(k) for k in ("spring", "spring_rod", "standard", "custom_reason")):
                stem = re.sub(r"[_ ~#]*\d*$", "", owner)
                if stem not in seen:
                    seen.add(stem)
                    out.append({"part": owner, "kind": "spring", "standard": "EN 13906",
                                "text": f"{owner}: a spring that is only drawn: nobody knows its force. from cadtools import spring; spring.compression(F1=, L1=, F2=, L2=, over=, "
                                        "inside=) | extension | torsion finds the wire and the turns, .place(at, to, ends=(\"A\", \"B\")) draws it and it moves with the parts"})
                continue
            if BAND.search(owner) and not NO_BAND.search(owner) and "belt" not in seen and not any(info.get(k) for k in ("belt", "standard", "custom_reason")):
                seen.add("belt")
                out.append({"part": owner, "kind": "belt", "standard": "belt",
                            "text": f"{owner}: a belt that is only drawn: its length may not be a whole number of teeth, or one can not buy it. from cadtools import belt; belt.timing(\"5M\", "
                                    "[(\"PULLEY_1\", at, teeth), ..], width=15) | vee | flat: the axle distance that fits, belt and pulleys drawn, the wheels turn together"})
            lib = _is_library(owner, {k: v for k, v in info.items() if k != "custom_reason"})
            if not lib:   # features by the tables: also on a part that is custom for a reason
                for s in sols:
                    for fn in (_groove_findings, _keyseat_findings) if not tabs else (_groove_findings,):
                        try:
                            out += fn(owner, s.shape)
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
            if c[0] == "pin":
                c[1]["other"] = _no_pin(sols[0], info, building)
            f = _finding(owner, *c)
            if f and owner not in seen:
                seen.add(owner)
                out.append({"part": owner, "kind": c[0], "standard": f[0], "text": f[1]})
        for fn in (_bearing_findings, _length_findings, *(() if building else (_empty_screw_holes,))):
            try:
                out += fn(model)
            except Exception:  # noqa: BLE001
                pass
        reasons = {o for o, v in owners.items() if (v[0].info or {}).get("custom_reason")}
        out = [x for x in out if x["kind"] != "empty screw holes" or x["part"] not in reasons]
        return {"ok": True, "checked": n, "findings": out}
    import hashlib
    import json
    pj = hashlib.sha1(json.dumps(core.parts_info(step), sort_keys=True, default=str).encode()).hexdigest()[:12]
    return core.cached(step, "standard", f"v8|{pj}", go)  # a custom_reason added in parts.json counts at once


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
