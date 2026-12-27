"""Quick linear static FEM of one part on a voxel grid (no mesher needed; all numpy, heavy on CPU/RAM).

The solid is voxelised (ray parity on its triangulation), each voxel is an 8-node hexahedron, the system
is solved matrix-free with Jacobi-preconditioned CG. Units: mm, N, MPa.
Regions (fix / load):  xmin xmax ymin ymax zmin zmax | plane:Z=20 | box:x0,y0,z0,x1,y1,z1 | hole:6.6 (all
holes of that diameter, ±0.3) | hole:6.6@x,y,z (the one nearest the point).
Accuracy: a comparison tool (±10-30 %); stresses at sharp voxel steps are overestimated, so the 99.5th
percentile is reported next to the maximum. Use finer --elements for a better answer (more CPU and RAM).
"""
import math
import os
import re

import numpy as np

from . import core


# ---------------------------------------------------------------- voxelise

def voxelise(shape, h):
    """-> occupancy (nx,ny,nz), grid origin, voxel size per axis (the grid spans the bounding box exactly,
    so a prismatic part keeps its true section)."""
    V, T = core.mesh(shape, tol=min(h / 4, 0.05))
    bb = core.bbox(shape)
    lo, hi = np.array(bb[:3]), np.array(bb[3:])
    n = np.maximum(1, np.round((hi - lo) / h)).astype(int)
    hv = (hi - lo) / n
    nx, ny, nz = n
    x0 = lo
    jit = hv * 1e-4 * np.array([math.pi, math.e, 0])
    xs = x0[0] + (np.arange(nx) + 0.5) * hv[0] + jit[0]
    ys = x0[1] + (np.arange(ny) + 0.5) * hv[1] + jit[1]
    hits = [[] for _ in range(nx * ny)]
    P = V[T]  # (m,3,3)
    for t in range(len(P)):
        a, b, c = P[t]
        mnx, mxx = min(a[0], b[0], c[0]), max(a[0], b[0], c[0])
        mny, mxy = min(a[1], b[1], c[1]), max(a[1], b[1], c[1])
        i0, i1 = np.searchsorted(xs, mnx), np.searchsorted(xs, mxx)
        j0, j1 = np.searchsorted(ys, mny), np.searchsorted(ys, mxy)
        if i0 >= i1 or j0 >= j1:
            continue
        X, Y = np.meshgrid(xs[i0:i1], ys[j0:j1], indexing="ij")
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-14:
            continue
        l1 = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / d
        l2 = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / d
        l3 = 1 - l1 - l2
        inside = (l1 >= 0) & (l2 >= 0) & (l3 >= 0)
        if not inside.any():
            continue
        Z = l1 * a[2] + l2 * b[2] + l3 * c[2]
        ii, jj = np.nonzero(inside)
        for p, q, z in zip(ii + i0, jj + j0, Z[inside]):
            hits[p * ny + q].append(z)
    zc = x0[2] + (np.arange(nz) + 0.5) * hv[2]
    occ = np.zeros((nx, ny, nz), bool)
    for k, zs in enumerate(hits):
        if len(zs) < 2:
            continue
        zs = np.unique(np.round(np.sort(zs), 9))
        if len(zs) % 2:
            zs = zs[:-1]
        for z_a, z_b in zs.reshape(-1, 2):
            occ[k // ny, k % ny, (zc > z_a) & (zc < z_b)] = True
    return occ, x0, hv


# ---------------------------------------------------------------- element

def hex8(E, nu, hv=(1.0, 1.0, 1.0)):
    """24x24 stiffness of a brick hex8 with edge lengths hv, its centre B matrix and D."""
    hv = np.asarray(hv, float)
    lam = E * nu / ((1 + nu) * (1 - 2 * nu))
    mu = E / (2 * (1 + nu))
    D = np.zeros((6, 6))
    D[:3, :3] = lam
    D[np.arange(3), np.arange(3)] += 2 * mu
    D[3:, 3:] = np.eye(3) * mu
    nodes = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], float)

    def Bmat(xi):
        dN = nodes * 0.125 * np.prod(1 + nodes * xi, axis=1)[:, None] / (1 + nodes * xi)
        dN = dN * (2 / hv)  # d/dx = d/dxi * 2/h
        B = np.zeros((6, 24))
        for n in range(8):
            dx, dy, dz = dN[n]
            B[0, 3 * n], B[1, 3 * n + 1], B[2, 3 * n + 2] = dx, dy, dz
            B[3, 3 * n], B[3, 3 * n + 1] = dy, dx
            B[4, 3 * n + 1], B[4, 3 * n + 2] = dz, dy
            B[5, 3 * n], B[5, 3 * n + 2] = dz, dx
        return B
    g = 1 / math.sqrt(3)
    K = np.zeros((24, 24))
    for xi in nodes * g:
        B = Bmat(xi)
        K += B.T @ D @ B * (np.prod(hv) / 8)  # det J
    return K, Bmat(np.zeros(3)), D


