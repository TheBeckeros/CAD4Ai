"""Honest checks (plan part contracts, P1 + P4): no exemption without a measurable rule.

material_class  rigid / flexible / soft for a solid (parts.json "class", else a flexible name, else rigid)
penetration     a flexible part may touch and bend a rigid one; sinking deeper than FLEX_BUDGET of its section is a
                path THROUGH the rigid part (T3). The end of a line entering what it connects to is a connection.
gaps            0.5-4 mm between two faces over a large shared area: an accidental gap (T6), unless a part moves,
                is flexible / soft, or the contract declares the gap with a reason
holes           the hole registry: every hole of a plate with the solids that pass through it; two systems through
                one hole (T4), a line through an opening far larger than itself (T2)
(senseless pieces, T5, are in craft.py)
samples        the N worst cases of every exemption class (penetration ratio, gap, piece size): shown always, so an
                exemption is seen, never silent
Geometry only; no trade words. Each returns findings in the inspector's format.
"""
import re

from .. import core
from . import graph

FLEX_BUDGET = 0.25        # [-] a flexible part may sink 1/4 of its section into a rigid one
SOFT_BUDGET = 0.6         # [-] a soft part (seal, foam, insulation) may be compressed by 60 %
GAP_MIN, GAP_MAX = 0.5, 4.0   # [mm] the accidental-gap band
GAP_SHARE = 0.25          # [-] facing area / smaller face area before a gap counts
GAP_AREA = 100.0          # [mm2] smallest facing area that counts
OPENING_RATIO = 4.0       # [-] a hole wider than this many line sections (and +50 mm) is not the line's passage
OPENING_EXTRA = 50.0      # [mm]
N_SAMPLES = 5


def _f(*a, **k):
    from .inspector import _finding
    return _finding(*a, **k)


def material_class(s):
    c = (s.get("info") or {}).get("class")
    if c in ("rigid", "flexible", "soft"):
        return c
    if core.FLEX.search(s["owner"] or ""):
        return "flexible"
    return "rigid"


def system_of(s):
    """What system a line belongs to: parts.json "medium" / "system", else its name family (the name with the
    numbers masked: CABLE_1 and CABLE_2 are one system, PIPE_W and CABLE_P two). Not the first word: in many models
    that is the sub-assembly (FR_, SL_)."""
    i = s.get("info") or {}
    if i.get("medium") or i.get("system"):
        return str(i.get("medium") or i.get("system"))
    return re.sub(r"\d+", "#", s["owner"] or "?").upper()


def is_line(s):
    """Something that runs (cable, hose, pipe, duct, wire): flexible / soft, a medium declared, or a round-section
    rod that is not a fastener. Screws, pins and frame members pass through holes too, but they are no system."""
    from .checks import _slender
    from .. import core
    i = s.get("info") or {}
    o = s["owner"] or ""
    if i.get("type") in ("fastener", "bearing") or (core.FASTENER.search(o) and core.METRIC.search(o)):
        return False
    return material_class(s) != "rigid" or bool(i.get("medium") or i.get("system")) or _slender(s)


def _size(s):
    return [s["bbox"][1][k] - s["bbox"][0][k] for k in range(3)]


def _common_bbox(a, b):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    try:
        op = BRepAlgoAPI_Common(a, b)
        if not op.IsDone():
            return None
        bb = core.bbox(op.Shape(), False)
        return list(bb) if bb else None
    except Exception:   # noqa: BLE001  (a failed boolean is "not measured", never "fine")
        return None


def penetration(f, model, samples):
    """T3: flexible / soft into rigid deeper than its budget."""
    S = f["solids"]
    out = []
    rows = []
    for e in f["edges"]:
        if e["kind"] != "overlap":
            continue
        a, b = S[e["a"]], S[e["b"]]
        if a["owner"] == b["owner"]:
            continue
        ca, cb = material_class(a), material_class(b)
        if (ca == "rigid") == (cb == "rigid"):
            continue
        fl, rg, fn, rn = (a, b, e["a"], e["b"]) if ca != "rigid" else (b, a, e["b"], e["a"])
        if (rg.get("info") or {}).get("type") == "fastener" or fn not in model or rn not in model:
            continue
        cb_ = _common_bbox(model[fn].shape, model[rn].shape)
        if not cb_:
            rows.append({"flex": fl["owner"], "rigid": rg["owner"], "ratio": None, "why": "common not computed"})
            continue
        size = _size(fl)
        k = max(range(3), key=lambda i: size[i])
        perp = [i for i in range(3) if i != k]
        sec = min(size[i] for i in perp)
        if sec <= 0:
            continue
        # the line's own end inside the other part: a connection (cable into a box), not a crossing
        tol = max(2.0, 0.5 * sec)
        if cb_[k] <= fl["bbox"][0][k] + tol or cb_[k + 3] >= fl["bbox"][1][k] - tol:
            continue
        depth = min(cb_[i + 3] - cb_[i] for i in perp)
        ratio = depth / sec
        budget = FLEX_BUDGET if material_class(fl) == "flexible" else SOFT_BUDGET
        at = core.r([(cb_[i] + cb_[i + 3]) / 2 for i in range(3)], 1)
        rows.append({"flex": fl["owner"], "rigid": rg["owner"], "ratio": round(ratio, 2), "depth_mm": round(depth, 2),
                     "budget": budget, "at": at})
        if ratio > budget:
            out.append(_f("path_through_rigid", "A", 2,
                          f"{fl['owner']} ({material_class(fl)}) sinks {depth:.1f} mm = {ratio:.0%} of its section into "
                          f"{rg['owner']} (allowed {budget:.0%})", [fl["owner"], rg["owner"]],
                          "a flexible part may touch and bend around a rigid one, it cannot pass through it",
                          f"route {fl['owner']} around {rg['owner']}, or cut a passage (a hole with a grommet) for it",
                          at, 0.85))
    rows.sort(key=lambda r: -(r["ratio"] or 9))
    samples["penetration"] = rows[:N_SAMPLES]
    return out


