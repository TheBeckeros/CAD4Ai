"""Gas springs (struts) for lids, flaps, folding beds: the size that opens and holds, drawn as tube and rod, telescoping with the motion.

    from cadtools import gas
    g = gas.find(weight=42000, angles=(0, 85), body=(60, -160), lid=(210, -10), pair=2)   # the lid's moment about its hinge when level [Nmm]
    # .. body=((20, 120), (-260, -120)), lid=((80, 260), -10): the studs may move in these ranges, it finds them: g.body, g.lid
    print(g.text())                                          # force, stroke, hands' force over the way, where it opens by itself
    g.add_to(assy, "STRUT_L", hinge=(0, 20, 400), out=(1, 0, 0), up=(0, 0, 1), ends=("BOX", "LID"), angle=0)

weight  `cad4ai effort M` says it (a lid level, without springs); angles: closed and open above level [deg]
body    the fixed ball stud from the hinge: (out along the closed level lid, up) [mm]; lid: the stud on the lid: (along it from the hinge, off it) [mm]
pair    how many of them work together

A gas spring pushes nearly the same all the way: its force grows by about a third from extended to pressed in, loses 2 % each 6 degrees below 20 and about
10 % in its life. Rods and tubes 6/15, 8/18, 10/22, 14/28 as makers commonly sell them, from general knowledge: take the exact length from the maker's list."""
import math

SIZES = ((6, 15, 40, 400, 150), (8, 18, 100, 750, 250), (10, 22, 150, 1200, 400), (14, 28, 250, 2500, 500))      # rod, tube, least and most N, longest stroke
FORCES = (50, 80, 100, 120, 150, 200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 800, 900, 1000, 1200, 1500, 1800, 2100, 2500)
STROKES = (20, 40, 60, 80, 100, 120, 150, 160, 180, 200, 220, 250, 300, 350, 400, 500)
GROWS = 0.33                         # how much more it pushes when pressed in
FITTINGS = 2 * 22.0 + 25.0           # ball sockets at both ends, guide and piston inside [mm]


class Gas:
    """.force [N] extended, .stroke, .long (between the balls, extended), .short; .rows [(angle, length, N, moment of the lid, of the springs, hand N)]"""

    def __init__(self, rod, tube, force, stroke, **k):
        self.rod, self.tube, self.force, self.stroke = rod, tube, float(force), float(stroke)
        self.long, self.short = 2 * stroke + FITTINGS, stroke + FITTINGS
        self.why, self.rows, self.pair = [], [], 1
        self.__dict__.update(k)

    @property
    def rate(self):
        return self.force * GROWS / self.stroke

    def push(self, L):
        return self.force + self.rate * (self.long - L) if L <= self.long + 1e-6 else 0.0

    @property
    def code(self):
        return f"Gas spring {self.rod:g}/{self.tube:g} stroke {self.stroke:g} length {self.long:g} F1 {self.force:g} N"

    def text(self):
        L = [f"{self.pair}x {self.code}, pressed in {self.short:g} mm and {self.push(self.short):.0f} N"]
        if self.rows:
            L.append(f"  studs: body {self.body}, lid {self.lid} from the hinge")
            a, b = self.rows[0], self.rows[-1]
            free = next((r[0] for r in self.rows if r[5] < 0), None)
            L.append(f"  {a[1]:.0f} mm closed, {b[1]:.0f} mm open; at the far edge a hand lifts {max(0, a[5]):.0f} N closed" + (f", from {free:.0f} deg it opens by itself" if free is not None else ", it never opens by itself")
                     + f", {max(0, -b[5]):.0f} N to pull it shut from open")
        return "\n".join(L + [f"  WRONG: {w}" for w in self.why])

    def place(self, at, to, ends, name):
        """(tube, rod) between two ball centres in the model; `name` = what the tube will be called, the rod is name + "_ROD"."""
        import cadquery as cq
        from .parts import _frame, _rot, _unit
        L = math.dist(at, to)
        if not self.short - .5 <= L <= self.long + .5:
            raise ValueError(f"the studs are {L:.1f} mm apart, the spring reaches from {self.short:g} to {self.long:g}")
        up = _unit(tuple(b - a for a, b in zip(at, to)))
        fr = _frame(up)
        x = _rot((1.0, 0.0, 0.0), *fr) if fr else (1.0, 0.0, 0.0)
        cyl = lambda d, a, b: cq.Workplane(origin=(0, 0, a)).circle(d / 2).extrude(b - a)  # noqa: E731
        body = self.stroke + 25.0
        eye = lambda z: cq.Workplane("XY").sphere(7.0).translate((0, 0, z)).cut(cq.Workplane("XZ", origin=(0, 20, z)).circle(4.0).extrude(40))  # noqa: E731
        tube = eye(0).union(cyl(8, 5, 22)).union(cyl(self.tube, 22, 22 + body).faces("<Z or >Z").edges().fillet(1.2)).cut(cyl(self.rod + .3, 22 + 8, 200 + body * 2))
        rod = eye(L).union(cyl(8, L - 22, L - 5)).union(cyl(self.rod, max(31.0, L - 22 - self.stroke - 20), L - 22))
        loc = cq.Location(cq.Plane(origin=tuple(at), xDir=x, normal=up))
        k = lambda v: [round(float(q), 5) for q in v]  # noqa: E731
        s = {"kind": "gas", "at": k(at), "to": k(to), "x": k(x), "d": self.rod, "D": self.tube, "nt": 1, "R": round(self.rate, 5), "F0": self.force, "L0": self.long, "Ln": self.short, "Lc": self.short,
             "ends": [str(e) for e in ends], "rod": name + "_ROD"}
        out = []
        for w, more in ((tube, {"spring": s}), (rod, {"spring_rod": name})):
            q = cq.Workplane(obj=w.val().located(loc))
            q._cad4ai_std = {"standard": self.code, "type": "spring", "item": self.code + (f" [{name}]" if self.pair > 1 else ""), "material": "S235", **more}
            out.append(q)
        return out

    def add_to(self, assy, name, hinge, out, up, ends, angle):
        """Both parts into an assembly: the hinge's point in the plane of this spring, `out` along the level lid and `up`; the lid drawn at `angle` [deg]."""
        a = math.radians(angle)
        (bx, bz), (lx, lz) = self.body, self.lid
        p = lambda x, z: tuple(h + x * o + z * u for h, o, u in zip(hinge, out, up))  # noqa: E731
        for w, n in zip(self.place(p(bx, bz), p(lx * math.cos(a) - lz * math.sin(a), lx * math.sin(a) + lz * math.cos(a)), ends, name), (name, name + "_ROD")):
            assy.add(w, name=n)
        return assy


