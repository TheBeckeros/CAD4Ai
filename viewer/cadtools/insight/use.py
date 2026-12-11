"""Use and service (plan part contracts, P7): can it be opened, moved, operated and serviced?

motion_blocked      a moving part's free range (from <model>.motion.json, computed by cad4ai motion from the
                    geometry) is shorter than its contract asks: a hinged part opens >= 90 deg, a sliding part travels
                    >= 2/3 of its length (parts.json "opens" / "stroke" or the kind's default). A shortened range is a
                    FAULT, not a note (T8).
path_across_motion  a line (cable, hose, pipe) within CLEAR mm of a moving part anywhere on its travel, unless the
                    line is attached to the moving part (it moves with it) (T2)
service_blocked     the free space a part's contract asks in front of it ("service": {"side": "-Y", "depth": 600,
                    "width": 0}) holds another part (T8)
Geometry only; the required ranges are data (library.TYPES, parts.json).
"""
import json
import math
import os
import re
import time

from .. import core
from . import honest

HINGE_OPENS = 90.0     # [deg] a hinged part must open at least this far
SLIDE_SHARE = 2 / 3    # [-] a sliding part must travel at least this share of its length along its axis
CLEAR = 5.0            # [mm] a line closer than this to a moving part's travel is in its way
BUDGET = float(os.environ.get("CAD4AI_ACROSS_BUDGET", 90))   # [s] exact distances of lines to moving parts
AX = {"X": 0, "Y": 1, "Z": 2}


def _f(*a, **k):
    from .inspector import _finding
    return _finding(*a, **k)


def joints(step):
    try:
        with open(core.side_base(step) + ".motion.json", encoding="utf-8") as fh:
            return json.load(fh).get("joints", [])
    except (OSError, ValueError):
        return []


def _kind(c):
    m = c.get("motion")
    if isinstance(m, dict):
        m = m.get("type")
    return m or ""


def _hit(note):
    """What stopped the motion, from cad4ai motion's note ("until it hits X", "(hits X)", "(stops: X / Y)")."""
    m = re.search(r"until it hits ([^,()]+)|\(hits ([^)]+)\)|stops: ([^)]+)\)", note or "")
    if not m:
        return []
    return [x.strip() for x in next(g for g in m.groups() if g).split(" / ") if x.strip() not in ("", "-")]


def blocked(step, f, contracts):
    S = f["solids"]
    out = []
    for j in joints(step):
        if j.get("type") not in ("revolute", "prismatic") or not j.get("parts"):
            continue
        own = {S[p]["owner"] for p in j["parts"] if p in S} or {j["name"]}
        main = j["name"] if j["name"] in contracts else next(iter(own))
        c = contracts.get(main, {})
        kind = _kind(c)
        rng = float(j.get("max", 0)) - float(j.get("min", 0))
        if j["type"] == "revolute":
            if kind not in ("hinge", "door", "lid", "lever", "flap") and "opens" not in c:
                continue    # knobs and wheels turn freely; levers are judged only when the contract asks
            need = float(c.get("opens", HINGE_OPENS))
            unit = "deg"
        else:
            if kind not in ("slide", "drawer", "rail", "slider") and "stroke" not in c:
                continue    # buttons press a little on purpose
            bbs = [S[p]["bbox"] for p in j["parts"] if p in S]
            if not bbs:
                continue
            ax = [abs(x) for x in j.get("axis", [1, 0, 0])]
            k = max(range(3), key=lambda i: ax[i])
            length = max(b[1][k] for b in bbs) - min(b[0][k] for b in bbs)
            st = c.get("stroke", SLIDE_SHARE)
            need = float(st) * length if float(st) <= 1.0 else float(st)
            unit = "mm"
        if "time budget" in (j.get("note") or ""):
            continue    # not measured: motion reports it itself
        if rng + 1e-6 >= need - (1.0 if unit == "deg" else 0.5):
            continue
        hits = []
        for h in _hit(j.get("note")):
            o = next((S[n]["owner"] for n in S if n == h or S[n]["owner"] == h), h)
            if o not in hits and o not in own:
                hits.append(o)
        spec = c.get("motion") if isinstance(c.get("motion"), dict) else {}
        asked = any(k in c for k in ("opens", "stroke"))     # the contract or its kind asks a range
        if not asked and ("range" in spec or not hits):
            continue    # the designer gave the range (an adjuster, a sled between its stops), or nothing stopped it
        hit_owner = " / ".join(hits)
        parts = [main] + hits
        out.append(_f("motion_blocked", "D", 2,
                      f"{main} {'opens' if unit == 'deg' else 'travels'} only {rng:.0f} {unit} of the {need:.0f} "
                      f"{unit} it needs" + (f": it hits {hit_owner}" if hit_owner else ""), parts,
                      "a door, lid, drawer or carriage that cannot open or travel its range cannot be used",
                      f"move {hit_owner or 'the obstacle'} out of its way, or change the motion (parts.json "
                      f"\"{'opens' if unit == 'deg' else 'stroke'}\" if a shorter range is meant)", j.get("origin"),
                      0.85))
    return out


