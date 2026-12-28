import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import cadtools, cadquery as cq
from cadtools import spring
HERE = os.environ.get("TRIAL_OUT", ".")
assy = cq.Assembly(name="spr")
cyl = lambda d, h, z=0, x=0, y=0: cq.Workplane("XY", origin=(x, y, z)).circle(d / 2).extrude(h)
box = lambda a, b, c, at: cq.Workplane().box(a, b, c).translate(at)
# a plunger in a housing, pushed up by a spring round its rod
s = spring.compression(F1=10, L1=32, F2=25, L2=20, over=8, inside=16)
print(s.text())
base = box(170, 60, 6, (50, 0, -3))
house = cyl(26, 44).cut(cyl(16, 36, 4)).cut(cyl(8.4, 60, -5))
base = base.cut(cyl(9, 20, -10))
plunger = cyl(7.9, 62, -4).union(cyl(15.6, 4, 36))
assy.add(base, name="BASE"); assy.add(house, name="HOUSING"); assy.add(plunger, name="PLUNGER")
assy.add(s.place(at=(0, 0, 4), to=(0, 0, 36), ends=("HOUSING", "PLUNGER")), name="SPRING_C")
# a lever on a post, pulled back by an extension spring
post = box(8, 8, 50, (60, 10, 25)); 
lever = box(50, 5, 8, (75, 2, 40)).cut(cq.Workplane("XZ", origin=(60, 10, 40)).circle(2.55).extrude(20))
pin = cq.Workplane("XZ", origin=(60, 14, 40)).circle(2.5).extrude(18)
post = post.cut(cq.Workplane("XZ", origin=(60, 20, 40)).circle(2.5).extrude(20))
hp = lambda x, z: cq.Workplane("XZ", origin=(x, 0, z)).circle(1.2).extrude(14)
e = spring.extension(F1=3, L1=32, F2=9, L2=42, outer=8)
print(e.text())
lever = lever.union(hp(95, 40)); foot = box(8, 6, 14, (95, 2, 7)).union(hp(95, 8))
assy.add(post, name="POST"); assy.add(lever, name="LEVER"); assy.add(pin, name="PIVOT"); assy.add(foot, name="FOOT")
assy.add(e.place(at=(95, -8, 6.8), to=(95, -8, 41.2), ends=("FOOT", "LEVER"), turn=90), name="SPRING_E")
json.dump({"parts": {"BASE": {"material": "S235"}, "HOUSING": {"material": "S235"}, "PLUNGER": {"material": "C45", "motion": {"type": "prismatic", "axis": [0, 0, 1], "range": [-12, 0]}},
  "LEVER": {"material": "S235", "motion": {"type": "revolute", "axis": [0, 1, 0], "origin": [60, 0, 40], "range": [-20, 10]}}, "FOOT": {"material": "S235"}, "POST": {"material": "S235"}, "PIVOT": {"material": "C45"}}}, open(HERE + "/plunger_and_lever.parts.json", "w"))
if __name__ == "__main__":
    assy.export(HERE + "/plunger_and_lever.cad4ai")
