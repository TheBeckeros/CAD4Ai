"""Read-only report of a model for the viewer's Checks window: what the hooks told Claude, structured.

Nothing is recomputed that is already cached (digest, collisions); nothing is changed (no "remember",
no guard update, no parts.json writing) - so opening the window never shifts what the next diff shows.
"""
import json
import os

from . import core


def _script_for(step):
    from .guard import _script_for as sf
    try:
        return sf(step)
    except OSError:
        return None


def assembly(step, parts_n, max_parts=5000):
    """The findings of the assembly checks as text lines: what holds every part, can every screw come out, the insight
    inspector (level 0), shaft parts held and fittable, function and motion paths. One that fails says so in its line."""
    if not 1 < parts_n <= max_parts:
        return []
    from . import alike, attach, effort, function, hazard, loads, make, retain, stand, tolerance
    from .insight import inspector

    def inspect():
        r = inspector.inspect_model(step, level=0)   # islands without an anchor, split parts, cuts
        return inspector.text(r, os.path.basename(r["report"]))
    out = []
    # attach reads the contact pairs the collision check already has (0.2 s on 1143 parts); access keeps each fastener's
    # result while it and the parts around it are unchanged (a big machine pays its ~60 s once, later exports only the
    # fasteners near what changed)
    for name, run in (("shapes", lambda: alike.text(step)),
                      ("attach / access", lambda: attach.text(step, attach.attach(step), attach.access(step))),
                      ("inspect", inspect),
                      ("assembly", lambda: assembled(step) if parts_n <= 150 else []),
                      ("reach", lambda: tools(step) if parts_n <= 150 else []),
                      ("effort", lambda: effort.after(step)),
                      ("stand", lambda: stand.fault(step) if parts_n <= 150 else []),
                      ("loads", lambda: loads.after(step) if parts_n <= 400 else []),
                      ("hazard", lambda: hazard.text(hazard.check(step), 3) if parts_n <= 400 else []),
                      ("make", lambda: make.after(step)),
                      ("tolerance", lambda: tolerance.after(step) if parts_n <= 400 else []),
                      ("retain", lambda: retain.text(retain.retain(step))),
                      ("function", lambda: function.text(function.check(step, budget=20)) if parts_n <= 400 else [])):
        try:
            out += run()
        except Exception as e:  # noqa: BLE001 - one broken check must not hide the others
            out.append(f"({name} skipped: {type(e).__name__}: {e})")
    return out


def assembled(step):
    """Can it be put together? Only what cannot is worth a line (assemble.py; larger models: `cad4ai assembly`)."""
    from . import _block, assemble
    if not _block.ready():      # compiled once per version of the plugin, in the background of a session's start: no export waits for it
        return ["assembly: not judged yet, the check is being prepared (once per version); with a later export, or now: cad4ai assembly M"]
    r = assemble.assembly(step, limit=1)
    if not r["locked"]:
        return []
    names = ", ".join(r["locked"][:6]) + (" …" if len(r["locked"]) > 6 else "")
    if r.get("because"):                                      # one part shuts the others in
        welded = next((w for w in r.get("weldments") or [] if r["because"][0] in w), None)
        names = f"{', '.join(r['because'])} shut(s) in the others" + (f" ({r['because'][0]} is welded to {', '.join(x for x in welded if x != r['because'][0][:99])[:80]})" if welded else "")
    return [f"assembly: {len(r['locked'])} part(s) cannot be put in or taken out as modelled: {names} (base {r['base']}; straight moves only: "
            "a part that is tilted in, or bends, is reported too). Look: cad4ai assembly M"]


def tools(step):
    """Only screws no tool can turn; the rest: `cad4ai reach`. Its kernel is prepared with that of the assembly check, which says when it is not."""
    from . import _block, reach
    if not _block.ready():
        return []
    r = reach.check(step)
    h = reach.hands(step)
    return (reach.text(r) if any(b["kind"] == "design" for b in r["blocked"]) else []) + (reach.hand_text(h) if h["blocked"] else [])


