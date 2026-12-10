"""Life simulation (docs/senior/README.md): the design lived through - walked, reached, opened, taken apart.
Each is a predicate the expectations use (an agent `life-simulator` writes scenarios with them), measured here:

walk(a, b, width=600, height=1900)   a person of that width / height walks from a to b (2.5-D grid over the floor,
                                     moving parts count as open, the anchor as ground)
reach(a, depth=600, axis=None)       a person can stand in front of a (free box depth x width of a; any horizontal
                                     side when axis is not given)
opens(a, min=None)                   the joint that moves a has a range of at least min (deg / mm) per motion.json
assembly(step, names)                disassembly by successive removal along +-X/Y/Z with exact overlap checks:
                                     what is locked (cannot come out) - for one unit or a small design
"""
import heapq
import json
import math

from .. import core
from . import graph
from .expectations import PRED, _pred, max_, min_


def _band(ctx, sols, up):
    """Height of the floor under a group of solids: the highest top below their bottom (anchor counts)."""
    lo = min_(graph.span(ctx.S[n]["bbox"], up)[0] for n in sols)
    tops = [graph.span(s["bbox"], up)[1] for n, s in ctx.S.items() if n not in sols and graph.span(s["bbox"], up)[1] <= lo + 1]
    return max_(tops) if tops else lo


def _grid(ctx, z0, height, res, moving):
    lo = [min_(s["bbox"][0][i] for s in ctx.S.values()) for i in range(3)]
    hi = [max_(s["bbox"][1][i] for s in ctx.S.values()) for i in range(3)]
    nx, ny = int((hi[0] - lo[0]) / res) + 1, int((hi[1] - lo[1]) / res) + 1
    blocked = [[False] * ny for _ in range(nx)]
    for n, s in ctx.S.items():
        if n in ctx.anchors or s["owner"] in moving:
            continue
        (x0, y0, z1), (x1, y1, z2) = s["bbox"]
        if z2 <= z0 + 50 or z1 >= z0 + height:
            continue
        for i in range(max_(0, int((x0 - lo[0]) / res)), min_(nx, int((x1 - lo[0]) / res) + 1)):
            for j in range(max_(0, int((y0 - lo[1]) / res)), min_(ny, int((y1 - lo[1]) / res) + 1)):
                blocked[i][j] = True
    return lo, nx, ny, blocked


def _moving(step):
    try:
        with open(core.side_base(step) + ".motion.json", encoding="utf-8") as fh:
            js = json.load(fh).get("joints", [])
    except (OSError, ValueError):
        return set(), []
    return {p.split("#")[0] for j in js for p in j.get("parts", [])}, js


@_pred
def walk(ctx, a, b, width=600, height=1900):
    up = ctx.f.get("up") or [0, 0, 1]
    A, B = ctx.solids(a), ctx.solids(b)
    moving, _ = _moving(ctx.step)
    z0 = _band(ctx, A, up)
    res = 100.0 if width >= 300 else max_(5.0, width / 3)
    lo, nx, ny, blocked = _grid(ctx, z0, height, res, moving)
    r = max_(1, int(math.ceil(width / 2 / res)))
    free = [[not any(blocked[i + di][j + dj] for di in range(-r + 1, r) for dj in range(-r + 1, r)
                     if 0 <= i + di < nx and 0 <= j + dj < ny) for j in range(ny)] for i in range(nx)]

    def cells_near(sols):
        (x0, y0, _), (x1, y1, _) = ([min_(ctx.S[n]["bbox"][0][k] for n in sols) for k in range(3)],
                                   [max_(ctx.S[n]["bbox"][1][k] for n in sols) for k in range(3)])
        pad = width + res
        out = []
        for i in range(max_(0, int((x0 - pad - lo[0]) / res)), min_(nx, int((x1 + pad - lo[0]) / res) + 1)):
            for j in range(max_(0, int((y0 - pad - lo[1]) / res)), min_(ny, int((y1 + pad - lo[1]) / res) + 1)):
                if free[i][j]:
                    out.append((i, j))
        return out
    S0, G = cells_near(A), set(cells_near(B))
    if not S0 or not G:
        return False, f"no room for a {width} mm wide person next to {a if not S0 else b}"
    dist = {c: 0 for c in S0}
    pq = [(0, c) for c in S0]
    while pq:
        d, (i, j) = heapq.heappop(pq)
        if (i, j) in G:
            return True, f"walkable, {d * res / 1000:.1f} m"
        if d > dist.get((i, j), 1e18):
            continue
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c = (i + di, j + dj)
            if 0 <= c[0] < nx and 0 <= c[1] < ny and free[c[0]][c[1]] and d + 1 < dist.get(c, 1e18):
                dist[c] = d + 1
                heapq.heappush(pq, (d + 1, c))
    return False, f"no path {width} mm wide from {a} to {b}"


