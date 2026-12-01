"""frezka - portal CNC router 1000 x 600 x 150, 1:1, CAD4Ai benchmark assembly.

Aluminium frame (80x160 extrusions, 20 mm end plates), T-slot table, HGR20 linear guides, SFU1605 ball
screws in BK12 / BF12 supports, NEMA23 closed-loop steppers (two on X), 2.2 kW water-cooled spindle Ø80,
energy chains link by link. Threads are not modelled (library convention).
Built by CadQuery; exports frezka.step (+ frezka.parts.json).
"""
import math
import os
import sys

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))  # stable CAD4Ai helpers (not the versioned plugin path)
from cadtools.expect import expect  # noqa: E402  design-intent checks, run after the export
from cadtools.cache import cached_part  # noqa: E402  @cached_part: rebuild only what changed
from cadtools.parts import apply_colors  # noqa: E402

import fz_parts as P  # noqa: E402
from fz_chain import ChainPath, link_loc, local_pt  # noqa: E402
from fz_common import (Builder, IDENT, box, cyl, cut_all, frame, hole_tools, lib, lib_anchor, move, proto, wp, CB, CLR, TAP,
                       tap_depth)  # noqa: E402

# --- Wrench grip ---
GRIP_L = 80.0  # rubber grip length on the wrench handle [mm] 40..125
GRIP_T = 2.5  # rubber grip wall [mm] 1..5

# --- Detail ---
DETAIL = 3  # level of detail: 1 = no fasteners / chains, 2 = + fasteners, plain chain links, 3 = everything [-] 1..3

# --- Axis positions ---
X_POS = 500.0  # gantry position along X, 0 = front end [mm] 0..1000
Y_POS = 300.0  # carriage position along Y, 0 = left end [mm] 0..600
Z_POS = 100.0  # spindle height, 0 = lowest [mm] 0..150

# --- Frame ---
FOOT_H = 60.0  # floor to the frame beams [mm] 40..120
BEAM_Y = 445.0  # distance of the beam axis from the machine centre [mm] 420..480

# --- Table ---
TABLE_L = 1150.0  # T-slot table length along X [mm] 900..1300
SUPPORT_PITCH = 250.0  # pitch of the table supports [mm] 200..300

# --- Drives ---
Z_BRAKE_L = 35.0  # holding brake length on the Z motor [mm] 0..50

# --- Chains ---
CHAIN_PITCH = 33.0  # X / Y energy chain pitch [mm] 25..40
CHAIN_R = 75.0  # X / Y energy chain bend radius (centre line) [mm] 60..100

# fixed machine layout (follows from the choices above; kept as plain numbers on purpose)
X_TRAVEL, Y_TRAVEL, Z_TRAVEL = 1000.0, 600.0, 150.0
BEAM_X0, BEAM_L = -585.0, 1500.0          # beam from X -585 to 915
BEAM_TOP = FOOT_H + 160.0                  # 220
RAIL_X0, RAIL_XL = -435.0, 1300.0          # X rails
XS_Y, XS_Z = 530.0, 225.0                  # X ball screw axis (|Y|, Z)
XG = -285.0 + X_POS                        # gantry centre X (tool X = XG - 215)
YC = Y_POS - 300.0                         # carriage centre Y
ZP = 320.0 + Z_POS                         # Z slide bottom Z

D_FAST = DETAIL >= 2
D_FULL = DETAIL >= 3

B = Builder("frezka")
GL = move((XG, 0, 0))            # gantry frame
YL = move((XG, YC, 0))           # Y carriage frame
ZL = move((XG, YC, ZP))          # Z slide frame

S_FRAME, S_TABLE, S_XL, S_XR = "Frame", "Frame/Table", "X axis/Left", "X axis/Right"
S_G, S_Y, S_Z, S_SP = "Gantry", "Gantry/Y carriage", "Gantry/Y carriage/Z slide", "Gantry/Y carriage/Z slide/Spindle"
S_CX, S_CY, S_CZ = "Chains/X", "Chains/Y", "Chains/Z"
AL5083, AL6082, STEEL = "EN AW-5083", "EN AW-6082 T6", "S235"


def fast(code, at, up, base, sub, fl=IDENT, xdir=None, anchor=None):
    """Fastener / library part, only from DETAIL 2."""
    if D_FAST:
        return B.std(code, at, up, xdir=xdir, base=base, sub=sub, frame_loc=fl, anchor=anchor)


# =============================================================== frame: beams, end plates, feet
XS_SUP = [k * SUPPORT_PITCH for k in range(-2, 3)]            # table supports X
RAIL_HX = [RAIL_X0 + x for x in P.rail_holes(RAIL_XL)]          # X rail holes, world X
FEET_X = [BEAM_X0 + 40.0, BEAM_X0 + BEAM_L - 40.0]
STOPS_X = [RAIL_X0 - 25.0, RAIL_X0 + RAIL_XL + 25.0]


@cached_part
def frame_beam(rail_hx, feet_x, stops_x):
    b = P.beam_profile_solid(BEAM_L)
    t = hole_tools([(x - BEAM_X0, 0, 160) for x in rail_hx], TAP["M5"], 14, (0, 0, -1))
    t += hole_tools([(x - BEAM_X0, 0, 0) for x in feet_x], TAP["M12"], 30, (0, 0, 1))      # through the 30 mm bottom wall
    t += hole_tools([(x - BEAM_X0, sy * 15.0, 160) for x in stops_x for sy in (-1, 1)], TAP["M6"], tap_depth("M6"), (0, 0, -1))
    return cut_all(b, t)


beam = frame_beam(RAIL_HX, FEET_X, STOPS_X)
for side, nm in ((-1, "L"), (1, "R")):
    B.add(f"BEAM_{nm}", beam, move((BEAM_X0, side * BEAM_Y, FOOT_H)), color="alu", sub=S_FRAME,
          typ="custom", mat=AL6082)

END_Z1 = 270.0
EP_SCREWS = [(sy * BEAM_Y + dy, FOOT_H + dz) for sy in (-1, 1) for dy in (-25, 25) for dz in (15, 145)]


@cached_part
def end_plate(rear):
    """End plate 20 mm, local: X 0..20 (0 = beam side), Y ±570, Z 60..270."""
    b = box(0, 20, -570, 570, FOOT_H, END_Z1).edges("|X").chamfer(4.0)
    t = hole_tools([(20, y, z) for y, z in EP_SCREWS], CLR["M8"], 20, (-1, 0, 0), cb_d=CB["M8"][0], cb_h=CB["M8"][1])
    for sy in (-1, 1):
        y0 = sy * XS_Y
        t += hole_tools([(0, y0 + dy, XS_Z - 17.0) for dy in (-23, 23)], TAP["M5"], 12, (1, 0, 0))
        if rear:
            t.append(cyl(20.0, 30, (-5, y0, XS_Z), (1, 0, 0)))
            t += hole_tools([(20, y0 + mx, XS_Z + my) for mx, my in P.MOUNT_SCREWS], TAP["M6"], 15, (-1, 0, 0))
    t.append(box(-1, 21, -40, 40, FOOT_H - 1, FOOT_H + 40).val())   # cable notch
    return cut_all(b, t)


B.add("END_PLATE_F", end_plate(False), cq.Location(cq.Vector(BEAM_X0, 0, 0), cq.Vector(0, 0, 1), 180), color="alu_dark",
      sub=S_FRAME, typ="custom", mat=AL5083)
B.add("END_PLATE_R", end_plate(True), move((BEAM_X0 + BEAM_L, 0, 0)), color="alu_dark", sub=S_FRAME, typ="custom",
      mat=AL5083)
for ex, up in ((BEAM_X0, (-1, 0, 0)), (BEAM_X0 + BEAM_L, (1, 0, 0))):
    for y, z in EP_SCREWS:
        fast("ISO 4762 M8x35", (ex + up[0] * (20 - CB["M8"][1]), y, z), up, "M8x35_END", S_FRAME)


def foot_parts():
    pad = wp(cyl(30, 5))
    base = wp(cyl(28, 20, (0, 0, 5))).edges(">Z").chamfer(2.5)
    base = cut_all(base, hole_tools([(0, 0, 25)], TAP["M12"], 17, (0, 0, -1)))
    return pad, base


pad, fbase = proto("foot", foot_parts)
for fx in FEET_X:
    for sy in (-1, 1):
        o = (fx, sy * BEAM_Y, 0)
        n = "L" if sy < 0 else "R"
        k = "F" if fx < 0 else "B"
        B.add(f"FOOT_PAD_{k}{n}", pad, move(o), color="rubber", sub=S_FRAME + "/Feet", typ="purchased")
        B.add(f"FOOT_BASE_{k}{n}", fbase, move(o), color="steel", sub=S_FRAME + "/Feet", typ="purchased")
        # stud 80: 13 in the steel base, 28 in the beam (aluminium: >= 2d = 24, ČSN 02 1051)
        fast("DIN 976 M12x80", (o[0], o[1], 8.0), (0, 0, 1), f"FOOT_STUD_M12x80_{k}{n}", S_FRAME + "/Feet")
        fast("ISO 4032 M12", (o[0], o[1], FOOT_H - 10.8), (0, 0, 1), f"FOOT_NUT_M12_{k}{n}", S_FRAME + "/Feet")


def stop_parts():
    blk = box(-15, 15, -25, 25, 0, 42).edges("|Z").chamfer(1.6)
    blk = cut_all(blk, hole_tools([(0, sy * 15.0, 42) for sy in (-1, 1)], CLR["M6"], 42, (0, 0, -1),
                                  cb_d=CB["M6"][0], cb_h=CB["M6"][1]))
    buf = wp(cyl(8, 10, (15, 0, 25), (1, 0, 0))).edges().fillet(1.0)
    return blk, buf


