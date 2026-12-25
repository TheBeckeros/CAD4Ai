"""Reference solutions of the organic briefs K1 to K3 pass their conditions, and broken ones fail: the briefs can be met with
cadtools.subd and the grader sees what matters. Run: python tests/test_designer_organic.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
TMP = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = os.path.join(TMP, "home")
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "benchmark", "designer")]


def main():
    import cadquery as cq
    from cadtools import native
    from cadtools import subd as S
    import grade as G
    bad = []

    def grade(tid, part, model, shape, ans=None):
        d = tempfile.mkdtemp(dir=TMP)
        a = cq.Assembly(name=model)
        a.add(shape, name=part)
        native.save(a, os.path.join(d, model + ".cad4ai"))
        open(os.path.join(d, "nahled.png"), "wb").close()
        if ans:
            with open(os.path.join(d, "vysledky.json"), "w", encoding="utf-8") as f:
                json.dump(ans, f)
        r = G.grade(tid, d)
        return {x["cond"].split()[0] + " " + " ".join(x["cond"].split()[1:3]): (x["ok"], x["got"]) for x in r["must"] + r["should"]}

    def passes(tid, got):
        bad.extend(f"{tid}: {k} -> {v[1]}" for k, v in got.items() if not v[0])

    # K1: a turned body, the handle melted on, hollowed with an even wall
    c = S.revolve([(28, 0), (38, 0), (41, 25), (41, 60), (41, 95), (41, 125)], n=12)
    core = c.copy()
    c.handle(c.face((41, 0, 78), "+x"), c.face((41, 0, 26), "+x"), [(68, 0, 84), (78, 0, 55), (66, 0, 24)], size=(11, 15), inset=.6)
    mug = c.shell(4.2, core=core, open_z=93).solid
    passes("K1", grade("K1", "HRNEK", "hrnek", mug))
    g = grade("K1", "HRNEK", "hrnek", mug.cut(cq.Workplane("XZ").center(0, 40).circle(3).extrude(80).val()))
    if g["loops HRNEK 1"][0] or g["capacity HRNEK 330"][0] is False and g["capacity HRNEK 330"][1] > 370:
        bad.append(f"K1: a hole in the wall was not noticed: {g}")

    # K2: exact bore and seat in a soft shape along X
    h = S.tube([((0, 0, 0), 13), ((3, 0, 0), 14), ((14, 0, 0), 16), ((30, 0, 0), 14.5), ((62, 0, 0), 18.5), ((92, 0, 0), 19), ((108, 0, 0), 15.5),
                ((112, 0, 0), 9)], n=8).solid().solid
    x0 = h.BoundingBox().xmin
    yz = lambda d, a, b: cq.Workplane("YZ", origin=(a, 0, 0)).circle(d / 2).extrude(b - a)  # noqa: E731
    grip = cq.Workplane(obj=h).union(yz(20, x0 - 10, x0 + 4)).cut(yz(8, x0 - 10, x0 + 50))
    ring = yz(60, x0 - 10, x0 + 2).cut(yz(20, x0 - 10, x0 + 2))
    passes("K2", grade("K2", "RUKOJET", "rukojet", grip.cut(ring).val()))

    # K3: one net of struts from four screws to the eye
    import itertools
    n = {"k": (62, 0, 0), "eye": (100, 0, 0)}
    s = [("k", "eye")]
    for i, (y, z) in enumerate(itertools.product((-30, 30), (-40, 40))):
        n[f"f{i}"], n[f"m{i}"] = (3, y * .93, z * .93), (26, y * .72, z * .72)
        s += [(f"f{i}", f"m{i}"), (f"m{i}", "k")]
    r = {k: 4.5 for k in n} | {"k": 7.5, "eye": 7}
    b = cq.Workplane(obj=S.skin(n, s, r).solid(levels=2).solid)
    for y, z in itertools.product((-30, 30), (-40, 40)):
        b = b.union(cq.Workplane("YZ", origin=(0, y, z)).circle(9).extrude(5))
    b = b.union(cq.Workplane("XZ", origin=(120, 15, 0)).circle(18).extrude(30)).cut(cq.Workplane("XZ", origin=(120, 30, 0)).circle(12.7).extrude(60))
    for y, z in itertools.product((-30, 30), (-40, 40)):
        b = b.cut(cq.Workplane("YZ", origin=(-1, y, z)).circle(3.3).extrude(6)).cut(cq.Workplane("YZ", origin=(5, y, z)).circle(7).extrude(60))
    b = b.val()
    b = b.Solids()[0] if len(b.Solids()) == 1 else b
    passes("K3", grade("K3", "KONZOLA", "konzola_tisk", b, {"napeti_mpa": 6.0, "hmotnost_g": round(b.Volume() * 1.01 / 1000, 1)}))
    box = cq.Workplane("XY").box(40, 40, 40).val()
    if G.sharp_share(box.wrapped, 8) < 0.99 or G.genus(box.wrapped) != 0:
        bad.append("a box has only sharp edges and no hole")

    if bad:
        print("FAIL\n  " + "\n  ".join(bad))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
