"""Organic solids from a cage (cadtools/subd.py): exact where theory gives a number, valid and watertight everywhere, walls measured,
details lost by a fit are reported. Run: python tests/test_subd.py"""
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)


def main():
    import cadquery as cq
    import numpy as np
    import trimesh
    from cadtools import native, subd as S
    bad = []

    def ok(name, cond, got=""):
        if not cond:
            bad.append(f"{name}: {got}")

    def refused(name, fn, word):
        try:
            fn()
            bad.append(f"{name}: not refused")
        except S.CageError as e:
            ok(name, word in str(e), str(e))

    # all edges sharp = the box itself; a smooth regular net is a plain bicubic B-spline
    c = S.box((100, 80, 60))
    b = c.crease(c.edges()).solid()
    ok("sharp box", b.valid and abs(b.volume - 480000) < 1e-3, b.volume)
    b = S.box((100, 100, 100)).solid()
    ok("cube to ball", b.valid and b.kink < 0.5 and 320000 < b.volume < 335000, (b.volume, b.kink))
    # through: the surface passes through the points that were typed
    c = S.box((100, 80, 60), (2, 2, 2))
    L = c.copy().through().sample(3)[0]
    ok("through", max(np.linalg.norm(L - p, axis=1).min() for p in c.P) < 1e-6)
    # creases: 0 < soft < sharp in volume
    vol = [S.box((60, 60, 60), (2, 2, 2)).crease(lambda x, y, z: z > 29 and max(abs(x), abs(y)) > 29, s).solid().volume for s in (0, 1, 2, S.SHARP)]
    ok("creases tighten", vol == sorted(vol) and vol[0] < vol[-1] - 1000, vol)
    # a branch that returns into the body: genus 1, one solid, near tangent
    c = S.box((80, 80, 120), (3, 3, 4))
    core = c.copy()
    c.handle(c.face((40, 0, 45), "+x"), c.face((40, 0, -45), "+x"), [(75, 0, 45), (80, 0, 0), (75, 0, -45)], size=(14, 20), inset=.7)
    b = c.solid()
    sh = b.solid.Shells()[0]
    ok("handle", b.valid and b.kink < 2.5 and len(b.solid.Solids()) == 1, b.kink)
    ok("handle has a hole", len(c.P) - len(c.edges()) + len(c.F) == 0 and sh.isValid())
    # a wall: measured, the handle solid; a cavity closed on all sides
    m = c.shell(3, core=core, open_z=48)
    ok("mug", m.valid and 2.9 < m.wall[0] <= m.wall[1] < 3.05 and len(m.solid.Solids()) == 1, m.wall)
    hollow = S.revolve([(30, 0), (40, 30), (30, 80), (35, 120)], n=12).shell(2)
    full = S.revolve([(30, 0), (40, 30), (30, 80), (35, 120)], n=12).solid()
    ok("closed cavity", hollow.valid and hollow.volume < 0.4 * full.volume and abs(hollow.wall[1] - 2) < 0.02, (hollow.wall, hollow.volume))
    # it is a CAD body: drill, measure, STEP and back
    d = b.solid.cut(cq.Workplane("XY").circle(8).extrude(200, both=True).val())
    ok("drilled", d.isValid() and d.Volume() < b.volume - 15000)
    p = os.path.join(tempfile.mkdtemp(), "x.step")
    native.write_step(cq.Workplane(obj=b.solid), p)
    r = cq.importers.importStep(p).val()
    ok("STEP", r.isValid() and abs(r.Volume() / b.volume - 1) < 1e-6, r.Volume())
    # flat ends (two rings at one height) and the outer ring of an edge loop
    c = S.revolve([(20, 0), (40, 0), (40, 30), (20, 30)], n=12)
    ok("ring", len(c.ring(0)) == 12, len(c.ring(0)))
    b = c.crease(c.ring(0) + c.ring(30)).solid()
    ok("turned with sharp rims", b.valid and abs(np.ptp(b.points[:, 2]) - 30) < 1e-6, b.volume)
    # a mesh becomes a solid by itself; what it lacks is told
    s = trimesh.creation.icosphere(4, 1.0)
    v = s.vertices * [60, 40, 30]
    thorn = np.linalg.norm(v[:, :2] - [15, 0], axis=1) < 5
    T = trimesh.Trimesh(v, s.faces)
    c = S.from_mesh(T, 6)
    b = c.solid()
    ok("ellipsoid", b.valid and abs(b.volume / T.volume - 1) < 0.004 and c.fit_error[0] < 0.2 and c.fit_missed[2] < 1.5, (b.volume, T.volume, c.fit_error, c.fit_missed))
    v2 = v.copy()
    v2[thorn & (v[:, 2] > 0), 2] += 15
    c = S.from_mesh(trimesh.Trimesh(v2, s.faces), 4)
    ok("a lost thorn is reported", c.fit_missed[2] > 1.0, (c.fit_error, c.fit_missed))
    # a layer: two bodies that fill each other exactly
    c = S.revolve([(20, 0), (22, 30), (18, 60), (22, 90), (20, 120)], n=8)
    whole = c.solid(levels=4).volume
    zone = c.faces(lambda x, y, z: 20 < z < 100 and math.hypot(x, y) > 10)
    body, lay = c.layer(zone, 2)
    ok("layer", body.valid and lay.valid and abs(body.volume + lay.volume - whole) < 1e-4 * whole, (body.volume, lay.volume, whole))
    both = body.solid.intersect(lay.solid)
    ok("layer does not overlap its body", sum(s.Volume() for s in both.Solids()) < 1e-3 * lay.volume)
    # pictures: a disc blown up to a ball; a body with a handle keeps its hole and a round handle
    y, x = np.mgrid[0:200, 0:240]
    disc = (x - 120) ** 2 + (y - 100) ** 2 < 80 ** 2
    m = S.views_mesh(disc, height=100)
    ok("disc -> ball", abs(m.volume / (math.pi / 6 * 100 ** 3) - 1) < .05 and max(abs(m.extents - 100)) < 4, (m.volume, m.extents))
    mug = ((x > 40) & (x < 150) & (y > 20) & (y < 180)) | (((x - 150) ** 2 + (y - 100) ** 2 < 60 ** 2) & ((x - 150) ** 2 + (y - 100) ** 2 > 42 ** 2) & (x > 140))
    side = (x > 60) & (x < 170) & (y > 20) & (y < 180)
    m = S.views_mesh(mug, side, height=100)
    grip = m.vertices[m.vertices[:, 0] > m.bounds[1][0] - 6]
    ok("handle from a picture", m.euler_number == 0 and np.ptp(grip[:, 1]) < 14 and abs(np.ptp(m.vertices[:, 1]) - 68) < 4,
       (m.euler_number, np.ptp(grip[:, 1]), np.ptp(m.vertices[:, 1])))
    # textures stay solids
    c = S.revolve([(38, 0), (40, 30), (34, 80), (36, 120)], n=12)
    b = c.solid(levels=4, texture=lambda p, n: 0.8 * math.cos(12 * math.atan2(p[1], p[0])) * (1 - abs(n[2])))
    ok("ribs", b.valid, b.kink)
    # files
    q = os.path.join(tempfile.mkdtemp(), "c.json")
    c.crease(c.ring(120), 2).save(q)
    k = S.load(q)
    ok("json", len(k.P) == len(c.P) and k.creases == c.creases)
    # clear refusals instead of a broken body
    refused("too thick wall", lambda: S.box((20, 20, 60)).shell(15), "folds")
    refused("open cage", lambda: S.box((20, 20, 20)).delete(0).solid(), "open")
    refused("touching along an edge", lambda: S.blocks({(0, 0, 0), (1, 1, 0)}, [0, 1, 2], [0, 1, 2], [0, 1]).solid(), "faces meet")
    refused("flat cage", lambda: S.box((20, 20, 0)).solid(), "flat")

    if bad:
        print("FAIL\n  " + "\n  ".join(bad))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
