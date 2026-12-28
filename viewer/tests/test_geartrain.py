"""Library gears in mesh (cadtools/geartrain.py): no tooth stands against a tooth, they turn together by themselves, and loads gets the forces of
the textbook: 2 T / d along the pitch circle, 20 degrees off it."""
import json
import math
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
import numpy as np  # noqa: E402
from cadtools import collide, geartrain, loads, motion, native  # noqa: E402
from cadtools.lib_gears import gear_pair  # noqa: E402


def main():
    # gear_pair turned a second gear with an odd number of teeth tooth against tooth
    for z1, z2 in ((18, 45), (20, 40), (21, 21)):
        p = gear_pair(2, z1, z2, 6)
        x = p["gear1"].intersect(p["gear2"]).vals()
        assert sum(v.Volume() for v in x) < .01, (z1, z2)

    p = gear_pair(2, 18, 45, 15, 10, 14)
    q = gear_pair(2, 20, 40, 15, 14, 14, at=(p["a"], 0, 20))
    x2, x3 = p["a"], p["a"] + q["a"]
    cyl = lambda x, d, z0, z1: cq.Workplane(origin=(x, 0, z0)).circle(d / 2).extrude(z1 - z0)  # noqa: E731
    a, d = cq.Assembly(name="g"), tempfile.mkdtemp()
    std = {}
    for n, w in (("PINION", p["gear1"]), ("WHEEL", p["gear2"]), ("PINION_2", q["gear1"]), ("WHEEL_2", q["gear2"])):
        a.add(w, name=n)
        std[n] = w._cad4ai_std["standard"]
    shafts = (("S1", 0, 10), ("S2", x2, 14), ("S3", x3, 14))
    for n, x, dia in shafts:
        a.add(cyl(x, dia, -20, 50), name=n)
    for n, z in (("LOW", -14), ("HIGH", 40)):
        w = cq.Workplane(origin=(60, 0, z)).rect(220, 60).extrude(8)
        for _, x, dia in shafts:
            w = w.cut(cyl(x, dia, -30, 60))
        a.add(w, name=n)
    parts = {n: {"material": "C45", "standard": c} for n, c in std.items()} | {n: {"material": "C45"} for n in ("S1", "S2", "S3")} | {n: {"material": "S235"} for n in ("LOW", "HIGH")}
    parts["PINION"]["motion"] = {"type": "rotate", "with": ["S1"]}
    parts["WHEEL"]["motion"] = {"type": "rotate", "with": ["S2", "PINION_2"]}
    parts["WHEEL_2"]["motion"] = {"type": "rotate", "with": ["S3"]}
    load = {"name": "motor", "on": "S1", "at": "zmax", "Nm": [0, 0, 5], "locked": ["WHEEL_2"], "often": "thousands"}
    for n, v in (("parts", {"parts": parts}), ("loads", {"hold": ["LOW zmin", "HIGH zmax", "WHEEL_2 zmax"], "gravity": False, "loads": [load],
                                                         "joined": ["PINION + S1 press", "WHEEL + S2 press", "PINION_2 + S2 press", "WHEEL_2 + S3 press"]})):
        with open(os.path.join(d, f"g.{n}.json"), "w", encoding="utf-8") as f:
            json.dump(v, f)
    m = native.save(a, os.path.join(d, "g.cad4ai"))
    assert not collide.check(m)["collisions"]
    assert sorted(geartrain.meshes(m)[0]) == [("PINION", "WHEEL"), ("PINION_2", "WHEEL_2")]          # PINION_2 and WHEEL sit on one shaft, not in mesh
    motion.generate(m, force=True)
    with open(motion.motion_file(m), encoding="utf-8") as f:
        J = {j["name"]: j.get("drive") for j in json.load(f)["joints"]}
    assert J == {"PINION": None, "WHEEL": {"joint": "PINION", "ratio": -.4}, "WHEEL_2": {"joint": "WHEEL", "ratio": -.5}}, J
    fr = loads.frame(m, loads.read(m))
    s = fr.solve(loads.read(m)["loads"][0])
    for pair, want in ((("PINION", "WHEEL"), 2 * 5000 / 36), (("PINION_2", "WHEEL_2"), 2 * 5000 * 45 / 18 / 40)):
        F = sum(s["X"][fr.pair == k].sum(0) for k, x in enumerate(fr.pairs) if {x["a"], x["b"]} == set(pair))
        assert abs(abs(F[1]) - want) < .02 * want and abs(abs(F[0]) - want * math.tan(math.radians(20))) < .03 * want, (pair, F, want)
    row = loads.check(m)["loads"][0]
    t = {x["part"]: x for x in row["parts"] if "tooth" in x}
    assert set(t) == {"PINION", "PINION_2"} and abs(t["PINION"]["Ft_N"] - 278) < 6, t                 # the smaller gear is the weaker one
    root = 1.5 * 277.8 / (15 * 2 * math.pi * (.154 - .912 / 18))
    assert abs(t["PINION"]["tooth"] - root) < .03 * root and "at the root" in loads._one(t["PINION"]) and t["PINION"]["flank_allows"] == 538, t["PINION"]
    assert np.isfinite(t["PINION"]["factor"])
    print("test_geartrain: OK")


if __name__ == "__main__":
    main()
