"""The flat blank of a bent sheet part from its finished shape, also of a foreign STEP: `cad4ai unfold M.cad4ai PART [--out F.dxf|.svg]`.

One skin of the sheet is followed from its largest flat face over every bend (a cylinder that touches both neighbours smoothly). Flat faces go
to the plane as they are, so holes stay true circles; a bend becomes a strip of its developed length (DIN 6935, the rules of cadtools.sheet).
What cannot be a blank is refused with the reason: no constant thickness, faces the bends do not reach, a blank that covers itself."""
import math
import os

import numpy as np

from . import core
from . import sheet_rules as rules

ANG = math.cos(math.radians(1.0))


class NoBlank(ValueError):
    pass


def _v(p):
    return np.array([p.x, p.y, p.z])


def _loc(o, x, z):
    """cq.Location of the frame (origin, x, normal)."""
    import cadquery as cq
    return cq.Location(cq.Plane(origin=tuple(map(float, o)), xDir=tuple(map(float, x)), normal=tuple(map(float, z))))


class _Skin:
    """Faces of a solid with what the way over the bends needs."""

    def __init__(self, shape):
        import cadquery as cq
        self.solid = cq.Shape.cast(shape)
        self.faces = self.solid.Faces()
        self.kind = [f.geomType() for f in self.faces]
        self.by = {}
        for i, f in enumerate(self.faces):
            for e in f.Edges():
                if e.geomType() == "LINE":
                    self.by.setdefault(e.hashCode(), []).append((i, e))

    def across(self, i):
        """[(neighbour, shared straight edge)]"""
        out = []
        for e in self.faces[i].Edges():
            if e.geomType() == "LINE":
                out += [(j, e) for j, q in self.by.get(e.hashCode(), []) if j != i and q.isSame(e)]
        return out

    def normal(self, i, p):
        import cadquery as cq
        return _v(self.faces[i].normalAt(cq.Vector(*map(float, p))))


def _thickness(s, root):
    n, p, best = s.normal(root, _v(s.faces[root].Center())), _v(s.faces[root].Center()), None
    area = s.faces[root].Area()
    for i, f in enumerate(s.faces):
        if s.kind[i] == "PLANE" and i != root:
            q = _v(f.Center())
            if s.normal(i, q) @ n < -ANG:
                d = float((p - q) @ n)
                if d > .15 and f.Area() > .3 * area and (best is None or d < best):
                    best = d
    return best


