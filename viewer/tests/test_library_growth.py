"""Growing the library follows design rule 21: a family only for standard or catalogue parts with a source. A custom shape
repeated in ONE model is that project's part (watched, not suggested); the same shape in a second model, a long
profile or a catalogue keyword is a candidate, and the suggestion states the rule. Run: python tests/test_library_growth.py"""
import os
import sys
import tempfile

HOME = tempfile.mkdtemp(prefix="cad4ai-libgrow-")
os.environ["CAD4AI_HOME"] = HOME
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
import cadquery as cq  # noqa: E402
from cadtools import libscan, native, userlib  # noqa: E402

bad = []
d = tempfile.mkdtemp(prefix="libgrow-")
a = cq.Assembly()
for k in range(10):
    a.add(cq.Workplane().box(23, 17, 9).translate((k * 40, 0, 0)), name=f"KLIN_{k}")
m1 = native.save(a, os.path.join(d, "projekt_a.cad4ai"))
rep = libscan.scan(m1)
if any(c["kind"] == "repeated" for c in rep):
    bad.append(f"a shape repeated in one model was suggested as a library family: {rep}")

b = cq.Assembly()
b.add(cq.Workplane().box(23, 17, 9), name="DIL_X")
b.add(cq.Workplane().box(5, 5, 5).translate((50, 0, 0)), name="JINY")
m2 = native.save(b, os.path.join(d, "projekt_b.cad4ai"))
rep2 = libscan.scan(m2)
if not any(c["kind"] == "reused" for c in rep2):
    bad.append(f"the same custom shape in a second model is not a candidate: {rep2}")
txt = " ".join(libscan.text(rep2))
if "rule 21" not in txt or "source" not in txt:
    bad.append(f"the suggestion does not state the library rule: {txt}")

p = userlib.new_family("test_fam", "Test family")
src = open(p if isinstance(p, str) else p["path"], encoding="utf-8").read() if not isinstance(p, dict) or "path" in p else ""
if src and ('"standard"' not in src or "rule 21" not in src):
    bad.append("the own-family template does not ask for the standard and the rule")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK the library grows by rule 21")
