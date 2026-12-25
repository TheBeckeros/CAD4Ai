"""A shaft and its hub joints from what sits on them: one list instead of a dozen table look-ups.

    from cadtools.shaft import shaft, hub_joint
    s = shaft([("bearing", "6205-2RS"), ("shoulder", 8), ("hub", 32, 30), ("d", 25, 20), ("bearing", "6205-2RS"), ("ring",)])
    gear = s.hubs[0].cut_hub(gear)          # its keyway, from the same key as the keyseat already cut in the shaft
    s.add_to(assy, "SH")                    # SH_SHAFT, SH_BEARING_1, SH_KEY_1, SH_RING_1 ... with their codes
    s.stations                              # [(z0, z1, "bearing 6205-2RS", d)]: where to put the gear, what holds what

The list runs along the axis from z = 0: ("d", diameter, length) a plain piece; ("bearing", code) a seat of its width;
("ring",) a DIN 471 groove and ring behind the seat before it, with the land the table asks for; ("hub", d, length[, "free"])
a seat with a parallel key DIN 6885 (free: no key); ("shoulder", length[, d]) a collar, by default as high as the bearings beside it
want. What cannot be put together (a bearing that would have to pass a thicker piece from both ends) and shoulders outside the
bearing table raise ValueError with the numbers. Fits are not in the model: `cad4ai fits M` proposes them."""
import math

from . import std
from .parts import place
from .strojtab import light as st


def _loc(at, axis, radial):
    """Frame whose x runs along the axis and z out of the shaft: how a key lies in it."""
    import cadquery as cq
    return cq.Plane(origin=tuple(at), xDir=tuple(axis), normal=tuple(radial)).location


class HubJoint:
    """A parallel key between a shaft d and a hub of length L: the key, both grooves, all by DIN 6885."""

    def __init__(self, d, L, at=(0, 0, 0), up=(0, 0, 1), side=(1, 0, 0), key_L=None):
        self.key = st.key(d, key_L if key_L is not None else L - 1)
        self.d, self.L = d, L
        self.code = self.key.designation
        n = math.sqrt(sum(x * x for x in up))
        up = tuple(x / n for x in up)
        k = sum(a * b for a, b in zip(side, up))
        radial = tuple(a - k * b for a, b in zip(side, up))
        m = math.sqrt(sum(x * x for x in radial))
        if m < 1e-9:
            raise ValueError("side points along the shaft: give a direction across it")
        radial = tuple(x / m for x in radial)
        dims = std.dims(self.code)
        self.loc = _loc([at[i] + radial[i] * (d / 2 - dims["t1"]) for i in range(3)], up, radial)

    def _put(self, wp):
        import cadquery as cq
        return cq.Workplane("XY").newObject([v.moved(self.loc) for v in wp.vals()])

    def part(self):
        """The key in its place."""
        w = self._put(std.part(self.code))
        w._cad4ai_std = {"standard": self.code, "type": "purchased"}
        return w

    def cut_shaft(self, body):
        return body.cut(self._put(std.tool(self.code, "shaft")))

    def cut_hub(self, body):
        return body.cut(self._put(std.tool(self.code, "hub")))


def hub_joint(d, L, at=(0, 0, 0), up=(0, 0, 1), side=(1, 0, 0), key_L=None):
    """Key joint of a hub of length L on a shaft d. `at`: point on the axis at the middle of the hub, `up` the axis, `side` where
    the key lies. -> .code, .part(), .cut_shaft(body), .cut_hub(body)."""
    return HubJoint(d, L, at, up, side, key_L)


class Shaft:
    def __init__(self):
        self.body, self.parts, self.hubs, self.stations, self.length = None, {}, [], [], 0.0

    def add_to(self, assy, prefix="SH", color=None):
        assy.add(self.body, name=f"{prefix}_SHAFT", color=color)
        for name, (_, wp) in self.parts.items():
            assy.add(wp, name=f"{prefix}_{name}")
        return assy


def _shoulder_for(rows, i):
    """Collar height wanted by the seats beside row i (largest bearing shoulder, else a step of 15 %)."""
    want = []
    for j in (i - 1, i + 1):
        while 0 <= j < len(rows) and rows[j][0] == "ring":
            j += 1 if j > i else -1
        if 0 <= j < len(rows):
            kind, a = rows[j][0], rows[j][1:]
            want.append(st.bearing(a[0]).shaft_shoulder_d if kind == "bearing" else round(a[0] + max(4.0, 0.15 * a[0])))
    if not want:
        raise ValueError("a shoulder needs a seat beside it, or its own diameter: (\"shoulder\", length, d)")
    return max(want)


