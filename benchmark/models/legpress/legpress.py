"""legpress - 45 degree plate-loaded leg press, 1:1, CAD4Ai test assembly at maximum detail (v3, gym machine).

Layout of commercial roller leg presses:
- two planar welded side frames (base beam, inclined rail, two posts, outrigger feet), mitred rounded RHS;
- sled on four flanged PU wheels (2 x 6203-2RS each) rolling on the rail head plates, rubber end stops;
- self-engaging safety: a pawl on the sled drops into a sawtooth rack between the rails whenever the sled goes
  down; two release handles (one cross shaft) beside the user's knees lift it, either hand;
- foot plate hinged at the bottom, tilt -10..+20 deg set by one spring index plunger at the right side;
- backrest on a welded pivot shaft in bronze bushings, angle 45..70 deg set by one index plunger beside the
  user's right hip (keyed index disc), no tools;
- weight horns with Olympic spring collars, upholstered pads with sewn seams.
Every screw is a joint (holes in all parts + washers + nut in one call). Exports legpress.cad4ai (+ parts.json).
"""
import json
import math
import os
import sys

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))  # stable CAD4Ai helpers (not the versioned plugin path)
from cadtools.expect import expect  # noqa: E402
from cadtools.parts import apply_colors  # noqa: E402

from lp_common import revolve_z  # noqa: E402
from lp_hw import (B, add3, add_hole, cyl, finalize, frame, joint, mul3, move, obox, pipe, plain_hole, reg, sub3,
                   tap_tool, unit, v, weld, wp)  # noqa: E402
from lp_geo import bent_tube, coil, pad, pipe_seg, rtube, sawtooth_rack, spring_collar, tombstone, trim  # noqa: E402

# --- Machine ---
INC_DEG = 45.0  # incline of the sled rails [deg] 40..50
SLED_S = 340.0  # sled position: centre of the lower wheels along the rail [mm] 182..645
FP_DEG = 0.0  # foot plate tilt, top away from the user positive, steps of 10 [deg] -10..20
BACK_DEG = 55.0  # backrest angle from horizontal, steps of 5 [deg] 45..70
PLATES_N = 4  # weight plates per side [-] 0..5

# --- derived layout (fixed numbers on purpose) ---
CA, SA = math.cos(math.radians(INC_DEG)), math.sin(math.radians(INC_DEG))
UX = (CA, 0.0, SA)                 # along the rails, rising towards +X
NZ = (-SA, 0.0, CA)                # rail normal (up / back)
YA = (0.0, 1.0, 0.0)
RP0 = (200.0, 330.0)               # start of the rail head plane (X, Z)
RY = 290.0                         # rails (and side frames) at Y = +-RY
PLATE_T = 12.0                     # rail head plate, the wheels run on it
TUBE_N = PLATE_T + 40.0            # rail tube centre below the rail plane


def Q(s, n=0.0, y=0.0):
    """Point in the rail frame: s along the rails, n along the rail normal (0 = top of the rail head), y lateral."""
    return (RP0[0] + s * UX[0] + n * NZ[0], y, RP0[1] + s * UX[2] + n * NZ[2])


def QS(sn, y=0.0):
    return Q(sn[0], sn[1], y)


def rot_sn(p, deg):
    """Rotate an (s, n) vector counter-clockwise (from +s towards +n)."""
    a = math.radians(deg)
    return (p[0] * math.cos(a) - p[1] * math.sin(a), p[0] * math.sin(a) + p[1] * math.cos(a))


def sn_dir(d):
    return add3(mul3(UX, d[0]), NZ, d[1])


def bx(x0, x1, y0, y1, z0, z1):
    return cq.Solid.makeBox(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), v(min(x0, x1), min(y0, y1), min(z0, z1)))


def y_prism(pts_xz, y0, t):
    """Plate in a vertical plane: polygon of world (x, z) points, thickness t from y0 along +Y."""
    w = cq.Wire.makePolygon([v(x, y0, z) for x, z in pts_xz], close=True)
    return cq.Solid.extrudeLinear(cq.Face.makeFromWires(w), v(0, t, 0))


def ydisc(c, r, y0, t):
    return cq.Solid.makeCylinder(r, t, v(c[0], y0, c[2]), v(0, 1, 0))


def sector_pts(c, holes, R=135.0, margin=14.0, n=24):
    """Pie polygon (2D points) around c covering the hole directions +- margin (angles unwrapped)."""
    a_ref = math.degrees(math.atan2(holes[0][1] - c[1], holes[0][0] - c[0]))
    rel = [((math.degrees(math.atan2(h[1] - c[1], h[0] - c[0])) - a_ref + 180.0) % 360.0) - 180.0 for h in holes]
    a0, a1 = a_ref + min(rel) - margin, a_ref + max(rel) + margin
    return [(c[0], c[1])] + [(c[0] + R * math.cos(math.radians(a)), c[1] + R * math.sin(math.radians(a)))
                             for a in [a0 + (a1 - a0) * i / n for i in range(n + 1)]]


def side(sy):
    return "L" if sy < 0 else "R"


S_FR, S_RK, S_SL, S_W = "Frame", "Frame/Safety rack", "Sled", "Sled/Weights"
S_FP, S_SR, S_SE, S_BK, S_WH = "Sled/Foot plate", "Sled/Safety release", "Seat", "Backrest", "Transport wheels"
STEEL, FRAME_C, SLED_C = "S355", "steel_dark", "red"

# =============================================================== side frames: base beam, rail, 2 posts, outriggers
BEAM_X0, BEAM_X1 = -1100.0, 1220.0
POST_X = (600.0, 1120.0)
OUT_X = (-1030.0, 1150.0)
FEET = [(-1030.0, 445.0), (1150.0, 445.0), (200.0, RY)]          # (X, |Y|)
TUBE_S1 = 1290.0
PL_S0, PL_S1 = -60.0, 1280.0
FR_TOP = 105.0                                                    # top of the floor cross tubes
WX, WZ = 1240.0, 75.0                                             # transport wheel axle (X, Z)


