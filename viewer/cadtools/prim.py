"""Building blocks for big machine models: frames, instanced parts, hole cutting, a part registry.

Born as the shared helper file of the frezka and legpress benchmarks (fz_common.py, lp_common.py: byte for byte the
same code, found by the self-enhance analysis as `library:helpers`). A new machine imports this instead of a third
copy:

    sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
    from cadtools.prim import Builder, frame, move, box, cyl, cut_all, hole_tools, tslot_tool, prism, revolve_z, \
        TAP, CLR, CB, tap_depth

Every repeated part (screw, rail block, chain link ...) is built ONCE (`proto`, `lib`) and added to the assembly as
the same object with its own cq.Location, so the model carries instances like a vendor model.

  vectors     v, unit, cross, perp, frame(o, x, z) -> cq.Location, move(o), IDENT
  prototypes  proto(key, fn, ...), lib("ISO 4762 M5x16"), lib_anchor(code, name)
  builder     Builder(name): .add(name, obj, loc, color, sub, typ, std, mat) -> parts.json records in .info;
              .std(code, at, up, ...) places a library part by its anchor; .uname(base) -> BASE_01, BASE_02 ...
  geometry    box(x0, x1, y0, y1, z0, z1), cyl(r, h, p, d), wp(shape), prism(...), revolve_z(profile_rz),
              cut_all(body, tools) one boolean for many tools, threaded_cyl / hole_tools (tap drill -> cosmetic
              thread rings), tslot_tool (slot 8 profile)
  holes       TAP / CLR / CB per thread M3..M20 from the engineering tables (strojtab), tap_depth(m)
  colours     C {"alu": (r, g, b), ...}
"""
import math

import cadquery as cq
from OCP.gp import gp_Trsf

from .parts import anchors as std_anchors
from .std import part as std_part
from .strojtab import light as st

# ---------------------------------------------------------------- vectors


def v(*a):
    return cq.Vector(*a)


def unit(a):
    n = math.sqrt(sum(c * c for c in a)) or 1.0
    return tuple(c / n for c in a)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def perp(z):
    """Some unit vector perpendicular to z (stable choice)."""
    z = unit(z)
    ref = (0, 0, 1) if abs(z[2]) < 0.9 else (1, 0, 0)
    return unit(cross(ref, z))


def frame(o=(0, 0, 0), x=(1, 0, 0), z=(0, 0, 1)):
    """cq.Location whose local X, Z axes are x, z (y = z x x) and whose origin is o."""
    z = unit(z)
    x = unit(tuple(x[i] - z[i] * sum(x[k] * z[k] for k in range(3)) for i in range(3)))
    y = cross(z, x)
    t = gp_Trsf()
    t.SetValues(x[0], y[0], z[0], o[0],
                x[1], y[1], z[1], o[1],
                x[2], y[2], z[2], o[2])
    return cq.Location(t)


def move(o):
    return cq.Location(cq.Vector(*o))


IDENT = cq.Location()

# ---------------------------------------------------------------- prototypes (built once)

_PROTO = {}


def proto(key, fn, *a, **k):
    """Build a part once per key and reuse the very same object (-> one STEP instance definition)."""
    if key not in _PROTO:
        _PROTO[key] = fn(*a, **k)
    return _PROTO[key]


def lib(code):
    """Library part (cq.Workplane, local frame of the library) built once."""
    return proto(("lib", code), std_part, code)


def lib_anchor(code, name=None):
    an = std_anchors(code)
    if name is None:
        name = next((k for k in ("seat", "head_top", "bottom", "face_a", "flange", "end_a", "centre", "origin") if k in an), "origin")
    return an[name]


# ---------------------------------------------------------------- materials / colours

C = {
    "alu": (0.78, 0.80, 0.83), "alu_dark": (0.55, 0.57, 0.60), "alu_anod": (0.20, 0.21, 0.23),
    "steel": (0.62, 0.63, 0.66), "steel_dark": (0.30, 0.31, 0.33), "rail": (0.70, 0.71, 0.74),
    "black": (0.08, 0.08, 0.09), "red": (0.75, 0.12, 0.10), "orange": (0.95, 0.45, 0.05),
    "plastic_blk": (0.12, 0.12, 0.13), "rubber": (0.05, 0.05, 0.05), "brass": (0.80, 0.63, 0.25),
    "blue": (0.10, 0.30, 0.65), "green": (0.10, 0.55, 0.25), "grey": (0.40, 0.41, 0.43),
    "yellow": (0.95, 0.80, 0.10), "copper": (0.75, 0.42, 0.22), "wood": (0.78, 0.66, 0.48),
    "spindle": (0.82, 0.83, 0.86), "cable": (0.10, 0.10, 0.12),
}