def unfold(shape, material="S235"):
    """-> {face: cq.Face in the plane z = 0, t, size, bends: [{angle, r, dir, a, b}], area, ...}"""
    import cadquery as cq
    s = _Skin(shape)
    flats = sorted((i for i, k in enumerate(s.kind) if k == "PLANE"), key=lambda i: -s.faces[i].Area())
    if not flats:
        raise NoBlank("no flat face to start from")
    root = flats[0]
    t = _thickness(s, root)
    if not t:
        raise NoBlank("no constant thickness: nothing parallel lies behind the largest face")
    c = _v(s.faces[root].Center())
    n = s.normal(root, c)
    long = max((e for e in s.faces[root].Edges() if e.geomType() == "LINE"), key=lambda e: e.Length(), default=None)
    x = _v(long.endPoint()) - _v(long.startPoint()) if long else np.cross(n, np.eye(3)[int(np.argmin(np.abs(n)))])
    x /= np.linalg.norm(x)
    home = cq.Location()
    at = {root: home * _loc(c, x, n).inverse}        # flat face -> how it moves into the plane
    pieces, bends, todo, seen, bent = [s.faces[root].moved(at[root])], [], [root], {root}, 0.0
    move = lambda L, p: _v(cq.Vertex.makeVertex(*map(float, p)).moved(L).Center())  # noqa: E731
    while todo:
        i = todo.pop(0)
        L = at[i]
        for j, e in s.across(i):
            if j in seen:
                continue
            a, b = _v(e.startPoint()), _v(e.endPoint())
            m = (a + b) / 2
            if s.normal(i, m) @ s.normal(j, m) < ANG:
                continue                              # a sharp edge: the side of the sheet
            if s.kind[j] == "PLANE":                  # one flat face in two pieces
                seen.add(j)
                at[j] = L
                pieces.append(s.faces[j].moved(L))
                todo.append(j)
                continue
            if s.kind[j] != "CYLINDER":
                raise NoBlank(f"a {s.kind[j].lower()} face joins the sheet smoothly: only round bends can be unfolded")
            got = _bend(s, i, j, a, b, t, material)
            if got is None:
                continue
            group, tau, total, ba, r, up, centre, axis, start = got
            seen.update(group)
            e2 = (b - a) / np.linalg.norm(b - a)
            A = move(L, a)
            ex, ey = move(L, a + e2) - A, move(L, a + tau) - A       # along the bend, across it, in the plane
            k = ba / total

            def flat(p, A=A, ex=ex, ey=ey, a=a, e2=e2, k=k, start=start, tau=tau, axis=axis, centre=centre, total=total):
                w = p - centre
                w = w - (w @ axis) * axis
                th = math.atan2(w @ tau, w @ start)
                if th < -.5 * (2 * math.pi - total):
                    th += 2 * math.pi
                return A + ex * float((p - a) @ e2) + ey * float(np.clip(th, 0, total) * k)
            for g in group:
                pieces.append(_strip(s.faces[g], flat))
                bent += s.faces[g].Area()
            zs = [float((_v(p.Center()) - a) @ e2) for g in group for p in s.faces[g].Vertices()]
            bends.append({"angle": round(math.degrees(total), 2), "r": round(r, 3), "dir": "UP" if up else "DOWN", "K": round(rules.k_factor(r, t), 3), "ba": round(ba, 3),
                          "a": A + ex * min(zs) + ey * ba / 2, "b": A + ex * max(zs) + ey * ba / 2})
            for g in group:                           # the flat faces on the far side
                for q, f in s.across(g):
                    if q in seen or s.kind[q] != "PLANE":
                        continue
                    p = (_v(f.startPoint()) + _v(f.endPoint())) / 2
                    nq = s.normal(q, p)
                    if nq @ s.normal(g, p) < ANG:
                        continue
                    here = flat(p)
                    over = np.cross(nq, e2)           # on from the bend, in the plane of the far face
                    far = _v(s.faces[q].Center()) - p
                    over = over if over @ (far - (far @ e2) * e2) > 0 else -over
                    seen.add(q)
                    at[q] = _loc(here, ex, np.cross(ex, ey)) * _loc(p, e2, np.cross(e2, over)).inverse
                    pieces.append(s.faces[q].moved(at[q]))
                    todo.append(q)
    return _finish(s, pieces, bends, t, len(seen))


