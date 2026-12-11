"""Facts layer: the model as a graph of SOLIDS (not parts), so a piece cut off a part is an island of its own.

facts(step, near, up) -> {"solids": {name: {...}}, "edges": [...], "up": unit vector | None}
    solids: owner (the part), bbox [[x0,y0,z0],[x1,y1,z1]], volume, class (plate / rod / tube / block / complex), info
    edges:  every pair closer than `near`: kind overlap / touch / near, dist, overlap_mm3, at (contact point),
            side_a / side_b: where on that solid the contact sits against gravity (below / above / side / none)
anchors(f, intent, info) -> set of solid names that hold the design (ground, wall, frame, hand ...)
components(names, edges, kinds) -> connected groups

Only geometry and topology: the thresholds below are the one table every insight check reads.
"""
import fnmatch
import math

from .. import core

TOUCH = 0.1        # [mm] closer than this = touching
NEAR = 20.0        # [mm] gaps up to this are "almost touching" (suspicious)
ANCHOR_TOL = 1.0   # [mm] how close to the lowest plane / to an end counts as "at" it
LOAD_LOSS = 0.05   # [-] share of volume a load-bearing solid may lose in a cut
THIN = 0.15        # [-] side / longest side below this is thin (plate, rod)
HOLLOW = 0.6       # [-] volume / box volume of a rod below this is a tube


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def unit(v):
    if v is None:
        return None
    n = math.sqrt(_dot(v, v))
    return [x / n for x in v] if n else None


def _corners(bb):
    (x0, y0, z0), (x1, y1, z1) = bb
    return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]


def span(bb, up):
    """(lowest, highest) of a box along the direction `up`."""
    v = [_dot(c, up) for c in _corners(bb)]
    return min(v), max(v)


def shape_class(size, volume=None):
    """plate / rod / tube / block / complex from the box size (and volume: a hollow rod is a tube)."""
    a, b, c = sorted(float(x) for x in size)
    if c <= 0:
        return "complex"
    if b / c < THIN:
        if volume is not None and a > 0 and volume < HOLLOW * a * b * c:
            return "tube"
        return "rod"
    if a / c < THIN:
        return "plate"
    if a / c >= 0.3:
        return "block"
    return "complex"


def support_side(bb, at, up):
    """Where the contact point `at` sits on the solid with box `bb`, seen against gravity: "below" (it rests on
    something), "above" (something rests on it / it hangs), "side", or "none" when the design has no up."""
    if up is None or at is None:
        return "none"
    lo, hi = span(bb, up)
    z = _dot(at, up)
    if z <= lo + ANCHOR_TOL:
        return "below"
    if z >= hi - ANCHOR_TOL:
        return "above"
    return "side"


def _info(i):
    d = i.info or {}
    return {k: d[k] for k in ("type", "material", "motion", "role", "pieces", "subassembly", "class", "medium",
                              "system", "kind") if k in d}


def facts(step, near=TOUCH, up=(0, 0, 1)):
    up = unit(list(up)) if up is not None else None
    lim = max(float(near), TOUCH)

    def go():
        from .. import collide
        model = core.load(step)
        solids = {}
        for i in model:
            b = core.bbox(i.shape, False)
            if not b:
                continue
            bb = [list(core.r(b[:3], 3)), list(core.r(b[3:], 3))]
            vol, _, com = core.props(i.shape)
            size = [bb[1][k] - bb[0][k] for k in range(3)]
            solids[i.name] = {"owner": i.owner, "bbox": bb, "volume": core.r(vol, 3), "com": core.r(list(com), 2),
                              "class": shape_class(size, vol), "info": _info(i),
                              "sig": f"{shape_class(size, vol)}|{'x'.join(f'{v:.1f}' for v in sorted(size))}|{vol:.4g}"}
        collide.check(step, lim)
        best = {}
        for a, b, r in collide.known_pairs(step, lim):
            d = r.get("d", r.get("dist", 1e9))
            if d > lim + 1e-6 or a.name not in solids or b.name not in solids:
                continue
            na, nb = sorted((a.name, b.name))
            ov = float(r.get("overlap_mm3") or 0.0)
            kind = "overlap" if ov > 1e-3 else ("touch" if d <= TOUCH else "near")
            at = r.get("at")
            e = {"a": na, "b": nb, "kind": kind, "dist": core.r(d, 3), "overlap_mm3": core.r(ov, 3), "at": at,
                 "side_a": support_side(solids[na]["bbox"], at, up), "side_b": support_side(solids[nb]["bbox"], at, up)}
            old = best.get((na, nb))
            if old is None or (e["overlap_mm3"], -e["dist"]) > (old["overlap_mm3"], -old["dist"]):
                best[(na, nb)] = e
        edges = sorted(best.values(), key=lambda e: (e["a"], e["b"]))
        return {"ok": True, "solids": solids, "edges": edges, "up": up, "near": near,
                "n_solids": len(solids), "n_edges": len(edges)}
    return core.cached(step, "insight_graph", f"{near}|{up}", go,
                       version=core.code_version(go, shape_class, support_side, span, _info) + "1")


def adjacency(f, kinds=("overlap", "touch")):
    adj = {n: set() for n in f["solids"]}
    for e in f["edges"]:
        if e["kind"] in kinds:
            adj[e["a"]].add(e["b"])
            adj[e["b"]].add(e["a"])
    return adj


def components(names, adj):
    """Connected groups of `names` using only edges between them."""
    names, seen, out = set(names), set(), []
    for n in sorted(names):
        if n in seen:
            continue
        comp, stack = set(), [n]
        seen.add(n)
        while stack:
            x = stack.pop()
            comp.add(x)
            for y in adj.get(x, ()):
                if y in names and y not in seen:
                    seen.add(y)
                    stack.append(y)
        out.append(comp)
    return out


def anchors(f, intent=None, info=None):
    """Solids that hold the design. 1) parts named by the intent ("anchor": name patterns) or with parts.json
    role "anchor"; 2) else, with an up direction, the solids at the lowest plane; 3) without up (a hand-held
    product), the biggest connected group. Solids embedded in an anchor (overlap) are anchors too (a pile in soil)."""
    intent, info = intent or {}, info or {}
    sol = f["solids"]
    pats = intent.get("anchor") or []
    base = {n for n, s in sol.items()
            if any(fnmatch.fnmatchcase(s["owner"], p) for p in pats) or (info.get(s["owner"]) or {}).get("role") == "anchor"}
    up = f.get("up")
    if not base and sol:
        if up:
            low = {n: span(s["bbox"], up)[0] for n, s in sol.items()}
            g = min(low.values())
            base = {n for n, z in low.items() if z <= g + ANCHOR_TOL}
        else:
            comps = components(sol, adjacency(f))
            base = max(comps, key=len) if comps else set()
    extra = set()
    for e in f["edges"]:
        if e["kind"] == "overlap":
            if e["a"] in base:
                extra.add(e["b"])
            elif e["b"] in base:
                extra.add(e["a"])
    return set(base) | extra