sblk, sbuf = proto("stop", stop_parts)
for i, sx in enumerate(STOPS_X):
    for sy in (-1, 1):
        nm = f"STOP_X_{'F' if i == 0 else 'B'}{'L' if sy < 0 else 'R'}"
        # buffer towards the travel: front stop faces +X, rear faces -X
        loc = move((sx, sy * BEAM_Y, BEAM_TOP)) * (IDENT if i == 0 else cq.Location(cq.Vector(), cq.Vector(0, 0, 1), 180))
        B.add(nm, sblk, loc, color="alu_anod", sub=S_FRAME, typ="custom", mat=AL6082)
        B.add(nm + "_BUFFER", sbuf, loc, color="rubber", sub=S_FRAME, typ="purchased")
        for dy in (-15, 15):
            fast("ISO 4762 M6x50", (sx, sy * BEAM_Y + dy, BEAM_TOP + 42 - CB["M6"][1]), (0, 0, 1), nm + "_M6x50", S_FRAME)

# =============================================================== table: supports, brackets, T-slot bars
SUP_Y0, SUP_L, SUP_Z0 = -(BEAM_Y - 40), 2 * (BEAM_Y - 40), 95.0


BAR_N, BAR_W, BAR_H = 8, 100.0, 25.0
BAR_Y = [-(BAR_N - 1) * BAR_W / 2 + k * BAR_W for k in range(BAR_N)]
BAR_CB = 8.5            # counterbore depth of the bar screws in the support bottom (engagement 13.5 in the 13.7 bar floor)


@cached_part
def support_profile(L, bar_y):
    """Support with the table-bar screws from below: counterbored in the bottom face, through 80 mm."""
    return cut_all(P.cross_support_solid(L), hole_tools([(0, y - SUP_Y0, 0) for y in bar_y], CLR["M6"], 80, (0, 0, 1),
                                                         cb_d=CB["M6"][0], cb_h=BAR_CB))


sup = support_profile(SUP_L, BAR_Y)


def angle_bracket():
    """Cast aluminium angle 40 x 40 x 40, 5 mm legs, holes Ø9 at 25 from the corner, z = 20."""
    b = box(0, 40, 0, 5, 0, 40).union(box(0, 5, 0, 40, 0, 40))
    b = b.union(cq.Workplane("XY").add(P.prism([(5, 5), (22, 5), (5, 22)], (0, 0, 34), (1, 0, 0), (0, 1, 0), (0, 0, 1), 6)))
    t = hole_tools([(25, 5, 20)], CLR["M8"], 5, (0, -1, 0)) + hole_tools([(5, 25, 20)], CLR["M8"], 5, (-1, 0, 0))
    return cut_all(b, t)


brk = proto("angle", angle_bracket)
snut6, snut8, snut5 = proto("sn6", P.slot_nut, "M6"), proto("sn8", P.slot_nut, "M8"), proto("sn5", P.slot_nut, "M5")


def slot_nut_at(nut, at, inward, across, name, sub, fl=IDENT):
    """Slot nut under the lip of a T-slot: `at` = slot centre on the face, `inward` = into the slot,
    `across` = across the slot (the nut's tenon width)."""
    if not D_FAST:
        return
    n = inward
    o = tuple(at[i] + n[i] * 9.3 for i in range(3))   # nut body bottom 9.3 deep, tenon towards the face
    B.add(B.uname(name), nut, fl * frame(o, across, tuple(-c for c in n)), color="steel_dark", sub=sub,
          typ="fastener", std="slot nut 8 " + name.split("_")[-1])


for i, xs in enumerate(XS_SUP):
    B.add(f"TABLE_SUPPORT_{i + 1}", sup, move((xs, SUP_Y0, SUP_Z0)), color="alu", sub=S_TABLE, typ="custom", mat=AL6082)
    for sy in (-1, 1):
        yb = sy * (BEAM_Y - 40)                       # beam inner face
        for sx in (-1, 1):
            a = (sx, 0, 0)                              # leg 1 along the beam face, away from the support
            b2 = (0, -sy, 0)                            # leg 2 along the support face, away from the beam
            xa, ya = (a, b2) if (a[0] * b2[1] - a[1] * b2[0]) > 0 else (b2, a)
            o = (xs + sx * 20, yb, SUP_Z0)
            nm = B.add(B.uname("TABLE_BRACKET"), brk, frame(o, xa, (0, 0, 1)), color="alu_dark", sub=S_TABLE,
                       typ="purchased", mat="GD-AlSi12")
            if not D_FAST:
                continue
            # screw into the beam inner slot (Z 115) and into the support side slot (Z 115)
            pb = (xs + sx * 45, yb - sy * 5, 115.0)
            fast("ISO 4762 M8x16", pb, (0, -sy, 0), "TABLE_BRK_M8x16", S_TABLE)
            slot_nut_at(snut8, (pb[0], yb, 115.0), (0, sy, 0), (0, 0, 1), "TABLE_SN_M8", S_TABLE)
            ps = (xs + sx * 25, yb - sy * 25, 115.0)
            fast("ISO 4762 M8x16", ps, (sx, 0, 0), "TABLE_BRK_M8x16", S_TABLE)
            slot_nut_at(snut8, (xs + sx * 20, ps[1], 115.0), (-sx, 0, 0), (0, 0, 1), "TABLE_SN_M8", S_TABLE)

BAR_Z0 = SUP_Z0 + 80.0                 # 175
TABLE_TOP = BAR_Z0 + BAR_H              # 200


@cached_part
def table_bar(L, xs_sup):
    b = P.table_bar_solid(L, BAR_W, BAR_H)
    # tapped from below through the 13.7 mm floor under the slot (screw from under the support)
    return cut_all(b, hole_tools([(x + L / 2, 0, 0) for x in xs_sup], TAP["M6"], BAR_H - 11.3, (0, 0, 1)))


bar = table_bar(TABLE_L, XS_SUP)
for k, by in enumerate(BAR_Y):
    B.add(f"TABLE_BAR_{k + 1}", bar, move((-TABLE_L / 2, by, BAR_Z0)), color="alu", sub=S_TABLE, typ="purchased",
          mat=AL6082)
    for xs in XS_SUP:
        fast("ISO 4762 M6x85", (xs, by, SUP_Z0 + BAR_CB), (0, 0, -1), "TABLE_BAR_M6x85", S_TABLE)

# =============================================================== workpiece, clamps, wrench (loose on the table)
WP = (300.0, 200.0, 20.0)
B.add("WORKPIECE", wp(box(-WP[0] / 2, WP[0] / 2, -WP[1] / 2, WP[1] / 2, TABLE_TOP, TABLE_TOP + WP[2])), color="alu_dark",
      sub="Workholding", typ="other", mat="EN AW-7075")


def strap_clamp():
    s = box(-35, 35, -11, 11, 0, 12).edges("|Y").chamfer(2.5)
    return cut_all(s, [box(-15, 15, -3.5, 3.5, -1, 13).val()])


strap = proto("strap", strap_clamp)
step_blk = proto("stepblk", lambda: box(0, 25, -11, 11, 0, 20).edges("|Z").chamfer(1.0))
for i, (cx, cy) in enumerate([(sx * 175.0, sy * 50.0) for sx in (-1, 1) for sy in (-1, 1)]):
    sx = 1 if cx > 0 else -1
    sub = "Workholding/Clamps"
    B.add(f"CLAMP_STRAP_{i + 1}", strap, move((cx, cy, TABLE_TOP + WP[2])), color="steel_dark", sub=sub, typ="purchased")
    B.add(f"CLAMP_STEP_{i + 1}", step_blk, move((cx + 10.0 if sx > 0 else cx - 35.0, cy, TABLE_TOP)), color="steel_dark",
          sub=sub, typ="purchased")
    if D_FAST:
        fast("DIN 508 M6x8", (cx, cy, TABLE_TOP - 11.3 + 0.5), (0, 0, 1), f"CLAMP_TNUT_M6_{i + 1}", sub, xdir=(0, 1, 0))
        fast("DIN 976 M6x50", (cx, cy, TABLE_TOP - 10.0), (0, 0, 1), f"CLAMP_STUD_M6x50_{i + 1}", sub)
        fast("ISO 7089 M6", (cx, cy, TABLE_TOP + WP[2] + 12), (0, 0, 1), f"CLAMP_WASHER_M6_{i + 1}", sub)
        fast("ISO 4032 M6", (cx, cy, TABLE_TOP + WP[2] + 13.6), (0, 0, 1), f"CLAMP_NUT_M6_{i + 1}", sub)


def er_wrench():
    head = wp(cyl(26, 3)).cut(wp(cyl(17.2, 5, (0, 0, -1))))
    head = head.union(box(15, 19, -3, 3, 0, 3))
    handle = box(20, 150, -9, 9, 0, 3).edges("|Z").fillet(4.0)
    return head.union(handle)


def er_grip():
    """Rubber sleeve moulded over the handle end: the handle (18 x 3) runs through it, wall GRIP_T all round."""
    t = GRIP_T
    outer = box(150 - GRIP_L, 152, -9 - t, 9 + t, -t, 3 + t).edges("|X").fillet(t + 1.0).edges("|Y or |Z").fillet(1.0)
    return outer.cut(er_wrench())


# the wrench lies on the table on its rubber grip
WRENCH_AT = frame((-430, 250, TABLE_TOP + GRIP_T), (0.8, 0.6, 0), (0, 0, 1))
B.add("WRENCH_ER20", proto("wrench", er_wrench), WRENCH_AT, color="steel", sub="Workholding", typ="other")
B.add("WRENCH_ER20_GRIP", proto("wrench_grip", er_grip), WRENCH_AT, color="rubber", sub="Workholding", typ="other",
      mat="NBR 70 Shore A")

# =============================================================== X axis: rails, ball screws, supports, motors
xrail = proto("xrail", P.rail, RAIL_XL)
blk_body, blk_cap, blk_seal, nipple = (proto("bb", P.block_body), proto("bc", P.block_cap), proto("bs", P.block_seal),
                                      proto("gn", P.grease_nipple))


