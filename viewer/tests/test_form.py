"""python viewer/tests/test_form.py : form recipes (cadtools.form) and form numbers (cadtools.formcheck,
cadtools.formscaffold): superellipse lofts, shells that survive filleted ends, parting lines, seating on a freeform
top, fairness of curves, edge continuity classes, silhouette metrics, the render sheet, mesh sections."""
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix="cad4ai_form_")
os.environ.setdefault("CAD4AI_HOME", TMP)

import numpy as np  # noqa: E402
import cadquery as cq  # noqa: E402
from cadtools import form as F, formcheck as FC, formscaffold as FS  # noqa: E402

# --- superellipse: on the curve, symmetric, n=2 is an ellipse
pts = F.superellipse(30, 10, 3.0, 64)
assert len(pts) == 64
for x, y in pts:
    assert abs(abs(x / 30) ** 3 + abs(y / 10) ** 3 - 1) < 1e-9
e = F.superellipse(5, 5, 2.0, 16)
assert all(abs(math.hypot(x, y) - 5) < 1e-9 for x, y in e)

# --- loft: valid, almost all freeform, soft ends by a fillet, shell that survives the fillet (per-face offset)
L = F.Loft([F.St(0, 12, 7, 2.6), F.St(40, 18, 9, 3.0), F.St(80, 14, 8, 3.0), F.St(100, 10, 6, 2.6)], axis="x")
s = L.solid
assert s.isValid() and len(s.Faces()) == 3, len(s.Faces())
st = F.stats(s)
assert st["freeform_share"] > 0.9 and st["faces"] == 3, st
ends = [f for f in s.Faces() if f.geomType() == "PLANE"]
s2, r = F.soft_fillet(s, [e for f in ends for e in f.Edges()], 4)
assert s2.isValid() and 4 / 3 <= r <= 4
sh = F.shell(s2, 1.5)
assert sh.solid.isValid() and 0 < sh.solid.Volume() < 0.6 * s2.Volume(), (sh.method, sh.solid.Volume(), s2.Volume())
up, lo = F.split(sh.solid, z=0)
assert up.isValid() and lo.isValid()


def vol(x):   # OCCT's volume integration is a few % off on fillet / offset faces: the mesh volume is consistent
    from cadtools import core
    V, T = core.mesh(x.wrapped, tol=0.02)
    return float(np.einsum("ij,ij->i", V[T[:, 0]], np.cross(V[T[:, 1]], V[T[:, 2]])).sum() / 6)


assert abs(vol(up) + vol(lo) - vol(sh.solid)) < 0.003 * vol(sh.solid), (vol(up), vol(lo), vol(sh.solid))
# an open shell through the inner loft when asked for an open end
op = L.shell(1.5, open_at="end")
assert op.solid.isValid() and op.solid.Volume() < s.Volume()
# a spine loft
G = F.Loft([F.St(0, 8, 8, 2.2), F.St(0.5, 10, 9, 2.6), F.St(1, 8, 8, 2.2)], spine=[(0, 0, 0), (30, 0, 12), (70, 0, 6)])
assert G.solid.isValid() and G.solid.Volume() > 0
# the inner loft refuses a wall that does not fit
try:
    L.inner(8)
    raise AssertionError("inner(8) should not fit a=7")
except ValueError:
    pass

# --- seat on a freeform top
p = F.height_at(s, 40, 0)
assert p and abs(p[2] - 9) < 0.05, p
assert F.height_at(s, 500, 0) is None

# --- two views, hero surface cut
tv = F.two_view([(0, 0), (60, -2), (120, 0), (124, 14), (80, 28), (20, 26), (-3, 12)],
                [(0, -20), (60, -28), (120, -16), (125, 0), (120, 16), (60, 28), (0, 20), (-4, 0)])
assert tv.isValid() and F.stats(tv)["freeform_share"] > 0.9
hs = F.hero_surface(lambda x, y: 15 + 3 * math.sin(x / 30) - 0.003 * y * y, (-10, 110, -40, 40))
box = cq.Solid.makeBox(100, 60, 30, cq.Vector(0, -30, -5))
cut = F.cut_by_surface(box, hs)
assert cut.isValid() and 0 < cut.Volume() < box.Volume()

# --- fairness: an arc is calm, a spline through jittered points wiggles more
arc = cq.Edge.makeCircle(30, angle1=0, angle2=150)
fa = FC.curve_fairness(arc)
assert fa and fa["ripples"] == 0 and fa["curvature_extrema"] <= 1 and abs(fa["min_radius"] - 30) < 1.5, fa
assert FC.curve_fairness(cq.Edge.makeLine(cq.Vector(0, 0, 0), cq.Vector(50, 0, 0))) in (None, {"length": 50.0, "straight": True})
rng = np.random.default_rng(1)
jit = [(x, 0, 10 * math.sin(x / 25) + rng.normal(0, 0.6)) for x in range(0, 101, 10)]
wig = FC.curve_fairness(F.fair_curve(jit))
calm = FC.curve_fairness(F.fair_curve(jit, smooth=(0, 0.4, 0.6)))
assert wig["ripples"] + wig["curvature_extrema"] > calm["ripples"] + calm["curvature_extrema"], (wig, calm)
assert wig["inflections"] is not None   # planar curve: signed curvature found by itself

# --- a model on disk for the CLI-level functions
a = cq.Assembly(name="formtest")
a.add(cq.Workplane().add(sh.solid), name="SHELL")
a.add(cq.Workplane().box(40, 30, 20).edges("|Z").fillet(4), name="BLOCK", loc=cq.Location((0, 60, 0)))
step = os.path.join(TMP, "formtest.step")
a.export(step)

