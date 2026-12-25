"""subd.skin / lattice: a net of struts as one valid body of the asked thickness. Run: python tests/test_subd_skin.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import subd as S  # noqa: E402


def body(c, levels=2):
    b = c.solid(levels=levels)
    assert b.valid and b.solid.ShapeType() == "Solid" and b.volume > 0, c
    return b


def refused(fn, word):
    try:
        fn()
    except S.CageError as e:
        assert word in str(e), e
    else:
        raise AssertionError(f"not refused: {word}")


# a straight strut is a round bar of the asked radius with flat ends exactly at its nodes
b = body(S.skin([(0, 0, 0), (100, 0, 0)], [(0, 1)], 5, "flat"))
assert abs(b.volume / (math.pi * 25 * 100) - 1) < 0.005, b.volume
bb = b.solid.BoundingBox()
assert abs(bb.xmin) < 0.01 and abs(bb.xmax - 100) < 0.01 and abs(bb.zlen - 10) < 0.15

# a closed ring (its section must come back to itself), a chain, a corner of a frame (one side of the knot empty)
ring = [(30 * math.cos(a), 30 * math.sin(a), 6 * math.sin(2 * a)) for a in (i * math.pi / 6 for i in range(12))]
b = body(S.skin(ring, [(i, (i + 1) % 12) for i in range(12)], 4))
assert b.solid.isInside(cq.Vector(*ring[0])) and not b.solid.isInside(cq.Vector(0, 0, 0))
body(S.skin([(0, 0, 0), (40, 0, 0), (60, 30, 0), (60, 60, 30)], [(0, 1), (1, 2), (2, 3)], 5))
b = body(S.skin({"c": (0, 0, 0), "x": (30, 0, 0), "y": (0, 30, 0), "z": (0, 0, 30)}, [("c", "x"), ("c", "y"), ("c", "z")], 3))
assert b.solid.isInside(cq.Vector(0, 0, 0))

# a tree: every branch with its own radius, in the middle of a strut about the mean of its ends
nodes, r = {"root": (0, 0, 0), "k": (0, 0, 30), "a": (-20, 0, 60), "b": (22, 0, 58)}, {"root": 8, "k": 6, "a": 3, "b": 3}
b = body(S.skin(nodes, [("root", "k"), ("k", "a"), ("k", "b")], r, "flat"))
disc = b.solid.intersect(cq.Workplane("XY").box(60, 60, .2).translate((0, 0, 8)).val()).Volume() / .2
assert 6 < math.sqrt(disc / math.pi) < 8.2, disc

# lattices: one body, open through and through, thickness by a cut across a strut
for kind, cell in (("cubic", 15), ("bcc", 15), ("diamond", 20)):
    b = body(S.lattice((0, 0, 0), (cell, cell, cell), cell, 1.2, kind))
    assert b.volume < 0.5 * cell ** 3, (kind, b.volume)
ball = S.lattice((0, 0, 0), (40, 40, 40), 10, .8, "bcc", inside=lambda x, y, z: math.dist((x, y, z), (20, 20, 20)) < 13)
assert max(math.dist(p, (20, 20, 20)) for p in ball.P) < 17

refused(lambda: S.skin([(0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10)], [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)], 4), "long")
refused(lambda: S.skin([(0, 0, 0), (50, 0, 0), (50, 5, 0), (0, 0, 50)], [(0, 1), (0, 2), (0, 3)], 1), "deg apart")
refused(lambda: S.lattice((0, 0, 0), (10, 10, 10), 5, .5, "octopus"), "kind")
refused(lambda: S.skin([(0, 0, 0), (1, 0, 0)], [(0, 7)], .1), "two nodes")
print("test_subd_skin: ok")
