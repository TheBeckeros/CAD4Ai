"""Two surface exercises after reference.png (skill cad-form), open sheets, not solids:

A  a lid: one big surface z = f(x, y) (a soft dome with a valley running along it) trimmed by an oval outline
B  a fender: a sheet lofted through open arch sections that grow towards the front and flare out at the bottom
"""
import math
import os
import sys

import cadquery as cq

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadtools  # noqa: E402,F401
from cadtools import form as F  # noqa: E402

# --- A: lid with a valley ---
A_LEN = 130.0    # length of the oval [mm] 80..200
A_W = 60.0       # width of the oval [mm] 30..100
A_N = 2.4        # exponent of the oval (2 ellipse .. 4 stadium) [-] 2..5
A_H = 18.0       # height of the dome [mm] 5..40
A_VAL = 9.0      # depth of the valley [mm] 0..15
A_VW = 9.0       # half width of the valley [mm] 3..20

# --- B: fender ---
B_LEN = 110.0    # length [mm] 60..200
B_W0 = 42.0      # half width at the front [mm] 20..80
B_W1 = 20.0      # half width at the back [mm] 10..60
B_H0 = 48.0      # height at the front [mm] 20..90
B_H1 = 22.0      # height at the back [mm] 10..60
B_FLARE = 12.0   # outward flare at the bottom edge, front [mm] 0..30
B_N = 2.6        # exponent of the arch (2 round .. 4 boxy) [-] 2..5

HERE = os.path.dirname(os.path.abspath(__file__))
STEM = os.path.join(HERE, "plochy")

# A: the dome is a function of the superellipse "radius" r (0 in the middle, 1 on the outline), the valley a gaussian
# along the length that fades in at the back and out at the front - one hero surface, then trimmed by the outline
a, b = A_LEN / 2, A_W / 2


def lid(x, y):
    # a power sum, not a root of it: (|x|^n + |y|^n)^(1/n) has a cone point in the middle (zebra showed the wobble)
    dome = A_H * (1 - abs(x / a) ** A_N - abs(y / b) ** A_N)
    fade = math.exp(-((x + 0.1 * a) / (0.55 * a)) ** 2)        # strongest a little behind the middle
    return dome - A_VAL * fade * math.exp(-(y / A_VW) ** 2)


hero = F.hero_surface(lid, (-a - 2, a + 2, -b - 2, b + 2), nx=20, ny=14, tol=0.05, smooth=(0.1, 0.3, 0.6))
lid_face = F.trim_xy(hero, F.superellipse(a, b, A_N, 72))


# B: arch sections across the fender: low and wide at the front (it rolls down to the ground there), tallest at a
# third of the length, lower to the open back; the bottom edge flares out. Every section is one smooth function of u
# (no extra flare point: a point added at the end made a kink and a zebra wave along the edge)
height = F.profile([(0, 0.25 * B_H0), (0.3 * B_LEN, B_H0), (B_LEN, B_H1)])
width = F.profile([(0, B_W0 * 1.1), (0.3 * B_LEN, B_W0), (B_LEN, B_W1)])


def arch(x, k=17):
    t = x / B_LEN
    w, h, fl = width(x), height(x), B_FLARE * (1 - t) ** 1.5
    return [(x, u * (w + fl * u ** 8), h * (1 - abs(u) ** B_N)) for u in (-1 + 2 * i / (k - 1) for i in range(k))]


fender = F.sheet_loft([arch(x) for x in (0.0, 0.12 * B_LEN, 0.3 * B_LEN, 0.5 * B_LEN, 0.75 * B_LEN, B_LEN)])
fender = fender.translate(cq.Vector(-B_LEN / 2, -(A_W + B_W0 + 40), 0))

assy = cq.Assembly(name="plochy")
assy.add(cq.Workplane().add(lid_face), name="A_LID", color=cq.Color(0.74, 0.76, 0.86))
assy.add(cq.Workplane().add(fender), name="B_FENDER", color=cq.Color(0.74, 0.76, 0.86))
assy.export(STEM + ".cad4ai")
