"""Box and distance of freeform bodies without OCCT's general solvers: seconds become milliseconds, to the same 0.001 mm.

BRepBndLib.AddOptimal took 2 s for a kettle body, BRepExtrema_DistShapeShape 5 to 16 s for two freeform parts. Both search blindly over
every B-spline span. Here a fine triangulation says WHERE the extreme or the nearest place is, the exact surfaces say how much:
the best nodes are refined on the surface itself. Used by core.bbox and collide only when B-spline faces are involved."""
import math

import numpy as np

MIN_POLES = 200      # below this many B-spline poles the exact solvers are quick enough


def _faces(shape):
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    e, out = TopExp_Explorer(shape, TopAbs_FACE), []
    while e.More():
        out.append(TopoDS.Face_s(e.Current()))
        e.Next()
    return out


def poles(shape):
    """Number of B-spline poles in the faces: the cost of the general solvers grows with it."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_BSplineSurface
    n = 0
    for f in _faces(shape):
        s = BRepAdaptor_Surface(f, False)
        if s.GetType() == GeomAbs_BSplineSurface:
            n += s.NbUPoles() * s.NbVPoles()
    return n


def heavy(shape):
    from . import core
    return core._local(shape, "poles", poles) >= MIN_POLES


def _tri(f, trsf=True):
    """(points, uv, triangles) of a meshed face."""
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    loc = TopLoc_Location()
    t = BRep_Tool.Triangulation_s(f, loc)
    if t is None:
        return np.zeros((0, 3)), np.zeros((0, 2)), np.zeros((0, 3), int)
    g = loc.Transformation()
    n = t.NbNodes()
    node, uv = t.Node, t.UVNode
    P = np.array([(p.X(), p.Y(), p.Z()) for p in map(node, range(1, n + 1))]).reshape(-1, 3)
    if not loc.IsIdentity():
        A = np.array([[g.Value(r, c) for c in (1, 2, 3, 4)] for r in (1, 2, 3)])
        P = P @ A[:, :3].T + A[:, 3]
    U = np.array([(q.X(), q.Y()) for q in map(uv, range(1, n + 1))]).reshape(-1, 2) if t.HasUVNodes() else np.zeros((n, 2))
    F = np.array([t.Triangle(i + 1).Get() for i in range(t.NbTriangles())], int).reshape(-1, 3) - 1
    return P, U, F


def _mesh(shape, defl):
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    BRepMesh_IncrementalMesh(shape, defl, False, 0.3, True)


def _top_of_face(f, uv, axis, sign):
    """The highest point of a B-spline face along +-axis near uv: on its inside or, when that leaves the face, on its edges."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepTopAdaptor import BRepTopAdaptor_FClass2d
    from OCP.TopAbs import TopAbs_OUT
    from OCP.gp import gp_Pnt, gp_Pnt2d, gp_Vec
    s = BRepAdaptor_Surface(f, True)
    lo = np.array([s.FirstUParameter(), s.FirstVParameter()])
    hi = np.array([s.LastUParameter(), s.LastVParameter()])
    x = np.clip(np.array(uv, float), lo, hi)
    p, a, b, c, d, e = gp_Pnt(), gp_Vec(), gp_Vec(), gp_Vec(), gp_Vec(), gp_Vec()
    comp = lambda v: sign * (v.X(), v.Y(), v.Z())[axis]  # noqa: E731
    s.D0(x[0], x[1], p)
    best = comp(p)
    for _ in range(25):
        s.D2(x[0], x[1], p, a, b, c, d, e)
        g = np.array([comp(a), comp(b)])
        H = np.array([[comp(c), comp(e)], [comp(e), comp(d)]])
        w, V = np.linalg.eigh(H)
        w = -np.maximum(np.abs(w), 1e-9)              # always uphill
        step = -(V @ ((V.T @ g) / w))
        k = 1.0
        while k > 1e-4:
            y = np.clip(x + k * step, lo, hi)
            s.D0(y[0], y[1], p)
            if comp(p) >= best - 1e-13:
                break
            k /= 2
        else:
            break
        gain, best = comp(p) - best, comp(p)
        x = y
        if gain < 1e-9:
            break
    if BRepTopAdaptor_FClass2d(f, 1e-7).Perform(gp_Pnt2d(float(x[0]), float(x[1]))) != TopAbs_OUT:
        return best
    return None


