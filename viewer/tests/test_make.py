"""make: which process makes a part as drawn, what stops it, printed fits. Run: python tests/test_make.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import make, native  # noqa: E402
from cadtools.parts import place  # noqa: E402

B = lambda x, y, z, at=(0, 0, 0): cq.Workplane().box(x, y, z).translate(at)  # noqa: E731
C = lambda d, h, z=0: cq.Workplane("XY", origin=(0, 0, z)).circle(d / 2).extrude(h)  # noqa: E731
can = lambda w: make.shape_of(w.val().wrapped)  # noqa: E731


def test_shapes():
    c = can(C(40, 20).union(C(20, 60)).cut(C(8, 60)))
    assert c["turn"]["ok"] and c["turn"]["bar"] == [40, 60] and not c["turn"]["then_mill"], c["turn"]
    assert make.choose(c, "C45") == "turn"
    keyed = can(C(30, 80).cut(B(6, 8, 30, (14, 0, 40))))
    assert keyed["turn"]["then_mill"] and make.choose(keyed, "C45") == "turn"
    plate = cq.Workplane().box(120, 80, 6).edges("|Z").fillet(8).faces(">Z").workplane().rect(90, 50, forConstruction=True).vertices().hole(9)
    c = can(plate)
    assert c["laser"]["ok"] and c["laser"]["t"] == 6 and not c["laser"]["why"] and make.choose(c, "S235") == "laser"
    assert "drill" in can(plate.faces(">Z").workplane().hole(3))["laser"]["why"][0]                  # smaller than the sheet is thick
    assert "laser" not in can(plate.faces(">Z").workplane().rect(40, 20).cutBlind(-3))               # a pocket: no longer one outline
    c = can(B(80, 60, 40))
    assert c["mill"]["ok"] and "turn" not in c and make.choose(c, "AlMgSi1") == "mill"


def test_what_stops_a_mill():
    block = B(80, 60, 40)
    sharp = block.cut(B(40, 30, 40, (0, 0, 10)))                                   # a pocket with sharp corners, the floor inside
    m = can(sharp)["mill"]
    assert not m["ok"] and m["corners"] and "4 sharp inside" in m["why"][0], m
    round_ = block.cut(B(40, 30, 40, (0, 0, 10)).edges("|Z").fillet(6))
    assert can(round_)["mill"]["ok"], can(round_)["mill"]
    thin = block.cut(B(40, 30, 40, (0, 0, 10)).edges("|Z").fillet(1))
    m = can(thin)["mill"]
    assert m["ok"] and "diameters long" in m["why"][0], m                          # possible, with a long cutter
    assert can(block.cut(B(90, 20, 30, (0, 0, 15))))["mill"]["ok"]                 # a slot open at both ends: its floor corners are no problem
    step = can(block.cut(B(50, 70, 30, (30, 0, 15))))["mill"]
    assert step["ok"] and not step["why"], step
    tee = block.cut(B(90, 10, 30, (0, 0, 15))).cut(B(90, 30, 10, (0, 0, -5)))      # a T slot, open at its ends
    assert can(tee)["mill"]["ok"]
    hook = block.cut(B(50, 10, 30, (0, 0, 15))).cut(B(50, 40, 10, (0, 0, -5)))     # the same closed at both ends: nothing gets under
    m = can(hook)["mill"]
    assert not m["ok"] and "no straight tool" in m["why"][0], m
    groove = C(50, 40).cut(C(30, 40)).cut(C(34, 2, 10))                            # a circlip groove in a bore has its own cutter
    assert can(groove)["mill"]["ok"] and can(groove)["turn"]["ok"]
    shut = block.cut(B(20, 20, 20))
    c = can(shut)
    assert c["voids"] == 1 and not c["mill"]["ok"] and "closed hollow" in c["mill"]["why"][0] and make.choose(c, "S235") is None


def test_print():
    tee = B(60, 40, 4, (0, 0, 2)).union(B(10, 10, 40, (0, 0, 24)))
    p = can(tee)["print"]
    assert p["ok"] and p["up"] == [0, 0, 1] and p["support_mm2"] == 0, p           # lies on its plate, not on the post
    assert make.shape_of(tee.val().wrapped, (0, 0, -1))["print"]["support_mm2"] > 2000
    assert "larger than" in can(B(400, 40, 10))["print"]["why"][0]
    assert "thinner" in can(B(60, 40, 0.5))["print"]["why"][0]


def model(parts, info, motion=None):
    d, a = tempfile.mkdtemp(), cq.Assembly(name="m")
    for n, w in parts.items():
        a.add(w, name=n)
    p = native.save(a, os.path.join(d, "m.cad4ai"))
    with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": info}, f)
    if motion:
        with open(os.path.join(d, "m.motion.json"), "w", encoding="utf-8") as f:
            json.dump({"joints": motion}, f)
    return p


def test_model():
    pocket = B(80, 60, 40, (0, 0, 20)).cut(B(40, 30, 40, (0, 0, 30)))
    m = model({"HOUSING": pocket, "POST_1": C(20, 50).translate((100, 0, 0)), "POST_2": C(20, 50).translate((150, 0, 0)), "SCREW": place("ISO 4762 M6x20", at=(0, 100, 0))},
              {"HOUSING": {"material": "S235", "process": "CNC milled"}, "POST_": {"material": "S235", "process": "laser"},
               "SCREW": {"type": "fastener", "standard": "ISO 4762 M6x20"}})
    r = make.check(m)
    assert {p["part"]: (p["n"], p["ok"]) for p in r["parts"]} == {"HOUSING": (1, False), "POST_1": (2, False)}, r["parts"]
    t = make.after(m)
    assert any("HOUSING: mill cannot" in x and "sharp" in x for x in t) and any("not a flat plate" in x and "turn" in x for x in t), t
    m = model({"HOUSING": pocket}, {"HOUSING": {"material": "S235"}})
    assert make.after(m) == [] and make.check(m)["unsaid"] == 1                     # nothing said: a proposal in the command, no fault after an export


def test_sawn_and_broached():
    """A length of tube is sawn, not milled out of a block; a keyway in a bore is broached; a sheet in a thickness nobody rolls is said."""
    from cadtools import bom, stock
    tube = lambda L=220: cq.Workplane().rect(30, 30).rect(26, 26).extrude(L)  # noqa: E731
    drilled = tube().cut(C(6.6, 60).rotate((0, 0, 0), (0, 1, 0), 90).translate((0, 0, 60)))
    slanted = tube(300).cut(B(100, 100, 100, (0, 0, 0)).rotate((0, 0, 0), (0, 1, 0), 45).translate((0, 0, 330)))
    cases = {"SHS": (tube(), "hollow section 30x30x2", True), "DRILLED": (drilled, "hollow section 30x30x2", False), "SLANTED": (slanted, "hollow section 30x30x2", False),
             "ROUND": (cq.Workplane().circle(30).circle(27).extrude(200).rotate((0, 0, 0), (1, 2, .3), 40), "tube 60x3", True),
             "ANGLE": (cq.Workplane().polyline([(0, 0), (40, 0), (40, 4), (4, 4), (4, 40), (0, 40)]).close().extrude(200), "angle 40x40x4", True)}
    for n, (w, name, plain) in cases.items():
        s = stock.section(w.val().wrapped)
        assert s and s["name"] == name and s["plain"] == plain and not s["why"], (n, s)
    odd = stock.section(cq.Workplane().rect(31, 31).rect(26.4, 26.4).extrude(200).val().wrapped)
    assert "30x30x" in odd["why"][0], odd
    for w in (B(30, 20, 80), cq.Workplane().circle(12).circle(8).extrude(20), cq.Workplane().polyline([(0, 0), (40, 0), (40, 40), (36, 40), (36, 4), (4, 4), (4, 40), (0, 40)]).close().extrude(200)):
        assert stock.section(w.val().wrapped) is None                              # a block, a bush, a channel that is no hollow section
    hub = C(50, 20).cut(C(17, 60)).cut(B(5, 10, 60, (0, 5.8, 0)))
    m = model({"SHS": tube(), "SHS_2": tube().translate((60, 0, 0)), "DRILLED": drilled.translate((120, 0, 0)), "HUB": hub.translate((0, 200, 0)), "RIB": B(160, 20, 11.8, (0, 300, 0))},
              {n: {"material": "S235"} for n in ("SHS", "DRILLED", "HUB", "RIB")})
    p = {x["part"]: x for x in make.check(m)["parts"]}
    assert p["SHS"]["process"] == "saw" and p["SHS"]["n"] == 2 and p["SHS"]["do"][0] == "saw 220 mm of hollow section 30x30x2", p["SHS"]
    assert p["DRILLED"]["process"] == "saw" and "holes" in p["DRILLED"]["do"][0], p["DRILLED"]
    assert p["HUB"]["ok"] and any("keyway" in x for x in p["HUB"]["do"]), p["HUB"]
    assert any("no sheet is 11.8" in x and "12" in x for x in p["RIB"]["why"]), p["RIB"]
    b = bom.bom(m)
    assert [(c["section"], [(q["len"], q["n"]) for q in c["pieces"]]) for c in b["cut"]] == [("hollow section 30x30x2", [(220.0, 2)])], b["cut"]
    assert "DRILLED" in [x["name"] for x in b["make"]] and abs(b["cut"][0]["kg"] - .8) < .05, b["make"]


def test_printed_fit():
    joint = [{"name": "KNOB", "type": "revolute", "parts": ["KNOB"], "origin": [0, 0, 0], "axis": [0, 0, 1], "min": 0, "max": 90}]
    for gap, jams in ((0.1, True), (0.2, False)):
        base = B(40, 40, 20, (0, 0, 10)).cut(C(12 + 2 * gap, 20))
        m = model({"BASE": base, "KNOB": C(12, 30)}, {"BASE": {"material": "PETG"}, "KNOB": {"material": "PETG"}}, joint)
        f = make.check(m)["fits"]
        assert bool(f) == jams and (not f or f[0]["need"] == 0.2 and "jam" in make.after(m)[-1]), f
        steel = model({"BASE": base, "KNOB": C(12, 30)}, {"BASE": {"material": "PETG"}, "KNOB": {"material": "S235"}}, joint)
        assert not make.check(steel)["fits"]                                        # only one side is printed: 0.1 is enough


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
