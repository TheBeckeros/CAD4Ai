"""Part contracts (plan P2): what each part is for and how it relates to the others, PROVED by geometry.

A contract is read from <model>.parts.json (per part, a name prefix as key like every parts.json key) merged over the
default of its "kind" in the type library (library.TYPES) and over what the PC derives itself (a fastener is a
fastener, a part with "motion" moves, a flexible line is a path). The person's / author's word in parts.json wins.

    role      load-bearing | cover | path | device | fastener | moving | filler | zone | anchor
    kind      a type of library.TYPES (its needs, opens, stroke, service, fastened come with it)
    held_by   ["FRAME"] or [{"part": "FRAME", "using": "screw|bolt|rivet|pin|nail|weld|glue|clamp|snap|rests"}]
    through   ["WALL"]            passes through a hole in WALL
    connects  ["TANK", "PUMP"]    a path touches each of them
    within    ["TRAY*"]           a path stays inside these zone parts
    needs     ["power", "water"]  a path of that medium arrives at the part
    medium    "power"             what a path carries (its system)
    gap       {"FRAME": "expansion 2 mm"}   a deliberate gap with a reason (no accidental-gap finding)
    service   {"side": "-Y", "depth": 600}  free space in front of the part (use.py)
    opens / stroke                required range of a moving part (use.py)
    class     rigid | flexible | soft (honest.py)
Top level of parts.json: "rules", "rulesets" (rules.py), "strict": true (every contact between two parts that no
relation declares is a note: the inverted logic of the plan, for a model whose contracts are complete).

verify() turns every declared relation that geometry cannot prove into a finding, and applies the default contract
"held by a fastener" (T1) in a model that uses fasteners. No trade words: kinds and rules are data.
"""
import fnmatch
import json

from .. import core
from . import graph, honest
from .library import TYPES

FASTENED_USING = {"screw", "bolt", "rivet", "pin", "nail", "dowel"}
TOUCH_USING = {"weld", "glue", "clamp", "snap", "press", "solder"}
HOLDERS = {"fastener", "bearing"}             # a part touching one of these is held by it
# the default "held by a fastener" judges the parts the author designs (parts.json type custom or none); fasteners,
# bearings, seals, springs are checked by retain / joints, purchased / electrical / other units are held the way
# their maker made them (a motor's encoder on its stack, a cable chain's snapped bars)
AUTHORED = {"", "custom"}
# roles of the understanding core (understand.py) -> contract roles
ROLE_ALIASES = {"structure": "load-bearing", "infill": "filler", "connector": "fastener", "line": "path",
                "consumer": "device", "control": "device"}


def _f(*a, **k):
    from .inspector import _finding
    return _finding(*a, **k)


def top_level(step):
    base = core.side_base(step)
    for cand in (base + ".parts.json", core.variant_base(base) + ".parts.json"):
        try:
            with open(cand, encoding="utf-8") as fh:
                d = json.load(fh) or {}
            return {k: v for k, v in d.items() if k != "parts"}
        except (OSError, ValueError):
            continue
    return {}


def match(owner, pat):
    return owner == pat or owner.startswith(pat) or fnmatch.fnmatchcase(owner, pat)


def is_fastener(s):
    t = (s.get("info") or {}).get("type")
    if t:
        return t == "fastener"
    o = s["owner"] or ""
    return bool(core.FASTENER.search(o) and core.METRIC.search(o))


def effective(step, f):
    """{owner: contract} for every part of the model."""
    info = core.parts_info(step)
    S = f["solids"]
    from .checks import _slender
    out = {}
    for n, s in S.items():
        o = s["owner"]
        if o in out:
            continue
        d = dict(core._info_for(info, o) or {})
        c = dict(TYPES.get(d.get("kind"), {}))
        if is_fastener(s):
            c["role"] = "fastener"
        elif d.get("motion") or (s.get("info") or {}).get("motion"):
            c.setdefault("role", "moving")
        elif _slender(s) and honest.material_class(s) != "rigid":
            c.setdefault("role", "path")
        c.update(d)
        # the understanding core (understand --ingest) writes roles in its own words: the same contract roles
        if c.get("role") in ROLE_ALIASES:
            c["role"] = ROLE_ALIASES[c["role"]]
        for k in ("held_by", "through", "connects", "within", "needs"):
            if isinstance(c.get(k), (str, dict)):
                c[k] = [c[k]]
        out[o] = c
    return out


