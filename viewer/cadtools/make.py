"""How is each made part made: which processes can make it as drawn, in how many set-ups, with what operations, and what stops them.

The process belongs to the part ("process" in parts.json: print | mill | turn | laser | bend | cast | weld ..., free words round it are fine);
"or_process" names other ways, "print" the settings {"up": [0,0,1]}. Without it the shape and the material propose one.
What is judged is geometry: a tool that comes straight from a direction, a lathe's axis, one thickness, one skin that unfolds, layers from below.
Rules of thumb are marked as such; prices, tolerances and the machine at hand are the shop's.
"""
import math
import re

import numpy as np

from . import core

FILAMENT = re.compile(r"(?<!pc/)(?<!pc-)\b(pla|petg|abs|asa|tpu|pa ?12|resin)\b", re.I)
WOOD = re.compile(r"wood|dřev|drev|mdf|osb|překli|plywood|dub|buk|smrk|c24|dtd", re.I)
WORDS = (("print", r"print|tisk|fdm|sls|mjf"), ("bend", r"bend|bent|brake|ohýb|ohyb|sheet"), ("laser", r"laser|water ?jet|plasma|vypal|vodní"), ("saw", r"\bsaw|nařez|řezat na|pila"),
         ("turn", r"turn|lathe|soustruž"), ("mill", r"mill|cnc|machin|fréz|obráb"), ("other", r"cast|odli|weld|svař|mou?ld|forge|kov(?:an|á)|saw|řez|carv|glue|lep|sew|router|3d scan"))
BED = 250.0            # [mm] the bed of a common printer
SLIDE, PUSH = 0.2, 0.1       # [mm] a side between two printed parts: slides / jams (measured fits in Anthropic's 3D Builds guide "fits")
DEEP = 10              # a drill deeper than this many diameters needs pecking or a gun drill
SLENDER = 5            # an end mill longer than this many diameters chatters


def process_of(info):
    """The kind of process parts.json states, None when it says nothing."""
    s = str((info or {}).get("process") or "")
    return next((k for k, rx in WORDS if re.search(rx, s, re.I)), "other" if s else None)


# ---------------------------------------------------------------- what the shape allows

