"""Geometry helpers of the leg press v3: rounded RHS tubes with mitre trims, bent round tubes, coil springs,
spring collars, sawtooth racks, upholstered pads. Everything is built in world coordinates."""
import math

import cadquery as cq

from lp_hw import add3, crs, dot, frame, mul3, obox, sub3, unit, v


# ------------------------------------------------------------------ rectangular tubes
def _rrect(w, h, r, L, z0=0.0):
    wpl = cq.Workplane("XY").workplane(offset=z0).rect(w, h).extrude(L)
    if r > 0.05:
        wpl = wpl.edges("|Z").fillet(r)
    return wpl.val()


def rtube(p0, p1, w, h, t, xd, r=None, ext0=0.0, ext1=0.0):
    """Hollow rounded RHS from p0 to p1 (extended by ext0 / ext1 beyond the ends, for mitre trims).
    Section w along xd, h along axis x xd; outer corner radius r (default 2 t)."""
    a = unit(sub3(p1, p0))
    L = math.dist(p0, p1) + ext0 + ext1
    ro = 2.0 * t if r is None else r
    outer = _rrect(w, h, ro, L)
    inner = _rrect(w - 2 * t, h - 2 * t, max(ro - t, 0.0), L + 2, -1)
    return outer.cut(inner).moved(frame(add3(p0, a, -ext0), xd, a))


def rbar(p0, p1, w, h, xd, r=3.0):
    a = unit(sub3(p1, p0))
    return _rrect(w, h, r, math.dist(p0, p1)).moved(frame(p0, xd, a))


def trim(sol, p, nrm, size=8000.0):
    """Remove the half space on the +nrm side of the plane through p."""
    n = unit(nrm)
    xd = unit(crs(n, (0, 0, 1))) if abs(n[2]) < 0.9 else (1, 0, 0)
    box = obox(add3(p, n, size / 2), xd, n, size, size, size)
    return sol.cut(box)


# ------------------------------------------------------------------ round tubes, bends
def pipe_seg(p0, p1, ro, ri):
    d = unit(sub3(p1, p0))
    L = math.dist(p0, p1)
    s = cq.Solid.makeCylinder(ro, L, v(*p0), v(*d))
    return s.cut(cq.Solid.makeCylinder(ri, L + 2, v(*add3(p0, d, -1)), v(*d))) if ri > 0 else s


def bent_path(pts, r):
    """Wire through pts with tangent arcs of radius r at the inner vertices (planar corners)."""
    edges = []
    start = pts[0]
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        u1, u2 = unit(sub3(b, a)), unit(sub3(c, b))
        cosang = max(-1.0, min(1.0, dot(u1, u2)))
        th = math.acos(cosang)
        if th < 1e-6:
            continue
        d = r * math.tan(th / 2)
        t1, t2 = add3(b, u1, -d), add3(b, u2, d)
        nperp = unit(sub3(u2, mul3(u1, dot(u1, u2))))
        cen = add3(t1, nperp, r)
        mid = add3(cen, unit(sub3(b, cen)), r)
        if math.dist(start, t1) > 1e-6:
            edges.append(cq.Edge.makeLine(v(*start), v(*t1)))
        edges.append(cq.Edge.makeThreePointArc(v(*t1), v(*mid), v(*t2)))
        start = t2
    edges.append(cq.Edge.makeLine(v(*start), v(*pts[-1])))
    return cq.Wire.assembleEdges(edges)


def bent_tube(pts, bend_r, ro, ri=0.0):
    path = bent_path(pts, bend_r)
    d0 = unit(sub3(pts[1], pts[0]))
    outer = cq.Wire.makeCircle(ro, v(*pts[0]), v(*d0))
    inner = [cq.Wire.makeCircle(ri, v(*pts[0]), v(*d0))] if ri > 0 else []
    return cq.Solid.sweep(outer, inner, path, True, False, transitionMode="right")


# ------------------------------------------------------------------ springs
def coil(p0, axis, rm, wire_d, turns, pitch):
    """Helical coil: mean radius rm, wire diameter wire_d, from p0 along axis (turns x pitch long)."""
    ax = unit(axis)
    xd = unit(crs(ax, (0, 0, 1))) if abs(ax[2]) < 0.9 else (1, 0, 0)
    helix = cq.Wire.makeHelix(pitch, pitch * turns, rm)
    st = helix.startPoint()
    tg = helix.tangentAt(0)
    prof = cq.Wire.makeCircle(wire_d / 2, st, tg)
    sol = cq.Solid.sweep(prof, [], helix, True, True)
    return sol.moved(frame(p0, xd, ax))


