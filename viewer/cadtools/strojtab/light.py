"""Strojtab LIGHT - fast everyday API for modelling (mm). Data come from strojtab.full (the book tables).

    import os, sys; sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
    from cadtools.strojtab import light as st
    g = st.circlip(20)            # g.groove_d 19.0, g.groove_w 1.3, g.edge_min 1.5, g.ring_s 1.2
    k = st.key(30, length=40)     # k.b 8, k.h 7, k.t 4.1 (shaft), k.t1 2.9 (hub), k.L 40
    b = st.bearing("6204")        # b.d 20, b.D 47, b.B 14, b.shaft_shoulder_d 26, b.fillet_max 1.0
    u = st.undercut(20)           # form F at a shoulder: u.b 2.5, u.h 0.3, u.h1 0.2, u.R 0.8
    th = st.thread("M10")         # th.P, th.tap_drill, th.runout_x, th.groove_d/w, th.hole_extra
    shaft = st.cut_circlip_groove(shaft, 20, z0=35)          # one call = correct feature
Everything returns an object with attributes (also a dict). Sizes not in a table raise NotInTable with the
nearest sizes - never interpolated. Full columns + sources: strojtab.full.*, rules: README.md.
"""
import math

from .full import circlips as _C, keys as _K, edges as _E, shafts as _S, threads as _T, bearings as _B, defaults as _D
from .full._core import NotInTable  # noqa: F401


class R(dict):
    __getattr__ = dict.__getitem__

    def __repr__(self):
        return "R(" + ", ".join(f"{k}={v}" for k, v in self.items() if k not in ("src", "full")) + ")"


def _ceil(x, step):
    return round(math.ceil(x / step - 1e-9) * step, 3)


# ------------------------------------------------------------------ edges, undercuts
def edge(x, series=1):
    """Preferred chamfer/radius >= x (ČSN 01 0211). Unmarked edge in the book: max 0.4x45° or R0.4."""
    return _E.edge_round(x, series)


def undercut(d, form="F", alternating=False):
    """Zápich at a shoulder on shaft/bore diameter d. F = into cylinder (h) and shoulder face (h1); G = cylinder only;
    D = between two cylinders of the same diameter. Mating part needs chamfer >= mate_chamfer."""
    return R(_E.undercut(d, form, alternating))


# ------------------------------------------------------------------ circlips
def circlip(d, bore=False):
    """Pojistný kroužek for shaft d (ČSN 02 2930) or bore d (bore=True, ČSN 02 2931).
    groove_d / groove_w: the groove to model; edge_min: min. material from groove to the end of shaft/bore;
    ring_s: ring thickness; ring_env_d: envelope diameter of the mounted ring (shaft: outer, bore: inner) for clearance."""
    f = _C.bore(d) if bore else _C.shaft(d)
    env = (f["d2"] - 2 * f["a"]) if bore else (f["d2"] + 2 * f["a"])  # mounted: ring seats on groove bottom
    return R(d=d, bore=bore, groove_d=f["d2"], groove_w=f["m"], depth=f["depth"], edge_min=f["n"], ring_s=f["s"],
             ring_env_d=round(env, 2), mount_d=f["d4"], designation=f["designation"], full=f, src=f["src"])


# ------------------------------------------------------------------ keys
def key(d, length=None):
    """Pero těsné (ČSN 02 2562) for shaft d. t = keyseat depth in the shaft (from the shaft surface),
    t1 = keyway depth in the hub (from the hub bore). L = largest standard length <= length."""
    f = _K.parallel(d)
    L = _K.key_length(d, length) if length is not None else None
    return R(d=d, b=f["b"], h=f["h"], t=f["t"], t1=f["t1"], R1=f["R1"], f=f["f"], L=L, lengths=f["lengths"],
             designation=f"PERO {f['b']}e7 x {f['h']}" + (f" x {L}" if L else "") + " ČSN 02 2562", full=f, src=f["src"])


