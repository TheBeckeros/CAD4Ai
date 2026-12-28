"""Springs: found for the forces and the room there is, judged, drawn as they are, and squeezed when the mechanism moves.

    from cadtools import spring
    s = spring.compression(F1=10, L1=30, F2=25, L2=20, over=8, inside=16)      # [N] at [mm]; over a rod d8, inside a bore d16
    s = spring.extension(F1=8, L1=45, F2=20, L2=60, outer=12)                  # lengths between the insides of the hooks
    s = spring.torsion(M1=50, M2=150, angle=60, over=6)                        # [Nmm]; angle = from M1 to M2; over an axle d6
    print(s.text())                                                            # rate, stresses, buckling, what is wrong
    assy.add(s.place(at=(0, 0, 4), to=(0, 0, 34), ends=("BODY", "PLUNGER")), name="SPRING")     # between the two seats, at that length
    s = spring.compression(d=1, D=10, n=6, L0=40, F2=25)                       # a spring that is given: d wire, D middle of the wire, n turns

`ends`: the parts the spring sits on, first the one at `at`: when they move, the viewer squeezes the spring and `cad4ai motion` says its length and force
over the travel, and when it would be pressed solid. A spring lies in parts.json with its designation by itself.

Rates are Hooke's law for a coiled wire. Allowed stresses, wire strengths, seats and buckling are the usual handbook values (the practice of EN 13906 and
EN 10270, written from memory and not checked against the paid text); rate and coil formulas agree with a maker's catalogue (test_spring.py).
A real spring's force is off by about 10 %. For a life that matters, let the maker confirm it."""
import math

WIRE = (0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.25, 1.4, 1.5, 1.6, 1.8, 2.0, 2.2, 2.5, 2.8, 3.0, 3.2, 3.5, 4.0,
        4.5, 5.0, 5.5, 6.0, 6.3, 7.0, 8.0, 9.0, 10.0)
# Rm = a - b log10(d) [MPa], G, E [MPa], kg/dm3, designation, the name `core` knows its weight by
STEEL = {"SL": (1720, 660, 81500, 206000, 7.85, "EN 10270-1 SL"), "SM": (1980, 740, 81500, 206000, 7.85, "EN 10270-1 SM"),
         "SH": (2220, 820, 81500, 206000, 7.85, "EN 10270-1 SH"), "stainless": (1919, 400, 70000, 185000, 7.9, "EN 10270-3 1.4310")}
FEW = 1e4                                      # up to here a spring counts as loaded at rest


def strength(d, material="SM"):
    a, b = STEEL[material][:2]
    return a - b * math.log10(d)


def _fatigue(d, material, low, high):
    """How far below endless life (above 1: it holds): Zimmerli's limits of unpeened wire, 241 +- about 379 MPa, with Goodman's line."""
    su = 0.67 * strength(d, material)
    se = 241 / (1 - 379 / su) if su > 400 else 1.0
    a, m = (high - low) / 2, (high + low) / 2
    return 1 / max(a / se + m / su, 1e-9)


def _smooth(u, a, h):
    """Integral of a step that rises softly from 0 to 1 between a and a + h."""
    t = (u - a) / h
    return 0.0 if t <= 0 else h * (t ** 3 - t ** 4 / 2) if t < 1 else h / 2 + (u - a - h)


def rise(u, nt, L, d, ground=True):
    """Height of the wire's middle after u turns of a compression spring of length L (the viewer has the same in 12-springs.js)."""
    z0, H = (0.0, L) if ground else (d / 2, L - d)
    lay = min(1.01 * d, H / nt)
    W = lambda x: _smooth(x, .75, .5) - _smooth(x, nt - 1.25, .5)  # noqa: E731
    return z0 + lay * u + (H - lay * nt) * W(u) / W(nt)