def spring_collar(c, axis, bore_r, wire_d=5.0, turns=3.0, sign=1):
    """Olympic spring clip on a horn: coil gripping the horn (inner radius = bore_r) and two handle legs with
    plastic grips. c = centre of the first coil end on the horn axis, axis = along the horn (outwards)."""
    ax = unit(axis)
    rm = bore_r + wire_d / 2
    pitch = wire_d + 0.6
    body = coil(c, ax, rm, wire_d, turns, pitch)
    xd = unit(crs(ax, (0, 0, 1))) if abs(ax[2]) < 0.9 else (1, 0, 0)
    yd = crs(ax, xd)
    parts = [body]
    grips = []
    for k, ang in ((0, 0.0), (1, 360.0 * turns)):
        a = math.radians(ang)
        radial = add3(mul3(xd, math.cos(a)), yd, math.sin(a))
        radial = unit(radial)
        p_end = add3(add3(c, ax, pitch * turns * k), radial, rm)
        tang = unit(add3(mul3(xd, -math.sin(a)), yd, math.cos(a)))
        leg_dir = unit(add3(add3(radial, tang, 0.35 if k == 0 else -0.35), ax, 0.25))
        p_tip = add3(p_end, leg_dir, 55.0)
        parts.append(cq.Solid.makeCylinder(wire_d / 2, 55.0, v(*p_end), v(*leg_dir)))
        parts.append(cq.Solid.makeSphere(wire_d / 2, v(*p_end)))
        gp0 = add3(p_tip, leg_dir, -30.0)
        g = cq.Solid.makeCylinder(5.5, 34.0, v(*gp0), v(*leg_dir)).cut(cq.Solid.makeCylinder(wire_d / 2, 31.0, v(*add3(gp0, leg_dir, -1.0)), v(*leg_dir)))
        grips.append(g)
    legs = parts[1].fuse(parts[2]).fuse(parts[3]).fuse(parts[4]).clean() if len(parts) > 4 else parts[1]
    wire = body.fuse(legs)
    if not wire.isValid():
        wire = cq.Compound.makeCompound([body, legs])
    return wire, grips


# ------------------------------------------------------------------ rack, lugs, pads
def sawtooth_rack(o, ux, nz, length, width, base_h, tooth_h, pitch, s_first):
    """Rack along ux from o (centre of the bottom face at s=0), height along nz. Teeth: ramp rising towards +ux,
    vertical face on the +ux side; first tooth face at s_first."""
    pts = [(0.0, 0.0), (length, 0.0), (length, base_h)]
    s = s_first + pitch * math.floor((length - s_first) / pitch)
    while s > 0:
        pts.append((s, base_h))
        pts.append((s, base_h + tooth_h))
        pts.append((max(s - pitch, 0.0), base_h))
        s -= pitch
    pts.append((0.0, base_h))
    clean = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, clean[-1]) > 1e-6:
            clean.append(p)
    yd = crs(nz, ux)
    p0 = add3(o, yd, -width / 2)
    pts3 = [v(*add3(add3(p0, ux, a), nz, b)) for a, b in clean]
    face = cq.Face.makeFromWires(cq.Wire.makePolygon(pts3, close=True))
    return cq.Solid.extrudeLinear(face, v(*mul3(yd, width)))


def tombstone(axis_pt, base_z, r, y0, t, half_w=None):
    """Lug plate in the XZ plane (thickness t from y0 along +Y): round top of radius r around axis_pt, straight
    sides down to base_z."""
    hw = r if half_w is None else half_w
    disc = cq.Solid.makeCylinder(r, t, v(axis_pt[0], y0, axis_pt[2]), v(0, 1, 0))
    blk = cq.Solid.makeBox(2 * hw, t, axis_pt[2] - base_z, v(axis_pt[0] - hw, y0, base_z))
    return disc.fuse(blk).clean()


def pad(c, xd, zd, lx, ly, h, r_top=18.0, r_side=25.0, seam=True):
    """Upholstered pad: rounded block centred at c (lx along xd, ly along y = zd x xd, h along zd from c),
    vertical corners r_side, top edges r_top, a sewn seam groove 15 mm inside the top edge."""
    wpl = cq.Workplane("XY").rect(lx, ly).extrude(h)
    wpl = wpl.edges("|Z").fillet(r_side)
    wpl = wpl.faces(">Z").edges().fillet(r_top)
    sol = wpl.val()
    if seam:
        gw = cq.Workplane("XY").workplane(offset=h - 2.0).rect(lx - 2 * (r_top + 10), ly - 2 * (r_top + 10)).extrude(3)
        gw = gw.edges("|Z").fillet(max(r_side - 12, 2.0))
        gi = cq.Workplane("XY").workplane(offset=h - 3.0).rect(lx - 2 * (r_top + 10) - 3, ly - 2 * (r_top + 10) - 3).extrude(5)
        gi = gi.edges("|Z").fillet(max(r_side - 13.5, 1.0))
        sol = sol.cut(gw.val().cut(gi.val()))
    return sol.moved(frame(c, xd, zd))
