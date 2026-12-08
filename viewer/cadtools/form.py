"""Form recipes: tested building blocks for products that have to look good, not only fit (skill cad-form).

The softness of a product comes from its main surfaces, not from fillets added to a box: OCCT fillets are
tangent (G1) only and fail on freeform faces, so a shape built from soft sections needs few of them.

    from cadtools import form as F
    body = F.Loft([F.St(0, 30, 18, 2.6), F.St(60, 34, 20, 3.0), F.St(120, 26, 16, 2.6)], axis="x")
    shell = body.shell(2.0, open_at="top")      # hollow, real offset or an inner loft if OCCT refuses
    top, bottom = F.split(shell.solid, z=6.0)  # parting line

Recipes (each returns cadquery objects; units mm):
  superellipse(a, b, n)            closed 2D section, curvature continuous corners (n=2 ellipse .. 5 squarish)
  superellipse2(a, b, n, b2, n2)   upper / lower half different (domed top, fuller or flatter bottom)
  St(s, a, b, n, dy, dz, rot, b2, n2)  one station of a loft: position along the axis / spine, half sizes, exponent
  Loft(stations, axis|spine, tips) smooth loft (chord-length) of stations (.solid, .inner(t), .shell(t), .section(s))
  profile(points)                  smooth clamped function s -> value through control points (top line, width)
  stations(fn, s0, s1, n)          evenly spaced stations from a function
  capsule(fn, s0, s1, nose, tail)  elongated body closed round at both ends (mouse, remote, handle, bottle)
  band(solid, z_lo, z_hi)          (above, between, below) by two surfaces z = f(x, y): colour split, grip zone
  outline_xy(segments)             plan outline of lines and fair splines; prism_xy(outline, z0, z1) cuts regions
  fair_curve(pts, smooth)          a fair (few curvature extrema) spline through / near points
  profile_wire(pts2d, plane)       closed fair spline profile in a plane
  two_view(side, top)              intersection of a side-view and a top-view profile extrusion
  hero_surface(fn, box, nx, ny)    one large spline surface z = fn(x, y)
  cut_by_surface(solid, face)      keep the part of a solid below / above a freeform surface
  split(solid, z | face)           parting line: (upper, lower)
  soft_fillet(shape, edges, r)     fillet with falling radii until OCCT accepts; returns (shape, r_used)
  patch(edges, points)             N-sided G1/G2 fill (BRepFill_Filling)
  gordon(profiles, guides)         Gordon surface through a curve network (needs ocp_gordon)
  stats(shape)                     share of freeform area, distinct radii, face count ("not a box" numbers)
"""
import math
from dataclasses import dataclass

import cadquery as cq

AXES = {"x": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),   # axis, section u, section v
        "y": ((0, 1, 0), (-1, 0, 0), (0, 0, 1)),
        "z": ((0, 0, 1), (1, 0, 0), (0, 1, 0))}


# ---------------------------------------------------------------- 2D sections

def superellipse(a, b, n=2.5, pts=48, phase=0.0):
    """Points of |x/a|^n + |y/b|^n = 1, counter-clockwise from +x. n=2 is an ellipse; 2.5..3.5 the soft "squircle"
    of consumer products (curvature changes smoothly, unlike a rounded rectangle whose curvature jumps 0 -> 1/r);
    4..6 looks technical. The same `pts` and `phase` on every section keep a loft's seams aligned."""
    if a <= 0 or b <= 0:
        raise ValueError(f"superellipse half sizes must be > 0 (a={a}, b={b})")
    out = []
    for i in range(pts):
        t = phase + 2 * math.pi * i / pts
        c, s = math.cos(t), math.sin(t)
        out.append((a * math.copysign(abs(c) ** (2 / n), c), b * math.copysign(abs(s) ** (2 / n), s)))
    return out