class Spring:
    def __init__(self, kind, d, D, n, material, **k):
        self.kind, self.d, self.D, self.n, self.material = kind, d, D, n, material
        self.w, self.De, self.Di = D / d, D + d, D - d
        self.Rm, self.G, self.E, self.rho, self.wire = strength(d, material), *STEEL[material][2:]
        self.why, self.note = [], []
        self.__dict__.update(k)

    # ------------------------------------------------ what it does
    def force(self, x):
        """[N] at the length x, or [Nmm] at the turned angle x."""
        if self.kind == "compression":
            return max(0.0, self.R * (self.L0 - x))
        if self.kind == "extension":
            return self.F0 + self.R * (x - self.L0) if x > self.L0 else 0.0
        return self.R * x

    @property
    def ok(self):
        return not self.why

    @property
    def code(self):
        """The designation to order it by."""
        f = lambda x: f"{round(x, 2):g}"  # noqa: E731
        name = {"compression": "Compression", "extension": "Extension", "torsion": "Torsion"}[self.kind]
        size = f"{f(self.d)}x{f(self.D)}" + ("" if self.kind == "torsion" else f"x{f(self.L0)}")
        return f"{name} spring {size} n={f(self.n)} {self.wire}"

    @property
    def mass(self):
        """[g]"""
        return math.pi * self.d ** 2 / 4 * self.wire_length * self.rho / 1000

    @property
    def wire_length(self):
        coil = math.hypot(math.pi * self.D, self.d)
        return coil * self.nt + {"compression": 0, "extension": 1.6 * math.pi * self.D, "torsion": sum(getattr(self, "legs", (0, 0)))}[self.kind]

    def text(self):
        f = lambda x: f"{x:.3g}" if abs(x) < 100 else f"{x:.0f}"  # noqa: E731
        L = [f"{self.code}: wire d{self.d:g}, outside d{f(self.De)}, inside d{f(self.Di)}, {self.n:g} working turns ({self.nt:g} in all), {f(self.mass)} g"]
        if self.kind == "torsion":
            L.append(f"  {f(self.R)} Nmm per degree; " + "; ".join(f"{f(m)} Nmm at {f(m / self.R)} deg" for m in self.loads) + f"; at most {f(self.Mn)} Nmm at {f(self.Mn / self.R)} deg")
            L.append(f"  bending {f(self.stress)} of {f(self.allowed)} MPa; body {f(self.body_length())} mm long, closing it narrows the inside to d{f(self.Di_loaded)}")
        else:
            L.append(f"  {f(self.R)} N/mm; free {f(self.L0)} mm" + (f", {f(self.F0)} N before it opens" if self.kind == "extension" else "") + "; "
                     + "; ".join(f"{f(F)} N at {f(x)} mm" for F, x in self.loads)
                     + (f"; not below {f(self.Ln)} mm, solid at {f(self.Lc)}" if self.kind == "compression" else f"; not beyond {f(self.Ln)} mm ({f(self.Fn)} N)"))
            L.append(f"  shear {f(self.stress)} of {f(self.allowed)} MPa" + (f", pressed solid {f(self.solid)} of {f(.56 * self.Rm)}" if self.kind == "compression" else f", hooks bend {f(self.hook)} of {f(.75 * self.Rm)}"))
        if self.life is not None:
            L.append(f"  endless life with a reserve of {f(self.life)} (unpeened wire)")
        return "\n".join(L + [f"  note: {x}" for x in self.note] + [f"  WRONG: {x}" for x in self.why])

    def body_length(self, angle=0.0):
        return (self.n + 1 + angle / 360) * self.d * 1.01

    # ------------------------------------------------ how it looks
    def _path(self, x):
        """(points of the wire's middle, tangents at both ends) in the spring's own frame: along +Z, its first seat at z = 0."""
        r, d, nt = self.D / 2, self.d, self.nt
        turn = lambda u, z, r=r: (r * math.cos(2 * math.pi * u), r * math.sin(2 * math.pi * u), z)  # noqa: E731
        if self.kind == "compression":
            k = max(8, int(nt * 12))
            return [turn(nt * i / k, rise(nt * i / k, nt, x, d, self.ground)) for i in range(k + 1)]
        if self.kind == "extension":
            Lk = x - 2 * self.LH                                    # the closed body, between the outsides of its end turns
            lay = (Lk - d) / nt
            z0, k = self.LH + d / 2, max(8, int(nt * 12))
            mid = [turn(nt * i / k, z0 + lay * nt * i / k) for i in range(k + 1)]
            c = r - d / 2                                           # the middle of a loop from the inside of the hook's bend
            up = self._loop(nt, x - self.LH - d / 2, x - c, 1, r)
            down = self._loop(0, z0, c, -1, r)
            return down[::-1] + mid + up
        k = max(8, int(nt * 12))
        m = 1.01 * d
        mid = [turn(nt * i / k, d / 2 + m * nt * i / k) for i in range(k + 1)]
        return mid

    def _loop(self, u, z, c, s, r):
        """A full loop turned up from the last coil at u turns, its middle at the height c on the axis."""
        a = 2 * math.pi * u
        t = (-s * math.sin(a), s * math.cos(a))                     # the way the wire runs on
        out = []
        for q in (30, 55):                                          # it leaves the coil, inwards and up
            b = a + s * math.radians(q)
            out.append((r * math.cos(b), r * math.sin(b), z + s * r * (.04 if q == 30 else .16)))
        for q in range(12, 200, 18):
            h = math.radians(q)
            out.append((r * math.cos(h) * t[0], r * math.cos(h) * t[1], c + s * r * math.sin(h)))
        return out

    def shape(self, x=None):
        """The wire as a solid (cq.Workplane): at the length x (torsion: always unloaded), along +Z from z = 0."""
        import cadquery as cq
        from OCP.BRep import BRep_Tool
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
        x = self.L0 if x is None and self.kind != "torsion" else x
        if self.kind == "compression" and x < self.Lc - 1e-6:
            raise ValueError(f"{x:g} mm is less than the spring pressed solid ({self.Lc:g})")
        if self.kind == "extension" and x < self.L0 - 1e-6:
            raise ValueError(f"{x:g} mm is less than the free spring ({self.L0:g}): it only pulls")
        ps = [cq.Vector(*p) for p in self._path(x)]
        flat = self.kind == "torsion"
        whole = cq.Edge.makeSpline(ps)
        curve, u, v = BRep_Tool.Curve_s(whole.wrapped, 0.0, 1.0), *whole._bounds()
        k = max(1, round(self.nt / 2.5))                        # one face for forty turns is drawn as a crumpled tube: a face for every few turns
        es = [cq.Edge(BRepBuilderAPI_MakeEdge(curve, u + (v - u) * i / k, u + (v - u) * (i + 1) / k).Edge()) for i in range(k)]
        ring = cq.Wire.makeCircle(self.d / 2, whole.startPoint(), whole.tangentAt(0))
        body = cq.Solid.sweep(ring, [], cq.Wire.assembleEdges(es), True, True)
        if flat:
            for p, t, b in ((ps[0], whole.tangentAt(0) * -1, self.legs[0]), (ps[-1], whole.tangentAt(1), self.legs[1])):
                if b:
                    body = body.fuse(cq.Solid.makeCylinder(self.d / 2, b, p, t))
        if self.kind == "compression" and self.ground:
            R = self.De
            body = cq.Workplane(obj=body).intersect(cq.Workplane().circle(R).extrude(x)).val()
        sol = body.Solids()
        return cq.Workplane(obj=sol[0] if len(sol) == 1 else body)

    def place(self, at=(0, 0, 0), to=None, ends=None, up=None, turn=0.0):
        """The spring between two points in the model: from `at` to `to` (compression: its seats; extension: the insides of its hooks); torsion: its axis
        starts at `at` along `up`. ends = (part at `at`, part at `to`) that carry it along. turn [deg] about its own axis."""
        import cadquery as cq
        from .parts import _frame, _rot, _unit
        x = None
        if self.kind == "torsion":
            up = _unit(up or (0, 0, 1))
        else:
            if to is None:
                raise ValueError("place(at, to): the two points the spring sits between")
            x = math.dist(at, to)
            up = _unit(tuple(b - a for a, b in zip(at, to)))
        fr = _frame(up)
        ex = _rot((1.0, 0.0, 0.0), *fr) if fr else (1.0, 0.0, 0.0)
        if turn:
            ex = _rot(ex, up, math.radians(turn))
        w = cq.Workplane(obj=self.shape(x).val().located(cq.Location(cq.Plane(origin=tuple(at), xDir=ex, normal=up))))
        k = lambda v: [round(float(q), 5) for q in v]  # noqa: E731
        s = {"kind": self.kind, "at": k(at), "to": k(to if to is not None else [a + b * self.body_length() for a, b in zip(at, up)]), "x": k(ex), "d": self.d,
             "D": round(self.D, 4), "nt": self.nt, "R": round(self.R, 5)}
        if self.kind == "compression":
            s.update(L0=round(self.L0, 3), Ln=round(self.Ln, 3), Lc=round(self.Lc, 3), ground=self.ground)
        elif self.kind == "extension":
            s.update(L0=round(self.L0, 3), Ln=round(self.Ln, 3), F0=round(self.F0, 3), hook=round(self.LH, 3))
        else:
            s.update(M1=round(self.loads[0], 3), Mn=round(self.Mn, 3), legs=list(self.legs))
        if ends:
            s["ends"] = [str(e) for e in ends]
        w._cad4ai_std = {"standard": self.code, "type": "spring", "material": "stainless spring steel" if self.material == "stainless" else "spring steel", "spring": s}
        return w


