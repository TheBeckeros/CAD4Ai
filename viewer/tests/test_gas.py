"""Gas springs (cadtools/gas.py): found for a lid, telescoping with it, felt in effort and loads, against sums done by hand."""
import json
import math
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import bom, collide, effort, gas, motion, native  # noqa: E402

LID = 600 * 500 * 18 * .6e-6 * 9.81 * 300                      # [Nmm] a plywood lid 600 out from its hinge, level


def main():
    g = gas.find(LID, (0, 80), body=((20, 160), (-300, -80)), lid=((90, 320), -20), edge=600)
    a, b = g.rows[0], g.rows[-1]
    for d, L, F, m, t, hand in g.rows[::6]:                    # every row by the triangle hinge - body stud - lid stud
        q = math.radians(d)
        x, z = g.lid[0] * math.cos(q) - g.lid[1] * math.sin(q), g.lid[0] * math.sin(q) + g.lid[1] * math.cos(q)
        assert abs(L - math.dist((x, z), g.body)) < .2 and g.short <= L <= g.long, (d, L)
        s = (math.dist(g.body, (0, 0)) + math.dist((x, z), (0, 0)) + L) / 2      # the arm is the height of that triangle, by Heron
        h = 2 * math.sqrt(max(0, s * (s - math.dist(g.body, (0, 0))) * (s - math.dist((x, z), (0, 0))) * (s - L))) / L
        assert abs(abs(t) - F * h) < .02 * F * h + 50 and abs(m - LID * math.cos(q)) < 1, (d, t, F * h)
    assert b[4] >= 1.15 * b[3] - 1 and a[5] > 0 and max(abs(r[5]) for r in g.rows) < 40 and not g.why, g.text()       # it holds open, stays shut, a hand does the rest
    assert abs(g.push(g.short) / g.force - 1.33) < .01 and g.code.startswith("Gas spring ")
    try:
        gas.find(42000, (0, 85), body=(60, -160), lid=(210, -10))
        raise SystemExit("a reach no gas spring has")
    except ValueError as e:
        assert "no gas spring has that reach" in str(e)

    d = tempfile.mkdtemp()
    A = cq.Assembly(name="chest")
    A.add(cq.Workplane().box(600, 500, 400).faces(">Z").shell(-18).translate((300, 0, -209)), name="CHEST")
    A.add(cq.Workplane().box(600, 500, 18).translate((300, 0, 0)), name="LID")
    parts = {"CHEST": {"material": "překližka"}, "LID": {"material": "překližka", "motion": {"type": "hinge", "axis": [0, -1, 0], "origin": [0, 0, 0], "range": [0, 80]}}}
    g.add_to(A, "STRUT", hinge=(0, 200, 0), out=(1, 0, 0), up=(0, 0, 1), ends=("CHEST", "LID"), angle=0)
    A.export(os.path.join(d, "chest.cad4ai"))
    m = os.path.join(d, "chest.cad4ai")
    with open(os.path.join(d, "chest.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": parts}, f)
    said = "\n".join(motion.generate(m, force=True)["notes"])
    assert "STRUT: over LID 0 .. 80" in said and "WARNING" not in said, said
    with open(motion.motion_file(m), encoding="utf-8") as f:
        s, = json.load(f)["springs"]
    assert s["kind"] == "gas" and s["part"] == "STRUT" and s["rod"] == "STRUT_ROD", s
    assert not collide.check(m)["collisions"], collide.check(m)["collisions"]
    j, = effort.check(m)["joints"]
    hand0 = a[5] * 600 / 1000                                  # [Nm] what is left closed
    assert abs(j["rows"][0][1] - hand0) < .06 * LID / 1000 and max(abs(r[1]) for r in j["rows"]) < .25 * LID / 1000, (j["rows"][0], hand0)
    buy = [(x["code"], x["n"]) for x in bom.bom(m)["buy"]]
    assert buy == [(g.code, 1)], buy                            # tube and rod are bought as one
    print("test_gas: OK")


if __name__ == "__main__":
    main()
