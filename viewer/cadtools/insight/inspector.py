"""The inspector: reads the facts graph (graph.py), the intent and the build record, and reports faults grouped by
cause. It knows physics and geometry only; it never matches part names of a trade.

run(step, level) -> {"ok", "level", "findings", "counts", "seconds"}
    level 0: after every export (hook): contacts only (the pairs the collision check has), one line out
    level 1: + gaps up to graph.NEAR (nearest gap of every island: the likely fix)
A finding: {"id", "family", "kind", "severity" 3 falls / does not work, 2 fault, 1 note, "confidence", "cause",
            "parts", "at", "why", "fix", "origin", "count"}
report(step, res) writes <model>.inspect.json and <model>.inspect.md; text(res) is the one line for the hook.
"""
import json
import os
import re
import time
from collections import Counter

from .. import core
from . import graph, intent as intent_mod, record

SEV = {3: "FALLS / FAILS", 2: "FAULT", 1: "NOTE"}


def _finding(kind, family, severity, cause, parts, why, fix, at=None, confidence=0.9, origin=None):
    return {"id": "", "family": family, "kind": kind, "severity": severity, "confidence": confidence, "cause": cause,
            "parts": sorted(parts), "at": at, "why": why, "fix": fix, "origin": origin, "count": 1}


def _centre(f, names):
    bbs = [f["solids"][n]["bbox"] for n in names if n in f["solids"]]
    if not bbs:
        return None
    lo = [min(b[0][k] for b in bbs) for k in range(3)]
    hi = [max(b[1][k] for b in bbs) for k in range(3)]
    return core.r([(lo[k] + hi[k]) / 2 for k in range(3)], 1)


def _owners(f, names):
    return sorted({f["solids"][n]["owner"] for n in names if n in f["solids"]})


def _motion(step):
    """{joint name: set of part (owner) names}, free parts."""
    try:
        with open(core.side_base(step) + ".motion.json", encoding="utf-8") as fh:
            mj = json.load(fh)
    except (OSError, ValueError):
        return {}, set()
    joints, free = {}, set()
    for j in mj.get("joints", []):
        ps = {p.split("#")[0] for p in j.get("parts", [])}
        if j.get("type") == "free":
            free |= ps
        else:
            joints[j["name"]] = ps
    return joints, free


def islands(f, anchors, joints=None, free=None, origin=None):
    """Groups of solids with no path of contacts to an anchor. A moving group held only by its declared joint
    (no hinge / rail touches it) is a note, not an island."""
    joints, free, origin = joints or {}, free or set(), origin or {}
    adj = graph.adjacency(f)
    by_owner = {}
    for n, s in f["solids"].items():
        by_owner.setdefault(s["owner"], set()).add(n)
    # a declared joint holds its group: virtual node tied to the anchor side
    held = set(anchors)
    jnodes = {}
    for jn, parts in joints.items():
        sols = set().union(*[by_owner.get(p, set()) for p in parts]) if parts else set()
        if sols:
            jnodes[jn] = sols
    stack = list(held)
    for sols in jnodes.values():
        for s in sols:
            if s not in held:
                held.add(s)
                stack.append(s)
    while stack:
        x = stack.pop()
        for y in adj.get(x, ()):
            if y not in held:
                held.add(y)
                stack.append(y)
    out = []
    loose = {n for n, s in f["solids"].items() if n not in held and s["owner"] not in free}
    near = [e for e in f["edges"] if e["kind"] == "near"]
    for comp in graph.components(loose, adj):
        gaps = [e for e in near if (e["a"] in comp) != (e["b"] in comp) and (e["a"] in held or e["b"] in held)]
        fix = "add a support, a fastener or a contact to what holds the design"
        if gaps:
            g = min(gaps, key=lambda e: e["dist"])
            mine, other = (g["a"], g["b"]) if g["a"] in comp else (g["b"], g["a"])
            fix = f"{mine} is {g['dist']:.1f} mm from {other}: close the gap, or {fix}"
        owners = _owners(f, comp)
        cause = (f"{len(owners)} part(s) touch only each other, nothing connects them to the anchor"
                 if len(owners) > 1 else f"{owners[0]} touches nothing that is held")
        out.append(_finding("island", "A", 3, cause, owners,
                            "every part needs a path of contacts (or a joint) to what holds the design in use",
                            fix, _centre(f, comp), 0.9, origin.get(owners[0])))
    # joints whose group touches nothing outside itself: held by the declared joint alone (no hinge, no rail)
    for jn, sols in jnodes.items():
        if not any(y not in sols for x in sols for y in adj.get(x, ())):
            out.append(_finding("joint_no_hardware", "B", 1, f"joint {jn}: the moving group touches nothing outside it",
                                _owners(f, sols), "a hinge / rail / pin should connect the moving part to its holder",
                                "model the hinge, rail or pin, or accept it as simplified", _centre(f, sols), 0.7,
                                origin.get(jn)))
    return out


