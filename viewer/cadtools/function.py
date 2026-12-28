"""Function and realism checks: geometry that is valid is not yet a product that works (leg press v1/v2 passed every
geometry check and were still unreal; docs/design-rules.md section 18).

    cad4ai function M.cad4ai      -> {"ok", "issues": [{"check", "part", "why", "level"}], "checked": {...}}

Five checks (the fifth, joints, is cadtools/joints.py: screw reach, single shear, crushed hollow sections), each returns issues with a short reason ("fail" = the machine cannot work, "warn" = look at it):
  path    every joint of <model>.motion.json: sweep the moving group from home to both ends of its range, it must not
          pass through another part; both ends must have a stop (a part that blocks one more step beyond the end).
          Ends that need none: the rest end of a press, a rotate without a range, "free" parts.
  limits  sizes against plausible bounds for the machine type (function_limits.json, extendable: ~/.CAD4Ai/
          function_limits.json and <model>.limits.json). The type comes from the top-level "machine" key of
          parts.json, else from the model name. No type -> no bounds (nothing is guessed).
  adjust  parts.json "adjust": {"how": "...", "parts": [prefixes of the locking parts], "hands": 1, "tools": false}
          (or just a string): an adjustment must work with one hand and no tool. A grub screw, a bolt, a nut or two
          linked pins as the lock is a fail.
  bricks  a model that is mostly plain boxes: custom parts that are 6-face boxes without a hole, a solid bar where a
          tube belongs, parts that touch nothing (not held), parts with no bolt/pin/seat of any kind.
text(res) condenses the result for the post-export hook and `verify`."""
import json
import math
import os
import re

from . import core, fsutil

PKG = os.path.dirname(os.path.abspath(__file__))
SKIP_TYPES = ("fastener", "bearing", "seal", "spring", "purchased", "electrical")
STD_NAME = re.compile(r"^\s*(ISO|DIN|EN|ČSN|CSN|ANSI|JIS|GB|NF)[ _]?\d", re.I)   # a catalogue part, not a drawn one
LOCKISH = re.compile(r"lock|pin|pawl|plunger|latch|catch|rack|ratchet|tooth|z[aá]mek|kol[ií]k|z[aá]padk", re.I)
TOOL_STD = re.compile(r"ISO\s*(4017|4014|4762|4026|4027|4028|4029|7380|10642|7045|7046)|DIN\s*(913|914|915|916|912|933|931|7380|7991)", re.I)
TOOL_WORD = re.compile(r"grub|set.?screw|stav[eě]c|imbus|hex|allen|bolt|šroub|sroub|screw|nut|matic|cross.?pin|p[řr][íi]čn|wrench", re.I)
FREE_WORD = re.compile(r"plunger|knob|handle|lever|wing|star|quick|spring.?pin|pull.?pin|detent|ratchet|pawl|clip|klik|p[áa]k|"
                       r"kol[íi]k.*p[ée]r|ru[čc]n|madl|kn[íi]fl|thumb|cam", re.I)


# ------------------------------------------------------------------------------------------------ helpers
def _read_json(f):
    try:
        with open(f, encoding="utf-8") as fh:
            return json.load(fh) or {}
    except (OSError, ValueError):
        return {}


def _parts_json(step):
    base = core.side_base(step)
    for c in (base + ".parts.json", core.variant_base(base) + ".parts.json"):
        if os.path.isfile(c):
            return _read_json(c)
    return {}


def _issue(check, part, why, level="warn"):
    return {"check": check, "part": part, "why": why, "level": level}


def _match(name, pats):
    return any(name == p or name.startswith(p) for p in pats)


# ------------------------------------------------------------------------------------------------ 1. path
def _sweep_steps(kind, lo, hi):
    n = 10 if kind in ("hinge", "rotate") else 12
    return [lo + (hi - lo) * i / n for i in range(n + 1)]


