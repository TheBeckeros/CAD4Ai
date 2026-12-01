"""cadtools.sheet: bent parts 1:1, flat pattern, rules. Run: python tests/test_sheet.py"""
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402

from cadtools import sheet, sheet_rules as R  # noqa: E402


def inside(shape, p):
    return shape.isInside(cq.Vector(*p), 1e-4)


def near(a, b, tol=1e-3):
    return abs(a - b) <= tol


def rules():
    assert R.din_min_radius("S235", 3) == 3 and R.din_min_radius("S235", 3.5) == 5
    assert R.din_min_radius("S235", 6, angle=130) == 10            # > 120 deg: next higher value
    assert R.din_min_radius("S355", 1) == 1.6 and R.din_min_radius("S235", 6, parallel=True) == 10
    assert R.din_min_radius("AL5083", 3) is None
    assert near(R.k_factor(2, 2), 0.325) and near(R.k_factor(3, 2) * 2, 0.738, 1e-3)   # DIN example k 0.74
    assert R.k_factor(12, 2) == 0.5
    b, w, _ = R.min_flange("S235", 3)
    assert b == 12.4 and w == 16
    assert R.default_radius("S235", 3) == 3 and R.default_radius("AL5083", 6) == 6.0   # 5.34 -> 6.0 (0.5 up), >= 1 t
    print("rules ok")


def l_bracket():
    p = sheet.Sheet([(0, 0), (60, 0), (60, 40)], t=3, width=30, material="S235", side=+1, name="L")
    # DIN 6935: L = a + b + v, v = pi/2 (r + k s/2) - 2 (r + s), r = s = 3, k = 0.65
    v = math.pi / 2 * (3 + 0.65 * 3 / 2) - 2 * (3 + 3)
    assert near(p.flat_length, 60 + 40 + v), p.flat_length
    p.hole(0, u=20, d=6.6).hole(1, u=25, d=6.6, v=-8).slot(1, u=25, v=8, length=12, d=6.6).corners(5)
    s = p.shape()
    assert s.isValid()
    bb = s.BoundingBox()
    assert near(bb.xmin, 0) and near(bb.xmax, 60) and near(bb.ymin, 0) and near(bb.ymax, 40) and near(bb.zlen, 30)
    assert not inside(s, (20, 1.5, 0)) and inside(s, (20, 1.5, 5))          # hole on segment 0 (material y 0..3)
    assert not inside(s, (58.5, 25, -8)) and inside(s, (58.5, 25, 0))       # hole on segment 1 at v = -8 (z)
    assert not inside(s, (58.5, 29, 8)) and inside(s, (58.5, 33, 8))        # slot 12 long along the segment
    assert not inside(s, (58.5, 39.6, 14.6)) and inside(s, (58.5, 36, 14))  # rounded corners at the free end
    # outer radius r + t = 6 about (54, 6): the sharp corner is gone, the arc band 3..6 is material
    assert not inside(s, (59.5, 0.5, 0)) and inside(s, (56.5, 3.5, 0)) and inside(s, (58.2, 1.8, 0))
    f = p.flat_shape()
    fb = f.BoundingBox()
    assert near(fb.xlen, p.flat_length) and near(fb.ylen, 30) and near(fb.zlen, 3)
    x1 = p.flat_x0[1] + (25 - p.sb0[1])
    assert not inside(f, (20, 0, 1.5)) and not inside(f, (x1, -8, 1.5)) and inside(f, (x1, 0, 1.5))
    assert p.check() == [], p.check()
    with tempfile.TemporaryDirectory() as d:
        path = p.dxf(os.path.join(d, "l.dxf"))
        txt = open(path, encoding="utf-8", errors="replace").read()
        assert "BEND" in txt and "DOWN 90 R3" in txt
    info = p.info()
    assert info["sheet"]["flat"][0] == round(p.flat_length, 2) and info["sheet"]["bends"][0]["dir"] == "DOWN"
    print("l_bracket ok")


def other_side_and_frame():
    # same L drawn on the INNER face (material on the right), placed with a frame
    p = sheet.Sheet([(0, 3), (57, 3), (57, 40)], t=3, width=30, material="S235", side=-1)
    s = p.shape()
    bb = s.BoundingBox()
    assert near(bb.xmax, 60) and near(bb.ymin, 0) and near(bb.ymax, 40), (bb.xmax, bb.ymin, bb.ymax)
    assert near(p.flat_length, sheet.Sheet([(0, 0), (60, 0), (60, 40)], t=3, width=30, side=+1).flat_length)
    q = p.shape(frame=((100, 0, 0), (1, 0, 0), (0, 0, 1)))   # polyline x -> X, polyline y -> Z
    qb = q.BoundingBox()
    assert near(qb.xmin, 100) and near(qb.zmax, 40) and near(qb.ylen, 30)
    print("other_side_and_frame ok")


def z_bend_and_rules():
    p = sheet.from_lengths([40, 30, 40], [90, -90], t=2, width=50, material="S235")
    assert len(p.bends) == 2 and p.bends[0]["toward"] != p.bends[1]["toward"]
    assert p.shape().isValid()
    short = sheet.Sheet([(0, 0), (40, 0), (40, 8)], t=3, width=30)            # 8 mm flange < 12.4
    assert any(w["rule"] == "min_flange" for w in short.check())
    sharp = sheet.Sheet([(0, 0), (40, 0), (40, 30)], t=3, width=30, r=1)      # r 1 < DIN 3
    assert any(w["rule"] == "min_radius" and w["level"] == "error" for w in sharp.check())
    h = sheet.Sheet([(0, 0), (60, 0), (60, 40)], t=3, width=30).hole(1, u=9, d=8)
    assert any(w["rule"] == "hole_near_bend" and w["level"] == "error" for w in h.check())
    h.relief(0, -7, 7)                                                         # cut on the bend line covers it
    assert not any(w["rule"] == "hole_near_bend" for w in h.check())
    s = h.shape()
    assert s.isValid()
    vol_cut = sheet.Sheet([(0, 0), (60, 0), (60, 40)], t=3, width=30).hole(1, u=9, d=8).shape().Volume() - s.Volume()
    assert vol_cut > 1.0, vol_cut                                              # the relief removed material
    fl = h.flat_shape()
    assert not inside(fl, (h.bend_x[0], 0, 1.5)) and inside(fl, (h.bend_x[0], 10, 1.5))
    print("z_bend_and_rules ok")


def nesting():
    trough = sheet.Sheet([(0, 20), (0, 0), (60, 0), (60, 20)], t=2, width=50, material="DC01", side=+1, r=3)       # outer r 5
    wrap_ok = sheet.Sheet([(0, 0), (40, 0), (40, 20)], t=4, width=30, material="S235", side=+1, r=5)
    wrap_bad = sheet.Sheet([(0, 0), (40, 0), (40, 20)], t=4, width=30, material="S235", side=+1, r=4)
    assert sheet.nest_check(trough, 0, wrap_ok, 0) is None
    bad = sheet.nest_check(trough, 0, wrap_bad, 0)
    assert bad and bad["rule"] == "nest_radius" and "outer radius 5" in bad["msg"], bad
    print("nesting ok")


if __name__ == "__main__":
    rules()
    l_bracket()
    other_side_and_frame()
    z_bend_and_rules()
    nesting()
    print("OK")