def pieces_declared(decl, n):
    """Does a parts.json "pieces" declare n solids? An int, a list of allowed counts, or {variant label: count}
    (variants share one parts.json, so one part may have 2 solids in one variant and 3 in another)."""
    if isinstance(decl, dict):
        return n in decl.values()
    if isinstance(decl, (list, tuple)):
        return n in decl
    return decl == n


def fragments(f, info, found):
    """Parts made of several solids. Declared ("pieces": n | [n, m] | {variant: n} in parts.json) = fine; else a note;
    a piece that is an island turns the island into split_island (a part cut in two, one piece left hanging)."""
    by_owner = {}
    for n, s in f["solids"].items():
        by_owner.setdefault(s["owner"], []).append(n)
    isl = {p: x for x in found if x["kind"] == "island" for p in x["parts"]}
    out = []
    for o, sols in by_owner.items():
        if len(sols) < 2 or pieces_declared((info.get(o) or {}).get("pieces"), len(sols)):
            continue
        if o in isl:
            x = isl[o]
            x["kind"] = "split_island"
            x["cause"] = f"{o} is {len(sols)} separate solids and a piece of it is held by nothing: " + x["cause"]
            x["fix"] = "do not cut through it (move it off the route, or interrupt it with a trimmer); " + x["fix"]
            continue
        lo = [min(f["solids"][n]["bbox"][0][k] for n in sols) for k in range(3)]
        hi = [max(f["solids"][n]["bbox"][1][k] for n in sols) for k in range(3)]
        slender = graph.shape_class([hi[k] - lo[k] for k in range(3)]) in ("rod", "tube")
        out.append(_finding("split", "A", 2 if slender else 1,
                            f"{o} consists of {len(sols)} separate solids" + (" (a rod / tube: its load path is cut)"
                                                                               if slender else ""), [o],
                            "one part should be one solid unless it is made of pieces on purpose",
                            f'if on purpose, set "pieces": {len(sols)} in parts.json (variants with other counts: '
                            f'a list [{len(sols)}, ..] or {{"<variant>": {len(sols)}}}); else find what cut it apart',
                            _centre(f, sols), 0.7 if slender else 0.6))
    return out


def _box_solid(b):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    return BRepPrimAPI_MakeBox(gp_Pnt(*b[:3]), gp_Pnt(*b[3:])).Shape()


