"""cad4ai set: change one field of <model>.parts.json without a load-edit-dump script (the self-enhance analysis
counted 66 such scripts). Validated against the conventions, written atomically, the changed entry printed.

    cad4ai set M.cad4ai parts PART type=fastener standard="ISO 4017 M5x16" material=S235 subassembly=Frame/Cover
    cad4ai set M.cad4ai parts PART material=          # an empty value removes the key (an empty entry goes away)
    cad4ai set M.cad4ai motion DOOR_ hinge range=-90,90 with=DOOR_,LOCK_ home=80 axis=-Z
    cad4ai set M.cad4ai motion DOOR_ none             # the part no longer moves
    cad4ai set M.cad4ai model layout=catalog machine=mill      # top-level keys

Motion is never written into <model>.motion.json: that file is generated from the parts.json "motion" keys on every
rebuild, and a hand edit would stop that (it becomes "hand-written"). `set ... motion` writes the key into parts.json
and regenerates motion.json at once.
"""
import json
import os
import re

from . import core, fsutil

PART_KEYS = ("type", "subassembly", "standard", "material", "motion", "adjust", "with")
MODEL_KEYS = ("layout", "machine", "adjust", "notes")
MOTION_KEYS = ("axis", "origin", "range", "max", "travel", "home", "with", "ignore", "pin", "on", "drive", "group",
               "rod", "slider", "rod_with", "slider_with")
LIST_KEYS = ("with", "ignore")
NUM_LISTS = ("range", "origin")
FASTENER_NAME = re.compile(r"(?:^|_)(?:M\d|SCREW|BOLT|NUT|RIVET|PIN|SROUB|MATIC|NYT|KOLIK)|ISO ?\d{3,5}|DIN ?\d{2,5}", re.I)


def _conventions():
    """part types and motion kinds from docs/conventions.md (the one place that states them)."""
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs", "conventions.md")
    try:
        with open(p, encoding="utf-8") as f:
            m = re.search(r"```json\s*(\{.*?\})\s*```", f.read(), re.S)
        d = json.loads(m.group(1))
        return d["part_types"], d["motions"]
    except (OSError, ValueError, AttributeError, KeyError):
        return (["custom", "fastener", "bearing", "seal", "spring", "purchased", "electrical", "other"],
                ["press", "rotate", "hinge", "slide", "free"])


def _value(k, v):
    v = v.strip()
    if v == "":
        return None
    if k in LIST_KEYS:
        return [x.strip() for x in v.split(",") if x.strip()]
    if k in NUM_LISTS or (k == "axis" and "," in v):
        return [float(x) for x in v.split(",")]
    if k in ("home", "max", "travel"):
        return float(v)
    if k == "drive":
        return json.loads(v)
    return v


def _kv(items):
    out = {}
    for it in items:
        if "=" not in it:
            raise ValueError(f"'{it}' is not key=value")
        k, v = it.split("=", 1)
        out[k.strip()] = v
    return out


def _path(step):
    return core.variant_base(core.side_base(step)) + ".parts.json"


def _load(p):
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def set_fields(step, scope, name=None, items=()):
    try:
        return _set_fields(step, scope, name, items)
    except ValueError as e:   # a malformed key=value / number: say so, nothing written
        return {"ok": False, "error": str(e)}


def _set_fields(step, scope, name=None, items=()):
    types, kinds = _conventions()
    p = _path(step)
    with fsutil.locked(p):
        data = _load(p)
        parts = data.setdefault("parts", {})
        warn = []
        if scope == "model":
            kv = _kv(([name] if name else []) + list(items))
            for k, v in kv.items():
                if k not in MODEL_KEYS:
                    return {"ok": False, "error": f"model key '{k}': one of {', '.join(MODEL_KEYS)}"}
                if k == "layout" and v not in ("", "catalog", "assembly"):
                    return {"ok": False, "error": "layout is catalog or assembly"}
                if v == "":
                    data.pop(k, None)
                else:
                    data[k] = v
            changed = {k: data.get(k) for k in kv}
        elif scope in ("parts", "motion"):
            if not name:
                return {"ok": False, "error": f"set {scope} needs a part name (or name prefix)"}
            e = parts.setdefault(name, {})
            if scope == "motion":
                items = list(items)
                if not items:
                    return {"ok": False, "error": f"set motion NAME {'|'.join(kinds)}|none [key=value ...]"}
                kind = items.pop(0)
                if kind == "none":
                    e.pop("motion", None)
                else:
                    from .motion import KINDS
                    if kind.lower() not in KINDS:
                        return {"ok": False, "error": f"motion '{kind}': one of {', '.join(kinds)}"}
                    kv = _kv(items)
                    bad = [k for k in kv if k not in MOTION_KEYS]
                    if bad:
                        return {"ok": False, "error": f"motion key(s) {bad}: one of {', '.join(MOTION_KEYS)}"}
                    m = {"type": kind}
                    m.update({k: _value(k, v) for k, v in kv.items() if _value(k, v) is not None})
                    e["motion"] = m if len(m) > 1 else kind
                    for k in ("axis", "range", "with", "home", "origin"):   # loose copies next to "motion": now inside it
                        e.pop(k, None)
                    if FASTENER_NAME.search(name) or e.get("type") == "fastener":
                        warn.append(f"{name} looks like a fastener: screws, nuts, pins never move on their own "
                                    "(put them into the moving part's with=)")
            else:
                kv = _kv(items)
                for k, v in kv.items():
                    if k not in PART_KEYS:
                        return {"ok": False, "error": f"part key '{k}': one of {', '.join(PART_KEYS)}"}
                    val = _value(k, v)
                    if k == "type" and val is not None and val not in types:
                        return {"ok": False, "error": f"type '{val}': one of {', '.join(types)}"}
                    if k == "motion" and val is not None and val.lower() not in kinds + ["none"]:
                        return {"ok": False, "error": f"motion '{val}': one of {', '.join(kinds)} (details: set motion)"}
                    if val is None or val == "none":
                        e.pop(k, None)
                    else:
                        e[k] = val
            if not e:
                parts.pop(name, None)
            changed = {name: parts.get(name)}
            if name in parts and not any(i.name.startswith(name) or i.owner.startswith(name) for i in core.load(step)):
                warn.append(f"no part named or starting with '{name}' in the model")
        else:
            return {"ok": False, "error": "set M.cad4ai parts|motion|model ..."}
        fsutil.atomic_write(p, json.dumps(data, ensure_ascii=False, indent=1))
    out = {"ok": True, "file": p, "changed": changed}
    if warn:
        out["warnings"] = warn
    if scope == "motion" or (scope == "parts" and "motion" in " ".join(items)):
        try:
            from . import motion
            r = motion.ensure(step)
            if not (r or {}).get("same"):
                from .sc import bridge
                if bridge.enabled(step):
                    bridge.start_sync(step)   # no export follows: the joints in SolidCraft change now
            if r:
                out["motion"] = {k: r.get(k) for k in ("ok", "joints", "notes", "error", "skipped") if r.get(k) is not None}
        except Exception as ex:  # noqa: BLE001 - the parts.json change stands; motion follows on the next rebuild
            out["motion"] = {"ok": False, "error": f"{type(ex).__name__}: {ex}"}
    return out