# ---------------------------------------------------------------- regions

def _holes(shape):
    from . import digest
    return [f for f in digest._cyl_features(shape) if f["concave"] and f["ang"] > 1.9 * math.pi]


def select_nodes(spec, X, shape, h):
    s = spec.strip()
    lo, hi = X.min(0), X.max(0)
    ax = {"x": 0, "y": 1, "z": 2}
    m = re.fullmatch(r"([xyz])(min|max)", s, re.I)
    if m:
        a = ax[m.group(1).lower()]
        return X[:, a] <= lo[a] + 0.51 * h if m.group(2).lower() == "min" else X[:, a] >= hi[a] - 0.51 * h
    m = re.fullmatch(r"plane:([xyz])=(-?[\d.]+)", s, re.I)
    if m:
        a = ax[m.group(1).lower()]
        return np.abs(X[:, a] - float(m.group(2))) <= 0.51 * h
    m = re.fullmatch(r"box:(.+)", s, re.I)
    if m:
        v = list(map(float, m.group(1).split(",")))
        return np.all((X >= np.array(v[:3]) - 1e-9) & (X <= np.array(v[3:]) + 1e-9), axis=1)
    m = re.fullmatch(r"hole:([\d.]+)(?:@(.+))?", s, re.I)
    if m:
        D = float(m.group(1))
        hs = [f for f in _holes(shape) if abs(2 * f["r"] - D) <= 0.3]
        if m.group(2):
            p = np.array(list(map(float, m.group(2).split(","))))
            hs = sorted(hs, key=lambda f: _axis_dist(p[None], f)[0])[:1]
        if not hs:
            raise ValueError(f"no hole of Ø{D}")
        sel = np.zeros(len(X), bool)
        for f in hs:
            d = _axis_dist(X, f)
            t = X @ np.array(f["dir"])
            sel |= (d <= f["r"] + 1.5 * h) & (t >= f["t0"] - h) & (t <= f["t1"] + h)
        return sel
    raise ValueError(f"bad region '{spec}'")


def _axis_dist(P, f):
    d = np.array(f["dir"])
    w = P - np.array(f["foot"])
    return np.linalg.norm(w - np.outer(w @ d, d), axis=1)


# ---------------------------------------------------------------- solve