def _best(found, what):
    """The lightest that is right in every respect, not too tight and not too soft a coil; else the least wrong."""
    if not found:
        raise ValueError(f"no wire from {WIRE[0]:g} to {WIRE[-1]:g} mm gives {what}: more room, or less force")
    return min(found, key=lambda s: (len(s.why), s.mass * (1 + abs(math.log(s.w / 8))) * (1 + (s.n / 20) ** 2) * (1.4 if s.note else 1)
                                       * (1.3 if s.kind == "extension" and s.F0 < .08 * s.loads[-1][0] else 1)))


def _room(D, d, over, inside, outer, grow=0.0):
    """Does the coil go over the rod and into the bore, with the play a coil needs? -> what is wrong"""
    play = max(0.2, 0.03 * D)
    out = []
    if over and D - d < over + play:
        out.append(f"inside d{D - d:.3g} does not go over d{over:g} (needs {play:.2g} mm)")
    room = min(x for x in (inside - play if inside else math.inf, outer or math.inf))
    if D + d + grow > room + 1e-9:
        out.append(f"outside d{D + d + grow:.3g} has no room in d{inside or outer:g}")
    return out


def compression(F2=None, L2=None, F1=None, L1=None, over=None, inside=None, outer=None, material="SM", cycles=1.0, ground=None, guided=None,
                d=None, D=None, n=None, L0=None, seat=0.5):
    """Force F2 at the shorter length L2, F1 at L1; without F1 give L0 (or a free length of 1.4 L2 is taken). over: a rod through it, inside: the bore round
    it, outer: greatest outside diameter [mm]. cycles: over 10 000 it is judged for endless life. guided: stays straight on its rod or in its bore (by
    itself when one is given). seat: 0.5 both ends held flat, 0.7 one end can tilt, 1 both can. d + D + n + L0: judge the spring you have."""
    G = STEEL[material][2]
    guided = bool(over or inside) if guided is None else guided
    if d and D and n:
        if not L0:
            raise ValueError("a given spring needs its free length L0 too")
        R = G * d ** 4 / (8 * D ** 3 * n)
        x = [(F, L0 - F / R) for F in (F1, F2) if F] or [(R * (L0 - x), x) for x in (L1, L2) if x]
        return _compression(d, D, n, L0, x, material, cycles, d >= 1 if ground is None else ground, guided, seat, over, inside, outer)
    if not F2 or not L2:
        raise ValueError("compression(F2=, L2=, F1=, L1=): the force at the shortest working length, and one at a longer")
    if F1 is not None and L1:
        R = (F2 - F1) / (L1 - L2)
        if R <= 0:
            raise ValueError("a compression spring pushes harder when it is shorter: F2 > F1 at L2 < L1")
        L0 = L1 + F1 / R
    else:
        L0 = L0 or 1.4 * L2
        R = F2 / (L0 - L2)
    found, x = [], [(F1, L1)] * (F1 is not None and L1 is not None) + [(F2, L2)]
    for w in WIRE if not d else (d,):
        for q in range(4, 61):                            # turns by halves
            k = n or q / 2
            m = (G * w ** 4 / (8 * R * k)) ** (1 / 3)
            if 3.5 <= m / w <= 20 and (k + 2) * w < L2:
                s = _compression(w, round(m, 2), k, L0, x, material, cycles, w >= 1 if ground is None else ground, guided, seat, over, inside, outer)
                found.append(s)
            if n:
                break
    return _best(found, f"{F2:g} N at {L2:g} mm")