def frn(sy):
    return f"FR_SIDE_{side(sy)}"


def side_frame(sy):
    y = sy * RY
    parts = [rtube((BEAM_X0, y, 90), (BEAM_X1, y, 90), 60, 100, 4, (0, 1, 0)),
             trim(rtube(Q(-420, -TUBE_N, y), Q(TUBE_S1, -TUBE_N, y), 60, 80, 4, YA), (0, 0, 140), (0, 0, -1)),
             obox(Q((PL_S0 + PL_S1) / 2, -PLATE_T / 2, y), UX, NZ, PL_S1 - PL_S0, 60, PLATE_T)]
    for X in POST_X:
        parts.append(trim(rtube((X, y, 140), (X, y, X + 250), 80, 60, 4, (1, 0, 0)), Q(0, -(TUBE_N + 40)), NZ))
    for X in OUT_X:
        parts.append(rtube((X, sy * 320, 70), (X, sy * 480, 70), 60, 60, 4, (1, 0, 0)))
    for X, ay in FEET:
        parts.append(bx(X - 30, X + 30, sy * ay - 30, sy * ay + 30, 28, 40))   # foot pad plate = profile width (60)
    parts.append(bx(1180.0, 1188.0, sy * 400.0, sy * 470.0, 40.0, 100.0))                  # transport wheel fork
    for yy in (419.0, 455.0):
        y0 = sy * yy if sy > 0 else -yy - 6.0
        parts.append(ydisc((WX, 0, WZ), 20.0, y0, 6.0))
        parts.append(bx(1186.0, WX, y0, y0 + 6.0, WZ - 20.0, WZ + 20.0))
    return weld(*parts)


for sy in (-1, 1):
    reg(frn(sy), (lambda sy=sy: side_frame(sy)), FRAME_C, S_FR, STEEL)

# levelling feet: rubber pad with a tapped insert on a DIN 976 stud, jam nut under the foot plate
FOOT_PAD_H, FOOT_PAD_R, FOOT_TAP = 17.0, 36.0, 12.0
for sy in (-1, 1):
    for k, (X, ay) in enumerate(FEET):
        nm = f"FR_FOOT_{side(sy)}{k + 1}"
        y = sy * ay
        pd = nm + "_PAD"
        reg(pd, (lambda X=X, y=y: cq.Solid.makeCylinder(FOOT_PAD_R, FOOT_PAD_H, v(X, y, 0), v(0, 0, 1))), "rubber", S_FR, "NBR")
        for t in tap_tool("M12", (X, y, FOOT_PAD_H), (0, 0, -1), FOOT_TAP):
            add_hole(pd, t)
        B.std("DIN 976 M12x70", (X, y, FOOT_PAD_H - FOOT_TAP), (0, 0, 1), base=nm + "_M12x70", sub=S_FR, anchor="bottom")
        B.std("ISO 4032 M12", (X, y, 28.0), (0, 0, -1), base=nm + "_NUT_M12", sub=S_FR, anchor="bottom")
        for t in tap_tool("M12", (X, y, 28.0), (0, 0, 1), 16.0):
            add_hole(frn(sy), t)

# floor cross tubes between the side frames (end plates, M10 through the beam with a sleeve)
CROSS_X = [-1030.0, -650.0, -150.0, 350.0, 1150.0]


def cross_name(X):
    return f"FR_CROSS_{CROSS_X.index(X) + 1}"


def cross_tube(cx):
    parts = [rtube((cx, -RY + 38, 75), (cx, RY - 38, 75), 60, 60, 3, (1, 0, 0))]
    for sy in (-1, 1):
        parts.append(bx(cx - 55, cx + 55, sy * (RY - 38), sy * (RY - 30), 45, 105))
    return weld(*parts)


for cx in CROSS_X:
    reg(cross_name(cx), (lambda cx=cx: cross_tube(cx)), FRAME_C, S_FR, STEEL)
    for sy in (-1, 1):
        for dx in (-45.0, 45.0):
            joint("M10", (cx + dx, sy * (RY + 30.0), 75.0), (0, sy, 0),
                  [(frn(sy), 4.0, "clr"), (None, 52.0, "sleeve"), (frn(sy), 4.0, "clr"), (cross_name(cx), 8.0, "clr")],
                  "FR_JOINT", S_FR)

# cross bars between the rails (end plates, M10 through the rail tube with a sleeve)
IF_CROSS_S = [30.0, 400.0, 800.0, 1150.0]


def if_cross(s_):
    parts = [rtube(Q(s_, -TUBE_N, -RY + 38), Q(s_, -TUBE_N, RY - 38), 60, 60, 4, UX)]
    for sy in (-1, 1):
        parts.append(obox(Q(s_, -TUBE_N, sy * (RY - 34)), UX, NZ, 120, 8, 60))
    return weld(*parts)


for k, s_ in enumerate(IF_CROSS_S):
    xn = f"FR_RAILX_{k + 1}"
    reg(xn, (lambda s_=s_: if_cross(s_)), FRAME_C, S_FR, STEEL)
    for sy in (-1, 1):
        for ds in (-45.0, 45.0):
            joint("M10", Q(s_ + ds, -TUBE_N, sy * (RY + 30.0)), (0, sy, 0),
                  [(frn(sy), 4.0, "clr"), (None, 52.0, "sleeve"), (frn(sy), 4.0, "clr"), (xn, 8.0, "clr")], "FR_RAILJ", S_FR)

# rubber end stops on the rail heads (the wheels run against them), M8 into the head plate, heads sunk
STOP_BLK = (60.0, 44.0, 40.0)
for k, sb in enumerate((70.0, 1245.0)):
    for sy in (-1, 1):
        bn = f"FR_ENDSTOP_{k + 1}{side(sy)}"
        reg(bn, (lambda sb=sb, sy=sy: obox(Q(sb, STOP_BLK[2] / 2, sy * RY), UX, NZ, *STOP_BLK)), "orange", S_FR, "PU 85 Shore")
        for ds in (-17.0, 17.0):
            joint("M8", Q(sb + ds, STOP_BLK[2], sy * RY), NZ, [(bn, STOP_BLK[2], "clr"), (frn(sy), PLATE_T, "tap", 11.0)],
                  "FR_STOPSCR", S_FR, cb=(18.0, 14.0), eng=8.0)

