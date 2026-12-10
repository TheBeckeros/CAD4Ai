"""cadtools.insight stage 1: facts graph per solid, intent and anchor, islands, split parts, joints without hardware,
safe_cut records (split, empty hole), grouping and report. Run: python tests/test_insight_s1.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import cadquery as cq  # noqa: E402
from cadtools import native  # noqa: E402
from cadtools.insight import graph, inspector, intent, record  # noqa: E402


def box(x, y, z, at):
    return cq.Workplane("XY").box(x, y, z).translate(at)


def zbox(x, y, z0, z1, cx=0, cy=0):
    return box(x, y, z1 - z0, (cx, cy, (z0 + z1) / 2))


def mk(tmp, name, items, parts=None, motion=None, intent_block=None, layout=None):
    a = cq.Assembly(name="m")
    for n, w in items:
        a.add(w, name=n)
    folder = native.save(a, os.path.join(tmp, name + ".cad4ai"))
    pj = {"parts": parts or {}}
    if layout:
        pj["layout"] = layout
    with open(os.path.join(tmp, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump(pj, f)
    if motion:
        with open(os.path.join(tmp, name + ".motion.json"), "w", encoding="utf-8") as f:
            json.dump({"joints": motion}, f)
    if intent_block is not None:
        with open(os.path.join(tmp, name + ".intent.md"), "w", encoding="utf-8") as f:
            f.write("test\n```json intent\n" + json.dumps(intent_block) + "\n```\n")
    return folder


def kinds(res):
    return [x["kind"] for x in res["findings"]]


def main(tmp):
    # ---- facts graph
    m = mk(tmp, "g", [("BASE", zbox(100, 100, 0, 10)), ("POST", zbox(6, 6, 10, 70)), ("CAP", zbox(30, 30, 75, 80))])
    f = graph.facts(m)
    assert f["solids"]["POST"]["class"] == "rod" and f["solids"]["BASE"]["class"] == "plate", f["solids"]
    e = [x for x in f["edges"] if {x["a"], x["b"]} == {"BASE", "POST"}][0]
    assert e["kind"] == "touch" and (e["side_b"] if e["b"] == "POST" else e["side_a"]) == "below", e
    assert not [x for x in f["edges"] if {x["a"], x["b"]} == {"CAP", "POST"}]
    fn = graph.facts(m, near=graph.NEAR)
    g = [x for x in fn["edges"] if {x["a"], x["b"]} == {"CAP", "POST"}][0]
    assert g["kind"] == "near" and abs(g["dist"] - 5) < 0.01, g
    assert all(x["side_a"] == "none" == x["side_b"] for x in graph.facts(m, up=None)["edges"])
    assert graph.shape_class([10, 10, 200], 10 * 10 * 200 * 0.3) == "tube"
    print("graph ok")

    # ---- intent and anchors
    assert intent.read(os.path.join(tmp, "none.cad4ai")).get("missing")
    items = [("GROUND", zbox(200, 200, 0, 20)), ("PILE", zbox(8, 8, -40, 40, 60, 60)), ("BOX", zbox(20, 20, 20, 40))]
    m = mk(tmp, "a", items)
    f = graph.facts(m)
    assert graph.anchors(f, intent.read(m), {}) >= {"PILE", "GROUND"}, graph.anchors(f, intent.read(m), {})
    m = mk(tmp, "a2", items, intent_block={"anchor": ["GROUND"]})
    assert intent.read(m)["anchor"] == ["GROUND"]
    assert graph.anchors(graph.facts(m), intent.read(m), {}) == {"GROUND", "PILE"}
    m = mk(tmp, "a3", [("A", zbox(10, 10, 0, 10)), ("B", zbox(10, 10, 10, 20)), ("C", zbox(10, 10, 20, 30)),
                       ("D", zbox(10, 10, 0, 10, 100))], intent_block={"up": None})
    f = graph.facts(m, up=None)
    assert graph.anchors(f, intent.read(m), {}) == {"A", "B", "C"}
    print("anchor ok")

    # ---- islands: a machine guard (posts touch only the rail, 5 mm above the frame) and a shelf 3 mm above its pegs
    def guard(good):
        z0 = 10 if good else 15
        it = [("FRAME", zbox(400, 100, 0, 10)), ("RAIL", zbox(400, 10, 205, 215))]
        it += [(f"POST_{k}", zbox(8, 8, z0, 205, -150 + 150 * k)) for k in range(3)]
        return it
    r = inspector.run(mk(tmp, "guard_bad", guard(False)), level=1)
    isl = [x for x in r["findings"] if x["kind"] == "island"]
    assert len(isl) == 1 and "RAIL" in isl[0]["parts"] and "5.0 mm" in isl[0]["fix"], r["findings"]
    assert "island" not in kinds(inspector.run(mk(tmp, "guard_good", guard(True)), level=1))

    def shelf(good):
        z = 310 if good else 313
        it = [("BOTTOM", zbox(382, 300, 0, 18)), ("SIDE_L", zbox(18, 300, 0, 600, -200)), ("SIDE_R", zbox(18, 300, 0, 600, 200)),
              ("PEG_L", zbox(15, 10, 300, 310, -183.5)), ("PEG_R", zbox(15, 10, 300, 310, 183.5)),
              ("SHELF", zbox(360, 280, z, z + 18)), ("EDGE", box(360, 2, 18, (0, -141, z + 9)))]
        return it
    r = inspector.run(mk(tmp, "shelf_bad", shelf(False)), level=1)
    assert kinds(r) == ["island"] and "3.0 mm" in r["findings"][0]["fix"], r["findings"]
    assert "island" not in kinds(inspector.run(mk(tmp, "shelf_good", shelf(True)), level=1))
    print("islands ok")

    # ---- split parts, pieces, joints without hardware, catalog
    mw = cq.Compound.makeCompound([zbox(40, 40, 10, 50, -60 + 40 * k).val() for k in range(4)])
    base = [("GROUND", zbox(400, 100, 0, 10))]
    r = inspector.run(mk(tmp, "mw", base + [("MW", mw)]))
    assert kinds(r) == ["split"] and r["findings"][0]["severity"] == 1, r["findings"]
    assert not inspector.run(mk(tmp, "mw2", base + [("MW", mw)], parts={"MW": {"pieces": 4}}))["findings"]
    door = base + [("JAMB", zbox(10, 50, 10, 300, 100)), ("DOOR", zbox(100, 20, 12, 298, 43))]
    r = inspector.run(mk(tmp, "door", door, motion=[{"name": "DOOR", "parts": ["DOOR"], "type": "revolute"}]))
    assert kinds(r) == ["joint_no_hardware"], r["findings"]
    assert not inspector.run(mk(tmp, "cat", [("A", zbox(10, 10, 0, 10)), ("B", zbox(10, 10, 0, 10, 100))], layout="catalog"))["findings"]
    print("split / joint / catalog ok")

    # ---- safe_cut: a hanger rod cut in two by a duct; a hole whose pipe ends before it
    def hanger(good):
        rod = zbox(8, 8, 10, 300).val()
        duct = cq.Workplane("YZ").circle(30).extrude(200).translate((-100, 0 if not good else 100, 150)).val()
        rod = record.safe_cut(rod, [duct], target="HANGER", carriers=["DUCT"], quiet=True)
        return base + [("CEIL", zbox(400, 100, 300, 310)), ("HANGER", rod), ("DUCT", duct)]
    r = inspector.run(mk(tmp, "hanger_bad", hanger(False)))
    # the pieces still touch the duct, so no island: the cut record names the cause
    assert kinds(r) == ["cut_split"] and "DUCT" in r["findings"][0]["cause"], r["findings"]
    assert os.path.exists(os.path.join(tmp, "hanger_bad.build.json"))
    r = inspector.run(mk(tmp, "hanger_good", hanger(True)))
    assert not {"cut_split", "split_island", "hole_no_carrier"} & set(kinds(r)), r["findings"]

    def panel(good):
        p = zbox(200, 5, 10, 210).val()
        tool = cq.Workplane("XZ").circle(10).extrude(-100).translate((0, -50, 110)).val()
        p = record.safe_cut(p, [tool], target="PANEL", carriers=["PIPE"], quiet=True)
        pipe = cq.Workplane("XZ").circle(8).extrude(-200).translate((0, -100 if good else 20, 110)).val()
        return base + [("PANEL", p), ("PIPE", pipe)]
    r = inspector.run(mk(tmp, "panel_bad", panel(False)))
    assert "hole_no_carrier" in kinds(r), r["findings"]
    assert "hole_no_carrier" not in kinds(inspector.run(mk(tmp, "panel_good", panel(True))))
    print("safe_cut ok")

    # ---- grouping, report, one line
    posts = [(f"POST_{k}", zbox(8, 8, 30, 60, 30 * k)) for k in range(4)]
    r = inspector.run(mk(tmp, "grp", base + posts))
    assert len(r["findings"]) == 1 and r["findings"][0]["count"] == 4, r["findings"]
    res = inspector.inspect_model(mk(tmp, "grp2", base + posts))
    assert os.path.exists(res["report"]) and os.path.exists(res["report"][:-3] + ".json")
    assert len(inspector.text(res)) == 1 and "island" in inspector.text(res)[0]


if __name__ == "__main__":   # collide uses a process pool: spawned workers import this file again
    with tempfile.TemporaryDirectory() as t:
        main(t)
    print("OK")
