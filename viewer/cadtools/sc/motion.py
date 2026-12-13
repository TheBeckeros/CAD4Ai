"""<model>.motion.json as SolidCraft joints, <model>.explode.json as one of its exploded views.

Joints are written into the parts file (SolidCraft takes no joint between two parts of a rigid link from outside; the
link is then made flexible). What moves is free, everything else is grounded. Carried over: revolute and prismatic
joints with limits, home pose, `parent`, several parts moving together. Not yet: `drive` (gears, crank linkages) and
`free` parts; they stay where the model has them and are named in `skipped`."""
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


def _local(m, p=None, v=None):
    """A point / direction of the model in the frame of a part placed by the 3x4 matrix `m` (rigid: inverse = transpose)."""
    d = v if p is None else [p[i] - m[i][3] for i in range(3)]
    return [sum(m[r][c] * d[r] for r in range(3)) for c in range(3)]


def _frame(occ, m, origin, z, x):
    return {"occurrence": occ, "snap": {"type": "frame", "origin": _local(m, p=origin), "z": _local(m, v=z),
                                        "x": _local(m, v=x)}}


def joints(model, parts, ids, volume):
    """(`assembly` section of the document or None, occurrences that move, names skipped).

    `parts`: {part name: (key, 3x4 matrix)} of the chunk; `volume(name)` picks the fixed part a joint is made to."""
    defs = [j for j in _read(model, "motion").get("joints", []) if isinstance(j, dict) and j.get("name")]
    skipped, usable = [], {}
    for j in defs:
        mine = [str(p) for p in j.get("parts") or []]
        mine = [p for p in mine if p in parts]
        axis = _unit(j.get("axis") or [])
        if j.get("type") not in KINDS or j.get("drive") or not mine or not axis or len(j.get("origin") or []) != 3:
            skipped.append(j["name"])
        else:
            usable[j["name"]] = {**j, "parts": mine, "axis": axis}
    while True:   # a joint carried by one that is left out cannot be made either
        bad = [n for n, j in usable.items() if j.get("parent") and j["parent"] not in usable]
        if not bad:
            break
        skipped += bad
        for n in bad:
            usable.pop(n)
    moving = {p for j in usable.values() for p in j["parts"]}
    fixed = [p for p in parts if p not in moving]
    if not usable or not fixed:
        return None, set(), skipped + (list(usable) if usable else [])
    base = max(fixed, key=volume)
    occ = lambda p: ids("O:" + parts[p][0])  # noqa: E731
    out = []
    for name, j in usable.items():
        a = usable[j["parent"]]["parts"][0] if j.get("parent") else base
        b = j["parts"][0]
        z = j["axis"]
        x = _unit([z[1], -z[0], 0.0] if abs(z[2]) < 0.9 else [0.0, z[2], -z[1]])
        home = float(j.get("home") or 0.0)
        lo, hi = j.get("min"), j.get("max")
        limits = None if lo is None or hi is None or j.get("wrap") else [float(lo) - home, float(hi) - home]
        rot = KINDS[j["type"]] == "revolute"
        if limits and rot:
            limits = [math.radians(v) for v in limits]
        out.append({"a": _frame(occ(a), parts[a][1], j["origin"], z, x), "angle": 0.0,
                    "b": _frame(occ(b), parts[b][1], j["origin"], z, x), "flip": True, "id": ids("J:" + name),
                    "kind": KINDS[j["type"]], "limits": [limits], "name": name, "offset": 0.0, "offset_xy": [0.0, 0.0],
                    "values": [0.0]})
        for p in j["parts"][1:]:   # carried along (a rigid group of the linked file does not come through the link)
            if occ(p) == occ(b):
                continue           # another solid of the same instance
            out.append({"a": _frame(occ(b), parts[b][1], j["origin"], z, x), "angle": 0.0,
                        "b": _frame(occ(p), parts[p][1], j["origin"], z, x), "flip": True, "id": ids(f"J:{name}/{p}"),
                        "kind": "rigid", "limits": [], "name": f"{name}: {p}", "offset": 0.0, "offset_xy": [0.0, 0.0],
                        "values": []})
    return {"joints": out}, {occ(p) for p in moving}, skipped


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
