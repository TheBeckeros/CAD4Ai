"""A foreign part back as a parametric script: `cad4ai retrace X.step [PART] [--out part.py]`.

A STEP has faces and no dimensions. Here the solid is read the way a person would redraw it:

1. the direction most of it was made in (or the axis it was turned about);
2. what does not fit that direction - chamfers, roundings, holes and pockets from the side - is filled in for the moment
   (OCCT defeaturing) and kept as a list of cuts and additions;
3. what is left is a stack of outlines with thicknesses, or a turned profile; round holes come out as holes;
4. the filled lumps are read the same way, one level down.

The result is written as a CadQuery script with the sizes as named parameters, RUN, and compared with the original by
volume. The comparison is part of the answer: a script that does not give the same solid says where it differs."""
import math
import os
import time

from . import core

TOL = 1e-3          # [mm] two coordinates are the same
ATOL = 1e-4         # two directions are the same (1 - |cos|)
GOOD = 2e-4         # [-] of the volume may differ: the script gives the same part
DEPTH = 2           # how deep filled lumps are read
MAX_FACES = 900
MAX_LUMPS = 24
BUDGET = 40.0       # [s] for one part; what was not read by then is named


class NoTrace(ValueError):
    pass


def _r(v, n=3):
    v = round(v, n)
    return 0.0 if v == 0 else v


def _num(v):
    s = f"{_r(v, 3):.3f}".rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a):
    n = math.sqrt(_dot(a, a)) or 1.0
    return tuple(c / n for c in a)


def _par(a, b):
    return abs(abs(_dot(a, b)) - 1) < ATOL


def _perp(a, b):
    return abs(_dot(a, b)) < 2e-3


# ---------------------------------------------------------------- faces

class Face:
    """What a face is made on: kind, its direction (normal or axis), a point of the axis, radius."""

    def __init__(self, i, f):
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.GeomAbs import GeomAbs_SurfaceType as T
        self.i, self.f, self.area = i, f, f.Area()
        s = BRepAdaptor_Surface(f.wrapped)
        t = s.GetType()
        self.dir = self.at = self.r = None
        xyz = lambda p: (p.X(), p.Y(), p.Z())  # noqa: E731
        if t == T.GeomAbs_Plane:
            self.kind = "plane"
            self.dir, self.at = xyz(s.Plane().Axis().Direction()), xyz(s.Plane().Location())
        elif t == T.GeomAbs_Cylinder:
            c = s.Cylinder()
            self.kind, self.dir, self.at, self.r = "cyl", xyz(c.Axis().Direction()), xyz(c.Axis().Location()), c.Radius()
        elif t == T.GeomAbs_Cone:
            c = s.Cone()
            self.kind, self.dir, self.at, self.r = "cone", xyz(c.Axis().Direction()), xyz(c.Axis().Location()), c.RefRadius()
        elif t == T.GeomAbs_Torus:
            c = s.Torus()
            self.minor = c.MinorRadius()
            self.kind, self.dir, self.at, self.r = "torus", xyz(c.Axis().Direction()), xyz(c.Axis().Location()), c.MajorRadius()
        elif t == T.GeomAbs_Sphere:
            c = s.Sphere()
            self.kind, self.at, self.r = "sphere", xyz(c.Location()), c.Radius()
        elif t == T.GeomAbs_SurfaceOfExtrusion:
            self.kind, self.dir = "extr", xyz(s.Direction())
        elif t == T.GeomAbs_SurfaceOfRevolution:
            a = s.AxeOfRevolution()
            self.kind, self.dir, self.at = "revol", xyz(a.Direction()), xyz(a.Location())
        else:
            self.kind = "free"

    def inside(self):
        """Does a round face look at its own axis (a hole), not away from it (a shaft)?"""
        if not hasattr(self, "_in"):
            self._in = False
            if self.kind in ("cyl", "cone", "torus"):
                from OCP.BRepAdaptor import BRepAdaptor_Surface
                from OCP.BRepTools import BRepTools
                from OCP.gp import gp_Pnt, gp_Vec
                from OCP.TopAbs import TopAbs_REVERSED
                s = BRepAdaptor_Surface(self.f.wrapped)
                u0, u1, v0, v1 = BRepTools.UVBounds_s(self.f.wrapped)
                p, du, dv = gp_Pnt(), gp_Vec(), gp_Vec()
                s.D1((u0 + u1) / 2, (v0 + v1) / 2, p, du, dv)
                n = du.Crossed(dv)
                k = -1 if self.f.wrapped.Orientation() == TopAbs_REVERSED else 1
                q = (p.X(), p.Y(), p.Z())
                d = tuple(x - y for x, y in zip(q, self.at))
                h = _dot(d, self.dir)
                out = tuple(x - h * y for x, y in zip(d, self.dir))
                self._in = k * _dot((n.X(), n.Y(), n.Z()), out) < 0
                self.turn = u1 - u0
        return self._in

    def along(self, a):
        """Does it fit a body extruded along `a`?"""
        if self.kind == "plane":
            return _par(self.dir, a) or _perp(self.dir, a)
        return self.kind in ("cyl", "extr") and _par(self.dir, a)

    def about(self, at, a):
        """Does it fit a body turned about the axis through `at` along `a`?"""
        if self.kind == "plane":
            return _par(self.dir, a)
        if self.kind == "sphere":
            return _axis_dist(self.at, at, a) < 5 * TOL
        return self.kind in ("cyl", "cone", "torus", "revol") and _par(self.dir, a) and _axis_dist(self.at, at, a) < 5 * TOL


def _axis_dist(p, at, a):
    d = tuple(x - y for x, y in zip(p, at))
    return math.sqrt(max(0.0, _dot(d, d) - _dot(d, a) ** 2))


def faces_of(solid):
    return [Face(i, f) for i, f in enumerate(solid.Faces())]


def _clusters(items):
    """[(direction, weight)] merged: parallel directions are one."""
    out = []
    for d, w in items:
        for c in out:
            if _par(c[0], d):
                c[1] += w
                break
        else:
            out.append([_unit(d), w])
    return sorted(out, key=lambda c: -c[1])


def directions(faces):
    """Directions the body may be extruded along, the best first."""
    cand = _clusters([(f.dir, f.area) for f in faces if f.dir])
    out = [(sum(f.area for f in faces if f.along(d)), d) for d, _ in cand[:12]]
    out.sort(key=lambda x: -x[0])
    return [(_lead(d), a) for a, d in out]


def _lead(d):
    """The same direction pointing to the positive side, exact when it is one of the model's axes."""
    d = tuple(round(c) + 0.0 if abs(c - round(c)) < 1e-6 else c for c in d)
    return tuple(-c for c in d) if next((c for c in d if abs(c) > 1e-9), 1) < 0 else d


def axes(faces):
    """Axes the body may have been turned about: [(point, direction, area that fits)]."""
    out = []
    for f in faces:
        if f.kind not in ("cyl", "cone", "torus", "revol"):
            continue
        d = _lead(_unit(f.dir))
        if not any(_par(d, x[1]) and _axis_dist(f.at, x[0], d) < 5 * TOL for x in out):
            out.append((f.at, d))
    return sorted([(p, d, sum(f.area for f in faces if f.about(p, d))) for p, d in out], key=lambda x: -x[2])


# ---------------------------------------------------------------- filling in what does not fit

