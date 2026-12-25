"""reach: a screw a key cannot turn is found, one with room is not. Run: python tests/test_reach.py"""
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import assemble, native, reach, report, std  # noqa: E402

D = tempfile.mkdtemp()


def model(name, base, *more, code="ISO 4762 M6x16", z=10):
    a = cq.Assembly(name=name)
    a.add(base, name="BASE")
    a.add(std.part(code), name=code + "_1", loc=cq.Location((0, 0, z)))
    for n, s in more:
        a.add(s, name=n)
    return native.save(a, os.path.join(D, name + ".cad4ai"))


def box(x, y, z, at=(0, 0, 0)):
    return cq.Workplane("XY").box(x, y, z, centered=(True, True, False)).translate(at)


def one(m):
    r = reach.check(m)
    assert r["checked"] == 1, r
    return (r["blocked"] or [{"kind": "ok", "by": []}])[0], r


def main():
    plate = box(200, 200, 10).faces(">Z").workplane().hole(6.6)
    b, r = one(model("open", plate))
    assert b["kind"] == "ok" and r["ways"] == {"hex key": 1}, r
    assert reach.text(r) == ["reach: OK (a tool fits and turns on all 1 screws and nuts)"]

    # the same part goes on over the head, 8 mm above it: no key goes in, and nothing can be left off for later
    shelf = plate.union(box(200, 200, 10, (0, 0, 24))).union(box(10, 200, 24, (-95, 0, 5)))
    m = model("shelf", shelf)
    b, r = one(m)
    assert b["kind"] == "design" and b["by"] == ["BASE"], r
    assemble.warm()
    assert "no tool can turn" in report.tools(m)[0]

    # the shelf as a part of its own that the screw does not hold: tighten first, then put it on
    b, _ = one(model("later", plate, ("SHELF", box(200, 200, 10, (0, 0, 24)))))
    assert b["kind"] == "later" and b["by"] == ["SHELF"], b

    # a deep narrow pocket: the long leg of the key goes in
    deep = box(100, 100, 60).cut(cq.Workplane("XY", origin=(0, 0, 10)).circle(8).extrude(60)).faces("<Z").workplane().hole(6.6)
    b, r = one(model("deep", deep))
    assert b["kind"] == "ok" and list(r["ways"]) == ["hex key, long leg in the screw"], r

    # a hexagon close to a wall on one side: a spanner or socket still has room; between two walls that fit the head, none has
    b, _ = one(model("wall", plate.union(box(200, 10, 80, (0, 16, 10))), code="ISO 4017 M6x16"))
    assert b["kind"] == "ok", b
    slot = plate.union(box(200, 10, 80, (0, 11, 10))).union(box(200, 10, 80, (0, -11, 10))).union(box(200, 40, 10, (0, 0, 20)))
    b, _ = one(model("slot", slot, code="ISO 4017 M6x16"))
    assert b["kind"] == "design", b
    print("test_reach: ok")


if __name__ == "__main__":
    main()
