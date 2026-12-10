"""Understanding core: the model as a graph of meaning (docs/senior/README.md), built in two halves.

PC half (0 tokens): systems and units from the model's own structure (parts.json "subassembly", else the name
families: first token = system, first two = unit), what each unit touches, what holds it, its findings; a description
by levels (whole -> systems -> units -> parts) that a small context can read top-down.
AI half (a cheap agent with a fresh context): `prepare` writes one packet per unit that changed (~1-3 k tokens: the
compressed facts and a fixed answer schema); the agent `design-explainer` answers into JSON; `ingest` stores the
claims (what the unit is, its function, roles, flows, why every part exists, what is unexplained, expectations).
User corrections ("source": "user") always win and survive rebuilds. Stored as <model>.understanding.json / .md.

ask(step, question) answers from the graph, no tokens: "holds X", "without X", "why X", "where X", "line X".
"""
import fnmatch
import hashlib
import json
import os
import re
from collections import Counter, defaultdict

from .. import core
from . import graph, intent as intent_mod

SCHEMA = {
    "unit": "<unit key, as given>",
    "what": "one line: what this unit is (e.g. 'terrace railing', 'spindle bearing unit')",
    "type": "a short generic type name in English, singular, lower case ('railing', 'bearing unit', 'cabinet door')",
    "function": "one line: what it does for the design / its user",
    "roles": {"<part name or name pattern with *>": "structure|infill|cover|connector|moving|line|consumer|control|anchor"},
    "flows": [{"medium": "water|power|air|force|motion|heat|signal|...", "from": "<part/unit>", "to": "<part/unit>"}],
    "why": {"<part name or pattern>": "why it exists (holds X, carries Y, closes Z)"},
    "unexplained": [{"parts": ["<name>"], "why_odd": "<what does not make sense>"}],
    "expectations": [{"text": "<what a professional expects>", "pred": "<predicate>", "args": {}}],
    "confidence": 0.0,
}
PREDICATES = ("touches(a,b)", "held(a)", "gap(a,b,min,max)", "height(a,ref,min,max)", "count(a,n)",
              "spacing(a,max)", "connected(a,b)", "clearance(a,axis,min)", "inside(a,b)", "slope(a,min)",
              "walk(a,b,width,height)", "reach(a,depth,axis)", "opens(a,min)", "disassemble(a)")


def unit_key(owner, info):
    sub = (info.get(owner) or {}).get("subassembly")
    if sub:
        return sub.replace("\\", "/")
    toks = [t for t in re.split(r"[_\-. ]+", owner) if t]
    if len(toks) >= 3:
        return "_".join(toks[:2])
    return toks[0] if toks else owner


def system_key(unit):
    return re.split(r"[_/\-. ]+", unit)[0]


def structure(step, f=None):
    """{"units": {key: {"parts": [...], "system", "bbox", "classes", "touches": {unit: n}, "fp"}}, "systems": {...}}"""
    info = core.parts_info(step)
    f = f or graph.facts(step)
    owners = defaultdict(list)
    for n, s in f["solids"].items():
        owners[s["owner"]].append(n)
    units = defaultdict(lambda: {"parts": set(), "solids": []})
    uof = {}
    for o, sols in owners.items():
        k = unit_key(o, info)
        units[k]["parts"].add(o)
        units[k]["solids"] += sols
        for n in sols:
            uof[n] = k
    touch = defaultdict(Counter)
    for e in f["edges"]:
        if e["kind"] in ("touch", "overlap"):
            ua, ub = uof.get(e["a"]), uof.get(e["b"])
            if ua and ub and ua != ub:
                touch[ua][ub] += 1
                touch[ub][ua] += 1
    out = {}
    for k, u in units.items():
        S = [f["solids"][n] for n in u["solids"]]
        lo = [min(s["bbox"][0][i] for s in S) for i in range(3)]
        hi = [max(s["bbox"][1][i] for s in S) for i in range(3)]
        sig = sorted(f"{s['owner']}|{s['sig']}|{s['bbox']}" for s in S)
        out[k] = {"parts": sorted(u["parts"]), "system": system_key(k), "bbox": [core.r(lo, 0), core.r(hi, 0)],
                  "classes": dict(Counter(s["class"] for s in S)), "touches": dict(touch[k].most_common(8)),
                  "fp": hashlib.sha1("\n".join(sig).encode()).hexdigest()[:12]}
    systems = defaultdict(list)
    for k in out:
        systems[out[k]["system"]].append(k)
    return {"units": out, "systems": {k: sorted(v) for k, v in systems.items()}, "n_solids": f["n_solids"]}


