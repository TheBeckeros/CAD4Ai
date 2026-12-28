"""Build-time records, kept while a model script runs and written beside the model at its export as
<model>.build.json: {"origin": {part name: "script.py:123"}, "cuts": [...], "library": {part name: {"standard", "type",
"pieces"}}} ("library": what parts.place() put there, whatever the part is called; scaffold copies it to parts.json).

safe_cut(shape, tools, target=..., carriers=[...])
    one boolean cut of `shape` by the tools whose boxes reach it (no fuzzy tolerance). Every cut is recorded with
    the part it is made in, the line each tool is cut for (its carrier: the pipe, cable, shaft, screw that must pass
    through the hole) and volume / solid count before and after. Warns at once ([cut] ...) when the part falls
    apart, when a load-bearing part (a rod / tube by its shape, or load_bearing=True) loses more than LOAD_LOSS.
    The inspector later checks that every carrier really passes through its hole (an empty hole is a fault).
    A tool with carrier None is a shape feature (a pocket): not checked.

origin: cq.Assembly.add is wrapped (install()) to note the script file and line that adds each part, so a finding
points at the place to fix.
"""
import functools
import json
import os
import sys

from .. import timeline

_CUTS = []
_ORIGIN = {}
_STD = {}      # part name -> {"standard", "type", "pieces"} of a part placed from the library (parts.place)
_PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def reset():
    """A process that runs script after script starts each with an empty record: a part kept the line it had in the first run."""
    _CUTS.clear()
    _ORIGIN.clear()
    _STD.clear()


def _origins():
    """{part: "file.py:line"}. A project's own helper adds its parts on one line (house.add(...) for 3646 of them): there the line that
    called the helper is named, which is the place to change."""
    out = dict(_ORIGIN)
    for _ in range(3):
        by = {}
        for name, chain in out.items():
            by.setdefault(chain[0], []).append(name)
        for names in by.values():
            up = {out[n][1] for n in names if len(out[n]) > 1}
            if len(names) >= 5 and len(up) >= 3:
                for n in names:
                    if len(out[n]) > 1:
                        out[n] = out[n][1:]
    return {n: c[0] for n, c in out.items()}


@functools.lru_cache(2000)
def _script_file(fn, cwd):
    """The name of a file of the script, "" for one of the plugin or of a package (asked for each part again: 0.1 s for a house)."""
    low = fn.replace("\\", "/").lower()
    if os.path.abspath(fn).startswith(_PKG) or "/cadquery/" in low or "/site-packages/" in low or fn.startswith("<"):
        return ""
    return os.path.basename(fn)


def _caller():
    f, out, cwd = sys._getframe(2), [], os.getcwd()
    while f is not None and len(out) < 4:
        name = _script_file(f.f_code.co_filename, cwd)
        if name:
            out.append(f"{name}:{f.f_lineno}")
        f = f.f_back
    return out


def install():
    """Wrap cq.Assembly.add once to record where each part is added."""
    try:
        import cadquery as cq
    except Exception:  # noqa: BLE001
        return
    if getattr(cq.Assembly.add, "_cad4ai_origin", False):
        return
    orig = cq.Assembly.add

    def add(self, obj, *a, **k):
        r = orig(self, obj, *a, **k)
        try:
            name = k.get("name") or getattr(obj, "name", None)
            if name and name not in _ORIGIN:
                o = _caller()
                if o:
                    _ORIGIN[name] = o
                    timeline.part(o)
            if name and getattr(obj, "_cad4ai_std", None):
                _STD[name] = obj._cad4ai_std
            elif name and obj is not None:                     # a part of its own under a name that a library part had in an earlier model of this script
                _STD.pop(name, None)
        except Exception:  # noqa: BLE001 - never break a model script
            pass
        return r
    add._cad4ai_origin = True
    cq.Assembly.add = add


def _shape(x):
    return x.val() if hasattr(x, "val") and not hasattr(x, "Volume") else x


def _bb(s):
    b = s.BoundingBox()
    return [round(b.xmin, 3), round(b.ymin, 3), round(b.zmin, 3), round(b.xmax, 3), round(b.ymax, 3), round(b.zmax, 3)]


def _hits(a, b, eps=0.0):
    return all(a[k] < b[k + 3] - eps and b[k] < a[k + 3] - eps for k in range(3))


def safe_cut(shape, tools, *, target, carriers=None, load_bearing=None, quiet=False):
    """`shape` minus the `tools` that reach it; recorded for the inspector. carriers: one name (or None) per tool."""
    from .graph import LOAD_LOSS, shape_class
    wp = shape if hasattr(shape, "val") and not hasattr(shape, "Volume") else None
    s = _shape(shape)
    tools = [_shape(t) for t in (tools or [])]
    carriers = list(carriers) if carriers is not None else [None] * len(tools)
    if len(carriers) != len(tools):
        raise ValueError(f"safe_cut {target}: {len(tools)} tools but {len(carriers)} carriers")
    bb = _bb(s)
    hit = [(t, c) for t, c in zip(tools, carriers) if _hits(_bb(t), bb)]
    if not hit:
        return shape
    v0, n0 = s.Volume(), len(s.Solids())
    r = s.cut(*[t for t, _ in hit])
    v1, n1 = r.Volume(), len(r.Solids())
    if load_bearing is None:
        size = [bb[k + 3] - bb[k] for k in range(3)]
        load_bearing = shape_class(size, v0) in ("rod", "tube")
    rec = {"target": target, "tools": [{"bbox": _bb(t), "carrier": c} for t, c in hit],
           "vol_before": round(v0, 3), "vol_after": round(v1, 3), "solids_before": n0, "solids_after": n1,
           "load_bearing": bool(load_bearing), "bbox_after": _bb(r), "origin": (_caller() or [None])[0]}
    _CUTS.append(rec)
    if not quiet:
        loss = (v0 - v1) / v0 if v0 > 0 else 0.0
        if n1 > n0:
            print(f"[cut] {target}: falls apart into {n1} solids ({rec['origin']})")
        if load_bearing and loss > LOAD_LOSS:
            print(f"[cut] {target}: load-bearing part loses {loss:.0%} of its volume ({rec['origin']})")
    if wp is not None:
        import cadquery as cq
        return cq.Workplane(obj=r)
    return r


def flush(folder):
    """Write <model>.build.json beside the saved model and start a new record. Returns its path (None: nothing)."""
    from .. import core
    global _CUTS
    if not _CUTS and not _ORIGIN:
        return None
    p = core.side_base(folder) + ".build.json"
    data = {"origin": _origins(), "cuts": list(_CUTS)}
    if _STD:
        old = read(folder)
        was = {n: v for n, v in (old.get("library_was") or {}).items() if n in _STD}
        for n, d in (old.get("library") or {}).items():   # the script places another size now: parts.json may follow
            if n in _STD and d != _STD[n] and d not in was.get(n, []):
                was.setdefault(n, []).append(d)
        data["library"] = {n: dict(d) for n, d in _STD.items()}
        if was:
            data["library_was"] = was
    try:
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
    except OSError:
        return None
    _CUTS = []
    return p


def read(step):
    from .. import core
    try:
        with open(core.side_base(step) + ".build.json", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {"origin": {}, "cuts": []}