def rail_set(name, sub, fl, o, x, z, L, holes_x):
    """Rail at o (bottom centre of its start), along x, height axis z; rail screws M5x20 in every hole."""
    rl = fl * frame(o, x, z)
    B.add(name, proto(("rail", L), P.rail, L), rl, color="rail", sub=sub, typ="purchased", std="HGR20", mat="S55C")
    for hx in holes_x:
        fast("ISO 4762 M5x20", (hx, 0, P.RAIL_H - 8.5), (0, 0, 1), name + "_M5x20", sub, fl=rl, xdir=(1, 0, 0))
    return rl


def block_set(name, sub, rl, xb, nip_back=False):
    """HGH20CA carriage at rail-local x = xb; nip_back puts the grease nipple on the -x end."""
    bl = rl * move((xb, 0, 0))
    B.add(name, blk_body, bl, color="steel", sub=sub, typ="purchased", std="HGH20CA", mat="SCM420")
    if D_FAST:
        flip = cq.Location(cq.Vector(), cq.Vector(0, 0, 1), 180)
        B.add(name + "_CAP_A", blk_cap, bl, color="red", sub=sub, typ="purchased")
        B.add(name + "_CAP_B", blk_cap, bl * flip, color="red", sub=sub, typ="purchased")
        B.add(name + "_SEAL_A", blk_seal, bl, color="black", sub=sub, typ="seal")
        B.add(name + "_SEAL_B", blk_seal, bl * flip, color="black", sub=sub, typ="seal")
        if D_FULL:
            B.add(name + "_NIPPLE_M6x6", nipple, bl * (flip if nip_back else IDENT) * frame((P.BLK_L1 / 2 + 13.5, 0, 23.5), (0, 1, 0), (1, 0, 0)),
                  color="brass", sub=sub, typ="fastener", std="DIN 71412 A M6")
            for f in (IDENT, flip):
                for sy in (-1, 1):
                    B.std("ISO 7045 M3x18", (P.BLK_L1 / 2 + 13.5, sy * 15.0, 23.0), (1, 0, 0), base=name + "_M3x18",
                          sub=sub, frame_loc=bl * f)


S_XRAIL = {-1: S_XL, 1: S_XR}
xrails = {}
for sy in (-1, 1):
    nm = "L" if sy < 0 else "R"
    xrails[sy] = rail_set(f"X_RAIL_{nm}", S_XRAIL[sy], IDENT, (RAIL_X0, sy * BEAM_Y, BEAM_TOP), (1, 0, 0), (0, 0, 1),
                          RAIL_XL, P.rail_holes(RAIL_XL))

XS_Z0 = BEAM_X0 + 3.4                     # screw local z=0 (floating end) at X -581.6
XS_L = (BEAM_X0 + BEAM_L) + 38.0 - XS_Z0  # drive end at X 953
bk = proto("bk", P.support, "BK", 26.0, 20.0, 25.0)
bf = proto("bf", P.support, "BF", 26.0, 20.0, 20.0)
bkcov = proto("bkcov", P.bk_cover)
sleeve = proto("sleeve", P.spacer_sleeve, 3.5)
spacer = proto("spacer", P.spacer_sleeve, 3.0)
hubA, hubB, spider = proto("hubA", P.coupling_hub, 10.0, (0, 120, 240)), proto("hubB", P.coupling_hub, 8.0, (60, 180, 300)), \
    proto("spider", P.coupling_spider)
mmount = proto("mmount", P.motor_mount)
motor = proto("motor", P.motor_parts)
motor_brk = proto("motor_brk", P.motor_parts, brake_len=Z_BRAKE_L)
nut, wiper, housing = proto("nut", P.ball_nut), proto("wiper", P.nut_wiper), proto("hs", P.nut_housing)


def screw_axis(name, pre, sub, fl, L, o_float, axis, xdir, color="steel"):
    """Ball screw (rotating) from its floating end at o_float along `axis`; own subassembly (it turns alone).
    MB1 + KM1 on the M12x1 zone behind the BK sleeve; the MB tab sits in the screw keyway (+x)."""
    sf = fl * frame(o_float, xdir, axis)
    B.add(name, proto(("bs", L), P.ball_screw, L), sf, color=color, sub=sub, typ="purchased", std="SFU1605", mat="SUJ2")
    B.std("MB1", (0, 0, L - 36.5), (0, 0, 1), xdir=(1, 0, 0), base=pre + "BK_KM1_MB1", sub=sub, frame_loc=sf)
    B.std("KM1", (0, 0, L - 35.5), (0, 0, 1), xdir=(1, 0, 0), base=pre + "BK_KM1_M12x1", sub=sub, frame_loc=sf)


def bk_set(pre, sub, fl, sl):
    """BK12 style fixed support with its parts; sl = Location of the support frame."""
    B.add(pre + "BK", bk, fl * sl, color="black", sub=sub, typ="purchased", std="BK12")
    # angular contact pair face to face (DF, as in BK units): axial load both ways
    B.std("7201 B", (0, 0, 2.0), (0, 0, 1), base=pre + "BK_7201B", sub=sub, frame_loc=fl * sl)
    B.std("7201 B", (0, 0, 22.0), (0, 0, -1), base=pre + "BK_7201B", sub=sub, frame_loc=fl * sl)
    B.add(pre + "BK_COVER", bkcov, fl * sl * move((0, 0, 25.0)), color="black", sub=sub, typ="purchased")
    B.add(pre + "BK_SLEEVE", sleeve, fl * sl * move((0, 0, -1.5)), color="steel", sub=sub, typ="purchased")
    # shoulder spacer between the thread end and the bearings: Ø16.5 = 7201 shaft shoulder (ČSN 02 4625)
    B.add(pre + "BK_SLEEVE_SHOULDER", spacer, fl * sl * move((0, 0, 22.0)), color="steel", sub=sub, typ="purchased")
    if D_FAST:
        for a in (45, 135, 225, 315):
            c, s = math.cos(math.radians(a)) * 18.5, math.sin(math.radians(a)) * 18.5
            B.std("ISO 4762 M3x8", (c, s, 30 - CB["M3"][1]), (0, 0, 1), base=pre + "BK_COVER_M3x8", sub=sub, frame_loc=fl * sl)


def bf_set(pre, sub, fl, sl):
    B.add(pre + "BF", bf, fl * sl, color="black", sub=sub, typ="purchased", std="BF12")
    B.std("6001-2RS", (0, 0, 6.0), (0, 0, 1), base=pre + "BF_6001", sub=sub, frame_loc=fl * sl)
    B.std("DIN 472 28", (0, 0, P.BF_SNAP_Z + 0.05), (0, 0, 1), base=pre + "BF_DIN472", sub=sub, frame_loc=fl * sl)
    # circlip in the screw groove (screw z 1.5..2.6); the screw end is at BF z = 16.6 and runs along -z
    B.std("DIN 471 12", (0, 0, 16.6 - 2.55), (0, 0, 1), base=pre + "BF_DIN471", sub=sub, frame_loc=fl * sl)


def coupling_set(pre, sub, fl, o, axis, xdir):
    cl = fl * frame(o, xdir, axis)
    B.add(pre + "CPL_HUB_A", hubA, cl, color="alu", sub=sub, typ="purchased", std="jaw coupling D25 L30")
    B.add(pre + "CPL_HUB_B", hubB, cl * frame((0, 0, 30), (1, 0, 0), (0, 0, -1)), color="alu", sub=sub, typ="purchased")
    B.add(pre + "CPL_SPIDER", spider, cl, color="red", sub=sub, typ="purchased")
    if D_FULL:   # set screws on +x (towards the mount window), tips on the shaft flats (screw r 4.5, motor r 3.5)
        B.std("ISO 4026 M4x6", (10.5, 0, 6.0), (1, 0, 0), base=pre + "CPL_M4x6", sub=sub, frame_loc=cl)
        B.std("ISO 4026 M4x8", (11.5, 0, 6.0), (1, 0, 0), base=pre + "CPL_M4x8", sub=sub,
              frame_loc=cl * frame((0, 0, 30), (1, 0, 0), (0, 0, -1)))


def motor_set(pre, sub, fl, mount_o, axis, xdir, mount_screws_into=True, brake=False):
    """Motor mount on a plate at mount_o (mount z along `axis`, away from the plate), coupling inside,
    motor on top with its shaft pointing back along -axis."""
    ml = fl * frame(mount_o, xdir, axis)
    B.add(pre + "MOTOR_MOUNT", mmount, ml, color="alu_anod", sub=sub, typ="custom", mat=AL6082)
    if D_FAST:
        for mx, my in P.MOUNT_SCREWS:
            B.std("ISO 4762 M6x20", (mx, my, 8.0), (0, 0, 1), base=pre + "MOUNT_M6x20", sub=sub, frame_loc=ml)
    mo = ml * frame((0, 0, 40.0), (1, 0, 0), (0, 0, -1))     # motor frame: flange on the mount, shaft into it
    mp = motor_brk if brake else motor
    for k, col in (("front", "alu_dark"), ("stack", "black"), ("rear", "alu_dark"), ("brake", "black"),
                   ("encoder", "plastic_blk"), ("plug", "plastic_blk"), ("shaft", "steel")):
        if k not in mp:
            continue
        B.add(pre + "MOTOR_" + k.upper(), mp[k], mo, color=col, sub=sub + "/Motor", typ="purchased" if k != "plug" else "electrical",
              std={"front": "NEMA23 closed loop 2.2 Nm" + (" with brake" if brake else ""),
                   "brake": "24 V spring-applied holding brake"}.get(k))
    if D_FAST:
        for sx in (-1, 1):
            for sy in (-1, 1):
                B.std("ISO 4762 M5x20", (sx * 23.57, sy * 23.57, -6.4), (0, 0, -1), base=pre + "MOTOR_M5x20", sub=sub,
                      frame_loc=mo)
    coupling_set(pre, sub, ml, (0, 0, 5.0), (0, 0, 1), (1, 0, 0))