def cut_findings(step, f, rec=None, origin=None):
    """From the build record: a part split by a cut, a load-bearing part weakened, a hole its carrier does not pass."""
    rec = rec if rec is not None else record.read(step)
    origin = origin or rec.get("origin", {})
    out = []
    model = None
    by_owner = {}
    for n, s in f["solids"].items():
        by_owner.setdefault(s["owner"], []).append(n)
    for c in rec.get("cuts", []):
        t = c["target"]
        where = c.get("origin") or origin.get(t)
        loss = (c["vol_before"] - c["vol_after"]) / c["vol_before"] if c["vol_before"] else 0
        if c["solids_after"] > c["solids_before"]:
            cars = sorted({x["carrier"] for x in c["tools"] if x.get("carrier")})
            out.append(_finding("cut_split", "A", 2, f"a cut{' for ' + ', '.join(cars) if cars else ''} splits {t} into "
                                f"{c['solids_after']} solids ({loss:.0%} of its volume removed)", [t],
                                "a cut must not cut a part in two (the pieces touch the route, not a holder)",
                                "move the part off the route, or the route off it, or interrupt the part with a trimmer",
                                None, 0.95, where))
        elif c.get("load_bearing") and loss > graph.LOAD_LOSS:
            out.append(_finding("load_cut", "A", 2, f"load-bearing {t} loses {loss:.0%} of its volume in a cut", [t],
                                "load-bearing parts are not notched for routes", "route around it or add a trimmer",
                                None, 0.8, where))
        sols = by_owner.get(t)
        if not sols:
            continue
        lo = [min(f["solids"][n]["bbox"][0][k] for n in sols) for k in range(3)]
        hi = [max(f["solids"][n]["bbox"][1][k] for n in sols) for k in range(3)]
        ba = c.get("bbox_after")
        if not ba or any(abs((hi[k] - lo[k]) - (ba[k + 3] - ba[k])) > 0.5 for k in range(3)):
            continue   # rotated when placed: hole positions cannot be mapped (rare; skipped, not guessed)
        dv = [lo[k] - ba[k] for k in range(3)]
        for tl in c["tools"]:
            car = tl.get("carrier")
            if not car:
                continue
            tb = tl["bbox"]
            reg = [max(tb[k], ba[k]) + dv[k] for k in range(3)] + [min(tb[k + 3], ba[k + 3]) + dv[k] for k in range(3)]
            if any(reg[k + 3] - reg[k] <= 0 for k in range(3)):
                continue
            csol = by_owner.get(car)
            passes = False
            if csol:
                if model is None:
                    model = {i.name: i for i in core.load(step)}
                from OCP.BRepExtrema import BRepExtrema_DistShapeShape
                box = _box_solid(reg)
                for n in csol:
                    d = BRepExtrema_DistShapeShape(model[n].shape, box)
                    if d.IsDone() and d.Value() <= graph.TOUCH:
                        passes = True
                        break
            if not passes:
                at = core.r([(reg[k] + reg[k + 3]) / 2 for k in range(3)], 1)
                out.append(_finding("hole_no_carrier", "E", 2,
                                    f"hole in {t} cut for {car}, but {car} {'does not pass through it' if csol else 'is not in the model'}",
                                    [t, car], "every hole needs what it was cut for", "remove the cut or route the carrier through it",
                                    at, 0.9, where))
    return out


def _stem(name):
    return re.sub(r"\d+", "#", name)


def _family(parts):
    """What a set of parts has in common by name: the common prefix up to a separator (CABLE_, GUARD_RAIL_),
    else the names with their numbers masked. Names are data here, not rules: no trade word is looked for."""
    owners = sorted(set(parts))
    if not owners:
        return ("",)
    pre = os.path.commonprefix(owners)
    cut = max(pre.rfind(c) for c in "_-. ")
    if len(owners) > 1 and cut >= 2:
        return (pre[:cut + 1],)
    return tuple(sorted({_stem(p) for p in owners}))


def group(findings):
    """Findings of one kind whose parts belong to one family (common name prefix, or names that differ only in
    numbers) are one cause with a count; sorted by severity."""
    g = {}
    for x in findings:
        # same kind, same family of parts and the same cause apart from numbers and names: one cause
        k = (x["kind"], _family(x["parts"]), re.sub(r"[A-Z0-9_*]{3,}|\d+(\.\d+)?", "#", x["cause"]))
        if k in g:
            y = g[k]
            y["count"] += x.get("count", 1)
            y["parts"] = sorted(set(y["parts"]) | set(x["parts"]))
        else:
            g[k] = dict(x)
    out = sorted(g.values(), key=lambda x: (-x["severity"], -x["confidence"], x["kind"], x["parts"][:1]))
    for i, x in enumerate(out, 1):
        x["id"] = f"F{i}"
    return out


