"""Rukojeť nářadí do pravé i levé ruky: prohlubně pro prsty, hrbol do dlaně, chránič u čepele, měkké jádro s rýhováním."""
import math
import os
import sys

sys.path.insert(0, os.environ.get("CAD4AI_LIB") or os.path.expanduser("~/.CAD4Ai/lib"))
import cadtools  # noqa: E402,F401
import cadquery as cq  # noqa: E402
from cadtools import subd as S  # noqa: E402

# --- Rukojeť ---
L = 118.0        # délka úchopu [mm] 100..135
W = 33.0         # výška průřezu [mm] 28..40
T = 26.0         # šířka průřezu [mm] 22..34
FINGER = 2.6     # hloubka prohlubní pro prsty [mm] 0..4
SWELL = 4.0      # hrbol do dlaně [mm] 0..7
SHANK = 10.0     # průměr stopky nástroje [mm] 6..14
SKIN = 2.2       # tloušťka měkké vrstvy [mm] 1.5..3

N = 17
rings = []
for i in range(N):
    s = i / (N - 1)
    end = 1 - .30 * max(0, (s - .86) / .14) ** 2 - .12 * max(0, (.10 - s) / .10) ** 2
    rings.append(((L * s, 0, 0), (T / 2 * end * 1.12, W / 2 * end * 1.12)))
c = S.tube(rings, n=8)


def hand(x, y, z):
    s = x / L
    if z < 0:                                                    # čtyři prsty zespodu
        z += FINGER * (.5 - .5 * math.cos(2 * math.pi * 4 * min(max((s - .10) / .74, 0), 1))) * min(1, -z / (W * .3))
    else:                                                        # dlaň shora
        z += SWELL * math.exp(-((s - .55) / .24) ** 2) * min(1, z / (W * .3))
    guard = math.exp(-((s - .02) / .045) ** 2)                   # chránič vepředu, patka vzadu
    heel = math.exp(-((s - .97) / .05) ** 2)
    k = 1 + .30 * guard + .16 * heel
    return x, y * k, z * k - 5 * heel


c.warp(hand)
def rib(p, n):
    """Šikmé rýhování jen z boků, k okrajům měkké vrstvy vyznívá."""
    s = p[0] / L
    fade = min(1, max(0, (s - .16) / .05)) * min(1, max(0, (.82 - s) / .05)) * max(0, abs(n[1]) - .55) / .45
    return -.55 * fade * (.5 + .5 * math.cos(2 * math.pi * (p[0] + .55 * p[2]) / 5.2))


zone = c.faces(lambda x, y, z: .14 * L < x < .84 * L)
grip, soft = c.layer(zone, SKIN, texture=rib, levels=5)           # tělo s kapsou a měkká vrstva, která ji přesně vyplní
bore = cq.Solid.makeCylinder(SHANK / 2, 62, cq.Vector(-20, 0, 0), cq.Vector(1, 0, 0))
body, soft = grip.solid.cut(bore), soft.solid
print("zlom", grip.kink, "platne", body.isValid(), soft.isValid(), "teles", len(body.Solids()), len(soft.Solids()), "rozmer", c.size()[0].round(1))

a = cq.Assembly(name="rukojet")
a.add(body, name="TELO", color=cq.Color(.80, .13, .05))
a.add(soft, name="GRIP", color=cq.Color(.03, .03, .035))
shank = cq.Workplane(obj=cq.Solid.makeCylinder(SHANK / 2, 150, cq.Vector(-108, 0, 0), cq.Vector(1, 0, 0))).faces("<X").chamfer(1).val()
a.add(shank, name="STOPKA", color=cq.Color(.6, .6, .62))
a.export("rukojet.cad4ai")