def nut_set(pre, sub, fl, hl):
    B.add(pre + "NUT_HOUSING", housing, fl * hl, color="alu_anod", sub=sub, typ="purchased", std="DSG16H")
    B.add(pre + "NUT", nut, fl * hl, color="steel_dark", sub=sub, typ="purchased", std="SFU1605")
    B.add(pre + "NUT_WIPER_A", wiper, fl * hl * move((0, 0, -12.0)), color="black", sub=sub, typ="seal")
    B.add(pre + "NUT_WIPER_B", wiper, fl * hl * move((0, 0, 32.0)), color="black", sub=sub, typ="seal")
    if D_FAST:
        for a in (0, 60, 120, 180, 240, 300):
            c, s = math.cos(math.radians(a)) * 19, math.sin(math.radians(a)) * 19
            B.std("ISO 4762 M5x16", (c, s, -10.0), (0, 0, -1), base=pre + "NUT_M5x16", sub=sub, frame_loc=fl * hl)


for sy in (-1, 1):
    nm = "L" if sy < 0 else "R"
    sub = S_XRAIL[sy]
    pre = f"X{nm}_"
    y0 = sy * XS_Y
    screw_axis(f"SCREW_X{nm}", pre, sub + "/Ball screw", IDENT, XS_L, (XS_Z0, y0, XS_Z), (1, 0, 0), (0, 1, 0))
    sup_x = frame((0, 0, 0), (0, -1, 0), (-1, 0, 0))           # support frame orientation on the end plates
    bf_set(pre, sub, IDENT, move((BEAM_X0 + 20, y0, XS_Z)) * sup_x)
    bk_set(pre, sub, IDENT, move((BEAM_X0 + BEAM_L, y0, XS_Z)) * sup_x)
    if D_FAST:
        for dy in (-23, 23):
            B.std("ISO 4762 M5x30", (BEAM_X0 + 20, y0 + dy, XS_Z - 17), (1, 0, 0), base=pre + "BF_M5x30", sub=sub)
            B.std("ISO 4762 M5x35", (BEAM_X0 + BEAM_L - 25, y0 + dy, XS_Z - 17), (-1, 0, 0), base=pre + "BK_M5x35", sub=sub)
    motor_set(pre, sub, IDENT, (BEAM_X0 + BEAM_L + 20, y0, XS_Z), (1, 0, 0), (0, 1, 0))

# =============================================================== gantry (frame GL: X relative to XG)
G_FOOT_Z = (250.0, 270.0)
G_SIDE_Z1 = 630.0
GB_Z0 = 430.0                       # gantry beam bottom
XBLK = (-50.0, 50.0)                # X carriages along X
YS_X, YS_Z = -34.0, 530.0           # Y ball screw axis in the gantry frame


FLAG_HOLE_Z = 262.0   # X flag screw height [mm] 258..265 (260 put the holes 4.75 mm from the bend; 6.4 needed)


@cached_part
def gantry_foot(side):
    y0, y1 = (390.0, 565.0) if side > 0 else (-630.0, -390.0)
    b = box(-130, 130, y0, y1, *G_FOOT_Z).edges("|Z").chamfer(2.5)
    yr = side * BEAM_Y
    t = hole_tools([(xb + dx, yr + dy, G_FOOT_Z[1]) for xb in XBLK for dx in (-18, 18) for dy in (-16, 16)],
                   CLR["M5"], 20, (0, 0, -1), cb_d=CB["M5"][0], cb_h=CB["M5"][1])
    t += hole_tools([(dx, side * XS_Y + dy, G_FOOT_Z[1]) for dx in (-10, 10) for dy in (-18, 18)], CLR["M6"], 20, (0, 0, -1))
    t += hole_tools([(x, yr, G_FOOT_Z[0]) for x in (-115, 0, 115)], CLR["M8"], 20, (0, 0, 1),
                    cb_d=CB["M8"][0], cb_h=CB["M8"][1])                                         # side plate screws from below
    if side < 0:   # X chain moving end: countersunk screws from inside the bracket
        t += hole_tools([(15, -600 + dy, G_FOOT_Z[0]) for dy in (-10, 10)], TAP["M5"], tap_depth("M5"), (0, 0, 1))
    else:
        t += hole_tools([(dx, 565, FLAG_HOLE_Z) for dx in (-8, 8)], TAP["M4"], tap_depth("M4"), (0, -1, 0))
    return cut_all(b, t)


GB_SCREWS = [(-30, 12), (-30, 188), (32, 12), (32, 188), (-28, 50), (-28, 150)]


@cached_part
def gantry_side(side):
    y0, y1 = (435.0, 455.0) if side > 0 else (-455.0, -435.0)
    yo = y1 if side > 0 else y0                      # outer face
    b = box(-130, 130, y0, y1, G_FOOT_Z[1], G_SIDE_Z1)
    b = b.edges("|Y").chamfer(4.0)
    t = hole_tools([(x, side * BEAM_Y, G_FOOT_Z[1]) for x in (-115, 0, 115)], TAP["M8"], tap_depth("M8"), (0, 0, 1))
    t += hole_tools([(x, yo, GB_Z0 + z) for x, z in GB_SCREWS], CLR["M8"], 20, (0, -side, 0))
    t += hole_tools([(-90, yo, 400.0)], 12.5, 20, (0, -side, 0))                       # Y limit sensor
    pk = box(-110, 110, yo - side * 8, yo + side, 300, 390).edges("|Y").fillet(10.0)   # above the M8 holes (drill 24)
    t.append(pk.val())
    if side > 0:
        t.append(cyl(15.0, 30, (YS_X, y0 - 5, YS_Z), (0, 1, 0)))
        t += hole_tools([(YS_X + mx, yo, YS_Z - my) for mx, my in P.MOUNT_SCREWS], TAP["M6"], 15, (0, -1, 0))
    return cut_all(b, t)


YR_Z = (GB_Z0 + 35.0, GB_Z0 + 165.0)       # Y rails (centre) Z
YRAIL_Y0, YRAIL_L = -410.0, 820.0
YR_HY = [YRAIL_Y0 + y for y in P.rail_holes(YRAIL_L)]
YSUP_Y = {"BK": 430.0, "BF": -410.0}


@cached_part
def gantry_beam():
    b = P.gantry_beam_solid(870.0)            # local y 0..870 = world Y -435..435
    t = []
    for zr in (35.0, 165.0):
        t += hole_tools([(-45, y + 435, zr) for y in YR_HY], TAP["M5"], 14, (1, 0, 0))
    for k, (yz, th) in (("BK", (YSUP_Y["BK"], 25.0)), ("BF", (YSUP_Y["BF"], 20.0))):
        t += hole_tools([(-8, yz - th / 2 + 435, 100 + dz) for dz in (-23, 23)], TAP["M5"], 14, (1, 0, 0))   # through to the cavity
    t += hole_tools([(dx, 15.0 + 15.0 + 435, 200) for dx in (-10, 10)], TAP["M5"], tap_depth("M5"), (0, 0, -1))   # Y chain end
    return cut_all(b, t)


for side, nm in ((-1, "L"), (1, "R")):
    B.add(f"G_FOOT_{nm}", gantry_foot(side), GL, color="alu_dark", sub=S_G, typ="custom", mat=AL5083)
    B.add(f"G_SIDE_{nm}", gantry_side(side), GL, color="alu_dark", sub=S_G, typ="custom", mat=AL5083)
    yr = side * BEAM_Y
    for xb in XBLK:
        blkname = f"G_XBLK_{nm}{'F' if xb < 0 else 'B'}"
        block_set(blkname, S_G, xrails[side], XG + xb - RAIL_X0, nip_back=xb < 0)
        for dx in (-18, 18):
            for dy in (-16, 16):
                fast("ISO 4762 M5x25", (xb + dx, yr + dy, G_FOOT_Z[1] - CB["M5"][1]), (0, 0, 1), "G_XBLK_M5x25", S_G, fl=GL)
    for x in (-115, 0, 115):
        fast("ISO 4762 M8x30", (x, yr, G_FOOT_Z[0] + CB["M8"][1]), (0, 0, -1), "G_SIDE_M8x30", S_G, fl=GL)
    yo = 455.0 if side > 0 else -455.0
    for x, z in GB_SCREWS:
        fast("ISO 4762 M8x45", (x, yo, GB_Z0 + z), (0, side, 0), "G_BEAM_M8x45", S_G, fl=GL)
    # X nut + housing hanging under the foot plate
    hl = frame((-20, side * XS_Y, XS_Z), (0, 1, 0), (1, 0, 0))
    nut_set(f"G_X{nm}_", S_G, GL, hl)
    for dx in (-10, 10):
        for dy in (-18, 18):
            fast("ISO 4762 M6x30", (dx, side * XS_Y + dy, G_FOOT_Z[1]), (0, 0, 1), "G_XNUT_M6x30", S_G, fl=GL)

B.add("G_BEAM", gantry_beam(), GL * move((0, -435.0, GB_Z0)), color="alu", sub=S_G, typ="custom", mat=AL6082)

yrails = {}
for k, zr in enumerate(YR_Z):
    nm = "G_YRAIL_" + ("LO" if k == 0 else "UP")
    yrails[k] = rail_set(nm, S_G, GL, (-45.0, YRAIL_Y0, zr), (0, 1, 0), (-1, 0, 0), YRAIL_L, P.rail_holes(YRAIL_L))

# Y ball screw: BF at -Y, BK at +Y (drive through the right side plate)
YS_Z0 = YSUP_Y["BF"] - 20 + 3.4          # screw z=0 at Y -426.6
YS_L = 468.0 - YS_Z0
screw_axis("SCREW_Y", "G_Y_", S_G + "/Y ball screw", GL, YS_L, (YS_X, YS_Z0, YS_Z), (0, 1, 0), (1, 0, 0))
sup_y = frame((0, 0, 0), (0, 0, 1), (0, -1, 0))     # support local: y = -X (base on the channel bottom), z = -Y
bf_set("G_Y_", S_G, GL, move((YS_X, YSUP_Y["BF"], YS_Z)) * sup_y)
bk_set("G_Y_", S_G, GL, move((YS_X, YSUP_Y["BK"], YS_Z)) * sup_y)
if D_FAST:
    for k, (yz, th) in (("BK", (YSUP_Y["BK"], 25.0)), ("BF", (YSUP_Y["BF"], 20.0))):
        for dz in (-23, 23):
            B.std("ISO 4762 M5x55", (YS_X - 20 + CB["M5"][1], yz - th / 2, YS_Z + dz), (-1, 0, 0), base=f"G_Y_{k}_M5x55", sub=S_G,
                  frame_loc=GL)
