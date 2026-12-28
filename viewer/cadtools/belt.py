"""Belts round their pulleys: a whole number of teeth, the distance of the axles that follows from it, the belt and its pulleys drawn tooth in groove,
and the wheels turning together.

    from cadtools import belt
    b = belt.timing("5M", [("MOTOR_PULLEY", (0, 0, 0), 20), ("BIG_PULLEY", (120, 0, 0), 60)], width=15, axis=(0, 1, 0))
    print(b.text(Nm=1.2))                               # teeth, length, exact axle distance, wrap, pull and force on the shafts
    x, y, z = b.at["BIG_PULLEY"]                        # the last wheel has moved so that the belt fits: put its shaft HERE
    assy.add(b.belt(), name="BELT"); assy.add(b.pulley("BIG_PULLEY", bore=12), name="BIG_PULLEY")
    b = belt.vee("SPA", [("A", (0, 0, 0), 100), ("B", (300, 0, 0), 250)])      # pitch diameters; belt.flat(1.5, 30, [...]) by their outside

wheels   (part name, centre, teeth | diameter[, "back"]): "back" = an idler on the smooth side, its diameter given
move     which wheel gives way ("BIG_PULLEY"; the last by default), along=(x, y, z) which way; teeth=120 or length=1250: the belt you can buy
In parts.json only the first wheel needs {"motion": "rotate"} of its own accord; the others that rotate follow it by themselves, in the right sense.

Profiles T5, T10, 2GT, 3M, 5M, 8M by their usual catalogue sizes, L, XL, H .. by the tables. What a belt transmits is in its maker's data, not here."""
import math

TEETH = {"T5": (5.0, 0.5, 2.2, 1.2, 2.65, 1.78), "T10": (10.0, 1.0, 4.5, 2.5, 5.3, 3.48), "2GT": (2.0, 0.254, 1.38, 0.75, 1.3, 0.75), "3M": (3.0, 0.381, 2.41, 1.22, 1.9, 1.15),
         "5M": (5.0, 0.5715, 3.81, 2.06, 3.2, 1.9), "8M": (8.0, 0.686, 5.6, 3.36, 5.1, 3.0)}
ALIAS = {"GT2": "2GT", "HTD3M": "3M", "HTD5M": "5M", "HTD8M": "8M", "HTD 3M": "3M", "HTD 5M": "5M", "HTD 8M": "8M"}


def _profile(kind):
    k = ALIAS.get(kind.upper(), kind.upper())
    if k in TEETH:
        return k, TEETH[k]
    from .strojtab import light as st
    q = st.timing_pulley(k, 30)
    if "belt_hs" not in q:
        raise ValueError(f"no belt sizes for {kind}: {', '.join(TEETH)}, XL, L, H")
    ht = q["belt_ht"]
    root = q["groove_w"] + 2 * ht * math.tan(math.radians(q["flank_deg"]))
    return k, (q["p"], (q["dw"] - q["da"]) / 2, q["belt_hs"], ht, root, q["groove_w"])


def path(wheels):
    """[(kind, ...)] of the pitch line round [(x, y, r)] (r below 0: the belt's back lies on it), run so that it goes round the first ones to the left:
    ("line", s, x, y, angle, length) and ("arc", s, x, y, r, angle of the way in, turn); and the whole length."""
    n, way = len(wheels), []
    for k in range(n):
        (x0, y0, r0), (x1, y1, r1) = wheels[k], wheels[(k + 1) % n]
        D = math.hypot(x1 - x0, y1 - y0)
        if D <= abs(r0 - r1) + 1e-6:
            raise ValueError(f"wheels {k + 1} and {(k + 1) % n + 1} are too close: no belt goes round them")
        way.append((math.atan2(y1 - y0, x1 - x0) + math.asin((r0 - r1) / D), math.sqrt(D * D - (r0 - r1) ** 2)))
    out, s = [], 0.0
    for k in range(n):
        x, y, r = wheels[k]
        a, b = way[k - 1][0], way[k][0]
        turn = (b - a) % (2 * math.pi) if r > 0 else -((a - b) % (2 * math.pi))
        if abs(turn) > 2 * math.pi - 1e-9:
            turn = 0.0
        out.append(("arc", s, x, y, r, a, turn))
        s += abs(r * turn)
        out.append(("line", s, x + r * math.sin(b), y - r * math.cos(b), b, way[k][1]))
        s += way[k][1]
    return out, s


