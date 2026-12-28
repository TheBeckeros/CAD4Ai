"""Springs (cadtools/spring.py): the formulas against a maker's catalogue, the shapes, the travel in motion, the force in the strength check, and the
viewer's squeezing (appjs/28-springs.js) against the shape drawn at that length."""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_LIVE"] = "0"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import cadquery as cq  # noqa: E402
from cadtools import bom, core, loads, motion, native, spring, standard  # noqa: E402


def near(a, b, tol):
    return abs(a - b) <= tol * abs(b)


def formulas():
    # febrotec.com/en-GB/compression-springs-1 and /torsion-springs (read 2026-12-28): rate and solid length to the last digit; the turns follow
    # from the solid length. Torsion: the maker's angles are a steady 5 % smaller (another E).
    for d, De, L0, R, Lc, turns in ((.1, .6, 1, 2.33, .65, 3.5), (.1, .6, 1.4, 1.483, .85, 5.5), (.1, .6, 3.9, .441, 2.15, 18.5), (.1, .73, 1.7, .741, .85, 5.5)):
        s = spring.compression(d=d, D=De - d, n=turns, L0=L0, F2=.5, ground=False)
        assert near(s.R, R, .002) and near(s.Lc, Lc, 1e-6), (s.R, R, s.Lc, Lc)
    for De, deg, turns in ((2.36, 57.2, 2.25), (2.77, 152.3, 5), (4.32, 235.4, 4.75)):
        s = spring.torsion(d=.3, D=De - .3, n=turns, M2=5.31, legs=(0, 0), material="stainless")
        assert near(5.31 / s.R, 1.053 * deg, .01), (5.31 / s.R, deg)
    # found for what was asked, and it fits
    s = spring.compression(F1=10, L1=30, F2=25, L2=20, over=8, inside=16)
    assert s.ok and near(s.force(30), 10, .01) and near(s.force(20), 25, .01) and s.Di > 8 and s.De < 16, s.text()
    e = spring.extension(F1=3, L1=32, F2=9, L2=42, outer=8)
    assert e.ok and near(e.force(32), 3, .02) and near(e.force(42), 9, .02) and e.De <= 8, e.text()
    t = spring.torsion(M1=60, M2=160, angle=80, over=6)
    assert t.ok and near(t.R, 100 / 80, .01) and t.Di_loaded > 6.3, t.text()
    # a desk lamp: an arm of 0.8 Nm carried from 5 to 75 degrees, less than a sixth of it left for friction
    b = spring.balance(815, (5, 75), hook=92.5, arm=(45, 130), outer=11)
    assert b.spring.ok and b.left < 815 / 6 and b.spring.De <= 11 and min(r[4] for r in b.rows) >= b.spring.L0 and "left for the friction" in b.text(), b.text()
    for deg, weight, pull, left, L in b.rows[::7]:
        x, z = b.arm * math.cos(math.radians(deg)), b.arm * math.sin(math.radians(deg))
        assert near(L, math.hypot(x, b.hook - z), 1e-6) and near(pull, b.spring.force(L) * b.hook * x / L, .01) and near(weight, 815 * math.cos(math.radians(deg)), 1e-6)
    # what is wrong with a given one is said
    said = lambda **k: " | ".join(spring.compression(**k).why)  # noqa: E731
    assert "sets" in said(d=1, D=10, n=6, L0=60, F2=70) and "touch" in said(d=1, D=5, n=20, L0=30, L2=22.5)
    assert "bows out" in said(d=2, D=12, n=20, L0=130, L2=70) and "bows out" not in said(d=2, D=12, n=20, L0=130, L2=70, inside=20)
    assert "tires" in said(d=1, D=8, n=6, L0=30, F1=2, F2=45, cycles=1e7) and "does not go over" in said(d=1, D=10, n=6, L0=30, F2=5, over=9)