def _path_key(insts, geo, movers, j, kind, reach, moving):
    """What the answer for one joint depends on: its numbers, its parts, and everything that stands in the region of its way."""
    import hashlib
    from . import collide
    boxes = [geo.bb(m) for m in movers]
    if kind == "slide":      # only what the travel and the probe beyond its ends can meet
        go = [float(a) * v for v in (float(j.get("min", 0)) - 1.5, 0.0, float(j.get("max", 0)) + 1.5) for a in j["axis"]]
        lo = [min(b[k] for b in boxes) + min(go[k::3]) - .5 for k in range(3)]
        hi = [max(b[k + 3] for b in boxes) + max(go[k::3]) + .5 for k in range(3)]
    else:
        lo, hi = [min(b[k] for b in boxes) - reach for k in range(3)], [max(b[k + 3] for b in boxes) + reach for k in range(3)]
    near = sorted(f"{i.name}:{collide.fingerprint(i)}:{i.name in moving}:{i.flexible}" for i in insts
                  if all(geo.bb(i)[k] <= hi[k] and geo.bb(i)[k + 3] >= lo[k] for k in range(3)))
    what = [kind, j.get("name"), "(press)" in str(j.get("note")), [j.get(k) for k in ("type", "axis", "origin", "min", "max", "home", "parts")]]
    return hashlib.sha1((json.dumps(what, default=str) + "|".join(near)).encode()).hexdigest()[:24]