# ---------------------------------------------------------------- the builder


class Builder:
    """cq.Assembly + parts.json records. Names are unique; counters make them so."""

    def __init__(self, name):
        self.assy = cq.Assembly(name=name)
        self.info = {}
        self.count = {}

    def uname(self, base):
        n = self.count.get(base, 0) + 1
        self.count[base] = n
        return f"{base}_{n:02d}"

    def add(self, name, obj, loc=IDENT, color=None, sub=None, typ=None, std=None, mat=None, unique=True):
        if unique and name in self.info:
            raise ValueError(f"duplicate part name {name}")
        col = cq.Color(*C[color]) if isinstance(color, str) else (cq.Color(*color) if color else None)
        self.assy.add(obj, name=name, loc=loc, color=col)
        rec = {}
        if typ:
            rec["type"] = typ
        if sub:
            rec["subassembly"] = sub
        if std:
            rec["standard"] = std
        if mat:
            rec["material"] = mat
        self.info[name] = rec
        return name

    def std(self, code, at, up=(0, 0, 1), xdir=None, base=None, sub=None, anchor=None, frame_loc=IDENT,
            color=None, mat=None):
        """Library part at `at` (in frame_loc coordinates), its axis along `up`."""
        a = lib_anchor(code, anchor)
        x = xdir or perp(up)
        loc = frame_loc * frame(at, x, up) * move((-a[0], -a[1], -a[2]))
        nm = self.uname(base or code.replace(" ", "").replace(".", "_"))
        fam = std_type(code)
        return self.add(nm, lib(code), loc, color=color, sub=sub, typ=fam, std=code, mat=mat)


def std_type(code):
    c = code.upper()
    if any(c.startswith(p) for p in ("6", "7", "1", "5", "NU", "HK", "3")) and not c.startswith("ISO"):
        return "bearing"
    if c.startswith("O-RING") or c.startswith("DIN 3760"):
        return "seal"
    return "fastener"


# ---------------------------------------------------------------- geometry helpers


def box(x0, x1, y0, y1, z0, z1):
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    z0, z1 = sorted((z0, z1))
    return cq.Workplane("XY").add(cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, v(x0, y0, z0)))


def cyl(r, h, p=(0, 0, 0), d=(0, 0, 1)):
    return cq.Solid.makeCylinder(r, h, v(*p), v(*d))


def tube(p0, p1, w, h=None, t=2.0, xd=(1, 0, 0), round_=False):
    """Hollow tube from p0 to p1 (the one helper models copied as their own): rectangular w x h (w along xd) with
    wall t, or round with outer diameter w when round_=True. A cap or plug can then sit inside it without
    colliding with a solid bar. Returns a cq.Solid."""
    axis = tuple(b - a for a, b in zip(p0, p1))
    length = math.sqrt(sum(c * c for c in axis))
    if round_:
        outer = cq.Solid.makeCylinder(w / 2, length)
        inner = cq.Solid.makeCylinder(w / 2 - t, length + 2, v(0, 0, -1))
    else:
        h = w if h is None else h
        outer = cq.Solid.makeBox(w, h, length, v(-w / 2, -h / 2, 0))
        inner = cq.Solid.makeBox(w - 2 * t, h - 2 * t, length + 2, v(-(w - 2 * t) / 2, -(h - 2 * t) / 2, -1))
    z = unit(axis)
    x = unit(xd)
    if abs(sum(a * b for a, b in zip(x, z))) > 0.999:
        x = perp(z)
    return outer.cut(inner).moved(frame(tuple(p0), x, z))


def cut_all(body, tools):
    """One boolean for many tool solids (holes, pockets). Holes of threaded tools are marked as threads; `clean` is
    skipped for them (it could merge a thread with the plain bore before it)."""
    tools = [t.val() if isinstance(t, cq.Workplane) else t for t in tools]
    if not tools:
        return body
    shp = body.val() if len(body.vals()) == 1 else cq.Compound.makeCompound(body.vals())
    res = shp.cut(*tools)                                     # separate tools: they may overlap each other
    if not any(getattr(t, "_thread", False) for t in tools) and not getattr(shp, "_thread", False):
        res = res.clean()
    else:
        res._thread = True
    from .threads import mark_like
    return mark_like(cq.Workplane("XY").add(res), tools)


