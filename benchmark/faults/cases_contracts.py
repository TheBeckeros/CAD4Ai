"""Fault classes T1-T9 of the part-contracts plan (docs/design/2026-12-11-part-contracts.md): every class in at least
two trades, each case a fault model and its correct twin (the control). Registered from cases.py.

The detectors read only the inspector's findings (kind + parts): a case is caught when the faulty model has a
finding of the expected kind on the expected part and the control has none."""
import cadquery as cq

from cases import add  # noqa: E402  (cases.py imports this module at its end)


def zb(x, y, z0, z1, cx=0, cy=0):
    return cq.Workplane("XY").box(x, y, z1 - z0).translate((cx, cy, (z0 + z1) / 2))


def cyl_x(r, x0, x1, y, z):
    return cq.Workplane("YZ").circle(r).extrude(x1 - x0).translate((x0, y, z))


def cyl_y(r, y0, y1, x, z):
    return cq.Workplane("XZ").circle(r).extrude(-(y1 - y0)).translate((x, y0, z))


def cyl_z(r, z0, z1, x, y):
    return cq.Workplane("XY").circle(r).extrude(z1 - z0).translate((x, y, z0))


GROUND = ("GROUND", zb(1600, 1600, -10, 0))
FAST = {"SCREW_": {"type": "fastener"}}


def finds(kind, part):
    def d(R, good):
        return "; ".join(f"{x['kind']} {', '.join(x['parts'][:3])}: {x['cause'][:80]}"
                         for x in R["inspect"]["findings"] if x["kind"] == kind and any(part in p for p in x["parts"]))
    return d


def reg(id, cls, trade, source, kind, part, build):
    add(id, f"{cls} / {trade}: {source}", "inspect", build, finds(kind, part), tools=("inspect",), cls=cls)


# ---- T1 unfastened part ------------------------------------------------------------------------------------------
def _brackets(good):        # machine: two brackets on a base plate, the second one has no screw
    it = [("BASE", zb(400, 200, 0, 10)), ("BRACKET_A", zb(40, 40, 10, 80, -100)),
          ("BRACKET_B", zb(40, 40, 10, 80, 100)), ("SCREW_M6_A", cyl_z(3, 2, 30, -100, 0))]
    if good:
        it.append(("SCREW_M6_B", cyl_z(3, 2, 30, 100, 0)))
    return it, dict(FAST)


def _shelf(good):           # furniture: a shelf laid on screwed cleats, not screwed itself
    it = [("SIDE_L", zb(18, 300, 0, 800, -309)), ("SIDE_R", zb(18, 300, 0, 800, 309)),
          ("CLEAT_L", zb(30, 280, 400, 430, -285)), ("CLEAT_R", zb(30, 280, 400, 430, 285)),
          ("SCREW_CL_L", cyl_x(2, -306, -275, 0, 415)), ("SCREW_CL_R", cyl_x(2, 275, 306, 0, 415)),
          ("SHELF", zb(600, 280, 430, 448))]
    if good:
        it += [("SCREW_SH_L", cyl_z(2, 418, 446, -285, 0)), ("SCREW_SH_R", cyl_z(2, 418, 446, 285, 0))]
    return it, dict(FAST)


reg("t1_bracket_unscrewed", "T1", "machine", "bracket stands on the base, no screw", "unfastened", "BRACKET_B",
    _brackets)
reg("t1_shelf_laid_on", "T1", "furniture", "shelf only laid on its cleats", "unfastened", "SHELF", _shelf)


# ---- T2 path outside its allowed space --------------------------------------------------------------------------
def _window(good):          # building: a cable through the window opening instead of its own penetration
    x = 400 if good else 0
    wall = zb(1000, 20, 0, 1000).cut(zb(500, 40, 300, 900))
    if good:
        wall = wall.cut(cyl_y(7, -20, 20, 400, 500))
    it = [GROUND, ("WALL", wall), ("CABLE_1", cyl_y(5, -200, 200, x, 500)),
          ("BOX_IN", zb(60, 60, 470, 530, x, -230)), ("BOX_OUT", zb(60, 60, 470, 530, x, 230))]
    return it, {}