class _Part:
    def __init__(self, shape):
        from . import dfm, drawing
        self.shape = shape
        self.tri, self.n, self.area, _ = dfm._facets(shape, 0.1)
        self.rays = dfm._Rays(self.tri)
        self.total = float(self.area.sum())
        self.sf = drawing._surfaces(shape)
        self.vol = core.props(shape)[0]
        rng = np.random.default_rng(0)
        k = np.arange(len(self.tri)) if len(self.tri) <= 1200 else rng.choice(len(self.tri), 1200, p=self.area / self.total)
        self.pick = k
        self.each = self.area[k] if len(self.tri) <= 1200 else np.full(1200, self.total / 1200)
        self.p = self.tri[k].mean(1) + 0.02 * self.n[k]

    def free(self, p, d, near=0.03):
        """Does nothing of the part stand in the way from p along d?"""
        return not any(h > near for h, _ in self.rays.hits(p, d))

    def voids(self):
        """Closed hollows inside: no tool gets there and no powder or support comes out."""
        from OCP.TopAbs import TopAbs_SHELL
        from OCP.TopExp import TopExp_Explorer
        n = 0
        for s in core.solids_of(self.shape):
            e, k = TopExp_Explorer(s, TopAbs_SHELL), 0
            while e.More():
                k += 1
                e.Next()
            n += max(0, k - 1)
        return n

    def turned(self):
        """(axis, share of the surface a lathe makes), or None."""
        from . import drawing
        t = drawing._axis_of(self.sf)
        if not t:
            return None
        d, o = t
        ok = 0.0
        for kind, a, n, p, _, _ in self.sf:
            if kind == "plane":
                ok += a if abs(n @ d) > 0.9999 else 0
            elif n is not None:
                ok += a if abs(n @ d) > 0.9999 and np.linalg.norm(np.cross(p - o, d)) < 0.02 else 0
        return d, ok / sum(x[1] for x in self.sf), o

    def plate(self):
        """(normal, thickness) of a part cut from sheet along its outline, or None."""
        planes = sorted((x for x in self.sf if x[0] == "plane"), key=lambda x: -x[1])[:6]
        for i, a in enumerate(planes):
            for b in planes[i + 1:]:
                if abs(a[2] @ b[2]) > 0.99999 and abs(a[1] - b[1]) < 0.02 * a[1]:
                    t = abs((a[3] - b[3]) @ a[2])
                    if t > 0.05 and abs(a[1] * t - self.vol) < 0.03 * self.vol:
                        side = np.abs(self.n @ a[2])
                        if float(self.area[(side > 0.02) & (side < 0.999)].sum()) < 0.02 * self.total and t < 0.5 * math.sqrt(a[1]):
                            return a[2], t
        return None

    def frame(self):
        """Its own directions: normals of the larger flat faces and the axes of its cylinders, both ways."""
        out = []
        for kind, a, n, _, _, _ in sorted(self.sf, key=lambda x: -x[1]):
            if n is None or (kind == "plane" and a < 0.004 * self.total):
                continue
            if not any(abs(n @ d) > 0.9995 for d in out):
                out.append(n / np.linalg.norm(n))
            if len(out) == 8:
                break
        for e in np.eye(3):
            if len(out) < 3 and not any(abs(e @ d) > 0.9995 for d in out):
                out.append(e)
        return [s * d for d in out for s in (1, -1)]

    def mill(self):
        """{"setups": directions a cutter comes from, "blocked": [places nothing reaches], "sharp": [corners no round tool makes], "narrow": [...]}"""
        dirs, n = self.frame(), self.n[self.pick]
        see = np.zeros((len(dirs), len(self.pick)), bool)
        for i, d in enumerate(dirs):
            for k in np.nonzero(n @ d > -0.02)[0]:
                see[i, k] = self.free(self.p[k], d)
        left, setups = np.ones(len(self.pick), bool), []
        for _ in range(6):                          # the fewest set-ups that reach all: the best direction, again and again
            gain = see[:, left] @ self.each[left] if left.any() else np.zeros(len(dirs))
            i = int(np.argmax(gain))
            if not left.any() or gain[i] < 0.002 * self.total:
                break
            setups.append(dirs[i])
            left &= ~see[i]
        never = ~see.any(0)
        never[never] = ~self._grooves(self.p[never])
        lost = float(self.each[never].sum())
        from . import dfm
        size = 0.08 * float(np.linalg.norm(np.ptp(self.tri.reshape(-1, 3), axis=0)))
        blocked = dfm._places(self.p[never], self.each[never], size, 3) if lost > 0.004 * self.total else []
        sharp, broach = self._sharp(), []
        if sharp:
            sharp, broach = self._keyways(sharp)
        return {"setups": setups, "blocked": blocked, "sharp": sharp, "narrow": self._narrow(), "broach": broach}

    def _keyways(self, sharp):
        """(corners that stay a fault, the keyways the others belong to): a slot open into a bore and along its whole length is broached."""
        from .digest import _cyl_features
        bores = [c for c in _cyl_features(self.shape) if c["concave"] and c["ang"] > 1.2 * math.pi]
        stay, by = [], {}
        for s in sharp:
            p = np.array(s["at"], float)
            hit = None
            for k, c in enumerate(bores):
                d, w = np.array(c["dir"]), p - np.array(c["foot"])
                off = float(np.linalg.norm(w - (w @ d) * d))
                if abs(np.array(s["dir"]) @ d) > .9999 and c["r"] < off < 1.6 * c["r"] and s["len"] > .9 * (c["t1"] - c["t0"]) and (self.free(p + .1 * (np.array(s["in"])), d) or self.free(p + .1 * np.array(s["in"]), -d)):
                    hit = k
            if hit is None:
                stay.append(s)
            else:
                by.setdefault(hit, []).append(s)
        return stay, [{"d": round(2 * bores[k]["r"], 2), "at": v[0]["at"]} for k, v in by.items()]

    def _grooves(self, P):
        """Which of these points a groove cutter or a boring tool gets at: it goes in along a hole and works sideways, or round the outside."""
        from .digest import _cyl_features
        ok, t = np.zeros(len(P), bool), self.turned()
        holes = [(np.array(c["foot"]), np.array(c["dir"]), c["r"], c["t0"], c["t1"]) for c in _cyl_features(self.shape) if c["concave"] and c["ang"] > 1.2 * math.pi]
        for k, p in enumerate(P):
            for o, d, r, t0, t1 in holes:
                w = p - o
                x = w @ d
                e = w - x * d
                rho = float(np.linalg.norm(e))
                if not 0.3 < rho < r + 0.1 or not t0 - 0.5 < x < t1 + 0.5:
                    continue
                if any(all(self.free(o + x * d + f * e, s * d) for f in (0.0, 0.45)) for s in (1, -1)):
                    ok[k] = True
                    break
            if not ok[k] and t:
                w = p - t[2]
                e = w - (w @ t[0]) * t[0]
                ok[k] = np.linalg.norm(e) > 0.1 and self.free(p, e / np.linalg.norm(e))
        return ok

    def _sharp(self):
        """Inside corners between two flat walls that no cutter can leave: it would have to stand along them, and it is round."""
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        from OCP.BRepClass3d import BRepClass3d_SolidClassifier
        from OCP.GeomAbs import GeomAbs_Line
        from OCP.gp import gp_Pnt
        from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_IN
        from OCP.TopExp import TopExp
        from OCP.TopoDS import TopoDS
        from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
        flat = [(x[5], x[2] * self._out(x)) for x in self.sf if x[0] == "plane"]
        m = TopTools_IndexedDataMapOfShapeListOfShape()
        TopExp.MapShapesAndAncestors_s(self.shape, TopAbs_EDGE, TopAbs_FACE, m)
        inside, out = BRepClass3d_SolidClassifier(self.shape), []
        for i in range(1, m.Extent() + 1):
            fs = list(m.FindFromIndex(i))
            if len(fs) != 2:
                continue
            ns = [next((n for f, n in flat if f.IsSame(g)), None) for g in fs]
            if any(x is None for x in ns) or abs(ns[0] @ ns[1]) > 0.98:
                continue
            c = BRepAdaptor_Curve(TopoDS.Edge_s(m.FindKey(i)))
            if c.GetType() != GeomAbs_Line:
                continue
            a, b = c.FirstParameter(), c.LastParameter()
            q = c.Value((a + b) / 2)
            p, long = np.array([q.X(), q.Y(), q.Z()]), abs(b - a)
            inside.Perform(gp_Pnt(*(p + 0.03 * (ns[0] - ns[1])).tolist()), 1e-6)
            if long < 1 or inside.State() != TopAbs_IN:        # a convex edge
                continue
            at = p + 0.05 * (ns[0] + ns[1])
            if not any(self.free(at, d) for d in ns) and not self._tee(at, ns):
                t = c.Line().Direction()
                out.append({"at": core.r(p.tolist(), 3), "len": round(long, 1), "dir": [t.X(), t.Y(), t.Z()], "in": (ns[0] + ns[1]).tolist()})
        return out

    def _tee(self, at, ns):
        """A T-slot cutter gets there: it stands in the open neck beside the corner and works sideways under the lip."""
        for a, b in (ns, ns[::-1]):
            far = min((h for h, _ in self.rays.hits(at, b) if h > 0.03), default=60.0)
            if any(self.free(at + s * b, d) for s in np.linspace(0, min(far, 60.0), 12)[1:-1] for d in (a, -a)):
                return True
        return False

    def _out(self, x):
        """+1 when the normal kept for a flat face points out of the material, else -1."""
        from OCP.TopAbs import TopAbs_REVERSED
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        d = BRepAdaptor_Surface(x[5]).Plane().Axis().Direction()
        n = np.array([d.X(), d.Y(), d.Z()]) * (1 if BRepAdaptor_Surface(x[5]).Plane().Direct() else -1)
        n = -n if x[5].Orientation() == TopAbs_REVERSED else n
        return 1 if n @ x[2] > 0 else -1

    def _narrow(self):
        """Inside radii too small for their depth: the cutter that fits is a long thin one."""
        from .digest import _cyl_features
        out = []
        for c in _cyl_features(self.shape):
            L = c["t1"] - c["t0"]
            if c["concave"] and c["ang"] < 1.2 * math.pi and L > 2 * SLENDER * c["r"] and c["r"] > 0.05:
                p = np.array(c["foot"]) + np.array(c["dir"]) * (c["t0"] + c["t1"]) / 2
                out.append({"r": round(c["r"], 2), "deep": round(L, 1), "at": core.r(p.tolist(), 1)})
        return sorted(out, key=lambda x: -x["deep"] / x["r"])[:4]

    def lay(self, up=None):
        """The side a filament print lies on with the least support: {"up", "support_mm2", "bed_mm2", "size"}."""
        V, best = self.tri.reshape(-1, 3), None
        for d in ([np.asarray(up, float) / np.linalg.norm(up)] if up is not None else self.frame()):
            h = V @ d
            low, c, down = h.min(), self.tri.mean(1) @ d, -(self.n @ d)
            need = float(self.area[(down > math.cos(math.radians(45))) & (c > low + 0.2)].sum())
            bed = float(self.area[(down > 0.999) & (c <= low + 0.2)].sum())
            x = np.cross(d, np.eye(3)[int(np.argmin(np.abs(d)))])
            x /= np.linalg.norm(x)
            size = [float(np.ptp(V @ x)), float(np.ptp(V @ np.cross(d, x))), float(np.ptp(h))]
            score = need + 0.02 * size[2] ** 2 - 0.3 * min(bed, 4 * need + 400)
            if best is None or score < best[0]:
                best = (score, {"up": core.r(d.tolist(), 3), "support_mm2": round(need), "bed_mm2": round(bed), "size": [round(s) for s in size]})
        return best[1]