def shapes():
    s = spring.compression(d=1.6, D=14, n=5, L0=40, F2=20)
    e = spring.extension(d=1, D=8, n=12)
    t = spring.torsion(d=1, D=9, n=5.25, M2=80)
    for q, x in ((s, 40), (s, 25), (e, e.L0), (e, e.L0 + 12), (t, None)):
        w = q.shape(x).val()
        b = core.bbox(w.wrapped)                               # the exact box: the kernel's quick one is loose on a ground end
        assert w.isValid() and w.ShapeType() == "Solid" and near(w.Volume() * q.rho / 1000, q.mass, .12 if q is e else .06), (q.code, x, w.Volume() * q.rho / 1000, q.mass)
        if q is s:
            assert near(b[5] - b[2], x, .001) and near(b[3] - b[0], q.De, .02), b
        if q is e:
            assert near(b[5] - b[2], x + 2 * q.d, .01), (b, x)      # x is between the insides of the hooks
    try:
        s.shape(9)
        raise SystemExit("drawn shorter than solid")
    except ValueError:
        pass
    return s


def model(folder):
    """A plunger pushed against the roof of its housing, and a flap closed by a torsion spring on its axle."""
    cyl = lambda d, h, z=0: cq.Workplane(origin=(0, 0, z)).circle(d / 2).extrude(h)  # noqa: E731
    s = spring.compression(F1=10, L1=32, F2=25, L2=20, over=8, inside=16)
    t = spring.torsion(d=1, D=9, n=5, M1=20, M2=100, legs=(12, 12))
    a = cq.Assembly(name="m")
    a.add(cyl(26, 44).cut(cyl(16, 36, 4)).cut(cyl(8.4, 60, -5)), name="HOUSING")
    a.add(cyl(7.9, 62, -4).union(cyl(15.6, 4, 36)), name="PLUNGER")
    a.add(s.place(at=(0, 0, 4), to=(0, 0, 36), ends=("HOUSING", "PLUNGER")), name="SPRING_C")
    a.add(cq.Workplane().box(20, 60, 8).translate((60, 0, -10)).union(cq.Workplane(origin=(60, 0, -7)).circle(3).extrude(30)), name="STAND")
    a.add(cq.Workplane(origin=(60, 0, 12)).rect(8, 8).extrude(6).union(cq.Workplane().box(30, 8, 6).translate((79, 0, 15))).cut(cq.Workplane(origin=(60, 0, 0)).circle(3.1).extrude(40)), name="FLAP")
    a.add(t.place(at=(60, 0, 1), ends=("STAND", "FLAP")), name="SPRING_T")
    parts = {"HOUSING": {"material": "S235"}, "STAND": {"material": "S235"},
             "PLUNGER": {"material": "C45", "motion": {"type": "prismatic", "axis": [0, 0, 1], "range": [-12, 0]}},      # the usual names of joints are known too
             "FLAP": {"material": "S235", "motion": {"type": "hinge", "axis": [0, 0, 1], "origin": [60, 0, 0], "range": [-30, 200]}}}
    with open(os.path.join(folder, "m.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": parts}, f)
    m = native.save(a, os.path.join(folder, "m.cad4ai"))
    # what the springs said of themselves (the export of a script writes the same)
    with open(os.path.join(folder, "m.parts.json"), encoding="utf-8") as f:
        d = json.load(f)
    for n, w in (("SPRING_C", s.place(at=(0, 0, 4), to=(0, 0, 36), ends=("HOUSING", "PLUNGER"))), ("SPRING_T", t.place(at=(60, 0, 1), ends=("STAND", "FLAP")))):
        d["parts"].setdefault(n, {}).update(w._cad4ai_std)
    with open(os.path.join(folder, "m.parts.json"), "w", encoding="utf-8") as f:
        json.dump(d, f)
    return m, s, t


