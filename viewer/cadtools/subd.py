"""Organic shapes from a coarse cage: branches, handles, spouts, grips - as real CAD solids (skill cad-form, organic.md).

A cage is a rough body of a few dozen points and quads. Its Catmull-Clark limit surface (what Blender's Subdivision
modifier shows) becomes one bicubic B-spline face per cage face, sewn into an OCCT solid: it can be drilled, cut,
measured, shelled and exported to STEP like any other part. Exact where four faces meet at every point; around other
points (where a handle leaves the body) an interpolation, tangent within about a degree (`Body.kink` has the number).

    from cadtools import subd as S
    c = S.box((80, 80, 120), div=(3, 3, 4))               # a cage; its points are pulled, not its faces trimmed
    c.warp(lambda x, y, z: (x * (1 - z / 400), y, z))      # shape everything by a function
    a, b = c.face((60, 0, 30)), c.face((60, 0, -30))       # nearest faces to a point
    c.handle(a, b, [(75, 0, 32), (75, 0, -32)], size=(16, 20))
    body = c.solid()                                       # body.solid, body.kink, body.valid
    cup = c.shell(3.0, core=core, open_z=55)               # a wall of 3 mm, open above z = 55; .wall = measured

Points are pulled inwards by smoothing (a cube of 100 becomes a ball of about 83). `solid(through=True)` moves the cage so
that the surface passes THROUGH the given points: sizes are then what you typed.
Selections are lists of point or face numbers: `verts(fn)`, `faces(fn)`, `face(point)`, `side("+z")`.
"""
import json
import math
import os
from dataclasses import dataclass, field

import numpy as np

SHARP = 1e9     # a crease that never softens
DIRS = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0), "+z": (0, 0, 1), "-z": (0, 0, -1)}


class CageError(ValueError):
    pass


# ---------------------------------------------------------------- subdivision (Catmull-Clark, creases as in OpenSubdiv)