MESH = 3000            # faces: a scan or an imported mesh, its facets are no work for a tool


def shape_of(shape, up=None):
    """What the shape allows: {"turn", "laser", "bend", "mill", "print"}: each {"ok", "why": [what stops it], ...}, and "voids"."""
    if sum(1 for _ in core.faces(shape)) > MESH:
        raise ValueError("a mesh of facets, not a shape made by tools")
    p = _Part(shape)
    out, v = {"voids": p.voids()}, p.voids()
    shut = [f"{v} closed hollow(s) inside: no tool gets in"] if v else []
    t = p.turned()
    if t:
        rest = 1 - t[1]
        V = p.tri.reshape(-1, 3)
        L = float(np.ptp(V @ t[0]))
        q = V - t[2]
        D = 2 * float(np.linalg.norm(q - np.outer(q @ t[0], t[0]), axis=1).max())
        out["turn"] = {"ok": not shut, "why": list(shut), "bar": [round(D, 1), round(L, 1)], "then_mill": rest > 0.01, "share": round(t[1], 3)}
        if L > 12 * D:
            out["turn"]["why"].append(f"slender ({L / D:.0f} diameters long): it needs a steady rest")
    from . import stock
    try:
        bar = None if v else stock.section(shape)
    except Exception:  # noqa: BLE001 - then it is judged as a block
        bar = None
    if bar:                                                   # a piece of bought section: sawn, whatever is drilled into it afterwards
        out["saw"] = {"ok": True, "why": bar["why"], "stock": bar["name"], "length": bar["length"], "plain": bar["plain"], "axis": bar["axis"]}
    pl = p.plate()
    if pl:
        from .digest import _cyl_features
        small = [2 * c["r"] for c in _cyl_features(shape) if c["concave"] and c["ang"] > 1.9 * math.pi and 2 * c["r"] < 0.8 * pl[1]]
        out["laser"] = {"ok": True, "why": [f"{len(small)} hole(s) d{min(small):.3g} smaller than the sheet is thick: drill them"] if small else [], "t": round(pl[1], 2)}
        if pl[1] > 25:
            out["laser"].update(ok=False, why=[f"{pl[1]:.3g} mm thick: beyond a common laser (water jet, or saw and mill)"])
    elif not (t and t[1] > 0.9) and any(x[0] == "cyl" for x in p.sf) and p.vol / p.total < 6:
        from . import unfold
        try:
            u = unfold.unfold(shape)
            if u.get("bends"):
                out["bend"] = {"ok": True, "why": [], "t": round(float(u["t"]), 2), "bends": len(u["bends"])}
            else:                                             # a small thick plate: cut out, nothing to bend
                out["laser"] = {"ok": True, "why": [], "t": round(float(u["t"]), 2)}
        except (unfold.NoBlank, ValueError, KeyError, RuntimeError):
            pass
    m = p.mill()
    if m["broach"]:
        out["broach"] = m["broach"]
    why = list(shut)
    if m["blocked"]:
        why.append(f"no straight tool reaches {round(sum(b['area'] for b in m['blocked']))} mm2 at {', '.join(str(b['at']) for b in m['blocked'])}")
    if m["sharp"]:
        why.append(f"{len(m['sharp'])} sharp inside corner(s) a round cutter cannot leave, at {core.r(m['sharp'][0]['at'], 1)}: a radius or a relief there")
    hard = bool(shut or m["blocked"] or any(x["len"] >= 5 for x in m["sharp"]))       # a notch of a few mm is a job for a file
    for x in m["narrow"][:2]:
        why.append(f"inside radius {x['r']:g} over {x['deep']:g} mm depth at {x['at']}: a cutter {x['deep'] / (2 * x['r']):.0f} diameters long")
    out["mill"] = {"ok": not hard, "corners": hard and not shut and not m["blocked"], "why": why, "setups": len(m["setups"]), "from": [core.r(d.tolist(), 3) for d in m["setups"]]}
    lay = p.lay(up)
    why = []
    if max(lay["size"]) > BED:
        why.append(f"{max(lay['size'])} mm long: larger than a {BED:g} mm bed, split it")
    from . import dfm
    P, th, _ = dfm.thickness(shape, 2500)
    thin = dfm._clusters(P, th, 0.8, 5) if len(th) and (th < 0.8).mean() > 0.015 else []       # less than that is the tip of an edge
    if thin:
        why.append(f"wall {thin[0]['t_min']:g} mm at {thin[0]['at']}: thinner than two lines (0.8)")
    out["print"] = {"ok": not why, "why": why, **lay}
    return out