def _compression(d, D, n, L0, loads, material, cycles, ground, guided, seat, over, inside, outer):
    s = Spring("compression", d, D, n, material, L0=L0, ground=ground, life=None)
    s.nt = n + 2
    s.R = s.G * d ** 4 / (8 * D ** 3 * n)
    s.loads = [(s.force(x), x) for _, x in loads]
    s.Lc = s.nt * d if ground else (s.nt + 1) * d
    s.Ln = s.Lc + n * (0.0015 * D * D / d + 0.1 * d) * (1.5 if cycles > FEW else 1)
    s.Fn = s.force(s.Ln)
    tau = lambda F: 8 * D * F / (math.pi * d ** 3)  # noqa: E731
    k = (s.w + .5) / (s.w - .75)
    worst = min(x for _, x in s.loads)
    s.stress, s.allowed, s.solid = tau(s.force(worst)), .5 * s.Rm, tau(s.R * (L0 - s.Lc))
    if s.stress > s.allowed:
        s.why.append(f"it sets: {s.stress:.0f} MPa at {worst:g} mm, the wire takes {s.allowed:.0f}")
    if s.solid > .56 * s.Rm:
        s.note.append(f"must not be pressed solid ({s.solid:.0f} MPa, {.56 * s.Rm:.0f} allowed): a stop has to end the travel before {s.Lc:.3g} mm")
    if worst < s.Ln - 1e-6:
        s.why.append(f"its turns touch: {worst:g} mm, not below {s.Ln:.3g}")
    if cycles > FEW:
        s.life = _fatigue(d, material, k * tau(s.force(max(x for _, x in s.loads))) if len(s.loads) > 1 else 0, k * s.stress)
        if s.life < 1.1:
            s.why.append(f"it tires: reserve {s.life:.2f} for endless life, 1.1 wanted")
    if not 4 <= s.w <= 16:
        s.why.append(f"D/d = {s.w:.3g}: coils are wound between 4 and 16")
    if n < 2:
        s.why.append("fewer than 2 working turns: its rate cannot be relied on")
    q = s.G / s.E                                           # how far it can be pressed before it bows out
    root = 1 - (1 - q) / (.5 + q) * (math.pi * D / (seat * L0)) ** 2
    s.buckles = None if root < 0 else L0 * (1 - .5 / (1 - q) * (1 - math.sqrt(root)))
    if s.buckles and worst < s.buckles:
        (s.note if guided else s.why).append(f"it bows out below {s.buckles:.3g} mm" + (": it needs its rod or bore over the whole length" if guided else ": put it on a rod or in a bore, or take a wider one"))
    m = (L0 - d) / n
    s.why += _room(D, d, over, inside, outer, .1 * max(0, m * m - .8 * m * d - .2 * d * d) / D)
    return s


