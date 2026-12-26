"""Seeded functional faults (R8). Each case is a small model with ONE fault that earlier passed the plugin checks and
was wrong anyway (or that the design rules name), plus the matching correct control. A case is CAUGHT when its
detector sees the fault in the output of the tools on the faulty model AND stays silent on the control.

A case is a dict: id, source (where the fault came from), tool (the check expected to see it), tools (what to run),
group (cases sharing one model), build(good) -> (items, parts_json[, expect lambdas]),
detect(R, good) -> evidence string, "" when nothing was reported (R = dict of tool results).
"""
import os
import sys

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
VIEWER = os.path.abspath(os.path.join(HERE, "..", "..", "viewer"))
sys.path.insert(0, VIEWER)
from cadtools.parts import place  # noqa: E402

CASES = []


def add(id, source, tool, build, detect, tools=("collide", "attach", "access", "retain"), group=None, cls=None):
    """cls: the fault class of docs/design/2026-12-11-part-contracts.md (T1..T9), for the per-class catch rate."""
    CASES.append(dict(id=id, source=source, tool=tool, tools=tools, group=group or id, build=build, detect=detect,
                      cls=cls))


def rev(pts):
    return cq.Workplane("XZ").polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0))


def box(x, y, z, at):
    return cq.Workplane("XY").box(x, y, z).translate(at)


def along_x(wp, at):
    return wp.rotate((0, 0, 0), (0, 1, 0), 90).translate(at)


# ---- the four faults of the original router (shared model, rules 11 / 12) ---------------------------------------
def _retain_build(good):
    sys.path.insert(0, os.path.join(VIEWER, "tests"))
    import tempfile
    import test_lib_motion as t
    items = []
    orig = t._assy

    def grab(tmp, its, name):
        items.extend(its)
        return os.path.join(tmp, name + ".step")
    t._assy = grab
    try:
        with tempfile.TemporaryDirectory() as d:
            try:
                t._retain_model(d, good)
            except Exception:   # the parts.json write after _assy needs a real file; the items are collected already
                pass
    finally:
        t._assy = orig
    parts = {"BRG": {"type": "bearing", "standard": "6001-2RS"}, "PAIR_A": {"type": "bearing", "standard": "7201 B"},
             "PAIR_B": {"type": "bearing", "standard": "7201 B"},
             "CLIP_DIN471": {"type": "fastener", "standard": "DIN 471 12"},
             "HUB_M4x6": {"type": "fastener", "standard": "ISO 4026 M4x6"}}
    return items, parts


def _retain_detect(kind, part):
    def d(R, good):
        return "; ".join(f"{x['kind']} {x['part']}" for x in R["retain"]["issues"]
                         if x["kind"] == kind and part in x["part"])
    return d


for _id, _src, _kind, _part in [
        ("circlip_on_step", "frezka fault 1 (rule 11): circlip on a step, slides off", "groove", "CLIP"),
        ("bearing_boxed_in", "frezka fault 2 (rule 11): bearing in a recess it can never enter", "mount", "BRG"),
        ("angular_pair_tandem", "frezka fault 3 (rule 12): angular contact bearings in tandem", "tandem", "PAIR"),
        ("setscrew_short", "frezka fault 4 (rule 12): set screw ends short of the shaft", "setscrew", "HUB_M4x6")]:
    add(_id, _src, "retain", _retain_build, _retain_detect(_kind, _part), tools=("retain",), group="retain_model")


# ---- fasteners and joints ---------------------------------------------------------------------------------------
def _block_plate(hole_d=5.5, tapped=4.2, tap_depth=14, screw="ISO 4762 M5x16", plate_t=5, plate_hole=True, extra=()):
    head_z = 20 + plate_t
    block = box(60, 40, 20, (0, 0, 10)).faces(">Z").workplane().pushPoints([(-15, 0), (15, 0)]).hole(tapped, tap_depth)
    plate = box(60, 40, plate_t, (0, 0, 20 + plate_t / 2))
    if plate_hole:
        plate = plate.faces(">Z").workplane().pushPoints([(-15, 0), (15, 0)]).hole(hole_d)
    items = [("BLOCK", block), ("PLATE", plate)]
    for i, x in enumerate((-15, 15)):
        items.append((f"PLATE_{screw.split()[-1]}_{i + 1:02d}", place(screw, at=(x, 0, head_z))))
    items += list(extra)
    parts = {n: {"type": "fastener"} for n, _ in items if n.startswith("PLATE_M")}
    return items, parts


def _screw_nohole_detect(R, good):
    c = R["collide"]
    # a screw may overlap the threaded BLOCK, never the PLATE (that needs a clearance hole)
    hit = [x for x in c["collisions"] + c["fastener_overlaps"] if "PLATE" in (x["a"], x["b"])]
    return "; ".join(f"{x['a']} x {x['b']}" for x in hit[:3])


add("screw_without_hole", "design-rules 3 / legpress: screw through a plate that has no hole", "collide",
    lambda good: _block_plate(plate_hole=good), _screw_nohole_detect, tools=("collide",))


