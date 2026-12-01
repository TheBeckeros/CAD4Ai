"""Bent sheet metal parts 1:1 as a press brake makes them: real inner / outer radii, holes, slots, cut-outs, relief
cuts next to holes, the flat pattern (developed length by DIN 6935) as a solid or a DXF, and checks against the
bending rules in `cadtools.sheet_rules` (min. radius, min. flange, holes near bends).

You draw ONE face of the part as an open polyline through the virtual sharps (as in a sketch: the corners you would
dimension), say on which side the material lies, and the width:

    from cadtools import sheet
    p = sheet.Sheet([(0, 0), (60, 0), (60, 40)], t=3, width=30, material="S235", side=+1)   # L, outer face drawn
    p.hole(0, u=20, d=6.6)                 # segment 0, 20 mm from its start point along the face, centred (v=0)
    p.hole(1, u=25, d=6.6, v=-8)           # v: across the width (local z of the polyline plane)
    p.slot(1, u=25, v=8, length=12, d=6.6) # slot along the segment
    solid = p.shape()                      # cq.Shape in the polyline plane: x, y = polyline, z = width (centred)
    p.shape(frame=((x0, y0, z0), (1, 0, 0), (0, 0, 1)))   # place: origin, where local x goes, where local y goes
    p.check(); p.flat_shape(); p.dxf("bracket.dxf"); p.info()

Lengths are on the drawn face between virtual sharps. side=+1: material on the left of the walking direction
(-1: right). A bend that turns towards the material makes the drawn face the outer one (radius r + t), otherwise the
inner one (radius r). r = inner radius; default from the rules (steel: DIN 6935 minimum, else the shop's typical
radius). Every rule broken is printed as "[sheet] ..." when the solid is built, so the model output shows it.
"""
import math

import cadquery as cq

from . import sheet_rules as R


def _unit(a):
    n = math.hypot(a[0], a[1])
    return (a[0] / n, a[1] / n)


def _left(a):
    return (-a[1], a[0])


def _add(p, a, s=1.0):
    return (p[0] + a[0] * s, p[1] + a[1] * s)


