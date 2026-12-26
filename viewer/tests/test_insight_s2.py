"""cadtools.insight stage 2 check families: overlaps (duplicate / inside), open ends of lines, pattern exceptions,
almost flush, balance, side-only contacts, empty holes, waivers. Run: python tests/test_insight_s2.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import cadquery as cq  # noqa: E402
from cadtools.insight import inspector  # noqa: E402
from test_insight_s1 import box, kinds, mk, zbox  # noqa: E402


def main(tmp):
    G = [("GROUND", zbox(1000, 400, 0, 10))]

    def run(name, items, **k):
        return inspector.run(mk(tmp, name, G + items, **k), level=1)

    # duplicate and inside (machine: a bracket twice; furniture: a dowel inside a panel)
    r = run("dup", [("BR_A", zbox(40, 40, 10, 50)), ("BR_B", zbox(40, 40, 10, 50))])
    assert "duplicate" in kinds(r), r["findings"]
    r = run("ins", [("PANEL", zbox(300, 18, 10, 400)), ("BLOCK", zbox(30, 10, 100, 130))])
    assert "inside" in kinds(r), r["findings"]
    assert not {"duplicate", "inside"} & set(kinds(run("dup_ok", [("BR_A", zbox(40, 40, 10, 50)), ("BR_B", zbox(40, 40, 10, 50, 100))])))
    print("overlaps ok")

    # a pipe line that ends in the air (building: water pipe 1 mm short of the manifold; machine: shaft line)
    def pipe(good):
        it = [("POST", zbox(20, 20, 10, 300, -300)), ("MANIFOLD", zbox(40, 40, 10, 300, 300))]
        it.append(("PIPE_1", box(300, 16, 16, (-140, 0, 200))))           # touches POST
        it.append(("PIPE_2", box(270 if good else 269, 16, 16, (145 if good else 144.5, 0, 200))))   # manifold face x 280
        return it
    r = run("pipe_bad", pipe(False))
    assert "open_end" in kinds(r) and any("1.0 mm" in x["fix"] for x in r["findings"] if x["kind"] == "open_end"), r["findings"]
    assert "open_end" not in kinds(run("pipe_good", pipe(True)))
    print("open ends ok")

    # pattern exception: 6 posts, 5 sit on a foot plate, 1 stands on the ground directly
    def posts(good):
        it = []
        for k in range(6):
            x = -400 + 160 * k
            if good or k != 3:
                it.append((f"FOOT_{k}", zbox(30, 30, 10, 15, x)))
                it.append((f"POST_{k}", zbox(10, 10, 15, 200, x)))
            else:
                it.append((f"POST_{k}", zbox(10, 10, 10, 195, x)))
        return it
    r = run("pat_bad", posts(False))
    pe = [x for x in r["findings"] if x["kind"] == "pattern_exception"]
    assert pe and pe[0]["parts"] == ["POST_3"], r["findings"]
    assert "pattern_exception" not in kinds(run("pat_good", posts(True)))
    print("patterns ok")

    # almost flush: a top board 2 mm short of its side
    r = run("flush", [("SIDE", zbox(18, 300, 10, 500, 0)), ("SIDE2", zbox(18, 300, 10, 500, 384)),
                      ("TOP", box(400, 300, 18, (193, 0, 509)))])   # top starts 2 mm inside the outer face of SIDE
    assert "almost_flush" in kinds(r), r["findings"]
    print("flush ok")

    # balance: a tall column on a small foot, its arm far out
    r = run("tip", [("FOOT", zbox(40, 40, 10, 20)), ("COL", zbox(20, 20, 20, 500)), ("ARM", box(600, 40, 40, (310, 0, 520)))])
    assert "tips_over" in kinds(r), r["findings"]
    assert "tips_over" not in kinds(run("tip_ok", [("FOOT", zbox(700, 300, 10, 20, 300)), ("COL", zbox(20, 20, 20, 500)),
                                                   ("ARM", box(600, 40, 40, (310, 0, 520)))]))
    print("balance ok")

    # empty hole: a plate with a hole and nothing through it; the same plate with a pipe through it
    def holed(good):
        p = zbox(200, 5, 10, 210).faces("<Y").workplane(centerOption="CenterOfBoundBox").hole(30)
        it = [("PLATE", p)]
        if good:
            it.append(("PIPE", cq.Workplane("XZ").circle(10).extrude(-200).translate((0, -100, 110))))
        return it
    assert "empty_hole" in kinds(run("hole_bad", holed(False)))
    assert "empty_hole" not in kinds(run("hole_good", holed(True)))
    # the holes of a standard part are its maker's (circlip), an oil hole says so (self-enhance 97); another part's word does not count
    assert "empty_hole" not in kinds(run("hole_std", holed(False), parts={"PLATE": {"standard": "DIN 472 62"}}))
    assert "empty_hole" not in kinds(run("hole_oil", holed(False), parts={"PLATE": {"holes": "oil"}}))
    assert "empty_hole" in kinds(run("hole_other", holed(False), parts={"GROUND": {"holes": "oil"}}))
    print("empty holes ok")

    # waiver: accept the island of a loose block, it disappears; move the block, it comes back
    m = mk(tmp, "w", G + [("LOOSE", zbox(20, 20, 40, 60))])
    res = inspector.inspect_model(m, level=1)
    fid = next(x["id"] for x in res["findings"] if x["kind"] == "island")
    assert inspector.waive(m, fid, "drawn floating on purpose")["ok"]
    r = inspector.run(m, level=1)
    assert "island" not in kinds(r) and r["waived"] == 1, r
    m = mk(tmp, "w", G + [("LOOSE", zbox(20, 20, 50, 70))])
    r = inspector.run(m, level=1)
    assert "island" in kinds(r) and "waiver existed" in r["findings"][0]["why"], r["findings"]
    print("waivers ok")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        main(t)
    print("OK")