def _path(step, ext):
    return core.side_base(step) + ext


def load(step):
    try:
        with open(_path(step, ".understanding.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {"units": {}, "version": 1}


def save(step, und):
    with open(_path(step, ".understanding.json"), "w", encoding="utf-8") as fh:
        json.dump(und, fh, ensure_ascii=False, indent=1)


def _names(parts, limit=14):
    """Part names compressed: numbered runs become one name with *, e.g. POST_01..POST_16 -> POST_* (16)."""
    fam = defaultdict(list)
    for p in parts:
        fam[re.sub(r"\d+", "*", p)].append(p)
    out = [f"{k} ({len(v)})" if len(v) > 1 else v[0] for k, v in sorted(fam.items(), key=lambda kv: -len(kv[1]))]
    return out[:limit] + ([f"... +{len(out) - limit} more"] if len(out) > limit else [])


def describe(step, st=None, und=None, findings=None):
    """The description by levels (Markdown), from structure + stored claims + findings. Also written to .md."""
    st = st or structure(step)
    und = und if und is not None else load(step)
    it = intent_mod.read(step)
    U = st["units"]
    lo = [min(u["bbox"][0][i] for u in U.values()) for i in range(3)] if U else [0, 0, 0]
    hi = [max(u["bbox"][1][i] for u in U.values()) for i in range(3)] if U else [0, 0, 0]
    L = [f"# {os.path.basename(core.side_base(step))}: understanding", "",
         f"Purpose: {it.get('purpose') or '(no intent file: propose one)'}",
         f"Size {core.r([hi[i] - lo[i] for i in range(3)], 0)} mm, {st['n_solids']} solids, {len(U)} units in "
         f"{len(st['systems'])} systems.", ""]
    for sk, units in sorted(st["systems"].items(), key=lambda kv: -sum(len(U[u]["parts"]) for u in kv[1])):
        L.append(f"## {sk} ({len(units)} units, {sum(len(U[u]['parts']) for u in units)} parts)")
        for uk in units:
            u, c = U[uk], (und.get("units", {}).get(uk) or {})
            what = c.get("what") or "?"
            L.append(f"- **{uk}**: {what}" + (f" — {c['function']}" if c.get("function") else "") +
                     f" · {len(u['parts'])} parts · touches {', '.join(list(u['touches'])[:4]) or 'nothing'}")
            for x in c.get("unexplained", []):
                L.append(f"  - UNEXPLAINED: {', '.join(x.get('parts', [])[:4])}: {x.get('why_odd', '')}")
        L.append("")
    if findings:
        L += ["## Open findings", ""] + [f"- {x['id']} {x['kind']}: {x['cause']}" for x in findings[:20]]
    txt = "\n".join(L) + "\n"
    with open(_path(step, ".understanding.md"), "w", encoding="utf-8") as fh:
        fh.write(txt)
    return txt


def packet(step, uk, st, f, findings=()):
    """The compressed facts of one unit for the explainer agent (plain text, ~1-3 k tokens)."""
    u = st["units"][uk]
    S = f["solids"]
    mine = {n for n, s in S.items() if s["owner"] in set(u["parts"])}
    rows = []
    seen = set()
    for n in sorted(mine):
        s = S[n]
        key = (re.sub(r"\d+", "*", s["owner"]), s["sig"])
        if key in seen:
            continue
        seen.add(key)
        size = [s["bbox"][1][i] - s["bbox"][0][i] for i in range(3)]
        cnt = sum(1 for m in mine if (re.sub(r"\d+", "*", S[m]["owner"]), S[m]["sig"]) == key)
        info = ", ".join(f"{k}={v}" for k, v in s["info"].items())
        rows.append(f"- {key[0] if cnt > 1 else s['owner']}{f' ×{cnt}' if cnt > 1 else ''}: {s['class']}, "
                    f"{core.r(size, 0)} mm at z {core.r(s['bbox'][0][2], 0)}..{core.r(s['bbox'][1][2], 0)}"
                    + (f", {info}" if info else ""))
        if len(rows) >= 40:
            rows.append("- ...")
            break
    nb = []
    for e in f["edges"]:
        if e["kind"] in ("touch", "overlap") and ((e["a"] in mine) != (e["b"] in mine)):
            other = e["b"] if e["a"] in mine else e["a"]
            nb.append(S[other]["owner"])
    it = intent_mod.read(step)
    fs = [f"- {x['kind']}: {x['cause']}" for x in findings if set(x["parts"]) & set(u["parts"])][:8]
    return "\n".join([
        f"# Unit {uk} of the design '{it.get('purpose') or os.path.basename(core.side_base(step))}'",
        f"System: {u['system']}. Box {u['bbox']} mm. Up: {it.get('up')}.",
        "", "## Parts (name, shape class, size, height)", *rows,
        "", "## It touches (other units' parts)", ", ".join(_names(nb, 20)) or "nothing",
        "", "## Units touching it", ", ".join(f"{k} ({v})" for k, v in u["touches"].items()) or "none",
        "", "## Findings of the inspector on it", *(fs or ["none"]),
    ])


INSTRUCTIONS = """You explain one unit of a 3D design to a senior engineer. Use the part names, shapes, sizes and
contacts below. Answer ONLY with one JSON object of this schema (no prose):
{schema}
Rules: every part (or name pattern) gets a reason in "why"; a part you cannot explain goes to "unexplained" with what
is odd. "expectations" are what a professional would check for this kind of unit, written with these predicates
(arguments are part names or patterns with *, numbers in mm): {preds}. Prefer 3-8 expectations that numbers can
decide (heights, gaps, supports, connections, slopes, counts). Do not invent parts that are not listed.
"""


def prepare(step, out_dir=None, force=False):
    """Packets for the units whose fingerprint changed (or have no claims). Returns the list of packet files."""
    f = graph.facts(step, up=intent_mod.read(step).get("up"))
    st = structure(step, f)
    und = load(step)
    try:
        from . import inspector
        findings = inspector.run(step, level=0)["findings"]
    except Exception:  # noqa: BLE001
        findings = []
    d = out_dir or (core.side_base(step) + ".insight")
    os.makedirs(os.path.join(d, "packets"), exist_ok=True)
    os.makedirs(os.path.join(d, "answers"), exist_ok=True)
    out = []
    for uk, u in st["units"].items():
        old = und.get("units", {}).get(uk) or {}
        if not force and old.get("fp") == u["fp"] and old.get("what"):
            continue
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", uk)
        p = os.path.join(d, "packets", safe + ".md")
        body = INSTRUCTIONS.format(schema=json.dumps(SCHEMA, ensure_ascii=False), preds=", ".join(PREDICATES))
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(body + "\n" + packet(step, uk, st, f, findings) +
                     f"\n\nWrite the JSON answer to: {os.path.join(d, 'answers', safe + '.json')}\n")
        out.append(p)
    describe(step, st, und, findings)
    return {"ok": True, "packets": out, "units": len(st["units"]), "to_explain": len(out), "folder": d}


def ingest(step, answers_dir=None):
    """Merge the agent's answers; user claims are kept. Roles with confidence >= 0.7 go to parts.json."""
    st = structure(step)
    und = load(step)
    d = answers_dir or os.path.join(core.side_base(step) + ".insight", "answers")
    n, bad = 0, []
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not fn.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, fn), encoding="utf-8") as fh:
                a = json.load(fh)
        except (OSError, ValueError) as e:
            bad.append(f"{fn}: {e}")
            continue
        uk = a.get("unit")
        if uk not in st["units"] and uk != "_life":   # _life: the scenarios of the whole design (life-simulator)
            bad.append(f"{fn}: unknown unit {uk}")
            continue
        old = und.setdefault("units", {}).get(uk) or {}
        if old.get("source") == "user":
            continue
        a["fp"] = st["units"][uk]["fp"] if uk in st["units"] else ""
        a["source"] = "agent"
        und["units"][uk] = a
        n += 1
    save(step, und)
    roles = _store_roles(step, und, st)
    describe(step, st, und)
    return {"ok": True, "ingested": n, "errors": bad, "roles_written": roles}


