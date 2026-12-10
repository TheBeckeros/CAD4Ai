"""Expectations: what a professional expects of a unit, written by the explainer agent with a small fixed set of
predicates, measured here by the PC (docs/senior/README.md). Arguments are part names / fnmatch patterns,
"role:<role>" (parts of the unit with that role in parts.json) or "unit" (all its parts). Numbers in mm.

touches(a,b)          every part of a touches some part of b
held(a)               every part of a has a path of contacts to the anchor
gap(a,b,min,max)      the smallest distance between a and b lies in [min, max]
height(a,ref,min,max) the bottom of a above the top of ref (ref omitted: above the anchor's top)
count(a,n)            n parts match a
spacing(a,max)        neighbouring parts of a are at most max apart (centre to centre)
connected(a,b)        a line of contacts through line parts (rods, tubes, fittings) joins a and b
clearance(a,axis,min) free space of min mm in front of a along axis (+X -X +Y -Y +Z -Z)
inside(a,b)           a lies within the box of b
slope(a,min)          every sloped member of a falls at least min (0.02 = 2 %)

evaluate(step, f, anchors) -> findings: expectation_failed (E), expectation_unresolved (note), unexplained (G).
Library ~/.CAD4Ai/library/expectations/<type>.json keeps the expectations of a unit type for the next design.
"""
import builtins
import fnmatch
import json
import math
import os
import re

from .. import core
from . import graph, understand

PRED = {}
min_, max_ = builtins.min, builtins.max   # the predicates take arguments named min / max


def _pred(fn):
    PRED[fn.__name__] = fn
    return fn


class Ctx:
    def __init__(self, step, f, anchors, unit_parts, info):
        self.step, self.f, self.anchors, self.unit, self.info = step, f, anchors, set(unit_parts), info
        self.S = f["solids"]
        self.adj = graph.adjacency(f)
        self._model = None
        self._held = None

    def model(self):
        if self._model is None:
            self._model = {i.name: i for i in core.load(self.step)}
        return self._model

    def solids(self, arg):
        """Solid names of an argument; empty set when nothing matches."""
        if arg is None:
            return set()
        if isinstance(arg, list):
            return set().union(*[self.solids(a) for a in arg]) if arg else set()
        a = str(arg)
        if a == "unit":
            owners = self.unit
        elif a.startswith("role:"):
            r = a[5:]
            owners = {o for o in self.unit if (self.info.get(o) or {}).get("role") == r}
        else:
            allo = {s["owner"] for s in self.S.values()}
            owners = {o for o in allo if o == a or fnmatch.fnmatchcase(o, a)}
        return {n for n, s in self.S.items() if s["owner"] in owners}

    def owners(self, sols):
        return sorted({self.S[n]["owner"] for n in sols})

    def held(self):
        if self._held is None:
            h, st = set(self.anchors), list(self.anchors)
            while st:
                x = st.pop()
                for y in self.adj.get(x, ()):
                    if y not in h:
                        h.add(y)
                        st.append(y)
            self._held = h
        return self._held

    def dist(self, A, B):
        best = None
        for e in self.f["edges"]:
            if (e["a"] in A and e["b"] in B) or (e["a"] in B and e["b"] in A):
                d = 0.0 if e["kind"] in ("touch", "overlap") else e["dist"]
                best = d if best is None else min(best, d)
        if best is not None:
            return best
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        m = self.model()
        for a in A:
            for b in B:
                d = BRepExtrema_DistShapeShape(m[a].shape, m[b].shape)
                if d.IsDone():
                    best = d.Value() if best is None else min(best, d.Value())
        return best


def _box(ctx, sols):
    bbs = [ctx.S[n]["bbox"] for n in sols]
    return ([min(b[0][i] for b in bbs) for i in range(3)], [max(b[1][i] for b in bbs) for i in range(3)])


@_pred
def touches(ctx, a, b):
    A, B = ctx.solids(a), ctx.solids(b)
    by = {}
    for n in A:
        by.setdefault(ctx.S[n]["owner"], set()).add(n)
    bad = [o for o, sols in by.items() if not any(y in B for x in sols for y in ctx.adj.get(x, ()))]
    return not bad, f"{len(bad)} of {len(by)} do not touch {b}: {', '.join(bad[:5])}" if bad else "all touch"


@_pred
def held(ctx, a):
    A = ctx.solids(a)
    bad = ctx.owners(A - ctx.held())
    return not bad, f"not held: {', '.join(bad[:6])}" if bad else "all held"