def _moved(shape, j, v):
    import cadquery as cq
    sh = cq.Shape.cast(shape)
    o, a = j.get("origin", [0, 0, 0]), j.get("axis", [0, 0, 1])
    if j["type"] == "prismatic":
        return sh.translate(cq.Vector(*[a[i] * v for i in range(3)])).wrapped
    return sh.rotate(cq.Vector(*o), cq.Vector(*[o[i] + a[i] for i in range(3)]), v).wrapped


def _fastener_name(o):
    return bool(core.FASTENER.search(o or "") and core.METRIC.search(o or ""))


def _rot(p, o, a, deg):
    """Point p rotated about the axis through o along unit a (Rodrigues)."""
    t = math.radians(deg)
    v = [p[i] - o[i] for i in range(3)]
    c, s = math.cos(t), math.sin(t)
    d = sum(a[i] * v[i] for i in range(3))
    x = [a[1] * v[2] - a[2] * v[1], a[2] * v[0] - a[0] * v[2], a[0] * v[1] - a[1] * v[0]]
    return [o[i] + v[i] * c + x[i] * s + a[i] * d * (1 - c) for i in range(3)]


def _envelope(bbs, j, vals):
    """The box swept by the moving boxes over the sampled joint values."""
    corners = [(x, y, z) for b in bbs for x in (b[0][0], b[1][0]) for y in (b[0][1], b[1][1])
               for z in (b[0][2], b[1][2])]
    o, a = j.get("origin", [0, 0, 0]), j.get("axis", [0, 0, 1])
    n = math.sqrt(sum(x * x for x in a)) or 1.0
    a = [x / n for x in a]
    pts = []
    for v in vals:
        if j["type"] == "prismatic":
            pts += [[c[i] + a[i] * v for i in range(3)] for c in corners]
        else:
            pts += [_rot(c, o, a, v) for c in corners]
    return [min(p[k] for p in pts) for k in range(3)] + [max(p[k] for p in pts) for k in range(3)]


