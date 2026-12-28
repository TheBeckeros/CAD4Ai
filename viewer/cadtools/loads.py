"""Does the whole design carry what its life brings: the listed loads followed through every contact, screw and part.

<model>.loads.json (docs/design/2026-12-27-loads.md; a variant falls back to the model's):
  {"hold": ["WALL_PLATE ymax"], "joined": ["FRAME* + FOOT*"], "loads": [
    {"name": "a child hangs on it", "kind": "INJURY", "on": "HOOK", "at": [0, -60, 20], "kg": 35},
    {"name": "key torque", "on": "SHAFT", "at": "xmax", "Nm": [40, 0, 0], "locked": ["CRANK"], "often": "thousands"}]}
hold    what the world holds ("PART xmin|xmax|ymin|ymax|zmin|zmax", "PART" whole); without it the model stands on the floor (+Z up)
joined  parts welded, glued or pressed together ("A* + B*", "A + B weld 4", "A + B glue 5": weld.py); threads and interference are found by themselves
kind    INJURY (breaking hurts somebody: margin 3), USE (2, also hard or clumsy use), MISHAP (1.2, a rare accident); "margin" says another
at      a side of the part ("zmax"), or a point of the model; "spread" mm round it (8)
N       [x, y, z] in newtons; "kg" = a weight; "Nm" = a torque vector. The realistic peak, no safety factor in it.
drop_m  instead of a force: it falls from this height [m] and lands on that place, on a hard floor. The force follows from the energy of
        the fall and how much the parts give; a softer floor is kinder, so it is an upper estimate
rpm, hours   how fast the shafts turn under this load, and how long they should: the life of the ball bearings (ISO 281)
locked  motion joints that are held during this load; "often": "sustained" | "thousands"
yield   {"PART*": MPa} for a material without strength data
A printed part is judged with its walls, infill and layers: parts.json "print": {"walls": 3, "infill": 40, "up": [0, 0, 1]}, else 2 walls and 15 %.

Parts are rigid bodies here and contacts push but do not pull (threads, joined and held ones do both), then every part is a body of its own in
balance under what its neighbours do to it (fem.free_body). An estimate: the forces share themselves by the size of the contacts.
"""
import fnmatch
import hashlib
import json
import math
import os
import re

import numpy as np

from . import core

G = 9.81
UNIT = 1000.0                 # [N] of a fall before its real force is known
GAP = 0.21                    # [mm] two faces this close carry a load (a running fit closes); a screw's clearance hole does not
PLAY = 0.6                    # [mm] a part that nothing holds may lean on what is this near, once it has moved that far
KN = 1e4                      # [N/mm per mm2] stiffness of a contact: only its share among the contacts matters
MU = 0.12                     # steel on steel, slightly oiled
MARGIN = {"INJURY": 3.0, "USE": 2.0, "MISHAP": 1.2}
SOFT = re.compile(r"tpe|tpu|rubber|pryž|guma|epdm|silic|silik|nbr|foam|pěna|korek|cork|felt|plsť", re.I)      # gives way: carries little beside a stiff part
PLASTIC = ("pla", "petg", "abs", "asa", "pa6", "pa12", "pa66", "nylon", "pom", "pc", "pe", "pp", "pmma", "tpu", "pvc", "ptfe")
SIDES = {f"{a}{e}": (k, e == "max") for k, a in enumerate("xyz") for e in ("min", "max")}
HOW = ('no loads listed. Before the parts are settled, write <model>.loads.json: 5 to 9 loads of its real life at their real peak (the job at full '
       'effort, clumsy use, forced or jammed, leaned on, dropped), each with where it lands and what holds the design: {"hold": ["PLATE ymax"], '
       '"joined": ["FRAME* + FOOT* weld 4"], "loads": [{"name": "..", "kind": "USE|INJURY|MISHAP", "on": "PART", "at": "zmax" or [x,y,z], '
       '"N": [0,0,-200] | "kg": 20 | "Nm": [0,0,5], "locked": ["JOINT"]}]}')


def file_of(step):
    base = core.side_base(step)
    return next((c for c in (base + ".loads.json", core.variant_base(base) + ".loads.json") if os.path.isfile(c)), None)


def read(step):
    f = file_of(step)
    if not f:
        return None
    with open(f, encoding="utf-8") as h:
        d = json.load(h)
    d = {"loads": d} if isinstance(d, list) else d
    if not isinstance(d, dict) or not isinstance(d.get("loads"), list) or not d["loads"]:
        raise ValueError(f"{os.path.basename(f)}: a list \"loads\" is missing")
    for k, x in enumerate(d["loads"], 1):
        x.setdefault("name", f"load {k}")
        bad = sorted(set(x) - {"name", "kind", "on", "at", "spread", "N", "kg", "Nm", "locked", "often", "margin", "why", "drop_m", "guess", "rpm", "hours"})
        if bad:
            raise ValueError(f"{x['name']}: unknown key {', '.join(bad)}")
        if not x.get("on") or not any(q in x for q in ("N", "kg", "Nm", "drop_m")):
            raise ValueError(f"{x['name']}: \"on\" (a part) and one of \"N\", \"kg\", \"Nm\", \"drop_m\" are needed")
        if "drop_m" in x and (not 0 < float(x["drop_m"]) <= 20 or not x.get("at")):
            raise ValueError(f"{x['name']}: \"drop_m\" is a height in metres, and \"at\" says on which side or corner it lands")
        x["kind"] = str(x.get("kind", "USE")).upper()
        if x["kind"] not in MARGIN:
            raise ValueError(f"{x['name']}: kind is USE, INJURY or MISHAP")
        if x.get("often") not in (None, "sustained", "thousands"):
            raise ValueError(f"{x['name']}: \"often\" is \"sustained\" or \"thousands\"")
    return d


# ---------------------------------------------------------------- the surface of a part, where it touches

def _rounds(shape):
    """[(axis point, axis direction, radius)] of the cylinders of a shape."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    out = {}
    for f in core.faces(shape):
        s = BRepAdaptor_Surface(f)
        if s.GetType() == GeomAbs_Cylinder:
            c = s.Cylinder()
            o, d = c.Axis().Location(), c.Axis().Direction()
            d = np.array([d.X(), d.Y(), d.Z()])
            o = np.array([o.X(), o.Y(), o.Z()])
            out[tuple(np.round(np.r_[o - (o @ d) * d, np.abs(d), c.Radius()], 3))] = (o, d, c.Radius())
    return list(out.values())


def _true(P, N, rounds):
    """The points of a meshed cylinder and their normals back on the cylinder: a pin of flat facets would not turn in its hole."""
    P, N = P.copy(), N.copy()
    for o, d, r in rounds:
        q = P - o
        q = q - (q @ d)[:, None] * d
        R = np.linalg.norm(q, axis=1)
        e = q / np.maximum(R, 1e-9)[:, None]
        c = (N * e).sum(1)
        m = (np.abs(R - r) < 0.03 * r + 0.02) & (np.abs(c) > 0.95) & (np.abs(N @ d) < 0.02)
        P[m] += (r - R[m])[:, None] * e[m]
        N[m] = e[m] * np.sign(c[m])[:, None]
    return P, N


def _samples(shape, box, target=300, least=0.35):
    """Points of the surface inside a box: (points, outward normals, areas)."""
    from .views import clip_triangles
    V, T = core.mesh(shape)
    for a in range(3):
        for op, v in ((">=", box[a]), ("<=", box[a + 3])):
            if len(T):
                V, T = clip_triangles(V, T, a, op, v)
    if not len(T):
        return np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0)
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    n = np.cross(b - a, c - a)
    A = np.linalg.norm(n, axis=1) / 2
    keep = A > 1e-9
    a, b, c, n, A = a[keep], b[keep], c[keep], n[keep], A[keep]
    n = n / (2 * A[:, None])
    s = max(least, math.sqrt(A.sum() / target))
    longest = np.sqrt(np.max([((x - y) ** 2).sum(1) for x, y in ((a, b), (b, c), (c, a))], axis=0))
    P, N, W = [], [], []
    m = np.clip(np.ceil(longest / s), 1, 60).astype(int)
    for k in np.unique(m):                         # a triangle cut into k x k equal ones: their centres
        t = m == k
        i, j = np.meshgrid(np.arange(k), np.arange(k), indexing="ij")
        up, dn = i + j < k, i + j < k - 1
        u = np.r_[(i[up] + 1 / 3) / k, (i[dn] + 2 / 3) / k]
        v = np.r_[(j[up] + 1 / 3) / k, (j[dn] + 2 / 3) / k]
        p = a[t][:, None] * (1 - u - v)[None, :, None] + b[t][:, None] * u[None, :, None] + c[t][:, None] * v[None, :, None]
        P.append(p.reshape(-1, 3))
        N.append(np.repeat(n[t], len(u), 0))
        W.append(np.repeat(A[t] / len(u), len(u)))
    P, N, W = np.concatenate(P), np.concatenate(N), np.concatenate(W)
    P, N = _true(P, N, _rounds(shape))
    if len(P) > 1.5 * target:                      # finely meshed: the points of a cell that look the same way become one
        key = np.c_[np.floor(P / s), np.round(N * 1.5)].astype(int)
        inv = np.unique(key, axis=0, return_inverse=True)[1].ravel()
        w = np.bincount(inv, weights=W)
        P, N = (np.stack([np.bincount(inv, weights=W * q[:, k]) / w for k in range(3)], 1) for q in (P, N))
        N, W = N / np.linalg.norm(N, axis=1)[:, None], w
    return P, N, W


def _free_form(shape):
    """Has it surfaces that are neither flat, round nor a torus?"""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType as G
    plain = (G.GeomAbs_Plane, G.GeomAbs_Cylinder, G.GeomAbs_Cone, G.GeomAbs_Sphere, G.GeomAbs_Torus)
    return any(BRepAdaptor_Surface(f).GetType() not in plain for f in core.faces(shape))


def _touch(a, b, ba, bb, gap=GAP):
    """Points of a's surface with b right in front of them."""
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_IN
    box = [max(ba[k], bb[k]) - gap - 0.1 for k in range(3)] + [min(ba[k], bb[k]) + gap + 0.1 for k in range(3, 6)]
    P, N, W = _samples(a, box)
    if not len(P):
        return P, N, W
    hit = np.zeros(len(P), bool)
    if _free_form(b):                                         # the kernel takes seconds for one point against a coiled wire: its triangles say it
        from . import dfm
        V, T = core.mesh(b)
        rays, d = dfm._Rays(np.asarray(V, float)[np.asarray(T)]), np.array([.5377, .1834, .8231])
        for k, q in enumerate(P + gap * N):
            hit[k] = len(rays.hits(q, d)) % 2 == 1
        return P[hit], N[hit], W[hit]
    c = BRepClass3d_SolidClassifier(b)
    for k, q in enumerate(P + gap * N):
        c.Perform(gp_Pnt(*q.tolist()), 1e-6)
        hit[k] = c.State() == TopAbs_IN
    return P[hit], N[hit], W[hit]


