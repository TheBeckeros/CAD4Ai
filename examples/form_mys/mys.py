"""Computer mouse after a reference picture (examples/form_mys/reference.png): skill cad-form.

Form first: one loft along the length (X, front x=0 -> back) of sections with a domed upper half and a fuller lower
half (superellipse2), both ends closed round (round_end + tips), the flat base cut by a plane. Then the split lines
of the reference: the silver top, the red band, the dark skirt (split by surfaces z = f(x)), the two buttons and the
wheel.
"""
import json
import math
import os
import sys

import cadquery as cq

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadtools  # noqa: E402,F401
from cadtools import form as F  # noqa: E402

# --- Body ---
LEN = 100.0      # length [mm] 85..125
W = 60.0         # widest (at the back) [mm] 50..70
H = 33.0         # height of the hump [mm] 30..45
HUMP_X = 0.66    # where the hump is, share of the length [-] 0.45..0.75
FRONT_H = 0.36   # height at the front, share of H [-] 0.3..0.7
BACK_H = 0.62    # height near the back end, share of H [-] 0.4..0.8
FRONT_W = 0.66   # width at the front, share of W [-] 0.6..0.95
WAIST_W = 0.86   # width at the waist, share of W [-] 0.8..1
N_TOP = 2.5      # exponent of the domed upper half [-] 2..3
N_LOW = 2.8      # exponent of the lower half at the front (tucked nose) [-] 2..5
N_LOW_B = 3.2    # exponent of the lower half at the back (full rear) [-] 2..5
CENTRE = 0.36    # height of the widest line at the front, share of the local height [-] 0.2..0.5
CENTRE_B = 0.30  # the same at the back (a lower, fuller rear) [-] 0.2..0.5
NOSE = 18.0      # length of the rounded front end [mm] 6..20
TAIL = 18.0      # length of the rounded back end [mm] 6..20
BASE_R = 1.2     # radius of the base edge [mm] 0.5..3

# --- Colour split (heights of the band edges along the length) ---
BAND_HI0 = 10.0  # band top at the front [mm] 4..20
BAND_HI1 = 19.0  # band top at 45 % (its lowest, a swoosh) [mm] 8..25
BAND_HI2 = 27.0  # band top at 75 % [mm] 12..35
BAND_HI3 = 38.0  # band top at the back end [mm] 15..45
SKIRT0 = 4.0     # skirt top at the front [mm] 1..10
SKIRT1 = 11.0    # skirt top at 40 % [mm] 3..16
SKIRT2 = 16.0    # skirt top at 70 % [mm] 5..25
SKIRT3 = 20.0    # skirt top at the back end [mm] 5..30

# --- Buttons and wheel ---
BTN_X = 0.58     # end of the buttons, share of the length [-] 0.4..0.7
BTN_CURVE = 4.0  # the end line bows forward in the middle by [mm] 0..10
GAP = 0.5        # gap between the parts [mm] 0.2..1
WHEEL_X = 0.28   # wheel position, share of the length [-] 0.15..0.4
WHEEL_D = 18.0   # wheel diameter [mm] 12..24
WHEEL_W = 7.0    # wheel width [mm] 4..10
WHEEL_UP = 2.5   # wheel above the surface [mm] 1..5
WHEEL_RIBS = 24  # grip grooves on the wheel [-] 12..40
RECESS = 1.2     # depth of the recess around the wheel [mm] 0..3
RECESS_RIM = 3.0 # recess margin around the wheel [mm] 1..6

HERE = os.path.dirname(os.path.abspath(__file__))
STEM = os.path.join(HERE, "mys")


def station(x, a, zt):
    """Section at x: half width a, top at zt, the widest line at CENTRE..CENTRE_B of zt (front..back), the lower
    half reaching below the base (cut flat later)."""
    zc = (CENTRE + (CENTRE_B - CENTRE) * x / LEN) * zt
    return F.St(x, a, zt - zc, N_TOP, dz=zc, b2=zc + 3.0, n2=N_LOW + (N_LOW_B - N_LOW) * x / LEN)


hx = HUMP_X * LEN
# the form as smooth functions of the length (plan half width, top line); the ends are rounded by F.capsule
half_w = F.profile([(0, FRONT_W * W / 2), (0.38 * LEN, WAIST_W * W / 2), (hx, W / 2), (LEN, 0.92 * W / 2)])
top = F.profile([(0, FRONT_H * H), (0.35 * LEN, 0.78 * H), (hx, H), (LEN, BACK_H * H)])
loft = F.capsule(lambda x: station(x, half_w(x), top(x)), 0.0, LEN, NOSE, TAIL, n=16)
raw = loft.solid
upper, _ = F.split(raw, z=0.0)                     # flat base
body, BASE_R_USED = F.soft_fillet(upper, [e for f in upper.Faces() if f.geomType() == "PLANE" for e in f.Edges()], BASE_R,
                                    required=False)

