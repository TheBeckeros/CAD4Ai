"""The renderer without a graphics driver: what is nearer hides what is behind, exact colours for pictures that are read back, edges.
Run: python tests/test_raster.py"""
import os
import sys
import tempfile
import time

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402
from cadtools.insight import render  # noqa: E402

Q = np.array([[0, 1, 2], [0, 2, 3]])


def sheet(x0, x1, z0, z1, y0, y1):
    """A rectangle seen from -Y, its left edge at depth y0, its right edge at y1."""
    return np.array([[x0, y0, z0], [x1, y1, z0], [x1, y1, z1], [x0, y0, z1]], float)


cam = render.camera_for((-50, -50, -50), (50, 50, 50), (0, -1, 0), aspect=1, margin=1)
R, G = (200, 10, 10), (10, 200, 10)
# two sheets that cross like an X: left one is in front, right the other (painting from the back to the front cannot do it)
a, b = sheet(-50, 50, -50, 50, -40, 40), sheet(-50, 50, -50, 50, 40, -40)
im = render.draw([(a, Q, R), (b, Q, G)], [cam], (200, 200), flat=True)[0]
assert im.shape == (200, 200, 3) and (im[100, 20] == R).all() and (im[100, 180] == G).all(), (im[100, 20], im[100, 180])
assert len(np.unique(im.reshape(-1, 3), axis=0)) == 2                                           # nothing but the two colours: it can be read back
half = np.nonzero((im[100] == G).all(1))[0][0]
assert abs(half - 100) <= 1, half
# a small part gets its pixels, one behind gets none, black where nothing is
s = render.draw([(sheet(-10, 10, -10, 10, -5, -5), Q, R), (sheet(-5, 5, -5, 5, 20, 20), Q, G)], [cam], (200, 200), flat=True)[0]
assert not (s == G).all(-1).any() and abs((s == R).all(-1).sum() - 1600) <= 80 and not s[5, 5].any()
# the picture for people: white around, an edge between two bodies in one plane, no line across a flat face
p = render.draw([(sheet(-40, 0, -20, 20, 0, 0), Q, R), (sheet(0, 40, -20, 20, 0, 0), Q, R)], [cam], (200, 200))[0].astype(int)
assert (p[5, 5] == 255).all() and p[100, 99:102].sum(1).min() < 0.8 * p[100, 60].sum() and (p[100, 40:90] == p[100, 60]).all()
assert render.draw([], [cam], (40, 30))[0].shape == (30, 40, 3)
# a big model in reasonable time
rng = np.random.default_rng(0)
V = rng.uniform(-45, 45, (200000, 1, 3)) + rng.uniform(-1, 1, (200000, 3, 3))
t = time.time()
render.draw([(V.reshape(-1, 3), np.arange(600000).reshape(-1, 3), R)], [cam], (900, 900))
assert time.time() - t < 6, time.time() - t
print("OK")