def _carriage(good):        # machine: a hose across the travel of a carriage
    z = 160 if good else 80
    it = [("BED", zb(800, 200, 0, 20)), ("END_L", zb(20, 200, 20, 120, -390)), ("END_R", zb(20, 200, 20, 120, 390)),
          ("CARRIAGE", zb(120, 100, 20, 100)), ("PUMP", zb(80, 80, 0, 200, 200, -190)),
          ("VALVE", zb(80, 80, 0, 200, 200, 190)), ("HOSE_1", cyl_y(6, -150, 150, 200, z))]
    return it, {"CARRIAGE": {"motion": {"type": "slide", "axis": "X"}}}


def _channel(good):         # electronics: a wire declared in its channel lies outside it
    ch = zb(300, 20, 2, 12, 0, 50).cut(zb(300, 16, 4, 14, 0, 50))
    wire = cyl_x(1.5, -140, 140, 50, 6) if good else cyl_x(1.5, -140, 140, 80, 3.5)
    return [("PCB", zb(300, 200, 0, 2)), ("CHANNEL", ch), ("WIRE_1", wire)], \
        {"WIRE_1": {"within": ["CHANNEL"]}, "CHANNEL": {"role": "zone"}}


reg("t2_cable_through_window", "T2", "building", "cable through the window opening", "path_in_opening", "CABLE_1",
    _window)
reg("t2_hose_across_carriage", "T2", "machine", "hose across the travel of the carriage", "path_across_motion",
    "HOSE_1", _carriage)
reg("t2_wire_out_of_channel", "T2", "electronics", "wire outside its declared channel", "path_out_of_zone", "WIRE_1",
    _channel)


# ---- T3 path through a rigid part -------------------------------------------------------------------------------
def _pipe(good):            # machine: a cable straight through a pipe (good: laid over it, pressed 0.5 mm)
    pipe = cyl_x(20, -250, 250, 0, 60).cut(cyl_x(16, -260, 260, 0, 60))
    z = 83.5 if good else 60
    return [("FRAME", zb(600, 100, 0, 20)), ("PIPE_1", pipe), ("CABLE_1", cyl_y(4, -100, 100, 0, z))], {}


def _beam(good):            # building: a hose through a beam (good: under it, pressed 1 mm)
    z = 191 if good else 250
    return [GROUND, ("BEAM", zb(800, 100, 200, 300)), ("HOSE_1", cyl_y(10, -200, 200, 0, z))], {}


reg("t3_cable_through_pipe", "T3", "machine", "cable passes through a pipe", "path_through_rigid", "CABLE_1", _pipe)
reg("t3_hose_through_beam", "T3", "building", "hose passes through a beam", "path_through_rigid", "HOSE_1", _beam)


# ---- T4 shared passage ------------------------------------------------------------------------------------------
def _wall_pass(good):       # building: water and power through one hole
    wall = zb(1000, 100, 0, 1000)
    if good:
        wall = wall.cut(cyl_y(14, -60, 60, -200, 500)).cut(cyl_y(8, -60, 60, 200, 500))
        xp, xc = -200, 200
    else:
        wall = wall.cut(cyl_y(40, -60, 60, 0, 500))
        xp, xc = -15, 22
    return [GROUND, ("WALL", wall), ("PIPE_W", cyl_y(12, -300, 300, xp, 500)),
            ("CABLE_P", cyl_y(6, -300, 300, xc, 500))], {}


def _cover_pass(good):      # machine: a hydraulic hose and a power cable through one cover hole
    cov = zb(400, 3, 0, 300)
    if good:
        cov = cov.cut(cyl_y(7, -5, 5, -100, 150)).cut(cyl_y(4, -5, 5, 100, 150))
        xh, xc = -100, 100
    else:
        cov = cov.cut(cyl_y(15, -5, 5, 0, 150))
        xh, xc = -7, 8
    return [GROUND, ("COVER", cov), ("HOSE_H", cyl_y(6, -150, 150, xh, 150)),
            ("CABLE_E", cyl_y(3, -150, 150, xc, 150))], {}


reg("t4_water_power_one_hole", "T4", "building", "water pipe and power cable through one hole", "shared_passage",
    "WALL", _wall_pass)
reg("t4_hose_cable_one_hole", "T4", "machine", "hose and cable through one cover hole", "shared_passage", "COVER",
    _cover_pass)


