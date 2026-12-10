"""cadtools.insight stage 5: life simulation predicates - walk, reach, opens, disassemble.
Run: python tests/test_insight_s5.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from cadtools import core  # noqa: E402
from cadtools.insight import expectations as X, graph, intent, life  # noqa: E402,F401
from test_insight_s1 import mk, zbox  # noqa: E402


def ctx(m):
    it = intent.read(m)
    f = graph.facts(m, near=graph.NEAR, up=it.get("up"))
    owners = sorted({s["owner"] for s in f["solids"].values()})
    return X.Ctx(m, f, graph.anchors(f, it, core.parts_info(m)), owners, core.parts_info(m))


def flat(tmp, name, door_w, blocker=False):
    it = [("FLOOR", zbox(6000, 3000, -100, 0)),
          ("WALL_A", zbox(100, (3000 - door_w) / 2, 0, 2500, 0, -1500 + (3000 - door_w) / 4)),
          ("WALL_B", zbox(100, (3000 - door_w) / 2, 0, 2500, 0, 1500 - (3000 - door_w) / 4)),
          ("DOOR_LEAF", zbox(40, door_w - 10, 10, 2000, 0, 0)),
          ("BED", zbox(900, 2000, 0, 450, -2400, 0)), ("FRIDGE", zbox(600, 600, 0, 1800, 2650, 1000))]
    if blocker:
        it.append(("CRATE", zbox(500, 600, 0, 900, 2050, 1000)))
    mot = [{"name": "DOOR_LEAF", "parts": ["DOOR_LEAF"], "type": "revolute", "min": 0, "max": 95}]
    return mk(tmp, name, it, motion=mot, intent_block={"anchor": ["FLOOR"]})


def main(tmp):
    os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")
    c = ctx(flat(tmp, "flat_ok", 900))
    ok, msg = X.check(c, {"pred": "walk", "args": {"a": "BED", "b": "FRIDGE"}})
    assert ok, msg
    ok, msg = X.check(c, {"pred": "reach", "args": {"a": "FRIDGE", "depth": 600, "axis": "-X"}})
    assert ok, msg
    assert X.check(c, {"pred": "opens", "args": {"a": "DOOR_LEAF", "min": 90}})[0]
    ok, msg = X.check(c, {"pred": "opens", "args": {"a": "DOOR_LEAF", "min": 120}})
    assert ok is False and "95" in msg, msg
    c = ctx(flat(tmp, "flat_narrow", 500, blocker=True))
    ok, msg = X.check(c, {"pred": "walk", "args": {"a": "BED", "b": "FRIDGE"}})
    assert ok is False, msg
    ok, msg = X.check(c, {"pred": "reach", "args": {"a": "FRIDGE", "depth": 600, "axis": "-X"}})
    assert ok is False and "CRATE" in msg, msg
    print("walk / reach / opens ok")

    # a peg shut in a closed box is locked; in an open box it comes out
    def box(closed):
        it = [("BOTTOM", zbox(200, 200, 0, 10)), ("PEG", zbox(40, 40, 10, 60))]
        it += [("SIDE_W", zbox(10, 200, 10, 110, -95)), ("SIDE_E", zbox(10, 200, 10, 110, 95)),
               ("SIDE_S", zbox(180, 10, 10, 110, 0, -95)), ("SIDE_N", zbox(180, 10, 10, 110, 0, 95))]
        if closed:
            it.append(("TOP", zbox(200, 200, 110, 120)))
        return it
    r = life.assembly(mk(tmp, "open_box", box(False)))
    assert not r["locked"], r
    c = ctx(mk(tmp, "closed_box", box(True)))
    # a closed box comes apart from outside in (the top first); the check is what it reports
    ok, msg = X.check(c, {"pred": "disassemble", "args": {"a": "*"}})
    assert ok, msg
    # a captive ring on a pin with two heads (one solid): neither can come out
    import cadquery as cq
    pin = (cq.Workplane("XY").circle(5).extrude(100)
           .union(cq.Workplane("XY").circle(15).extrude(5))
           .union(cq.Workplane("XY").workplane(offset=95).circle(15).extrude(5)))
    ring = cq.Workplane("XY").workplane(offset=45).circle(12).circle(7).extrude(10)
    r = life.assembly(mk(tmp, "captive", [("PIN", pin), ("RING", ring)]))
    assert set(r["locked"]) == {"PIN", "RING"}, r
    print("disassembly ok")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        main(t)
    print("OK")
