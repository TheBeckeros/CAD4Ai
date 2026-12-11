"""Trade rules as data (plan part contracts, P7 / T9). The engine knows only measures; the values and what they apply
to come from parts.json (top-level "rules") and from named rule sets (top-level "rulesets": ["railing"], data in
library.RULESETS).

A rule selects parts by name ("parts" / "a" / "b": a name, prefix or glob) or by contract kind ("kind" / "a_kind" /
"b_kind"):
    {"rule": "max_gap",  "parts": "BALUSTER*", "max": 110}   clear gap between neighbours of a row <= max
    {"rule": "min_gap",  "parts": "...",       "min": 50}     ... >= min
    {"rule": "min_dist", "a": "HOB", "b": "HOOD", "min": 650} shortest distance between the two sets >= min
    {"rule": "max_dist", "a": ..., "b": ..., "max": ...}      ... <= max
    {"rule": "height",   "parts": ..., "min": 900, "max": 1100, "at": "top|bottom"}  above the lowest point
Every rule may carry "source" (the standard or the maker's instruction it comes from); it is quoted in the finding.
"""
from .. import core
from .contract import match
from .library import RULESETS


def _f(*a, **k):
    from .inspector import _finding
    return _finding(*a, **k)


def rules_of(top):
    out = list(top.get("rules") or [])
    for name in top.get("rulesets") or []:
        out += RULESETS.get(name, [{"rule": "_unknown", "name": name}])
    return out


def _select(contracts, pat=None, kind=None):
    return sorted(o for o, c in contracts.items()
                  if (pat and match(o, pat)) or (kind and str(c.get("kind", "")).lower() == str(kind).lower()))


def _bb(f, owners):
    bbs = [s["bbox"] for s in f["solids"].values() if s["owner"] in owners]
    return [min(b[0][k] for b in bbs) for k in range(3)] + [max(b[1][k] for b in bbs) for k in range(3)]


def check(step, f, contracts, top, model=None):
    out = []
    S = f["solids"]
    for r in rules_of(top):
        kind = r.get("rule")
        src = f" ({r['source']})" if r.get("source") else ""
        if kind == "_unknown":
            out.append(_f("rule_broken", "G", 1, f"rule set '{r['name']}' is not in the library", [],
                          "a named rule set must exist", f"known: {', '.join(sorted(RULESETS))}", None, 0.9))
            continue
        if kind in ("max_gap", "min_gap"):
            mem = _select(contracts, r.get("parts"), r.get("kind"))
            if len(mem) < 2:
                continue
            boxes = {o: _bb(f, {o}) for o in mem}
            cs = {o: [(b[k] + b[k + 3]) / 2 for k in range(3)] for o, b in boxes.items()}
            if r.get("axis"):
                k = "XYZ".index(r["axis"].upper()[-1])
            else:
                k = max(range(3), key=lambda i: max(c[i] for c in cs.values()) - min(c[i] for c in cs.values()))
            row = sorted(mem, key=lambda o: cs[o][k])
            gaps = [(boxes[b][k] - boxes[a][k + 3], a, b) for a, b in zip(row, row[1:])]
            if kind == "max_gap":
                g, a, b = max(gaps)
                bad = g > float(r["max"]) + 1e-6
                lim = f"<= {r['max']}"
            else:
                g, a, b = min(gaps)
                bad = g < float(r["min"]) - 1e-6
                lim = f">= {r['min']}"
            if bad:
                at = core.r([(boxes[a][i + 3] + boxes[b][i]) / 2 if i == k else cs[a][i] for i in range(3)], 1)
                out.append(_f("rule_broken", "G", 2, f"clear gap {g:.0f} mm between {a} and {b} breaks {kind} "
                              f"{lim} mm{src}", [a, b] + [x for x in row if x not in (a, b)][:4],
                              "a rule of the trade is a requirement, not a taste", f"lay the row out again "
                              f"(cadtools.layout.even) so every gap is {lim} mm", at, 0.9))
        elif kind in ("min_dist", "max_dist"):
            A = _select(contracts, r.get("a"), r.get("a_kind"))
            B = _select(contracts, r.get("b"), r.get("b_kind"))
            if not A or not B:
                continue
            from OCP.BRepExtrema import BRepExtrema_DistShapeShape
            model = model or {i.name: i for i in core.load(step)}
            best = None
            for na, sa in S.items():
                if sa["owner"] not in A or na not in model:
                    continue
                for nb, sb in S.items():
                    if sb["owner"] not in B or nb not in model:
                        continue
                    d = BRepExtrema_DistShapeShape(model[na].shape, model[nb].shape)
                    if d.IsDone() and (best is None or d.Value() < best[0]):
                        best = (d.Value(), sa["owner"], sb["owner"])
            if not best:
                continue
            d, a, b = best
            bad = d < float(r["min"]) - 1e-6 if kind == "min_dist" else d > float(r["max"]) + 1e-6
            if bad:
                lim = f">= {r['min']}" if kind == "min_dist" else f"<= {r['max']}"
                out.append(_f("rule_broken", "G", 2, f"{a} and {b} are {d:.0f} mm apart, the rule asks {lim} mm{src}",
                              [a, b], "a rule of the trade is a requirement, not a taste",
                              f"move {b} so the distance is {lim} mm", None, 0.9))
        elif kind == "height":
            mem = _select(contracts, r.get("parts"), r.get("kind"))
            if not mem:
                continue
            low = min(s["bbox"][0][2] for s in S.values())
            for o in mem:
                b = _bb(f, {o})
                h = (b[5] if r.get("at", "top") == "top" else b[2]) - low
                if ("min" in r and h < float(r["min"]) - 1e-6) or ("max" in r and h > float(r["max"]) + 1e-6):
                    out.append(_f("rule_broken", "G", 2, f"{o} {r.get('at', 'top')} is {h:.0f} mm high, the rule "
                                  f"asks {r.get('min', '-')}..{r.get('max', '-')} mm{src}", [o],
                                  "a rule of the trade is a requirement, not a taste", f"move {o}", None, 0.9))
    return out
