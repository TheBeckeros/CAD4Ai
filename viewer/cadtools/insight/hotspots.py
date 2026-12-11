"""Eyes on risk spots (plan part contracts, P6): instead of a general scan with an open question, the PC finds the
places where faults live and asks a NARROW yes/no question about each, on a close-up with the parts highlighted.

Risk spots (geometry only):
    hole        every hole with what passes through it              "Does X pass through its own hole in P, alone?"
    line_end    both ends of every line (rod / tube / flexible)     "Does X end in (or on) the part it must reach?"
    crossing    a line and another part 0-10 mm apart, of different systems / material classes
                                                                   "Does X touch or pass through Y?"
    thin        a piece thinner than THIN_MM, or far smaller than the rest of its part
                                                                   "Is the highlighted piece a part that makes sense?"
    contact     a part touching others with no fastener (a design that uses fasteners)
                                                                   "Is X fixed to Y (screw, weld, clamp)?"
    moving      every moving part (motion.json)                     "Can X open / travel fully without hitting anything?"
    changed     a part whose geometry changed since the last run    "Does the changed X still fit its neighbours?"
Each spot carries the answer that is FINE ("expect"); any other answer is a claim for the verifier (agent verifier,
by numbers). run() -> {"spots": [...], "folder"}; with images, one crop per spot (render.crop).
"""
import json
import os

from .. import core
from . import graph, honest, intent as intent_mod
from .checks import _slender

THIN_MM = 1.0
CROSS_MM = 10.0


def _sp(kind, parts, question, expect, at=None, score=1.0, why=""):
    return {"kind": kind, "parts": list(parts), "question": question, "expect": expect, "at": at, "score": score,
            "why": why}


