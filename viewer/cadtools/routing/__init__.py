"""Path router (plan part contracts, P5 / K6-K7; spec docs/design/2026-12-11-path-router-design.md).

Everything that is a path - cable, hose, pipe, duct, belt run, wire harness - is planned, not drawn from hand-picked
points: ports on parts, a network of what connects to what, zones where paths may / may not run, priorities,
clearances, bend radius and space reservation. Crossings stop being accidents.

    from cadtools.routing import Router
    r = Router(grid=10)                                   # grid [mm]: the planning resolution
    r.obstacle("FRAME", frame)                           # a Workplane / Shape / bbox (x0,y0,z0,x1,y1,z1)
    r.keep_out("DOOR_SWING", bbox)                       # forbidden space (motion envelopes, openings, user space)
    r.zone("TRAY", bbox)                                  # allowed space: a route that names zones stays inside them
    r.passable("WALL")                                    # a route may cross it (a hole is cut, see route.cutters)
    a = r.add("CABLE_M", start=(x, y, z), end=(x, y, z), d=8, medium="power", clearance=5, bend_r=40,
              zones=["TRAY"], connects=["MOTOR", "BOX"], priority=0)
    r.solve()                                             # big sections and gravity runs first; each reserves space
    a.solid()            # the swept geometry (bends with bend_r)        -> cq.Workplane
    a.cutters            # {part: [cylinder cutter of the passage]}      -> safe_cut / Workplane.cut
    a.fixings(300)       # points for clips every 300 mm                 -> [(x, y, z), ...]
    r.parts_json()       # the contracts of all routes (medium, connects, within, through) for parts.json
    r.report()           # length, bends, crossings, what failed

Paths are orthogonal (grid) polylines: they read like a fitter's run and every bend gets the bend radius. A route that
finds no way is reported with the reason (blocked start / end, no path within the node budget), never drawn through
something.
"""
import heapq
import math

DIRS = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]


def _bbox(obj):
    if isinstance(obj, (list, tuple)) and len(obj) == 6:
        return [float(x) for x in obj]
    v = obj.val() if hasattr(obj, "val") else obj
    bb = v.BoundingBox() if hasattr(v, "BoundingBox") else None
    if bb is None:
        import cadquery as cq
        bb = cq.Shape.cast(v).BoundingBox()
    return [bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax]


