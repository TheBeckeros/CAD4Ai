"""Three CLEAN test models of the part-contracts plan (K0): a machine, a piece of furniture, a building. Every stage is
measured on all three (never on one trade): the new checks must stay silent on them (false alarms) and the mutation
test (cad4ai mutate) seeds faults into them (catch rate).

    python benchmark/faults/test_models.py [--out DIR] [--mutate] [--keep]

Rows are laid out with cadtools.layout (layout / even), so the models also show the craftsman's layout in use.
"""
import argparse
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "viewer")))
sys.dont_write_bytecode = True
import cadquery as cq  # noqa: E402

from cadtools.layout import even, layout  # noqa: E402
from cadtools.routing import Router  # noqa: E402


def zb(x, y, z0, z1, cx=0, cy=0):
    return cq.Workplane("XY").box(x, y, z1 - z0).translate((cx, cy, (z0 + z1) / 2))


def cyl_x(r, x0, x1, y, z):
    return cq.Workplane("YZ").circle(r).extrude(x1 - x0).translate((x0, y, z))


def cyl_y(r, y0, y1, x, z):
    return cq.Workplane("XZ").circle(r).extrude(-(y1 - y0)).translate((x, y0, z))


def cyl_z(r, z0, z1, x, y):
    return cq.Workplane("XY").circle(r).extrude(z1 - z0).translate((x, y, z0))


def machine():
    """A linear axis: bed, end blocks, rails, carriage on a slide, motor with its cable from a terminal box, a hose
    along the bed clear of the carriage, every bracket screwed."""
    it = [("BED", zb(900, 240, 0, 30))]
    for k, x in enumerate((-430, 430)):
        it.append((f"END_{k + 1}", zb(40, 240, 30, 130, x)))
        it += [(f"SCREW_END_{k + 1}_{i}", cyl_z(4, 20, 60, x, y)) for i, y in enumerate((-80, 80))]
    it.append(("CARRIAGE", zb(180, 140, 30, 110)))
    it.append(("MOTOR", cyl_x(45, -580, -450, 0, 80)))
    it.append(("MOTOR_FLANGE", zb(10, 120, 30, 140, -455)))
    it += [(f"SCREW_FL_{i}", cyl_x(3, -465, -430, y, 120)) for i, y in enumerate((-40, 40))]
    it.append(("TERMINAL_BOX", zb(80, 80, 0, 110, -540, -170)))
    # the motor cable is planned by the router: from the top of the terminal box into the motor, around the rest
    r = Router(grid=10, bounds=(-700, -300, 0, 500, 200, 250))
    for n, w in it:
        if n not in ("TERMINAL_BOX", "MOTOR"):
            r.obstacle(n, w)
    cable = r.add("CABLE_M", (-540, -170, 110), (-540, 0, 80), d=8, medium="power", clearance=5,
                  connects=["TERMINAL_BOX", "MOTOR"])
    r.solve()
    assert cable.ok, r.report()
    it.append(("CABLE_M", cable.solid()))
    # a hose along the bed, 19 mm clear of the carriage, in screwed clips with a hole for it
    it.append(("HOSE_1", cyl_x(6, -300, 300, 95, 36)))
    it += [(f"CLIP_{i}", zb(16, 40, 30, 50, x, 95).cut(cyl_x(6, x - 10, x + 10, 95, 36)))
           for i, x in enumerate((-250, 0, 250))]
    it += [(f"SCREW_CLIP_{i}", cyl_z(2, 25, 46, x, 108)) for i, x in enumerate((-250, 0, 250))]
    parts = {"SCREW_": {"type": "fastener"}, "CARRIAGE": {"motion": "slide"}, "MOTOR": {"kind": "motor"},
             "MOTOR_FLANGE": {"held_by": [{"part": "BED", "using": "weld"}]},
             "CABLE_M": {"medium": "power", "connects": ["MOTOR", "TERMINAL_BOX"]},
             "CLIP_": {"held_by": [{"part": "BED", "using": "screw"}]}}
    return it, parts, {}