def superellipse2(a, b, n, b2=None, n2=None, pts=48):
    """A section whose upper half (y > 0) has half height b and exponent n and whose lower half has b2, n2: a domed
    top over a fuller, flatter lower part (mice, shavers, handsets, car bodies). The halves meet at y = 0 with a
    vertical tangent; for n, n2 > 2 the curvature there is 0 on both sides, so the joint is G2."""
    b2 = b if b2 is None else b2
    n2 = n if n2 is None else n2
    out = []
    for i in range(pts):
        t = 2 * math.pi * i / pts
        c, s = math.cos(t), math.sin(t)
        bb, nn = (b, n) if s >= 0 else (b2, n2)
        out.append((a * math.copysign(abs(c) ** (2 / nn), c), bb * math.copysign(abs(s) ** (2 / nn), s)))
    return out


def rounded_rect(a, b, r, pts=48):
    """A rounded rectangle as points (for comparison or a technical look); prefer superellipse for soft forms."""
    r = min(r, a, b)
    out = []
    for i in range(pts):
        t = 2 * math.pi * i / pts
        c, s = math.cos(t), math.sin(t)
        # ray from the centre to the rounded rectangle
        k = min(a / abs(c) if abs(c) > 1e-12 else 1e9, b / abs(s) if abs(s) > 1e-12 else 1e9)
        x, y = c * k, s * k
        if abs(x) > a - r and abs(y) > b - r:
            cx, cy = math.copysign(a - r, x), math.copysign(b - r, y)
            # intersection of the ray with the corner circle
            dx, dy = c, s
            bq = 2 * (dx * -cx + dy * -cy)
            cc = cx * cx + cy * cy - r * r
            tt = (-bq + math.sqrt(max(bq * bq - 4 * cc, 0))) / 2
            x, y = dx * tt, dy * tt
        out.append((x, y))
    return out


def _closed_wire(pts3):
    edge = cq.Edge.makeSpline([cq.Vector(*p) for p in pts3], periodic=True)
    return cq.Wire.assembleEdges([edge])


# ---------------------------------------------------------------- lofts

@dataclass
class St:
    """One loft station: `s` position along the axis (mm) or along the spine (0..1 when a spine is given),
    `a`, `b` half sizes across (u) and up (v), `n` superellipse exponent, `dy`/`dz` offset of the section centre in
    u / v (a rising top line, a belly), `rot` turn of the section about the axis in degrees. `b2`, `n2`: half
    height and exponent of the lower half when it differs from the upper one (superellipse2)."""
    s: float
    a: float
    b: float
    n: float = 2.6
    dy: float = 0.0
    dz: float = 0.0
    rot: float = 0.0
    b2: float = None
    n2: float = None

    def offset(self, t):
        return St(self.s, self.a - t, self.b - t, self.n, self.dy, self.dz, self.rot,
                  None if self.b2 is None else self.b2 - t, self.n2)


def profile(points, kind="natural"):
    """A smooth function s -> value through control points [(s, v), ...] (a C2 natural cubic spline): the top line,
    the plan width, the centre height of a product as functions of the length. Few points (3-6); stations sampled
    from such functions are fair by construction, hand-typed stations rarely are."""
    from scipy.interpolate import CubicSpline
    xs, ys = zip(*sorted(points))
    cs = CubicSpline(xs, ys, bc_type=kind)
    lo, hi = xs[0], xs[-1]
    # outside the points the value stays at the end value: a cubic's extrapolation runs away (a band surface
    # sampled 5 mm past the model's end climbed over the top)
    return lambda s: float(cs(min(max(s, lo), hi)))


def stations(fn, s0, s1, n=8):
    """n evenly spaced stations from s0 to s1; fn(s) -> St (or a dict of St fields without s)."""
    out = []
    for i in range(n):
        s = s0 + (s1 - s0) * i / (n - 1)
        r = fn(s)
        out.append(r if isinstance(r, St) else St(s, **r))
    return out