# safety rack between the rails: sawtooth teeth every 50 mm (vertical face up the slope), on cross bars 1 + 2
RACK_S0, RACK_L, RACK_B, RACK_T, RACK_P = -40.0, 500.0, 30.0, 12.0, 50.0
RACK_N0 = -22.0                                                   # rack bottom = top of the rail cross bars
reg("FR_RACK", lambda: sawtooth_rack(Q(RACK_S0, RACK_N0, 0), UX, NZ, RACK_L, 40, RACK_B, RACK_T, RACK_P, 50.0),
    "steel", S_RK, "C45 induction hardened")
for k in (0, 1):
    for ds in (-12.0, 12.0):
        xn = f"FR_RAILX_{k + 1}"
        joint("M10", Q(IF_CROSS_S[k] + ds, RACK_N0 - 60.0, 0), mul3(NZ, -1),
              [(xn, 4.0, "clr"), (None, 52.0, "sleeve"), (xn, 4.0, "clr"), ("FR_RACK", RACK_B, "tap", 20.0)], "FR_RACKSCR", S_RK)


def rack_h(s):
    """Rack top (n) at s; -inf where there is no rack."""
    if s < RACK_S0 or s > RACK_S0 + RACK_L:
        return -1e9
    f = RACK_S0 + 50.0 + RACK_P * math.ceil((s - RACK_S0 - 50.0) / RACK_P)
    return RACK_N0 + RACK_B + RACK_T * (s - (f - RACK_P)) / RACK_P


# =============================================================== sled
C1 = SLED_S                    # lower wheel centre along the rails
C2 = C1 + 520.0                # upper wheel centre
SA_S = C1 - 130.0              # front cross tube (horns)
BEAM_N0, BEAM_H = 165.0, 60.0  # carriage beam centre n, height (n 135..195)
H_FP = (SA_S - 75.0, 150.0)    # foot plate hinge (s, n)
P_FP = (H_FP[0] - 110.0, H_FP[1])  # foot plate index pin (s, n)
S0 = (C1 - 100.0, 60.0)        # safety release shaft (s, n)
SPR_S = C1 - 137.0             # pawl spring

WHEEL_PROFILE = [(20, -44), (28, -44), (28, -38), (62, -38), (62, -32), (50, -32), (50, 32), (62, 32), (62, 38), (28, 38),
                 (28, 44), (20, 44), (20, 28), (17, 28), (17, -28), (20, -28)]


def lug_sn(cs, r, y0, t, box=None):
    """Disc of radius r around (s, n) cs, thickness t from y0, plus an optional (s0, s1, n0, n1) box."""
    parts = [cq.Solid.makeCylinder(r, t, v(*QS(cs, y0)), v(0, 1, 0))]
    if box:
        s0, s1, n0, n1 = box
        parts.append(obox(Q((s0 + s1) / 2, (n0 + n1) / 2, y0 + t / 2), UX, NZ, s1 - s0, t, n1 - n0))
    return parts


def sled_frame():
    parts = []
    for sy in (-1, 1):
        yc = sy * RY
        parts.append(rtube(Q(C1 - 160.0, BEAM_N0, yc), Q(C2 + 90.0, BEAM_N0, yc), 116, BEAM_H, 4, YA))     # carriage beam
        parts.append(obox(Q(SA_S, BEAM_N0, sy * 368.0), UX, NZ, 120, 16, 100))                             # horn end plate
        for c in (C1, C2):
            for sg in (-1, 1):
                parts.append(obox(Q(c, 62.5, yc + sg * 52.0), UX, NZ, 140, 12, 145))                       # wheel cheeks
        parts.append(obox(Q(S0[0], 85.0, sy * 242.0), UX, NZ, 60, 12, 100))                                # shaft bracket
    parts.append(rtube(Q(SA_S, BEAM_N0, -360), Q(SA_S, BEAM_N0, 360), 60, 60, 4, UX))
    parts.append(rtube(Q(C1 + 260.0, BEAM_N0, -RY + 58.0), Q(C1 + 260.0, BEAM_N0, RY - 58.0), 60, 60, 4, UX))
    fr = SA_S - 30.0                                                     # front face of the front cross tube
    parts += lug_sn(H_FP, 35.0, -314.0, 12.0, (H_FP[0], fr, 115.0, 185.0))                              # left hinge lug
    parts += lug_sn(H_FP, 35.0, 302.0, 12.0, (P_FP[0], fr, 125.0, 175.0))                               # right lug + index
    parts += lug_sn(P_FP, 28.0, 302.0, 12.0)
    parts.append(cq.Solid.makeCylinder(15.0, 8.0, v(*Q(SPR_S, BEAM_N0 - 38.0, 0)), v(*NZ)))             # spring cup
    return weld(*parts)


reg("SL_FRAME", sled_frame, SLED_C, S_SL, STEEL)
for sy in (-1, 1):
    plain_hole("SL_FRAME", 25.5, Q(S0[0], S0[1], sy * 248.0), (0, -sy, 0), 12.0)        # safety shaft bores
    plain_hole("SL_FRAME", 25.5, QS(H_FP, sy * 314.0), (0, -sy, 0), 12.0)                 # foot plate hinge bores

