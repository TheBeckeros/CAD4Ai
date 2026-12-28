"""A small belt conveyor, 600 mm between the rollers, belt 180 mm. Three faults are left in: rollers welded to C45 shafts, which then do not go between two
plates that are welded to each other, and no play for the bearings."""
import json, math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import cadtools, cadquery as cq
from cadtools import belt
from cadtools.parts import place, apply_colors
from cadtools.shaft import shaft
# --- Belt ---
AXLES = 600.0    # between the rollers [mm] 400..1500
ROLLER = 60.0    # roller outside [mm] 50..90
WIDE = 180.0     # belt width [mm] 100..400
THICK = 2.0      # belt [mm] 1.5..4
# --- Frame ---
GAP = 220.0      # between the side plates [mm] 150..450
PLATE = 6.0      # side plates [mm] 4..10
HIGH = 100.0     # side plate height [mm] 80..160
FEET = 150.0     # axle above the table [mm] 110..400
TRAVEL = 20.0    # tensioning [mm] 10..40
MOTOR_DROP = 85.0  # motor axle under the drive axle [mm] 70..120

cyl = lambda d, y0, y1, x, z: cq.Workplane("XZ", origin=(x, y1, z)).circle(d / 2).extrude(y1 - y0)
box = lambda x0, x1, y0, y1, z0, z1: cq.Workplane().box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))
H = FEET
A = cq.Assembly(name="dopravnik")
IN, OUT = GAP / 2, GAP / 2 + PLATE            # side plate from IN to OUT
b = belt.flat(THICK, WIDE, [("DRIVE_ROLLER", (AXLES, 0, H), ROLLER), ("TAIL_ROLLER", (0, 0, H), ROLLER)], axis=(0, -1, 0), length=round(2 * AXLES + math.pi * (ROLLER + THICK)))
tx = b.at["TAIL_ROLLER"][0]
print(b.text())
A.add(b.belt(), name="CONVEYOR_BELT")
t = belt.timing("5M", [("DRIVE_PULLEY", (AXLES, -OUT - 30, H), 40), ("MOTOR_PULLEY", (AXLES - 40, -OUT - 30, H - MOTOR_DROP), 20)], width=15, axis=(0, -1, 0))
mx, my, mz = t.at["MOTOR_PULLEY"]
print(t.text(Nm=2))
A.add(t.belt(), name="DRIVE_BELT")

# shafts: from -y to +y
def axle(drive):
    L = []
    if drive:
        L += [("hub", 17, 26)]
    L += [("bearing", "6004-2RS"), ("d", 25, 2 * OUT), ("bearing", "6004-2RS")]
    return shaft(L)
sides = {}
for nm, x, drive in (("DRIVE", AXLES, True), ("TAIL", tx, False)):
    s = axle(drive)
    z0 = next(q[0] for q in s.stations if "bearing" in q[2])
    print(nm, s.stations)
    loc = cq.Location(cq.Plane(origin=(x, -OUT - 12 - z0, H), xDir=(1, 0, 0), normal=(0, 1, 0)))
    sides[nm] = s
    A.add(cq.Workplane(obj=s.body.val().moved(loc)), name=f"{nm}_SHAFT")
    for k, (code, w) in s.parts.items():
        q = cq.Workplane(obj=w.val().moved(loc)); q._cad4ai_std = {"standard": code, "type": "bearing" if "BEAR" in k else "purchased"}
        A.add(q, name=f"{nm}_{k}")
    # roller: a tube with two discs welded on the shaft
    tube = cyl(ROLLER, -WIDE / 2 - 10, WIDE / 2 + 10, x, H).cut(cyl(ROLLER - 6, -200, 200, x, H))
    A.add(tube, name=f"{nm}_ROLLER")
    for k, y in (("L", WIDE / 2 - 4), ("R", -WIDE / 2 - 4)):
        A.add(cyl(ROLLER - 6, y, y + 8, x, H).cut(cyl(25, -200, 200, x, H)), name=f"{nm}_DISC_{k}")