def _defeature(solid, faces):
    """The solid without these faces, their neighbours extended; None when OCCT cannot."""
    import cadquery as cq
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Defeaturing
    d = BRepAlgoAPI_Defeaturing()
    d.SetShape(solid.wrapped)
    for f in faces:
        d.AddFaceToRemove(f.f.wrapped)
    d.SetRunParallel(False)
    d.Build()
    if not d.IsDone() or d.Shape() is None or d.Shape().IsNull():
        return None
    out = cq.Shape.cast(d.Shape()).Solids()
    if len(out) != 1 or not out[0].isValid() or out[0].Volume() <= 0:
        return None
    if len(out[0].Faces()) >= len(solid.Faces()):
        return None
    return out[0]


def _groups(solid, faces, bad):
    """The misfit faces in connected groups (sharing an edge), the smallest first."""
    near, ids = _neighbours(solid, faces), {f.i for f in bad}
    left, by, out = set(ids), {f.i: f for f in bad}, []
    while left:
        todo, got = [min(left)], []
        while todo:
            i = todo.pop()
            if i in left:
                left.discard(i)
                got.append(by[i])
                todo += [j for j in near[i] if j in left]
        out.append(got)
    return sorted(out, key=lambda g: sum(f.area for f in g))


def _bores(solid, faces, fits):
    """Holes that do not fit as a whole: every group of coaxial faces looking inwards that has a misfit among them (a
    countersink, a hole from the side), with the floors between them."""
    out = []
    for f in faces:
        if f.kind in ("cyl", "cone") and f.inside():
            for g in out:
                if _par(g[0].dir, f.dir) and _axis_dist(f.at, g[0].at, g[0].dir) < 5 * TOL:
                    g.append(f)
                    break
            else:
                out.append([f])
    out = [g for g in out if any(not fits(f) for f in g)]
    near = _neighbours(solid, faces) if out else {}
    good = []
    for g in out:
        for part in _connected(g, near, faces):   # two holes on one axis, in two walls, are two holes
            if not any(not fits(f) for f in part):
                continue
            ids = {f.i for f in part}
            if sum(f.turn for f in part if f.kind == "cyl") < 6 and sum(f.turn for f in part) < 6:
                continue      # an inside rounding, no hole
            floors = [f for f in faces if f.i not in ids and f.kind == "plane" and _par(f.dir, part[0].dir) and near[f.i] and near[f.i] <= ids]
            tips = [f for f in faces if f.i not in ids and f.kind in ("sphere", "torus") and near[f.i] and near[f.i] <= ids]
            good.append(part + floors + tips)
    return good


def _neighbours(solid, faces):
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape, TopTools_IndexedMapOfShape
    ids = TopTools_IndexedMapOfShape()
    for f in faces:
        ids.Add(f.f.wrapped)
    m, near = TopTools_IndexedDataMapOfShapeListOfShape(), {f.i: set() for f in faces}
    TopExp.MapShapesAndAncestors_s(solid.wrapped, TopAbs_EDGE, TopAbs_FACE, m)
    for k in range(1, m.Extent() + 1):
        at = {ids.FindIndex(s) - 1 for s in m.FindFromIndex(k)}
        for a in at:
            near[a] |= at - {a}
    return near


def _connected(group, near, faces):
    """Parts of a group that hang together, also over a floor between two of them."""
    left, out = {f.i: f for f in group}, []
    link = {i: set(near[i]) for i in left}
    for f in faces:
        if f.i not in left and f.kind == "plane":
            on = near[f.i] & set(left)
            if len(on) > 1 and near[f.i] <= set(left):
                for i in on:
                    link[i] |= on
    while left:
        todo, got = [next(iter(left))], []
        while todo:
            i = todo.pop()
            if i in left:
                got.append(left.pop(i))
                todo += [j for j in link[i] if j in left]
        out.append(got)
    return out


def _take_bores(solid, fits):
    """-> (the solid with those holes filled, [(filled lump, the faces of its hole)])."""
    lumps = []

    def owned(ls):
        for s in ls:
            if s.Volume() > 1e-9:
                c = s.Center().toTuple()
                g = [g for g in groups if _axis_dist(c, g[0].at, _unit(g[0].dir)) < .05 * g[0].r]
                lumps.append((s, g[0] if len(g) == 1 else None))
    faces = faces_of(solid)
    groups = _bores(solid, faces, fits)
    if not groups:
        return solid, lumps
    all_ = _defeature(solid, [f for g in groups for f in g])
    if all_ is not None:
        owned(all_.cut(solid).Solids())
        return all_, lumps
    for g in groups:
        cur = faces_of(solid)
        same = [c for c in cur for x in g if c.kind == x.kind and abs(c.area - x.area) < 1e-6 * max(1, x.area) and (c.f.Center() - x.f.Center()).Length < 1e-5]
        new = _defeature(solid, same) if same else None
        if new is not None:
            owned(new.cut(solid).Solids())
            solid = new
    return solid, lumps


def _bore_tree(group, lump, target):
    """A hole told by its own walls: the cylinders and cones along its axis as a turned tool. Its ends may be round (a hole
    across a shaft), the tool then sticks out; None when it would touch the part or leave something standing."""
    a = _lead(_unit(group[0].dir))
    at = group[0].at
    at = tuple(p - _dot(at, a) * q for p, q in zip(at, a))      # the foot of the axis: t is the distance along it
    walls = [f for f in group if f.kind in ("cyl", "cone")]
    if len(walls) + sum(f.kind == "plane" for f in group) < len(group):
        return None
    flat = [_dot(f.at, a) for f in group if f.kind == "plane"]
    pieces = []
    for f in walls:
        ts, rs = [], []
        for e in f.f.Edges():
            for k in (0, .25, .5, .75, 1):
                p = e.positionAt(k).toTuple()
                ts.append(_dot(p, a))
                rs.append((_dot(p, a), _axis_dist(p, at, a)))
        t0, t1 = min(ts), max(ts)
        if f.kind == "cyl":
            pieces.append((t0, f.r, t1, f.r))
        else:
            pieces.append((t0, min(rs)[1], t1, max(rs)[1]))
    b = lump.BoundingBox()
    corner = [_dot((x, y, z), a) for x in (b.xmin, b.xmax) for y in (b.ymin, b.ymax) for z in (b.zmin, b.zmax)]
    pieces = [p for p in pieces if p[2] > min(corner) - TOL and p[0] < max(corner) + TOL]
    joined = []
    for p in sorted(pieces, key=lambda p: (p[0], p[2])):       # two halves of one cylinder are one
        q = joined[-1] if joined else None
        if q and abs(q[0] - p[0]) < 5 * TOL and abs(q[2] - p[2]) < 5 * TOL and abs(q[1] - p[1]) < 5 * TOL:
            continue
        joined.append(list(p))
    if not joined or any(abs(p[2] - q[0]) > .02 and p[2] < q[0] for p, q in zip(joined, joined[1:])):
        return None
    far = max(max(p[1], p[3]) for p in joined)
    vol = lump.Volume()
    x = _long_dir([], a)
    fr0 = Frame(at, x, tuple(-c for c in _cross(a, x)))
    for lo, hi in ((0, 0), (far, far), (far, 0), (0, far)):
        ps = [list(p) for p in joined]
        if lo and any(abs(ps[0][0] - z) < 5 * TOL for z in flat) or hi and any(abs(ps[-1][2] - z) < 5 * TOL for z in flat):
            continue
        pts = [(0.0, ps[0][0] - lo)]
        if lo:
            pts.append((ps[0][1], ps[0][0] - lo))
        for p in ps:
            for q in ((p[1], p[0]), (p[3], p[2])):
                if math.dist(q, pts[-1]) > TOL:
                    pts.append(q)
        if hi:
            pts.append((ps[-1][3], ps[-1][2] + hi))
        pts.append((0.0, ps[-1][2] + hi))
        low = pts[0][1]
        pts = [p for i, p in enumerate((r, t - low) for r, t in pts) if not i or p != pts[i - 1]]
        fr = Frame(tuple(p + low * q for p, q in zip(at, a)), fr0.x, fr0.n)
        segs = _join([["line", p, q] for p, q in zip(pts, pts[1:] + pts[:1]) if math.dist(p, q) > TOL])
        t = {"type": "turned", "frame": fr, "axis": a, "profiles": [(segs, [])], "lumps": [], "edges": [], "cones": [], "n": a, "why": [], "off": 0.0}
        try:
            t["made"] = build(t)
            left = sum(s.Volume() for s in lump.cut(t["made"]).Solids())
            hurt = sum(s.Volume() for s in t["made"].intersect(target).Solids())
        except Exception:  # noqa: BLE001 - read as a lump then
            return None
        if left < 1e-3 * vol and hurt < 1e-3 * vol:
            return t
    return None