def contacts(step):
    """{"parts": {owner: {box, com, kg, solids, type, material, standard}}, "pairs": [{a, b, p, n, w, fast}]} of the model, n pointing from a into b."""
    from . import collide, guarded

    def go():                                                 # where they touch does not depend on what parts.json says of them
        parts = {}
        for i in core.load(step):
            bb, (vol, _, com) = core.bbox(i.shape), core.props(i.shape)
            q = parts.setdefault(i.owner, {"box": list(bb), "vol": 0.0, "com": [0, 0, 0], "solids": 0})
            q["box"] = [min(x, y) for x, y in zip(q["box"][:3], bb[:3])] + [max(x, y) for x, y in zip(q["box"][3:], bb[3:])]
            q["com"] = [(c * q["vol"] + e * vol) / max(q["vol"] + vol, 1e-9) for c, e in zip(q["com"], com)]
            q["vol"] += vol
            q["solids"] += 1
        res = collide.check(step, GAP + 0.05)
        rows, kept = [], guarded.Kept("touch", core.module_version(__name__), 12000)
        for a, b, r in collide.known_pairs(step, GAP + 0.05):
            if a.owner == b.owner or r.get("dist", 1) > GAP or a.flexible or b.flexible:
                continue
            key = f"{a.fp}|{b.fp}" if a.fp and b.fp else None      # two shapes where they stand: a pair that did not change is not measured again
            at = kept.get(key) if key else None
            if at is None:
                p, n, w = _touch(a.shape, b.shape, core.bbox(a.shape), core.bbox(b.shape))
                if len(p) < 3:                                # an edge of a on a face of b: from the other side
                    p, n, w = _touch(b.shape, a.shape, core.bbox(b.shape), core.bbox(a.shape))
                    n = -n
                at = {"p": np.round(p, 4).tolist(), "n": np.round(n, 5).tolist(), "w": np.round(w, 5).tolist()}
                if key:
                    kept.put(key, at)
            if at["p"]:
                thread = r.get("overlap_mm3", 0) > 1e-3       # a thread or a press fit holds in every direction
                rows.append({"a": a.owner, "b": b.owner, **at, "fast": bool(thread)})
        return {"ok": True, "parts": parts, "pairs": rows, **({"unverified": res["unverified"], "again": True} if res.get("unverified_n") else {})}
    r = core.cached(step, "loads_contacts", "2", go)
    info, parts = core.parts_info(step), {}
    for i in core.load(step):
        if i.owner not in parts and i.owner in r["parts"]:
            d = {**(i.info or {}), **core._info_for(info, i.owner)}
            parts[i.owner] = {**r["parts"][i.owner], "type": i.type, "material": d.get("material") or "", "standard": str(d.get("standard") or ""), "screw": collide._is_screw(i),
                              "info": {k: d[k] for k in ("process", "print", "spring", "spring_rod") if k in d}, "flexible": bool(i.flexible)}
    return {**r, "parts": parts}


def _leaning(step):
    """Faces that would touch once a play of up to PLAY is used up, as contacts of their own: asked only when something is held by
    nothing. A screw in its clearance hole is left out: there the joint slides, and that is said."""
    import cadquery as cq
    from . import collide

    def go():
        collide.check(step, PLAY + 0.05)
        rows = []
        for a, b, r in collide.known_pairs(step, PLAY + 0.05):
            if a.owner == b.owner or r.get("dist", 1) > PLAY or a.flexible or b.flexible or collide._is_screw(a) or collide._is_screw(b):
                continue
            for x, y, way in ((a, b, 1), (b, a, -1)):
                p, n, w = _touch(x.shape, y.shape, core.bbox(x.shape), core.bbox(y.shape), PLAY)
                if len(p):
                    other = cq.Shape.cast(y.shape)
                    d = np.array([other.distance(cq.Vertex.makeVertex(*q)) for q in p.tolist()])
                    far = d > GAP                             # what touches already is a contact of its own
                    if far.sum() >= 3:
                        rows.append({"a": a.owner, "b": b.owner, "p": np.round(p[far], 4).tolist(), "n": np.round(way * n[far], 5).tolist(),
                                     "w": np.round(w[far], 5).tolist(), "fast": False, "play": round(float(d[far].min()), 2)})
                        break
        return {"ok": True, "pairs": rows}
    return core.cached(step, "loads_leaning", core.side_stamp(step, ".parts.json"), go)["pairs"]


# ---------------------------------------------------------------- strength

def strength(material, over=None):
    """((E, nu, yield), known): the strength table of core by the longest name found, `over` = a yield given by the person."""
    m = (material or "").lower().strip()
    if not m:
        return core.mech_of("steel"), bool(over) or None      # None: nothing stated, counted as steel S235
    hit = core.mech_known(m)
    E, nu, fy = core.mech_of(m)
    return (E, nu, float(over or fy)), bool(over or hit)


LINE = 0.45                   # [mm] width of a printed line
LAYER = 0.6                   # strength between layers against along them (PETG 30 to 47 MPa in published tests; up to 60 % less)


def printing(info, material, shape=None):
    """The print settings free_body needs, None for a part that is not a filament print."""
    from . import make
    if make.process_of(info) != "print" and not (make.process_of(info) is None and make.FILAMENT.search(material or "")):
        return None
    if re.search(r"sls|mjf|sla|resin", str((info or {}).get("process") or ""), re.I):
        return None                                           # nearly even in all directions
    s = (info or {}).get("print") if isinstance((info or {}).get("print"), dict) else {}
    walls, infill = float(s.get("walls", 2)), min(max(float(s.get("infill", 15)), 1), 100) / 100
    return {"shell": walls * LINE, "core": infill ** 1.5, "up": s.get("up") or [0, 0, 1], "layer": LAYER, "said": bool(s), "text": f"{walls:g} walls, {100 * infill:g} % infill"}


def _class(code):
    """(Rp0.2 [MPa], name of the property class) of a screw; 8.8 when nothing says it."""
    m = re.search(r"(?<![\d.])(4\.6|4\.8|5\.6|5\.8|6\.8|8\.8|9\.8|10\.9|12\.9)(?!\d)", code)
    if m:
        a, b = m.group(1).split(".")
        return float(a) * 100 * float(b) / 10, m.group(1)
    m = re.search(r"A[24]-(50|70|80)", code)
    if m:
        return {"50": 210.0, "70": 450.0, "80": 600.0}[m.group(1)], m.group(0)
    return 640.0, "8.8 assumed"


WOOD_SCREW = re.compile(r"(?:WOODSCREW|CONFIRMAT) (\d+(?:\.\d+)?)x(\d+)")
# pull out of the grain or face per mm2 of thread (d x length), and pressure of the hole's edge [MPa], characteristic and cautious
PULL = {"c24": (11, 20), "d30": (16, 30), "d35": (18, 34), "plywood": (12, 30), "mdf": (7, 25), "dtd": (5, 18), "osb": (7, 18)}


def _wood_screw(fr, n, s, pairs):
    """(factor, axial N, shear N, words) of a screw in wood or board: does it pull out, does the hole give way. None when its wood is not known."""
    q = fr.c["parts"][n]
    d, L = (float(x) for x in WOOD_SCREW.search(q["standard"]).groups())
    ax = np.asarray(q["axis"], float) if q.get("axis") else np.eye(3)[int(np.subtract(q["box"][3:], q["box"][:3]).argmax())]
    rows = []
    for k in pairs:                                           # what it goes through, in the order along it
        p, on = fr.pairs[k], fr.pair == k
        other = p["b"] if p["a"] == n else p["a"]
        if other in fr.ix:
            t = fr.p[on] @ ax
            rows.append((float(t.min()), float(t.max()), other, s["X"][on].sum(0) * (1 if p["a"] == n else -1)))
    if len(rows) < 2:
        return None
    rows.sort(key=lambda r: abs(q.get("head", 1e9) - (r[0] + r[1]) / 2), reverse=True)
    t0, t1, wood, F = rows[0]                                 # the one its tip sits in
    m = core.mech_known(fr.c["parts"][wood]["material"])
    if m not in PULL:
        return None
    deep = t1 - t0
    thin = min(deep, max(1.0, L - deep))                      # the board under the head touches only the head: the rest of the length is its thickness
    N = abs(float(F @ ax))
    V = float(np.linalg.norm(F - (F @ ax) * ax))
    f, h = PULL[m]
    out = f * d * max(1.0, deep - d)
    side = min(h * d * thin * .4, 1.15 * math.sqrt(2 * .15 * 600 * d ** 2.6 * h * d))      # the thin board gives way, or the screw bends in it
    e = math.hypot(N / out, V / side)
    return (min(999.0, 1 / e) if e > 0 else 999.0), N, V, f"{deep:.0f} mm in {fr.c['parts'][wood]['material']}"


def _screw(q):
    """{d, As, Rp, preload, class} of a library screw, None when its thread is not known."""
    from . import collide, std
    m = collide.M_SIZE.search(q["standard"])
    if not m:
        return None
    d = float(m.group(1))
    try:
        P = float(std.dims(q["standard"]).get("P") or std.THREAD[f"M{d:g}"][0])
    except (KeyError, ValueError, AttributeError, TypeError):
        return None
    As = math.pi / 4 * (d - 0.9382 * P) ** 2                  # ISO 898-1
    Rp, name = _class(q["standard"])
    return {"d": d, "As": As, "Rp": Rp, "class": name, "preload": 0.6 * Rp * As}       # tightened by hand or key, not by angle


HARD_PIN = re.compile(r"ISO ?873[45]|DIN ?6325|DIN ?7979|ISO ?8752|ISO ?13337|ISO ?8750|DIN ?1481")
PIN = re.compile(r"ISO ?234[01]|DIN ?144[34]|ISO ?2338|DIN ?7\b|ISO ?8733|ISO ?1051|DIN ?66[01]|ISO ?8739|ISO ?874\d|" + HARD_PIN.pattern)


def _pin(q):
    """(d [mm], yield [MPa], words) of a library pin or rivet, else None. The standards only give a hardness: plain steel 125 HV, hardened 550."""
    if not PIN.search(q["standard"]):
        return None
    m = re.search(r"(\d+(?:\.\d+)?)(?:\s*m6|\s*h\d+)?\s*x\s*\d", re.sub(r"^\D*\d+", "", q["standard"], count=1))
    if not m:
        return None
    hard = bool(HARD_PIN.search(q["standard"]))
    return float(m.group(1)), 900.0 if hard else 235.0, "hardened" if hard else "plain steel assumed"


def _pin_stress(q, d, P, F):
    """(equivalent stress, shear N, bending Nmm, place) of the worst section of a pin under the forces across it."""
    lo, hi = np.array(q["box"][:3]), np.array(q["box"][3:])
    ax = np.asarray(q["axis"], float) if q.get("axis") else np.eye(3)[int((hi - lo).argmax())]
    ax = ax / np.linalg.norm(ax)
    mid = (lo + hi) / 2
    t, across = (P - mid) @ ax, F - np.outer(F @ ax, ax)
    worst = (0.0, 0.0, 0.0, mid)
    for c in np.linspace(t.min(), t.max(), 41)[1:-1]:
        m = t <= c
        V, M = np.linalg.norm(across[m].sum(0)), np.linalg.norm((across[m] * (c - t[m])[:, None]).sum(0))
        s = math.hypot(M / (math.pi * d ** 3 / 32), math.sqrt(3) * V / (math.pi * d * d / 4))
        if s > worst[0]:
            worst = (s, float(V), float(M), mid + c * ax)
    return worst


