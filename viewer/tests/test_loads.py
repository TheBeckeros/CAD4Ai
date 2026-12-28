"""loads: the listed loads through contacts, screws and parts, against what a hand calculation gives. Run: python tests/test_loads.py"""
import json
import math
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
import numpy as np  # noqa: E402
from cadtools import core, fem, loads, native  # noqa: E402
from cadtools.parts import cut, place  # noqa: E402

cyl = lambda d, a, b: cq.Workplane("YZ", origin=(a, 0, 0)).circle(d / 2).extrude(b - a)  # noqa: E731


def model(name, parts, info, spec, motion=None):
    d, a = tempfile.mkdtemp(), cq.Assembly(name=name)
    for n, w in parts.items():
        a.add(w, name=n)
    p = native.save(a, os.path.join(d, name + ".cad4ai"))
    for ext, data in ((".parts.json", {"parts": info}), (".loads.json", spec), (".motion.json", motion and {"joints": motion})):
        if data:
            with open(os.path.join(d, name + ext), "w", encoding="utf-8") as f:
                json.dump(data, f)
    return p


def near(got, want, tol, what):
    assert abs(got - want) <= tol * abs(want), f"{what}: {got:.4g}, by hand {want:.4g}"


def test_one_part():
    steel = (210000, 0.3, 235)
    # 1000 N in the middle of a 10 x 10 bar on supports 180 mm apart: M = F l / 4, W = 10^3 / 6
    s = cq.Workplane().box(200, 10, 10)
    P = [[x, y, -5] for x in (-90, 90) for y in (-3, 0, 3)] + [[x, y, 5] for y in (-3, 0, 3) for x in (-1, 1)]
    F = [[0, 0, 500 / 3]] * 6 + [[0, 0, -1000 / 6]] * 6
    near(fem.free_body(s.val().wrapped, steel, P, F)["peak"], 270, 0.07, "bar in bending")
    # the same bar lying askew: the steps of the grid must not double it
    loc = cq.Location((5, 6, 7), (1, 1, 0.3), 37)
    tr = loc.wrapped.Transformation()
    A = np.array([[tr.Value(r, c) for c in (1, 2, 3, 4)] for r in (1, 2, 3)])
    P2, F2 = np.array(P) @ A[:, :3].T + A[:, 3], np.array(F) @ A[:, :3].T
    r = fem.free_body(s.val().moved(loc).wrapped, steel, P2, F2)
    near(r["peak"], 270, 0.07, "tilted bar")
    assert np.abs(np.array(r["at"]) @ A[:, :3] - A[:, 3] @ A[:, :3])[0] < 12, r       # its place is told in the model, near the middle
    # a strut 10 x 10 x 500 between two hinges: Euler pi^2 E I / l^2 = 6908 N; pulled it does not buckle, a short one neither
    ends = [[s * 250, y, z] for s in (-1, 1) for y in (-3, 3) for z in (-3, 3)]
    for l, f, want in ((500, 1000, 6.908), (500, -1000, None), (50, 1000, None)):
        r = fem.free_body(cq.Workplane().box(l, 10, 10).val().wrapped, steel, np.array(ends) * [l / 500, 1, 1], [[s * -f / 4, 0, 0] for s in (-1, 1) for _ in range(4)])
        assert (r["buckles"] is None) == (want is None), (l, f, r)
        if want:
            near(r["buckles"], want, 0.03, "strut")
    two = cq.Workplane().box(10, 10, 10).union(cq.Workplane().box(10, 10, 10).translate((50, 0, 0)))
    assert "pieces" in fem.free_body(two.val().wrapped, steel, P, F)["not"]


def bracket():
    block, arm, parts = cq.Workplane().box(60, 60, 40).translate((-30, 0, -20)), cq.Workplane().box(180, 40, 8).translate((30, 0, 4)), {}
    for k, x in enumerate((-45, -15), 1):
        arm = arm.cut(cq.Workplane().circle(4.5).extrude(8).translate((x, 0, 0)))
        block = block.cut(cq.Workplane().circle(3.4).extrude(-25).translate((x, 0, 0)))
        parts[f"SCR_{k}"] = place("ISO 4762 M8x25", at=(x, 0, 8))
    return {"BLOCK": block, "ARM": arm, **parts}