def travel(m, s, t):
    r = motion.generate(m, force=True)
    said = "\n".join(r["notes"])
    assert r["ok"] and r["joints"] == 2 and "SPRING_C: over PLUNGER -12 .. 0 it goes 20 .. 32 mm, 25 .. 9.99 N" in said, said
    assert "WARNING SPRING_T: turned open at FLAP = -30" in said and "WARNING SPRING_T: turned to" in said, said      # both ways too far
    assert "lies inside" not in said, said
    with open(motion.motion_file(m), encoding="utf-8") as f:
        d = json.load(f)
    assert [q["part"] for q in d["springs"]] == ["SPRING_C", "SPRING_T"] and next(j for j in d["joints"] if j["name"] == "PLUNGER")["min"] == -12, d["joints"]
    # one that is only drawn is asked about, a real one, a spring pin and the seat of a spring are not
    a = cq.Assembly(name="n")
    for k, n in enumerate(("SPRING_1", "SPRING_2", "SPRING_PIN", "SPRING_SEAT")):
        a.add(cq.Workplane(origin=(30 * k, 0, 0)).circle(6 + k).circle(4).extrude(20), name=n)
    f = [x["part"] for x in standard.check(native.save(a, os.path.join(tempfile.mkdtemp(), "n.cad4ai")))["findings"] if x["kind"] == "spring"]
    assert f == ["SPRING_1"] and not [x for x in standard.check(m)["findings"] if x["kind"] == "spring"], f
    # in the strength check a spring is a force on its two ends, no solid post: it presses the plunger to the roof with its 10 N
    spec = {"joined": [], "loads": [{"name": "rest", "kind": "USE", "on": "HOUSING", "at": "zmax", "N": [0, 0, -1], "locked": ["FLAP"]}]}
    with open(m[:-7] + ".loads.json", "w", encoding="utf-8") as f:
        json.dump(spec, f)
    t0 = time.time()                                         # a point against a coiled wire took the kernel seconds: minutes for one model
    fr = loads.frame(m, loads.read(m))
    assert time.time() - t0 < 25, time.time() - t0
    assert "SPRING_C" not in fr.names and set(fr.springs) == {"SPRING_C", "SPRING_T"}
    got = {q[0]: q[2].sum(0)[2] for q in fr._pushed() if abs(q[2].sum(0)[2]) > 1}
    assert near(got["PLUNGER"], s.force(32), .01) and near(got["HOUSING"], -s.force(32), .01), got
    line = [x for x in bom.bom(m)["buy"] if "spring" in str(x["code"]).lower()]
    assert len(line) == 2 and line[0]["code"].startswith("Compression spring") and " n=" in line[0]["code"], line
    return d


def viewer(s, d):
    """The points of a spring drawn at 40 mm, squeezed by the viewer's own code to 25 mm, lie on the spring drawn at 25 mm."""
    node = shutil.which("node")
    if not node:
        print("test_spring: no node, the viewer's part not run")
        return
    V, _ = core.mesh(s.shape(40).val().wrapped)
    pts = [[float(x) for x in p] for p in V[:: max(1, len(V) // 1500)]]
    w = s.place((0, 0, 0), (0, 0, 40), ends=("A", "B"))
    with open(os.path.join(os.path.dirname(HERE), "appjs", "28-springs.js"), encoding="utf-8") as f:
        code = f.read()
    code += """
const s = SPEC, pts = PTS;
console.log(JSON.stringify(pts.map(p => { const u = springTurn(s, p, 40); return [p[0], p[1], p[2] + springRise(s, u, 25) - springRise(s, u, 40), u]; })));
""".replace("SPEC", json.dumps(w._cad4ai_std["spring"])).replace("PTS", json.dumps(pts))
    p = os.path.join(tempfile.mkdtemp(), "x.cjs")
    with open(p, "w", encoding="utf-8") as f:
        f.write(code)
    r = subprocess.run([node, p], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    off = 0.0
    for x, y, z, u in json.loads(r.stdout):
        # distance from the wire's middle at 25 mm: the thickness of the wire stays
        c = (s.D / 2 * math.cos(2 * math.pi * u), s.D / 2 * math.sin(2 * math.pi * u), spring.rise(u, s.nt, 25, s.d, s.ground))
        if .3 < u < s.nt - .3:                                   # the ground ends are flat
            off = max(off, abs(math.dist((x, y, z), c) - s.d / 2))
    assert off < .06 * s.d, off


if __name__ == "__main__":
    formulas()
    one = shapes()
    tmp = tempfile.mkdtemp()
    m, s, t = model(tmp)
    viewer(one, travel(m, s, t))
    print("test_spring: OK")