def fastened_pairs(f):
    """Owner pairs that one fastener touches both of (a screw through a panel into its frame)."""
    from .. import core
    S = f["solids"]

    def fast(s):
        o = s["owner"] or ""
        return (s.get("info") or {}).get("type") == "fastener" or bool(core.FASTENER.search(o) and core.METRIC.search(o))
    nb = {}
    for e in f["edges"]:
        if e["kind"] not in ("touch", "overlap"):
            continue
        a, b = S[e["a"]], S[e["b"]]
        if a["owner"] == b["owner"]:
            continue
        if fast(a) and not fast(b):
            nb.setdefault(a["owner"], set()).add(b["owner"])
        if fast(b) and not fast(a):
            nb.setdefault(b["owner"], set()).add(a["owner"])
    out = set()
    for parts in nb.values():
        ps = sorted(parts)
        out |= {(x, y) for i, x in enumerate(ps) for y in ps[i + 1:]}
    return out


def gaps(f, samples, skip_pairs=(), moving=(), joined_pairs=None):
    """T6: two faces 0.5-4 mm apart over a large shared area, between two parts that are JOINED (a fastener through
    both, or a declared held_by): they were meant to sit on each other. Two parts that are only neighbours (a cap and
    a sleeve, both in one tube) may stand 2 mm apart."""
    S = f["solids"]
    out, rows = [], []
    skip = {frozenset(p) for p in skip_pairs}
    if joined_pairs is None:
        joined_pairs = fastened_pairs(f)
    joined = {frozenset(p) for p in joined_pairs}
    for e in f["edges"]:
        if e["kind"] != "near" or not (GAP_MIN <= e["dist"] <= GAP_MAX):
            continue
        a, b = S[e["a"]], S[e["b"]]
        if a["owner"] == b["owner"] or frozenset((a["owner"], b["owner"])) in skip:
            continue
        if frozenset((a["owner"], b["owner"])) not in joined:
            continue
        if "fastener" in ((a.get("info") or {}).get("type"), (b.get("info") or {}).get("type")):
            continue
        if a["owner"] in moving or b["owner"] in moving or (a.get("info") or {}).get("motion") \
                or (b.get("info") or {}).get("motion"):
            continue
        if material_class(a) != "rigid" or material_class(b) != "rigid":
            continue
        A, B = a["bbox"], b["bbox"]
        sep = [max(A[0][k] - B[1][k], B[0][k] - A[1][k]) for k in range(3)]
        ax = [k for k in range(3) if sep[k] > 0]
        if len(ax) != 1 or abs(sep[ax[0]] - e["dist"]) > 0.3:
            continue
        k = ax[0]
        o = [i for i in range(3) if i != k]
        ov = [min(A[1][i], B[1][i]) - max(A[0][i], B[0][i]) for i in o]
        if min(ov) <= 0:
            continue
        area = ov[0] * ov[1]
        fa = min((A[1][o[0]] - A[0][o[0]]) * (A[1][o[1]] - A[0][o[1]]),
                 (B[1][o[0]] - B[0][o[0]]) * (B[1][o[1]] - B[0][o[1]]))
        rows.append({"a": a["owner"], "b": b["owner"], "gap_mm": e["dist"], "area_mm2": round(area)})
        # face to face: the facing area is a good share of the smaller face, or it spans the full width of one of
        # the two parts in both directions (a board's edge along a row of narrow boards: each covers a small share)
        spans = all(ov[j] >= min(A[1][i] - A[0][i], B[1][i] - B[0][i]) - 0.5 for j, i in enumerate(o))
        if area < GAP_AREA or fa <= 0 or (area / fa < GAP_SHARE and not spans):
            continue
        out.append(_f("accidental_gap", "C", 2,
                      f"{a['owner']} and {b['owner']} face each other {e['dist']:.1f} mm apart along {'XYZ'[k]} over "
                      f"{area / 100:.0f} cm2", [a["owner"], b["owner"]],
                      "a face is either in contact (0) or clear by a deliberate gap with a reason (expansion, "
                      "ventilation, fit); 0.5-4 mm is an accident",
                      "close the gap, or declare it in parts.json: \"gap\": {\"<other part>\": \"<reason>\"}",
                      e.get("at"), 0.7))
    rows.sort(key=lambda r: r["gap_mm"])
    samples["gaps"] = rows[:N_SAMPLES]
    return out


