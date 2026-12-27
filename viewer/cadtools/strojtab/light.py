"""Strojtab LIGHT - fast everyday API for modelling (mm). Data come from strojtab.full (the book tables).

    import os, sys; sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
    from cadtools.strojtab import light as st
    g = st.circlip(20)            # g.groove_d 19.0, g.groove_w 1.3, g.edge_min 1.5, g.ring_s 1.2
    k = st.key(30, length=40)     # k.b 8, k.h 7, k.t 4.0 (shaft), k.t1 3.3 (hub), k.L 40 (DIN 6885)
    b = st.bearing("6204")        # b.d 20, b.D 47, b.B 14, b.shaft_shoulder_d 26, b.fillet_max 1.0
    u = st.undercut(20)           # form F at a shoulder: u.b 2.5, u.h 0.3, u.h1 0.2, u.R 0.8
    th = st.thread("M10")         # th.P, th.tap_drill, th.runout_x, th.groove_d/w, th.hole_extra
    shaft = st.cut_circlip_groove(shaft, 20, z0=35)          # one call = correct feature
Everything returns an object with attributes (also a dict). Sizes not in a table raise NotInTable with the
nearest sizes - never interpolated. Full columns + sources: strojtab.full.*, rules: README.md.
"""
import math
import re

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
def circlip(d, bore=False, std=None):
    """Pojistný kroužek, drážka pro segrovku: groove for a circlip on shaft d or in bore d (bore=True). By default DIN 471 / 472, the table
    of the library part `part("DIN 471 65")` (a size only the book has: ČSN 02 2930 / 02 2931); std="CSN" asks for the book.
    The ring and its groove must come from the SAME standard: for some sizes the two differ (shaft 65 and 70: ČSN s 2.0 / m 2.15, DIN s 2.5 /
    m 2.65); then `din_differs` lists what the DIN part would have.
    groove_d / groove_w: the groove to model; edge_min: min. material from groove to the end of shaft/bore;
    ring_s: ring thickness; ring_env_d: envelope diameter of the mounted ring (shaft: outer, bore: inner) for clearance."""
    din = _din_circlip(d, bore)
    std = std or ("DIN" if din else "CSN")
    if str(std).upper().startswith("DIN"):
        if din is None:
            raise ValueError(f"DIN {472 if bore else 471}: no ring table entry for d={d} (use std=\"CSN\" or a listed size)")
        try:
            csn = _C.bore(d) if bore else _C.shaft(d)
        except Exception:  # noqa: BLE001 - no book row: edge distance by the usual 3 m
            csn = {}
        d2, m, ring_s, a = din
        env = (d2 - 2 * a) if bore else (d2 + 2 * a)
        full = {"d1": d, "s": ring_s, "a": a, "d2": d2, "m": m, "n": csn.get("n", round(3 * m, 2)), "depth": round(abs(d - d2) / 2, 3),
                "d4": csn.get("d4"), "designation": f"DIN {472 if bore else 471} {d}", "src": "DIN 471 / 472 (cadtools.lib_shaft)"}
        return R(d=d, bore=bore, groove_d=d2, groove_w=m, depth=full["depth"], edge_min=full["n"], ring_s=ring_s,
                 ring_env_d=round(env, 2), mount_d=full["d4"], designation=full["designation"], full=full, src=full["src"], std="DIN")
    f = _C.bore(d) if bore else _C.shaft(d)
    env = (f["d2"] - 2 * f["a"]) if bore else (f["d2"] + 2 * f["a"])  # mounted: ring seats on groove bottom
    diff = {}
    if din is not None:
        for k, mine, theirs in (("groove_d", f["d2"], din[0]), ("groove_w", f["m"], din[1]), ("ring_s", f["s"], din[2])):
            if abs(mine - theirs) > 1e-6:
                diff[k] = theirs
    return R(d=d, bore=bore, groove_d=f["d2"], groove_w=f["m"], depth=f["depth"], edge_min=f["n"], ring_s=f["s"],
             ring_env_d=round(env, 2), mount_d=f["d4"], designation=f["designation"], full=f, src=f["src"], std="CSN",
             din_differs=diff)


