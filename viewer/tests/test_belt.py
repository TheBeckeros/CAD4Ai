"""Belt drives (cadtools/belt.py): lengths against the closed formula, tooth in groove without a collision, the wheels' ratios, and the viewer's run
(appjs/29-belts.js) against the same path in Python."""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import cadquery as cq  # noqa: E402
from cadtools import belt, bom, collide, core, hazard, motion, native, standard  # noqa: E402

WHEELS = [("SMALL", (0, 0, 0), 20), ("BIG", (120, 0, 0), 50), ("IDLER", (55, 0, 34), 22, "back")]


def lengths():
    b = belt.timing("5M", [("A", (0, 0, 0), 20), ("B", (120, 0, 0), 60)])
    C, d, D = math.dist(b.at["A"], b.at["B"]), 100 / math.pi, 300 / math.pi
    a = math.asin((D - d) / 2 / C)                             # two wheels: the textbook's exact length
    L = 2 * C * math.cos(a) + math.pi * (D + d) / 2 + a * (D - d)
    assert b.teeth == 90 and abs(L - 450) < 1e-3 and "(90 teeth)" in b.code and "ratio 3" in b.text(), (L, b.text())
    assert abs(b.wrap("A") - math.degrees(math.pi - 2 * a)) < 1e-6 and abs(sum(b.wrap(n) for n in "AB") - 360) < 1e-6
    b = belt.timing("2GT", [("A", (0, 0, 0), 20), ("B", (0, 50, 0), 20)], teeth=100)      # equal wheels: (200 - 40) / 2
    assert abs(b.at["B"][1] - 80) < 1e-6 and b.at["B"][0] == 0, b.at
    v = belt.vee("SPZ", [("A", (0, 0, 0), 71), ("B", (250, 0, 0), 140)], length=900)
    assert abs(v.L - 900) < 1e-6 and v.code == "V-belt SPZ Lw 900"
    assert "fewer than 6 teeth" in belt.timing("5M", [("A", (0, 0, 0), 12), ("B", (70, 0, 0), 60)]).text()
    for bad, word in (([("A", (0, 0, 0), 20), ("B", (120, 0, 0), 50), ("I", (55, 0, 42), 22, "back")], "does not touch"),
                      ([("A", (0, 0, 0), 20), ("B", (120, 3, 0), 50)], "one plane"), ([("A", (0, 0, 0), 20), ("B", (120, 0, 0), 20.5)], "whole number")):
        try:
            belt.timing("5M", bad, axis=(0, 1, 0))
            raise SystemExit(f"{word}: not said")
        except ValueError as e:
            assert word in str(e), e


def drive():
    d = tempfile.mkdtemp()
    b = belt.timing("5M", WHEELS, width=15, axis=(0, -1, 0), move="BIG", along=(1, 0, 0))
    a = cq.Assembly(name="b")
    band = b.belt()
    assert band.val().isValid() and len(band.val().Solids()) == 1 and 13000 < band.val().Volume() < 22000, band.val().Volume()      # a ring, not a plate
    a.add(band, name="BELT")
    for n in b.names:
        a.add(b.pulley(n, bore=8), name=n)
    parts = {n: {"material": "AlMgSi1", "motion": "rotate"} for n in b.names}
    parts["BELT"] = band._cad4ai_std
    with open(os.path.join(d, "b.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": parts}, f)
    m = native.save(a, os.path.join(d, "b.cad4ai"))
    r = collide.check(m)
    assert r["pairs_checked"] >= 3 and not r["collisions"], r["collisions"]
    r = motion.generate(m, force=True)
    with open(motion.motion_file(m), encoding="utf-8") as f:
        j = json.load(f)
    J = {q["name"]: q for q in j["joints"]}
    assert "drive" not in J["SMALL"] and J["BIG"]["drive"] == {"joint": "SMALL", "ratio": .4} and J["IDLER"]["drive"]["ratio"] < -1, J
    assert [q["part"] for q in j["belts"]] == ["BELT"]
    n = hazard.check(m)                                       # open to the side: it draws a finger in; it is no wall its own wheels close on
    assert [q["belt"] for q in n["nips"]] == ["BELT"] and set(n["nips"][0]["wheels"]) == set(b.names) and not [t for t in n["traps"] if "BELT" in (t["by"], t["part"])], n
    assert any("draws a finger in" in x for x in hazard.text(n))
    c = cq.Assembly(name="d")                                # one that is only drawn is asked about, its guard and its pulley are not
    for k, n in enumerate(("DRAWN_BELT", "BELT_GUARD", "BELT_PULLEY")):
        c.add(cq.Workplane(origin=(100 * k, 0, 0)).circle(30 + k).circle(28).extrude(10), name=n)
    drawn = lambda q: [x["part"] for x in standard.check(q)["findings"] if x["kind"] == "belt"]  # noqa: E731
    x = drawn(native.save(c, os.path.join(d, "d.cad4ai"))), drawn(m)
    assert x == (["DRAWN_BELT"], []), x
    line = bom.bom(m)["buy"]
    assert [x["code"] for x in line] == [b.code] and b.code.startswith("Timing belt 5M 420x15"), line
    vee = belt.vee("SPZ", [("A", (0, 0, 0), 71), ("B", (250, 0, 0), 140)])
    a = cq.Assembly(name="v")
    for n, w in (("BELT", vee.belt()), ("A", vee.pulley("A", bore=20)), ("B", vee.pulley("B", bore=20))):
        a.add(w, name=n)
    r = collide.check(native.save(a, os.path.join(d, "v.cad4ai")))
    assert r["pairs_checked"] == 2 and not r["collisions"], r["collisions"]
    return b, j["belts"][0], band


def viewer(b, spec, band):
    node = shutil.which("node")
    if not node:
        print("test_belt: no node, the viewer's part not run")
        return
    V, _ = core.mesh(band.val().wrapped)
    o, u, v = spec["o"], spec["u"], b.v
    pts = [[sum((c - q) * e for c, q, e in zip(p, o, w)) for w in (u, v)] for p in V[:: max(1, len(V) // 800)]]
    with open(os.path.join(os.path.dirname(HERE), "appjs", "29-belts.js"), encoding="utf-8") as f:
        code = f.read()
    code += """
const b = SPEC, path = beltPath(b.c.map((c, k) => [...c, b.r[k]]));
console.log(JSON.stringify([path.L, PTS.map(p => { const [s, off] = beltPlace(path, ...p); return [p, beltPoint(path, s, off), s, off, beltPoint(path, s + b.p, off)]; })]));
""".replace("SPEC", json.dumps(spec)).replace("PTS", json.dumps(pts))
    p = os.path.join(tempfile.mkdtemp(), "x.cjs")
    with open(p, "w", encoding="utf-8") as f:
        f.write(code)
    r = subprocess.run([node, p], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    L, rows = json.loads(r.stdout)
    assert abs(L - b.L) < 1e-3
    for q, again, s, off, on in rows:
        assert math.dist(q, again) < .05 and -b.land - b.ht - .05 < off < b.back + .05, (q, again, s, off)       # a point is found where it is
        assert math.dist(on, belt.point(b.segs, b.L, s + b.p, off)) < .01, (on, s)                               # one tooth on: as in Python


if __name__ == "__main__":
    lengths()
    viewer(*drive())
    print("test_belt: OK")
