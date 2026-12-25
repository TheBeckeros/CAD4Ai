"""A shaft from the list of what sits on it (cadtools/shaft.py): seats, collar, groove, key in shaft and hub fit each other in any
direction, the checks find nothing, and what cannot be put together is refused. Run: python tests/test_shaft.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai-shaft-")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
import cadtools  # noqa: E402,F401
import cadquery as cq  # noqa: E402
from cadtools import collide, scaffold, standard  # noqa: E402
from cadtools.parts import place  # noqa: E402
from cadtools.shaft import hub_joint, shaft  # noqa: E402

bad = []
LIST = [("d", 25, 3), ("bearing", "6205-2RS"), ("shoulder", 8), ("hub", 32, 30), ("d", 25, 10), ("bearing", "6205-2RS"), ("ring",)]
for up, at in (((0, 0, 1), (0, 0, 0)), ((1, 0, 0), (10, 20, 30)), ((0, -1, 0), (0, 0, 5))):
    s = shaft(LIST, at=at, up=up, side=(0.0, 0.0, 1.0) if up[2] == 0 else (0, 1, 0))
    z0 = next(a for a, _, what, _ in s.stations if what.startswith("hub"))
    gear = place(cq.Workplane().circle(45).circle(16).extrude(30), at=tuple(at[i] + up[i] * z0 for i in range(3)), up=up)
    gear = s.hubs[0].cut_hub(gear)
    a = cq.Assembly()
    s.add_to(a)
    a.add(gear, name="GEAR")
    m = os.path.join(tempfile.mkdtemp(prefix="shaft-"), "unit.cad4ai")
    a.export(m)
    scaffold.fill_parts_json(m)
    with open(m[:-7] + ".parts.json", encoding="utf-8") as f:
        std = {k: v.get("standard") for k, v in json.load(f)["parts"].items()}
    if std.get("SH_KEY_1") != "DIN 6885 A 10x8x28" or std.get("SH_RING_1") != "DIN 471 25":
        bad.append(f"up={up}: codes of the parts: {std}")
    c = [(x["a"], x["b"], x["overlap_mm3"]) for x in collide.check(m, parallel=False)["collisions"]]
    f_ = [x["text"] for x in standard.check(m)["findings"]]
    if c or f_:
        bad.append(f"up={up}: collisions {c}, findings {f_}")
if [d for _, _, what, d in s.stations if what == "shoulder"] != [37.0]:
    bad.append(f"the collar beside a hub d32 and a bearing 6205: {s.stations}")

for rows, word in (([("bearing", "6205"), ("d", 28, 20)], "too low"), ([("d", 30, 5), ("bearing", "6205"), ("shoulder", 8)], "cannot be put on"),
                   ([("ring",)], "behind the seat"), ([("cone", 3)], "unknown row")):
    try:
        shaft(rows)
        bad.append(f"{rows} was accepted")
    except ValueError as e:
        if word not in str(e):
            bad.append(f"{rows}: {e}")

# the key joint alone: the key fills its seat in the shaft and has play above it in the hub
for d in (12, 30, 60, 100):
    j = hub_joint(d, 100, at=(0, 0, 50))
    rod = j.cut_shaft(cq.Workplane().circle(d / 2).extrude(100)).val()
    hub = j.cut_hub(cq.Workplane().circle(d).circle(d / 2).extrude(100)).val()
    k = j.part().val()
    if k.intersect(rod).Volume() > 0.01 or k.intersect(hub).Volume() > 0.01 or rod.intersect(hub).Volume() > 0.01:
        bad.append(f"d{d}: the key overlaps the shaft or the hub")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK shafts from a list")
