"""How hard a mechanism is to move (cadtools/effort.py), against sums done by hand."""
import json
import math
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import effort, motion, native, spring  # noqa: E402


def model(parts, info, spec=None):
    d = tempfile.mkdtemp()
    a = cq.Assembly(name="e")
    for n, w in parts.items():
        a.add(w, name=n)
        if getattr(w, "_cad4ai_std", None):
            info[n] = {**w._cad4ai_std, **info.get(n, {})}
    m = native.save(a, os.path.join(d, "e.cad4ai"))
    for n, v in (("parts", {"parts": info}), *((("loads", spec),) if spec else ())):
        with open(os.path.join(d, f"e.{n}.json"), "w", encoding="utf-8") as f:
            json.dump(v, f)
    motion.generate(m, force=True)
    return m


def lid(with_spring=False):
    """A steel lid 300 x 200 x 10 on a hinge along its edge, a handle at its far end; closed it lies level."""
    parts = {"BOX": cq.Workplane().box(300, 200, 20).translate((150, 0, -16)), "LID": cq.Workplane().box(300, 200, 10).translate((152, 0, 0)),
             "HANDLE": cq.Workplane().box(10, 60, 10).translate((290, 0, 10))}
    info = {"BOX": {"material": "S235"}, "HANDLE": {"material": "PETG"},
            "LID": {"material": "S235", "motion": {"type": "hinge", "axis": [0, -1, 0], "origin": [0, 0, 0], "range": [0, 120], "with": ["HANDLE"]}}}
    if with_spring:
        s = spring.torsion(d=5, D=40, n=8, M2=9000, M1=9000, legs=(30, 30))
        parts["SPRING"] = s.place(at=(0, 110, 0), up=(0, 1, 0), ends=("BOX", "LID"))
    return model(parts, info)


def main():
    r = effort.check(lid())
    j, = r["joints"]
    W = 300 * 200 * 10 * 7.85e-6 * 9.81                        # [N]
    hand = (290, 10 * 60 * 10 * 1.27e-6 * 9.81)
    want = (W * 152 + hand[1] * 290) / 1000
    assert abs(j["plus"][0] - want) < .02 * want and j["plus"][1] == 0, (j["plus"], want)                                 # level: the whole lever
    assert abs(j["hand"]["N"] - want / math.hypot(.29, .01)) < .03 * want / .29 and j["hand"]["part"] == "HANDLE", j["hand"]
    falls = [a for a in j["alone"] if a[2] == "min"]
    over = [a for a in j["alone"] if a[2] == "max"]
    assert falls[0][0] == 0 and 80 < falls[0][1] < 92 and over and over[0][1] == 120, j["alone"]                          # past upright it falls open
    said = "\n".join(effort.text(r))
    assert "LID" in said and "N at HANDLE" in said and "it goes to its min" in said, said

    # a torsion spring that turns against the weight: the push at the start is less by its moment
    s = effort.check(lid(True))["joints"][0]
    assert s["springs"] == ["SPRING"] and abs(abs(s["rows"][0][1] - r["joints"][0]["rows"][0][1]) - 9.0) < .4, (s["rows"][0], r["joints"][0]["rows"][0])
    assert effort.after(lid(True)) and not effort.after(lid())                                                              # after an export only what has a spring

    # a plunger against its spring; a listed load on it is felt one to one
    c = spring.compression(F1=10, L1=32, F2=25, L2=20, over=8, inside=16)
    cyl = lambda d, h, z=0: cq.Workplane(origin=(0, 0, z)).circle(d / 2).extrude(h)  # noqa: E731
    m = model({"HOUSING": cyl(26, 44).cut(cyl(16, 36, 4)).cut(cyl(8.4, 60, -5)), "PLUNGER": cyl(7.9, 62, -4).union(cyl(15.6, 4, 36)), "SPRING": c.place((0, 0, 4), (0, 0, 36), ends=("HOUSING", "PLUNGER"))},
              {"HOUSING": {"material": "S235"}, "PLUNGER": {"material": "PLA", "motion": {"type": "slide", "axis": [0, 0, 1], "range": [-12, 0]}}},
              {"loads": [{"name": "thumb", "on": "PLUNGER", "at": "zmax", "N": [0, 0, -30]}]})
    j, = effort.check(m)["joints"]
    assert abs(j["minus"][0] - 25) < .7 and j["minus"][1] == -12 and j["alone"] == [[-12, 0, "max"]], j                 # 25 N pressed, it comes back by itself
    assert abs(j["loads"][0]["needs"] - 30) < .1, j["loads"]
    print("test_effort: OK")


if __name__ == "__main__":
    main()
