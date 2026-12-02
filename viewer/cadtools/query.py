"""cad4ai query: many small geometry questions about one model in one call, instead of a throwaway CadQuery script.

    cad4ai query M.cad4ai "bbox G_BEAM" "volume G_*" "dist G_BEAM X_RAIL_L" "overlap A B" "faces BRACKET >Z"
                          "holes BRACKET" "section G_BEAM Z=120" "at 175,-838,570" "largest 5" "parts G_*"

One model load, every answer as JSON (`results`: one entry per question, in order; a failing question gives its
error, the others still run). Works on a .cad4ai model and on a foreign STEP. PART is a part name, a case-insensitive
substring, or a glob (`G_*`, `*_M5x12_??`); a question about one part asked with a glob answers for every match
(at most 30). The self-enhance analysis found 92 + 39 + 81 scripts that measured, intersected or imported a STEP by
hand: this is the one call for all of them.

Questions
  parts [GLOB]             names, count (and type / standard from parts.json)
  info PART                size, min / max, volume, area, mass, centre of mass, type, material
  bbox | size | volume | area | center | mass  PART
  faces PART [SELECTOR]    face counts by type; with a CadQuery selector (>Z, <X, %PLANE, |Z, #Z ...) the matching
                           faces: type, area, centre, normal (at most 12)
  holes PART               holes (patterns), shafts, big planes (the digest of `cad4ai holes`)
  dist A B                 smallest distance and its two points, centre-of-mass distance
  overlap A B              volume of the intersection (0 = no interference), its box
  section PART PLANE       PLANE: Z=120 | X=0 | "p=x,y,z n=nx,ny,nz": area, box, loops per part
  at X,Y,Z [R]             parts that contain the point, and the nearest parts within R mm (default 5)
  largest [N] [GLOB]       the N biggest parts by volume
"""
import fnmatch
import math
import shlex

from . import core

MAX_MATCH = 30


def _match(model, pat):
    """Instances whose name or owner matches: exact, glob, else case-insensitive substring."""
    ex = [i for i in model if i.name == pat or i.owner == pat]
    if ex:
        return ex
    if any(c in pat for c in "*?["):
        return [i for i in model if fnmatch.fnmatchcase(i.name, pat) or fnmatch.fnmatchcase(i.owner, pat)
                or fnmatch.fnmatch(i.name.lower(), pat.lower())]
    return [i for i in model if pat.lower() in i.name.lower()]


def _one(model, pat):
    m = _match(model, pat)
    if not m:
        raise ValueError(f"no part '{pat}'")
    if len(m) > 1 and not any(c in pat for c in "*?["):
        exact = [i for i in m if i.name.lower() == pat.lower()]
        if len(exact) == 1:
            return exact[0]
        raise ValueError(f"'{pat}' matches {len(m)} parts ({', '.join(i.name for i in m[:6])}...): name one, or use a glob")
    return m[0]


def _each(model, pat, fn):
    m = _match(model, pat)
    if not m:
        raise ValueError(f"no part '{pat}'")
    if len(m) == 1:
        return fn(m[0])
    return {"matches": len(m), "parts": {i.name: fn(i) for i in m[:MAX_MATCH]},
            **({"more": len(m) - MAX_MATCH} if len(m) > MAX_MATCH else {})}


def _bb(i):
    b = core.bbox(i.shape)
    return {"min": core.r(b[:3], 3), "max": core.r(b[3:], 3), "size": core.r([b[3] - b[0], b[4] - b[1], b[5] - b[2]], 3)}


def _info(i):
    vol, area, com = core.props(i.shape)
    out = dict(_bb(i), volume=core.r(vol, 2), area=core.r(area, 2), center=core.r(com, 3),
               mass_g=core.r(vol * core.density_of(i.material) / 1000, 2))
    if i.type:
        out["type"] = i.type
    if i.material:
        out["material"] = i.material
    if (i.info or {}).get("standard"):
        out["standard"] = i.info["standard"]
    return out


def _faces(i, sel=None):
    import cadquery as cq
    from .digest import face_types
    if not sel:
        return {"faces": face_types(i.shape)}
    fs = cq.Workplane().add(cq.Shape.cast(i.shape)).faces(sel).vals()
    out = []
    for f in fs[:12]:
        c = f.Center()
        try:
            n = f.normalAt(c)
            n = core.r([n.x, n.y, n.z], 4)
        except Exception:  # noqa: BLE001 - a face without a normal at its centre
            n = None
        out.append({"type": f.geomType(), "area": core.r(f.Area(), 2), "center": core.r([c.x, c.y, c.z], 3), "normal": n})
    return {"selector": sel, "n": len(fs), "faces": out}


def _dist(a, b):
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    d = BRepExtrema_DistShapeShape(a.shape, b.shape)
    p1, p2 = d.PointOnShape1(1), d.PointOnShape2(1)
    ca, cb = core.props(a.shape)[2], core.props(b.shape)[2]
    return {"a": a.name, "b": b.name, "min_dist": core.r(d.Value(), 4), "pa": core.r([p1.X(), p1.Y(), p1.Z()], 3),
            "pb": core.r([p2.X(), p2.Y(), p2.Z()], 3), "com_dist": core.r(math.dist(ca, cb), 3)}


