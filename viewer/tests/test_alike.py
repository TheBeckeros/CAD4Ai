"""alike: a foreign part without a name is known by its shape, and a check that saw nothing says so. Run: python tests/test_alike.py"""
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import alike, attach, collide, core, native, std  # noqa: E402


def main():
    for c in ("ISO 4762 M6x20", "ISO 4017 M6x20", "ISO 10642 M6x20", "ISO 7380 M6x16", "ISO 4032 M6", "ISO 7089 M6", "ISO 4026 M6x10", "6206"):
        s = std.part(c).vals()
        r = alike.read(cq.Compound.makeCompound(s).wrapped)
        assert r and r["standard"] == c, (c, r)
    for s in (cq.Workplane().box(20, 10, 5), cq.Workplane().circle(3).extrude(20), cq.Workplane().circle(5).extrude(6).circle(3).extrude(26)):
        assert alike.read(s.val().wrapped) is None      # a plain stepped pin is no screw
    d = tempfile.mkdtemp()
    a = cq.Assembly(name="m")
    a.add(cq.Workplane().box(40, 40, 20).translate((0, 0, -10)).faces(">Z").workplane().hole(5, 16), name="Part1")
    a.add(cq.Workplane().box(40, 40, 6).translate((0, 0, 3)).faces(">Z").workplane().hole(6.6), name="Part2")
    a.add(std.part("ISO 4762 M6x20"), name="Part3", loc=cq.Location((0, 0, 6)))
    m = native.save(a, os.path.join(d, "blind.cad4ai"))
    assert alike.recognised(m) == {"Part3": {"type": "fastener", "standard": "ISO 4762 M6x20", "read": "shape"}}      # asked first: it hung on its own lock
    assert [i.type for i in core.load(m) if i.name == "Part3"] == ["fastener"]
    r = collide.check(m, .1)
    assert not r["collisions"] and r["expected_fastener_overlaps"], r      # a thread in its tapping hole
    assert "all 1 fasteners" in " ".join(attach.text(m, None, attach.access(m))) and "Part3" in alike.text(m)[0]
    b = cq.Assembly(name="n")
    b.add(cq.Workplane().box(9, 9, 9), name="A")
    n = native.save(b, os.path.join(d, "none.cad4ai"))
    assert "nothing checked" in attach.text(n, None, attach.access(n))[0]
    print("test_alike: ok")


if __name__ == "__main__":
    main()