def _pass_tree(lump, target, sign):
    """A lump as one pass of a tool: an outline pushed through, past the round skin of the part into the air (for added
    material: into the part). None when no single outline does it without touching anything else."""
    vol, faces = lump.Volume(), faces_of(lump)
    if len(faces) > 60:
        return None
    b = lump.BoundingBox()
    size, over = 4 * b.DiagonalLength + 10, .5 * b.DiagonalLength
    for d, _ in directions(faces)[:4]:
        fr = Frame(lump.Center().toTuple(), _long_dir(faces, d), d)
        hs = [fr.local(v.toTuple())[2] for v in lump.Vertices()]
        for e in lump.Edges():
            if e.geomType() != "LINE":
                hs += [fr.local(e.positionAt(k).toTuple())[2] for k in (.25, .5, .75)]
        lo, hi = min(hs), max(hs)
        flat = [fr.local(f.f.Center().toTuple())[2] for f in faces if f.kind == "plane" and _par(f.dir, d)]
        ends = [(any(abs(z - q) < 5 * TOL for q in flat)) for z in (lo, hi)]
        for t in (.5, .03, .97):
            try:
                ls = _cut_at(lump, fr, lo + t * (hi - lo), size)
            except Exception:  # noqa: BLE001 - the next height may do
                continue
            if len(ls) != 1 or _area(ls[0][0]) * (hi - lo) < .9 * vol:
                continue
            x0, y0, x1, y1 = _box(ls[0][0])
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            for e0, e1 in dict.fromkeys(((0, 0), (0 if ends[0] else over, 0 if ends[1] else over), (over, 0), (0, over), (over, over))):
                f2 = fr.moved(mx, my, lo - e0)
                h = hi - lo + e0 + e1
                tr = {"type": "stack", "frame": f2, "height": h, "layers": [(0.0, h, [(_moved(ls[0][0], mx, my), [_moved(i, mx, my) for i in ls[0][1]])])],
                      "lumps": [], "edges": [], "cones": [], "n": d, "why": [], "off": 0.0}
                try:
                    tr["made"] = build(tr)
                    left = sum(s.Volume() for s in lump.cut(tr["made"]).Solids())
                    if left > 1e-3 * vol:
                        break        # the outline is too small, longer does not help
                    hurt = sum(s.Volume() for s in (tr["made"].intersect(target) if sign < 0 else tr["made"].cut(target)).Solids())
                except Exception:  # noqa: BLE001
                    continue
                if hurt < 1e-3 * vol:
                    return tr
    return None


def _moved(segs, mx, my):
    mv = lambda p: (p[0] - mx, p[1] - my)  # noqa: E731
    out = []
    for s in segs:
        if s[0] == "circle":
            out.append(["circle", mv(s[1]), s[2]])
        elif s[0] == "arc":
            out.append(["arc", mv(s[1]), mv(s[2]), mv(s[3]), mv(s[4]), s[5]])
        elif s[0] == "spline":
            out.append(["spline", mv(s[1]), [mv(p) for p in s[2]], mv(s[3])])
        else:
            out.append(["line", mv(s[1]), mv(s[2])])
    return out


def _edge_work(target, body, x=(1.0, 0, 0)):
    """Chamfers and roundings: the edges of `body` that `target` has worked off, by size.
    -> ([{"kind", "size", "at": [points]}], the body with them)"""
    import cadquery as cq
    faces = [f for f in faces_of(target) if f.kind != "free"]
    jobs = {}
    for e in body.Edges():
        try:
            m = e.positionAt(.5)
            if e.geomType() == "CIRCLE" and e.IsClosed():    # a round edge by its point on the x axis of the sketch
                m = e.arcCenter() + cq.Vector(*x) * e.radius()
                if e.distance(cq.Vertex.makeVertex(*m.toTuple())) > TOL:
                    m = e.positionAt(.5)
            v = cq.Vertex.makeVertex(*m.toTuple())
            d = target.distance(v) if not target.isInside(m, 1e-6) else -min(f.f.distance(v) for f in faces)
        except Exception:  # noqa: BLE001 - a degenerated edge
            continue
        if abs(d) < 1e-4:
            continue
        f = min(faces, key=lambda x: x.f.distance(v))
        r = f.minor if f.kind == "torus" else f.r if f.kind in ("cyl", "sphere") else None
        if r and abs(abs(d) - r * (math.sqrt(2) - 1)) < .35 * r:
            k = ("fillet", _r(r, 3))
        elif f.kind in ("plane", "cone"):
            k = ("chamfer", _r(abs(d) * math.sqrt(2), 3))
        else:
            continue
        jobs.setdefault(k, []).append(m)
    out = []
    before = sum(_diff(target, body))
    for (kind, size), pts in sorted(jobs.items(), key=lambda j: (j[0][0] != "fillet", -j[0][1])):
        es = _edges_at(body, [p.toTuple() for p in pts])
        try:
            new = body.fillet(size, es) if kind == "fillet" else body.chamfer(size, None, es)
        except Exception:  # noqa: BLE001 - OCCT cannot: these stay as lumps
            continue
        if not new.isValid() or len(new.Solids()) != 1:
            continue
        new = new.Solids()[0]
        after = sum(_diff(target, new))
        if after < before * .999:
            out.append({"kind": kind, "size": size, "at": [p.toTuple() for p in pts]})
            body, before = new, after
    return out, body


def _edges_at(body, pts):
    import cadquery as cq
    es, out = body.Edges(), []
    for p in pts:
        v = cq.Vertex.makeVertex(*p)
        e = min(es, key=lambda x: (round(x.distance(v), 4), 0 if x.IsClosed() else math.dist(x.positionAt(.5).toTuple(), p)))
        if not any(e.isSame(x) for x in out):
            out.append(e)
    return out


def fill(solid, fits):
    """-> (solid whose faces all fit, True) or (the best one reached, False)."""
    for _ in range(4):
        faces = faces_of(solid)
        bad = [f for f in faces if not fits(f)]
        if not bad:
            return solid, True
        new = _defeature(solid, bad)
        if new is None:
            moved = False
            for g in _groups(solid, faces, bad):
                cur = faces_of(solid)
                same = [c for c in cur if any(c.f.wrapped.IsSame(x.f.wrapped) for x in g)] or \
                       [c for c in cur if any(c.kind == x.kind and abs(c.area - x.area) < 1e-6 * max(1, x.area) and (c.f.Center() - x.f.Center()).Length < 1e-5 for x in g)]
                one = _defeature(solid, same) if same else None
                if one is not None:
                    solid, moved = one, True
            if not moved or len(faces) - len(faces_of(solid)) < 2:
                return solid, not [f for f in faces_of(solid) if not fits(f)]
        else:
            solid = new
    return solid, not [f for f in faces_of(solid) if not fits(f)]


