"""Cosmetic threads: which smooth cylinder faces are threads, and their pitch. No thread geometry at all.

Building marks faces (mark, mark_like); a mark is found again after place / rotate by a transform-invariant signature,
like famreg colours. Marks of a library part belong to that solid only (scoped), so a plain pin of the same size is no
thread; marks of holes cut into own parts are global. A shape that has marks carries a flag (FLAG): the remembered operations
(speed.py) hand the marks on to the changed face when it is chamfered or cut again (carry). Pitch 0 in SCOPED says "this
face is no thread", for a plain hole drilled in a tap drill size. native.save writes them into the manifest ("threads" of a shape)
and the viewer (appjs/16-threads.js) draws the helix on the face.
"""
import contextlib
import math

MARKS = {}    # face signature -> pitch
SCOPED = {}   # (solid signature, face signature) -> pitch (0: no thread)
FLAG = "_cad4ai_thread"


def _cyl(f):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    ad = BRepAdaptor_Surface(f.wrapped)
    return (ad, ad.Cylinder()) if ad.GetType() == GeomAbs_Cylinder else (None, None)


def _concave(f, cyl):
    from OCP.TopAbs import TopAbs_REVERSED
    return (f.wrapped.Orientation() == TopAbs_REVERSED) == cyl.Direct()


def _sig(f, cyl):
    return (_concave(f, cyl), round(cyl.Radius(), 4), round(f.Area(), 3), len(f.Edges()))


def _line(cyl):
    d, o = cyl.Axis().Direction(), cyl.Axis().Location()
    return (o.X(), o.Y(), o.Z()), (d.X(), d.Y(), d.Z())


def _span(ad, cyl):
    """Start point on the axis, axis direction and length of a cylinder face."""
    o, d = _line(cyl)
    v0, v1 = ad.FirstVParameter(), ad.LastVParameter()
    return tuple(o[i] + v0 * d[i] for i in range(3)), d, v1 - v0


def _shapes(x):
    return [s for s in (x.vals() if hasattr(x, "vals") else [x]) if hasattr(s, "Faces")]


def mark(body, *zones):
    """Faces about the Z axis inside the zones (r, z0, z1, P) are threads of pitch P. Returns body."""
    mark_axis(body, [((0, 0, 0), (0, 0, 1), r, min(a, b), max(a, b), P) for r, a, b, P in zones])
    return body


def _on(zones, ad, cyl):
    """The zone (o, axis, r, t0, t1, ...) a cylinder face lies in, or None."""
    p, d, n = _span(ad, cyl)
    for z in zones:
        o, a, r, t0, t1 = z[:5]
        if abs(cyl.Radius() - r) > 1e-5 or abs(sum(x * y for x, y in zip(d, a))) < 1 - 1e-6:
            continue
        w = [p[i] - o[i] for i in range(3)]
        t = sum(x * y for x, y in zip(w, a))
        e = t + n * sum(x * y for x, y in zip(d, a))
        if math.dist(w, [t * x for x in a]) < 1e-4 and min(t, e) > t0 - 1e-3 and max(t, e) < t1 + 1e-3:
            return z
    return None


def mark_axis(body, zones):
    for s in _shapes(body):
        for f in s.Faces():
            ad, cyl = _cyl(f)
            z = _on(zones, ad, cyl) if ad is not None else None
            if z:
                MARKS[_sig(f, cyl)] = z[5]
                setattr(s, FLAG, True)


def _scope_marks(shape, zones):
    """Marks of `zones` (o, axis, r, t0, t1, P, global) for the solids of this shape only; the global ones for all as well."""
    from .famreg import _sig as solid_sig
    for so in shape.Solids():
        ss = None
        for f in so.Faces():
            ad, cyl = _cyl(f)
            z = _on(zones, ad, cyl) if ad is not None else None
            if z:
                ss, k = ss or solid_sig(so), _sig(f, cyl)
                SCOPED[(ss, k)] = z[5]
                if z[5] and z[6]:
                    MARKS[k] = z[5]
    setattr(shape, FLAG, True)