def build(step, full=False):
    """`full`: the assembly checks as well, as the hook runs them after an export (minutes on a big new model)."""
    from . import digest, collide, guard, lint, libscan, expect
    d = digest.digest(step)
    prev = digest.previous(step)
    out = {"ok": True, "model": step, "name": os.path.basename(step), "parts_n": d["parts_n"], "size": d["size"],
           "mass_g": d["mass_g"], "invalid": d["invalid"], "diff": digest.diff(prev, d) if prev else [],
           "parts": [{"name": p["name"], "size": p["size"], "mass_g": p["mass_g"], "type": p.get("type", ""),
                      "material": p.get("material", ""), "holes": sum(g["n"] for g in p.get("holes", []))}
                     for p in d["parts"][:2000]]}
    # expect() results of the run that produced this file
    try:
        with open(expect.result_file(step), encoding="utf-8") as f:
            ex = json.load(f)
        if ex.get("key") == core.file_key(step):
            out["expect"] = {"text": ex["text"], "ok": ex["ok"], "n": ex["n"], "deferred": ex.get("deferred", [])}
    except (OSError, ValueError, KeyError):
        pass
    # collisions (cached; the hook computed them already in most cases)
    if 1 < d["parts_n"] <= 5000:
        c = collide.check(step, 0.0)
        out["collisions"] = {k: c[k] for k in ("collisions", "fastener_overlaps", "expected_fastener_overlaps",
                                               "flexible_contacts", "expected_flexible_contacts", "self_overlaps",
                                               "touching_n", "pairs_checked", "pairs_reused", "unverified_n", "unverified") if k in c}
        res = []
        for rule in (out.get("expect") or {}).get("deferred", []):
            names = None if rule["names"] == ["*"] else rule["names"]
            cc = c if not names else collide.check(step, 0.0, names)
            good, bad = collide.rule_verdict(cc, rule.get("ignore", True))
            res.append({"rule": ",".join(rule["names"]) + ".no_collisions", "ok": good, "bad": bad})
        out["expect_deferred"] = res
    # guard verdict stored for exactly this version
    try:
        with open(guard._state(step), encoding="utf-8") as f:
            g = json.load(f)
        if g.get("key") == core.file_key(step):
            out["guard"] = g.get("result", [])
    except (OSError, ValueError):
        pass
    script = _script_for(step)
    if script:
        out["script"] = script
        out["lint"] = [{"line": ln, "level": lv, "msg": m} for ln, lv, m in lint.lint(script)]
    key = core.variant_base(os.path.abspath(step)).lower()
    out["candidates"] = [c for c in libscan.listing(("new", "suggested")) if key in c.get("models", [])][:20]
    out["parts_json"] = core.parts_info(step)
    if full:
        out["assembly"] = assembly(step, d["parts_n"])
    return out


def variants(step):
    """All exact design variants of a model, keeping the newest file for each stem."""
    from . import digest, collide, native
    base = core.variant_base(core.side_base(step))
    folder, base_name = os.path.split(base)
    found = {}
    for name in os.listdir(folder or "."):
        stem, ext = os.path.splitext(name)
        if stem != base_name and not stem.startswith(base_name + "@"):
            continue
        f = os.path.join(folder, name)
        is_native = ext.lower() == native.EXT
        if (is_native and native.is_native(f)) or (ext.lower() in (".step", ".stp") and os.path.isfile(f)):
            try:
                mtime = os.stat(os.path.join(f, native.MANIFEST) if is_native else f).st_mtime_ns
            except FileNotFoundError:
                continue
            candidate = (mtime, is_native, f)
            if stem not in found or candidate > found[stem]:
                found[stem] = candidate
    rows = []
    for stem in sorted(found):
        _, _, f = found[stem]
        try:
            d = digest.digest(f)
            c = collide.check(f, 0.0) if 1 < d["parts_n"] <= 5000 else {"collisions": []}
            ex = None
            from . import expect
            try:
                with open(expect.result_file(f), encoding="utf-8") as fh:
                    e = json.load(fh)
                ex = f"{e['ok']}/{e['n']}" if e.get("key") == core.file_key(f) else None
            except (OSError, ValueError, KeyError):
                pass
            label = os.path.splitext(os.path.basename(f))[0].split("@", 1)[1] if "@" in os.path.basename(f) else "(main)"
            rows.append({"file": f, "label": label, "parts": d["parts_n"], "size": d["size"], "mass_g": d["mass_g"],
                         "invalid": len(d["invalid"]), "collisions": len(c["collisions"]), "unverified": c.get("unverified_n", 0),
                         "expect": ex})
        except Exception as e:  # noqa: BLE001
            rows.append({"file": f, "label": os.path.basename(f), "error": f"{type(e).__name__}: {e}"})
    return {"ok": True, "variants": rows}


def save_parts_json(step, updates):
    """Merge {part: {key: value}} into <model>.parts.json (empty value removes the key)."""
    p = core.variant_base(core.side_base(step)) + ".parts.json"
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    parts = data.setdefault("parts", {})
    for name, kv in (updates or {}).items():
        e = parts.setdefault(name, {})
        for k, v in kv.items():
            if k not in ("type", "material", "standard", "subassembly"):
                continue
            if v in (None, ""):
                e.pop(k, None)
            else:
                e[k] = str(v)
        if not e:
            parts.pop(name, None)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return {"ok": True, "file": p, "parts": len(parts)}
