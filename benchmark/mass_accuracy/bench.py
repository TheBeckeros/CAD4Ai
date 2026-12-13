"""How exact is the volume (and so the mass) of freeform parts? Compares, per shape:
OCCT default integration | adaptive integration eps 1e-6 | triangulation at several deflections | core.props (what the
plugin reports). Run: python benchmark/mass_accuracy/bench.py   (about a minute; results in README.md)."""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "viewer"))
import cadquery as cq  # noqa: E402
from OCP.BRepGProp import BRepGProp  # noqa: E402
from OCP.BRepMesh import BRepMesh_IncrementalMesh  # noqa: E402
from OCP.GProp import GProp_GProps  # noqa: E402

from cadtools import core, form as F  # noqa: E402


def shapes():
    LEN, hw, ww, hh, N = 150.0, 23.0, 20.5, 11.0, 3.0   # the remote control of examples/ovladac
    st = [F.St(0, .8 * ww, .78 * hh, N), F.St(.25 * LEN, hw, hh, N), F.St(.58 * LEN, ww, .96 * hh, N),
          F.St(.86 * LEN, .98 * hw, .98 * hh, N), F.St(LEN, .82 * hw, .8 * hh, N)]
    solid = F.Loft(st, axis="x").solid
    ends = [f for f in solid.Faces() if f.geomType() == "PLANE"]
    solid, _ = F.soft_fillet(solid, [e for f in ends for e in f.Edges()], 5.0)
    yield "remote solid", solid
    yield "remote shell 2 mm", F.shell(solid, 2.0).solid
    yield "capsule", F.capsule(lambda s: F.St(s, 20, 12, 2.6), 0, 100, 25, 25).solid
    yield "box 10x20x30", cq.Workplane().box(10, 20, 30).val()


def vol(shape, eps=None, tri=False):
    g = GProp_GProps()
    t = time.perf_counter()
    if tri:
        BRepGProp.VolumeProperties_s(shape, g, False, False, True)
    elif eps:
        BRepGProp.VolumeProperties_s(shape, g, eps, False)
    else:
        BRepGProp.VolumeProperties_s(shape, g)
    return abs(g.Mass()), (time.perf_counter() - t) * 1000


print(f"{'shape':18} {'default':>9} {'eps 1e-6':>9} {'mesh 0.1':>9} {'mesh 0.02':>9} {'props':>9}  default err  props err  props ms")
for name, s in shapes():
    ref, _ = vol(s.wrapped, eps=1e-6)
    d, _ = vol(s.wrapped)
    mesh = []
    for defl in (0.1, 0.02):
        w = s.copy().wrapped
        BRepMesh_IncrementalMesh(w, defl, False, 0.1, True)
        mesh.append(vol(w, tri=True)[0])
    t = time.perf_counter()
    p = core._props(s.copy().wrapped)[0]
    tp = (time.perf_counter() - t) * 1000
    print(f"{name:18} {d:9.1f} {ref:9.1f} {mesh[0]:9.1f} {mesh[1]:9.1f} {p:9.1f}  {100 * (d - ref) / ref:+9.3f}%  "
          f"{100 * (p - ref) / ref:+8.3f}%  {tp:8.0f}")
