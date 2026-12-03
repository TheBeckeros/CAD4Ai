"""Threaded test rod and a tapped block: smooth faces marked as threads, the viewer draws the helix."""
import json
import os
import sys

import cadquery as cq

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadtools  # noqa: E402,F401
from cadtools import parts, screws  # noqa: E402

# --- Rod ---
D = 20.0         # nominal thread diameter [mm] 5..60
P = 2.5          # pitch [mm] 0.5..6
L = 120.0        # rod length [mm] 40..500
THREAD_L = 80.0  # thread length from the top end [mm] 20..500
CH = 1.8         # end chamfer [mm] 0.5..4

# --- Block ---
BLOCK = 40.0     # block size [mm] 30..100
TAP_D = 17.5     # tap drill [mm] 4..60

HERE = os.path.dirname(os.path.abspath(__file__))
R, Z0, Z1 = D / 2, L - THREAD_L, L - CH
STEM = os.path.join(HERE, "zavit_test@1-sroubovice")

pts = [(0, 0), (R - CH, 0), (R, CH), (R, Z0), (R, Z1), (R - CH, L), (0, L)]
body = cq.Workplane("XZ").polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0), clean=False)
screws.mark_thread(body, (R, Z0, Z1, P))
block = cq.Workplane("XY").box(BLOCK, BLOCK, BLOCK, centered=(True, True, False)).translate((60, 0, 0))
block = parts.drill(block, (60, 0, BLOCK), TAP_D, P=P)

with open(STEM + ".parts.json", "w", encoding="utf-8") as f:
    json.dump({"parts": {"TYCKA_M20": {"type": "custom", "material": "S235"},
                         "KOSTKA_M20": {"type": "custom", "material": "S235"}}}, f, indent=1)
a = cq.Assembly(name="zavit_test")
a.add(body, name="TYCKA_M20", color=cq.Color(0.70, 0.69, 0.67))
a.add(block, name="KOSTKA_M20", color=cq.Color(0.55, 0.60, 0.66))
a.export(STEM + ".cad4ai")