def boards(can, shape, material):
    """The same with the way of a joiner: a flat piece of wood or board is sawn to size, then drilled; no laser, no "cut from sheet"."""
    if not WOOD.search(material or "") or not can.get("laser") or can.get("saw"):
        return can
    t, box = can["laser"]["t"], sorted((b - a for a, b in zip(core.bbox(shape)[:3], core.bbox(shape)[3:])), reverse=True)
    pl = _Part(shape).plate()
    if not pl:
        return can
    return {**{k: v for k, v in can.items() if k != "laser"}, "saw": {"ok": True, "why": [], "stock": f"{t:g} mm board", "length": round(box[0], 1), "wide": round(box[1], 1), "plain": False, "axis": core.r(pl[0].tolist(), 4)}}


def choose(can, material):
    """The process a workshop would take first."""
    m = material or ""
    if FILAMENT.search(m):
        return "print"
    if can.get("saw"):
        return "saw"
    if can.get("turn", {}).get("ok") and can["turn"]["share"] > 0.6:
        return "turn"
    for k in ("laser", "bend"):
        if can.get(k, {}).get("ok"):
            return k
    if can["mill"]["ok"] or can["mill"]["corners"]:         # sharp corners: milled once they have a radius
        return "mill"
    if m and not re.search(r"\bpa ?6|pom|pa66|nylon|\bpc\b|plast", m, re.I) or can["voids"]:
        return None
    return "print"