p = t.pulley("DRIVE_PULLEY", hub=(32, 6), flanges=False)
p = p.cut(cyl(17, -OUT - 60, -OUT, AXLES, H))
loc = cq.Location(cq.Plane(origin=(AXLES, -OUT - 12 - next(q[0] for q in sides["DRIVE"].stations if "bearing" in q[2]), H), xDir=(1, 0, 0), normal=(0, 1, 0)))
p = cq.Workplane(obj=sides["DRIVE"].hubs[0].cut_hub(cq.Workplane(obj=p.val().moved(loc.inverse))).val().moved(loc))
A.add(p, name="DRIVE_PULLEY")
plates = {s: box(-60, AXLES + 60, *((IN, OUT) if s > 0 else (-OUT, -IN)), H - HIGH / 2 - 10, H + HIGH / 2 - 20) for s in (1, -1)}
for s in (1, -1):
    for nm, x in (("DRIVE", AXLES), ("TAIL", tx)):
        y0, y1 = (OUT, OUT + 16) if s > 0 else (-OUT - 16, -OUT)
        h = box(x - 30, x + 30, y0, y1, H - 30, H + 30).edges("|Y").chamfer(6)
        seat = (OUT, OUT + 12) if s > 0 else (-OUT - 12, -OUT)
        h = h.cut(cyl(42, *seat, x, H)).cut(cyl(36, y0 - 1, y1 + 1, x, H))
        plates[s] = plates[s].cut(cyl(44, -OUT - 1, OUT + 1, x, H) if nm == "DRIVE" else cq.Workplane("XZ", origin=(x, s * 200, H)).slot2D(44 + 2 * TRAVEL, 44).extrude(s * 200))
        for i, (dx, dz) in enumerate(((23, 23), (-23, 23), (-23, -23), (23, -23))):
            sc = place("ISO 4017 M6x30", at=(x + dx, s * (OUT + 16), H + dz), up=(0, s, 0))
            h = h.cut(cyl(6.6, -300, 300, x + dx, H + dz))
            plates[s] = plates[s].cut(cyl(6.6, -300, 300, x + dx, H + dz) if nm == "DRIVE" else cq.Workplane("XZ", origin=(x + dx, 300, H + dz)).slot2D(6.6 + 2 * TRAVEL, 6.6).extrude(600))
            A.add(sc, name=f"{nm}_SCREW_{'L' if s > 0 else 'R'}{i}_M6x30")
            A.add(place("ISO 7089 M6", at=(x + dx, s * IN, H + dz), up=(0, -s, 0)), name=f"{nm}_WASHER_{'L' if s > 0 else 'R'}{i}")
            A.add(place("ISO 7040 M6", at=(x + dx, s * (IN - 1.6), H + dz), up=(0, -s, 0)), name=f"{nm}_NUT_{'L' if s > 0 else 'R'}{i}_M6")
        A.add(h, name=f"{nm}_HOUSING_{'L' if s > 0 else 'R'}")
# cross tubes and the deck under the belt, welded between the plates
for i, x in enumerate((110, AXLES / 2, AXLES - 110)):
    A.add(box(x - 15, x + 15, -IN, IN, H - 15, H + 15).cut(box(x - 13, x + 13, -IN - 1, IN + 1, H - 13, H + 13)), name=f"CROSS_{i}")
A.add(box(60, AXLES - 60, -WIDE / 2 - 8, WIDE / 2 + 8, H + ROLLER / 2 - 3.2, H + ROLLER / 2 - .2), name="DECK")
for i, x in enumerate((110, AXLES / 2, AXLES - 110)):
    A.add(box(x - 10, x + 10, -80, 80, H + 15, H + ROLLER / 2 - 3.2), name=f"RIB_{i}")