def furniture():
    """A cabinet: sides, top and bottom screwed, shelf on screwed cleats, a drawer with free travel, a door that
    opens 90 deg, back boards laid out from the edges."""
    W, D, H, T = 600, 500, 900, 18
    it = [("SIDE_L", zb(T, D, 0, H, -W / 2 + T / 2)), ("SIDE_R", zb(T, D, 0, H, W / 2 - T / 2)),
          ("BOTTOM", zb(W - 2 * T, D, 80, 80 + T)), ("TOP", zb(W - 2 * T, D, H - T, H))]
    for nm, z in (("BOTTOM", 80 + T / 2), ("TOP", H - T / 2)):
        for s, x0, x1 in (("L", -W / 2 + 4, -W / 2 + 40), ("R", W / 2 - 40, W / 2 - 4)):
            it += [(f"SCREW_{nm}_{s}{i}", cyl_x(2, x0, x1, y, z)) for i, y in enumerate((-180, 180))]
    xi = W / 2 - T
    it += [("CLEAT_L", zb(30, D - 40, 480, 500, -xi + 15)), ("CLEAT_R", zb(30, D - 40, 480, 500, xi - 15))]
    it += [("SCREW_CL_L", cyl_x(2, -W / 2 + 4, -xi + 20, 0, 490)), ("SCREW_CL_R", cyl_x(2, xi - 20, W / 2 - 4, 0, 490))]
    it.append(("SHELF", zb(2 * xi, D - 40, 500, 518)))
    it += [("SCREW_SH_L", cyl_z(2, 488, 515, -xi + 15, 0)), ("SCREW_SH_R", cyl_z(2, 488, 515, xi - 15, 0))]
    # back boards: a row laid out from both edges (no sliver)
    for k, (a, b) in enumerate(layout(W, 120, min_piece=60)):
        it.append((f"BACK_{k + 1}", zb(b - a, 8, 0, H, -W / 2 + (a + b) / 2, D / 2 + 4)))
        it.append((f"SCREW_BK_{k + 1}", cyl_y(1.5, D / 2 - 10, D / 2 + 6, -W / 2 + (a + b) / 2, H - 9)))
    it.append(("DRAWER", zb(2 * xi - 4, D - 60, 98, 240, 0, -30)))
    it.append(("DOOR", zb(W, T, 260, H - 30, 0, -D / 2 - T / 2 - 1)))
    parts = {"SCREW_": {"type": "fastener"}, "DRAWER": {"motion": {"type": "slide", "axis": "Y"}},
             "DOOR": {"motion": {"type": "hinge", "axis": "Z", "origin": [-W / 2, -D / 2 - 1, 500]}}}
    return it, parts, {}


def building():
    """A wall with a window opening and two penetrations (water, power) each with its own hole, a deck with a
    railing whose balusters are laid out evenly to the rule set, cladding boards laid out from the edges."""
    wall = zb(2400, 200, 0, 2600).cut(zb(1200, 220, 800, 2200, -500))
    wall = wall.cut(cyl_y(10, -110, 110, 800, 400))
    # the water pipe is planned by the router; its passage through the wall is the router's cutter, not a hand hole
    r = Router(grid=10, bounds=(0, -600, 0, 1200, 600, 1000))
    r.obstacle("WALL", wall)
    r.passable("WALL")
    pipe = r.add("PIPE_W", (600, -250, 400), (600, 140, 400), d=32, medium="water", clearance=4,
                 connects=["BOILER", "TAP"])
    r.solve()
    assert pipe.ok and pipe.cutters.get("WALL"), r.report()
    for c in pipe.cutters["WALL"]:
        wall = wall.cut(c)
    it = [("GROUND", zb(4000, 3000, -100, 0)), ("WALL", wall),
          ("PIPE_W", pipe.solid()), ("CABLE_P", cyl_y(6, -130, 130, 800, 400)),
          ("BOILER", zb(300, 300, 250, 550, 600, -250)), ("SOCKET", zb(80, 40, 360, 440, 800, -120)),
          ("TAP", zb(80, 80, 360, 440, 600, 140)), ("DB_BOX", zb(80, 80, 360, 440, 800, 140))]
    deck = zb(2400, 1000, 0, 120, 0, 700)
    it.append(("DECK", deck))
    xs = even(2400, 50, max_gap=100)
    it += [(f"BALUSTER_{k + 1}", zb(50, 50, 120, 1100, -1200 + x, 1150)) for k, x in enumerate(xs)]
    it.append(("HANDRAIL", zb(2400, 80, 1100, 1150, 0, 1150)))
    it += [(f"SCREW_BAL_{k + 1}", cyl_z(4, 80, 160, -1200 + x, 1150)) for k, x in enumerate(xs)]
    it += [(f"SCREW_HR_{k + 1}", cyl_z(4, 1060, 1140, -1200 + x, 1150)) for k, x in enumerate(xs)]
    for k, (a, b) in enumerate(layout(2400, 140, anchors=(700, 1700), min_piece=70)):
        it.append((f"CLAD_{k + 1}", zb(b - a, 20, 2600, 2620, -1200 + (a + b) / 2, 0)))
        it.append((f"SCREW_CLAD_{k + 1}", cyl_z(2, 2580, 2615, -1200 + (a + b) / 2, 0)))
    parts = {"SCREW_": {"type": "fastener"}, "BALUSTER_": {"kind": "baluster"},
             "WALL": {"held_by": [{"part": "GROUND", "using": "rests"}]},
             "DECK": {"held_by": [{"part": "GROUND", "using": "rests"}]},
             "BOILER": {"kind": "boiler", "needs": ["water"], "held_by": [{"part": "WALL", "using": "glue"}]},
             "PIPE_W": {"medium": "water", "through": ["WALL"], "connects": ["BOILER", "TAP"]},
             "CABLE_P": {"medium": "power", "through": ["WALL"], "connects": ["SOCKET", "DB_BOX"]},
             "SOCKET": {"held_by": [{"part": "WALL", "using": "glue"}]},
             "TAP": {"held_by": [{"part": "WALL", "using": "glue"}]},
             "DB_BOX": {"held_by": [{"part": "WALL", "using": "glue"}]}}
    return it, parts, {"rulesets": ["railing"]}