def _din_circlip(d, bore):
    """(groove d, groove width m, ring s, radial width a) of DIN 471 / 472 for d, or None."""
    try:
        from .. import lib_shaft
    except Exception:  # noqa: BLE001
        return None
    return (lib_shaft.D472 if bore else lib_shaft.D471).get(d)


# ------------------------------------------------------------------ keys
def key(d, length=None, std=None):
    """Pero těsné, drážka pro pero v hřídeli a náboji (keyseat, keyway depth) for shaft d. t = depth in the shaft (from the shaft
    surface), t1 = depth in the hub (from the hub bore), L = largest standard length <= length. By default DIN 6885, as the library
    part and its tools; std="CSN": ČSN 02 2562 (the book). Shaft and hub by two standards may not go together (d 30: -0.1 mm)."""
    f = _K.parallel(d)
    L = _K.key_length(d, length) if length is not None else None
    din = None if str(std or "DIN").upper().startswith("C") else _din_key(f["b"], f["h"])
    if din:
        return R(d=d, b=f["b"], h=f["h"], t=din[0], t1=din[1], R1=f["R1"], f=f["f"], L=L, lengths=f["lengths"], std="DIN",
                 designation=f"DIN 6885 A {f['b']}x{f['h']}" + (f"x{L}" if L else ""), full=f, src="DIN 6885 (cadtools.lib_shaft)")
    return R(d=d, b=f["b"], h=f["h"], t=f["t"], t1=f["t1"], R1=f["R1"], f=f["f"], L=L, lengths=f["lengths"],
             designation=f"PERO {f['b']}e7 x {f['h']}" + (f" x {L}" if L else "") + " ČSN 02 2562", full=f, src=f["src"], std="CSN")


def _din_key(b, h):
    """(shaft depth, hub depth) of DIN 6885 for the section b x h, or None."""
    try:
        from .. import lib_shaft
    except Exception:  # noqa: BLE001
        return None
    return lib_shaft.KEYS.get((b, h))


def woodruff(d, h=None):
    """Úsečové pero (Woodruff key) for shaft d: key b x h, its diameter, seat depth in shaft and hub."""
    return R(_K.woodruff(d, h))


# ------------------------------------------------------------------ bearings
def _radial(code):
    """Any radial bearing code -> (full dict, width, r for abutment, diameter series)."""
    from .full import bearings2 as B2
    c = str(code).strip().upper()
    m = re.match(r"((?:NUP|NU|NJ|N)?)\s*(\d{4,6}K?)(?![\d])", c)      # "6204-2RS C3", "7305 B": the suffix does not change the seat
    c = m.group(1) + m.group(2) if m else c
    if c.startswith("6"):
        f = _B.ball(c)
        return f, f["B"], f["r_s_min"], _B.series_of(c)
    if c.startswith("760"):
        f = B2.thrust_angular(c)
        return f, f["B"], f["r_s_min"], "2"
    if c.startswith("222") or c.startswith("223"):
        f = B2.spherical(c)
        return f, f["B"], f["r_s_min"], f["series"]
    if c.startswith("1") or (c.startswith("2") and len(c.rstrip("K")) == 4):
        f = B2.self_aligning(c)
        return f, f["B"], f["r_s_min"], f["series"]
    if c.startswith("7"):
        f = B2.angular(c)
        return f, f["B"], f["r_s_min"], f["series"]
    if c.startswith("N"):
        f = B2.cylindrical(c)
        return f, f["B"], f["r_s_min"], f["series"]
    if c.startswith("3"):
        f = B2.tapered(c)
        return f, f["T"], f["r1s_min"], c[2]
    raise NotInTable(f"ložisko {code}: 60xx-64xx, 12xx/13xx/22xx/23xx(K), 72xx/73xx, 7602xx, NU/NJ/NUP/N, "
                     "222xx/223xx, 302xx-323xx; axiální válečková: thrust_bearing()")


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


