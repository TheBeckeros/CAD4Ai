"""Which parts are the same part, wherever they stand and however they are turned - and which are only its mirror image.

A left and a right bracket have the same volume, surface and number of faces; "2x like this" on a work sheet gives two left ones. Here a turn
and a shift is looked for that carries every face of one part onto a face of the other; when only a mirror does it, they are a pair.
Two parts drawn apart (no common shape in the model file) are found as well."""
import itertools
import math

import numpy as np

from . import core

TOL = 0.02          # [mm] between the middles of two faces that are the same


def _features(shape):
    """([(kind, area)], middles of the faces [n x 3]) about the centre of mass."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    kinds, mids = [], []
    for f in core.faces(shape):
        g = GProp_GProps()
        BRepGProp.SurfaceProperties_s(f, g)
        c = g.CentreOfMass()
        kinds.append((int(BRepAdaptor_Surface(f).GetType()), round(g.Mass(), 1 if g.Mass() < 1e4 else 0)))
        mids.append((c.X(), c.Y(), c.Z()))
    return kinds, np.array(mids, float) - np.array(core.props(shape)[2], float)


def _near(a, b):
    return a[0] == b[0] and abs(a[1] - b[1]) <= .15 + 1e-4 * abs(a[1])


def _onto(ka, A, kb, B, M, tol):
    """Does the 3x3 M carry every face of A onto one of B?"""
    P, free = A @ M.T, list(range(len(B)))
    for k, p in zip(ka, P):
        hit = next((j for j in free if np.abs(B[j] - p).max() < tol and _near(k, kb[j])), None)
        if hit is None:
            return False
        free.remove(hit)
    return True


def _basis(u, v):
    x = u / np.linalg.norm(u)
    n = np.cross(x, v)
    n /= np.linalg.norm(n)
    return np.array([x, np.cross(n, x), n]).T


def compare(a, b):
    """"same", "mirror" or None for two shapes."""
    (va, sa, _), (vb, sb, _) = core.props(a), core.props(b)
    if abs(va - vb) > 1e-4 * va + .01 or abs(sa - sb) > 1e-4 * sa + .01:
        return None
    ka, A = _features(a)
    kb, B = _features(b)
    if len(ka) != len(kb):
        return None
    size = float(np.linalg.norm(A, axis=1).max()) or 1.0
    tol = max(TOL, 2e-5 * size)
    r = np.linalg.norm(A, axis=1)
    rare = lambda i: sum(_near(ka[i], ka[j]) and abs(r[i] - r[j]) < tol for j in range(len(ka)))  # noqa: E731
    order = sorted((i for i in range(len(ka)) if r[i] > .02 * size + tol), key=lambda i: (rare(i), -r[i]))
    if not order:
        return "same"                                   # a ball, a cube about its middle: nothing to tell apart
    i = order[0]
    side = lambda i, j: np.linalg.norm(np.cross(A[i], A[j])) / (r[i] or 1)  # noqa: E731
    j = next((j for j in order[1:] if side(i, j) > .02 * size + 5 * tol), None)
    rb = np.linalg.norm(B, axis=1)
    if j is None:                                       # all faces on one line: a turned part, or a bar
        for p in range(len(kb)):
            if _near(ka[i], kb[p]) and abs(rb[p] - r[i]) < tol:
                t, s = np.sort(A @ (A[i] / r[i])), np.sort(B @ (B[p] / rb[p]))
                if np.abs(t - s).max() < tol:
                    return "same"
        return None
    Fa, mirror = _basis(A[i], A[j]), False
    flip = np.diag([1.0, 1.0, -1.0])
    ps = [p for p in range(len(kb)) if _near(ka[i], kb[p]) and abs(rb[p] - r[i]) < tol]
    qs = [q for q in range(len(kb)) if _near(ka[j], kb[q]) and abs(rb[q] - r[j]) < tol]
    d = np.linalg.norm(A[i] - A[j])
    for p, q in itertools.product(ps, qs):
        if p == q or abs(np.linalg.norm(B[p] - B[q]) - d) > 2 * tol:
            continue
        Fb = _basis(B[p], B[q])
        if _onto(ka, A, kb, B, Fb @ Fa.T, 3 * tol):
            return "same"
        mirror = mirror or _onto(ka, A, kb, B, Fb @ flip @ Fa.T, 3 * tol)
    return "mirror" if mirror else None


def groups(items):
    """[[(key, "same" | "mirror"), ..]]: items = [(key, shape)] sorted into parts and their mirror images; the first of a group is its pattern."""
    out, by = [], {}
    for key, shape in items:
        v, a, _ = core.props(shape)
        n = sum(1 for _ in core.faces(shape))
        near = [g for dv in (-1, 0, 1) for g in by.get((n, round(math.log(max(v, 1e-9)) * 2000) + dv), [])]
        for g in near:
            how = compare(g[0], shape)
            if how:
                g[1].append((key, how))
                break
        else:
            g = (shape, [(key, "same")])
            by.setdefault((n, round(math.log(max(v, 1e-9)) * 2000)), []).append(g)
            out.append(g[1])
    return out


def twins(step):
    """{part: [pattern part, "same" | "mirror"]} of a model, for parts of one solid; the pattern stands for itself."""
    def go():
        import cadquery  # noqa: F401
        first, inst, solids = {}, {}, {}
        for i in core.load(step):
            solids[i.owner] = solids.get(i.owner, 0) + 1
            inst.setdefault(i.owner, i)
        out, many = {}, {}
        for n, i in inst.items():
            if solids[n] > 1 or i.flexible:
                continue
            h = str(i.fp).split("|")[0] if i.fp else n        # copies of one shape of the file need no comparing
            if h in first:
                many.setdefault(first[h], []).append(n)
            else:
                first[h] = n
        for g in groups([(n, inst[n].shape) for n in first.values()]):
            for n, how in g:
                for m in [n, *many.get(n, [])]:
                    out[m] = [g[0][0], how]
        return {"parts": out}
    return core.cached(step, "twins", "2", go)["parts"]
