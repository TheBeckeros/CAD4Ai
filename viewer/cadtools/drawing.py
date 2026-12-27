"""A workshop drawing of a made part straight from the model: `cad4ai drawing M.cad4ai PART [--out FILE.svg|.dxf|.html] [--sheet A4|A3]`.

Views in first angle projection (ISO 128) with hidden edges, a section when the inside matters, running dimensions from one corner (or from
the end of a turned part), diameters, holes with their depth, counterbore and thread, corner radii, a small picture in space and a title
block. Every number is measured on the exact shape. What the shape does not say is asked for, not invented: fits, roughness and
tolerances come from parts.json ("drawing": {"fits": {"25": "k6"}, "tolerance": "ISO 2768-mK", "ra": 3.2, "notes": ["..."]})."""
import html
import math
import os
import re

import numpy as np

from . import core

SHEETS = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420)}
SCALES = (10, 5, 2, 1, .5, .2, .1, .05, .02)
H = 2.5           # [mm] height of the figures
GAP = 4.0         # [mm] between two labels of a row
T = {"en": {"thru": "through", "mat": "Material", "mass": "Mass", "scale": "Scale", "tol": "General tolerances", "sheet": "Sheet", "part": "Part", "n": "Pieces", "ra": "Surface", "edges": "Edges", "prop": "Fits in brackets are proposals"},
     "cs": {"thru": "skrz", "mat": "Materiál", "mass": "Hmotnost", "scale": "Měřítko", "tol": "Všeobecné tolerance", "sheet": "List", "part": "Díl", "n": "Kusů", "ra": "Povrch", "edges": "Hrany", "prop": "Uložení v závorkách je návrh k potvrzení"}}


# ---------------------------------------------------------------- what the part is