def woodruff(d, h=None):
    return R(_K.woodruff(d, h))


# ------------------------------------------------------------------ bearings
def _radial(code):
    """Any radial bearing code -> (full dict, width, r for abutment, diameter series)."""
    from .full import bearings2 as B2
    c = str(code).strip().upper()
    if c.startswith("6"):
        f = _B.ball(c)
        return f, f["B"], f["r_s_min"], _B.series_of(c)
    if c.startswith("7"):
        f = B2.angular(c)
        return f, f["B"], f["r_s_min"], f["series"]
    if c.startswith("N"):
        f = B2.cylindrical(c)
        return f, f["B"], f["r_s_min"], f["series"]
    if c.startswith("3"):
        f = B2.tapered(c)
        return f, f["T"], f["r1s_min"], c[2]
    raise NotInTable(f"ložisko {code}: radiální typy 60xx-64xx, 72xx/73xx, NU/NJ/NUP/N, 302xx-323xx; axiální: thrust_bearing()")


def bearing(code, undercut=None):
    """Radial rolling bearing (ball 60-64, angular 72/73, cylindrical NU/NJ/NUP/N, tapered 302-323) + abutment
    (ČSN 02 4625). B = width to model (tapered: total width T; B_inner / C_outer kept in .full).
    shaft_shoulder_d: recommended shaft shoulder (d + 2 h_min, rounded up to 0.5, <= d + 3 h_min);
    housing_shoulder_D: recommended housing shoulder bore; fillet_max: max fillet radius on shaft and housing.
    undercut='F'/'G': the shoulder also gets an undercut -> shoulder raised to the undercut's h2_min if the
    bearing table allows it (<= d + 3 h_min), else NotInTable (use a fillet <= fillet_max instead)."""
    f, width, r, ser = _radial(code)
    d, D = f["d"], f["D"]
    ab = _B.abutment(r, ser)
    h = ab["h_min"]
    da_min, da_max, Da_min, Da_max = d + 2 * h, d + 3 * h, D - 3 * h, D - 2 * h
    da = min(_ceil(da_min, 0.5), da_max)
    if undercut:
        need = d + 2 * _E.undercut(d, undercut)["h2_min"]
        if need > da_max + 1e-9:
            raise NotInTable(f"ložisko {code}: zápich {undercut} chce osazení Ø{need}, ložisko dovolí max Ø{da_max}")
        da = max(da, min(_ceil(need, 0.5), da_max))
    Da = max(math.floor((Da_max + 1e-9) / 0.5) * 0.5, Da_min)
    out = R(code=f["code"], type=f.get("type", "ball"), d=d, D=D, B=width, r=r, fillet_max=ab["ras_max"],
            shaft_shoulder_d=da, housing_shoulder_D=round(Da, 2),
            designation=f.get("designation", f"LOŽISKO {f['code']}"), full=f, src=f["src"])
    if "C" in f and out.type == "ball":
        out.update(C=f["C"], C0=f["C0"], mass=f["mass"])
    return out


def thrust_bearing(code):
    """Axial cylindrical roller bearing 811xx / 812xx: d, D, H; shaft washer OD d1s_max, housing washer bore D1s_min.
    Housing must clear the shaft washer (> d1s_max) and the shaft must clear the housing washer (< D1s_min)."""
    from .full import bearings2 as B2
    return R(B2.thrust(code))


def shaft_seal(d, D=None):
    """Hřídelový těsnicí kroužek (ČSN 02 9401): returns d, D (housing bore), b (width), options [(D, b)]."""
    from .full import seals as SE
    return R(SE.shaft_seal(d, D))


def o_ring(d1, d2=None):
    """O-kroužek d1 x d2 (book list) + static radial gland (depth, width) - gland NOT from the book (gland_from_book=False)."""
    from .full import seals as SE
    return R(SE.o_ring(d1, d2))