def capsule(fn, s0, s1, nose, tail, n=14, axis="x", pts=64):
    """An elongated body closed round at both ends: the commonest product volume (mouse, remote, shaver, handle,
    bottle, pebble). fn(s) -> St gives the section of the middle part; near the ends every half size (a, b, b2) is
    multiplied by an ellipse quadrant sqrt(1 - t^2) over the lengths `nose` (at s0) and `tail` (at s1), so the ends
    are round in plan and side view and blend into the middle without a shoulder. Stations are cosine spaced (dense
    where the form turns fast) and the loft closes in a point at s0 and s1. Returns a Loft."""
    out = []
    for i in range(1, n - 1):
        u = 0.5 - 0.5 * math.cos(math.pi * i / (n - 1))
        s = s0 + (s1 - s0) * u
        e = 1.0
        if s < s0 + nose:
            e = math.sqrt(max(0.0, 1 - ((s0 + nose - s) / nose) ** 2))
        elif s > s1 - tail:
            e = math.sqrt(max(0.0, 1 - ((s - (s1 - tail)) / tail) ** 2))
        st = fn(s)
        e = max(e, 1e-3)
        out.append(St(s, st.a * e, st.b * e, st.n, st.dy, st.dz, st.rot, None if st.b2 is None else st.b2 * e, st.n2))
    return Loft(out, axis=axis, pts=pts, tips=(s0, s1))


def round_end(st, length, k=4, end=+1):
    """Stations that close a loft with a rounded end (an ellipse quadrant in plan and side view) from station `st`
    over `length` towards +s (end=+1) or -s (end=-1); use with Loft(..., tips=...) so the last section is a point.
    Returns (stations, tip_s)."""
    out = []
    for i in range(1, k + 1):
        th = math.radians(90 * i / (k + 1))
        c = math.cos(th)
        out.append(St(st.s + end * length * math.sin(th), st.a * c, st.b * c, st.n, st.dy, st.dz, st.rot,
                      None if st.b2 is None else st.b2 * c, st.n2))
    return out, st.s + end * length


def _frame_at(spine_edge, s):
    """(origin, tangent, u, v) of the section frame at parameter s (0..1 of the length) of a spine edge."""
    p = spine_edge.positionAt(s)
    t = spine_edge.tangentAt(s).normalized()
    up = cq.Vector(0, 0, 1) if abs(t.z) < 0.95 else cq.Vector(0, 1, 0)
    v = (up - t * up.dot(t)).normalized()
    u = v.cross(t).normalized()
    return p, t, u, v