def plain(body, tools):
    """The faces of `body` on the cylinders of the tools are no threads, whatever else in the model has their size."""
    zones = [(*_span(ad, cyl)[:2], cyl.Radius(), 0.0, _span(ad, cyl)[2], 0, False)
             for t in tools for s in _shapes(t) for f in s.Faces() for ad, cyl in [_cyl(f)] if ad is not None]
    for s in _shapes(body):
        _scope_marks(s, zones)
    return body


def carry(result, sources):
    """Hand the marks of the source shapes on to `result` of an operation: a thread face that was chamfered or cut into has
    another signature and would lose its mark. Only shapes flagged as having marks cost anything."""
    zones = []
    for s in sources:
        if getattr(s, FLAG, False):
            for ss, k, _, ad, cyl, P in _scan(s):
                o, a, n = _span(ad, cyl)
                zones.append((o, a, cyl.Radius(), 0.0, n, P, k in MARKS))
    if zones and result is not None and hasattr(result, "Solids"):
        _scope_marks(result, zones)
    return result


def mark_like(body, tools, P=None):
    """Faces of `body` lying on the cylinders of the tool shapes (P, or the pitch a tool carries as _thread)."""
    zones = []
    for tool in tools:
        pitch = P or getattr(tool, "_thread", None)
        if not isinstance(pitch, (int, float)) or isinstance(pitch, bool):
            continue
        for s in _shapes(tool):
            for f in s.Faces():
                ad, cyl = _cyl(f)
                if ad is not None:
                    o, a, n = _span(ad, cyl)
                    zones.append((o, a, cyl.Radius(), 0.0, n, pitch))
    if zones:
        mark_axis(body, zones)
    return body


@contextlib.contextmanager
def scope(result):
    """Marks made inside belong to the solids of result[0] (a library part) only."""
    before = dict(MARKS)
    MARKS.clear()
    try:
        yield
        if MARKS and result:
            _keep(result[0], MARKS)
    finally:
        MARKS.clear()
        MARKS.update(before)


def _keep(shape, marks):
    from .famreg import _sig as solid_sig
    for s in _shapes(shape):
        for so in s.Solids():
            ss = None
            for f in so.Faces():
                ad, cyl = _cyl(f)
                if ad is not None and (k := _sig(f, cyl)) in marks:
                    ss = ss or solid_sig(so)
                    SCOPED[(ss, k)] = marks[k]


def find(shape):
    """[(solid signature, face signature, face, adaptor, cylinder, pitch)] of the thread faces of a cq.Shape."""
    return [x for x in _scan(shape) if x[5]]


def radii():
    """The radii of all marked faces: a shape without a cylinder of one of them has no mark."""
    return {k[1] for k in MARKS} | {k[1][1] for k in SCOPED}


def _scan(shape):
    """find() with the faces said to be plain (pitch 0)."""
    if not MARKS and not SCOPED:
        return []
    from .famreg import _sig as solid_sig
    marked = radii()
    out = []
    for so in shape.Solids():
        ss = None
        for f in so.Faces():
            ad, cyl = _cyl(f)
            if ad is None or round(cyl.Radius(), 4) not in marked:
                continue
            k = _sig(f, cyl)
            ss = ss or solid_sig(so)
            P = SCOPED.get((ss, k), MARKS.get(k))
            if P is not None:
                out.append((ss, k, f, ad, cyl, P))
    return out


def entries(shape, fmap):
    """{face index: [pitch, radius, start point, axis, length]} for the manifest (shape: TopoDS, its own frame)."""
    import cadquery as cq
    out = {}
    for _, _, f, ad, cyl, P in find(cq.Shape.cast(shape)):
        i = fmap.FindIndex(f.wrapped)
        if i:
            o, a, n = _span(ad, cyl)
            out[i - 1] = [round(P, 4), round(cyl.Radius(), 5), [round(x, 5) + 0.0 for x in o],
                          [round(x, 7) + 0.0 for x in a], round(n, 5)]
    return {str(i): out[i] for i in sorted(out)}


def dump(shape):
    """Marks of one shape as JSON data (a cached part keeps them beside its BREP); load() brings them back."""
    return [[list(ss), list(k), P] for ss, k, *_, P in _scan(shape)]


def load(data):
    for ss, k, P in data or []:
        SCOPED[(tuple(ss), tuple(k))] = P
