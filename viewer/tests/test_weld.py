"""Welds and glued faces in the strength check (cadtools/weld.py), against sums done by hand."""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
import numpy as np  # noqa: E402
from cadtools import guide, loads, native, weld  # noqa: E402

PUSH = {"name": "pushed", "on": "POST", "at": "zmax", "N": [500, 0, 0]}


def model(joined, load=PUSH, base="S235", post="S235"):
    d = tempfile.mkdtemp()
    a = cq.Assembly(name="w")
    a.add(cq.Workplane().box(200, 200, 10).translate((0, 0, -5)), name="BASE")
    a.add(cq.Workplane().rect(50, 50).rect(44, 44).extrude(500), name="POST")
    m = native.save(a, os.path.join(d, "w.cad4ai"))
    for n, v in (("parts", {"parts": {"BASE": {"material": base}, "POST": {"material": post}}}), ("loads", {"hold": ["BASE zmin"], "joined": joined, "loads": [load]})):
        with open(os.path.join(d, f"w.{n}.json"), "w", encoding="utf-8") as f:
            json.dump(v, f)
    return m


def run(*a, **k):
    r = loads.check(model(*a, **k))
    return r["loads"][0], "\n".join(loads.text(r))


def main():
    assert weld.parse("A* + B weld 4") == (["A*", "B"], "weld", 4.0) and weld.parse("WELD_A + B") == (["WELD_A", "B"], None, None)
    assert weld.parse("A + B glue 5 MPa") == (["A", "B"], "glue", 5.0) and weld.parse("A + B + C welded") == (["A", "B", "C"], "weld", None)
    # a square line of side 50 bent by 250 Nm: I = 2 50^3 / 12 + 2 50 25^2 = 83 333 mm3, 250 000 x 25 / I = 75 N/mm, across it 500 N / 200 mm
    row, said = run(["POST + BASE"])
    s = row["seams"][0]
    assert s["length"] == 200 and abs(s["N_mm"] - 75) < 1.5 and abs(s["need_a"] - 75 * 2 / 260) < .02, s        # not the edge inside the tube
    assert "these joints need" in said and "a0.6 all round (200 mm)" in said and "say which it is" in said, said
    row, said = run(["POST + BASE weld 3"])
    p = next(p for p in row["parts"] if p.get("seam"))
    assert row["ok"] and abs(p["factor"] - 3 * 260 / 75) < .3 and "joints need" not in said, p
    # so much that the thin weld goes first; often: the root of a weld is a notch
    row, said = run(["POST + BASE weld 1"], {**PUSH, "N": [1000, 0, 0]})
    assert not row["ok"] and "weld BASE + POST a1" in said and "needs a1.2" in said, said
    row, _ = run(["POST + BASE weld 3"], {**PUSH, "often": "thousands"})
    assert abs(next(p for p in row["parts"] if p.get("seam"))["factor"] - .3 * 3 * 260 / 75) < .1
    # steel that cracks beside the weld, two metals that do not mix, glue that is too weak
    row, said = run(["POST + BASE weld 4"], base="C45")
    assert not row["ok"] and "C45 cracks" in said, said
    assert "do not weld together" in run(["POST + BASE weld 4"], base="AlMgSi1")[1]
    row, said = run(["POST + BASE glue 5"])
    assert not row["ok"] and "glue BASE + POST: factor 0.13" in said, said
    many = [{"part": f"A + B{k}", "seam": "joined", "need_a": .4 + k / 10, "need_MPa": 1, "length": 10, "face_mm2": 5} for k in range(5)]
    assert weld.needs(many)[0].count("a3 all round is enough for 5 joints") == 1 and "a0.8: A + B4" in weld.needs(many)[0], weld.needs(many)      # not five lines
    bad = weld.needs([{"part": f"SHAFT + D{k}", "seam": "weld", "need_MPa": 1, "length": 10, "face_mm2": 5, "cannot": "C45 cracks"} for k in range(4)])
    assert bad == ["loads: weld SHAFT + D0; SHAFT + D1; SHAFT + D2; 1 more: C45 cracks"], bad                            # one reason, one line
    rows = [{"name": n, "kind": "USE", "margin": 2.0, "often": None, "free": [], "slips": [], "ok": True, "parts": [{"part": "P", "factor": f, "MPa": 1.0, "allow_MPa": 2.0, "at": [0, 0, 0]}]}
            for n, f in (("a", 9.0), ("b", 3.0), ("c", 5.0))]
    said = loads.text({"loads": rows, "not_touching": [], "not_judged": {}, "floor": False})
    assert sum("estimated pass" in x for x in said) == 1 and '"b"' in said[0] and "2 more pass" in said[1] and "a, c" in said[1], said
    # one straight seam that a moment twists about itself: finite numbers, the rest in balance
    P = np.c_[np.linspace(0, 100, 30), np.zeros(30), np.zeros(30)]
    q = weld.spread(P, np.full(30, 100 / 30), np.array([0, 0, 900.0]), np.zeros(3), P[0])
    assert np.allclose((q * 100 / 30).sum(0), [0, 0, 900]) and abs(q[0, 2] - 9 * 4) < 2, q[0]                  # hung on its end: 4 F / L
    page = guide.build(model(["POST + BASE weld 3"]), "cs")
    page = page if isinstance(page, str) else open(page, encoding="utf-8").read() if os.path.isfile(str(page)) else str(page)
    assert "Svary a lepení" in page and "koutový svar dokola" in page and "a3" in page and ">200<" in page
    print("test_weld: OK")


if __name__ == "__main__":
    main()
