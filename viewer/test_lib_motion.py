"""python viewer/test_lib_motion.py : motion component families (lib_motion), cadtools.echain, attach / access."""
import json
import os
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

CODES = ["HGR20x400", "HGR25Tx300", "HGH20CA", "HGH35HA", "HGL25CA", "HGW25CC", "HGW30HB", "SFU1605", "SFU3210",
         "BK12", "BF12", "BK25", "BALLSCREW 1605x600 BK12-BF12", "BALLSCREW 2005x500", "JAW D25L30 10x8",
         "ECHAIN 40x28 P33", "ECHAIN 25x20 P25 END F", "SENSOR M12x60", "NEMA23 x76"]


def test_families():
    from cadtools.std import part, dims
    for code in CODES:
        w = part(code)
        assert w.vals() and all(v.isValid() for v in w.vals()), code
        d = dims(code)
        assert d.get("std_code") or d.get("motor"), code


def test_catalogue_values():
    from cadtools.std import dims
    b = dims("HGH20CA")
    assert (b["H"], b["W"], b["L"], b["C"], b["B"], b["M"]) == (30, 44, 77.5, 36, 32, "M5")
    assert dims("HGW25CC")["W"] == 70
    assert dims("SFU1605")["A"] == 48
    assert dims("BK12")["H"] == 43 and dims("BF12")["d1"] == 10
    r = dims("HGR20x1000")
    assert r["holes_x"][1] - r["holes_x"][0] == 60 and r["holes_x"][0] >= 20


def _assy(tmp, items, name):
    import cadquery as cq
    from cadtools.parts import apply_colors
    a = cq.Assembly(name=name)
    for n, w in items:
        a.add(w, name=n)
    apply_colors(a)
    p = os.path.join(tmp, f"{name}.step")
    a.export(p)
    return p


def test_rail_and_blocks_fit(tmp):
    from cadtools.parts import place
    from cadtools.std import dims
    from cadtools import collide
    r = dims("HGR20x300")
    items = [("RAIL", place("HGR20x300")), ("BLK_A", place("HGH20CA", at=(80, 0, 0))), ("BLK_B", place("HGH20HA", at=(220, 0, 0)))]
    items += [(f"RAIL_M5x16_{i}", place("ISO 4762 M5x16", at=(x, 0, r["HR"] - r["h"]))) for i, x in enumerate(r["holes_x"])]
    step = _assy(tmp, items, "railtest")
    assert collide.check(step, 0.0)["collisions"] == []


def test_nema23_screw_heads_fit():
    from cadtools.std import part
    from cadtools.parts import place
    m = part("NEMA23 x76").val()
    s = place("ISO 4762 M5x16", at=(23.57, 23.57, -6.5), up=(0, 0, -1)).val()
    assert m.intersect(s).Volume() < 0.5


def test_echain_both_ends_fixed():
    import cadquery as cq
    from cadtools.echain import ChainPath, lay_chain
    for um in (-285, 215, 715):
        p = ChainPath(215, um, 25, 33, 75, (0, -600, 83), (1, 0, 0), (0, 0, 1))
        (o0, _, _), (o1, _, _) = p.end_frames()
        assert abs(o0[0] - 215) < 1e-6 and abs(o1[0] - um) < 1e-3 and abs(o1[2] - 233) < 1e-3
    try:
        ChainPath(215, 715, 8, 33, 75, (0, 0, 0), (1, 0, 0), (0, 0, 1))
        raise AssertionError("a chain that is too short must be refused")
    except ValueError:
        pass
    a = cq.Assembly(name="t")
    spec = lay_chain(a, "CH_", ChainPath(100, 0, 12, 33, 60, (0, 0, 0), (1, 0, 0), (0, 0, 1)), "ECHAIN 40x28 P33",
                     ("CH_END_F", "CH_END_M"), "SLIDE", cables=[(4, 0)])
    assert spec["n"] == 12 and len(spec["links"]) == 12 and spec["cables"] == ["CABLE_CH_1"]


def test_attach_and_access(tmp):
    """A plate held by a screw in a tapped block; a loose part; a screw whose head sits under a lip."""
    import cadquery as cq
    from cadtools.parts import place
    from cadtools import attach
    block = cq.Workplane("XY").box(60, 40, 20).translate((0, 0, 10)).faces(">Z").workplane().pushPoints([(-15, 0), (15, 0)]).hole(4.2, 14)
    plate = cq.Workplane("XY").box(60, 40, 5).translate((0, 0, 22.5)).faces(">Z").workplane().pushPoints([(-15, 0), (15, 0)]).hole(5.5)
    lip = cq.Workplane("XY").box(20, 20, 3).translate((15, 0, 25 + 5 + 1 + 1.5))      # 1 mm over the second head
    loose = cq.Workplane("XY").box(10, 10, 10).translate((100, 0, 5))
    items = [("BLOCK", block), ("PLATE", plate), ("LIP", lip), ("LOOSE", loose),
             ("PLATE_M5x16_01", place("ISO 4762 M5x16", at=(-15, 0, 25))), ("PLATE_M5x16_02", place("ISO 4762 M5x16", at=(15, 0, 25)))]
    step = _assy(tmp, items, "acctest")
    with open(os.path.splitext(step)[0] + ".parts.json", "w", encoding="utf-8") as f:
        json.dump({"parts": {"PLATE_M5x16_01": {"type": "fastener"}, "PLATE_M5x16_02": {"type": "fastener"}}}, f)
    att = attach.attach(step)
    assert "LOOSE" in att["floating"] and "LIP" in att["floating"]
    stuck = {s["part"]: s for s in attach.access(step)["stuck"]}
    assert "PLATE_M5x16_01" not in stuck
    assert "PLATE_M5x16_02" in stuck and stuck["PLATE_M5x16_02"]["hits"][0]["part"] == "LIP"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home:
        os.environ["CAD4AI_HOME"] = os.path.join(home, "home")   # caches of this run only
        test_families()
        test_catalogue_values()
        test_rail_and_blocks_fit(home)
        test_nema23_screw_heads_fit()
        test_echain_both_ends_fixed()
        test_attach_and_access(home)
    print("OK")