def correct(step, unit, **fields):
    """A user correction of a unit's claims (wins over the agent, survives rebuilds)."""
    und = load(step)
    u = und.setdefault("units", {}).setdefault(unit, {})
    u.update(fields)
    u["source"] = "user"
    save(step, und)
    return {"ok": True, "unit": unit}


def _store_roles(step, und, st):
    p = core.side_base(step) + ".parts.json"
    if not os.path.exists(p):
        p = core.variant_base(core.side_base(step)) + ".parts.json"
    try:
        with open(p, encoding="utf-8") as fh:
            pj = json.load(fh)
    except (OSError, ValueError):
        return 0
    parts = pj.setdefault("parts", {})
    n = 0
    for uk, c in und.get("units", {}).items():
        if (c.get("confidence") or 0) < 0.7 and c.get("source") != "user":
            continue
        for pat, role in (c.get("roles") or {}).items():
            for o in (st["units"].get(uk) or {}).get("parts", []):
                if fnmatch.fnmatchcase(o, pat) and (parts.get(o) or {}).get("role") != role:
                    parts.setdefault(o, {})["role"] = role
                    n += 1
    if n:
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(pj, fh, ensure_ascii=False, indent=1)
    return n


# ---------------------------------------------------------------- questions answered from the graph

def _match(f, name):
    owners = sorted({s["owner"] for s in f["solids"].values()})
    hit = [o for o in owners if o == name] or [o for o in owners if fnmatch.fnmatchcase(o, name)] or \
        [o for o in owners if name.lower() in o.lower()]
    return hit