# ---------------------------------------------------------------- outlines

class Frame:
    """Local coordinates of a feature: z along `n`, x and y across it."""

    def __init__(self, origin, x, n):
        self.o, self.n = origin, _unit(n)
        self.x = _unit(tuple(a - _dot(x, self.n) * b for a, b in zip(x, self.n)))
        self.y = _cross(self.n, self.x)

    def local(self, p):
        d = tuple(a - b for a, b in zip(p, self.o))
        return _dot(d, self.x), _dot(d, self.y), _dot(d, self.n)

    def plane(self, z=0.0):
        import cadquery as cq
        return cq.Plane(origin=tuple(o + z * n for o, n in zip(self.o, self.n)), xDir=self.x, normal=self.n)

    def moved(self, x, y, z=0.0):
        return Frame(tuple(o + x * a + y * b + z * c for o, a, b, c in zip(self.o, self.x, self.y, self.n)), self.x, self.n)


def _long_dir(faces, n):
    """The x direction of the sketch: that of the straight sides, a model axis when nothing speaks against it."""
    c = _clusters([(f.dir, f.area) for f in faces if f.kind == "plane" and _perp(f.dir, n)])
    base = [a for a in ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)) if _perp(a, n)]
    if c and not any(_par(c[0][0], a) for a in base):
        return c[0][0]
    if base:
        return base[0]
    a = min(((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)), key=lambda v: abs(_dot(v, n)))
    return _unit(tuple(p - _dot(a, n) * q for p, q in zip(a, n)))


def _wire(w, fr):
    """A closed wire in the frame as segments: ("line", a, b) / ("arc", a, mid, b, centre, r) / ("circle", centre, r)."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepTools import BRepTools_WireExplorer
    segs = []
    x = BRepTools_WireExplorer(w.wrapped)
    import cadquery as cq
    edges = []
    while x.More():
        edges.append(cq.Edge(x.Current()))
        x.Next()
    if len(edges) != len(w.Edges()):
        raise NoTrace("an outline that cannot be walked round")
    for e in edges:
        if BRep_Tool.Degenerated_s(e.wrapped):
            continue
        k = e.geomType()
        pts = [fr.local(e.positionAt(t).toTuple())[:2] for t in (0, .5, 1)]
        if k == "CIRCLE":
            c = fr.local(e.arcCenter().toTuple())[:2]
            if e.IsClosed():
                segs.append(["circle", c, e.radius()])
            else:
                segs.append(["arc", pts[0], pts[1], pts[2], c, e.radius()])
        elif k == "LINE":
            segs.append(["line", pts[0], pts[2]])
        else:
            n = 12
            segs.append(["spline", pts[0], [fr.local(e.positionAt(t / n).toTuple())[:2] for t in range(1, n)], pts[2]])
    if len(segs) == 1 and segs[0][0] == "circle":
        return segs
    # every edge in the sense of the walk
    near = lambda a, b: math.dist(a, b) < 1e-2  # noqa: E731
    ends = lambda s: (s[1], s[-3] if s[0] == "arc" else s[-1])  # noqa: E731

    def turn(s):
        if s[0] == "arc":
            s[1], s[3] = s[3], s[1]
        elif s[0] == "spline":
            s[1], s[3] = s[3], s[1]
            s[2] = s[2][::-1]
        else:
            s[1], s[2] = s[2], s[1]
    if len(segs) > 1 and not (near(ends(segs[0])[1], ends(segs[1])[0]) or near(ends(segs[0])[1], ends(segs[1])[1])):
        turn(segs[0])
    for a, b in zip(segs, segs[1:]):
        if not near(ends(a)[1], ends(b)[0]):
            turn(b)
        if not near(ends(a)[1], ends(b)[0]):
            raise NoTrace("an outline with a gap")
    segs = _join(segs)
    if segs[0][0] != "circle":       # always counter-clockwise: the other way round OCCT makes a solid inside out
        pts = [p for s in segs for p in ([s[1], s[2]] if s[0] == "arc" else [s[1], *s[2]] if s[0] == "spline" else [s[1]])]
        if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
            for s in segs:
                turn(s)
            segs.reverse()
    return segs


def _join(segs):
    """Pieces of one line or one circle that follow each other are one piece."""
    if len(segs) < 2:
        return segs

    def one(a, b):
        if a[0] == b[0] == "line":
            u, v = _unit((a[2][0] - a[1][0], a[2][1] - a[1][1], 0)), _unit((b[2][0] - b[1][0], b[2][1] - b[1][1], 0))
            if _dot(u, v) > 1 - 1e-9:
                return ["line", a[1], b[2]]
        if a[0] == b[0] == "arc" and math.dist(a[4], b[4]) < TOL and abs(a[5] - b[5]) < TOL:
            if math.dist(a[1], b[3]) < TOL:
                return ["circle", a[4], a[5]]
            c, r = a[4], a[5]
            m = a[3]   # the joint lies on the arc: any inner point will do, the middle is nicer
            t0, tm, t1 = (math.atan2(p[1] - c[1], p[0] - c[0]) for p in (a[1], m, b[3]))
            s = 1 if (tm - t0) % (2 * math.pi) < (t1 - t0) % (2 * math.pi) else -1
            sweep = (s * (t1 - t0)) % (2 * math.pi)
            t = t0 + s * sweep / 2
            return ["arc", a[1], (c[0] + r * math.cos(t), c[1] + r * math.sin(t)), b[3], c, r]
        return None
    out = [segs[0]]
    for s in segs[1:]:
        j = one(out[-1], s) if out else None
        if j:
            out[-1] = j
            if j[0] == "circle":
                return [j]
        else:
            out.append(s)
    if len(out) > 1:
        j = one(out[-1], out[0])
        if j:
            out = [j] if j[0] == "circle" else [j, *out[1:-1]]
    return out


def _key(segs):
    """Two outlines with the same key are the same outline, wherever the walk began."""
    if segs[0][0] == "circle":
        return ("circle", *(_r(v, 2) for v in (*segs[0][1], segs[0][2])))
    return tuple(sorted((s[0], *sorted((tuple(_r(c, 2) for c in p) for p in (s[1], s[3] if s[0] in ("arc", "spline") else s[2])))) for s in segs))


def _area(segs):
    if segs[0][0] == "circle":
        return math.pi * segs[0][2] ** 2
    pts = []
    for s in segs:
        pts.append(s[1])
        if s[0] == "arc":
            pts.append(s[2])
        elif s[0] == "spline":
            pts += s[2]
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2


def _box(segs):
    if segs[0][0] == "circle":
        (x, y), r = segs[0][1], segs[0][2]
        return x - r, y - r, x + r, y + r
    pts = []
    for s in segs:
        pts += [s[1]] + ([s[2]] if s[0] == "arc" else s[2] if s[0] == "spline" else [])
        if s[0] == "arc":
            c, r = s[4], s[5]
            t0, tm, t1 = (math.atan2(p[1] - c[1], p[0] - c[0]) for p in (s[1], s[2], s[3]))
            ccw = (tm - t0) % (2 * math.pi) < (t1 - t0) % (2 * math.pi)
            for q in range(4):
                t = q * math.pi / 2
                if ((t - t0) if ccw else (t0 - t)) % (2 * math.pi) < ((t1 - t0) if ccw else (t0 - t1)) % (2 * math.pi):
                    pts.append((c[0] + r * math.cos(t), c[1] + r * math.sin(t)))
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


# ---------------------------------------------------------------- the stack

def _coned(faces, n, near):
    """An outline worked off by a cone (the corners of a hexagon, a lead-in on a star): partial cones looking outwards about
    one axis along `n` -> [{"at", "z": [z0, z1], "r": [r0, r1]}] in distances along n from the origin of the model."""
    out = []
    slanted = {f.i for f in faces if not f.along(n) and f.kind != "cone"}
    sides = {f.i for f in faces if f.kind == "plane" and _perp(f.dir, n)}
    for f in faces:
        if f.kind != "cone" or not _par(f.dir, n) or f.inside() or near[f.i] & slanted:
            continue        # beside a slanted flat it is the round end of a chamfer
        if f.turn > 6 and len(near[f.i] & sides) < 3:
            continue        # a chamfer of a round step; all round on a hexagon it touches the flats
        zr = []
        for v in f.f.Vertices():
            p = v.toTuple()
            zr.append((_dot(p, n), _axis_dist(p, f.at, n)))
        lo, hi = min(zr), max(zr)
        if hi[0] - lo[0] < TOL:
            continue
        k = (hi[1] - lo[1]) / (hi[0] - lo[0])
        for g in out:
            if _axis_dist(g["at"], f.at, n) < 5 * TOL and abs(g["k"] - k) < 1e-3 and abs(g["r0"] + k * (lo[0] - g["z0"]) - lo[1]) < 5 * TOL:
                g["ids"].append(f.i)
                if lo[0] < g["z0"]:
                    g["r0"], g["z0"] = lo[1], lo[0]
                g["z1"] = max(g["z1"], hi[0])
                break
        else:
            out.append({"at": f.at, "k": k, "r0": lo[1], "z0": lo[0], "z1": hi[0], "ids": [f.i]})
    return out


def _cone_ring(c, n):
    """What such a cone takes away: all outside of it between its ends, further out than the part."""
    import cadquery as cq
    x = _long_dir([], n)
    h = _dot(c["at"], n)
    p = lambda r, z: cq.Vector(*(a + r * i + (z - h) * j for a, i, j in zip(c["at"], x, n)))  # noqa: E731
    r1 = c["r0"] + c["k"] * (c["z1"] - c["z0"])
    out = max(c["r0"], r1)
    pts = [p(c["r0"], c["z0"]), p(r1, c["z1"])]
    pts.append(p(out, c["z0"]) if c["k"] > 0 else p(out, c["z1"]))
    f = cq.Face.makeFromWires(cq.Wire.makePolygon(pts, close=True))
    return cq.Solid.revolve(f, 360, p(0, 0), p(0, 1))


def _levels(faces, fr):
    zs = sorted(fr.local(f.f.Center().toTuple())[2] for f in faces if f.kind == "plane" and _par(f.dir, fr.n))
    out = []
    for z in zs:
        if not out or z - out[-1] > 2 * TOL:
            out.append(z)
    return out


def _cut_at(solid, fr, z, size):
    """The solid's cross-section at height z: [(outer segments, [inner segments])]."""
    import cadquery as cq
    pl = cq.Face.makePlane(size, size, fr.plane(z).origin, fr.plane(z).zDir)
    out = []
    for f in solid.intersect(pl).Faces():
        out.append((_wire(f.outerWire(), fr), [_wire(w, fr) for w in f.innerWires()]))
    return out