def _top_of_edges(f, axis, sign):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    e, best = TopExp_Explorer(f, TopAbs_EDGE), -math.inf
    while e.More():
        c = BRepAdaptor_Curve(TopoDS.Edge_s(e.Current()))
        e.Next()
        a, b = c.FirstParameter(), c.LastParameter()
        h = lambda t: sign * (lambda q: (q.X(), q.Y(), q.Z()))(c.Value(t))[axis]  # noqa: E731, B023
        T = np.linspace(a, b, 33)
        v = [h(t) for t in T]
        i = int(np.argmax(v))
        l, r = T[max(i - 1, 0)], T[min(i + 1, 32)]
        for _ in range(40):
            m, n = l + 0.382 * (r - l), l + 0.618 * (r - l)
            l, r = (l, n) if h(m) > h(n) else (m, r)
        best = max(best, v[i], h((l + r) / 2))
    return best


def box(shape):
    """Tight axis-aligned box [x0, y0, z0, x1, y1, z1]."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    from OCP.GeomAbs import GeomAbs_BSplineSurface
    rough = Bnd_Box()
    BRepBndLib.Add_s(shape, rough, False)
    if rough.IsVoid():
        return None
    q = rough.Get()
    size = max(q[k + 3] - q[k] for k in range(3)) or 1.0
    defl = max(0.004, 0.0008 * size)
    _mesh(shape, defl)
    top = [-math.inf] * 6                                   # -x -y -z +x +y +z, each as "highest along"
    free = []
    for f in _faces(shape):
        if BRepAdaptor_Surface(f, False).GetType() == GeomAbs_BSplineSurface:
            P, U, _ = _tri(f)
            if len(P):
                free.append((f, P, U))
                continue
        b = Bnd_Box()
        BRepBndLib.AddOptimal_s(f, b, False, False)
        if not b.IsVoid():
            x = b.Get()
            for k in range(3):
                top[k], top[k + 3] = max(top[k], -x[k]), max(top[k + 3], x[k + 3])
    for d in range(6):
        axis, sign = d % 3, (-1 if d < 3 else 1)
        cand = sorted(((float((sign * P[:, axis]).max()), n) for n, (_, P, _) in enumerate(free)), reverse=True)
        if not cand:
            continue
        top[d] = max(top[d], cand[0][0])                    # nodes lie on the surface: never too high
        for v, n in cand[:12]:
            if v < top[d] - 6 * defl:
                break
            f, P, U = free[n]
            r = _top_of_face(f, U[int((sign * P[:, axis]).argmax())], axis, sign)
            top[d] = max(top[d], r if r is not None else _top_of_edges(f, axis, sign))
    return [-top[0], -top[1], -top[2], top[3], top[4], top[5]]


def _samples(shape):
    """(points, outward normals) on the shape, dense enough on big flat triangles too; kept per TShape."""
    from . import core
    pl = core._placement(shape)
    P, N = core._local(shape, "samples", _sampled)
    if pl is None:
        return P, N
    R, T = np.array(pl[0], float), np.array(pl[1], float)
    return P @ R.T + T, N @ R.T


def _sampled(shape):
    from OCP.TopAbs import TopAbs_REVERSED
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    b = Bnd_Box()
    BRepBndLib.Add_s(shape, b, False)
    q = b.Get()
    size = max(q[k + 3] - q[k] for k in range(3)) or 1.0
    _mesh(shape, max(0.004, 0.0008 * size))
    h = size / 60
    out, nor = [], []
    for f in _faces(shape):
        P, _, F = _tri(f)
        if not len(F):
            continue
        T = P[F]
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]) * (-1 if f.Orientation() == TopAbs_REVERSED else 1)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
        v = np.zeros_like(P)
        for c in range(3):
            np.add.at(v, F[:, c], n)
        out.append(P)
        nor.append(v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-30))
        face_n = n
        L = np.max([np.linalg.norm(T[:, i] - T[:, (i + 1) % 3], axis=1) for i in range(3)], 0)
        for n in range(2, 41):
            hit = np.ceil(L / h).clip(1, 40) == n
            sel = T[hit]
            if len(sel):
                i, j = np.meshgrid(range(n + 1), range(n + 1), indexing="ij")
                ok = i + j <= n
                w = np.stack([i[ok], j[ok], n - i[ok] - j[ok]], 1) / n
                out.append(np.einsum("kc,tcx->tkx", w, sel).reshape(-1, 3))
                nor.append(np.repeat(face_n[hit], len(w), 0))
    return (np.vstack(out), np.vstack(nor)) if out else (np.zeros((0, 3)), np.zeros((0, 3)))


def depth(a, b, count=60):
    """How deep a and b reach into each other [mm], measured at their samples (about 1/60 of the size apart) with exact feet on the
    surfaces; 0 = they only touch there."""
    from scipy.spatial import cKDTree
    worst = 0.0
    for x, y in ((a, b), (b, a)):
        (P, _), (Q, N) = _samples(x), _samples(y)
        lo, hi = Q.min(0) - 1e-6, Q.max(0) + 1e-6
        P = P[((P > lo) & (P < hi)).all(1)]
        if not len(P):
            continue
        d, j = cKDTree(Q).query(P, k=3)
        s = np.einsum("nki,nki->nk", P[:, None] - Q[j], N[j]).mean(1)       # < 0: behind the surface
        order = np.argsort(s)[:count]
        near = _near(y)
        for i in order:
            if s[i] > 0:
                break
            r = near(P[i])
            if r and r[0] > worst:
                k = d[i].argmin()
                if (P[i] - r[1]) @ N[j[i, k]] < 0:
                    worst = r[0]
    return worst


def distance(a, b, starts=8):
    """(distance, middle point) of two shapes that do not overlap: the nearest places of their triangulations, then in turns the
    exact nearest point on the one and on the other until nothing moves. None when it cannot say."""
    from scipy.spatial import cKDTree
    A, B = _samples(a)[0], _samples(b)[0]
    if not len(A) or not len(B):
        return None
    # half a million points of a lamp shade, most of them far from the small part in it, where a search is dearest (12 s). A few
    # points say how far the nearest can be at most; only starts within `slack` of the best are used below, nothing beyond is looked for
    tree, slack = cKDTree(B), 0.02 * np.ptp(A, 0).max() + 1
    few = tree.query(A[::max(1, len(A) // 300)])[0].min()
    d, _ = tree.query(A, distance_upper_bound=few + slack + 1e-6)
    order, picked = np.argsort(d), []
    order = order[:np.isfinite(d).sum()]
    apart = np.ptp(A, 0).max() / 25
    for i in order[:4000]:
        if all(np.linalg.norm(A[i] - A[k]) > apart for k in picked):
            picked.append(int(i))
            if len(picked) == starts:
                break
    fa, fb = _near(a), _near(b)
    onto = lambda p, near: near(p)  # noqa: E731
    best = None
    for i in picked:
        if best is not None and d[i] > best[0] + slack:
            break
        p, last, here, steps = A[i], math.inf, None, []
        for n in range(60):
            r = onto(p, fb)
            if r is None:
                break
            s = onto(r[1], fa)
            if s is None:
                break
            if here is None or s[0] < here[0]:
                here = (s[0], (s[1] + r[1]) / 2)
            steps.append(s[1] - p)
            p = s[1]
            if abs(last - s[0]) < 1e-7:
                break
            last = s[0]
            if n % 5 == 4:      # nearly parallel surfaces: the steps shrink by a steady share, so go where they lead (0.004 mm off after 30 steps before)
                x, y = np.linalg.norm(steps[-2]), np.linalg.norm(steps[-1])
                q = y / x if x > 1e-12 else 0
                if .2 < q < .995:
                    p, last = p + steps[-1] * q / (1 - q), math.inf
        if here and (best is None or here[0] < best[0]):
            best = here
        if best is not None and best[0] < 1e-6:
            break
    return best


def _near(shape):
    """_Near of the shape, prepared once per TShape and carried to where the shape stands."""
    from . import core
    pl = core._placement(shape)
    n = core._local(shape, "near", _Near)
    if pl is None:
        return n
    R, T = np.array(pl[0], float), np.array(pl[1], float)

    def at(p):
        r = n(R.T @ (np.asarray(p) - T))
        return None if r is None else (r[0], R @ r[1] + T)
    return at


class _Near:
    """near(point) -> (distance, nearest point of the shape): from the nearest triangulation nodes, refined on the exact face."""

    def __init__(self, shape):
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.BRepTopAdaptor import BRepTopAdaptor_FClass2d
        from scipy.spatial import cKDTree
        self.F, pts, uvs, own = [], [], [], []
        for f in _faces(shape):
            P, U, T = _tri(f)
            if len(P):
                pts += [P, P[T].mean(1)]
                uvs += [U, U[T].mean(1)]
                own.append(np.full(len(P) + len(T), len(self.F)))
                self.F.append((f, BRepAdaptor_Surface(f, True), BRepTopAdaptor_FClass2d(f, 1e-7)))
        self.uv, self.own = np.vstack(uvs), np.concatenate(own)
        self.tree = cKDTree(np.vstack(pts))

    def __call__(self, p):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        from OCP.gp import gp_Pnt
        near, idx = self.tree.query(p, k=min(24, len(self.own)))
        best, seen, edge = None, set(), []
        for d, i in zip(np.atleast_1d(near), np.atleast_1d(idx)):
            n = int(self.own[i])
            if n in seen or len(seen) == 4:
                continue
            seen.add(n)
            r = self._foot(self.F[n], self.uv[i], p)
            if r is None:
                edge.append((d, n))
            elif best is None or r[0] < best[0]:
                best = r
        for d, n in edge:            # the foot lies beyond the border of the face: the border decides
            if best is not None and best[0] < 1e-9:
                break
            e = BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, p))).Vertex(), self.F[n][0])
            if e.IsDone() and e.NbSolution() and (best is None or e.Value() < best[0]):
                q = e.PointOnShape2(1)
                best = (e.Value(), np.array([q.X(), q.Y(), q.Z()]))
        return best

    @staticmethod
    def _foot(F, uv, p):
        from OCP.TopAbs import TopAbs_OUT
        from OCP.gp import gp_Pnt, gp_Pnt2d, gp_Vec
        _, s, inside = F
        lo = np.array([s.FirstUParameter(), s.FirstVParameter()])
        hi = np.array([s.LastUParameter(), s.LastVParameter()])
        x = np.clip(np.array(uv, float), lo, hi)
        q, V = gp_Pnt(), [gp_Vec() for _ in range(5)]
        val = lambda y: (s.D0(float(y[0]), float(y[1]), q), (q.X() - p[0]) ** 2 + (q.Y() - p[1]) ** 2 + (q.Z() - p[2]) ** 2)[1]  # noqa: E731
        cur = val(x)
        for _ in range(20):
            s.D2(float(x[0]), float(x[1]), q, *V)
            r = np.array([q.X() - p[0], q.Y() - p[1], q.Z() - p[2]])
            a, b, c, d, e = (np.array([v.X(), v.Y(), v.Z()]) for v in V)
            g = np.array([a @ r, b @ r])
            H = np.array([[a @ a + c @ r, a @ b + e @ r], [a @ b + e @ r, b @ b + d @ r]])
            if H[0, 0] <= 0 or H[0, 0] * H[1, 1] - H[0, 1] ** 2 <= 1e-12 * H[0, 0] * abs(H[1, 1]):
                H = np.array([[a @ a + 1e-12, a @ b], [a @ b, b @ b + 1e-12]]) + 1e-9 * np.eye(2)
            step, k = -np.linalg.solve(H, g), 1.0
            while k > 1e-3:
                y = np.clip(x + k * step, lo, hi)
                new = val(y)
                if new <= cur:
                    break
                k /= 2
            else:
                break
            done = np.abs(y - x).max() < 1e-10 * max(1.0, float((hi - lo).max()))
            x, cur = y, new
            if done or cur < 1e-20:
                break
        if inside.Perform(gp_Pnt2d(float(x[0]), float(x[1]))) == TopAbs_OUT:
            return None
        val(x)
        return math.sqrt(cur), np.array([q.X(), q.Y(), q.Z()])
