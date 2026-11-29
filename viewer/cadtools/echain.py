"""Energy chains in an assembly: a whole number of links between two bolted end brackets, cables along the same path,
and the description the viewer needs to lay the links out again when an axis moves (parts.json "chains").

    from cadtools.echain import ChainPath, lay_chain
    path = ChainPath(u_f=215, u_m=gantry_x, n=25, pitch=33, R=75, O=(0, -600, 83), U=(1, 0, 0), W=(0, 0, 1))
    spec = lay_chain(assy, "CHX_", path, "ECHAIN 40x28 P33", ends=("CHX_END_F", "G_CHX_END_M"),
                     cables=[(4, -10), (4, 0), (4, 10)], drive="GANTRY", carrier=None)
    chains.append(spec)            # parts.json: {"parts": {...}, "chains": chains}

Path: line - semicircle - line in the bend plane; u along the runs, w towards the second run. Run 1 (w = 0) leaves
the FIXED end at u_f towards -u, bends (radius R, centre line) round the -u side, run 2 (w = 2R) goes back +u to the
MOVING end at u_m. The bend position is solved so that link n ends exactly on the moving end: both brackets sit
where they are bolted, at every axis position. Rules (CAD4Ai design rules): both ends bolted, the moving bracket
on the part that moves, straight runs of at least one pitch at both ends, cables end in the brackets.
"""
import math

from . import famreg as F
from .lib_motion import chain_end, chain_link


def _unit(a):
    n = math.sqrt(sum(c * c for c in a)) or 1.0
    return tuple(c / n for c in a)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def frame(o, x, z):
    import cadquery as cq
    from OCP.gp import gp_Trsf
    z = _unit(z)
    x = _unit(tuple(x[i] - z[i] * sum(x[k] * z[k] for k in range(3)) for i in range(3)))
    y = _cross(z, x)
    t = gp_Trsf()
    t.SetValues(x[0], y[0], z[0], o[0], x[1], y[1], z[1], o[1], x[2], y[2], z[2], o[2])
    return cq.Location(t)


class ChainPath:
    def __init__(self, u_f, u_m, n, pitch, R, O, U, W):
        self.u_f, self.u_m, self.n, self.pitch, self.R = u_f, u_m, n, pitch, R
        self.O, self.U, self.W = tuple(O), _unit(U), _unit(W)
        self.Wd = _unit(_cross(self.U, self.W))
        hi = min(u_f, u_m)
        lo = hi - n * pitch
        if self._end_u(hi) < u_m:
            raise ValueError(f"chain of {n} links too short for ends {u_f} / {u_m}: add links")
        if self._end_u(lo) > u_m:
            raise ValueError(f"chain of {n} links too long for ends {u_f} / {u_m}: remove links")
        for _ in range(60):
            mid = (lo + hi) / 2
            if self._end_u(mid) < u_m:
                lo = mid
            else:
                hi = mid
        self.u_b = (lo + hi) / 2
        self._pv = self._walk(self.u_b)
        run1, run2 = u_f - self.u_b, u_m - self.u_b
        self.warnings = [f"straight run {w} {v:.0f} mm shorter than one pitch: the end link sits in the bend"
                         for w, v in (("at the fixed end", run1), ("at the moving end", run2)) if v < pitch]

    @staticmethod
    def links_for(travel, pitch, R, margin=2):
        """Link count for a fixed end in the middle of the travel (the usual layout)."""
        return math.ceil((travel / 2 + math.pi * R) / pitch) + margin

    def _p2(self, s, u_b):
        R, L1 = self.R, self.u_f - u_b
        if s <= L1:
            return (self.u_f - s, 0.0)
        s -= L1
        if s <= math.pi * R:
            ph = s / R
            return (u_b - R * math.sin(ph), R - R * math.cos(ph))
        return (u_b + s - math.pi * R, 2 * R)

    def _walk(self, u_b):
        pts, s = [(0.0, self._p2(0.0, u_b))], 0.0
        for _ in range(self.n):
            a = pts[-1][1]
            lo, hi = s, s + self.pitch * 1.6
            for _ in range(50):
                mid = (lo + hi) / 2
                b = self._p2(mid, u_b)
                if math.dist(a, b) < self.pitch:
                    lo = mid
                else:
                    hi = mid
            s = (lo + hi) / 2
            pts.append((s, self._p2(s, u_b)))
        return pts

    def _end_u(self, u_b):
        u, w = self._walk(u_b)[-1][1]
        return u if w > 2 * self.R - 1e-6 else -1e18

    def p3(self, u, w, y=0.0):
        return tuple(self.O[i] + u * self.U[i] + w * self.W[i] + y * self.Wd[i] for i in range(3))

    def link_frames(self):
        pv = [self.p3(*p) for _, p in self._pv]
        out = []
        for a, b in zip(pv, pv[1:]):
            d = _unit(tuple(b[i] - a[i] for i in range(3)))
            out.append((a, d, _cross(d, self.Wd)))
        return out, pv

    def end_frames(self):
        """(origin, x outwards, z) of the fixed and the moving bracket; flange on local -z (outer side of the loop)."""
        fr, pv = self.link_frames()
        return (pv[0], tuple(-c for c in fr[0][1]), fr[0][2]), (pv[-1], fr[-1][1], fr[-1][2])

    def cable(self, r, y_off, ext):
        import cadquery as cq
        R, ub = self.R, self.u_b

        def P(u, w):
            return cq.Vector(*self.p3(u, w, y_off))

        e = [cq.Edge.makeLine(P(self.u_f + ext, 0), P(ub, 0)),
             cq.Edge.makeThreePointArc(P(ub, 0), P(ub - R, R), P(ub, 2 * R)),
             cq.Edge.makeLine(P(ub, 2 * R), P(self.u_m + ext, 2 * R))]
        circ = cq.Wire.makeCircle(r, P(self.u_f + ext, 0), cq.Vector(*[-c for c in self.U]))
        return cq.Solid.sweep(circ, [], cq.Wire.assembleEdges(e), transitionMode="round")

    def spec(self, name, drive, carrier=None, shift=(0, 0, 0), links=(), cables=()):
        """parts.json "chains" entry (O in the exported pose: add the frame shift of the carrier)."""
        return {"name": name, "drive": drive, "carrier": carrier, "O": [self.O[i] + shift[i] for i in range(3)],
                "U": list(self.U), "W": list(self.W), "R": self.R, "pitch": self.pitch, "n": self.n, "u_f": self.u_f,
                "u_m": self.u_m, "links": [list(x) for x in links], "cables": list(cables)}


