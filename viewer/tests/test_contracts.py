"""Part contracts (docs/design/2026-12-11-part-contracts.md): the check layer catches its fault classes and stays quiet
on the correct twins; layout / even / check_pieces; the path router; the mutation test.
Run: python tests/test_contracts.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "..", "benchmark", "faults"))
import cadquery as cq  # noqa: E402

from cadtools import native  # noqa: E402
from cadtools.layout import check_pieces, even, layout  # noqa: E402
from cadtools.routing import Router  # noqa: E402


def save(tmp, name, built):
    items, parts = built[0], built[1]
    top = built[3] if len(built) > 3 else {}
    a = cq.Assembly(name="m")
    for n, w in items:
        a.add(w, name=n)
    folder = native.save(a, os.path.join(tmp, name + ".cad4ai"))
    with open(os.path.join(tmp, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump({**top, "parts": parts}, f)
    if any("motion" in v for v in parts.values()):
        from cadtools import motion
        motion.generate(folder, force=True)
    return folder


def kinds(folder, kind, part):
    from cadtools.insight import inspector
    r = inspector.run(folder, level=1)
    return [x for x in r["findings"] if x["kind"] == kind and any(part in p for p in x["parts"])], r


def test_layout():
    p = layout(1012, 100)
    assert p.report["below_min"] == [] and p.report["smallest"] >= 50 and abs(p[-1][1] - 1012) < 1e-6, p.report
    assert all(abs((b - a) - 100) < 1e-6 for a, b in p[1:-1])
    p = layout(2400, 600, anchors=[900], joint=3)
    assert any(abs(a - 903) < 1e-6 for a, _ in p), p          # a joint falls on the anchor
    xs = even(1100, 40, max_gap=110)
    assert max(b - a - 40 for a, b in zip(xs, xs[1:])) <= 110 and xs[0] == 20 and abs(xs[-1] - 1080) < 1e-6
    strip = cq.Workplane().box(200, 100, 5).cut(cq.Workplane().box(210, 20, 7).translate((0, -38, 0)))
    assert check_pieces(strip, expect=1, min_size=3), "a 2 mm strip and two solids must be reported"
    assert check_pieces(cq.Workplane().box(10, 10, 10), expect=1, min_size=3) == []


def test_router():
    r = Router(grid=10, bounds=(-500, -600, 0, 600, 600, 700))
    r.obstacle("BLOCK", (-100, -100, 0, 100, 100, 200))
    r.obstacle("WALL", (200, -500, 0, 220, 500, 600))
    r.passable("WALL")
    a = r.add("PIPE_1", (-300, 0, 50), (400, 0, 50), d=20, medium="water", clearance=10, bend_r=40)
    b = r.add("CABLE_1", (-300, 0, 80), (400, 0, 80), d=8, medium="power", clearance=5)
    r.solve()
    assert not r.report()["failed"], r.report()
    sa, sb = a.solid().val(), b.solid().val()
    assert sa.isValid() and sb.isValid()
    blk = cq.Workplane().box(200, 200, 200).translate((0, 0, 100)).val()
    assert sa.distance(blk) >= 10 - 1e-3 and sb.distance(blk) >= 5 - 1e-3   # clearances kept
    assert sa.distance(sb) >= 10 - 1e-3                                     # space reserved for the first route
    assert a.cutters.get("WALL") and r.parts_json()["PIPE_1"]["through"] == ["WALL"]
    walled = Router(grid=10, bounds=(-200, -200, 0, 200, 200, 200))
    walled.keep_out("BOX", (-200, -200, 0, 200, 200, 200))
    c = walled.add("X", (-150, 0, 100), (150, 0, 100), d=8)
    walled.solve()
    assert not c.ok and "blocked" in c.error or "no path" in c.error, c.error


def test_classes(tmp):
    import cases_contracts as K
    for name, build, kind, part in [("t1", K._brackets, "unfastened", "BRACKET_B"),
                                    ("t3", K._pipe, "path_through_rigid", "CABLE_1"),
                                    ("t4", K._cover_pass, "shared_passage", "COVER"),
                                    ("t5", K._row("TILE", 300, 1210, lambda w, cx: K.zb(w, 300, 0, 10, cx)), "sliver",
                                     "TILE"),
                                    ("t6", K._panel(2.0), "accidental_gap", "PANEL"),
                                    ("t7", K._motor, "missing_connection", "MOTOR"),
                                    ("t9", K._hood, "rule_broken", "HOB")]:
        bad, _ = kinds(save(tmp, name + "_bad", build(False)), kind, part)
        good, r = kinds(save(tmp, name + "_good", build(True)), kind, part)
        assert bad, f"{name}: {kind} on {part} not reported"
        assert not good, f"{name}: control flagged: {good}"
        assert "samples" in r


def test_contract_describe_and_mutate(tmp):
    import cases_contracts as K
    from cadtools.insight import contract, mutate
    m = save(tmp, "panel", K._panel(2.0)(True))
    d = contract.describe(m)
    assert d["with_faults"] == 0, d
    roles = {x["part"]: x["contract"].get("role") for x in d["contracts"]}
    assert roles["SCREW_0"] == "fastener", roles
    r = mutate.run(m, classes=("T6", "T1"), per=1)
    assert r["mutations"] >= 1 and r["caught"] == r["mutations"], r


def test_spawn_safe(tmp):
    """A helper script without a __main__ guard must get serial work, never a hung process pool (self-enhance 73)."""
    import subprocess
    p = os.path.join(tmp, "noguard.py")
    with open(p, "w", encoding="utf-8") as f:
        f.write(f"import sys\nsys.path.insert(0, {ROOT!r})\nfrom cadtools import core\n"
                "print('SAFE', core.spawn_safe())\nwith core.pool(2) as ex:\n    print(sum(ex.map(abs, [-1, -2])))\n")
    r = subprocess.run([sys.executable, p], capture_output=True, text=True, timeout=120)
    assert "SAFE False" in r.stdout and "3" in r.stdout and "guard" in r.stderr, (r.stdout, r.stderr)


def main(tmp):
    os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")
    test_spawn_safe(tmp)
    test_layout()
    test_router()
    test_classes(tmp)
    test_contract_describe_and_mutate(tmp)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        main(t)
    print("OK")