INFO = {"SCR_": {"type": "fastener", "standard": "ISO 4762 M8x25"}, "BLOCK": {"material": "S235"}, "ARM": {"material": "S235"}}


def test_bracket():
    spec = {"hold": ["BLOCK zmin"], "gravity": False, "loads": [{"name": "weight", "on": "ARM", "at": "xmax", "N": [0, 0, -500]},
                                                                {"name": "tiny", "kind": "mishap", "on": "ARM", "at": "xmax", "N": [0, 0, -50]}]}
    m = model("bracket", bracket(), INFO, spec)
    r = loads.check(m)
    p = {x["part"]: x for x in r["loads"][0]["parts"]}
    # the arm tilts over the edge of the block: 500 N x 120 mm = pull of the screws x their distance from the edge
    near(p["SCR_1"]["axial_N"] * 45 + p["SCR_2"]["axial_N"] * 15, 60000, 0.12, "moment held by the screws")
    # at the hole nearest to the load: 60 Nm on the net section (40 - 9) x 8, more at the edge of the hole
    net = 60000 / ((40 - 9) * 64 / 6)
    assert net < p["ARM"]["MPa"] < 2 * net, p["ARM"]
    assert not r["loads"][0]["ok"] and r["loads"][1]["ok"] and r["weakest"]["part"] == "ARM" and r["weakest"]["load"] == "weight"
    t = loads.text(r)
    assert "x the thickness" in t[0] and any("2x 22 Nm (class 8.8 assumed)" in x for x in t), t        # M8: T = 0.2 x 0.6 x 640 x 36.6 x 8
    assert "TOO WEAK" in t[0] and "ARM" in t[0] and any("estimated pass" in x for x in t) and "left out" in t[-1], t
    f = open(loads.page(m, os.path.join(tempfile.mkdtemp(), "l.html")), encoding="utf-8").read()
    assert f.count("data:image/png") == 2 and "too weak" in f and "estimated pass" in f and "http" not in f
    f = open(loads.page(m, os.path.join(tempfile.mkdtemp(), "c.html"), "cs"), encoding="utf-8").read()
    assert "příliš slabé" in f and "odhadem vyhoví" in f and "too weak" not in f and "ARM povolí nejdřív" in f
    near(p["ARM"]["MPa"] / {x["part"]: x for x in r["loads"][1]["parts"]}["ARM"]["MPa"], 10, 0.15, "a tenth of the load")
    # without its screws nothing carries the arm; glued it does
    two = {k: v for k, v in bracket().items() if k in ("BLOCK", "ARM")}
    r = loads.check(model("loose", two, INFO, spec))
    assert "ARM" in r["loads"][0]["free"] and "NOTHING CARRIES IT" in loads.text(r)[0]
    r = loads.check(model("glued", two, INFO, {**spec, "joined": ["ARM + BLOCK"]}))
    assert not r["loads"][0]["free"] and r["loads"][0]["parts"], r
    r = loads.check(model("odd", two, {"ARM": {"material": "Inconel 718"}, "BLOCK": {"material": "S235"}}, {**spec, "joined": ["ARM + BLOCK"]}))
    assert "Inconel" in r["not_judged"]["ARM"]               # no strength data: said, never counted as steel
    r = loads.check(model("wood", two, {"ARM": {"material": "C24"}, "BLOCK": {"material": "S235"}}, {**spec, "joined": ["ARM + BLOCK"]}))
    assert "ARM" not in r["not_judged"] and r["weakest"]["part"] == "ARM" and r["weakest"]["allow_MPa"] == 24 and "along its grain" in "\n".join(loads.text(r))
    r = loads.check(model("wood2", two, {"ARM": {"material": "C24"}, "BLOCK": {"material": "S235"}}, {**spec, "joined": ["ARM + BLOCK"], "yield": {"ARM": 12}}))
    assert r["weakest"]["part"] == "ARM" and r["weakest"]["allow_MPa"] == 12


