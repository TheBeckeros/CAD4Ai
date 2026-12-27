"""guide: one file to build by - bought and made parts, their work, the assembly in order with torques. Run: python tests/test_guide.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import guide, make, native  # noqa: E402
from cadtools.parts import place  # noqa: E402

base = cq.Workplane().box(80, 60, 20).translate((0, 0, 10))
lid = cq.Workplane().box(80, 60, 6).translate((0, 0, 23))
parts, info = {}, {"BASE": {"material": "S235"}, "LID": {"material": "S235", "process": "laser"}, "SCR_": {"type": "fastener", "standard": "ISO 4762 M6x20 8.8"}}
for k, (x, y) in enumerate(((-30, -20), (30, -20), (-30, 20), (30, 20))):
    base = base.cut(cq.Workplane("XY", origin=(x, y, 20)).circle(2.5).extrude(-16))
    lid = lid.cut(cq.Workplane("XY", origin=(x, y, 20)).circle(3.3).extrude(6))
    parts[f"SCR_{k}"] = place("ISO 4762 M6x20", at=(x, y, 26))
d, a = tempfile.mkdtemp(), cq.Assembly(name="m")
for n, w in {"BASE": base, "LID": lid, **parts}.items():
    a.add(w, name=n)
m = native.save(a, os.path.join(d, "m.cad4ai"))
with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": info}, f)
r = guide.write(m, os.path.join(d, "g.html"), "cs")
page = open(r["file"], encoding="utf-8").read()
assert r["buy"] == 1 and r["made"] == 2 and r["locked"] == [] and r["steps"] == 3, r
for word in ("Nakoupit", "ISO 4762 M6x20", "Výroba dílů", "řezání z plechu", "Začít dílem", "4x ISO 4762 M6x20", "imbus 5", "utáhnout na 9.3 Nm (třída 8.8)"):
    assert word in page, word
assert page.index("Přidat LID") < page.index("Přidat 4x")            # the lid before the screws that hold it
assert "http" not in page and page.count("<img") >= 6, page.count("<img")
assert make._side([0.924, -0.383, 0]) == "+x 22°" and make._side([0, 0, -1]) == "-z"
print("OK")
