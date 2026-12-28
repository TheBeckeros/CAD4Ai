"""A one-stage gearbox, i = 2.5: two shafts with keyed gears and spacer sleeves in ball bearings, a housing cup and a cover with dowels, seals and screws."""
import json, math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import cadtools, cadquery as cq
from cadtools.lib_gears import gear_pair
from cadtools.parts import place, cut, apply_colors
from cadtools.shaft import shaft
from cadtools.strojtab import light as st
M, Z1, Z2 = 2.0, 20, 50   # module [mm], teeth
B = 24.0                  # width of the gears [mm] 22..36
WALL = 8.0                # housing wall [mm] 6..12
PLAY = 0.3                # axial play of the bearings [mm] 0.1..0.5
FLOOR = 6.0               # under the bearings [mm] 4..10
C = M * (Z1 + Z2) / 2     # between the shafts
A = cq.Assembly(name="gearbox")
cyl = lambda x, d, z0, z1: cq.Workplane(origin=(x, 0, z0)).circle(d / 2).extrude(z1 - z0)
s1 = shaft([("bearing", "6203-2RS"), ("shoulder", 6), ("hub", 20, B), ("d", 17, 8), ("bearing", "6203-2RS"), ("d", 15, 8), ("hub", 15, 34)])
s2 = shaft([("bearing", "6205-2RS"), ("shoulder", 3), ("hub", 30, B), ("d", 25, 5), ("bearing", "6205-2RS"), ("d", 22, 8), ("hub", 22, 40)])
g = gear_pair(M, Z1, Z2, B)
z0 = 18.0                                              # the gears' lower face on both shafts
top = z0 + B + 20                                     # upper face of the upper bearings
for nm, s, x, w in (("IN", s1, 0.0, g["gear1"]), ("OUT", s2, C, g["gear2"])):
    d = s.hubs[0].d
    w = s.hubs[0].cut_hub(w.translate((-x, 0, z0)).cut(cyl(0, d, 0, 80))).translate((x, 0, 0))
    w._cad4ai_std = {"standard": g["codes"][0 if nm == "IN" else 1]}
    A.add(w, name=f"{nm}_GEAR")
    A.add(cq.Workplane(obj=s.body.val().translate(cq.Vector(x, 0, 0))), name=f"{nm}_SHAFT")
    for k, (code, p) in s.parts.items():
        q = cq.Workplane(obj=p.val().translate(cq.Vector(x, 0, 0))); q._cad4ai_std = {"standard": code, "type": "bearing" if "BEAR" in k else "purchased"}
        A.add(q, name=f"{nm}_{k}")
    di = 17.0 if nm == "IN" else 25.0
    A.add(cyl(x, di + 7, z0 + B, z0 + B + (8 if nm == "IN" else 5)).cut(cyl(x, di, 0, 80)), name=f"{nm}_SLEEVE")
r1, r2 = M * (Z1 + 2) / 2 + 9, M * (Z2 + 2) / 2 + 6     # inside radii round the gears
def drop(e, z0, z1):                                    # the outline round both gears, e outside of it
    a, b = r1 + e, r2 + e
    q = math.acos((a - b) / C)                          # the common tangents of the two circles
    p = [(a * math.cos(q), a * math.sin(q)), (C + b * math.cos(q), b * math.sin(q))]
    return (cq.Workplane(origin=(0, 0, z0)).moveTo(*p[0]).lineTo(*p[1]).threePointArc((C + b, 0), (p[1][0], -p[1][1])).lineTo(p[0][0], -p[0][1]).threePointArc((-a, 0), p[0]).close().extrude(z1 - z0))
split = z0 + B + 2
cup = drop(WALL + 8, -FLOOR, split).cut(drop(0, 15, split + 1))
lid = drop(WALL + 8, split, top + FLOOR).cut(drop(0, split - 1, split + 1.5))
B1, B2 = st.bearing("6203"), st.bearing("6205")
for x, b, wd in ((0.0, B1, 12.0), (C, B2, 15.0)):
    cup = cup.cut(cyl(x, b.D, 0, 20)).cut(cyl(x, b.housing_shoulder_D, -3, 1))
    lid = lid.cut(cyl(x, b.D, split - 1, top + PLAY))
for x, b, d in ((0.0, B1, 16.0), (C, B2, 23.5)):
    lid = lid.cut(cyl(x, d, split, 200))
# screws round the flange, two dowels, feet
n, P = 0, []
for (x, r) in ((0.0, r1 + (WALL + 8) / 2), (C, r2 + (WALL + 8) / 2)):
    for a in ((105, 180, 255) if x == 0 else (-75, -25, 25, 75)):
        P.append((x + r * math.cos(math.radians(a)), r * math.sin(math.radians(a))))
for i, (x, y) in enumerate(P):
    at = (x, y, top + FLOOR)
    lid = cut(lid, "ISO 4762 M6x35", "cbore", at=at, anchor="flush"); cup = cut(cup, "ISO 4762 M6x35", "tapped", at=at, anchor="flush")
    A.add(place("ISO 4762 M6x35", at=at, anchor="flush"), name=f"SCREW_{i}_M6x35")
for i, (x, y) in enumerate(((C / 2, r1 + 22.5), (C / 2, -r1 - 22.5))):
    h = cq.Workplane(origin=(x, y, split - 10)).circle(3).extrude(20)
    boss = cq.Workplane(origin=(x, y, split - 14)).circle(7).extrude(28)
    cup = cup.cut(h); lid = lid.cut(h)
    A.add(place("ISO 2338 6m6x20", at=(x, y, split - 10)), name=f"DOWEL_{i}")
A.add(cup, name="CUP"); A.add(lid, name="COVER")
apply_colors(A)
D = os.environ.get("TRIAL_OUT", ".")
json.dump({"parts": {"CUP": {"material": "EN-GJL-250", "process": "cast, then milled"}, "COVER": {"material": "EN-GJL-250", "process": "cast, then milled"},
    "IN_GEAR": {"material": "C45", "motion": {"type": "rotate", "with": ["IN_SHAFT", "IN_KEY", "IN_SLEEVE"]}}, "OUT_GEAR": {"material": "C45", "motion": {"type": "rotate", "with": ["OUT_SHAFT", "OUT_KEY", "OUT_SLEEVE"]}},
    "IN_SHAFT": {"material": "C45"}, "OUT_SHAFT": {"material": "C45"}, "IN_SLEEVE": {"material": "S235"}, "OUT_SLEEVE": {"material": "S235"}}}, open(D + "/gearbox.parts.json", "w"))
json.dump({"hold": ["CUP zmin"], "loads": [{"name": "15 Nm in, 37 out", "kind": "USE", "on": "IN_SHAFT", "at": "zmax", "Nm": [0, 0, 15], "locked": ["OUT_GEAR"], "often": "thousands", "rpm": 960, "hours": 5000},
    {"name": "pulled by a belt", "kind": "USE", "on": "OUT_SHAFT", "at": "zmax", "N": [600, 0, 0], "locked": ["all"], "rpm": 384, "hours": 5000}]}, open(D + "/gearbox.loads.json", "w"))
if __name__ == "__main__":
    A.export(D + "/gearbox.cad4ai")