def _surfaces(shape):
    """[(kind, area, axis or normal, point, radius, face)] of the faces."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp
    from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_Torus
    from OCP.GProp import GProp_GProps
    out = []
    for f in core.faces(shape):
        s = BRepAdaptor_Surface(f)
        g = GProp_GProps()
        BRepGProp.SurfaceProperties_s(f, g)
        k, v = s.GetType(), None
        if k == GeomAbs_Plane:
            v = ("plane", s.Plane().Axis(), 0.0)
        elif k == GeomAbs_Cylinder:
            v = ("cyl", s.Cylinder().Axis(), s.Cylinder().Radius())
        elif k == GeomAbs_Cone:
            v = ("cone", s.Cone().Axis(), s.Cone().RefRadius())
        elif k == GeomAbs_Torus:
            v = ("torus", s.Torus().Axis(), s.Torus().MinorRadius())
        if v:
            d, p = v[1].Direction(), v[1].Location()
            out.append((v[0], g.Mass(), np.array([d.X(), d.Y(), d.Z()]), np.array([p.X(), p.Y(), p.Z()]), v[2], f))
        else:
            out.append(("free", g.Mass(), None, None, 0.0, f))
    return out


def _axis_of(sf):
    """(axis, point) when the part is turned: nearly all its surface goes round one line or stands square to it."""
    lines = []
    for k, a, d, p, _, _ in sf:
        if k in ("cyl", "cone", "torus"):
            for ln in lines:
                if abs(ln[0] @ d) > 0.99999 and np.linalg.norm(np.cross(p - ln[1], ln[0])) < 0.01:
                    ln[2] += a
                    break
            else:
                lines.append([d, p, a])
    if not lines:
        return None
    d, p, a = max(lines, key=lambda x: x[2])
    flat = sum(x[1] for x in sf if x[0] == "plane" and abs(x[2] @ d) > 0.99999)
    total = sum(x[1] for x in sf)
    return (d, p) if (a + flat) / total > 0.8 and a / total > 0.35 else None


def _shaft(shape, cyl):
    """The axis of a part that lies like a shaft without being round (a crankshaft): several full pins along its longest side."""
    pins = [c for c in cyl if not c["concave"] and c["ang"] >= 1.9 * math.pi]
    if len(pins) < 2:
        return None
    d = np.array(max(pins, key=lambda c: c["area"])["dir"])
    if sum(abs(np.dot(c["dir"], d)) > .9999 for c in pins) < 2:
        return None
    V, _ = core.mesh(shape)
    e = np.eye(3)[int(np.argmin(np.abs(d)))]
    x = _u(np.cross(d, e))
    return d if np.ptp(V @ d) > 1.3 * max(np.ptp(V @ x), np.ptp(V @ np.cross(d, x))) else None


def _frame(shape, sf, turned):
    """Rows x (to the right), y (up), z (towards the reader) of the main view."""
    weight = []

    def add(d, w):
        for e in weight:
            if abs(e[0] @ d) > 0.9999:
                e[1] += w
                return
        weight.append([d / np.linalg.norm(d), w])
    if turned:
        x = turned[0]
        side = [(a, n) for k, a, n, _, _, _ in sf if n is not None and abs(n @ x) < 1e-4]
        z = max(side, key=lambda t: t[0])[1] if side else np.cross(x, np.eye(3)[int(np.argmin(np.abs(x)))])
        x = x * (1 if x[int(np.argmax(np.abs(x)))] > 0 else -1)
        x, z = _u(x), _u(z - (z @ _u(x)) * _u(x))
        return np.array([x, np.cross(z, x), z])
    for k, a, n, _, _, _ in sf:
        if k == "plane":
            add(n, a)
        elif k == "cyl":
            add(n, .5 * a)
    if not weight:
        return np.eye(3)[[0, 2, 1]] * np.array([[1], [1], [-1]])
    weight.sort(key=lambda t: -t[1])
    z = weight[0][0]
    rest = [w for w in weight[1:] if abs(w[0] @ z) < 1e-4]
    x = rest[0][0] if rest else np.cross(z, np.eye(3)[int(np.argmin(np.abs(z)))])
    x = x / np.linalg.norm(x)
    y = np.cross(z, x)
    V, _ = core.mesh(shape)
    if np.ptp(V @ y) > np.ptp(V @ x) * 1.02:       # lies on its long side
        x, y = y, -x
    lead = lambda v: v * (1 if v[int(np.argmax(np.abs(v)))] > 0 else -1)  # noqa: E731
    x, y = lead(x), lead(y)
    return np.array([x, y, np.cross(x, y)])


class Fits:
    """Fits by diameter as parts.json states them; else what fits.py proposes for that very seat, in brackets."""

    def __init__(self, given, proposed):
        self.given, self.proposed, self.used = given, proposed, []

    def __call__(self, d, bore, at, axis=None):
        k = f"{round(d, 3):g}"
        if k in self.given:
            return f" {self.given[k]}"
        got = []
        for r in self.proposed:
            u = np.array(r["dir"])
            if abs(r["d"] - d) < .03 and (r["kind"] == "bore") == bore and np.linalg.norm(np.cross(np.array(at) - np.array(r["foot"]), u)) < .05 \
                    and r["t0"] - .1 <= np.array(at) @ u <= r["t1"] + .1:
                got.append(r)
        if not got:
            return ""
        self.used += [g for g in got if g not in self.used]
        return f" ({'/'.join(dict.fromkeys(g['fit'] for g in got))})"


# ---------------------------------------------------------------- views

def _poly(edge, tol):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection
    c = BRepAdaptor_Curve(edge)
    q = GCPnts_QuasiUniformDeflection(c, tol)
    if not q.IsDone() or q.NbPoints() < 2:
        return None
    return np.array([(q.Value(i).X(), q.Value(i).Y()) for i in range(1, q.NbPoints() + 1)])


def _project(shape, R, tol, hidden=True):
    """Visible and hidden lines of the shape seen along -R[2], in the plane of R[0], R[1]."""
    from OCP.BRepLib import BRepLib
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    algo = HLRBRep_Algo()
    algo.Add(shape)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*R[2]), gp_Dir(*R[0]))))
    algo.Update()
    algo.Hide()
    to = HLRBRep_HLRToShape(algo)
    out = {"vis": [], "thin": [], "hid": []}
    for key, get in (("vis", to.VCompound), ("vis", to.OutLineVCompound), ("thin", to.Rg1LineVCompound), ("hid", to.HCompound), ("hid", to.OutLineHCompound)):
        if key == "hid" and not hidden:
            continue
        c = get()
        if c is None or c.IsNull():
            continue
        BRepLib.BuildCurves3d_s(c)
        e = TopExp_Explorer(c, TopAbs_EDGE)
        while e.More():
            p = _poly(TopoDS.Edge_s(e.Current()), tol)
            if p is not None:
                out[key].append(p)
            e.Next()
    return out


def _section(shape, R, at):
    """The half behind the plane through `at` square to R[2], and the cut faces as polygons with holes."""
    import cadquery as cq
    V, _ = core.mesh(shape)
    s = float(np.linalg.norm(np.ptp(V, axis=0))) * 2 + 10
    pl = cq.Plane(origin=tuple(at), xDir=tuple(R[0]), normal=tuple(R[2]))
    half = cq.Shape.cast(shape).cut(cq.Workplane(pl).rect(s, s).extrude(s).val())
    rings, tol = [], 0.02
    for f in half.Faces():
        n = f.normalAt()
        if f.geomType() == "PLANE" and abs(np.dot(n.toTuple(), R[2])) > 0.9999 and abs(np.dot(np.array(f.Center().toTuple()) - at, R[2])) < 1e-3:
            for w in [f.outerWire(), *f.innerWires()]:
                pts = []
                for e in w.Edges():
                    m = 2 if e.geomType() == "LINE" else 24
                    pts.append(np.array([e.positionAt(i / (m - 1)).toTuple() for i in range(m)]) @ R[:2].T)
                rings.append(_chain(pts, tol))
    return half.wrapped, [r for r in rings if len(r) > 2]


def _chain(pts, tol):
    """Pieces of an outline joined end to end."""
    line, rest = list(pts[0]), list(pts[1:])
    while rest:
        k, rev = min(((i, r) for i in range(len(rest)) for r in (0, 1)), key=lambda t: np.linalg.norm(rest[t[0]][-1 if t[1] else 0] - line[-1]))
        p = rest.pop(k)
        line += list(p[::-1] if rev else p)[1:]
    return np.array(line)


# ---------------------------------------------------------------- features

def _inside(shape):
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_IN
    c = BRepClass3d_SolidClassifier(shape)

    def test(p):
        c.Perform(gp_Pnt(*map(float, p)), 1e-6)
        return c.State() == TopAbs_IN
    return test


def _holes(shape, marks):
    """[{axis, at, steps: [(d, depth, thread)], through, r}] coaxial bores as one hole, seen from its open end; and the pins."""
    from . import digest
    cyl, test, used, holes = digest._cyl_features(shape), _inside(shape), set(), []
    V, _ = core.mesh(shape)
    for i, c in enumerate(cyl):
        if not c["concave"] or c["ang"] < 1.9 * math.pi or i in used:
            continue
        a, o = np.array(c["dir"]), np.array(c["foot"])
        same = [j for j, k in enumerate(cyl) if k["concave"] and k["ang"] >= 1.9 * math.pi and abs(np.dot(k["dir"], a)) > 0.99999
                and np.linalg.norm(np.cross(np.array(k["foot"]) - o, a)) < 0.01]
        part = []
        for j in same:
            k = cyl[j]
            s = np.sign(np.dot(k["dir"], a))
            t = sorted((s * k["t0"] + (np.array(k["foot"]) - o) @ a, s * k["t1"] + (np.array(k["foot"]) - o) @ a))
            part.append((t[0], t[1], k["r"]))
        part.sort()
        runs = [[part[0]]]                       # bores with material between them are two holes
        for p in part[1:]:
            mid = (runs[-1][-1][1] + p[0]) / 2
            if p[0] - runs[-1][-1][1] > 0.05 and test(o + a * mid):
                runs.append([p])
            else:
                runs[-1].append(p)
        used.update(same)
        for run in runs:
            lo, hi = run[0][0], max(p[1] for p in run)
            open_lo = not test(o + a * (lo - .35 * 2 * run[0][2] - .05))
            open_hi = not test(o + a * (hi + .35 * 2 * run[-1][2] + .05))
            # looked at from the open end; from both: from the wider one
            flip = open_hi and (not open_lo or run[-1][2] > run[0][2] + 1e-6)
            out = -a if not flip else a              # direction out of the hole
            top = hi if flip else lo
            steps = []
            for t0, t1, r in (reversed(run) if flip else run):
                th = next((m for m in marks if abs(abs(np.dot(m["a"], a)) - 1) < 1e-4 and np.linalg.norm(np.cross(m["o"] - o, a)) < .02 and abs(m["r"] - r) < .15 * r
                           and m["lo"](o, a) < t1 - .01 and m["hi"](o, a) > t0 + .01), None)
                steps.append({"d": 2 * r, "depth": abs((t0 if flip else t1) - top), "mid": abs((t0 + t1) / 2 - top), "thread": th and th["text"], "thread_len": th and th["len"]})
            holes.append({"axis": out, "at": o + a * top, "steps": steps, "through": open_lo and open_hi, "r": max(p[2] for p in run)})
    pins = [c for c in cyl if not c["concave"] and c["ang"] >= 1.9 * math.pi]
    return holes, pins, cyl


def _marks(inst, step):
    """Cosmetic threads of the part (native.py "threads") in the model's frame."""
    from . import native, std
    if not native.is_native(step):
        return []
    man = native._model_manifest(native.folder_of(step))
    ins = next((i for i in man["instances"] if i["name"] == inst.owner), None)
    out = []
    if not ins:
        return out
    m = np.array(ins["m"], float)
    for p, r, o, a, ln in (man["shapes"][ins["shape"]].get("threads") or {}).values():
        a, o = m[:, :3] @ np.array(a, float), m[:, :3] @ np.array(o, float) + m[:, 3]
        d = 2 * r                                 # drawn on the nominal diameter, or on the tapping drill
        own = [(abs(float(k[1:]) - d), k) for k, v in std.THREAD.items() if abs(v[0] - p) < 1e-6]
        drill = [(abs(v[1] - d), k) for k, v in std.THREAD.items() if abs(v[0] - p) < 1e-6]
        near = min(own + drill, default=(9, ""))   # the pitch decides: 5 mm with a pitch of 1 is the drill of M6, not an M5
        text = near[1] if near[0] < .15 else f"M{round(d, 1):g}×{p:g}"
        ends = lambda O, A, o=o, a=a, ln=ln: sorted(((o - O) @ A, (o + a * ln - O) @ A))  # noqa: E731
        out.append({"a": a, "o": o, "r": r, "len": ln, "text": text, "lo": lambda O, A, e=ends: e(O, A)[0], "hi": lambda O, A, e=ends: e(O, A)[1]})
    return out


