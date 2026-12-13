"""Energy chain layout: a fixed number of links between two fixed end points, bend placed where it must be.

The path is line - semicircle - line in the bend plane (u along the runs, w towards the second run).
Run 1 (w = 0) leaves the FIXED end at u_f towards -u, the bend (radius R, centre line) turns round the -u side,
run 2 (w = 2R) goes back +u to the MOVING end at u_m. A real chain has a whole number of links, so the bend
position u_b is solved such that link n ends exactly on the moving end: both end brackets sit where they are
bolted, whatever the axis position.
"""
import math

import cadquery as cq

from fz_common import cross, frame, unit, v


class ChainPath:
    def __init__(self, u_f, u_m, n, pitch, R, O, U, W):
        self.u_f, self.u_m, self.n, self.pitch, self.R = u_f, u_m, n, pitch, R
        self.O, self.U, self.W = O, unit(U), unit(W)
        self.Wd = unit(cross(self.U, self.W))     # width axis
        hi = min(u_f, u_m)
        lo = hi - n * pitch
        if self._end_u(hi) < u_m:
            raise ValueError(f"chain of {n} links too short for ends {u_f} / {u_m}")
        if self._end_u(lo) > u_m:
            raise ValueError(f"chain of {n} links too long for ends {u_f} / {u_m}")
        for _ in range(60):
            mid = (lo + hi) / 2
            if self._end_u(mid) < u_m:
                lo = mid
            else:
                hi = mid
        self.u_b = (lo + hi) / 2
        self._pv = self._walk(self.u_b)

    # ------------------------------------------------------------ path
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
        """n + 1 pivots, each one pitch (chord) from the previous, along the path for bend u_b."""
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

    # ------------------------------------------------------------ links and ends
    def link_frames(self):
        """[(pivot, chord direction, link z)] of every link and the n + 1 pivots (3D)."""
        pv = [self.p3(*p) for _, p in self._pv]
        out = []
        for a, b in zip(pv, pv[1:]):
            d = unit(tuple(b[i] - a[i] for i in range(3)))
            out.append((a, d, cross(d, self.Wd)))
        return out, pv

    def end_frames(self):
        """(origin, x outwards, z) of the fixed and the moving end bracket; their flange is on local -z, the
        outer side of the loop (on the trough / the mounting surface)."""
        fr, pv = self.link_frames()
        a0, d0, z0 = fr[0]
        a1, d1, z1 = fr[-1]
        return (pv[0], tuple(-c for c in d0), z0), (pv[-1], d1, z1)

    def cable(self, r, y_off, ext):
        """Round cable along the path, shifted by y_off along the width, ext past both end pivots."""
        R, ub = self.R, self.u_b

        def P(u, w):
            return v(*self.p3(u, w, y_off))

        e = [cq.Edge.makeLine(P(self.u_f + ext, 0), P(ub, 0)),
             cq.Edge.makeThreePointArc(P(ub, 0), P(ub - R, R), P(ub, 2 * R)),
             cq.Edge.makeLine(P(ub, 2 * R), P(self.u_m + ext, 2 * R))]
        path = cq.Wire.assembleEdges(e)
        circ = cq.Wire.makeCircle(r, P(self.u_f + ext, 0), v(*[-c for c in self.U]))
        return cq.Solid.sweep(circ, [], path, transitionMode="round")


def link_loc(a, d, z, flip=False):
    if flip:
        z = tuple(-c for c in z)
    return frame(a, d, z)


def local_pt(o, x, z, p):
    """World point of local p in the frame (o, x, z) (y = z x x)."""
    y = cross(z, x)
    return tuple(o[i] + p[0] * x[i] + p[1] * y[i] + p[2] * z[i] for i in range(3))
