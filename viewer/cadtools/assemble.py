"""In what order the model goes together, found by the computer: `cad4ai assembly M.cad4ai [--write] [--base PART]`.

The order is found backwards. For every direction (X, Y, Z, the axes of slanted screws) one look along parallel rays says for all pairs at once
who stops whom, and after how many millimetres (_block.py). A part can go when nothing stands in its way for its own length. A screw
holds what its thread sits in, a nut its bolt. When no single part is free, the smallest group that leaves together is a sub-assembly (a
closed set of the blocking graph). What stays at the end cannot be put together as modelled: that is a fault of the design.
Parts bought as one (bom.py) and the solids of one part move as one."""
import json
import os
import re

import numpy as np

from . import attach, bom, core, scaffold
from .retain import CIRCLIP

TOL = 0.12       # [mm] facets of touching faces
RAYS = 2200      # looked through a part, each direction
RING = re.compile(r"piston.?ring|krou[zž]ek|snap.?ring|e-?clip", re.I)      # springs over an edge into its groove, like a circlip
LIMP = re.compile(r"cable|kabel|hose|hadic|\bbelt|řemen", re.I)          # lies wherever there is room
SOFT = re.compile(r"\bTP[EU]\b|rubber|pryž|silico|silik|\bNBR|\bEPDM|\bFKM|foam|pěna|\bPUR\b", re.I)
WASHER = re.compile(r"washer|podlo[zž]k|(?:ISO|DIN)[ _]?(?:7089|7090|7091|7092|7093|125|127|433|440|9021|6796|6902)(?!\d)", re.I)
BENDS = re.compile(r"o-?ring|DIN ?3770|ISO ?3601|gufer|DIN ?3760|spring|pruž|spider", re.I)


def _units(step):
    """[{names, info, tri}] the bodies that move as one."""
    model, info = core.load(step), core.parts_info(step) or {}
    chain = bom._chains(step)
    own = bom._owners(bom._pieces(step))
    out, welded = {}, _welded(step)
    for i in model:
        o = i.owner
        key = f"chain {chain[o][0]}" if o in chain else own.get(o, o)
        key = welded.get(key, key)
        u = out.setdefault(key, {"key": key, "names": [], "info": scaffold.known(key, {**(i.info or {}), **(core._info_for(info, key) or {})}), "tri": [], "shapes": [], "solids": []})
        if o not in u["names"]:
            u["names"].append(o)
        V, F = core.fine(i)
        if len(F):
            u["tri"].append(V[F])
        u["shapes"].append(i.shape)
        u["solids"].append(i.name)
    us = [u for u in out.values() if u["tri"]]
    for u in us:
        u["tri"] = np.concatenate(u["tri"])
        u["label"] = f"{u['key']} {u['info'].get('standard') or ''}"
        u["fast"] = u["info"].get("type") == "fastener" or bool(re.search(r"\b(ISO|DIN)[ _]?\d{3,5}\b", u["label"])) and u["info"].get("type") != "custom"
        u["clip"], u["bends"] = bool(CIRCLIP.search(u["label"]) or RING.search(u["label"])), bool(BENDS.search(u["label"])) or u["info"].get("type") == "seal" or bool(SOFT.search(str(u["info"].get("material") or "")))
        u["washer"] = bool(WASHER.search(u["label"])) and u["fast"]
        u["welded"] = u["key"] in set(welded.values())
        u["limp"] = bool(LIMP.search(u["label"]))
        u["tab"] = bool(attach.LOCKWASHER.search(u["label"]))      # its tab is bent up and out of the shaft's groove
        u["nut"] = bool(re.search(r"nut|matic|ISO ?403[2-5]|ISO ?70[34]\d|DIN ?93[46]|DIN ?98[1-5]", u["label"], re.I)) and u["fast"]
    return us


