"""Level-1 check families of the inspector (docs/senior/README.md). Geometry and topology only, no trade.

alignment   almost flush: neighbouring solids whose ends / faces miss each other by 0.5-5 mm
patterns    a family of identical solids where most members touch something and a few do not ("15 posts have an
            anchor, the 16th not")
overlaps    duplicate solids (same shape, same place) and solids sitting inside another one
open_ends   a line of rods / tubes (pipe, cable, shaft, rail) that ends in the air
balance     the centre of mass outside its supports (it tips over); uniform density assumed
side_only   solids held only by side contacts (friction, no fastener / support modelled), one aggregated note
empty_holes a hole through a plate that nothing passes through
Each returns findings in the inspector's format (inspector._finding).
"""
import math
import re
from collections import Counter, defaultdict

from .. import core
from . import graph

FLUSH_MIN, FLUSH_MAX = 0.5, 5.0      # [mm] "almost flush" band
PATTERN_MIN = 4                       # members of a family before its pattern counts
PATTERN_SHARE = 0.75                  # share of members that must have a feature for its absence to be odd


def _f(*a, **k):
    from .inspector import _finding
    return _finding(*a, **k)


def _stem(n):
    return re.sub(r"\d+", "#", n)


def alignment(f):
    out = {}
    S = f["solids"]
    for e in f["edges"]:
        if e["kind"] != "touch":
            continue
        a, b = S[e["a"]], S[e["b"]]
        if a["owner"] == b["owner"] or a["class"] != b["class"] or a["class"] not in ("plate", "rod"):
            continue
        thin = [min(range(3), key=lambda i: s["bbox"][1][i] - s["bbox"][0][i]) for s in (a, b)]
        for k in range(3):
            if thin[0] == thin[1] == k:
                continue   # two boards side by side differ in thickness on purpose
            for end in (0, 1):
                d = abs(a["bbox"][end][k] - b["bbox"][end][k])
                ea = a["bbox"][1][k] - a["bbox"][0][k]
                eb = b["bbox"][1][k] - b["bbox"][0][k]
                if FLUSH_MIN < d < FLUSH_MAX and min(ea, eb) > 3 * d:
                    key = (_stem(a["owner"]), _stem(b["owner"]), k)
                    if key not in out:
                        out[key] = _f("almost_flush", "C", 1,
                                      f"{a['owner']} and {b['owner']} end {d:.1f} mm apart along {'XYZ'[k]}",
                                      [a["owner"], b["owner"]], "neighbouring parts are either flush or clearly offset",
                                      "make them flush, or offset them on purpose (and say why)", e.get("at"), 0.4)
    return list(out.values())


def patterns(f):
    S = f["solids"]
    fam = defaultdict(list)
    for n, s in S.items():
        if s.get("sig"):
            fam[s["sig"]].append(n)
    adj = defaultdict(set)
    side = {}
    for e in f["edges"]:
        if e["kind"] in ("touch", "overlap"):
            adj[e["a"]].add(e["b"])
            adj[e["b"]].add(e["a"])
            side[(e["a"], e["b"])] = "below" if e["kind"] == "touch" and e["side_a"] == "below" else ""
            side[(e["b"], e["a"])] = "below" if e["kind"] == "touch" and e["side_b"] == "below" else ""
    out = []
    for sig, mem in fam.items():
        if len(mem) < PATTERN_MIN:
            continue
        feats = {n: {S[m]["sig"] for m in adj[n] if S[m]["sig"] != sig} for n in mem}
        cnt = Counter(x for v in feats.values() for x in v)
        for feat, c in cnt.items():
            if c < len(mem) and c / len(mem) >= PATTERN_SHARE:
                odd = [n for n in mem if feat not in feats[n]]
                example = next(m for n in mem for m in adj[n] if S[m]["sig"] == feat)
                # the siblings rest on that part: the odd one lacks its support (a fault); else a note
                rests = sum(1 for n in mem for m in adj[n] if S[m]["sig"] == feat and side.get((n, m)) == "below")
                sev = 2 if rests >= 0.5 * c else 1
                owners = sorted({S[n]["owner"] for n in odd})
                out.append(_f("pattern_exception", "C", sev,
                              f"{c} of {len(mem)} identical parts like {S[mem[0]]['owner']} "
                              f"{'rest on' if sev == 2 else 'touch'} a part like {S[example]['owner']}; {len(odd)} do not",
                              owners, "a repeated part that differs from its siblings is usually a mistake",
                              "give the odd ones the same contact (support, fastener), or make the difference deliberate",
                              S[odd[0]]["com"], 0.6))
    return out