def extension(F2=None, L2=None, F1=None, L1=None, outer=None, material="SM", cycles=1.0, d=None, D=None, n=None, F0=None):
    """Force F2 at the longer length L2, F1 at L1, lengths between the insides of the hooks. Full loops on both ends, turns wound closed with a preload."""
    if d and D and n:
        f = _extension(d, D, n, F0, [(F, None) for F in (F1, F2) if F], [x for x in (L1, L2) if x], material, cycles, outer)
        return f
    if not (F2 and L2 and L1) or F1 is None or F2 <= F1 or L2 <= L1:
        raise ValueError("extension(F1=, L1=, F2=, L2=): two forces at two lengths, the greater at the longer")
    R, found = (F2 - F1) / (L2 - L1), []
    for w in WIRE if not d else (d,):
        for q in range(4, 121):
            k = q / 2
            m = (STEEL[material][2] * w ** 4 / (8 * R * k)) ** (1 / 3)
            if not 3.5 <= m / w <= 20:
                continue
            m = round(m, 2)
            free = (k + 1) * w * 1.01 + 2 * (1.85 * m / 2 - w)
            pre = F1 - R * (L1 - free)                       # the preload that puts F1 at L1
            t0 = 8 * m * pre / (math.pi * w ** 3)
            top = (.135 - .00625 * m / w) * strength(w, material)
            if free > L1 or t0 < 0 or t0 > top:
                continue
            found.append(_extension(w, m, k, pre, [], [L1, L2], material, cycles, outer))
    return _best(found, f"{F1:g} N at {L1:g} and {F2:g} N at {L2:g} mm with a preload that can be wound")