@_pred
def gap(ctx, a, b, min=0.0, max=1e9):  # noqa: A002
    d = ctx.dist(ctx.solids(a), ctx.solids(b))
    if d is None:
        return None, "distance not measurable"
    return min - 1e-6 <= d <= max + 1e-6, f"gap {d:.1f} mm (expected {min}..{max})"


@_pred
def height(ctx, a, ref=None, min=-1e9, max=1e9, end="bottom"):  # noqa: A002
    up = ctx.f.get("up") or [0, 0, 1]
    A = ctx.solids(a)
    R = ctx.solids(ref) if ref else set(ctx.anchors)
    lo_a = [graph.span(ctx.S[n]["bbox"], up) for n in A]
    z = min_(x[0] for x in lo_a) if end == "bottom" else max_(x[1] for x in lo_a)
    zr = max_(graph.span(ctx.S[n]["bbox"], up)[1] for n in R)
    h = z - zr
    return min - 1e-6 <= h <= max + 1e-6, f"{end} of {a} at {h:.0f} mm above {ref or 'the anchor'} (expected {min}..{max})"


@_pred
def count(ctx, a, n):
    k = len(ctx.owners(ctx.solids(a)))
    return k == int(n), f"{k} parts (expected {n})"


@_pred
def spacing(ctx, a, max):  # noqa: A002
    A = ctx.solids(a)
    cs = sorted({tuple(ctx.S[n]["com"]) for n in A})
    if len(cs) < 2:
        return None, "fewer than 2 parts"
    k = max_(range(3), key=lambda i: max_(c[i] for c in cs) - min_(c[i] for c in cs))
    xs = sorted(c[k] for c in cs)
    g = max_(b - a_ for a_, b in zip(xs, xs[1:]))
    return g <= max + 1e-6, f"largest spacing {g:.0f} mm (max {max})"


@_pred
def connected(ctx, a, b):
    A, B = ctx.solids(a), ctx.solids(b)
    ok_nodes = {n for n, s in ctx.S.items() if s["class"] in ("rod", "tube", "complex")} | A | B
    seen, st = set(A), list(A)
    while st:
        x = st.pop()
        if x in B:
            return True, "connected"
        for y in ctx.adj.get(x, ()):
            if y in ok_nodes and y not in seen:
                seen.add(y)
                st.append(y)
    return False, f"no line of contacts from {a} to {b}"


@_pred
def clearance(ctx, a, axis, min):  # noqa: A002
    A = ctx.solids(a)
    lo, hi = _box(ctx, A)
    k = "XYZ".index(axis[-1].upper())
    sgn = -1 if axis.startswith("-") else 1
    reg = list(lo) + list(hi)
    if sgn > 0:
        reg[k], reg[k + 3] = hi[k] + 0.5, hi[k] + min
    else:
        reg[k], reg[k + 3] = lo[k] - min, lo[k] - 0.5
    hits = [n for n, s in ctx.S.items() if n not in A and all(s["bbox"][0][i] < reg[i + 3] and reg[i] < s["bbox"][1][i]
                                                                for i in range(3))]
    if hits:
        from .checks import _box as mk
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        m, box, real = ctx.model(), mk(reg), []
        for n in hits:
            d = BRepExtrema_DistShapeShape(m[n].shape, box)
            if d.IsDone() and (d.Value() <= 1e-3 or d.InnerSolution()):
                real.append(ctx.S[n]["owner"])
        hits = sorted(set(real))
    return not hits, f"{axis} {min} mm in front of {a} blocked by {', '.join(hits[:5])}" if hits else "free"


@_pred
def inside(ctx, a, b):
    la, ha = _box(ctx, ctx.solids(a))
    lb, hb = _box(ctx, ctx.solids(b))
    ok = all(la[i] >= lb[i] - 0.5 and ha[i] <= hb[i] + 0.5 for i in range(3))
    return ok, "inside" if ok else f"{a} reaches outside {b}"


@_pred
def slope(ctx, a, min):  # noqa: A002
    up = ctx.f.get("up") or [0, 0, 1]
    bad = []
    for n in ctx.solids(a):
        s = ctx.S[n]
        lo, hi = graph.span(s["bbox"], up)
        size = [s["bbox"][1][i] - s["bbox"][0][i] for i in range(3)]
        dz = hi - lo - min_(size)   # minus the section: the fall over the run
        run = math.sqrt(max_(0.0, sum(v * v for v in size) - (hi - lo) ** 2))
        if run > 3 * (hi - lo) and run > 0:
            sl = max_(0.0, dz) / run
            if sl < min:
                bad.append(f"{s['owner']} {sl * 100:.1f} %")
    return not bad, f"too flat: {', '.join(bad[:5])}" if bad else "falls enough"