def overlaps(f):
    S = f["solids"]
    out = []
    parent = {}

    def root(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x
    lines_at = defaultdict(bool)   # solids that touch a line member (an elbow, a fitting): part of a line
    for e in f["edges"]:
        if e["kind"] in ("touch", "overlap"):
            if _slender(S[e["a"]]):
                lines_at[e["b"]] = True
            if _slender(S[e["b"]]):
                lines_at[e["a"]] = True
    for e in f["edges"]:
        if e["kind"] != "overlap":
            continue
        a, b = S[e["a"]], S[e["b"]]
        if a["owner"] == b["owner"]:
            continue
        same = a["sig"] == b["sig"] and all(abs(a["bbox"][i][k] - b["bbox"][i][k]) < 0.1 for i in (0, 1) for k in range(3))
        small = min(a["volume"], b["volume"])
        if same:
            parent[root(e["a"])] = root(e["b"])
        elif small > 0 and e["overlap_mm3"] >= 0.95 * small:
            inner = a if a["volume"] <= b["volume"] else b
            outer = b if inner is a else a
            if _slender(inner) or lines_at.get(e["a"] if inner is a else e["b"]):
                continue   # the end of a line (pipe, cable, its elbow) entering a body it connects to: a connection
            out.append(_f("inside", "A", 2, f"{inner['owner']} lies inside {outer['owner']}",
                          [inner["owner"], outer["owner"]], "two solids cannot occupy the same space",
                          "cut the space for it out of the outer part, or remove it", e.get("at"), 0.8))
    clusters = defaultdict(set)
    for x in list(parent):
        clusters[root(x)].add(x)
    for r, mem in clusters.items():
        mem.add(r)
        owners = sorted({S[n]["owner"] for n in mem})
        out.append(_f("duplicate", "A", 2, f"{len(owners)} parts are the same solid in the same place (e.g. {owners[0]})",
                      owners, "a part modelled twice is counted, bought and weighed twice; parallel lines need "
                      "their own position", "keep one, or give each its own position", S[r]["com"], 0.95))
    return out


def _axis(s):
    size = [s["bbox"][1][k] - s["bbox"][0][k] for k in range(3)]
    k = max(range(3), key=lambda i: size[i])
    return k, size


def _slender(s):
    """A line member: a rod / tube with a round or square section (pipe, cable, shaft, duct), not a batten or a
    strip of board (their sections are flat)."""
    if s["class"] not in ("rod", "tube"):
        return False
    a, b, _ = sorted(s["bbox"][1][k] - s["bbox"][0][k] for k in range(3))
    return a > 0 and b / a <= 1.3


def open_ends(f):
    """Lines of rods / tubes: a member that continues another line member at one end and touches nothing at the
    other end ends in the air (a pipe, cable, duct or shaft must arrive somewhere)."""
    S = f["solids"]
    line = {n for n, s in S.items() if _slender(s)}
    touch = defaultdict(list)
    for e in f["edges"]:
        if e["kind"] in ("touch", "overlap"):
            touch[e["a"]].append((e["b"], e.get("at")))
            touch[e["b"]].append((e["a"], e.get("at")))
    near = defaultdict(list)
    for e in f["edges"]:
        if e["kind"] == "near":
            near[e["a"]].append((e["dist"], e["b"]))
            near[e["b"]].append((e["dist"], e["a"]))
    out = []
    for n in line:
        s = S[n]
        k, size = _axis(s)
        lo, hi = s["bbox"][0][k], s["bbox"][1][k]
        tol = max(5.0, 2 * sorted(size)[1])
        ends = {0: [], 1: []}
        for m, at in touch[n]:
            if at is None:
                continue
            if at[k] <= lo + tol:
                ends[0].append(m)
            if at[k] >= hi - tol:
                ends[1].append(m)
        for end, other in ((0, 1), (1, 0)):
            if not ends[end] and any(m in line for m in ends[other]):
                g = min(near[n]) if near[n] else None
                fix = "connect it to what it should arrive at"
                if g:
                    fix = f"nearest is {S[g[1]]['owner']} {g[0]:.1f} mm away: {fix}"
                p = list(s["com"])
                p[k] = lo if end == 0 else hi
                out.append(_f("open_end", "F", 2, f"{s['owner']} continues a line but its other end touches nothing",
                              [s["owner"]], "a pipe, cable, duct, shaft or rail must arrive somewhere", fix,
                              core.r(p, 1), 0.6))
    return out


def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _inside(poly, p, tol):
    if len(poly) < 3:
        return any(math.dist(q, p) <= tol for q in poly)
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) < -tol * math.dist(a, b):
            return False
    return True