def _fmt(x, lang="en"):
    s = f"{round(x, 2):.2f}".rstrip("0").rstrip(".")
    return (s or "0").replace(".", "," if lang == "cs" else ".").replace("-0", "0") if abs(x) < .005 else s.replace(".", "," if lang == "cs" else ".")


def _hole_text(h, n, lang, fits):
    f = lambda x: _fmt(x, lang)  # noqa: E731
    main = min(h["steps"], key=lambda s: s["d"]) if h["through"] else h["steps"][-1]
    bits = []
    for s in h["steps"]:
        last = s is h["steps"][-1]
        d = s["thread"] or f"⌀{f(s['d'])}" + fits(s["d"], True, h["at"] - h["axis"] * s["mid"])
        if s is not main:
            bits.append(d + ("" if last and h["through"] else f" ↧{f(s['depth'])}"))
        elif h["through"]:
            bits.insert(0, d + (f" ↧{f(s['thread_len'])}" if s["thread"] and s["thread_len"] < s["depth"] - .5 and len(h["steps"]) == 1 else ""))
        else:
            bits.insert(0, d + (f" ↧{f(s['thread_len'])}" if s["thread"] and s["thread_len"] < s["depth"] - .1 else "") + (f"/⌀ ↧{f(s['depth'])}" if s["thread"] and s["thread_len"] < s["depth"] - .1 else f" ↧{f(s['depth'])}"))
    return (f"{n}× " if n > 1 else "") + ", ".join(bits) + (f" {T[lang]['thru']}" if h["through"] else "")


# ---------------------------------------------------------------- the sheet

class Sheet:
    """Lines, texts and hatches in millimetres of paper, y upwards; written as SVG or DXF."""

    def __init__(self, w, h):
        self.w, self.h, self.items = w, h, []

    def line(self, pts, kind="vis"):
        self.items.append(("line", kind, np.asarray(pts, float)))

    def text(self, x, y, s, h=H, anchor="start", rot=0, bold=False):
        self.items.append(("text", "text", (x, y, str(s), h, anchor, rot, bold)))

    def hatch(self, rings):
        self.items.append(("hatch", "hatch", [np.asarray(r, float) for r in rings]))

    def arrow(self, tip, d, size=2.2):
        d = np.asarray(d, float) / (np.linalg.norm(d) or 1)
        n = np.array([-d[1], d[0]])
        t = np.asarray(tip, float)
        self.items.append(("fill", "dim", np.array([t, t - d * size + n * size * .17, t - d * size - n * size * .17])))

    def dot(self, p):
        a = np.linspace(0, 2 * math.pi, 13)
        self.items.append(("fill", "dim", np.c_[p[0] + .45 * np.cos(a), p[1] + .45 * np.sin(a)]))

    WIDTH = {"vis": .5, "thin": .18, "hid": .25, "dim": .18, "axis": .18, "frame": .5, "fine": .28}
    DASH = {"hid": "2.4 1.2", "axis": "7 1 1 1"}

    def svg(self):
        y = lambda v: self.h - v  # noqa: E731
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}mm" height="{self.h}mm" viewBox="0 0 {self.w} {self.h}" font-family="Arial, Helvetica, sans-serif">',
             '<defs><pattern id="h" width="2.4" height="2.4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="2.4" stroke="#000" stroke-width=".18"/></pattern></defs>',
             f'<rect width="{self.w}" height="{self.h}" fill="#fff"/>']
        for t, kind, v in self.items:
            if t == "hatch":
                d = " ".join("M" + " L".join(f"{p[0]:.3f} {y(p[1]):.3f}" for p in r) + "Z" for r in v)
                o.append(f'<path d="{d}" fill="url(#h)" fill-rule="evenodd"/>')
        for t, kind, v in self.items:
            if t == "line":
                dash = f' stroke-dasharray="{self.DASH[kind]}"' if kind in self.DASH else ""
                o.append(f'<path d="M{" L".join(f"{p[0]:.3f} {y(p[1]):.3f}" for p in v)}" fill="none" stroke="#000" stroke-width="{self.WIDTH[kind]}" stroke-linecap="round" stroke-linejoin="round"{dash}/>')
            elif t == "fill":
                o.append(f'<path d="M{" L".join(f"{p[0]:.3f} {y(p[1]):.3f}" for p in v)}Z" fill="#000"/>')
            elif t == "text":
                x, yy, s, h, anchor, rot, bold = v
                tr = f' transform="rotate({-rot} {x:.3f} {y(yy):.3f})"' if rot else ""
                o.append(f'<text x="{x:.3f}" y="{y(yy):.3f}" font-size="{h * 1.38:.2f}" text-anchor="{anchor}"{" font-weight=" + chr(34) + "bold" + chr(34) if bold else ""}{tr}>{html.escape(s)}</text>')
        return "\n".join(o) + "</svg>"

    def dxf(self, path):
        import ezdxf
        doc = ezdxf.new("R2010", setup=True)
        doc.units = 4
        for n, c, lt, w in (("VISIBLE", 7, "CONTINUOUS", 50), ("HIDDEN", 8, "DASHED", 25), ("DIM", 3, "CONTINUOUS", 18), ("AXIS", 1, "CENTER", 18), ("TEXT", 7, "CONTINUOUS", 18), ("HATCH", 8, "CONTINUOUS", 18), ("FRAME", 7, "CONTINUOUS", 50)):
            doc.layers.add(n, color=c, linetype=lt, lineweight=w)
        lay = {"vis": "VISIBLE", "thin": "DIM", "hid": "HIDDEN", "dim": "DIM", "axis": "AXIS", "frame": "FRAME", "fine": "VISIBLE"}
        m = doc.modelspace()
        for t, kind, v in self.items:
            if t == "line":
                m.add_lwpolyline([tuple(p) for p in v], dxfattribs={"layer": lay[kind], "ltscale": .15 if kind in self.DASH else 1})
            elif t == "fill":
                m.add_solid([tuple(p) for p in v[:3]], dxfattribs={"layer": "DIM"}) if len(v) == 3 else None
            elif t == "hatch":
                h = m.add_hatch(dxfattribs={"layer": "HATCH"})
                h.set_pattern_fill("ANSI31", scale=.6)
                for i, r in enumerate(v):
                    h.paths.add_polyline_path([tuple(p) for p in r], is_closed=True, flags=1 if not i else 16)
            else:
                x, y, s, hh, anchor, rot, _ = v
                e = m.add_text(s.replace("⌀", "%%c").replace("×", "x").replace("↧", " dp "), height=hh, rotation=rot, dxfattribs={"layer": "TEXT"})
                e.set_placement((x, y), align={"start": ezdxf.enums.TextEntityAlignment.LEFT, "middle": ezdxf.enums.TextEntityAlignment.CENTER, "end": ezdxf.enums.TextEntityAlignment.RIGHT}[anchor])
        doc.saveas(path)


