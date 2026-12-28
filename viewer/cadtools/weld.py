"""What a weld or a glued face between two parts has to carry, and how big it must be. Used by loads.py for what is "joined":

    "joined": ["POST + BASE weld 4", "RIB* + POST* weld", "LINING + BOX glue 5", "HUB + SHAFT press"]

weld 4   a fillet all round with a throat a = 4 mm (a leg z is 1.4 a); without the number: the throat it needs
glue 5   the glue carries 5 MPa in the finished joint (a wood glue in a good fit 5, epoxy on roughened metal 10, on prints 2 to 3: ask its data sheet)
A joint without a word (or "press") holds and is told what it would need as a weld or glue.

The seam: the edges of either part that lie on the other, holes left out. The force and the moment through the joint are spread along it like over a
bending section (elastic), and all of it counts as shear in the throat (the simplified way of EN 1993-1-8). No factor of safety is in the strength:
the margin of the load is. Not judged: whether a torch gets there, distortion, a weld on one side only, heat beside the seam in aluminium above
what is counted here."""
import math
import re

import numpy as np

from . import core

HOW = re.compile(r"\s+(weld|glue|press)(?:ed|d)?(?:\s+a?\s*([\d.]+))?\s*(?:mm|MPa)?\s*$", re.I)
# shear a fillet's throat takes when it breaks [MPa]: fu / (sqrt(3) beta_w); aluminium: the softened zone
THROAT = {"steel": 260.0, "s355": 310.0, "stainless": 300.0, "dc01": 190.0, "dc04": 190.0, "dx51": 190.0, "s275": 275.0, "s420": 330.0, "s460": 340.0, "al": 90.0, "5754": 80.0, "5083": 110.0, "1050": 35.0, "6060": 65.0,
          "6063": 70.0, "hardox": None, "42crmo4": None, "c45": None, "7075": None, "gjl": None, "gjs": None}
OFTEN = 0.3                                    # what is left after many thousand loads: the root of a fillet is a notch
NEAR = 0.3                                     # [mm] a gap a weld still closes


def parse(joint):
    """"A* + B* weld 4" -> (["A*", "B*"], "weld", 4.0)"""
    m = HOW.search(joint)
    names = [s.strip() for s in (joint[:m.start()] if m else joint).split("+")]
    return names, m.group(1).lower() if m else None, float(m.group(2)) if m and m.group(2) else None


def throat(a, b):
    """(MPa of the throat, why it cannot be welded) between two materials."""
    ks = [core.mech_known(m or "steel") or "?" for m in (a, b)]
    for m, k in zip((a, b), ks):
        if k not in THROAT:
            return None, f"{m} is not welded"
        if THROAT[k] is None:
            return None, f"{m} cracks or softens beside a weld: screws, or a weldable steel (S235, S355)"
    if len({"al" if k in ("al", "5754", "5083", "1050", "6060", "6063") else "steel" for k in ks}) > 1:
        return None, f"{a} and {b} do not weld together"
    return min(THROAT[k] for k in ks), None


def seam(As, Bs, step=3.0):
    """(points, length each stands for [mm]) of the line where two parts could be welded all round."""
    import cadquery as cq
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    P, W = [], []
    for xs, ys in ((As, Bs), (Bs, As)):
        found = []
        for x in xs:
            for y in ys:
                bx, by = core.bbox(x), core.bbox(y)
                lo, hi = np.maximum(bx[:3], by[:3]) - NEAR, np.minimum(bx[3:], by[3:]) + NEAR
                if (lo > hi).any():
                    continue
                other, holes = cq.Shape.cast(y), TopTools_IndexedMapOfShape()
                for f in core.faces(x):
                    for w in cq.Face(f).innerWires():
                        TopExp.MapShapes_s(w.wrapped, TopAbs_EDGE, holes)
                m = TopTools_IndexedMapOfShape()
                TopExp.MapShapes_s(x, TopAbs_EDGE, m)
                for k in range(1, m.Extent() + 1):
                    if holes.Contains(m.FindKey(k)):
                        continue
                    e = cq.Edge(m.FindKey(k))
                    n = max(2, min(80, int(np.ceil(e.Length() / step))))
                    q = np.array([v.toTuple() for v in e.positions([(i + .5) / n for i in range(n)])])
                    for p in q[((q >= lo) & (q <= hi)).all(1)]:
                        if other.distance(cq.Vertex.makeVertex(*p)) < NEAR:
                            found.append((p, e.Length() / n))
        for p, w in found:                                     # an edge that both have is one weld
            if not P or np.linalg.norm(np.array(P) - p, axis=1).min() > .45 * step:
                P.append(p)
                W.append(w)
    return np.array(P, float).reshape(-1, 3), np.array(W, float)


def spread(P, W, F, M, about):
    """[N per mm (or mm2)] at every point of a seam (or face) that carries the force F and the moment M about a point."""
    c = W @ P / W.sum()
    r = P - c
    M = np.asarray(M, float) + np.cross(np.asarray(about, float) - c, F)
    J = np.array([[[1, 0, 0, 0, z, -y], [0, 1, 0, -z, 0, x], [0, 0, 1, y, -x, 0]] for x, y, z in r])
    K = np.einsum("n,nki,nkj->ij", W, J, J)
    u = np.linalg.lstsq(K, np.r_[F, M], rcond=1e-9)[0]
    return J @ u


