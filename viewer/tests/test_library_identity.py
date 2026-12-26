"""A library part keeps its identity under any name: parts.place() knows the code, the export records it, parts.json gets
standard / type / pieces, and the checks that need them run (2026-12-24: bearings named BRG_* were skipped by retain, which
answered "OK (0 shaft parts)"). Run: python tests/test_library_identity.py"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
TMP = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = os.path.join(TMP, "home")
sys.path.insert(0, HERE)
from cadtools import libscan, retain, scaffold  # noqa: E402
from cadtools.insight import inspector  # noqa: E402

M = os.path.join(TMP, "unit.cad4ai")
SCRIPT = '''import sys
sys.path.insert(0, r"%s")
import cadtools
import cadquery as cq
from cadtools.parts import place
a = cq.Assembly()   # unit
a.add(cq.Workplane("XY").circle(10).extrude(60), name="AXLE")
a.add(cq.Workplane("XY").circle(40).circle(23.5).extrude(14).translate((0, 0, 20)), name="BODY")
a.add(place("%s", at=(0, 0, 20)), name="BRG_A")
a.add(place("DIN 471 20", at=(0, 0, 50)), name="RING_X")
a.export(r"%s")
'''
bad = []


def build(code):
    p = os.path.join(TMP, "unit.py")
    with open(p, "w", encoding="utf-8") as f:
        f.write(SCRIPT % (HERE, code, M))
    r = subprocess.run([sys.executable, "-B", p], capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stderr[-800:]
    scaffold.fill_parts_json(M)
    with open(os.path.join(TMP, "unit.parts.json"), encoding="utf-8") as f:
        return json.load(f)["parts"]


with open(os.path.join(TMP, "unit.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": {"BRG_A": {"material": "100Cr6"}}}, f)   # an entry of the user stays and is completed
p = build("6204-2RS")
b = p.get("BRG_A", {})
if (b.get("standard"), b.get("type"), b.get("material")) != ("6204-2RS", "bearing", "100Cr6") or b.get("pieces", 0) < 2:
    bad.append(f"the bearing lost its identity: {b}")
if p.get("RING_X", {}).get("standard") != "DIN 471 20":
    bad.append(f"the circlip lost its identity: {p.get('RING_X')}")
res = retain.retain(M)
if res["checked"] < 2:
    bad.append(f"retain checked {res['checked']} parts, expected the bearing and the circlip")
if not any(x["part"] == "BRG_A" and x["kind"] == "loose" for x in res["issues"]):
    bad.append(f"a bearing that nothing holds is not reported: {res}")
split = [x for x in inspector.run(M, 0)["findings"] if x["kind"] == "split"]
if split:
    bad.append(f"a bearing of several solids is reported as split: {split}")

p = build("6204")   # another code in the script: our own entry follows it
if p["BRG_A"]["standard"] != "6204" or p["BRG_A"]["material"] != "100Cr6":
    bad.append(f"parts.json kept the old code: {p['BRG_A']}")
p["BRG_A"]["standard"] = "SKF 6204 C3"   # typed by hand: never overwritten
with open(os.path.join(TMP, "unit.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": p}, f)
if build("6204-2Z")["BRG_A"]["standard"] != "SKF 6204 C3":
    bad.append("a standard typed by hand was overwritten")

if "OK" in " ".join(retain.text({"ok": True, "checked": 0, "issues": []})):
    bad.append("retain calls it OK although it checked nothing")

# an entry for a prefix ("BRG_", "RING") covers library parts: each keeps its own standard, the file stays as the person wrote it,
# and what the prefix says (sub-assembly, motion) still holds (3.43: the bearing of a "Y_" group had no standard, no check saw it)
from cadtools import bom, core, motion  # noqa: E402
OURS = {"BRG_": {"subassembly": "Y axis", "motion": "slide"}, "RING": {"standard": "DIN 471 20x1.75"}}
with open(os.path.join(TMP, "unit.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": OURS}, f)
p = build("6204-2RS")
if {k: v for k, v in p.items() if k in OURS} != OURS or "BRG_A" in p:
    bad.append(f"the person's prefix entries were changed: {p}")
i = {x.owner: x for x in core.load(M)}
if (i["BRG_A"].type, i["BRG_A"].info.get("standard"), i["BRG_A"].info.get("subassembly")) != ("bearing", "6204-2RS", "Y axis"):
    bad.append(f"a bearing covered by a prefix has no identity: {i['BRG_A'].info}")
if i["RING_X"].info.get("standard") != "DIN 471 20x1.75":
    bad.append(f"the standard the person gave a prefix was replaced: {i['RING_X'].info}")
if not any(x["part"] == "BRG_A" and x["kind"] == "loose" for x in retain.retain(M)["issues"]):
    bad.append("retain does not see a bearing covered by a prefix")
if not any(p["info"].get("standard") == "6204-2RS" for p in bom._pieces(M)):
    bad.append("the bill of materials does not name a bearing covered by a prefix")
if [k for _, _, k in motion.specs(M)] != ["BRG_"]:
    bad.append(f"the motion of the prefix is lost: {[k for _, _, k in motion.specs(M)]}")
if "BRG_A" in core.parts_info(M):
    bad.append("parts_info gives entries the person did not write")

# a candidate of another project is not reported with this model
reg = libscan._load()
reg.setdefault("candidates", {})["kw:other"] = {"id": "kw:other", "kind": "keyword", "title": "other", "examples": ["X"],
                                               "models": ["c:/else/house"], "count": 9, "status": "new", "first": 1e12}
libscan._save(reg)
if any(c["id"] == "kw:other" for c in libscan.scan(M)):
    bad.append("a library candidate of another project is reported with this model")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK")
