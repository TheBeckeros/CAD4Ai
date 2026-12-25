"""Fast box and distance of freeform bodies (cadtools/free.py) agree with exact geometry; a real overlap of seated freeform parts is
found, a seat is a touch. Run: python tests/test_free.py"""
import math
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)


def main():
    import cadquery as cq
    import numpy as np
    from cadtools import collide, core, free, subd as S
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    bad = []
    c = S.revolve([(45, 0), (70, 0), (73, 45), (68, 100), (50, 150), (47, 195), (48, 220)], n=12)
    c.warp(lambda x, y, z: (x - 0.1 * max(0, z - 140) * (x < 0), y, z))
    body = c.solid()
    pts = c.sample(5)[0]
    b = free.box(body.solid.wrapped)
    if not free.heavy(body.solid.wrapped) or max(abs(np.r_[pts.min(0), pts.max(0)] - b)) > 0.004:
        bad.append(f"box {b} vs samples {np.r_[pts.min(0), pts.max(0)]}")
    turned = body.solid.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 2, 3), 37)     # a turned part: extremes inside the faces and on edges
    cut = turned.cut(cq.Solid.makeBox(500, 500, 500, cq.Vector(-250, -250, 90)))
    top = core.bbox(cut.wrapped)
    if abs(top[5] - 90) > 1e-6:
        bad.append(f"box of a cut body ends at {top[5]}, not at the cut (90)")
    ball = S.box((40, 40, 40), (2, 2, 2)).solid().solid
    for d in ((95, 0, 60), (0, 110, 150), (60, 60, 230), (-80, 5, 20)):
        o = ball.translate(cq.Vector(*d))
        t = BRepExtrema_DistShapeShape(body.solid.wrapped, o.wrapped).Value()
        r = free.distance(body.solid.wrapped, o.wrapped)
        if t > 1e-6 and abs(r[0] - t) > 1e-4:
            bad.append(f"distance at {d}: {r[0]:.6f}, exact {t:.6f}")
    seat = cq.Solid.makeCylinder(80, 40, cq.Vector(0, 0, -20)).cut(body.solid)
    A = core.Inst("BODY", body.solid.wrapped, "a", {}, "")
    for shift, kind in ((0.0, "touch"), (0.03, "COLLISION"), (-0.5, "clearance")):
        r = collide._pair(A, core.Inst("SEAT", seat.translate(cq.Vector(0, 0, shift)).wrapped, "b", {}, ""))
        if r["kind"] != kind:
            bad.append(f"seat moved by {shift}: {r['kind']} (expected {kind}), depth {r.get('depth_max')}, overlap {r.get('overlap_mm3')}")
        if kind == "clearance" and not (0 < r["d"] <= 0.5 / math.cos(0)):
            bad.append(f"seat moved by {shift}: distance {r['d']}")
    # a ball in a freeform shell, in the middle and off it: the bounded search finds the same nearest place
    from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
    shell = cq.Workplane().sphere(60).cut(cq.Workplane().sphere(50)).cut(cq.Workplane().box(200, 200, 100, centered=(True, True, False)).translate((0, 0, 30)))
    shell = BRepBuilderAPI_NurbsConvert(shell.val().wrapped, True).Shape()
    for at, want in ((0, 10.0), (-7, 3.0)):
        r = free.distance(shell, cq.Workplane().sphere(40).translate((0, 0, at)).val().wrapped)
        if r is None or abs(r[0] - want) > 1e-3:
            bad.append(f"ball in a shell at {at}: {r} (expected {want})")
    if bad:
        print("FAIL\n  " + "\n  ".join(bad))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