# ------------------------------------------------------------------ threads
def _tap_drill(d, P):
    try:
        from ..std import tap_drill
        return tap_drill(f"M{d}" if P == _T.COARSE.get(d) else f"M{d}x{P}")
    except Exception:  # noqa: BLE001
        return round(d - P, 1)


def thread(size, kind="normal"):
    """Metric thread 'M10' / 'M10x1.25'. CAD4Ai convention: external thread = cylinder of d, internal = tap_drill hole.
    runout_x: incomplete thread at the end of an external thread; head_gap: thread end -> head/shoulder (screws);
    hole_extra: drill deeper than the full thread by this (blind tapped hole); groove_*: thread undercuts."""
    d, P = _T.parse(size)
    re_, ri = _T.runout_ext(size, kind), _T.runout_int(size, kind)
    out = R(d=d, P=P, tap_drill=_tap_drill(d, P), runout_x=re_["x"], head_gap=re_["a"], hole_runout=ri["x"],
            hole_extra=ri["a"], countersink_max=ri["countersink_max"])
    try:
        ge = _T.groove_ext(size)
        out.update(groove_d=ge["dg"], groove_w=ge["g2"], groove_R=ge["R"])
    except NotInTable:
        pass
    gi = _T.groove_int(size)
    out.update(bore_groove_d=gi["dg"], bore_groove_w=gi["g2"], bore_groove_R=gi["R"])
    return out


def tapped_hole(size, thread_len, kind="normal"):
    """Blind tapped hole: returns drill diameter and depths (full thread_len + table run-out)."""
    t = thread(size, kind)
    return R(drill_d=t.tap_drill, thread_len=thread_len, drill_depth=round(thread_len + t.hole_extra, 2),
             point=120, countersink_d=round(min(t.countersink_max, t.d + 0.5), 2))


# ------------------------------------------------------------------ bolted joints
def screw_hole(size, head="socket", series="medium"):
    """Through hole for a screw + the seat for its head, one call.
    head: 'socket' (ISO 4762 counterbore, head flush/below), 'socket_washer', 'hex' (counterbore for hex head),
          'nut' (counterbore for nut + washer), 'csk' (90° countersink, ISO 2009 head), None (plain hole).
    Returns hole_d, and for counterbores cb_d / cb_depth, for countersinks csk_d / angle."""
    from .full import bolting as BO, fasteners as FA
    hole = BO.clearance(size, series)
    r = R(d=hole["d"], hole_d=hole["D"], series=series, head=head)
    if head in ("socket", "socket_washer"):
        c = BO.cb_socket(size)
        depth = c["t3_min"] if head == "socket_washer" else (c["t2_min"] or c["t1_min"])
        r.update(cb_d=c["D1"], cb_depth=depth, relief_d=c["d2_max"], src=c["src"])
    elif head in ("hex", "nut"):
        c = BO.cb_hex(size)
        r.update(cb_d=c["D1"], cb_depth=c["t1_min"] if head == "hex" else c["t2_min"],
                 cb_depth_max=None if head == "hex" else c["t2_max"], relief_d=c["d2_max"], src=c["src"])
    elif head == "csk":
        c = BO.csk(size)
        dk = FA.csk_screw(size)["dk"] if r.d in FA.CSK else 0
        r.update(csk_d=max(c["D1"], dk), angle=90, lip=c["t1"], src=c["src"])
    elif head is not None:
        raise ValueError("head: socket, socket_washer, hex, nut, csk, None")
    return r


def stud_hole(size, material="steel"):
    """Blind tapped hole for a stud / screw into steel, cast iron ('cast_iron') or aluminium ('aluminium'):
    drill_d (tap drill), drill_depth (t_min), thread_depth (b) - ČSN 02 1051."""
    from .full import bolting as BO
    s = BO.stud_hole(size, material)
    return R(d=s["d"], drill_d=thread(size).tap_drill, drill_depth=s["t_min"], thread_depth=s["b"],
             material=material, point=120, src=s["src"])