def _on(near, far):
    """Outlines of two cuts at distances e and 2e carried on to 0: every number in them runs in a straight line there."""
    def go(p, q):
        if isinstance(p, (list, tuple)):
            if len(p) != len(q):
                raise NoTrace("the outline changes right at the end of a cone")
            return type(p)(go(x, y) for x, y in zip(p, q))
        return p if isinstance(p, str) else 2 * p - q
    return go(near, far)


def stack(solid, n, coned=None):
    """A body whose every face runs along or across `n`, as features:
    {"kind": "pad" | "pocket" | "hole", z0, z1, "outline"} in a frame."""
    import cadquery as cq
    faces = faces_of(solid)
    c = solid.BoundingBox()
    size = 4 * c.DiagonalLength + 10
    fr = Frame(solid.Center().toTuple(), _long_dir(faces, n), n)
    zs = _levels(faces, fr)
    for c in coned or ():       # a tooth may run out in a cylinder where no flat face says so
        for z in (c["z0"], c["z1"]):
            z -= _dot(fr.o, fr.n)
            if zs and zs[0] < z < zs[-1] and all(abs(z - q) > 2 * TOL for q in zs):
                zs = sorted([*zs, z])
    if len(zs) < 2:
        raise NoTrace("no two end faces")
    if len(zs) > 40:
        raise NoTrace(f"{len(zs)} levels")
    odd = []     # where along z something still runs neither along nor across: the outline is taken beside it
    for f in faces:
        if not f.along(n):
            z = [fr.local(v.toTuple())[2] for v in f.f.Vertices()]
            if z:
                odd.append((min(z), max(z)))

    def clear(a, b):
        for t in (.5, .5 / 3, 2.5 / 3, .03, .97, .3, .7):
            z = a + t * (b - a)
            if not any(p - TOL < z < q + TOL for p, q in odd):
                return z
        for c in coned or ():      # worked off over the whole height: the outline is whole at the wide end of the cone
            z0, z1 = (z - _dot(fr.o, fr.n) for z in (c["z0"], c["z1"]))
            if z0 < b - TOL and z1 > a + TOL:
                return (max(a, z0), 1e-3) if c["k"] < 0 else (min(b, z1), -1e-3)
        return (a + b) / 2
    layers = []
    for a, b in zip(zs, zs[1:]):
        z = clear(a, b)
        if isinstance(z, tuple):
            z, e = z
            k = next((i for i in range(len(zs) - 1) if (zs[i + 1] if e > 0 else zs[i]) == (a if e > 0 else b)), None)
            beside = clear(zs[k], zs[k + 1]) if k is not None else None
            if beside is not None and not isinstance(beside, tuple):
                cut = _cut_at(solid, fr, beside, size)      # next to the wide end the outline is whole
                if sum(_area(o) for o, _ in cut) + TOL >= sum(_area(o) for o, _ in _cut_at(solid, fr, (a + b) / 2, size)):
                    layers.append((a, b, cut))
                    continue
            # exactly at the end of the cone, from two cuts just beside it
            layers.append((a, b, _on(_cut_at(solid, fr, z + e, size), _cut_at(solid, fr, z + 2 * e, size))))
        else:
            layers.append((a, b, _cut_at(solid, fr, z, size)))
    same = lambda p, q: len(p) == len(q) and sorted(map(repr, ((_key(o), sorted(map(repr, map(_key, i)))) for o, i in p))) == sorted(map(repr, ((_key(o), sorted(map(repr, map(_key, i)))) for o, i in q)))  # noqa: E731
    slim = [layers[0]]
    for a, b, ls in layers[1:]:         # a level that only a cone made is no step of the part
        if same(slim[-1][2], ls):
            slim[-1] = (slim[-1][0], b, slim[-1][2])
        else:
            slim.append((a, b, ls))
    layers = slim
    # the origin of the sketch: the middle of the largest outline, at the lowest level
    big = max((o for _, _, ls in layers for o, _ in ls), key=_area)
    x0, y0, x1, y1 = _box(big)
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    fr2 = fr.moved(mx, my, zs[0])

    layers = [(a - zs[0], b - zs[0], [(_moved(o, mx, my), [_moved(i, mx, my) for i in inner]) for o, inner in ls]) for a, b, ls in layers]
    feats = []

    def runs(pick, kind):
        open_ = {}
        for a, b, ls in layers:
            now = {}
            for seg in pick(ls):
                now[_key(seg)] = seg
            for k in list(open_):
                if k not in now:
                    feats.append(open_.pop(k))
            for k, seg in now.items():
                if k in open_:
                    open_[k]["z1"] = b
                else:
                    open_[k] = {"kind": kind, "z0": a, "z1": b, "outline": seg}
        feats.extend(open_.values())
    runs(lambda ls: [o for o, _ in ls], "pad")
    runs(lambda ls: [i for _, inner in ls for i in inner], "pocket")
    # An island inside a pocket is an outer outline of its own there: pockets are cut from the pad around them only
    for f in feats:
        if f["kind"] == "pocket" and f["outline"][0][0] == "circle":
            f["kind"] = "hole"
    islands = any(len(ls) > 1 for _, _, ls in layers)
    return {"type": "stack", "frame": fr2, "height": zs[-1] - zs[0], "feats": feats, "islands": islands, "layers": layers}