def _extension(d, D, n, F0, forces, lengths, material, cycles, outer):
    s = Spring("extension", d, D, n, material, life=None)
    s.nt = n
    s.R = s.G * d ** 4 / (8 * D ** 3 * n)
    tau = lambda F: 8 * D * F / (math.pi * d ** 3)  # noqa: E731
    s.F0 = F0 if F0 is not None else .05 * s.Rm * math.pi * d ** 3 / (8 * D)
    s.LH = 1.85 * D / 2 - d
    s.L0 = (n + 1) * d * 1.01 + 2 * s.LH
    s.loads = [(s.force(x), x) for x in lengths] + [(F, s.L0 + max(0, F - s.F0) / s.R) for F, _ in forces]
    s.allowed = .45 * s.Rm
    K = (4 * s.w ** 2 - s.w - 1) / (4 * s.w * (s.w - 1))
    bend = lambda F: F * (16 * D / (math.pi * d ** 3) * K + 4 / (math.pi * d * d))  # noqa: E731
    s.Fn = min(s.allowed / tau(1), .75 * s.Rm / bend(1))
    s.Ln = s.L0 + max(0, s.Fn - s.F0) / s.R
    worst = max((F for F, _ in s.loads), default=s.Fn)
    s.stress, s.hook = tau(worst), bend(worst)
    if s.stress > s.allowed:
        s.why.append(f"it stays stretched: {s.stress:.0f} MPa, the wire takes {s.allowed:.0f}")
    if s.hook > .75 * s.Rm:
        s.why.append(f"its hooks open: {s.hook:.0f} MPa in bending, {.75 * s.Rm:.0f} allowed")
    if cycles > FEW:
        s.life = _fatigue(d, material, tau(min(F for F, _ in s.loads)), s.stress)
        s.note.append("hooks tire first and are not judged for it: for many strokes take a compression spring, or ask the maker")
        if s.life < 1.1:
            s.why.append(f"it tires: reserve {s.life:.2f} for endless life, 1.1 wanted")
    if tau(s.F0) > (.135 - .00625 * s.w) * s.Rm * 1.001:
        s.why.append(f"a preload of {s.F0:.3g} N cannot be wound ({tau(s.F0):.0f} MPa)")
    if not 4 <= s.w <= 16:
        s.why.append(f"D/d = {s.w:.3g}: coils are wound between 4 and 16")
    s.why += _room(D, d, None, None, outer)
    return s