# ---------------------------------------------------------------- operations

def operations(inst, can, how, marks=None):
    """The work in order, as far as the shape tells it."""
    from . import digest
    from .std import THREAD
    out = []
    if how == "turn":
        out.append(f"bar d{can['turn']['bar'][0]:g} x {can['turn']['bar'][1]:g}: turn, two chuckings" + (", then mill what is not round" if can["turn"]["then_mill"] else ""))
    elif how == "saw":
        out.append(f"saw {can['saw']['length']:g} x {can['saw']['wide']:g} mm from {can['saw']['stock']}, then holes, grooves and edges" if "wide" in can["saw"] else f"saw {can['saw']['length']:g} mm of {can['saw']['stock']}" + ("" if can["saw"]["plain"] else ", then its ends, holes and notches"))
    elif how == "laser":
        out.append(f"cut the outline and the holes from {can['laser']['t']:g} mm sheet")
    elif how == "bend":
        out.append(f"cut the blank from {can['bend']['t']:g} mm sheet (unfold), {can['bend']['bends']} bend(s)")
    elif how == "mill":
        out.append(f"mill in {can['mill']['setups']} set-up(s)")
    elif how == "print":
        s = can["print"]["support_mm2"]
        out.append(f"print with {_side(can['print']['up'])} up" + (f", support under {s} mm2" if s > 20 else ", no support"))
    holes, _, _ = digest.holes_and_shafts(inst.shape, core.bbox(inst.shape))
    taps, rows = {round(t[1], 2): f"M{float(k[1:]):g}" for k, t in THREAD.items()}, {}
    for h in holes:
        rows.setdefault((round(h["d"], 2), round(h["len"], 1), bool(h.get("through"))), []).append(h)
    for (d, L, thr), hs in sorted(rows.items(), key=lambda x: -len(x[1])):
        if d > 40 or how in ("turn", "laser") and len(hs) == 1 and d > 13:
            continue
        tap = taps.get(d) if marks and any(abs(2 * r - d) < 0.05 for r in marks) else None
        deep = L > DEEP * d
        if how == "print":
            if tap and d < 4.5:
                out.append(f"{len(hs)}x {tap} in plastic: a brass insert or a nut holds better than a cut thread")
            continue
        if how == "laser" and not tap:
            continue
        if d > 25:
            out.append(f"{len(hs)}x bore d{d:g}{' through' if thr else f' {L:g} deep'}")
            continue
        out.append(f"{len(hs)}x {'drill d' + format(d, 'g') + ' and tap ' + tap if tap else 'hole d' + format(d, 'g')}{' through' if thr else f' {L:g} deep'}"
                   + (f" ({L / d:.0f} diameters deep: peck, or a longer drill from both sides)" if deep else ""))
    if can.get("broach") and how in ("turn", "mill"):
        out.append(f"{len(can['broach'])}x keyway in the bore: broach it, or a slotting tool")
    return out[:9]


