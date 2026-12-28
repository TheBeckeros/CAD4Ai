"""Wood: its screws and dowels, joints with their holes, boards sawn from whole sheets, strength, and the lists for the workshop."""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import bom, collide, core, loads, make, native, reach, scaffold, std, wood  # noqa: E402

box = lambda x0, x1, y0, y1, z0, z1: cq.Workplane().box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))  # noqa: E731


def parts():
    for code, dk in (("WOODSCREW 4x40", 8), ("CONFIRMAT 7x50", 10), ("DOWEL 8x35", 8)):
        w = std.part(code).val()
        b = core.bbox(w.wrapped)
        L = float(code.split("x")[1])
        assert w.isValid() and abs(b[5] - b[2] - L) < .01 and abs(b[3] - b[0] - dk) < .05, (code, b)
    assert std.dims("VRUT 5x60")["std_code"] == "WOODSCREW 5x60"
    # chosen for the boards: deep enough, not through
    assert wood.screw("WOODSCREW", (0, 0, 0), (0, 0, 1), through=18, into=40).code == "WOODSCREW 4x45"
    assert wood.screw("WOODSCREW", (0, 0, 0), (0, 0, 1), through=18, into=18).code == "WOODSCREW 4x30"
    j = wood.screw("WOODSCREW 4x60", (0, 0, 0), (0, 0, 1), through=18, into=18)
    assert any("comes out" in w for w in j.warn), j.warn
    for m, k, rho in (("smrk C24", "c24", .45), ("překližka bříza", "plywood", .6), ("lamino bílé", "dtd", .68), ("buk", "d35", .72), ("S235", "steel", 7.85), ("EN AW-6060 T66", "6060", 2.7), ("AlMg3", "5754", 2.7), ("DC01", "dc01", 7.85), ("EN AW-7075", "7075", 2.81)):
        assert core.mech_known(m) == k and core.density_info(m) == (rho, True), (m, core.mech_known(m), core.density_info(m))


def sawing():
    ps = [(f"S{i}", 780, 300, False) for i in range(5)] + [(f"B{i}", 1800, 300, False) for i in range(2)] + [("BACK", 1800, 800, True)]
    p = wood.saw_plan(ps, (2500, 1250))
    assert len(p["sheets"]) == 2, p
    for s in p["sheets"]:
        for i, (n, x, y, w, h, t) in enumerate(s):
            assert x >= 10 and y >= 10 and x + w <= 2490.01 and y + h <= 1240.01 and not (t and n != "BACK"), (n, x, y, w, h, t)
            for m, a, b, c, d, _ in s[i + 1:]:                     # a saw cut between every two
                assert x + w + 4 <= a + .01 or a + c + 4 <= x + .01 or y + h + 4 <= b + .01 or b + d + 4 <= y + .01, (n, m)
    assert sorted(q[0] for s in p["sheets"] for q in s) == sorted(q[0] for q in ps)
    p = wood.saw_plan([("FLOOR", 2500, 1171, False), ("SMALL", 300, 70, False)], (2500, 1250))      # as long as the board: its own edges are used
    assert len(p["sheets"]) == 1 and p["sheets"][0][0][:3] == ("FLOOR", 0, 0), p
    try:
        wood.saw_plan([("LONG", 2600, 100, False)], (2500, 1250))
        raise SystemExit("a piece longer than the board")
    except ValueError as e:
        assert "larger than a board" in str(e)


def cabinet():
    d = tempfile.mkdtemp()
    a, side, shelf = cq.Assembly(name="c"), box(0, 18, 0, 300, 0, 400), box(18, 618, 0, 300, 200, 218)
    other = box(618, 636, 0, 300, 0, 400)
    for i, y in enumerate((50, 250)):
        j = wood.screw("CONFIRMAT 7x50", at=(0, y, 209), up=(-1, 0, 0), through=18, into=600)
        side, shelf = j.cut(side), j.cut(shelf, "pilot")
        j.add_to(a, f"SHELF_1_L{i}")
        k = wood.dowel("DOWEL 8x35", at=(618, y, 209), up=(1, 0, 0), first=23)
        other, shelf = k.cut(other), k.cut(shelf)
        k.add_to(a, f"D{i}")
    assert not j.warn, j.warn
    for n, w in (("SIDE_L", side), ("SHELF_1", shelf), ("SIDE_R", other)):
        a.add(w, name=n)
    a.export(os.path.join(d, "c.cad4ai"))
    m = os.path.join(d, "c.cad4ai")
    with open(os.path.join(d, "c.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": {"SIDE_": {"material": "překližka"}, "SHELF_": {"material": "překližka", "subassembly": "BODY"}}}, f)
    scaffold.fill_parts_json(m, only_with_script=False)
    info = core.parts_info(m)
    own = next(v for k, v in info.items() if k.startswith("SHELF_1_L0"))
    assert own["standard"] == "CONFIRMAT 7x50" and own.get("material") != "překližka" and own["subassembly"] == "BODY", info       # a screw named after the shelf is no shelf
    r = collide.check(m)
    assert not r["collisions"] and r["expected_fastener_overlaps"] == 2, r["collisions"]                                    # its thread in its pilot
    b = bom.bom(m)
    assert {x["code"]: x["n"] for x in b["buy"]} == {"CONFIRMAT 7x50": 2, "DOWEL 8x35": 2} and not b["make"], b["buy"]
    q, = b["boards"]
    assert (q["t"], q["sheets"]) == (18, 1) and [(p["len"], p["w"], p["n"]) for p in q["pieces"]] == [(600, 300, 1), (400, 300, 2)], q
    page = bom.to_html(b, "cs")
    assert "Nařezat z desek: překližka 18 mm" in page and page.count("<svg") == 1 and "600 × 300" in page
    p = {x["part"]: x for x in make.check(m)["parts"]}
    assert p["SHELF_1"]["process"] == "saw" and "from 18 mm board" in p["SHELF_1"]["do"][0], p["SHELF_1"]
    assert reach.check(m)["checked"] == 2 and not reach.check(m)["blocked"]
    # 50 kg on the shelf: w L2 / 8 between simple supports is an upper bound for the board, the screws carry a share each
    spec = {"joined": ["D? + SHELF_1 glue 5", "D? + SIDE_R glue 5"], "loads": [{"name": "50 kg", "on": "SHELF_1", "at": "zmax", "kg": 50, "often": "sustained"}]}
    spec["joined"] = ["D* + SHELF_1 glue 5", "D* + SIDE_R glue 5"]
    with open(os.path.join(d, "c.loads.json"), "w", encoding="utf-8") as f:
        json.dump(spec, f)
    row = loads.check(m)["loads"][0]
    s = {x["part"]: x for x in row["parts"]}
    top = 50 * 9.81 * 600 / 8 / (300 * 18 ** 2 / 6)
    assert row["ok"] and .2 * top < s["SHELF_1"]["MPa"] < 1.6 * top and s["SHELF_1"]["allow_MPa"] == 18, (top, s["SHELF_1"])
    w = [x for x in row["parts"] if x.get("wood")]
    assert len(w) == 2 and all(x["shear_N"] > 20 and "29 mm in" in x["class"] for x in w), w


if __name__ == "__main__":
    parts()
    sawing()
    cabinet()
    print("test_wood: OK")