def torsion(M2=None, M1=0.0, angle=None, over=None, inside=None, outer=None, length=None, legs=(15.0, 15.0), material="SM", cycles=1.0, d=None, D=None, n=None):
    """Moment M1 -> M2 [Nmm] over `angle` [deg], turned the way that closes the coils. over: the axle through it. legs: straight legs, pushed at their
    ends [mm]. length: room along the axle."""
    legs = tuple(float(x) for x in legs)
    if d and D and n:
        return _torsion(d, D, n, [x for x in (M1, M2) if x], legs, material, cycles, over, inside, outer, length)
    if not (M2 and angle) or M2 <= M1:
        raise ValueError("torsion(M1=, M2=, angle=): the moment before and after the turn, and the turn between them")
    R, E, found = (M2 - M1) / angle, STEEL[material][3], []
    for w in WIRE if not d else (d,):
        tight = 32 * M2 / (math.pi * w ** 3) > .7 * strength(w, material)
        if tight and not d:
            continue
        for q in range(8, 121):                              # turns by quarters: the legs come out where they are wanted
            k = q / 4
            m = (E * w ** 4 / (3667 * R) - sum(legs) / (3 * math.pi)) / k
            if m > 0 and 3.5 <= m / w <= 20:
                found.append(_torsion(w, round(m, 2), k, [M1, M2] if M1 else [M2], legs, material, cycles, over, inside, outer, length))
    return _best(found, f"{M2:g} Nmm after {angle:g} deg")


def _torsion(d, D, n, loads, legs, material, cycles, over, inside, outer, length):
    s = Spring("torsion", d, D, n, material, legs=legs, loads=loads, life=None)
    s.nt = n
    s.R = s.E * d ** 4 / (3667 * (D * n + sum(legs) / (3 * math.pi)))
    q = (s.w + .07) / (s.w - .75)
    s.allowed = .7 * s.Rm
    s.Mn = s.allowed * math.pi * d ** 3 / 32
    top = max(loads, default=s.Mn)
    s.stress = 32 * top / (math.pi * d ** 3)
    s.Di_loaded = D * n / (n + top / s.R / 360) - d
    if s.stress > s.allowed:
        s.why.append(f"it sets: {s.stress:.0f} MPa in bending, the wire takes {s.allowed:.0f}")
    if cycles > FEW:
        low = 32 * (min(loads) if len(loads) > 1 else 0) / (math.pi * d ** 3)
        s.life = _fatigue(d, material, .577 * q * low, .577 * q * s.stress)
        if s.life < 1.1:
            s.why.append(f"it tires: reserve {s.life:.2f} for endless life, 1.1 wanted")
    if over and s.Di_loaded < over * 1.05:
        s.why.append(f"closed it grips the axle: inside d{s.Di_loaded:.3g} on d{over:g}")
    if length and s.body_length(top / s.R) > length:
        s.why.append(f"{s.body_length(top / s.R):.3g} mm long when closed, there is room for {length:g}")
    if not 4 <= s.w <= 16:
        s.why.append(f"D/d = {s.w:.3g}: coils are wound between 4 and 16")
    s.why += _room(D, d, None, inside, outer)
    return s


class Balance:
    """What balance() found: .spring, .hook (height of its fixed end above the pivot), .arm (its end on the arm from the pivot), .left [Nmm] that friction
    has to hold, .rows [(angle, weight, spring, what is left)]."""

    def __init__(self, **k):
        self.__dict__.update(k)

    def text(self):
        s = self.spring
        lo, hi = min(r[4] for r in self.rows), max(r[4] for r in self.rows)
        return (f"{s.text()}\n  balance: hooked {self.hook:g} mm above the pivot and {self.arm:g} mm out on the arm it is {lo:.0f} .. {hi:.0f} mm long; "
                f"at most {self.left / 1000:.3g} of {self.weight / 1000:.3g} Nm is left for the friction of the joint (give it about {1.5 * self.left / 1000:.2g} Nm)")