def test_key_takes_over():
    """40 Nm between shaft and hub: friction gives way, the key carries it; without a key nothing does."""
    code, at = "DIN 6885 A 8x7x40", dict(at=(0, 0, 14 - 4), up=(0, 0, 1))
    shaft, hub = cyl(28, -60, 60), cyl(70, -25, 25).cut(cyl(28, -30, 30))
    info = {"SHAFT": {"material": "C45"}, "HUB": {"material": "C45"}, "KEY": {"material": "C45"}}
    spec = {"hold": ["SHAFT xmin"], "gravity": False, "loads": [{"name": "torque", "on": "HUB", "at": "xmax", "Nm": [40, 0, 0]}]}
    keyed = {"SHAFT": cut(shaft, code, "shaft", **at), "HUB": cut(hub, code, "hub", **at), "KEY": place(code, **at)}
    r = loads.check(model("keyed", keyed, info, spec))
    x = r["loads"][0]
    assert not x["free"] and {p["part"] for p in x["parts"]} >= {"KEY", "SHAFT"}, (x, loads.text(r))
    r = loads.check(model("bare", {"SHAFT": shaft, "HUB": hub}, info, spec))
    x = r["loads"][0]
    assert "HUB" in x["free"] and x["slips"][0]["has_N"] < x["slips"][0]["need_N"], x


def test_printed():
    """A printed arm: sparse inside it is weaker than solid, standing on its end it tears between the layers."""
    steel = (2100, 0.38, 45)
    s = cq.Workplane().box(80, 12, 12).val().wrapped
    P = [[x, y, -6] for x in (-36, 36) for y in (-4, 0, 4)] + [[x, y, 6] for y in (-4, 0, 4) for x in (-1, 1)]
    F = [[0, 0, 50 / 3]] * 6 + [[0, 0, -100 / 6]] * 6
    go = lambda **k: fem.free_body(s, steel, P, F, printed={"shell": 0.9, "core": 0.058, "up": [0, 0, 1], "layer": 0.6, **k})  # noqa: E731
    solid = fem.free_body(s, steel, P, F)["peak"]
    near(go(core=1.0)["peak"], solid, 0.02, "printed solid, lying")
    sparse = go()
    assert 1.4 * solid < sparse["peak"] < 6 * solid and not sparse["between_layers"], (solid, sparse)
    stand = go(core=1.0, up=[1, 0, 0])
    assert stand["between_layers"]
    near(stand["peak"], solid / 0.6, 0.06, "standing: across the layers")
    assert go(shell=2.7)["peak"] < sparse["peak"]
    info = {"process": "FDM print", "print": {"walls": 4, "infill": 50}}
    assert loads.printing(info, "PETG")["shell"] == 1.8 and loads.printing({}, "PETG")["said"] is False
    assert loads.printing({}, "S235") is None and loads.printing({"process": "SLS print"}, "PA12") is None


def test_fall():
    """A steel bar falls on its end: the force of a spring that takes up m g h; twice the height is 1.41 times the force."""
    bar = cq.Workplane().box(20, 20, 300)
    rows = [{"name": f"{h} m", "on": "BAR", "at": "zmin", "drop_m": h} for h in (0.5, 1.0)]
    r = loads.check(model("bar", {"BAR": bar}, {"BAR": {"material": "S235"}}, {"loads": rows}))
    a, b = (x["drop"]["N"] for x in r["loads"])
    near(b / a, math.sqrt(2), 0.01, "twice the height")
    m, c = 0.02 * 0.02 * 0.3 * 7850, 300 / (3 * 210000 * 400)          # struck at one end and stopped by its own mass: c = l / 3EA
    near(a, math.sqrt(2 * m * 9.81 * 500 / c), 0.1, "force of the fall")
    assert "from 0.5 m" in " ".join(loads.text(r)) and "upper estimate" in loads.text(r)[-1]
    p = r["loads"][1]["parts"][0]                          # steel gives before it breaks: sqrt(2 x 10 - 1) of the elastic stress
    near(p["factor"], p["allow_MPa"] * math.sqrt(19) / p["MPa"], 0.02, "a blow taken up by yielding")
    assert loads.toughness("PETG", True) == 1 and loads.toughness("PMMA") == 1 and 1.9 < loads.toughness("PETG") < 2.1
    # a case of two halves glued together, landing on its lower one: the upper mass goes through the joint, nothing flies away
    two = {"LOW": cq.Workplane().box(60, 60, 20), "TOP": cq.Workplane().box(60, 60, 20).translate((0, 0, 20))}
    spec = {"joined": ["LOW + TOP"], "loads": [{"name": "corner", "on": "LOW", "at": [30, 30, -10], "drop_m": 1, "kind": "MISHAP"}]}
    x = loads.check(model("two", two, {n: {"material": "PETG", "process": "SLS print"} for n in two}, spec))["loads"][0]
    assert not x["free"] and {p["part"] for p in x["parts"]} == {"LOW", "TOP"} and x["drop"]["N"] > 100, x