a = cq.Assembly(name="mys")
info = {}
SILVER, RED, DARK = cq.Color(0.80, 0.81, 0.83), cq.Color(0.86, 0.10, 0.10), cq.Color(0.16, 0.16, 0.17)

# --- colour split: silver top / red band / dark skirt, by two surfaces z = f(x) rising towards the back
band_hi = F.profile([(0, BAND_HI0), (0.45 * LEN, BAND_HI1), (0.75 * LEN, BAND_HI2), (LEN, BAND_HI3)])
band_lo = F.profile([(0, SKIRT0), (0.40 * LEN, SKIRT1), (0.70 * LEN, SKIRT2), (LEN, SKIRT3)])
top_part, band_part, skirt = F.band(body, lambda x, y: band_lo(x), lambda x, y: band_hi(x))

# --- buttons: the top in front of a curved line across, split along the middle, gaps GAP wide
xb = BTN_X * LEN
def front_region(g):
    """Plan region in front of the button end line: a smooth curve bowing forward by BTN_CURVE in the middle,
    closed by straight lines far outside the body; g shifts the curve forward (half the gap)."""
    curve = [(xb - g - BTN_CURVE * (1 - (y / 40) ** 2), y) for y in (-40, -20, 0, 20, 40)]
    return F.outline_xy([curve, [curve[-1], (-20, 40)], [(-20, 40), (-20, -40)], [(-20, -40), curve[0]]])


btn_zone = F.prism_xy(front_region(GAP / 2), -5, H + 10)
rear_cut = F.prism_xy(front_region(-GAP / 2), -5, H + 10)
btns = top_part.intersect(btn_zone)
top_rear = top_part.cut(rear_cut)
left_half = cq.Solid.makeBox(LEN + 40, 60, H + 20, cq.Vector(-20, GAP / 2, -5))
right_half = cq.Solid.makeBox(LEN + 40, 60, H + 20, cq.Vector(-20, -60 - GAP / 2, -5))
# --- wheel slot through the buttons, the wheel seated so it stands WHEEL_UP above the surface
wx = WHEEL_X * LEN
surf = F.height_at(body, wx, 0)[2]
wc = cq.Vector(wx, -WHEEL_W / 2, surf + WHEEL_UP - WHEEL_D / 2)
# the opening is the wheel's own clearance cylinder (the parts are solid: a short slot box left the wheel inside them)
clear = cq.Solid.makeCylinder(WHEEL_D / 2 + GAP, WHEEL_W + 2 * GAP, wc - cq.Vector(0, GAP, 0), cq.Vector(0, 1, 0))
# a shallow oval recess around the wheel, so it sits in the keys instead of on them
rx, ry = WHEEL_D / 2 + RECESS_RIM, WHEEL_W / 2 + RECESS_RIM
oval = [(wx + rx * math.cos(2 * math.pi * k / 16), ry * math.sin(2 * math.pi * k / 16)) for k in range(16)]
recess = F.prism_xy(oval, surf - RECESS, H + 10)
btns = btns.cut(clear).cut(recess)
btn_l, btn_r = btns.intersect(left_half), btns.intersect(right_half)

wheel = cq.Solid.makeCylinder(WHEEL_D / 2, WHEEL_W, wc, cq.Vector(0, 1, 0))
ribs = []
for k in range(WHEEL_RIBS):   # grip grooves around the rim
    t = 2 * math.pi * k / WHEEL_RIBS
    c = cq.Vector(wx + (WHEEL_D / 2) * math.cos(t), -WHEEL_W, wc.z + (WHEEL_D / 2) * math.sin(t))
    ribs.append(cq.Solid.makeBox(0.7, 2 * WHEEL_W, 1.6, cq.Vector(-0.35, 0, -0.8))
                .rotate(cq.Vector(0, 0, 0), cq.Vector(0, 1, 0), -math.degrees(t)).translate(c))
wheel = wheel.cut(cq.Compound.makeCompound(ribs))

for name, shp, col, inf in (("TOP_REAR", top_rear, SILVER, {"subassembly": "Housing"}),
                            ("BTN_L", btn_l, SILVER, {"subassembly": "Keys", "motion": "press"}),
                            ("BTN_R", btn_r, SILVER, {"subassembly": "Keys", "motion": "press"}),
                            ("BAND", band_part, RED, {"subassembly": "Housing"}),
                            ("SKIRT", skirt, DARK, {"subassembly": "Housing"}),
                            ("WHEEL", wheel, cq.Color(0.42, 0.43, 0.45), {"subassembly": "Keys", "motion": "rotate"})):
    a.add(shp, name=name, color=col)
    info[name] = {"type": "custom", "material": "TPE" if name == "WHEEL" else "ABS", **inf}
with open(STEM + ".parts.json", "w", encoding="utf-8") as f:
    json.dump({"parts": info}, f, indent=1)
a.export(STEM + ".cad4ai")
