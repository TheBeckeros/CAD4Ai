"""dfm on what a middle point of a face does not see: undercuts, draft over the whole surface, and freeform walls quickly.
Run: python tests/test_dfm_freeform.py"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import dfm, subd  # noqa: E402

# a box: walls without draft, no undercut; the same with a side hole and with a tapered wall
box = cq.Workplane("XY").box(20, 30, 10)
d = dfm.draft(box.val().wrapped)
assert abs(d["no_draft_area_mm2"] - 1000) < 1 and d["faces_n"] == 4 and d["undercut_area_mm2"] == 0, d
d = dfm.draft(cq.Workplane("XY").rect(20, 30).extrude(10, taper=3).val().wrapped)
assert d["no_draft_area_mm2"] == 0 and d["undercut_area_mm2"] == 0, d
d = dfm.draft(box.faces(">X").workplane().hole(6).val().wrapped)
assert abs(d["undercut_area_mm2"] - math.pi * 6 * 20) < 0.06 * math.pi * 120, d          # the wall of the hole
assert d["undercut_other_pulls_mm2"]["X"] == 0, d                                       # pulled along the hole it is free

# a jug wider than its opening: the middle of its faces has draft, the inside does not come off a core
jug = subd.revolve([(20, 0), (30, 25), (22, 50), (14, 60)]).solid().solid
wide = dfm.draft(jug.wrapped)
assert wide["undercut_area_mm2"] == 0, wide                                             # a full body parts at the belly
wall = 2.0
hollow = subd.revolve([(20, 0), (30, 25), (22, 50), (14, 60)]).shell(wall, open_z=58).solid
got = dfm.draft(hollow.wrapped)
assert got["undercut_area_mm2"] > 1500 and got["undercuts"] and "note" in got, got

# its wall, in a second or two and to the surface's own accuracy
t0 = time.time()
P, t, _ = dfm.thickness(hollow.wrapped, 3000)
took = time.time() - t0
import numpy as np  # noqa: E402
assert abs(float(np.median(t)) - wall) < 0.01, np.median(t)
assert took < 6, took
print(f"test_dfm_freeform: ok ({took:.1f} s)")
