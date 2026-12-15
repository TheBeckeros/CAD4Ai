"""python viewer/tests/test_motion.py : automatic motion from parts.json "motion" keys (cadtools/motion.py).

Synthetic assembly (CadQuery): a door whose own largest cylinder is a lock hole, hung on a fixed pin through a
carried hinge leaf; the same door exported 60 deg open with "home"; a knob made of two solids; a button cap on
a coaxial shank. When the real operator console exists on this PC (LADA PANEL/panel.step) it is checked against
the joints of its hand-written panel_motion.py as well (in a temp copy; the model folder is not touched).
"""
import json
import math
import os
import shutil
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # viewer/
import cadquery as cq  # noqa: E402
from cadtools import core, motion as M  # noqa: E402

PANEL = os.path.join(os.path.expanduser("~"), "Desktop", "LAĎA PANEL", "panel.step")


def door_model(open_deg=0.0, stop_x=-40):
    """Hinge line = Z axis through the origin. Closed door lies along +X at y 2..4, the body behind it (y > 6)."""
    a = cq.Assembly(name="M")
    # fixed: pin, frame-side leaf (two knuckles), body, a stop the door hits when it swings round
    a.add(cq.Workplane().circle(2).extrude(100), name="PIN")
    fl = (cq.Workplane().workplane(offset=20).circle(4).circle(2).extrude(20)
          .union(cq.Workplane().workplane(offset=60).circle(4).circle(2).extrude(20))
          .union(cq.Workplane().box(17, 2, 60, centered=False).translate((-20, 2, 20))))
    a.add(fl, name="FRAME_LEAF")
    a.add(cq.Workplane().box(200, 94, 100, centered=False).translate((0, 6, 0)), name="BODY")
    a.add(cq.Workplane().box(10, 20, 100, centered=False).translate((stop_x, -120, 0)), name="STOP")
    # moving: door plate with a lock hole (its only and largest cylinder), carried leaf + lock
    lock_bore = cq.Workplane("XZ", origin=(0, 10, 0)).center(180, 50).circle(6).extrude(20)
    door = cq.Workplane().box(180, 2, 100, centered=False).translate((20, 2, 0)).cut(lock_bore)
    leaf = (cq.Workplane().workplane(offset=40).circle(4).circle(2).extrude(20)
            .union(cq.Workplane().box(17, 2, 20, centered=False).translate((3, 2, 40))))
    lock = cq.Workplane("XZ", origin=(0, 5, 0)).center(180, 50).circle(6).extrude(7)  # y -2..5, body at 6
    rot = cq.Location(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), -open_deg)
    a.add(door, name="DOOR", loc=rot)
    a.add(leaf, name="DOOR_LEAF", loc=rot)
    a.add(lock, name="DOOR_LOCK", loc=rot)
    return a


def knob_button_model():
    a = cq.Assembly(name="K")
    a.add(cq.Workplane().box(200, 200, 10).translate((0, 0, -5)), name="DESK")
    # knob: hub R20 on a fixed shaft, crank grip R3 off-centre as a second solid of the same part
    hub = cq.Workplane().circle(20).extrude(15)
    grip = cq.Workplane().center(14, 0).circle(3).extrude(15).translate((0, 0, 15))
    a.add(cq.Workplane().add(cq.Compound.makeCompound([hub.val(), grip.val()])), name="KNOB",
          loc=cq.Location(cq.Vector(-50, 0, 0)))
    # button: housing ring (bore R11), shank R10 inside it, cap R10.5 sitting on the shank
    housing = cq.Workplane().circle(15).circle(11).extrude(12)
    shank = cq.Workplane().circle(10).extrude(8)
    cap = cq.Workplane().workplane(offset=8).circle(10.5).extrude(4)
    a.add(housing, name="BTN_HOUSING", loc=cq.Location(cq.Vector(50, 0, 0)))
    a.add(shank, name="BTN_SHANK", loc=cq.Location(cq.Vector(50, 0, 0)))
    a.add(cap, name="BTN_CAP", loc=cq.Location(cq.Vector(50, 0, 0)))
    return a