def point(segs, L, s, off=0.0):
    """The point at s along the pitch line, `off` outwards from it (towards the belt's back)."""
    s %= L
    g = next(g for g in reversed(segs) if g[1] <= s + 1e-12)
    if g[0] == "line":
        _, s0, x, y, a, _ = g
        x, y = x + (s - s0) * math.cos(a), y + (s - s0) * math.sin(a)
    else:
        _, s0, x, y, r, a, _ = g
        a += (s - s0) / r
        x, y = x + r * math.sin(a), y - r * math.cos(a)
    return x + off * math.sin(a), y - off * math.cos(a)


class Belt:
    def __init__(self, kind, wheels, axis, width, **k):
        from .parts import _frame, _rot, _unit
        self.kind, self.width, self.axis = kind, width, _unit(axis)
        self.__dict__.update(k)
        fr = _frame(self.axis)
        self.u, self.v = ((_rot(e, *fr) if fr else e) for e in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)))
        self.o = tuple(wheels[0][1])
        self.names = [w[0] for w in wheels]
        h = [sum((c - o) * a for c, o, a in zip(w[1], self.o, self.axis)) for w in wheels]
        if max(h) - min(h) > .01:
            raise ValueError(f"the wheels do not stand in one plane across the axle ({max(h) - min(h):.3g} mm apart along it)")
        self.flat = [[sum((c - o) * a for c, o, a in zip(w[1], self.o, e)) for e in (self.u, self.v)] for w in wheels]
        area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(self.flat, self.flat[1:] + self.flat[:1]))
        if area < -1e-6:                                       # named the other way round
            self.names, self.flat, self.r = self.names[:1] + self.names[:0:-1], self.flat[:1] + self.flat[:0:-1], self.r[:1] + self.r[:0:-1]

    def _lay(self):
        self.segs, self.L = path([(x, y, r) for (x, y), r in zip(self.flat, self.r)])
        for n, r, g in zip(self.names, self.r, self.segs[::2]):
            if abs(g[6]) > 1.9 * math.pi or (r < 0 and abs(g[6]) < 1e-3):       # it would have to loop round it: the straight run passes beside
                raise ValueError(f"{n} does not touch the belt: " + ("push the idler further in, across the run of the belt" if r < 0 else "the belt passes beside it (an idler that turns the belt back: \"back\")"))

    def _fit(self, want, move, along):
        """Shift one wheel until the belt is `want` long."""
        k = self.names.index(move) if move else len(self.names) - 1 if self.last is None else self.names.index(self.last)
        x, y = self.flat[k]
        if along:
            d = [sum(a * b for a, b in zip(along, e)) for e in (self.u, self.v)]
        else:
            rest = [p for i, p in enumerate(self.flat) if i != k]
            d = [x - sum(p[0] for p in rest) / len(rest), y - sum(p[1] for p in rest) / len(rest)]
        n = math.hypot(*d)
        if n < 1e-9:
            raise ValueError("along=(x, y, z): which way may the wheel move?")
        d = [d[0] / n, d[1] / n]

        def off(t):
            self.flat[k] = [x + t * d[0], y + t * d[1]]
            self._lay()
            return self.L - want
        x0, best = off(0.0), None
        step = max(.25, abs(x0) / 8)
        for way in (1, -1):                                    # out from where it stands, both ways: the nearer place
            t = 0.0
            for _ in range(80):
                t += way * step
                try:
                    if (off(t) > 0) != (x0 > 0) or abs(x0) < 1e-12:
                        if best is None or abs(t) < abs(best):
                            best = t
                        break
                except ValueError:                             # too close to another wheel, or off the belt
                    break
        if best is None:
            raise ValueError(f"no place of {self.names[k]} gives a belt of {want:g} mm")
        lo, hi = best - math.copysign(step, best), best
        up = off(hi) > 0
        for _ in range(80):
            m = (lo + hi) / 2
            if (off(m) > 0) == up:
                hi = m
            else:
                lo = m
        if abs(off(hi)) > 1e-6:
            raise ValueError(f"no place of {self.names[k]} gives a belt of {want:g} mm")
        self.moved = (self.names[k], hi)

    @property
    def at(self):
        """{wheel: its centre in the model}, the moved one where the belt is tight."""
        return {n: tuple(round(o + x * a + y * b, 6) + 0.0 for o, a, b in zip(self.o, self.u, self.v)) for n, (x, y) in zip(self.names, self.flat)}

    def wrap(self, name):
        """[deg] of the wheel the belt lies on."""
        return math.degrees(abs(self.segs[2 * self.names.index(name)][6]))

    @property
    def code(self):
        w = f"{self.width:g}"
        if self.kind == "timing":
            return f"Timing belt {self.profile} {self.L:.6g}x{w} ({self.teeth} teeth)"
        return f"V-belt {self.profile} Lw {self.L:.5g}" if self.kind == "vee" else f"Flat belt {self.thick:g}x{w}x{self.L:.5g}"

    def text(self, Nm=None):
        f = lambda x: f"{x:.4g}"  # noqa: E731
        name, by = self.moved
        T = [f"{self.code}: {name} at {tuple(round(c, 3) for c in self.at[name])}" + (f", moved {by:+.3g} mm to fit" if abs(by) > 5e-4 else "")]
        if len(self.names) == 2:
            T.append(f"  axles {math.dist(*self.flat):.3f} mm apart, ratio {f(abs(self.r[1] / self.r[0]))}")
        few = []
        for n, r in zip(self.names, self.r):
            if r > 0:
                w = self.wrap(n)
                say = f"{n} d{f(2 * r)} pitch, wrapped {w:.0f} deg"
                if self.kind == "timing":
                    z = round(2 * math.pi * r / self.p)
                    say += f", {int(z * w / 360)} of {z} teeth in the belt"
                    if z * w / 360 < 6:
                        few.append(f"{n} has fewer than 6 teeth in the belt: it carries less, or jumps (a larger pulley, further apart, an idler on the back)")
                elif w < 120:
                    few.append(f"{n} is wrapped by less than 120 deg: it slips early (further apart, or an idler on the back)")
                T.append("  " + say)
        if Nm:
            F = 2000 * Nm / (2 * self.r[0])
            k = 1.1 if self.kind == "timing" else 2.0 if self.kind == "vee" else 2.5
            T.append(f"  {Nm:g} Nm on {self.names[0]}: the belt pulls {F:.0f} N, the shafts are bent by about {k * F:.0f} N with its preload")
        return "\n".join(T + [f"  WRONG: {x}" for x in few])

    # ------------------------------------------------ shapes, in the model
    def _put(self, w):
        import cadquery as cq
        return cq.Workplane(obj=w.val().located(cq.Location(cq.Plane(origin=self.o, xDir=self.u, normal=self.axis))))

    def _spec(self):
        k = lambda q: [round(float(c), 5) for c in q]  # noqa: E731
        return {"kind": self.kind, "wheels": self.names, "c": [k(p) for p in self.flat], "r": k(self.r), "o": k(self.o), "u": k(self.u), "axis": k(self.axis),
                "p": round(self.p, 5) if self.kind == "timing" else 0}

    def belt(self):
        """The belt as one ring, its middle in the plane of the wheels' centres."""
        import cadquery as cq
        from .strojtab import light as st
        segs, L, W = self.segs, self.L, self.width
        P = lambda s, off: cq.Vector(*point(segs, L, s, off), 0)  # noqa: E731

        def ring(off):
            es = []
            for g in segs:
                end = g[1] + (g[5] if g[0] == "line" else abs(g[4] * g[6]))
                if end - g[1] < 1e-7:
                    continue
                a, b = P(g[1], off), P(end - 1e-9, off)
                es.append(cq.Edge.makeLine(a, b) if g[0] == "line" else cq.Edge.makeThreePointArc(a, P((g[1] + end) / 2, off), b))
            return cq.Wire.assembleEdges(es)
        rib = lambda off, h: cq.Workplane(obj=cq.Solid.extrudeLinear(ring(off), [], cq.Vector(0, 0, h)).moved(cq.Location(cq.Vector(0, 0, -h / 2))))  # noqa: E731
        if self.kind == "vee":
            top, low = self.above, self.above - self.h
            lean = [st.vbelt_pulley(self.groove, 2 * r)["angle"] / 2 for r in self.r if r > 0]         # bent round a pulley it takes the groove's angle
            at = lambda q: self.wide / 2 - .04 + q * math.tan(math.radians(min(lean) if q > 0 else max(lean)))  # noqa: E731
            hi, lw = at(top), at(low)
            s = next(g for g in segs if g[0] == "line")
            m, a = point(segs, L, s[1] + s[5] / 2), s[4]
            pl = cq.Plane(origin=(*m, 0), xDir=(math.sin(a), -math.cos(a), 0), normal=(math.cos(a), math.sin(a), 0))
            sec = cq.Workplane(pl).polyline([(low, -lw), (0, -at(0)), (top, -hi), (top, hi), (0, at(0)), (low, lw)]).close()
            body = sec.sweep(cq.Workplane(obj=ring(0.0)), transition="right")
        else:
            back, land = (self.back, -self.land)
            out = rib(back, W)
            if self.kind == "timing":
                pts, h = [], land - self.ht
                for k in range(self.teeth):
                    s = (k + .5) * self.p
                    for x, off in ((-self.root / 2, land), (-self.tip / 2, h), (self.tip / 2, h), (self.root / 2, land)):
                        pts.append(point(segs, L, s + x, off))
                    pts.append(point(segs, L, s + self.p / 2, land))
                hole = cq.Workplane("XY", origin=(0, 0, -W)).polyline(pts).close().extrude(2 * W)
            else:
                hole = rib(land, 2 * W)
            body = out.cut(hole)
        w = self._put(body)
        w._cad4ai_std = {"standard": self.code, "type": "purchased", "material": "rubber belt", "belt": self._spec()}
        return w

    def pulley(self, name, bore=None, flanges=None, hub=None, play=None):
        """The wheel of this belt in the model: its grooves where the belt's teeth are. bore [mm]; flanges (timing: on the first wheel by itself) keep the
        belt from running off; hub=(diameter, length) on the +axis side for a set screw."""
        import cadquery as cq
        k = self.names.index(name)
        (x, y), r = self.flat[k], self.r[k]
        W, turned = self.width + 1.0, []
        play = play if play is not None else max(.08, .065 * getattr(self, "p", 0))
        if r < 0 or self.kind == "flat":
            rim = -r - self.back if r < 0 else r - self.land
            w = cq.Workplane("XY", origin=(0, 0, -W / 2)).circle(rim).extrude(W)
        elif self.kind == "vee":
            from .strojtab import light as st
            g = st.vbelt_pulley(self.groove, 2 * r)
            W = 2 * g["f"]
            ro, t = g["da"] / 2, math.tan(math.radians(g["angle"] / 2))
            half = lambda q: g["Wp"] / 2 + (q - r) * t  # noqa: E731
            lo = r - g["h"]
            w = cq.Workplane("XZ").polyline([(0, -W / 2), (ro, -W / 2), (ro, -half(ro)), (lo, -half(lo)), (lo, half(lo)), (ro, half(ro)), (ro, W / 2), (0, W / 2)]).close().revolve(360, (0, 0, 0), (0, 1, 0))
        else:
            z = round(2 * math.pi * r / self.p)
            _, s0, _, _, _, a0, _ = self.segs[2 * k]
            rim, first = r - self.land - .03, math.ceil(s0 / self.p - .5)
            a = a0 + ((first + .5) * self.p - s0) / r - math.pi / 2              # where the first tooth on this wheel lies
            pts = []
            for q in range(z):
                c = a + 2 * math.pi * q / z
                for t, rad in ((-self.root / 2 - play, rim), (-self.tip / 2 - play, rim - self.ht - play), (self.tip / 2 + play, rim - self.ht - play), (self.root / 2 + play, rim)):
                    pts.append((rad * math.cos(c + t / rim), rad * math.sin(c + t / rim)))
            w = cq.Workplane("XY", origin=(0, 0, -W / 2)).polyline(pts).close().extrude(W)
            if flanges or (flanges is None and k == 0):
                fl = rim + self.h_all + .5
                for zz in (-W / 2 - 1.2, W / 2):
                    turned.append(cq.Workplane("XY", origin=(0, 0, zz)).circle(fl).extrude(1.2))
        for t in turned:
            w = w.union(t)
        if hub:
            w = w.union(cq.Workplane("XY", origin=(0, 0, W / 2)).circle(hub[0] / 2).extrude(hub[1] + (1.2 if turned else 0)))
        if bore:
            w = w.cut(cq.Workplane("XY", origin=(0, 0, -10 * W)).circle(bore / 2).extrude(20 * W + 1000))
        return self._put(w.translate((x, y, 0)))