class Sheet:
    def __init__(self, pts, t, width, material="S235", side=+1, r=None, parallel=False, name="sheet"):
        if len(pts) < 2:
            raise ValueError("sheet: at least 2 points")
        if side not in (1, -1):
            raise ValueError("sheet: side is +1 (material left of the walk) or -1 (right)")
        self.pts = [tuple(map(float, p)) for p in pts]
        self.t, self.width, self.material, self.side, self.parallel, self.name = float(t), float(width), material, side, parallel, name
        R.family(material)  # unknown material -> error now
        self.feats = []     # (kind, seg, u, v, params)
        self.reliefs = []   # (bend index, v0, v1)
        self._printed = False
        self._geom(r)

    # ------------------------------------------------------------------ geometry of the profile
    def _geom(self, r):
        P, t = self.pts, self.t
        self.dirs = [_unit((b[0] - a[0], b[1] - a[1])) for a, b in zip(P, P[1:])]
        self.lens = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(P, P[1:])]
        self.bends = []
        for i in range(1, len(P) - 1):
            a, b = self.dirs[i - 1], self.dirs[i]
            ang = math.degrees(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]))
            if abs(ang) < 1e-6:
                raise ValueError(f"sheet: points {i - 1}..{i + 1} are in line (no bend)")
            if abs(ang) > 170:
                raise ValueError(f"sheet: bend {i} of {ang:.0f} deg: hems are not supported")
            ri = float(r) if r is not None else R.default_radius(self.material, t, ang)
            toward = (ang > 0) == (self.side > 0)          # turns towards the material: drawn face is outer
            rf = ri + t if toward else ri                  # radius of the drawn face
            sb = rf * math.tan(math.radians(abs(ang)) / 2)
            self.bends.append({"i": i, "angle": ang, "r": ri, "toward": toward, "rf": rf, "sb": sb,
                               "ba": R.bend_allowance(ang, ri, t), "K": R.k_factor(ri, t)})
        # setbacks of each segment at its start / end
        self.sb0 = [0.0] + [b["sb"] for b in self.bends]
        self.sb1 = [b["sb"] for b in self.bends] + [0.0]
        self.straight = [L - s0 - s1 for L, s0, s1 in zip(self.lens, self.sb0, self.sb1)]
        # flat: x where the straight part of each segment starts, bend centre lines
        x, self.flat_x0, self.bend_x = 0.0, [], []
        for k, s in enumerate(self.straight):
            self.flat_x0.append(x)
            x += s
            if k < len(self.bends):
                self.bend_x.append(x + self.bends[k]["ba"] / 2)
                x += self.bends[k]["ba"]
        self.flat_length = x

    def _profile_wire(self):
        """Closed 2D contour (drawn face forward, other face back) as a Workplane ready to extrude."""
        t, s = self.t, self.side
        face_a, face_b = [], []   # items: ("L", p) or ("A", mid, end)
        P = self.pts
        start = P[0]
        other = lambda p, d: _add(p, _left(d), s * t)   # noqa: E731
        face_a.append(("M", start))
        face_b.append(("M", other(start, self.dirs[0])))
        for k, b in enumerate(self.bends):
            a_d, b_d, V = self.dirs[k], self.dirs[k + 1], P[b["i"]]
            tin, tout = _add(V, a_d, -b["sb"]), _add(V, b_d, b["sb"])
            c = _add(tin, _left(a_d), b["rf"] * (1 if b["angle"] > 0 else -1))
            m = _unit((tin[0] + tout[0] - 2 * c[0], tin[1] + tout[1] - 2 * c[1]))
            mid = _add(c, m, b["rf"])
            face_a += [("L", tin), ("A", mid, tout)]
            ro = b["rf"] - t if b["toward"] else b["rf"] + t
            u_in = _unit((tin[0] - c[0], tin[1] - c[1]))
            u_out = _unit((tout[0] - c[0], tout[1] - c[1]))
            face_b += [("L", _add(c, u_in, ro)), ("A", _add(c, m, ro), _add(c, u_out, ro))]
        end = P[-1]
        face_a.append(("L", end))
        face_b.append(("L", other(end, self.dirs[-1])))
        wp = cq.Workplane("XY").moveTo(*start)
        for it in face_a[1:]:
            wp = wp.lineTo(*it[1]) if it[0] == "L" else wp.threePointArc(it[1], it[2])
        # face b walked backwards: a step that ended at q started at the previous step's end
        ends = [it[1] if it[0] != "A" else it[2] for it in face_b]
        wp = wp.lineTo(*ends[-1])
        for j in range(len(face_b) - 1, 0, -1):
            it = face_b[j]
            wp = wp.threePointArc(it[1], ends[j - 1]) if it[0] == "A" else wp.lineTo(*ends[j - 1])
        return wp.close()

    # ------------------------------------------------------------------ features
    def hole(self, seg, u, d, v=0.0):
        """Round hole on segment `seg`, `u` along the drawn face from the segment's start point, `v` across."""
        self.feats.append(("hole", seg, float(u), float(v), {"d": float(d)}))
        return self

    def slot(self, seg, u, length, d, v=0.0, angle=0.0):
        """Slot (centre u, v), `length` end to end, width d, angle 0 = along the segment."""
        self.feats.append(("slot", seg, float(u), float(v), {"length": float(length), "d": float(d), "angle": float(angle)}))
        return self

    def rect(self, seg, u, v, length, height, radius=0.0):
        """Rectangular cut-out centred at (u, v), `length` along the segment, `height` across, corner radius."""
        self.feats.append(("rect", seg, float(u), float(v), {"length": float(length), "height": float(height),
                                                             "radius": float(radius)}))
        return self

    def corners(self, radius, end=-1):
        """Round the two corners of a free end (end 0 = start of the polyline, -1 = its end)."""
        self.feats.append(("corners", 0 if end == 0 else len(self.lens) - 1, 0.0, 0.0,
                           {"radius": float(radius), "end": 0 if end == 0 else -1}))
        return self

    def relief(self, bend, v0, v1):
        """Cut on the bend line (SZ: width 0.8 t) from v0 to v1 across the width: keeps a hole next to the bend
        round. bend = index of the bend (0 = first)."""
        self.reliefs.append((int(bend), float(min(v0, v1)), float(max(v0, v1))))
        return self

    def _sketch(self, wp, kind, prm, v):
        if kind == "hole":
            return wp.center(0, v).circle(prm["d"] / 2)
        if kind == "slot":
            return wp.center(0, v).slot2D(prm["length"], prm["d"], prm["angle"])
        if kind == "rect":
            w = wp.center(0, v).rect(prm["length"], prm["height"])
            return w
        raise ValueError(kind)

    def _tool(self, plane, kind, prm, v, depth):
        wp = self._sketch(cq.Workplane(plane), kind, prm, v)
        if kind == "rect" and prm["radius"] > 0:
            sk = cq.Sketch().rect(prm["length"], prm["height"]).vertices().fillet(prm["radius"])
            wp = cq.Workplane(plane).center(0, v).placeSketch(sk)
        return wp.extrude(depth).val()

    def _vsign(self, plane, want):
        """+1 when the plane's local y points along `want`."""
        y = plane.yDir
        return 1.0 if (y.x * want[0] + y.y * want[1] + y.z * want[2]) >= 0 else -1.0

    def _plane3d(self, seg, u):
        d = self.dirs[seg]
        p = _add(self.pts[seg], d, u)
        m = _left(d)   # towards material when side=+1
        n = (m[0] * self.side, m[1] * self.side)
        o = _add(p, n, -1.0)   # start 1 mm outside the drawn face
        return cq.Plane(origin=(o[0], o[1], 0), xDir=(d[0], d[1], 0), normal=(n[0], n[1], 0))

    def _plane_flat(self, seg, u):
        x = self.flat_x0[seg] + (u - self.sb0[seg])
        return cq.Plane(origin=(x, 0, self.t + 1.0), xDir=(1, 0, 0), normal=(0, 0, -1))

    def _corner_tools(self, prm, flat):
        """Per corner of the free end: a square minus a quarter circle, cut through the thickness."""
        rad, w, t = prm["radius"], self.width, self.t
        seg = 0 if prm["end"] == 0 else len(self.lens) - 1
        u = 0.0 if prm["end"] == 0 else self.lens[seg]
        du = 1.0 if prm["end"] == 0 else -1.0
        if flat:
            pl, vs = self._plane_flat(seg, u), self.side
            vs *= self._vsign(pl, (0, 1, 0))
        else:
            pl = self._plane3d(seg, u)
            vs = self._vsign(pl, (0, 0, 1))
        out = []
        for sv in (-1.0, 1.0):
            vc = vs * sv * (w / 2 - rad)
            sq = cq.Workplane(pl).center(du * rad / 2, vs * sv * (w / 2 - rad / 2)).rect(rad + 0.02, rad + 0.02)
            sq = sq.extrude(t + 2).val()
            cy = cq.Workplane(pl).center(du * rad, vc).circle(rad).extrude(t + 2).val()
            out.append(sq.cut(cy))
        return out

    def _relief_tool3d(self, k, v0, v1):
        b, t = self.bends[k], self.t
        a_d, V = self.dirs[k], self.pts[b["i"]]
        tin = _add(V, a_d, -b["sb"])
        sgn = 1 if b["angle"] > 0 else -1
        c = _add(tin, _left(a_d), b["rf"] * sgn)
        u0 = _unit((tin[0] - c[0], tin[1] - c[1]))
        th = math.radians(b["angle"])
        half = (R.RELIEF_CUT_W * t / 2) / (b["r"] + b["K"] * t)
        big = b["r"] + t + 2.0
        pts = [c]
        for f in (th / 2 - half, th / 2, th / 2 + half):
            ca, sa = math.cos(f), math.sin(f)
            pts.append(_add(c, (u0[0] * ca - u0[1] * sa, u0[0] * sa + u0[1] * ca), big))
        return cq.Workplane("XY").polyline(pts).close().extrude(v1 - v0).translate((0, 0, v0)).val()

    # ------------------------------------------------------------------ results
    def _relieved(self, bk, v, half_v):
        return any(rk == bk and v0 <= v - half_v + 1e-9 and v + half_v <= v1 + 1e-9 for rk, v0, v1 in self.reliefs)

    def _report(self):
        if not self._printed:
            self._printed = True
            for w in self.check():
                print(f"[sheet] {self.name}: {w['level']}: {w['msg']}")

    def shape(self, frame=None):
        """The bent part (cq.Shape). frame = (origin, x direction, y direction) of the polyline plane in the model."""
        self._report()
        w = self.width
        body = self._profile_wire().extrude(w).translate((0, 0, -w / 2)).val()
        tools = []
        for kind, seg, u, v, prm in self.feats:
            if kind == "corners":
                tools += self._corner_tools(prm, False)
                continue
            pl = self._plane3d(seg, u)
            tools.append(self._tool(pl, kind, prm, v * self._vsign(pl, (0, 0, 1)), self.t + 2))
        tools += [self._relief_tool3d(k, v0, v1) for k, v0, v1 in self.reliefs]
        if tools:
            body = body.cut(*tools).clean()
        if frame:
            body = body.moved(_frame_loc(frame))
        return body

    def flat_shape(self):
        """Flat pattern: x = developed length from 0, y = width (centred), z = 0..t, drawn face on top (z = t)."""
        w, t = self.width, self.t
        body = cq.Solid.makeBox(self.flat_length, w, t, cq.Vector(0, -w / 2, 0))
        tools = []
        for kind, seg, u, v, prm in self.feats:
            if kind == "corners":
                tools += self._corner_tools(prm, True)
                continue
            pl = self._plane_flat(seg, u)
            tools.append(self._tool(pl, kind, prm, v * self.side * self._vsign(pl, (0, 1, 0)), t + 2))
        for k, v0, v1 in self.reliefs:
            cw = R.RELIEF_CUT_W * t
            y0, y1 = sorted((v0 * self.side, v1 * self.side))
            tools.append(cq.Solid.makeBox(cw, y1 - y0, t + 2, cq.Vector(self.bend_x[k] - cw / 2, y0, -1)))
        if tools:
            body = body.cut(*tools).clean()
        return body

    def bend_table(self):
        """Per bend: flat position of the bend line, angle, direction (UP = towards the drawn face), r, K."""
        return [{"bend": k, "x": round(self.bend_x[k], 3), "angle": round(abs(b["angle"]), 2),
                 "dir": "DOWN" if b["toward"] else "UP", "r": b["r"], "K": round(b["K"], 3),
                 "ba": round(b["ba"], 3)} for k, b in enumerate(self.bends)]

    def dxf(self, path):
        """Flat pattern as DXF: layer CUT (outline, holes), BEND (bend lines + text), viewed on the drawn face."""
        from cadquery.occ_impl.exporters.dxf import DxfDocument
        face = cq.Workplane("XY").add(self.flat_shape()).faces(">Z").val()
        doc = DxfDocument(setup=True)
        doc.add_layer("CUT", color=7).add_layer("BEND", color=1, linetype="DASHED").add_shape(face, "CUT")
        msp = doc.document.modelspace()
        for b in self.bend_table():
            x = b["x"]
            msp.add_line((x, -self.width / 2), (x, self.width / 2), dxfattribs={"layer": "BEND"})
            msp.add_text(f"{b['dir']} {b['angle']:g} R{b['r']:g}", height=max(2.0, self.width / 15),
                         dxfattribs={"layer": "BEND", "rotation": 90}).set_placement((x - 1, -self.width / 2 + 1))
        doc.document.saveas(path)
        return path

    def info(self):
        """For <model>.parts.json: process, material, thickness, flat size, bends."""
        fam, _, _, rho = R.family(self.material)
        vol = self.flat_length * self.width * self.t
        return {"type": "custom", "material": self.material, "process": "sheet metal (laser + press brake)",
                "sheet": {"t": self.t, "flat": [round(self.flat_length, 2), self.width], "bends": self.bend_table(),
                          "mass_kg_flat": round(vol * rho / 1e6, 3)}}

    # ------------------------------------------------------------------ rules
    def check(self):
        out, t, mat = [], self.t, self.material
        add = lambda lvl, rule, msg: out.append({"level": lvl, "rule": rule, "msg": msg})  # noqa: E731
        bmin, die, bsrc = R.min_flange(mat, t)
        for k, b in enumerate(self.bends):
            rmin, src = R.min_radius(mat, t, b["angle"], self.parallel)
            if b["r"] < rmin - 1e-9:
                add("error", "min_radius", f"bend {k}: r {b['r']:g} < {rmin:g} ({src}) for t {t:g} {mat}: cracks; "
                    f"use r >= {rmin:g} or a cold-forming grade")
            if b["r"] < 0.5 * t:
                add("warn", "radius_shop", f"bend {k}: r {b['r']:g} < 0.5 t: the shop changes the angle (SZ)")
        for k, s in enumerate(self.straight):
            if s < -1e-9:
                add("error", "overlap", f"segment {k}: bends overlap (straight part {s:.2f} mm): longer segment or "
                    "smaller radius")
        # flange length measured on the outer side of each bend (outer virtual sharp)
        for k in range(len(self.lens)):
            outer = self.straight[k]
            for b in ([self.bends[k - 1]] if k > 0 else []) + ([self.bends[k]] if k < len(self.bends) else []):
                outer += (b["r"] + t) * math.tan(math.radians(abs(b["angle"])) / 2)
            if self.bends and outer < bmin - 1e-6:
                add("error", "min_flange", f"segment {k}: flange {outer:.1f} mm < min {bmin:.1f} for t {t:g} "
                    f"(die {die:g} mm, {bsrc}): the die cannot bend it")
        # holes and cut-outs next to bends
        pending = {}   # bend -> [(level, text, v0, v1)]
        for kind, seg, u, v, prm in self.feats:
            if kind == "corners":
                continue
            half_u = {"hole": prm.get("d", 0) / 2, "slot": prm.get("length", 0) / 2 if not prm.get("angle") else
                      prm.get("d", 0) / 2, "rect": prm.get("length", 0) / 2}[kind]
            size = max(prm.get("d", 0), prm.get("length", 0), prm.get("height", 0))
            half_v = {"hole": prm.get("d", 0) / 2, "slot": prm.get("d", 0) / 2, "rect": prm.get("height", 0) / 2}[kind]
            if abs(v) + half_v > self.width / 2 + 1e-9:
                add("error", "outside", f"{kind} on segment {seg} at v {v:g} reaches over the edge of the strip")
            ends = []
            if seg > 0:
                ends.append((seg - 1, (u - half_u) - self.sb0[seg]))
            if seg < len(self.bends):
                ends.append((seg, (self.lens[seg] - self.sb1[seg]) - (u + half_u)))
            for bk, dist in ends:
                b = self.bends[bk]
                need = max(2.0 * t if kind == "hole" else 2.5 * t, bmin - (b["r"] + t))
                if self._relieved(bk, v, half_v):
                    continue
                if dist < need - 1e-9:
                    lvl = "error" if (dist < 0 or size > R.HOLE_BIG) else "warn"
                    pending.setdefault(bk, []).append(
                        (lvl, f"{kind} size {size:g} on segment {seg} (v {v:g}): {dist:.1f} mm from bend {bk} (tangent "
                         f"line) < {need:.1f} (2 t from the bend; SZ: holes > 5 mm stay out of the min. flange "
                         f"{bmin:.1f}): it goes oval", v - half_v - t, v + half_v + t))
        for bk, items in pending.items():
            cut = sum(v1 - v0 for _, _, v0, v1 in items)
            for lvl, text, v0, v1 in items:
                if cut > 0.5 * self.width:
                    fix = (f"a relief cut would take {cut:.0f} of {self.width:g} mm of the bend: use a thinner sheet "
                           f"(smaller r and min. flange), move the hole away from the bend or lengthen the flange")
                else:
                    fix = f"move it, or p.relief({bk}, {v0:g}, {v1:g}) (cut {R.RELIEF_CUT_W:g} t on the bend line)"
                add(lvl, "hole_near_bend", f"{text}. Fix: {fix}")
            for free, dist in ((seg == 0, u - half_u), (seg == len(self.lens) - 1, self.lens[seg] - u - half_u)):
                if free and dist < t - 1e-9:
                    add("warn", "edge", f"{kind} on segment {seg}: {dist:.1f} mm from the free end < t")
        # holes in the min-flange zone: sum <= 10 % of the bend length (SZ)
        for bk, b in enumerate(self.bends):
            near = [f for f in self.feats if f[0] == "hole" and f[1] in (bk, bk + 1)
                    and not self._relieved(bk, f[3], f[4]["d"] / 2)]
            osb = (b["r"] + t) * math.tan(math.radians(abs(b["angle"])) / 2)   # tangent -> outer virtual sharp
            s = sum(f[4]["d"] for f in near
                    if osb + (f[2] - self.sb0[f[1]] if f[1] == bk + 1 else self.lens[f[1]] - self.sb1[f[1]] - f[2]) < bmin)
            if s > R.HOLE_SUM_FRAC * self.width + 1e-9:
                add("warn", "holes_sum", f"bend {bk}: holes in the min. flange zone sum {s:g} mm > 10 % of the bend "
                    f"length {self.width:g} (SZ)")
        return out