def _bend(s, i, j, a, b, t, material):
    """The bend that begins at the edge a-b of the flat face i with the cylinder j: its faces, direction, angle, developed length."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    cyl = BRepAdaptor_Surface(s.faces[j].wrapped).Cylinder()
    d, o, R = cyl.Axis().Direction(), cyl.Axis().Location(), cyl.Radius()
    axis, o = np.array([d.X(), d.Y(), d.Z()]), np.array([o.X(), o.Y(), o.Z()])
    e = (b - a) / np.linalg.norm(b - a)
    if abs(axis @ e) < ANG:
        return None
    group, todo = [j], [j]
    while todo:                                        # a bend in several pieces (holes, seams)
        for q, _ in s.across(todo.pop()):
            if q not in group and s.kind[q] == "CYLINDER":
                k = BRepAdaptor_Surface(s.faces[q].wrapped).Cylinder()
                p, u = k.Axis().Location(), k.Axis().Direction()
                if abs(k.Radius() - R) < 1e-4 and abs(axis @ np.array([u.X(), u.Y(), u.Z()])) > ANG and np.linalg.norm(np.cross(np.array([p.X(), p.Y(), p.Z()]) - o, axis)) < 1e-3:
                    group.append(q)
                    todo.append(q)
    centre = o + ((a - o) @ axis) * axis
    start = (a - centre) / R
    tau = np.cross(axis, start)
    pts = np.array([_v(p) for g in group for ed in s.faces[g].Edges() for p in ed.positions(np.linspace(0, 1, 9))])
    w = pts - centre
    w = w - np.outer(w @ axis, axis)
    if (w @ tau).sum() < 0:
        tau = -tau
    th = np.arctan2(w @ tau, w @ start)
    th = np.where(th < -1e-3, th + 2 * math.pi, th)
    total = float(th.max())
    if total > math.radians(200) or total < math.radians(.5):
        return None
    hollow = s.normal(j, a) @ start < 0                # seen from inside the bend: it turns towards the reader
    r = R if hollow else R - t
    if r < -1e-3:
        raise NoBlank(f"a bend of outer radius {R:g} is tighter than the sheet is thick ({t:g})")
    r = max(r, 0.0)
    return group, tau, total, rules.bend_allowance(math.degrees(total), max(r, 1e-3), t), r, bool(hollow), centre, axis, start


def _strip(face, flat):
    """A face of the bend laid flat: its outline point by point, straight pieces with two points."""
    import cadquery as cq
    wires = []
    for w in [face.outerWire(), *face.innerWires()]:
        pts = []
        for e in w.Edges():
            q = np.array([flat(_v(p)) for p in e.positions(np.linspace(0, 1, 2 if e.geomType() == "LINE" else 33))])
            d = q[-1] - q[0]
            n = np.linalg.norm(d)
            if n > 1e-9 and np.linalg.norm(np.cross(q - q[0], d / n), axis=1).max() < 1e-5:
                q = q[[0, -1]]
            pts.append(q)
        line = list(pts[0])
        rest = pts[1:]
        if rest and min(np.linalg.norm(line[-1] - p[k]) for p in rest for k in (0, -1)) > 1e-4:
            line = line[::-1]
        while rest:
            k, rev = min(((k, r) for k in range(len(rest)) for r in (0, 1)), key=lambda h: np.linalg.norm(rest[h[0]][-1 if h[1] else 0] - line[-1]))
            p = rest.pop(k)
            line += list(p[::-1] if rev else p)[1:]
        clean = [line[0]]
        for p in line[1:]:
            if np.linalg.norm(p - clean[-1]) > 1e-6:
                clean.append(p)
        if np.linalg.norm(clean[0] - clean[-1]) < 1e-6:
            clean.pop()
        q = np.array(clean)
        if not wires and (q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]).sum() < 0:
            clean.reverse()                            # all pieces look the same way, or they do not join
        wires.append(cq.Wire.makePolygon([cq.Vector(p[0], p[1], 0) for p in clean], close=True))
    return cq.Face.makeFromWires(wires[0], wires[1:])


def _finish(s, pieces, bends, t, n):
    import cadquery as cq
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    one = pieces[0]
    if len(pieces) > 1:
        u = ShapeUpgrade_UnifySameDomain(pieces[0].fuse(*pieces[1:], tol=1e-4).wrapped, True, True, True)
        u.SetLinearTolerance(1e-4)
        u.SetAngularTolerance(1e-5)                    # a model drawn with 8 digits is flat enough
        u.Build()
        one = cq.Shape.cast(u.Shape())
    faces, total = one.Faces(), sum(p.Area() for p in pieces)
    if len(faces) != 1:
        raise NoBlank(f"the blank falls apart into {len(faces)} pieces: a bend does not reach over its whole length, or it is no single sheet")
    face = faces[0]
    if total - face.Area() > 1e-3 * total:
        raise NoBlank(f"the blank covers itself by {total - face.Area():.0f} mm2: this part is not cut from one sheet")
    vol = s.solid.Volume() / t
    if abs(face.Area() / vol - 1) > .04:
        raise NoBlank(f"the blank would hold {100 * face.Area() / vol:.0f} % of the material: not a sheet of constant thickness ({t:g} mm), or a part of it is not reached by the bends")
    edges = [e for e in face.outerWire().Edges() if e.geomType() == "LINE"]
    if edges:                                          # its longest straight side lies level
        e = max(edges, key=lambda e: e.Length())
        d = _v(e.endPoint()) - _v(e.startPoint())
        turn = -math.degrees(math.atan2(d[1], d[0])) % 180
        b = face.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), turn).BoundingBox()
        turn += 90 if b.ylen > b.xlen * 1.001 else 0
    else:
        turn = 0
    line = []                                          # a hole over a bend cuts it in two: still one bend
    for q in bends:
        d = (q["b"] - q["a"]) / np.linalg.norm(q["b"] - q["a"])
        for p in line:
            if p["dir"] == q["dir"] and abs(p["angle"] - q["angle"]) < .05 and abs(p["r"] - q["r"]) < 1e-3 and max(np.linalg.norm(np.cross(p[k] - q["a"], d)) for k in "ab") < 1e-3:
                ends = sorted((p["a"], p["b"], q["a"], q["b"]), key=lambda v: float(v @ d))
                p["a"], p["b"] = ends[0], ends[-1]
                break
        else:
            line.append(q)
    bends = line
    b = face.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), turn).BoundingBox()
    L = cq.Location(cq.Vector(-b.xmin, -b.ymin, 0)) * cq.Location(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), turn)
    for q in bends:
        for k in "ab":
            q[k] = [round(float(x), 4) for x in _v(cq.Vertex.makeVertex(*map(float, q[k])).moved(L).Center())[:2]]
    return {"face": face.moved(L), "t": round(t, 4), "size": [round(b.xlen, 3), round(b.ylen, 3)], "bends": bends, "area": round(face.Area(), 2), "faces": n}


def of(step, name):
    inst = core.find(core.load(step), [name])[0]
    return inst, unfold(inst.shape, (inst.info or {}).get("material") or "S235")


def dxf(r, path):
    """Layer CUT = outline and holes, BEND = bend lines with angle, direction and inner radius."""
    from cadquery.occ_impl.exporters.dxf import DxfDocument
    doc = DxfDocument(setup=True)
    doc.add_layer("CUT", color=7).add_layer("BEND", color=1, linetype="DASHED").add_shape(r["face"], "CUT")
    m, h = doc.document.modelspace(), max(2.0, min(r["size"]) / 25)
    for b in r["bends"]:
        a, c = np.array(b["a"]), np.array(b["b"])
        m.add_line(tuple(a), tuple(c), dxfattribs={"layer": "BEND"})
        m.add_text(f"{b['dir']} {b['angle']:g} R{b['r']:g}", height=h, dxfattribs={"layer": "BEND", "rotation": math.degrees(math.atan2(*(c - a)[::-1]))}).set_placement(tuple(a + (c - a) * .05 + .3 * h))
    doc.document.saveas(path)


def report(step, name, out=None):
    inst, r = of(step, name)
    res = {"ok": True, "part": inst.owner, "t": r["t"], "flat": r["size"], "bends": [{k: b[k] for k in ("angle", "r", "dir", "K", "ba")} for b in r["bends"]],
           "area_mm2": r["area"], "kg": round(r["area"] * r["t"] * core.density_of((inst.info or {}).get("material")) / 1e6, 3)}
    if out:
        if not out.lower().endswith(".dxf"):
            raise ValueError("--out is a .dxf file")
        dxf(r, out)
        res["file"] = os.path.abspath(out)
    return res
