"""Folded boxes: a floor with walls bent up on two, three or four sides, their edges folded in once more if wanted - enclosures, lids, drawers, drip pans, doors.
A strip with parallel bends is cadtools.sheet; here the bends cross at corners.

    from cadtools import tray
    box = tray.Tray(300, 200, 90, t=1.5, lip=15)                  # outside sizes; four walls, their edges folded in by 15 mm
    box.hole("back", 60, 45, 22.5)                                # u from the wall's left as seen from outside, v from the floor's outside
    box.vents("left", 100, 45, 120, 50)                           # slots with their middle at (100, 45), in a field of 120 x 50
    body = box.shape()                                            # floor's outside at z = 0, corner at x = y = 0; walls up
    lid = tray.lid(box, 20)                                       # a flat cover with a rim that goes over the box, with play
    print(box.text())                                             # blank, bends, what the brake cannot do

walls: which sides stand up ("front" y=0, "back", "left" x=0, "right"). The front and back walls cover the edges of the side walls at the corners: weld,
rivet or leave them open. The blank with its bend lines: `cad4ai unfold M PART --out F.dxf`."""
import math

import cadquery as cq

from . import sheet_rules as R

SIDES = ("front", "right", "back", "left")


def _box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane().box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


class Tray:
    def __init__(self, length, width, height, t=1.5, lip=0.0, walls=SIDES, r=None, material="DC01", gap=None, lips=None):
        R.family(material)
        self.L, self.W, self.H, self.t, self.material = float(length), float(width), float(height), float(t), material
        self.walls = [w for w in SIDES if w in walls]
        self.lip = {w: float((lips or {}).get(w, lip)) for w in self.walls}
        self.r = float(r) if r is not None else max(R.default_radius(material, t), .5 * t)
        self.R = self.r + self.t                                  # outside of a bend
        self.gap = float(gap) if gap is not None else max(.3, .2 * t)
        self.cuts, self.why = [], []
        bmin = R.min_flange(material, t)[0]
        if self.H < bmin:
            self.why.append(f"walls {self.H:g} mm high: the die needs {bmin:.1f}")
        for w, v in self.lip.items():
            if v and v < bmin:
                self.why.append(f"lip {v:g} mm on the {w}: the die needs {bmin:.1f}")
            if v and self.H < 2 * bmin:
                self.why.append(f"a lip on walls of {self.H:g} mm: the second bend has no room ({2 * bmin:.0f} mm wanted)")
        span = {"front": self.W, "back": self.W, "left": self.L, "right": self.L}
        for a, b in (("front", "back"), ("left", "right")):
            v = self.lip.get(a, 0), self.lip.get(b, 0)
            if sum(v) > 0 and span[a] - sum(v) < 25 + 2 * t and min(v) > 0:
                self.why.append(f"the lips of {a} and {b} leave {span[a] - sum(v):.0f} mm: the punch does not come out")
        if min(self.L, self.W) < 2 * self.R + 5:
            raise ValueError("the floor is no wider than its two bends")

    # ---------------------------------------------------- where the walls are
    def _long(self, w):
        return self.L if w in ("front", "back") else self.W

    def frame(self, w):
        """The outside of a wall ("floor" too) as a plane: x to the right as seen from outside, y up, the normal outwards."""
        o, x, n = {"front": ((0, 0, 0), (1, 0, 0), (0, -1, 0)), "back": ((self.L, self.W, 0), (-1, 0, 0), (0, 1, 0)), "left": ((0, self.W, 0), (0, -1, 0), (-1, 0, 0)),
                   "right": ((self.L, 0, 0), (0, 1, 0), (1, 0, 0)), "floor": ((0, self.W, 0), (1, 0, 0), (0, 0, -1))}[w]
        return cq.Plane(origin=o, xDir=x, normal=n)

    def _near(self, w, u, v, a, b, what):
        """A cut-out of half sizes a x b at (u, v): is it off the bends and on the wall?"""
        keep = self.R + 2 * self.t
        long, high = (self.L, self.W) if w == "floor" else (self._long(w), self.H)
        lo_u = keep if w == "floor" else 2 * self.t
        top = keep if w == "floor" or self.lip.get(w) else 2 * self.t
        if w != "floor" and w not in self.walls:
            raise ValueError(f"no wall {w}: {', '.join(self.walls)}")
        if v - b < keep - 1e-6 or v + b > high - top + 1e-6 or u - a < lo_u - 1e-6 or u + a > long - lo_u + 1e-6:
            self.why.append(f"{what} on the {w} at ({u:g}, {v:g}) is nearer than {keep:.1f} mm to a bend or at an edge: it goes oval")

    def _cut(self, w, sketch):
        self.cuts.append((w, sketch))
        return self

    def hole(self, wall, u, v, d):
        self._near(wall, u, v, d / 2, d / 2, f"hole d{d:g}")
        return self._cut(wall, lambda p: p.center(u, v).circle(d / 2))

    def window(self, wall, u, v, length, height, radius=1.0):
        """A rectangular opening with its middle at (u, v)."""
        self._near(wall, u, v, length / 2, height / 2, f"opening {length:g} x {height:g}")

        def draw(p):
            q = min(radius, length / 2.01, height / 2.01)
            s = cq.Sketch().rect(length, height)
            return p.center(u, v).placeSketch(s.vertices().fillet(q) if q > 0 else s)
        return self._cut(wall, draw)

    def vents(self, wall, u, v, length, height, slot=(18.0, 3.0), web=None):
        """Upright slots in a field of length x height, the bars between them at least twice the sheet or 3 mm."""
        a, b = slot
        web = web or max(3.0, 2 * self.t)
        nx, ny = max(1, int((length + web) // (b + web))), max(1, int((height + web) // (a + web)))
        self._near(wall, u, v, (nx * (b + web) - web) / 2, (ny * (a + web) - web) / 2, "vents")
        pts = [((i - (nx - 1) / 2) * (b + web), (j - (ny - 1) / 2) * (a + web)) for i in range(nx) for j in range(ny)]
        self.open_mm2 = getattr(self, "open_mm2", 0) + len(pts) * ((a - b) * b + math.pi * b * b / 4)
        return self._cut(wall, lambda p: p.center(u, v).pushPoints(pts).slot2D(a, b, 90))

    # ---------------------------------------------------- the shape
    def _wall(self, w):
        """One wall in its own place as if it were the front one of its length: x along it, y = 0 its outside."""
        t, R_, r, H = self.t, self.R, self.r, self.H
        long, lip = self._long(w), self.lip[w]
        i = SIDES.index(w)
        near = [SIDES[(i - 1) % 4] in self.walls, SIDES[(i + 1) % 4] in self.walls]      # at its left and right end as seen from outside
        x0, x1 = R_ if near[0] else 0.0, long - (R_ if near[1] else 0.0)
        over = 0.0 if w in ("front", "back") else t + self.gap                 # front and back walls reach over the side walls
        e0, e1 = over if near[0] else 0.0, long - (over if near[1] else 0.0)
        up = H - (R_ if lip else 0)

        def ring(z, y, a, b, quarter):
            c = cq.Workplane("YZ", origin=(a, y, z)).circle(R_).circle(r).extrude(b - a)
            return c.intersect(_box(a, b, y - R_, y, *((z - R_, z) if quarter == "low" else (z, z + R_))))
        body = ring(R_, R_, x0, x1, "low").union(_box(x0, x1, 0, t, R_, up))
        free = R_ + max(1.0, t)                                                # the wall widens to its corner only above the bend
        if (e0, e1) != (x0, x1) and up > free:
            body = body.union(_box(e0, e1, 0, t, free, up))
        if lip:
            fold = ring(up, R_, e0, e1, "high").union(_box(e0, e1, R_, lip, H - t, H))
            for end, s, has in ((0.0, 1, near[0]), (long, -1, near[1])):       # mitred where the next wall has a lip too
                if has:
                    g = self.gap / 2 * math.sqrt(2) + (0 if self.lip.get(SIDES[(i - 1) % 4 if s > 0 else (i + 1) % 4]) else t)
                    far = lip + R_ + 5
                    cut = cq.Workplane(origin=(0, 0, up)).polyline([(end - s * far, -1), (end - s * (1 + -g), -1), (end + s * (far + g), far), (end - s * far, far)]).close().extrude(R_ + 1)
                    fold = fold.cut(cut)
            body = body.union(fold)
        return body

    def shape(self):
        """cq.Workplane: the box as it comes from the brake."""
        t = self.t
        has = {w: w in self.walls for w in SIDES}
        x0, x1 = self.R if has["left"] else 0, self.L - (self.R if has["right"] else 0)
        y0, y1 = self.R if has["front"] else 0, self.W - (self.R if has["back"] else 0)
        body = _box(x0, x1, y0, y1, 0, t)
        for w in self.walls:
            p = self._wall(w)
            if w == "back":
                p = p.rotate((0, 0, 0), (0, 0, 1), 180).translate((self.L, self.W, 0))
            elif w == "right":
                p = p.rotate((0, 0, 0), (0, 0, 1), 90).translate((self.L, 0, 0))
            elif w == "left":
                p = p.rotate((0, 0, 0), (0, 0, 1), -90).translate((0, self.W, 0))
            body = body.union(p)
        for w, draw in self.cuts:
            body = body.cut(draw(cq.Workplane(self.frame(w))).extrude(-2.5 * t).union(draw(cq.Workplane(self.frame(w))).extrude(t)))
        for x in dict.fromkeys(self.why):
            print(f"[sheet] tray: {x}")
        return body.clean()

    def blank(self):
        """(length, width) of the flat sheet [mm] by DIN 6935."""
        a = R.bend_allowance(90, self.r, self.t)

        def out(w):
            if w not in self.walls:
                return 0.0
            lip = self.lip[w]
            return a + (self.H - 2 * self.R + a + lip - self.R if lip else self.H - self.R)
        has = {w: self.R if w in self.walls else 0.0 for w in SIDES}
        return round(self.L - has["left"] - has["right"] + out("left") + out("right"), 2), round(self.W - has["front"] - has["back"] + out("front") + out("back"), 2)

    def info(self):
        """For parts.json."""
        return {"material": self.material, "process": "sheet metal (laser + press brake)"}

    def text(self):
        n = len(self.walls) + sum(1 for v in self.lip.values() if v)
        a, b = self.blank()
        L = [f"tray {self.L:g} x {self.W:g} x {self.H:g}, t {self.t:g} {self.material}: blank {a:g} x {b:g} mm, {n} bends R{self.r:g}" + (f", vents {self.open_mm2 / 100:.0f} cm2 open" if getattr(self, "open_mm2", 0) else "")]
        return "\n".join(L + [f"  WRONG: {x}" for x in dict.fromkeys(self.why)])


def lid(box, rim=20.0, play=0.5, t=None):
    """A cover that goes over a box: a Tray whose rim stands `play` off the box's walls. Its shape() lies on its back like any tray; place(box, lid)
    turns it over onto the box."""
    t = t or box.t
    e = 2 * (t + play)
    q = Tray(box.L + e, box.W + e, rim, t=t, material=box.material)
    q.over = t + play
    return q


def place(box, cover):
    """The cover turned over and set on the box, in the box's own frame."""
    return cover.shape().rotate((0, 0, 0), (1, 0, 0), 180).translate((-cover.over, cover.W - cover.over, box.H + cover.t))