# ---------------------------------------------------------------- hole registry (P4)

def _box(b):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    return BRepPrimAPI_MakeBox(gp_Pnt(*b[:3]), gp_Pnt(*b[3:])).Shape()


def registry(step, f, model=None):
    """Every hole through a plate: {"plate", "owner", "box" [x0,y0,z0,x1,y1,z1], "span" (two in-plane sizes),
    "opening" (frames a quarter of the plate or more), "carriers" [solid names passing through or sitting in it]}."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepTools import BRepTools
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE, TopAbs_WIRE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    def go():
        S = f["solids"]
        mdl = model or {i.name: i for i in core.load(step)}
        boxes = {n: (s["bbox"][0] + s["bbox"][1]) for n, s in S.items()}
        out = []
        for n, s in S.items():
            if s["class"] != "plate" or n not in mdl:
                continue
            sh = mdl[n].shape
            size = _size(s)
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
            inplane = [i for i in range(3) if i != thin]
            face_area = size[inplane[0]] * size[inplane[1]]
            seen = []
            for b in holes:
                span_ = [b[i + 3] - b[i] for i in range(3)]
                if min(span_[i] for i in inplane) < 2:
                    continue
                reg = list(b)
                reg[thin], reg[thin + 3] = s["bbox"][0][thin] + 0.2, s["bbox"][1][thin] - 0.2
                if reg[thin + 3] <= reg[thin] or any(all(abs(reg[j] - q[j]) < 0.5 for j in range(6)) for q in seen):
                    continue
                seen.append(reg)
                box, car = None, []
                for m, mb in boxes.items():
                    if m == n or S[m]["owner"] == s["owner"]:
                        continue
                    if all(mb[j] <= reg[j + 3] and reg[j] <= mb[j + 3] for j in range(3)):
                        box = box or _box(reg)
                        d = BRepExtrema_DistShapeShape(mdl[m].shape, box)
                        if d.IsDone() and (d.Value() <= 1e-3 or d.InnerSolution()):
                            car.append(m)
                out.append({"plate": n, "owner": s["owner"], "box": core.r(reg, 2), "thin": thin,
                            "span": core.r([span_[i] for i in inplane], 2),
                            "opening": span_[inplane[0]] * span_[inplane[1]] > 0.25 * face_area, "carriers": car})
        return {"ok": True, "holes": out}
    return core.cached(step, "insight_holes", f"{f.get('near')}", go, version=core.code_version(go) + "1")["holes"]


def _line_section(s):
    a, b, _ = sorted(_size(s))
    return b


def passages(f, holes, samples):
    """T4 two systems through one hole; T2 a line through an opening far larger than itself."""
    S = f["solids"]
    out, rows = [], []
    for h in holes:
        car = [c for c in h["carriers"] if c in S and is_line(S[c])]
        if not car:
            continue
        systems = {}
        for c in car:
            systems.setdefault(system_of(S[c]), set()).add(S[c]["owner"])
        at = core.r([(h["box"][i] + h["box"][i + 3]) / 2 for i in range(3)], 1)
        if len(systems) >= 2 and not h["opening"]:
            owners = sorted({o for v in systems.values() for o in v})
            out.append(_f("shared_passage", "E", 2,
                          f"one hole in {h['owner']} carries {len(systems)} systems: "
                          + ", ".join(f"{k} ({', '.join(sorted(v)[:2])})" for k, v in sorted(systems.items())),
                          [h["owner"]] + owners, "one passage per system: two systems through one hole cannot be "
                          "sealed, insulated and serviced apart", "give each system its own hole (with a grommet or "
                          "a sleeve), or declare the shared passage on purpose", at, 0.85))
        for c in car:
            s = S[c]
            d = _line_section(s)
            hs = min(h["span"])
            rows.append({"hole_in": h["owner"], "carrier": s["owner"], "hole_mm": hs, "section_mm": round(d, 1)})
            if d > 0 and hs > max(OPENING_RATIO * d, d + OPENING_EXTRA):
                out.append(_f("path_in_opening", "F", 2,
                              f"{s['owner']} ({d:.0f} mm) passes through an opening {hs:.0f} mm wide in {h['owner']}",
                              [s["owner"], h["owner"]], "a line needs its own passage: an opening (window, door, "
                              "hatch, a large cut-out) is for something else", f"route {s['owner']} through its own "
                              f"hole (about {d + 6:.0f} mm) or around {h['owner']}", at, 0.75))
    rows.sort(key=lambda r: -(r["hole_mm"] / r["section_mm"] if r["section_mm"] else 0))
    samples["passages"] = rows[:N_SAMPLES]
    return out