def shaft(rows, at=(0, 0, 0), up=(0, 0, 1), side=(1, 0, 0), chamfer=1.0):
    """The shaft of a list of what sits on it (see the module). -> Shaft: .body, .parts {name: (code, placed part)}, .hubs,
    .stations [(z0, z1, what, d)], .length, .add_to(assy, prefix)."""
    import cadquery as cq
    rows = [tuple(r) for r in rows]
    seg, grooves, puts, keys = [], [], [], []
    z, last_d = 0.0, None
    for i, r in enumerate(rows):
        kind = r[0]
        if kind == "d":
            d, L, what = float(r[1]), float(r[2]), "plain"
        elif kind == "bearing":
            b = st.bearing(r[1])
            d, L, what = float(b.d), float(b.B), f"bearing {r[1]}"
            puts.append(("BEARING", r[1], z))
        elif kind == "shoulder":
            d, L, what = float(r[2]) if len(r) > 2 else float(_shoulder_for(rows, i)), float(r[1]), "shoulder"
        elif kind == "hub":
            d, L, what = float(r[1]), float(r[2]), f"hub d{r[1]:g}"
            if "free" not in r[3:]:
                keys.append((d, L, z + L / 2))
        elif kind == "ring":
            if last_d is None:
                raise ValueError("(\"ring\",) stands behind the seat it closes")
            c = st.circlip(last_d)
            d, L, what = last_d, round(c.groove_w + c.edge_min, 2), f"ring DIN 471 {last_d:g}"
            grooves.append((last_d, z))
            puts.append(("RING", f"DIN 471 {last_d:g}", z))
        else:
            raise ValueError(f"unknown row {kind!r}: d, bearing, shoulder, hub, ring")
        seg.append((z, z + L, what, d))
        z, last_d = round(z + L, 6), d
    _check(rows, seg)
    # equal neighbours are one cylinder (a face between them would be no edge of the real part)
    body, k = None, 0
    while k < len(seg):
        e = k
        while e + 1 < len(seg) and seg[e + 1][3] == seg[k][3]:
            e += 1
        c = cq.Workplane("XY").workplane(offset=seg[k][0]).circle(seg[k][3] / 2).extrude(seg[e][1] - seg[k][0])
        body = c if body is None else body.union(c)
        k = e + 1
    if chamfer:
        body = body.faces("<Z or >Z").edges().chamfer(min(chamfer, 0.1 * min(seg[0][3], seg[-1][3])))
    for d, z0 in grooves:
        body = st.cut_circlip_groove(body, d, z0, std="DIN")
    out = Shaft()
    out.length, out.stations = z, seg
    ax = _unit(up)

    def pt(t):
        return tuple(at[i] + ax[i] * t for i in range(3))
    body = place(body, at=at, up=up)
    for n, (d, L, zm) in enumerate(keys, 1):
        j = HubJoint(d, L, pt(zm), up, side)
        body = j.cut_shaft(body)
        out.hubs.append(j)
        out.parts[f"KEY_{n}"] = (j.code, j.part())
    count = {}
    for role, code, z0 in puts:
        count[role] = count.get(role, 0) + 1
        out.parts[f"{role}_{count[role]}"] = (code, place(code, at=pt(z0), up=up))
    out.body = body
    return out


def _unit(v):
    n = math.sqrt(sum(x * x for x in v))
    return tuple(x / n for x in v)


def _check(rows, seg):
    for i, r in enumerate(rows):
        if r[0] not in ("bearing", "hub"):
            continue
        d = seg[i][3]
        left, right = max((s[3] for s in seg[:i]), default=0), max((s[3] for s in seg[i + 1:]), default=0)
        if min(left, right) > d:
            raise ValueError(f"{seg[i][2]} on d{d:g} cannot be put on: d{left:g} stands before it and d{right:g} behind it")
        if r[0] == "bearing":
            t = st.bearing(r[1])
            for s in (seg[i - 1] if i else None, seg[i + 1] if i + 1 < len(seg) else None):
                if s and s[3] > d and s[3] < t.shaft_shoulder_d - 0.05:
                    raise ValueError(f"the step d{s[3]:g} beside bearing {r[1]} is too low: the table wants at least d{t.shaft_shoulder_d:g} "
                                     f"(put (\"shoulder\", 3) between them, or make the seat beside it larger)")