# wheels: flanged PU, 2 x 6203-2RS in the bore (circlips), M16 axle through both cheeks
for sy in (-1, 1):
    for k, c in enumerate((C1, C2)):
        yc = sy * RY
        W = Q(c, 50.0, yc)
        wn = f"SL_WHEEL_{side(sy)}{k + 1}"
        reg(wn, (lambda W=W: revolve_z(WHEEL_PROFILE).moved(frame(W, UX, YA))), "orange", S_SL, "PU 92 Shore on steel hub")
        for sg in (-1, 1):
            B.std("6203-2RS", (W[0], yc + sg * 34.0, W[2]), (0, 1, 0), base=wn + "_BRG", sub=S_SL, anchor="centre")
            B.std("DIN 472 40", (W[0], yc + sg * 40.0, W[2]), (0, sg, 0), base=wn + "_CLIP", sub=S_SL, anchor="bottom")
            add_hole(wn, pipe((W[0], yc + sg * 40.0, W[2]), (W[0], yc + sg * 41.85, W[2]), 21.25, 19.0))
        joint("M16", (W[0], yc + sy * 58.0, W[2]), (0, sy, 0),
              [("SL_FRAME", 12.0, "clr"), (None, 6.0, "sleeve"), (None, 12.0, "gap"), (None, 56.0, "sleeve"),
               (None, 12.0, "gap"), (None, 6.0, "sleeve"), ("SL_FRAME", 12.0, "clr")], "SL_AXLE", S_SL, head="ISO 4017")

# =============================================================== weights: horns, plates, spring collars
HORN_Y0, HORN_L, HORN_RO, HORN_RI = 388.0, 450.0, 25.0, 18.0
PL_T, PL_R, PL_GAP, PL_Y0 = 26.0, 225.0, 1.0, 407.0
hc = Q(SA_S, BEAM_N0, 0.0)
PLATE = wp(pipe((0, 0, 0), (0, PL_T, 0), PL_R, 25.5))
CAP_PLUG = wp(cq.Solid.makeCylinder(26.0, 6.0, v(0, 0, 0), v(0, 1, 0)).fuse(
    cq.Solid.makeCylinder(17.8, 20.0, v(0, -20.0, 0), v(0, 1, 0))))


def horn(sy):
    fl = obox(Q(SA_S, BEAM_N0, sy * (HORN_Y0 - 6.0)), UX, NZ, 120, 12, 100)
    pp = pipe(Q(SA_S, BEAM_N0, sy * HORN_Y0), Q(SA_S, BEAM_N0, sy * (HORN_Y0 + HORN_L)), HORN_RO, HORN_RI)
    return weld(fl, pp)


for sy in (-1, 1):
    hn = f"SL_HORN_{side(sy)}"
    reg(hn, (lambda sy=sy: horn(sy)), "steel", S_W, STEEL + " hard chrome")
    for ds in (-45.0, 45.0):
        for dn in (-35.0, 35.0):
            joint("M12", Q(SA_S + ds, BEAM_N0 + dn, sy * HORN_Y0), (0, sy, 0), [(hn, 12.0, "clr"), ("SL_FRAME", 16.0, "tap", 15.0)],
                  "SL_HORN", S_W, hw="spring", eng=12.0)
    end_y = sy * (HORN_Y0 + HORN_L)
    B.add(f"SL_HORNCAP_{side(sy)}", CAP_PLUG, move((hc[0], end_y, hc[2])) if sy > 0 else
          cq.Location(cq.Vector(hc[0], end_y, hc[2]), cq.Vector(0, 0, 1), 180), color="black", sub=S_W, typ="other")
    for j in range(PLATES_N):
        y0 = PL_Y0 + j * (PL_T + PL_GAP)
        loc = move((hc[0], y0, hc[2] - 0.5)) if sy > 0 else move((hc[0], -y0 - PL_T, hc[2] - 0.5))
        B.add(f"SL_PLATE_{side(sy)}{j + 1}", PLATE, loc, color="grey", sub=S_W, typ="custom", mat="EN-GJL-250")
    yf = PL_Y0 + PLATES_N * (PL_T + PL_GAP) - PL_GAP if PLATES_N else HORN_Y0
    cw, cg = spring_collar((hc[0], sy * (yf + 2.5), hc[2]), (0, sy, 0), HORN_RO)
    B.add(f"SL_COLLAR_{side(sy)}", wp(cq.Compound.makeCompound(list(cw.Solids()) + cg)), color="steel", sub=S_W,
          typ="purchased", mat="spring steel, PVC dipped grips")

# =============================================================== foot plate: hinge at the bottom, 1 index plunger
FP_ANGLES = (-10.0, 0.0, 10.0, 20.0)
ES2, EN2 = rot_sn((1.0, 0.0), -FP_DEG), rot_sn((0.0, 1.0), -FP_DEG)
ES, EN = sn_dir(ES2), sn_dir(EN2)


def fp(ls, ln, y=0.0):
    return Q(H_FP[0] + ls * ES2[0] + ln * EN2[0], H_FP[1] + ls * ES2[1] + ln * EN2[1], y)


def fp_holes():
    """(s, n) of the index holes in the plate sector at the current tilt (one per tilt setting)."""
    rel = (P_FP[0] - H_FP[0], P_FP[1] - H_FP[1])
    out = []
    for a in FP_ANGLES:
        r = rot_sn(rel, -(FP_DEG - a))
        out.append((H_FP[0] + r[0], H_FP[1] + r[1]))
    return out


def fp_frame():
    parts = [obox(fp(-25.0, 205.0), ES, EN, 10, 576, 450),
             pipe_seg(fp(0, 0, -300.0), fp(0, 0, 302.0), 24.0, 12.75)]
    for yb in (-200.0, 200.0):
        parts.append(rtube(fp(0, 20.0, yb), fp(0, 430.0, yb), 40, 40, 3, ES))
    parts.append(rtube(fp(0, 410.0, -180.0), fp(0, 410.0, 180.0), 40, 40, 3, ES))
    pts = sector_pts(H_FP, fp_holes())
    parts.append(y_prism([(QS(p)[0], QS(p)[2]) for p in pts], 290.0, 12.0))
    return weld(*parts)


reg("FP_FRAME", fp_frame, SLED_C, S_FP, STEEL)
add_hole("FP_FRAME", cyl(12.75, 20.0, QS(H_FP, 286.0), (0, 1, 0)))                   # pin bore through the sector
for h in fp_holes():
    plain_hole("FP_FRAME", 16.5, QS(h, 302.0), (0, -1, 0), 12.0)
