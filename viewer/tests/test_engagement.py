"""python viewer/tests/test_engagement.py : a screw must reach 1 d into the part it is screwed into (collide short_engagement)."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/ (the tests live in viewer/tests/)
sys.path.insert(0, HERE)
os.environ.setdefault("CAD4AI_HOME", tempfile.mkdtemp(prefix="cad4ai_eng_"))
import cadquery as cq  # noqa: E402
from cadtools import collide, native, parts  # noqa: E402


def model(tmp, name, length):
    """A 10 mm plate on a block with a tapped M5 hole, one M5 screw of the given length through the plate."""
    plate = cq.Workplane("XY").box(30, 30, 10, centered=(True, True, False)).translate((0, 0, 10))
    plate = parts.drill(plate, (0, 0, 20), 5.5, None)                       # clearance hole through the plate
    block = cq.Workplane("XY").box(30, 30, 10, centered=(True, True, False))
    j = parts.bolt_joint("M5", grip=10, at=(0, 0, 20), nut=None, engagement=10.0)
    block = j.cut(block, "tap", depth=9.0)
    a = cq.Assembly(name=name)
    a.add(plate, name="PLATE")
    a.add(block, name="BLOCK")
    a.add(parts.place(f"ISO 4762 M5x{length}", at=(0, 0, 20), up=(0, 0, 1)), name=f"SCREW_M5x{length}")
    folder = native.save(a, os.path.join(tmp, name + ".cad4ai"))
    with open(os.path.join(tmp, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": {f"SCREW_M5x{length}": {"type": "fastener", "standard": f"ISO 4762 M5x{length}"}}}, f)
    return folder


with tempfile.TemporaryDirectory() as tmp:
    good = collide.check(model(tmp, "good", 20), 0.0, parallel=False)
    short = collide.check(model(tmp, "short", 12), 0.0, parallel=False)
    assert good["short_engagement_n"] == 0, good["short_engagement"]
    assert short["short_engagement_n"] == 1, short["short_engagement"]
    s = short["short_engagement"][0]
    assert s["screw"] == "SCREW_M5x12" and s["part"] == "BLOCK" and s["need_mm"] == 5.0 and s["engaged_mm"] < 5.0, s
print("test_engagement ok")