def _welded(step):
    """{part: the largest part of the weldment it belongs to}, from what loads.json calls a weld: one body once it goes into the assembly."""
    from . import loads, weld
    try:
        spec = loads.read(step) or {}
        said = [n for n, how, _ in map(weld.parse, spec.get("joined", [])) if how == "weld"]
        if not said:
            return {}
        import fnmatch
        c, top = loads.contacts(step), {}
        meet = lambda a, b: any(fnmatch.fnmatchcase(a, x) and fnmatch.fnmatchcase(b, y) for g in said for x in g for y in g if x != y or a != b)  # noqa: E731

        def of(n):
            while top.get(n, n) != n:
                n = top[n]
            return n
        size = lambda n: float(np.prod(np.subtract(c["parts"][n]["box"][3:], c["parts"][n]["box"][:3]) + 1))  # noqa: E731
        for p in c["pairs"]:
            if meet(p["a"], p["b"]) or meet(p["b"], p["a"]):
                a, b = sorted((of(p["a"]), of(p["b"])), key=size)
                top[a] = b
        return {n: of(n) for n in c["parts"] if of(n) != n}
    except Exception:  # noqa: BLE001 - then every part is put in by itself
        return {}


def _directions(us):
    """X, Y, Z and the axes of fasteners that stand slanted."""
    dirs = [np.eye(3)[k] for k in range(3)]
    for u in us:
        u["axis"] = None
        if not (u["fast"] or u["clip"] or u["bends"]):
            continue
        a = attach._axis(u["shapes"][0])
        if not a:
            continue
        d = np.array(a[1])
        k = next((i for i, e in enumerate(dirs) if abs(e @ d) > 0.9998), None)
        if k is None and len(dirs) < 14:
            dirs.append(d / np.linalg.norm(d))
            k = len(dirs) - 1
        u["axis"] = k
    return dirs


def warm():
    """Compile the kernels for this version of the plugin (about 11 s, once), so that no check has to wait."""
    from . import _block
    if _block.ready():
        return
    box = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 0, 1], [1, 0, 1], [0, 1, 1]]], float)
    us = [{"tri": box + [0, 0, 2 * k], "names": [str(k)], "info": {}} for k in range(2)]
    z = np.array([0.0, 0, 1])
    _graph(us, [z])[3](1, np.array([True, False]), np.array([z, -z]), 0, 1.0)
    from . import reach
    reach.warm()
    _block.done()


def _graph(us, dirs):
    """stop[d, a, b]: millimetres part a moves along direction d (dirs, then the same backwards) before b stops it."""
    from . import _block
    T = np.concatenate([u["tri"] for u in us])
    first = np.r_[0, np.cumsum([len(u["tri"]) for u in us])]
    n, m = len(us), len(dirs)
    stop, share, ext, look = np.full((2 * m, n, n), np.inf, np.float32), np.zeros((n, n), np.int32), np.zeros((m, n)), []
    for k, d in enumerate(dirs):
        e = np.eye(3)[int(np.argmin(np.abs(d)))]
        x = np.cross(d, e)
        x /= np.linalg.norm(x)
        R = np.c_[x, np.cross(d, x), d]
        L = T @ R
        B = np.array([np.r_[L[a:b].min((0, 1)), L[a:b].max((0, 1))] for a, b in zip(first, first[1:])])
        ext[k] = B[:, 5] - B[:, 2]
        up, dn, ins = _block.block(L, first, B, RAYS, TOL)
        # seen from the window of either part: what stops a going up is what a stops going down
        stop[k], stop[m + k] = np.minimum(up, dn.T), np.minimum(dn, up.T)
        share += ins + ins.T
        look.append((R, L, B))

    def out(a, use, vec, d, far):
        """Does part a, once it has moved `far` along direction d, find a way out of the model (straight, or round one more corner)?
        A nut inside a closed case has room for its own length and still cannot leave."""
        at, seen = [vec[d] * far], 0
        for depth in range(2):
            nxt = []
            for p in at:
                for k, (R, L, B) in enumerate(look):
                    q = p @ R
                    up, dn, _ = _block.row(L[first[a]:first[a + 1]] + q, B[a] + np.r_[q, q], a, L, first, B, use, 900, TOL)
                    for s, w in ((1, up.min()), (-1, dn.min())):
                        if w == np.inf:
                            return True
                        if depth == 0 and w > ext[k, a]:
                            nxt += [p + s * dirs[k] * float(w) * .5, p + s * dirs[k] * float(w) * .98]
            at = nxt[:16]
        return False
    return stop, share, ext, out


