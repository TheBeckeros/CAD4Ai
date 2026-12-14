"""Standard first (design rule 21): custom parts are compared by SHAPE with the library and the tables, and the nearest
standard code is named; library parts and parts with a "custom_reason" are left alone.
Run: python tests/test_standard.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai-std-")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
import cadquery as cq  # noqa: E402
import cadtools  # noqa: E402,F401
from cadtools import native, standard  # noqa: E402
from cadtools.parts import place  # noqa: E402

bad = []
d = tempfile.mkdtemp(prefix="std-")
a = cq.Assembly()
a.add(cq.Workplane().circle(7.5).circle(4.25).extrude(1.2), name="SPACER_1")                      # 8.5 x 15 x 1.2
a.add(cq.Workplane().circle(3).extrude(30).translate((40, 0, 0)), name="ROD_X")                 # d6 x 30 pin
a.add(cq.Workplane().polygon(6, 13 / 0.8660254).circle(3.4).extrude(6.5).translate((80, 0, 0)), name="HEXPART")
a.add(cq.Workplane().box(100, 60, 3.7).translate((0, 100, 0)), name="DESKA")                    # 3.7: no ČSN sheet
a.add(place("ISO 7089 M8", at=(150, 0, 0)), name="PODLOZKA_M8")                                 # from the library
a.add(cq.Workplane().circle(9).circle(5.1).extrude(2).translate((200, 0, 0)), name="SPECIAL_RING")
a.add(cq.Workplane().box(80, 40, 30).translate((0, 200, 0)), name="BLOCK")                        # a block: no finding
a.add(cq.Workplane().circle(28).circle(25.5).extrude(1.5).translate((300, 0, 0)), name="SEAL_RING")  # 51 x 56: no washer
m = native.save(a, os.path.join(d, "std.cad4ai"))
with open(os.path.join(d, "std.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": {"SPECIAL_RING": {"custom_reason": "seal carrier of the customer's pump"},
                         "DESKA": {"material": "S235"}, "BLOCK": {"material": "OSB"},
                         "PODLOZKA_M8": {"type": "fastener", "standard": "ISO 7089 M8"}}}, f)

r = standard.check(m)
by = {x["part"]: x for x in r["findings"]}
want = {"SPACER_1": "ISO 7089 M8", "ROD_X": "ISO 2338 6", "HEXPART": "ISO 4032 M8", "DESKA": "sheet"}
for part, code in want.items():
    if part not in by or code not in by[part]["standard"]:
        bad.append(f"{part}: expected a finding naming {code!r}, got {by.get(part)}")
for part in ("PODLOZKA_M8", "SPECIAL_RING", "BLOCK", "SEAL_RING"):
    if part in by:
        bad.append(f"{part} must be left alone: {by[part]}")
if "SPACER_1" in by and "8.4" not in by["SPACER_1"]["text"]:
    bad.append(f"the finding does not give the standard sizes: {by['SPACER_1']['text']}")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK custom parts are compared with the standard ones")