def _corners(shape, R, limit=14):
    """{row of R: [points]}: the sharp corners at the ends of slanted flats, for the view that looks along them; and how many slanted flats those
    corners settle. Where a flat runs into a rounding the radius and its middle settle it, no corner is needed."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType as G
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    import cadquery as cq
    m, out, done = TopTools_IndexedDataMapOfShapeListOfShape(), {0: [], 1: [], 2: []}, set()
    TopExp.MapShapesAndAncestors_s(shape, TopAbs_EDGE, TopAbs_FACE, m)
    for k in range(1, m.Extent() + 1):
        fs = [cq.Face(f) for f in m.FindFromIndex(k)]
        e = cq.Edge(m.FindKey(k))
        if len(fs) != 2 or e.geomType() != "LINE":
            continue
        a, b = np.array(e.startPoint().toTuple()), np.array(e.endPoint().toTuple())
        d = (b - a) / (np.linalg.norm(b - a) or 1)
        ax = next((i for i in range(3) if abs(d @ R[i]) > .9999), None)
        if ax is None:
            continue
        mid = cq.Vector(*((a + b) / 2))
        n = [np.array(f.normalAt(mid).toTuple()) for f in fs]
        lean = [f for f, q in zip(fs, n) if BRepAdaptor_Surface(f.wrapped).GetType() == G.GeomAbs_Plane and max(abs(q @ r) for r in R) < .9999]
        for f in lean:
            done.add(round(f.Area(), 3))
        if lean and n[0] @ n[1] < .9998:
            out[ax].append(a)
    return (out, len(done)) if sum(map(len, out.values())) <= limit else ({0: [], 1: [], 2: []}, 0)


def _spread(xs, gap):
    """Places of labels as near as possible to xs (sorted), at least gap apart."""
    out = list(xs)
    for _ in range(200):
        moved = False
        for i in range(len(out) - 1):
            d = gap - (out[i + 1] - out[i])
            if d > 1e-6:
                out[i] -= d / 2
                out[i + 1] += d / 2
                moved = True
        if not moved:
            break
    return out


def _uniq(vals, tol=0.01):
    out = []
    for v in sorted(vals):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def _wide(s, h=H):
    return len(s) * h * .66


class Extent(list):
    """Exact size of the part along the three axes of the drawing: [array(low, high)] and the axes."""
    axes = ()


def ext_axes(ext):
    return ext.axes


def _extent(shape, R):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax3, gp_Dir, gp_Pnt, gp_Trsf
    t = gp_Trsf()
    t.SetTransformation(gp_Ax3(gp_Pnt(0, 0, 0), gp_Dir(*R[2]), gp_Dir(*R[0])))
    b = core.bbox(BRepBuilderAPI_Transform(shape, t, True).Shape())
    e = Extent([np.array([b[k], b[k + 3]]) for k in range(3)])
    e.axes = tuple(R)
    return e


class View:
    def __init__(self, name, R, geo, ext, rings=()):
        self.name, self.R, self.geo, self.rings = name, R, geo, rings
        q = [(ext[i] if np.dot(R[k], ax) > 0 else -ext[i][::-1]) for k in (0, 1) for i, ax in enumerate(ext_axes(ext)) if abs(np.dot(R[k], ax)) > .9]
        self.lo, self.hi = np.array([q[0][0], q[1][0]]), np.array([q[0][1], q[1][1]])
        self.xs, self.ys, self.notes = [], [], []      # running dimensions; notes = (point, radius, text)

    def size(self, s):
        return (self.hi - self.lo) * s

    def room(self, s):
        """Paper needed left, below, above."""
        wide = lambda v: max(_wide(_fmt(x - min(v))) for x in v)  # noqa: E731
        over = _spread([(y - self.lo[1]) * s for y in _uniq(self.ys)], GAP) if self.ys else [0]      # labels pushed beyond the view
        return ((10 + wide(self.ys) if self.ys else 3), max(10 + wide(self.xs) if self.xs else 3, 3 - over[0]),
                max(5 + 5.2 * len(self.rows(s)), 4 + over[-1] - self.size(s)[1]))

    def rows(self, s):
        """The notes above the view in as few rows as fit without covering each other."""
        rows = []
        for n in sorted(self.notes, key=lambda n: -n[0][0]):      # from the right: a leader never runs through a text below it
            x, L = (n[0][0] - self.lo[0]) * s + 2, _wide(n[2]) + 2
            k = next((k for k in range(len(rows)) if x + L + 1.5 <= min(r[-1][0] for r in rows[k:]) - (2 if k + 1 < len(rows) else 0)), len(rows))
            if k == len(rows):
                rows.append([])
            rows[k].append((x, x + L, n))
        return rows

    def draw(self, sh, ox, oy, s, lang):
        at = lambda p: (np.asarray(p, float) - self.lo) * s + (ox, oy)  # noqa: E731
        if len(self.rings):
            sh.hatch([at(r) for r in self.rings])
        for k in ("hid", "thin", "vis"):
            for p in self.geo[k]:
                sh.line(at(p), k)
        w, h = self.size(s)
        f = lambda v: _fmt(v, lang)  # noqa: E731
        if self.xs:
            v = _uniq(self.xs)
            px = [ox + (x - self.lo[0]) * s for x in v]
            for x, a, b in zip(v, px, _spread(px, GAP)):
                sh.line([(a, oy - 1), (a, oy - 4), (b, oy - 7), (b, oy - 8.5)], "dim")
                sh.text(b + H * .36, oy - 9.2, f(x - v[0]), rot=90, anchor="end")
        if self.ys:
            v = _uniq(self.ys)
            py = [oy + (y - self.lo[1]) * s for y in v]
            for y, a, b in zip(v, py, _spread(py, GAP)):
                sh.line([(ox - 1, a), (ox - 4, a), (ox - 7, b), (ox - 8.5, b)], "dim")
                sh.text(ox - 9.2, b - H * .36, f(y - v[0]), anchor="end")
        for i, r in enumerate(self.rows(s)):
            y = oy + h + 6 + 5.2 * i
            for x0, x1, (p, rad, text) in r:
                q, x0, x1 = at(p), x0 + ox, x1 + ox
                d = np.array([x0, y]) - q
                d /= np.linalg.norm(d) or 1
                tip = q + d * rad * s
                sh.line([tip, (x0, y), (x1 - 1, y)], "dim")
                sh.arrow(tip, -d) if rad else sh.dot(tip)
                sh.text(x0 + .6, y + .8, text)


def _cross(view, p, r):
    """Centre lines of a round feature seen end on."""
    e = r + max(1.5, .25 * r)
    view.geo.setdefault("axis", [])
    view.geo["axis"] += [np.array([[p[0] - e, p[1]], [p[0] + e, p[1]]]), np.array([[p[0], p[1] - e], [p[0], p[1] + e]])]


def drawing(step, name, sheet=None, lang="en"):
    """-> (Sheet, facts): the drawing of one part of the model."""
    inst = core.find(core.load(step), [name])[0]
    shape, info = inst.shape, inst.info or {}
    extra = info.get("drawing") or {}
    from . import fits as F
    seats, open_ = F.seats(step)
    ask = [a for a in open_ if inst.owner in a.split(" on ")[0].split(" and ")]
    fits = Fits({str(k): v for k, v in (extra.get("fits") or {}).items()}, seats.get(inst.owner) or [])
    extra = {**extra, "notes": [*(extra.get("notes") or []), *F.rules(step, inst.owner, lang)]}
    sf = _surfaces(shape)
    turned = _axis_of(sf)
    holes, pins, cyl = _holes(shape, _marks(inst, step))
    lying = None if turned else _shaft(shape, cyl)
    R = _frame(shape, sf, turned or ((lying, None) if lying is not None else None))
    if np.abs(R @ R.T - np.eye(3)).max() > 1e-9 or np.linalg.det(R) < 0:
        raise ValueError(f"{inst.name}: the axes of the drawing are not square to each other")      # a scaled axis would make every number wrong
    V, _ = core.mesh(shape)
    diag, E = float(np.linalg.norm(np.ptp(V, axis=0))), _extent(shape, R)      # the triangles only for the picture in space
    tol = max(.002, diag * 2e-5)
    f = lambda v: _fmt(v, lang)  # noqa: E731
    X, Y, Z = R
    flat = [(a, n, p) for k, a, n, p, _, _ in sf if k == "plane"]
    side_R, top_R = np.array([Z, Y, -X]), np.array([X, -Z, Y])      # first angle: from the left, drawn on the right; from above, drawn below
    views = {}
    if turned:
        o = turned[1]
        inner = [h for h in holes if np.linalg.norm(np.cross(h["at"] - o, X)) < .02 and abs(h["axis"] @ X) > .999]
        off = [h for h in holes if not any(h is i for i in inner)]
        if inner:
            half, rings = _section(shape, R, o)
            front = View("front", R, _project(half, R, tol, hidden=False), E, rings)
        else:
            front = View("front", R, _project(shape, R, tol), E)
        views["front"] = front
        yc = float(o @ Y)
        front.geo.setdefault("axis", []).append(np.array([[front.lo[0] - 3, yc], [front.hi[0] + 3, yc]]))
        front.xs = [p @ X for a, n, p in flat if abs(n @ X) > .9999]
        ends = []
        for c in cyl:
            d, foot = np.array(c["dir"]), np.array(c["foot"])
            if abs(d @ X) < .9999 or np.linalg.norm(np.cross(foot - o, X)) > .02 or c["ang"] < .5 * math.pi:
                continue
            t = sorted((foot + d * c[k]) @ X for k in ("t0", "t1"))
            ends += t
            front.notes.append((((t[0] + t[1]) / 2, yc + c["r"]), 1e-6, f"⌀{f(2 * c['r'])}" + fits(2 * c["r"], c["concave"], foot + d * (c["t0"] + c["t1"]) / 2)))
        cones, bev = _chamfers(sf, X, o), []
        for t0, t1, rr, ang in cones:
            bev += [t0, t1]
            front.notes.append((((t0 + t1) / 2, yc + rr), 1e-6, f"{f(t1 - t0)}×{f(ang)}°"))
        only = lambda t: any(abs(t - b) < .02 for b in bev) and not any(abs(n @ X) > .9999 and abs(p @ X - t) < .02 for _, n, p in flat)  # noqa: E731
        front.xs = _uniq(front.xs + [t for t in ends if not only(t)], .02)
        front.notes = _same(front.notes)
        for h in inner:      # a thread or a blind bore on the axis: its note tells the depth
            if any(s["thread"] for s in h["steps"]) or not h["through"]:
                e = h["at"] - h["axis"] * h["steps"][-1]["depth"] / 2
                front.notes.append(((e @ X, yc), 0, _hole_text(h, 1, lang, fits)))
        if off or any(abs(n @ X) < 1e-3 for _, n, _ in flat):
            views["side"] = View("side", side_R, _project(shape, side_R, tol), E)
            _hole_notes(views, off, lang, fits, o, X)
            if any(abs(n @ X) < 1e-3 for _, n, _ in flat):
                v = views["side"]
                v.ys += [p @ Y for _, n, p in flat if abs(n @ Y) > .9999] + [v.lo[1], v.hi[1]]
                v.xs += [p @ side_R[0] for _, n, p in flat if abs(n @ side_R[0]) > .9999] + [v.lo[0], v.hi[0]]
    else:
        front = views["front"] = View("front", R, _project(shape, R, tol), E)
        along = lambda d: any(abs(h["axis"] @ d) > .9999 for h in holes) or any(abs(np.array(c["dir"]) @ d) > .9999 and c["ang"] < 1.9 * math.pi for c in cyl)  # noqa: E731
        steps = lambda d: len(_uniq([p @ d for _, n, p in flat if abs(n @ d) > .9999]))  # noqa: E731
        need_top, need_side = along(Y), along(X) or steps(Z) > 2 and steps(Y) > 2
        if not need_top and not need_side:
            need_side = True
        if need_side:
            views["side"] = View("side", side_R, _project(shape, side_R, tol), E)
        if need_top:
            views["top"] = View("top", top_R, _project(shape, top_R, tol), E)
        front.xs = [p @ X for _, n, p in flat if abs(n @ X) > .9999] + [front.lo[0], front.hi[0]]
        front.ys = [p @ Y for _, n, p in flat if abs(n @ Y) > .9999] + [front.lo[1], front.hi[1]]
        v = views.get("side")
        if v:
            v.xs = [p @ side_R[0] for _, n, p in flat if abs(n @ side_R[0]) > .9999] + [v.lo[0], v.hi[0]]
        else:
            v = views["top"]
            v.ys = [p @ top_R[1] for _, n, p in flat if abs(n @ top_R[1]) > .9999] + [v.lo[1], v.hi[1]]
        corners, settled = _corners(shape, R)
        for v in views.values():                               # each corner in the view that looks along its edge
            for i, ps in corners.items():
                if abs(R[i] @ v.R[2]) > .9999:
                    v.xs += [p @ v.R[0] for p in ps]
                    v.ys += [p @ v.R[1] for p in ps]
        _hole_notes(views, holes, lang, fits)
        for c in pins:      # round pins of a part that is not turned: their diameter where they are seen as circles
            d, foot = np.array(c["dir"]), np.array(c["foot"])
            if lying is not None and abs(d @ X) > .9999:       # beside the shaft, as for a turned part
                t = ((foot + d * c["t0"]) @ X + (foot + d * c["t1"]) @ X) / 2
                front.notes.append(((t, float(foot @ Y) + c["r"]), 1e-6, f"⌀{f(2 * c['r'])}" + fits(2 * c["r"], False, foot + d * (c["t0"] + c["t1"]) / 2)))
                front.geo.setdefault("axis", []).append(np.array([[front.lo[0] - 3, foot @ Y], [front.hi[0] + 3, foot @ Y]]))
                continue
            v = next((v for v in views.values() if abs(d @ v.R[2]) > .9999), None)
            if v is not None:
                v.notes.append((tuple(v.R[:2] @ foot), c["r"], f"⌀{f(2 * c['r'])}" + fits(2 * c["r"], False, foot + d * (c["t0"] + c["t1"]) / 2)))
                _cross(v, v.R[:2] @ foot, c["r"])
        for v in views.values():
            v.notes = _same(v.notes)
    _radii(views, cyl, turned, f, sf)
    slanted = sum(1 for _, n, _ in flat if max(abs(n @ d) for d in R) < .9999 and (turned or not settled or min(abs(n @ d) for d in R) > 1e-4))
    free = sum(1 for s in sf if s[0] == "free")
    if free:
        ask.append(f"{free} freeform faces have no dimensions: the 3D model is the reference for them")
    if slanted:
        ask.append(f"{slanted} slanted faces: their angles are not dimensioned")
    if not info.get("material"):
        ask.append("no material")
    if not extra.get("tolerance"):
        ask.append("general tolerance not given (parts.json drawing.tolerance), ISO 2768-m written as the usual choice")
    ask += dict.fromkeys(f"⌀{g['d']:g} {g['fit']} is proposed ({g['why']}): confirm it in parts.json drawing.fits" for g in fits.used)
    if extra.get("ra") is None:
        ask.append("no surface roughness given (parts.json drawing.ra)")

    # ---- the paper: the largest usual scale at which all fits
    iso = _iso(shape, V, R, tol)
    names = [sheet] if sheet else ["A4", "A3", "A2"]
    for nm in names:
        W, Hh = SHEETS[nm]
        best = next((s for s in SCALES if _fits(views, s, W - 20, Hh - 20)), None)
        busy = sum(len(_uniq(v.xs)) + len(_uniq(v.ys)) for v in views.values())
        if best and (nm == names[-1] or best >= .5 or (diag * best > 90 and busy < 20)):
            break
    s = best or SCALES[-1]
    sh = Sheet(W, Hh)
    sh.line([(10, 10), (W - 10, 10), (W - 10, Hh - 10), (10, Hh - 10), (10, 10)], "frame")
    fr = views["front"]
    left, below, above = fr.room(s)
    left = max(left, views["top"].room(s)[0] if "top" in views else 0)
    ox, top = 12 + left, Hh - 12 - max(above, views["side"].room(s)[2] if "side" in views else 0)
    oy = top - fr.size(s)[1]
    pos = {"front": (ox, oy)}
    if "side" in views:
        pos["side"] = (ox + fr.size(s)[0] + 10 + views["side"].room(s)[0], oy)
    if "top" in views:
        v = views["top"]
        pos["top"] = (ox, oy - below - 4 - v.room(s)[2] - v.size(s)[1])
    for k, v in views.items():
        v.draw(sh, *pos[k], s, lang)
        for p in v.geo.get("axis", []):
            sh.line(np.clip((p - v.lo) * s, -2.5, v.size(s) + 2.5) + pos[k], "axis")
    _title(sh, inst, info, extra, s, nm, lang, f, _count(step, inst))
    _picture(sh, iso, W, Hh, pos, views, s)
    return sh, {"part": inst.name, "sheet": nm, "scale": f"{s:g}:1" if s >= 1 else f"1:{1 / s:g}", "views": list(views) + (["section"] if len(fr.rings) else []),
                "turned": bool(turned), "holes": len(holes), "ask": ask}


def _chamfers(sf, X, o):
    """[(from, to, middle radius, angle)] of the small cones round the axis."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    out = []
    for k, _, d, p, _, face in sf:
        if k != "cone" or abs(d @ X) < .9999 or np.linalg.norm(np.cross(p - o, X)) > .02:
            continue
        c = BRepAdaptor_Surface(face)
        v0, v1 = c.FirstVParameter(), c.LastVParameter()
        q = [c.Value(c.FirstUParameter(), v) for v in (v0, v1)]
        q = [np.array([a.X(), a.Y(), a.Z()]) for a in q]
        t, r = [float(a @ X) for a in q], [float(np.linalg.norm(np.cross(a - o, X))) for a in q]
        if abs(t[1] - t[0]) < 1e-3 or abs(t[1] - t[0]) > max(6, .2 * max(r)):
            continue
        out.append((min(t), max(t), sum(r) / 2, round(math.degrees(math.atan2(abs(r[1] - r[0]), abs(t[1] - t[0]))), 2)))
    return out