KEYS = re.compile(r"DIN ?6885|ISO ?77[34]|[ČC]SN ?02 ?25", re.I)
# ISO 281, deep groove ball bearings, usual clearance: Fa / C0 -> (e, Y), X = 0.56
AXIAL = ((0.014, 0.19, 2.30), (0.028, 0.22, 1.99), (0.056, 0.26, 1.71), (0.084, 0.28, 1.55), (0.11, 0.30, 1.45), (0.17, 0.34, 1.31), (0.28, 0.38, 1.15), (0.42, 0.42, 1.04), (0.56, 0.44, 1.00))


def _bearing(q, P, F, load, margin):
    """What a rolling bearing carries: {radial N, axial N, and for a ball bearing of the tables its static safety and its life}."""
    lo, hi = np.array(q["box"][:3]), np.array(q["box"][3:])
    k = int(np.argmin(hi - lo)) if min(hi - lo) < .9 * np.median(hi - lo) else int(np.argmax(hi - lo))      # its width is the smallest size
    mid, ax = (lo + hi) / 2, np.eye(3)[k]
    r = np.linalg.norm((P - mid) - np.outer((P - mid) @ ax, ax), axis=1)
    D = float(np.delete(hi - lo, k).mean())
    from .strojtab import light as st
    try:
        b = st.bearing(re.split(r"[-\s](?:2?RS|2?Z|2?RSR|C[234])", q["standard"].strip(), maxsplit=1, flags=re.I)[0])
    except (LookupError, ValueError):
        b = None
    inner = r < ((b["d"] + b["D"]) / 4 if b else .35 * D)
    G = F[inner].sum(0) if inner.any() else np.zeros(3)      # through the inner ring, the outer one gives it back
    Fa = abs(float(G @ ax))
    Fr = float(np.linalg.norm(G - (G @ ax) * ax))
    out = {"radial_N": round(Fr), "axial_N": round(Fa)}
    if not b or not b.get("C"):
        return out
    P0 = max(Fr, .6 * Fr + .5 * Fa, 1e-6)
    out.update(C=b["C"], C0=b["C0"], factor=round(min(999.0, b["C0"] / P0), 2))
    if load.get("rpm"):
        x = Fa / b["C0"]
        e, Y = np.interp(x, [a[0] for a in AXIAL], [a[1] for a in AXIAL]), np.interp(x, [a[0] for a in AXIAL], [a[2] for a in AXIAL])
        P_ = max(Fr if Fa <= e * Fr else .56 * Fr + Y * Fa, 1e-3)
        out["life_h"] = round(min(1e7, (b["C"] / P_) ** 3 * 1e6 / (60 * float(load["rpm"]))))
        if load.get("hours"):                                # the life counts like a strength: a bearing at its limit has just the margin
            out["factor"] = round(min(out["factor"], margin * (out["life_h"] / float(load["hours"])) ** (1 / 3)), 2)
            out["wants_h"] = float(load["hours"])
    return out


def _teeth(fr, s, step, load, drop):
    """The teeth of library gears in mesh under this load: the weaker root, and the flanks when they run for long."""
    out = []
    if drop or not any(q["standard"].upper().startswith("GEAR") for q in fr.c["parts"].values()):
        return out
    from . import geartrain
    pairs, g = geartrain.meshes(step)
    for a, b in pairs:
        F = sum((s["X"][fr.pair == k].sum(0) for k, p in enumerate(fr.pairs) if {p["a"], p["b"]} == {a, b}), np.zeros(3))
        F = float(np.linalg.norm(F)) * math.cos(math.radians(20))
        if F < 1:
            continue
        m = [strength(fr.c["parts"][n]["material"]) for n in (a, b)]
        if any(k is False for _, k in m):
            continue
        t = geartrain.teeth(g[a], g[b], F, [x[0][0] for x in m])
        fac = [x[0][2] * _often(load.get("often"), fr.c["parts"][n]["material"]) / r for n, x, r in zip((a, b), m, t["root"])]
        k = int(np.argmin(fac))
        row = {"part": (a, b)[k], "with": (a, b)[1 - k], "tooth": round(t["root"][k], 1), "Ft_N": round(t["Ft"]), "flank_MPa": round(t["flank"]), "factor": round(min(999.0, fac[k]), 2)}
        if load.get("often") == "thousands" and min(x[0][0] for x in m) > 1e5:       # pitting of steel flanks: about 1.25 of the yield strength, not hardened
            lim = 1.25 * min(x[0][2] for x in m)
            row.update(flank_allows=round(lim), factor=round(min(row["factor"], (lim / t["flank"]) ** 2), 2))
        out.append(row)
    return out


def _key_flanks(fr, n, s):
    """(pressure on the worse flank, the softer material's yield, that part) of a parallel key."""
    worst = None
    for k, p in enumerate(fr.pairs):
        if n not in (p["a"], p["b"]) or p["b"] == "the ground":
            continue
        other, on = p["b"] if p["a"] == n else p["a"], fr.pair == k
        F = np.linalg.norm(s["X"][on], axis=1)
        used = F > .05 * max(F.max(), 1e-9)
        y, known = strength(fr.c["parts"][other]["material"])
        if known is False or F.sum() < 1:
            continue
        press = float(np.linalg.norm(s["X"][on].sum(0)) / max(fr.w[on][used].sum(), 1e-6))
        if worst is None or y[2] / max(press, 1e-9) < worst[1] / max(worst[0], 1e-9):
            worst = (press, y[2], other)
    return worst


# ---------------------------------------------------------------- statics

