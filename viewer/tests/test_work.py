"""work: the steps of one part: every face made once, holes from the side they open to, a sensible hold. Run: python tests/test_work.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import native, work  # noqa: E402


def model(parts, info):
    d, a = tempfile.mkdtemp(), cq.Assembly(name="m")
    for n, w in parts.items():
        a.add(w, name=n)
    p = native.save(a, os.path.join(d, "m.cad4ai"))
    with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": info}, f)
    return p


block = (cq.Workplane().box(80, 60, 30).faces(">Z").workplane().rect(60, 40, forConstruction=True).vertices().hole(6.6)
         .faces("<Z").workplane().hole(20, 12).faces(">X").workplane(centerOption="CenterOfBoundBox").hole(8, 15))
shaft = (cq.Workplane("XY").circle(15).extrude(60).faces(">Z").workplane().circle(10).extrude(40)
         .cut(cq.Workplane("XY").box(6, 6, 20).translate((9, 0, 85))))
shut = cq.Workplane().box(40, 40, 40).cut(cq.Workplane().box(20, 20, 20))
M = model({"BLOCK": block, "SHAFT": shaft.translate((200, 0, 0)), "SHUT": shut.translate((0, 200, 0)), "PLATE": cq.Workplane().box(90, 50, 4).translate((0, -200, 0)).edges("|Z").fillet(5)},
          {n: {"material": "S235"} for n in ("BLOCK", "SHAFT", "SHUT", "PLATE")})

r = work.plan(M, "BLOCK")
do = [x for s in r["steps"] for x in s["do"]]
assert r["process"] == "mill" and r["left"] == 0 and r["holes_left"] == 0, r["left"]
assert sum("hole d6.6 through" in x and x.startswith("4x") for x in do) == 1, do         # a through hole once, not from both sides
by = {x: s["title"] for s in r["steps"] for x in s["do"]}
assert "-z up" in next(t for x, t in by.items() if "d20" in x) and "+x up" in next(t for x, t in by.items() if "d8" in x), by
assert "vise" in r["steps"][0]["hold"] and r["stock"].startswith("raw block, 84 x 64 x 34"), (r["steps"][0]["hold"], r["stock"])
assert all(s["png"][:4] == b"\x89PNG" for s in r["steps"][:-1])

r = work.plan(M, "SHAFT", "cs")
assert r["process"] == "turn" and r["stock"] == "tyč d32 x 104" and r["left"] == 0, r["stock"]
assert [s["title"].split(":")[0] for s in r["steps"]] == ["První upnutí", "Druhé upnutí", "Upnutí 3", "Dokončení"], [s["title"] for s in r["steps"]]
assert "prizmat" in r["steps"][2]["hold"]                                                 # the keyway: not in a vise by its ends

r = work.plan(M, "PLATE")
assert r["process"] == "laser" and "4 mm" in r["stock"] and len(r["steps"]) == 2
r = work.plan(M, "SHUT")
assert r["why"] and "closed hollow" in r["why"][0] and not r["steps"], r["why"]           # what cannot be made gets no work plan

w = work.write(M, "BLOCK", os.path.join(tempfile.mkdtemp(), "b.html"), "cs")
page = open(w["file"], encoding="utf-8").read()
assert page.count("data:image/png") == len(w["steps"]) - 1 and "Upnutí 1" in page and "http" not in page
print("OK")
