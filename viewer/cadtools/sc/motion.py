"""<model>.motion.json as SolidCraft joints, <model>.explode.json as one of its exploded views.

What moves together is a group: it gets parts files of its own (writer.chunks), and the joints join those files in the
person's design (bridge._join). So a joint works on a model of any size, and a change of one part is still the reading
of one small file. Nothing here talks to SolidCraft or reads geometry: `plan` turns the JSON into groups and joints.

Carried over: revolute and prismatic joints with limits and home pose, `parent`, `drive` (a ratio as a motion link, a
crank linkage as a closed loop), `free` parts (loose, held by nothing), energy chains link by link (`_chain_rows`).
Not carried over: how the cables in an energy chain bend (they ride on its carrier)."""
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


# ---------------------------------------------------------------- energy chains
# SolidCraft bends no body and couples joints only linearly, but it clamps a coupled value to the joint's limits. A
# link of a chain (line - half circle - line, as the viewer lays it out) is in one of three states as the moving end
# travels: lying in the fixed run, rolling round the bend (the bend moves half as fast as the moving end), riding in
# the moving run. With t its arc past the start of the bend (t = t0 + k * drive, k = axis.U / 2):
#   a slider along U, value 2 * max(t - pi R, 0): the moving run, clamped at its lower limit,
#   a planar joint on it, x = clamp(t, 0, pi R) and angle = clamp(t / R, 0, pi) about the bend centre: the rolling.
# A link keeps its shape as a rigid body, so links that are chords of the bend at home ride a little inside the runs
# (R (1 - cos(pitch / 2R)), 1.8 mm on a 33 mm pitch, 75 mm radius) and links that are straight at home stand off it as
# much in the bend; the viewer bends them exactly. The slider moves a helper component without bodies (`virtual`).

ROLL = "roll"   # name of a link's helper group: "<link> roll"


def _bend_point(s, u_f, u_b, R):
    """(u, w) at arc s from the fixed end, the bend starting at u_b."""
    L1 = u_f - u_b
    if s <= L1:
        return u_f - s, 0.0
    s -= L1
    if s <= math.pi * R:
        return u_b - R * math.sin(s / R), R - R * math.cos(s / R)
    return u_b + s - math.pi * R, 2 * R


def _pivots(u_b, c):
    """[(u, w)] of the n + 1 pivots, each one pitch (a chord) after the last."""
    pts, s = [_bend_point(0.0, c["u_f"], u_b, c["R"])], 0.0
    for _ in range(c["n"]):
        lo, hi = s, s + c["pitch"] * 1.6
        for _ in range(50):
            mid = (lo + hi) / 2
            if math.dist(pts[-1], _bend_point(mid, c["u_f"], u_b, c["R"])) < c["pitch"]:
                lo = mid
            else:
                hi = mid
        s = (lo + hi) / 2
        pts.append(_bend_point(s, c["u_f"], u_b, c["R"]))
    return pts


def chain_home(c):
    """(u_b, pivots) of a chain in its saved pose: the bend placed so that the last pivot lies on the moving end, as
    the viewer and cadtools.echain solve it."""
    def end(u_b):
        u, w = _pivots(u_b, c)[-1]
        return u if w > 2 * c["R"] - 1e-6 else -1e18
    hi = min(c["u_f"], c["u_m"])
    lo = hi - c["n"] * c["pitch"]
    for _ in range(60):
        mid = (lo + hi) / 2
        if end(mid) < c["u_m"]:
            lo = mid
        else:
            hi = mid
    u_b = (lo + hi) / 2
    return u_b, _pivots(u_b, c)


def _chain_ok(c):
    try:
        ok = all(_vec(c[k]) for k in ("O", "U", "W")) and all(float(c[k]) > 0 for k in ("R", "pitch"))
        return ok and int(c["n"]) > 0 and len(c.get("links") or []) == int(c["n"]) and math.isfinite(c["u_f"] + c["u_m"])
    except (KeyError, TypeError, ValueError):
        return False