class Frame:
    """The parts as rigid bodies on the springs of their contacts."""

    def __init__(self, c, spec, groups):
        self.c, self.spec, self.groups = c, spec, groups
        self.springs = self._springs()                        # no bodies that carry: a force on each of their two parts
        self.names = [n for n, q in c["parts"].items() if not q["flexible"] and n not in self.springs and not q["info"].get("spring_rod")]
        self.ix = {n: k for k, n in enumerate(self.names)}
        q = [c["parts"][n] for n in self.names]
        self.com = np.array([x["com"] for x in q], float)
        self.kg = np.array([x["vol"] * core.density_of(x["material"]) / 1e6 for x in q])
        box = np.array([x["box"] for x in q], float)
        self.L = float(np.linalg.norm(box[:, 3:].max(0) - box[:, :3].min(0))) / 2
        rows = [(self.ix[r["a"]], self.ix[r["b"]], r) for r in c["pairs"] if r["a"] in self.ix and r["b"] in self.ix]
        from . import weld
        said = [weld.parse(j) for j in spec.get("joined", [])]
        glued = [tuple(g) for g, _, _ in said]
        for g in glued:
            if len(g) < 2 or any(not fnmatch.filter(self.names, x) for x in g):
                raise ValueError(f"joined \"{' + '.join(g)}\": two parts of the model, \"A* + B*\"")

        def one(a, b):
            return next((k for k, g in enumerate(glued) if any(fnmatch.fnmatchcase(a, x) and fnmatch.fnmatchcase(b, y) for x in g for y in g if x != y or a != b)), None)
        self.how = {}                                         # {index of a joined pair: (weld | glue | press | None, size)}
        self.pairs, A, B, P, N, W, R, K = [], [], [], [], [], [], [], []
        for a, b, r in rows:
            na, nb = self.names[a], self.names[b]
            j = one(na, nb)
            fast = r["fast"] or j is not None
            if j is not None and not r["fast"] and "play" not in r and said[j][1] != "press":
                self.how[len(self.pairs)] = said[j][1:]
            self.pairs.append({"a": na, "b": nb, "fast": fast, **({"play": r["play"]} if "play" in r else {}), "soft": "bearing" in (c["parts"][na]["type"], c["parts"][nb]["type"])})
            self._add(A, B, P, N, W, R, K, a, b, r["p"], r["n"], r["w"], len(self.pairs) - 1, fast)
        meet = lambda g, a, b: any(fnmatch.fnmatchcase(a, x) and fnmatch.fnmatchcase(b, y) for x in g for y in g if x != y or a != b)  # noqa: E731
        self.missing = [g for g in glued if not any(meet(g, p["a"], p["b"]) for p in self.pairs)]
        self._ground(A, B, P, N, W, R, K, box)
        self.a, self.b, self.p = np.array(A, int), np.array(B, int), np.array(P, float).reshape(-1, 3)
        self.n, self.w = np.array(N, float).reshape(-1, 3), np.array(W, float)
        self.pair, self.fast = np.array(R, int), np.array(K, bool)
        self.stiff = np.ones(len(self.pairs))
        for k, p in enumerate(self.pairs):
            if any(x in c["parts"] and SOFT.search(c["parts"][x]["material"] or "") for x in (p["a"], p["b"])):
                self.stiff[k] = 2e-3
        self.clamped = self._clamped()

    def _springs(self):
        """{spring: (part, part, what cadtools.spring wrote)}"""
        out, all_ = {}, sorted(self.c["parts"])
        for n, q in self.c["parts"].items():
            s = q["info"].get("spring")
            ends = [e if e in all_ else next((x for x in all_ if x.startswith(e)), None) for e in (s or {}).get("ends") or []]
            if len(ends) == 2 and None not in ends:
                out[n] = (*ends, s)
        return out

    def _pushed(self):
        """[(part, points, forces)] of the springs, at the length they are drawn at."""
        out = []
        for n, (a, b, s) in self.springs.items():
            z = np.array(s["to"], float) - s["at"]
            L = float(np.linalg.norm(z))
            z /= L
            for part, at, way in ((a, s["at"], -1.0), (b, s["to"], 1.0)):
                p = next((np.array(r["p"], float) for r in self.c["pairs"] if {r["a"], r["b"]} == {n, part}), None)
                if p is None or len(p) < 3:
                    p = self.surface(part, at, s["D"] / 2)[0]
                if s["kind"] == "torsion":                    # it wants to open: the far end back, the near one on
                    r = p - p.mean(0) if part != a or len(p) > 3 else p - np.array(at)
                    e = np.cross(-way * s["M1"] * z, r)
                    got = float(np.cross(r, e).sum(0) @ z) * -way
                    if got > 0:
                        out.append((part, p, e * s["M1"] / got))
                    continue
                F = s["F0"] + s["R"] * max(0.0, s["L0"] - L) if s["kind"] == "gas" else max(0.0, s["R"] * (s["L0"] - L)) if s["kind"] == "compression" else -(s["F0"] + s["R"] * (L - s["L0"]) if L > s["L0"] else 0.0)
                out.append((part, p, np.tile(way * F * z / len(p), (len(p), 1))))
        return out

    @staticmethod
    def _add(A, B, P, N, W, R, K, a, b, p, n, w, row, fast):
        A += [a] * len(p)
        B += [b] * len(p)
        P += list(p)
        N += list(n)
        W += list(w)
        R += [row] * len(p)
        K += [fast] * len(p)

    def surface(self, name, at=None, spread=8.0):
        """(points, areas) of a part's surface: on one side of it, round a point, or all of it."""
        q = self.c["parts"][name]
        shapes = [i.shape for i in self.model if i.owner == name]
        got = [_samples(s, [v - 1 for v in q["box"][:3]] + [v + 1 for v in q["box"][3:]], 1500) for s in shapes]
        P, W = np.concatenate([g[0] for g in got]), np.concatenate([g[2] for g in got])
        if isinstance(at, str):
            if at not in SIDES:
                raise ValueError(f"\"{at}\": a side is xmin, xmax, ymin, ymax, zmin or zmax")
            k, hi = SIDES[at]
            v = P[:, k].max() if hi else P[:, k].min()
            m = np.abs(P[:, k] - v) < max(0.3, 0.01 * (q["box"][k + 3] - q["box"][k]))
        elif at is not None:
            d = np.linalg.norm(P - np.asarray(at, float), axis=1)
            if d.min() > max(3 * spread, 20):
                raise ValueError(f"the point {list(at)} is {d.min():.0f} mm away from {name}")
            m = d <= max(spread, d.min() + 0.6 * spread)
        else:
            m = np.ones(len(P), bool)
        return P[m], W[m]

    def _ground(self, A, B, P, N, W, R, K, box):
        self.model = self.c["model"]
        hold = self.spec.get("hold")
        self.floor = not hold
        if hold:
            for h in hold:
                name, _, side = h.strip().rpartition(" ")
                if side not in SIDES:
                    name, side = h.strip(), None
                hits = fnmatch.filter(self.names, name)
                if not hits:
                    raise ValueError(f"hold \"{h}\": no such part")
                for x in hits:
                    p, w = self.surface(x, side)
                    self.pairs.append({"a": x, "b": "the ground", "fast": True, "soft": False})
                    self._add(A, B, P, N, W, R, K, self.ix[x], -1, p, [[0, 0, -1]] * len(p), w, len(self.pairs) - 1, True)
            return
        z = box[:, 2].min()
        for k in np.nonzero(box[:, 2] < z + 0.05)[0]:
            p, w = self.surface(self.names[k], "zmin")
            self.pairs.append({"a": self.names[k], "b": "the ground", "fast": False, "soft": False})
            self._add(A, B, P, N, W, R, K, int(k), -1, p, [[0, 0, -1]] * len(p), w, len(self.pairs) - 1, False)

    def _clamped(self):
        """{index of a pair: preload of the screws that press its two parts together [N]}."""
        near, out = {}, {}
        for p in self.pairs:
            near.setdefault(p["a"], set()).add(p["b"])
            near.setdefault(p["b"], set()).add(p["a"])
        for n in self.names:
            q = self.c["parts"][n]
            s = _screw(q) if q["screw"] else None
            if not s:
                continue
            seen, todo, stack = {n}, [n], set()
            while todo:                                       # through washers and nuts to the parts they press
                for x in near.get(todo.pop(), ()):
                    if x in seen or x == "the ground":
                        continue
                    seen.add(x)
                    if self.c["parts"][x]["type"] == "fastener":
                        todo.append(x)
                    else:
                        stack.add(x)
            mid = [(q["box"][k] + q["box"][k + 3]) / 2 for k in range(3)]
            for x, o in self.c["parts"].items():              # a plate between them that the shank does not touch
                over = [min(o["box"][k + 3], q["box"][k + 3]) - max(o["box"][k], q["box"][k]) for k in range(3)]
                if near.get(x, set()) & stack and sum(o["box"][k] < mid[k] < o["box"][k + 3] for k in range(3)) >= 2 and min(over) > 0.5:
                    stack.add(x)
            for k, p in enumerate(self.pairs):
                if p["a"] in stack and p["b"] in stack:
                    out[k] = out.get(k, 0.0) + s["preload"]
        return out

    def solve(self, load):
        """The forces of one load: {"F": force on part a of every contact point, "free": parts nothing holds, "slips": [...]}."""
        nb, L = len(self.names), self.L
        locked = load.get("locked") or []
        kt, held = np.full(len(self.w), 0.5 * KN), set()
        for k, p in enumerate(self.pairs):
            if p["fast"]:
                continue
            g = [self.groups.get(p[s]) for s in "ab"]
            loose = g[0] != g[1] and not all(x is None or x in locked for x in g) and "all" not in locked
            if g[0] != g[1] and not loose:                    # what locks the joint is not friction
                held.add(k)
            if loose or p["soft"]:
                kt[self.pair == k] = 0.0 if loose else 1e-3 * KN
        # J: the motion of the point on a against that on b, in the 6 unknowns of each body (turning scaled by L)
        rows = np.arange(len(self.w))

        def arms(body):
            r = np.zeros((len(rows), 3, 6))
            on = body >= 0
            d = np.zeros((len(rows), 3))
            d[on] = (self.p[on] - self.com[body[on]]) / L
            r[on, 0, 0] = r[on, 1, 1] = r[on, 2, 2] = 1
            r[:, 0, 4], r[:, 0, 5] = d[:, 2], -d[:, 1]
            r[:, 1, 3], r[:, 1, 5] = -d[:, 2], d[:, 0]
            r[:, 2, 3], r[:, 2, 4] = d[:, 1], -d[:, 0]
            return r
        Ja, Jb = arms(self.a), arms(self.b)
        P = self._applied(load)
        drop, a, b = "drop_m" in load, self.a, self.b
        if drop:                                              # in the air: nothing holds it, its own mass presses on the place that lands
            here = b >= 0
        else:
            here = np.ones(len(b), bool)
        f = np.zeros((nb, 6))
        for name, p, v in P:
            k = self.ix[name]
            f[k, :3] += v.sum(0)
            f[k, 3:] += np.cross(p - self.com[k], v).sum(0) / L
        if drop:
            f += self._inertia(f)
        else:
            f[:, 2] -= self.kg * G if self.gravity else 0
        soft = 0.05                                           # [N/mm] to the world: carries nothing unless nothing else does
        total = max(np.abs(np.concatenate([f[:, :3], f[:, 3:]])).max(), 1e-6)
        slid, free = {}, []
        for _ in range(6):
            hard = self.w * here * self.stiff[self.pair]
            X, u, settled = self._balance(KN * hard, kt * hard, np.isin(self.pair, list(held)), Ja, Jb, f, soft)
            free = [self.names[k] for k in np.nonzero(np.abs(soft * u).max(1) > 0.02 * total)[0]]
            new = {} if free else self._sliding(X, kt, held, 0.02 * total)
            if not new:
                break
            for k, q in new.items():                          # friction gives way: a key, pin or shoulder has to take it now
                kt[self.pair == k] = 0.0
                slid[k] = q
        slips = list(slid.values()) if free else []           # nothing took it over
        return {"X": X, "free": free, "slips": slips, "applied": P, "settled": settled}

    def _inertia(self, f):
        """What the masses do against the forces f when nothing holds the design: together they are in balance."""
        L, m = self.L, self.kg
        c = m @ self.com / m.sum()
        r = self.com - c
        F = f[:, :3].sum(0)
        M = (f[:, 3:] * L + np.cross(r, f[:, :3])).sum(0)
        box = np.array([self.c["parts"][n]["box"] for n in self.names], float)
        e = box[:, 3:] - box[:, :3]
        own = np.array([np.diag(k / 12 * ((x @ x) - x * x)) for k, x in zip(m, e)])     # each part's own inertia, as its box
        J = own.sum(0) + sum(k * ((x @ x) * np.eye(3) - np.outer(x, x)) for k, x in zip(m, r))
        al = np.linalg.solve(J, M)
        out = np.zeros_like(f)
        out[:, :3] = -m[:, None] * (F / m.sum() + np.cross(al, r))
        out[:, 3:] = -np.einsum("kij,j->ki", own, al) / L
        return out

    def _balance(self, cn, ct, held, Ja, Jb, f, soft):
        """(forces on a at every point, motion of the bodies, settled) with the contacts that press. cn, ct [N/mm]: stiffness across and along the
        face at every point; a locked joint (held) carries along the face whether its sides press or not."""
        nb = len(self.names)
        # one block of 12 x 12 for each pair: its points share two bodies, and a pair whose points did not change keeps its block
        order = np.argsort(self.pair, kind="stable")
        cuts = np.nonzero(np.diff(self.pair[order]))[0] + 1
        groups = []
        for at in np.split(order, cuts):
            if len(at):
                a, b = int(self.a[at[0]]), int(self.b[at[0]])
                J = np.concatenate([Ja[at], -Jb[at]], 2) if b >= 0 else Ja[at]           # (points, 3, 12 or 6)
                groups.append((at, np.r_[6 * a:6 * a + 6, 6 * b:6 * b + 6] if b >= 0 else np.arange(6 * a, 6 * a + 6), J.reshape(-1, J.shape[2]), np.einsum("kij,ki->kj", J, self.n[at])))
        kept = [None] * len(groups)
        # share: how much of a contact point is at work. It follows what presses, in full steps at first, then in part: points that open and
        # shut in turn (a heel on the edge of its seat) would never settle otherwise
        share, settled, was = np.ones(len(self.w)), False, None
        ground = (self.b >= 0)[:, None]
        for turn in range(120):
            real = np.where(share > 1e-3, share, 0)
            along = ct * np.where(held, 1.0, real)
            M = np.zeros((6 * nb, 6 * nb))
            for g, (at, ix, J, jn) in enumerate(groups):
                if kept[g] is None or not np.array_equal(real[at], was[at]):
                    t = along[at]
                    B = (jn * (cn[at] * real[at] - t)[:, None]).T @ jn
                    if t.any():
                        B += (J * np.repeat(t, 3)[:, None]).T @ J
                    kept[g] = B
                M[np.ix_(ix, ix)] += kept[g]
            was = real
            M[np.arange(6 * nb), np.arange(6 * nb)] += soft
            u = np.linalg.solve(M, f.ravel()).reshape(nb, 6)
            d = (Ja @ u[self.a][:, :, None])[:, :, 0] - (Jb @ u[self.b][:, :, None])[:, :, 0] * ground
            press = (d * self.n).sum(1)
            want = (self.fast | (press > 0)).astype(float)
            across, slide = press[:, None] * self.n, d - press[:, None] * self.n
            X = -((cn * real)[:, None] * across + along[:, None] * slide)      # on a; b gets the opposite. Of this very step, so it is in balance
            all_ = cn[:, None] * across + np.where(held, 0.0, ct)[:, None] * slide
            wrong = np.abs(all_).sum(1) @ np.abs(want - real)       # pulls that no contact gives, pushes left out
            if wrong <= 0.01 * max(np.abs(X).sum(), 1e-9):
                settled = True
                break
            share = want if turn < 12 else share + (0.5 if turn < 40 else 0.2) * (want - share)
        return X, u, settled

    def _sliding(self, X, kt, held, least):
        """{pair: how much its friction is short of} for the joints held by friction alone."""
        out = {}
        for k, p in enumerate(self.pairs):
            m = self.pair == k
            if p["fast"] or k in held or p["b"] == "the ground" or not m.any() or kt[m][0] < 0.1 * KN:
                continue
            N = float(-(X[m] * self.n[m]).sum())
            T = float(np.linalg.norm(X[m] - (X[m] * self.n[m]).sum(1)[:, None] * self.n[m], axis=1).sum())      # a twist counts too
            has = MU * (N + self.clamped.get(k, 0.0))
            if T > max(least, 1.0) and T > has:
                out[k] = {"a": p["a"], "b": p["b"], "need_N": round(T), "has_N": round(has), "screwed": k in self.clamped}
        return out

    def _applied(self, load):
        """[(part, points, forces)] of a load."""
        hits = fnmatch.filter(self.names, load["on"])
        if not hits:
            raise ValueError(f"{load['name']}: no part {load['on']}")
        P, W, who = [], [], []
        for h in hits:
            p, w = self.surface(h, load.get("at"), float(load.get("spread", 8)))
            P.append(p), W.append(w), who.append(h)
        w = np.concatenate(W) / sum(x.sum() for x in W)
        p = np.concatenate(P)
        v = np.zeros((len(p), 3))
        if "drop_m" in load:                                  # a unit blow from the floor towards the centre of mass; its size comes later
            d = self.kg @ self.com / self.kg.sum() - w @ p
            v += w[:, None] * (UNIT * d / np.linalg.norm(d))
        if "N" in load:
            v += w[:, None] * np.asarray(load["N"], float)
        if "kg" in load:
            v[:, 2] -= w * float(load["kg"]) * G
        if "Nm" in load:
            r, M = p - w @ p, np.asarray(load["Nm"], float) * 1000
            e = np.cross(M, r) * w[:, None]
            got = np.cross(r, e).sum(0) @ M
            if got <= 0:
                raise ValueError(f"{load['name']}: the torque needs a face, not one point (\"at\" a side, or a larger \"spread\")")
            v += e * float(M @ M) / got
        out, k = [], 0
        for h, q in zip(who, P):
            out.append((h, q, v[k:k + len(q)]))
            k += len(q)
        return out + ([] if "drop_m" in load else self._pushed())

    def on(self, name, s):
        """(points, forces) that act on a part."""
        k = self.ix[name]
        a, b = self.a == k, self.b == k
        P = [self.p[a], self.p[b]] + [p for n, p, _ in s["applied"] if n == name]
        F = [s["X"][a], -s["X"][b]] + [v for n, _, v in s["applied"] if n == name]
        P, F = np.concatenate(P), np.concatenate(F)
        m = np.abs(F).max(1) > 1e-6 if len(F) else np.zeros(0, bool)
        return P[m], F[m]