reg("FP_PAD", lambda: obox(fp(-34.0, 205.0), ES, EN, 8, 560, 420), "black", S_FP, "NBR diamond tread on steel")
for k in range(-9, 10):                                                               # diamond tread grooves
    for sg in (-1, 1):
        dxy = unit(add3(EN, YA, sg))
        c = add3(fp(-37.0, 205.0), unit(add3(EN, YA, -sg)), k * 38.0)
        add_hole("FP_PAD", obox(c, dxy, ES, 900, 3, 2.5))
mES = mul3(ES, -1)
for ln in (60.0, 350.0):
    for y in (-230.0, 0.0, 230.0):
        add_hole("FP_PAD", cyl(6.0, 4.5, fp(-38.5, ln, y), ES))
        joint("M6", fp(-34.0, ln, y), mES, [("FP_PAD", 4.0, "clr"), ("FP_FRAME", 10.0, "tap", 9.0)], "FP_PADSCR", S_FP,
              head="ISO 7380", hw="none", eng=6.0)

# hinge pin (washer + circlip each end) and the index plunger on the right lug
reg("SL_FPPIN", lambda: cq.Solid.makeCylinder(12.5, 648.0, v(*QS(H_FP, -324.0)), v(0, 1, 0)), "steel", S_SL, "C45")
for sy in (-1, 1):
    add_hole("SL_FPPIN", pipe(QS(H_FP, sy * 318.0), QS(H_FP, sy * 319.3), 13.5, 11.95))
    B.std("ISO 7089 M24", QS(H_FP, sy * 314.0), (0, sy, 0), base="SL_FPPIN_W", sub=S_SL, anchor="bottom")
    B.std("DIN 471 25", QS(H_FP, sy * 318.0), (0, sy, 0), base="SL_FPPIN_CLIP", sub=S_SL, anchor="bottom")


def index_plunger(prefix, part_plate, p_axis, y_plate_out, t_plate, y_tip, sub):
    """Spring index plunger: threaded body M20 in the plate (axis along +Y), pin d16 to y_tip, mushroom knob."""
    yb = y_plate_out
    for t in tap_tool("M20", (p_axis[0], yb, p_axis[2]), (0, -1, 0), t_plate):
        add_hole(part_plate, t)
    body = f"{prefix}_BODY_M20x{int(t_plate)}"
    reg(body, (lambda: pipe((p_axis[0], yb - t_plate, p_axis[2]), (p_axis[0], yb, p_axis[2]), 10.0, 8.0).fuse(
        pipe((p_axis[0], yb, p_axis[2]), (p_axis[0], yb + 16.0, p_axis[2]), 15.0, 8.0)).clean()), "steel", sub, "11SMnPb30",
        typ="fastener")
    reg(f"{prefix}_PIN", (lambda: cq.Solid.makeCylinder(8.0, yb + 24.0 - y_tip, v(p_axis[0], y_tip, p_axis[2]), v(0, 1, 0))),
        "steel", sub, "hardened steel")
    knob = wp(cq.Solid.makeCylinder(18.0, 20.0, v(p_axis[0], yb + 24.0, p_axis[2]), v(0, 1, 0))).edges().fillet(4.0).val()
    reg(f"{prefix}_KNOB", (lambda knob=knob: knob), "red", sub, "PA6")


index_plunger("SL_FPLOCK", "SL_FRAME", QS(P_FP), 314.0, 12.0, 291.0, S_SL)

# =============================================================== safety release: pawl on a cross shaft, 2 handles
PAWL_L, NOSE_R, ALPHA_REF = 125.0, 6.0, 21.6


def pawl_alpha():
    for i in range(0, 900):
        a = i * 0.05
        cs = S0[0] - PAWL_L * math.cos(math.radians(a))
        cn = S0[1] - PAWL_L * math.sin(math.radians(a))
        top = max(rack_h(cs + d) for d in (-6.0, -4.0, -2.0, 0.0, 2.0, 4.0, 6.0))
        if cn - NOSE_R <= top + 0.3:
            return a
    return 45.0


ALPHA = pawl_alpha()
D_ROT = ALPHA - ALPHA_REF


def sr_pt(sn):
    """Point of the release mechanism drawn at ALPHA_REF, turned with the shaft to the actual pawl angle."""
    r = rot_sn((sn[0] - S0[0], sn[1] - S0[1]), D_ROT)
    return (S0[0] + r[0], S0[1] + r[1])


def pawl():
    d = (-math.cos(math.radians(ALPHA)), -math.sin(math.radians(ALPHA)))
    pn = (-d[1], d[0])
    nose = (S0[0] + PAWL_L * d[0], S0[1] + PAWL_L * d[1])
    poly = [(S0[0] + 15 * pn[0], S0[1] + 15 * pn[1]), (nose[0] + 6 * pn[0], nose[1] + 6 * pn[1]),
            (nose[0] - 6 * pn[0], nose[1] - 6 * pn[1]), (S0[0] - 15 * pn[0], S0[1] - 15 * pn[1])]
    arm = y_prism([(QS(p)[0], QS(p)[2]) for p in poly], -6.0, 12.0)
    hub = ydisc(QS(S0), 22.5, -12.0, 24.0)
    nz = ydisc(QS(nose), NOSE_R, -6.0, 12.0)
    return weld(arm, hub, nz)


reg("SR_PAWL", pawl, "steel", S_SR, "42CrMo4 hardened")
reg("SR_SHAFT", lambda: cq.Solid.makeCylinder(12.5, 700.0, v(*QS(S0, -350.0)), v(0, 1, 0)), "steel", S_SR, "C45")
add_hole("SR_PAWL", cyl(12.5, 30.0, QS(S0, -15.0), (0, 1, 0)))
for sy in (-1, 1):
    add_hole("SR_SHAFT", pipe(QS(S0, sy * 248.0), QS(S0, sy * 249.3), 13.5, 11.95))
    B.std("DIN 471 25", QS(S0, sy * 248.0), (0, sy, 0), base="SR_SHAFT_CLIP", sub=S_SR, anchor="bottom")
pin_d = (-math.sin(math.radians(ALPHA)), math.cos(math.radians(ALPHA)))             # across the shaft, in the s-n plane
PIN_DIR = sn_dir(pin_d)