def _holds(us, stop, share, m, ext):
    """hold[a, b]: a cannot leave before b (its screw, its nut, a clip in its groove). Changes the stops that a tool or a bend undoes."""
    n = len(us)
    hold = np.zeros((n, n), bool)
    for b, u in enumerate(us):
        k = u["axis"]
        if u["limp"]:                     # nothing stops it, and it stops nothing for good
            stop[:, b, :] = np.inf
            stop[:, :, b] = np.inf
            continue
        if u["bends"] and not u["clip"]:  # it gives way over what it sits on, everything else is in its way as usual
            side = [d for d in range(2 * m) if d % m != k and d % m < 3]      # across its axis; without one, all round
            on = (share[b] > 3) | (stop[side][:, b, :] < 0.6).any(0)
            across = [d for d in range(2 * m) if k is not None and d % m != k]
            stop[:, b, on] = np.inf
            stop[:, on, b] = np.inf
            stop[np.ix_(across, [b], np.nonzero(on)[0])] = 0      # but only along its axis
            continue
        if k is None:
            continue
        side = [d for d in range(2 * m) if d % m != k and d % m < 3]
        tight = np.zeros(n, bool)
        if k < 3 and len(side) == 4:      # touched all round: a thread drawn on its nominal diameter, a pin in its hole
            tight = (stop[side][:, b, :] < TOL).all(0)
        grip = (share[b] > 3) | tight
        grip[b] = False
        if u["tab"]:
            for d in (k, m + k):
                stop[d, b, grip | (stop[side][:, b, :] < 1.0).any(0)] = np.inf
                stop[(d + m) % (2 * m), grip | (stop[side][:, b, :] < 1.0).any(0), b] = np.inf
            continue
        if u["clip"]:                     # pliers open it: only what sits on its axis ends holds it, not its groove
            ends = (stop[k, b] < 0.6) | (stop[m + k, b] < 0.6)
            groove = (stop[k, b] < 0.6) & (stop[m + k, b] < 0.6)
            round_ = (stop[side][:, b, :] < 0.6).any(0) & ~groove     # what stands round it leaves no room to open it
            across = [d for d in range(2 * m) if d % m != k]
            stop[:, b, grip | groove] = np.inf
            stop[np.ix_(across, [b], np.nonzero(groove)[0])] = 0      # it leaves along its axis, not through its groove's side
            hold[ends, b] = True
            hold[b, round_ & ~ends] = True
            continue
        if u["nut"] or re.search(r"\bKM\d", u["label"]):      # it unscrews along the thread it sits on, over reliefs and chamfers too
            stop[k, b, share[b] > 3] = stop[m + k, b, share[b] > 3] = np.inf
        for a in np.nonzero(grip)[0]:
            v = us[a]
            if v["bends"] or v["clip"] or v["limp"]:
                continue
            if v["fast"] and v["axis"] == k:      # a nut and its bolt: the nut goes first
                if u["nut"] and not v["nut"]:
                    hold[a, b] = True
            elif u["fast"]:
                hold[a, b] = True
    fast = np.array([bool(u["fast"]) for u in us])
    for w, u in enumerate(us):            # a washer on the far end of a bolt or a pin: nothing carries it until the bolt is in
        k = u["axis"]
        if not u["washer"] or k is None or k > 2:
            continue
        side = [d for d in range(2 * m) if d % m != k and d % m < 3]
        for b in np.nonzero(fast & (stop[side][:, w, :] < 2.5).all(0))[0]:
            if b == w or us[b]["axis"] != k or us[b]["nut"] or us[b]["washer"]:
                continue
            if any(stop[d, w, b] == np.inf and (fast | (stop[d, w] > ext[k, b])).all() for d in (k, m + k)):
                hold[b, w], hold[w, b] = True, False
    return hold