class Joints:
    """The joined pairs of a frame (loads.Frame), with their seams worked out once."""

    def __init__(self, fr):
        self.fr, self.of = fr, {}
        for k, how in fr.how.items():
            p = fr.pairs[k]
            As, Bs = ([i.shape for i in fr.model if i.owner == p[s]] for s in "ab")
            P, W = seam(As, Bs)
            mat = [fr.c["parts"][p[s]]["material"] for s in "ab"]
            self.of[k] = {"name": f"{p['a']} + {p['b']}", "how": how[0], "size": how[1], "P": P, "W": W, "mat": mat, "fw": throat(*mat)}

    def under(self, s, load):
        """[{pair, how, .., q: N/mm along the seam, tau: MPa in the face}] of one solved load."""
        out, fr = [], self.fr
        for k, j in self.of.items():
            on = fr.pair == k
            p, X, w = fr.p[on], s["X"][on], fr.w[on]
            c = p.mean(0)
            F, M = X.sum(0), np.cross(p - c, X).sum(0)
            if np.linalg.norm(F) < 1 and np.linalg.norm(M) < 10:
                continue
            row = {"k": k, "part": j["name"], "how": j["how"], "size": j["size"], "face": float(w.sum()), "tau": float(np.linalg.norm(spread(p, w, F, M, c), axis=1).max())}
            if j["W"].sum() > 1:
                q = np.linalg.norm(spread(j["P"], j["W"], F, M, c), axis=1)
                row.update(q=float(q.max()), at=core.r(j["P"][int(q.argmax())].tolist(), 1), length=float(j["W"].sum()))
            row["often"] = OFTEN if load.get("often") == "thousands" else 1.0
            row["fw"], row["why"] = j["fw"]
            out.append(row)
        return out


def judge(row, times, margin):
    """The line for the results: a factor where the size is said, the size it needs where it is not."""
    q, tau = row.get("q", 0) * times, row["tau"] * times
    r = {"part": row["part"], "seam": row["how"] or "joined", "at": row.get("at"), "length": round(row.get("length", 0)), "face_mm2": round(row["face"]), "N_mm": round(q, 1),
         "need_MPa": round(tau * margin / row["often"], 2)}
    if row["fw"] and row.get("length"):
        r["need_a"] = round(q * margin / (row["fw"] * row["often"]), 2)
    elif row["how"] == "weld":
        r["cannot"] = row["why"] or "no edge of one lies on the other: nothing to weld along"
    if row["how"] == "weld" and row["size"] and "need_a" in r:
        r.update(a=row["size"], factor=round(min(999, row["fw"] * row["often"] * row["size"] / max(q, 1e-9)), 2))
    if row["how"] == "glue" and row["size"]:
        r.update(MPa_glue=row["size"], factor=round(min(999, row["size"] * row["often"] / max(tau, 1e-9)), 2))
    return r


def table(step):
    """[[pair, how, length mm or face mm2]] of the joints that loads.json calls a weld or glue, for the workshop."""
    from . import loads
    spec = loads.read(step)
    if not spec:
        return []
    out = []
    for j in Joints(loads.frame(step, spec)).of.values():
        if j["how"] == "weld" and len(j["W"]):
            out.append([j["name"], "weld", j["size"], round(float(j["W"].sum()))])
        elif j["how"] == "glue":
            out.append([j["name"], "glue", None, None])
    return out


def _up(a):
    return max(.1, math.ceil(a * 10 - 1e-6) / 10)


def one(p):
    if p.get("a"):
        return f"weld {p['part']} a{p['a']:g}: {p['N_mm']:g} N/mm at {p['at']}, factor {p['factor']:g} (needs a{_up(p['need_a']):g})"
    return f"glue {p['part']}: factor {p['factor']:g} (needs {p['need_MPa']:g} MPa, {p['MPa_glue']:g} given)"


def needs(rows):
    """Lines: what the joints without a size need, the worst of all loads; what cannot be welded."""
    worst = {}
    for p in rows:
        if "factor" not in p:
            w = worst.setdefault(p["part"], p)
            if (p.get("need_a", 0), p["need_MPa"]) > (w.get("need_a", 0), w["need_MPa"]):
                worst[p["part"]] = p
    bad = {}
    for p in worst.values():                                   # one line for a reason, however many joints have it
        if p.get("cannot"):
            bad.setdefault(p["cannot"], []).append(p["part"])
    L = [f"loads: weld {'; '.join(v[:3])}{f'; {len(v) - 3} more' if len(v) > 3 else ''}: {k}" for k, v in bad.items()]
    fine = [p for p in worst.values() if p.get("need_a", 99) <= 3 and not p.get("cannot") and p["seam"] != "glue"]
    if len(fine) > 3:                                          # said once for all of them
        top = max(fine, key=lambda p: p["need_a"])
        L.append(f"loads: a weld a3 all round is enough for {len(fine)} joints without a size (the most is a{_up(top['need_a']):g}: {top['part']})")
        worst = {k: p for k, p in worst.items() if p not in fine}
    say = []
    for p in sorted((p for p in worst.values() if not p.get("cannot")), key=lambda p: -p.get("need_a", 0)):
        a = f"a{_up(p['need_a']):g} all round ({p['length']} mm)" if "need_a" in p else ""
        g = f"glue of {p['need_MPa']:.2g} MPa ({p['face_mm2']} mm2)"
        say.append(f"{p['part']} " + (a if p["seam"] == "weld" else g if p["seam"] == "glue" or not a else f"a weld {a} or {g}"))
    if say:
        L.append("loads: these joints need, margin included (a weld is rarely laid under a3): " + "; ".join(say[:5]) + (f"; {len(say) - 5} more" if len(say) > 5 else "")
                 + ("" if all(p["seam"] in ("weld", "glue") for p in worst.values()) else " (say which it is: \"A + B weld 4\" | \"glue 5\")"))
    return L
