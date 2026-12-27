"""The stress of one part (fem.free_body, used by `cad4ai loads`) against textbook formulas. Run: python benchmark/loads/textbook.py  (about a minute)"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import cadtools  # noqa: E402,F401
import cadquery as cq  # noqa: E402
import numpy as np  # noqa: E402
from cadtools import fem, loads  # noqa: E402

STEEL, W = (210000, 0.3, 235), cq.Workplane


def patch(shape, box, force=(0, 0, 0), torque=None):
    """(points, forces) spread evenly over the surface of a shape inside a box; a torque about +X through the origin."""
    p, _, w = loads._samples(shape, box, 400)
    w = w / w.sum()
    v = w[:, None] * np.asarray(force, float)
    if torque:
        r = p * [0, 1, 1]
        v = v + np.cross([1.0, 0, 0], r) * w[:, None] * torque / (w @ (r ** 2).sum(1))
    return p, v


def solve(s, *loads_):
    sh = s.val().wrapped
    ps = [patch(sh, *x) for x in loads_]
    return fem.free_body(sh, STEEL, np.concatenate([p for p, _ in ps]), np.concatenate([f for _, f in ps]), field=True)


B, cases = 1e3, []
bar = W().box(100, 10, 10)
cases.append(("bar in tension", bar, [((-51, -B, -B, -49.9, B, B), (-5000, 0, 0)), ((49.9, -B, -B, 51, B, B), (5000, 0, 0))], 5000 / 100))


def bent(s, l, F, I, c, h):
    """Four point bending: the middle third has a pure moment F/2 x a."""
    a = 0.3 * l
    pads = [((x - 3, -B, -B, x + 3, B, -h + 0.05), (0, 0, F / 2)) for x in (-l / 2 + 5, l / 2 - 5)]
    pads += [((x - 3, -B, h - 0.05, x + 3, B, B), (0, 0, -F / 2)) for x in (-l / 2 + 5 + a, l / 2 - 5 - a)]
    return s, pads, F / 2 * a * c / I


cases.append(("bar 10 x 10 in bending", *bent(W().box(200, 10, 10), 200, 1000, 10 ** 4 / 12, 5, 5)))
cases.append(("flat bar 40 x 4 in bending", *bent(W().box(200, 40, 4), 200, 300, 40 * 4 ** 3 / 12, 2, 2)))
tube = W("YZ", origin=(-100, 0, 0)).rect(30, 30).rect(24, 24).extrude(200)
cases.append(("square tube 30 x 3 in bending", *bent(tube, 200, 4000, (30 ** 4 - 24 ** 4) / 12, 15, 15)))
beam = W().box(500, 40, 6).translate((0, 0, 22)).union(W().box(500, 40, 6).translate((0, 0, -22))).union(W().box(500, 5, 40))      # long: its flanges bend under the pads
cases.append(("I beam 50 x 40 in bending", *bent(beam, 500, 6000, (40 * 50 ** 3 - 35 * 38 ** 3) / 12, 25, 25)))
shaft = W("YZ", origin=(-60, 0, 0)).circle(10).extrude(120)
cases.append(("round shaft d20 in torsion (von Mises)", shaft, [((-61, -B, -B, -45, B, B), (0, 0, 0), -1e5), ((45, -B, -B, 61, B, B), (0, 0, 0), 1e5)],
              math.sqrt(3) * 16 * 1e5 / (math.pi * 20 ** 3)))
hollow = W("YZ", origin=(-60, 0, 0)).circle(15).circle(12).extrude(120)
cases.append(("tube d30 x 3 in torsion (von Mises)", hollow, [((-61, -B, -B, -45, B, B), (0, 0, 0), -2e5), ((45, -B, -B, 61, B, B), (0, 0, 0), 2e5)],
              math.sqrt(3) * 2e5 * 15 / (math.pi / 2 * (15 ** 4 - 12 ** 4))))
for d, w, k in ((10, 40, 2.42), (20, 40, 2.16)):                     # Peterson / Howland: Kt on the net section
    plate = W().box(140, w, 5).faces(">Z").workplane().hole(d)
    cases.append((f"plate {w} wide with a hole d{d} in tension", plate, [((-71, -B, -B, -69.9, B, B), (-4000, 0, 0)), ((69.9, -B, -B, 71, B, B), (4000, 0, 0))], k * 4000 / ((w - d) * 5)))
for r, k in ((4, 1.35), (1, 1.95)):                                  # Peterson: stepped flat bar D/d = 1.5 in tension, r/d = 0.2 and 0.05
    s = W().box(60, 30, 8).translate((-30, 0, 0)).union(W().box(60, 20, 8).translate((30, 0, 0)))
    s = s.edges(cq.selectors.BoxSelector((-0.1, -10.1, -9), (0.1, 10.1, 9))).fillet(r)
    cases.append((f"step 30 to 20 with radius {r} in tension", s, [((-61, -B, -B, -59.9, B, B), (-8000, 0, 0)), ((59.9, -B, -B, 61, B, B), (8000, 0, 0))], k * 8000 / 160))

if __name__ == "__main__":
    print("| Case | Formula [MPa] | Solver [MPa] | Ratio | Voxel [mm] | s |\n|---|---|---|---|---|---|")
    for name, s, ls, want in cases:
        t = time.time()
        r = solve(s, *ls)
        if "stress" in r and ("bending" in name or "torsion" in name):       # the formula holds away from the places where the forces go in
            r["peak"] = float(r["stress"][np.abs(r["nodes"][:, 0]) < 15].max())
        print(f"| {name} | {want:.1f} | {r['peak']:.1f} | {r['peak'] / want:.2f} | {r['voxel']:.2f} | {time.time() - t:.1f} |" if "peak" in r else f"| {name} | {want:.1f} | {r['not']} | | | |", flush=True)