def spots(step, f=None, holes=None):
    it = intent_mod.read(step)
    f = f or graph.facts(step, near=graph.NEAR, up=it.get("up"))
    S = f["solids"]
    out = []
    try:
        holes = holes if holes is not None else honest.registry(step, f)
    except Exception:   # noqa: BLE001
        holes = []
    for h in holes:
        car = sorted({S[c]["owner"] for c in h["carriers"] if c in S})
        at = core.r([(h["box"][i] + h["box"][i + 3]) / 2 for i in range(3)], 1)
        if car:
            out.append(_sp("hole", [h["owner"]] + car, f"Does {', '.join(car[:3])} pass through its own hole in "
                           f"{h['owner']}, alone, with a fitting clearance?", "yes", at, 2.0 + len(car),
                           "a hole is shared, ill-fitting or used by the wrong thing"))
        else:
            out.append(_sp("hole", [h["owner"]], f"Is the highlighted hole in {h['owner']} meant to stay empty?",
                           "yes", at, 1.5, "an empty hole: its carrier is missing"))
    touch = {}
    for e in f["edges"]:
        if e["kind"] in ("touch", "overlap"):
            touch.setdefault(e["a"], []).append(e)
            touch.setdefault(e["b"], []).append(e)
    lines = [n for n, s in S.items() if _slender(s) or honest.material_class(s) != "rigid"]
    for n in lines:
        s = S[n]
        size = [s["bbox"][1][k] - s["bbox"][0][k] for k in range(3)]
        k = max(range(3), key=lambda i: size[i])
        for end in (0, 1):
            p = list(s["com"])
            p[k] = s["bbox"][end][k]
            out.append(_sp("line_end", [s["owner"]], f"Does {s['owner']} end in (or on) the part it must connect "
                           f"to at the highlighted end, not in the air and not just short of it?", "yes",
                           core.r(p, 1), 1.2, "a line ends in the air or short of its target"))
    from . import contract
    C = contract.effective(step, f)

    def declared(o, other):
        c = C.get(o, {})
        pats = list(c.get("connects") or []) + list(c.get("through") or []) + list(c.get("within") or [])
        pats += [h.get("part", "") if isinstance(h, dict) else h for h in c.get("held_by") or []]
        return any(contract.match(other, p) for p in pats if p)

    for e in f["edges"]:
        if e["dist"] > CROSS_MM:
            continue
        a, b = S[e["a"]], S[e["b"]]
        if a["owner"] == b["owner"]:
            continue
        la, lb = e["a"] in lines, e["b"] in lines
        if not (la or lb):
            continue
        if honest.system_of(a) == honest.system_of(b) and honest.material_class(a) == honest.material_class(b):
            continue
        x, y = (a, b) if la else (b, a)
        if declared(x["owner"], y["owner"]) or declared(y["owner"], x["owner"]):
            continue    # a declared relation is proved by the contract check, not asked
        size = [x["bbox"][1][k] - x["bbox"][0][k] for k in range(3)]
        ax = max(range(3), key=lambda i: size[i])
        at_ = e.get("at")
        if at_ and min(abs(at_[ax] - x["bbox"][0][ax]), abs(at_[ax] - x["bbox"][1][ax])) <= max(2.0, sorted(size)[1]):
            continue    # the line's own end at a part: a connection, asked as line_end
        out.append(_sp("crossing", [x["owner"], y["owner"]], f"Does {x['owner']} touch, press into or pass through "
                       f"{y['owner']}?", "no", e.get("at"), 1.8 if e["kind"] == "overlap" else 1.4,
                       "a line crosses another system or a rigid part"))
    by_owner = {}
    for n, s in S.items():
        by_owner.setdefault(s["owner"], []).append(n)
    for o, sols in by_owner.items():
        big = max(S[n]["volume"] for n in sols)
        for n in sols:
            size = sorted(S[n]["bbox"][1][k] - S[n]["bbox"][0][k] for k in range(3))
            if size[0] < THIN_MM or (len(sols) > 1 and S[n]["volume"] < 0.1 * big):
                out.append(_sp("thin", [o], f"Is the highlighted piece of {o} ({size[0]:.1f} x {size[1]:.1f} mm) "
                               "a piece that can be made and fixed?", "yes", S[n]["com"], 1.6,
                               "a sliver, a strip or a thin web"))
    fast = {n for n, s in S.items() if (s.get("info") or {}).get("type") == "fastener"}
    skip_roles = ("fastener", "moving", "path", "zone", "anchor", "filler")
    if fast:
        for o, sols in by_owner.items():
            if any(n in fast for n in sols) or C.get(o, {}).get("role") in skip_roles or C.get(o, {}).get("held_by"):
                continue
            nb = {S[x]["owner"] for n in sols for e in touch.get(n, []) for x in (e["a"], e["b"]) if x not in sols
                  and C.get(S[x]["owner"], {}).get("role") not in ("path", "moving")}
            if nb and not any(x in fast for n in sols for e in touch.get(n, []) for x in (e["a"], e["b"])):
                out.append(_sp("contact", [o] + sorted(nb)[:2], f"Is {o} fixed to {sorted(nb)[0]} (screw, weld, "
                               "clamp, glue), not only laid against it?", "yes", S[sols[0]]["com"], 1.5,
                               "a part only leans on or lies on another"))
    from . import use
    for j in use.joints(step):
        if j.get("type") in ("revolute", "prismatic"):
            out.append(_sp("moving", [j["name"]], f"Can {j['name']} open / travel its full range without hitting "
                           "anything, and is the space in front of it free for its user?", "yes", j.get("origin"),
                           1.7, "a door, drawer or carriage blocked in use"))
    # changed since the last run: compare part signatures with the last hotspots.json
    prev = _read(step)
    sig = {}
    for n, s in S.items():
        sig.setdefault(s["owner"], []).append(s["sig"] + str(s["bbox"]))
    sig = {o: "|".join(sorted(v)) for o, v in sig.items()}
    if prev.get("sigs"):
        for o, v in sig.items():
            if prev["sigs"].get(o) not in (None, v):
                out.append(_sp("changed", [o], f"Does the changed {o} still fit its neighbours (contact, holes, "
                               "fixings, clearances)?", "yes", S[by_owner[o][0]]["com"], 2.5,
                               "the last edit changed this part"))
    out.sort(key=lambda x: -x["score"])
    for i, x in enumerate(out, 1):
        x["id"] = f"H{i}"
    return out, sig


def _path(step):
    return core.side_base(step) + ".insight/hotspots.json"


def _read(step):
    try:
        with open(_path(step), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def run(step, top=12, images=False):
    sp, sig = spots(step)
    chosen = sp[:top]
    folder = os.path.dirname(_path(step))
    os.makedirs(folder, exist_ok=True)
    if images and chosen:
        from . import render
        sc = render.Scene(step)
        for x in chosen:
            p = render.crop(step, x["parts"][:20], os.path.join(folder, f"{x['id']}.png"), scene=sc)
            if p:
                x["image"] = p
    res = {"ok": True, "n_spots": len(sp), "spots": chosen, "kinds": _count(sp), "sigs": sig}
    with open(_path(step), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    md = [f"# Risk spots of {os.path.basename(core.side_base(step))}", "",
          "Answer each question with yes / no / unsure looking at its picture (parts red). The fine answer is in "
          "column 'fine'; any other answer goes to the verifier.", "", "| id | kind | parts | question | fine | image |",
          "|---|---|---|---|---|---|"]
    for x in chosen:
        md.append(f"| {x['id']} | {x['kind']} | {', '.join(x['parts'][:4])} | {x['question']} | {x['expect']} | "
                  f"{os.path.basename(x.get('image') or '')} |")
    with open(os.path.join(folder, "hotspots.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
    res.pop("sigs")
    res["file"] = _path(step)
    return res


def _count(sp):
    c = {}
    for x in sp:
        c[x["kind"]] = c.get(x["kind"], 0) + 1
    return c