def path(step, motion_data=None, budget=None):
    """Motion paths of the joints in <model>.motion.json: free of other parts, with a stop at both ends."""
    from . import motion
    out = {"issues": [], "joints": 0, "stops": {}}
    data = motion_data if motion_data is not None else _read_json(motion.motion_file(step))
    joints = [j for j in data.get("joints", []) if j.get("axis") and j.get("origin")]
    if not joints:
        return out
    import numpy as np
    insts = core.load(step)
    geo = motion._Geo(insts)
    import time
    t0 = time.time()
    moving = {n for j in joints for n in j.get("parts", [])}
    store, ver, old, keep, mark = os.path.join(core.CACHE, "function_path", core.model_key(core.variant_base(step)) + ".json"), core.module_version(__name__), {}, {}, len(core.FAILS)
    try:
        with open(store, encoding="utf-8") as f:
            d = json.load(f)
        old = d["joints"] if d.get("v") == ver else {}
    except (OSError, ValueError, KeyError):
        pass
    for ch in data.get("chains") or []:      # energy-chain links follow the axis by themselves: no obstacles
        moving |= {n for link in ch.get("links", []) for n in link}
    moving |= {n for s in (data.get("springs") or []) + (data.get("belts") or []) for n in (s.get("part"), s.get("rod")) if n}      # a spring gives way, a belt runs along
    for j in joints:
        jt = j.get("type")
        d = j.get("drive") or {}
        if d.get("crank") or d.get("table") or "(linkage)" in str(j.get("note")):   # swept alone it would leave the linkage, whose own search ends at a collision
            continue
        if jt == "prismatic":
            jt = "press" if "(press)" in str(j.get("note")) else "slide"
        elif jt == "revolute":
            jt = "rotate" if "(rotate)" in str(j.get("note")) else "hinge"
        kind = {"press": "slide", "slide": "slide", "hinge": "hinge", "rotate": "rotate"}.get(jt)
        if kind is None:
            continue
        if budget and time.time() - t0 > budget:
            out["partial"] = True       # the hook has little time; `cad4ai function` runs the rest
            break
        names = j.get("parts") or []
        movers = [i for i in insts if i.name in names and not i.flexible]
        if not movers:
            continue
        origin, axis = np.array(j["origin"], float), np.array(j["axis"], float)
        lo, hi, home = float(j.get("min", 0)), float(j.get("max", 0)), float(j.get("home", 0) or 0)
        size = max(float(max(np.array(geo.bb(m)[3:]) - np.array(geo.bb(m)[:3]))) for m in movers)
        bb0 = geo.bb(movers[0])
        if kind == "slide":
            reach = abs(hi - home) + abs(lo - home) + size + 5      # the whole travel plus the probe beyond it
        else:
            reach = size * 3 + float(np.linalg.norm((np.array(bb0[:3]) + bb0[3:]) / 2 - origin))
        key = _path_key(insts, geo, movers, j, kind, reach, moving)
        if key in old:
            out["joints"] += 1
            out["issues"] += old[key]["issues"]
            out["stops"].update(old[key]["stops"])
            keep[key] = old[key]
            continue
        before, whole = len(out["issues"]), not out.get("partial")

        def run():      # one joint; unchanged ones (its parts, everything near its way, its limits) come from the store
            scenes = []
            for m in movers:
                sc = motion._Scene(geo, m, moving, reach)
                near = [(o, ob) for o, ob, h in sc.near if h <= motion.TOL]   # engaged parts (pin, shank, shaft) are no obstacles
                if near:
                    scenes.append((m, geo.bb(m), near, {o.name: h for o, _, h in sc.near}))
            out["joints"] += 1
            label = j["name"]
            # the 8 corners of each home box, to place its box at any pose without moving the solid
            corners = {m.name: np.array([[bb[i] for i in (0 if c & 1 == 0 else 3, 1 if c & 2 == 0 else 4, 2 if c & 4 == 0 else 5)]
                                         for c in range(8)]) for m, bb, _, _ in scenes}

            def box_at(m, v):
                c = corners[m.name]
                if kind == "slide":
                    c = c + axis * v
                else:
                    c = np.array([motion._rot_pt(p, origin, axis, v) for p in c])
                return list(c.min(axis=0)) + list(c.max(axis=0))

            def hit_at(v):
                for m, bb, near, _ in scenes:
                    bv = box_at(m, v)
                    cand = [t for t in near if motion._overlap(bv, t[1])]
                    if not cand:
                        continue
                    sh = motion._moved(m.shape, kind, origin, axis, v)
                    tb = core.bbox(sh, tight=False)
                    for o, ob in cand:
                        if motion._overlap(tb, ob) and motion._common(sh, o.shape) > motion.TOL:
                            return o.name
                return None

            if hi - lo < (0.2 if kind == "slide" else 0.5):
                out["issues"].append(_issue("path", label, f"{jt} has no travel ({lo}..{hi})", "fail"))
                return
            vs = _sweep_steps(kind, lo, hi)
            found = None
            for m, bb, near, _ in scenes:
                if budget and time.time() - t0 > 2 * budget:
                    out["partial"] = True
                    break
                needs = {}
                boxes = [box_at(m, v) for v in vs]
                for o, ob in near:
                    ovl = [i for i, bx in enumerate(boxes) if motion._overlap(bx, ob)]
                    if len(ovl) == len(vs):      # a guide (rail, bore): in touch all along, three poses are enough
                        ovl = [0, len(vs) // 2, len(vs) - 1]
                    for i in ovl:
                        needs.setdefault(i, []).append((o, ob))
                for i in sorted(needs):
                    if found and vs[i] >= found[0]:
                        break
                    sh = motion._moved(m.shape, kind, origin, axis, vs[i])
                    tb = core.bbox(sh, tight=False)
                    for o, ob in needs[i]:
                        if motion._overlap(tb, ob) and motion._common(sh, o.shape) > motion.TOL:
                            found = (vs[i], o.name)
                            break
                    if found and found[0] == vs[i]:
                        break
            if found:
                h, v = found[1], found[0]
                soft = LOCKISH.search(h)    # a pin / pawl / rack that retracts or has a notch: look at it, not a fault
                out["issues"].append(_issue("path", label, f"passes through {h} at {round(v, 1)}" +
                                            (" (lock element: fine only if it retracts or the part has a notch)" if soft else ""),
                                            "warn" if soft else "fail"))
            # stops: one probe step beyond each end must be blocked (rest end of a press and an unlimited rotate excepted)
            probe = (1.0 if kind == "slide" else 2.0)
            ends = {"max": hi + probe, "min": lo - probe}
            if jt == "press":
                ends.pop("min")
            if kind != "slide" and (hi - lo) >= 359:      # a full turn needs no stop, also in a hand-written motion.json
                ends = {}
            stops = {}
            if budget and time.time() - t0 > 2 * budget:
                out["partial"] = True
                ends = {}
            for e, v in ends.items():
                stops[e] = hit_at(v)
                if not stops[e]:
                    out["issues"].append(_issue("path", label, f"no stop at the {e} end ({lo if e == 'min' else hi}): nothing "
                                                f"blocks it {probe:g} beyond - add a stop or the user sees it fall out", "warn"))
            out["stops"][label] = stops
        run()
        if whole and not out.get("partial") and len(core.FAILS) == mark:
            keep[key] = {"issues": out["issues"][before:], "stops": {j["name"]: out["stops"][j["name"]]} if j["name"] in out["stops"] else {}}
    if keep.keys() != old.keys():
        keep = {**{k: v for k, v in list(old.items())[-200:]}, **keep}      # an undone change finds its answer again
        fsutil.atomic_write(store, json.dumps({"v": ver, "joints": keep}, ensure_ascii=False))
    return out


# ------------------------------------------------------------------------------------------------ 2. limits
def _load_table(step):
    from .function_limits import TABLE
    tab = json.loads(json.dumps(TABLE))
    for f in (os.path.join(os.path.expanduser("~"), ".CAD4Ai", "function_limits.json"),
              core.variant_base(core.side_base(step)) + ".limits.json"):
        extra = _read_json(f)
        for k, v in (extra.get("machines") or {}).items():
            tab.setdefault("machines", {}).setdefault(k, {"rules": []})
            if "aliases" in v:
                tab["machines"][k]["aliases"] = sorted(set(tab["machines"][k].get("aliases", [])) | set(v["aliases"]))
            tab["machines"][k]["rules"] = tab["machines"][k].get("rules", []) + list(v.get("rules", []))
    return tab


def machine_type(step, pj=None):
    pj = pj if pj is not None else _parts_json(step)
    tab = _load_table(step)
    m = pj.get("machine")
    if m:
        m = str(m).lower()
        for k, v in tab.get("machines", {}).items():
            if m == k or m in [a.lower() for a in v.get("aliases", [])]:
                return k, tab
        return None, tab
    stem = os.path.basename(core.side_base(step)).lower().split("@")[0]
    for k, v in tab.get("machines", {}).items():
        if any(a.lower() in stem for a in [k] + v.get("aliases", [])):
            return k, tab
    return None, tab


def _measure(rule, d, motion_data, floor, mass_total):
    """Value of one rule, or None when its parts do not exist. d = digest parts."""
    pat = re.compile(rule.get("part", "$^"), re.I)
    sel = [p for p in d if pat.search(p["name"])]
    m = rule["measure"]
    if m == "mass_kg":
        return mass_total / 1000.0 if not rule.get("part") else (sum(p["mass_g"] for p in sel) / 1000.0 if sel else None)
    if m == "travel":
        js = [j for j in motion_data.get("joints", []) if pat.search(j["name"])]
        return max((j["max"] - j["min"] for j in js), default=None)
    if not sel:
        return None
    if rule.get("each"):     # worst part: the one furthest outside the bounds
        vals = [_measure(dict(rule, each=False, part="^" + re.escape(p["name"]) + "$"), d, motion_data, floor, mass_total)
                for p in sel]
        lo_b, hi_b = rule.get("min", -math.inf), rule.get("max", math.inf)
        bad = [v for v in vals if v is not None and not lo_b <= v <= hi_b]
        return (bad or [v for v in vals if v is not None] or [None])[0]
    lo = [min(p["min"][k] for p in sel) for k in range(3)]
    hi = [max(p["max"][k] for p in sel) for k in range(3)]
    ext = sorted(h - l for h, l in zip(hi, lo))
    if m == "top_z":
        return hi[2] - floor
    if m == "bottom_z":
        return lo[2] - floor
    if m in ("size_x", "size_y", "size_z"):
        return hi["xyz".index(m[-1])] - lo["xyz".index(m[-1])]
    if m == "grip_dia":      # a round grip: its smallest extent (cross-section)
        return ext[0]
    if m == "spread":        # distance of the outermost matching parts, horizontal
        cs = [((p["min"][0] + p["max"][0]) / 2, (p["min"][1] + p["max"][1]) / 2) for p in sel]
        return max((math.dist(a, b) for a in cs for b in cs), default=0.0)
    return None


def limits(step, d=None, motion_data=None, pj=None):
    from . import digest, motion
    out = {"issues": [], "machine": None, "rules": 0}
    pj = pj if pj is not None else _parts_json(step)
    mach, tab = machine_type(step, pj)
    out["machine"] = mach
    if not mach:
        return out
    parts = (d or digest.digest(step))["parts"]
    motion_data = motion_data if motion_data is not None else _read_json(motion.motion_file(step))
    floor = min(p["min"][2] for p in parts)
    mass = sum(p["mass_g"] for p in parts)
    for rule in tab["machines"][mach].get("rules", []):
        v = _measure(rule, parts, motion_data, floor, mass)
        if v is None:
            continue
        out["rules"] += 1
        lo, hi = rule.get("min", -math.inf), rule.get("max", math.inf)
        if not lo <= v <= hi:
            unit = rule.get("unit", "mm")
            out["issues"].append(_issue("limits", rule.get("label", rule["measure"]),
                                        f"{round(v, 1)} {unit} outside {lo if lo > -math.inf else '-'}..{hi if hi < math.inf else '-'} "
                                        f"{unit} for {mach}: {rule.get('why', '')}".rstrip(": "),
                                        rule.get("level", "warn")))
    return out


# ------------------------------------------------------------------------------------------------ 3. adjust
def adjust(step, pj=None):
    """Adjustments (parts.json "adjust") work with one hand and without a tool."""
    pj = pj if pj is not None else _parts_json(step)
    info = pj.get("parts", {}) or {}
    out = {"issues": [], "adjustments": 0}
    for name, v in info.items():
        a = (v or {}).get("adjust")
        if a is None or a is False:
            continue
        out["adjustments"] += 1
        a = {"how": a} if isinstance(a, str) else dict(a)
        how = str(a.get("how", ""))
        locks = list(a.get("parts", []) or [])
        texts = [how] + [f"{k} {(info[k] or {}).get('standard', '')}" for k in info if _match(k, locks)]
        if not how and not locks:
            out["issues"].append(_issue("adjust", name, "marked adjustable but says nothing about how it is operated "
                                        "(add 'how' or 'parts')"))
            continue
        why = []
        if a.get("tools") is True:
            why.append("declared as needing a tool")
        for t in texts:
            if TOOL_STD.search(t) or (TOOL_WORD.search(t) and not FREE_WORD.search(t)):
                why.append(f"locked by '{t.strip()[:40]}' (needs a tool)")
        try:
            hands = int(a.get("hands", 1))
        except (TypeError, ValueError):
            hands = 1
        if hands > 1 or re.search(r"two|both|linked|together|dv[ěe]|oba", how, re.I):
            why.append("needs more than one hand / two linked actions")
        if why:
            out["issues"].append(_issue("adjust", name, "; ".join(dict.fromkeys(why)) +
                                        " - one spring plunger or one handle, from the seat, no tool", "fail"))
    return out


# ------------------------------------------------------------------------------------------------ 4. bricks
def bricks(step, d=None, att=None, pj=None):
    """Boxes instead of a mechanism: plain box parts, solid bars, parts that touch nothing."""
    from . import attach, digest
    d = d or digest.digest(step)
    pj = pj if pj is not None else _parts_json(step)
    info = pj.get("parts", {}) or {}
    out = {"issues": [], "custom": 0, "boxes": 0}
    custom = []
    for p in d["parts"]:
        t = p.get("type") or (core._info_for(info, p["name"]) or {}).get("type")
        if t in SKIP_TYPES or STD_NAME.match(p["name"]):
            continue
        custom.append(p)
    out["custom"] = len(custom)
    boxes, bars = [], []
    for p in custom:
        f = p.get("faces") or {}
        sz = sorted(p["size"])
        bbv = sz[0] * sz[1] * sz[2]
        plain = bool(bbv) and set(f) <= {"plane"} and sum(f.values()) == 6 and p["vol"] >= 0.97 * bbv
        if not plain:
            continue
        boxes.append(p["name"])
        if sz[2] >= 6 * sz[1] and sz[0] >= 25 and sz[1] >= 25:
            bars.append((p["name"], sz))
    out["boxes"] = len(boxes)
    for n, sz in bars[:6]:
        out["issues"].append(_issue("bricks", n, f"solid bar {sz[0]:.0f}x{sz[1]:.0f}x{sz[2]:.0f} mm: a real frame member "
                                    "is a tube / profile (rtube, mitred ends)"))
    if len(custom) >= 8 and len(boxes) >= 3 and len(boxes) >= 0.4 * len(custom):
        out["issues"].append(_issue("bricks", f"{len(boxes)}/{len(custom)} custom parts",
                                    "plain boxes (6 faces, no hole, no radius): " + ", ".join(boxes[:6]) +
                                    " - a mechanism has holes, seats, radii"))
    if len(d["parts"]) > 1:
        try:
            att = att if att is not None else attach.attach(step)
            fl = [n for n in att.get("floating", []) if n in {p["name"] for p in custom}]
            if len(fl) > 0.5 * len(custom):
                out["layout"] = True    # most parts touch nothing: a catalogue / part layout, not an assembly
            elif fl:
                out["issues"].append(_issue("bricks", ", ".join(fl[:6]), f"{len(fl)} part(s) with no holder, no seat, "
                                            "no touch to any other part", "fail"))
        except Exception as e:  # noqa: BLE001
            out["attach_error"] = f"{type(e).__name__}"
    return out


# ------------------------------------------------------------------------------------------------ all
def _user_limits_stamp():
    return core._stamp(os.path.join(os.path.expanduser("~"), ".CAD4Ai", "function_limits.json"))


def check(step, max_parts=400, budget=None):
    """All four checks in one dict; cached per model version."""
    def go():
        from . import digest, motion
        d = digest.digest(step)
        pj = _parts_json(step)
        md = _read_json(motion.motion_file(step))
        res = {"ok": True, "issues": [], "checked": {}, "errors": []}
        try:
            r = path(step, md, budget)
            res["issues"] += r["issues"]
            res["checked"]["path"] = f"{r['joints']} joints" + (", PARTIAL (time budget): run `cad4ai function`" if r.get("partial") else "")
        except Exception as e:  # noqa: BLE001
            res["checked"]["path"] = f"error: {type(e).__name__}: {e}"
            res["errors"].append(f"path: {type(e).__name__}: {e}")
        r = limits(step, d, md, pj)
        res["issues"] += r["issues"]
        res["checked"]["limits"] = f"{r['machine']}: {r['rules']} rules" if r["machine"] else "no machine type"
        r = adjust(step, pj)
        res["issues"] += r["issues"]
        res["checked"]["adjust"] = f"{r['adjustments']} adjustments"
        if d["parts_n"] <= max_parts:
            try:
                from . import joints
                r = joints.check(step, budget)
                res["issues"] += r["issues"]
                res["checked"]["joints"] = ", ".join(f"{k} {v}" for k, v in r["checked"].items())
                if r.get("complete") is False:
                    res["errors"].append(f"joints: {r['unverified_n']} computation(s) failed ({'; '.join(r['unverified'][:2])})")
            except Exception as e:  # noqa: BLE001
                res["checked"]["joints"] = f"error: {type(e).__name__}: {e}"
                res["errors"].append(f"joints: {type(e).__name__}: {e}")
            r = bricks(step, d, None, pj)
            res["issues"] += r["issues"]
            res["checked"]["bricks"] = (f"{r['boxes']} boxes of {r['custom']} custom parts" +
                                        (", layout (not an assembly)" if r.get("layout") else ""))
        if not ((md or {}).get("joints")):      # nothing moves, though parts are there that exist only to let something move
            res["still"] = sorted({core.variant_base(p["name"]).split("#")[0] for p in d["parts"]
                                   if p.get("type") == "bearing" or MOVER.search(p["name"])})
        # a check that crashed is neither a pass nor a found fault: the result is incomplete (not ok, not cached)
        res["complete"] = not res["errors"]
        res["ok"] = res["complete"] and not any(i["level"] == "fail" for i in res["issues"])
        return res
    return core.cached(step, "function", f"v3:b{budget}:m{max_parts}:{core.side_stamp(step, '.motion.json', '.limits.json')}:{_user_limits_stamp()}:" +
                       core.module_version(__name__), go)


MOVER = re.compile(r"lo[zž]isk|bearing|ozuben|(?<![a-z])gear(?!box.?case)|pastorek|pinion|(?<![a-z])pant(?![a-z])|z[aá]v[eě]s|hinge|carriage|voz[ií]k|"
                   r"ball.?screw|kladk|pulley|řemenic|remenic|belt(?![a-z])|kliku|klik[ay](?![a-z])|crank", re.I)


def text(res):
    """The lines of the report, and what was not judged: a machine whose motion nobody described is no working one yet."""
    L = _text(res)
    if (res or {}).get("still"):
        s = res["still"]
        L.append(f"function: motion NOT judged: no part has a \"motion\" key in parts.json, yet these are made to move: {', '.join(s[:4])}"
                 + (f" and {len(s) - 4} more" if len(s) > 4 else ""))
    return L


def _text(res):
    """Condensed lines for the hook report: one line when fine, else one line per issue (max 6)."""
    if not res:
        return []
    if res.get("complete") is False:
        return [f"function: INCOMPLETE, a check crashed (not a pass): " + "; ".join(res["errors"][:3])] + [f"  [{i['check']}/{i['level']}] {i['part']}: {i['why']}" for i in res["issues"][:4]]
    if not res["issues"]:
        done = [f"{k}: {v}" for k, v in res["checked"].items() if not re.match(r"0 |no machine", str(v)) and (not re.search(r" \d+ checked", str(v)) or re.search(r" [1-9]\d* checked", str(v)))]
        return ["function: OK (" + ", ".join(done) + ")" if done else "function: nothing checked (no motion, no \"adjust\" and no machine type: whether it works is not judged)"]
    stops = [i for i in res["issues"] if i["why"].startswith("no stop at")]
    rest = [i for i in res["issues"] if i not in stops]
    L = [f"function: {len(res['issues'])} issue(s) - valid geometry is not a working product"]
    for i in sorted(rest, key=lambda i: i["level"] != "fail")[:5]:
        L.append(f"  [{i['check']}/{i['level']}] {i['part']}: {i['why']}")
    if stops:
        L.append("  [path/warn] no end stop (max/min): " + ", ".join(dict.fromkeys(i["part"] for i in stops)) +
                 " - add a stop or the part runs out of its guide")
    return L