def turned(solid, at, a, angle=0.0):
    """A body turned about an axis: its half profile [(segments)] in a frame with x = radius, y = along the axis."""
    ts = [_dot(tuple(p - q for p, q in zip(v.toTuple(), at)), a) for v in (x.Center() for x in solid.Vertices())] or [0]
    b = solid.BoundingBox()
    x0, y0 = _long_dir([], a), None
    y0 = _cross(a, x0)
    x = tuple(math.cos(angle) * p + math.sin(angle) * q for p, q in zip(x0, y0))
    far = 4 * b.DiagonalLength + 10
    low = min(ts)
    o = tuple(p + low * q for p, q in zip(at, a))
    y_cross = _cross(a, x)
    n = tuple(-c for c in y_cross)       # x right (radius), axis up: the normal of the drawing plane
    fr = Frame(o, x, n)
    cut = solid.intersect(_half_plane(o, fr.x, a, far)).Faces()
    if not cut:
        if angle < 2:
            return turned(solid, at, a, angle + .7)    # the plane ran along a seam
        raise NoTrace("no profile")
    return {"type": "turned", "frame": fr, "axis": a, "profiles": [(_wire(f.outerWire(), fr), [_wire(w, fr) for w in f.innerWires()]) for f in cut]}


def _half_plane(o, x, a, far):
    import cadquery as cq
    p = lambda u, v: cq.Vector(*(c + u * i + v * j for c, i, j in zip(o, x, a)))  # noqa: E731
    return cq.Face.makeFromWires(cq.Wire.makePolygon([p(0, -far), p(far, -far), p(far, far), p(0, far)], close=True))


# ---------------------------------------------------------------- build from the features (also what the script does)

def _face(segs, fr, z):
    import cadquery as cq
    pl = fr.plane(z)
    w = lambda p: pl.toWorldCoords((p[0], p[1], 0))  # noqa: E731
    if segs[0][0] == "circle":
        return cq.Wire.makeCircle(segs[0][2], w(segs[0][1]), pl.zDir)
    es = []
    for s in segs:
        if s[0] == "line":
            es.append(cq.Edge.makeLine(w(s[1]), w(s[2])))
        elif s[0] == "arc":
            es.append(cq.Edge.makeThreePointArc(w(s[1]), w(s[2]), w(s[3])))
        else:
            es.append(cq.Edge.makeSpline([w(s[1]), *(w(p) for p in s[2]), w(s[3])]))
    return cq.Wire.assembleEdges(es)


def _prism(outer, inner, fr, z0, z1):
    import cadquery as cq
    return cq.Solid.extrudeLinear(_face(outer, fr, z0), [_face(i, fr, z0) for i in inner], cq.Vector(*(c * (z1 - z0) for c in fr.n)))


def build(tree):
    """The solid a reading stands for."""
    import cadquery as cq
    if tree["type"] == "turned":
        fr, out = tree["frame"], None
        for outer, inner in tree["profiles"]:
            f = cq.Face.makeFromWires(_face(outer, fr, 0), [_face(i, fr, 0) for i in inner])
            s = cq.Solid.revolve(f, 360, cq.Vector(*fr.o), cq.Vector(*(a + b for a, b in zip(fr.o, tree["axis"]))))
            out = s if out is None else out.fuse(s)
    else:
        parts = [_prism(o, inner, tree["frame"], a, b) for a, b, ls in tree["layers"] for o, inner in ls]
        out = parts[0].fuse(*parts[1:]).clean() if len(parts) > 1 else parts[0]
    for c in tree.get("cones", []):
        out = out.cut(_cone_ring(c, tree["n"]))
    out = _worked(out, tree.get("edges", []))
    for sign, t in tree.get("lumps", []):
        s = build(t)
        out = out.cut(s) if sign < 0 else out.fuse(s)
    return out


def _worked(body, edges):
    for w in edges:
        es = _edges_at(body, w["at"])
        body = (body.fillet(w["size"], es) if w["kind"] == "fillet" else body.chamfer(w["size"], None, es))
    return body


def _alike(a, b):
    """The same volume, surface, box, centre and inertia, to a thousandth: said of two bodies OCCT cannot intersect."""
    def props(s):
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        g = GProp_GProps()
        BRepGProp.VolumeProperties_s(s.wrapped, g)
        m, c, b = g.MatrixOfInertia(), g.CentreOfMass(), s.BoundingBox()
        size = b.DiagonalLength
        return size, [g.Mass() / size ** 3, s.Area() / size ** 2, *(m.Value(i, i) / size ** 5 for i in (1, 2, 3)),
                      *(x / size for x in (c.X(), c.Y(), c.Z(), b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax))]
    (sa, pa), (sb, pb) = props(a), props(b)
    return abs(sa - sb) < 1e-3 * sa and all(abs(x - y) < 1e-3 * max(abs(x), .05) for x, y in zip(pa, pb))


def _diff(a, b):
    """Volumes only in a, only in b."""
    va, vb = a.Volume(), b.Volume()
    v = sum(s.Volume() for s in a.intersect(b).Solids())
    if v < .5 * min(va, vb):       # faces a few 0.0001 mm apart: OCCT finds no common body at all
        for tol in (1e-3, 5e-3):
            v = max(v, sum(s.Volume() for s in a.intersect(b, tol=tol).Solids()))
        if v < .5 * min(va, vb) and _alike(a, b):
            return max(0.0, va - vb), max(0.0, vb - va)     # the booleans gave up on two bodies that are the same
    return max(0.0, va - v), max(0.0, vb - v)


# ---------------------------------------------------------------- reading

def _rough(solid, kind, at, a):
    """One way to read the solid, the filled lumps still unread: (tree, holes that were filled)."""
    fits = (lambda f: f.about(at, a)) if kind == "turned" else (lambda f: f.along(a))
    cones = []
    if kind == "stack":
        fs = faces_of(solid)
        if any(f.kind == "cone" and _par(f.dir, a) for f in fs):
            cones = _coned(fs, a, _neighbours(solid, fs))
    if cones:       # those stay for the end, they would be in the way of everything else
        its = [(c["at"], c["k"], c["r0"], c["z0"]) for c in cones]

        def corner(f):
            if f.kind != "cone" or not _par(f.dir, a) or f.inside():
                return False
            p = f.f.Vertices()[0].toTuple()
            return any(_axis_dist(f.at, at, a) < 5 * TOL and abs(r0 + k * (_dot(p, a) - z0) - _axis_dist(p, f.at, a)) < 5 * TOL for at, k, r0, z0 in its)
        fits = lambda f: f.along(a) or corner(f)  # noqa: E731
    plain, bores = _take_bores(solid, fits)
    body, whole = fill(plain, fits)
    t = turned(body, at, a) if kind == "turned" else stack(body, a, cones)
    t.update(filled=whole, lumps=[], cones=cones, n=a)
    made = build(t)
    t["edges"], made = _edge_work(plain, made, t["frame"].x) if len(body.Faces()) < len(plain.Faces()) else ([], made)
    rest = made
    for s, _ in bores:
        rest = rest.cut(s)
    t["made"], t["off"] = made, sum(_diff(solid, rest)) / solid.Volume()
    return t, bores