def lay_chain(assy, prefix, path, code, ends, drive, carrier=None, cables=(), frame_loc=None, shift=(0, 0, 0),
              end_holes=None, end_len=None, color=(0.08, 0.08, 0.09)):
    """Add links (2 side plates + 2 bars each), both end brackets and cables to assy. ends = (fixed name, moving
    name); end_holes = (fixed holes, moving holes) as [(x, y, 'tap' | 'clear')]. Returns the parts.json chain spec."""
    import cadquery as cq
    d = F.lookup(code)[1]
    p, w, h, t = d["pitch"], d["inner_w"], d["outer_h"], d["plate_t"]
    lk = chain_link(p, w, h, t)
    fl = frame_loc or cq.Location()
    col = cq.Color(*color)
    fr, _ = path.link_frames()
    links = []
    for i, (a, dd, z) in enumerate(fr):
        names = []
        for flip, side, obj in ((False, "R", lk["side"]), (True, "L", lk["side"]), (False, "BART", lk["bar"]), (True, "BARB", lk["bar"])):
            nm = f"{prefix}LINK{i + 1:02d}_{side}"
            assy.add(obj, name=nm, loc=fl * frame(a, dd, tuple(-c for c in z) if flip else z), color=col)
            names.append(nm)
        links.append(names)
    L = end_len or max(25.0, p * 0.9)
    holes = end_holes or ([(L / 2, s * w / 4, "tap") for s in (-1, 1)],) * 2
    for (o, x, z), nm, fixed, hl in zip(path.end_frames(), ends, (True, False), holes):
        assy.add(chain_end(p, w, h, t, L, fixed, hl), name=nm, loc=fl * frame(o, x, z), color=col)
    cab = []
    for j, (r, yo) in enumerate(cables):
        nm = f"CABLE_{prefix}{j + 1}"
        assy.add(cq.Workplane("XY").add(path.cable(r, yo, L)), name=nm, loc=fl, color=cq.Color(0.1, 0.1, 0.12))
        cab.append(nm)
    return path.spec(prefix.rstrip("_"), drive, carrier, shift, links, cab)