def threaded_cyl(r, h, P, p0, dn, z_from=0.0):
    """Cylinder r x h from p0 along dn cutting a thread of pitch P (cut_all marks the hole)."""
    from .screws import _bands
    prof = [(0, 0), (r, 0)] + ([(r, z_from)] if z_from > 1e-6 else []) + _bands(r, z_from, h, P) + [(0, h)]
    s = revolve_z(prof).moved(frame(p0, perp(dn), dn))
    s._thread = float(P)
    return s


def hole_tools(pts, d, depth, direction, cb_d=None, cb_h=0.0, start_out=0.5):
    """Cylinders for drilled holes. pts on the entry surface, `direction` into the material.
    Optional counterbore (cb_d, cb_h) from the entry surface. A tap-drill diameter makes a tapped hole: cosmetic
    thread over the drilled depth."""
    dn = unit(direction)
    P = next((st.thread(m).P for m, t in TAP.items() if abs(t - d) < 1e-6), None)
    out = []
    for p in pts:
        p0 = tuple(p[i] - dn[i] * start_out for i in range(3))
        if P:
            out.append(threaded_cyl(d / 2, depth + start_out, P, p0, dn, z_from=start_out))
        else:
            out.append(cyl(d / 2, depth + start_out, p0, dn))
        if cb_d:
            out.append(cyl(cb_d / 2, cb_h + start_out, p0, dn))
    return out


def tslot_tool(axis, length, face_pt, inward, along_face, opening=8.2, lip=4.3, under_w=15.0, under_h=7.0):
    """T-slot cutting prism (slot 8 profile): `axis` = extrusion direction, face_pt = slot centre on the face
    at the start of the extrusion, inward = into the material, along_face = across the slot on the face."""
    n = unit(inward)
    u = unit(along_face)
    pts2 = [(-opening / 2, -1), (opening / 2, -1), (opening / 2, lip), (under_w / 2, lip),
            (under_w / 2, lip + under_h - 2.5), (under_w / 2 - 2.5, lip + under_h), (-under_w / 2 + 2.5, lip + under_h),
            (-under_w / 2, lip + under_h - 2.5), (-under_w / 2, lip), (-opening / 2, lip)]
    pts3 = [tuple(face_pt[i] + a * u[i] + b * n[i] for i in range(3)) for a, b in pts2]
    wire = cq.Wire.makePolygon([v(*p) for p in pts3], close=True)
    face = cq.Face.makeFromWires(wire)
    ax = unit(axis)
    return cq.Solid.extrudeLinear(face, v(ax[0] * length, ax[1] * length, ax[2] * length))


def prism(points2, plane_o, ux, uy, ext_dir, length):
    """Extrude a 2D polygon (coords in the plane with axes ux, uy at plane_o) along ext_dir by length."""
    pts3 = [v(*(plane_o[i] + a * ux[i] + b * uy[i] for i in range(3))) for a, b in points2]
    face = cq.Face.makeFromWires(cq.Wire.makePolygon(pts3, close=True))
    e = unit(ext_dir)
    return cq.Solid.extrudeLinear(face, v(e[0] * length, e[1] * length, e[2] * length))


def wp(shape):
    return cq.Workplane("XY").add(shape)


def revolve_z(profile_rz):
    """Solid of revolution about local Z from a closed (r, z) polygon."""
    pts = [v(r, 0, z) for r, z in profile_rz]
    face = cq.Face.makeFromWires(cq.Wire.makePolygon(pts, close=True))
    return cq.Solid.revolve(face, 360, v(0, 0, 0), v(0, 0, 1))


# ---------------------------------------------------------------- holes from the engineering tables (strojtab)

_M = ("M3", "M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20")
TAP = {m: st.thread(m).tap_drill for m in _M}            # tap drill = internal thread (CAD4Ai convention)
CLR = {m: st.screw_hole(m).hole_d for m in _M}           # CSN 02 1021 medium series


def _cb(m):
    """ISO 4762 counterbore CSN 02 1024 (D1, depth t2); the M3 row has no t2: head height + 0.4."""
    h = st.screw_hole(m, "socket")
    return h.cb_d, max(h.cb_depth, round(st.screw(m)["k"] + 0.4, 1))


CB = {m: _cb(m) for m in _M}


def tap_depth(m):
    """Blind tapped hole in aluminium (CSN 02 1051): drill depth; the full thread is st.stud_hole(..).thread_depth."""
    return st.stud_hole(m, "aluminium").drill_depth