class _Mesh:
    """Quads as square grids of point numbers, one grid per patch; sharp: {sorted pair: level}. P may have any number of
    columns (the identity gives the subdivision matrix)."""

    def __init__(self, P, grids, sharp):
        self.P, self.G, self.sharp = np.asarray(P, float), grids, dict(sharp)

    def quads(self):
        g = np.asarray(self.G)
        return np.stack([g[:, :-1, :-1], g[:, 1:, :-1], g[:, 1:, 1:], g[:, :-1, 1:]], -1).reshape(-1, 4)

    def topology(self):
        """Edges (sorted pairs), their one or two faces, sharpness (a border is sharp) and the number of faces at a point."""
        Q, n = self.quads(), len(self.P)
        a = Q.reshape(-1)
        b = np.roll(Q, -1, 1).reshape(-1)
        code = np.minimum(a, b).astype(np.int64) * n + np.maximum(a, b)
        u, first, inv, cnt = np.unique(code, return_index=True, return_inverse=True, return_counts=True)
        if cnt.max() > 2:
            i = int(u[cnt.argmax()])
            raise CageError(f"cage: {cnt.max()} faces meet at the edge of points {i // n} and {i % n} (two bodies touching along an edge)")
        fo = np.repeat(np.arange(len(Q)), 4)
        order = np.argsort(inv, kind="stable")
        start = np.concatenate([[0], np.cumsum(cnt)[:-1]])
        f0 = fo[order[start]]
        f1 = np.where(cnt == 2, fo[order[np.minimum(start + 1, len(order) - 1)]], -1)
        E = np.stack([u // n, u % n], 1)
        s = np.where(cnt == 1, SHARP, 0.0)
        if self.sharp:
            k = np.array([p * n + q for p, q in self.sharp], np.int64)
            v = np.array(list(self.sharp.values()), float)
            at = np.searchsorted(u, k)
            ok = (at < len(u)) & (u[np.minimum(at, len(u) - 1)] == k)
            s[at[ok]] = np.maximum(s[at[ok]], v[ok])
        return Q, u, E, f0, f1, s, np.bincount(a, minlength=n)

    def _rules(self, E, s, nf):
        """Per point: number of sharp edges, the sum of their far ends, and whether it is a corner."""
        n = len(self.P)
        hard = s > 0
        ns = np.bincount(E[hard].reshape(-1), minlength=n)
        far = np.zeros_like(self.P)
        np.add.at(far, E[hard, 0], self.P[E[hard, 1]])
        np.add.at(far, E[hard, 1], self.P[E[hard, 0]])
        return ns == 2, (ns > 2) | ((nf == 1) & (ns >= 2)), far

    def refine(self):
        P, n = self.P, len(self.P)
        Q, code, E, f0, f1, s, nf = self.topology()
        F = P[Q].mean(1)
        mid = (P[E[:, 0]] + P[E[:, 1]]) / 2
        EP = np.where(((f1 >= 0) & (s <= 0))[:, None], (2 * mid + F[f0] + F[f1]) / 4, mid)
        part = (s > 0) & (s < 1)      # a fraction of a level: in between
        if part.any():
            soft = (2 * mid[part] + F[f0[part]] + F[f1[part]]) / 4
            EP[part] = mid[part] * s[part, None] + soft * (1 - s[part, None])
        ne = np.bincount(E.reshape(-1), minlength=n)[:, None].astype(float)
        R, S = np.zeros_like(P), np.zeros_like(P)
        for c in (0, 1):
            np.add.at(R, E[:, c], mid)
        for c in range(4):
            np.add.at(S, Q[:, c], F)
        nn = np.maximum(ne, 1)
        VP = (S / np.maximum(nf, 1)[:, None] + 2 * R / nn + (nn - 3) * P) / nn
        crease, corner, far = self._rules(E, s, nf)
        VP[crease] = (6 * P[crease] + far[crease]) / 8
        VP[corner] = P[corner]
        lone = nf == 0
        VP[lone] = P[lone]
        base, m = n + len(F), len(self.G[0]) - 1
        g = np.asarray(self.G)
        h = np.empty((len(g), 2 * m + 1, 2 * m + 1), int)
        h[:, ::2, ::2] = g
        h[:, 1::2, 1::2] = n + np.arange(len(F)).reshape(len(g), m, m)

        def edge(a, b):
            return base + np.searchsorted(code, np.minimum(a, b).astype(np.int64) * n + np.maximum(a, b))
        h[:, ::2, 1::2] = edge(g[:, :, :-1], g[:, :, 1:])
        h[:, 1::2, ::2] = edge(g[:, :-1, :], g[:, 1:, :])
        sharp = {}
        for i in np.nonzero((s > 1) & (f1 >= 0))[0]:
            e = base + int(i)
            for p in E[i]:
                sharp[(int(p), e)] = SHARP if s[i] >= SHARP / 2 else float(s[i] - 1)
        return _Mesh(np.vstack([VP, F, EP]), list(h), sharp)

    def limit(self):
        """Every point moved to where infinite subdivision would bring it."""
        P = self.P
        Q, _, E, f0, f1, s, nf = self.topology()
        e, d = np.zeros_like(P), np.zeros_like(P)
        np.add.at(e, E[:, 0], P[E[:, 1]])
        np.add.at(e, E[:, 1], P[E[:, 0]])
        for c in range(4):
            np.add.at(d, Q[:, c], P[Q[:, (c + 2) % 4]])
        n = np.maximum(nf, 1)[:, None].astype(float)
        L = (n * n * P + 4 * e + d) / (n * (n + 5))
        crease, corner, far = self._rules(E, s, nf)
        L[crease] = (4 * P[crease] + far[crease]) / 6
        L[corner | (nf == 0)] = P[corner | (nf == 0)]
        return L


def _unfolded(L, X, Q, offset):
    turned = np.einsum("ij,ij->i", _corner_normals(X, Q).mean(1), _corner_normals(L, Q).mean(1)) < 0
    if turned.any():
        p = L[Q[turned.argmax()]].mean(0).round(1).tolist()
        raise CageError(f"an offset of {offset:g} mm folds the surface near {p}: the shape is thinner or more curved than "
                        "that there (keep that branch solid: shell(core=...), or a thinner wall)")


def _corner_normals(L, Q):
    N = np.stack([np.cross(L[Q[:, (c + 1) % 4]] - L[Q[:, c]], L[Q[:, (c + 3) % 4]] - L[Q[:, c]]) for c in range(4)], 1)
    return N / np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-30)


def _offsets(L, Q):
    """Per point the vector that moves all its faces outwards by 1 (a mitre at a crease, the normal elsewhere)."""
    N = _corner_normals(L, Q)
    A, b = np.zeros((len(L), 3, 3)), np.zeros((len(L), 3))
    for c in range(4):
        np.add.at(A, Q[:, c], N[:, c, :, None] * N[:, c, None, :])
        np.add.at(b, Q[:, c], N[:, c])
    w, V = np.linalg.eigh(A)
    keep = w > 0.03 * np.maximum(w[:, -1:], 1e-30)    # directions the faces really agree on; noise of a smooth point is cut
    y = np.einsum("nji,nj->ni", V, b) * np.where(keep, 1 / np.maximum(w, 1e-30), 0)
    return np.einsum("nij,nj->ni", V, y)


# ---------------------------------------------------------------- few large faces instead of one per quad

def _blocks_of(m0, extra=()):
    """Patches joined to rectangles of a regular net: [array of (patch, quarter turns)]. Every line of the net that starts at an
    irregular point or a crease is a border, so the rectangles meet edge to edge."""
    G = m0.G
    C = [np.asarray(g)[[0, -1]][:, [0, -1]] for g in G]
    _, _, E, _, f1, s, nf = m0.topology()
    ring = [(c[0, 0], c[1, 0], c[1, 1], c[0, 1]) for c in C]
    at = {}
    for p, q in enumerate(ring):
        for a, b in zip(q, q[1:] + q[:1]):
            at.setdefault((min(a, b), max(a, b)), []).append(p)
    val = np.bincount(E.reshape(-1), minlength=len(m0.P))
    edge_at = {}
    for e in at:
        edge_at.setdefault(e[0], []).append(e)
        edge_at.setdefault(e[1], []).append(e)
    border = np.zeros(len(m0.P), bool)
    border[E[f1 < 0].reshape(-1)] = True
    keep = set(extra)                 # borders asked for from outside (a layer): like a crease
    regular = (val == 4) & (nf == 4) & ~border
    mark = set()

    def trace(v, e):
        while e not in mark:
            mark.add(e)
            v = e[1] if e[0] == v else e[0]
            if not regular[v]:
                return
            e = next(x for x in edge_at[v] if x != e and not set(at[x]) & set(at[e]))

    for e in [(int(E[i, 0]), int(E[i, 1])) for i in np.nonzero(s > 0)[0]] + sorted(keep):
        mark.discard(e)
        for v in e:
            if regular[v]:
                n = next(x for x in edge_at[v] if x != e and not set(at[x]) & set(at[e]))
                trace(v, n)
        mark.add(e)
    for v in np.nonzero((val > 0) & ~regular)[0]:
        for e in edge_at[int(v)]:
            trace(int(v), e)

    def turned(p, k):
        return np.rot90(C[p], k)

    def region(p0):
        place, todo = {p0: (0, 0, 0)}, [p0]
        while todo:
            p = todo.pop()
            i, j, k = place[p]
            c = turned(p, k)
            for di, dj, mine, his in ((1, 0, c[1], 0), (-1, 0, c[0], 1), (0, 1, c[:, 1], 2), (0, -1, c[:, 0], 3)):
                e = (min(mine), max(mine))
                if e in mark:
                    continue
                q = [x for x in at[e] if x != p]
                if len(q) != 1:
                    return e
                q = q[0]
                for r in range(4):
                    d = turned(q, r)
                    if tuple((d[0], d[1], d[:, 0], d[:, 1])[his]) == tuple(mine):
                        break
                else:
                    return e
                want = (i + di, j + dj, r)
                if q in place:
                    if place[q] != want:
                        return e
                else:
                    place[q] = want
                    todo.append(q)
        I = [v[0] for v in place.values()]
        J = [v[1] for v in place.values()]
        A = np.full((max(I) - min(I) + 1, max(J) - min(J) + 1), None, object)
        for q, (i, j, r) in place.items():
            if A[i - min(I), j - min(J)] is not None:
                return next(iter(set(at) - mark))
            A[i - min(I), j - min(J)] = (q, r)
        if any(x is None for x in A.reshape(-1)):
            return next(e for e in at if e not in mark and set(at[e]) & set(place))
        # a face must not close on itself: cut a ring once more in the middle
        for B in (A, A.T):
            first = [turned(*x)[0] if B is A else turned(*x)[:, 0] for x in B[0]]
            last = [turned(*x)[1] if B is A else turned(*x)[:, 1] for x in B[-1]]
            if {tuple(sorted(x)) for x in first} & {tuple(sorted(x)) for x in last}:
                if len(B) < 2:
                    return None
                x = B[len(B) // 2 - 1][0]
                c = turned(*x)
                mine = c[1] if B is A else c[:, 1]
                return (min(mine), max(mine))
        return A

    while True:
        out, seen = [], set()
        for p in range(len(G)):
            if p in seen:
                continue
            A = region(p)
            if not isinstance(A, np.ndarray):
                break
            out.append(A)
            seen |= {x[0] for x in A.reshape(-1)}
        else:
            return out
        if A is None:
            return [np.array([[(p, 0)]] + [], dtype=object).reshape(1, 1, 2) for p in range(len(G))]
        e = A                       # a ring or a loop: open it along the whole line through this edge
        mark.add(e)
        for v in e:
            if regular[v]:
                trace(v, next(x for x in edge_at[v] if x != e and not set(at[x]) & set(at[e])))


def _merged(m0, m, extra=()):
    """Grids of point numbers of the refined mesh, one per block (rectangular)."""
    k = len(m.G[0]) - 1
    out = []
    for A in _blocks_of(m0, extra):
        if A.ndim == 3:
            A2 = np.empty(A.shape[:2], object)
            for i in range(A.shape[0]):
                for j in range(A.shape[1]):
                    A2[i, j] = tuple(A[i, j])
            A = A2
        H = np.empty((A.shape[0] * k + 1, A.shape[1] * k + 1), int)
        for i in range(A.shape[0]):
            for j in range(A.shape[1]):
                p, r = A[i, j]
                H[i * k:(i + 1) * k + 1, j * k:(j + 1) * k + 1] = np.rot90(m.G[p], r)
        out.append(H)
    return out, k


# ---------------------------------------------------------------- B-spline faces

def _basis(n, k):
    """Knots for n patches with k steps each, coarse to fine: at the patch borders; also inside the first and last patch (where an
    irregular point may lie); everywhere."""
    from scipy.interpolate import make_lsq_spline
    u = np.arange(n * k + 1) / k
    ends = np.arange(1, k) / k
    out = []
    for inner in (np.arange(1, n), np.unique(np.concatenate([np.arange(1, n), ends, n - 1 + ends]))):
        t = np.concatenate([[0] * 4, inner, [n] * 4]).astype(float)
        if len(t) - 4 <= len(u):
            B = make_lsq_spline(u, np.eye(len(u)), t, 3).c
            out.append((t, B))
    return u, out


def _poles(X, k):
    """Bicubic B-spline through a grid of points at even parameters: (poles, knots u, knots v). The coarsest knots that hit every
    point are taken: exact and small on a regular net."""
    from scipy.interpolate import BSpline, make_interp_spline
    size = max(np.ptp(X.reshape(-1, 3), 0).max(), 1.0)
    U = _basis((X.shape[0] - 1) // k, k)
    V = _basis((X.shape[1] - 1) // k, k)

    def one(Y, W):      # along axis 0
        u, tries = W
        for t, B in tries:
            c = np.tensordot(B, Y, (1, 0))
            if np.abs(BSpline(t, c, 3)(u) - Y).max() < 2e-7 * size:
                return c, t
        s = make_interp_spline(u, Y, 3)
        return s.c, s.t
    c, tu = one(X, U)
    c, tv = one(c.transpose(1, 0, 2), V)
    return c.transpose(1, 0, 2), tu, tv


def _face(X, k):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.Geom import Geom_BSplineSurface
    from OCP.TColgp import TColgp_Array2OfPnt
    from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal
    from OCP.gp import gp_Pnt
    C, tu, tv = _poles(X, k)
    A = TColgp_Array2OfPnt(1, C.shape[0], 1, C.shape[1])
    for i in range(C.shape[0]):
        for j in range(C.shape[1]):
            A.SetValue(i + 1, j + 1, gp_Pnt(float(C[i, j, 0]), float(C[i, j, 1]), float(C[i, j, 2])))
    kn = []
    for t in (tu, tv):
        a, b = np.unique(t, return_counts=True)
        r, q = TColStd_Array1OfReal(1, len(a)), TColStd_Array1OfInteger(1, len(a))
        for i in range(len(a)):
            r.SetValue(i + 1, float(a[i]))
            q.SetValue(i + 1, int(b[i]))
        kn.append((r, q))
    return BRepBuilderAPI_MakeFace(Geom_BSplineSurface(A, kn[0][0], kn[1][0], kn[0][1], kn[1][1], 3, 3), 1e-6).Face()


def _sew(faces, closed):
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing
    sw = BRepBuilderAPI_Sewing(1e-3)
    for f in faces:
        sw.Add(f)
    sw.Perform()
    sh = cq.Shape.cast(sw.SewedShape())
    if not closed:
        return sh
    if sw.NbFreeEdges():
        raise CageError(f"the surface did not close: {sw.NbFreeEdges()} free edges")
    shells = [sh] if sh.ShapeType() == "Shell" else sh.Shells()
    from OCP.BRepLib import BRepLib
    sol = []
    for x in shells:
        s = cq.Solid.makeSolid(x).wrapped
        BRepLib.OrientClosedSolid_s(s)      # inside out? A volume for its sign took half the time of a lattice
        sol.append(cq.Shape.cast(s))
    return sol[0] if len(sol) == 1 else cq.Compound.makeCompound(sol)


def _with_void(out, inn):
    """The body with a cavity: the inner shell becomes a second shell of the solid. No boolean (OCCT gives an empty result for two
    freeform bodies that do not touch)."""
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid
    mk = BRepBuilderAPI_MakeSolid(out.Shells()[0].wrapped)
    for x in inn.Solids():
        mk.Add(cq.Shape.cast(x.Shells()[0].wrapped.Reversed()).wrapped)
    return cq.Shape.cast(mk.Solid())


@dataclass
class Body:
    """Result of Cage.solid() / shell(): the shape and what was measured on it."""
    solid: object
    kink: float = 0.0          # largest angle [deg] between neighbouring faces where the shape should be smooth
    faces: int = 0
    wall: tuple = None         # shell(): (thinnest, median) distance of the inner from the outer surface [mm]
    points: np.ndarray = field(default=None, repr=False)     # samples of the surface

    @property
    def valid(self):
        return self.solid.isValid()

    @property
    def volume(self):
        return self.solid.Volume()


# ---------------------------------------------------------------- the cage

CAGE_FILE = ".cage.json"    # beside the script: the cages a person may pull in the viewer, and how they pulled them


def preview_matrix(rec):
    """For the viewer: the smooth surface as a sparse matrix times the cage points (subdivision is linear), so the page
    follows a dragged point at once and exactly. {quads, start, col, val}: row r = col/val[start[r]:start[r + 1]]."""
    c = Cage(rec["points"], rec["faces"], {(a, b): v for a, b, v in rec.get("creases", [])})
    A, m = c._matrix(3 if len(c.F) <= 150 else 2 if len(c.F) <= 900 else 1)
    on = np.abs(A) > 1e-7
    r, k = np.nonzero(on)
    return {"quads": np.asarray(m.quads()).tolist(), "start": np.r_[0, np.cumsum(on.sum(1))].tolist(), "col": k.tolist(), "val": A[r, k].round(6).tolist()}



class Cage:
    def __init__(self, points, faces, creases=None):
        self.P = np.asarray(points, float).reshape(-1, 3)
        self.F = [list(map(int, f)) for f in faces]
        self.creases = {tuple(sorted(map(int, k))): float(v) for k, v in (creases or {}).items()}

    def copy(self):
        return Cage(self.P.copy(), self.F, self.creases)

    def __repr__(self):
        return f"Cage({len(self.P)} points, {len(self.F)} faces, {len(self.creases)} creases)"

    # ---- choosing
    def verts(self, where=None):
        """Point numbers: all, or those for which where(x, y, z) is true."""
        return [i for i, p in enumerate(self.P) if where is None or where(*p)]

    def center(self, f):
        return self.P[self.F[f]].mean(0)

    def normal(self, f):
        p = self.P[self.F[f]]
        n = sum(np.cross(p[i] - p[0], p[i + 1] - p[0]) for i in range(1, len(p) - 1))
        return n / max(np.linalg.norm(n), 1e-30)

    def faces(self, where=None):
        """Face numbers: all, or those whose centre satisfies where(x, y, z)."""
        return [i for i in range(len(self.F)) if where is None or where(*self.center(i))]

    def face(self, near, normal=None):
        """The face whose centre is nearest to a point; normal="+x" (or a vector) takes only faces looking that way."""
        d = None if normal is None else np.asarray(DIRS.get(normal, normal) if isinstance(normal, str) else normal, float)
        ok = [i for i in range(len(self.F)) if d is None or self.normal(i) @ d > 0.5 * np.linalg.norm(d)]
        if not ok:
            raise CageError(f"no face looks towards {normal}")
        return min(ok, key=lambda i: np.linalg.norm(self.center(i) - np.asarray(near, float)))

    def side(self, d, tol=0.7):
        """Faces that look in a direction ("+z")."""
        v = np.asarray(DIRS[d], float)
        return [i for i in range(len(self.F)) if self.normal(i) @ v > tol]

    def _pts(self, sel):
        """A selection as point numbers: numbers of points, or a function of x, y, z."""
        return self.verts(sel) if callable(sel) else list(sel)

    def of(self, faces):
        """Point numbers of faces (a face or a list)."""
        return sorted({v for f in ([faces] if isinstance(faces, int) else faces) for v in self.F[f]})

    # ---- shaping points
    def warp(self, fn, sel=None):
        """Every (selected) point -> fn(x, y, z)."""
        for i in (range(len(self.P)) if sel is None else self._pts(sel)):
            self.P[i] = fn(*self.P[i])
        return self

    def move(self, sel, by, soft=0.0):
        """Shift points; soft = radius [mm] in which the others follow, fading out (proportional editing)."""
        idx, by = self._pts(sel), np.asarray(by, float)
        if soft > 0:
            d = np.min(np.linalg.norm(self.P[:, None] - self.P[idx][None], axis=2), 1)
            t = np.clip(1 - d / soft, 0, 1)
            self.P += (t * t * (3 - 2 * t))[:, None] * by
        else:
            self.P[idx] += by
        return self

    def scale(self, sel, k, about=None):
        """Scale points by k (a number or one per axis) about a point (default: their middle)."""
        idx = self._pts(sel)
        c = self.P[idx].mean(0) if about is None else np.asarray(about, float)
        self.P[idx] = c + (self.P[idx] - c) * np.asarray(k, float)
        return self

    def rotate(self, sel, axis, deg, about=None):
        idx = self._pts(sel)
        c = self.P[idx].mean(0) if about is None else np.asarray(about, float)
        self.P[idx] = c + (self.P[idx] - c) @ _rot(axis, deg).T
        return self

    def relax(self, sel=None, k=0.5, times=1):
        """Even out points towards the middle of their neighbours (a bumpy cage gives a bumpy surface)."""
        idx = list(range(len(self.P))) if sel is None else self._pts(sel)
        nb = [set() for _ in self.P]
        for f in self.F:
            for a, b in zip(f, f[1:] + f[:1]):
                nb[a].add(b)
                nb[b].add(a)
        for _ in range(times):
            new = np.array([self.P[list(nb[i])].mean(0) for i in idx])
            self.P[idx] += k * (new - self.P[idx])
        return self

    # ---- changing the net
    def extrude(self, faces, by, scale=1.0, rotate=None):
        """Pull a face or a group of adjoining faces out: by = a vector or a distance along the mean normal; scale = size of
        the new end; rotate = (axis, degrees). Returns the numbers of the new end faces (they keep their numbers)."""
        fs = [faces] if isinstance(faces, int) else list(faces)
        if np.isscalar(by):
            n = sum(self.normal(f) for f in fs)
            by = by * n / np.linalg.norm(n)
        inside = {(a, b) for f in fs for a, b in zip(self.F[f], self.F[f][1:] + self.F[f][:1])}
        rim = [(a, b) for a, b in inside if (b, a) not in inside]
        old = self.of(fs)
        new = {v: len(self.P) + i for i, v in enumerate(old)}
        q = self.P[old]
        c = q.mean(0)
        r = (q - c) * np.asarray(scale, float)
        if rotate:
            r = r @ _rot(*rotate).T
        self.P = np.vstack([self.P, c + r + np.asarray(by, float)])
        for f in fs:
            self.F[f] = [new[v] for v in self.F[f]]
        for a, b in rim:
            self.F.append([a, b, new[b], new[a]])
        self.creases = {k: v for k, v in self.creases.items() if not (k in inside or k[::-1] in inside) or k in rim or k[::-1] in rim}
        return faces

    def inset(self, faces, k=0.6):
        """A smaller copy of the face inside it (tightens the shape there, or starts a branch thinner than the face)."""
        return self.extrude(faces, (0, 0, 0), scale=k)

    def handle(self, a, b, path, size=None, inset=None):
        """A tube from face a through the points of `path` to face b (a handle, a strut, a loop). size = (across, along) or one
        number: its cage size at the path points; inset = shrink both root faces first (0.6)."""
        if len(self.F[a]) != len(self.F[b]):
            raise CageError("a handle joins two faces with the same number of corners")
        if inset:
            self.inset(a, inset)
            self.inset(b, inset)
        pts = [self.center(a), *(np.asarray(p, float) for p in path), self.center(b)]
        ring = self.P[self.F[a]] - pts[0]
        side = ring[1] - ring[0]                    # the frame is carried along the path, turned as little as possible
        t0 = self.normal(a)
        u = side - (side @ t0) * t0
        u /= np.linalg.norm(u)
        prev, prev_t = list(self.F[a]), t0
        fa, fb = self.F[a], self.F[b]
        half = None if size is None else np.asarray(size if np.ndim(size) else (size, size), float) / 2
        first = len(self.F)
        rings = []
        for i in range(1, len(pts) - 1):
            t = _unit(_unit(pts[i] - pts[i - 1]) + _unit(pts[i + 1] - pts[i]))
            if t @ prev_t < 0.999999:
                ax = np.cross(prev_t, t)
                if np.linalg.norm(ax) > 1e-9:
                    u = u @ _rot(ax, math.degrees(math.acos(np.clip(prev_t @ t, -1, 1)))).T
            u = _unit(u - (u @ t) * t)
            v = np.cross(t, u)
            loc = np.stack([ring @ _unit(side), ring @ np.cross(t0, _unit(side))], 1)
            if half is not None:
                loc = np.sign(np.round(loc, 9)) * half if len(fa) == 4 else loc / np.abs(loc).max(0) * half
            ids = list(range(len(self.P), len(self.P) + len(fa)))
            self.P = np.vstack([self.P, pts[i] + loc[:, :1] * u + loc[:, 1:] * v])
            rings.append(ids)
            prev_t = t
        n = len(fa)
        last = rings[-1] if rings else prev
        # b looks towards the coming tube: its corners run the other way round; take the turn with the least twist
        back = fb[::-1]
        q = self.P[last] - self.P[last].mean(0)
        w = self.P[back] - self.P[back].mean(0)
        k = min(range(n), key=lambda s: np.linalg.norm(q - np.roll(w, -s, 0)))
        rings.append(back[k:] + back[:k])
        for r in rings:
            self.F += [[prev[i], prev[(i + 1) % n], r[(i + 1) % n], r[i]] for i in range(n)]
            prev = r
        self._drop([a, b])
        return list(range(first - 2, len(self.F)))

    def _drop(self, faces):
        gone = set(faces)
        self.F = [f for i, f in enumerate(self.F) if i not in gone]

    def delete(self, faces):
        """Remove faces (the cage is open there: only for surface())."""
        self._drop([faces] if isinstance(faces, int) else faces)
        return self

    def loop(self, near, along, t=0.5):
        """A new ring of points through all quads it crosses: near = a point at the edge it starts from, along = the direction
        of that edge ("+z" or a vector). t = where on the edge. Two rings close together make a tight bend."""
        d = np.asarray(DIRS.get(along, along) if isinstance(along, str) else along, float)
        d /= np.linalg.norm(d)
        E = {}
        for i, f in enumerate(self.F):
            for a, b in zip(f, f[1:] + f[:1]):
                E.setdefault(tuple(sorted((a, b))), []).append(i)
        par = [e for e in E if abs(_unit(self.P[e[1]] - self.P[e[0]]) @ d) > 0.7]
        if not par:
            raise CageError(f"no cage edge runs along {along}")
        a, b = min(par, key=lambda e: np.linalg.norm(self.P[list(e)].mean(0) - np.asarray(near, float)))
        if (self.P[b] - self.P[a]) @ d < 0:
            a, b = b, a
        new, todo, cut = {}, [(a, b)], {}
        while todo:
            a, b = todo.pop()
            if (a, b) in new or (b, a) in new:
                continue
            new[(a, b)] = len(self.P)
            self.P = np.vstack([self.P, self.P[a] + t * (self.P[b] - self.P[a])])
            for i in E[tuple(sorted((a, b)))]:
                f = self.F[i]
                if len(f) != 4:
                    raise CageError("a loop runs only through four-sided faces")
                k = next(k for k in range(4) if {f[k], f[(k + 1) % 4]} == {a, b})
                cut.setdefault(i, k)
                far = (f[(k + 3) % 4], f[(k + 2) % 4])
                todo.append(far if f[k] == a else far[::-1])
        mid = {**new, **{(b, a): v for (a, b), v in new.items()}}
        for i, k in cut.items():
            p, q, r, s = (self.F[i][(k + j) % 4] for j in range(4))
            m, o = mid[(p, q)], mid[(r, s)]
            self.F[i] = [p, m, o, s]
            self.F.append([m, q, r, o])
        for (a, b), m in new.items():
            v = self.creases.pop(tuple(sorted((a, b))), None)
            if v:
                self.creases[tuple(sorted((a, m)))] = self.creases[tuple(sorted((m, b)))] = v
        return sorted(new.values())

    def edges(self, where=None):
        """Edges as point pairs: all, or those whose both ends satisfy where(x, y, z)."""
        E = {tuple(sorted((a, b))) for f in self.F for a, b in zip(f, f[1:] + f[:1])}
        return sorted(e for e in E if where is None or all(where(*self.P[i]) for i in e))

    def ring(self, at, axis="z", tol=0.01):
        """The outer loop of edges at one height (z = at): the rim of a lid, the foot of a base - for crease()."""
        k = "xyz".index(axis)
        lv = {e for e in self.edges() if all(abs(self.P[i][k] - at) <= tol for i in e)}
        if not lv:
            raise CageError(f"no edges at {axis} = {at}: there are points at {sorted(set(self.P[:, k].round(2).tolist()))[:12]}")
        out = []
        for e in lv:     # an outer edge has a face beside it that leaves the level; an inner one of a flat cap has none
            near = [f for f in self.F if e[0] in f and e[1] in f]
            if any(any(abs(self.P[i][k] - at) > tol for i in f) for f in near):
                out.append(e)
        return sorted(out)

    def crease(self, edges, sharp=SHARP):
        """Keep edges crisp: sharp = SHARP for a real edge, 1..4 for a soft one that tightens with the number, 0 removes it.
        edges: pairs, a face number (its outline) or a function of x, y, z for both ends."""
        if callable(edges):
            edges = self.edges(edges)
        elif isinstance(edges, int):
            f = self.F[edges]
            edges = list(zip(f, f[1:] + f[:1]))
        for a, b in edges:
            k = tuple(sorted((int(a), int(b))))
            self.creases.pop(k, None)
            if sharp > 0:
                self.creases[k] = float(sharp)
        return self

    def mirror(self, axis="x", tol=1e-6):
        """The cage plus its mirror image in the plane axis = 0; points on the plane are shared, faces in it disappear."""
        k = "xyz".index(axis)
        on = np.abs(self.P[:, k]) <= tol
        self.F = [f for f in self.F if not all(on[v] for v in f)]
        Q = self.P * np.where(np.arange(3) == k, -1.0, 1.0)
        n = len(self.P)
        to = {i: (i if on[i] else n + i) for i in range(n)}
        self.P = np.vstack([self.P, Q])
        self.F += [[to[v] for v in reversed(f)] for f in self.F]
        self.creases.update({tuple(sorted((to[a], to[b]))): v for (a, b), v in list(self.creases.items())})
        return self.clean()

    def clean(self):
        """Forget points no face uses (numbers change)."""
        used = sorted({v for f in self.F for v in f})
        to = {v: i for i, v in enumerate(used)}
        self.P = self.P[used]
        self.F = [[to[v] for v in f] for f in self.F]
        self.creases = {tuple(sorted((to[a], to[b]))): v for (a, b), v in self.creases.items() if a in to and b in to}
        return self

    # ---- results
    def _start(self, P=None):
        """The first mesh of quads. A cage with other faces is divided once by the general rule."""
        P = self.P if P is None else P
        if all(len(f) == 4 for f in self.F):
            return _Mesh(P, [np.array([[f[0], f[3]], [f[1], f[2]]]) for f in self.F], self.creases)
        n = len(self.P)
        E, fc = {}, []
        for i, f in enumerate(self.F):
            for a, b in zip(f, f[1:] + f[:1]):
                E.setdefault(tuple(sorted((a, b))), []).append(i)
        if max(len(v) for v in E.values()) > 2:
            raise CageError("cage: more than two faces meet at an edge")
        num = {e: n + len(self.F) + j for j, e in enumerate(E)}
        C = np.array([P[f].mean(0) for f in self.F])
        s = {e: SHARP if len(v) == 1 else self.creases.get(e, 0.0) for e, v in E.items()}
        EP = np.array([(P[e[0]] + P[e[1]]) / 2 if s[e] > 0 else (P[e[0]] + P[e[1]] + C[v[0]] + C[v[1]]) / 4 for e, v in E.items()])
        VP = P.copy()
        at = [[] for _ in range(n)]
        ft = [[] for _ in range(n)]
        for e in E:
            at[e[0]].append(e)
            at[e[1]].append(e)
        for i, f in enumerate(self.F):
            for v in f:
                ft[v].append(i)
        for v in range(n):
            hard = [e for e in at[v] if s[e] > 0]
            k = len(at[v])
            if k == 0 or len(hard) > 2 or (len(ft[v]) == 1 and len(hard) == 2):
                continue
            if len(hard) == 2:
                VP[v] = (6 * P[v] + sum(P[e[0]] + P[e[1]] - P[v] for e in hard)) / 8
            else:
                R = sum((P[e[0]] + P[e[1]]) / 2 for e in at[v]) / k
                VP[v] = (C[ft[v]].mean(0) + 2 * R + (k - 3) * P[v]) / k
        G = []
        for i, f in enumerate(self.F):
            for j, v in enumerate(f):
                e1, e0 = num[tuple(sorted((v, f[(j + 1) % len(f)])))], num[tuple(sorted((f[j - 1], v)))]
                G.append(np.array([[v, e0], [e1, n + i]]))
        sharp = {}
        for e, v in s.items():
            if v > 1 and len(E[e]) == 2:
                for p in e:
                    sharp[(p, num[e])] = SHARP if v >= SHARP / 2 else v - 1
        return _Mesh(np.vstack([VP, C, EP]), G, sharp)

    def tune(self, name, loc=None):
        """Let a person pull the points of this cage in the viewer (Shape tab). Their moves are kept beside the script in
        <script>.cage.json and applied here, so call it when the cage is finished and before solid() / shell():
            c.tune("BODY"); body = c.solid()
        name = the part it becomes (hidden while its shape is pulled); loc = its cq.Location in the assembly, if any. The moves follow
        a changed cage: by number while its faces stay the same, else to the nearest point; lost ones are reported."""
        import json
        import sys

        from . import fsutil
        script = getattr(sys.modules.get("__main__"), "__file__", None)
        if not script:
            return self
        path = os.path.splitext(os.path.abspath(script))[0] + CAGE_FILE
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        old, base = data.get(name) or {}, self.P.copy()
        same, moves, lost = old.get("faces") == self.F, [], 0
        for m in old.get("moves", []):
            i = m["i"] if same else int(np.argmin(np.linalg.norm(base - m["at"], axis=1)))
            reach = np.inf if same else 0.5 * min((np.linalg.norm(base[a] - base[b]) for f in self.F for a, b in zip(f, f[1:] + f[:1]) if i in (a, b)), default=0)
            if not 0 <= i < len(base) or np.linalg.norm(base[i] - m["at"]) > reach or any(x["i"] == i for x in moves):
                lost += 1
                continue
            self.P[i] = base[i] + m["d"]
            moves.append({"i": i, "at": base[i].round(4).tolist(), "d": m["d"]})
        if lost:
            print(f"[CAD4Ai] cage {name}: {lost} of {len(old['moves'])} hand-pulled points have no place in the changed cage and were left out")
        new = {"points": base.round(4).tolist(), "faces": self.F, "creases": [[*e, v] for e, v in sorted(self.creases.items())], "moves": moves}
        if loc is not None:
            t = loc.wrapped.Transformation()
            new["loc"] = [round(t.Value(r, c), 9) for r in (1, 2, 3) for c in (1, 2, 3, 4)]
        if new != old:
            fsutil.atomic_write(path, json.dumps({**data, name: new}, ensure_ascii=False))
        return self

    def _matrix(self, levels):
        """Limit points of the refined mesh as a matrix times the cage points (subdivision is linear)."""
        m = self._start(np.eye(len(self.P)))
        for _ in range(levels):
            m = m.refine()
        return m.limit(), m

    def through(self):
        """Move the cage so that the smooth surface passes through its present points."""
        A, _ = self._matrix(0)
        A = A[:len(self.P)]
        X = np.linalg.lstsq(A, self.P, rcond=1e-6)[0]
        self.P = X
        return self

    def sample(self, levels=3):
        """(points on the smooth surface, quads between them, offset direction per point, mesh)."""
        m = self._start()
        for _ in range(levels):
            m = m.refine()
        L, Q = m.limit(), m.quads()
        return L, Q, _offsets(L, Q), m

    def size(self):
        """Box of the smooth surface: (sizes, low corner, high corner) - the cage is always bigger."""
        L = self.sample(2)[0]
        return np.ptp(L, 0), L.min(0), L.max(0)

    def _build(self, levels, offset=0.0, texture=None, closed=True):
        L, Q, N, m = self.sample(levels)
        if not np.isfinite(L).all() or np.ptp(L, 0).max() < 1e-6 or (closed and np.ptp(L, 0).min() < 1e-6):
            raise CageError(f"the cage is flat or has broken points (size {np.ptp(L, 0).round(3).tolist()})")
        if offset or texture:
            t = np.full(len(L), float(offset))
            if texture:
                t = t + np.array([texture(p, n) for p, n in zip(L, N)])
            X = L + t[:, None] * N
            if offset:
                _unfolded(L, X, Q, offset)
            L = X
        _, _, _, _, f1, _, _ = m.topology()
        if closed and (f1 < 0).any():
            raise CageError("the cage is open: close it, or use surface()")
        H, k = _merged(self._start(), m)
        m.H = H
        return _sew([_face(L[h], k) for h in H], closed), L, Q, m

    def solid(self, levels=3, through=False, texture=None):
        """The smooth body. through=True: the surface passes through the cage points. texture = fn(point, normal) -> height
        [mm] added outwards (ribs, dimples; needs levels=4 or 5 for fine ones)."""
        c = self.copy().through() if through else self
        s, L, Q, m = c._build(levels, texture=texture)
        return Body(s, round(_kink(L, m), 2), len(m.H), points=L)

    def surface(self, levels=3, through=False):
        """An open cage as a surface (to thicken, or to cut a body with: form.cut_by_surface)."""
        c = self.copy().through() if through else self
        s, L, _, m = c._build(levels, closed=False)
        return Body(s, round(_kink(L, m), 2), len(m.H), points=L)

    def shell(self, wall, core=None, open_z=None, levels=3, through=False):
        """Hollow with an even wall: the body minus the same surface moved inwards. core = the cage of the hollow (the body before
        its handles were added, so they stay solid); open_z = cut the top off at this height, else closed."""
        import cadquery as cq
        c = self.copy().through() if through else self
        k = c if core is None else (core.copy().through() if through else core)
        out, L, Q, m = c._build(levels)
        inn, Li, _, _ = k._build(levels, offset=-abs(wall))
        d = _distance(Li, L, Q)
        s = _with_void(out, inn) if d.min() > 0.3 * abs(wall) else out.cut(inn)
        if open_z is not None:
            lo, hi = L.min(0) - 10, L.max(0) + 10
            box = cq.Solid.makeBox(hi[0] - lo[0], hi[1] - lo[1], max(hi[2] - open_z, 1), cq.Vector(lo[0], lo[1], open_z))
            s = s.cut(box)
            low = Li[:, 2] < open_z - 2 * abs(wall)
            d = d[low] if low.any() else d
        return Body(s, round(_kink(L, m), 2), len(s.Faces()), (round(float(d.min()), 3), round(float(np.median(d)), 3)), L)

    def layer(self, faces, depth, texture=None, levels=4, fade=4.0, core=None):
        """Two bodies that fit without a gap and without a boolean: (body with a pocket, the layer that fills it) - a soft grip, a
        coloured panel, a display window. faces = cage faces of the layer; depth [mm]; texture = fn(point, normal) -> height on
        the layer, fading out over `fade` mm towards its border."""
        fs = set([faces] if isinstance(faces, int) else faces)
        if not all(len(f) == 4 for f in self.F):
            raise CageError("a layer needs a cage of four-sided faces")
        if not fs or len(fs) == len(self.F):
            raise CageError("a layer covers some faces of the cage, not none and not all")
        L, Q, N, m = self.sample(levels)
        m0 = self._start()
        side = {}
        for i, f in enumerate(self.F):
            for a, b in zip(f, f[1:] + f[:1]):
                side.setdefault((min(a, b), max(a, b)), []).append(i in fs)
        rim = [e for e, v in side.items() if len(v) == 2 and v[0] != v[1]]
        G, k = _merged(m0, m, rim)
        corner = {}                                  # which block lies in the layer: by the points of its first patch
        for i, g in enumerate(m.G):
            corner[int(np.asarray(g)[k // 2, k // 2])] = i in fs
        soft = [corner[int(h[k // 2, k // 2])] for h in G]
        low = L - abs(depth) * N
        _unfolded(L, low, Q, depth)
        top = L
        lines = []                                   # the refined points along every rim edge
        for g in m.G:
            g = np.asarray(g)
            for row in (g[0], g[-1], g[:, 0], g[:, -1]):
                e = (int(min(row[0], row[-1])), int(max(row[0], row[-1])))
                if e in side and side[e][0] != side[e][1] and not any(x[0] == e for x in lines):
                    lines.append((e, row))
        if texture:
            from scipy.spatial import cKDTree
            d = cKDTree(np.vstack([L[r] for _, r in lines])).query(L)[0]
            w = np.clip(d / fade, 0, 1) if fade > 0 else (d > 1e-9).astype(float)
            used = np.zeros(len(L), bool)
            for h, s in zip(G, soft):
                used[h.reshape(-1)] |= s
            h = np.zeros(len(L))
            for i in np.nonzero(used & (w > 0))[0]:
                h[i] = texture(L[i], N[i])
            top = L + (h * w * w * (3 - 2 * w))[:, None] * N
        u = np.linspace(0, 1, k + 1)[None, :, None]
        walls = [_face(L[r][:, None] * (1 - u) + low[r][:, None] * u, k) for _, r in lines]
        body = _sew([_face((low if s else L)[h], k) for h, s in zip(G, soft)] + walls, True)
        lay = _sew([_face(top[h], k) for h, s in zip(G, soft) if s] + [_face(low[h], k) for h, s in zip(G, soft) if s] + walls, True)
        if core is not None:                         # a hollow body: its cavity from the cage of the hollow and a wall
            cage, wall = core
            body = _with_void(body, cage._build(levels, offset=-abs(wall))[0])
        kink = round(_kink(L, m), 2)
        return Body(body, kink, len(G), points=L), Body(lay, kink, sum(soft), points=top)

    def fit(self, target, times=12, levels=2, stiff=0.02, hold=()):
        """Pull the cage until its smooth surface lies on `target`: an STL / OBJ path, a trimesh or a CadQuery shape (a scan, a
        sculpted or generated mesh). The net of the cage stays; it must roughly surround the target with the same holes.
        stiff = resistance against a crooked cage; hold = points that stay. Sets .fit_error (surface to target) and .fit_missed
        (target to surface: details that were lost show only here), each (mean, 95 %, max) in mm."""
        from scipy.spatial import cKDTree
        T, TN = _target(target)
        A, m = self._matrix(levels)
        Q = m.quads()
        nb = np.zeros((len(self.P), len(self.P)))
        for f in self.F:
            for a, b in zip(f, f[1:] + f[:1]):
                nb[a, b] = nb[b, a] = 1
        lap = np.eye(len(self.P)) - nb / np.maximum(nb.sum(1, keepdims=True), 1)
        tree = cKDTree(T)
        from scipy.sparse import bmat, csr_matrix
        from scipy.sparse.linalg import splu
        S = csr_matrix(np.where(np.abs(A) > 1e-12, A, 0))
        some = np.random.default_rng(0).permutation(len(T))[:12000]
        gap = float(np.median(cKDTree(A @ self.P).query(A @ self.P, k=2)[0][:, 1]))      # spacing of our own samples
        free = np.array([i for i in range(len(self.P)) if i not in set(self._pts(hold))])
        for step in range(times):
            L = A @ self.P
            N = _offsets(L, Q)
            d, j = tree.query(L, k=8)
            # the nearest target point that looks the same way (not the far side of a thin wall)
            same = np.einsum("nki,ni->nk", TN[j], N) > 0.2
            pick = np.where(same.any(1), same.argmax(1), 0)
            q = T[j[np.arange(len(L)), pick]]
            n = TN[j[np.arange(len(L)), pick]]
            soft = 0.3 * (1 - step / times) + 0.03     # first towards the point, later only onto the plane
            row = np.arange(len(L))
            if step >= times // 4:      # and back: parts of the target the surface has not reached pull its nearest points
                e, i = cKDTree(L).query(T[some], k=6)
                same = np.einsum("nki,ni->nk", N[i], TN[some]) > 0
                c = np.where(same.any(1), same.argmax(1), 0)
                far = e[np.arange(len(e)), c] > 0.5 * gap
                far = np.nonzero(far)[0]
                row = np.concatenate([row, i[far, c[far]]])
                q, n = np.vstack([q, T[some][far]]), np.vstack([n, TN[some][far]])
            # normal equations over the free points, coordinates coupled by the plane term
            W = np.einsum("ni,nj->nij", n, n) + soft * np.eye(3)
            B = S[row][:, free]
            H = [[None] * 3 for _ in range(3)]
            for i in range(3):
                for j in range(i, 3):
                    h = B.T @ B.multiply(W[:, i, j][:, None]).tocsr()
                    H[i][j] = h
                    H[j][i] = h.T
            r = np.einsum("nij,nj->ni", W, q - L[row])
            g = (B.T @ r).reshape(-1)
            LL = lap[:, free].T @ lap[:, free] * (stiff * len(L) / len(self.P))
            for i in range(3):
                H[i][i] = H[i][i] + csr_matrix(LL + 1e-6 * np.eye(len(free)))
            x = splu(bmat(H, format="csc"), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0, options={"SymmetricMode": True}).solve(
                g.reshape(-1, 3).T.reshape(-1)).reshape(3, -1).T
            self.P[free] += x
        L = A @ self.P
        L, Q, _, _ = self.sample(3)
        j = tree.query(L)[1]
        e = np.abs(np.einsum("ij,ij->i", L - T[j], TN[j]))
        back = _distance(T[some], L, Q)                 # what the target has and the surface lacks
        self.fit_error = tuple(round(float(v), 3) for v in (e.mean(), np.percentile(e, 95), e.max()))
        self.fit_missed = tuple(round(float(v), 3) for v in (back.mean(), np.percentile(back, 95), back.max()))
        return self

    # ---- files
    def save(self, path):
        """JSON (points, faces, creases) or OBJ (opens in Blender: add a Subdivision modifier to see the same shape)."""
        if path.lower().endswith(".obj"):
            with open(path, "w", encoding="utf-8") as f:
                f.write("".join(f"v {p[0]:.6g} {p[1]:.6g} {p[2]:.6g}\n" for p in self.P))
                f.write("".join("f " + " ".join(str(v + 1) for v in q) + "\n" for q in self.F))
            return path
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"points": self.P.round(6).tolist(), "faces": self.F,
                       "creases": [[a, b, v] for (a, b), v in self.creases.items()]}, f)
        return path


def load(path, scale=1.0):
    """A cage from JSON (Cage.save, blender_export) or from an OBJ with quads (the mesh BEFORE its Subdivision modifier)."""
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return Cage(np.asarray(d["points"], float) * scale, d["faces"], {(a, b): v for a, b, v in d.get("creases", [])})
    P, F = [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            w = ln.split()
            if w and w[0] == "v":
                P.append([float(x) for x in w[1:4]])
            elif w and w[0] == "f":
                F.append([int(x.split("/")[0]) for x in w[1:]])
    F = [[v - 1 if v > 0 else len(P) + v for v in f] for f in F]
    if len(F) > 5000:
        raise CageError(f"{len(F)} faces: this is a fine mesh, not a cage. Fit a cage to it: S.box(...).fit(path)")
    return Cage(np.asarray(P) * scale, F).clean()


# ---------------------------------------------------------------- starting cages

def blocks(cells, X, Y, Z):
    """The skin of blocks {(i, j, k), ...} on a grid with the coordinates X, Y, Z: the quickest way to a branched body. Blocks must
    meet in whole faces."""
    C = set(cells)
    V, P, F = {}, [], []

    def v(c):
        if c not in V:
            V[c] = len(P)
            P.append((X[c[0]], Y[c[1]], Z[c[2]]))
        return V[c]
    sides = {(1, 0, 0): [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)], (-1, 0, 0): [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)],
             (0, 1, 0): [(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)], (0, -1, 0): [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)],
             (0, 0, 1): [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)], (0, 0, -1): [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)]}
    for i, j, k in sorted(C):
        for d, f in sides.items():
            if (i + d[0], j + d[1], k + d[2]) not in C:
                F.append([v((i + a, j + b, k + c)) for a, b, c in f])
    return Cage(P, F)


def box(size, div=(1, 1, 1), at=(0, 0, 0)):
    """A box cage divided into div blocks, its middle at `at`."""
    g = [np.linspace(-s / 2, s / 2, n + 1) + c for s, n, c in zip(size, div, at)]
    return blocks({(i, j, k) for i in range(div[0]) for j in range(div[1]) for k in range(div[2])}, *g)


def tube(rings, n=8, closed_ends=True):
    """A cage along a spine: rings = [((x, y, z), radius or (ra, rb)), ...]; n corners round it (a multiple of 4 gets a cap of
    quads). The section stands square to the spine and is carried along it without twist."""
    C = [np.asarray(r[0], float) for r in rings]
    R = [np.asarray(r[1] if np.ndim(r[1]) else (r[1], r[1]), float) for r in rings]
    step = [C[i + 1] - C[i] for i in range(len(C) - 1)]
    far = [d for d in step if np.linalg.norm(d) > 1e-9]
    if not far:
        raise CageError("tube: all rings are at the same place")
    # a ring at the place of its neighbour (a flat end, a step) takes the direction of the next real piece
    for i in range(len(step)):
        if np.linalg.norm(step[i]) <= 1e-9:
            step[i] = next((d for d in step[i + 1:] + step[:i][::-1] if np.linalg.norm(d) > 1e-9), far[0])
    t0 = _unit(step[0])
    u = _unit(np.cross(t0, (0, 0, 1)) if abs(t0[2]) < 0.9 else np.cross((0, 1, 0), t0))
    P, F, prev = [], [], t0
    for i, (c, r) in enumerate(zip(C, R)):
        t = t0 if i == 0 else _unit(_unit(step[i - 1]) + _unit(step[min(i, len(step) - 1)]))
        ax = np.cross(prev, t)
        if np.linalg.norm(ax) > 1e-9:
            u = u @ _rot(ax, math.degrees(math.acos(np.clip(prev @ t, -1, 1)))).T
        u, prev = _unit(u - (u @ t) * t), t
        w = np.cross(t, u)
        P += [c + r[0] * math.cos(a) * u + r[1] * math.sin(a) * w for a in (2 * math.pi * (k + .5) / n for k in range(n))]
        if i:
            b = n * (i - 1)
            F += [[b + k, b + (k + 1) % n, b + n + (k + 1) % n, b + n + k] for k in range(n)]
    if closed_ends:
        for ring, flip in ((list(range(n)), True), (list(range(len(P) - n, len(P))), False)):
            F += _cap(P, ring, flip)
    return Cage(P, F)


def _cap(P, ring, flip):
    """Close a ring with quads: 4 corners = one face; more = a ring of quads round a smaller square-ish middle."""
    n = len(ring)
    if n == 4:
        return [ring[::-1] if flip else ring]
    c = np.mean([P[i] for i in ring], 0)
    if n % 4:
        P.append(c)
        m = len(P) - 1
        f = [[ring[i], ring[(i + 1) % n], m] for i in range(n)]
    elif n == 8:      # a middle point and four quads
        P.append(c)
        m = len(P) - 1
        f = [[ring[i], ring[i + 1], ring[(i + 2) % n], m] for i in range(0, n, 2)]
    else:             # an inner ring at half size, then again
        inner = []
        for i in ring:
            P.append(c + (P[i] - c) * 0.5)
            inner.append(len(P) - 1)
        f = [[ring[i], ring[(i + 1) % n], inner[(i + 1) % n], inner[i]] for i in range(n)]
        P.append(c)
        m = len(P) - 1
        f += [[inner[i], inner[i + 1], inner[(i + 2) % n], m] for i in range(0, n, 2)]
    return [q[::-1] for q in f] if flip else f


def revolve(profile, n=8, axis="z"):
    """A turned cage: profile = [(radius, height), ...] from the bottom up; n corners round it."""
    c = tube([((0, 0, h), max(r, 1e-3)) for r, h in profile], n)
    if axis != "z":
        k = {"x": [2, 0, 1], "y": [1, 2, 0]}[axis]
        c.P = c.P[:, k]
    return c


# ---------------------------------------------------------------- a net of struts as one body

ROUND = 0.657     # radius of the smooth strut / corner distance of its square cage section


def _clear(node, dirs, a):
    """Radius of the ball round a node on which the square openings of its struts sit without touching each other."""
    lo = 1.25 * max(a)
    pairs = [(i, j, math.acos(np.clip(dirs[i] @ dirs[j], -1, 1))) for i in range(len(a)) for j in range(i)]
    tight = min(p[2] for p in pairs)
    if tight < math.radians(20):
        raise CageError(f"skin: two struts leave node {node} only {math.degrees(tight):.0f} deg apart; join them in a node further out")
    fits = lambda R: all(math.asin(a[i] / R) + math.asin(a[j] / R) <= 0.9 * t for i, j, t in pairs)  # noqa: E731
    hi = lo
    while not fits(hi):
        hi *= 1.1
    return hi


def _knot(c, dirs, rings, R, P):
    """The faces of a branching node: the hull of the strut openings on a ball, without the openings themselves."""
    from scipy.spatial import ConvexHull
    pts, idx = [P[i] for r in rings for i in r], [i for r in rings for i in r]
    seen = [d for d in dirs]
    s = _ball(200)
    while True:       # an empty side (the corner of a frame) gets points of its own, else the hull cuts through the node
        gap = (s @ np.array(seen).T).max(axis=1)
        k = int(np.argmin(gap))
        if gap[k] > math.cos(math.radians(72)):
            break
        seen.append(s[k])
        P.append(c + R * s[k])
        pts.append(P[-1])
        idx.append(len(P) - 1)
    X = (np.array(pts) - c) / R
    h = ConvexHull(X)
    planes = {}
    for t, e in zip(h.simplices, h.equations):
        key = next((k for k in planes if np.abs(np.array(k) - e).max() < 1e-5), tuple(e))
        planes.setdefault(key, set()).update(t.tolist())
    openings, out = [set(range(4 * i, 4 * i + 4)) for i in range(len(rings))], []
    for e, v in planes.items():
        if v in openings:
            continue
        v, n = list(v), np.array(e[:3])
        m = X[v].mean(0)
        u = _unit(X[v[0]] - m)
        w = np.cross(n, u)
        out.append([idx[i] for i in sorted(v, key=lambda i: math.atan2((X[i] - m) @ w, (X[i] - m) @ u))])
    return out


def _ball(n):
    i = np.arange(n) + 0.5
    z, a = 1 - 2 * i / n, math.pi * (1 + 5 ** 0.5) * i
    return np.c_[np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z]


def skin(nodes, struts, r, ends="round"):
    """One smooth body round a net of struts, every joint melted: lattices, branched brackets, trees, frames, handles.
    nodes = {name: (x, y, z)} or a list, struts = [(a, b), ...] by name or number, r = radius [mm]: a number, or
    {node: r} (missing ones take the smallest). ends of free struts: "round", or "flat" (a plane through the node: to stand on a part
    or to be cut). Struts at a node need 20 deg between them and room for the joint: too short ones are named."""
    if not isinstance(nodes, dict):
        nodes = dict(enumerate(nodes))
    X = {k: np.asarray(p, float) for k, p in nodes.items()}
    rad = {k: float(r[k] if k in r else min(r.values())) for k in X} if isinstance(r, dict) else dict.fromkeys(X, float(r))
    S, at = [], {k: [] for k in X}
    for a, b in dict.fromkeys(tuple(s) if repr(s[0]) <= repr(s[1]) else (s[1], s[0]) for s in struts):
        if a not in X or b not in X or a == b:
            raise CageError(f"skin: strut {a}-{b} has no two nodes")
        if np.linalg.norm(X[b] - X[a]) < 1e-6:
            raise CageError(f"skin: strut {a}-{b} has no length")
        at[a].append(len(S))
        at[b].append(len(S))
        S.append((a, b))
    if not S:
        raise CageError("skin: no struts")
    along = lambda s, k: _unit(X[S[s][1] if S[s][0] == k else S[s][0]] - X[k])  # noqa: E731
    other = lambda s, k: S[s][1] if S[s][0] == k else S[s][0]  # noqa: E731
    size = {k: v / ROUND for k, v in rad.items()}
    root = lambda s, k: min(rad[k], (rad[k] + rad[other(s, k)]) / 2) / ROUND  # noqa: E731 - a thin branch leaves a thick trunk thinner
    out = lambda s, k: math.sqrt(ball[k] ** 2 - root(s, k) ** 2)  # noqa: E731 - how far from the node its opening sits
    P, F, ring, frame = [], [], {}, {}
    square = lambda c, t, u, a: [c + a * (math.cos(q) * u + math.sin(q) * np.cross(t, u)) for q in (math.pi / 4 + math.pi / 2 * i for i in range(4))]  # noqa: E731

    def put(pts):
        P.extend(pts)
        return list(range(len(P) - 4, len(P)))

    def side(t):      # a section that lies with the axes: neighbours of a regular lattice meet corner to corner
        k = int(np.argmin(np.abs(t).round(6)))
        e = np.eye(3)[k]
        return _unit(e - (e @ t) * t)

    # the section turns along a chain as little as possible; frame[(strut, node it starts from)] = (direction, side)
    chains, done = [], set()
    starts = [(s, k) for k in X if at[k] and len(at[k]) != 2 for s in at[k]] + [(s, S[s][0]) for s in range(len(S))]
    for s, k in starts:
        if s in done:
            continue
        chain, u, first = [], None, k
        while s not in done:
            done.add(s)
            t = along(s, k)
            if u is None:
                u = side(t)
            else:
                ax = np.cross(chain[-1][2], t)
                if np.linalg.norm(ax) > 1e-9:
                    u = u @ _rot(ax, math.degrees(math.acos(np.clip(chain[-1][2] @ t, -1, 1)))).T
                u = _unit(u - (u @ t) * t)
            to = S[s][1] if S[s][0] == k else S[s][0]
            chain.append((s, k, t, u, to))
            k = to
            if len(at[k]) != 2:
                break
            s = at[k][0] if at[k][1] == s else at[k][1]
        chains.append((chain, first == k and len(at[k]) == 2))
    # openings at the branching nodes
    ball = {}
    for k in X:
        if len(at[k]) > 2:
            ball[k] = _clear(k, [along(s, k) for s in at[k]], [root(s, k) for s in at[k]])
    for s, (a, b) in enumerate(S):
        need = sum(out(s, k) if k in ball else 0.3 * size[k] for k in (a, b))
        if need > 0.97 * np.linalg.norm(X[a] - X[b]):
            raise CageError(f"skin: strut {a}-{b} is {np.linalg.norm(X[a] - X[b]):.1f} mm long, its joints need {need:.1f}: thinner "
                            f"(r {rad[a]:g}) or further apart")
    for chain, loop in chains:
        rows = []
        for i, (s, k, t, u, to) in enumerate(chain):
            if k in ball:
                rows.append(put(square(X[k] + t * out(s, k), t, u, root(s, k))))
                ring[(s, k)] = rows[-1]
            elif len(at[k]) == 1:
                rows.append(put(square(X[k], t, u, size[k])))
                F += _tip(P, rows[-1], X[k], -t, u, size[k], ends, frame)
            elif i or loop:
                before = chain[i - 1][2]     # also for the first one of a closed loop: the plane between its two struts
                m = _unit(before + t)
                v = u - (u @ m) * m
                rows.append(put(square(X[k], m, _unit(v), size[k])))
            s_, k_ = s, to
        if loop:
            q = np.array([P[i] for i in rows[0]]) - X[chain[0][1]]
            t0, u1 = chain[0][2], chain[-1][3]
            ax = np.cross(chain[-1][2], t0)
            if np.linalg.norm(ax) > 1e-9:
                u1 = u1 @ _rot(ax, math.degrees(math.acos(np.clip(chain[-1][2] @ t0, -1, 1)))).T
            v = _unit(u1 + np.cross(t0, u1))
            j = int(np.argmax(q @ v))
            rows.append(rows[0][j:] + rows[0][:j])
        elif k_ in ball:
            rows.append(put(square(X[k_] - t * out(s_, k_), t, u, root(s_, k_))))
            ring[(s_, k_)] = rows[-1]
        else:
            rows.append(put(square(X[k_], t, u, size[k_])))
            F += _tip(P, rows[-1], X[k_], t, u, size[k_], ends, frame)
        for A, B in zip(rows, rows[1:]):
            F += [[A[i], A[(i + 1) % 4], B[(i + 1) % 4], B[i]] for i in range(4)]
    for k in ball:
        F += _knot(X[k], [along(s, k) for s in at[k]], [ring[(s, k)] for s in at[k]], ball[k], P)
    return Cage(np.array(P), F, frame)


def _tip(P, row, c, t, u, a, ends, creases):
    """The free end of a strut; t looks outwards. row = its last ring."""
    out = bool(np.cross(P[row[0]] - c, P[row[1]] - c) @ t > 0)
    if ends == "flat":
        creases.update({tuple(sorted((row[i], row[(i + 1) % 4]))): SHARP for i in range(4)})
        return [row if out else row[::-1]]
    top = []
    for i in row:
        P.append(c + (P[i] - c) * 0.72 + t * a * 0.62)
        top.append(len(P) - 1)
    f = [[row[i], row[(i + 1) % 4], top[(i + 1) % 4], top[i]] for i in range(4)] + [top]
    return f if out else [q[::-1] for q in f]


LATTICES = {     # nodes in the unit cell, struts as pairs of points (whole numbers beyond 0..1 = the next cell)
    "cubic": [((0, 0, 0), (1, 0, 0)), ((0, 0, 0), (0, 1, 0)), ((0, 0, 0), (0, 0, 1))],
    "bcc": [((.5, .5, .5), (x, y, z)) for x in (0, 1) for y in (0, 1) for z in (0, 1)],
    "diamond": [((x + .25, y + .25, z + .25), (x + i, y + j, z + k)) for x, y, z in ((0, 0, 0), (.5, .5, 0), (.5, 0, .5), (0, .5, .5))
                for i, j, k in ((0, 0, 0), (.5, .5, 0), (.5, 0, .5), (0, .5, .5))],
}


def lattice(low, high, cell, r, kind="bcc", inside=None, ends="round", frame=False):
    """A printable strut lattice in a box from `low` to `high`: light filling, a cushion, a filter, a ventilated wall. cell = size [mm] (a number
    or three; fitted to whole cells), kind: cubic | bcc | diamond (the struts of the last two stand 35 deg
    over the bed, short ones usually print without supports), r = strut radius, inside(x, y, z) = keep only nodes there. frame=True adds the edges of the box' cells on its outside."""
    low, high = np.asarray(low, float), np.asarray(high, float)
    n = np.maximum(1, np.round((high - low) / np.broadcast_to(np.asarray(cell, float), 3))).astype(int)
    c = (high - low) / n
    if kind not in LATTICES:
        raise CageError(f"lattice: kind {kind!r}, not one of {', '.join(LATTICES)}")
    pts, struts = {}, []

    def node(q):
        k = tuple(int(round(4 * x)) for x in q)
        pts.setdefault(k, low + np.array(k) / 4 * c)
        return k
    for i in np.ndindex(*(n + 1)):
        for a, b in LATTICES[kind]:
            a, b = np.array(a) + i, np.array(b) + i
            if (a <= n).all() and (b <= n).all():
                struts.append((node(a), node(b)))
        if frame and kind != "cubic":
            for ax in range(3):
                b = np.array(i) + np.eye(3, dtype=int)[ax]
                o = [d for d in range(3) if d != ax]
                if b[ax] <= n[ax] and any(i[d] in (0, n[d]) for d in o):
                    struts.append((node(i), node(b)))
    keep = {k for k, p in pts.items() if inside is None or inside(*p)}
    struts = [s for s in struts if s[0] in keep and s[1] in keep]
    used = {k for s in struts for k in s}
    if not used:
        raise CageError("lattice: no strut is left inside")
    return skin({k: pts[k] for k in used}, struts, r, ends)


# ---------------------------------------------------------------- small helpers

def _unit(v):
    return v / max(np.linalg.norm(v), 1e-30)


def _rot(axis, deg):
    """Rotation matrix about an axis ("x" or a vector)."""
    a = np.asarray(DIRS["+" + axis] if isinstance(axis, str) else axis, float)
    x, y, z = _unit(a)
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + s * K + (1 - c) * K @ K


def _kink(L, m):
    """Largest angle between the B-spline faces along their common borders (borders on a crease excepted) [deg]."""
    from scipy.interpolate import make_interp_spline
    _, code, _, _, _, s, _ = m.topology()
    n = len(m.P)
    hard = np.sort(code[s > 0])
    g = np.asarray(m.G)
    u = np.linspace(0, 1, g.shape[1])
    keys, normals = [], []
    for k in range(4):
        h = np.rot90(g, k, (1, 2))
        X = L[h]
        across = make_interp_spline(u, X, 3, axis=2)(0, 1)                # leaving the border v = 0
        along = make_interp_spline(u, X[:, :, 0], 3, axis=1)(u, 1)
        N = np.cross(along, across)[:, 1:-1]
        N /= np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-30)
        a, b = h[:, 0, 0], h[:, 1, 0]
        c = np.minimum(a, b).astype(np.int64) * n + np.maximum(a, b)
        soft = ~np.isin(c, hard)
        turn = h[:, 0, 0] > h[:, -1, 0]
        N[turn] = N[turn][:, ::-1]
        keys.append(h[soft, len(u) // 2, 0])          # the middle point of a border belongs to it alone
        normals.append(N[soft])
    key, N = np.concatenate(keys), np.concatenate(normals)
    if not len(key):
        return 0.0
    o = np.argsort(key, kind="stable")
    key, N = key[o], N[o]
    pair = np.nonzero(key[1:] == key[:-1])[0]
    if not len(pair):
        return 0.0
    c = np.abs(np.einsum("pij,pij->pi", N[pair], N[pair + 1])).min()
    return math.degrees(math.acos(float(np.clip(c, -1, 1))))


def _distance(X, L, Q, k=6):
    """Distance of points X from the quads (as two triangles each) nearest to them."""
    from scipy.spatial import cKDTree
    T = np.vstack([L[Q[:, [0, 1, 2]]], L[Q[:, [0, 2, 3]]]])
    j = cKDTree(T.mean(1)).query(X, k=min(k * 2, len(T)))[1]
    best = np.full(len(X), np.inf)
    for c in range(j.shape[1]):
        best = np.minimum(best, _tri_dist(X, T[j[:, c]]))
    return best


def _tri_dist(p, t):
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    n = np.cross(b - a, c - a)
    nn = np.maximum(np.einsum("ij,ij->i", n, n), 1e-30)
    inside = np.ones(len(p), bool)
    edge = np.full(len(p), np.inf)
    for u, v in ((a, b), (b, c), (c, a)):
        e = v - u
        inside &= np.einsum("ij,ij->i", np.cross(e, p - u), n) >= 0
        s = np.clip(np.einsum("ij,ij->i", p - u, e) / np.maximum(np.einsum("ij,ij->i", e, e), 1e-30), 0, 1)
        edge = np.minimum(edge, np.linalg.norm(p - u - s[:, None] * e, axis=1))
    return np.where(inside, np.abs(np.einsum("ij,ij->i", p - a, n)) / np.sqrt(nn), edge)


def _target(t, n=60000):
    """Even samples of a target surface with their normals."""
    import trimesh
    if hasattr(t, "val") and not hasattr(t, "Volume"):
        t = t.val()
    if hasattr(t, "tessellate"):
        v, f = t.tessellate(0.1, 0.2)
        t = trimesh.Trimesh([p.toTuple() for p in v], f)
    elif isinstance(t, str):
        t = trimesh.load(t, force="mesh")
    p, i = trimesh.sample.sample_surface_even(t, n, seed=1)
    return np.asarray(p), np.asarray(t.face_normals[i])


# ---------------------------------------------------------------- from a mesh, from Blender

def from_mesh(target, cells=8, fill=0.35, times=14, stiff=0.02):
    """A cage made by itself around a closed mesh (sculpted, scanned, generated) and fitted to it: blocks where the mesh is, their
    skin, then `fit`. cells = blocks along the longest side: more = closer, but more faces (8: a soft product, 14: a figure).
    Branches thinner than about half a block are lost: raise `cells`, or build that cage by hand and call fit."""
    from scipy.spatial import cKDTree
    T, TN = _target(target)
    lo, hi = T.min(0), T.max(0)
    h = (hi - lo).max() / cells
    n = np.maximum(np.round((hi - lo) / h).astype(int), 1)
    X = [np.linspace(lo[k], hi[k], n[k] + 1) for k in range(3)]
    r = 4                                       # r^3 probes per block; inside = behind the nearest surface samples
    g = [(lo[k] + (np.arange(n[k] * r) + .5) * (hi[k] - lo[k]) / (n[k] * r)) for k in range(3)]
    p = np.stack(np.meshgrid(*g, indexing="ij"), -1).reshape(-1, 3)
    d, j = cKDTree(T).query(p, k=5)
    inn = np.einsum("nki,nki->nk", p[:, None] - T[j], TN[j]).mean(1) < 0
    occ = inn.reshape(n[0], r, n[1], r, n[2], r).mean((1, 3, 5))
    B = _manifold(occ >= fill, occ)
    c = blocks({tuple(map(int, q)) for q in np.argwhere(B)}, *X)
    c.relax(times=2, k=0.4)
    return c.fit(target, times=times, stiff=stiff)


def _manifold(B, w):
    """Blocks that touch only along an edge or in a corner get a neighbour filled in; only the largest body stays."""
    from scipy.ndimage import label
    B = np.pad(B, 1)
    w = np.pad(w, 1)
    lab, k = label(B)
    if k > 1:
        B = lab == 1 + np.argmax(np.bincount(lab[B])[1:])
    if not B.any():
        raise CageError("the mesh is thinner than the blocks everywhere: raise cells")
    ok = _clean_corners()
    bit = 1 << np.arange(8).reshape(2, 2, 2)
    for _ in range(200):
        code = sum(bit[a, b, c] * B[a:B.shape[0] - 1 + a, b:B.shape[1] - 1 + b, c:B.shape[2] - 1 + c].astype(int)
                   for a in (0, 1) for b in (0, 1) for c in (0, 1))
        bad = np.argwhere(~ok[code])
        if not len(bad):
            return B[1:-1, 1:-1, 1:-1]
        for i, j, k in bad:
            c = B[i:i + 2, j:j + 2, k:k + 2]
            if ok[int((bit * c).sum())]:
                continue                                   # mended by a neighbour meanwhile
            e = np.where(c, -1, w[i:i + 2, j:j + 2, k:k + 2])
            q = np.unravel_index(e.argmax(), e.shape)
            B[i + q[0], j + q[1], k + q[2]] = True
    raise CageError("no clean cage at this number of blocks: try another `cells`")


def _clean_corners():
    """For the 256 ways to fill the 8 blocks round a grid point: do the full and the empty ones each hang together by whole faces?"""
    from scipy.ndimage import label
    out = np.zeros(256, bool)
    for v in range(256):
        c = ((v >> np.arange(8)) & 1).astype(bool).reshape(2, 2, 2)
        out[v] = label(c)[1] <= 1 and label(~c)[1] <= 1
    return out


BLENDER_EXPORT = r'''
import bpy, json, sys
out, name = sys.argv[sys.argv.index("--") + 1:][:2]
obs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name == name or name == "*")]
if not obs:
    print("NOOBJ", [o.name for o in bpy.data.objects if o.type == "MESH"]); sys.exit(0)
res = []
for o in obs:
    m = o.data
    a = m.attributes.get("crease_edge")
    cr = [d.value for d in a.data] if a else []
    # modifiers before the first Subdivision are part of the cage (Mirror, Solidify ...)
    sub = next((i for i, x in enumerate(o.modifiers) if x.type == "SUBSURF"), len(o.modifiers))
    if sub:
        for x in list(o.modifiers)[sub:]:
            x.show_viewport = False
        m = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        a = m.attributes.get("crease_edge")
        cr = [d.value for d in a.data] if a else []
    M = o.matrix_world
    res.append({"name": o.name, "points": [list(M @ v.co) for v in m.vertices], "faces": [list(p.vertices) for p in m.polygons],
                "creases": [[e.vertices[0], e.vertices[1], 1e9 if c >= 0.999 else 10 * c * c] for e, c in zip(m.edges, cr) if c > 0]})
json.dump({"unit": bpy.context.scene.unit_settings.scale_length, "objects": res}, open(out, "w"))
print("DONE", len(res))
'''


def _blender():
    import glob
    import os
    import shutil
    p = os.environ.get("BLENDER") or shutil.which("blender")
    c = sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender *\blender.exe"))
    p = p or (c[-1] if c else None)
    if not p:
        raise CageError("Blender was not found (set the environment variable BLENDER to its program file)")
    return p


def from_blend(path, name="*", scale=1000.0):
    """{object name: Cage} from a .blend: the meshes BEFORE their Subdivision modifier, with edge creases. scale: Blender works in
    metres, we in mm. A sculpted or remeshed object is no cage: export it as STL and use from_mesh."""
    import os
    import subprocess
    import tempfile
    d = tempfile.mkdtemp()
    s, o = os.path.join(d, "e.py"), os.path.join(d, "o.json")
    with open(s, "w", encoding="utf-8") as f:
        f.write(BLENDER_EXPORT)
    r = subprocess.run([_blender(), "-b", os.path.abspath(path), "--python", s, "--", o, name], capture_output=True, text=True,
                       errors="replace", timeout=300)
    if not os.path.exists(o):
        raise CageError("Blender gave no cage: " + " | ".join((r.stdout + r.stderr).strip().splitlines()[-4:])[:400])
    with open(o, encoding="utf-8") as f:
        data = json.load(f)
    k = scale * (data["unit"] or 1.0)
    return {x["name"]: Cage(np.asarray(x["points"]) * k, x["faces"], {(a, b): v for a, b, v in x["creases"]}) for x in data["objects"]}


# ---------------------------------------------------------------- from pictures

def _mask(img, px=220):
    """Silhouette of a picture: True = body. Transparent background, else whatever differs from the colour of the border. Cropped to
    the body, at most px high; row 0 = bottom."""
    from PIL import Image
    if isinstance(img, np.ndarray):
        m = img.astype(bool)
    else:
        im = Image.open(img) if isinstance(img, str) else img
        a = np.asarray(im.convert("RGBA")).astype(float)
        if a[..., 3].min() < 128:
            m = a[..., 3] >= 128
        else:
            rgb = a[..., :3]
            rim = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
            bg = np.median(rim, 0)
            noise = np.percentile(np.abs(rim - bg).max(1), 95)
            m = np.abs(rgb - bg).max(2) > max(40, 2.5 * noise)
    from scipy.ndimage import binary_closing, binary_opening, label, zoom
    m = binary_opening(binary_closing(np.pad(m, 4), iterations=2), iterations=1)
    lab, k = label(m)
    if not k:
        raise CageError("no silhouette in the picture: a dark body on a plain light background works best")
    m = lab == 1 + np.argmax(np.bincount(lab[m])[1:])
    r, c = np.nonzero(m.any(1))[0], np.nonzero(m.any(0))[0]
    m = m[r[0]:r[-1] + 1, c[0]:c[-1] + 1]
    s = px / max(m.shape)
    return zoom(m.astype(float), s, order=1)[::-1] > .5 if s < 1 else m[::-1]


def _local_radius(m):
    """(distance to the outline, radius of the largest circle inside the mask that covers the pixel), in pixels."""
    from scipy.ndimage import distance_transform_edt, maximum_filter
    d = distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]
    out = np.zeros(m.shape)
    yy, xx = np.nonzero((d == maximum_filter(d, 3)) & m)
    o = np.argsort(d[yy, xx])
    for y, x in zip(yy[o], xx[o]):                 # small circles first, larger ones paint over them
        r = d[y, x]
        k = int(math.ceil(r))
        a, b, c, e = max(0, y - k), min(m.shape[0], y + k + 1), max(0, x - k), min(m.shape[1], x + k + 1)
        g, q = np.ogrid[a:b, c:e]
        s = out[a:b, c:e]
        s[(g - y) ** 2 + (q - x) ** 2 <= r * r] = r
    return d, np.where(m, np.maximum(out, d), 0)


def _inflate(m):
    """Height of a cushion over a mask, 0 at its border, 1 at its highest: round like a balloon (a Poisson equation, its root)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve
    M = np.pad(m, 1)
    idx = -np.ones(M.shape, int)
    idx[M] = np.arange(M.sum())
    r, c = np.nonzero(M)
    I, J, V = [idx[r, c]], [idx[r, c]], [np.full(len(r), 4.0)]
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        k = idx[r + dr, c + dc]
        ok = k >= 0
        I.append(idx[r, c][ok])
        J.append(k[ok])
        V.append(np.full(ok.sum(), -1.0))
    A = coo_matrix((np.concatenate(V), (np.concatenate(I), np.concatenate(J)))).tocsc()
    h = np.zeros(M.shape)
    h[M] = np.sqrt(np.maximum(spsolve(A, np.ones(len(r))), 0))
    return (h / h.max())[1:-1, 1:-1]


def views_mesh(front, side=None, height=100.0, depth=None, n=2.3, px=150):
    """The body of one or two silhouettes as a mesh. front = seen along +Y (width X, height Z), side = seen from +X (depth Y to the
    right). With a side view every level is a superellipse (exponent n) as wide and as deep as the pictures say, thin branches (a
    handle) stay as deep as they are wide; without one the front is blown up like a balloon to `depth` (default: its thickness)."""
    import trimesh
    from scipy.ndimage import gaussian_filter
    A = _mask(front, px)
    h = height / A.shape[0]                                     # mm per pixel
    H, W = A.shape
    X = (np.arange(W) + .5 - W / 2) * h
    if side is None:
        from scipy.ndimage import distance_transform_edt
        thick = 2 * distance_transform_edt(np.pad(A, 1))[1:-1, 1:-1].max() * h
        half = _inflate(A) * (depth or thick) / 2
        D = half.max() * 1.15 + 3 * h
        Y = np.arange(-D, D + h, h)
        f = half[:, :, None] - np.abs(Y)[None, None, :]
        f = np.where(A[:, :, None], f, np.maximum(-np.abs(Y)[None, None, :], -3 * h) - h)
    else:
        from scipy.ndimage import label
        B = _mask(side, px)
        z = np.linspace(0, B.shape[0] - 1, H)
        hb = height / B.shape[0]
        k = hb * B.shape[1] / 2
        Y = np.arange(-k - 3 * h, k + 4 * h, h)
        f = np.full((H, W, len(Y)), -1.0)
        dt, wide = _local_radius(A)
        from scipy.ndimage import binary_opening, distance_transform_edt
        q = max(3, int(round(0.9 * wide.max())))               # where a square of about half the body fits: the body with its corners
        big = binary_opening(np.pad(A, q), np.ones((q, q)))[q:-q, q:-q]
        away = distance_transform_edt(~big)
        bits, k = label(A & ~big)                              # what sticks out of the body: far = a branch (a handle, a spout),
        branch = np.zeros_like(A)                              # round by its own width; near = just a corner of the body
        for q in range(1, k + 1):
            if away[bits == q].max() > 0.35 * wide.max():
                branch |= bits == q
        core = A & ~branch
        mid = (np.nonzero(B.any(0))[0].mean() + .5 - B.shape[1] / 2) * hb
        half = np.sqrt(np.maximum(wide ** 2 - (wide - np.minimum(dt, wide)) ** 2, 0)) * h
        fb = np.where(branch[:, :, None], half[:, :, None] - np.abs(Y - mid)[None, None, :], -1.0)
        for r in range(H):
            row = np.nonzero(B[int(round(z[r]))])[0]
            if not len(row):
                continue
            y0, y1 = (row[0] - B.shape[1] / 2) * hb, (row[-1] + 1 - B.shape[1] / 2) * hb
            lab, c = label(core[r])
            runs = [np.nonzero(lab == i + 1)[0] for i in range(c)]
            for q in runs:
                a, b = (q[-1] + 1 - q[0]) * h / 2, (y1 - y0) / 2
                u = np.abs((X[q] - (X[q[0]] + X[q[-1]]) / 2) / a)[:, None]
                v = np.abs((Y - (y0 + y1) / 2) / b)[None, :]
                f[r, q] = np.maximum(f[r, q], (1 - (u ** n + v ** n) ** (1 / n)) * min(a, b))
        f = np.clip(np.maximum(f, fb), -2 * h, None)
    f = gaussian_filter(np.pad(f, 4, constant_values=f.min()), 1.6)
    from vtkmodules.util import numpy_support as ns
    from vtkmodules.vtkCommonDataModel import vtkImageData
    from vtkmodules.vtkFiltersCore import vtkFlyingEdges3D
    im = vtkImageData()
    im.SetDimensions(f.shape[2], f.shape[1], f.shape[0])
    im.SetSpacing(h, h, h)
    im.SetOrigin(float(Y[0]) - 4 * h, float(X[0]) - 4 * h, -3.5 * h)
    im.GetPointData().SetScalars(ns.numpy_to_vtk(f.astype(np.float32).reshape(-1), deep=True))
    e = vtkFlyingEdges3D()
    e.SetInputData(im)
    e.SetValue(0, 0.0)
    e.Update()
    o = e.GetOutput()
    P = ns.vtk_to_numpy(o.GetPoints().GetData())[:, [1, 0, 2]].astype(float)
    F = ns.vtk_to_numpy(o.GetPolys().GetConnectivityArray()).reshape(-1, 3)
    t = trimesh.Trimesh(P, F)
    if t.volume < 0:
        t.invert()
    return max(t.split(only_watertight=False), key=lambda q: len(q.faces)) if t.body_count > 1 else t


def from_views(front, side=None, height=100.0, depth=None, n=2.3, cells=12):
    """A cage from pictures: the silhouette from the front, better also from the side (files, PIL pictures or masks). A start to be
    shaped further, not a finished product: what the outline does not show (a hollow, a face) is not there."""
    c = from_mesh(views_mesh(front, side, height, depth, n), cells)
    c.P[:, 2] -= c.size()[1][2]
    return c