class Route:
    def __init__(self, name, start, end, d, medium=None, clearance=5.0, bend_r=None, zones=(), connects=(),
                 priority=0, gravity=False, through=()):
        self.name, self.start, self.end = name, tuple(map(float, start)), tuple(map(float, end))
        self.d, self.medium, self.clearance = float(d), medium, float(clearance)
        self.bend_r = float(bend_r) if bend_r is not None else 3.0 * float(d)
        self.zones, self.connects, self.priority, self.gravity = list(zones), list(connects), priority, gravity
        self.through_allowed = list(through)
        self.points, self.error, self.crossed, self.cutters = [], None, [], {}

    # ---- results
    @property
    def ok(self):
        return bool(self.points) and not self.error

    def length(self):
        return sum(math.dist(a, b) for a, b in zip(self.points, self.points[1:]))

    def bends(self):
        return max(0, len(self.points) - 2)

    def _path_wire(self):
        import cadquery as cq
        P = [cq.Vector(*p) for p in self.points]
        edges, cur = [], P[0]
        for i in range(1, len(P) - 1):
            a, p, b = P[i - 1], P[i], P[i + 1]
            u, v = (p - a), (b - p)
            lu, lv = u.Length, v.Length
            u, v = u.normalized(), v.normalized()
            r = min(self.bend_r, 0.49 * lu if i > 1 else lu - 1e-3, 0.49 * lv if i < len(P) - 2 else lv - 1e-3)
            if abs(u.dot(v)) > 1e-6 or r <= 0.5:
                edges.append(cq.Edge.makeLine(cur, p))
                cur = p
                continue
            t1, t2 = p - u * r, p + v * r
            c = t1 + v * r
            mid = c + (u - v).normalized() * r
            if (t1 - cur).Length > 1e-6:
                edges.append(cq.Edge.makeLine(cur, t1))
            edges.append(cq.Edge.makeThreePointArc(t1, mid, t2))
            cur = t2
        edges.append(cq.Edge.makeLine(cur, P[-1]))
        return cq.Wire.assembleEdges(edges)

    def solid(self):
        """The swept round section along the path, bends with bend_r."""
        import cadquery as cq
        if not self.ok:
            raise ValueError(f"route {self.name}: {self.error or 'not solved'}")
        path = self._path_wire()
        p0, p1 = cq.Vector(*self.points[0]), cq.Vector(*self.points[1])
        n = (p1 - p0).normalized()
        x = cq.Vector(1, 0, 0) if abs(n.x) < 0.9 else cq.Vector(0, 1, 0)
        x = (x - n * x.dot(n)).normalized()
        prof = cq.Workplane(cq.Plane(origin=p0, xDir=x, normal=n)).circle(self.d / 2)
        return prof.sweep(cq.Workplane().add(path), transition="round")

    def fixings(self, spacing, margin=None):
        """Points for clips / hangers every `spacing` mm along the path (not on a bend, `margin` from the ends)."""
        margin = self.bend_r if margin is None else margin
        out = []
        for a, b in zip(self.points, self.points[1:]):
            L = math.dist(a, b)
            usable = L - 2 * margin
            if usable <= 0:
                continue
            n = max(1, int(usable // spacing) + 1)
            for i in range(n):
                t = (margin + (usable * (i + 0.5) / n)) / L
                out.append(tuple(round(a[k] + (b[k] - a[k]) * t, 3) for k in range(3)))
        return out

    def contract(self):
        c = {}
        if self.medium:
            c["medium"] = self.medium
        if self.connects:
            c["connects"] = self.connects
        if self.zones:
            c["within"] = self.zones
        if self.crossed:
            c["through"] = sorted(set(self.crossed))
        return c


class Router:
    def __init__(self, grid=10.0, bounds=None, margin=200.0, max_nodes=400000, turn_cost=3.0):
        self.grid, self.bounds, self.margin = float(grid), bounds, margin
        self.max_nodes, self.turn_cost = max_nodes, turn_cost
        self.obstacles, self.keepouts, self.zones, self.passables, self.routes = {}, {}, {}, set(), []

    # ---- the scene
    def obstacle(self, name, obj):
        self.obstacles.setdefault(name, []).append(_bbox(obj))
        return self

    def keep_out(self, name, obj):
        self.keepouts[name] = _bbox(obj)
        return self

    def zone(self, name, obj):
        self.zones[name] = _bbox(obj)
        return self

    def passable(self, *names):
        self.passables |= set(names)
        return self

    @classmethod
    def from_model(cls, step, grid=10.0, skip=(), **kw):
        """Obstacles from a saved model (every solid's box; parts in `skip` left out)."""
        from .. import core
        r = cls(grid=grid, **kw)
        for i in core.load(step):
            if i.owner in skip:
                continue
            b = core.bbox(i.shape, False)
            if b:
                r.obstacles.setdefault(i.owner, []).append(list(b))
        return r

    def add(self, name, start, end, d, **kw):
        rt = Route(name, start, end, d, **kw)
        self.routes.append(rt)
        return rt

    # ---- planning
    def _frame(self):
        boxes = [b for v in self.obstacles.values() for b in v] + list(self.keepouts.values()) + \
            list(self.zones.values())
        pts = [r.start for r in self.routes] + [r.end for r in self.routes]
        if self.bounds:
            lo, hi = list(self.bounds[:3]), list(self.bounds[3:])
        else:
            lo = [min([p[k] for p in pts] + [b[k] for b in boxes]) - self.margin for k in range(3)]
            hi = [max([p[k] for p in pts] + [b[k + 3] for b in boxes]) + self.margin for k in range(3)]
        return lo, hi

    def _blocked_fn(self, rt, reserved):
        """cell centre -> the name of what blocks it (None = free) for route `rt`."""
        infl = rt.d / 2 + rt.clearance
        boxes = []
        for name, bs in self.obstacles.items():
            if name in self.passables or name in rt.through_allowed:
                continue
            for b in bs:
                boxes.append((name, [b[k] - infl for k in range(3)] + [b[k + 3] + infl for k in range(3)]))
        for name, b in self.keepouts.items():
            boxes.append((name, [b[k] - infl for k in range(3)] + [b[k + 3] + infl for k in range(3)]))
        for name, b, other_clear in reserved:
            e = rt.d / 2 + max(rt.clearance, other_clear)
            boxes.append((name, [b[k] - e for k in range(3)] + [b[k + 3] + e for k in range(3)]))
        zones = [self.zones[z] for z in rt.zones if z in self.zones]
        free_r = rt.d + rt.clearance + 1.5 * self.grid   # around its own ports: it enters what it connects

        def blocked(p):
            if math.dist(p, rt.start) <= free_r or math.dist(p, rt.end) <= free_r:
                return None
            if zones and not any(all(z[k] - 1e-6 <= p[k] <= z[k + 3] + 1e-6 for k in range(3)) for z in zones):
                return "outside its zones"
            for name, b in boxes:
                if all(b[k] < p[k] < b[k + 3] for k in range(3)):
                    return name
            return None
        return blocked

    def _astar(self, rt, reserved):
        g = self.grid
        lo, hi = self._frame()
        o = rt.start
        n = [int(math.ceil((hi[k] - lo[k]) / g)) + 2 for k in range(3)]
        base = [o[k] - g * math.ceil((o[k] - lo[k]) / g) for k in range(3)]

        def cell(p):
            return tuple(int(round((p[k] - base[k]) / g)) for k in range(3))

        def centre(c):
            return tuple(base[k] + c[k] * g for k in range(3))
        blocked = self._blocked_fn(rt, reserved)
        s, t = cell(rt.start), cell(rt.end)
        memo = {}

        def free(c):
            if c not in memo:
                if any(c[k] < 0 or c[k] > n[k] for k in range(3)):
                    memo[c] = "the planning frame"
                else:
                    memo[c] = blocked(centre(c))
            return memo[c] is None
        if not free(t):
            return None, f"end {rt.end} is blocked by {memo[t]}"

        def h(c):
            return sum(abs(c[k] - t[k]) for k in range(3))
        start = (s, -1)
        best = {start: 0.0}
        prev = {}
        pq = [(h(s), 0.0, s, -1)]
        seen = 0
        while pq:
            f_, cost, c, di = heapq.heappop(pq)
            if c == t:
                path = [c]
                key = (c, di)
                while key in prev:
                    key = prev[key]
                    path.append(key[0])
                return [centre(x) for x in reversed(path)], None
            if cost > best.get((c, di), 1e18):
                continue
            seen += 1
            if seen > self.max_nodes:
                return None, f"no path within {self.max_nodes} nodes (grid {g} mm): raise max_nodes or the grid"
            for k, dv in enumerate(DIRS):
                nc = (c[0] + dv[0], c[1] + dv[1], c[2] + dv[2])
                if not free(nc):
                    continue
                step = 1.0
                if rt.gravity and dv[2] > 0:
                    step += 5.0          # a gravity run (drain) does not climb
                nc_cost = cost + step + (self.turn_cost if di not in (-1, k) else 0.0)
                key = (nc, k)
                if nc_cost < best.get(key, 1e18):
                    best[key] = nc_cost
                    prev[key] = (c, di)
                    heapq.heappush(pq, (nc_cost + h(nc), nc_cost, nc, k))
        return None, "no path: the ports are walled in (obstacles, keep-outs, zones and reserved routes)"

    @staticmethod
    def _simplify(pts):
        out = [pts[0]]
        for i in range(1, len(pts) - 1):
            a, b, c = out[-1], pts[i], pts[i + 1]
            u = [b[k] - a[k] for k in range(3)]
            v = [c[k] - b[k] for k in range(3)]
            cr = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            if any(abs(x) > 1e-9 for x in cr):
                out.append(b)
        out.append(pts[-1])
        return out

    def _tail(self, pts, end):
        """Join the last grid node to the exact end port with axis-parallel moves."""
        q = list(pts[-1])
        extra = []
        for k in range(3):
            if abs(q[k] - end[k]) > 1e-6:
                q = q[:]
                q[k] = end[k]
                extra.append(tuple(q))
        return pts + extra if extra else pts

    def solve(self):
        order = sorted(self.routes, key=lambda r: (not r.gravity, -r.priority, -r.d))
        reserved = []
        for rt in order:
            pts, err = self._astar(rt, reserved)
            if err:
                rt.error, rt.points = err, []
                continue
            pts = self._simplify(self._tail([rt.start] + pts[1:], rt.end))
            rt.points, rt.error = pts, None
            for a, b in zip(pts, pts[1:]):
                reserved.append((rt.name, [min(a[k], b[k]) for k in range(3)] + [max(a[k], b[k]) for k in range(3)],
                                 rt.clearance + rt.d / 2))
            self._passages(rt)
        return self

    def _passages(self, rt):
        """Where the route crosses a passable part: the part name and a cutter (the hole, d + 2 x clearance)."""
        import cadquery as cq
        rt.crossed, rt.cutters = [], {}
        for name in set(self.passables) | set(rt.through_allowed):
            for b in self.obstacles.get(name, []):
                for a, c in zip(rt.points, rt.points[1:]):
                    k = max(range(3), key=lambda i: abs(c[i] - a[i]))
                    o = [i for i in range(3) if i != k]
                    lo, hi = min(a[k], c[k]), max(a[k], c[k])
                    if not (lo < b[k + 3] and b[k] < hi) or not all(b[i] < a[i] < b[i + 3] for i in o):
                        continue
                    r = rt.d / 2 + max(2.0, 0.5 * rt.clearance)
                    L = b[k + 3] - b[k] + 2
                    p = list(a)
                    p[k] = b[k] - 1
                    plane = {0: "YZ", 1: "XZ", 2: "XY"}[k]
                    cut = cq.Workplane(plane).circle(r).extrude(L if k != 1 else -L)
                    cut = cut.translate(tuple(p))   # p: on the route's line, 1 mm before the part
                    rt.crossed.append(name)
                    rt.cutters.setdefault(name, []).append(cut)
        return rt

    def parts_json(self):
        return {rt.name: rt.contract() for rt in self.routes if rt.ok}

    def report(self):
        return {"routes": [{"name": rt.name, "ok": rt.ok, "error": rt.error, "length_mm": round(rt.length(), 1),
                            "bends": rt.bends(), "through": sorted(set(rt.crossed))} for rt in self.routes],
                "failed": [rt.name for rt in self.routes if not rt.ok]}