def _short_detect(R, good):
    out = [f"short engagement {x['screw']} {x['engaged_mm']}/{x['need_mm']}" for x in R["collide"]["short_engagement"]]
    out += [f"floating {p}" for p in R["attach"]["floating"] if p.startswith("PLATE_M")]
    return "; ".join(out)


def _reach_detect(R, good):
    return "; ".join(f"{i['check']} {i['part']}: {i['why']}" for i in R["joints"]["issues"] if i["check"] == "reach")


add("screw_too_short", "design-rules 3: M5x8 screw ends in a 12 mm plate, never reaches the tapped block", "joints",
    lambda good: _block_plate(screw="ISO 4762 M5x20" if good else "ISO 4762 M5x8", plate_t=12), _reach_detect,
    tools=("joints", "collide"))

add("screw_hole_too_small", "legpress: M8 screw through a 5.5 mm clearance hole (looks like a thread engagement)",
    "collide",
    lambda good: _block_plate(screw="ISO 4762 M8x16", hole_d=9.0 if good else 5.5, tapped=6.8, tap_depth=14),
    _screw_nohole_detect, tools=("collide",))

add("screw_under_lip", "frezka (access): screw head covered by a lip 1 mm above it", "access",
    lambda good: _block_plate(extra=[("LIP", box(20, 20, 3, (100 if good else 15, 0, 25 + 5 + 1 + 1.5)))]),
    lambda R, good: "; ".join(f"{s['kind']} {s['part']} under {[h['part'] for h in s['hits']]}"
                              for s in R["access"]["stuck"] if s["part"].startswith("PLATE_M")), tools=("access",))


def _floating_build(good):
    it, p = _block_plate()
    it.append(("BRACKET", box(10, 10, 10, (0, 0, 30) if good else (100, 0, 5))))
    return it, p


add("floating_part", "frezka lesson 1: a part nothing holds", "attach", _floating_build,
    lambda R, good: "; ".join(f"floating {p}" for p in R["attach"]["floating"] if p == "BRACKET"), tools=("attach",))


def _with_build(good):
    it, p = _block_plate()
    # the block slides and carries the plate and its screws ("with"); bad: plate and screws are not listed, they stay fixed
    p["BLOCK"] = {"type": "custom", "motion": "slide", "with": ["PLATE"] if good else []}
    return it, p


add("wrong_with_group", "frezka lesson 2: plate and screws bolted to a sliding block do not move with it (misgroup / cross)", "attach",
    _with_build, lambda R, good: "; ".join([f"misgroup {m['part']}" for m in R["attach"]["misgroup"]] +
                                           list(R["attach"]["cross"])), tools=("attach",))


# ---- shaft stack extras (rules 11 / 12) -------------------------------------------------------------------------
def _free_build(good):
    shaft = rev([(0, 0), (8, 0), (8, 2), (6, 2), (6, 40), (0, 40)])
    items = [("SHAFT", shaft), ("BRG", place("6001-2RS", at=(0, 0, 2)))]
    if good:
        items.append(("SPACER", rev([(6, 10), (9, 10), (9, 14), (6, 14)])))
    return items, {"BRG": {"type": "bearing", "standard": "6001-2RS"}}


add("bearing_free_one_side", "rule 11: bearing on a shaft with no stop on one side (it slides)", "retain", _free_build,
    lambda R, good: "; ".join(f"{x['kind']} {x['part']}" for x in R["retain"]["issues"] if x["part"] == "BRG"),
    tools=("retain",))


def _km_build(good):
    shaft = rev([(0, 0), (6, 0), (6, 10), (5, 10), (5, 40), (0, 40)])
    items = [("SHAFT", shaft), ("KM_NUT", rev([(5, 10), (10, 10), (10, 14), (5, 14)]))]
    if good:
        items.append(("MB_WASHER", rev([(5, 14), (9, 14), (9, 15), (5, 15)])))
    return items, {"KM_NUT": {"type": "fastener", "standard": "KM5"}}


add("locknut_no_tab_washer", "rule 12: KM lock nut without its tab washer and shaft keyway", "retain", _km_build,
    lambda R, good: "; ".join(f"{x['kind']} {x['part']}" for x in R["retain"]["issues"] if "KM" in x["part"]),
    tools=("retain",))


# ---- machine rules (legpress, rule 17) --------------------------------------------------------------------------
def _lever_build(good):
    # pin along X through lugs at x=0 and x=30; the lever hangs on it. good: lever between the lugs (double shear);
    # bad: lever 10 wide outside the first lug (one shear plane)
    lug_a, lug_b = box(10, 30, 40, (0, 0, 20)), box(10, 30, 40, (30, 0, 20))
    lever = box(14, 20, 100, (15, 0, 60)) if good else box(10, 20, 100, (-10, 0, 60))
    pin = along_x(rev([(0, 0), (6, 0), (6, 55), (0, 55)]), (-20, 0, 30))   # x -20..35, through the lugs at z 30
    return [("LUG_A", lug_a), ("LUG_B", lug_b), ("LEVER", lever), ("PIN_M12x55", pin)], \
        {"PIN_M12x55": {"type": "fastener"}, "LEVER": {"type": "custom", "motion": {"type": "hinge", "axis": [1, 0, 0], "origin": [0, 0, 30], "range": [0, 40]}}}