def balance(f, anchors):
    up = f.get("up")
    if not up or not anchors:
        return []
    S = f["solids"]
    ex = [1.0, 0.0, 0.0] if abs(up[0]) < 0.9 else [0.0, 1.0, 0.0]
    u = graph.unit([ex[1] * up[2] - ex[2] * up[1], ex[2] * up[0] - ex[0] * up[2], ex[0] * up[1] - ex[1] * up[0]])
    v = [up[1] * u[2] - up[2] * u[1], up[2] * u[0] - up[0] * u[2], up[0] * u[1] - up[1] * u[0]]

    def pr(p):
        return (sum(p[i] * u[i] for i in range(3)), sum(p[i] * v[i] for i in range(3)))
    # footprint: the box corners of every solid standing on an anchor (a contact point alone is one point of a face)
    pts = []
    for e in f["edges"]:
        if (e["a"] in anchors) != (e["b"] in anchors) and e["kind"] in ("touch", "overlap"):
            n = e["b"] if e["a"] in anchors else e["a"]
            (x0, y0, z0), (x1, y1, z1) = S[n]["bbox"]
            pts += [pr((x, y, z)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    body = [s for n, s in S.items() if n not in anchors and s["volume"] > 0]
    if not pts or not body:
        return []
    m = sum(s["volume"] for s in body)
    c = [sum(s["volume"] * s["com"][i] for s in body) / m for i in range(3)]
    size = max(max(s["bbox"][1][k] for s in body) - min(s["bbox"][0][k] for s in body) for k in range(3))
    poly = _hull(pts)
    if _inside(poly, pr(c), 0.01 * size):
        return []
    return [_f("tips_over", "A", 3, "the centre of mass lies outside the supports", [],
               "a design standing on its supports tips over when its centre of mass is outside them "
               "(uniform density assumed)", "widen the base, move mass, or anchor it", core.r(c, 1), 0.6)]


def side_only(f, anchors, moving=()):
    """Solids whose contacts are all on their sides (nothing under them, nothing they hang from, no overlap /
    fastener): held by friction only. One aggregated note per design: fasteners are often left out on purpose."""
    if not f.get("up"):
        return []
    S = f["solids"]
    sides = defaultdict(set)
    for e in f["edges"]:
        if e["kind"] == "overlap":
            sides[e["a"]].add("fixed")
            sides[e["b"]].add("fixed")
        elif e["kind"] == "touch":
            sides[e["a"]].add(e["side_a"])
            sides[e["b"]].add(e["side_b"])
    odd = [n for n, ss in sides.items() if ss == {"side"} and n not in anchors and S[n]["owner"] not in moving
           and (S[n]["info"].get("type") != "fastener")]
    if not odd:
        return []
    c = Counter(_stem(S[n]["owner"]) for n in odd)
    top = ", ".join(f"{k} ×{v}" for k, v in c.most_common(6))
    return [_f("held_by_side", "B", 1, f"{len(odd)} solid(s) are held only by side contacts: {top}",
               sorted({S[n]["owner"] for n in odd}), "without a support below, a hanger above or a fastener, only "
               "friction holds them", "model the fastener / bracket, or accept it as simplified", None, 0.4)]


def _box(b):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    return BRepPrimAPI_MakeBox(gp_Pnt(*b[:3]), gp_Pnt(*b[3:])).Shape()


def empty_holes(step, f, model=None):
    """Holes through plates (inner loops of their big flat faces) that no other solid passes through."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepTools import BRepTools
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE, TopAbs_WIRE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    S = f["solids"]
    model = model or {i.name: i for i in core.load(step)}
    boxes = {n: (s["bbox"][0] + s["bbox"][1]) for n, s in S.items()}
    out = []
    for n, s in S.items():
        if s["class"] != "plate" or n not in model:
            continue
        sh = model[n].shape
        k, size = _axis(s)
        thin = min(range(3), key=lambda i: size[i])
        faces, exp = [], TopExp_Explorer(sh, TopAbs_FACE)
        while exp.More():
            faces.append(TopoDS.Face_s(exp.Current()))
            exp.Next()
        if len(faces) <= 6:
            continue
        holes = []
        for fc in faces:
            if BRepAdaptor_Surface(fc).GetType() != GeomAbs_Plane:
                continue
            outer = BRepTools.OuterWire_s(fc)
            w = TopExp_Explorer(fc, TopAbs_WIRE)
            while w.More():
                wire = w.Current()
                if not wire.IsSame(outer):
                    b = core.bbox(wire, False)
                    if b:
                        holes.append(list(b))
                w.Next()
        seen = []
        inplane = [i for i in range(3) if i != thin]
        face_area = size[inplane[0]] * size[inplane[1]]
        for b in holes:
            span_ = [b[i + 3] - b[i] for i in range(3)]
            if min(span_[i] for i in inplane) < 2:
                continue
            if span_[inplane[0]] * span_[inplane[1]] > 0.25 * face_area:
                continue   # an opening that frames the plate (window, door, hatch), not a passage for a line
            # the whole hole inside the plate: what passes through it or sits in it (touching its walls) uses it
            reg = list(b)
            reg[thin], reg[thin + 3] = s["bbox"][0][thin] + 0.2, s["bbox"][1][thin] - 0.2
            if reg[thin + 3] <= reg[thin] or any(all(abs(reg[j] - q[j]) < 0.5 for j in range(6)) for q in seen):
                continue
            seen.append(reg)
            box, hit = None, False
            for m, mb in boxes.items():
                if m == n or S[m]["owner"] == s["owner"]:
                    continue
                if all(mb[j] <= reg[j + 3] and reg[j] <= mb[j + 3] for j in range(3)):
                    box = box or _box(reg)
                    d = BRepExtrema_DistShapeShape(model[m].shape, box)
                    if d.IsDone() and (d.Value() <= 1e-3 or d.InnerSolution()):
                        hit = True
                        break
            if not hit:
                at = core.r([(reg[j] + reg[j + 3]) / 2 for j in range(3)], 1)
                out.append(_f("empty_hole", "E", 2, f"hole in {s['owner']} with nothing passing through it",
                              [s["owner"]], "a hole is cut for something: a pipe, cable, shaft or fastener",
                              "remove the hole, or route what it was cut for through it", at, 0.7))
    return out