class Loft:
    """A smooth body through superellipse stations: the main volume of a soft product without any fillet.

    axis: "x" | "y" | "z" (stations at s mm along it), or spine: 3D points of a curved centre line (s is 0..1).
    pts: points per section (same on all, so the seams line up). caps: True gives a closed solid.
    """

    def __init__(self, stations, axis="x", spine=None, pts=64, ruled=False, tips=None):
        if len(stations) < 2:
            raise ValueError("a loft needs at least two stations")
        self.stations = sorted(stations, key=lambda st: st.s)
        self.axis, self.pts, self.ruled = axis, pts, ruled
        self.spine = cq.Edge.makeSpline([cq.Vector(*p) for p in spine]) if spine else None
        self.tips = tips   # (s_start or None, s_end or None): the loft closes in a point there (round_end)
        self._solid = None

    def _tip_point(self, s, near):
        if self.spine is not None:
            o, _, u, v = _frame_at(self.spine, min(max(s, 0.0), 1.0))
        else:
            ax, u, v = (cq.Vector(*d) for d in AXES[self.axis])
            o = ax * s
        return o + u * near.dy + v * near.dz

    def _place(self, st):
        pts2 = superellipse2(st.a, st.b, st.n, st.b2, st.n2, self.pts) if (st.b2 is not None or st.n2 is not None) \
            else superellipse(st.a, st.b, st.n, self.pts)
        r = math.radians(st.rot)
        pts2 = [(x * math.cos(r) - y * math.sin(r) + st.dy, x * math.sin(r) + y * math.cos(r) + st.dz) for x, y in pts2]
        if self.spine is not None:
            o, _, u, v = _frame_at(self.spine, st.s)
        else:
            ax, uu, vv = (cq.Vector(*d) for d in AXES[self.axis])
            o, u, v = ax * st.s, uu, vv
        return [tuple(o + u * x + v * y) for x, y in pts2]

    def wires(self, stations=None):
        return [_closed_wire(self._place(st)) for st in (stations or self.stations)]

    def _loft(self, stations):
        """ThruSections with chord-length parametrisation: with the default (iso-parametric) one, stations spaced
        unevenly (a round end next to a long middle) make the surface overshoot into waves between them."""
        from OCP.Approx import Approx_ParametrizationType
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
        from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
        from OCP.gp import gp_Pnt
        mk = BRepOffsetAPI_ThruSections(True, self.ruled, 1e-6)
        mk.SetParType(Approx_ParametrizationType.Approx_ChordLength)
        t0, t1 = self.tips or (None, None)
        if t0 is not None:
            p = self._tip_point(t0, stations[0])
            mk.AddVertex(BRepBuilderAPI_MakeVertex(gp_Pnt(p.x, p.y, p.z)).Vertex())
        for w in self.wires(stations):
            mk.AddWire(w.wrapped)
        if t1 is not None:
            p = self._tip_point(t1, stations[-1])
            mk.AddVertex(BRepBuilderAPI_MakeVertex(gp_Pnt(p.x, p.y, p.z)).Vertex())
        mk.CheckCompatibility(False)
        mk.Build()
        return cq.Shape.cast(mk.Shape())

    @property
    def solid(self):
        if self._solid is None:
            self._solid = self._loft(self.stations)
        return self._solid

    def inner(self, t):
        """The loft of every station shrunk by t (a, b - t): the cavity of a shell of wall ~t. Not an exact offset
        (a superellipse's offset is not a superellipse), the wall is within ~10 % of t for n <= 4."""
        bad = [st for st in self.stations if st.a <= t or st.b <= t]
        if bad:
            raise ValueError(f"wall {t} does not fit station s={bad[0].s} (a={bad[0].a}, b={bad[0].b})")
        return self._loft([st.offset(t) for st in self.stations])

    def shell(self, t, open_at=None):
        """Hollow body of wall t. open_at: None (closed), "top" / "bottom" (+v / -v side open through a cut at the
        mid plane is NOT done here: use split() for a parting line), "start" / "end" (the end cap removed).
        Tries OCCT's exact offset first, falls back to the solid minus the inner loft. Returns a Shell result with
        .solid and .method ("offset" or "inner-loft")."""
        return shell(self.solid, t, open_at, fallback=lambda: self._fallback_shell(t, open_at))

    def _fallback_shell(self, t, open_at):
        cav = self.inner(t)
        if open_at in ("start", "end"):
            st = self.stations
            ext = st[0] if open_at == "start" else st[-1]
            far = (st[0].s - 5 * t) if open_at == "start" else (st[-1].s + 5 * t)
            if self.spine is None:   # stretch the cavity past the open end
                more = St(far, ext.a - t, ext.b - t, ext.n, ext.dy, ext.dz, ext.rot)
                cav = self._loft(sorted([s.offset(t) for s in st] + [more], key=lambda q: q.s))
        return self.solid.cut(cav)

    def section(self, s):
        """The section wire at station position s (interpolated linearly between stations)."""
        st = self.stations
        s = min(max(s, st[0].s), st[-1].s)
        for a_, b_ in zip(st, st[1:]):
            if a_.s <= s <= b_.s:
                k = (s - a_.s) / ((b_.s - a_.s) or 1)
                mix = St(s, *(getattr(a_, f) + k * (getattr(b_, f) - getattr(a_, f)) for f in ("a", "b", "n", "dy", "dz", "rot")))
                return self.wires([mix])[0]
        return self.wires([st[-1]])[0]


@dataclass
class ShellResult:
    solid: object
    method: str
    note: str = ""