def wrench_space(s, kind="open"):
    """Space a wrench needs around a hex of across-flats s: open (a, R=7/8 s, b, r, pitch 2s) or box (m, r, t)."""
    from .full import bolting as BO
    return R(BO.wrench_open(s) if kind == "open" else BO.wrench_box(s))


def screw(size, kind="socket", length=None):
    """Screw dimensions: 'socket' ISO 4762, 'hex' ISO 4014/4017, 'csk' ISO 2009."""
    from .full import fasteners as FA
    if kind == "socket":
        return R(FA.socket_screw(size))
    if kind == "hex":
        return R(FA.hex_screw(size, length))
    if kind == "csk":
        return R(FA.csk_screw(size))
    raise ValueError("kind: socket, hex, csk")


def nut(size, kind="normal"):
    from .full import fasteners as FA
    return R(FA.nut(size, kind))


def washer(size):
    from .full import fasteners as FA
    return R(FA.washer(size))


def screw_hole_cutter(size, head="socket", depth=20.0, series="medium", z_top=0.0):
    """Cutter for screw_hole() pointing down -Z from a face at z_top: clearance hole of `depth` + head seat."""
    cq = _cq()
    h = screw_hole(size, head, series)
    c = cq.Workplane("XY").workplane(offset=z_top - depth).circle(h.hole_d / 2).extrude(depth + 0.01)
    if "cb_d" in h:
        c = c.union(cq.Workplane("XY").workplane(offset=z_top - h.cb_depth).circle(h.cb_d / 2).extrude(h.cb_depth + 0.01))
    elif "csk_d" in h:
        hgt = (h.csk_d - h.hole_d) / 2  # 90°: depth = radial step
        cone = cq.Solid.makeCone(h.hole_d / 2, h.csk_d / 2, hgt, pnt=cq.Vector(0, 0, z_top - hgt))
        c = c.union(cq.Workplane("XY").add(cone))
    return c


# ------------------------------------------------------------------ pins
def pin(d, length=None, kind="cyl"):
    """Pin: 'cyl' ISO 2338 (hole = d), 'spring' ISO 8752 slotted (hole = d, pin free Ø d1_free larger),
    'clevis' ISO 2341 with head / 'clevis_plain' ISO 2340 (cotter_hole, le_min, head dk/k)."""
    from .full import pins as PI
    if kind == "cyl":
        return R(PI.cyl_pin(d, length))
    if kind == "spring":
        return R(PI.spring_pin(d))
    if kind in ("clevis", "clevis_plain"):
        return R(PI.clevis(d, head=kind == "clevis"))
    raise ValueError("kind: cyl, spring, clevis, clevis_plain")


def cotter(for_d=None, d0=None, kind="clevis"):
    """Cotter pin ISO 1234: by its own size d0, or the right size for a clevis pin / bolt of diameter for_d."""
    from .full import pins as PI
    return R(PI.cotter(d0 if d0 is not None else PI.cotter_for(for_d, kind)))


def spring_washer(size, section="square"):
    from .full import pins as PI
    return R(PI.spring_washer(size, section))


# ------------------------------------------------------------------ drives
def spline(d, series="medium"):
    """Rovnoboké drážkování ISO 14: N x d x D, tooth width B (light / medium series)."""
    from .full import drives as DR
    return R(DR.spline(d, series))


def vbelt_pulley(section, dp, grooves=1):
    """V-belt pulley groove (ČSN 02 3179) + pulley width M = (n-1) e + 2 f and outer diameter da = dp + 2 b."""
    from .full import drives as DR
    g = DR.vbelt_groove(section, dp)
    return R(g, grooves=grooves, M=round((grooves - 1) * g["e"] + 2 * g["f"], 2))


def chain(code):
    """Roller chain ČSN 02 3311 ('08B', '10B' ...)."""
    from .full import drives as DR
    return R(DR.chain(code))