def _volume(shape):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, g)
    return abs(g.Mass())


def _same(notes):
    """One note for equal texts: 2× ⌀30."""
    by = {}
    for n in notes:
        by.setdefault(n[2], []).append(n)
    return [(v[0][0], v[0][1], (f"{len(v)}× " if len(v) > 1 else "") + k) for k, v in by.items()]


def _hole_notes(views, holes, lang, fits, centre=None, axis=None):
    """Every hole in the view that sees it as a circle: position, centre lines, one note for equal ones."""
    by = {}
    for h in holes:
        v = next((v for v in views.values() if abs(h["axis"] @ v.R[2]) > .9999), None)
        if v is None:
            continue
        p = v.R[:2] @ h["at"]
        _cross(v, p, h["r"])
        ring = None
        if centre is not None and abs(h["axis"] @ axis) > .9999:
            ring = round(2 * float(np.linalg.norm(np.cross(h["at"] - centre, axis))), 2)
            ring = ring if abs(ring * 2 - round(ring * 2)) < .02 else None        # 104.65 is a square pattern, not a circle
        if ring is None:
            v.xs.append(p[0])
            v.ys.append(p[1])
            v.xs += [v.lo[0], v.hi[0]]
            v.ys += [v.lo[1], v.hi[1]]
        by.setdefault((id(v), _hole_text(h, 1, lang, fits), ring), []).append((v, p, h))
    for (_, _, ring), hs in by.items():
        v, p, h = max(hs, key=lambda t: t[1][1] + 1e-3 * t[1][0])
        v.notes.append((tuple(p), h["r"], _hole_text(h, len(hs), lang, fits) + (f", ⌀{_fmt(ring, lang)}" if ring else "")))