# ---------------------------------------------------------------- the check

_W = {}


def _init(step):
    import cadquery  # noqa: F401 - loading the kernel is not the time of the first part
    from . import fem, native  # noqa: F401
    _W["by"] = {}
    for i in core.load(step):
        _W["by"].setdefault(i.owner, []).append(i.shape)


def _part_job(job):
    from . import fem
    name, mech, P, F, body, printed = job
    s = _W["by"][name]
    if len(s) > 1:
        import cadquery as cq
        s = [cq.Compound.makeCompound([cq.Shape.cast(x) for x in s]).wrapped]
    return fem.free_body(s[0], mech, P, F, body, printed=printed)


def _groups(step):
    """{part: motion joint that moves it}."""
    from . import motion
    try:
        with open(motion.motion_file(step), encoding="utf-8") as f:
            js = json.load(f).get("joints") or []
    except (OSError, ValueError):
        return {}
    return {str(p).split("#")[0]: j.get("name") for j in js if j.get("type") != "free" for p in j.get("parts") or []}


def _screw_stress(q, P, F):
    """(utilised stress, axial N, shear N) of the worst section of a screw under the forces along it."""
    lo, hi = np.array(q["box"][:3]), np.array(q["box"][3:])
    size, ax = hi - lo, q.get("axis")
    ax = np.asarray(ax, float) if ax is not None else np.eye(3)[int(size.argmax())]
    t = (P - (lo + hi) / 2) @ ax
    worst = (0.0, 0.0, 0.0)
    for c in np.unique(np.round(t, 1))[:-1]:
        R = F[t <= c + 0.05].sum(0)
        n = abs(float(R @ ax))
        v = float(np.linalg.norm(R - (R @ ax) * ax))
        worst = max(worst, (math.hypot(n, math.sqrt(3) * v), n, v))
    return worst


def _in_one_piece(fr):
    """Do the parts hang together by their contacts, so that they go as one?"""
    left, todo, near = set(fr.names), [fr.names[0]], {}
    for p in fr.pairs:
        near.setdefault(p["a"], set()).add(p["b"])
        near.setdefault(p["b"], set()).add(p["a"])
    while todo:
        n = todo.pop()
        if n in left:
            left.discard(n)
            todo += [x for x in near.get(n, ()) if x in left]
    return not left


def _same(fr, job):
    """What the answer for a part depends on: its shape where it stands, its material, and its forces to three digits."""
    name, mech, P, F, body, printed = job
    fp = [str(getattr(i, "fp", None) or "") for i in fr.model if i.owner == name]
    if not all(fp):
        return None
    size = max(float(np.abs(F).max()), 1e-6)
    pts = np.c_[np.round(P, 2), np.round(F / size, 3)] + 0.0
    pts = pts[np.lexsort(pts.T)]
    return "|".join([*sorted(fp), repr(tuple(float(f"{x:.4g}") for x in mech[:2])), f"{size:.3g}", str([float(f"{x:.3g}") for x in body] if body else None),
                     json.dumps(printed, sort_keys=True, default=str), hashlib.sha1(pts.tobytes()).hexdigest()])


def frame(step, spec, play=False):
    """The model as a Frame, ready to take loads. play: with what parts lean on once their play is used up."""
    from . import attach
    c = dict(contacts(step))
    c["model"] = core.load(step)
    if play:
        c["pairs"] = c["pairs"] + _leaning(step)
    if any(q["standard"].upper().startswith("GEAR") for q in c["parts"].values()):
        from . import geartrain
        mesh, g = geartrain.meshes(step)                      # teeth push along the line of action, wherever the triangles happen to touch
        c["pairs"] = [r for r in c["pairs"] if (r["a"], r["b"]) not in mesh and (r["b"], r["a"]) not in mesh] + [
            {"a": a, "b": b, "fast": False, **geartrain.contact(g[a], g[b])} for a, b in mesh]
    for i in c["model"]:
        q = c["parts"][i.owner]
        if q["screw"] or PIN.search(q["standard"]) or WOOD_SCREW.search(q["standard"]):
            x = attach._axis(i.shape)
            q["axis"] = list(x[1]) if x else None
            if x and WOOD_SCREW.search(q["standard"]):        # its head is the wide end
                V = core.mesh(i.shape)[0]
                t = V @ np.array(x[1])
                off = np.linalg.norm(np.cross(V - np.array(x[0]), x[1]), axis=1)
                q["head"] = float(t.max() if off[t > t.max() - 1].max() > off[t < t.min() + 1].max() else t.min())
    fr = Frame(c, spec, _groups(step))
    fr.gravity = spec.get("gravity", True)
    return fr


