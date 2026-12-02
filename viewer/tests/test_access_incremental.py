"""python viewer/tests/test_access_incremental.py : access keeps each fastener's result while it and the parts
around it are unchanged (only the fasteners near an edit are pulled again); a blocked screw is still found after a
reuse; attach reports a catalogue-like model in one line and "layout": "catalog" silences it."""
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai_acc_")
import cadquery as cq  # noqa: E402
from cadtools import attach, native, parts  # noqa: E402


def joint(a, tag, x, lid=False):
    """A 10 mm plate on a tapped block at x, one M5x20 screw from the top; lid=True puts a cover over the head."""
    plate = cq.Workplane("XY").box(30, 30, 10, centered=(True, True, False)).translate((x, 0, 10))
    plate = parts.drill(plate, (x, 0, 20), 5.5, None)
    block = cq.Workplane("XY").box(30, 30, 10, centered=(True, True, False)).translate((x, 0, 0))
    j = parts.bolt_joint("M5", grip=10, at=(x, 0, 20), nut=None, engagement=10.0)
    a.add(plate, name=f"PLATE_{tag}")
    a.add(j.cut(block, "tap", depth=9.0), name=f"BLOCK_{tag}")
    a.add(parts.place("ISO 4762 M5x20", at=(x, 0, 20), up=(0, 0, 1)), name=f"SCREW_{tag}_M5x20")
    if lid:   # a cover 1 mm above the head and wider than the plate: the screw cannot come out upwards
        a.add(cq.Workplane("XY").box(40, 40, 4, centered=(True, True, False)).translate((x, 0, 26)), name=f"LID_{tag}")


def build(folder, xb, lid_b=False):
    a = cq.Assembly(name="m")
    joint(a, "A", 0)
    joint(a, "B", xb, lid_b)
    p = native.save(a, os.path.join(folder, "m.cad4ai"))
    with open(os.path.join(folder, "m.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": {f"SCREW_{t}_M5x20": {"type": "fastener", "standard": "ISO 4762 M5x20"} for t in "AB"}}, f)
    time.sleep(0.05)
    return p


tmp = tempfile.mkdtemp()
try:
    m = build(tmp, 200)
    r1 = attach.access(m)
    assert r1["fasteners"] == 2 and r1["recomputed"] == 2 and not r1["stuck"], r1
    m = build(tmp, 260)                       # B moved; A and everything near it unchanged
    r2 = attach.access(m)
    assert r2["recomputed"] == 1 and not r2["stuck"], r2
    m = build(tmp, 260, lid_b=True)           # a lid over B's head: B is blocked one way, A still reused
    r3 = attach.access(m)
    assert r3["recomputed"] == 1, r3
    m = build(tmp, 200)                       # back to the first layout: B's old result is gone (only the last kept)
    r4 = attach.access(m)
    assert r4["recomputed"] == 1 and not r4["stuck"], r4

    # catalogue: 12 loose boxes -> one line, and "layout": "catalog" silences floating
    cat = tempfile.mkdtemp(dir=tmp)
    a = cq.Assembly(name="cat")
    for k in range(12):
        a.add(cq.Workplane("XY").box(5, 5, 5).translate((k * 20, 0, 0)), name=f"ITEM_{k}")
    c = native.save(a, os.path.join(cat, "cat.cad4ai"))
    txt = attach.text(c, attach.attach(c))
    assert len(txt) == 1 and "12 of 12 parts touch nothing" in txt[0] and "layout" in txt[0], txt
    with open(os.path.join(cat, "cat.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"layout": "catalog", "parts": {}}, f)
    shutil.rmtree(os.path.join(os.environ["CAD4AI_HOME"], "cache", "attach"), ignore_errors=True)
    assert attach.attach(c)["floating"] == []
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("test_access_incremental ok")