def solve(step, part, fix, loads, material=None, elements=60000, gravity=False, tol=1e-6, maxiter=30000):
    import time
    t0 = time.time()
    model = core.load(step)
    inst = core.find(model, [part])[0]
    mat = material or inst.material or "steel"
    E, nu, fy = core.mech_of(mat)
    vol = core.props(inst.shape)[0]
    h = (vol / elements) ** (1 / 3)
    occ, x0, hv = voxelise(inst.shape, h)
    nx, ny, nz = occ.shape
    el = np.argwhere(occ)
    if len(el) < 8:
        raise ValueError("part too thin for this resolution; raise --elements")
    # nodes
    offs = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]])
    gid = lambda ijk: (ijk[..., 0] * (ny + 1) + ijk[..., 1]) * (nz + 1) + ijk[..., 2]  # noqa: E731
    en_g = gid(el[:, None, :] + offs[None])
    used, en = np.unique(en_g, return_inverse=True)
    en = en.reshape(-1, 8)
    nn = len(used)
    ijk = np.stack([used // ((ny + 1) * (nz + 1)), (used // (nz + 1)) % (ny + 1), used % (nz + 1)], 1)
    X = x0 + ijk * hv
    h = float(hv.max())
    edof = (en[:, :, None] * 3 + np.arange(3)).reshape(-1, 24)
    Ke, B0, D = hex8(E, nu, hv)
    ndof = 3 * nn

    # boundary conditions
    fixed = np.zeros(ndof, bool)
    for spec in fix:
        sel = select_nodes(spec, X, inst.shape, h)
        if not sel.any():
            raise ValueError(f"fix region '{spec}' selects no nodes")
        fixed[(np.nonzero(sel)[0][:, None] * 3 + np.arange(3)).ravel()] = True
    F = np.zeros(ndof)
    load_info = []
    for spec in loads:
        reg, vec = spec.rsplit("=", 1)
        fv = np.array(list(map(float, vec.split(","))))
        sel = np.nonzero(select_nodes(reg, X, inst.shape, h))[0]
        if not len(sel):
            raise ValueError(f"load region '{reg}' selects no nodes")
        for a in range(3):
            F[sel * 3 + a] += fv[a] / len(sel)
        load_info.append({"region": reg, "N": fv.tolist(), "nodes": int(len(sel))})
    if gravity:
        w = core.density_of(mat) * 1e-6 * 9.81 * float(np.prod(hv))  # N per voxel (g/cm3 -> kg/mm3 is 1e-6)
        np.add.at(F, edof[:, 2::3].ravel(), -w / 8)
        load_info.append({"region": "gravity -Z", "N": [0, 0, -w * len(el)]})
    free = ~fixed
    if not fixed.any():
        raise ValueError("no fixed region: the part would fly away")
    if not np.any(F[free]):
        raise ValueError("no load: the force on the free nodes is zero (a zero load has no solution to find)")

    def Kmul(u):
        ue = u[edof]
        return np.bincount(edof.ravel(), weights=(ue @ Ke).ravel(), minlength=ndof)
    diag = np.bincount(edof.ravel(), weights=np.tile(np.diag(Ke), len(edof)), minlength=ndof)
    Minv = np.where(free, 1 / np.maximum(diag, 1e-30), 0)
    # PCG on free dofs
    u = np.zeros(ndof)
    r = np.where(free, F, 0)
    z = Minv * r
    p = z.copy()
    rz = r @ z
    nb = math.sqrt(r @ r) or 1
    it = 0
    conv = False
    for it in range(1, maxiter + 1):
        Ap = np.where(free, Kmul(p), 0)
        alpha = rz / (p @ Ap)
        u += alpha * p
        r -= alpha * Ap
        if math.sqrt(r @ r) / nb < tol:
            conv = True
            break
        z = Minv * r
        rz_new = r @ z
        p = z + (rz_new / rz) * p
        rz = rz_new
    U = u.reshape(-1, 3)
    disp = np.linalg.norm(U, axis=1)
    # stresses at element centres
    sig = (u[edof] @ B0.T) @ D.T
    sx, sy, sz, txy, tyz, txz = sig.T
    vm = np.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2) + 3 * (txy ** 2 + tyz ** 2 + txz ** 2))
    imax = int(np.argmax(vm))
    cmax = x0 + (el[imax] + 0.5) * hv
    p995 = float(np.percentile(vm, 99.5))
    imgs = _images(step, inst.name, occ, el, vm, x0, h)
    pts_file = _points(step, inst.name, x0 + (el + 0.5) * hv, vm, disp_el=None)
    vox_vol = len(el) * float(np.prod(hv))
    finite = bool(np.isfinite(vm).all() and np.isfinite(disp).all())
    res = {"ok": conv and finite, "part": inst.name, "material": mat, "E": E, "nu": nu, "yield": fy,
           "voxel_mm": core.r(hv.tolist(), 3), "voxel_volume_ratio": core.r(vox_vol / vol, 3), "elements": int(len(el)), "dof": int(ndof), "cg_iters": it,
           "converged": conv, "loads": load_info, "fix": fix,
           "max_disp_mm": core.r(float(disp.max()), 4), "max_disp_at": core.r((X[int(np.argmax(disp))]).tolist()),
           "vm_max_MPa": core.r(float(vm.max()), 1), "vm_max_at": core.r(cmax.tolist()),
           "vm_p99_5_MPa": core.r(p995, 1), "vm_mean_MPa": core.r(float(vm.mean()), 2),
           "safety_vs_yield_p99_5": core.r(fy / p995, 2) if p995 > 0 else None,
           "image": imgs, "points": pts_file, "seconds": round(time.time() - t0, 1),
           "note": "voxel FEM: compare variants, do not certify; vm_max at voxel steps is overestimated"}
    if core.mech_known(mat) is None:
        res["assumed"] = f"no strength data for '{mat}': counted as steel S235, its stress limit and stiffness are not this material's"
    return res