def _lumped(solid, t, bores, depth, small, until, why):
    """Reads the lumps of a rough tree and puts them on it."""
    made = t["made"]

    def take(s, sign, group=None):
        nonlocal made
        x = (_bore_tree(group, s, solid) if group else None) or _pass_tree(s, solid, sign)
        if x:
            made = made.cut(x["made"]) if sign < 0 else made.fuse(x["made"])
            t["lumps"].append((sign, x))
            return
        if time.time() > until:
            why.append("out of time: some lumps were not read")
            return
        try:
            x = read(s, depth + 1, small, until)
            if x["off"] > .05:
                raise NoTrace(f"read only to {x['off']:.0%}")
            made = made.cut(x["made"]) if sign < 0 else made.fuse(x["made"])
            t["lumps"].append((sign, x))
        except Exception as e:  # noqa: BLE001 - one odd lump: the rest still helps
            why.append(f"a lump of {s.Volume():.3g} mm3 at {tuple(_r(c, 1) for c in s.Center().toTuple())}: {e}")
    for s, g in bores:
        take(s, -1, g)
    lost, extra = _lumps(solid, made)      # material missing in the reading, material too much
    rest = sorted([(s, -1) for s in extra] + [(s, 1) for s in lost], key=lambda x: -x[0].Volume())
    rest = [x for x in rest if x[0].Volume() > 1e-7 * small]
    for s, sign in rest[:MAX_LUMPS]:
        take(s, sign)
    if len(rest) > MAX_LUMPS:
        why.append(f"{len(rest)} lumps, only the {MAX_LUMPS} largest were read")
    t["made"], t["off"] = made, sum(_diff(solid, made)) / solid.Volume()


def read(solid, depth=0, small=None, until=None):
    """The best reading of a solid: every direction (or turning axis) roughly, then the most promising in full, verified."""
    until = until or time.time() + BUDGET
    faces = faces_of(solid)
    if len(faces) > MAX_FACES:
        raise NoTrace(f"{len(faces)} faces")
    total = sum(f.area for f in faces)
    small = small if small is not None else solid.Volume()
    tries = [("turned", at, a, area) for at, a, area in axes(faces)[:2] if area > .5 * total]
    tries += [("stack", None, d, area) for d, area in directions(faces)[:3] if area > .3 * total]
    tries.sort(key=lambda t: -t[3])
    rough, why = [], []
    for kind, at, a, _ in tries:
        if rough and time.time() > until:
            break
        try:
            t, bores = _rough(solid, kind, at, a)
        except Exception as e:  # noqa: BLE001 - OCCT refuses odd shapes in many ways: the next direction may do
            why.append(f"{kind} along {tuple(_r(c, 2) for c in a)}: {type(e).__name__} {e}")
            continue
        rough.append((t["off"] + 1e-5 * (_count(t) + 5 * len(bores)), len(rough), t, bores))
        if t["off"] < 1e-9 and not bores and _count(t) < 12:
            break
    if not rough:
        raise NoTrace("; ".join(why[:3]) or "no direction the part was made in")
    best = None
    for _, _, t, bores in sorted(rough)[:2]:
        t["why"] = list(why)
        if t["off"] > GOOD / 10 or bores:
            if depth < DEPTH:
                _lumped(solid, t, bores, depth, small, until, t["why"])
            elif bores:
                t["off"] = sum(_diff(solid, t["made"])) / solid.Volume()
        if best is None or t["off"] < best["off"] - 1e-6:
            best = t
        if best["off"] < GOOD or time.time() > until:
            break
    return best


def _lumps(solid, made):
    return [s for s in solid.cut(made).Solids()], [s for s in made.cut(solid).Solids()]


