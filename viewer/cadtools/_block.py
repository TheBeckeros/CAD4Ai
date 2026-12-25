"""Which part stops which, along one direction: compiled kernel of assemble.py. All parts are looked at along parallel rays; a part that has
material of another one ahead of it on a ray cannot pass."""
import os

import numpy as np

os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(os.environ.get("CAD4AI_HOME") or os.path.expanduser("~/.CAD4Ai"), "cache", "numba"))
from numba import njit, prange  # noqa: E402

J = dict(cache=True, nogil=True)
K = 24      # crossings kept per ray and part


@njit(**J)
def _scan(T, t0, t1, u0, v0, du, dv, nu, nv, cnt, z):
    """Depths where the rays of a window cross the triangles t0..t1 of a part."""
    cnt[:] = 0
    for t in range(t0, t1):
        ax, ay, bx, by, cx, cy = T[t, 0, 0], T[t, 0, 1], T[t, 1, 0], T[t, 1, 1], T[t, 2, 0], T[t, 2, 1]
        i0, i1 = int(np.ceil((min(ax, bx, cx) - u0) / du)), int(np.floor((max(ax, bx, cx) - u0) / du))
        j0, j1 = int(np.ceil((min(ay, by, cy) - v0) / dv)), int(np.floor((max(ay, by, cy) - v0) / dv))
        i0, i1, j0, j1 = max(i0, 0), min(i1, nu - 1), max(j0, 0), min(j1, nv - 1)
        if i0 > i1 or j0 > j1:
            continue
        det = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(det) < 1e-12:
            continue
        for i in range(i0, i1 + 1):
            x = u0 + i * du
            for j in range(j0, j1 + 1):
                y = v0 + j * dv
                q = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / det
                r = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / det
                if q < 0 or r < 0 or q + r > 1:
                    continue
                k = i * nv + j
                if cnt[k] < K:
                    z[k, cnt[k]] = T[t, 0, 2] + q * (T[t, 1, 2] - T[t, 0, 2]) + r * (T[t, 2, 2] - T[t, 0, 2])
                cnt[k] += 1
    for k in range(nu * nv):
        c = cnt[k]
        if c > K or c % 2:      # too many, or a ray through an edge: this ray says nothing
            cnt[k] = -1
        elif c:
            z[k, :c].sort()


@njit(**J)
def row(TA, BA, a, T, first, B, use, rays, near):
    """Part a (its own triangles and box, perhaps moved) against all others with use[b]: (ahead, behind, inside), see block()."""
    n = len(first) - 1
    ahead, behind = np.full(n, np.inf, np.float32), np.full(n, np.inf, np.float32)
    inside = np.zeros(n, np.int32)
    w, h = BA[3] - BA[0], BA[4] - BA[1]
    if w <= 0 or h <= 0:
        return ahead, behind, inside
    nu = int(min(400, max(12, np.sqrt(rays * w / h))))
    nv = int(min(400, max(12, rays / nu)))
    du, dv = w / nu, h / nv
    u0, v0 = BA[0] + 0.4871 * du, BA[1] + 0.5117 * dv
    m = nu * nv
    ca, cb = np.zeros(m, np.int64), np.zeros(m, np.int64)
    za, zb = np.zeros((m, K)), np.zeros((m, K))
    _scan(TA, 0, len(TA), u0, v0, du, dv, nu, nv, ca, za)
    for b in range(n):
        if b == a or not use[b] or B[b, 0] > BA[3] or B[b, 3] < BA[0] or B[b, 1] > BA[4] or B[b, 4] < BA[1]:
            continue
        _scan(T, first[b], first[b + 1], u0, v0, du, dv, nu, nv, cb, zb)
        na, nb, up, dn, up2, dn2, ins = 0, 0, np.inf, np.inf, np.inf, np.inf, 0
        for k in range(m):
            if ca[k] <= 0 or cb[k] <= 0:
                continue
            share = 0.0
            for i in range(0, ca[k], 2):
                for j in range(0, cb[k], 2):
                    share = max(share, min(za[k, i + 1], zb[k, j + 1]) - max(za[k, i], zb[k, j]))
            if share > near:
                ins += 1
                continue
            for i in range(0, ca[k], 2):
                for j in range(0, cb[k], 2):
                    if zb[k, j] + zb[k, j + 1] > za[k, i] + za[k, i + 1]:
                        g = max(0.0, zb[k, j] - za[k, i + 1])
                        na += 1
                        if g < up:       # the second nearest ray counts: one alone may be a facet's edge
                            up, up2 = g, up
                        elif g < up2:
                            up2 = g
                    else:
                        g = max(0.0, za[k, i] - zb[k, j + 1])
                        nb += 1
                        if g < dn:
                            dn, dn2 = g, dn
                        elif g < dn2:
                            dn2 = g
        if na > 1:
            ahead[b] = up2
        if nb > 1:
            behind[b] = dn2
        inside[b] = ins
    return ahead, behind, inside


@njit(parallel=True, cache=True, nogil=True)
def block(T, first, B, rays, near):
    """T = triangles in the frame of the direction (its 3rd axis), first[p]..first[p + 1] those of part p, B = boxes (n, 6).
    -> ahead[a, b]: how far part a moves along +axis before it meets b (inf: never); behind the same along -axis; inside[a, b]: rays
    on which the two already share material (a thread, a press fit): those rays do not count as a stop."""
    n = len(first) - 1
    ahead, behind = np.empty((n, n), np.float32), np.empty((n, n), np.float32)
    inside, use = np.zeros((n, n), np.int32), np.ones(n, np.bool_)
    for a in prange(n):
        ahead[a], behind[a], inside[a] = row(T[first[a]:first[a + 1]], B[a], a, T, first, B, use, rays, near)
    return ahead, behind, inside


@njit(**J)
def picture(T, who, W, H):
    """Which item is seen in each pixel: T = triangles in pixels (x, y, depth towards the reader), who = item of each. -> (W, H), -1 = nothing."""
    ids, z = np.full((W, H), -1, np.int32), np.full((W, H), -np.inf)
    for t in range(len(T)):
        ax, ay, az = T[t, 0]
        bx, by, bz = T[t, 1]
        cx, cy, cz = T[t, 2]
        det = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(det) < 1e-9:
            continue
        for i in range(max(0, int(np.ceil(min(ax, bx, cx)))), min(W - 1, int(np.floor(max(ax, bx, cx)))) + 1):
            for j in range(max(0, int(np.ceil(min(ay, by, cy)))), min(H - 1, int(np.floor(max(ay, by, cy)))) + 1):
                q = ((i - ax) * (cy - ay) - (cx - ax) * (j - ay)) / det
                r = ((bx - ax) * (j - ay) - (i - ax) * (by - ay)) / det
                if q < 0 or r < 0 or q + r > 1:
                    continue
                d = az + q * (bz - az) + r * (cz - az)
                if d > z[i, j]:
                    z[i, j] = d
                    ids[i, j] = who[t]
    return ids


def _mark():
    s = os.stat(__file__)
    import zlib
    return os.path.join(os.environ["NUMBA_CACHE_DIR"], f"block-{zlib.crc32(f'{os.path.abspath(__file__)}|{s.st_mtime_ns}'.encode()):08x}.ready")


def ready():
    """Is the kernel compiled for this version of the plugin? The first call compiles for about 11 s."""
    return os.path.exists(_mark())


def done():
    if not ready():
        os.makedirs(os.path.dirname(_mark()), exist_ok=True)
        open(_mark(), "w").close()