def run(step, level=0):
    t0 = time.time()
    it = intent_mod.read(step)
    f = graph.facts(step, near=graph.TOUCH if level <= 0 else graph.NEAR, up=it.get("up"))
    info = core.parts_info(step)
    rec = record.read(step)
    origin = rec.get("origin", {})
    from .. import attach
    from . import checks
    found = []
    samples = {}
    catalog = attach._layout(step) == "catalog"
    anchors = graph.anchors(f, it, info)
    joints, free = _motion(step)
    if not catalog:
        found += islands(f, anchors, joints, free, origin)
    cuts = cut_findings(step, f, rec, origin)
    explained = {x["parts"][0] for x in cuts if x["kind"] == "cut_split"}
    found += [x for x in fragments(f, info, found) if x["parts"][0] not in explained] + cuts
    if level >= 1:
        found += checks.overlaps(f) + checks.open_ends(f) + checks.patterns(f) + checks.alignment(f)
        if not catalog:
            moving = set().union(*joints.values()) if joints else set()
            found += checks.balance(f, anchors) + checks.side_only(f, anchors, moving | free)
        holes = checks.empty_holes(step, f)
        carried = {x["parts"][0] for x in cuts if x["kind"] == "hole_no_carrier"}
        found += [x for x in holes if x["parts"][0] not in carried]
        if not catalog:   # a catalog of library parts laid out in a grid is no design: nothing is held or connected
            found += contract_checks(step, f, anchors, joints, free, samples)
    if level >= 2:   # the understanding: expectations of each unit measured, parts nobody could explain
        from . import expectations
        found += expectations.evaluate(step, f, anchors)
    for x in found:
        if not x.get("origin") and x["parts"]:
            x["origin"] = origin.get(x["parts"][0])
    res, waived = apply_waivers(step, f, group(found))
    return {"ok": True, "level": level, "findings": res, "counts": dict(Counter(x["kind"] for x in res)),
            "waived": waived, "intent": "missing" if it.get("missing") else it.get("path"), "solids": f["n_solids"],
            "samples": samples, "seconds": round(time.time() - t0, 1)}


def contract_checks(step, f, anchors, joints=None, free=None, samples=None):
    """The part-contract layer (docs/design/2026-12-11-part-contracts.md): honest exemptions (T3, T6), the hole
    registry (T2, T4), senseless pieces (T5), contracts proved by geometry (T1, T2, T7), use and service (T2, T8),
    trade rules as data (T9). A check that fails to run is a finding (never a silent pass)."""
    from . import contract, craft, honest, rules, use
    samples = {} if samples is None else samples
    out = []
    model = {i.name: i for i in core.load(step)}
    C = contract.effective(step, f)
    top = contract.top_level(step)
    moving = set().union(*joints.values()) if joints else set()
    holes = None

    def run(name, fn):
        try:
            return fn() or []
        except Exception as e:  # noqa: BLE001
            return [_finding("check_failed", "Z", 1, f"check {name} did not run: {type(e).__name__}: {e}", [],
                             "a check that cannot run proves nothing", "report it (cad4ai self-enhance add)",
                             None, 1.0)]
    out += run("penetration", lambda: honest.penetration(f, model, samples))
    out += run("gaps", lambda: honest.gaps(f, samples, contract.gap_pairs(step, f, C), moving | (free or set()),
                                           honest.fastened_pairs(f) | contract.held_pairs(C)))
    try:
        holes = honest.registry(step, f, model)
    except Exception as e:  # noqa: BLE001
        out += run("holes", lambda: (_ for _ in ()).throw(e))
    if holes is not None:
        out += run("passages", lambda: honest.passages(f, holes, samples))
    out += run("pieces", lambda: craft.pieces(f, core.parts_info(step), samples))
    out += run("contracts", lambda: contract.verify(step, f, anchors, holes, C, top))
    out += run("motion", lambda: use.blocked(step, f, C))
    out += run("across", lambda: use.across(step, f, model, C))
    out += run("service", lambda: use.service(step, f, C, model))
    out += run("rules", lambda: rules.check(step, f, C, top, model))
    return out


# ---------------------------------------------------------------- waivers: a finding accepted as intended

def _fp(f, parts):
    import hashlib
    sig = sorted(f"{s['owner']}|{s['sig']}|{s['bbox']}" for s in f["solids"].values() if s["owner"] in set(parts))
    return hashlib.sha1("\n".join(sig).encode()).hexdigest()[:12]