def timing(profile, wheels, width=None, axis=(0, 0, 1), move=None, along=None, teeth=None):
    """A toothed belt: wheels by their numbers of teeth."""
    k, (p, land, h, ht, root, tip) = _profile(profile)
    ws, r = [tuple(w) for w in wheels], []
    for w in ws:
        back = len(w) > 3 and w[3] == "back"
        if not back and int(w[2]) != w[2]:
            raise ValueError(f"{w[0]}: a whole number of teeth, not {w[2]}")
        r.append(-(w[2] / 2 + h - ht - land) if back else w[2] * p / (2 * math.pi))
    b = Belt("timing", ws, axis, width or max(6.0, 3 * p), profile=k, p=p, land=land, back=h - ht - land, h_all=h - ht, ht=ht, root=root, tip=tip, r=r, last=ws[-1][0])
    b._lay()
    b.teeth = int(teeth or round(b.L / p))
    b._fit(b.teeth * p, move, along)
    return b


def vee(section, wheels, axis=(0, 0, 1), move=None, along=None, length=None):
    """A narrow V-belt (SPZ, SPA, SPB, SPC): wheels by their pitch diameters. length: the belt you can buy (Lw); without it the nearest of the table."""
    from .strojtab import light as st
    q = st.narrow_vbelt(section)
    above = (q["l0"] - q["lp"]) / 2 / math.tan(math.radians(20))
    ws = [tuple(w) for w in wheels]
    r = [-(w[2] / 2 + above) if len(w) > 3 and w[3] == "back" else w[2] / 2 for w in ws]
    b = Belt("vee", ws, axis, q["l0"], profile=q["section"], top=q["l0"], wide=q["lp"], h=q["h"], above=above, back=above, groove=q["classic_groove"], r=r, last=ws[-1][0])
    b._lay()
    b._fit(length or min(q["lengths"] or [b.L], key=lambda x: abs(x - b.L)), move, along)
    return b


def flat(thick, width, wheels, axis=(0, 0, 1), move=None, along=None, length=None):
    """A flat belt: wheels by their outside diameters."""
    ws = [tuple(w) for w in wheels]
    r = [-(w[2] + thick) / 2 if len(w) > 3 and w[3] == "back" else (w[2] + thick) / 2 for w in ws]
    b = Belt("flat", ws, axis, width, thick=thick, land=thick / 2, back=thick / 2, r=r, last=ws[-1][0])
    b._lay()
    b._fit(length or round(b.L), move, along)
    return b


def drives(info):
    """{wheel: (first wheel, ratio, axis)} said by the belts of a model (parts.json "belt"): how the others turn when the first one does."""
    out = {}
    for d in info.values():
        s = (d or {}).get("belt")
        if isinstance(s, dict) and s.get("wheels"):
            for n, r in zip(s["wheels"], s["r"]):
                out[n] = (s["wheels"][0], round(s["r"][0] / r, 6), s["axis"])
    return out