def order(step, base=None):
    """-> {steps: [...] in the order of assembly, base, locked, ...}"""
    us = _units(step)
    n = len(us)
    if n < 2:
        return {"ok": True, "units": n, "steps": [], "locked": [], "note": "one body: nothing to put together"}
    dirs = _directions(us)
    m = len(dirs)
    stop, share, ext, out = _graph(us, dirs)
    hold = _holds(us, stop, share, m, ext)
    size = np.array([np.prod(np.ptp(u["tri"].reshape(-1, 3), axis=0) + 1) for u in us])
    keep = np.array([.01 if u["limp"] or u["bends"] or u["info"].get("type") in bom.BOUGHT else 1.0 for u in us])      # not on the belt, nor on a motor
    root = int(np.argmax(size * keep)) if base is None else next((i for i, u in enumerate(us) if u["key"] == base or base in u["names"]), None)
    if root is None:
        raise ValueError(f"no part {base!r}")
    vec = np.array(dirs + [-d for d in dirs])
    mids = np.array([(u["tri"].min((0, 1)) + u["tri"].max((0, 1))) / 2 for u in us])
    need = ext[np.arange(2 * m) % m]                                   # (2m, n)

    def solve(left, root):
        """Take the parts of `left` apart down to `root` -> [(group, direction)] in the order they leave; left keeps what is stuck."""
        taken, trapped = [], {}      # trapped: (part, direction) -> parts left when it was found shut in

        def free(group):
            """The best direction in which the group leaves what is still there, or None."""
            rest = left.copy()
            rest[group] = False
            if hold[np.ix_(group, rest)].any():
                return None
            cand = []
            for d in range(2 * m):
                room = stop[d][np.ix_(group, rest)].min() if rest.any() else np.inf
                far = ext[d % m, group[0]] if len(group) == 1 else np.ptp([f(us[g]["tri"] @ vec[d]) for g in group for f in (np.min, np.max)])
                if room >= far:      # free for good, along its own axis outwards, then upwards, then the shortest way
                    own = len(group) == 1 and us[group[0]]["axis"] == d % m
                    cand.append((room == np.inf, own and (mids[group[0]] - mids[root]) @ vec[d] >= -1e-6, own, vec[d][2] > 0.9, -far, d, room))
            for clear, _, _, _, _, d, room in sorted(cand, reverse=True):
                if clear or len(group) > 1:
                    return d
                i, count = group[0], int(left.sum())
                if trapped.get((i, d)) == count:
                    continue
                if out(i, rest, vec, d, min(float(room) * .98, float(ext[d % m, i]) + 1.0)):
                    return d
                trapped[(i, d)] = count
            return None

        while left.sum() > 1:
            on = np.nonzero(left)[0]
            room = stop[:, on][:, :, on].min(2)
            ok = (room >= need[:, on]).any(0) & ~hold[np.ix_(on, on)].any(1)
            singles = [int(i) for i, k in zip(on, ok) if k and i != root]
            fast = [i for i in singles if us[i]["fast"] or us[i]["clip"]]
            gone = 0
            for some in (fast, sorted(set(singles) - set(fast), key=lambda i: size[i])):      # screws first, then the small parts
                for i in some:
                    d = free([i])
                    if d is not None:
                        left[i] = False
                        taken.append(([i], d))
                        gone += 1
                        if some is not fast and gone >= max(1, len(singles) // 2):
                            break
                if gone:
                    break
            if gone:
                continue
            group = _together(stop, hold, left, root, ext, m, free)
            if group is None:
                break
            left[group[0]] = False
            taken.append(group)
        return taken

    left = np.ones(n, bool)
    for d in range(2 * m):
        np.fill_diagonal(stop[d], np.inf)
    taken = solve(left, root)
    stuck = [int(i) for i in np.nonzero(left)[0] if i != root]
    locked, why = [us[i]["key"] for i in stuck], []
    if len(stuck) > 1:                                        # which of them shut the others in: take one out and see how many come free
        rest = left.copy()
        for _ in range(4):
            on = [i for i in stuck if rest[i]]
            if not on:
                break
            best = None
            for i in sorted((i for i in on if not us[i]["fast"]), key=lambda i: -size[i])[:8]:
                now = rest.copy()
                now[i] = False
                solve(now, root)
                k = int(now.sum())
                if best is None or k < best[0]:
                    best = (k, i, now)
            if best is None or int(rest.sum()) - best[0] < 2:
                break
            why.append(us[best[1]]["key"])
            rest = best[2]
        if rest.sum() > 1:                                    # not explained by a few of them
            why = why if len(why) and rest.sum() < .3 * left.sum() else []
    steps, bench, one = [], [], []

    def lay(taken, level):
        """The order of assembly: a sub-assembly is put together on the bench first, then goes in as one."""
        for group, d in reversed(taken):
            if len(group) > 1:
                bench.append([us[i]["key"] for i in group])
                inner, top = np.zeros(n, bool), max(group, key=lambda i: size[i])
                inner[group] = True
                own = solve(inner, top)
                stuck = [us[i]["key"] for i in np.nonzero(inner)[0]]
                if len(stuck) > 1:
                    one.append(stuck)
                steps.append({"parts": [us[i] for i in np.nonzero(inner)[0]], "dir": None, "level": level + 1})
                lay(own, level + 1)
            steps.append({"parts": [us[i] for i in group], "dir": (-vec[d]).tolist(), "level": level})
    lay(taken, 0)
    return {"ok": True, "units": n, "base": us[root]["key"], "steps": _merge(steps), "locked": locked, "because": why, "sub_assemblies": bench, "no_order": one, "weldments": [u["names"] for u in us if u["welded"]], "base_box": np.r_[us[root]["tri"].min((0, 1)), us[root]["tri"].max((0, 1))].tolist(),
            "size": round(float(np.linalg.norm(np.ptp(np.concatenate([[u["tri"].min((0, 1)), u["tri"].max((0, 1))] for u in us]), axis=0))), 1)}


def _together(stop, hold, left, root, ext, m, free):
    """The smallest closed set: start from each part and add what stops it until nothing does."""
    idx = [i for i in np.nonzero(left)[0] if i != root]
    best = None
    for d in range(2 * m):
        E = (stop[d] < np.maximum(ext[d % m][:, None], 1e-6)) | hold
        for i in idx:
            g, todo = {i}, [i]
            while todo and len(g) <= (len(best[0]) if best else left.sum() - 1):
                for j in np.nonzero(E[todo.pop()] & left)[0]:
                    if j not in g:
                        g.add(int(j))
                        todo.append(int(j))
            if todo or root in g or (best and len(g) >= len(best[0])):
                continue
            k = free(sorted(g))
            if k is not None:
                best = (sorted(g), k)
    return best


def _merge(steps):
    """Equal parts one after another in one direction are one step: 8x ISO 4762 M8x20. level > 0 = on the bench; dir None = start there."""
    out = []
    for s in steps:
        u, last = s["parts"][0], out[-1] if out else None
        names = [x for v in s["parts"] for x in v["names"]]
        solids = [x for v in s["parts"] for x in v["solids"]]
        box = np.array([[v["tri"].min((0, 1)), v["tri"].max((0, 1))] for v in s["parts"]])
        box = np.r_[box[:, 0].min(0), box[:, 1].max(0)].round(2).tolist()
        if s["dir"] is None:
            out.append({"what": "bench: " + ", ".join(v["key"] for v in s["parts"]), "names": names, "n": len(s["parts"]), "dir": None, "level": s["level"]})
            continue
        if len(s["parts"]) > 1:
            big = max(s["parts"], key=lambda v: len(v["tri"]) and np.prod(np.ptp(v["tri"].reshape(-1, 3), axis=0) + 1))
            out.append({"what": f"{big['key']} with {len(s['parts']) - 1} parts", "names": names, "n": 1, "dir": s["dir"], "level": s["level"], "group": True, "solids": solids, "box": box})
        else:
            code = u["info"].get("standard")
            what = str(code) if code else u["key"]
            if last and last["what"] == what and code and last["dir"] and last["level"] == s["level"] and np.dot(last["dir"], s["dir"]) > 0.999:
                last["names"] += names
                last["solids"] += solids
                last["box"] = np.r_[np.minimum(last["box"][:3], box[:3]), np.maximum(last["box"][3:], box[3:])].tolist()
                last["n"] += 1
            else:
                out.append({"what": what, "names": names, "n": 1, "dir": s["dir"], "level": s["level"], "solids": solids, "box": box})
    return out


AX = {(1, 0, 0): "+X", (-1, 0, 0): "-X", (0, 1, 0): "+Y", (0, -1, 0): "-Y", (0, 0, 1): "+Z", (0, 0, -1): "-Z"}


def _dir(d):
    return AX.get(tuple(int(round(x)) if abs(x - round(x)) < 1e-3 else x for x in d)) or [round(x, 3) for x in d]


def explode(r):
    """The same as <model>.explode.json: steps of the disassembly for the viewer (and the exploded view in SolidCraft). Each step goes just so
    far that it stands clear of what lies in its way at the end."""
    corners = lambda b: np.array([[b[i], b[j], b[k]] for i in (0, 3) for j in (1, 4) for k in (2, 5)])  # noqa: E731
    size = r.get("size") or 100.0
    st, put = [], [(corners(r["base_box"]), np.zeros(3))]
    for s in (x for x in r["steps"] if x["dir"] and not x["level"]):      # a sub-assembly moves as one
        d, c = -np.array(s["dir"]), corners(s["box"])
        e = np.eye(3)[int(np.argmin(np.abs(d)))]
        x = np.cross(d, e) / np.linalg.norm(np.cross(d, e))
        side, far = np.c_[x, np.cross(d, x)], 0.04 * size
        for q, off in put:
            a, b = c @ side, (q + off) @ side
            if (a.min(0) < b.max(0)).all() and (b.min(0) < a.max(0)).all():
                far = max(far, float(((q + off) @ d).max() - (c @ d).min()) + 0.04 * size)
        put.append((c, d * far))
        who = ("%dx " % s["n"] if s["n"] > 1 else "") + s["what"]
        st.append({"name": f"Take off {who}", "assemblyName": f"Put on {who}", "parts": s["solids"], "direction": d.round(4).tolist(), "distance": round(far, 1), "note": ""})
    n = len(r["locked"])
    return {"by": "cad4ai assembly", "steps": st[::-1], "locked": r["locked"],
            "notes": [f"{', '.join(r['locked'][:6])}{' …' if n > 6 else ''}: cannot be taken apart as modelled"] if n else []}


def full(step, base=None):
    """The whole order with every name and place (assembly() shortens it for reading)."""
    return core.cached(step, "assembly", f"v9|{base}|{core.side_stamp(step, '.loads.json')}", lambda: (warm(), _plain(order(step, base)))[1])


def assembly(step, base=None, write=False, limit=60):
    r = full(step, base)
    if write:
        p = core.side_base(step) + ".explode.json"
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                if json.load(f).get("by") != "cad4ai assembly":
                    raise ValueError(f"{os.path.basename(p)} was written by hand: move it away first")
        from . import fsutil
        fsutil.atomic_write(p, json.dumps(explode(r), ensure_ascii=False, indent=1))
        r = {**r, "written": p}
    st = r["steps"]
    r = {**r, "steps": [{"n": s["n"], "what": s["what"], "names": s["names"][:4] + (["…"] if len(s["names"]) > 4 else []), "dir": s["dir"] and _dir(s["dir"]), **({"bench": s["level"]} if s["level"] else {})} for s in st[:limit]]}
    for s in r["steps"]:
        if s["dir"] is None:
            del s["dir"]
    if len(st) > limit:
        r["more_steps"] = len(st) - limit
    return r


def _plain(r):
    return json.loads(json.dumps(r, default=lambda x: x.item() if hasattr(x, "item") else str(x)))