def check(step):
    """{"loads": [{name, kind, margin, ok, parts: [{part, factor, ..}], free, slips}], "weakest", "not_judged"}; {"missing": how} without a file."""
    spec = read(step)
    if spec is None:
        return {"ok": True, "missing": HOW}

    def go():
        from . import guarded, weld
        fr = frame(step, spec)
        c = fr.c
        out, jobs, skipped, alone, seams = [], [], {}, {}, {}
        over = spec.get("yield") or {}
        first, loose, heavy = fr, None, {}
        for load in spec["loads"]:
            fr, leans = first, []
            s = fr.solve(load)
            if s["free"]:
                loose = loose or frame(step, spec, True)
                s2 = loose.solve(load)
                if len(s2["free"]) < len(s["free"]):
                    fr, s = loose, s2
                    leans = [{"a": p["a"], "b": p["b"], "mm": p["play"]} for k, p in enumerate(fr.pairs)
                             if "play" in p and np.abs(s["X"][fr.pair == k]).sum() > 1]
            row = {"name": load["name"], "kind": load["kind"], "margin": float(load.get("margin", MARGIN[load["kind"]])), "often": load.get("often"),
                   "free": s["free"], "slips": s["slips"], "parts": [], **({} if s["settled"] else {"unsettled": True}), **({"leans": leans} if leans else {})}
            out.append(row)
            if s["free"] and fr.floor and "drop_m" not in load and len(s["free"]) == len(fr.names) and _in_one_piece(fr):
                row["whole"] = True
            if s["free"]:                                    # the forces mean nothing where a part flies away
                continue
            if fr.how:
                if id(fr) not in seams:
                    seams[id(fr)] = weld.Joints(fr)
                row["_seams"] = seams[id(fr)].under(s, load)
            drop = "drop_m" in load
            if drop:
                row["drop"] = {"kg": float(fr.kg.sum()), "m": float(load["drop_m"]), "energy": 0.0}
            row["parts"] += _teeth(fr, s, step, load, drop)
            for n in fr.names:
                q = c["parts"][n]
                P, F = fr.on(n, s)
                if not len(P) or np.abs(F).sum() < 1:
                    continue
                if WOOD_SCREW.search(q["standard"]):
                    w = _wood_screw(fr, n, s, [k for k, p in enumerate(fr.pairs) if n in (p["a"], p["b"])])
                    if w:
                        cut = _often(load.get("often"), "c24")
                        row["parts"].append({"part": n, "factor": round(w[0] * cut, 2), "axial_N": round(w[1]), "shear_N": round(w[2]), "class": w[3], "wood": True})
                    else:
                        skipped[n] = "a screw in a wood it has no numbers for"
                    continue
                if q["screw"]:
                    d = _screw(q)
                    if not d:
                        skipped[n] = "a screw of unknown thread"
                        continue
                    e, ax_n, sh = _screw_stress(q, P, F)
                    if e > 0.5:
                        fac = d["Rp"] * d["As"] / e * (0.4 if load.get("often") == "thousands" else 1)
                        row["parts"].append({"part": n, "factor": round(fac, 2), "axial_N": round(ax_n), "shear_N": round(sh), "class": d["class"],
                                             "tighten_Nm": float(f"{0.2 * d['preload'] * d['d'] / 1000:.2g}")})     # T = 0.2 F d, slightly oiled
                    continue
                pin = _pin(q)
                if pin:
                    e, V, M, at = _pin_stress(q, pin[0], P, F)
                    if e > 0.5:
                        allow = pin[1] * _often(load.get("often"), "steel")
                        row["parts"].append({"part": n, "factor": round(min(allow / e, 999), 2), "MPa": round(e, 1), "allow_MPa": round(allow, 1), "at": core.r(at.tolist(), 1),
                                             "axial_N": 0, "shear_N": round(V), "bend_Nmm": round(M), "pin": pin[0], "steel": pin[2], "bend_mm": 0.0, "voxel": 0.0})
                    continue
                if q["type"] == "bearing" and q["solids"] and "drop_m" not in load:
                    w = _bearing(q, P, F, load, row["margin"])
                    if "factor" in w:
                        row["parts"].append({"part": n, "bearing": q["standard"], **w})
                    elif w["radial_N"] + w["axial_N"] > 5:
                        w0 = heavy.get(n)
                        if not w0 or w["radial_N"] + w["axial_N"] > w0["radial_N"] + w0["axial_N"]:
                            heavy[n] = w
                        skipped[n] = f"bearing: carries {heavy[n]['radial_N']} N across and {heavy[n]['axial_N']} N along its axis, compare with its maker's C and C0"
                    continue
                if KEYS.search(q["standard"]) and "drop_m" not in load:
                    w = _key_flanks(fr, n, s)
                    if w and w[0] > .1:
                        cut = _often(load.get("often"), "steel")
                        row["parts"].append({"part": n, "factor": round(min(999.0, w[1] * cut / w[0]), 2), "key": True, "press_MPa": round(w[0], 1), "allow": round(w[1] * cut, 1), "in": w[2]})
                    continue
                if q["type"] in ("fastener", "bearing", "seal", "spring", "purchased", "electrical"):
                    skipped[n] = f"{q['type']}: by its maker's data"
                    continue
                if SOFT.search(q["material"] or ""):
                    skipped[n] = "rubber or foam: it gives, it does not yield"
                    continue
                y = next((v for k, v in over.items() if fnmatch.fnmatchcase(n, k)), None)
                mech, known = strength(q["material"], y)
                if known is False:
                    skipped[n] = f"no strength data for {q['material']} (\"yield\": {{\"{n}\": MPa}} in loads.json)"
                    continue
                cut = _often(load.get("often"), q["material"])
                body = None if drop else [0, 0, -float(fr.kg[fr.ix[n]]) * G] if fr.gravity else None       # in a fall free_body adds the inertia itself
                pr = printing(q["info"], q["material"])
                if pr:
                    row.setdefault("printed", {})[n] = pr["text"] + ("" if pr["said"] else " assumed")
                jobs.append((row, n, mech, cut, known, (n, mech, P, F, body, pr)))
                hit = [(p, v) for m, p, v in s["applied"] if m == n]
                if drop and hit:                              # what lands stops first and by itself; the rest pulls at it later, through its joints
                    alone[len(jobs)] = (float(fr.kg[fr.ix[n]]), row)
                    jobs.append((row, n, mech, cut, known, (n, mech, hit[0][0], hit[0][1], None, pr)))
        kept = guarded.Kept("loads", core.module_version("fem"))
        keys = [_same(fr, j[5]) for j in jobs]
        got = [kept.get(k) if k else None for k in keys]
        todo, new = [k for k, g in enumerate(got) if g is None], None
        if len(todo) > 4 and core.spawn_safe():            # starting the workers costs as much as four parts
            n = min(len(todo), max(1, (os.cpu_count() or 2) // 2))
            try:
                new = guarded.run(_part_job, [[jobs[k][5]] for k in todo], n, _init, (step,))
            except (RuntimeError, OSError):
                new = None
        if new is None:
            if todo:
                _init(step)
            new = [guarded.attempt(_part_job, jobs[k][5]) for k in todo]
        for k, g in zip(todo, new):
            got[k] = g
            if keys[k] and not g.get("error"):
                kept.put(keys[k], g)
        failed = False
        for k, ((row, *_), r) in enumerate(zip(jobs, got)):
            if "drop" in row and k not in alone:
                row["drop"]["energy"] += r.get("energy") or 0.0
        for row in out:
            d = row.get("drop")
            if d and d["energy"] > 0:                         # m g h = energy at the unit force x (force / unit)2
                d["times"] = math.sqrt(d["kg"] * G * d["m"] * 1000 / d["energy"])
                d["N"] = round(d["times"] * UNIT)
                for p in [p for p in row["parts"] if "axial_N" in p]:      # the screws, judged before
                    p.update(factor=round(p["factor"] / d["times"], 2), axial_N=round(p["axial_N"] * d["times"]), shear_N=round(p["shear_N"] * d["times"]))
        for k, (kg, row) in alone.items():
            e = got[k].get("energy") or 0.0
            if e > 0:
                got[k]["times"] = math.sqrt(kg * G * row["drop"]["m"] * 1000 / e)
                row["drop"]["N"] = max(row["drop"].get("N", 0), round(got[k]["times"] * UNIT))
        for (row, n, mech, cut, known, _), r in zip(jobs, got):
            if r.get("error") or r.get("not"):
                skipped[n] = r.get("error") or r["not"]
                failed |= bool(r.get("error"))
                continue
            allow = mech[2] * cut
            if "drop" in row:
                k = r.get("times") or row["drop"].get("times", 1.0)
                r = {**r, "peak": r["peak"] * k, "bend": r["bend"] * k, "buckles": r["buckles"] / k if r.get("buckles") else None}
            tough = toughness(c["parts"][n]["material"], r.get("between_layers")) if "drop" in row else 1.0
            fac, lean = allow * tough / max(r["peak"], 1e-6), r.get("buckles")
            row["parts"].append({"part": n, "factor": round(min(fac, lean or fac, 999), 2), **({"buckles": round(lean, 2)} if lean and lean < fac else {}), "MPa": round(r["peak"], 1), "allow_MPa": round(allow, 1),
                                 "at": core.r(r["at"], 1), "bend_mm": round(r["bend"], 3), "voxel": round(r["voxel"], 2),
                                 **({"dents": round(tough, 2)} if tough > 1 and r["peak"] > allow else {}),
                                 **({"assumed": "S235"} if known is None else {}), **({"grain": True} if core.mech_known(c["parts"][n]["material"] or "steel") in ("c24", "d30", "d35") else {}), **({"layers": True} if r.get("between_layers") else {}),
                                 **({"alone": round(r["times"], 4)} if r.get("times") else {}),
                                 **({"print": row["printed"][n]} if n in row.get("printed", {}) else {}), **({"rough": True} if r["wall_voxels"] < 2 else {})})
        for row in out:
            row["parts"].sort(key=lambda p: p["factor"])
            if "drop" in row:                                 # a part that was solved twice: its worse case
                seen = set()
                row["parts"] = [p for p in row["parts"] if not (p["part"] in seen or seen.add(p["part"]))]
            row["seams"] = [weld.judge(j, (row.get("drop") or {}).get("times", 1.0), row["margin"]) for j in row.pop("_seams", [])]
            row["parts"] = sorted(row["parts"] + [p for p in row["seams"] if "factor" in p], key=lambda p: p["factor"])
            row["ok"] = not row["free"] and not any(p.get("cannot") for p in row["seams"]) and bool(row["parts"]) and row["parts"][0]["factor"] >= row["margin"] and not row["slips"]
        rank = [(p["factor"] / r["margin"], r["name"], p) for r in out for p in r["parts"]]
        w = min(rank, key=lambda x: x[0], default=None)
        return {"ok": True, "loads": out, "weakest": {"load": w[1], "of_need": round(w[0], 2), **w[2]} if w else None, "not_judged": skipped,
                "guessed": sum(bool(x.get("guess")) for x in spec["loads"]), "not_touching": [" + ".join(g) for g in fr.missing], "floor": fr.floor, **({"again": True} if failed else {})}
    stamp = os.stat(file_of(step))
    return core.cached(step, "loads", f"{stamp.st_mtime_ns}|{stamp.st_size}|{core.side_stamp(step, '.motion.json')}|{core.side_stamp(step, '.parts.json')}", go)


# A blow is energy, not a force: what yields takes up much more of it than what stays elastic. By the equal energy rule (Newmark) a part whose
# material stretches m times its yield strain before it breaks survives sqrt(2 m - 1) times the elastic stress. Stretch of prints along their layers,
# of metals as delivered and taken at most ten times the yield strain; across the layers a print breaks without warning.
STRETCH = {"dc01": 10, "dc04": 10, "dx51": 10, "s275": 10, "s420": 8, "s460": 8, "5754": 5, "5083": 5, "1050": 5, "6060": 5, "6063": 5, "gjs": 5, "hardox": 3, "steel": 10, "s355": 10, "c45": 8, "42crmo4": 6, "stainless": 10, "al": 5, "7075": 4, "brass": 6, "titan": 5, "pla": 1.5, "petg": 2.5, "abs": 2, "asa": 2,
           "pa12": 5, "pa6": 4, "pa66": 4, "pom": 4, "pc": 4}


def toughness(material, layers=False):
    """How much more than its yield stress (worked out elastically) a part takes in one blow without breaking."""
    m = 1.0 if layers else STRETCH.get(core.mech_known(material), 1.0)
    return math.sqrt(2 * m - 1)


def _often(often, material):
    """What is left of the yield strength (rules of thumb, not a fatigue calculation)."""
    if core.mech_known(material or "steel") in core.WOOD:     # wood creeps and tires: a load that stays for years
        solid = core.mech_known(material) in ("c24", "d30", "d35", "plywood")
        return {None: 1.0, "sustained": 0.6 if solid else 0.4, "thousands": 0.5 if solid else 0.4}[often]
    plastic = any(p in (material or "").lower() for p in PLASTIC)
    return {None: 1.0, "sustained": 0.4 if plastic else 1.0, "thousands": 0.3 if plastic else 0.5}[often]


def text(r, limit=6):
    """Lines for the report after an export."""
    if r.get("missing"):
        return ["loads: " + r["missing"]]
    L = []
    for x in r["loads"]:
        head = f"loads: {x['kind']} \"{x['name']}\"" + (f" ({x['drop']['kg']:.2g} kg from {x['drop']['m']:g} m: about {x['drop']['N']} N)" if (x.get("drop") or {}).get("N") else "")
        if x["free"]:
            if x.get("whole"):
                L.append(f"{head}: the whole thing tips over or slides: nothing fixes it to the floor (\"hold\": [\"PART zmin\"] when it is screwed down; `stand M` says how much tips it)")
                continue
            for s in x["slips"][:3]:
                L.append(f"{head}: {s['a']} slides on {s['b']}, held by friction alone: {s['need_N']} N along the face, it holds {s['has_N']} N"
                         + (" with the screws tightened" if s["screwed"] else " (nothing clamps them: a screw, pin, key or \"joined\")"))
            L.append(f"{head}: NOTHING CARRIES IT, these parts are not held: {', '.join(x['free'][:6])}{' ...' if len(x['free']) > 6 else ''} (a weld or glue: "
                     "\"joined\"; a joint that is held: \"locked\"; else a real gap in the design)")
            continue
        bad = [p for p in x["parts"] if p["factor"] < x["margin"]]
        if bad:
            L.append(f"{head}: TOO WEAK, {len(bad)} part(s) under the factor {x['margin']:g}: " + "; ".join(_one(p) + _cure(p, x["margin"]) for p in bad[:4]))
        elif x["parts"]:
            L.append(f"{head}: estimated pass, factor {x['parts'][0]['factor']:g} of {x['margin']:g} needed ({_one(x['parts'][0])})")
        else:
            L.append(f"{head}: not judged, no part of it has strength data")
        if x.get("leans"):
            L.append(f"{head}: holds only once play is used up: " + "; ".join(f"{q['a']} leans on {q['b']} after {q['mm']:g} mm" for q in x["leans"][:3]))
        if x.get("unsettled"):
            L.append(f"{head}: the contacts did not settle (which faces press and which part): take its numbers as rough")
    L.sort(key=lambda s: "estimated pass" in s)
    fine = [s for s in L if "estimated pass" in s]
    if len(fine) > 2 and limit < 100:                         # those that pass: the nearest one in full, the others by name
        ok = [x for x in r["loads"] if x["parts"] and not x["free"] and x["parts"][0]["factor"] >= x["margin"]]
        first = min(ok, key=lambda x: x["parts"][0]["factor"] / x["margin"])
        k = next(i for i, s in enumerate(fine) if f'"{first["name"]}"' in s)
        L = [s for s in L if s not in fine] + [fine[k], f"loads: {len(fine) - 1} more pass with more to spare: " + ", ".join(x["name"] for x in ok if x is not first)[:160]]
    if len(L) > limit:
        L = L[:limit] + [f"loads: {len(L) - limit} more: cad4ai loads M"]
    if r.get("guessed"):
        L.append(f"loads: {r['guessed']} of the loads are guesses of the draft: put in the real ones")
    nm = {}
    for x in r["loads"]:
        for q in x["parts"]:
            if q.get("tighten_Nm"):
                nm.setdefault((q["tighten_Nm"], q["class"]), set()).add(q["part"])
    if nm:
        L.append("loads: the joints count on tightened screws: " + ", ".join(f"{len(v)}x {k[0]:g} Nm (class {k[1]})" for k, v in sorted(nm.items())))
    from . import weld
    L += weld.needs([p for x in r["loads"] for p in x.get("seams", [])])
    if r["not_touching"]:
        L.append(f"loads: joined but not touching: {'; '.join(r['not_touching'][:4])}")
    if r["not_judged"]:
        kinds = {}
        for n, why in r["not_judged"].items():
            kinds.setdefault(why, []).append(n)
        L.append("loads: not judged: " + "; ".join(f"{', '.join(v[:3])}{f' +{len(v) - 3}' if len(v) > 3 else ''} ({k})" for k, v in list(kinds.items())[:4]))
    grain = sorted({p["part"] for x in r["loads"] for p in x["parts"] if p.get("grain")})
    if grain:
        L.append(f"loads: solid wood is counted along its grain; across it, it splits at about a tenth of that: {', '.join(grain[:4])}{' ...' if len(grain) > 4 else ''} (grain along the part?)")
    L.append("loads: left out: notches finer than the grid (up to 40 % more stress at a small radius), sudden blows beyond the force given, buckling of thin walls, heat"
             + ("; it stands on the floor, held by nothing (\"hold\" says otherwise)" if r["floor"] else "")
             + ("; a fall is an upper estimate: a rigid floor, nothing slips or comes apart" if any("drop" in x for x in r["loads"]) else ""))
    return L


GRIP = re.compile(r"handle|grip|knob|lever|madlo|rukoje|klik[ay]|p[aá]k[ay]|dr[zž]adlo", re.I)


def draft(step, write=True):
    """A first list of loads by what the model is: held in the hand (it falls), standing (leaned on, stepped on), its moving parts and handles
    (pulled past their end). The forces are what people do to such things, rounded; every row says "guess" until somebody has thought about it."""
    from . import motion
    out = core.side_base(step) + ".loads.json"
    if write and file_of(step):
        raise ValueError(f"{os.path.basename(file_of(step))} is there already: correct that one")
    parts, info = {}, core.parts_info(step)
    for i in core.load(step):
        if i.flexible or i.type in ("fastener", "seal"):
            continue
        bb, vol = core.bbox(i.shape), core.props(i.shape)[0]
        q = parts.setdefault(i.owner, {"box": list(bb), "kg": 0.0, "shapes": []})
        q["shapes"].append(i.shape)
        q["box"] = [min(x, y) for x, y in zip(q["box"][:3], bb[:3])] + [max(x, y) for x, y in zip(q["box"][3:], bb[3:])]
        q["kg"] += vol * core.density_of(core._info_for(info, i.owner).get("material") or i.material) / 1e6
    if not parts:
        raise ValueError("nothing here carries a load")
    B = np.array([q["box"] for q in parts.values()], float)
    lo, hi, kg, names = B[:, :3].min(0), B[:, 3:].max(0), sum(q["kg"] for q in parts.values()), list(parts)
    size, rows = hi - lo, []

    def at_end(a, top):
        """The part that forms one end of the design."""
        return names[int(np.argmax(B[:, 3 + a]) if top else np.argmin(B[:, a]))], "xyz"[a] + ("max" if top else "min")

    def add(name, kind, on, why, **k):
        rows.append({"name": name, "kind": kind, "on": on, **k, "why": why, "guess": True})
    in_hand = kg < 3 and size.max() < 450
    if in_hand:
        a = int(size.argmax())
        p, s = at_end(a, False)
        add("falls from the hand on its end", "MISHAP", p, "held or carried in use, about 1 m above the floor", at=s, drop_m=1.0)
        flat = int(size.argmin())
        p, s = at_end(flat, False)
        add("falls flat", "MISHAP", p, "the other way it lands", at=s, drop_m=1.0)
        p, s = at_end(flat, True)
        add("pressed or leaned on by hand", "USE", p, "a firm push with the palm", at=s, N=[-150.0 * (k == flat) for k in range(3)], spread=20)
    else:
        top, s = at_end(2, True)
        add("somebody leans on the top edge", "USE", top, "a person's push sideways", at=s, N=[0, -300, 0] if size[0] >= size[1] else [-300, 0, 0])
        if 150 < size[2] < 1100 and size[0] > 250 and size[1] > 200:
            add("somebody sits or steps on it", "INJURY", top, "low and wide enough to be used as a step", at=s, kg=100, spread=60)
    try:
        with open(motion.motion_file(step), encoding="utf-8") as f:
            joints = json.load(f).get("joints") or []
    except (OSError, ValueError):
        joints = []
    for j in joints:
        if j.get("type") not in ("revolute", "prismatic") or not j.get("axis") or set(j.get("drive") or {}) & {"crank", "table"} or len(rows) > 7:
            continue
        own = [str(n).split("#")[0] for n in j.get("parts") or []]
        own = [n for n in own if n in parts]
        if not own or (j["type"] == "prismatic" and float(j.get("max") or 0) - float(j.get("min") or 0) < 3):
            continue
        ax, o = np.array(j["axis"], float), np.array(j.get("origin") or [0, 0, 0], float)
        ax /= np.linalg.norm(ax)
        far = (-1.0, None, None)                              # the place on the surface that is farthest from the axis
        for n in own:
            V = np.concatenate([np.asarray(core.mesh(x)[0], float).reshape(-1, 3) for x in parts[n]["shapes"]])
            r = np.linalg.norm(np.cross(V - o, ax), axis=1)
            far = max(far, (float(r.max()), n, V[int(r.argmax())]), key=lambda x: x[0])
        push = ax if j["type"] == "prismatic" else np.cross(ax, far[2] - o)
        push = push / max(np.linalg.norm(push), 1e-9) * (30 if in_hand else 150)
        add(f"{j.get('name')} forced past its end", "USE", far[1], "an impatient hand at the far end", at=core.r(far[2].tolist(), 1), spread=15, N=core.r(push.tolist(), 1), locked=[j.get("name")])
    for n in names:
        if GRIP.search(n) and len(rows) < 9:
            b = np.array(parts[n]["box"])
            c, d = (b[:3] + b[3:]) / 2, (b[:3] + b[3:]) / 2 - (lo + hi) / 2
            k = int(np.abs(d).argmax())
            add(f"{n} pulled hard", "USE", n, "full pull of one hand", at=core.r(c.tolist(), 1), spread=float(round(np.ptp(b.reshape(2, 3), axis=0).max() / 2 + 5)),
                N=[float((50 if in_hand else 250) * (1 if d[k] >= 0 else -1) * (q == k)) for q in range(3)])
    spec = {"loads": rows}
    if write:
        with open(out, "w", encoding="utf-8") as f:
            f.write("{\"loads\": [\n " + ",\n ".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]}\n")
    return {"ok": True, "file": out if write else None, "spec": spec,
            "text": [f"loads: a draft of {len(rows)} loads for {'a thing held in the hand' if in_hand else 'a thing that stands'} ({kg:.3g} kg): every force is a guess. Correct them, "
                     "add the job itself at full effort, say what holds it (\"hold\") and what is welded or glued (\"joined\"), then drop \"guess\"."]
            + [f"loads: {r['kind']} {r['name']}: {r['on']}" for r in rows]}


def after(step):
    """The lines after an export: the listed loads, or once that a design with screws or joints has none listed."""
    if file_of(step):
        return text(check(step))
    from . import attach
    model = core.load(step)
    if attach._layout(step) == "catalog" or not (sum(i.type == "fastener" for i in model) >= 2 or _groups(step)):
        return []
    return ["loads: none listed, so nothing says whether it carries what its life brings: cad4ai loads M --draft writes a first list to correct"]


def _cure(p, need):
    """How much more it takes there, by what bending and buckling grow with."""
    k = need / max(p["factor"], 0.02)
    if p.get("seam"):
        return ", or a longer seam further out"
    if p.get("buckles"):
        return f": about {k ** (1 / 3):.2g}x the thickness, or a shorter free length"
    if p.get("pin"):
        return f": a pin about {k ** (1 / 3):.2g}x as thick, or the plates closer together (what bends it is the distance between them)"
    if p.get("tooth"):
        return ": wider, a larger module, or hardened"
    if p.get("bearing"):
        return ": the next larger series, or bearings further apart (st.bearing_for finds one)"
    if p.get("key"):
        return f": a key about {k:.2g}x as long, a harder hub, or a second one"
    if p.get("wood"):
        return ": more screws, longer ones, or a glued dowel or batten that takes the load"
    if "MPa" not in p:
        return f": a screw about {math.sqrt(k):.2g}x as thick, more of them, or further apart"
    if k > 9:
        return ": another shape, not only a thicker one (a rib, a longer base, a shorter arm)"
    return f": about {max(1.1, math.ceil(math.sqrt(k) * 10) / 10):.2g}x the thickness there, or a rib or radius"


def _one(p):
    if p.get("seam"):
        from . import weld
        return weld.one(p)
    if p.get("buckles"):
        return f"{p['part']} buckles as a column at {p['buckles']:g} times the load ({p['MPa']:g} MPa is not what decides)"
    if p.get("pin"):
        return (f"{p['part']} {p['MPa']:g} MPa of {p['allow_MPa']:g} (bent by {p['bend_Nmm'] / 1000:.1f} Nm, {p['shear_N']} N across it there, {p['steel']}), factor {p['factor']:g}")
    if "MPa" in p:
        return (f"{p['part']} {p['MPa']:g} MPa of {p['allow_MPa']:g} at {p['at']}, factor {p['factor']:g}" + (" (material not stated: S235)" if p.get("assumed") else "")
                + (f" ({p['print']}{', torn between the layers' if p.get('layers') else ''})" if p.get("print") else "")
                + (f" (it gives a little there; what it stretches takes up the blow, {p['dents']:g}x counted)" if p.get("dents") else "")
                + (" (rough: thin wall)" if p.get("rough") else ""))
    if p.get("tooth"):
        return (f"{p['part']} teeth against {p['with']}: {p['Ft_N']} N, {p['tooth']:g} MPa at the root, {p['flank_MPa']} MPa on the flanks"
                + (f" (unhardened steel pits above about {p['flank_allows']})" if p.get("flank_allows") else "") + f", factor {p['factor']:g}")
    if p.get("bearing"):
        return (f"{p['part']} {p['bearing']} {p['radial_N']} N across, {p['axial_N']} N along (C0 {p['C0']:g} N)" + (f", {p['life_h']} h of life" + (f" of {p['wants_h']:g} wanted" if p.get("wants_h") else "") if "life_h" in p else "") + f", factor {p['factor']:g}")
    if p.get("key"):
        return f"{p['part']} presses {p['press_MPa']:g} MPa on {p['in']} (gives at {p['allow']:g}), factor {p['factor']:g}"
    if p.get("wood"):
        return f"{p['part']} {p['axial_N']} N pull, {p['shear_N']} N across it, {p['class']}, factor {p['factor']:g}"
    return f"{p['part']} {p['axial_N']} N pull, {p['shear_N']} N shear, class {p['class']}, factor {p['factor']:g}"


# ---------------------------------------------------------------- pictures

RAMP = [(38, 70, 160), (45, 120, 200), (60, 165, 190), (90, 190, 130), (165, 205, 80), (235, 205, 60), (245, 160, 45), (235, 100, 40), (205, 35, 35)]


def picture(fr, load, row, px=640):
    """PNG of the weakest judged part under a load: blue is idle, red the allowed stress and beyond, a ring at the weakest spot. None without one."""
    import io

    import cadquery as cq
    from PIL import Image, ImageDraw
    from scipy.spatial import cKDTree
    from trimesh.remesh import subdivide_to_size

    from . import fem
    from .insight.render import camera_for, draw
    p = next((x for x in row["parts"] if "MPa" in x), None)
    if not p or not p.get("at"):
        return None
    n, q = p["part"], fr.c["parts"][p["part"]]
    s = fr.solve(load)
    P, F = fr.on(n, s)
    shapes = [i.shape for i in fr.model if i.owner == n]
    shape = shapes[0] if len(shapes) == 1 else cq.Compound.makeCompound([cq.Shape.cast(x) for x in shapes]).wrapped
    k = (row.get("drop") or {}).get("times", 1.0)
    if p.get("alone"):                                       # it landed and stopped by itself
        P, F, k = *next((x, v) for m, x, v in s["applied"] if m == n), p["alone"]
    body = None if "drop_m" in load or not fr.gravity else [0, 0, -float(fr.kg[fr.ix[n]]) * G]
    r = fem.free_body(shape, strength(q["material"], p["allow_MPa"])[0], P, F, body, printed=printing(q["info"], q["material"]), field=True)
    if "stress" not in r:
        return None
    V, T = core.mesh(shape)
    V, T = subdivide_to_size(V, T, max(2.5 * r["voxel"], float(np.ptp(V, axis=0).max()) / 150))
    share = r["stress"][cKDTree(r["nodes"]).query(V[T].mean(1))[1]] * k / p["allow_MPa"]
    band = np.clip((share * (len(RAMP) - 1)).astype(int), 0, len(RAMP) - 1)
    from . import dfm
    at, rays, best = np.array(p["at"], float), dfm._Rays(V[T]), None
    for a in np.radians(np.arange(20, 380, 30)):             # from the side the spot is seen from, best where its stress is spread out before the eye
        for up in (0.6, -0.5, 1.6):
            d = np.array([math.cos(a), math.sin(a), up]) / math.sqrt(1 + up * up)
            if any(h > 1.5 * r["voxel"] for h, _ in rays.hits(at + d * 1.5 * r["voxel"], d)):
                continue
            across = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
            near = np.linalg.norm(V[T[:, 0]] - at, axis=1) < 0.25 * float(np.ptp(V, axis=0).max())
            shown = float((np.clip(across @ d, 0, None) * share * near).sum()) * (1 if up == 0.6 else 0.8)
            if best is None or shown > best[0]:
                best = (shown, d)
    look = best[1] if best else np.array([1, -1.2, 0.8])
    cam = camera_for(V.min(0), V.max(0), look, (0, 0, 1), 4 / 3)
    img = draw([(V, T[band == b], RAMP[b]) for b in np.unique(band)], [cam], (px, px * 3 // 4))[0]
    im = Image.fromarray(img)
    h = px * 3 // 4
    c, u, dr = np.array(cam["center"]), np.array(cam["up"]), np.array(cam["dir"])
    w = at - c
    x, y = px / 2 + w @ np.cross(u, dr) / cam["half_h"] * h / 2, h / 2 - w @ u / cam["half_h"] * h / 2
    pen = ImageDraw.Draw(im)
    for e, col in ((15, "white"), (13, "black")):
        pen.ellipse((x - e, y - e, x + e, y + e), outline=col, width=2)
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


WORDS = {"en": {"title": "does it carry its loads", "note": "An estimate by calculation, not a proof. Colours: blue idle, red the allowed stress and beyond; the ring marks the weakest spot.",
                "none": "nothing carries it", "not": "not judged", "ok": "estimated pass", "bad": "too weak", "need": "factor {:g} needed ({})", "fall": "falls with about {} N", "free": "not held: {}",
                "factor": "factor {:g}", "pull": "{} N pull", "INJURY": "breaking would hurt somebody", "USE": "use, also hard use", "MISHAP": "a rare accident",
                "judge": "Not judged: {}", "left": "Left out: stress at radii smaller than the grid (up to 40 % more), blows beyond the force given, buckling of thin walls, heat.",
                "guess": "{} of the loads are guesses of the draft: put in the real ones.", "weak": "gives first at {} mm"},
         "cs": {"title": "unese to, co má", "note": "Odhad výpočtem, ne důkaz. Barvy: modrá odpočívá, červená je na dovoleném napětí a nad ním; kroužek značí nejslabší místo.",
                "none": "nic to nedrží", "not": "neposouzeno", "ok": "odhadem vyhoví", "bad": "příliš slabé", "need": "potřebný součinitel {:g} ({})", "fall": "dopadne silou asi {} N", "free": "nedrží: {}",
                "factor": "součinitel {:g}", "pull": "tah {} N", "INJURY": "prasknutí by někoho zranilo", "USE": "běžné i nešetrné použití", "MISHAP": "vzácná nehoda",
                "judge": "Neposouzeno: {}", "left": "Nezahrnuto: napětí v zaobleních menších než mřížka (až o 40 % vyšší), rázy nad zadanou sílu, boulení tenkých stěn, teplo.",
                "guess": "{} zatížení jsou jen odhady z návrhu: doplňte skutečná.", "weak": "povolí nejdřív v místě {} mm"}}


def _what(p, t):
    if p.get("seam"):
        return f"{p['N_mm']:g} N/mm, a{p['a']:g}" if "a" in p else f"{p['need_MPa']:g} / {p['MPa_glue']:g} MPa"
    if p.get("tooth"):
        return f"{p['tooth']:g} MPa, {p['flank_MPa']} MPa"
    if p.get("bearing"):
        return f"{p['radial_N']} N / {p['axial_N']} N" + (f", {p['life_h']} h" if "life_h" in p else "")
    if p.get("key"):
        return f"{p['press_MPa']:g} MPa"
    return f"{p['MPa']} MPa" if "MPa" in p else t["pull"].format(p["axial_N"])


def page(step, out=None, lang="en"):
    """One HTML file: every load with its verdict and a picture of the part that gives first."""
    import base64
    import html
    r, spec, e, t = check(step), read(step), lambda v: html.escape(str(v)), WORDS[lang]
    if r.get("missing"):
        raise ValueError(r["missing"])
    fr, name = frame(step, spec), os.path.basename(core.side_base(step))
    L = [f"<!doctype html><meta charset=utf-8><title>{e(name)}: {t['title']}</title><style>body{{font:14px/1.5 'Segoe UI',system-ui,sans-serif;margin:24px auto;max-width:980px;padding:0 16px;"
         "color:#1b1e24;background:#fff}h1{font-size:21px;margin:0}h2{font-size:15px;margin:0 0 4px}section{display:flex;gap:20px;border-top:1px solid #dfe2e8;padding:14px 0;flex-wrap:wrap;"
         "break-inside:avoid}img{width:400px;max-width:100%;border:1px solid #dfe2e8}p{margin:2px 0;color:#5a6170}td{padding:1px 12px 1px 0}.bad{color:#b3261e;font-weight:600}.ok{color:#22713a;font-weight:600}"
         f".bar{{height:8px;width:260px;background:linear-gradient(90deg,{','.join('rgb%s' % (c,) for c in RAMP)})}}</style><h1>{e(name)}: {t['title']}</h1>"
         f"<p>{t['note']}</p><div class=bar></div>"]
    for load, row in zip(spec["loads"], r["loads"]):
        png = None if row["free"] else picture(fr, load, row)
        verdict = t["none" if row["free"] else "not" if not row["parts"] else "ok" if row["ok"] else "bad"]
        spot = next((p for p in row["parts"] if "MPa" in p and p.get("at")), None)
        L.append("<section>" + (f"<img alt='' src='data:image/png;base64,{base64.b64encode(png).decode()}'>" if png else "")
                 + f"<div><h2>{e(row['name'])}</h2><p><span class={'ok' if row['ok'] else 'bad'}>{verdict}</span>, {t['need'].format(row['margin'], t[row['kind']])}</p>"
                 + (f"<p>{t['fall'].format(row['drop']['N'])}</p>" if (row.get("drop") or {}).get("N") else "")
                 + (f"<p>{e(t['free'].format(', '.join(row['free'][:8])))}</p>" if row["free"] else "")
                 + (f"<p>{e(spot['part'])} {t['weak'].format(', '.join(f'{x:g}' for x in spot['at']))}</p>" if spot and png else "")
                 + "<table>" + "".join(f"<tr><td>{e(p['part'])}</td><td>{t['factor'].format(p['factor'])}</td><td>{e(_what(p, t))}</td></tr>"
                                       for p in row["parts"][:6]) + "</table></div></section>")
    if r.get("guessed"):
        L.append(f"<p><b>{t['guess'].format(r['guessed'])}</b></p>")
    if r["not_judged"]:
        L.append(f"<p>{e(t['judge'].format('; '.join(f'{k} ({v})' for k, v in list(r['not_judged'].items())[:12])))}</p>")
    L.append(f"<p>{t['left']}</p>")
    p = out or os.path.join(core.out_dir(step, "loads"), f"{name}.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    return os.path.abspath(p)