def _owner_edges(f):
    """{(owner a, owner b): [edges]} for touch / overlap between different owners, both orders."""
    S = f["solids"]
    m = {}
    for e in f["edges"]:
        if e["kind"] not in ("touch", "overlap"):
            continue
        a, b = S[e["a"]]["owner"], S[e["b"]]["owner"]
        if a == b:
            continue
        m.setdefault((a, b), []).append((e, e["a"]))
        m.setdefault((b, a), []).append((e, e["b"]))
    return m


def _bbox_of(f, owners):
    bbs = [s["bbox"] for s in f["solids"].values() if s["owner"] in owners]
    if not bbs:
        return None
    return [min(b[0][k] for b in bbs) for k in range(3)] + [max(b[1][k] for b in bbs) for k in range(3)]


def _centre(bb):
    return core.r([(bb[k] + bb[k + 3]) / 2 for k in range(3)], 1) if bb else None


def _contact_dir(f, e):
    """'vertical' (one rests on the other) or 'side', from the faces of the two boxes that meet; 'other' when the
    boxes overlap or meet at an edge only (one contact point alone cannot tell: it may sit on a corner)."""
    if e["kind"] != "touch":
        return "other"
    S = f["solids"]
    A, B = S[e["a"]]["bbox"], S[e["b"]]["bbox"]
    up = f.get("up") or [0, 0, 1]
    meet = [k for k in range(3) if min(abs(A[0][k] - B[1][k]), abs(B[0][k] - A[1][k])) < 0.15]
    ov = [k for k in range(3) if min(A[1][k], B[1][k]) - max(A[0][k], B[0][k]) > 0.15]
    if len(meet) != 1 or len(ov) != 2:
        return "other"
    return "vertical" if abs(up[meet[0]]) > 0.7 else "side"


def _captured(f, a, b, tol=0.5):
    """Held by form: one part lies inside the other's box in two directions and reaches into it in the third (a
    sleeve in a tube's bore, a cap in a tube end, a plate on a horn, a grip on a handle, a key in its keyway). A part
    standing on, lying on or leaning against another only touches it in the third direction - not captured."""
    A, B = _bbox_of(f, {a}), _bbox_of(f, {b})
    if not A or not B:
        return False
    inside = sum(1 for k in range(3) if (A[k] >= B[k] - tol and A[k + 3] <= B[k + 3] + tol)
                 or (B[k] >= A[k] - tol and B[k + 3] <= A[k + 3] + tol))
    reach = all(min(A[k + 3], B[k + 3]) - max(A[k], B[k]) > tol for k in range(3))
    return inside >= 2 and reach


def _unfastened(o, ns, bb, sev):
    ns = sorted(ns)
    return _f("unfastened", "B", sev, f"{o} only touches {', '.join(ns[:3])}"
              + (": no fastener, no joint holds it" if sev >= 2 else " from the side: nothing under it, nothing it "
                 "hangs from, no fastener modelled"), [o],
              "a part that only leans on, lies on or stands next to another is held by nothing (it slides, tips or "
              "falls off)", f"add the fastener(s) into {ns[0]}, or declare the joint in parts.json: "
              f"\"held_by\": [{{\"part\": \"{ns[0]}\", \"using\": \"screw|weld|glue|rests|...\"}}]",
              _centre(bb), 0.65 if sev >= 2 else 0.5)