# ---- T5 senseless piece -----------------------------------------------------------------------------------------
def _row(name, module, total, size_fn):
    def b(good):
        span = module * (total // module) if good else total
        it, x = [GROUND], -span / 2
        k = 1
        while x < span / 2 - 1e-6:
            w = min(module, span / 2 - x)
            it.append((f"{name}_{k}", size_fn(w, x + w / 2)))
            x += w
            k += 1
        return it, {}
    return b


reg("t5_cladding_sliver", "T5", "building", "last cladding board 12 mm wide", "sliver", "BOARD",
    _row("BOARD", 100, 1012, lambda w, cx: zb(w, 20, 0, 2000, cx)))
reg("t5_tile_sliver", "T5", "interior", "last tile of a row 10 mm wide", "sliver", "TILE",
    _row("TILE", 300, 1210, lambda w, cx: zb(w, 300, 0, 10, cx)))


def _strip(good):           # machine: a slot cut leaves a 2 mm strip of the plate (declared as 2 pieces)
    cy = 0 if good else -38
    plate = zb(200, 100, 0, 5).cut(zb(210, 20, -1, 6, 0, cy))
    return [("PLATE", plate)], {"PLATE": {"pieces": 2}}


reg("t5_plate_strip", "T5", "machine", "slot leaves a 2 mm strip of a plate", "sliver", "PLATE", _strip)


# ---- T6 accidental gap ------------------------------------------------------------------------------------------
def _panel(gap):
    def b(good):
        g = 0 if good else gap
        it = [("FRAME", zb(400, 40, 0, 400)), ("PANEL", zb(380, 3, 10, 390, 0, 20 + g + 1.5))]
        it += [(f"SCREW_{k}", cyl_y(2.5, 10, 30, x, z)) for k, (x, z) in
               enumerate([(-150, 50), (150, 50), (-150, 350), (150, 350)])]
        return it, dict(FAST)
    return b


def _cladding(gap):
    def b(good):
        g = 0 if good else gap
        it = [("BATTEN_1", zb(40, 30, 0, 2000, -300)), ("BATTEN_2", zb(40, 30, 0, 2000, 300)),
              ("CLAD_PANEL", zb(800, 10, 100, 1900, 0, 15 + g + 5))]
        it += [(f"SCREW_{k}", cyl_y(2.5, 5, 35, x, z)) for k, (x, z) in
               enumerate([(-300, 300), (300, 300), (-300, 1700), (300, 1700)])]
        return it, dict(FAST)
    return b


reg("t6_panel_off_frame", "T6", "machine", "panel screwed 2 mm off its frame", "accidental_gap", "PANEL", _panel(2.0))
reg("t6_cladding_off_batten", "T6", "building", "cladding 1.5 mm off its battens", "accidental_gap", "CLAD_PANEL",
    _cladding(1.5))


# ---- T7 missing connection ---------------------------------------------------------------------------------------
def _oven(good):            # kitchen: an appliance whose cable ends 90 mm short of it
    x0 = 290 if good else 390
    it = [("FLOOR", zb(1200, 700, -10, 0)), ("WALL", zb(1200, 20, 0, 1000, 0, -310)),
          ("OVEN", zb(600, 550, 0, 600, 0, -20)), ("SOCKET", zb(80, 20, 100, 180, 400, -290)),
          ("CABLE_OVEN", cyl_x(4, x0, 410, -290, 140))]
    return it, {"OVEN": {"kind": "appliance"}, "CABLE_OVEN": {"medium": "power"}}


def _motor(good):           # machine: a motor without its power cable
    x0 = 40 if good else 140
    it = [("BASE", zb(400, 200, 0, 10)), ("MOTOR", cyl_x(40, -100, 50, 0, 60)),
          ("TERMINAL_BOX", zb(60, 60, 10, 70, 150)), ("CABLE_M", cyl_x(4, x0, 160, 0, 40))]
    return it, {"MOTOR": {"kind": "motor"}, "CABLE_M": {"medium": "power"}}


def _tank(good):            # water: a pipe declared tank -> pump ends 90 mm from the tank
    x0 = -210 if good else -110
    it = [("FLOOR", zb(1200, 600, -10, 0)), ("TANK", cyl_z(200, 0, 600, -400, 0)),
          ("PUMP", zb(150, 150, 0, 150, 300)), ("PIPE_1", cyl_x(15, x0, 230, 0, 75))]
    return it, {"PIPE_1": {"connects": ["TANK", "PUMP"]}}


reg("t7_appliance_no_power", "T7", "kitchen", "oven cable ends 90 mm from the oven", "missing_connection", "OVEN",
    _oven)
reg("t7_motor_no_cable", "T7", "machine", "motor without its power cable", "missing_connection", "MOTOR", _motor)
reg("t7_pipe_short_of_tank", "T7", "water", "pipe ends 90 mm short of its tank", "unproved_relation", "PIPE_1", _tank)


# ---- T8 conflict in use -----------------------------------------------------------------------------------------
def _drawer(good):          # furniture: the drawer hits a chair after 150 mm
    carcass = zb(440, 480, 0, 300).cut(zb(404, 480, 100, 260, 0, -10))
    cy = -900 if good else -590
    it = [("CARCASS", carcass), ("DRAWER", zb(400, 460, 100, 258, 0, -10)), ("CHAIR", zb(400, 400, 0, 450, 0, cy))]
    return it, {"DRAWER": {"motion": "slide"}}


def _door(good):            # machine: a cabinet door swings into a pipe after ~45 deg
    cab = zb(600, 400, 0, 800).cut(zb(560, 380, 20, 780, 0, -10))
    px, py = (400, -700) if good else (0, -500)
    it = [("CABINET", cab), ("DOOR", zb(560, 20, 20, 780, 0, -210)), ("PIPE_1", cyl_z(20, 0, 800, px, py))]
    return it, {"DOOR": {"motion": {"type": "hinge", "axis": "Z", "origin": [-280, -220, 400]}}}


def _service(good):         # building: a cabinet stands in front of a control panel
    cx = 700 if good else 0
    it = [GROUND, ("WALL", zb(1000, 20, 0, 2000, 0, 10)), ("PANEL_CTRL", zb(200, 20, 800, 1000, 0, -10)),
          ("CABINET", zb(400, 400, 0, 1200, cx, -320))]
    return it, {"PANEL_CTRL": {"service": {"side": "-Y", "depth": 600}}}


reg("t8_drawer_hits_chair", "T8", "furniture", "drawer opens 150 mm, then hits a chair", "motion_blocked", "DRAWER",
    _drawer)
reg("t8_door_hits_pipe", "T8", "machine", "cabinet door hits a pipe at ~45 deg", "motion_blocked", "DOOR", _door)
reg("t8_control_covered", "T8", "building", "a cabinet in front of the control panel", "service_blocked",
    "PANEL_CTRL", _service)


# ---- T9 broken trade rule (rules are data: a named rule set or a rule in parts.json) -----------------------------
def _railing(good):         # building: baluster gaps 150 mm where the rule set allows 110
    pitch = 140 if good else 190
    it = [("DECK", zb(1200, 300, 0, 50)), ("HANDRAIL", zb(1200, 60, 1000, 1040))]
    n = int(1100 // pitch)
    it += [(f"BALUSTER_{k + 1}", zb(40, 40, 50, 1000, -550 + 20 + k * pitch)) for k in range(n)]
    return it, {"BALUSTER_": {"kind": "baluster"}}, [], {"rulesets": ["railing"]}


def _hood(good):            # kitchen: a hood 500 mm above the hob, the rule asks 650
    z0 = 860 + (650 if good else 500)
    it = [("COUNTER", zb(1200, 600, 0, 850)), ("HOB", zb(600, 500, 850, 860)), ("HOOD", zb(600, 500, z0, z0 + 300))]
    return it, {}, [], {"rules": [{"rule": "min_dist", "a": "HOB", "b": "HOOD", "min": 650,
                                   "source": "hood maker: >= 650 mm above a gas hob"}]}


reg("t9_railing_gap", "T9", "building", "railing baluster gap 150 mm > 110", "rule_broken", "BALUSTER", _railing)
reg("t9_hood_too_low", "T9", "kitchen", "hood 500 mm above the hob < 650", "rule_broken", "HOB", _hood)