def _count(t):
    n = len(t.get("feats", [])) + sum(len(o) // 3 for o, _ in t.get("profiles", []))
    return n + len(t.get("edges", [])) + len(t.get("cones", [])) + sum(3 + _count(x) for _, x in t["lumps"])


# ---------------------------------------------------------------- the command

def from_library(shape, code):
    """Where the library part `code` lies on this shape: the call of parts.place() as text, or None when it does not cover it
    (at least nine tenths of each in the other: a foreign screw has another chamfer or a modelled thread)."""
    import cadquery as cq
    from . import alike, parts
    g = alike.signature(shape.wrapped)
    if not g:
        return None
    o, z, vol = g["o"], _unit(g["z"]), shape.Volume()
    fr = Frame(o, _long_dir([], z), z)

    def along(s):
        t = [_dot(v.toTuple(), z) - _dot(o, z) for v in s.Vertices()]
        return min(t), max(t)

    def angle(s, up):
        """The direction of the largest side flat about the axis."""
        fs = [f for f in s.Faces() if f.geomType() == "PLANE" and _perp(f.normalAt().toTuple(), z)]
        if not fs:
            return None
        n = max(fs, key=lambda f: f.Area()).normalAt().toTuple()
        return math.degrees(math.atan2(_dot(n, fr.y), _dot(n, fr.x))) * (1 if _dot(up, z) > 0 else -1)
    best = None
    for up in (z, tuple(-c for c in z)):
        up = tuple(_r(c, 9) for c in up)
        spin = 0.0
        w = parts.place(code, at=o, up=up)
        s = cq.Compound.makeCompound(w.vals()) if len(w.vals()) > 1 else w.val()
        a, b = angle(shape, up), angle(s, up)
        if a is not None and b is not None and abs((a - b) % 60) > .01 and abs((a - b) % 60 - 60) > .01:
            spin = _r((a - b) % 60, 3)
        lo, hi = along(s)
        k = g["span"][0] - lo
        if abs((hi - lo) - g["len"]) > .15 * g["len"]:
            continue
        for d in {_r(k, 4), _r(g["span"][1] - hi, 4)}:
            at = tuple(_r(p + d * c, 3) for p, c in zip(o, z))
            w = parts.place(code, at=at, up=up, spin=spin)
            body = w.vals()[0] if len(w.vals()) == 1 else cq.Compound.makeCompound(w.vals())
            v = sum(q.Volume() for q in shape.intersect(body).Solids())
            share = min(v / vol, v / max(body.Volume(), 1e-9))
            if best is None or share > best[0]:
                best = (share, f"place({code!r}, at={at}, up={up}" + (f", spin={spin}" if spin else "") + ")")
    return best[1] if best and best[0] > .9 else None


def _nothing():
    import warnings
    warnings.filterwarnings("ignore")


def _job(job):
    """One shape in a worker: read, written, run, compared, every size stretched."""
    import cadquery as cq
    from . import native, redraw
    folder, h, pre, code = job
    t0 = time.time()
    shape = cq.Shape.cast(native._shape_by_hash(folder, h))
    sols = shape.Solids()
    if code:
        try:
            call = from_library(shape, code)
            if call:
                return {"off": 0.0, "params": [], "lines": [call], "stiff": [], "left": [], "library": code}
        except Exception:  # noqa: BLE001 - then it is read like any other part
            pass
    if len(sols) != 1:
        return {"why": f"{len(sols)} solids in one part"}
    s = sols[0]
    try:
        tree = read(s)
    except NoTrace as e:
        return {"why": str(e)[:200]}
    params, lines = redraw.piece(tree, pre)
    try:
        b = redraw.run_piece(params, lines)
        off = sum(_diff(s, b)) / s.Volume()
    except Exception as e:  # noqa: BLE001
        return {"why": f"the script of it does not run: {type(e).__name__} {e}"[:200]}
    if off < 1e-3 and abs(b.Area() - s.Area()) > 5e-3 * s.Area():
        return {"why": "a thin skin is left where two cuts should meet"}
    stiff = []
    for n, v, _ in params:
        if time.time() - t0 > 1.5 * BUDGET:
            break
        try:
            c = redraw.run_piece(params, lines, {n: v * 1.05})
            if not c.isValid() or c.Volume() <= 0:
                stiff.append(n)
        except Exception:  # noqa: BLE001
            stiff.append(n)
    return {"off": off, "params": params, "lines": lines, "stiff": stiff, "left": tree["why"], "s": round(time.time() - t0, 1)}


LOOSE = .02         # a script further off than this is not offered: the part stays as it came


def retrace(path, part=None, out=None):
    """Writes the script; -> {"out", "parts": [...]}. `part`: one part of the model (name or a piece of it)."""
    from . import alike, guarded, native, redraw
    path = os.path.abspath(path)
    folder = native.folder_of(path) if native.is_native(path) else native.from_step(path)
    man = native.read_manifest(folder)
    inst = man["instances"]
    if part:
        inst = [i for i in inst if i["name"] == part] or [i for i in inst if part.lower() in i["name"].lower()]
        if not inst:
            raise NoTrace(f"no part '{part}'; there are: {', '.join(i['name'] for i in man['instances'][:20])}")
    by = {}
    for i in inst:
        by.setdefault(i["shape"], []).append(i)
    try:
        std = alike.info(path)
    except Exception:  # noqa: BLE001 - only a hint
        std = {}
    stem = os.path.splitext(os.path.basename(native.folder_of(path) if native.is_native(path) else path))[0]
    out = os.path.abspath(out or os.path.join(os.path.dirname(path.rstrip("/\\")), _word(f"{stem}_{part}" if part else stem) + "_param.py"))
    single = len(by) == 1
    pres, used = {}, set()
    for h, g in by.items():
        p = "" if single else _word(g[0]["name"]).upper()[:24].strip("_") + "_"
        if p[:1].isdigit():
            p = "P" + p
        k = 2
        while p in used:
            p, k = f"{p.rstrip('_').rstrip('0123456789')}{k}_", k + 1
        used.add(p)
        pres[h] = p
    known = {h: (std.get(g[0]["name"]) or {}).get("standard") for h, g in by.items()}
    jobs = [(folder, h, pres[h], known[h]) for h in by]
    if core.spawn_safe():
        got = guarded.run(_job, [[j] for j in jobs], max(1, min(6, (os.cpu_count() or 4) - 2)), _nothing, limit=4 * BUDGET)
    else:       # a script without a __main__ guard: workers would run it again
        got = [guarded.attempt(_job, j) for j in jobs]
    rows, blocks, defs = [], [], []
    for (h, g), r in zip(by.items(), got):
        r = r if "off" in r and r["off"] < LOOSE else {**r, "why": r.get("why") or r.get("error") or f"read only to {r['off']:.1%}", "off": None}
        rows.append({"part": g[0]["name"], "n": len(g), "off": r["off"], "sizes": len(r.get("params", [])), "stiff": r.get("stiff", []), "standard": known[h], "library": bool(r.get("library")),
                     **({"why": r["why"]} if r["off"] is None else {"left": r["left"]} if r["off"] > 1e-3 and r.get("left") else {})})
        fn = "body" if single else "make_" + pres[h].strip("_").lower()
        note = f"   # {known[h]}: cadtools.parts has it" if known[h] and not r.get("library") else ""
        if r.get("library"):
            fn = r["lines"][0]
        elif r["off"] is None:
            defs += ["", "", f"def {fn}():{note}", f'    """As it came: {r["why"][:110]}."""'.replace("\\", "/"), f"    return original(SOURCE, {g[0]['name']!r})"]
        else:
            blocks += ["", *redraw.block(r["params"], "Sizes" if single else g[0]["name"])]
            defs += ["", "", f"def {fn}():{note}", *("    " + q if q else q for q in r["lines"]), "    return body"]
        rows[-1]["fn"] = fn
    fine = [r for r in rows if r["off"] is not None]
    worst = max((r["off"] for r in fine), default=0)
    verdict = (f"{len(fine)} of {len(rows)} different parts redrawn, " if len(rows) > 1 else "") + (f"off by {worst:.3%} of the volume at most" if fine else "nothing could be redrawn")
    src = [redraw.HEAD.format(title=stem + (f": {part}" if part else ""), source=os.path.basename(path), verdict=verdict).rstrip("\n")]
    if len(fine) < len(rows):
        rel = os.path.relpath(path, os.path.dirname(out)) if os.path.splitdrive(path)[0] == os.path.splitdrive(out)[0] else path
        src += ["", f"SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), {rel.replace(os.sep, '/')!r})"]
    src += [*blocks, *defs, "", "", 'assy = cq.Assembly(name="model")']
    fns = {h: r["fn"] for h, r in zip(by, rows)}
    for h, g in by.items():
        lib = "(" in fns[h]
        if not lib:
            src.append(f"part = {fns[h]}()")
        for i in g:
            m = i["m"]
            at_ = "" if m == native.IDENTITY else f", loc=placed({', '.join(repr(_r(c, 9)) for row in m for c in row)})"
            col = i.get("color")
            col = f", color=cq.Color({', '.join(repr(round(c, 3)) for c in col[:3])})" if col else ""
            src.append(f"assy.add({fns[h] if lib else 'part'}, name={i['name']!r}{at_}{col})")
    model = os.path.splitext(os.path.basename(out))[0] + ".cad4ai"
    src += ["", 'if __name__ == "__main__":', f"    assy.export(os.path.join(os.path.dirname(os.path.abspath(__file__)), {model!r}))", ""]
    from . import fsutil
    fsutil.atomic_write(out, "\n".join(src))
    return {"ok": bool(fine), "out": out, "model": os.path.join(os.path.dirname(out), model), "parts": rows}


def _word(s):
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"\W+", "_", s).strip("_") or "part"
    return s


def text(r, limit=14):
    fine = [p for p in r["parts"] if p["off"] is not None]
    out = [f"{len(fine)} of {len(r['parts'])} different parts redrawn: {r['out']}"]
    for p in sorted(r["parts"], key=lambda p: (p["library"], p["off"] is None, -(p["off"] or 0)))[:limit]:
        if p["library"]:
            out.append(f"  {p['part']}{' x' + str(p['n']) if p['n'] > 1 else ''}: {p['standard']} from the library")
        elif p["off"] is None:
            out.append(f"  {p['part']}: stays as it came ({p['why'][:140]})")
        else:
            same = "the same solid" if p["off"] < 1e-3 else f"{p['off']:.2%} of the volume is different"
            out.append(f"  {p['part']}{' x' + str(p['n']) if p['n'] > 1 else ''}: {p['sizes']} sizes, {same}"
                       + (f"; breaks when changed by 5 %: {', '.join(p['stiff'][:6])}" if p["stiff"] else "") + (f"; it is {p['standard']}" if p["standard"] else ""))
        for w in p.get("left", [])[:2]:
            out.append(f"     not read: {w[:150]}")
    if len(r["parts"]) > limit:
        out.append(f"  (+{len(r['parts']) - limit} more)")
    if fine:
        out.append(f"run it for {os.path.basename(r['model'])}; the original file is not touched. Give the sizes that matter names of their function.")
    return out
