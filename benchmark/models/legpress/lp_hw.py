"""Hardware helpers of the leg press: world-coordinate tubes / plates, a registry of holes per custom part and the
bolted joint (holes in every part of the stack + washers + screw + nut placed in one call).

Custom parts are built in WORLD coordinates (identity placement) and finished in finalize(): base solid minus all
holes registered by the joints. Library parts (screws, washers, nuts, rails, carriages) go through Builder.std."""
import math
import os
import sys

import cadquery as cq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
from lp_common import (prism, Builder, IDENT, TAP, CLR, CB, cut_all, cyl, frame, move, perp, unit, v, wp, lib, lib_anchor,
                       hole_tools, threaded_cyl)  # noqa: E402,F401

B = Builder("legpress")
HOLES = {}      # custom part name -> [tool solids in world coordinates]
PARTS = {}      # custom part name -> (solid fn, colour, subassembly, material)
SLEEVES = {}


def vec(a):
    return tuple(float(c) for c in a)


def add3(a, b, k=1.0):
    return tuple(a[i] + k * b[i] for i in range(3))


def sub3(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def mul3(a, k):
    return tuple(c * k for c in a)


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def crs(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dist3(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


# ------------------------------------------------------------------ solids in world coordinates
def obox(c, xd, zd, sx, sy, sz):
    """Box centred at c; local x along xd (size sx), local z along zd (size sz), local y = zd x xd (size sy)."""
    b = cq.Solid.makeBox(sx, sy, sz, v(-sx / 2, -sy / 2, -sz / 2))
    return b.moved(frame(c, xd, zd))


def tube(p0, p1, w, h, t, xd):
    """Hollow rectangular tube from p0 to p1; section w (along xd) x h (along axis x xd... = local y)."""
    a = unit(sub3(p1, p0))
    L = dist3(p0, p1)
    outer = cq.Solid.makeBox(w, h, L, v(-w / 2, -h / 2, 0))
    inner = cq.Solid.makeBox(w - 2 * t, h - 2 * t, L + 2, v(-(w - 2 * t) / 2, -(h - 2 * t) / 2, -1))
    return outer.cut(inner).moved(frame(p0, xd, a))


def solid_tube(p0, p1, w, h, xd):
    a = unit(sub3(p1, p0))
    return cq.Solid.makeBox(w, h, dist3(p0, p1), v(-w / 2, -h / 2, 0)).moved(frame(p0, xd, a))


def rod(p0, p1, r):
    return cq.Solid.makeCylinder(r, dist3(p0, p1), v(*p0), v(*unit(sub3(p1, p0))))


def pipe(p0, p1, ro, ri):
    d = unit(sub3(p1, p0))
    L = dist3(p0, p1)
    return cq.Solid.makeCylinder(ro, L, v(*p0), v(*d)).cut(cq.Solid.makeCylinder(ri, L + 2, v(*add3(p0, d, -1)), v(*d)))


def weld(first, *rest):
    res = first.fuse(*rest) if rest else first
    return res.clean()


# ------------------------------------------------------------------ registry
def reg(name, fn, color, sub, mat, typ="custom"):
    if name in PARTS:
        raise ValueError("duplicate " + name)
    PARTS[name] = (fn, color, sub, mat, typ)
    return name


def add_hole(part, tool):
    HOLES.setdefault(part, []).append(tool)


def clr_tool(M, p, dn, depth, cb=None):
    """Clearance hole from the entry surface p into the material along dn; optional counterbore (d, h)."""
    dn = unit(dn)
    out = [cyl(CLR[M] / 2, depth + 1.0, add3(p, dn, -0.5), dn)]
    if cb:
        out.append(cyl(cb[0] / 2, cb[1] + 0.5, add3(p, dn, -0.5), dn))
    return out


def tap_tool(M, p, dn, depth):
    return hole_tools([p], TAP[M], depth, unit(dn))


def plain_hole(part, d, p, dn, depth):
    dn = unit(dn)
    add_hole(part, cyl(d / 2, depth + 1.0, add3(p, dn, -0.5), dn))


# ------------------------------------------------------------------ fasteners
LENS = [8, 10, 12, 14, 16, 18, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 90, 100, 110, 120, 130, 140, 150]
_T = {}


def ht(code):
    if code not in _T:
        _T[code] = lib_anchor(code, "top")[2] - lib_anchor(code, "bottom")[2]
    return _T[code]


def pick_len(need):
    for L in LENS:
        if L >= need - 1e-6:
            return L
    raise ValueError(f"no screw length for {need}")


NUT_CODE = {"nyloc": "ISO 7040 {M}", "plain": "ISO 4032 {M}", "wing": "DIN 315 {M}", "none": None}


def joint(M, pt, out, stack, base, sub, head="ISO 4762", hw="flat", nut="nyloc", nw="flat", eng=None, xdir=None,
          sleeve_od=None, length=None, cb=None):
    """Bolted joint. pt = point on the entry surface of the first part, out = unit vector pointing from the material
    to the head side. stack = [(part, thickness, 'clr' | 'tap' | 'sleeve', depth_for_tap)] from the head side.
    A tapped last item gets a blind (or through) tapped hole and no nut. Returns the screw name."""
    out = unit(out)
    inn = mul3(out, -1)
    d = float(M[1:])
    washer = {"flat": f"ISO 7089 {M}", "spring": f"DIN 127 {M}", "none": None}[hw]
    t_h = ht(washer) if washer else 0.0
    cur = vec(pt)
    clr_sum = 0.0
    tap_depth = None
    first = True
    for it in stack:
        part, thick, mode = it[0], it[1], it[2]
        if mode == "clr":
            for t in clr_tool(M, cur, inn, thick, cb if first else None):
                add_hole(part, t)
            clr_sum += thick
        elif mode == "tap":
            tap_depth = it[3] if len(it) > 3 else thick
            for t in tap_tool(M, cur, inn, tap_depth):
                add_hole(part, t)
        elif mode == "gap":
            clr_sum += thick
        elif mode == "sleeve":
            od = sleeve_od or (CLR[M] + 7.0)
            nm = B.uname(base + "_SLV")
            p0, p1 = add3(cur, inn, 0.05), add3(cur, inn, thick - 0.05)
            reg(nm, (lambda p0=p0, p1=p1, od=od, M=M: pipe(p0, p1, od / 2, CLR[M] / 2)), "steel", sub, "S235", "custom")
            clr_sum += thick
        cur = add3(cur, inn, thick)
        first = False
    nut_code = None if tap_depth is not None else NUT_CODE[nut]
    nwash = {"flat": f"ISO 7089 {M}", "spring": f"DIN 127 {M}", "none": None}[nw] if nut_code else None
    t_nw = ht(nwash) if nwash else 0.0
    if tap_depth is not None:
        need = t_h + clr_sum + (eng or 1.5 * d)
        L = length or pick_len(need)
        if L - t_h - clr_sum > tap_depth - 0.5:
            raise ValueError(f"{base}: screw {L} too long for tapped depth {tap_depth} (stack {clr_sum}, washer {t_h})")
    else:
        P = {"M5": .8, "M6": 1.0, "M8": 1.25, "M10": 1.5, "M12": 1.75, "M16": 2.0, "M20": 2.5}[M]
        nut_h = ht(nut_code.format(M=M)) if nut_code else 0.0
        L = length or pick_len(t_h + clr_sum + t_nw + nut_h + 1.5 * P)
    if washer:
        B.std(washer, vec(pt), out, base=base + "_W", sub=sub, anchor="bottom", xdir=xdir)
    code = f"{head} {M}x{L}"
    sc = B.std(code, add3(vec(pt), out, t_h), out, base=f"{base}_{M}x{L}", sub=sub, xdir=xdir)
    if nut_code:
        p = cur
        if nwash:
            B.std(nwash, p, inn, base=base + "_NW", sub=sub, anchor="bottom")
        B.std(nut_code.format(M=M), add3(p, inn, t_nw), inn, base=base + f"_NUT_{M}", sub=sub, anchor="bottom")
    return sc


def finalize():
    for name, (fn, color, sub, mat, typ) in PARTS.items():
        shp = fn()
        shp = shp if isinstance(shp, cq.Workplane) else wp(shp)
        tools = HOLES.get(name, [])
        try:
            res = cut_all(shp, tools) if tools else shp
        except Exception:
            sol = shp.val()
            bad = []
            for i, t in enumerate(tools):
                t = t.val() if isinstance(t, cq.Workplane) else t
                try:
                    r = sol.cut(t)
                    if r.isNull() or not r.isValid():
                        raise ValueError("invalid")
                    sol = r
                except Exception:
                    bad.append(i)
            print(f"[finalize] {name}: tools {bad} failed (sequential cut)")
            res = wp(sol)
        B.add(name, res, IDENT, color=color, sub=sub, typ=typ, mat=mat)