def _face_at(solid, where):
    """The face of a solid extreme in a direction word (top/bottom/start/end/+x..-z)."""
    dirs = {"top": (0, 0, 1), "bottom": (0, 0, -1), "+z": (0, 0, 1), "-z": (0, 0, -1), "+x": (1, 0, 0),
            "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0), "end": (1, 0, 0), "start": (-1, 0, 0)}
    d = cq.Vector(*dirs[where])
    return max(solid.Faces(), key=lambda f: f.Center().dot(d))


def _thick_solid(solid, t, faces):
    """OCCT offset inwards by t: with faces removed (open shell, MakeThickSolidByJoin) or closed (the solid minus
    its offset body)."""
    from OCP.BRepOffset import BRepOffset_Skin
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape, BRepOffsetAPI_MakeThickSolid
    from OCP.GeomAbs import GeomAbs_Intersection
    from OCP.TopTools import TopTools_ListOfShape
    lst = TopTools_ListOfShape()
    for f in faces:
        lst.Append(f.wrapped)
    if faces:
        mk = BRepOffsetAPI_MakeThickSolid()
        mk.MakeThickSolidByJoin(solid.wrapped, lst, -t, 1e-4, BRepOffset_Skin, False, False, GeomAbs_Intersection)
        mk.Build()
        return cq.Shape.cast(mk.Shape())
    try:
        mk = BRepOffsetAPI_MakeOffsetShape()
        mk.PerformByJoin(solid.wrapped, -t, 1e-4, BRepOffset_Skin, False, False, GeomAbs_Intersection)
        mk.Build()
        inner = cq.Shape.cast(mk.Shape())
    except Exception:  # noqa: BLE001  the join fails on a filleted loft; offsetting each face and sewing works
        inner = _simple_offset(solid, -t)
    if inner.ShapeType() != "Solid":
        inner = cq.Solid.makeSolid(inner.Shells()[0] if inner.ShapeType() != "Shell" else inner)
    return solid.cut(inner)


def _simple_offset(solid, d):
    """Every face offset on its own (PerformBySimple) and sewn into one closed shell: works where the join offset
    gives up (fillets meeting freeform faces), valid while d is smaller than the tightest radius."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape
    mk = BRepOffsetAPI_MakeOffsetShape()
    mk.PerformBySimple(solid.wrapped, d)
    mk.Build()
    from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
    sw = BRepBuilderAPI_Sewing(1e-3)
    sw.Add(mk.Shape())
    sw.Perform()
    # offset surfaces as B-splines: later booleans, fillets and volume integration behave (an offset surface's
    # volume came out 20 % off with precise integration)
    sh = cq.Shape.cast(BRepBuilderAPI_NurbsConvert(sw.SewedShape(), True).Shape())
    return sh if sh.ShapeType() == "Shell" else sh.Shells()[0]


def shell(solid, t, open_at=None, fallback=None):
    """Hollow a solid inwards by t with OCCT's offset (MakeThickSolid); `open_at` names the face to remove
    ("top", "+x", "end" ...) or None. On failure (OCCT often refuses freeform shells) calls fallback()."""
    try:
        faces = [_face_at(solid, open_at)] if open_at else []
        res = _thick_solid(solid, t, faces)
        if res.isValid() and res.Volume() > 1e-6 and res.Volume() < solid.Volume() * 0.98:
            return ShellResult(res, "offset")
        note = "offset gave an invalid or empty body"
    except Exception as e:  # noqa: BLE001
        note = f"offset failed: {type(e).__name__}"
    if fallback is None:
        raise ValueError(f"shell({t}) failed ({note}) and there is no fallback")
    res = fallback()
    return ShellResult(res, "inner-loft", note)


# ---------------------------------------------------------------- fair curves and profiles

def fair_curve(pts, smooth=None, closed=False, tol=None):
    """A fair spline through (smooth=None) or near (smooth=(w1, w2, w3): weights of length, curvature and its
    change; (0, 0.4, 0.6) is a good start) 3D points. A spline that passes exactly through hand-picked points
    wiggles; a smoothed approximation keeps few curvature extrema (check with cad4ai fairness)."""
    vs = [cq.Vector(*p) for p in pts]
    if closed:
        return cq.Edge.makeSpline(vs, periodic=True)
    if smooth is None:
        return cq.Edge.makeSpline(vs)
    span = max((a - b).Length for a in vs for b in vs[:1])
    return cq.Edge.makeSplineApprox(vs, tol=tol or max(1e-3, 0.003 * span), smoothing=tuple(smooth), minDeg=3, maxDeg=5)


def profile_wire(pts2, plane="XZ", origin=(0, 0, 0)):
    """A closed periodic spline through 2D points in a plane (XY, XZ, YZ): a side or top view outline."""
    o = cq.Vector(*origin)
    m = {"XY": lambda x, y: (x, y, 0), "XZ": lambda x, y: (x, 0, y), "YZ": lambda x, y: (0, x, y)}[plane]
    return _closed_wire([tuple(o + cq.Vector(*m(x, y))) for x, y in pts2])


def two_view(side_pts, top_pts, depth=1000.0):
    """The classic designer's start: a side-view outline (x, z points) extruded across Y intersected with a top-view
    outline (x, y points) extruded along Z. Both outlines are fair periodic splines. Returns a solid."""
    side = cq.Solid.extrudeLinear(cq.Face.makeFromWires(profile_wire(side_pts, "XZ", (0, -depth / 2, 0))),
                                  cq.Vector(0, depth, 0))
    top = cq.Solid.extrudeLinear(cq.Face.makeFromWires(profile_wire(top_pts, "XY", (0, 0, -depth / 2))),
                                 cq.Vector(0, 0, depth))
    return side.intersect(top)


# ---------------------------------------------------------------- surfaces

def hero_surface(fn, box, nx=12, ny=12, tol=0.01, smooth=None):
    """One large spline surface z = fn(x, y) over box (x0, x1, y0, y1): a gently domed top, a saddle, a wave.
    Big surfaces first, trim and blend later (surfacing practice)."""
    x0, x1, y0, y1 = box
    grid = [[cq.Vector(x0 + (x1 - x0) * i / (nx - 1), y0 + (y1 - y0) * j / (ny - 1),
                       fn(x0 + (x1 - x0) * i / (nx - 1), y0 + (y1 - y0) * j / (ny - 1))) for j in range(ny)]
            for i in range(nx)]
    return cq.Face.makeSplineApprox(grid, tol=tol, smoothing=smooth, minDeg=3, maxDeg=5)


def sheet_loft(sections, ruled=False):
    """An open surface (a sheet, not a solid) through open section curves, each a list of 3D points (a fair spline
    through them): a fender, a hood, a seat shell. Same point count and direction on every section; chord-length
    parametrisation. Returns a cq.Shell (thicken it with Face.thicken or keep it as a surface)."""
    from OCP.Approx import Approx_ParametrizationType
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    mk = BRepOffsetAPI_ThruSections(False, ruled, 1e-6)
    mk.SetParType(Approx_ParametrizationType.Approx_ChordLength)
    for pts in sections:
        mk.AddWire(cq.Wire.assembleEdges([cq.Edge.makeSpline([cq.Vector(*p) for p in pts])]).wrapped)
    mk.CheckCompatibility(False)
    mk.Build()
    return cq.Shape.cast(mk.Shape())


def trim_xy(surface, outline, z0=-1e3, z1=1e3):
    """The part of a surface (a hero_surface, a sheet) inside a plan outline (points or an outline_xy wire)."""
    return surface.intersect(prism_xy(outline, z0, z1))


def _thick(face, dz):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Vec
    return BRepPrimAPI_MakePrism(face.wrapped, gp_Vec(0, 0, dz)).Shape()


def cut_by_surface(solid, face, keep="below", size=None):
    """Keep the part of `solid` below (or above) a freeform surface z = f(x, y) that covers its outline: the top
    of a mouse, the sculpted lid of a box. The surface must extend past the solid in X and Y."""
    bb = solid.BoundingBox()
    size = size or 4 * (bb.zlen + bb.xlen + bb.ylen)
    slab = cq.Shape.cast(_thick(face, -size if keep == "below" else size))
    return solid.intersect(slab)


def split(solid, z=None, face=None):
    """Parting line: (upper, lower) halves of a solid cut by the plane z (or a freeform face from hero_surface)."""
    if face is None:
        if z is None:
            raise ValueError("split needs z or face")
        bb = solid.BoundingBox()
        m = 2 * max(bb.xlen, bb.ylen) + 10
        face = cq.Face.makePlane(m, m, cq.Vector(bb.center.x, bb.center.y, z), cq.Vector(0, 0, 1))
    lower = cut_by_surface(solid, face, "below")
    upper = cut_by_surface(solid, face, "above")
    return upper, lower


def patch(edges, points=(), continuity="G1"):
    """N-sided fill of a closed loop of edges (BRepFill_Filling via cq.Face.makeNSidedSurface): a soft corner
    where three surfaces meet, a cap. continuity "G0" | "G1" | "G2" towards the faces the edges come from."""
    from OCP.GeomAbs import GeomAbs_C0, GeomAbs_G1, GeomAbs_G2
    c = {"G0": GeomAbs_C0, "G1": GeomAbs_G1, "G2": GeomAbs_G2}[continuity]
    return cq.Face.makeNSidedSurface(list(edges), [cq.Vector(*p) for p in points], continuity=c)


def gordon(profiles, guides, tol=3e-4):
    """Gordon surface through a network of curves (each profile crosses each guide once): car-like surfaces from
    key lines. Needs the pure-Python package ocp_gordon (pip install ocp-gordon; build123d uses it)."""
    try:
        from ocp_gordon import interpolate_curve_network
    except ImportError as e:
        raise ImportError("gordon() needs the package ocp_gordon (pip install ocp-gordon); without it use Loft with "
                          "stations or patch()") from e
    from OCP.BRep import BRep_Tool
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.GeomConvert import GeomConvert
    prof = [GeomConvert.CurveToBSplineCurve_s(BRep_Tool.Curve_s(e.wrapped, 0, 1)) for e in profiles]
    gd = [GeomConvert.CurveToBSplineCurve_s(BRep_Tool.Curve_s(e.wrapped, 0, 1)) for e in guides]
    srf = interpolate_curve_network(prof, gd, tol)
    return cq.Face(BRepBuilderAPI_MakeFace(srf, 1e-6).Face())


def outline_xy(segments, z=0.0):
    """A closed plan outline from segments, each a list of (x, y) points: 2 points = a straight line, more = a fair
    spline through them; each segment starts where the previous one ended (the last closes back to the first).
    A button whose end is a smooth curve and whose other sides are straight lines: never a polygon for a visible
    seam (every polygon corner is a kink in the seam, cad4ai form continuity flags it as G0)."""
    edges = []
    for seg in segments:
        vs = [cq.Vector(x, y, z) for x, y in seg]
        edges.append(cq.Edge.makeLine(vs[0], vs[1]) if len(vs) == 2 else cq.Edge.makeSpline(vs))
    return cq.Wire.assembleEdges(edges)


def prism_xy(pts2, z0, z1, smooth=True):
    """A region of the plan extruded from z0 to z1: intersect with a shell to cut out a button, a lid, a window;
    subtract a slightly bigger one for the gap. pts2: closed outline points (a fair periodic spline, or a polygon
    with smooth=False), or a wire from outline_xy (then smooth is ignored)."""
    if isinstance(pts2, cq.Wire):
        w = pts2.translate(cq.Vector(0, 0, z0 - pts2.Center().z))
    elif smooth:
        w = profile_wire(pts2, "XY", (0, 0, z0))
    else:
        w = cq.Wire.makePolygon([cq.Vector(x, y, z0) for x, y in pts2], close=True)
    return cq.Solid.extrudeLinear(cq.Face.makeFromWires(w), cq.Vector(0, 0, z1 - z0))


def band(solid, z_lo, z_hi, box=None):
    """Split a body into (above, between, below) by two surfaces z = z_lo(x, y) and z = z_hi(x, y) (callables or
    numbers): a coloured band, a grip zone, a two-shot overmould. Where z_hi rises above the body the part above
    ends; where the surfaces cross the band ends."""
    bb = solid.BoundingBox()
    box = box or (bb.xmin - 5, bb.xmax + 5, bb.ymin - 5, bb.ymax + 5)
    f_lo = z_lo if callable(z_lo) else (lambda x, y, v=z_lo: v)
    f_hi = z_hi if callable(z_hi) else (lambda x, y, v=z_hi: v)
    s_lo, s_hi = hero_surface(f_lo, box, 14, 8), hero_surface(f_hi, box, 14, 8)
    above = cut_by_surface(solid, s_hi, "above")
    below = cut_by_surface(solid, s_lo, "below")
    mid = cut_by_surface(cut_by_surface(solid, s_hi, "below"), s_lo, "above")
    return above, mid, below


def height_at(shape, x, y, direction=(0, 0, -1)):
    """Where a ray from far above (x, y) along `direction` first hits the shape: the height of a freeform top at a
    point, to seat a button, a logo or a boss on it. Returns (x, y, z) or None."""
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
    bb = shape.BoundingBox()
    d = cq.Vector(*direction).normalized()
    start = cq.Vector(x, y, 0) - d * (abs(bb.zmax) + abs(bb.zmin) + bb.zlen + 10)
    it = IntCurvesFace_ShapeIntersector()
    it.Load(shape.wrapped, 1e-6)
    it.Perform(gp_Lin(gp_Pnt(start.x, start.y, start.z), gp_Dir(d.x, d.y, d.z)), -1e9, 1e9)
    if not it.IsDone() or it.NbPnt() == 0:
        return None
    best = min(range(1, it.NbPnt() + 1), key=lambda i: it.WParameter(i))
    p = it.Pnt(best)
    return (p.X(), p.Y(), p.Z())


# ---------------------------------------------------------------- fillets that survive

def soft_fillet(shape, edges, r, min_r=None, steps=6, required=True):
    """Fillet `edges` (a list of cq.Edge or a selector string) with radius r; when OCCT refuses, try smaller radii
    down to min_r (default r/3). Returns (shape, radius used); raises if none works, or with required=False returns
    (shape unchanged, None) and prints why (a cosmetic edge such as a base edge must not stop the model). Fillet
    concave edges before convex ones, and as late as possible (after the main form is fixed)."""
    min_r = min_r or r / 3
    if isinstance(edges, str):
        edges = cq.Workplane().add(shape).edges(edges).vals()
    last = None
    for k in range(steps):
        rr = r - (r - min_r) * k / max(steps - 1, 1)
        try:
            res = shape.fillet(rr, edges)
            if res.isValid():
                return res, rr
            last = "invalid result"
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}"
    if not required:
        import sys
        sys.stderr.write(f"[form] soft_fillet {r}..{min_r:.2f} skipped on {len(edges)} edges ({last})\n")
        return shape, None
    raise ValueError(f"fillet {r}..{min_r} failed on {len(edges)} edges ({last}): build the softness into the "
                     "sections (Loft stations, superellipse n) instead of filleting")


# ---------------------------------------------------------------- numbers

def stats(shape):
    """"Not a box" numbers of a part: share of freeform (B-spline / Bezier / revolved-swept) area, number of faces,
    distinct fillet radii (cylinders and tori), plane share."""
    kinds, area, radii = {}, 0.0, set()
    for f in shape.Faces():
        a = f.Area()
        area += a
        t = f.geomType()
        kinds[t] = kinds.get(t, 0.0) + a
        try:
            if t == "CYLINDER":
                radii.add(round(f._geomAdaptor().Cylinder().Radius(), 2))
            elif t == "TORUS":
                radii.add(round(f._geomAdaptor().Torus().MinorRadius(), 2))
        except Exception:  # noqa: BLE001
            pass
    free = sum(v for k, v in kinds.items() if k in ("BSPLINE", "BEZIER", "REVOLUTION", "EXTRUSION", "OFFSET", "OTHER"))
    return {"faces": len(shape.Faces()), "freeform_share": round(free / area, 3) if area else 0.0,
            "plane_share": round(kinds.get("PLANE", 0.0) / area, 3) if area else 0.0,
            "radii": sorted(radii), "area_by_type": {k: round(v, 1) for k, v in kinds.items()}}