def _lever(body, lid, deg):
    """(distance of the studs, lever arm of the spring about the hinge: opening is positive)."""
    a = math.radians(deg)
    x, z = lid[0] * math.cos(a) - lid[1] * math.sin(a), lid[0] * math.sin(a) + lid[1] * math.cos(a)
    dx, dz = x - body[0], z - body[1]
    L = math.hypot(dx, dz)
    return L, (x * dz - z * dx) / L


def find(weight, angles, body, lid, pair=1, edge=None, hold=1.15):
    """The spring, and where its studs go. body = (x, z), lid = (along, off): numbers, or (from, to) for a stud that may be moved. It holds the open lid with
    `hold` times its moment and asks as little of the hand as it can, both ways. edge: from the hinge to where a hand takes the lid [mm]."""
    import itertools
    many = lambda v: [float(v)] if not isinstance(v, (tuple, list)) else [v[0] + (v[1] - v[0]) * i / 8 for i in range(9)]  # noqa: E731
    deg = [angles[0] + (angles[1] - angles[0]) * i / 24 for i in range(25)]
    M = [weight * math.cos(math.radians(d)) for d in deg]
    best, reach = None, None
    for bx, bz, lx, lz in itertools.product(many(body[0]), many(body[1]), many(lid[0]), many(lid[1])):
        at = [_lever((bx, bz), (lx, lz), d) for d in deg]
        lo, hi, arm = min(q[0] for q in at), max(q[0] for q in at), at[-1][1]
        if arm <= 0:
            continue
        hand = edge or 1.6 * abs(lx)
        for stroke in STROKES:
            long, short = 2 * stroke + FITTINGS, stroke + FITTINGS
            miss = max(0.0, hi - long) + max(0.0, short - lo)      # it has to reach open, and go in closed
            if reach is None or miss < reach[0]:
                reach = (miss, lo, hi)
            if miss > 0:
                continue
            need = hold * M[-1] / (pair * arm * (1 + GROWS * (long - at[-1][0]) / stroke))
            for F in [f for f in FORCES if f >= need][:3]:
                size = next(((r, t) for r, t, a, b, s in SIZES if a <= F <= b and stroke <= s), None)
                if size is None:
                    continue
                g = Gas(*size, F, stroke)
                T = [pair * g.push(L) * a for L, a in at]
                left = [(m - t) / hand for m, t in zip(M, T)]
                worst = max(map(abs, left))
                score = worst + .01 * F + .1 * (long - hi) + max(0.0, 5 - left[0])      # shut it stays shut without a latch
                if best is None or score < best[0]:
                    g.rows, g.pair, g.body, g.lid = [(d, L, g.push(L), m, t, h) for d, (L, _), m, t, h in zip(deg, at, M, T, left)], pair, (round(bx, 1), round(bz, 1)), (round(lx, 1), round(lz, 1))
                    best = (score, g, worst)
    if best is None:
        if reach is None:
            raise ValueError("open, the spring's line passes on the wrong side of the hinge: it would pull the lid shut; move the body's stud away from the hinge, down or back")
        raise ValueError(f"the studs go from {reach[1]:.0f} to {reach[2]:.0f} mm: no gas spring has that reach (extended it is at most twice its stroke and {FITTINGS:g} mm, pressed in its stroke "
                         f"and {FITTINGS:g}): a stud nearer the hinge on the lid, or further from it on the body; give ranges, body=((20, 120), (-260, -120)), and it is found")
    g = best[1]
    if best[2] > 150:
        g.why.append(f"{best[2]:.0f} N at the edge somewhere on the way: move the stud on the body or on the lid")
    if min(r[4] for r in g.rows) < 0:
        g.why.append("near closed it pushes the lid shut (its line passes behind the hinge): wanted for a lid that stays closed, else move the body's stud")
    return g
