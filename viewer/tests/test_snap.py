"""snap: a hook that bends in, holds and comes out, against beam theory, the solver and its own window. Run: python tests/test_snap.py"""
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import fem, native, snap  # noqa: E402

vol = lambda w: sum(s.Volume() for s in w.vals()) if w.vals() else 0  # noqa: E731


def test_sizes():
    s = snap.hook(undercut=1.5, width=8, material="PETG")
    r = s.report
    assert r["ok"] and [q["printer"] for q in r["rows"]] == ["tight", "usual", "loose"], s.text()
    assert r["rows"][0]["strain"] <= 0.025 and r["rows"][0]["in_N"] > r["rows"][2]["in_N"] and r["rows"][0]["out_N"] is None
    assert 0 < snap.hook(undercut=1.5, catch=45).report["rows"][1]["out_N"] < 60                     # an angled catch comes out again
    assert snap.hook(undercut=1.5, material="PLA").length > s.length > snap.hook(undercut=1.5, often=False).length
    assert snap.hook(undercut=1.5, across=True).length > s.length
    short = snap.hook(undercut=1.5, length=6, thick=2)
    assert not short.report["ok"] and "cracks" in short.report["why"][0], short.text()
    assert any("holds" in w for w in snap.hook(undercut=0.4, length=20, thick=1.2).report["why"])
    for bad in (dict(undercut=0.1), dict(material="unobtainium")):
        try:
            snap.hook(**bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_geometry():
    for catch in (90, 45):
        s = snap.hook(undercut=1.5, width=8, catch=catch)
        assert s.body.val().isValid() and len(s.body.solids().vals()) == 1
        wall = cq.Workplane("XY").box(2, 30, 60, centered=(False, True, False)).translate((s.gap, 0, 0)).cut(s.window(2.0))
        assert vol(s.body.intersect(wall)) < 1e-6, "shut, it touches nothing"
        assert vol(s.body.translate((0, 0, -1.5)).intersect(wall)) > 0.5, "pulled back, the hook meets the edge"
        assert vol(s.body.translate((0, 0, 3)).intersect(wall)) > 0.5, "it does not slide on through either"


def test_against_the_solver():
    """The force that bends the bare arm by its undercut, by the voxel solver."""
    s = snap.hook(undercut=1.5, width=8, material="PETG")
    q = snap.judge(s.length, s.thick, s.width, 1.5, gap=0, lead=0.0001)["rows"]
    t, b = s.thick + 0.1, 8.1                                    # the usual printer
    P = q[1]["in_N"] / snap.MU
    d, a = tempfile.mkdtemp(), cq.Assembly(name="m")
    a.add(cq.Workplane().box(t, b, s.length), name="ARM")
    m = native.save(a, os.path.join(d, "m.cad4ai"))
    r = fem.solve(m, "ARM", ["zmin"], [f"zmax={P},0,0"], material="petg", elements=9000)
    assert abs(r["max_disp_mm"] - q[1]["bends_mm"]) < 0.1 * q[1]["bends_mm"], (r["max_disp_mm"], q[1])


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
