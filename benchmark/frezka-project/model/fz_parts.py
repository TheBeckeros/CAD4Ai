"""Custom purchased / machined parts of the frezka benchmark, each in its own local frame.

Linear guide HGR20 / HGH20CA, ball screw SFU1605 with nut housing, BK12 / BF12 style supports,
jaw coupling, NEMA23 closed-loop stepper, slot nuts, aluminium extrusions, 2.2 kW spindle,
energy chain link, inductive sensor. Dimensions after typical catalogue values (unverified).
"""
import math

import cadquery as cq

from fz_common import (box, cyl, cut_all, hole_tools, prism, revolve_z, tslot_tool, wp, v, TAP, CLR, CB)

# ================================================================ linear guide HGR20 / HGH20CA
RAIL_W, RAIL_H, RAIL_P, RAIL_E = 20.0, 17.5, 60.0, 20.0
BLK_H, BLK_H1, BLK_W, BLK_L, BLK_L1, BLK_B, BLK_C = 30.0, 4.6, 44.0, 77.5, 50.5, 32.0, 36.0


def rail_profile():
    h = RAIL_W / 2
    half = [(h, 0), (h, 8.5), (h - 1.6, 10.1), (h - 1.6, 12.3), (h, 13.9), (h, 16.5), (h - 1.0, RAIL_H)]
    return half + [(-x, z) for x, z in reversed(half)]


def rail(L):
    """HGR20 rail along local +X from 0 to L, bottom at Z=0; counterbored M5 holes every 60 mm."""
    body = prism(rail_profile(), (0, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), L)
    xs = rail_holes(L)
    tools = hole_tools([(x, 0, RAIL_H) for x in xs], 6.0, RAIL_H, (0, 0, -1), cb_d=9.5, cb_h=8.5)
    return cut_all(wp(body), tools)