def _radii(views, cyl, turned, f, sf):
    """Rounded corners and arcs, the arrow on the arc itself."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    part = [(np.array(c["dir"]), np.array(c["foot"]), c["r"]) for c in cyl if c["ang"] < 1.9 * math.pi]
    by = {}
    for k, _, d, p, rad, face in sf:
        if k != "cyl" or not any(abs(d @ a) > .9999 and abs(rad - q) < 1e-3 and np.linalg.norm(np.cross(p - o, a)) < .02 for a, o, q in part):
            continue
        if turned and abs(d @ turned[0]) > .9999 and np.linalg.norm(np.cross(p - turned[1], turned[0])) < .02:
            continue
        v = next((v for v in views.values() if abs(d @ v.R[2]) > .9999), None)
        if v is not None:
            q = BRepAdaptor_Surface(face)
            q = q.Value((q.FirstUParameter() + q.LastUParameter()) / 2, (q.FirstVParameter() + q.LastVParameter()) / 2)
            at = v.R[:2] @ np.array([q.X(), q.Y(), q.Z()])
            seen = by.setdefault((id(v), round(rad, 3)), (v, []))[1]
            if not any(np.linalg.norm(at - o) < .02 for o in seen):
                seen.append(at)
    for (_, rad), (v, ats) in by.items():
        v.notes.append((tuple(max(ats, key=lambda t: t[1] + 1e-3 * t[0])), 1e-6, (f"{len(ats)}× " if len(ats) > 1 else "") + f"R{f(rad)}"))


def _fits(views, s, W, Hh):
    fr = views["front"]
    left, below, above = fr.room(s)
    left = max(left, views["top"].room(s)[0] if "top" in views else 0)
    w, h = fr.size(s)
    notes = max([x[1] for r in fr.rows(s) for x in r] + [w])
    if "side" in views:
        v = views["side"]
        w2 = v.size(s)[0]
        w += 10 + v.room(s)[0] + max([x[1] for r in v.rows(s) for x in r] + [w2])
        above, below = max(above, v.room(s)[2]), max(below, v.room(s)[1])
    h += below
    if "top" in views:
        v = views["top"]
        h += 4 + v.room(s)[2] + v.size(s)[1] + v.room(s)[1]
    # the title block (44 high) may stand beside the views or below them
    need_h = h + above + 4
    return left + max(w, notes) + 4 <= W and (need_h + 42 <= Hh or (need_h <= Hh and left + max(w, notes) + 130 <= W))


def _iso(shape, V, R, tol):
    z = _u(R[0] * -.55 + R[1] * .5 + R[2] * .75)
    x = _u(np.cross(R[1], z))
    Q = np.array([x, np.cross(z, x), z])
    g = _project(shape, Q, tol * 3, hidden=False)
    q = V @ Q[:2].T
    return g, q.min(0), q.max(0)


def _u(v):
    return v / np.linalg.norm(v)


def _picture(sh, iso, W, Hh, pos, views, s):
    """The small picture in space goes where there is room: above the title block, or in the upper right corner."""
    g, lo, hi = iso
    used = [(pos[k][0] - v.room(s)[0], pos[k][1] - v.room(s)[1], pos[k][0] + max([x[1] for r in v.rows(s) for x in r] + [v.size(s)[0]]), pos[k][1] + v.size(s)[1] + v.room(s)[2]) for k, v in views.items()]
    best = None
    for w in (80, 65, 50, 38, 28):
        for x in np.arange(W - 12 - w, 12, -6):
            for y in np.arange(Hh - 12 - w * .8, 54 if x + w > W - 132 else 12, -6):
                box = (x, y, x + w, y + w * .8)
                if all(box[2] < u[0] or box[0] > u[2] or box[3] < u[1] or box[1] > u[3] for u in used):
                    best = box
                    break
            if best:
                break
        if best:
            break
    if not best:
        return
    k = min((best[2] - best[0]) / (hi - lo)[0], (best[3] - best[1]) / (hi - lo)[1])
    c = np.array([(best[0] + best[2]) / 2, (best[1] + best[3]) / 2])
    for key in ("thin", "vis"):
        for p in g[key]:
            sh.line((p - (lo + hi) / 2) * k + c, "thin" if key == "thin" else "dim")


def _count(step, inst):
    from . import native
    if not native.is_native(step):
        return 1
    try:
        from . import same
        tw = same.twins(step)
        if inst.owner in tw:
            return sum(1 for v in tw.values() if v == tw[inst.owner])
    except Exception:  # noqa: BLE001 - then only copies of one shape are counted
        pass
    man = native._model_manifest(native.folder_of(step))
    mine = next((i["shape"] for i in man["instances"] if i["name"] == inst.owner), None)
    return sum(1 for i in man["instances"] if i["shape"] == mine) or 1


def _title(sh, inst, info, extra, s, nm, lang, f, count):
    t = T[lang]
    g = _volume(inst.shape) * core.density_of(info.get("material")) / 1000
    if any(re.search(r"\([a-zA-Z]{1,2}\d", str(v[2])) for k, _, v in sh.items if k == "text"):
        extra = {**extra, "notes": [*(extra.get("notes") or []), t["prop"]]}
    _title_block(sh, inst.owner, info.get("material") or "?", f"{f(g / 1000)} kg" if g >= 100 else f"{f(g)} g", f"{f(s)}:1" if s >= 1 else f"1:{f(1 / s)}", extra, count, nm, lang)
    for i, n in enumerate(extra.get("notes") or []):
        sh.text(14, 14 + 4 * i, n)


def _title_block(sh, name, material, mass, scale, extra, count, nm, lang):
    t, x, y, W = T[lang], sh.w - 130, 10, sh.w
    ra = extra.get("ra")
    rows = [(8, [(0, 78, t["part"], name), (78, 42, t["scale"], scale)]),
            (8, [(0, 78, t["mat"], material), (78, 42, t["mass"], mass)]),
            (8, [(0, 78, t["tol"], extra.get("tolerance") or "ISO 2768-m"), (78, 20, t["n"], count), (98, 22, t["sheet"], nm)]),
            (8, [(0, 78, t["edges"], extra.get("edges") or "?"), (78, 42, t["ra"], f"Ra {_fmt(float(ra), lang)}" if ra is not None else "-" if material == "" else "?")])]
    yy = y
    for h, cells in reversed(rows):
        for cx, cw, head, val in cells:
            sh.line([(x + cx, yy), (x + cx + cw, yy), (x + cx + cw, yy + h), (x + cx, yy + h), (x + cx, yy)], "dim")
            big = head == t["part"]
            sh.text(x + cx + 1.2, yy + h - 2.4, head, 1.6)
            size = min(3.2 if big else 2.4, (cw - 2) / max(1, .72 * len(str(val))))      # a long name gets smaller, it does not run over the next field
            sh.text(x + cx + 1.2, yy + 1.4, val, size, bold=big)
        yy += h
    sh.line([(x, y), (x, yy), (W - 10, yy)], "frame")
    # first angle symbol
    cx, cy = x - 16, y + 5
    sh.line([(cx, cy - 1.6), (cx + 5, cy - 2.6), (cx + 5, cy + 2.6), (cx, cy + 1.6), (cx, cy - 1.6)], "dim")
    a = np.linspace(0, 2 * math.pi, 37)
    for r in (1.6, 2.6):
        sh.line(np.c_[cx + 10 + r * np.cos(a), cy + r * np.sin(a)], "dim")


def blank(step, name, sheet=None, lang="en"):
    """The sheet with the flat blank of a bent part, or None when it is no bent sheet."""
    import cadquery as cq
    from . import unfold
    try:
        inst, u = unfold.of(step, name)
    except unfold.NoBlank:
        return None
    if not u["bends"]:
        return None
    info, f = inst.info or {}, lambda v: _fmt(v, lang)
    geo = {"vis": [], "thin": [], "hid": [], "axis": []}
    ext = Extent([np.array([0, u["size"][0]]), np.array([0, u["size"][1]]), np.array([0, u["t"]])])
    ext.axes = tuple(np.eye(3))
    v = View("front", np.eye(3), geo, ext)
    v.xs, v.ys, rounds, arcs = [0, u["size"][0]], [0, u["size"][1]], {}, {}
    for w in [u["face"].outerWire(), *u["face"].innerWires()]:
        for e in w.Edges():
            line = e.geomType() == "LINE"
            q = np.array([(p.x, p.y) for p in e.positions(np.linspace(0, 1, 2 if line else 49))])
            geo["vis"].append(q)
            if line and e.Length() > .05:
                for k, to in ((0, v.xs), (1, v.ys)):
                    if abs(q[0][k] - q[1][k]) < 1e-3:
                        to.append(q[0][k])
                if min(abs(q[0] - q[1])) >= 1e-3:              # slanted: its ends, unless it runs smoothly into an arc
                    for p, t in ((q[0], e.tangentAt(0)), (q[1], e.tangentAt(1))):
                        o = next((x for x in w.Edges() if not x.isSame(e) and x.distance(cq.Vertex.makeVertex(*p, 0)) < 1e-4), None)
                        if o is not None:
                            to_ = o.tangentAt(0 if (o.startPoint() - cq.Vector(*p, 0)).Length < 1e-3 else 1)
                            if abs(abs(t.dot(to_)) - 1) > 1e-4:
                                v.xs.append(p[0])
                                v.ys.append(p[1])
            elif e.geomType() == "CIRCLE" and e.IsClosed():
                c = e.arcCenter()
                rounds.setdefault(round(2 * e.radius(), 2), []).append((c.x, c.y))
                _cross(v, (c.x, c.y), e.radius())
                v.xs.append(c.x)
                v.ys.append(c.y)
            elif e.geomType() == "CIRCLE":
                arcs.setdefault(round(e.radius(), 1), []).append(tuple(q[len(q) // 2]))
    for rad, at in arcs.items():
        v.notes.append((max(at, key=lambda p: p[1] + 1e-3 * p[0]), 1e-6, (f"{len(at)}× " if len(at) > 1 else "") + f"R{f(rad)}"))
    for d, at in rounds.items():
        v.notes.append((max(at, key=lambda p: p[1] + 1e-3 * p[0]), d / 2, (f"{len(at)}× " if len(at) > 1 else "") + f"⌀{f(d)}"))
    for b in u["bends"]:
        a, c = np.array(b["a"]), np.array(b["b"])
        geo["axis"].append(np.array([a, c]))
        (v.xs if abs(a[0] - c[0]) < 1e-3 else v.ys if abs(a[1] - c[1]) < 1e-3 else []).append(a[0] if abs(a[0] - c[0]) < 1e-3 else a[1])
    names = [sheet] if sheet else ["A4", "A3", "A2"]
    for nm in names:
        W, Hh = SHEETS[nm]
        s = next((q for q in SCALES if _fits({"front": v}, q, W - 20, Hh - 20)), SCALES[-1])
        if s >= .2 or nm == names[-1]:
            break
    sh = Sheet(W, Hh)
    sh.line([(10, 10), (W - 10, 10), (W - 10, Hh - 10), (10, Hh - 10), (10, 10)], "frame")
    left, _, above = v.room(s)
    o = (12 + left, Hh - 12 - above - v.size(s)[1])
    v.draw(sh, *o, s, lang)
    for p in geo["axis"]:
        sh.line(np.clip(p * s, -2.5, v.size(s) + 2.5) + o, "axis")
    word = {"UP": "nahoru", "DOWN": "dolů"} if lang == "cs" else {"UP": "up", "DOWN": "down"}
    for b in u["bends"]:
        a, c = np.array(b["a"]) * s + o, np.array(b["b"]) * s + o
        rot = math.degrees(math.atan2(*(c - a)[::-1]))
        if rot > 90.01 or rot <= -89.99:
            a, c, rot = c, a, rot - math.copysign(180, rot)
        n = np.array([-math.sin(math.radians(rot)), math.cos(math.radians(rot))])
        sh.text(*((a + c) / 2 + n * .8), f"{word[b['dir']]} {f(b['angle'])}° R{f(b['r'])}", 2.2, "middle", rot)
    g = u["area"] * u["t"] * core.density_of(info.get("material")) / 1000
    extra = {**(info.get("drawing") or {}), "notes": []}
    t = {"en": ("flat blank", "developed by DIN 6935; the workshop's own bend allowance wins"), "cs": ("rozvin", "rozvinuto podle DIN 6935, přednost má vlastní přídavek dílny")}[lang]
    _title_block(sh, f"{inst.owner}: {t[0]}, t {f(u['t'])}", info.get("material") or "?", f"{f(g / 1000)} kg" if g >= 100 else f"{f(g)} g", f"{f(s)}:1" if s >= 1 else f"1:{f(1 / s)}", extra, _count(step, inst), nm, lang)
    sh.text(14, 14, t[1])
    return sh


def write(step, names, out, sheet=None, lang="en"):
    """One file: .svg or .dxf of one part, .html of one or several, a page each, to print."""
    from . import fsutil
    ext, res = os.path.splitext(out)[1].lower(), []
    if ext not in (".svg", ".dxf", ".html"):
        raise ValueError("--out is a .svg, .dxf or .html file")
    if ext != ".html" and len(names) > 1:
        raise ValueError("several parts go into one .html (a page each)")
    pages = []
    for n in names:
        sh, r = drawing(step, n, sheet, lang)
        res.append(r)
        if ext == ".dxf":
            sh.dxf(out)
        else:
            pages.append((sh, sh.svg()))
        b = blank(step, n, None, lang) if ext == ".html" else None
        if b is not None:                              # a bent sheet: its blank on a page of its own
            pages.append((b, b.svg()))
            r["blank"] = True
    if ext == ".svg":
        fsutil.atomic_write(out, pages[0][1])
    elif ext == ".html":
        fsutil.atomic_write(out, to_html(pages, os.path.basename(step)))
    return {"ok": True, "file": os.path.abspath(out), "drawings": res}


def to_html(pages, title):
    """Every drawing on a page of its own size."""
    kinds = {f"p{p.w}": p for p, _ in pages}
    css = "".join(f"@page {k}{{size:{p.w}mm {p.h}mm;margin:0}}.{k}{{page:{k}}}" for k, p in kinds.items())
    body = "".join(f'<div class="p{p.w}">' + v.replace('id="h"', f'id="h{i}"').replace("url(#h)", f"url(#h{i})") + "</div>" for i, (p, v) in enumerate(pages))
    return (f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title><style>{css}body{{margin:0;background:#888}}svg{{display:block;margin:8px auto}}"
            f"@media print{{body{{background:#fff}}svg{{margin:0}}div{{break-after:page}}}}</style>{body}")
