"""<model>.motion.json as SolidCraft joints, <model>.explode.json as one of its exploded views.

What moves together is a group: it gets parts files of its own (writer.chunks), and the joints join those files in the
person's design (bridge._join). So a joint works on a model of any size, and a change of one part is still the reading
of one small file. Nothing here talks to SolidCraft or reads geometry: `plan` turns the JSON into groups and joints.

Carried over: revolute and prismatic joints with limits and home pose, `parent`, `drive` (a ratio as a motion link, a
crank linkage as a closed loop), `free` parts (loose, held by nothing), energy chains as a rigid part of their carrier.
Not carried over: how an energy chain bends."""
import json
import math
import os

KINDS = {"revolute": "revolute", "prismatic": "slider"}
VIEW = "CAD4Ai disassembly"


def _read(model, kind):
    try:
        with open(os.path.splitext(model)[0] + f".{kind}.json", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _unit(v):
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n > 1e-12 else None


def _vec(v):
    """Three finite numbers, or None."""
    try:
        v = [float(x) for x in v]
    except (TypeError, ValueError):
        return None
    return v if len(v) == 3 and all(map(math.isfinite, v)) else None


def frame(origin, z):
    """A joint's frame in model coordinates; `x` is given too, so both sides of a joint get the same one."""
    x = _unit([z[1], -z[0], 0.0] if abs(z[2]) < 0.9 else [0.0, z[2], -z[1]])
    return {"origin": list(origin), "z": list(z), "x": x}


def _chain(defs, name, key):
    """`name` and what it hangs on through `key`, or None when that goes in a circle."""
    seen = []
    while name in defs:
        if name in seen:
            return None
        seen.append(name)
        name = key(defs[name])
    return seen


def _usable(data):
    """({name: joint}, [names that cannot be carried over])."""
    ok, skipped = {}, []
    for j in data.get("joints") or []:
        if not isinstance(j, dict) or not j.get("name"):
            continue
        free = j.get("type") == "free"
        axis = _unit(_vec(j.get("axis")) or [0.0]) if not free else None
        if free or (j.get("type") in KINDS and axis and _vec(j.get("origin"))):
            ok[str(j["name"])] = {**j, "axis": axis}
        else:
            skipped.append(str(j["name"]))
    while True:   # a joint carried by one that is left out cannot be made either
        bad = [n for n, j in ok.items() if j.get("parent") and (j["parent"] not in ok
                                                                or _chain(ok, n, lambda j: j.get("parent")) is None)]
        if not bad:
            return ok, skipped
        skipped += bad
        for n in bad:
            ok.pop(n)


def _source(ok, j):
    """The joint that drives `j`, or None."""
    d = j.get("drive")
    s = d.get("joint") if isinstance(d, dict) else None
    return s if s in ok and ok[s]["type"] != "free" else None


def plan(model, instances):
    """({part: group}, joints, skipped names) of the model's motion.json. `instances`: [(part, its solid names)].

    A group is named after its joint. joints: [{"name", "group", "parent": group or None (the fixed part of the model),
    "kind": slider | revolute | free | pin, "at": frame, "limits": [lo, hi] or None, "link": [driver, ratio, offset],
    "loop": True for what a crank moves}], parents first; values count from the pose the model is saved in, in mm and degrees."""
    data = _read(model, "motion")
    ok, skipped = _usable(data)
    if not ok:
        return {}, [], skipped
    part = {}   # motion.json names a solid or the whole instance
    for label, names in instances:
        part.update(dict.fromkeys(names, label))
    part.update({label: label for label, _ in instances})
    group = {}
    for n, j in ok.items():   # two joints that name one part: the last one moves it, as in the viewer
        group.update({part[str(p)]: n for p in j.get("parts") or [] if str(p) in part})
    for c in data.get("chains") or []:   # a chain rides on its carrier as it is
        if isinstance(c, dict) and c.get("carrier") in ok:
            for p in [p for link in c.get("links") or [] for p in link] + list(c.get("cables") or []):
                if part.get(str(p)) and part[str(p)] not in group:
                    group[part[str(p)]] = c["carrier"]
    filled = set(group.values())
    if len(group) == len(instances) and any(j["type"] != "free" and not j.get("parent") for j in ok.values()):
        return {}, [], skipped + list(ok)   # nothing stands still: there is nothing to join the first part to

    def carrier(j):   # a joint without parts of its own is passed over
        p = j.get("parent")
        while p and p not in filled:
            p = ok[p].get("parent")
        return p or None
    out = []
    for n in sorted((n for n in ok if n in filled), key=lambda n: len(_chain(ok, n, lambda j: j.get("parent")))):
        j = ok[n]
        if j["type"] == "free":
            out.append({"name": n, "group": n, "parent": None, "kind": "free"})
            continue
        home, lo, hi = float(j.get("home") or 0.0), j.get("min"), j.get("max")
        row = {"name": n, "group": n, "parent": carrier(j), "kind": KINDS[j["type"]],
               "at": frame(_vec(j["origin"]), j["axis"]), "limits": None}
        src = _source(ok, j)
        if src and _chain(ok, n, lambda j: _source(ok, j)) is None:
            src = None   # joints that drive each other in a circle
        d = j.get("drive") or {}
        if src in filled and d.get("crank"):
            row["loop"] = True   # it goes where the crank puts it
            pin = _vec(d["crank"].get("pin"))
            if d.get("out") == "rod" and pin and j.get("parent") in filled:
                out.append(row)
                out.append({"name": f"{n}: pin", "group": n, "parent": src, "kind": "pin", "at": frame(pin, j["axis"]),
                            "limits": None})
                continue
        elif src in filled:
            ratio = float(d.get("ratio", 1))
            offset = ratio * float(ok[src].get("home") or 0.0) + float(d.get("offset") or 0.0) - home
            row["link"] = [src, ratio, round(offset, 9) + 0.0]
        elif lo is not None and hi is not None and not j.get("wrap"):
            # the saved pose lies inside: a joint made outside its limits would turn the part at once
            row["limits"] = [min(0.0, float(lo) - home), max(0.0, float(hi) - home)]
        out.append(row)
    return group, out, skipped + [n for n in ok if n not in filled]


def explode(model, upto=None):
    """[(part name, [x, y, z])]: where every part is when all steps of <model>.explode.json are done (`upto`: only the
    first so many)."""
    move = {}
    for s in (_read(model, "explode").get("steps") or [])[:upto]:
        d = _unit(s.get("direction") or [])
        if not d or not isinstance(s.get("distance"), (int, float)):
            continue
        for p in s.get("parts") or []:
            if isinstance(p, str):
                t = move.setdefault(p, [0.0, 0.0, 0.0])
                for i in range(3):
                    t[i] += d[i] * s["distance"]
    return list(move.items())