def across(step, f, model=None, contracts=None):
    """Lines within CLEAR mm of a moving part at any point of its travel."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    S = f["solids"]
    js = [j for j in joints(step) if j.get("type") in ("revolute", "prismatic") and j.get("parts")]
    if not js:
        return []
    # lines: what RUNS (cables, hoses, a pipe or rod that carries a medium or is declared a path) - not frame tubes
    # and screws (slender too; a moving part that hits them is motion_blocked)
    contracts = contracts or {}

    def is_line(s):
        c = contracts.get(s["owner"], {})
        if (s.get("info") or {}).get("type") == "fastener" or _fastener_name(s["owner"]):
            return False
        return honest.material_class(s) != "rigid" or c.get("role") == "path" or bool(c.get("medium")) \
            or bool((s.get("info") or {}).get("medium"))
    lines = [n for n, s in S.items() if is_line(s)]
    if not lines:
        return []
    deadline, timed_out = time.time() + BUDGET, [False]
    model = model or {i.name: i for i in core.load(step)}
    touch = {}
    for e in f["edges"]:
        if e["kind"] in ("touch", "overlap"):
            touch.setdefault(e["a"], set()).add(e["b"])
            touch.setdefault(e["b"], set()).add(e["a"])
    out = []
    for j in js:
        movers = [p for p in j["parts"] if p in model]
        if not movers:
            continue
        lo, hi = float(j.get("min", 0)), float(j.get("max", 0))
        if hi - lo <= 1e-6:
            continue
        n = 12 if j["type"] == "prismatic" else max(6, int((hi - lo) / 10))
        vals = [lo + (hi - lo) * i / n for i in range(n + 1)]
        bbs = [S[p]["bbox"] for p in movers if p in S]
        env = _envelope(bbs, j, vals)
        mset = set(movers)
        moved = {}
        for ln in lines:
            if ln in mset or touch.get(ln, set()) & mset:
                continue   # moves with it, or attached to it (a cable to a moving part follows it)
            lb = S[ln]["bbox"]
            if any(lb[0][k] > env[k + 3] + CLEAR or lb[1][k] < env[k] - CLEAR for k in range(3)):
                continue   # outside the box the moving part sweeps
            best = None
            for v in vals:
                eb = _envelope([S[p]["bbox"] for p in movers if p in S], j, [v])
                if any(lb[0][k] > eb[k + 3] + CLEAR or lb[1][k] < eb[k] - CLEAR for k in range(3)):
                    continue   # this position's box is clear of the line: no exact distance needed
                for p in movers:
                    pb = _envelope([S[p]["bbox"]], j, [v]) if p in S else None
                    if pb and any(lb[0][k] > pb[k + 3] + CLEAR or lb[1][k] < pb[k] - CLEAR for k in range(3)):
                        continue   # this moving solid's box is clear of the line here
                    if time.time() > deadline:
                        timed_out[0] = True
                        break
                    key = (p, v)
                    if key not in moved:
                        moved[key] = _moved(model[p].shape, j, v)
                    d = BRepExtrema_DistShapeShape(moved[key], model[ln].shape)
                    if d.IsDone() and (best is None or d.Value() < best[0]):
                        best = (d.Value(), v)
            if best and best[0] < CLEAR:
                unit = "mm" if j["type"] == "prismatic" else "deg"
                out.append(_f("path_across_motion", "F", 2,
                              f"{S[ln]['owner']} lies in the travel of {j['name']}: {best[0]:.1f} mm from it at "
                              f"{best[1]:.0f} {unit}", [S[ln]["owner"], j["name"]],
                              "a line in the way of a moving part is crushed, cut or stops the motion",
                              f"route {S[ln]['owner']} outside the travel of {j['name']} (>= {CLEAR:.0f} mm), or "
                              "attach it to the moving part with a slack loop / drag chain", S[ln]["com"], 0.8))
    if timed_out[0]:
        out.append(_f("check_failed", "Z", 1, f"lines in the travel of moving parts: not finished in {BUDGET:.0f} s",
                      [], "a check that did not finish proves nothing about the rest",
                      "raise use.BUDGET (CAD4AI_ACROSS_BUDGET) or check the lines near moving parts by hand", None,
                      1.0))
    return out


def _sign_axis(side):
    s = str(side).strip().upper()
    sign = -1 if s.startswith("-") else 1
    return sign, AX[s[-1]]


def service(step, f, contracts, model=None):
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from .honest import _box
    S = f["solids"]
    out = []
    for o, c in contracts.items():
        sv = c.get("service")
        if not isinstance(sv, dict) or "side" not in sv:
            continue
        bbs = [s["bbox"] for s in S.values() if s["owner"] == o]
        if not bbs:
            continue
        lo = [min(b[0][k] for b in bbs) for k in range(3)]
        hi = [max(b[1][k] for b in bbs) for k in range(3)]
        sign, k = _sign_axis(sv["side"])
        depth = float(sv.get("depth", 600))
        w = float(sv.get("width", 0)) / 2
        box = [lo[i] - w for i in range(3)] + [hi[i] + w for i in range(3)]
        if sign < 0:
            box[k], box[k + 3] = lo[k] - depth, lo[k] - 0.5
        else:
            box[k], box[k + 3] = hi[k] + 0.5, hi[k] + depth
        model = model or {i.name: i for i in core.load(step)}
        bx = None
        hits = set()
        for n, s in S.items():
            if s["owner"] == o or n not in model:
                continue
            b = s["bbox"]
            if all(b[0][i] < box[i + 3] and box[i] < b[1][i] for i in range(3)):
                bx = bx or _box(box)
                d = BRepExtrema_DistShapeShape(model[n].shape, bx)
                if d.IsDone() and (d.Value() <= 1e-3 or d.InnerSolution()):
                    hits.add(s["owner"])
        if hits:
            out.append(_f("service_blocked", "D", 2,
                          f"the free space {depth:.0f} mm in front of {o} ({sv['side']}) holds "
                          f"{', '.join(sorted(hits)[:3])}", [o] + sorted(hits)[:3],
                          "a control, a hatch or a part to be replaced needs free space in front of it",
                          f"move {sorted(hits)[0]} out of the {depth:.0f} mm in front of {o}",
                          core.r([(box[i] + box[i + 3]) / 2 for i in range(3)], 1), 0.85))
    return out
