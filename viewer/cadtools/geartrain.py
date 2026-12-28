"""Library gears that mesh (GEAR m2 z20 b15 ..): found by where they stand, so that they turn together and their teeth are judged.

Two gears mesh when their axes are parallel, as far apart as their teeth ask for, and they stand side by side. `drives` gives motion.py the ratio
for wheels that rotate; `teeth` judges a tooth's root (Lewis' form factor, half as much again for the notch) and its flank (Hertz, as in ISO 6336
without its many factors). An estimate for a first size: speed, hardness and quality are not in it."""
import math

import numpy as np

from . import core


def gears(step):
    """{part: {"m", "z", "b", "beta", "at": a point on its axis, "axis", "lo", "hi"}} of the gears of a model."""
    from . import std
    info, out = core.parts_info(step), {}
    for i in core.load(step):
        code = str({**(i.info or {}), **core._info_for(info, i.owner)}.get("standard") or "")
        if not code.upper().startswith("GEAR") or i.owner in out:
            continue
        try:
            d = std.dims(code)
        except (ValueError, KeyError, LookupError):
            continue
        b = np.array(core.bbox(i.shape), float).reshape(2, 3)
        ax = _axis(i.shape)
        if ax is None:
            continue
        mid = b.mean(0)
        P = np.array(core.mesh(i.shape)[0], float) @ ax
        out[i.owner] = {"m": float(d["m"]), "z": int(d["z"]), "b": float(d["b"]), "beta": float(d.get("beta") or 0), "at": mid, "axis": ax, "lo": float(P.min()), "hi": float(P.max())}
    return out


def _axis(shape):
    """The direction a gear turns about: across its largest flat face."""
    from . import drawing
    f = max((x for x in drawing._surfaces(shape) if x[0] == "plane"), key=lambda x: x[1], default=None)
    return None if f is None else np.array(f[2], float) / np.linalg.norm(f[2])


def meshes(step):
    """[(part, part)] of the gears in mesh."""
    g = gears(step)
    names, out = sorted(g), []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            p, q = g[a], g[b]
            if p["m"] != q["m"] or abs(abs(p["axis"] @ q["axis"]) - 1) > 1e-4 or abs(abs(p["beta"]) - abs(q["beta"])) > .01:
                continue
            w = q["at"] - p["at"]
            off = float(np.linalg.norm(w - (w @ p["axis"]) * p["axis"]))
            want = p["m"] * (p["z"] + q["z"]) / 2 / math.cos(math.radians(p["beta"]))
            lo, hi = sorted((q["at"] @ p["axis"] + s * (q["hi"] - q["lo"]) / 2) for s in (-1, 1))
            if abs(off - want) < .6 * p["m"] and min(p["hi"], hi) - max(p["lo"], lo) > .2 * min(p["b"], q["b"]):
                out.append((a, b))
    return out, g


def contact(p, q):
    """Where two gears push each other, as a pair of loads.Frame: on the pitch line, both flanks, 20 degrees off the common tangent."""
    ax = p["axis"]
    w = q["at"] - p["at"]
    r = w - (w @ ax) * ax
    r /= np.linalg.norm(r)
    t = np.cross(ax, r)
    lo, hi = sorted((q["at"] @ ax + s * (q["hi"] - q["lo"]) / 2) for s in (-1, 1))
    lo, hi = max(p["lo"], lo), min(p["hi"], hi)
    o = p["at"] - (p["at"] @ ax) * ax + r * p["m"] * p["z"] / 2 / math.cos(math.radians(p["beta"]))
    P, N = [], []
    for s in (1, -1):
        n = math.cos(math.radians(20)) * s * t + math.sin(math.radians(20)) * r
        for h in np.linspace(lo, hi, 5)[1:-1]:
            P.append((o + h * ax).tolist())
            N.append(n.tolist())
    return {"p": P, "n": N, "w": [.2 * p["m"] * (hi - lo) / 3] * len(P)}


def drives(step, groups):
    """{owner: (part it is driven by, ratio)}: groups = {owner of a motion key: the parts that turn with it}, the first of each train drives."""
    pairs, g = meshes(step)
    of = {p: o for o, ps in groups.items() for p in ps}
    near = {}
    for a, b in pairs:
        if a in of and b in of and of[a] != of[b]:
            near.setdefault(of[a], []).append((of[b], g[a], g[b]))
            near.setdefault(of[b], []).append((of[a], g[b], g[a]))
    out, axes, done = {}, {}, set()
    for first in groups:                                       # in the order of parts.json
        if first in done or first not in near:
            continue
        done.add(first)
        todo = [first]
        axes[first] = near[first][0][1]["axis"]
        while todo:
            n = todo.pop(0)
            for o, me, it in near[n]:
                if o not in done:
                    done.add(o)
                    axes[o] = axes[n] if abs(axes[n] @ it["axis"]) > .999 else it["axis"]
                    out[o] = (n, -me["z"] / it["z"])           # both counted about the same direction: they turn against each other
                    todo.append(o)
    return out, {k: core.r(v.tolist(), 6) for k, v in axes.items()}


def teeth(a, b, Ft, E=(210000.0, 210000.0)):
    """Ft [N] on the pitch circle of two gears: {"root": [MPa, MPa], "flank": MPa, "Ft"} with the root stress of each and the pressure of the flanks."""
    w = min(a["b"], b["b"])
    root = [1.5 * Ft / (w * g["m"] * math.pi * (.154 - .912 / max(g["z"], 12))) for g in (a, b)]
    s, l = sorted((a, b), key=lambda g: g["z"])
    d1, u = s["m"] * s["z"], l["z"] / s["z"]
    ZE = math.sqrt(1 / (math.pi * (.91 / E[0] + .91 / E[1])))
    return {"Ft": Ft, "root": root, "flank": ZE * 2.49 * math.sqrt(Ft / (w * d1) * (u + 1) / u)}