def _waivers_path(step):
    return core.side_base(step) + ".waivers.json"


def read_waivers(step):
    try:
        with open(_waivers_path(step), encoding="utf-8") as fh:
            return json.load(fh).get("waivers", [])
    except (OSError, ValueError):
        return []


def apply_waivers(step, f, findings):
    """Drop findings the user accepted as intended while their parts are unchanged; a changed part revives it."""
    ws = read_waivers(step)
    if not ws:
        return findings, 0
    keep, n = [], 0
    for x in findings:
        w = next((w for w in ws if w["kind"] == x["kind"] and set(w["parts"]) == set(x["parts"])), None)
        if w and w.get("fp") == _fp(f, x["parts"]):
            n += 1
            continue
        if w:
            x["why"] += f" (a waiver existed: '{w.get('reason', '')}', but the parts changed since)"
        keep.append(x)
    return keep, n


def waive(step, fid, reason, level=1):
    """Accept finding `fid` of the last report as intended (with a reason)."""
    try:
        with open(core.side_base(step) + ".inspect.json", encoding="utf-8") as fh:
            last = json.load(fh)
    except (OSError, ValueError):
        return {"ok": False, "error": "no report yet: run cad4ai inspect first"}
    x = next((x for x in last.get("findings", []) if x["id"] == fid), None)
    if not x:
        return {"ok": False, "error": f"{fid} is not in the last report"}
    it = intent_mod.read(step)
    f = graph.facts(step, near=graph.TOUCH if last.get("level", 1) <= 0 else graph.NEAR, up=it.get("up"))
    ws = [w for w in read_waivers(step) if not (w["kind"] == x["kind"] and set(w["parts"]) == set(x["parts"]))]
    ws.append({"kind": x["kind"], "parts": x["parts"], "reason": reason, "fp": _fp(f, x["parts"]),
               "cause": x["cause"]})
    with open(_waivers_path(step), "w", encoding="utf-8") as fh:
        json.dump({"waivers": ws}, fh, ensure_ascii=False, indent=1)
    return {"ok": True, "waived": fid, "kind": x["kind"], "parts": len(x["parts"]), "file": _waivers_path(step)}


def report(step, res):
    base = core.side_base(step)
    pj, pm = base + ".inspect.json", base + ".inspect.md"
    with open(pj, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    L = [f"# Inspection of {os.path.basename(base)} (level {res['level']})", "",
         f"{len(res['findings'])} cause(s), {res['solids']} solids, {res['seconds']} s. Intent: {res.get('intent')}", "",
         "| id | severity | kind | cause | parts | at | fix | origin |", "|---|---|---|---|---|---|---|---|"]
    for x in res["findings"]:
        ps = ", ".join(x["parts"][:6]) + (f" … (+{len(x['parts']) - 6})" if len(x["parts"]) > 6 else "")
        cnt = f" ×{x['count']}" if x.get("count", 1) > 1 else ""
        L.append(f"| {x['id']} | {SEV[x['severity']]} | {x['kind']}{cnt} | {x['cause']} | {ps} | {x.get('at') or ''} | "
                 f"{x['fix']} | {x.get('origin') or ''} |")
    with open(pm, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    return pj, pm


def text(res, path=None):
    fs = res["findings"]
    if not fs:
        return [f"inspect L{res['level']}: OK ({res['solids']} solids)"]
    serious = [x for x in fs if x["severity"] >= 2]
    c = Counter(x["kind"] for x in fs)
    top = "; ".join(f"{x['id']} {x['kind']}: {', '.join(x['parts'][:2])}" for x in serious[:3])
    return [f"inspect L{res['level']}: {len(fs)} cause(s) ({', '.join(f'{n} {k}' for k, n in c.most_common())})"
            + (f" - {top}" if top else "") + (f" -> {path}" if path else "")]


def inspect_model(step, level=0):
    """run + report: what the CLI and the hook call."""
    res = run(step, level)
    _, md = report(step, res)
    res["report"] = md
    return res