def _frame_loc(frame):
    o, x, y = (cq.Vector(*map(float, a)) for a in frame)
    z = x.cross(y)
    return cq.Location(cq.Plane(origin=o, xDir=x, normal=z))


def nest_check(inner, bend_i, outer, bend_o):
    """One bent part lies in the bend of another (a trough in a bracket, a lid in a tray): the wrapped part's OUTER radius
    (r + t of its bend) must not be bigger than the wrapper's INNER radius, or the corners collide. Returns a dict
    {"level", "rule", "msg"} when it does not fit, else None (self-enhance log 10: found by hand on the mill's trough
    brackets, a 6 mm bracket needs r 8 and the 2 mm trough corner is 5)."""
    ri = inner.bends[bend_i]["r"] + inner.t
    ro = outer.bends[bend_o]["r"]
    if ri > ro + 1e-9:
        return {"level": "error", "rule": "nest_radius",
                "msg": f"{inner.name} bend {bend_i} has outer radius {ri:g} (r {inner.bends[bend_i]['r']:g} + t {inner.t:g}) but it lies in "
                       f"{outer.name} bend {bend_o} with inner radius {ro:g}: the corners collide. Raise the wrapper's r to >= {ri:g}"}
    return None


def from_lengths(lengths, angles, **kw):
    """Polyline from flange lengths (drawn face, virtual sharps) and signed bend angles in degrees (+ = left turn)."""
    pts, h = [(0.0, 0.0)], 0.0
    p = (0.0, 0.0)
    for i, L in enumerate(lengths):
        p = (p[0] + L * math.cos(h), p[1] + L * math.sin(h))
        pts.append(p)
        if i < len(angles):
            h += math.radians(angles[i])
    return Sheet(pts, **kw)