motor_set("G_Y_", S_G, GL, (YS_X, 455.0, YS_Z), (0, 1, 0), (1, 0, 0))

# =============================================================== Y carriage (frame YL)
CAR_X = (-105.0, -75.0)
CAR_Z = (330.0, 850.0)
CAR_W = 110.0
POCKET = 31.0           # half width of the front pocket (Z screw, nut, supports)
POCKET_D = 21.0         # its depth
YBLK = (-56.0, 56.0)    # carriage screws clear of the front pocket
ZR_Y = 87.0
ZRAIL_Z0, ZRAIL_L = 340.0, 500.0
ZS_X = -110.0
ZSUP_Z = {"BK": 840.0, "BF": 365.0}
YCH_LEG_T = 6.0         # Y chain bracket leg on the carriage back (the Z BK bolts pass it)
YB_HOLES = [(yb + dy, zr + dz) for yb in YBLK for zr in YR_Z for dy in (-18, 18) for dz in (-16, 16)]
ADP_SCREWS = [(sy * 42.0, YS_Z + dz) for sy in (-1, 1) for dz in (-20, 20)]
ZR_HZ = [ZRAIL_Z0 + z for z in P.rail_holes(ZRAIL_L)]


@cached_part
def carriage():
    b = box(CAR_X[0], CAR_X[1], -CAR_W, CAR_W, *CAR_Z).edges("|X").chamfer(2.5)
    t = [box(CAR_X[0] - 1, CAR_X[0] + POCKET_D, -POCKET, POCKET, 340, 840).val()]
    for y, z in YB_HOLES:
        inside = abs(y) < POCKET + 4.75
        if inside:
            t += hole_tools([(CAR_X[0] + POCKET_D, y, z)], CLR["M5"], 10, (1, 0, 0), cb_d=CB["M5"][0], cb_h=CB["M5"][1])
        else:
            t += hole_tools([(CAR_X[0], y, z)], CLR["M5"], 30, (1, 0, 0), cb_d=CB["M5"][0], cb_h=CB["M5"][1])
    t += hole_tools([(CAR_X[0], y, z) for y, z in ADP_SCREWS], CLR["M6"], 30, (1, 0, 0), cb_d=CB["M6"][0], cb_h=CB["M6"][1])
    t += hole_tools([(CAR_X[0], sy * ZR_Y, z) for sy in (-1, 1) for z in ZR_HZ], TAP["M5"], 14, (1, 0, 0))
    for k, (zz, th) in (("BK", (ZSUP_Z["BK"], 25.0)), ("BF", (ZSUP_Z["BF"], 20.0))):
        # through the 9 mm pocket wall, nuts behind (a tapped 9 mm wall is < 2d in aluminium)
        t += hole_tools([(CAR_X[0] + POCKET_D, dy, zz - th / 2) for dy in (-23, 23)], CLR["M5"], CAR_X[1] - CAR_X[0] - POCKET_D,
                        (1, 0, 0))
    t += hole_tools([(-90, sy * 45, CAR_Z[1]) for sy in (-1, 1)], TAP["M6"], 15, (0, 0, -1))
    t.append(cyl(15.0, 20, (ZS_X, 0, 835), (0, 0, 1)))
    t += hole_tools([(-75.0, sy * 40, 825.0) for sy in (-1, 1)], TAP["M5"], 11, (-1, 0, 0))
    return cut_all(b, t)


B.add("Y_CARRIAGE", carriage(), YL, color="alu_dark", sub=S_Y, typ="custom", mat=AL5083)
for yb in YBLK:
    for k in (0, 1):
        nm = f"Y_BLK_{'L' if yb < 0 else 'R'}{'LO' if k == 0 else 'UP'}"
        block_set(nm, S_Y, yrails[k], YC + yb - YRAIL_Y0)
for y, z in YB_HOLES:
    if abs(y) < POCKET + 4.75:
        fast("ISO 4762 M5x12", (CAR_X[0] + POCKET_D + CB["M5"][1], y, z), (-1, 0, 0), "Y_BLK_M5x12", S_Y, fl=YL)
    else:
        fast("ISO 4762 M5x35", (CAR_X[0] + CB["M5"][1], y, z), (-1, 0, 0), "Y_BLK_M5x35", S_Y, fl=YL)


@cached_part
def y_adapter():
    b = box(-75, -59, -55, 55, YS_Z - 32, YS_Z + 32).edges("|X").chamfer(1.6)
    t = hole_tools([(-75, y, z) for y, z in ADP_SCREWS], TAP["M6"], 16, (1, 0, 0))   # through (M6x40: 16 engaged)
    t += hole_tools([(-75, y, YS_Z + dz) for y in (-10, 10) for dz in (-18, 18)], CLR["M6"], 16, (1, 0, 0),
                    cb_d=CB["M6"][0], cb_h=CB["M6"][1])
    return cut_all(b, t)


B.add("Y_NUT_ADAPTER", y_adapter(), YL, color="alu_anod", sub=S_Y, typ="custom", mat=AL6082)
for y, z in ADP_SCREWS:
    fast("ISO 4762 M6x40", (CAR_X[0] + CB["M6"][1], y, z), (-1, 0, 0), "Y_ADP_M6x40", S_Y, fl=YL)
for y in (-10, 10):
    for dz in (-18, 18):
        fast("ISO 4762 M6x20", (-75 + CB["M6"][1], y, YS_Z + dz), (-1, 0, 0), "Y_HS_M6x20", S_Y, fl=YL)
nut_set("Y_Y_", S_Y, YL, frame((YS_X, -20.0, YS_Z), (0, 0, -1), (0, 1, 0)))

zrails = {}
for sy in (-1, 1):
    nm = "Y_ZRAIL_" + ("L" if sy < 0 else "R")
    zrails[sy] = rail_set(nm, S_Y, YL, (CAR_X[0], sy * ZR_Y, ZRAIL_Z0), (0, 0, 1), (-1, 0, 0), ZRAIL_L,
                          P.rail_holes(ZRAIL_L))

# Z screw: BF at the bottom, BK at the top, motor on a bracket on the carriage top
ZS_Z0 = ZSUP_Z["BF"] - 20 + 3.4         # 348.4
ZS_L = 878.0 - ZS_Z0
screw_axis("SCREW_Z", "Y_Z_", S_Y + "/Z ball screw", YL, ZS_L, (ZS_X, 0, ZS_Z0), (0, 0, 1), (1, 0, 0))
sup_z = frame((0, 0, 0), (0, -1, 0), (0, 0, -1))     # y = -X, z = -Z
bf_set("Y_Z_", S_Y, YL, move((ZS_X, 0, ZSUP_Z["BF"])) * sup_z)
bk_set("Y_Z_", S_Y, YL, move((ZS_X, 0, ZSUP_Z["BK"])) * sup_z)
if D_FAST:
    for k, (zz, th) in (("BK", (ZSUP_Z["BK"], 25.0)), ("BF", (ZSUP_Z["BF"], 20.0))):
        back = CAR_X[1] + (YCH_LEG_T if k == "BK" else 0.0)     # BK: also through the Y chain bracket leg
        code = "ISO 4762 M5x65" if k == "BK" else "ISO 4762 M5x55"
        for dy in (-23, 23):
            B.std(code, (ZS_X - 20 + CB["M5"][1], dy, zz - th / 2), (-1, 0, 0), base=f"Y_Z_{k}_{code[-5:]}", sub=S_Y,
                  frame_loc=YL)
            B.std("ISO 4032 M5", (back, dy, zz - th / 2), (1, 0, 0), base=f"Y_Z_{k}_NUT_M5", sub=S_Y, frame_loc=YL)

BR_Z = (CAR_Z[1], CAR_Z[1] + 15.0)


@cached_part
def motor_bracket():
    b = box(-150, -75, -100, 100, *BR_Z).edges("|Z").chamfer(2.5)
    t = hole_tools([(-90, sy * 45, BR_Z[1]) for sy in (-1, 1)], CLR["M6"], 15, (0, 0, -1))
    t.append(cyl(15.0, 20, (ZS_X, 0, BR_Z[0] - 1), (0, 0, 1)))
    t += hole_tools([(ZS_X + mx, my, BR_Z[1]) for mx, my in P.MOUNT_SCREWS], TAP["M6"], 14, (0, 0, -1))
    t += hole_tools([(-142, -70, BR_Z[1])], 12.5, 15, (0, 0, -1))
    t += hole_tools([(-140, 80 + dy, BR_Z[1]) for dy in (-10, 10)], TAP["M5"], 12, (0, 0, -1))   # Z chain hanger
    return cut_all(b, t)


B.add("Y_MOTOR_BRACKET", motor_bracket(), YL, color="alu_dark", sub=S_Y, typ="custom", mat=AL5083)
for sy in (-1, 1):
    fast("ISO 4762 M6x30", (-90, sy * 45, BR_Z[1]), (0, 0, 1), "Y_BR_M6x30", S_Y, fl=YL)
motor_set("Y_Z_", S_Y, YL, (ZS_X, 0, BR_Z[1]), (0, 0, 1), (1, 0, 0), brake=True)   # Z holds the slide unpowered

# =============================================================== Z slide (frame ZL: Z relative to ZP)
ZPL_X = (-155.0, -135.0)
ZPL_H = 350.0
ZBLK_Z = (60.0, 290.0)
ZB_HOLES = [(sy * ZR_Y + dy, zb + dz) for sy in (-1, 1) for zb in ZBLK_Z for dy in (-16, 16) for dz in (-18, 18)]
SP_X = -215.0
HOLDER_H = 60.0