def test_fall_of_a_loose_lid():
    """A lid on thin legs does not make the fall of the box under it soft: the box lands as hard as without the lid."""
    box = cq.Workplane().box(80, 40, 30)
    lid = cq.Workplane().box(80, 40, 3).translate((0, 0, 40))
    for x in (-35, 35):
        lid = lid.union(cq.Workplane().box(2, 10, 24).translate((x, 0, 27)))
    fall = {"loads": [{"name": "end", "on": "BOX", "at": "xmin", "drop_m": 1.0}]}
    info = {n: {"material": "PETG", "process": "SLS print"} for n in ("BOX", "LID")}
    a = loads.check(model("lidded", {"BOX": box, "LID": lid}, info, {**fall, "joined": ["BOX + LID"]}))["loads"][0]
    b = loads.check(model("bare_box", {"BOX": box}, info, fall))["loads"][0]
    near(a["drop"]["N"], b["drop"]["N"], 0.02, "the box with and without its lid")
    assert [p["part"] for p in a["parts"]].count("BOX") == 1 and a["parts"][0]["part"] == "LID"       # and the legs of the lid are what breaks


def test_rubber():
    """A rubber pad beside a steel post under one plate: the post carries, the pad is not judged as if it were steel."""
    parts = {"BASE": cq.Workplane().box(100, 40, 10), "POST": cq.Workplane().box(10, 40, 20).translate((-30, 0, 15)), "PAD": cq.Workplane().box(10, 40, 20).translate((30, 0, 15)),
             "PLATE": cq.Workplane().box(100, 40, 10).translate((0, 0, 30))}
    info = {**{n: {"material": "S235"} for n in ("BASE", "POST", "PLATE")}, "PAD": {"material": "NBR"}}
    m = model("pad", parts, info, {"hold": ["BASE zmin"], "joined": ["BASE + POST", "POST + PLATE"], "loads": [{"name": "press", "on": "PLATE", "at": [-30, 0, 35], "spread": 15, "N": [0, 0, -1000]}]})
    r = loads.check(m)
    assert "rubber" in r["not_judged"]["PAD"] and not r["loads"][0]["free"]
    near({p["part"]: p for p in r["loads"][0]["parts"]}["POST"]["MPa"], 1000 / 400, 0.5, "all of it through the post")
    assert loads.printing({}, "PC/ABS") is None and loads.printing({}, "ABS")["shell"] > 0          # a moulded blend is no print


def test_joint_turns():
    """A lever on a pin turns under a force unless its joint is held."""
    pin, lever = cyl(10, -20, 20), cq.Workplane().box(10, 100, 20).translate((0, 40, 0)).cut(cyl(10, -10, 10))
    base = cq.Workplane().box(10, 40, 40).translate((-15, 0, 0)).cut(cyl(10, -30, 0)).union(cq.Workplane().box(10, 40, 40).translate((15, 0, 0)).cut(cyl(10, 0, 30)))
    joint = [{"name": "LEVER", "type": "revolute", "parts": ["LEVER"], "origin": [0, 0, 0], "axis": [1, 0, 0], "min": -30, "max": 30}]
    load = {"name": "pull", "on": "LEVER", "at": "ymax", "N": [0, 0, -100]}
    spec = {"hold": ["BASE zmin"], "joined": ["PIN + BASE"], "loads": [load, {**load, "name": "held", "locked": ["LEVER"]}]}
    r = loads.check(model("lever", {"PIN": pin, "LEVER": lever, "BASE": base}, {n: {"material": "S235"} for n in ("PIN", "LEVER", "BASE")}, spec, joint))
    assert r["loads"][0]["free"] == ["LEVER"] and not r["loads"][1]["free"], [x["free"] for x in r["loads"]]


