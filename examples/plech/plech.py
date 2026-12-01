"""Sheet metal examples (cadtools.sheet): bent parts 1:1 with real radii, holes, relief cut, and their flat patterns.

Run: python plech.py  -> plech.cad4ai + plech_*.dxf (flat patterns with bend lines)
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadquery as cq  # noqa: E402

from cadtools import sheet  # noqa: E402

# --- Hanger (like the Z chain hanger of the mill) ---
HANG_T = 4.0  # hanger sheet thickness [mm] 3..6
HANG_W = 34.0  # hanger width [mm] 20..60
HANG_A = 130.0  # horizontal leg, outer [mm] 60..200
HANG_B = 45.0  # vertical leg, outer [mm] 30..120
# --- U channel ---
U_T = 2.0  # channel thickness [mm] 1..4
U_W = 40.0  # channel inner width [mm] 20..100
U_H = 25.0  # channel flange height, outer [mm] 10..60
# --- Z bracket ---
Z_T = 3.0  # Z bracket thickness [mm] 2..5
GAP = 60.0  # spacing of the parts in the layout [mm] 20..150

HERE = os.path.dirname(os.path.abspath(__file__))
assy = cq.Assembly(name="plech")
info = {}
flat_x = [0.0]   # flat patterns in their own row, one after another


def put(name, p, loc, color):
    assy.add(p.shape(), name=name, loc=loc, color=cq.Color(color))
    # the flat pattern in a row in front of the parts (drawn face up, bend lines in the DXF)
    assy.add(p.flat_shape(), name=name + "_FLAT", loc=cq.Location((flat_x[0], -120, -40)), color=cq.Color("gray60"))
    flat_x[0] += p.flat_length + GAP
    p.dxf(os.path.join(HERE, f"plech_{name.lower()}.dxf"))
    info[name] = p.info()
    info[name + "_FLAT"] = {"type": "other", "material": p.material}


# hanger: outer face drawn: top of the horizontal leg, then the outside of the vertical leg
h = sheet.Sheet([(0, 0), (-HANG_A, 0), (-HANG_A, -HANG_B)], t=HANG_T, width=HANG_W, material="AL5083", side=+1,
                name="HANGER")
for v in (-10, 10):
    h.hole(0, u=10, d=5.5, v=v)
for v in (-8, 8):
    h.hole(1, u=HANG_B - 18.5, d=5.5, v=v)
h.corners(3, end=0).corners(3, end=-1)
put("HANGER", h, cq.Location((HANG_A, 0, 0)), "gray80")

# U channel, inner face drawn (material outside): inner width and inner flange height
u = sheet.Sheet([(0, U_H - U_T), (0, 0), (U_W, 0), (U_W, U_H - U_T)], t=U_T, width=80, material="S235", side=-1,
                name="U")
u.slot(1, u=U_W / 2, length=20, d=6.6, angle=90).hole(0, u=8, d=4.5).hole(2, u=U_H - U_T - 8, d=4.5)
put("U_CHANNEL", u, cq.Location((HANG_A + GAP, 0, 0)), "lightsteelblue")

# Z bracket with a hole too close to the second bend, kept round by a relief cut on the bend line
z = sheet.from_lengths([30, 25, 30], [90, -90], t=Z_T, width=40, material="S235", name="Z")
z.hole(2, u=10, d=6.6).relief(1, -7.3, 7.3).hole(0, u=12, d=6.6, v=-10).hole(0, u=12, d=6.6, v=10)
put("Z_BRACKET", z, cq.Location((HANG_A + 2 * GAP + U_W, 0, 0)), "darkorange")

import json  # noqa: E402

with open(os.path.join(HERE, "plech.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": info}, f, indent=1)
assy.export(os.path.join(HERE, "plech.cad4ai"))