@cached_part
def z_plate():
    b = box(ZPL_X[0], ZPL_X[1], -CAR_W, CAR_W, 0, ZPL_H).edges("|X").chamfer(2.5)
    t = hole_tools([(ZPL_X[0], y, z) for y, z in ZB_HOLES], CLR["M5"], 20, (1, 0, 0), cb_d=CB["M5"][0], cb_h=CB["M5"][1])
    t += hole_tools([(ZPL_X[0], dy, z) for dy in (-18, 18) for z in (160, 180)], CLR["M6"], 20, (1, 0, 0))
    t += hole_tools([(ZPL_X[1], dy, z) for dy in (-40, 40) for z in (15, 45)], CLR["M6"], 20, (-1, 0, 0))
    t.append(box(ZPL_X[0] - 1, ZPL_X[0] + 6, -40, 40, 220, 330).edges("|X").fillet(8).val())    # front pocket
    t += hole_tools([(ZPL_X[0], 80 + dy, 342.5) for dy in (-8, 8)], TAP["M5"], tap_depth("M5"), (1, 0, 0))   # Z chain end (front)
    return cut_all(b, t)


B.add("Z_PLATE", z_plate(), ZL, color="alu_dark", sub=S_Z, typ="custom", mat=AL5083)
for sy in (-1, 1):
    for zb in ZBLK_Z:
        nm = f"Z_BLK_{'L' if sy < 0 else 'R'}{'LO' if zb < 100 else 'UP'}"
        block_set(nm, S_Z, zrails[sy], ZP + zb - ZRAIL_Z0)
for y, z in ZB_HOLES:
    fast("ISO 4762 M5x25", (ZPL_X[0] + CB["M5"][1], y, z), (-1, 0, 0), "Z_BLK_M5x25", S_Z, fl=ZL)
nut_set("Z_Z_", S_Z, ZL, frame((ZS_X, 0, 150.0), (0, 1, 0), (0, 0, 1)))
for dy in (-18, 18):
    for z in (160, 180):
        fast("ISO 4762 M6x30", (ZPL_X[0], dy, z), (-1, 0, 0), "Z_HS_M6x30", S_Z, fl=ZL)


@cached_part
def spindle_holder():
    b = box(-275, ZPL_X[0], -60, 60, 0, HOLDER_H).edges("|Z").chamfer(4.0)
    t = [cyl(P.SP_D / 2, HOLDER_H + 2, (SP_X, 0, -1)), box(-276, SP_X - 30, -1.0, 1.0, -1, HOLDER_H + 1).val()]
    t += hole_tools([(-265, 60, z) for z in (15, 45)], CLR["M6"], 60, (0, -1, 0), cb_d=CB["M6"][0], cb_h=CB["M6"][1])
    t += hole_tools([(-265, 0, z) for z in (15, 45)], TAP["M6"], 22, (0, -1, 0), start_out=1.5)
    t += hole_tools([(ZPL_X[0], dy, z) for dy in (-40, 40) for z in (15, 45)], TAP["M6"], tap_depth("M6"), (-1, 0, 0))
    return cut_all(b, t)


B.add("Z_SPINDLE_HOLDER", spindle_holder(), ZL, color="alu_anod", sub=S_Z, typ="custom", mat=AL6082)
for z in (15, 45):
    fast("ISO 4762 M6x70", (-265, 60 - CB["M6"][1], z), (0, 1, 0), "Z_HOLDER_CLAMP_M6x70", S_Z, fl=ZL)
for dy in (-40, 40):
    for z in (15, 45):
        fast("ISO 4762 M6x35", (ZPL_X[1], dy, z), (1, 0, 0), "Z_HOLDER_M6x35", S_Z, fl=ZL)

sp = proto("spindle", P.spindle_parts)
spl = ZL * move((SP_X, 0, -50.0))
B.add("Z_SPINDLE_BODY", sp["body"], spl, color="spindle", sub=S_SP, typ="purchased", std="2.2 kW ER20 water cooled Ø80")
B.add("Z_SPINDLE_TOP", sp["top"], spl, color="alu_dark", sub=S_SP, typ="purchased")
for i, a in enumerate((90, 270)):
    c = 18 * math.sin(math.radians(a))
    B.add(f"Z_SPINDLE_FITTING_{i + 1}", sp["fitting"], spl * move((0, c, 212.0)), color="brass", sub=S_SP, typ="purchased",
          std="G1/8 hose barb 8 mm")
B.add("Z_SPINDLE_PLUG", sp["plug"], spl * frame((-40.0, 0, 170.0), (0, 1, 0), (-1, 0, 0)), color="black", sub=S_SP,
      typ="electrical", std="GX16-4")
for k, col in (("rotor", "steel"), ("nut", "steel"), ("collet", "steel_dark"), ("tool", "yellow")):
    B.add("SPR_" + k.upper(), sp[k], spl, color=col, sub=S_SP + "/Rotor", typ="purchased" if k != "tool" else "other",
          std={"nut": "ER20 nut", "collet": "ER20 6 mm", "tool": "end mill Ø6 x 50"}.get(k))

# =============================================================== energy chains
# Every chain: a whole number of links between two end brackets that are bolted to the machine (fixed end to the
# frame / the carrier, moving end to the moving axis); the bend sits where the link count puts it.
LINK_XY = dict(pitch=CHAIN_PITCH, inner_w=40.0, outer_h=28.0, plate_t=2.8)
LINK_Z = dict(pitch=25.0, inner_w=25.0, outer_h=20.0, plate_t=2.2)
LINK = proto("link_xy", P.chain_link_parts, *LINK_XY.values())
LINKZ = proto("link_z", P.chain_link_parts, *LINK_Z.values())
END_L = {"xy": 30.0, "z": 25.0}


CHAINS = []   # for parts.json "chains": the viewer lays the links out again when an axis moves


def chain(prefix, sub, fl, path, link, spec, cables, ends, drive, carrier, shift, chain_color="black"):
    """Links, end brackets and cables. ends = ((name, holes, sub), (name, holes, sub)) for the fixed and the
    moving end; holes in the bracket frame (x outwards, y across, flange on -z). drive: joint that moves the
    moving end, carrier: joint that carries the whole chain, shift: the frame fl as an offset. Returns the end frames."""
    if not D_FAST:
        return None
    frames, pv = path.link_frames()
    links = []
    for i, (a, d, z) in enumerate(frames):
        links.append([f"{prefix}LINK{i + 1:02d}_{k}" for k in (("R", "L", "BART", "BARB") if D_FULL else ("R", "L"))])
        for flip, side in ((False, "R"), (True, "L")):
            B.add(f"{prefix}LINK{i + 1:02d}_{side}", link["side"], fl * link_loc(a, d, z, flip), color=chain_color, sub=sub,
                  typ="other", std="energy chain", mat="PA6 GF")
        if D_FULL:
            for flip, side in ((False, "T"), (True, "B")):
                B.add(f"{prefix}LINK{i + 1:02d}_BAR{side}", link["bar"], fl * link_loc(a, d, z, flip), color="grey",
                      sub=sub, typ="other", mat="PA6")
    key = "z" if spec is LINK_Z else "xy"
    ef = path.end_frames()
    for (nm, holes, esub), (o, x, z), fixed in zip(ends, ef, (True, False)):
        part = proto(("chend", key, fixed, tuple(holes)), P.chain_end_part, *spec.values(), END_L[key], fixed, holes)
        B.add(nm, part, fl * frame(o, x, z), color=chain_color, sub=esub, typ="other", std="energy chain end bracket",
              mat="PA6 GF")
    if D_FULL:
        for j, (r, yo) in enumerate(cables):
            B.add(f"CABLE_{prefix}{j + 1}", wp(path.cable(r, yo, END_L[key])), fl, color="cable", sub=sub + "/Cables",
                  typ="electrical")
    CHAINS.append({"name": prefix.rstrip("_"), "drive": drive, "carrier": carrier,
                   "O": [path.O[i] + shift[i] for i in range(3)], "U": list(path.U), "W": list(path.W),
                   "R": path.R, "pitch": path.pitch, "n": path.n, "u_f": path.u_f, "u_m": path.u_m, "links": links,
                   "cables": [f"CABLE_{prefix}{j + 1}" for j in range(len(cables))] if D_FULL else []})
    return ef


def end_pt(ef, p):
    o, x, z = ef
    return local_pt(o, x, z, p)


# X chain: lower run in a trough along the left beam, moving end under the left gantry foot.
# Flanges 3 mm: fixed one on the trough bottom (Z 66..69), moving one under the foot plate (Z 247..250).
CX_Y = -600.0
CX_Z0 = 66.0 + 3.0 + LINK_XY["outer_h"] / 2          # lower run centre 83
CX_N = 25                                            # links
cx = ChainPath(215.0, XG, CX_N, CHAIN_PITCH, CHAIN_R, (0, CX_Y, CX_Z0), (1, 0, 0), (0, 0, 1))
CX_FIX_HOLES = [(15.0, dy, "csk") for dy in (-10, 10)]       # through the trough, nuts below
CX_MOV_HOLES = [(15.0, dy, "csk") for dy in (-10, 10)]       # into tapped holes in the foot plate
CX_FIX_X = 215.0 + 15.0                                       # where the fixed flange screws are (world X)


TROUGH_R = 3.0  # X chain trough inner bend radius [mm] 2.5..5 (outer r + t = the brackets' inner radius)
TB_T = 4.0  # X trough bracket sheet thickness [mm] 3..6 (6 mm needs r 8: it would not fit the trough corner)


