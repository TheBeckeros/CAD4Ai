"""What a part without a name is, from its shape: the sizes of its faces against the tables of the standards.

A foreign STEP calls its screws "Part17"; checks that go by names then see no screw at all and used to say "OK". Only an
exact match counts (every size of the row within TOL): a screw of ISO 4762 / 4017 / 7380 / 10642, a set screw, a nut, a washer,
a deep groove bearing. A bearing of another series with the same boundary sizes gets the deep groove code. Not read: pins,
circlips, keys (a plain cylinder or bar says nothing).
"""
import math

from . import core, scaffold, std

TOL = 0.06
MAX_FACES = 400     # a part with more is no plain standard part (a modelled thread stays far below)


def signature(shape):
    """The sizes along the main axis of round faces, or None: {ext, int (diameters), len, flats {across: planes}, cone, round}."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType as G
    from OCP.TopAbs import TopAbs_Orientation as O
    from OCP.TopoDS import TopoDS
    from . import native
    fmap = native._face_map(shape)
    if not 3 <= fmap.Extent() <= MAX_FACES:
        return None
    cyl, planes, cone, ball = [], [], 0, 0
    for k in range(1, fmap.Extent() + 1):
        f = TopoDS.Face_s(fmap.FindKey(k))
        s = BRepAdaptor_Surface(f)
        t = s.GetType()
        if t == G.GeomAbs_Cylinder:
            c = s.Cylinder()
            a = c.Axis()
            p, d = a.Location(), a.Direction()
            size = c.Radius() * abs(s.LastUParameter() - s.FirstUParameter()) * abs(s.LastVParameter() - s.FirstVParameter())
            out = (f.Orientation() == O.TopAbs_FORWARD) == c.Direct()
            cyl.append((size, 2 * c.Radius(), out, (p.X(), p.Y(), p.Z()), (d.X(), d.Y(), d.Z())))
        elif t == G.GeomAbs_Plane:
            p = s.Plane()
            n, q = p.Axis().Direction(), p.Location()
            planes.append(((n.X(), n.Y(), n.Z()), (q.X(), q.Y(), q.Z())))
        elif t == G.GeomAbs_Cone:
            cone += 1
        elif t in (G.GeomAbs_Sphere, G.GeomAbs_Torus):
            ball += 1
    if not cyl:
        return None
    _, _, _, o, z = max(cyl)
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))      # noqa: E731
    off = lambda p: tuple(x - y for x, y in zip(p, o))      # noqa: E731
    ext, inn = set(), set()
    for _, d, out, p, a in cyl:
        v = off(p)
        h = dot(v, z)
        if abs(abs(dot(a, z)) - 1) < 1e-4 and math.dist(v, tuple(h * x for x in z)) < .02:
            (ext if out else inn).add(round(d, 3))
    ends = [dot(off(q), z) for n, q in planes if abs(abs(dot(n, z)) - 1) < 1e-4]
    flats = {}
    for n, q in planes:
        if abs(dot(n, z)) < 1e-4:
            w = round(2 * abs(dot(off(q), n)), 2)
            flats[w] = flats.get(w, 0) + 1
    if len(ends) < 2:      # a round end: the exact box along the axis, for axes along X, Y or Z
        k = max(range(3), key=lambda i: abs(z[i]))
        if abs(abs(z[k]) - 1) > 1e-6:
            return None
        b = core.exact_bbox(shape) if hasattr(core, "exact_bbox") else _box(shape)
        ends = [b[k], b[k + 3]]
    return {"ext": sorted(ext), "int": sorted(inn), "len": max(ends) - min(ends), "ends": sorted({round(e - min(ends), 3) for e in ends}),
            "flats": flats, "cone": cone, "round": ball, "o": o, "z": z, "span": (min(ends), max(ends))}


def _box(shape):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, b, False, False)
    return b.Get()


def _is(a, b, tol=TOL):
    return abs(a - b) <= tol


def _hex(g, s):
    return any(n >= 6 and _is(w, s) for w, n in g["flats"].items())


def read(shape):
    """{"type", "standard"} of a shape that matches a row of the tables, else None."""
    g = signature(shape)
    if not g:
        return None
    big, n = g["ext"][-1] if g["ext"] else 0, g["len"]
    if g["int"] and big:
        for code, row in std.BEARING.items():
            if _is(row[0], g["int"][0]) and _is(row[1], big) and _is(row[2], n):
                return {"type": "bearing", "standard": code}
        for m, (d1, d2, h) in std.ISO7089.items():
            if _is(d1, g["int"][0]) and _is(d2, big) and _is(h, n) and len(g["ext"]) == 1:
                return {"type": "fastener", "standard": f"ISO 7089 {m}"}
    for m, thread in std.THREAD.items():
        d = std.nominal(m)
        if m in std.ISO4032 and g["int"]:
            s, h = std.ISO4032[m][:2]
            if _hex(g, s) and (_is(h, n) or _is(std.ISO4035.get(m, 0), n)) and .75 * d < g["int"][0] <= d + TOL:
                return {"type": "fastener", "standard": f"ISO {4032 if _is(h, n) else 4035} {m}"}
        if not any(.78 * d < e <= d + TOL for e in g["ext"]):
            continue
        L = None
        if m in std.ISO4762 and _is(std.ISO4762[m][0], big, .35) and _hex(g, std.ISO4762[m][2]) and any(_is(n - e, std.ISO4762[m][1]) or _is(e, std.ISO4762[m][1]) for e in g["ends"]):
            code, L = "ISO 4762", n - std.ISO4762[m][1]
        elif m in std.ISO4017 and _hex(g, std.ISO4017[m][0]) and any(_is(n - e, std.ISO4017[m][1]) or _is(e, std.ISO4017[m][1]) for e in g["ends"]):
            code, L = "ISO 4017", n - std.ISO4017[m][1]
        elif m in std.ISO7380 and _is(std.ISO7380[m][0], big, .5) and g["round"] and _hex(g, std.ISO7380[m][2]):
            seat = [x for e in g["ends"] for x in (e, n - e) if abs(n - x - std.ISO7380[m][1]) < .15 * d and _is(x, round(x))]
            code, L = "ISO 7380", seat[0] if seat else None
        elif m in std.ISO10642 and .85 < big / std.ISO10642[m][0] < 1.15 and g["cone"] and _hex(g, std.ISO10642[m][2]):
            code, L = "ISO 10642", n
        elif m in std.SETSCREW and _is(big, d) and _hex(g, std.SETSCREW[m]) and len(g["ext"]) <= 2 and n <= 6 * d:
            code, L = "ISO 4026", n
        if L is not None and L >= .6 * d and _is(L, round(L)):
            return {"type": "fastener", "standard": f"{code} {m}x{round(L)}"}
    return None


def _one(sols):
    """The solids of one part together (a bearing: rings, cage and balls), as they stand."""
    if len(sols) == 1:
        return sols[0].shape
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    c, b = TopoDS_Compound(), BRep_Builder()
    b.MakeCompound(c)
    for i in sols:
        b.Add(c, i.shape)
    return c


def info(step):
    """parts_info(step) with the entries of recognised parts: {owner: entry}."""
    out = dict(core.parts_info(step))
    for o, d in recognised(step).items():
        out[o] = {**(core._info_for(out, o) or {}), **d}
    return out


def tell(step, model):
    """Give the recognised parts of a loaded model their type and standard (Inst.info, with "read": name | shape)."""
    if all(said(i.info) for i in model):
        return
    found = recognised(step, model)
    for i in model:
        if i.owner in found and not said(i.info):
            i.info = {**(i.info or {}), **found[i.owner]}


def said(e):
    e = e or {}
    return bool(e.get("standard") or e.get("type") or e.get("designation") or e.get("custom_reason"))


def recognised(step, model=None):
    """{owner: {type, standard, read}} for the parts whose entry in parts.json says neither type nor standard (nor custom_reason)."""
    def go():
        given, by, seen, out = core.parts_info(step), {}, {}, {}
        from .insight import record
        placed = (record.read(step) or {}).get("library") or {}      # what parts.place() put there: no guess
        for i in model or core._load(step):      # not load(): it asks here again and would wait for its own lock
            by.setdefault(i.owner, []).append(i)
        for o, sols in by.items():
            if said(core._info_for(given, o)):
                continue
            if (placed.get(o) or {}).get("standard"):
                out[o] = {**placed[o], "read": "script"}
                continue
            k = scaffold.known(o)
            if k:
                out[o] = {**k, "read": "name"}
                continue
            key = "|".join(sorted(str(i.key) for i in sols))
            if key not in seen:
                try:
                    seen[key] = read(_one(sols))
                except Exception:  # noqa: BLE001 - an odd surface: the part stays unknown
                    seen[key] = None
            if seen[key]:
                out[o] = {**seen[key], "read": "shape"}
        return out
    return core.cached(step, "alike", "v4", lambda: {"parts": go()})["parts"]


def text(step):
    """One line on the parts known only by their shape: the reader can object."""
    by = {}
    for o, d in recognised(step).items():
        if d["read"] == "shape":
            by.setdefault(d["standard"], []).append(o)
    if not by:
        return []
    L = [f"{len(v)}x {k} ({', '.join(v[:2])}{' …' if len(v) > 2 else ''})" for k, v in sorted(by.items(), key=lambda x: -len(x[1]))]
    return ["shapes: known only by their form: " + "; ".join(L[:6]) + (f"; {len(L) - 6} more kinds" if len(L) > 6 else "") + " - checked as such; wrong? give the part its type in parts.json"]