def spring_pin(part_hub, y):
    c = QS(S0, y)
    p0 = add3(c, PIN_DIR, -22.5)
    for part in (part_hub, "SR_SHAFT"):
        add_hole(part, cyl(3.0, 47.0, add3(p0, PIN_DIR, -1.0), PIN_DIR))
    B.std("ISO 8752 6x45", p0, PIN_DIR, base=part_hub + "_SPIN", sub=S_SR, anchor="bottom")


spring_pin("SR_PAWL", 0.0)

HANDLE_SN = [(S0[0] - 90.0, 70.0), (S0[0] - 200.0, 260.0), (S0[0] - 420.0, 340.0)]
for sy in (-1, 1):
    hn = f"SR_HANDLE_{side(sy)}"
    yh = sy * 338.0
    pts_sn = [sr_pt(p) for p in HANDLE_SN]
    u0 = unit(sub3(QS(pts_sn[0]), QS(S0)))
    path = [add3(QS(S0, yh), u0, 22.0)] + [QS(p, yh) for p in pts_sn]

    def handle(sy=sy, path=path):
        hub = ydisc(QS(S0), 22.5, sy * 326.0 if sy > 0 else -350.0, 24.0)
        return weld(hub, bent_tube(path, 50.0, 12.5, 9.5))

    reg(hn, handle, "steel", S_SR, STEEL)
    add_hole(hn, cyl(12.5, 30.0, QS(S0, sy * 323.0 if sy > 0 else -353.0), (0, 1, 0)))
    spring_pin(hn, yh)
    ug = unit(sub3(path[-1], path[-2]))
    reg(f"SR_GRIP_{side(sy)}", (lambda path=path, ug=ug: pipe_seg(add3(path[-1], ug, -150.0), path[-1], 16.0, 12.5)),
        "rubber", S_SR, "NBR foam")
    reg(f"SR_GRIPCAP_{side(sy)}", (lambda path=path, ug=ug: cq.Solid.makeCylinder(16.0, 8.0, v(*path[-1]), v(*ug))),
        "black", S_SR, "PE")

# pawl spring (compression) between the spring cup under the front cross tube and the pawl arm
a_r = math.radians(ALPHA)
dist40 = (S0[0] - SPR_S) / math.cos(a_r)
w40 = 30.0 - 18.0 * dist40 / PAWL_L
n_bot = S0[1] - dist40 * math.sin(a_r) + (w40 / 2) / math.cos(a_r)
n_top = BEAM_N0 - 38.0
spl = n_top - n_bot
reg("SL_PAWLSPRING", lambda: coil(Q(SPR_S, n_bot, 0), NZ, 8.0, 2.5, 8.0, (spl - 2.5) / 8.0).moved(
    move(mul3(NZ, 1.25))), "steel", S_SL, "EN 10270-1 SH")

# =============================================================== seat frame, pads, handles
PV = (-700.0, 245.0)                   # backrest pivot (X, Z)
P_BK = (PV[0] + 110.0, PV[1])          # backrest index pin (X, Z)


def seat_frame():
    parts = []
    for sy in (-1, 1):
        parts.append(rtube((-780, sy * 180, 147), (-100, sy * 180, 147), 60, 60, 4, (0, 1, 0)))
        for X0 in (-650.0, -150.0):
            parts.append(bx(X0 - 50, X0 + 50, sy * 180 - 70, sy * 180 + 70, FR_TOP, FR_TOP + 12))
        parts.append(tombstone((PV[0], 0, PV[1]), 117.0, 35.0, 210.0 if sy > 0 else -222.0, 12.0))   # pivot lugs
        for hx in (-470.0, -210.0):                                                                    # handle gussets
            parts.append(bx(hx - 18, hx + 18, sy * 210.0, sy * 236.0, 120.0, 176.0))
        hp = [(-470.0, sy * 245.0, 150.0), (-470.0, sy * 245.0, 300.0), (-210.0, sy * 245.0, 300.0), (-210.0, sy * 245.0, 150.0)]
        parts.append(bent_tube(hp, 55.0, 16.0, 13.0))                                                   # grab handle
    for X in (-765.0, -430.0, -245.0):
        parts.append(rtube((X, -150, 147), (X, 150, 147), 60, 60, 4, (1, 0, 0)))
    parts.append(bx(-555.0, -525.0, 210.0, 262.0, 140.0, 275.0))                                        # index bracket web
    parts.append(bx(-620.0, -525.0, 250.0, 262.0, 215.0, 275.0))                                        # index bracket plate
    return weld(*parts)


reg("SE_FRAME", seat_frame, FRAME_C, S_SE, STEEL)
for sy in (-1, 1):
    plain_hole("SE_FRAME", 48.0, (PV[0], sy * 222.0, PV[1]), (0, -sy, 0), 12.0)      # bushing bores in the lugs
    reg(f"SE_GRIP_{side(sy)}", (lambda sy=sy: pipe((-410.0, sy * 245.0, 300.0), (-270.0, sy * 245.0, 300.0), 20.0, 16.0)),
        "rubber", S_SE, "NBR foam")
SB_T = 15.0
reg("SE_BOARD", lambda: bx(-650, -215, -205, 205, 177, 177 + SB_T), "wood", S_SE, "birch plywood")
reg("SE_PAD", lambda: pad((-432.5, 0, 177 + SB_T), (1, 0, 0), (0, 0, 1), 435, 410, 50, 16.0, 30.0), "black", S_SE,
    "PU foam, vinyl cover")
for X0 in (-650.0, -150.0):                   # seat frame bolted to the floor cross tubes
    for sy in (-1, 1):
        for dy in (-55.0, 55.0):
            joint("M12", (X0, sy * 180 + dy, FR_TOP + 12.0), (0, 0, 1),
                  [("SE_FRAME", 12.0, "clr"), (cross_name(X0), 3.0, "clr"), (None, 54.0, "sleeve"), (cross_name(X0), 3.0, "clr")],
                  "SE_BASE", S_SE)