def _side(d):
    k = int(np.argmax(np.abs(d)))
    return ("+" if d[k] > 0 else "-") + "xyz"[k] + (f" {math.degrees(math.acos(min(1, abs(d[k])))):.0f}°" if abs(d[k]) < 0.999 else "")


# ---------------------------------------------------------------- printed parts that meet

def printed_fits(step, printed, model):
    """Round fits where a printed part is one side: too tight to turn, slide or go together as printed."""
    from . import loads
    from .digest import _cyl_features
    groups, out, seen = loads._groups(step), [], set()
    feats = {i.name: [c for c in _cyl_features(i.shape) if c["ang"] > 1.2 * math.pi] for i in model if i.type != "fastener" and not i.flexible}
    by = {i.name: i for i in model}
    for a in feats:
        for b in feats:
            A, B = by[a].owner, by[b].owner
            if A == B or not ({A, B} & printed):
                continue
            for h in feats[a]:
                for s in feats[b]:
                    if not h["concave"] or s["concave"] or not -0.05 < h["r"] - s["r"] < 0.5 or abs(np.dot(h["dir"], s["dir"])) < 0.9999:
                        continue
                    d, w = np.array(h["dir"]), np.array(s["foot"]) - np.array(h["foot"])
                    if np.linalg.norm(w - (w @ d) * d) > 0.1:
                        continue
                    e = sorted((w @ d + np.sign(np.dot(s["dir"], d)) * t) for t in (s["t0"], s["t1"]))
                    if min(e[1], h["t1"]) - max(e[0], h["t0"]) < 1:
                        continue
                    gap, both = h["r"] - s["r"], {A, B} <= printed
                    moves = groups.get(A) != groups.get(B)
                    need = (SLIDE if both else SLIDE / 2) if moves else (PUSH if both else PUSH / 2)
                    key = (min(A, B), max(A, B), round(s["r"], 2))
                    if gap < need - 0.005 and key not in seen:
                        seen.add(key)
                        out.append({"hole": A, "shaft": B, "d": round(2 * s["r"], 2), "gap": round(gap, 3), "need": need, "moves": moves})
    return out


