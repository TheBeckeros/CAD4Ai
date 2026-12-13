"""An own library family is asked before the old built-in code matching: a code with digits such as "OKNO 1250x1450" or
"SPIRO 125x1000" used to hit the "125" of ISO 7089 washers and crash (self-enhance #42).
Run: python tests/test_userlib_codes.py"""
import os
import sys
import tempfile

HOME = tempfile.mkdtemp(prefix="cad4ai-userlib-")
os.environ["CAD4AI_HOME"] = HOME
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
fam_dir = os.path.join(HOME, "library", "families")
os.makedirs(fam_dir)
with open(os.path.join(fam_dir, "okno_test.py"), "w", encoding="utf-8") as f:
    f.write('''import re
FAMILY = {"id": "okno_test", "title": "Window (test)", "pattern": r"^OKNO\\b"}
def dims(code):
    w, h = (float(x) for x in re.search(r"(\\d+)x(\\d+)", code).groups())
    return {"w": w, "h": h}
def part(code):
    import cadquery as cq
    d = dims(code)
    return cq.Workplane().box(d["w"], 80, d["h"])
''')
from cadtools import std, userlib  # noqa: E402

bad = []
if not any(f["id"] == "okno_test" for f in userlib.families(reload=True)):
    bad.append(f"test family not loaded from {fam_dir}: {[f['id'] for f in userlib.families()]}")
for code, w in (("OKNO 1250x1450", 1250), ("OKNO 912x600", 912)):
    try:
        d = std.dims(code)
        if d.get("w") != w or d.get("family") != "okno_test":
            bad.append(f"{code}: wrong dims {d}")
        p = std.part(code)
        bb = p.val().BoundingBox()
        if abs(bb.xlen - w) > 1e-6:
            bad.append(f"{code}: part is {bb.xlen} wide")
    except Exception as e:  # noqa: BLE001
        bad.append(f"{code}: {type(e).__name__}: {e}")
d = std.dims("ISO 7089 M8")
if d.get("std") != "ISO 7089":
    bad.append(f"a built-in washer code changed: {d}")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK own families before the built-in code matching")