def test_heel():
    """An arm on a pin rests with its heel on the wall plate: lever law, and the contacts settle, locked or not."""
    wall = cq.Workplane().box(60, 10, 200).translate((0, 5, 0)).union(cq.Workplane().box(5, 40, 40).translate((7.7, -20, 30))).union(cq.Workplane().box(5, 40, 40).translate((-7.7, -20, 30)))
    hole = cq.Workplane("YZ", origin=(-40, -25, 30)).circle(5).extrude(80)
    arm = cq.Workplane("YZ", origin=(-5, 0, 0)).polyline([(-0.05, 45), (-0.05, -45), (-15, -45), (-300, 25), (-300, 45)]).close().extrude(10).cut(hole)
    parts = {"WALL": wall.cut(hole), "ARM": arm, "PIN": cq.Workplane("YZ", origin=(-12, -25, 30)).circle(5).extrude(24)}
    joint = [{"name": "ARM", "type": "revolute", "parts": ["ARM"], "origin": [0, -25, 30], "axis": [1, 0, 0], "min": 0, "max": 90}]
    load = {"name": "shelf", "on": "ARM", "at": "ymin", "N": [0, 0, -500]}
    spec = {"hold": ["WALL ymax"], "gravity": False, "loads": [load, {**load, "name": "locked", "locked": ["ARM"]}]}
    m = model("heel", parts, {n: {"material": "S235"} for n in parts}, spec, joint)
    r = loads.check(m)
    assert not any(x["free"] or x.get("unsettled") for x in r["loads"]), loads.text(r)
    fr = loads.frame(m, loads.read(m))
    s = fr.solve({**load, "spread": 8})
    k = [i for i, p in enumerate(fr.pairs) if {p["a"], p["b"]} == {"ARM", "WALL"}][0]
    on = (fr.pair == k) & (np.abs(fr.p[:, 1]) < 1)                     # the heel on the wall: 500 N x 275 mm = push x its depth under the pin
    push = np.abs(s["X"][on][:, 1])
    near(float(push @ (30 - fr.p[on][:, 2])), 500 * 275, 0.05, "moment of the heel about the pin")


def test_draft():
    """A first list by what the model is; it reads back, runs, and says that it is a guess."""
    small = {"CASE": cq.Workplane().box(150, 50, 25), "KNOB": cq.Workplane().circle(8).extrude(12).translate((50, 0, 12.5))}
    joint = [{"name": "KNOB", "type": "revolute", "parts": ["KNOB"], "origin": [50, 0, 12.5], "axis": [0, 0, 1], "min": 0, "max": 270}]
    m = model("small", small, {n: {"material": "PETG"} for n in small}, None, joint)
    d = loads.draft(m)
    rows = {r["name"]: r for r in d["spec"]["loads"]}
    assert rows["falls from the hand on its end"]["at"] == "xmin" and rows["falls flat"]["drop_m"] == 1 and "KNOB forced past its end" in rows and "KNOB pulled hard" in rows, rows
    assert len(loads.read(m)["loads"]) == len(rows) and "held in the hand" in d["text"][0]
    try:
        loads.draft(m)
    except ValueError as e:
        assert "already" in str(e)                            # what somebody corrected is never written over
    else:
        raise AssertionError("written over")
    r = loads.check(m)
    assert r["guessed"] == len(rows) and any("guesses" in x for x in loads.text(r, 99))
    arm = {"HUB": cq.Workplane().box(30, 30, 30), "WHEEL": cq.Workplane().circle(150).extrude(10).translate((0, 0, 20))}       # round: a corner of its box is in the air
    joint = [{"name": "WHEEL", "type": "revolute", "parts": ["WHEEL"], "origin": [0, 0, 0], "axis": [0, 0, 1], "min": 0, "max": 90}]
    w = model("wheel", arm, {n: {"material": "S235"} for n in arm}, None, joint)
    at = next(r for r in loads.draft(w)["spec"]["loads"] if "forced" in r["name"])["at"]
    assert abs(math.hypot(at[0], at[1]) - 150) < 1, at
    post = {"FOOT": cq.Workplane().box(100, 100, 20), "POST": cq.Workplane().box(60, 60, 500).translate((0, 0, 260))}
    p = model("post", post, {n: {"material": "S235"} for n in post}, {"joined": ["FOOT + POST"], "loads": [{"name": "lean", "on": "POST", "at": "zmax", "N": [300, 0, 0]}]})
    t = loads.text(loads.check(p), 99)
    assert "tips over or slides" in t[0] and "NOTHING CARRIES" not in t[0], t                      # it only stands there
    big = {"FRAME": cq.Workplane().box(600, 400, 700).cut(cq.Workplane().box(540, 340, 700))}
    names = [r["name"] for r in loads.draft(model("big", big, {"FRAME": {"material": "S235"}}, None), write=False)["spec"]["loads"]]
    assert names == ["somebody leans on the top edge", "somebody sits or steps on it"], names


