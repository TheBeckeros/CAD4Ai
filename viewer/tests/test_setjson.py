"""python viewer/tests/test_setjson.py : cad4ai set edits parts.json (validated, atomic), motion goes into parts.json
and motion.json is regenerated (never hand-edited), model keys, errors that say what is allowed."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai_set_")
import cadquery as cq  # noqa: E402
from cadtools import native, setjson  # noqa: E402

tmp = tempfile.mkdtemp()
a = cq.Assembly(name="box")
a.add(cq.Workplane("XY").box(100, 100, 50, centered=(True, True, False)), name="BASE")
a.add(cq.Workplane("XY").box(100, 100, 4, centered=(True, True, False)).translate((0, 0, 50)), name="LID")
m = native.save(a, os.path.join(tmp, "box.cad4ai"))
pj = os.path.join(tmp, "box.parts.json")

r = setjson.set_fields(m, "parts", "BASE", ["type=custom", "material=S235", "standard=ISO 4017 M5x16"])
assert r["ok"] and r["changed"]["BASE"] == {"type": "custom", "material": "S235", "standard": "ISO 4017 M5x16"}, r
r = setjson.set_fields(m, "parts", "BASE", ["standard="])               # empty removes
assert "standard" not in json.load(open(pj, encoding="utf-8"))["parts"]["BASE"]
assert setjson.set_fields(m, "parts", "BASE", ["type=steel"])["error"].startswith("type 'steel'")
assert "part key" in setjson.set_fields(m, "parts", "BASE", ["colour=red"])["error"]
assert "not key=value" in setjson.set_fields(m, "parts", "BASE", ["custom"])["error"]

r = setjson.set_fields(m, "motion", "LID", ["hinge", "range=0,110", "with=LID_"])
assert r["ok"], r
e = json.load(open(pj, encoding="utf-8"))["parts"]["LID"]
assert e["motion"] == {"type": "hinge", "range": [0.0, 110.0], "with": ["LID_"]}, e
assert os.path.isfile(os.path.join(tmp, "box.motion.json")), "motion.json regenerated"
assert json.load(open(os.path.join(tmp, "box.motion.json"), encoding="utf-8")).get("generated")
assert "motion 'fly'" in setjson.set_fields(m, "motion", "LID", ["fly"])["error"]
assert "motion key" in setjson.set_fields(m, "motion", "LID", ["hinge", "speed=3"])["error"]
w = setjson.set_fields(m, "motion", "LID_SCREW_M4x10", ["rotate"])
assert any("fastener" in x for x in w.get("warnings", [])), w
setjson.set_fields(m, "motion", "LID_SCREW_M4x10", ["none"])
assert "LID_SCREW_M4x10" not in json.load(open(pj, encoding="utf-8"))["parts"]          # empty entry goes away
setjson.set_fields(m, "motion", "LID", ["none"])
assert "LID" not in json.load(open(pj, encoding="utf-8"))["parts"]          # it only had the motion
assert not os.path.isfile(os.path.join(tmp, "box.motion.json")), "a generated motion.json without definitions goes"

r = setjson.set_fields(m, "model", "layout=catalog", ["machine=mill"])
d = json.load(open(pj, encoding="utf-8"))
assert r["ok"] and d["layout"] == "catalog" and d["machine"] == "mill"
assert "layout is" in setjson.set_fields(m, "model", "layout=heap")["error"]
assert any("no part" in x for x in setjson.set_fields(m, "parts", "GHOST", ["type=custom"]).get("warnings", []))

# CLI
cli = os.path.join(HERE, "cad4ai.py")
p = subprocess.run([sys.executable, cli, "set", m, "parts", "BASE", "subassembly=Frame/Base"], capture_output=True,
                   text=True, env=dict(os.environ))
assert json.loads(p.stdout)["changed"]["BASE"]["subassembly"] == "Frame/Base", p.stdout + p.stderr
p = subprocess.run([sys.executable, cli, "set", m, "parts", "BASE", "type=x"], capture_output=True, text=True, env=dict(os.environ))
assert p.returncode == 1 and not json.loads(p.stdout)["ok"]
q = subprocess.run([sys.executable, cli, "query", m, "bbox LID", "overlap BASE LID", "dist BASE LID", "at 0,0,52",
                    "faces LID >Z", "largest 1", "volume NOPE"], capture_output=True, text=True, env=dict(os.environ))
res = json.loads(q.stdout)["results"]
assert res[0]["a"]["size"] == [100.0, 100.0, 4.0], res[0]
assert res[1]["a"]["overlap_mm3"] == 0.0 and res[2]["a"]["min_dist"] == 0.0
assert res[3]["a"]["inside"] == ["LID"] and res[4]["a"]["n"] == 1 and res[4]["a"]["faces"][0]["area"] == 10000.0
assert res[5]["a"][0]["part"] == "BASE" and "no part" in res[6]["error"]
print("test_setjson ok")
