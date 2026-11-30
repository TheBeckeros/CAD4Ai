"""Why does a check complain after this change? Links what the person (or Claude) edited to what was reported:

    cause: X_POS 500 -> 650; 647 parts changed (moved [140.0, 0.0, 0.0] x647)
    COLLISION G_BEAM x FOO: G_BEAM moved [140, 0, 0], FOO did not change -> look at the change of G_BEAM

It uses what is known without a dependency graph: the parameters of the script (before / now), the parts whose size
or position really changed (digest of the previous check vs now), and which side of a reported pair is among them.
"""
import os


def params_of(step):
    """{name: value} of the script's UPPER_CASE parameters (None when there is no script)."""
    try:
        from . import params, report
        sc = report._script_for(step)
        return {p["name"]: p["value"] for p in params.parse_params(sc)} if sc and os.path.isfile(sc) else None
    except Exception:  # noqa: BLE001 - an explanation must never break the report
        return None


def changed_parts(old, new, tol=0.01):
    """{part: description} of the parts that are new, resized or moved between two digests."""
    o = {p["name"]: p for p in old["parts"]}
    out = {}
    for p in new["parts"]:
        a = o.get(p["name"])
        if a is None:
            out[p["name"]] = "new"
            continue
        if any(abs(x - y) > tol for x, y in zip(a["size"], p["size"])):
            out[p["name"]] = f"resized {a['size']} -> {p['size']}"
        else:
            mv = [round(y - x, 2) for x, y in zip(a["min"], p["min"])]
            if any(abs(x) > tol for x in mv):
                out[p["name"]] = f"moved {mv}"
    return out


def _params_line(before, now):
    if not before or not now:
        return None
    ch = [f"{k} {before[k]:g} -> {now[k]:g}" if isinstance(now[k], (int, float)) and isinstance(before[k], (int, float))
          else f"{k} {before[k]} -> {now[k]}" for k in now if k in before and before[k] != now[k]]
    return ", ".join(ch[:6]) + (f" (+{len(ch) - 6} more)" if len(ch) > 6 else "") if ch else None


def lines(prev, new, step, coll, short_max=5):
    """Explanation lines for the reported collisions / short screws (empty when there is nothing to explain)."""
    try:
        if not prev or not new:
            return []
        bad = [(x["a"], x["b"], f"COLLISION {x['a']} x {x['b']}") for x in coll.get("collisions", [])] + \
              [(x["screw"], x["part"], f"SHORT SCREW {x['screw']} in {x['part']}") for x in coll.get("short_engagement", [])]
        if not bad:
            return []
        ch = changed_parts(prev, new)
        out = []
        pl = _params_line(prev.get("params"), new.get("params"))
        kinds = {}
        for d in ch.values():
            kinds[d] = kinds.get(d, 0) + 1
        top = ", ".join(f"{d} x{n}" for d, n in sorted(kinds.items(), key=lambda kv: -kv[1])[:3])
        out.append("  cause: " + (f"parameters {pl}; " if pl else "") +
                   (f"{len(ch)} parts changed ({top})" if ch else "no part changed since the previous check"))
        shown = 0
        for a, b, label in bad:
            if shown >= short_max:
                break
            ca, cb = ch.get(a), ch.get(b)
            if ca and cb:
                why = f"both changed ({a}: {ca}; {b}: {cb})"
            elif ca or cb:
                who, what, other = (a, ca, b) if ca else (b, cb, a)
                why = f"{who} {what}, {other} did not change -> look at the change of {who}"
            else:
                why = "neither part changed: the problem was there before this change"
            out.append(f"  {label}: {why}")
            shown += 1
        return out
    except Exception:  # noqa: BLE001
        return []