for sy in (-1, 1):                            # board on the side tubes, from below through both walls
    for X in (-560.0, -300.0):
        joint("M8", (X, sy * 180.0, 117.0), (0, 0, -1),
              [("SE_FRAME", 4.0, "clr"), (None, 52.0, "sleeve"), ("SE_FRAME", 4.0, "clr"), ("SE_BOARD", SB_T, "tap", 13.0)],
              "SE_BOARDSCR", S_SE, head="ISO 7380", eng=8.0)
for X in (-560.0, -300.0):                    # pad on the board (inserts in the pad), between the tubes
    for y in (-90.0, 90.0):
        joint("M6", (X, y, 177.0), (0, 0, -1), [("SE_BOARD", SB_T, "clr"), ("SE_PAD", 14.0, "tap", 14.0)],
              "SE_PADSCR", S_SE, head="ISO 7380")

# =============================================================== backrest: welded pivot shaft, keyed index disc
BK_ANGLES = (45.0, 50.0, 55.0, 60.0, 65.0, 70.0)
BR = math.radians(BACK_DEG)
BV = (-math.cos(BR), 0.0, math.sin(BR))
PN = (math.sin(BR), 0.0, math.cos(BR))


def Pb(sb, nb=0.0, y=0.0):
    return (PV[0] + sb * BV[0] + nb * PN[0], y, PV[1] + sb * BV[2] + nb * PN[2])


def rot_xz(vec, deg):
    """Rotation about +Y (increases the backrest angle for deg > 0)."""
    a = math.radians(deg)
    return (vec[0] * math.cos(a) + vec[1] * math.sin(a), -vec[0] * math.sin(a) + vec[1] * math.cos(a))


def bk_holes():
    rel = (P_BK[0] - PV[0], P_BK[1] - PV[1])
    out = []
    for b in BK_ANGLES:
        r = rot_xz(rel, BACK_DEG - b)
        out.append((PV[0] + r[0], PV[1] + r[1]))
    return out


def bk_frame():
    parts = [cq.Solid.makeCylinder(20.0, 488.0, v(PV[0], -232.0, PV[1]), v(0, 1, 0))]                   # pivot shaft
    for sy in (-1, 1):
        parts.append(rtube(Pb(0.0, 0, sy * 180), Pb(780.0, 0, sy * 180), 40, 50, 3, (0, 1, 0)))
    for sb in (260.0, 520.0, 770.0):
        parts.append(rtube(Pb(sb, 0, -160), Pb(sb, 0, 160), 40, 50, 3, BV))
    return weld(*parts)


def bk_disc():
    pts = sector_pts(PV, bk_holes())
    sec = y_prism(pts, 232.0, 12.0)
    hub = ydisc((PV[0], 0, PV[1]), 35.0, 232.0, 24.0)
    return weld(sec, hub)


reg("BK_FRAME", bk_frame, FRAME_C, S_BK, STEEL)
reg("BK_DISC", bk_disc, SLED_C, S_BK, STEEL)
add_hole("BK_DISC", cyl(20.0, 30.0, (PV[0], 229.0, PV[1]), (0, 1, 0)))
for h in bk_holes():
    plain_hole("BK_DISC", 16.5, (h[0], 244.0, h[1]), (0, -1, 0), 12.0)
# key DIN 6885 A 12x8x20 (shaft keyseat 5, hub 3.3), end washer + M10 into the shaft end
kd = PN
kc = add3((PV[0], 246.0, PV[1]), kd, 20.0 - 5.0 + 4.0)
reg("BK_KEY_12x8x20", lambda: obox(kc, kd, (0, 1, 0), 8.0, 12.0, 20.0), "steel", S_BK, "C45K")
add_hole("BK_FRAME", obox(add3((PV[0], 246.0, PV[1]), kd, 20.0 - 2.5 + 0.25), kd, (0, 1, 0), 5.5, 12.06, 20.1))
add_hole("BK_DISC", obox(add3((PV[0], 246.0, PV[1]), kd, 20.8), kd, (0, 1, 0), 5.6, 12.2, 30.0))
reg("BK_ENDWASHER", lambda: pipe((PV[0], 256.0, PV[1]), (PV[0], 262.0, PV[1]), 25.0, 5.5), "steel", S_BK, STEEL)
joint("M10", (PV[0], 262.0, PV[1]), (0, 1, 0), [("BK_ENDWASHER", 6.0, "clr"), ("BK_FRAME", 30.0, "tap", 24.0)], "BK_ENDSCR",
      S_BK, head="ISO 4017", hw="spring", eng=15.0)
# flanged bronze bushings in the lugs, circlip on the left shaft end
for sy in (-1, 1):
    y_in, y_out = sy * 210.0, sy * 222.0
    reg(f"SE_BUSH_{side(sy)}", (lambda y_in=y_in, y_out=y_out, sy=sy: pipe((PV[0], min(y_in, y_out), PV[1]), (PV[0], max(y_in, y_out), PV[1]), 24.0, 20.0)
                                .fuse(pipe((PV[0], y_out, PV[1]), (PV[0], y_out + sy * 3.0, PV[1]), 29.0, 20.0)).clean()),
        "brass", S_SE, "CuSn8")
add_hole("BK_FRAME", pipe((PV[0], -225.0, PV[1]), (PV[0], -226.85, PV[1]), 21.0, 18.75))
B.std("DIN 471 40", (PV[0], -225.0, PV[1]), (0, -1, 0), base="BK_SHAFT_CLIP", sub=S_BK, anchor="bottom")
index_plunger("SE_BKLOCK", "SE_FRAME", (P_BK[0], 0, P_BK[1]), 262.0, 12.0, 233.0, S_SE)

