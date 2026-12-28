"""A wall box for controls: a folded box with lips, cable glands' holes below, vents, a cover over it held by four sheet-metal screws in its rim, a mounting plate
on four studs inside."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import cadtools, cadquery as cq
from cadtools import tray
from cadtools.parts import place, cut, apply_colors
L, W, H, T = 300.0, 220.0, 110.0, 1.5     # outside [mm]
LIP = 14.0                                # folded edge of the box [mm] 12..25
RIM = 22.0                                # of the cover [mm] 16..40
A = cq.Assembly(name="enclosure")
box = tray.Tray(L, W, H, t=T, lip=LIP)
for u in (90, 150, 210):
    box.hole("front", u, 50, 20.5)
box.vents("left", W / 2, 55, 100, 45).vents("right", W / 2, 55, 100, 45)
for x in (30, L - 30):
    for y in (30, W - 30):
        box.hole("floor", x, y, 6.6)
cover = tray.lid(box, RIM)
print(box.text()); print(cover.text())
body, top = box.shape(), tray.place(box, cover)
k = 0
for y, up in ((-cover.over, (0, -1, 0)), (W + cover.over, (0, 1, 0))):       # through the cover's rim into the box's wall
    for x in (60, L - 60):
        at = (x, y, H - 12)
        top = cut(top, "ISO 7049 ST4.2x9.5", "clearance", at=at, up=up)
        body = cut(body, "ISO 7049 ST4.2x9.5", "tap", at=at, up=up)
        A.add(place("ISO 7049 ST4.2x9.5", at=at, up=up), name=f"COVER_SCREW_{k}_ST4.2x9.5"); k += 1
plate = cq.Workplane().box(230, 150, 2, centered=(True, True, False)).translate((L / 2, W / 2, 16 + T))
for i, (dx, dy) in enumerate(((-100, -60), (100, -60), (-100, 60), (100, 60))):
    x, y = L / 2 + dx, W / 2 + dy
    post = cq.Workplane(origin=(x, y, T)).polygon(6, 8 / .866).extrude(16).cut(cq.Workplane(origin=(x, y, T)).circle(1.65).extrude(20))
    A.add(post, name=f"SPACER_{i}")
    plate = plate.cut(cq.Workplane(origin=(x, y, 0)).circle(2.25).extrude(60))
    body = body.cut(cq.Workplane(origin=(x, y, -5)).circle(2.25).extrude(8))
    A.add(place("ISO 4762 M4x8", at=(x, y, 18 + T), up=(0, 0, 1)), name=f"PLATE_SCREW_{i}_M4x8")
    A.add(place("ISO 7380 M4x8", at=(x, y, 0), up=(0, 0, -1)), name=f"FLOOR_SCREW_{i}_M4x8")
A.add(body, name="BOX"); A.add(top, name="COVER"); A.add(plate, name="PLATE")
apply_colors(A)
D = os.environ.get("TRIAL_OUT", ".")
json.dump({"parts": {"BOX": {**box.info(), "finish": "satin #d8d9d6"}, "COVER": {**cover.info(), "finish": "satin #d8d9d6"}, "PLATE": {"material": "S235"}, "SPACER_": {"material": "S235"}}}, open(D + "/enclosure.parts.json", "w"))
json.dump({"hold": ["BOX zmin"], "loads": [{"name": "leaned on the cover", "kind": "USE", "on": "COVER", "at": [150, 110, 111.5], "N": [0, 0, -300], "spread": 40}, {"name": "devices 6 kg", "kind": "USE", "on": "PLATE", "at": "zmax", "N": [0, -60, 0], "often": "sustained"}]}, open(D + "/enclosure.loads.json", "w"))
if __name__ == "__main__":
    A.export(D + "/enclosure.cad4ai")
