"""Stack of closed cardboard boxes, each standing on the one below."""
import os
import sys

import cadquery as cq

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadtools  # noqa: E402,F401
from cadtools.expect import expect  # noqa: E402

# --- Stack ---
COUNT = 5  # number of boxes [-] 1..12

# --- Box ---
BOX_L = 400.0  # outer length [mm] 200..800
BOX_W = 300.0  # outer width [mm] 150..600
BOX_H = 250.0  # outer height [mm] 120..600
WALL = 4.0  # cardboard thickness [mm] 2..8
SEAM = 2.0  # gap between the closed flaps [mm] 1..5

# --- Hand holes ---
GRIP_L = 90.0  # hand hole length [mm] 60..120
GRIP_H = 30.0  # hand hole height [mm] 20..40
GRIP_TOP = 60.0  # hand hole centre below the box top [mm] 40..100

HERE = os.path.dirname(os.path.abspath(__file__))


def carton():
    """Hollow box, bottom at Z=0: flap seams in the top and bottom, a hand hole in both short sides."""
    low = (True, True, False)
    body = cq.Workplane("XY").box(BOX_L, BOX_W, BOX_H, centered=low)
    body = body.cut(cq.Workplane("XY").workplane(offset=WALL)
                    .box(BOX_L - 2 * WALL, BOX_W - 2 * WALL, BOX_H - 2 * WALL, centered=low))
    body = body.cut(cq.Workplane("XY").box(BOX_L - 2 * WALL, SEAM, BOX_H, centered=low))
    grip = (cq.Workplane("YZ").workplane(offset=-BOX_L).center(0, BOX_H - GRIP_TOP)
            .slot2D(GRIP_L, GRIP_H).extrude(2 * BOX_L))
    return body.cut(grip)


box = carton()
a = cq.Assembly(name="KRABICE_STOH")
for i in range(COUNT):
    shade = 0.04 * (i % 2)
    a.add(box, name=f"KRABICE_{i + 1}", loc=cq.Location(cq.Vector(0, 0, i * BOX_H)),
          color=cq.Color(0.76 - shade, 0.58 - shade, 0.38 - shade))

expect("KRABICE_").count(COUNT)
expect("KRABICE_1").size(BOX_L, BOX_W, BOX_H)
expect.no_collisions()

a.export(os.path.join(HERE, "krabice_stoh.cad4ai"))