def rail_holes(L):
    n = int((L - 2 * RAIL_E) // RAIL_P) + 1
    e = (L - (n - 1) * RAIL_P) / 2
    return [e + i * RAIL_P for i in range(n)]


def _blk_section(w, z0, z1, chan_w, chan_z):
    return [(-w, z0), (-chan_w, z0), (-chan_w, chan_z), (chan_w, chan_z), (chan_w, z0), (w, z0),
            (w, z1 - 1.0), (w - 1.0, z1), (-w + 1.0, z1), (-w, z1 - 1.0)]


def block_body():
    """HGH20CA body: centred on X=0, rail bottom at Z=0. Four M5 holes on top, M3 holes on the ends."""
    sec = _blk_section(BLK_W / 2, BLK_H1, BLK_H, RAIL_W / 2 + 0.6, RAIL_H + 0.5)
    b = wp(prism(sec, (-BLK_L1 / 2, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), BLK_L1))
    t = hole_tools([(sx * BLK_C / 2, sy * BLK_B / 2, BLK_H) for sx in (-1, 1) for sy in (-1, 1)],
                   TAP["M5"], 11.0, (0, 0, -1))
    for sx in (-1, 1):  # M3 holes for the end-cap screws, drilled inwards from each end
        t += hole_tools([(sx * BLK_L1 / 2, sy * 15.0, 23.0) for sy in (-1, 1)], TAP["M3"], 7.0, (-sx, 0, 0))
    t.append(box(-BLK_L1 / 2 - 1, BLK_L1 / 2 + 1, BLK_W / 2 - 0.8, BLK_W / 2 + 1, 12.0, 14.0).val())
    t.append(box(-BLK_L1 / 2 - 1, BLK_L1 / 2 + 1, -BLK_W / 2 - 1, -BLK_W / 2 + 0.8, 12.0, 14.0).val())
    return cut_all(b, t)


def block_cap():
    """Plastic end cap (recirculation), 10 mm, on the +X end; mirrored by rotation for the other end."""
    x0 = BLK_L1 / 2
    sec = _blk_section(BLK_W / 2 - 1.0, BLK_H1 + 1.0, BLK_H - 1.0, RAIL_W / 2 + 0.3, RAIL_H + 0.3)
    b = wp(prism(sec, (x0, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), 10.0))
    t = hole_tools([(x0 + 10, sy * 15.0, 23.0) for sy in (-1, 1)], CLR["M3"], 10.0, (-1, 0, 0))
    t += hole_tools([(x0 + 10, 0, 23.5)], 5.0, 8.0, (-1, 0, 0))     # grease nipple M6 tap
    return cut_all(b, t)


def block_seal():
    """End seal (rubber lip on a steel plate), 3.5 mm."""
    x0 = BLK_L1 / 2 + 10.0
    sec = _blk_section(BLK_W / 2 - 1.5, BLK_H1 + 1.5, BLK_H - 1.5, RAIL_W / 2 + 0.15, RAIL_H + 0.15)
    b = wp(prism(sec, (x0, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), 3.5))
    t = hole_tools([(x0 + 3.5, sy * 15.0, 23.0) for sy in (-1, 1)], CLR["M3"], 3.5, (-1, 0, 0))
    t += hole_tools([(x0 + 3.5, 0, 23.5)], 7.0, 3.5, (-1, 0, 0))
    return cut_all(b, t)


def grease_nipple():
    """DIN 71412 A M6 grease nipple, local axis +Z, thread end at Z=0 going -Z (6 mm)."""
    prof = [(0, -6.0), (3.0, -6.0), (3.0, 0.5), (2.2, 0.5), (2.2, 6.0)]
    prof += [(3.25 * math.sin(math.radians(a)), 8.6 - 3.25 * math.cos(math.radians(a))) for a in range(40, 181, 20)]
    hexb = cq.Workplane("XY").polygon(6, 7.0 / math.cos(math.pi / 6)).extrude(4.0)
    return hexb.union(wp(revolve_z(prof + [(0, 11.85)])))


# ================================================================ ball screw SFU1605
def ball_screw(L, d=16.0, fixed_len=60.0, drive_len=23.0):
    """Ball screw along local +Z from 0 (floating end) to L (drive end). Thread zone not modelled.
    Floating end: Ø11 x 1.5, DIN 471 groove Ø11.5 x 1.1, Ø12 bearing seat to Z=12.
    Fixed end: Ø12 seat + M12x1 zone (fixed_len - drive_len), Ø10 drive end (drive_len)."""
    r = d / 2
    pts = [(0, 0), (5.5, 0), (5.5, 1.5), (5.75, 1.5), (5.75, 2.6), (6.0, 2.6),
           (6.0, 12.0), (r - 0.5, 12.0), (r, 12.5),
           (r, L - fixed_len - 0.5), (r - 0.5, L - fixed_len), (6.0, L - fixed_len),
           (6.0, L - drive_len), (5.0, L - drive_len), (5.0, L - 0.5), (4.5, L), (0, L)]
    return wp(revolve_z(pts))


def ball_nut():
    """SFU1605 nut: flange Z -10..0 (Ø48, flats 40, 6x Ø5.5 on PCD 38), body Ø28 Z 0..32. Bore 16.4."""
    fl = cq.Workplane("XY").circle(24).extrude(10).translate((0, 0, -10))
    fl = fl.cut(box(-30, 30, 20, 30, -11, 1)).cut(box(-30, 30, -30, -20, -11, 1))
    body = cq.Workplane("XY").circle(14).extrude(32)
    n = fl.union(body)
    t = [cyl(8.2, 50, (0, 0, -12))]
    t += hole_tools([(19 * math.cos(math.radians(a)), 19 * math.sin(math.radians(a)), 0)
                     for a in (0, 60, 120, 180, 240, 300)], 5.5, 10.0, (0, 0, -1))
    t.append(cyl(2.0, 6, (0, 14 - 3, 16), (0, 1, 0)))  # lube hole
    return cut_all(n, t)


def nut_wiper():
    return wp(cyl(13, 2.0)).cut(wp(cyl(8.15, 3.0, (0, 0, -0.5))))


# housing DSG16H: axis local +Z, nut flange on the face Z=0, top (mounting) face at local Y=+HS_TOP
HS_W, HS_L, HS_TOP, HS_BOT = 52.0, 40.0, 25.0, 23.0


def nut_housing():
    b = box(-HS_W / 2, HS_W / 2, -HS_BOT, HS_TOP, 0, HS_L)
    b = b.edges("|Z").chamfer(1.0)
    t = [cyl(14.2, HS_L + 2, (0, 0, -1))]
    t += hole_tools([(19 * math.cos(math.radians(a)), 19 * math.sin(math.radians(a)), 0)
                     for a in (0, 60, 120, 180, 240, 300)], TAP["M5"], 12.0, (0, 0, 1))
    t += hole_tools([(sx * 18.0, HS_TOP, z) for sx in (-1, 1) for z in (10.0, 30.0)], TAP["M6"], 14.0, (0, -1, 0))
    return cut_all(b, t)


# ================================================================ supports BK12 / BF12
SUP_W = 60.0


def support(kind, h_base, h_top, thick):
    """Ball screw support block, axis local +Z, front face Z=0, back face Z=thick, base face at Y=-h_base.
    BK (fixed): bore for 2x 7201 B (Ø32) from Z=2, lip Ø26 at Z 0..2. BF (floating): Ø28 seat for 6001."""
    b = box(-SUP_W / 2, SUP_W / 2, -h_base, h_top, 0, thick)
    b = b.edges("|Z").chamfer(1.5)
    if kind == "BK":
        t = [cyl(13.0, 3.0, (0, 0, -0.5)), cyl(16.0, thick, (0, 0, 2.0))]
    else:
        t = [cyl(12.5, thick + 1, (0, 0, -0.5)), cyl(14.0, 8.0, (0, 0, (thick - 8) / 2))]
    # base mounting: 2x M5 counterbored from the top face down to the base
    t += hole_tools([(sx * 23.0, h_top, thick / 2) for sx in (-1, 1)], CLR["M5"], h_top + h_base,
                    (0, -1, 0), cb_d=9.5, cb_h=5.5)
    # wall mounting: 2x M5 axial through holes
    t += hole_tools([(sx * 23.0, -h_base + 9.0, thick) for sx in (-1, 1)], CLR["M5"], thick, (0, 0, -1))
    if kind == "BK":  # cover screws M3 on the back face
        t += hole_tools([(18.5 * math.cos(math.radians(a)), 18.5 * math.sin(math.radians(a)), thick)
                         for a in (45, 135, 225, 315)], TAP["M3"], 7.0, (0, 0, -1))
    return cut_all(b, t)


def bk_cover():
    """BK lock cover Ø44 x 5 with Ø32 x 3 spigot (presses the outer rings), bore Ø17."""
    c = wp(cyl(22.0, 5.0)).union(wp(cyl(15.9, 3.0, (0, 0, -3.0))))
    t = [cyl(8.5, 10, (0, 0, -4))]
    t += hole_tools([(18.5 * math.cos(math.radians(a)), 18.5 * math.sin(math.radians(a)), 5.0)
                     for a in (45, 135, 225, 315)], CLR["M3"], 5.0, (0, 0, -1), cb_d=6.5, cb_h=3.4)
    return cut_all(c, t)


def spacer_sleeve(L, ro=8.0, ri=6.05):
    return wp(cyl(ro, L)).cut(wp(cyl(ri, L + 2, (0, 0, -1))))


# ================================================================ jaw coupling D25 L30
def coupling_hub(bore, jaw_angles):
    """Hub Ø25 x 12 + three jaws (40°) Z 12..18. Radial M4 set screw hole."""
    hub = wp(cyl(12.5, 12.0))
    for a in jaw_angles:
        s = cq.Workplane("XY").add(_sector(6.4, 12.5, a - 20, a + 20, 12.0, 6.0))
        hub = hub.union(s)
    t = [cyl(bore / 2, 40, (0, 0, -1))]
    t += hole_tools([(0, 12.5, 6.0)], TAP["M4"], 7.0, (0, -1, 0))
    return cut_all(hub, t)


def _sector(r0, r1, a0, a1, z0, h):
    n = 8
    pts = [(r1 * math.cos(math.radians(a0 + (a1 - a0) * i / n)), r1 * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
           for i in range(n + 1)]
    pts += [(r0 * math.cos(math.radians(a1 - (a1 - a0) * i / n)), r0 * math.sin(math.radians(a1 - (a1 - a0) * i / n)))
            for i in range(n + 1)]
    return prism(pts, (0, 0, z0), (1, 0, 0), (0, 1, 0), (0, 0, 1), h)


def coupling_spider():
    """Polyurethane spider: core ring Ø11..12.6 + 6 arms (19°) in the jaw gaps, Z 12..18."""
    core = wp(cyl(6.3, 6.0, (0, 0, 12.0))).cut(wp(cyl(5.5, 8, (0, 0, 11))))
    for a in (30, 90, 150, 210, 270, 330):
        core = core.union(cq.Workplane("XY").add(_sector(6.0, 12.3, a - 9.2, a + 9.2, 12.0, 6.0)))
    return core


# ================================================================ NEMA23 closed-loop stepper
def motor_parts(body_len=76.0, enc_len=22.0, shaft_d=8.0):
    """NEMA23 closed loop: flange face at Z=0, shaft +Z (8 mm, flat), body -Z.
    Returns dict of solids: front (flange + front bell), stack, rear, encoder, plug, shaft."""
    s = 56.4

    def octa(size, cut):
        h = size / 2
        c = cut
        return [(-h + c, -h), (h - c, -h), (h, -h + c), (h, h - c), (h - c, h), (-h + c, h), (-h, h - c), (-h, -h + c)]

    fl = wp(prism(octa(s, 4.0), (0, 0, -6.4), (1, 0, 0), (0, 1, 0), (0, 0, 1), 6.4))
    fl = fl.union(wp(cyl(19.05, 1.6)))
    bell = wp(prism(octa(s, 17.0), (0, 0, -16.0), (1, 0, 0), (0, 1, 0), (0, 0, 1), 9.6))
    front = fl.union(bell)
    front = cut_all(front, hole_tools([(sx * 23.57, sy * 23.57, 0) for sx in (-1, 1) for sy in (-1, 1)],
                                      5.1, 6.4, (0, 0, -1)) + [cyl(5.0, 30, (0, 0, -20))])
    stack = wp(prism(octa(s - 0.6, 17.0), (0, 0, -body_len + 10.0), (1, 0, 0), (0, 1, 0), (0, 0, 1), body_len - 26.0))
    rear = wp(prism(octa(s, 17.0), (0, 0, -body_len), (1, 0, 0), (0, 1, 0), (0, 0, 1), 10.0))
    enc = box(-26, 26, -26, 26, -body_len - enc_len, -body_len).edges("|Z").fillet(6.0)
    plug = box(-12, 12, 26, 38, -body_len - enc_len + 3, -body_len - 3)
    flat = box(shaft_d / 2 - 0.5, 10, -10, 10, 6.0, 30)
    shaft = wp(cyl(shaft_d / 2, 21.0 + 16.0, (0, 0, -16.0))).cut(flat)
    return {"front": front, "stack": stack, "rear": rear, "encoder": enc, "plug": plug, "shaft": shaft}


MOUNT_SCREWS = [(27.0, 0.0), (-27.0, 0.0), (0.0, 27.0), (0.0, -27.0)]


def motor_mount(L=40.0, shaft_side_d=40.0):
    """Motor bracket block 70 x 70 x L: motor flange on Z=L face (4 M5 tapped, pilot Ø38.2 x 2),
    the support / plate on Z=0 face (4x M6 counterbored from inside). Windows on ±X for the coupling."""
    b = box(-35, 35, -35, 35, 0, L).edges("|Z").chamfer(2.0)
    t = [cyl(shaft_side_d / 2, L + 2, (0, 0, -1)), cyl(19.1, 2.0, (0, 0, L - 2.0))]
    t.append(box(-40, 40, -17, 17, 8, L - 8).val())  # access windows through ±X
    t += hole_tools([(sx * 23.57, sy * 23.57, L) for sx in (-1, 1) for sy in (-1, 1)], TAP["M5"], 12.0, (0, 0, -1))
    t += hole_tools([(x, y, 8.0) for x, y in MOUNT_SCREWS], CLR["M6"], 8.0, (0, 0, -1))
    t += hole_tools([(0, sy * 27.0, L) for sy in (-1, 1)], 11.0, L - 8.0, (0, 0, -1))
    return cut_all(b, t)


# ================================================================ slot nut 8 (for the T-slots)
def slot_nut(thread="M6"):
    """Slot nut for slot 8: 14 x 16 x 5 body + 7.8 x 4 tenon on top (+Z), tapped hole."""
    b = box(-7, 7, -8, 8, 0, 5).edges("|Y").chamfer(1.0)
    b = b.union(box(-3.9, 3.9, -8, 8, 5, 9).edges("|Y and >Z").chamfer(0.5))
    return cut_all(b, [cyl(TAP[thread] / 2, 12, (0, 0, -1))])


# ================================================================ extrusions
def beam_profile_solid(L, slots_left=True):
    """Frame side beam 80 x 160 along local +X (0..L), section Y ±40, Z 0..160. Cavity, T-slots on both
    side faces (Z 55 / 120), core holes Ø6.8 (M8) at Y ±25, Z 15 / 145 through the length."""
    o = [(-40, 0), (40, 0), (40, 160), (-40, 160)]
    body = prism([(y - 0, z) for y, z in o], (0, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), L)
    cav = prism([(-20, 34), (-16, 30), (16, 30), (20, 34), (20, 126), (16, 130), (-16, 130), (-20, 126)],
                (-1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), L + 2)
    t = [cav]
    for side in (-1, 1):
        for z in (55.0, 120.0):
            t.append(tslot_tool((1, 0, 0), L + 2, (-1, side * 40.0, z), (0, -side, 0), (0, 0, 1)))
    for y in (-25.0, 25.0):
        for z in (15.0, 145.0):
            t.append(cyl(3.4, L + 2, (-1, y, z), (1, 0, 0)))
    return cut_all(wp(body), t)


def cross_support_solid(L):
    """Table support 40 x 80 along local +Y (0..L), section X ±20, Z 0..80: T-slot top, side slots Z 20 / 60."""
    body = prism([(-20, 0), (20, 0), (20, 80), (-20, 80)], (0, 0, 0), (1, 0, 0), (0, 0, 1), (0, 1, 0), L)
    t = [tslot_tool((0, 1, 0), L + 2, (0, -1, 80.0), (0, 0, -1), (1, 0, 0))]
    for side in (-1, 1):
        for z in (20.0, 60.0):
            t.append(tslot_tool((0, 1, 0), L + 2, (side * 20.0, -1, z), (-side, 0, 0), (0, 0, 1)))
    t.append(cyl(3.4, L + 2, (0, -1, 40.0), (0, 1, 0)))
    return cut_all(wp(body), t)


def table_bar_solid(L, W=100.0, H=25.0):
    """T-slot table bar along local +X (0..L), section Y ±W/2, Z 0..H: one slot, two hollows, chamfers."""
    h = W / 2
    o = [(-h, 0), (h, 0), (h, H - 1.5), (h - 1.5, H), (-h + 1.5, H), (-h, H - 1.5)]
    body = prism(o, (0, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), L)
    t = [tslot_tool((1, 0, 0), L + 2, (-1, 0, H), (0, 0, -1), (0, 1, 0))]
    for s in (-1, 1):
        a, b = sorted((s * 12.5, s * 42.5))
        t.append(prism([(a, 3.0), (b, 3.0), (b, 12.0), (a, 12.0)], (-1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), L + 2))
    return cut_all(wp(body), t)


def gantry_beam_solid(L):
    """Gantry beam 90 x 200 along local +Y (0..L), section X -45..45 (front = -X), Z 0..200.
    Front channel for the Y ball screw, cavity, back / top T-slots, core holes Ø6.8 for M8."""
    body = prism([(-45, 0), (45, 0), (45, 200), (-45, 200)], (0, 0, 0), (1, 0, 0), (0, 0, 1), (0, 1, 0), L)
    t = [prism([(-46, 68), (-8, 68), (-8, 132), (-46, 132)], (0, -1, 0), (1, 0, 0), (0, 0, 1), (0, 1, 0), L + 2)]
    t.append(prism([(6, 29), (10, 25), (24, 25), (28, 29), (28, 171), (24, 175), (10, 175), (6, 171)],
                   (0, -1, 0), (1, 0, 0), (0, 0, 1), (0, 1, 0), L + 2))
    for z in (50.0, 150.0):
        t.append(tslot_tool((0, 1, 0), L + 2, (45.0, -1, z), (-1, 0, 0), (0, 0, 1)))
    for x in (-20.0, 22.0):
        t.append(tslot_tool((0, 1, 0), L + 2, (x, -1, 200.0), (0, 0, -1), (1, 0, 0)))
    for x, z in ((-30, 12), (-30, 188), (32, 12), (32, 188), (-28, 50), (-28, 150)):
        t.append(cyl(3.4, L + 2, (x, -1, z), (0, 1, 0)))
    return cut_all(wp(body), t)


# ================================================================ spindle 2.2 kW water cooled, Ø80
SP_D, SP_BODY = 80.0, 195.0


def spindle_parts():
    """Local: axis +Z, body bottom at Z=0, body up to Z=195. Rotor parts below Z=0."""
    body = wp(revolve_z([(0, 8), (40, 8), (40, 190), (39, 195), (0, 195)]))
    body = body.union(wp(revolve_z([(0, 0), (30, 0), (30, 8), (0, 8)])))      # bearing cap
    body = cut_all(body, [cyl(12.5, 20, (0, 0, -1))])
    groove = [wp(revolve_z([(39.2, z), (41, z), (41, z + 1.5), (39.2, z + 1.5)])).val() for z in (20, 24, 176, 180)]
    body = cut_all(body, groove)
    top = wp(revolve_z([(0, 195), (36, 195), (36, 210), (34, 212), (0, 212)]))
    top = cut_all(top, hole_tools([(18 * math.cos(math.radians(a)), 18 * math.sin(math.radians(a)), 212)
                                   for a in (90, 270)], 8.8, 9.0, (0, 0, -1)))
    # G1/8 water fittings (hex + barb) on top, aviation plug GX16 on the side
    fit = wp(cq.Workplane("XY").polygon(6, 14 / math.cos(math.pi / 6)).extrude(8).val()).union(
        wp(cyl(4.4, 9, (0, 0, -9)))).union(wp(revolve_z([(0, 8), (4, 8), (5, 12), (4, 13), (5, 17), (4, 18), (4, 24), (0, 24)])))
    fit = cut_all(fit, [cyl(2.5, 40, (0, 0, -10))])
    plug = wp(cyl(9.5, 14, (0, 0, 0))).union(wp(cyl(8.0, 22, (0, 0, 14))))
    plug = plug.union(wp(cq.Workplane("XY").polygon(6, 22 / math.cos(math.pi / 6)).extrude(4).val()).translate((0, 0, 14)))
    rotor = wp(revolve_z([(0, 0.5), (12.0, 0.5), (12.0, -6.0), (11.0, -7.0), (11.0, -14.0), (0, -14.0)]))
    rotor = cut_all(rotor, [cyl(9.0, 5.0, (0, 0, -14.5))])
    nut = wp(revolve_z([(11.05, -7.1), (16.0, -7.1), (16.0, -24.0), (14.5, -26.0), (8.1, -26.0), (10.75, -20.0),
                        (10.75, -15.5), (11.05, -15.5)]))
    nut = cut_all(nut, [box(-1.5, 1.5, 13, 20, -26, -18).rotate((0, 0, 0), (0, 0, 1), a).val() for a in (0, 90, 180, 270)])
    collet = wp(revolve_z([(3.05, -10.0), (8.9, -10.0), (8.9, -14.0), (10.6, -16), (10.6, -20), (7.5, -27.0), (3.05, -27.0)]))
    tool = wp(revolve_z([(0, -12.0), (3.0, -12.0), (3.0, -40.0), (2.8, -41.0), (3.0, -42.0), (3.0, -64.5), (2.4, -65.0), (0, -65.0)]))
    return {"body": body, "top": top, "fitting": fit, "plug": plug, "rotor": rotor, "nut": nut, "collet": collet, "tool": tool}


# ================================================================ energy chain link
def chain_link_parts(pitch, inner_w, outer_h, plate_t=2.8):
    """Energy chain link in local frame: chain direction +X, width Y, bend plane XZ.
    Pivot of this link at X=0 (rear: hole in the OUTER plate layer), next pivot at X=pitch (front: pin on
    the INNER layer). Returns {"side": plate for +Y side (mirror for -Y), "bar": crossbar}."""
    r = outer_h / 2
    w0 = inner_w / 2                      # inner face of the inner layer
    yi0, yi1 = w0, w0 + plate_t            # inner layer
    yo0, yo1 = w0 + plate_t + 0.2, w0 + 2 * plate_t + 0.2   # outer layer
    mid = pitch / 2

    def lobe(xa, xb, y0, y1):
        prof = cq.Workplane("XZ").center(xa, 0).circle(r).extrude(-(y1 - y0)).translate((0, y0, 0))
        rect = box(xa, xb, y0, y1, -r, r)
        return prof.union(rect)

    rear = lobe(0.0, min(mid + 1.0, pitch - r - 1.0), yo0, yo1)
    rear = cut_all(rear, [cyl(3.1, 10, (0, yo0 - 1, 0), (0, 1, 0))])
    fx = max(mid - 1.0, r + 1.0)
    front = lobe(pitch, fx, yi0, yi1).union(box(fx, min(mid + 1.0, pitch - r - 1.0), yi0, yo1, -r, r))
    pin = wp(cyl(3.0, yo1 - yi1 - 0.3, (pitch, yi1, 0), (0, 1, 0)))
    side = rear.union(front).union(pin)
    side = cut_all(side, [box(mid - 3.0, mid + 3.0, yi0 - 1, yo1 + 1, -r + 3.0, r - 3.0).val()])  # window
    bar = box(mid - pitch * 0.18, mid + pitch * 0.18, -w0, w0, r - 4.0, r - 0.5)
    return {"side": side, "bar": bar, "width": 2 * yo1}


# ================================================================ inductive sensor M12
def sensor_m12(L=55.0):
    """Inductive proximity sensor M12x1: sensing face at Z=0 (blue cap), body to Z=L, cable stub."""
    face = wp(cyl(5.8, 3.0))
    body = wp(cyl(6.0, L - 3.0, (0, 0, 3.0))).union(wp(cyl(5.0, 12.0, (0, 0, L))))
    return {"face": face, "body": body}


def chain_end_part(pitch, inner_w, outer_h, plate_t, L, fixed, holes, flange_t=3.0):
    """Energy chain end bracket in its local frame: pivot at x = 0, the bracket runs outwards along +x to x = L,
    width along y, mounting flange on -z (z from -r - flange_t to -r). fixed=True: inner side layer with a pin
    (goes into the rear hole of the first link); fixed=False: outer layer with a hole (takes the last link's pin).
    holes: [(x, y, "csk" | "tap" | "clear")] M5 holes through the flange."""
    from cadtools.parts import cut as std_cut
    r = outer_h / 2
    w0 = inner_w / 2
    if fixed:
        ya, yb = w0, w0 + plate_t
    else:
        ya, yb = w0 + plate_t + 0.2, w0 + 2 * plate_t + 0.2
    body = None
    for s in (1, -1):
        prof = cq.Workplane("XZ").circle(r).extrude(-(yb - ya)).translate((0, ya if s > 0 else -yb, 0))
        side = prof.union(box(0, L, ya * s, yb * s, -r, r))
        if fixed:
            yo1 = w0 + 2 * plate_t + 0.2
            pin = cyl(3.0, yo1 - yb - 0.3, (0, s * yb, 0), (0, s, 0))
            side = side.union(wp(pin))
        else:
            side = cut_all(side, [cyl(3.1, 10, (0, s * (ya - 1), 0), (0, s, 0))])
        body = side if body is None else body.union(side)
    body = body.union(box(2.0, L, -yb, yb, -r - flange_t, -r))
    t = []
    for x, y, kind in holes:
        if kind == "tap":
            t += hole_tools([(x, y, -r)], TAP["M5"], flange_t, (0, 0, -1))
        elif kind == "clear":
            t += hole_tools([(x, y, -r)], CLR["M5"], flange_t, (0, 0, -1))
    body = cut_all(body, t)
    for x, y, kind in holes:
        if kind == "csk":
            body = std_cut(body, "ISO 10642 M5x10", "csk", at=(x, y, -r), up=(0, 0, 1))
    return body