def ask(step, question):
    q = question.strip()
    m = re.match(r"(?i)^(holds|without|why|where|line)\s+(.+)$", q)
    if not m:
        return {"ok": False, "error": "ask: holds X | without X | why X | where X | line X"}
    verb, name = m.group(1).lower(), m.group(2).strip()
    it = intent_mod.read(step)
    f = graph.facts(step, up=it.get("up"))
    hit = _match(f, name)
    if not hit:
        return {"ok": False, "error": f"no part matches {name}"}
    S = f["solids"]
    adj = graph.adjacency(f)
    anchors = graph.anchors(f, it, core.parts_info(step))
    mine = {n for n, s in S.items() if s["owner"] in set(hit)}
    if verb == "holds":   # shortest chain of contacts from the part to an anchor
        prev, seen, queue = {}, set(mine), list(mine)
        end = None
        while queue:
            x = queue.pop(0)
            if x in anchors:
                end = x
                break
            for y in adj.get(x, ()):
                if y not in seen:
                    seen.add(y)
                    prev[y] = x
                    queue.append(y)
        if end is None:
            return {"ok": True, "part": hit[0], "held": False, "chain": [], "note": "no path to the anchor (an island)"}
        chain = [end]
        while chain[-1] in prev:
            chain.append(prev[chain[-1]])
        names = list(dict.fromkeys(S[n]["owner"] for n in reversed(chain)))   # part -> ... -> anchor
        return {"ok": True, "part": hit[0], "held": True, "chain": names}
    if verb == "without":   # what loses its path to the anchor when these parts are gone
        keep = {n for n in S if n not in mine}
        held, stack = set(anchors) & keep, list(set(anchors) & keep)
        while stack:
            x = stack.pop()
            for y in adj.get(x, ()):
                if y in keep and y not in held:
                    held.add(y)
                    stack.append(y)
        before = set(anchors)
        stack = list(before)
        while stack:
            x = stack.pop()
            for y in adj.get(x, ()):
                if y not in before:
                    before.add(y)
                    stack.append(y)
        lost = sorted({S[n]["owner"] for n in (before & keep) - held})
        return {"ok": True, "removed": hit[:6], "falls": _names(lost, 30), "n": len(lost)}
    st = structure(step, f)
    info = core.parts_info(step)
    uk = unit_key(hit[0], info)
    if verb == "where":
        return {"ok": True, "part": hit[0], "unit": uk, "system": system_key(uk), "bbox": S[sorted(mine)[0]]["bbox"]}
    if verb == "line":   # the chain of line members through this part
        line = {n for n, s in S.items() if s["class"] in ("rod", "tube", "complex")}
        comp, stack = set(mine), list(mine)
        while stack:
            x = stack.pop()
            for y in adj.get(x, ()):
                if y in line and y not in comp:
                    comp.add(y)
                    stack.append(y)
        ends = [S[n]["owner"] for n in comp if sum(1 for y in adj.get(n, ()) if y in comp) <= 1]
        others = sorted({S[y]["owner"] for n in comp for y in adj.get(n, ()) if y not in comp})
        return {"ok": True, "line": _names(sorted({S[n]["owner"] for n in comp}), 30), "ends": ends[:8],
                "connects_to": _names(others, 20)}
    und = load(step).get("units", {}).get(uk) or {}
    why = next((v for k, v in (und.get("why") or {}).items() if fnmatch.fnmatchcase(hit[0], k) or k == hit[0]), None)
    from . import record
    return {"ok": True, "part": hit[0], "unit": uk, "unit_is": und.get("what"), "function": und.get("function"),
            "why": why or "(not explained yet: run understand --prepare and the design-explainer agent)",
            "touches": _names(sorted({S[y]["owner"] for n in mine for y in adj.get(n, ()) if y not in mine}), 12),
            "origin": record.read(step).get("origin", {}).get(hit[0]), "unit_parts": len(st["units"][uk]["parts"])}