def sprocket(code, z, strands=1):
    """Sprocket for chain `code` with z teeth (book formulas): d pitch, da tip range, df root, bf1 tooth width."""
    from .full import drives as DR
    return R(DR.sprocket(code, z, strands))


# ------------------------------------------------------------------ shaft ends, centres, gaps
def shaft_end(d):
    return R(_S.shaft_end(d))


def center_hole(shaft_d, kind="A"):
    return R(_S.center_hole(_S.center_for_shaft(shaft_d), kind))


def gap(kind, process="machined"):
    """Default gap where no table applies (NÁVRH, see strojtab/full/defaults.py; APPROVED flag)."""
    return _D.gap(kind, process)


# ------------------------------------------------------------------ CadQuery features (axis = Z unless noted)
def _cq():
    import cadquery as cq
    return cq


def ring_cutter(r_in, r_out, z0, w):
    """Annulus r_in..r_out between z0 and z0+w on the Z axis."""
    cq = _cq()
    return cq.Workplane("XY").workplane(offset=z0).circle(r_out).circle(r_in).extrude(w)


def circlip_groove_cutter(d, z0, bore=False):
    """Groove for a circlip on shaft/bore d starting at z0 (groove from z0 to z0+groove_w)."""
    g = circlip(d, bore)
    if bore:
        return ring_cutter(d / 2 - 0.01, g.groove_d / 2, z0, g.groove_w)
    return ring_cutter(g.groove_d / 2, d / 2 + 1, z0, g.groove_w)


def cut_circlip_groove(shape, d, z0, bore=False):
    return shape.cut(circlip_groove_cutter(d, z0, bore))


def keyseat_cutter(d, L, z0, side=+1):
    """Shaft keyseat (rounded ends, b wide, t deep) from z0 to z0+L on the +Y (side=+1) or -Y side."""
    cq = _cq()
    k = key(d)
    top = d / 2 + 1
    depth = k.t + 1
    slot = (cq.Workplane("XZ").workplane(offset=0)
            .center(0, z0 + L / 2).slot2D(L, k.b, angle=90).extrude(-depth))
    return slot.translate((0, top - depth, 0)) if side > 0 else slot.translate((0, top - depth, 0)).mirror("XZ")


def hub_keyway_cutter(d, L, z0, side=+1):
    """Hub keyway through the hub bore d: b wide, to depth t1 above the bore, from z0 to z0+L."""
    cq = _cq()
    k = key(d)
    c = cq.Workplane("XY").workplane(offset=z0).center(0, side * (d / 2 + k.t1) / 2).rect(k.b, d / 2 + k.t1).extrude(L)
    return c


def undercut_cutter(d, z_shoulder, toward=-1, form="F", alternating=False):
    """Undercut on shaft diameter d at a shoulder face at z_shoulder; the cylinder d lies on the `toward` side
    (-1: cylinder below the shoulder). Simplified rectangular section (R/angle below 0.1 mm resolution
    are dropped): F cuts h into the cylinder and h1 into the shoulder face, G only into the cylinder."""
    u = undercut(d, form, alternating)
    r_in, r_out = d / 2 - u.h, d / 2 + (u.R if form.upper() == "F" else 0.0) + 0.01
    if toward < 0:
        return ring_cutter(r_in, r_out, z_shoulder - u.b, u.b + u.h1)
    return ring_cutter(r_in, r_out, z_shoulder - u.h1, u.b + u.h1)


def thread_groove_cutter(size, z_shoulder, toward=-1):
    """External thread undercut (ČSN ISO 4755) of width g2 ending at the shoulder at z_shoulder."""
    t = thread(size)
    z0 = z_shoulder - t.groove_w if toward < 0 else z_shoulder
    return ring_cutter(t.groove_d / 2, t.d / 2 + 1, z0, t.groove_w)


def chamfer_end(shape, selector, size):
    """Chamfer an edge with a preferred size (series 1)."""
    return shape.edges(selector).chamfer(edge(size))
