"""Dílenská skříňka z překližky 18 mm: 600 x 400 x 900, tři police, záda 6 mm, konfirmáty."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import cadtools, cadquery as cq
from cadtools import wood
from cadtools.parts import apply_colors
W = 800.0    # width [mm] 400..1200
D = 400.0    # depth [mm] 250..600
HI = 900.0   # height [mm] 500..2000
T = 18.0     # boards [mm] 15..22
BACK = 6.0   # back [mm] 4..8
SHELVES = 2  # [pieces] 1..5
box = lambda x0, x1, y0, y1, z0, z1: cq.Workplane().box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))
A = cq.Assembly(name="skrinka")
sides = {-1: box(0, T, 0, D, 0, HI), 1: box(W - T, W, 0, D, 0, HI)}
z = [80.0, *[80 + (HI - 80 - T) * k / (SHELVES + 1) for k in range(1, SHELVES + 1)], HI - T]
names = ["BOTTOM", *[f"SHELF_{k}" for k in range(1, SHELVES + 1)], "TOP"]
back = box(0, W, D, D + BACK, 60, HI)
for n, z0 in zip(names, z):
    b = box(T, W - T, 0, D, z0, z0 + T)
    for s in (-1, 1):
        for i, y in enumerate((50, D / 2, D - 50)):
            j = wood.screw("CONFIRMAT 7x50", at=(0 if s < 0 else W, y, z0 + T / 2), up=(s, 0, 0), through=T, into=W - 2 * T)
            sides[s] = j.cut(sides[s]); b = j.cut(b, "pilot"); j.add_to(A, f"{n}_{'L' if s < 0 else 'R'}{i}")
    for i, x in enumerate((80, W / 2, W - 80)):
        j = wood.screw("WOODSCREW 4x30", at=(x, D + BACK, z0 + T / 2), up=(0, 1, 0), through=BACK, into=D)
        back = j.cut(back); b = j.cut(b, "pilot"); j.add_to(A, f"{n}_B{i}")
    A.add(b, name=n)
A.add(sides[-1], name="SIDE_L"); A.add(sides[1], name="SIDE_R"); A.add(back, name="BACK")
apply_colors(A)
H = os.environ.get("TRIAL_OUT", ".")
json.dump({"parts": {n: {"material": "překližka"} for n in ("SIDE_", "SHELF_", "TOP", "BOTTOM", "BACK")}}, open(H + "/cabinet.parts.json", "w"))
json.dump({"loads": [{"name": "50 kg na polici", "kind": "USE", "on": "SHELF_1", "at": "zmax", "kg": 50, "often": "sustained"}, {"name": "opření o horní desku", "kind": "USE", "on": "TOP", "at": "zmax", "N": [150, 0, -400]}]}, open(H + "/cabinet.loads.json", "w"))
if __name__ == "__main__": A.export(H + "/cabinet.cad4ai")