def verify(step, f, anchors, holes=None, contracts=None, top=None):
    S = f["solids"]
    C = contracts if contracts is not None else effective(step, f)
    top = top if top is not None else top_level(step)
    owners = sorted(C)
    oe = _owner_edges(f)
    nbr = {}
    for (a, b) in oe:
        nbr.setdefault(a, set()).add(b)
    rep = {}
    for n, s in S.items():
        rep.setdefault(s["owner"], s)
    anchor_owners = {S[n]["owner"] for n in anchors if n in S}
    fast_owners = {o for o in owners if C[o].get("role") == "fastener"}
    holder_owners = fast_owners | {o for o in owners if (rep[o].get("info") or {}).get("type") in HOLDERS}
    uses_fasteners = bool(fast_owners)
    out = []

    def resolve(pat):
        return [o for o in owners if match(o, pat)]

    def fastened_between(o, others):
        """A fastener touching o and one of `others`."""
        return any(fo in nbr.get(o, ()) and any(x in nbr.get(fo, ()) for x in others) for fo in fast_owners)

    for o in owners:
        c = C[o]
        role = c.get("role")
        bb = _bbox_of(f, {o})
        # ---- held_by (declared) or the default "held by a fastener" (T1)
        hb = c.get("held_by") or []
        if hb:
            for h in hb:
                h = h if isinstance(h, dict) else {"part": h}
                tg = resolve(h.get("part", ""))
                using = (h.get("using") or "").lower()
                touching = [t for t in tg if t in nbr.get(o, ())]
                if not tg or not touching:
                    out.append(_f("unproved_relation", "B", 2, f"{o} is declared held by {h.get('part')}"
                                  f"{' using ' + using if using else ''}, but it does not touch it",
                                  [o] + tg[:3], "a declared relation must be proved by geometry",
                                  f"bring {o} into contact with {h.get('part')}, or correct the contract", _centre(bb),
                                  0.9))
                elif using in FASTENED_USING and not fastened_between(o, touching):
                    out.append(_f("unfastened", "B", 2, f"{o} is declared {using}ed to {h.get('part')}, but no "
                                  f"fastener touches both", [o] + touching[:2], "a joint by a fastener needs the "
                                  "fastener, through both parts", f"add the {using}(s) through {o} into "
                                  f"{touching[0]}", _centre(bb), 0.85))
                elif using == "rests" and not any((e["side_a"] if e["a"] == me else e["side_b"]) == "below"
                                                   for t in touching for e, me in oe.get((o, t), [])):
                    out.append(_f("unproved_relation", "B", 2, f"{o} is declared resting on {h.get('part')}, but "
                                  f"it does not lie on it (no contact below {o})", [o] + touching[:2],
                                  "resting means a contact under the part", "put it on its support", _centre(bb), 0.8))
        elif (uses_fasteners or c.get("fastened")) and o not in anchor_owners and o not in holder_owners \
                and role not in ("fastener", "moving", "zone", "filler", "anchor", "path") \
                and (rep[o].get("info") or {}).get("type", "") in AUTHORED and not c.get("motion") \
                and honest.material_class(rep[o]) == "rigid":
            ns = [x for x in nbr.get(o, ()) if x not in fast_owners]
            held = any(x in holder_owners for x in nbr.get(o, ()))
            embedded = any(e["kind"] == "overlap" and honest.material_class(rep[x]) == "rigid"
                           for x in ns for e, _ in oe.get((o, x), []))
            captured = any(_captured(f, o, x) for x in ns)
            if ns and not held and not embedded and not captured:
                out.append(_unfastened(o, ns, bb, 2))
        # a design with no fasteners at all is a simplified one: pegs, rails and press fits are modelled as bare
        # contacts there, so the default stays silent (held_by_side of the inspector is its aggregated note)
        # ---- through: a hole in each named part carries this part (T4)
        for pat in c.get("through") or []:
            tg = resolve(pat)
            carried = holes is not None and any(match(h["owner"], pat) and any(S[x]["owner"] == o for x in
                                                                               h["carriers"] if x in S)
                                                 for h in holes)
            if carried:
                continue
            crash = any(e["kind"] == "overlap" for t in tg for e, _ in oe.get((o, t), []))
            out.append(_f("unproved_relation", "E", 2, f"{o} is declared to pass through a hole in {pat}, but "
                          + ("it crosses it with no hole" if crash else "no hole of it carries it"),
                          [o] + tg[:2], "a passage needs its hole, and the hole its carrier",
                          f"cut the hole for {o} in {pat} (cadtools.insight.record.safe_cut with carriers) or route "
                          "it through the existing one", _centre(bb), 0.85))
        # ---- connects: the path touches each named part (T7)
        for pat in c.get("connects") or []:
            tg = resolve(pat)
            if any(t in nbr.get(o, ()) for t in tg):
                continue
            near = [e for e in f["edges"] if e["kind"] == "near" and
                    {S[e["a"]]["owner"], S[e["b"]]["owner"]} & {o} and
                    ({S[e["a"]]["owner"], S[e["b"]]["owner"]} - {o}) & set(tg)]
            gap = f" (it ends {min(e['dist'] for e in near):.1f} mm from it)" if near else ""
            out.append(_f("unproved_relation", "F", 2, f"{o} is declared to connect {pat}, but does not reach it{gap}",
                          [o] + tg[:2], "a line must arrive at what it connects", f"extend {o} to {pat}",
                          _centre(bb), 0.9))
        # ---- within: a path stays inside its zone parts (T2)
        if c.get("within"):
            zo = {z for pat in c["within"] for z in resolve(pat)}
            zb = _bbox_of(f, zo)
            if bb and zb:
                out_by = max(max(zb[k] - bb[k], bb[k + 3] - zb[k + 3]) for k in range(3))
                if out_by > 1.0:
                    out.append(_f("path_out_of_zone", "F", 2, f"{o} leaves its zone {', '.join(sorted(zo)[:2])} by "
                                  f"{out_by:.0f} mm", [o] + sorted(zo)[:2], "a path runs inside its channel, tray or "
                                  "cable way, never through the free space beside it", f"route {o} inside "
                                  f"{', '.join(c['within'])}", _centre(bb), 0.85))
            elif not zo:
                out.append(_f("unproved_relation", "F", 1, f"{o}: zone {c['within']} is not in the model", [o],
                              "a declared zone must exist", "model the zone part or correct the contract",
                              _centre(bb), 0.7))
        # ---- needs: a path of each medium arrives (T7)
        for m in c.get("needs") or []:
            ok = any(honest.system_of(rep[x]).lower() == str(m).lower() or
                     str(C.get(x, {}).get("medium", "")).lower() == str(m).lower() for x in nbr.get(o, ()))
            if ok:
                continue
            cands = [x for x in owners if str(C[x].get("medium", "")).lower() == str(m).lower()
                     or honest.system_of(rep[x]).lower() == str(m).lower()]
            hint = ""
            if cands and bb:
                def d(x):
                    b = _bbox_of(f, {x})
                    return sum(max(0.0, b[k] - bb[k + 3], bb[k] - b[k + 3]) ** 2 for k in range(3)) ** 0.5
                x = min(cands, key=d)
                hint = f"; nearest {m} line {x} is {d(x):.0f} mm away"
            out.append(_f("missing_connection", "F", 2, f"{o} needs {m}, but no {m} line arrives at it{hint}", [o],
                          f"a {c.get('kind') or 'device'} without its {m} does not work",
                          f"connect a path with \"medium\": \"{m}\" to {o} (the router: cadtools.routing)", _centre(bb),
                          0.85))
    # ---- strict mode: every contact that no relation declares is a note (the inverted logic)
    if top.get("strict"):
        declared = set()
        for o in owners:
            c = C[o]
            for k in ("held_by", "through", "connects", "within"):
                for h in c.get(k) or []:
                    pat = h.get("part", "") if isinstance(h, dict) else h
                    for t in resolve(pat):
                        declared.add(frozenset((o, t)))
            for t in (c.get("gap") or {}):
                for x in resolve(t):
                    declared.add(frozenset((o, x)))
        seen = set()
        for (a, b) in oe:
            p = frozenset((a, b))
            if p in seen or p in declared or a in fast_owners or b in fast_owners:
                continue
            seen.add(p)
            if fastened_between(a, [b]):
                continue   # a fastened joint declares itself
            out.append(_f("undeclared_contact", "B", 1, f"{a} touches {b}, but no relation declares it",
                          sorted(p), "strict contracts: every contact is declared (held_by, rests, through, connects, "
                          "gap) or it is an accident", "declare the relation, or move the part", None, 0.5))
    return out