add("single_shear_lever", "rule 17 / legpress v1-v2: lever carried by a bolt in single shear", "joints", _lever_build,
    lambda R, good: "; ".join(f"{i['check']} {i['part']}" for i in R["joints"]["issues"] if i["check"] == "shear"),
    tools=("joints",))


def _tube_build(good):
    tube = box(40, 40, 200, (0, 0, 100)).cut(box(36, 36, 200, (0, 0, 100)))
    tube = tube.cut(cq.Workplane("YZ").circle(6.5).extrude(60).translate((-30, 0, 100)))
    bolt = along_x(rev([(0, 0), (6, 0), (6, 60), (0, 60)]), (-30, 0, 100))
    items = [("TUBE", tube), ("BOLT_M12x60", bolt)]
    if good:
        items.append(("SLEEVE", cq.Workplane("YZ").circle(8).circle(6.2).extrude(36).translate((-18, 0, 100))))
    return items, {"BOLT_M12x60": {"type": "fastener"}}


add("bolt_across_tube_no_sleeve", "rule 17: through-bolt across a hollow tube with no sleeve (walls crush)", "joints",
    _tube_build, lambda R, good: "; ".join(f"{i['check']} {i['part']}" for i in R["joints"]["issues"] if i["check"] == "crush"),
    tools=("joints",))


def _pawl_build(good):
    return [("RACK", box(100, 20, 10, (0, 0, 5))), ("PAWL", box(10, 20, 14, (0, 0, 17 if good else 14)))], {}


add("pawl_collides_rack", "rule 17: safety pawl overlaps the rack at one carriage position", "collide", _pawl_build,
    lambda R, good: "; ".join(str(c) for c in R["collide"]["collisions"][:2]), tools=("collide",))


# ---- a screw and its seat (3.43, cadtools/sunk.py) --------------------------------------------------------------
def _seat_build(kind):
    def build(good):
        plate, z = box(60, 60, 20, (0, 0, -10)).cut(cq.Workplane().circle(3.3).extrude(-20)), 0
        if kind == "counterbore":
            z = -6.8 if good else -4
            plate = plate.cut(cq.Workplane().circle(5.5).extrude(z))
        elif not good:
            plate = plate.cut(cq.Workplane(obj=cq.Solid.makeCone(6.7, 0, 6.7, cq.Vector(0, 0, 0), cq.Vector(0, 0, -1))))
        nut = place("ISO 4032 M6", at=(0, 0, -20), up=(0, 0, -1))
        return [("PLATE", plate), ("SCR_1", place("ISO 4762 M6x30", at=(0, 0, z))), ("NUT_1", nut)], \
            {"SCR_1": {"type": "fastener", "standard": "ISO 4762 M6x30"}, "NUT_1": {"type": "fastener", "standard": "ISO 4032 M6"}}
    return build


for _id, _kind, _src in (("counterbore_too_shallow", "counterbore", "compass F4: the head that was to be sunk stands 2 mm out"),
                         ("flat_head_on_countersink", "countersink", "compass F4: a socket head screw over a countersink rests on an edge")):
    add(_id, _src, "standard", _seat_build(_kind),
        lambda R, good: "; ".join(x["text"] for x in R["standard"]["findings"] if x["kind"] == "screw seat"),
        tools=("collide", "attach", "access", "retain", "standard"))


# ---- design intent (expect) and manufacturing -------------------------------------------------------------------
def _holes_build(good):
    pts = [(-30, -20), (30, -20), (30, 20), (-30, 20)][:4 if good else 3]
    plate = cq.Workplane("XY").box(100, 60, 5).faces(">Z").workplane().pushPoints(pts).hole(5.5)
    return [("DESKA", plate)], {}, [lambda e: e("DESKA").holes(4, d=5.5)]


add("wrong_hole_count", "expect(): plate drilled with 3 holes instead of 4", "expect", _holes_build,
    lambda R, good: "; ".join(m for ok, t, m in R["expect"] if not ok), tools=("expect",))


def _wall_build(good):
    t = 2.0 if good else 0.5
    shell = box(40, 40, 20, (0, 0, 10)).cut(box(40 - 2 * t, 40 - 2 * t, 18, (0, 0, 11)))
    return [("CASE", shell)], {"CASE": {"type": "custom"}}


add("thin_wall_print", "dfm: 0.5 mm wall on a printed part", "dfm", _wall_build,
    lambda R, good: f"thin spots, min wall {R['dfm']['wall']['min']}" if R["dfm"]["wall"]["thin_spots"] else "",
    tools=("dfm",))

# insight inspector (docs/senior): every kind in two trades
import cases_insight  # noqa: E402,F401
# part contracts (docs/design/2026-12-11-part-contracts.md): fault classes T1-T9, each in two trades
import cases_contracts  # noqa: E402,F401