MODELS = {"machine": machine, "furniture": furniture, "building": building}


def save(name, out):
    from cadtools import native
    from cadtools.parts import apply_colors
    items, parts, top = MODELS[name]()
    a = cq.Assembly(name=name)
    for n, w in items:
        a.add(w, name=n)
    apply_colors(a)
    folder = native.save(a, os.path.join(out, name + ".cad4ai"))
    with open(os.path.join(out, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump({**top, "parts": parts}, f, indent=1)
    if any("motion" in v for v in parts.values()):
        from cadtools import motion
        motion.generate(folder, force=True)
    return folder


NEW = {"unfastened", "path_in_opening", "path_across_motion", "path_out_of_zone", "path_through_rigid",
       "shared_passage", "sliver", "accidental_gap", "missing_connection", "unproved_relation", "motion_blocked",
       "service_blocked", "rule_broken", "undeclared_contact", "check_failed"}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--mutate", action="store_true")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    out = a.out or tempfile.mkdtemp(prefix="cad4ai_tm_")
    os.makedirs(out, exist_ok=True)
    os.environ.setdefault("CAD4AI_HOME", os.path.join(out, "home"))
    from cadtools.insight import inspector, mutate
    total_new, tot_m, tot_c = 0, 0, 0
    for name in MODELS:
        if a.only and name not in a.only:
            continue
        t = time.time()
        folder = save(name, out)
        r = inspector.run(folder, level=1)
        new = [x for x in r["findings"] if x["kind"] in NEW]
        total_new += len(new)
        print(f"{name:10s} {r['solids']} solids, {time.time() - t:.0f} s, findings {len(r['findings'])}, "
              f"of the contract layer {len(new)}")
        for x in r["findings"]:
            print(f"    {'*' if x['kind'] in NEW else ' '} {x['kind']}: {', '.join(x['parts'][:4])} - {x['cause'][:110]}")
        if a.mutate:
            m = mutate.run(folder)
            tot_m += m["mutations"]
            tot_c += m["caught"]
            print(f"    mutate: {m['caught']}/{m['mutations']} {m['by_class']} n/a {m['not_applicable']}")
            for x in m["missed"]:
                print(f"      missed {x['class']} {x['part']} {x.get('error', '')}")
    print(f"\nfalse alarms of the contract layer on the clean models: {total_new}")
    if a.mutate and tot_m:
        print(f"mutation catch rate: {tot_c}/{tot_m} = {tot_c / tot_m:.0%}")
    print(f"models in {out}")


if __name__ == "__main__":
    main()
