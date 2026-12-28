import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import cadtools
import cadquery as cq
from cadtools import snap
from cadtools.parts import place, cut, apply_colors
from cadtools.expect import expect

# --- Board ---
PCB_L = 58.0     # board length [mm] 30..120
PCB_W = 30.0     # board width [mm] 20..80
PCB_T = 1.6      # board thickness [mm]
HOLES_X = 52.0   # board holes, along [mm]
HOLES_Y = 24.0   # board holes, across [mm]
TOP_H = 14.0     # tallest part on the board [mm] 5..30
# --- Case ---
WALL = 2.0       # wall [mm] 1.6..3
PLAY = 1.0       # board to wall [mm] 0.5..3
POST_H = 5.0     # under the board [mm] 3..12
R = 6.0          # outer corner [mm] 3..12
LID_T = 2.4      # lid [mm] 2..4

L, W = PCB_L + 2 * (PLAY + WALL), PCB_W + 2 * (PLAY + WALL)
Z_PCB = WALL + POST_H
H = Z_PCB + PCB_T + TOP_H + 1.0
out = cq.Workplane().rect(L, W).extrude(H).edges("|Z").fillet(R).faces("<Z").edges().chamfer(.8)
inner = cq.Workplane(origin=(0, 0, WALL)).rect(L - 2 * WALL, W - 2 * WALL).extrude(H).edges("|Z").fillet(R - WALL)
case = out.cut(inner)
pts = [(x * HOLES_X / 2, y * HOLES_Y / 2) for x in (-1, 1) for y in (-1, 1)]
posts = cq.Workplane(origin=(0, 0, WALL - .1)).pushPoints(pts).circle(3.4).extrude(POST_H + .1)
case = case.union(posts.intersect(cq.Workplane().rect(L - .2, W - .2).extrude(H)))
for x, y in pts:
    case = cut(case, "insert M2.5", "hole", at=(x, y, Z_PCB)) if False else case.cut(cq.Workplane(origin=(x, y, Z_PCB)).circle(1.1).extrude(-POST_H + .6))
# USB-C, in the wall at +X, under the board's top face
usb_z = Z_PCB + PCB_T + 1.7
case = case.cut(cq.Workplane("YZ", origin=(L / 2 - WALL - 1, 0, 0)).center(0, usb_z).slot2D(10.5, 4.6).extrude(WALL + 2))
# vents in both long sides
for k in range(-3, 4):
    case = case.cut(cq.Workplane("XZ", origin=(0, W, 0)).center(k * 5, H * .62).slot2D(9, 1.8, 90).extrude(2 * W))
# keyholes to hang it on two screws
for x in (-18, 18):
    case = case.cut(cq.Workplane().center(x, 0).circle(3.8).extrude(WALL)).cut(cq.Workplane().center(x, 3.5).slot2D(9, 3.8, 90).extrude(WALL))
# lid with two snap hooks on the short... long sides
s = snap.hook(undercut=1.2, width=10, material="PETG")
print(s.text())
lid = cq.Workplane(origin=(0, 0, H)).rect(L, W).extrude(LID_T).edges("|Z").fillet(R).faces(">Z").edges().chamfer(.8)
rim = cq.Workplane(origin=(0, 0, H - 2.0)).rect(L - 2 * WALL - .4, W - 2 * WALL - .4).extrude(2.05).edges("|Z").fillet(R - WALL - .2)
rim = rim.cut(cq.Workplane(origin=(0, 0, H - 3)).rect(L - 2 * WALL - 4, W - 2 * WALL - 4).extrude(4))
lid = lid.union(rim)
for sgn in (1, -1):
    b = s.body.rotate((0, 0, 0), (1, 0, 0), 180)                    # root up, grows down; the hook points to +X
    b = b.rotate((0, 0, 0), (0, 0, 1), 0 if sgn > 0 else 180).translate((sgn * (L / 2 - WALL - .2 - s.thick), 0, H))
    w = s.window(wall=WALL).rotate((0, 0, 0), (1, 0, 0), 180).rotate((0, 0, 0), (0, 0, 1), 0 if sgn > 0 else 180).translate((sgn * (L / 2 - WALL - .2 - s.thick), 0, H))
    lid = lid.union(b); case = case.cut(w)
pcb = cq.Workplane(origin=(0, 0, Z_PCB)).rect(PCB_L, PCB_W).extrude(PCB_T).edges("|Z").fillet(2)
pcb = pcb.cut(cq.Workplane(origin=(0, 0, 0)).pushPoints(pts).circle(1.4).extrude(40))
assy = cq.Assembly(name="cidlo")
assy.add(case, name="CASE", color=cq.Color(.22, .24, .27)); assy.add(lid, name="LID", color=cq.Color(.85, .86, .84)); assy.add(pcb, name="PCB", color=cq.Color(.1, .4, .2))
usb = cq.Workplane("YZ", origin=(PCB_L / 2 - 7, 0, 0)).center(0, usb_z).slot2D(8.94, 3.2).extrude(7.5)
assy.add(usb, name="USB_C", color=cq.Color(.7, .7, .72))
for i, (x, y) in enumerate(pts):
    assy.add(place("ISO 7045 M2.5x6", at=(x, y, Z_PCB + PCB_T)), name=f"SCREW_{i}_M2.5x6")
expect("CASE", "LID").clearance(min=0)
HERE = os.environ.get("TRIAL_OUT", ".")
json.dump({"parts": {"CASE": {"material": "PETG", "process": "print", "print": {"up": [0, 0, 1]}}, "LID": {"material": "PETG", "process": "print", "print": {"up": [0, 0, -1]}}, "PCB": {"type": "electrical"}, "USB_C": {"type": "electrical"}}}, open(os.path.join(HERE, "sensor_case.parts.json"), "w"))
if __name__ == "__main__":
    assy.export(os.path.join(HERE, "sensor_case.cad4ai"))
