import json, math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import cadtools
import cadquery as cq
from cadtools import sheet
from cadtools.parts import place, pin_joint, bolt_joint, apply_colors
from cadtools.expect import expect

# --- Pivots, closed ---
P1_X = 0.0      # clamp arm on the base, along [mm]
P1_Z = 36.0     # clamp arm on the base, height [mm] 25..60
P2_X = -27.0    # link on the base, along [mm]
P2_Z = 15.0     # link on the base, height [mm] 12..30
LINK = 16.0     # link length [mm] 12..30
COUP = 18.0     # handle between its two pins [mm] 14..30
OVER = 1.2      # middle pin past the dead centre [mm] 0.5..3
PIN = 6.0       # pins [mm] 5..8
# --- Plates ---
REACH = 60.0    # spindle from the arm pivot [mm] 40..90
ARM_T = 6.0     # arm plates [mm] 3..6
LINK_T = 4.0    # links [mm] 2..5
HANDLE_T = 6.0  # handle plate [mm] 4..8
GAP = 0.2       # play between plates [mm] 0.1..0.5
BASE_T = 4.0    # base sheet [mm] 2..4
FOOT_W = 24.0   # foot of the base [mm] 18..40

p1, p2 = (P1_X, P1_Z), (P2_X, P2_Z)
reach = math.sqrt(LINK ** 2 - OVER ** 2) + math.sqrt(COUP ** 2 - OVER ** 2)
p3 = (P2_X, P2_Z + reach)
p4 = (P2_X - OVER, P2_Z + math.sqrt(LINK ** 2 - OVER ** 2))
yw = HANDLE_T / 2 + GAP            # inner face of the base walls
yo = yw + BASE_T + GAP             # inner face of arm and links

XZ = lambda y: cq.Workplane("XZ", origin=(0, y, 0))
def disc_plate(y0, t, pts, r):
    w = None
    for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
        s = XZ(y0 + t).center((x0 + x1) / 2, (z0 + z1) / 2).slot2D(math.dist((x0, z0), (x1, z1)) + 2 * r, 2 * r, math.degrees(math.atan2(z1 - z0, x1 - x0))).extrude(t)
        w = s if w is None else w.union(s)
    return w.clean()

J = {}
def pivot(nm, p, half):            # head on the right side (-Y), split pin on the left
    J[nm] = pin_joint(PIN, grip=2 * half, at=(p[0], -half, p[1]), up=(0, -1, 0), play=0.1)
pivot("P1", p1, yo + ARM_T); pivot("P2", p2, yo + LINK_T); pivot("P3", p3, yo + ARM_T); pivot("P4", p4, yo + LINK_T)
def bore(w, *names):
    for n in names:
        w = J[n].cut(w)
    return w

assy = cq.Assembly(name="toggle_clamp")
tip = (P1_X + REACH, P1_Z)
BASE_L = 56.0
for s, nm in ((1, "L"), (-1, "R")):
    # base: an angle, wall inside, foot outwards
    a = sheet.Sheet([(s * (yw + BASE_T + FOOT_W), BASE_T), (s * (yw + BASE_T), BASE_T), (s * (yw + BASE_T), P1_Z + 12)], t=BASE_T, width=BASE_L, material="S235", side=s)
    wall = cq.Workplane(obj=a.shape(frame=((-12, 0, 0), (0, 1, 0), (0, 0, 1))))
    keep = disc_plate(-60, 120, [p1, (p1[0], p1[1] - .01)], 11).union(XZ(60).polyline([(-41, 0), (17, 0), (17, 14), (p1[0] + 11, p1[1]), (p1[0] - 5, p1[1] + 6), (p2[0] - 5, p2[1] + 6), (p2[0] - 8, p2[1]), (-41, 10)]).close().extrude(120))
    wall = bore(wall.intersect(keep), "P1", "P2")
    for x in (-32, 8):
        wall = wall.cut(cq.Workplane().center(x, s * (yw + BASE_T + 15)).circle(3.3).extrude(20, both=True))
    assy.add(wall, name=f"BASE_{nm}")
    y = lambda t: yo if s > 0 else -yo - t
    arm = bore(disc_plate(y(ARM_T), ARM_T, [p3, p1, tip], 8), "P1", "P3")
    assy.add(arm, name=f"ARM_{nm}")
    assy.add(bore(disc_plate(y(LINK_T), LINK_T, [p2, p4], 7), "P2", "P4"), name=f"LINK_{nm}")
    for n, p in (("P3", p3), ("P4", p4)):       # spacers between handle and outer plates
        ring = XZ(yo - GAP / 2 if s > 0 else -HANDLE_T / 2 - GAP / 2).center(*p).circle(4.6).circle(3.05).extrude(yo - HANDLE_T / 2 - GAP)
        assy.add(ring, name=f"SPACER_{n}_{nm}")
grip = (p3[0] - 34, p3[1] + 100)
assy.add(bore(disc_plate(-HANDLE_T / 2, HANDLE_T, [p4, p3, grip], 8), "P3", "P4"), name="HANDLE")
for n in ("P1", "P2"):                             # tube between the walls
    x, z = p1 if n == "P1" else p2
    assy.add(XZ(yw - GAP / 2).center(x, z).circle(5).circle(3.05).extrude(2 * yw - GAP), name=f"TUBE_{n}")
for n, j in J.items():
    j.add_to(assy, n)
# spindle between the arm plates, clamped by two nuts on square washers
sx, sz = tip
assy.add(place("ISO 4017 M8x60", at=(sx, 0, sz - 44), up=(0, 0, -1)), name="SPINDLE_M8x60")
for k, (z, d) in enumerate(((sz + 8, 1), (sz - 8, -1))):
    sq = cq.Workplane().rect(34, 30).extrude(6).cut(cq.Workplane().circle(4.5).extrude(6))
    assy.add(sq.translate((sx, 0, z if d > 0 else z - 6)), name=f"CLIP_{k}")
    assy.add(place("ISO 4032 M8", at=(sx, 0, z + 6 if d > 0 else z - 6), up=(0, 0, d)), name=f"NUT_{k}_M8")
apply_colors(assy)
HERE = os.environ.get("TRIAL_OUT", "."); OUT = os.path.join(HERE, "toggle_clamp.cad4ai")
json.dump({"parts": {"BASE_": {"material": "S235"}, "ARM_": {"material": "S355"}, "LINK_": {"material": "S355"}, "HANDLE": {"material": "S355", "motion": {"type": "linkage", "links": [["ARM_", "CLIP_", "SPINDLE", "NUT_"], "LINK_"]}}, "SPACER_": {"material": "S235"}, "TUBE_": {"material": "S235"}, "CLIP_": {"material": "S235"}}}, open(os.path.join(HERE, "toggle_clamp.parts.json"), "w"))
# four-bar: A = arm pivot, B = arm-handle, C = handle-link, D = link pivot
print(f"four-bar --a {p1[0]},0,{p1[1]} --b {p3[0]},0,{p3[1]:.4f} --c {p4[0]},0,{p4[1]:.4f} --d {p2[0]},0,{p2[1]}")
if __name__ == "__main__":
    assy.export(OUT)
