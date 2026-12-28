"""Stolní lampa s ramenem vyváženým tažnou pružinou; stojí v každé poloze jen třením čepů."""
import json, math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import cadtools, cadquery as cq
from cadtools import spring
from cadtools.parts import pin_joint, place, apply_colors
ARM = 420.0      # pivot to head [mm] 250..600
POST = 150.0     # arm pivot above the table [mm] 90..260
UP = 95.0        # spring hook above the pivot [mm] 60..130
ANGLE = 40.0     # arm as drawn [deg] 5..75
BASE_D = 190.0   # foot [mm] 140..260
BASE_T = 16.0    # foot thickness [mm] 8..25
W = 19.0         # width of the arm [mm] 10..20
WEIGHT = 815.0   # moment of the arm when level, cad4ai effort [Nmm] 200..2000
B = spring.balance(WEIGHT, (5, 75), hook=UP - 2.5, arm=(45, 130), outer=11.5)
AT = B.arm
print(B.text())
a = math.radians(ANGLE)
ux, uz = math.cos(a), math.sin(a)
P = lambda s, t=0.0: (s * ux - t * uz, 0, POST + s * uz + t * ux)      # on the arm: along, across
XZ = lambda y: cq.Workplane("XZ", origin=(0, y, 0))
A = cq.Assembly(name="lampa")
foot = cq.Workplane().circle(BASE_D / 2).extrude(BASE_T).edges(">Z").fillet(6).edges("<Z").chamfer(1).translate((40, 0, 0))
# two post plates, waisted, joined above by the pin that holds the spring
top = POST + UP
side = lambda y: (XZ(y + 2).moveTo(-22, BASE_T).lineTo(22, BASE_T).threePointArc((13, POST / 2 + 8), (12, POST)).lineTo(9, top).threePointArc((0, top + 9), (-9, top)).lineTo(-12, POST).threePointArc((-13, POST / 2 + 8), (-22, BASE_T)).close().extrude(4))
half = W / 2 + 1.5
pivot = pin_joint(6, grip=2 * (half + 4), at=(0, -(half + 4), POST), up=(0, -1, 0), play=0.1)
hook = pin_joint(5, grip=2 * (half + 4), at=(0, -(half + 4), top), up=(0, -1, 0), play=0.1)
for n, y in (("L", half + 2), ("R", -half - 2)):
    p = hook.cut(pivot.cut(side(y)))
    tab = cq.Workplane().box(44, 4, 10, centered=(True, True, False)).translate((0, y, BASE_T - 10))
    foot = foot.cut(cq.Workplane().box(44.2, 4.2, 20, centered=(True, True, False)).translate((0, y, BASE_T - 10)))
    A.add(p.union(tab), name=f"POST_{n}")
pivot.add_to(A, "PIVOT"); hook.add_to(A, "HOOK")
# arm: a round tube flattened at the pivot -> an oval bar with a slot for the spring's pin
arm = cq.Workplane("XZ", origin=(0, W / 2, 0)).slot2D(ARM + 24, 20).extrude(W).translate((ARM / 2 - 6, 0, 0)).edges("|X").fillet(3)
arm = arm.cut(cq.Workplane().box(AT + 34, W - 6, 40).translate((AT / 2 + 4, 0, 0)))                 # fork for the spring
arm = arm.cut(cq.Workplane("XZ", origin=(AT, 20, 0)).circle(2).extrude(40))
arm = arm.rotate((0, 0, 0), (0, 1, 0), -ANGLE).translate((0, 0, POST))
arm = pivot.cut(arm)
arm = arm.cut(cq.Workplane(origin=(P(ARM - 14)[0], 0, 0)).circle(5).extrude(2000))
A.add(arm, name="ARM")
e = P(AT)
A.add(cq.Workplane("XZ", origin=(e[0], W / 2, e[2])).circle(2).extrude(W), name="ARM_PIN")
# head: a cone shade hanging straight down from the end
h = P(ARM - 14)
shade = cq.Workplane("XZ").polyline([(0, 0), (14, 0), (60, -70), (58.6, -70), (13, -1.6), (0, -1.6)]).close().revolve(360, (0, 0, 0), (0, 1, 0)).translate((h[0], 0, h[2] - 26))

shade = shade.union(cq.Workplane(origin=(h[0], 0, h[2] - 26.5)).circle(4.95).extrude(30))
A.add(shade, name="SHADE")
bulb = cq.Workplane("XZ").moveTo(0, -1.6).lineTo(9, -1.6).lineTo(9, -18).threePointArc((20, -42), (0, -58)).close().revolve(360, (0, 0, 0), (0, 1, 0)).translate((h[0], 0, h[2] - 26))
A.add(bulb, name="BULB")
A.add(foot, name="FOOT")
# the spring between the hook pin and the pin in the arm
top_p, low_p = (0, 0, top), e
L = math.dist(top_p, low_p)
d_in = [(b - q) / L for q, b in zip(top_p, low_p)]
at = tuple(q - d * 2.5 for q, d in zip(top_p, d_in)); to = tuple(q - d * -2 for q, d in zip(low_p, d_in))
if __name__ == "__main__":
    s = B.spring
    A.add(s.place(at=at, to=to, ends=("POST_L", "ARM"), turn=90), name="SPRING")
    apply_colors(A)
    D = os.environ.get("TRIAL_OUT", ".")
    json.dump({"parts": {"FOOT": {"material": "S235", "finish": "matte #1d1f22"}, "POST_": {"material": "S235", "finish": "satin #1d1f22"}, "ARM": {"material": "buk", "motion": {"type": "hinge", "axis": [0, -1, 0], "origin": [0, 0, POST], "range": [5 - ANGLE, 75 - ANGLE], "with": ["ARM_PIN", "SHADE", "BULB"]}},
        "ARM_PIN": {"material": "C45"}, "SHADE": {"material": "AlMgSi1", "finish": "gloss #c8442b"}, "BULB": {"material": "sklo", "type": "electrical"}}}, open(D + "/lamp.parts.json", "w"))
    A.export(D + "/lamp.cad4ai")
