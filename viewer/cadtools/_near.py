"""Do balls (the shape of a tool or a finger, as a chain) touch triangles: compiled kernel of reach.py."""
import os

import numpy as np

os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(os.environ.get("CAD4AI_HOME") or os.path.expanduser("~/.CAD4Ai"), "cache", "numba"))
from numba import njit  # noqa: E402


@njit(cache=True, nogil=True)
def _d2(p, a, b, c):
    """Squared distance of a point to a triangle (Ericson, Real-Time Collision Detection 5.1.5)."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = (ab * ap).sum(), (ac * ap).sum()
    if d1 <= 0 and d2 <= 0:
        return (ap * ap).sum()
    bp = p - b
    d3, d4 = (ab * bp).sum(), (ac * bp).sum()
    if d3 >= 0 and d4 <= d3:
        return (bp * bp).sum()
    vc = d1 * d4 - d3 * d2
    if vc <= 0 and d1 >= 0 and d3 <= 0:
        q = ap - ab * (d1 / (d1 - d3))
        return (q * q).sum()
    cp = p - c
    d5, d6 = (ab * cp).sum(), (ac * cp).sum()
    if d6 >= 0 and d5 <= d6:
        return (cp * cp).sum()
    vb = d5 * d2 - d1 * d6
    if vb <= 0 and d2 >= 0 and d6 <= 0:
        q = ap - ac * (d2 / (d2 - d6))
        return (q * q).sum()
    va = d3 * d6 - d5 * d4
    if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
        q = bp - (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)))
        return (q * q).sum()
    n = va + vb + vc
    if n == 0:
        return (ap * ap).sum()
    q = ap - ab * (vb / n) - ac * (vc / n)
    return (q * q).sum()


@njit(cache=True, nogil=True)
def hits(P, R, group, n, T, lo, hi, who, skip):
    """For every group of balls (P, R, group 0..n-1) the first part who[t] a ball touches, or -1. skip[part]: not looked at."""
    out = np.full(n, -1, np.int64)
    # only the triangles the whole tool can touch
    a0, a1, a2, b0, b1, b2 = (P[:, 0] - R).min(), (P[:, 1] - R).min(), (P[:, 2] - R).min(), (P[:, 0] + R).max(), (P[:, 1] + R).max(), (P[:, 2] + R).max()
    keep = np.empty(len(T), np.int64)
    m = 0
    for t in range(len(T)):
        if not (skip[who[t]] or b0 < lo[t, 0] or a0 > hi[t, 0] or b1 < lo[t, 1] or a1 > hi[t, 1] or b2 < lo[t, 2] or a2 > hi[t, 2]):
            keep[m] = t
            m += 1
    for i in range(len(P)):
        g = group[i]
        if out[g] >= 0:
            continue
        p, r = P[i], R[i]
        for k in range(m):
            t = keep[k]
            if p[0] + r < lo[t, 0] or p[0] - r > hi[t, 0] or p[1] + r < lo[t, 1] or p[1] - r > hi[t, 1] or p[2] + r < lo[t, 2] or p[2] - r > hi[t, 2]:
                continue
            if _d2(p, T[t, 0], T[t, 1], T[t, 2]) < r * r:
                out[g] = who[t]
                break
    return out