c = FC.continuity(step, "BLOCK")
cl = c["parts"][0]["classes"]
assert cl["G1"] == 8 and cl["crease"] == 16 and cl["G0"] == 0, cl   # 4 fillets = 8 tangent edges (G1), the rest sharp
c2 = FC.continuity(step, "SHELL")["parts"][0]
assert c2["classes"]["G0"] == 0, c2

m = FC.metrics(step, "BLOCK")["parts"][0]
assert any("rectangle" in f for f in m["flags"]) or m["plane_share"] > 0.6, m
m2 = FC.metrics(step, "SHELL")["parts"][0]
assert m2["freeform_share"] > 0.8 and not any("rectangle" in f for f in m2["flags"]), m2

cv = FC.curvature(step, "BLOCK")["parts"][0]
assert abs(cv["min_radius"] - 4) < 0.1, cv
d = FC.draft(step, "BLOCK", (0, 0, 1), 1.0)["parts"][0]
assert d["faces_under_min"] >= 8, d     # 4 walls + 4 fillets parallel to the pull
fr = FC.fairness(step, "SHELL", "X=40")["parts"][0]
assert fr["curves"] >= 1 and fr["wiggly"] == 0, fr

img = FC.render(step, size=600)
assert os.path.isfile(img["image"]) and os.path.getsize(img["image"]) > 10000

# silhouette against itself (its own front view as the reference) is close to 1
from PIL import Image  # noqa: E402
Vv, Tt = FC._mesh_all(FC._parts(step, "SHELL"))
mk, _ = FC.silhouette_mask(Vv, Tt, "front", 300)
ref = os.path.join(TMP, "ref.png")
Image.fromarray(np.where(mk, 0, 255).astype(np.uint8)).save(ref)
si = FC.silhouette(step, ref, "front", "SHELL")
assert si["iou"] > 0.95, si

# --- mesh sections recover the superellipse exponent
uu, vv = np.array(F.superellipse(20, 8, 3.2, 200)).T
fit = FS.fit_superellipse(uu + 1.0, vv - 2.0)
assert abs(fit[4] - 3.2) < 0.15 and abs(fit[0] - 1.0) < 0.05 and abs(fit[1] + 2.0) < 0.05, fit
stl = os.path.join(TMP, "loft.stl")
cq.exporters.export(cq.Workplane().add(s), stl)
sec = FS.sections(stl, "x", 5, True)
assert sec["ok"] and len(sec["stations"]) == 5 and "F.Loft(" in sec["loft_code"]
assert all(r["rms"] < 0.03 for r in sec["stations"]), sec["stations"]

# --- photo workflow recipes: profile (clamped), superellipse2, capsule, band, outline_xy, a tight box of freeform
pr = F.profile([(0, 10), (50, 20), (100, 12)])
assert abs(pr(50) - 20) < 1e-9 and pr(-30) == pr(0) and pr(130) == pr(100)
up2 = F.superellipse2(10, 6, 2.5, 3, 3.5, 64)
assert max(y for _, y in up2) <= 6 + 1e-9 and min(y for _, y in up2) >= -3 - 1e-9
cap = F.capsule(lambda x: F.St(x, 20, 12, 2.5, dz=6, b2=9, n2=3.0), 0, 80, 15, 15, n=12).solid
assert cap.isValid() and cap.Volume() > 0
cb = FC.core.bbox(cap.wrapped)
assert abs(cb[0]) < 0.3 and abs(cb[3] - 80) < 0.3, cb
flat, _ = F.split(cap, z=0.0)
fb = FC.core.bbox(flat.wrapped)
assert fb[2] > -0.3, fb   # the box of a trimmed B-spline body is the trimmed one (was 3 mm below 0)
hi_, mid_, lo_ = F.band(flat, 5.0, lambda x, y: 9 + 0.05 * x)
assert all(p.isValid() for p in (hi_, mid_, lo_))
assert abs(vol(hi_) + vol(mid_) + vol(lo_) - vol(flat)) < 0.01 * vol(flat)
wire = F.outline_xy([[(40, -30), (36, 0), (40, 30)], [(40, 30), (-10, 30)], [(-10, 30), (-10, -30)], [(-10, -30), (40, -30)]])
keys = flat.intersect(F.prism_xy(wire, -5, 40))
assert keys.isValid() and 0 < vol(keys) < vol(flat)
assert FC.edge_continuity(keys.wrapped) is not None

# --- compare against a picture of the model itself: the fitted camera reproduces the view
import matplotlib  # noqa: E402
matplotlib.use("Agg")
a2 = cq.Assembly(name="cmp")
a2.add(cq.Workplane().add(hi_), name="TOPC", color=cq.Color(0.8, 0.8, 0.82))
a2.add(cq.Workplane().add(mid_), name="BANDC", color=cq.Color(0.85, 0.1, 0.1))
a2.add(cq.Workplane().add(lo_), name="LOWC", color=cq.Color(0.15, 0.15, 0.16))
nat = os.path.join(TMP, "cmp.cad4ai")
a2.export(nat)
Vc, Tc = FC._mesh_all(list(FC.core.load(nat)))
mk2 = FC._sil_dir(Vc, Tc, FC._cam(230, 25), px=300, persp=3.0)
ref2 = os.path.join(TMP, "ref2.png")
Image.fromarray(np.where(np.pad(mk2, 20), 0, 255).astype(np.uint8)).save(ref2)
cmp_ = FC.compare(nat, ref2, 230, 25, size=600, persp=3.0)
assert cmp_["iou"] > 0.97 and os.path.isfile(cmp_["image"]) and len(cmp_["regions"]) == 3, cmp_
m_, _ = FC.reference_mask(ref2)
assert abs(m_.mean() - (np.pad(mk2, 20)).mean()) < 0.01
print("test_form OK")