def check(ctx, e):
    name = e.get("pred", "")
    m = re.match(r"^\s*(\w+)", name)
    fn = PRED.get(m.group(1) if m else name)
    if not fn:
        return None, f"unknown predicate {name}"
    import inspect as _insp
    args = dict(e.get("args") or {})
    if str(args.get("unit", "")).strip().lower() in ("%", "percent", "pct"):
        args = {k: (v / 100 if k in ("min", "max") and isinstance(v, (int, float)) else v) for k, v in args.items()}
    known = set(_insp.signature(fn).parameters) - {"ctx"}
    args = {k: v for k, v in args.items() if k in known}   # agents add words of their own (unit, note): ignored
    for k in list(args):
        if k in ("a", "b", "ref") and args[k] is not None and not ctx.solids(args[k]):
            return None, f"{k}={args[k]} matches no part"
    try:
        return fn(ctx, **args)
    except TypeError as ex:
        return None, f"bad arguments: {ex}"


def evaluate(step, f, anchors):
    from .inspector import _finding
    from . import life  # noqa: F401  (registers walk / reach / opens / disassemble)
    und = understand.load(step)
    st = understand.structure(step, f)
    info = core.parts_info(step)
    allp = sorted({s["owner"] for s in f["solids"].values()})
    whole = {"parts": allp, "bbox": [[min_(u["bbox"][0][i] for u in st["units"].values()) for i in range(3)],
                                     [max_(u["bbox"][1][i] for u in st["units"].values()) for i in range(3)]]
             if st["units"] else [[0, 0, 0], [0, 0, 0]]}
    out = []
    for uk, c in (und.get("units") or {}).items():
        u = whole if uk == "_life" else st["units"].get(uk)
        if not u:
            continue
        ctx = Ctx(step, f, anchors, u["parts"], info)
        exps = c.get("expectations") or library_get(c.get("type"))
        conf = float(c.get("confidence") or 0.6)
        for e in exps:
            ok, msg = check(ctx, e)
            if ok is False:
                out.append(_finding("expectation_failed", "E", 2, f"{uk} ({c.get('what', '?')}): {e.get('text', e.get('pred'))}"
                                    f" - {msg}", u["parts"][:12], "what a professional expects of this kind of unit",
                                    "change the design so the expectation holds, or correct the understanding",
                                    u["bbox"][0], round(0.9 * conf, 2)))
            elif ok is None:
                out.append(_finding("expectation_unresolved", "E", 1, f"{uk}: cannot check '{e.get('text', e.get('pred'))}'"
                                    f" - {msg}", u["parts"][:6], "an expectation the numbers could not decide",
                                    "fix the predicate's arguments in the understanding", u["bbox"][0], 0.3))
        for x in c.get("unexplained") or []:
            out.append(_finding("unexplained", "G", 2, f"{uk}: {x.get('why_odd', 'cannot say why it is there')}",
                                [p for p in x.get("parts", []) if p] or u["parts"][:3],
                                "every part, contact, gap and hole must have a reason; an unexplained one is a fault",
                                "remove it, or make its purpose visible (and say it)", u["bbox"][0], round(0.8 * conf, 2)))
    return out


# ---------------------------------------------------------------- library of unit types

def _libdir():
    return os.path.join(core.APP_HOME, "library", "expectations")


def library_get(typ):
    if not typ:
        return []
    p = os.path.join(_libdir(), re.sub(r"[^a-z0-9]+", "_", typ.lower()) + ".json")
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh).get("expectations", [])
    except (OSError, ValueError):
        return []


def library_save(step):
    """Store the expectations of every explained unit type whose arguments use roles / 'unit' (portable)."""
    und = understand.load(step)
    os.makedirs(_libdir(), exist_ok=True)
    n = 0
    for uk, c in (und.get("units") or {}).items():
        typ = c.get("type")
        port = [e for e in c.get("expectations") or []
                if all(str(v).startswith(("role:", "unit")) or not isinstance(v, str) or k not in ("a", "b", "ref")
                       for k, v in (e.get("args") or {}).items())]
        if not typ or not port:
            continue
        p = os.path.join(_libdir(), re.sub(r"[^a-z0-9]+", "_", typ.lower()) + ".json")
        old = {"type": typ, "expectations": []}
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                old = json.load(fh)
        known = {json.dumps(e, sort_keys=True) for e in old["expectations"]}
        old["expectations"] += [e for e in port if json.dumps(e, sort_keys=True) not in known]
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(old, fh, ensure_ascii=False, indent=1)
        n += 1
    return {"ok": True, "types_saved": n, "folder": _libdir()}
