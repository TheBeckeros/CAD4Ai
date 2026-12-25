"""bom: what to buy, cut and make, counted from the shapes and designations of the model. Run: python tests/test_bom.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import bom as B  # noqa: E402
from cadtools import native  # noqa: E402
from cadtools.parts import part  # noqa: E402

# cutting: nothing lost, every bar holds its cuts and the saw's width, a short rest is used before a new bar
plan = B.cut_plan([1160] * 4 + [750] * 4 + [560] * 2, 6000, 3)
assert len(plan) == 2 and sorted(x for b in plan for x in b["cuts"]) == [560] * 2 + [750] * 4 + [1160] * 4
assert all(sum(b["cuts"]) + 3 * len(b["cuts"]) + b["rest"] <= 6000.01 for b in plan)
assert len(B.cut_plan([3000, 3000], 6000, 3)) == 2 and len(B.cut_plan([3000, 2994], 6000, 3)) == 1     # the cut itself takes 3 mm
assert B.cut_plan([], 6000, 3) == [] and B.cut_plan([7000], 6000)[0]["cuts"] == [7000]
assert sorted(["M8x100", "M10x20", "M8x20"], key=B._natural) == ["M8x20", "M8x100", "M10x20"]

d = tempfile.mkdtemp()
a, info = cq.Assembly(name="m"), {}


def add(name, shape, x, **i):
    a.add(shape, name=name, loc=cq.Location((x, 0, 0)))
    if i:
        info[name] = i


for k in range(6):
    add(f"SCREW_{k + 1}", part("ISO 4762 M8x20"), 30 * k, type="fastener", standard="ISO 4762 M8x20", subassembly="A" if k < 4 else "B")
for k in range(3):
    add(f"LEG_{k + 1}", part("SHS 40x3x750"), 300 + 60 * k, type="purchased", standard="SHS 40x3x750", material="S235")
mitred = part("SHS 40x3x750")
mitred = getattr(mitred, "val", lambda: mitred)().cut(cq.Workplane("XY").box(100, 100, 100).translate((0, 0, 750)).val())
add("LEG_SHORT", mitred, 600, type="purchased", standard="SHS 40x3x750", material="S235")
rail = lambda n: cq.Workplane("XY").box(20, 18, n)  # noqa: E731
add("RAIL_L", rail(500), 700, type="purchased", standard="HGR20")
add("RAIL_R", rail(500), 730, type="purchased", standard="HGR20")
add("RAIL_Z", rail(300), 760, type="purchased", standard="HGR20")
add("Y_MOTOR_FRONT", rail(10), 800, type="electrical", standard="NEMA23 2.2 Nm", subassembly="Drive")
add("Y_MOTOR_SHAFT", rail(30), 830, type="purchased", subassembly="Drive")
add("KNOB", rail(12), 860, type="purchased")
add("PLATE_L", cq.Workplane("XY").box(100, 50, 10), 1000, type="custom", material="EN AW-6082", process="milled")
add("PLATE_R", cq.Workplane("XY").box(100, 50, 10), 1200, type="custom", material="EN AW-6082", process="milled")
add("COVER", cq.Workplane("XY").box(60, 50, 2), 1400)
add("TAG", cq.Workplane("XY").box(10, 5, 2), 1500, type="custom", material="Unobtanium")
m = native.save(a, os.path.join(d, "m.cad4ai"))
with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": info}, f)
r = B.bom(m)
buy = {(x["code"], tuple(x.get("size") or ())): x for x in r["buy"]}
assert buy[("ISO 4762 M8x20", ())]["n"] == 6 and buy[("ISO 4762 M8x20", ())]["where"] == {"A": 4, "B": 2}
assert {k[1][0]: x["n"] for k, x in buy.items() if k[0] == "HGR20"} == {500: 2, 300: 1}, r["buy"]      # one type, two lengths
assert buy[("NEMA23 2.2 Nm", ())]["with"] == ["SHAFT"]                                             # the shaft is not bought alone
c, = r["cut"]
assert c["bars"] == 1 and [(p["len"], p["n"]) for p in c["pieces"]] == [(750.0, 3), (700.0, 1)], c["pieces"]   # the real length, not the coded one
plate = next(x for x in r["make"] if x["name"] == "PLATE")
assert plate["n"] == 2 and abs(plate["kg_each"] - 0.135) < 1e-6 and plate["how"] == "milled"
o = "\n".join(r["open"])
assert "KNOB" in o and "COVER: no material" in o and "Unobtanium" in o and "SCREW" not in o and "MOTOR" not in o, o
assert r["totals"]["pieces"] == 20 and B.bom(m, sets=3)["totals"]["made"] == 3 * r["totals"]["made"]
assert B.bom(m, sets=9)["cut"][0]["bars"] > 1

f = B.write(B.bom(m, lang="cs"), os.path.join(d, "x.csv"), os.path.join(d, "x.html"), "cs")
with open(f["csv"], encoding="utf-8-sig") as h:
    rows = h.read().splitlines()
assert rows[0].startswith("Druh;Kusů") and any("ISO 4762 M8x20" in x for x in rows) and any(";0,135" in x for x in rows), rows
with open(f["html"], encoding="utf-8") as h:
    t = h.read()
assert "Nařezat z tyčí" in t and "chybí materiál" in t and "<script" not in t
# a foreign model without parts.json: only names; a bearing drawn as three rings; "designation" written instead of "standard"
q = cq.Assembly(name="foreign")
for k in range(3):
    q.add(part("ISO 4762 M6x20"), name=f"ISO 4762 M6 x 20 --- 20N-{k + 1}", loc=cq.Location((40 * k, 0, 0)))
tube = lambda a, b: cq.Workplane("XY").circle(a).circle(b).extrude(16)  # noqa: E731
q.add(tube(31, 27), name="Main_outer")
q.add(tube(19, 15), name="Main_inner")
q.add(cq.Workplane("XY").box(50, 50, 8).translate((0, 200, 0)), name="Bracket")
m2 = native.save(q, os.path.join(d, "foreign.cad4ai"))
with open(os.path.join(d, "foreign.parts.json"), "w", encoding="utf-8") as h:
    json.dump({"parts": {k: {"type": "purchased", "designation": "6206"} for k in ("Main_outer", "Main_inner")}}, h)
r = B.bom(m2)
assert [(x["code"], x["n"]) for x in r["buy"]] == [("ISO 4762 M6x20", 3), ("6206", 1)] and [x["name"] for x in r["make"]] == ["Bracket"], r["buy"]
assert any("read from their names" in x and x.startswith("3 ") for x in r["open"]), r["open"]
# a screw is ordered with its property class: asked once for all sizes that lack it, taken from "standard" or "grade"
g = cq.Assembly(name="grades")
given = {"S1": {"standard": "ISO 4762 M8x20"}, "S2": {"standard": "ISO 4762 M8x20 12.9"}, "S3": {"standard": "ISO 4762 M8x20", "grade": "A2-70"},
         "S4": {"standard": "ISO 4762 M8x20 A4-80"}, "W1": {"standard": "ISO 7089 M8"}, "S5": {"standard": "ISO 4762 M10x8.8"}}
for k, name in enumerate(given):
    g.add(part("ISO 7089 M8" if name == "W1" else "ISO 4762 M8x20"), name=name, loc=cq.Location((40 * k, 0, 0)))
m3 = native.save(g, os.path.join(d, "grades.cad4ai"))
with open(os.path.join(d, "grades.parts.json"), "w", encoding="utf-8") as h:
    json.dump({"parts": {k: {"type": "fastener", **v} for k, v in given.items()}}, h)
r = B.bom(m3)
assert "ISO 4762 M8x20 A2-70" in [x["code"] for x in r["buy"]] and len(r["buy"]) == 6, r["buy"]
ask, = [x for x in r["open"] if "property class" in x]
assert "2 sizes: ISO 4762 M8x20, ISO 4762 M10x8.8" in ask, ask           # a length of 8.8 mm is no class
assert not B.GRADE.search("ISO 1479 ST4.8x19") and B.GRADE.search("ISO 4017 M8x30-8.8") and not B._threaded("DIN 580 M12")
print("test_bom: ok")