def test_pin():
    """A lug on a pin between two cheeks: the pin bends over the gaps, M = F / 2 (t1 / 2 + gap + t2 / 4)."""
    plate = lambda y, t, z0, z1: cq.Workplane().box(30, t, z1 - z0, centered=(True, False, False)).translate((0, y, z0)).cut(  # noqa: E731
        cq.Workplane("XZ", origin=(0, 40, 0)).circle(3.05).extrude(80))
    parts = {"CHEEK_A": plate(-12, 6, -40, 15), "CHEEK_B": plate(6, 6, -40, 15), "LUG": plate(-4, 8, -15, 60), "PIN_1": place("ISO 2341 B 6x30", at=(0, -12, 0), up=(0, -1, 0))}
    info = {**{n: {"material": "S235"} for n in ("CHEEK_A", "CHEEK_B", "LUG")}, "PIN_1": {"type": "fastener", "standard": "ISO 2341 B 6x30"}}
    r = loads.check(model("lug", parts, info, {"hold": ["CHEEK_A zmin", "CHEEK_B zmin"], "loads": [{"name": "pull", "on": "LUG", "at": "zmax", "N": [0, 0, 2000]}]}))
    p = next(p for p in r["loads"][0]["parts"] if p["part"] == "PIN_1")
    near(p["bend_Nmm"], 1000 * (3 + 2 + 2), 0.12, "bending of the pin")
    near(p["MPa"], 7000 / (math.pi * 6 ** 3 / 32), 0.12, "stress of the pin")
    t = "\n".join(loads.text(r, 99))
    assert "PIN_1" in t and "plates closer together" in t and "maker's data" not in t, t


def test_play_and_joined():
    """A sled 0.4 mm from its stop is not a gap in the design: it leans on it. Two parts said to be joined that do not touch are named."""
    parts = {"BASE": cq.Workplane().box(80, 40, 10).union(cq.Workplane().box(10, 40, 30).translate((35, 0, 10))), "SLED": cq.Workplane().box(30, 30, 15).translate((14.6, 0, 12.5)),
             "FAR": cq.Workplane().box(10, 10, 10).translate((-30, 0, 10))}
    spec = {"hold": ["BASE zmin"], "joined": ["BASE + FAR", "SLED + FAR"], "loads": [{"name": "push", "on": "SLED", "at": "xmin", "N": [300, 0, 0]}]}
    r = loads.check(model("sled", parts, {n: {"material": "S235"} for n in parts}, spec))
    x = r["loads"][0]
    assert not x["free"] and x["leans"][0]["mm"] == 0.4 and "after 0.4 mm" in "\n".join(loads.text(r, 99)), x
    assert r["not_touching"] == ["SLED + FAR"], r["not_touching"]