# ---------------------------------------------------------------- the model

def check(step, parts=None):
    """{"parts": [{part, n, material, process, said, ok, why, do, other}], "fits": [...], "unsaid": n}"""
    def go():
        from . import guarded, native, same, standard
        try:
            twin = same.twins(step)
        except Exception:  # noqa: BLE001 - then every part is told by itself
            twin = {}
        kept = guarded.Kept("make", core.module_version(__name__))
        info, model = core.parts_info(step), core.load(step)
        want = {i.name for i in core.find(model, parts)} if parts else None
        shapes = native._model_manifest(native.folder_of(step))["shapes"] if native.is_native(step) else {}
        rows, seen, printed = [], {}, set()
        own = {}
        for i in model:
            own.setdefault(i.owner, []).append(i)
        for name, insts in own.items():
            i = insts[0]
            d = {**(i.info or {}), **core._info_for(info, name)}
            if (want is not None and not any(x.name in want for x in insts)) or i.flexible or d.get("standard") or i.type in standard.PURCHASED:
                continue
            said = process_of(d)
            if said == "print" or (not said and FILAMENT.search(str(d.get("material") or ""))):
                printed.add(name)
            if len(insts) > 1:                                # several solids: a weldment or an assembly of its own
                rows.append({"part": name, "n": 1, "material": d.get("material"), "process": said, "said": bool(said), "ok": None, "why": [f"{len(insts)} solids"], "do": []})
                continue
            up = (d.get("print") or {}).get("up") if isinstance(d.get("print"), dict) else None
            fp = str(getattr(i, "fp", None) or name)
            pattern, how_ = twin.get(name, [name, "same"])
            key = (pattern, d.get("material"), d.get("process"), str(up))
            if key in seen:
                row = seen[key]
                if how_ == row["way"]:
                    row["n"] += 1
                else:                                         # the same work the other way round: two left ones do not make a pair
                    row.setdefault("mirror", []).append(name)
                continue
            try:
                fpk = f"{getattr(i, 'fp', None)}|{up}"
                can = kept.get(fpk) if getattr(i, "fp", None) else None
                if can is None:
                    can = shape_of(i.shape, up)
                    if getattr(i, "fp", None):
                        kept.put(fpk, can)
            except Exception as e:  # noqa: BLE001 - one odd shape must not hide the others
                seen[key] = {"part": name, "way": how_, "n": 1, "material": d.get("material"), "process": said, "said": bool(said), "ok": None, "why": [f"not judged: {e if type(e) is ValueError else type(e).__name__}"[:120]], "do": []}
                rows.append(seen[key])
                continue
            can = boards(can, i.shape, d.get("material"))
            how = said or choose(can, d.get("material"))
            q = can.get(how) if how in ("turn", "laser", "bend", "mill", "print", "saw") else None
            missing = {"turn": "it is not round about one axis", "laser": "it is not a flat plate of one thickness", "bend": "it is not one skin of constant thickness that unfolds", "saw": "it is no piece of a bought section"}
            if how in missing and q is None:
                q = {"ok": False, "why": [missing[how]]}
            if how in ("laser", "bend") and q and q.get("t") and core.mech_known(d.get("material") or "steel") in ("steel", "s275", "s355", "s420", "s460", "stainless", "dc01", "dc04", "dx51"):
                from .strojtab import light as st
                try:
                    near = st.sheet(q["t"] - .02)
                    if abs(near - q["t"]) > .05:
                        q = {**q, "why": q["why"] + [f"no sheet is {q['t']:g} mm thick: the next is {near:g}"]}
                except (LookupError, ValueError):
                    pass
            marks = [r[1] for r in (shapes.get(fp.split("|")[0], {}).get("threads") or {}).values()]
            row = {"part": name, "n": 1, "material": d.get("material"), "process": how, "said": bool(said), "ok": q["ok"] if q else (None if said else False),
                   "why": q["why"] if q else ([] if said else can["mill"]["why"] + ["cast, print or build it from several pieces"]),
                   "do": operations(i, can, how, marks) if q and q["ok"] else [],
                   "other": [k for k in ("saw", "turn", "laser", "bend", "mill", "print") if k != how and can.get(k, {}).get("ok") and not (k == "print" and WOOD.search(str(d.get("material") or "")))]}
            row["way"] = how_
            seen[key] = row
            rows.append(row)
        return {"ok": True, "parts": rows, "fits": printed_fits(step, printed, model) if printed else [], "unsaid": sum(not r["said"] for r in rows)}
    return core.cached(step, "make", f"{parts}|{core.side_stamp(step, '.parts.json')}|{core.side_stamp(step, '.motion.json')}", go)


