"""Rychlovarná konvice: tělo z klece (subd), madlo jako samostatný díl, víko, podstavec. Vzor pro organické tvary."""
import math
import os
import sys

sys.path.insert(0, os.environ.get("CAD4AI_LIB") or os.path.expanduser("~/.CAD4Ai/lib"))
import cadtools  # noqa: E402,F401
import cadquery as cq  # noqa: E402
from cadtools import subd as S  # noqa: E402
from cadtools.expect import expect  # noqa: E402

# --- Tělo ---
R_BASE = 70.0     # poloměr u dna [mm] 60..90
R_BELLY = 73.0    # největší poloměr [mm] 65..100
R_NECK = 47.0     # poloměr hrdla [mm] 45..75
H = 195.0         # výška hrany hrdla [mm] 150..240
WALL = 2.5        # tloušťka stěny [mm] 1.5..4
LIP = 24.0        # vysazení hubice [mm] 10..40
# --- Madlo ---
GRIP_W = 25.0     # šířka madla [mm] 18..32
GRIP_T = 17.0     # tloušťka madla [mm] 12..24
REACH = 58.0      # odstup osy madla od těla [mm] 45..75
# --- Podstavec ---
BASE_H = 20.0     # výška podstavce [mm] 15..35


def body_cage():
    c = S.revolve([(R_BASE * .62, 0), (R_BASE, 0), (R_BELLY, H * .22), (R_BELLY * .93, H * .5), (R_NECK * 1.06, H * .8), (R_NECK, H * 1.0),
                   (R_NECK * 1.03, H * 1.12)], n=12)
    # hubice: horní body vepředu se vytáhnou dopředu a ke špičce sevřou
    def lip(x, y, z):
        k = max(0.0, (z / H - .72) / .4) ** 1.5 * max(0.0, -x / R_NECK) ** 2
        return x - LIP * 1.5 * k, y * (1 - .55 * min(k, 1)), z
    c.warp(lip)
    return c


def grip_cage():
    """Madlo: u těla se rozšíří do patky, uprostřed je plnější do dlaně, dole se zužuje. Konce jsou schované v těle."""
    zt, zb = H * .87, H * .30
    top, bot = R_NECK * 1.03, R_BELLY * .97
    pts = [((top - 14, 0, zt - 4), (GRIP_W * .62, GRIP_T * .8)), ((top + 3, 0, zt - 1), (GRIP_W * .60, GRIP_T * .74)),
           ((top + 22, 0, zt + 5), (GRIP_W * .52, GRIP_T * .5)), ((top + REACH * .86, 0, zt + 1), (GRIP_W * .56, GRIP_T * .46)),
           ((bot + REACH * .78, 0, zt - 38), (GRIP_W * .62, GRIP_T * .60)), ((bot + REACH * .66, 0, zb + 34), (GRIP_W * .58, GRIP_T * .60)),
           ((bot + REACH * .34, 0, zb + 5), (GRIP_W * .5, GRIP_T * .5)), ((bot + 4, 0, zb - 3), (GRIP_W * .58, GRIP_T * .72)),
           ((bot - 14, 0, zb - 4), (GRIP_W * .6, GRIP_T * .8))]
    return S.tube(pts, n=8)


cage = body_cage()
body = cage.shell(WALL, open_z=H)
grip = grip_cage().solid()
outer = cage.solid()
handle = grip.solid.cut(outer.solid)                       # madlo dosedá přesně na tělo
# víko: zátka s vůlí 0,6 mm v hrdle, límec dosedá na jeho hranu (vepředu nechává volnou hubici)
r_in = R_NECK - WALL - .6
cap = S.revolve([(R_NECK * .5, H), (R_NECK * .97, H), (R_NECK * .97, H + 3), (R_NECK * .55, H + 8.5), (R_NECK * .2, H + 10)], n=12)
lid = cap.crease(cap.ring(H), 3).solid(through=True).solid.fuse(cq.Solid.makeCylinder(r_in - 2, 13, cq.Vector(0, 0, H - 11)))
kc = S.revolve([(7, H + 5), (6, H + 14), (12.5, H + 19), (12.5, H + 24), (6, H + 25)], n=8)
knob = kc.crease(kc.ring(H + 24), 2).solid().solid.cut(lid)
fc = S.revolve([(R_BASE * .7, -BASE_H), (R_BASE * 1.10, -BASE_H), (R_BASE * 1.06, -4), (R_BASE * 1.0, 2), (R_BASE * .6, 2)], n=12)
foot = fc.crease(fc.ring(-BASE_H), 3).crease(fc.ring(-4), 2).solid().solid.cut(outer.solid)
hollow = cage._build(3, offset=-WALL)[0]

a = cq.Assembly(name="konvice")
WHITE, BLACK, STEEL = cq.Color(.86, .87, .85), cq.Color(.04, .04, .045), cq.Color(.62, .63, .65)
for shp, name, col in ((body.solid, "TELO", WHITE), (handle, "MADLO", BLACK), (lid, "VIKO", WHITE), (knob, "KNOFLIK", BLACK), (foot, "PODSTAVEC", BLACK)):
    a.add(shp, name=name, color=col)
print("stena", body.wall, "zlom", body.kink, "platne", all(s.isValid() for s in (body.solid, handle, lid, knob, foot)))
inner = hollow.intersect(cq.Solid.makeBox(400, 400, H * .86, cq.Vector(-200, -200, 0)))
print("objem po rysku [l]", round(inner.Volume() / 1e6, 2))
expect("TELO").count(1)
a.export("konvice.cad4ai")