def held_pairs(contracts):
    """Owner pairs joined by a declared held_by (they are meant to sit on each other)."""
    out = set()
    for o, c in contracts.items():
        for h in c.get("held_by") or []:
            pat = h.get("part", "") if isinstance(h, dict) else h
            out |= {(o, x) for x in contracts if x != o and pat and match(x, pat)}
    return out


def gap_pairs(step, f, contracts=None):
    """Owner pairs with a declared deliberate gap (honest.gaps skips them)."""
    C = contracts if contracts is not None else effective(step, f)
    out = []
    for o, c in C.items():
        for t in (c.get("gap") or {}):
            out += [(o, x) for x in C if match(x, t)]
    return out


def describe(step):
    """`cad4ai contract M`: every part's effective contract and what geometry proved."""
    it = __import__("cadtools.insight.intent", fromlist=["read"]).read(step)
    f = graph.facts(step, near=graph.NEAR, up=it.get("up"))
    info = core.parts_info(step)
    C = effective(step, f)
    anchors = graph.anchors(f, it, info)
    holes = honest.registry(step, f)
    fs = verify(step, f, anchors, holes, C)
    bad = {}
    for x in fs:
        for p in x["parts"][:1]:
            bad.setdefault(p, []).append(f"{x['kind']}: {x['cause']}")
    keys = ("role", "kind", "held_by", "through", "connects", "within", "needs", "medium", "gap", "service", "opens",
            "stroke", "class")
    rows = []
    for o in sorted(C):
        c = {k: C[o][k] for k in keys if k in C[o]}
        rows.append({"part": o, "contract": c, "faults": bad.get(o, [])})
    return {"ok": True, "parts": len(rows), "with_faults": sum(1 for r in rows if r["faults"]), "contracts": rows}