def bearing_life(code, P, rpm):
    """Životnost ložiska (rating life L10h, ISO 281): hours that 90 % of such bearings reach at the equivalent load P [N] and rpm.
    L10 = (C / P)^3 in millions of turns, for ball bearings 60-64 only (the tables give C for no others). C is the book's (2003):
    a bearing bought today carries more (6308: 31 kN there, 50.9 kN at JTEKT), so the result is on the safe side. Assumes a steady load, clean
    lubrication, the right fit and temperature below 120 °C. A radial load alone: P = Fr; with an axial load P = X Fr + Y Fa from the
    maker's catalogue. `static_safety` = C0 / P. -> R(L10, L10h, C, C0, static_safety)"""
    b = bearing(code)
    if "C" not in b:
        raise NotInTable(f"ložisko {code}: tabulka nemá únosnost C; vezmi ji z katalogu výrobce")
    if P <= 0 or rpm <= 0:
        raise ValueError("P [N] and rpm must be positive")
    L10 = (b.C / P) ** 3
    return R(code=b.code, P=P, rpm=rpm, C=b.C, C0=b.C0, L10=round(L10, 2), L10h=round(L10 * 1e6 / (60 * rpm)),
             static_safety=round(b.C0 / P, 2), src=b.src + "; L10 ISO 281")


def bearing_for(d, P, rpm, hours):
    """Volba ložiska podle zatížení a životnosti: ball bearings 60 / 62 / 63 / 64 with bore d that reach `hours` at P [N] and rpm,
    the smallest outer diameter first (list of bearing_life results with D and B); [] when none does."""
    out = []
    for code, row in _B.BALL.items():
        if row[0] == d:
            r = bearing_life(code, P, rpm)
            if r.L10h >= hours and r.static_safety >= 1:
                out.append(R(r, D=row[1], B=row[2]))
    return sorted(out, key=lambda r: (r.D, r.B))


def key_pressure(d, T, L, std=None):
    """Tlak na bocích pera (pressure on the flanks of a parallel key): torque T [Nm] on shaft d by a key of length L (rounded ends:
    only L - b carries). p_hub and p_shaft [MPa] = 2 T / (d * height in that part * (L - b)). Compare them with what the softer
    material may carry; that value is not in these tables. A steady torque, one key, no shock factor."""
    k = key(d, std=std)
    if L <= k.b:
        raise ValueError(f"key {k.b}x{k.h}: a length of {L} has no straight flank")
    f = 2000.0 * T / d
    return R(d=d, T=T, L=L, b=k.b, h=k.h, p_hub=round(f / ((k.h - k.t) * (L - k.b)), 1), p_shaft=round(f / (k.t * (L - k.b)), 1),
             designation=k.designation, src=k.src)


def thrust_bearing(code):
    """Axial cylindrical roller bearing 811xx / 812xx: d, D, H; shaft washer OD d1s_max, housing washer bore D1s_min.
    Housing must clear the shaft washer (> d1s_max) and the shaft must clear the housing washer (< D1s_min)."""
    from .full import bearings2 as B2
    return R(B2.thrust(code))


def shaft_seal(d, D=None):
    """Hřídelový těsnicí kroužek (ČSN 02 9401): returns d, D (housing bore), b (width), options [(D, b)]."""
    from .full import seals as SE
    return R(SE.shaft_seal(d, D))


