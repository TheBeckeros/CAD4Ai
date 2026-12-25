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


def hands():
    def ask(name, **parts):
        a = cq.Assembly(name=name)
        for n, s in parts.items():
            a.add(s, name=n)
        return reach.hands(native.save(a, os.path.join(D, name + ".cad4ai")))
    lid = box(120, 80, 10)
    btn = cq.Workplane().circle(5).extrude(8)
    # flush in a plate: a finger tip gets there; at the bottom of a hole of 11 mm it does not
    assert not ask("b1", PLATE=lid.faces(">Z").workplane().hole(10.6), BUTTON=btn.translate((0, 0, 2.5)))["blocked"]
    r = ask("b2", PLATE=box(120, 80, 30).cut(cq.Workplane().circle(5.5).extrude(40).translate((0, 0, 2))), BUTTON=btn.translate((0, 0, 2)))
    assert [(b["part"], b["by"]) for b in r["blocked"]] == [("BUTTON", ["PLATE"])] and "finger tip" in reach.hand_text(r)[1], r
    knob = cq.Workplane().circle(15).extrude(15).translate((0, 0, 10))
    assert not ask("k1", PLATE=lid, KNOB=knob)["blocked"]
    well = box(120, 80, 40).cut(cq.Workplane().circle(18).extrude(50).translate((0, 0, 10)))
    assert ask("k2", PLATE=well, KNOB=knob)["blocked"], "3 mm round a knob sunk in a well"
    bar = cq.Workplane("YZ").circle(8).extrude(130).translate((-65, 0, 0))
    r = ask("h1", DOOR=box(300, 200, 10, (0, 0, -60)), HANDLE=bar)
    assert r["checked"] == {"handle": 1} and not r["blocked"], r
    assert ask("h2", DOOR=box(300, 200, 10, (0, 0, -25)), HANDLE=bar)["blocked"], "7 mm behind the bar"
    assert ask("n", PLATE=lid)["checked"] == {} and reach.hand_text(ask("n", PLATE=lid)) == []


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
    key = b["show"]      # the picture for the viewer: the short leg on the axis, the long one across
    assert len(key) == 2 and all(x["rod"] and abs(x["r"] - 2.89) < .02 for x in key) and key[0]["p"][0][:2] == [0, 0], key
    assert abs(sum((p - q) ** 2 for p, q in zip(*key[1]["p"])) ** .5 - 85) < .1, key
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
    hands()
    print("test_reach: ok")


if __name__ == "__main__":
    main()