def _points(step, name, centres, vm, disp_el=None, limit=30000):
    """Element centres + von Mises for the viewer's 3D overlay (all high-stress ones, the rest thinned)."""
    import json
    n = len(vm)
    idx = np.arange(n)
    if n > limit:
        top = np.argsort(vm)[-limit // 4:]
        rest = np.setdiff1d(idx, top)
        rest = rest[:: max(1, len(rest) // (limit - len(top)))]
        idx = np.concatenate([rest, top])
    p = os.path.join(core.out_dir(step, "fem"), re.sub(r"[^\w.-]+", "_", name) + ".points.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"p": np.round(centres[idx], 3).ravel().tolist(), "v": np.round(vm[idx], 2).tolist(),
                   "vmax": float(np.percentile(vm, 99.5)) if n else 0.0}, f)
    return p


def _images(step, name, occ, el, vm, x0, h):
    """Max von Mises projected along X, Y and Z (one PNG)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:  # noqa: BLE001
        return None
    grid = np.zeros(occ.shape)
    grid[tuple(el.T)] = vm
    vmax = np.percentile(vm, 99.5)
    fig, axs = plt.subplots(1, 3, figsize=(12, 4.2))
    for a, (axis, lbl) in enumerate(((2, "top (along Z)"), (1, "front (along Y)"), (0, "side (along X)"))):
        img = grid.max(axis=axis)
        mask = occ.any(axis=axis)
        img = np.where(mask, img, np.nan)
        im = axs[a].imshow(img.T, origin="lower", cmap="turbo", vmin=0, vmax=vmax, interpolation="nearest")
        axs[a].set_title(lbl, fontsize=9)
        axs[a].set_xticks([])
        axs[a].set_yticks([])
    fig.colorbar(im, ax=axs, shrink=0.8, label="von Mises [MPa] (max through depth)")
    fig.suptitle(f"{name}: voxel {h:.2f} mm", fontsize=10)
    p = os.path.join(core.out_dir(step, "fem"), re.sub(r"[^\w.-]+", "_", name) + ".png")
    fig.savefig(p, dpi=80)
    plt.close(fig)
    return p


# ---------------------------------------------------------------- a part in balance under the forces of its neighbours

def _straight(shape):
    """The rotation (3x3) that lays the faces of a tilted part along the grid, or None: the steps of a slanted wall double its stress."""
    V, T = core.mesh(shape)
    if not len(T):
        return None
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    A = np.linalg.norm(n, axis=1)
    n, A = n[A > 1e-9] / A[A > 1e-9, None], A[A > 1e-9]
    first = n * np.where(n[np.arange(len(n)), np.abs(n).argmax(1)] < 0, -1, 1)[:, None]
    key, inv = np.unique(np.round(first, 2), axis=0, return_inverse=True)
    w = np.bincount(inv.ravel(), weights=A)
    top = [first[inv.ravel() == k][0] for k in np.argsort(-w)[:12]]
    frames = [np.eye(3), np.linalg.eigh(np.cov(V.T))[1].T]
    for i, a in enumerate(top):
        for b in top[i + 1:]:
            if abs(a @ b) < 1e-3:
                b = b - (a @ b) * a
                b /= np.linalg.norm(b)
                frames.append(np.array([b, np.cross(a, b), a]))
    score = [float(A @ np.abs(n @ f.T).sum(1)) for f in frames]
    k = int(np.argmin(score))
    if score[k] > 0.99 * score[0]:
        return None
    f = frames[k]
    return f if np.linalg.det(f) > 0 else f * np.array([[1], [1], [-1]])


def free_body(shape, mech, P, F, body=None, elements=15000, tol=1e-5, maxiter=4000, printed=None, field=False):
    """Stress of one part held by nothing but its own forces: F [N] at the points P (contacts, loads), `body` = [N] spread over its
    volume (weight). What is left of the balance is taken by its inertia, so no region has to be fixed. The stress is averaged at the
    nodes: a wall three voxels thick shows the stress of its surface.
    printed: {"shell": mm of full walls, "core": share of stiffness and strength inside, "up": build direction, "layer": share of the strength
    between layers}; "peak" is then the stress a full, even material would need to bear the same, "between_layers" when they decide.
    field: the stress at every node too ("nodes", "stress").
    -> {"peak", "at", "bend", "elements", "voxel", "wall_voxels"}, or {"not": why}."""
    from scipy import ndimage
    E, nu, _ = mech
    P, F = np.asarray(P, float).reshape(-1, 3), np.asarray(F, float).reshape(-1, 3)
    turn = _straight(shape)
    up = None if not printed else np.asarray(printed["up"], float) / np.linalg.norm(printed["up"])
    if turn is not None:
        import cadquery as cq
        from OCP.gp import gp_Trsf
        from OCP.TopLoc import TopLoc_Location
        t = gp_Trsf()
        t.SetValues(*(float(v) for row in turn for v in (*row, 0)))
        shape = cq.Shape.cast(shape).wrapped.Moved(TopLoc_Location(t))
        P, F = P @ turn.T, F @ turn.T
        body = None if body is None else turn @ np.asarray(body, float)
        up = None if up is None else turn @ up
    vol, area, _ = core.props(shape)
    wall = 2 * vol / area                                       # of a plate: its thickness
    h = max(min((vol / elements) ** (1 / 3), wall / 3), (vol / (4 * elements)) ** (1 / 3))
    occ, x0, hv = voxelise(shape, h)
    lab, n = ndimage.label(occ)
    if n > 1:
        size = np.bincount(lab.ravel())[1:]
        if size.max() < 0.98 * size.sum():
            return {"not": f"it falls apart into {n} pieces at a voxel of {h:.2g} mm (several solids, or walls thinner than that)"}
        occ = lab == 1 + int(size.argmax())
    el = np.argwhere(occ)
    if len(el) < 30:
        return {"not": "too thin for the solver"}
    ny, nz = occ.shape[1:]
    offs = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]])
    c = el[:, None, :] + offs[None]
    used, en = np.unique((c[..., 0] * (ny + 1) + c[..., 1]) * (nz + 1) + c[..., 2], return_inverse=True)
    en, nn = en.reshape(-1, 8), len(used)
    X = x0 + np.stack([used // ((ny + 1) * (nz + 1)), (used // (nz + 1)) % (ny + 1), used % (nz + 1)], 1) * hv
    edof = (en[:, :, None] * 3 + np.arange(3)).reshape(-1, 24)
    Ke, _, D = hex8(E, nu, hv)
    ndof = 3 * nn
    share = np.ones(len(el))
    if printed:                                                 # how much of a voxel lies in the walls, how much in the infill
        deep = ndimage.distance_transform_edt(np.pad(occ, 1), sampling=hv)[1:-1, 1:-1, 1:-1][tuple(el.T)] - 0.5 * float(hv.min())
        full = np.clip((printed["shell"] - deep) / float(hv.min()), 0, 1)
        share = full + (1 - full) * printed["core"]
    # every force is spread over the surface voxels as far as half way to its neighbours: points further apart than the grid would
    # each make a peak of their own
    from scipy.spatial import cKDTree
    f = np.zeros((nn, 3))
    if len(P):
        pad = np.pad(occ, 1)
        inner = np.logical_and.reduce([np.roll(pad, d, a)[1:-1, 1:-1, 1:-1] for a in range(3) for d in (1, -1)])
        skin = np.nonzero(~inner[tuple(el.T)])[0]
        tree = cKDTree(x0 + (el[skin] + 0.5) * hv)
        gap = cKDTree(P).query(P, 2)[0][:, 1] if len(P) > 1 else np.zeros(1)
        gap = np.where(np.isfinite(gap), gap, 0)
        near, one = tree.query(P)
        reach = near + np.maximum(0.9 * h, 0.75 * np.minimum(gap, 6 * np.median(gap) + h))
        for q, ks in enumerate(tree.query_ball_point(P, reach)):
            v = en[skin[ks or [one[q]]]]
            np.add.at(f, v.ravel(), F[q] / v.size)
    lean = _column(occ, x0, hv, P, F, E)
    m = np.bincount(en.ravel(), minlength=nn) / 8.0
    m /= m.sum()
    if body is not None:
        f += m[:, None] * np.asarray(body, float)
    r = X - m @ X                                               # inertia relief: a + w x r on the masses
    J = np.zeros((3, 3))
    for i in range(3):
        for j in range(3):
            J[i, j] = (m * ((r ** 2).sum(1) * (i == j) - r[:, i] * r[:, j])).sum()
    f -= m[:, None] * (f.sum(0) + np.cross(np.linalg.solve(J, np.cross(r, f).sum(0)), r))
    L = float(np.abs(r).max())
    R = np.zeros((ndof, 6))                                     # rigid motions, orthonormal: the solution has none of them
    for a in range(3):
        R[a::3, a] = 1
        w = np.zeros(3)
        w[a] = 1
        R[:, 3 + a] = np.cross(w, r / L).ravel()
    R = np.linalg.qr(R)[0]
    b = f.ravel()
    b = b - R @ (R.T @ b)
    from scipy import sparse
    A = sparse.coo_matrix(((share[:, None, None] * Ke[None]).ravel(), (np.repeat(edof, 24, 1).ravel(), np.tile(edof, (1, 24)).ravel())), (ndof, ndof)).tocsr()
    easy = _two_level(A, X, hv)
    u, q, nb = np.zeros(ndof), b.copy(), math.sqrt(b @ b)
    if nb < 1e-9:
        return {"peak": 0.0, "at": None, "bend": 0.0, "energy": 0.0, "elements": len(el), "voxel": float(h), "wall_voxels": wall / h}
    z = easy(q)
    p, qz, done = z.copy(), q @ z, False
    for it in range(1, maxiter + 1):
        Kp = A @ p
        al = qz / (p @ Kp)
        u += al * p
        q -= al * Kp
        if it % 50 == 0:
            q -= R @ (R.T @ q)
        if math.sqrt(q @ q) < tol * nb:
            done = True
            break
        z = easy(q)
        new = q @ z
        p, qz = z + new / qz * p, new
    if not done or not np.isfinite(u).all():
        return {"not": "the solver did not converge"}
    u -= R @ (R.T @ u)
    energy = 0.5 * float(u @ b)                                 # [N mm] what it takes up like a spring
    S = np.zeros((nn, 6))
    ue, cnt = u[edof], np.bincount(en.ravel(), minlength=nn)
    for i, corner in enumerate(offs * 2 - 1):
        s = ue @ (D @ _b_at(corner, hv)).T
        for a in range(6):
            S[:, a] += np.bincount(en[:, i], weights=s[:, a], minlength=nn)
    S /= cnt[:, None]
    x, y, z, xy, yz, xz = S.T
    vm = np.sqrt(0.5 * ((x - y) ** 2 + (y - z) ** 2 + (z - x) ** 2) + 3 * (xy ** 2 + yz ** 2 + xz ** 2))
    between = False
    if printed:                                                 # S is stress over strength share: what tears the layers apart counts more
        a, b, c = up
        apart = (x * a * a + y * b * b + z * c * c + 2 * (xy * a * b + yz * b * c + xz * a * c)) / printed["layer"]
        between = bool(apart.max() > vm.max())
        vm = np.maximum(vm, apart)
    top = int(vm.argmax())
    U = u.reshape(-1, 3)
    return {"peak": float(vm[top]), "at": (X[top] if turn is None else X[top] @ turn).tolist(), "bend": float(np.linalg.norm(U - U[int(np.argmin(np.linalg.norm(U, axis=1)))], axis=1).max()),
            "elements": len(el), "voxel": float(h), "wall_voxels": float(wall / h), "buckles": lean, "energy": energy, **({"between_layers": between} if printed else {}),
            **({"nodes": X if turn is None else X @ turn, "stress": vm} if field else {})}


def _two_level(A, X, hv, block=5):
    """A preconditioner for thin parts: blocks of voxels moving as rigid bodies carry the bending of the whole shell (a small exact solve),
    the diagonal does the rest. Diagonal alone needs thousands of steps for a wall three voxels thick."""
    from scipy import sparse
    from scipy.sparse.linalg import splu
    cell = np.floor((X - X.min(0)) / (block * hv) + 1e-9).astype(np.int64)
    n = cell.max(0) + 1
    ids, a = np.unique((cell[:, 0] * n[1] + cell[:, 1]) * n[2] + cell[:, 2], return_inverse=True)
    m, cnt = len(ids), np.bincount(a)
    mid = np.stack([np.bincount(a, weights=X[:, k]) / cnt for k in range(3)], 1)
    r = (X - mid[a]) / (block * hv.max())
    N = np.arange(len(X))
    rows, cols, vals = [], [], []
    for k in range(3):
        rows.append(3 * N + k), cols.append(6 * a + k), vals.append(np.ones(len(X)))
    for k, (i, j) in enumerate(((1, 2), (2, 0), (0, 1))):       # w x r for a turn about axis k
        rows += [3 * N + j, 3 * N + i]
        cols += [6 * a + 3 + k] * 2
        vals += [r[:, i], -r[:, j]]
    B = sparse.coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), (3 * len(X), 6 * m)).tocsr()
    C = (B.T @ A @ B).tocsc()
    dg = C.diagonal()
    C = C + sparse.diags(1e-7 * dg + 1e-9 * dg.max())           # the whole part may move freely, and a block of one line may turn
    lu, D = splu(C.tocsc()), 1 / np.maximum(A.diagonal(), 1e-30)
    return lambda q: D * q + B @ lu.solve(B.T @ q)


def _column(occ, x0, hv, P, F, E):
    """How many times the thrust along a slender part may grow until it buckles as a column with both ends free to turn (Euler), or None:
    not slender, or nothing pushes along it. By its weakest section, so a part that is held at its ends holds up to four times more."""
    L = np.array(occ.shape) * hv
    a = int(L.argmax())
    b, c = [k for k in range(3) if k != a]
    if not len(P) or L[a] < 6 * min(L[b], L[c]):
        return None
    t = P[:, a]
    cuts = np.linspace(t.min(), t.max(), 26)[1:-1]
    push = max((float(F[t < q][:, a].sum()) for q in cuts), default=0.0)       # what the near side presses the far side with
    span = float(t.max() - t.min())
    if push < 1 or span < 6 * min(L[b], L[c]):
        return None
    y, z = ((np.arange(occ.shape[k]) + 0.5) * hv[k] for k in (b, c))
    S, I = np.moveaxis(occ, a, 0).astype(float), []
    dA = hv[b] * hv[c]
    for s in S[int(0.1 * len(S)): max(int(0.9 * len(S)), 1)]:
        n = s.sum()
        if not n:
            return None
        wy, wz = s.sum(1), s.sum(0)
        my, mz = wy @ y / n, wz @ z / n
        iy, iz = dA * (wy @ (y - my) ** 2 + n * hv[b] ** 2 / 12), dA * (wz @ (z - mz) ** 2 + n * hv[c] ** 2 / 12)
        yz = dA * ((y - my) @ s @ (z - mz))
        I.append((iy + iz) / 2 - math.hypot((iy - iz) / 2, yz))
    return float(math.pi ** 2 * E * np.percentile(I, 10) / span ** 2 / push)


def _b_at(xi, hv):
    """The strain matrix of a brick at a place of its own (-1 .. 1)."""
    nodes = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], float)
    B = np.zeros((6, 24))
    for n, s in enumerate(nodes):
        t = 1 + s * xi
        dx, dy, dz = 0.125 * s * np.array([t[1] * t[2], t[0] * t[2], t[0] * t[1]]) * 2 / np.asarray(hv)
        B[0, 3 * n], B[1, 3 * n + 1], B[2, 3 * n + 2] = dx, dy, dz
        B[3, 3 * n], B[3, 3 * n + 1] = dy, dx
        B[4, 3 * n + 1], B[4, 3 * n + 2] = dz, dy
        B[5, 3 * n], B[5, 3 * n + 2] = dz, dx
    return B