def after(step):
    """The lines after an export: what cannot be made as it says, printed fits that jam. Large models: the command."""
    from . import attach
    owners = {i.owner for i in core.load(step) if i.type != "fastener" and not i.flexible}
    if len(owners) > 60 or attach._layout(step) == "catalog":
        return []
    return text(check(step), 8, faults=True)


def text(r, limit=400, faults=False):
    """Lines; faults: only what cannot be made as it says, and fits that jam."""
    L = []
    if faults:
        never = [p["part"] for p in r["parts"] if p["ok"] is False and not p["said"] and not p["process"]]
        if never:
            L.append(f"make: no common process makes {len(never)} part(s) as drawn: {', '.join(never[:6])} (why, and the others: cad4ai make M)")
    for p in sorted(r["parts"], key=lambda p: (p["ok"] is not False, p["ok"] is None)):
        n = p["part"] + (f" (and {p['n'] - 1} alike)" if p["n"] > 1 else "") + (f" (mirrored: {', '.join(p['mirror'][:4])}{' ...' if len(p['mirror']) > 4 else ''})" if p.get("mirror") else "")
        if p["ok"] is False:
            if faults and not p["said"]:
                continue
            L.append(f"make: {n}: " + (f"{p['process']} cannot make it as drawn" if p["process"] else "no common process makes it as drawn") + f": {'; '.join(p['why'])}"
                     + (f" - possible: {', '.join(p['other'])}" if p.get("other") else ""))
        elif not faults:
            L.append(f"make: {n}: " + (f"{p['process']}{'' if p['said'] else ' (proposed)'}: " if p["process"] else "") + f"{'; '.join(p['do'] + p['why']) or 'not judged by shape'}"
                     + (f" - also: {', '.join(p['other'])}" if p.get("other") else ""))
    for f in r["fits"]:
        L.append(f"make: printed fit {f['shaft']} in {f['hole']} d{f['d']:g}: {f['gap']:g} mm a side, it will {'jam' if f['moves'] else 'not go together by hand'} "
                 f"(printed surfaces come out 0.05 short to 0.1 proud): {f['need']:g} a side, or something that bends")
    return L[:limit]