@_pred
def reach(ctx, a, depth=600, axis=None):
    from .expectations import clearance
    axes = [axis] if axis else ["+X", "-X", "+Y", "-Y"]
    msgs = []
    for ax in axes:
        ok, m = clearance(ctx, a, ax, depth)
        if ok:
            return True, f"free {depth} mm on {ax}"
        msgs.append(m)
    return False, "; ".join(msgs[:2])


@_pred
def opens(ctx, a, min=None):  # noqa: A002
    _, js = _moving(ctx.step)
    owners = set(ctx.owners(ctx.solids(a)))
    j = next((j for j in js if owners & {p.split("#")[0] for p in j.get("parts", [])}), None)
    if not j:
        return None, f"no joint moves {a}"
    rng = float(j.get("max", 0) or 0) - float(j.get("min", 0) or 0)
    unit = "deg" if j.get("type") == "revolute" else "mm"
    if min is None:
        return rng > 0, f"opens {rng:.0f} {unit}"
    return rng >= min - 1e-6, f"opens {rng:.0f} {unit} (needs {min}){' - ' + j['note'][-80:] if j.get('note') else ''}"


def _overlap(a, b):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    c = BRepAlgoAPI_Common(a, b)
    return c.IsDone() and core.props(c.Shape())[0] > 1e-2


def assembly(step, names=None, max_solids=200):
    """Take the design (or the parts matching `names`) apart by removing, round by round, every solid that can move
    out along a principal direction without overlapping what is left. Returns the rounds and what stays locked."""
    from OCP.gp import gp_Trsf, gp_Vec
    from OCP.TopLoc import TopLoc_Location
    model = core.load(step)
    sel = [i for i in model if not names or any(__import__("fnmatch").fnmatchcase(i.owner, p) for p in names)]
    if len(sel) > max_solids:
        return {"ok": False, "error": f"{len(sel)} solids: give a unit (names) of at most {max_solids}"}
    left = {i.name: i for i in sel}
    bb = {i.name: core.bbox(i.shape, False) for i in sel}
    rounds = []
    dirs = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    while left:
        out = {}
        env = [min_(bb[m][k] for m in left) for k in range(3)] + [max_(bb[m][k + 3] for m in left) for k in range(3)]
        for n, inst in left.items():
            b = bb[n]
            step_ = max_(0.5, min_(b[k + 3] - b[k] for k in range(3)) / 2)
            for d in dirs:
                # move until it has left the envelope of what is left, in steps of half its smallest size
                k = next(i for i in range(3) if d[i])
                L = (env[k + 3] - b[k] if d[k] > 0 else b[k + 3] - env[k]) + 1.0
                ok = True
                nst = min_(60, max_(2, int(math.ceil(L / step_))))
                for t in [(i + 1) / nst for i in range(nst)]:
                    tr = gp_Trsf()
                    tr.SetTranslation(gp_Vec(*(c * L * t for c in d)))
                    moved = inst.shape.Moved(TopLoc_Location(tr))
                    mb = [b[k] + d[k % 3] * L * t for k in range(6)]
                    for m, other in left.items():
                        if m == n:
                            continue
                        ob = bb[m]
                        if all(mb[k] < ob[k + 3] and ob[k] < mb[k + 3] for k in range(3)) and _overlap(moved, other.shape):
                            ok = False
                            break
                    if not ok:
                        break
                if ok:
                    out[n] = d
                    break
        if not out:
            break
        rounds.append(sorted({left[n].owner for n in out}))
        for n in out:
            left.pop(n)
    locked = sorted({i.owner for i in left.values()})
    return {"ok": True, "rounds": len(rounds), "order": [r[:12] for r in rounds], "locked": locked,
            "solids": len(sel)}


@_pred
def disassemble(ctx, a):
    r = assembly(ctx.step, [a] if isinstance(a, str) else a)
    if not r.get("ok"):
        return None, r.get("error")
    return not r["locked"], (f"comes apart in {r['rounds']} steps" if not r["locked"]
                             else f"locked, cannot be taken apart: {', '.join(r['locked'][:6])}")


__all__ = ["walk", "reach", "opens", "assembly", "disassemble", "PRED"]