def run(d, name, asm, parts):
    step = os.path.join(d, name + ".step")
    asm.save(step)
    with open(os.path.join(d, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": parts}, f)
    core._LOADED.clear()
    joints, notes = M.build(step)
    return {j["name"]: j for j in joints}, notes, step


def parallel(a, b, sign=None):
    c = float(np.dot(np.array(a) / np.linalg.norm(a), np.array(b) / np.linalg.norm(b)))
    return abs(c - 1) < 1e-4 if sign == 1 else abs(c + 1) < 1e-4 if sign == -1 else abs(abs(c) - 1) < 1e-4


def on_line(p, origin, axis, tol=0.05):
    ax = np.array(axis, float) / np.linalg.norm(axis)
    return np.linalg.norm(np.cross(np.array(p, float) - origin, ax)) < tol


with tempfile.TemporaryDirectory() as d:
    # 1+3: closed door. Axis from the fixed pin (not the lock hole), leaf and lock carried, the frame leaf
    # touching the carried leaf must not stop it at 0
    js, notes, _ = run(d, "door", door_model(0), {"DOOR": {"motion": {"type": "door", "with": ["DOOR_"]}}})
    assert list(js) == ["DOOR"], notes
    j = js["DOOR"]
    assert set(j["parts"]) == {"DOOR", "DOOR_LEAF", "DOOR_LOCK"}, j["parts"]
    assert parallel(j["axis"], (0, 0, 1)) and on_line(j["origin"], (0, 0, 0), (0, 0, 1)), j
    assert "axis from pin" in j["note"] and "PIN" in j["note"] and "lock" not in j["note"].lower(), j["note"]
    assert "hardware not checked: FRAME_LEAF, PIN" in j["note"], j["note"]
    # opens away from the body (clockwise seen from +Z), stops on STOP after roughly 100 deg
    assert parallel(j["axis"], (0, 0, -1), sign=1), j["axis"]
    assert j["min"] == 0 and 85 < j["max"] < 112 and "STOP" in j["note"], j
    closed_axis = j["axis"]

    # 4: the same door exported 60 deg open: home 60, same opening direction, range stepped both ways
    js, notes, _ = run(d, "door_open", door_model(60),
                       {"DOOR": {"motion": {"type": "door", "home": 60, "with": ["DOOR_"]}}})
    j = js["DOOR"]
    assert j["home"] == 60 and parallel(j["axis"], closed_axis, sign=1), j
    assert j["min"] == 0 and 85 < j["max"] < 112, j

    # carrying by subassembly: the same parts without "with"
    js, notes, _ = run(d, "door_sub", door_model(0), {"DOOR": {"motion": "door", "subassembly": "Door"},
                                                       "DOOR_": {"subassembly": "Door"}})
    j = js["DOOR"]
    assert set(j["parts"]) == {"DOOR", "DOOR_LEAF", "DOOR_LOCK"} and j["max"] > 85, j

    # 2+5: knob of two solids = one joint on the hub axis; cap pressed over its shank, stopped by nothing else
    js, notes, _ = run(d, "kb", knob_button_model(), {"KNOB": {"motion": "knob"}, "BTN_CAP": {"motion": "press"}})
    assert set(js) == {"KNOB", "BTN_CAP"}, list(js)
    k = js["KNOB"]
    assert sorted(k["parts"]) == ["KNOB#1", "KNOB#2"], k["parts"]
    assert k.get("wrap") and k["max"] - k["min"] == 360, k   # a knob turns round and round, in the viewer and in SC
    assert parallel(k["axis"], (0, 0, 1)) and on_line(k["origin"], (-50, 0, 0), (0, 0, 1)), k
    b = js["BTN_CAP"]
    assert parallel(b["axis"], (0, 0, -1), sign=1), b["axis"]
    # a knob that drives another joint by a ratio keeps its limits (a wrapped value would make the driven one jump)
    geared, _, _ = run(d, "kb_geared", knob_button_model(),
                       {"KNOB": {"motion": "knob"}, "BTN_CAP": {"motion": {"type": "press", "drive": {"part": "KNOB", "ratio": 0.01}}}})
    assert geared["BTN_CAP"]["drive"]["joint"] == "KNOB" and "wrap" not in geared["KNOB"], geared
    assert b["max"] >= 1.0 and "BTN_SHANK" in b["note"], b

    # generated file: home kept, door animation goes home -> both ends -> home
    _, _, step = run(d, "door_open2", door_model(60),
                     {"DOOR": {"motion": {"type": "door", "home": 60, "with": ["DOOR_"]}}})
    r = M.generate(step)
    assert "animations" not in json.load(open(r["file"], encoding="utf-8")), "no animations unless asked for"
    pj = os.path.join(d, "door_open2.parts.json")
    asked = dict(json.load(open(pj, encoding="utf-8")), animations=True)
    with open(pj, "w", encoding="utf-8") as fh:
        json.dump(asked, fh)
    r = M.generate(step)
    data = json.load(open(r["file"], encoding="utf-8"))
    kf= data["animations"][0]["keyframes"]
    vals = [k["values"]["DOOR"] for k in kf]
    assert vals[0] == 60 and vals[-1] == 60 and min(vals) == 0 and max(vals) > 85, vals

    # free: a loose part is a "free" joint at its centre, out of the animations; the screw that holds the knob
    # matches the "KNOB" prefix but never spins on its own
    kb = knob_button_model()
    kb.add(cq.Workplane().circle(1.5).extrude(10), name="KNOB_SCREW_M3x10", loc=cq.Location(cq.Vector(-50, 0, -10)))
    kb.add(cq.Workplane().sphere(5), name="BALL", loc=cq.Location(cq.Vector(0, 60, 20)))
    js, notes, step = run(d, "free", kb, {"KNOB": {"motion": "knob"}, "BALL": {"motion": "free"}})
    assert set(js) == {"KNOB", "BALL"}, list(js)
    assert js["BALL"]["type"] == "free" and np.allclose(js["BALL"]["origin"], (0, 60, 20), atol=0.01), js["BALL"]
    data = json.load(open(M.generate(step)["file"], encoding="utf-8"))
    assert "animations" not in data and all("BALL" not in k["values"] for a in M._animations(M.build(step)[0]) for k in a["keyframes"])

    # crank - rod - slider: pins, length and slide axis from the shared cylinders; the rod pin goes with the slider
    def cyl(r, x0, x1, z):
        return cq.Workplane("YZ", origin=(x0, 0, z)).circle(r).extrude(x1 - x0)

    def engine(rod_len):
        e = cq.Assembly(name="E")
        e.add(cyl(10, -40, -8, 0).union(cyl(32, -12, -8, 0)).union(cyl(8, -8, 8, 20)), name="CRANK")
        zw = 20 + rod_len
        rod = (cyl(14, -6, 6, 20).union(cyl(9, -6, 6, zw)).union(cq.Workplane().box(8, 8, rod_len).translate((0, 0, 20 + rod_len / 2)))
               .cut(cyl(8.02, -9, 9, 20)).cut(cyl(5.02, -9, 9, zw)))
        e.add(rod, name="ROD")
        e.add(cq.Workplane("XY", origin=(0, 0, zw - 8)).circle(20).extrude(30).cut(cq.Workplane().box(14, 60, 40).translate((0, 0, zw - 5)))
              .cut(cyl(5.01, -30, 30, zw)), name="PISTON")
        e.add(cyl(5, -18, 18, zw), name="GUDGEON")
        for i in range(6):
            e.add(cq.Workplane().box(5, 5, 5).translate((100 + 10 * i, 0, 0)), name=f"FRAME_{'ABCDEF'[i]}")
        return e
    spec = {"CRANK": {"motion": {"type": "crank", "rod": "ROD", "slider": "PISTON"}},
            "PISTON": {"subassembly": "P"}, "GUDGEON": {"subassembly": "P"}}
    js, notes, _ = run(d, "engine", engine(80), spec)
    assert set(js) == {"CRANK", "PISTON", "ROD"}, notes
    assert set(js["PISTON"]["parts"]) == {"PISTON", "GUDGEON"} and js["ROD"]["parts"] == ["ROD"], js
    lk = js["ROD"]["drive"]["crank"]
    assert lk == js["PISTON"]["drive"]["crank"] and js["ROD"]["parent"] == "PISTON" and js["CRANK"]["wrap"]
    assert np.allclose(np.array(lk["pin"]) - lk["center"], (0, 0, 20), atol=0.01), lk
    assert np.allclose(np.array(lk["wrist"]) - lk["pin"], (0, 0, 80), atol=0.01) and parallel(lk["slide"], (0, 0, 1), sign=1), lk
    assert abs(js["PISTON"]["max"] - js["PISTON"]["min"] - 40) < 0.01, js["PISTON"]
    js, notes, _ = run(d, "engine_bad", engine(80), {"CRANK": {"motion": {"type": "crank", "rod": "NOPE", "slider": "PISTON"}}})
    assert not js and "not a part" in notes[0], notes
    # no subassembly, no "with": the gudgeon pin fitted in the piston's bore is carried by itself (inferred),
    # and an unknown motion key is reported
    js, notes, _ = run(d, "engine_infer", engine(80),
                       {"CRANK": {"motion": {"type": "crank", "rod": "ROD", "slider": "PISTON", "slidr_with": ["X"]}}})
    assert set(js["PISTON"]["parts"]) == {"PISTON", "GUDGEON"} and js["ROD"]["parts"] == ["ROD"], (js, notes)
    assert any("inferred" in n for n in notes) and any("slidr_with" in n for n in notes), notes
    # "with" on the slider's own entry counts like slider_with
    js, notes, _ = run(d, "engine_with", engine(80), {"CRANK": {"motion": {"type": "crank", "rod": "ROD", "slider": "PISTON"}},
                                                      "PISTON": {"with": ["FRAME_A"]}})
    assert "FRAME_A" in js["PISTON"]["parts"], js["PISTON"]
    # a crank unit with its own subassembly moves whole even when it holds most of the model (built-up crankshaft:
    # halves, pin, needles, bearings, gears = 17 of 27 parts in jednovalec_250); the rod and the slider have their
    # own subassemblies, so the crank's one is a unit, not the whole machine
    spec = {"CRANK": {"motion": {"type": "crank", "rod": "ROD", "slider": "PISTON"}, "subassembly": "K"},
            "FRAME_": {"subassembly": "K"}, "ROD": {"subassembly": "R"},
            "PISTON": {"subassembly": "P"}, "GUDGEON": {"subassembly": "P"}}
    js, notes, _ = run(d, "engine_bigcrank", engine(80), spec)
    assert {f"FRAME_{c}" for c in "ABCDEF"} <= set(js["CRANK"]["parts"]), (js["CRANK"]["parts"], notes)
    # a part with "role": "anchor" holds the design and stands still: a main bearing on the crank journal is not
    # carried by bore inference (else nothing stands still and SolidCraft has nothing to join the crank to)
    eng = engine(80)
    eng.add(cyl(16, -30, -20, 0).cut(cyl(10, -31, -19, 0)), name="MAIN_BRG")
    js, notes, _ = run(d, "engine_anchor", eng, {"CRANK": {"motion": {"type": "crank", "rod": "ROD", "slider": "PISTON"}},
                                                 "MAIN_BRG": {"role": "anchor"}})
    assert "MAIN_BRG" not in js["CRANK"]["parts"], (js["CRANK"]["parts"], notes)
    js, notes, _ = run(d, "engine_noanchor", engine(80).add(cyl(16, -30, -20, 0).cut(cyl(10, -31, -19, 0)), name="MAIN_BRG"),
                       {"CRANK": {"motion": {"type": "crank", "rod": "ROD", "slider": "PISTON"}}})
    assert "MAIN_BRG" in js["CRANK"]["parts"], (js["CRANK"]["parts"], notes)   # without the role it rides along

    # the joint cache: the same geometry again is not searched again and gives the same joint; a fixed part moved
    # within the sweep is searched again (a stale stop would be wrong); a model of its own: no earlier run's cache
    spec = {"DOOR": {"motion": {"type": "door", "with": ["DOOR_"]}}}
    first, _, step = run(d, "door_cache", door_model(0), spec)
    searched = []
    orig_free = M._free
    M._free = lambda *a, **k: searched.append(1) or orig_free(*a, **k)
    try:
        again, _, _ = run(d, "door_cache", door_model(0), spec)
        assert again == first and not searched, (again, first, len(searched))
        moved, _, _ = run(d, "door_cache", door_model(0, stop_x=-80), spec)
        assert searched and moved["DOOR"]["max"] != first["DOOR"]["max"], (moved, first)
    finally:
        M._free = orig_free

print("synthetic: ok")

# Hinge / knob origins of the panel model of 28.11 (panel.py ANGLE 130, DOOR_OPEN 0.1), as the detector found them on
# 2026-12-01: a REGRESSION baseline (a change of the detector that moves them must be looked at), not an independent
# measurement; the 27.11 model (ANGLE 120) keeps the hand-written panel_motion.py numbers above.
ORIGINS_130 = {"ZADNI_DVERE": (304.0, -223.462, -351.0), "DVIRKA_SERVISNI": (273.5, -686.221, -75.706),
               "ZAS_vicko": (312.5, -215.0, -175.0), "KOLECKO_knoflik_2": (-204.5, -682.528, 288.91),
               "KOLECKO_knoflik_3": (204.5, -682.528, 288.91)}

if os.path.isfile(PANEL):
    t0 = time.time()
    with tempfile.TemporaryDirectory() as d:
        step = os.path.join(d, "panel.step")
        shutil.copy(PANEL, step)
        acc = ["DVIRKA_VYZTUHA", "TESNENI_DVIREK", "DORAZ_STLACENI", "ZAMEK_CTVRTOTACKOVY_", "PANT_LIST_DVIRKA",
               "SROUB_ISO7380_M4x10_DVIRKA", "MATICE_SLEPA_ZAVRTNA_M4", "PE_SVORNIK_KRYT", "OKO_LANKA_KRYT"]
        door_home = 80.0   # the 27.11 export had the rear door open 80 deg; panel.py's DOOR_OPEN says what it is now
        try:
            import re as _re
            door_home = float(_re.search(r"^DOOR_OPEN\s*=\s*([\d.]+)", open(os.path.join(os.path.dirname(PANEL), "panel.py"),
                                                                              encoding="utf-8").read(), _re.M).group(1))
        except (OSError, AttributeError):
            pass
        parts = {"ZADNI_DVERE": {"motion": {"type": "door", "home": door_home, "with": ["ZD_"]}},
                 "DVIRKA_SERVISNI": {"motion": "door", "subassembly": "Servisni dvirka"},
                 "ZAS_vicko": {"motion": "lid"},
                 "KOLECKO_knoflik_": {"motion": "knob"},
                 "TL_hmatnik_": {"motion": "press"}}
        parts.update({p: {"subassembly": "Servisni dvirka"} for p in acc})
        with open(os.path.join(d, "panel.parts.json"), "w", encoding="utf-8") as f:
            json.dump({"parts": parts}, f)
        core._LOADED.clear()
        joints, notes = M.build(step)
        js = {j["name"]: j for j in joints}
        # reference: panel_motion.py (axes from ZP_PANT_CEP / PANT_CEP / ZAS_pant_vicka, knob axis, home 80) for the model
        # of 27.11 (ANGLE 120). The axes of the sloped parts follow the model's ANGLE (read from panel.py next to the
        # STEP: 130 since 28.11); the origins are fixed numbers of the 27.11 model and are compared only for ANGLE 120.
        ang = 120.0
        try:
            import re as _re
            ang = float(_re.search(r"^ANGLE\s*=\s*([\d.]+)", open(os.path.join(os.path.dirname(PANEL), "panel.py"),
                                                                    encoding="utf-8").read(), _re.M).group(1))
        except (OSError, AttributeError):
            pass
        sa, ca = math.sin(math.radians(ang - 90.0)), math.cos(math.radians(ang - 90.0))
        ref = {"ZADNI_DVERE": ((304.0, 0.0, -351.0), (0, -1, 0), door_home),
               "DVIRKA_SERVISNI": ((273.5, -538.347, -310.815), (0, -sa, ca), 0),
               "ZAS_vicko": ((312.5, -215.0, 0.0), (0, 0, 1), 0),
               "KOLECKO_knoflik_2": ((-204.5, -296.25, 513.12), (0, ca, sa), 0),
               "KOLECKO_knoflik_3": ((204.5, -296.25, 513.12), (0, ca, sa), 0)}
        for n, (o, ax, home) in ref.items():
            j = js[n]
            assert parallel(j["axis"], ax, sign=None if n.startswith("KOLECKO") else 1), (n, j["axis"], ang)
            o_ref = o if abs(ang - 120.0) < 1e-6 else ORIGINS_130.get(n) if abs(ang - 130.0) < 1e-6 else None
            if o_ref is not None:
                assert on_line(j["origin"], np.array(o_ref), ax, 0.1), (n, j["origin"])
            assert j["home"] == home and j["max"] - j["min"] >= 90, (n, j["min"], j["max"])
        assert len(js["KOLECKO_knoflik_2"]["parts"]) == 2
        assert len(js["ZADNI_DVERE"]["parts"]) > 15 and len(js["DVIRKA_SERVISNI"]["parts"]) > 20
        assert js["ZADNI_DVERE"]["min"] <= door_home and js["ZADNI_DVERE"]["max"] >= 110, js["ZADNI_DVERE"]
        btn = [j for n, j in js.items() if n.startswith("TL_hmatnik_")]
        assert len(btn) == 10 and all(b["max"] > 1 and parallel(b["axis"], (0, -ca, -sa), 1) for b in btn)
    print(f"panel: ok ({time.time() - t0:.0f} s)")
else:
    print("panel: skipped (no LADA PANEL/panel.step on this PC)")
print("test_motion: all ok")