def balance(weight, angles, hook, arm, outer=14.0, material="SM", across=0.0, cycles=1.0):
    """A pull spring that carries an arm or a lid in every position, as in a desk lamp. weight: the moment of the arm about its pivot when it is level
    [Nmm] (`cad4ai effort` says it); angles: (lowest, highest) of the arm above level [deg]; hook: how high above the pivot the fixed end may be, arm: how
    far out on the arm the other (each one number or (from, to) [mm]); across: the arm's hook beside its axis [mm]. The nearer the spring comes to one
    that would be of no length when free, the better it balances: a high hook, a long spring, much preload."""
    import numpy as np
    th = np.radians(np.linspace(angles[0], angles[1], 15))
    M = weight * np.cos(th)
    span = lambda v, n: [float(v)] if np.isscalar(v) else np.linspace(v[0], v[1], n).tolist()  # noqa: E731
    G, best = STEEL[material][2], None
    rows = []
    for d in WIRE:
        for w in (5, 6, 7, 8, 9.5, 11, 13):
            if d * w + d <= outer:
                n = np.arange(8, 121, 2.0)
                rows.append(np.c_[np.full(len(n), d), np.full(len(n), round(d * w, 2)), n])
    if not rows:
        raise ValueError(f"no wire makes a spring under d{outer:g}")
    q = np.concatenate(rows)
    d, D, n = q.T
    R = G * d ** 4 / (8 * D ** 3 * n)
    LH = 1.85 * D / 2 - d
    L0 = (n + 1) * d * 1.01 + 2 * LH
    Rm = np.array([strength(x, material) for x in d])
    F0 = (np.minimum(.135 - .00625 * D / d, .1) * Rm) * math.pi * d ** 3 / (8 * D)          # the preload that can be wound, a little under its limit
    K = (4 * (D / d) ** 2 - D / d - 1) / (4 * D / d * (D / d - 1))
    Fn = np.minimum(.45 * Rm * math.pi * d ** 3 / (8 * D), .75 * Rm / (16 * D / (math.pi * d ** 3) * K + 4 / (math.pi * d * d)))
    for h in span(hook, 9):
        for a in span(arm, 9):
            x, z = a * np.cos(th) - across * np.sin(th), a * np.sin(th) + across * np.cos(th)
            L = np.hypot(x, h - z)
            lever = h * x / L                                   # of the pull about the pivot
            if L.min() < 1:
                continue
            for part in (1.0, .6, .3):                          # as much preload as it takes, or less
                F = part * F0[:, None] + R[:, None] * (L[None] - L0[:, None])
                left = np.abs(F * lever[None] - M[None]).max(1)
                ok = (L0 <= L.min()) & (F.max(1) <= .97 * Fn)
                if not ok.any():
                    continue
                score = np.where(ok, left + .002 * abs(weight) * d, np.inf)      # of two as good the lighter
                k = int(score.argmin())
                if best is None or score[k] < best[0]:
                    best = (float(score[k]), h, a, k, part, L, F[k] * lever, float(left[k]))
    if best is None:
        raise ValueError("no pull spring fits between these hooks: a higher hook, one further out on the arm, or more room round it (outer)")
    _, h, a, k, part, L, T, left = best
    s = _extension(float(d[k]), float(D[k]), float(n[k]), float(part * F0[k]), [], [float(L.min()), float(L.max())], material, cycles, outer)
    return Balance(spring=s, hook=round(h, 2), arm=round(a, 2), left=left, weight=weight, rows=[(round(math.degrees(t), 1), float(m), float(x), float(x - m), float(y)) for t, m, x, y in zip(th, M, T, L)])
