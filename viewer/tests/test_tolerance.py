"""Does a gap survive the tolerances (cadtools/tolerance.py): the chain found through touching parts, against sums done by hand."""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import native, tolerance  # noqa: E402
from cadtools.shaft import shaft  # noqa: E402


def model(parts, info, spec=None):
    d = tempfile.mkdtemp()
    a = cq.Assembly(name="t")
    for n, w in parts.items():
        a.add(w, name=n)
    m = native.save(a, os.path.join(d, "t.cad4ai"))
    for n, v in (("parts", {"parts": info}), *((("loads", spec),) if spec else ())):
        with open(os.path.join(d, f"t.{n}.json"), "w", encoding="utf-8") as f:
            json.dump(v, f)
    return m


box = lambda a, b, c, x, y, z: cq.Workplane().box(a, b, c, centered=(True, True, False)).translate((x, y, z))  # noqa: E731


def main():
    # a block on a floor under a roof on two posts: 50 - 30 = 20, less the 19.5 block; three sizes to 30 mm, one of 50
    parts = {"FLOOR": box(100, 50, 10, 0, 0, -10), "POST": box(10, 50, 50, -40, 0, 0), "ROOF": box(100, 50, 8, 0, 0, 50), "FOOT": box(20, 20, 30, 10, 0, 0), "BLOCK": box(20, 20, 19.8, 10, 0, 30)}
    info = {n: {"material": "S235", "process": "mill"} for n in parts}
    m = model(parts, info)
    r = tolerance.check(m, "BLOCK zmax", "ROOF zmin")
    assert r["gap"] == .2 and [(c["part"], c["way"], c["size"]) for c in r["chain"]] == [("BLOCK", "-", 19.8), ("FOOT", "-", 30), ("POST", "+", 50)], r["chain"]
    assert r["min"] == round(.2 - .2 - .2 - .3, 3) and r["max"] == round(.2 + .7, 3) and abs(r["likely"][0] - (.2 - (.04 + .04 + .09) ** .5)) < .002, r
    assert any("IT CLOSES" in x for x in r["text"]) and "POST" in r["text"][-1], r["text"]
    # sizes with a tolerance of their own; a finer class; a print
    info["POST"]["tol"] = {"50": [0, .05]}
    info["FOOT"]["drawing"] = {"tolerance": "ISO 2768-fH"}
    info["BLOCK"] = {"material": "PETG"}
    r = tolerance.check(model(parts, info), "BLOCK zmax", "ROOF z=50")
    by = {c["part"]: (c["tol"], c["by"]) for c in r["chain"]}
    assert by == {"BLOCK": ([-.2, .2], "printed"), "FOOT": ([-.1, .1], "ISO 2768-f"), "POST": ([0, .05], "stated")} and r["min"] == -.1, (by, r["min"])
    try:
        tolerance.check(m, "BLOCK zmax", "BLOCK xmin")
        raise SystemExit("two axes")
    except ValueError as e:
        assert "same axis" in str(e)

    # a shaft whose shoulders push both bearings against housings that stand apart by a spacer: nothing gives; with 0.4 mm of play it is left alone
    def unit(play):
        s = shaft([("bearing", "6204"), ("d", 26, 100), ("bearing", "6204")])
        ring = lambda z, lip: cq.Workplane(origin=(0, 0, z)).rect(80, 80).extrude(18 + play).cut(cq.Workplane(origin=(0, 0, z if lip > 0 else z + 4)).circle(23.5).extrude(14 + play)).cut(cq.Workplane(origin=(0, 0, z - 1)).circle(20).extrude(40))  # noqa: E731
        parts = {"SHAFT": s.body, "HOUSING_1": ring(-4 - play, -1), "HOUSING_2": ring(114, 1), "SPACER": box(10, 80, 100, -35, 0, 14)}
        info = {n: {"material": "S235"} for n in parts}
        for n, (code, w) in s.parts.items():
            parts[n], info[n] = w, {"standard": code, "type": "bearing"}
        return model(parts, info)
    m = unit(0)
    p, = tolerance.pinched(m)
    assert p["shaft"] == "SHAFT" and set(p["housings"]) == {"HOUSING_1", "HOUSING_2"} and 1 < p["worst"] < 2 and "wave washer" in tolerance.after(m)[0], p
    assert not tolerance.pinched(unit(.4))
    print("test_tolerance: OK")


if __name__ == "__main__":
    main()
