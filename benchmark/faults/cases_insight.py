"""Seeded faults of the insight inspector (docs/senior), every kind in two different trades: a fault model and its
correct control. Registered from cases.py (add / zb come from there)."""
import cadquery as cq

from cases import add  # noqa: E402  (cases.py imports this module at its end)


def zb(x, y, z0, z1, cx=0, cy=0):
    return cq.Workplane("XY").box(x, y, z1 - z0).translate((cx, cy, (z0 + z1) / 2))


def bx(x, y, z, at):
    return cq.Workplane("XY").box(x, y, z).translate(at)


GROUND = ("GROUND", zb(1200, 600, -10, 0))


def kinds(R, kind):
    return "; ".join(f"{x['kind']} {', '.join(x['parts'][:3])}" for x in R["inspect"]["findings"] if x["kind"] == kind)


def reg(id, trade, source, kind, build):
    add(id, f"insight / {trade}: {source}", "inspect", build, lambda R, good: kinds(R, kind), tools=("inspect",))


# ---- island: a group touching only itself
def _guard(good):          # machine guard: posts touch only the top rail, 5 mm above the frame
    z0 = 0 if good else 5
    it = [GROUND, ("RAIL", zb(400, 10, 205, 215))] + [(f"POST_{k}", zb(8, 8, z0, 205, -150 + 150 * k)) for k in range(3)]
    return it, {}


def _railing(good):        # terrace railing: posts 10 mm above the deck, held only by handrail and bars
    z0 = 50 if good else 60
    it = [GROUND, ("DECK", zb(1000, 300, 0, 50)), ("HANDRAIL", zb(1000, 60, 1000, 1040))]
    it += [(f"RAIL_POST_{k}", zb(60, 60, z0, 1000, -450 + 300 * k)) for k in range(4)]
    return it, {}


reg("insight_guard_island", "machine", "guard posts touch only the rail", "island", _guard)
reg("insight_railing_island", "building", "railing posts above the deck", "island", _railing)


# ---- a cut that splits a part (safe_cut record)
def _hanger(good):         # building: ceiling hanger cut through by a ventilation duct
    from cadtools.insight.record import safe_cut
    duct = cq.Workplane("YZ").circle(60).extrude(600).translate((-300, 0 if not good else 300, 400)).val()
    rod = safe_cut(zb(8, 8, 0, 800).val(), [duct], target="HANGER", carriers=["DUCT"], quiet=True)
    return [GROUND, ("HANGER", rod), ("DUCT", duct)], {}


def _bracket(good):        # machine: a flat bar cut in two by a cable passage
    from cadtools.insight.record import safe_cut
    cable = cq.Workplane("XZ").circle(12).extrude(-200).translate((0 if not good else 300, -100, 100)).val()
    bar = safe_cut(zb(20, 10, 0, 300).val(), [cable], target="BAR", carriers=["CABLE"], quiet=True)
    return [GROUND, ("BAR", bar), ("CABLE", cable)], {}


reg("insight_hanger_cut", "building", "ceiling hanger cut in two by a duct", "cut_split", _hanger)
reg("insight_bracket_cut", "machine", "bar cut in two by a cable passage", "cut_split", _bracket)


# ---- a hole nothing passes through
def _holed(dx, good, name, pipe_r):
    p = zb(300, 12, 0, 300).faces("<Y").workplane(centerOption="CenterOfBoundBox").hole(2 * pipe_r + 6)
    it = [GROUND, (name, p)]
    if good:
        it.append(("ROUTE", cq.Workplane("XZ").circle(pipe_r).extrude(-300).translate((dx, -150, 150))))
    return it, {}


reg("insight_board_empty_hole", "building", "penetration in a board with no pipe", "empty_hole",
    lambda good: _holed(0, good, "BOARD", 20))
reg("insight_cover_empty_hole", "machine", "cable hole in a cover with no cable", "empty_hole",
    lambda good: _holed(0, good, "COVER", 6))


# ---- a line that ends in the air
def _line(gap, name):
    def b(good):
        g = 0 if good else gap
        it = [GROUND, ("WALL", zb(20, 200, 0, 400, -310)), ("TARGET", zb(40, 200, 0, 400, 310))]
        it.append((f"{name}_1", bx(300, 16, 16, (-150, 0, 200))))
        it.append((f"{name}_2", bx(290 - g, 16, 16, (145 - g / 2, 0, 200))))
        return it, {}
    return b


reg("insight_pipe_open_end", "building", "water pipe 1 mm short of the manifold", "open_end", _line(1.0, "PIPE"))
reg("insight_shaft_open_end", "machine", "drive line ending 3 mm before the gearbox", "open_end", _line(3.0, "SHAFT"))


# ---- duplicate parts
def _dup(name, size):
    def b(good):
        return [GROUND, (f"{name}_A", zb(*size)), (f"{name}_B", zb(*size) if not good else zb(*size[:3], size[3], 300))], {}
    return b


reg("insight_duplicate_bracket", "machine", "bracket placed twice in one place", "duplicate", _dup("BRACKET", (40, 40, 0, 40)))
reg("insight_duplicate_shelf", "furniture", "shelf board modelled twice", "duplicate", _dup("SHELF", (600, 300, 0, 18)))


# ---- pattern exception
def _feet(name, pad):
    def b(good):
        it = [GROUND]
        for k in range(6):
            x = -500 + 200 * k
            if good or k != 2:
                it += [(f"{pad}_{k}", zb(40, 40, 0, 5, x)), (f"{name}_{k}", zb(12, 12, 5, 300, x))]
            else:
                it += [(f"{name}_{k}", zb(12, 12, 0, 295, x))]
        return it, {}
    return b


reg("insight_post_without_anchor", "building", "15 posts have an anchor plate, one not", "pattern_exception",
    _feet("POST", "ANCHOR"))
reg("insight_leg_without_pad", "machine", "machine legs on levelling pads, one without", "pattern_exception",
    _feet("LEG", "PAD"))