def flat_ring(d, d1=None, lens=False):
    """Plochý (ČSN 02 9310) / čočkovitý (02 9311) těsnicí kroužek pod zátku nebo šroubení: d, d1, t."""
    from .full import seals as SE
    return R(SE.flat_ring(d, d1, lens))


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
          'nut' (counterbore for nut + washer), 'csk' (90° countersink for a socket head ISO 10642), 'csk_slot' (slotted,
          cross and Torx heads ISO 2009 / 7046 / 14581), None (plain hole).
    Returns hole_d, and for counterbores cb_d / cb_depth, for countersinks csk_d / angle."""
    from .full import bolting as BO, fasteners as FA
    hole = BO.clearance(size, series)
    r = R(d=hole["d"], hole_d=hole["D"], series=series, head=head)
    if head in ("socket", "socket_washer"):
        c = BO.cb_socket(size)
        depth = c["t3_min"] if head == "socket_washer" else (c["t2_min"] or c["t1_min"])
        k = FA.socket_screw(size)["k"] if head == "socket" else 0.0
        if depth is None or depth < k:   # row without t2 (M3: only t1 for low heads): sink the ISO 4762 head + 0.4
            depth = round(k + 0.4, 1)
        r.update(cb_d=c["D1"], cb_depth=depth, relief_d=c["d2_max"], src=c["src"])
    elif head in ("hex", "nut"):
        c = BO.cb_hex(size)
        r.update(cb_d=c["D1"], cb_depth=c["t1_min"] if head == "hex" else c["t2_min"],
                 cb_depth_max=None if head == "hex" else c["t2_max"], relief_d=c["d2_max"], src=c["src"])
    elif head in ("csk", "csk_slot"):
        c = BO.csk(size)
        dk = FA.csk_screw(size)["dk"] if r.d in FA.CSK else 0
        from ..std import ISO10642
        if head == "csk" and f"M{r.d:g}" in ISO10642:      # the socket head is wider than the slotted one the book sinks
            dk = round(ISO10642[f"M{r.d:g}"][0] + 0.4, 2)
        r.update(csk_d=max(c["D1"], dk), angle=90, lip=c["t1"], src=c["src"])
    elif head is not None:
        raise ValueError("head: socket, socket_washer, hex, nut, csk, csk_slot, None")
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
    """Screw dimensions: 'socket' ISO 4762, 'hex' ISO 4014/4017, 'csk' ISO 2009, 'cheese' ISO 1207,
    'small' ČSN 02 1130, 'pan' ČSN 02 1146. With length: + standard length check and thread length b."""
    from .full import fasteners as FA, fasteners2 as F2
    fn = {"socket": FA.socket_screw, "csk": FA.csk_screw, "cheese": F2.cheese_head, "small": F2.small_cyl_head,
          "pan": F2.pan_head}.get(kind)
    if kind == "hex":
        out = R(FA.hex_screw(size, length))
    elif fn:
        out = R(fn(size))
    else:
        raise ValueError("kind: socket, hex, csk, cheese, small, pan")
    if length is not None:
        if length not in F2.SCREW_LENGTHS:
            raise NotInTable(f"délka {length} není v řadě ČSN ISO 888; nejbližší kratší {F2.screw_length(length)}")
        out.update(l=length, b_general=F2.thread_length(out.d, length))
    return out


def screw_length(wanted):
    """Largest standard screw length <= wanted (ČSN ISO 888, avoided lengths skipped)."""
    from .full import fasteners2 as F2
    return F2.screw_length(wanted)


def nut(size, kind="normal"):
    """'normal' ISO 4032 (m1), 'type2' ISO 4033, 'thin' ISO 4035, 'castle' ČSN 02 1411 (+ cotter), 'lock' ISO 7040."""
    from .full import fasteners as FA, fasteners2 as F2
    if kind == "castle":
        return R(F2.castle_nut(size))
    if kind == "lock":
        return R(F2.lock_nut(size))
    return R(FA.nut(size, kind))


def stud(size, material="steel", length=None):
    """Stud ČSN 02 1174/1176/1178: e = screw-in end (by material), b = nut-end thread."""
    from .full import fasteners2 as F2
    return R(F2.stud(size, material, length))


def tab_washer(size):
    """Pojistná podložka s nosem ČSN 02 1753 + hole for its nose in the part (nose_hole_d / depth)."""
    from .full import fasteners2 as F2
    return R(F2.tab_washer(size))


def metric_thread(d, P=None):
    """Metric thread diameters d2 / d1 / d3 (ČSN 01 4013); P None = coarse."""
    from .full import threads2 as T2
    return R(T2.metric(d, P))


def pipe_thread(size):
    """Pipe thread G (ISO 228-1): '1/2' -> d, d1, P."""
    from .full import threads2 as T2
    return R(T2.pipe_g(size))


def tr_thread(d, P=None):
    """Trapezoidal thread Tr d x P (ČSN 01 4050): d3 screw core, D1 nut bore, D4 nut major; P None = preferred."""
    from .full import threads2 as T2
    return R(T2.trapezoidal(d, P))


def washer(size):
    """Plochá podložka (plain washer) for a thread size: hole, outside diameter, thickness."""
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


def pin2(d, kind="hardened"):
    """More pins: 'hardened' ISO 8734, 'taper' ISO 2339 (1:50), 'grooved' ISO 8740 / 'grooved8744' / 'grooved8745'."""
    from .full import pins2 as P2
    if kind == "hardened":
        return R(P2.hardened_pin(d))
    if kind == "taper":
        return R(P2.taper_pin(d))
    if kind.startswith("grooved"):
        return R(P2.grooved_pin(d, kind[7:] or "8740"))
    raise ValueError("kind: hardened, taper, grooved, grooved8744, grooved8745")


def e_clip(shaft_d):
    """Třmenový pojistný kroužek ČSN 02 2929 for a shaft: groove_d, groove_w, edge_min, s, d_out."""
    from .full import pins2 as P2
    return R(P2.e_clip(shaft_d))


def rivet(d, kind="round"):
    """Rivet: 'round' ČSN 02 2301, 'csk' ČSN 02 2311, 'tube' ČSN 02 2380; hole_d to drill in the parts."""
    from .full import pins2 as P2
    return R(P2.rivet(d, kind))


def feather_key(d, screws=2):
    """Pero výměnné ČSN 02 2570/2575 (held by screws in the keyseat): b, h, t, t1, holes, screw."""
    from .full import pins2 as P2
    return R(P2.feather_key(d, screws))


def cotter(for_d=None, d0=None, kind="clevis"):
    """Cotter pin ISO 1234: by its own size d0, or the right size for a clevis pin / bolt of diameter for_d."""
    from .full import pins as PI
    return R(PI.cotter(d0 if d0 is not None else PI.cotter_for(for_d, kind)))


def spring_washer(size, section="square"):
    """Pružná podložka, pérová (spring lock washer) for a thread size: diameters and section."""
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


def narrow_vbelt(section):
    """Úzký klínový řemen SPZ/SPA/SPB/SPC (lp, l0, h) + which classic pulley groove it runs in."""
    from .full import drives2 as D2
    return R(D2.narrow_vbelt(section))


def timing_pulley(kind, z, width=None):
    """Synchronní řemenice MXL/XXL/XL/L/H/XH/XXH with z teeth: dw, da (outer), groove; belt widths/height."""
    from .full import drives2 as D2
    return R(D2.timing_pulley(kind, z, width))


def timing_center_distance(kind, z1, z2, Lw):
    """Osová vzdálenost řemenic (centre distance) of two timing pulleys z1, z2 for a toothed belt of length Lw."""
    from .full import drives2 as D2
    return D2.timing_center_distance(kind, z1, z2, Lw)


def rope_sheave(rope_d):
    """Groove of a rope sheave for steel rope d (ČSN 27 1820): r, a, b, c, e, r1-r3."""
    from .full import drives2 as D2
    return R(D2.rope_sheave(rope_d))


def rope_drum(rope_d):
    """Rope drum groove for rope d: r, a (depth), pitch t, r1."""
    from .full import drives2 as D2
    return R(D2.rope_drum(rope_d))


def chain(code):
    """Roller chain ČSN 02 3311 ('08B', '10B' ...)."""
    from .full import drives as DR
    return R(DR.chain(code))


def sprocket(code, z, strands=1):
    """Sprocket for chain `code` with z teeth (book formulas): d pitch, da tip range, df root, bf1 tooth width."""
    from .full import drives as DR
    return R(DR.sprocket(code, z, strands))


# ------------------------------------------------------------------ gears, springs
def gear(m, z, x=0.0, beta=0.0):
    """Cylindrical gear (normal module m, z teeth, shift x, helix beta deg): d, da, df, db, h. Module must be standard."""
    from .full import gears as GE
    return R(GE.spur(m, z, x, beta))


def gear_pair(m, z1, z2, x1=0.0, x2=0.0, beta=0.0):
    """Gear pair: centre distance aw (= a without shift) and both gears (da shortened by dy when shifted)."""
    from .full import gears as GE
    out = R(GE.spur_pair(m, z1, z2, x1, x2, beta))
    out["gear1"], out["gear2"] = R(out["gear1"]), R(out["gear2"])
    return out


def bevel_pair(m, z1, z2, b=None, sigma=90.0):
    """Straight bevel pair (outer module m): cone angles delta1/2, de1/2, dae1/2, Re, b_max = Re/3."""
    from .full import gears as GE
    return R(GE.bevel_pair(m, z1, z2, b, sigma))


def worm_pair(m, u=None, z1=None, z2=None, q=None, x=0.0):
    """Worm drive (axial module m): pick u from the book table or give z1, z2, q. d1, da1, d2, da2, dae2, a, b1, b2."""
    from .full import gears as GE
    return R(GE.worm_pair(m, u, z1, z2, q, x))


def disc_spring(D, d=None, t=None):
    """Talířová pružina ČSN 02 6063: D, d, t, H free height, s_max = H - t."""
    from .full import springs as SP
    return R(SP.disc(D, d, t))


def helical_spring(wire_d, D_out, n_active, L0=None, kind="compression"):
    """Helical spring envelope for the model: D_in, D, solid length Lc (practice rule, flagged). To find, judge, draw and move a spring: cadtools.spring."""
    from .full import springs as SP
    return R(SP.helical(wire_d, D_out, n_active, L0, kind))


# ------------------------------------------------------------------ profiles and stock
def profile(code):
    """Steel section by designation: 'L 50x5', 'L 50x50x5', 'L 60x40x5', 'I 160', 'IPE 200', 'U 100', 'UE 120',
    'T 40', 'TR 4HR 40x40x3' / 'JEKL 40x20x2', 'TR 38x2' (round tube), 'DN 25' (threaded pipe), 'KR 20', 'PLO 40x10'.
    Returns the section dimensions + A [mm2] + kg_m."""
    import re
    from .full import profiles as PR
    s = str(code).upper().replace(",", ".").replace("Ø", "").replace("×", "X").strip()
    nums = [float(x) for x in re.findall(r"[\d.]+", s)]
    nums = [int(x) if x == int(x) else x for x in nums]
    if s.startswith("L"):
        if len(nums) == 2:
            return R(PR.angle(nums[0], None, nums[1]))
        return R(PR.angle(nums[0], nums[1], nums[2]))
    for k in ("IPE", "UE", "I", "U", "T"):
        if s.startswith(k) and not s.startswith("TR"):
            return R(PR.beam(k, nums[0]))
    if "4HR" in s or s.startswith(("JEKL", "OBD")):
        nums = [n for n in nums if n != 4] if "4HR" in s else nums
        if len(nums) == 2:
            return R(PR.hollow(nums[0], None, nums[1]))
        return R(PR.hollow(*nums[:3]))
    if s.startswith("DN"):
        return R(PR.pipe(nums[0]))
    if s.startswith("TR"):
        return R(PR.tube(nums[0], nums[1]))
    if s.startswith("KR"):
        return R(PR.bar_round(nums[0]))
    if s.startswith("PLO"):
        return R(PR.bar_flat(nums[0], nums[1]))
    raise ValueError(f"profil {code!r}: L, I, IPE, U, UE, T, JEKL/TR 4HR, TR, DN, KR, PLO")


def sheet(t):
    """Nearest standard steel sheet thickness >= t (ČSN 42 5301 / 42 5310)."""
    from .full import profiles as PR
    return PR.sheet_thickness(t)


def profile_section(code):
    """Closed 2D section (cq.Workplane on XY, centred on the web / tube axis, outer bounding box at nominal size).
    Fillets R are drawn for hollow sections; for rolled sections the root radii are kept, flange slopes are
    flattened to the nominal flange thickness (below 0.1 mm resolution at the web, envelope unchanged)."""
    cq = _cq()
    p = profile(code)
    wp = cq.Workplane("XY")
    k = p.get("kind")
    if k == "hollow":
        outer = wp.rect(p.b, p.a)
        sec = outer.extrude(1)
        if p.R_out > 0:
            sec = sec.edges("|Z").fillet(min(p.R_out, p.b / 2 - 0.01))
        inner = wp.rect(p.b - 2 * p.t, p.a - 2 * p.t).extrude(1)
        if p.R_in > 0:
            inner = inner.edges("|Z").fillet(min(p.R_in, (p.b - 2 * p.t) / 2 - 0.01))
        return sec.cut(inner)
    if "D" in p and "t" in p and "dn" in p or (k in ("welded", "seamless")):
        return wp.circle(p.D / 2).circle(p.D / 2 - p.t).extrude(1)
    if k == "L":
        a, b, t = p.a, p.b, p.t
        pts = [(0, 0), (b, 0), (b, t), (t, t), (t, a), (0, a)]
        sec = wp.polyline(pts).close().extrude(1)
        try:
            sec = sec.edges("|Z").edges(cq.selectors.NearestToPointSelector((t, t, 0.5))).fillet(p.R)
        except Exception:  # noqa: BLE001
            pass
        return sec
    if k in ("I", "IPE"):
        h, b, tw, tf = p.h, p.b, p.t_web, p.t_flange
        pts = [(-b / 2, -h / 2), (b / 2, -h / 2), (b / 2, -h / 2 + tf), (tw / 2, -h / 2 + tf), (tw / 2, h / 2 - tf),
               (b / 2, h / 2 - tf), (b / 2, h / 2), (-b / 2, h / 2), (-b / 2, h / 2 - tf), (-tw / 2, h / 2 - tf),
               (-tw / 2, -h / 2 + tf), (-b / 2, -h / 2 + tf)]
        return _root_fillets(wp.polyline(pts).close().extrude(1), p.R,
                             [(sx * tw / 2, sy * (h / 2 - tf)) for sx in (-1, 1) for sy in (-1, 1)])
    if k in ("U", "UE"):
        h, b, tw, tf = p.h, p.b, p.t_web, p.t_flange
        pts = [(0, -h / 2), (b, -h / 2), (b, -h / 2 + tf), (tw, -h / 2 + tf), (tw, h / 2 - tf), (b, h / 2 - tf),
               (b, h / 2), (0, h / 2)]
        return _root_fillets(wp.polyline(pts).close().extrude(1), p.R, [(tw, -h / 2 + tf), (tw, h / 2 - tf)])
    if k == "T":
        h, b, t = p.h, p.b, p.t_web
        pts = [(-b / 2, h), (b / 2, h), (b / 2, h - t), (t / 2, h - t), (t / 2, 0), (-t / 2, 0), (-t / 2, h - t),
               (-b / 2, h - t)]
        return wp.polyline(pts).close().extrude(1)
    if "b" in p and "h" in p:
        return wp.rect(p.b, p.h).extrude(1)
    if "D" in p:
        return wp.circle(p.D / 2).extrude(1)
    raise ValueError(f"profil {code}: řez neumím")


def _root_fillets(sec, R, pts):
    """Fillet the inner (web-flange) corners at the given XY points; skipped if the kernel refuses."""
    cq = _cq()
    for x, y in pts:
        try:
            sec = sec.edges("|Z").edges(cq.selectors.NearestToPointSelector((x, y, 0.5))).fillet(R * 0.999)
        except Exception:  # noqa: BLE001
            pass
    return sec


def profile_bar(code, length):
    """Straight bar of the section along +Z, length [mm]."""
    sec = profile_section(code)
    face = sec.faces("<Z").val()
    import cadquery as cq
    return cq.Workplane("XY").add(cq.Solid.extrudeLinear(face, cq.Vector(0, 0, length)))


# ------------------------------------------------------------------ shaft ends, centres, gaps
def shaft_end(d):
    """Konec hřídele (cylindrical shaft end) of diameter d: standard lengths, long and short."""
    return R(_S.shaft_end(d))


def center_hole(shaft_d, kind="A"):
    """Středicí důlek (centre hole for the lathe) for a shaft of this diameter, form A, B or R."""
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


def circlip_groove_cutter(d, z0, bore=False, std=None):
    """Groove for a circlip on shaft/bore d starting at z0 (groove from z0 to z0+groove_w). `std` as in circlip():
    pass the standard of the ring that goes into it ("DIN" for part("DIN 471 d"))."""
    g = circlip(d, bore, std)
    if bore:
        return ring_cutter(d / 2 - 0.01, g.groove_d / 2, z0, g.groove_w)
    return ring_cutter(g.groove_d / 2, d / 2 + 1, z0, g.groove_w)


def cut_circlip_groove(shape, d, z0, bore=False, std=None):
    """Drážka pro pojistný kroužek vyříznutá do hřídele nebo díry (groove cut into a shaft / bore about Z)."""
    return shape.cut(circlip_groove_cutter(d, z0, bore, std))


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