# motor on the right plate
plates[-1] = plates[-1].union(box(mx - 45, mx + 45, -OUT, -IN, mz - 45, H - 40))
plates[-1] = plates[-1].cut(cyl(37, -300, 0, mx, mz))
motor = cyl(60, -IN, -IN + 110, mx, mz).union(cyl(36, -OUT + 2, -IN, mx, mz)).union(cyl(10, -OUT - 45, -IN, mx, mz))
for i in range(4):
    a = math.radians(45 + 90 * i); x, z = mx + 24 * math.cos(a), mz + 24 * math.sin(a)
    plates[-1] = plates[-1].cut(cyl(5.5, -300, 0, x, z))
    motor = motor.cut(cyl(4.2, -IN - 1, -IN + 12, x, z))
    A.add(place("ISO 4762 M5x14", at=(x, -OUT, z), up=(0, -1, 0)), name=f"MOTOR_SCREW_{i}_M5x14")
A.add(motor, name="GEARMOTOR")
A.add(t.pulley("MOTOR_PULLEY", bore=10, hub=(22, 8)), name="MOTOR_PULLEY")
for s in (1, -1):
    n = "L" if s > 0 else "R"
    for i, x in enumerate((-20, AXLES + 10)):
        y = (OUT - PLATE, OUT) if s > 0 else (-OUT, -OUT + PLATE)
        plates[s] = plates[s].union(box(x, x + 30, *y, 0, H - HIGH / 2))
        A.add(box(x - 10, x + 40, *((OUT, OUT + 40) if s > 0 else (-OUT - 40, -OUT)), 0, 5), name=f"FOOT_{n}{i}")
    A.add(plates[s], name=f"SIDE_{n}")
apply_colors(A)
D = os.environ.get("TRIAL_OUT", ".")
json.dump({"parts": {"SIDE_": {"material": "S235"}, "CROSS_": {"material": "S235"}, "FOOT_": {"material": "S235"}, "RIB_": {"material": "S235"}, "DECK": {"material": "S235"},
  "DRIVE_SHAFT": {"material": "C45"}, "TAIL_SHAFT": {"material": "C45"}, "DRIVE_DISC": {"material": "S235"}, "TAIL_DISC": {"material": "S235"},
  "DRIVE_ROLLER": {"material": "S235", "motion": {"type": "rotate", "with": ["DRIVE_SHAFT", "DRIVE_DISC", "DRIVE_PULLEY", "DRIVE_KEY"]}},
  "TAIL_ROLLER": {"material": "S235", "motion": {"type": "rotate", "with": ["TAIL_SHAFT", "TAIL_DISC"]}},
  "MOTOR_PULLEY": {"material": "AlMgSi1", "motion": "rotate"}, "DRIVE_PULLEY": {"material": "AlMgSi1"},
  "DRIVE_HOUSING": {"material": "S235"}, "TAIL_HOUSING": {"material": "S235"}, "GEARMOTOR": {"type": "electrical"}}}, open(D + "/conveyor.parts.json", "w"))
json.dump({"hold": ["FOOT_* zmin"], "joined": ["SIDE_* + CROSS_* weld", "SIDE_* + FOOT_* weld", "CROSS_* + RIB_* weld", "RIB_* + DECK weld", "*_DISC_* + *_ROLLER weld", "*_DISC_* + *_SHAFT weld", "MOTOR_PULLEY + GEARMOTOR"],
  "loads": [{"name": "10 kg on the belt", "kind": "USE", "on": "DECK", "at": "zmax", "kg": 20}, {"name": "leaned on", "kind": "USE", "on": "SIDE_L", "at": "zmax", "N": [0, -300, -300]},
  {"name": "belt pull", "kind": "USE", "on": "DRIVE_ROLLER", "at": "xmax", "N": [-400, 0, 0], "often": "thousands", "locked": ["all"]}]}, open(D + "/conveyor.loads.json", "w"))
if __name__ == "__main__":
    A.export(D + "/conveyor.cad4ai")
