"""Box with a hinged lid: a small model for trying the SolidCraft panel (cad4ai sc show krabicka.cad4ai)."""
import os
import sys

import cadquery as cq

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadtools  # noqa: E402,F401

# --- Box ---
BOX_L = 100.0  # length [mm] 40..160
BOX_W = 50.0  # width [mm] 30..100
BOX_H = 30.0  # height [mm] 15..60
WALL = 2.0  # wall thickness [mm] 1..4

# --- Lid ---
LID_T = 3.0  # lid thickness [mm] 2..10
HOLES = 4  # vent holes in the lid [-] 0..8
KNOB = True  # knob on the lid

HERE = os.path.dirname(os.path.abspath(__file__))

box = cq.Workplane("XY").box(BOX_L, BOX_W, BOX_H, centered=(True, True, False)).faces(">Z").shell(-WALL)
lid = cq.Workplane("XY").box(BOX_L, BOX_W, LID_T, centered=(True, True, False))
if HOLES:
    lid = lid.faces(">Z").workplane().rarray(8, 1, HOLES, 1).hole(4)

a = cq.Assembly(name="KRABICKA")
a.add(box, name="BODY", color=cq.Color(0.2, 0.45, 0.7))
a.add(lid, name="LID", loc=cq.Location(cq.Vector(0, 0, BOX_H)), color=cq.Color(0.85, 0.85, 0.85))
if KNOB:
    a.add(cq.Workplane("XY").circle(6).extrude(8), name="KNOB",
          loc=cq.Location(cq.Vector(0, 16, BOX_H + LID_T)), color=cq.Color(0.9, 0.4, 0.2))
a.export(os.path.join(HERE, "krabicka.cad4ai"))
