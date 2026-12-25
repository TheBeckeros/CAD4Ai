"""The designer benchmark (benchmark/designer) judges right: reference solutions pass, the same solutions with one fault fail on
the condition that names the fault. Run: python tests/test_designer_bench.py"""
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
BENCH = os.path.join(os.path.dirname(HERE), "benchmark", "designer")
TMP = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = os.path.join(TMP, "home")
sys.path[:0] = [HERE, BENCH]


def main():
    import cadquery as cq
    from cadtools import native, sheet
    from cadtools.parts import place
    import grade as G
    import inputs as I
    import tasks
    bad = []

    # every condition of every task is known to the grader and every brief is complete
    known = set("exists solids volume box maxbox cyl cylrange nocyl cyllen borespan axisdist std nostd coaxial stddist gap collisions "
                "floating parts freeform draft answer answerin formula file variants maxvolume massmatch capacity wall loops smooth".split())
    if len({t["id"] for t in tasks.T}) != len(tasks.T):
        bad.append("two tasks share an id")
    for t in tasks.T:
        conds = t["must"] + t["should"] + ((t["followup"] or {}).get("must") or [])
        for c in conds:
            for x in (c.split(" :: ")[1].split(" && ") if c.startswith("rebuild ") else [c]):
                if x.split()[0] not in known:
                    bad.append(f"{t['id']}: unknown condition {x}")
                if x.split()[0].startswith("answer") and x.split()[1] not in t["brief"]:
                    bad.append(f"{t['id']}: the brief does not ask for {x.split()[1]}")
        if not (conds or t["judge"]):
            bad.append(f"{t['id']}: nothing to judge")

    def put(name, parts, model, ans=None, script=None):
        d = os.path.join(TMP, name)
        os.makedirs(d, exist_ok=True)
        a = cq.Assembly(name=model)
        for n, s in parts:
            a.add(s, name=n)
        native.write_step(a, os.path.join(d, model + ".step"))
        if ans is not None:
            with open(os.path.join(d, "vysledky.json"), "w", encoding="utf-8") as f:
                json.dump(ans, f)
        if script:
            with open(os.path.join(d, model + ".py"), "w", encoding="utf-8") as f:
                f.write(script)
        return d

    def expect(tid, d, fails=()):
        r = G.grade(tid, d)
        got = [x["cond"] for x in r["must"] if not x["ok"]]
        if len(got) != len(fails) or not all(any(g.startswith(f) for g in got) for f in fails):
            bad.append(f"{tid} {os.path.basename(d)}: failed {[(x['cond'], x['got']) for x in r['must'] if not x['ok']]}, expected {list(fails)}")
        return r

    # A1 exact block, and one with a pocket 1 mm too deep
    def block(h):
        b = cq.Workplane("XY").box(100, 60, 20).cut(cq.Workplane("XY").rect(84, 44, forConstruction=True).vertices().circle(4.5).extrude(40, both=True))
        b = b.cut(cq.Workplane("XY").center(-25, 0).circle(15).extrude(40, both=True))
        return b.cut(cq.Workplane("XY", origin=(22, 0, 10 - h)).rect(40, 20).extrude(30).edges("|Z").fillet(4))
    if expect("A1", put("A1ok", [("DESKA", block(8))], "deska"))["score"] != 100:
        bad.append("A1: a perfect part does not get 100")
    r = expect("A1", put("A1bad", [("DESKA", block(9))], "deska"), ["volume"])
    if r["score"] > 49:
        bad.append(f"A1: a failed must gives {r['score']} points")

    # A2 a parametric script, and one with a number typed in
    S = '''import cadquery as cq
D_VNEJSI = 160
D_OTVOR = 60
T = 18
N_DER = 8
D_ROZTEC = 130
D_DIRY = 14
p = cq.Workplane("XY").circle(D_VNEJSI / 2).circle(D_OTVOR / 2).extrude(T)
p = p.cut(cq.Workplane("XY").polarArray(%s / 2, 0, 360, N_DER).circle(D_DIRY / 2).extrude(T))
p = p.edges(cq.selectors.RadiusNthSelector(-1)).chamfer(1)
a = cq.Assembly(name="priruba"); a.add(p, name="PRIRUBA")
a.export("priruba.step")
'''
    for name, x, fails in (("A2ok", "D_ROZTEC", []), ("A2bad", "130 * N_DER / N_DER if N_DER == 8 else 300", ["rebuild N_DER=6", "rebuild D_VNEJSI"])):
        ns = {}
        cwd = os.getcwd()
        d = os.path.join(TMP, name)
        os.makedirs(d)
        os.chdir(d)
        exec(S % (x if x == "D_ROZTEC" else f"({x})"), ns)
        os.chdir(cwd)
        with open(os.path.join(d, "priruba.py"), "w", encoding="utf-8") as f:
            f.write(S % (x if x == "D_ROZTEC" else f"({x})"))
        expect("A2", d, fails)

    # A3 the modified foreign part; the untouched one fails
    expect("A3", put("A3ok", [("DRZAK", I.plate(25, 11))], "drzak_uprava"))
    expect("A3", put("A3bad", [("DRZAK", I.plate())], "drzak_uprava"), ["cyl DRZAK in 11", "cyl DRZAK in 25", "nocyl", "volume"])

    # B1 a bent angle with the DIN blank; outer sizes added up fail
    p = sheet.Sheet([(0, 40), (0, 0), (60, 0)], t=3, width=50, r=3, material="S235", side=+1)
    p.hole(1, 45, 6.6, -15)
    p.hole(1, 45, 6.6, 15)
    flat = p.info()["sheet"]["flat"][0]
    s = p.shape()
    expect("B1", put("B1ok", [("UHELNIK", s)], "uhelnik", {"rozvin_mm": flat}))
    expect("B1", put("B1bad", [("UHELNIK", s)], "uhelnik", {"rozvin_mm": 100}), ["answer rozvin_mm"])

    # C1 a flange joint; a screw one size too short
    def joint(L):
        ring = lambda z: cq.Workplane("XY", origin=(0, 0, z)).circle(90).circle(40).extrude(20).cut(  # noqa: E731
            cq.Workplane("XY", origin=(0, 0, z)).polarArray(70, 0, 360, 6).circle(6.75).extrude(20))
        P = [("PRIRUBA_A", ring(0)), ("PRIRUBA_B", ring(20))]
        for k in range(6):
            x, y = 70 * math.cos(k * math.pi / 3), 70 * math.sin(k * math.pi / 3)
            P += [(f"ISO4017_M12x{L}_{k}", place(f"ISO 4017 M12x{L}", at=(x, y, 42.5))), (f"ISO7089_M12_{2 * k}", place("ISO 7089 M12", at=(x, y, 40))),
                  (f"ISO7089_M12_{2 * k + 1}", place("ISO 7089 M12", at=(x, y, -2.5))), (f"ISO4032_M12_{k}", place("ISO 4032 M12", at=(x, y, -13.3)))]
        return P
    expect("C1", put("C1ok", joint(60), "spoj", {"delka_sroubu_mm": 60, "presah_mm": 4.2}))
    expect("C1", put("C1bad", joint(50), "spoj", {"delka_sroubu_mm": 50, "presah_mm": -5.8}), ["std M12x", "answerin delka"])

    # J2 the seeded unit: the good twin is clean for our checks, the faults are really in the faulty one
    for good in (True, False):
        d = os.path.join(TMP, f"unit{good}")
        I.make("vstup_oprava", d, good)
        m = G.M(d, "vstup")
        got = {c: G.check(m, c) for c in ("collisions 0", "floating 0", "std 471 2", "cyl DOMEK in 9 4", "cylrange REMENICE in 17.9 18.1 1",
                                           "stddist 6204 85 0.1", "coaxial 6204 HRIDEL")}
        want = {"collisions 0": True, "stddist 6204 85 0.1": True, "coaxial 6204 HRIDEL": True, "std 471 2": good, "cyl DOMEK in 9 4": good,
                "cylrange REMENICE in 17.9 18.1 1": good}
        for c, w in want.items():
            if got[c]["ok"] != w:
                bad.append(f"unit good={good}: {c} -> {got[c]}, expected {w}")

    if os.path.exists(os.path.join(TMP, "unitFalse", "vstup.build.json")):
        bad.append("the input of J2 carries the build record that leads to its answers")

    if bad:
        print("FAIL\n  " + "\n  ".join(bad))
        return 1
    print(f"OK {len(tasks.T)} tasks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