def _chain_rows(c, drive, parent):
    """[(link index, helper row, link row)] for chain `c` driven by prismatic joint `drive` (its motion.json entry);
    `parent`: the group carrying the chain or None. Values count from the saved pose."""
    R, U, W = float(c["R"]), _unit(_vec(c["U"])), _unit(_vec(c["W"]))
    O, PR = _vec(c["O"]), math.pi * float(c["R"])
    z = _unit([W[1] * U[2] - W[2] * U[1], W[2] * U[0] - W[0] * U[2], W[0] * U[1] - W[1] * U[0]])  # -U turns to +W
    k = sum(a * b for a, b in zip(drive["axis"], U)) / 2
    if abs(k) < 1e-9:
        return []
    u_b, pv = chain_home(c)
    at = lambda u, w: [O[i] + u * U[i] + w * W[i] for i in range(3)]  # noqa: E731
    big = 4 * (float(c["n"]) * float(c["pitch"]) + PR)
    out = []
    for i in range(int(c["n"])):
        (ua, wa), (ub, wb) = pv[i], pv[i + 1]
        mu, du, dw = (ua + ub) / 2, ub - ua, wb - wa
        phi = math.atan2(dw, -du)
        if phi < 1e-6:                       # fixed run
            phi, t0, cu = 0.0, u_b - mu, mu
        elif phi > math.pi - 1e-6:           # moving run
            phi, t0, cu = math.pi, PR + mu - u_b, mu
        else:
            t0, cu = R * phi, u_b
        a0 = 2 * max(t0 - PR, 0.0)
        x0 = min(max(t0, 0.0), PR)
        name = f"{c['name']} {i + 1:02d}"
        helper = {"name": f"{name} {ROLL}", "group": f"{name} {ROLL}", "parent": parent, "kind": "slider",
                  "virtual": True, "at": {"origin": O, "z": U, "x": z}, "limits": [-a0, big],
                  "links": [[drive["name"], 2 * k, 2 * (t0 - PR) - a0, 0]]}
        link = {"name": name, "group": name, "parent": helper["group"], "kind": "planar",
                "at": {"origin": at(cu, R), "z": z, "x": U},
                "limits": [[-x0, PR - x0], [0.0, 0.0], [-math.degrees(phi), 180.0 - math.degrees(phi)]],
                "links": [[drive["name"], k, t0 - x0, 0], [drive["name"], k * 180 / PR, math.degrees(t0 / R - phi), 2]]}
        out.append((i, helper, link))
    return out


def plan(model, instances):
    """({part: group}, joints, skipped names) of the model's motion.json. `instances`: [(part, its solid names)].

    A group is named after its joint. joints: [{"name", "group", "parent": group or None (the fixed part of the model),
    "kind": slider | revolute | planar | free | pin, "at": frame, "limits": [lo, hi] or None ([[lo, hi]] * 3 for a
    planar joint), "link": [driver, ratio, offset], "loop": True for what a crank moves}], parents first; values count
    from the pose the model is saved in, in mm and degrees. The links of an energy chain: "links": [[driver, ratio,
    offset, value index]] instead of "link", their helpers "virtual": True (a group of no parts: a component without
    bodies)."""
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
    rolled, moved = [], set(group.values())
    for c in [c for c in data.get("chains") or [] if isinstance(c, dict)]:
        d = ok.get(c.get("drive"))
        on = c.get("carrier") if c.get("carrier") in ok else None
        rows = _chain_rows(c, d, on) if d and d["type"] == "prismatic" and d["name"] in moved and _chain_ok(c) else []
        for i, helper, row in rows:   # every link on joints of its own
            mine = [part[str(p)] for p in c["links"][i] if part.get(str(p)) and part[str(p)] not in group]
            group.update(dict.fromkeys(mine, row["group"]))
            if mine:
                rolled += [helper, row]
        if c.get("carrier") in ok:   # what is not rolled (the cables) rides on the carrier as it is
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
        elif src in filled and d.get("table"):       # a flat linkage: real joints, closed by the pivots its table leaves out
            row["loop"] = True
            out.append(row)
            for k, c in enumerate(j.get("closes") or []):
                if c.get("with") in filled:
                    out.append({"name": f"{n}: pin {k + 1}", "group": n, "parent": c["with"], "kind": "pin", "at": frame(_vec(c["at"]), j["axis"]), "limits": None})
            continue
        elif src in filled:
            ratio = float(d.get("ratio", 1))
            offset = ratio * float(ok[src].get("home") or 0.0) + float(d.get("offset") or 0.0) - home
            row["link"] = [src, ratio, round(offset, 9) + 0.0]
        elif lo is not None and hi is not None and not j.get("wrap"):
            # the saved pose lies inside: a joint made outside its limits would turn the part at once
            row["limits"] = [min(0.0, float(lo) - home), max(0.0, float(hi) - home)]
        out.append(row)
    for r in rolled:   # after their carrier and their drive
        if r.get("virtual"):
            r["parent"] = carrier({"parent": r["parent"]})
        out.append(r)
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