@cached_part
def x_trough():
    """Bent DC01 2 mm U: outer faces drawn (wall outside, bottom underside, wall outside), along X -400..260."""
    from cadtools import sheet
    p = sheet.Sheet([(CX_Y - 34, 110.0), (CX_Y - 34, 64.0), (CX_Y + 34, 64.0), (CX_Y + 34, 110.0)], t=2, width=660,
                    material="DC01", side=+1, r=TROUGH_R, name="CHX_TROUGH")
    for x in (-350, -100, 150):                 # local z = world X, centred at X -70
        p.hole(0, u=110.0 - 90.0, d=CLR["M5"], v=x + 70)
    for dy in (-10, 10):
        p.hole(1, u=34 + dy, d=CLR["M5"], v=CX_FIX_X + 70)
    return cq.Workplane("XY").add(p.shape(frame=((-70, 0, 0), (0, 1, 0), (0, 0, 1))))


def trough_bracket():
    """Bent S235 J: inner faces drawn (leg face to the trough, arm top under the trough, tab face on the trough
    wall); the leg's outer face stays on the beam (Y -485)."""
    from cadtools import sheet
    yi = -485.0 - TB_T
    p = sheet.Sheet([(yi, 135.0), (yi, 64.0), (-634.0, 64.0), (-634.0, 100.0)], t=TB_T, width=30, material="S235",
                    side=+1, r=TROUGH_R + 2, name="CHX_TROUGH_BRACKET")
    p.hole(0, u=135.0 - 115.0, d=CLR["M6"]).hole(2, u=90.0 - 64.0, d=CLR["M5"]).corners(3, end=0).corners(3, end=-1)
    return cq.Workplane("XY").add(p.shape(frame=((0, 0, 0), (0, 1, 0), (0, 0, 1))))


if D_FAST:
    B.add("CHX_TROUGH", x_trough(), IDENT, color="steel_dark", sub=S_CX, typ="custom", mat="DC01 2 mm")
    tb = proto("tbr", trough_bracket)
    for x in (-350, -100, 150):
        B.add(B.uname("CHX_TROUGH_BRACKET"), tb, move((x, 0, 0)), color="steel_dark", sub=S_CX, typ="custom", mat=STEEL)
        B.std("ISO 7380 M6x10", (x, -485 - TB_T, 115.0), (0, -1, 0), base="CHX_TB_M6x10", sub=S_CX)
        slot_nut_at(snut6, (x, -485, 115.0), (0, 1, 0), (0, 0, 1), "CHX_TB_SN_M6", S_CX)
        B.std("ISO 7380 M5x10", (x, -634 - TB_T, 90.0), (0, -1, 0), base="CHX_TB_M5x10", sub=S_CX)
        B.std("ISO 4032 M5", (x, -632, 90.0), (0, 1, 0), base="CHX_TB_NUT_M5", sub=S_CX)
ef = chain("CHX_", S_CX, IDENT, cx, LINK, LINK_XY, [(4.0, y) for y in (-14, -4, 6)] + [(4.5, 15.0)],
           (("CHX_END_FIXED", CX_FIX_HOLES, S_CX), ("G_CHX_END_MOVING", CX_MOV_HOLES, S_G)), "G_SIDE_L", None, (0, 0, 0))
if ef:
    for x, y, _ in CX_FIX_HOLES:
        p = end_pt(ef[0], (x, y, -LINK_XY["outer_h"] / 2))
        B.std("ISO 10642 M5x10", p, (0, 0, 1), base="CHX_END_M5x10", sub=S_CX)
        B.std("ISO 4032 M5", (p[0], p[1], 64.0), (0, 0, -1), base="CHX_END_NUT_M5", sub=S_CX)
    for x, y, _ in CX_MOV_HOLES:
        p = end_pt(ef[1], (x, y, -LINK_XY["outer_h"] / 2))
        B.std("ISO 10642 M5x16", p, ef[1][2], base="G_CHX_END_M5x16", sub=S_G)

# Y chain: lower run in a tray on the gantry beam top, fixed bracket on the beam top beyond the tray end,
# moving bracket under an arm on the carriage back.
CY_Z0 = GB_Z0 + 200 + 3.0 + LINK_XY["outer_h"] / 2       # lower run centre 647
CY_FIX = 15.0                                            # fixed end pivot Y (beam top, beyond the tray)
CY_N = 19
cy = ChainPath(CY_FIX, YC, CY_N, CHAIN_PITCH, CHAIN_R, (0, 0, CY_Z0), (0, 1, 0), (0, 0, 1))
CY_FIX_HOLES = [(15.0, dy, "csk") for dy in (-10, 10)]       # into tapped holes in the beam top (between its slots)
CY_MOV_HOLES = [(15.0, dy, "csk") for dy in (-10, 10)]   # through the arm, nuts on top
TRAY_SCREWS_Y = (-330.0, -130.0)


@cached_part
def y_tray():
    """Extruded U profile (not bent): bottom 3 mm for the countersunk heads, walls 2 mm."""
    bot = box(-28.3, 28.3, -420, CY_FIX - 2, GB_Z0 + 200, GB_Z0 + 203)
    w = box(-28.3, -26.3, -420, CY_FIX - 2, GB_Z0 + 200, GB_Z0 + 225).union(box(26.3, 28.3, -420, CY_FIX - 2, GB_Z0 + 200, GB_Z0 + 225))
    return bot.union(w)


if D_FAST:
    tray = y_tray()
    from cadtools.parts import cut as std_cut
    for y in TRAY_SCREWS_Y:
        for x in (-20.0, 22.0):
            tray = std_cut(tray, "ISO 10642 M5x12", "csk", at=(x, y, GB_Z0 + 203), up=(0, 0, 1))
    # extruded U profile (bottom 3 for the countersunk heads, walls 2): not bent sheet, the csk screws on the beam
    # slots sit 0.9 mm from the wall, where a bent tray has its bend radius
    B.add("G_CHY_TRAY", tray, GL, color="alu", sub=S_CY, typ="custom", mat="EN AW-6060 T66 (extruded U 56.6x25x3/2)")
    for y in TRAY_SCREWS_Y:
        for x in (-20.0, 22.0):
            B.std("ISO 10642 M5x12", (x, y, GB_Z0 + 203), (0, 0, 1), base="G_CHY_M5x12", sub=S_CY, frame_loc=GL)
            slot_nut_at(snut5, (x, y, GB_Z0 + 200), (0, 0, -1), (1, 0, 0), "G_CHY_SN_M5", S_CY, fl=GL)
YCH_ARM_Z = (CY_Z0 + 2 * CHAIN_R + LINK_XY["outer_h"] / 2 + 3.0, CY_Z0 + 2 * CHAIN_R + LINK_XY["outer_h"] / 2 + 9.0)


def y_chain_bracket():
    """Machined T bracket (not bent: its holes sit in the bend zone of a sheet of this thickness)."""
    leg = box(-75, -75 + YCH_LEG_T, -50, 50, 800, 840)
    arm = box(-75, 26, -30, 30, *YCH_ARM_Z)
    t = hole_tools([(-69, dy, 825) for dy in (-40, 40)], CLR["M5"], 6, (-1, 0, 0))
    t += hole_tools([(-69, dy, ZSUP_Z["BK"] - 12.5) for dy in (-23, 23)], CLR["M5"], 6, (-1, 0, 0))   # Z BK through-bolts
    t += hole_tools([(dx, 15.0, YCH_ARM_Z[1]) for dx in (-10, 10)], CLR["M5"], 6, (0, 0, -1))
    return cut_all(leg.union(arm), t)


ef = chain("CHY_", S_CY, GL, cy, LINK, LINK_XY, [(4.0, y) for y in (-12, 0, 12)],
           (("G_CHY_END_FIXED", CY_FIX_HOLES, S_CY), ("Y_CHY_END_MOVING", CY_MOV_HOLES, S_Y)), "Y_CARRIAGE", "G_SIDE_L",
           (XG, 0, 0))
if ef:
    for x, y, _ in CY_FIX_HOLES:
        p = end_pt(ef[0], (x, y, -LINK_XY["outer_h"] / 2))
        B.std("ISO 10642 M5x16", p, (0, 0, 1), base="G_CHY_END_M5x16", sub=S_CY, frame_loc=GL)
    B.add("Y_CHY_BRACKET", proto("ychb", y_chain_bracket), YL, color="alu", sub=S_Y, typ="custom", mat=AL5083)
    for dy in (-40, 40):
        B.std("ISO 4762 M5x16", (-69, dy, 825), (1, 0, 0), base="Y_CHY_M5x16", sub=S_Y, frame_loc=YL)
    for x, y, _ in CY_MOV_HOLES:
        p = end_pt(ef[1], (x, y, -LINK_XY["outer_h"] / 2))
        B.std("ISO 10642 M5x16", p, ef[1][2], base="Y_CHY_END_M5x16", sub=S_Y, frame_loc=GL)
        q = end_pt(ef[1], (x, y, -LINK_XY["outer_h"] / 2 - 3.0 - 6.0))     # flange 3 + arm 6
        B.std("ISO 4032 M5", q, tuple(-c for c in ef[1][2]), base="Y_CHY_END_NUT_M5", sub=S_Y, frame_loc=GL)

# Z chain: fixed bracket on a hanger from the motor bracket, moving bracket on the Z plate front
CZ_R = 40.0
CZ_B = ZPL_X[0] - 3.0 - LINK_Z["outer_h"] / 2            # run on the Z plate (moving): X -168
CZ_A = CZ_B - 2 * CZ_R                                   # run on the hanger (fixed): X -248
CZ_Y = 80.0
CZ_N = 15
CZ_TOP = 832.0
CZ_MOV_Z = 330.0                                        # moving pivot above the Z plate bottom
cz = ChainPath(CZ_TOP, ZP + CZ_MOV_Z, CZ_N, LINK_Z["pitch"], CZ_R, (CZ_A, CZ_Y, 0), (0, 0, 1), (1, 0, 0))
CZ_HOLES = [(12.5, dy, "csk") for dy in (-8, 8)]   # countersunk from inside the brackets
HANG_X = CZ_A - LINK_Z["outer_h"] / 2 - 3.0              # hanger inner face (on the bracket flange)
HANG_T = 4.0  # Z chain hanger sheet thickness [mm] 3..6 (6 mm: chain holes too close to the bend)