def _overlap(a, b):
    import cadquery as cq
    ba, bb = core.bbox(a.shape, False), core.bbox(b.shape, False)
    if any(ba[k + 3] < bb[k] or bb[k + 3] < ba[k] for k in range(3)):
        return {"a": a.name, "b": b.name, "overlap_mm3": 0.0, "boxes_apart": True}
    x = cq.Shape.cast(a.shape).intersect(cq.Shape.cast(b.shape))
    v = x.Volume()
    out = {"a": a.name, "b": b.name, "overlap_mm3": core.r(v, 3)}
    if v > 1e-6:
        bx = x.BoundingBox()
        out["box"] = {"min": core.r([bx.xmin, bx.ymin, bx.zmin], 3), "max": core.r([bx.xmax, bx.ymax, bx.zmax], 3)}
    return out


def _at(model, p, radius=5.0):
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.TopAbs import TopAbs_IN, TopAbs_ON
    from OCP.gp import gp_Pnt
    pt = gp_Pnt(*p)
    v = BRepBuilderAPI_MakeVertex(pt).Vertex()
    inside, near = [], []
    for i in model:
        b = core.bbox(i.shape, False)
        if any(p[k] < b[k] - radius or p[k] > b[k + 3] + radius for k in range(3)):
            continue
        c = BRepClass3d_SolidClassifier(i.shape, pt, 1e-6)
        st = c.State()
        if st == TopAbs_IN:
            inside.append(i.name)
        elif st == TopAbs_ON:
            inside.append(i.name + " (on its surface)")
        else:
            d = BRepExtrema_DistShapeShape(v, i.shape)
            if d.IsDone() and d.Value() <= radius:
                near.append((core.r(d.Value(), 3), i.name))
    return {"point": list(p), "inside": inside, "nearest": [{"part": n, "dist": d} for d, n in sorted(near)[:8]]}


def ask(model, step, q):
    t = shlex.split(q, posix=True) if isinstance(q, str) else list(q)
    if not t:
        raise ValueError("empty question")
    op, args = t[0].lower(), t[1:]
    need = {"bbox": 1, "size": 1, "volume": 1, "area": 1, "center": 1, "mass": 1, "info": 1, "faces": 1, "holes": 1,
            "dist": 2, "overlap": 2, "section": 2, "at": 1}
    if len(args) < need.get(op, 0):
        raise ValueError(f"'{op}' needs {need[op]} argument(s)")
    if op == "parts":
        m = _match(model, args[0]) if args else list(model)
        return {"n": len(m), "parts": [i.name + (f" [{i.info['standard']}]" if (i.info or {}).get("standard") else "")
                                      for i in m[:200]]}
    if op == "info":
        return _each(model, args[0], _info)
    if op in ("bbox", "size"):
        return _each(model, args[0], (lambda i: _bb(i)["size"]) if op == "size" else _bb)
    if op in ("volume", "area", "center", "mass"):
        key = {"volume": "volume", "area": "area", "center": "center", "mass": "mass_g"}[op]
        return _each(model, args[0], lambda i: _info(i)[key])
    if op == "faces":
        return _each(model, args[0], lambda i: _faces(i, " ".join(args[1:]) or None))
    if op == "holes":
        from .digest import part_digest
        return _each(model, args[0], lambda i: {k: v for k, v in part_digest(i).items()
                                                if k in ("holes", "shafts", "planes", "partial_cyl", "size")})
    if op == "dist":
        return _dist(_one(model, args[0]), _one(model, args[1]))
    if op == "overlap":
        return _overlap(_one(model, args[0]), _one(model, args[1]))
    if op == "section":
        from . import measure
        names = [i.name for i in _match(model, args[0])][:MAX_MATCH]
        if not names:
            raise ValueError(f"no part '{args[0]}'")
        r = measure.section(step, " ".join(args[1:]), names, svg=False)
        return {k: v for k, v in r.items() if k != "ok"}
    if op == "at":
        p = [float(x) for x in args[0].replace(";", ",").split(",")]
        if len(p) != 3:
            raise ValueError("at X,Y,Z")
        return _at(model, p, float(args[1]) if len(args) > 1 else 5.0)
    if op == "largest":
        n = int(args[0]) if args and args[0].isdigit() else 5
        pat = next((a for a in args if not a.isdigit()), None)
        m = _match(model, pat) if pat else list(model)
        vs = sorted(((core.props(i.shape)[0], i.name) for i in m), reverse=True)[:n]
        return [{"part": nm, "volume": core.r(v, 1)} for v, nm in vs]
    raise ValueError(f"unknown question '{op}' (parts info bbox size volume area center mass faces holes dist "
                     "overlap section at largest)")


def query(step, questions):
    model = core.load(step)
    out = []
    for q in questions:
        try:
            out.append({"q": q, "a": ask(model, step, q)})
        except SystemExit as e:      # core helpers stop with a JSON message on an unknown part
            out.append({"q": q, "error": str(e)[:300]})
        except Exception as e:  # noqa: BLE001 - one bad question must not cost the others
            out.append({"q": q, "error": f"{type(e).__name__}: {e}"[:300]})
    return {"ok": all("error" not in r for r in out), "model": step, "parts": len(model), "results": out}