def test_file():
    m = model("none", bracket(), INFO, None)
    assert "no loads listed" in loads.check(m)["missing"] and "none listed" in loads.after(m)[0]
    for bad in ({"loads": []}, {"loads": [{"on": "ARM"}]}, {"loads": [{"on": "ARM", "kg": 1, "force": 3}]}, {"loads": [{"on": "ARM", "kg": 1, "kind": "OFTEN"}]},
                {"loads": [{"on": "NOBODY", "kg": 1}]}, {"hold": ["NOBODY"], "loads": [{"on": "ARM", "kg": 1}]},
                {"loads": [{"on": "ARM", "kg": 1, "at": [900, 0, 0]}]}):
        try:
            loads.check(model("bad", bracket(), INFO, bad))
        except ValueError:
            continue
        raise AssertionError(f"accepted: {bad}")
    near(loads._screw({"standard": "ISO 4762 M8x25 10.9"})["As"], 36.6, 0.01, "stress area of M8")
    assert loads._screw({"standard": "ISO 4762 M8x25 10.9"})["Rp"] == 900 and "assumed" in loads._screw({"standard": "ISO 4762 M8x25"})["class"]
    assert core.mech_known("minerální vata") is None and core.mech_known("hliník 6082") == "al" and core.mech_of("neznámý")[2] == 235
    assert math.isclose(loads._often("thousands", "S235"), 0.5) and loads._often("sustained", "PETG") < 1


def test_bearings_and_keys():
    """A shaft in two ball bearings pulled off the middle: the lever says what each carries, ISO 281 its life; a key presses on its hub."""
    from cadtools.shaft import shaft
    s = shaft([("bearing", "6204"), ("d", 26, 100), ("bearing", "6204"), ("hub", 17, 30)])
    assert len(s.stations) == 4
    zb = [q for q in s.stations if "bearing" in q[2]]
    hub = next(q for q in s.stations if "hub" in q[2])
    c = [(q[0] + q[1]) / 2 for q in zb]
    ring = lambda q: cq.Workplane(origin=(0, 0, q[0])).rect(80, 80).extrude(q[1] - q[0]).cut(cq.Workplane(origin=(0, 0, q[0] - 1)).circle(23.5).extrude(60))  # noqa: E731
    wheel = cq.Workplane(origin=(0, 0, hub[0])).circle(30).circle(8.5).extrude(hub[1] - hub[0])
    parts = {"SHAFT": s.body, "H1": ring(zb[0]), "H2": ring(zb[1]), "WHEEL": s.hubs[0].cut_hub(wheel)}
    info = {n: {"material": "S235"} for n in parts} | {"SHAFT": {"material": "C45"}}
    for n, (code, w) in s.parts.items():
        parts[n] = w
        info[n] = {"standard": code, "type": "bearing" if "BEAR" in n else "purchased"}
    pull = {"name": "belt", "on": "WHEEL", "at": "xmax", "N": [-1000, 0, 0], "locked": ["all"], "rpm": 1000, "hours": 5000}
    turn = {"name": "torque", "on": "WHEEL", "at": "zmax", "Nm": [0, 0, 20], "locked": ["all"]}
    r = loads.check(model("bearings", parts, info, {"hold": ["H1 ymin", "H2 ymin"], "joined": ["SHAFT + WHEEL press"], "loads": [pull, turn]}))
    p = {x["part"]: x for x in r["loads"][0]["parts"] if x.get("bearing")}
    at = (hub[0] + hub[1]) / 2
    near(p["BEARING_2"]["radial_N"], 1000 * (at - c[0]) / (c[1] - c[0]), .1, "the bearing beside the wheel")
    near(p["BEARING_1"]["radial_N"], 1000 * (at - c[1]) / (c[1] - c[0]), .15, "the far one")
    b = p["BEARING_2"]
    near(b["life_h"], (b["C"] / b["radial_N"]) ** 3 * 1e6 / 60000, .02, "ISO 281")
    assert b["factor"] < b["C0"] / b["radial_N"] and "h of life of 5000 wanted" in loads._one(b), b
    assert not any(x.get("bearing") and "life_h" in x for x in r["loads"][1]["parts"])        # no speed said, no life made up


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