def z_hanger():
    """Hanger: bent 6 mm sheet (laser + press brake): horizontal leg on the motor bracket top, 90 deg bend, vertical
    leg down to the fixed chain bracket. Drawn on the outer face (top, then the outside of the vertical leg)."""
    from cadtools import sheet
    top = BR_Z[1] + HANG_T
    p = sheet.Sheet([(-130, top), (HANG_X - HANG_T, top), (HANG_X - HANG_T, CZ_TOP - 6)], t=HANG_T, width=34,
                    material="AL5083",
                    side=+1, name="Y_CHZ_HANGER")
    for dy in (-10, 10):                       # local z of the polyline plane = -Y
        p.hole(0, u=10, d=CLR["M5"], v=-dy)
    for dy in (-8, 8):
        p.hole(1, u=top - (CZ_TOP + 12.5), d=CLR["M5"], v=-dy)
    p.corners(3, end=0).corners(3, end=-1)
    return cq.Workplane("XY").add(p.shape(frame=((0, CZ_Y, 0), (1, 0, 0), (0, 0, 1))))


ef = chain("CHZ_", S_CZ, YL, cz, LINKZ, LINK_Z, [(3.0, y) for y in (-6, 6)],
           (("Y_CHZ_END_FIXED", CZ_HOLES, S_Y), ("Z_CHZ_END_MOVING", CZ_HOLES, S_Z)), "Z_PLATE", "Y_CARRIAGE",
           (XG, YC, 0))
if ef:
    B.add("Y_CHZ_HANGER", proto("zhanger", z_hanger), YL, color="alu", sub=S_Y, typ="custom", mat=AL5083)
    for dy in (-10, 10):
        B.std("ISO 4762 M5x16", (-140, CZ_Y + dy, BR_Z[1] + HANG_T), (0, 0, 1), base="Y_CHZ_M5x16", sub=S_Y, frame_loc=YL)
    r = LINK_Z["outer_h"] / 2
    for x, y, _ in CZ_HOLES:
        B.std("ISO 10642 M5x16", end_pt(ef[0], (x, y, -r)), ef[0][2], base="Y_CHZ_END_M5x16", sub=S_Y, frame_loc=YL)
        B.std("ISO 4032 M5", end_pt(ef[0], (x, y, -r - 3.0 - HANG_T)), tuple(-c for c in ef[0][2]), base="Y_CHZ_END_NUT_M5",
              sub=S_Y, frame_loc=YL)
        B.std("ISO 10642 M5x16", end_pt(ef[1], (x, y, -r)), ef[1][2], base="Z_CHZ_END_M5x16", sub=S_Z, frame_loc=YL)

# =============================================================== limit sensors
SENSOR = "SENSOR M12x80"          # library part: M12x1 body, sensing cap inside the thread
SENSOR_NUT = "SNUT M12x1"           # the sensor's own thin nut (s 17, m 4)
NUT12_M = 4.0


def sensor_set(name, sub, fl, face_o, axis, nuts_at):
    sl = fl * frame(face_o, (1, 0, 0) if abs(axis[0]) < 0.9 else (0, 1, 0), axis)
    a = lib_anchor(SENSOR, "face")
    B.add(name, lib(SENSOR), sl * move((-a[0], -a[1], -a[2])), sub=sub, typ="electrical", std=SENSOR + " PNP NO")
    for z in nuts_at:
        B.std(SENSOR_NUT, (0, 0, z), (0, 0, 1), base=name + "_NUT_M12", sub=sub, frame_loc=sl)


def x_sensor_bracket():
    """Bent S235 3 mm L: outer faces drawn (leg on the beam at Y 485, top of the sensor arm at Z 173)."""
    from cadtools import sheet
    p = sheet.Sheet([(485.0, 95.0), (485.0, 173.0), (610.0, 173.0)], t=3, width=30, material="S235", side=-1,
                    name="SENS_X_BRACKET")
    p.hole(0, u=115.0 - 95.0, d=CLR["M6"]).hole(1, u=590.0 - 485.0, d=12.5).corners(4, end=0).corners(4, end=-1)
    return cq.Workplane("XY").add(p.shape(frame=((0, 0, 0), (0, 1, 0), (0, 0, 1))))


xsb = proto("xsb", x_sensor_bracket)
for i, sx in enumerate((-300.0, 730.0)):
    nm = f"SENS_X_{'MIN' if i == 0 else 'MAX'}"
    B.add(nm + "_BRACKET", xsb, move((sx, 0, 0)), color="steel", sub=S_XR, typ="custom", mat=STEEL)
    sensor_set(nm, S_XR, IDENT, (sx, 590.0, 245.0), (0, 0, -1), (245 - 173 - NUT12_M, 245 - 170))
    fast("ISO 7380 M6x12", (sx, 488.0, 115.0), (0, 1, 0), nm + "_M6x12", S_XR)
    slot_nut_at(snut6, (sx, 485.0, 115.0), (0, -1, 0), (0, 0, 1), nm + "_SN_M6", S_XR)




def x_flag():
    """Bent S235 3 mm L: outer faces drawn (leg on the gantry foot at Y 565, underside of the flag at Z 247)."""
    from cadtools import sheet
    p = sheet.Sheet([(565.0, 270.0), (565.0, 247.0), (610.0, 247.0)], t=3, width=30, material="S235", side=+1,
                    name="G_SENS_X_FLAG")
    for dx in (-8, 8):
        p.hole(0, u=270.0 - FLAG_HOLE_Z, d=CLR["M4"], v=dx)
    p.corners(3, end=0).corners(3, end=-1)
    return cq.Workplane("XY").add(p.shape(frame=((0, 0, 0), (0, 1, 0), (0, 0, 1))))


B.add("G_SENS_X_FLAG", proto("xflag", x_flag), GL, color="steel", sub=S_G, typ="custom", mat=STEEL)
for dx in (-8, 8):
    fast("ISO 7380 M4x12", (dx, 568.0, FLAG_HOLE_Z), (0, 1, 0), "G_FLAG_M4x12", S_G, fl=GL)
for side in (-1, 1):
    nm = f"G_SENS_Y_{'L' if side < 0 else 'R'}"
    sensor_set(nm, S_G, GL, (-90.0, side * 414.0, 400.0), (0, side, 0), (435 - 414 - NUT12_M, 455 - 414))
sensor_set("Y_SENS_Z", S_Y, YL, (-142.0, -70.0, 824.0), (0, 0, 1), (BR_Z[0] - NUT12_M - 824.0, BR_Z[1] - 824.0))

# =============================================================== export
OUT = os.environ.get("FREZKA_OUT") or os.path.join(HERE, "frezka.step")   # bench.py builds elsewhere
apply_colors(B.assy)
B.assy.export(OUT)

# parts.json: what the builder knows + the moving parts (the PC derives the joints from these words)
import json  # noqa: E402

info = dict(B.info)
# nested axes go through "on" (a part another moving part carries by "with" loses its own joint)
GANTRY_WITH = ["G_"]          # chains are laid out by the viewer (parts.json "chains")
info["G_SIDE_L"] = {**info["G_SIDE_L"], "motion": {"type": "slide", "axis": "X", "range": [-X_POS, X_TRAVEL - X_POS],
                                                   "with": GANTRY_WITH, "group": "X axis"}}
info["Y_CARRIAGE"] = {**info["Y_CARRIAGE"], "motion": {"type": "slide", "axis": "Y", "range": [-Y_POS, Y_TRAVEL - Y_POS],
                                                       "on": "G_SIDE_L", "with": ["Y_"],
                                                       "group": "Y axis"}}
info["Z_PLATE"] = {**info["Z_PLATE"], "motion": {"type": "slide", "axis": "Z", "range": [-Z_POS, Z_TRAVEL - Z_POS],
                                                 "on": "Y_CARRIAGE", "with": ["Z_"], "group": "Z axis"}}
info["SPR_ROTOR"] = {**info["SPR_ROTOR"], "motion": {"type": "rotate", "axis": "Z", "on": "Z_PLATE", "with": ["SPR_"],
                                                     "group": "Spindle"}}
for scr, on, pre in (("SCREW_XL", None, "XL_"), ("SCREW_XR", None, "XR_"), ("SCREW_Y", "G_SIDE_L", "G_Y_"),
                     ("SCREW_Z", "Y_CARRIAGE", "Y_Z_")):
    m = {"type": "rotate", "with": [pre + "CPL_", pre + "MOTOR_SHAFT", pre + "BK_KM1", pre + "BK_SLEEVE"],
         "group": "Ball screws"}
    if on:
        m["on"] = on
    info[scr] = {**info[scr], "motion": m}
info["WORKPIECE"] = {**info["WORKPIECE"], "motion": "free"}
info["WRENCH_ER20"] = {**info["WRENCH_ER20"], "motion": "free"}
with open(os.path.splitext(OUT)[0] + ".parts.json", "w", encoding="utf-8") as f:
    json.dump({"parts": info, "chains": CHAINS}, f, indent=1, ensure_ascii=False)
print(f"[frezka] {len(B.info)} parts, DETAIL {DETAIL}")

# --- design intent ---
expect("TABLE_BAR_1").size(TABLE_L, BAR_W, BAR_H)
expect("X_RAIL_L").size(RAIL_XL, 20, 17.5)
expect("SPR_TOOL").inside(xmin=-TABLE_L / 2, xmax=TABLE_L / 2, ymin=-400, ymax=400)
expect("SPR_TOOL", "WORKPIECE").clearance(min=0)
expect("Z_SPINDLE_BODY", "Z_SPINDLE_HOLDER").clearance(max=0.05)
expect("X_RAIL_L").holes(22, d=6.0)
expect("X_RAIL_L", "X_RAIL_R").clearance(min=2 * BEAM_Y - 20.5, max=2 * BEAM_Y - 19.5)
expect("SCREW_XL", "G_XL_NUT").clearance(min=0.05, max=0.5)
expect("TABLE_BAR_1", "TABLE_BAR_8").clearance(min=595, max=605)
expect("CLAMP_STRAP").count(4)
expect.no_collisions()