reg("BK_BOARD", lambda: obox(Pb(370.0, 30.0, 0), BV, PN, 780, 400, 10), "wood", S_BK, "birch plywood")
reg("BK_PAD", lambda: pad(Pb(370.0, 35.0, 0), BV, PN, 780, 400, 55, 18.0, 30.0), "black", S_BK, "PU foam, vinyl cover")
mPN = mul3(PN, -1)
for sy in (-1, 1):
    for sb in (100.0, 300.0, 500.0, 700.0):
        joint("M8", Pb(sb, -25.0, sy * 180.0), mPN,
              [("BK_FRAME", 3.0, "clr"), (None, 44.0, "sleeve"), ("BK_FRAME", 3.0, "clr"), ("BK_BOARD", 10.0, "tap", 9.0)],
              "BK_BOARDSCR", S_BK, head="ISO 7380", eng=8.0)
for sb in (150.0, 400.0, 650.0):
    for y in (-60.0, 60.0):
        joint("M6", Pb(sb, 25.0, y), mPN, [("BK_BOARD", 10.0, "clr"), ("BK_PAD", 14.0, "tap", 14.0)], "BK_PADSCR", S_BK,
              head="ISO 7380")

# =============================================================== transport wheels on the front outriggers
for sy in (-1, 1):
    reg(f"FR_WHEEL_{side(sy)}", (lambda sy=sy: pipe((WX, sy * 425.0, WZ), (WX, sy * 455.0, WZ), 50.0, 10.25)), "black", S_WH, "PU")
    joint("M12", (WX, sy * 461.0, WZ), (0, sy, 0), [(frn(sy), 6.0, "clr"), (None, 30.0, "sleeve"), (frn(sy), 6.0, "clr")],
          "FR_WHEELAX", S_WH, head="ISO 4017")

# =============================================================== end caps
_capcache = {}


def cap_proto(w, h, t):
    key = (w, h, t)
    if key not in _capcache:
        fl = cq.Workplane("XY").rect(w, h).extrude(3.0).edges("|Z").fillet(2 * t).val()
        st = cq.Workplane("XY").workplane(offset=-14.0).rect(w - 2 * t - 0.4, h - 2 * t - 0.4).extrude(14.0)
        st = st.edges("|Z").fillet(t - 0.2).val()
        _capcache[key] = wp(fl.fuse(st))
    return _capcache[key]


def end_cap(name, p, out, xd, w, h, t, sub):
    B.add(name, cap_proto(w, h, t), frame(p, xd, out), color="black", sub=sub, typ="custom", mat="PE")


for sy in (-1, 1):
    s_ = side(sy)
    end_cap(f"FR_CAP_{s_}1", (BEAM_X0, sy * RY, 90.0), (-1, 0, 0), (0, 1, 0), 60, 100, 4, S_FR)
    end_cap(f"FR_CAP_{s_}2", (BEAM_X1, sy * RY, 90.0), (1, 0, 0), (0, 1, 0), 60, 100, 4, S_FR)
    for k, X in enumerate(OUT_X):
        end_cap(f"FR_CAP_{s_}{k + 3}", (X, sy * 480.0, 70.0), (0, sy, 0), (1, 0, 0), 60, 60, 4, S_FR)
    end_cap(f"FR_CAP_{s_}5", Q(TUBE_S1, -TUBE_N, sy * RY), UX, YA, 60, 80, 4, S_FR)
    end_cap(f"SE_CAP_{s_}", (-100.0, sy * 180.0, 147.0), (1, 0, 0), (0, 1, 0), 60, 60, 4, S_SE)
    end_cap(f"BK_CAP_{s_}", Pb(780.0, 0, sy * 180.0), BV, (0, 1, 0), 40, 50, 3, S_BK)
    end_cap(f"SL_CAPB_{s_}", Q(C2 + 90.0, BEAM_N0, sy * RY), UX, YA, 116, BEAM_H, 4, S_SL)
    end_cap(f"FP_CAP_{s_}", fp(0, 430.0, sy * 200.0), EN, ES, 40, 40, 3, S_FP)

# =============================================================== export
finalize()
OUT = os.environ.get("LEGPRESS_OUT") or os.path.join(HERE, "legpress.cad4ai")
apply_colors(B.assy)
B.assy.export(OUT)
base_out = OUT[:-len(".cad4ai")] if OUT.endswith(".cad4ai") else os.path.splitext(OUT)[0]
info = dict(B.info)
S_MIN, S_MAX = 182.0, 645.0                       # end stops (wheel against the rubber blocks)
info["SL_FRAME"] = {**info["SL_FRAME"], "motion": {"type": "slide", "axis": [round(c, 6) for c in UX],
                                                   "range": [S_MIN - SLED_S, S_MAX - SLED_S], "with": ["SL_"], "group": "Sled"}}
info["FP_FRAME"] = {**info["FP_FRAME"], "motion": {"type": "hinge", "axis": [0, 1, 0], "origin": list(QS(H_FP)), "on": "SL_FRAME",
                                                   "range": [FP_ANGLES[0] - FP_DEG, FP_ANGLES[-1] - FP_DEG], "with": ["FP_"],
                                                   "group": "Foot plate tilt"}}
info["SR_SHAFT"] = {**info["SR_SHAFT"], "motion": {"type": "rotate", "axis": [0, 1, 0], "origin": list(QS(S0)), "on": "SL_FRAME",
                                                   "range": [-25.0, 0.0], "with": ["SR_"], "group": "Safety release"}}
info["BK_FRAME"] = {**info["BK_FRAME"], "motion": {"type": "hinge", "axis": [0, 1, 0], "origin": [PV[0], 0.0, PV[1]],
                                                   "range": [BK_ANGLES[0] - BACK_DEG, BK_ANGLES[-1] - BACK_DEG], "with": ["BK_"],
                                                   "group": "Backrest angle"}}
with open(base_out + ".parts.json", "w", encoding="utf-8") as f:
    json.dump({"parts": info}, f, indent=1, ensure_ascii=False)
print(f"[legpress] {len(B.info)} parts, pawl {ALPHA:.1f} deg")

# --- design intent ---
expect("SL_WHEEL_L1").count(1)
expect("FR_SIDE_").count(2)
expect("SR_PAWL", "FR_RACK").clearance(max=2.0)
expect("FR_FOOT_L1_PAD", "FR_FOOT_R1_PAD").clearance(min=2 * 445 - 80)
expect.no_collisions()
