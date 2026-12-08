"""Remote control: a soft product built the cad-form way (skill cad-form, recipes cadtools.form).

Form first: one loft of superellipse stations (no fillet makes the softness), a waist for the grip, a shell of
uniform wall, a parting line, then the details (buttons seated on the freeform top).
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
LEN = 150.0      # overall length [mm] 120..200
HEAD_W = 46.0    # width at the head (buttons) [mm] 36..60
WAIST_W = 41.0   # width at the waist (grip) [mm] 30..56
H = 22.0         # height [mm] 16..30
N_SOFT = 3.0     # superellipse exponent: 2.4 soft .. 4 technical [-] 2..5
END_R = 5.0      # fillet of the two ends [mm] 2..8
WALL = 2.0       # wall thickness [mm] 1.5..3
PART_Z = -2.0    # parting line height [mm] -8..4

# --- Buttons ---
BTN_D = 9.0      # button diameter [mm] 6..12
BTN_GAP = 0.3    # clearance around a button [mm] 0.15..0.6
BTN_UP = 1.2     # button proud of the surface [mm] 0.5..2

HERE = os.path.dirname(os.path.abspath(__file__))
STEM = os.path.join(HERE, "ovladac")

hw, ww, hh = HEAD_W / 2, WAIST_W / 2, H / 2
# few stations, sizes changing smoothly from one to the next: every jump between neighbours shows as a wave in the zebra
stations = [
    F.St(0.00 * LEN, 0.80 * ww, 0.78 * hh, N_SOFT),
    F.St(0.25 * LEN, hw, hh, N_SOFT),
    F.St(0.58 * LEN, ww, 0.96 * hh, N_SOFT),     # the waist: where the hand holds it
    F.St(0.86 * LEN, 0.98 * hw, 0.98 * hh, N_SOFT),
    F.St(1.00 * LEN, 0.82 * hw, 0.80 * hh, N_SOFT),
]
body = F.Loft(stations, axis="x")
solid = body.solid
ends = [f for f in solid.Faces() if f.geomType() == "PLANE"]
solid, END_R_USED = F.soft_fillet(solid, [e for f in ends for e in f.Edges()], END_R)

hollow = F.shell(solid, WALL).solid
top, bottom = F.split(hollow, z=PART_Z)

a = cq.Assembly(name="ovladac")
info = {}

# buttons: holes through the top shell, each button seated on the freeform surface found by a ray
BTN = [(0.18, 0.0), (0.30, -0.24), (0.30, 0.24), (0.42, 0.0), (0.30, 0.0)]
holes, btns = [], []
for i, (fx, fy) in enumerate(BTN):
    x, y = fx * LEN, fy * HEAD_W
    p = F.height_at(solid, x, y)
    zt = p[2] if p else hh
    holes.append(cq.Solid.makeCylinder(BTN_D / 2 + BTN_GAP, H, cq.Vector(x, y, zt - H / 2)))
    cap = cq.Solid.makeSphere(BTN_D * 1.4, cq.Vector(x, y, zt + BTN_UP - BTN_D * 1.4))
    stem = cq.Solid.makeCylinder(BTN_D / 2, 5.0 + BTN_UP, cq.Vector(x, y, zt - 5.0))
    btns.append((x, y, zt, stem.intersect(cap.fuse(cq.Solid.makeCylinder(BTN_D, 6, cq.Vector(x, y, zt - 6.0))))))
top = top.cut(cq.Compound.makeCompound(holes))
# a collar under each button rests against the inside of the top shell: it holds the key and stops it going out
rc = BTN_D / 2 + 1.5
for i, (x, y, zt, b) in enumerate(btns):
    ring = [(r * math.cos(k * math.pi / 8), r * math.sin(k * math.pi / 8)) for r in (rc, BTN_D / 2 + BTN_GAP + 0.2)
            for k in range(16)]
    zin = min(F.height_at(top, x + dx, y + dy, (0, 0, 1))[2] for dx, dy in ring)   # lowest point of the inside
    collar = cq.Solid.makeCylinder(rc, 1.0, cq.Vector(x, y, zin - 1.0))
    btns[i] = (f"BTN_{i + 1}", b.fuse(collar).intersect(cq.Solid.makeCylinder(rc, H, cq.Vector(x, y, zin - 1.0))))

a.add(top, name="TOP_SHELL", color=cq.Color(0.16, 0.17, 0.19))
info["TOP_SHELL"] = {"type": "custom", "subassembly": "Housing", "material": "PC/ABS"}
a.add(bottom, name="BOTTOM_SHELL", color=cq.Color(0.72, 0.73, 0.75))
info["BOTTOM_SHELL"] = {"type": "custom", "subassembly": "Housing", "material": "PC/ABS"}
for name, b in btns:
    a.add(b, name=name, color=cq.Color(0.85, 0.35, 0.25) if name == "BTN_5" else cq.Color(0.55, 0.57, 0.6))
info["BTN_"] = {"type": "custom", "subassembly": "Keys", "material": "TPE", "motion": "press"}

with open(STEM + ".parts.json", "w", encoding="utf-8") as f:
    json.dump({"parts": info}, f, indent=1)
a.export(STEM + ".cad4ai")
