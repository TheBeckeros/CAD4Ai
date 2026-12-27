"""Triangles to a picture without a graphics driver: a depth buffer, compiled. The renderer of insight/render.py draws with it when VTK cannot."""
import os

import numpy as np

os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(os.environ.get("CAD4AI_HOME") or os.path.expanduser("~/.CAD4Ai"), "cache", "numba"))
from numba import njit  # noqa: E402


@njit(cache=True, nogil=True)
def _fill(T, Z, W, H):
    """T: (N, 3, 2) pixels, Z: (N, 3) nearness. -> (H, W) index of the nearest triangle (-1 none), (H, W) nearness."""
    ids, near = np.full((H, W), -1, np.int64), np.full((H, W), -1e30)
    for k in range(len(T)):
        ax, ay, bx, by, cx, cy = T[k, 0, 0], T[k, 0, 1], T[k, 1, 0], T[k, 1, 1], T[k, 2, 0], T[k, 2, 1]
        area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(area) < 1e-12:
            continue
        x0, x1 = max(0, int(np.ceil(min(ax, bx, cx) - 0.5))), min(W - 1, int(np.floor(max(ax, bx, cx) - 0.5)))
        y0, y1 = max(0, int(np.ceil(min(ay, by, cy) - 0.5))), min(H - 1, int(np.floor(max(ay, by, cy) - 0.5)))
        for y in range(y0, y1 + 1):
            py = y + 0.5
            for x in range(x0, x1 + 1):
                px = x + 0.5
                u = ((bx - px) * (cy - py) - (by - py) * (cx - px)) / area
                v = ((cx - px) * (ay - py) - (cy - py) * (ax - px)) / area
                w = 1.0 - u - v
                if u < -1e-9 or v < -1e-9 or w < -1e-9:
                    continue
                z = u * Z[k, 0] + v * Z[k, 1] + w * Z[k, 2]
                if z > near[y, x]:
                    near[y, x], ids[y, x] = z, k
    return ids, near


@njit(cache=True, nogil=True)
def _edges(ids, near, n, group, step):
    """Pixels where the body, the direction of the surface or its depth changes: the lines a drawing would show."""
    H, W = ids.shape
    out = np.zeros((H, W), np.bool_)
    for y in range(H - 1):
        for x in range(W - 1):
            a = ids[y, x]
            for b, z in ((ids[y, x + 1], near[y, x + 1]), (ids[y + 1, x], near[y + 1, x])):
                if a == b:
                    continue
                if a < 0 or b < 0 or group[a] != group[b]:
                    out[y, x] = True
                    break
                c = n[a, 0] * n[b, 0] + n[a, 1] * n[b, 1] + n[a, 2] * n[b, 2]
                if abs(c) < 0.82 or abs(near[y, x] - z) > step:
                    out[y, x] = True
                    break
    return out


def picture(tri, rgb, group, right, up, d, centre, half_h, size, flat=False):
    """(H, W, 3) uint8. tri (N, 3, 3), rgb (N, 3) 0..255, group (N,): the body of each triangle; right, up, d: the camera, d towards the viewer.
    flat: exact colours on black, for pictures that are read back; else light, edges and smooth outlines on white."""
    W, H = size
    s = 1 if flat else 2
    w, h = W * s, H * s
    q = tri - centre
    k = h / 2 / half_h
    T = np.stack([w / 2 + (q @ right) * k, h / 2 - (q @ up) * k], -1)
    ids, near = _fill(T, q @ d, w, h)
    img = np.full((h, w, 3), 0.0 if flat else 255.0)
    on = ids >= 0
    if flat:
        img[on] = rgb[ids[on]]
        return img.astype(np.uint8)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    lamp = d + 0.35 * up - 0.25 * right                          # a little from above the shoulder, so that faces beside each other differ
    lamp /= np.linalg.norm(lamp)
    shade = 0.38 + 0.62 * np.abs(n @ lamp)
    img[on] = (rgb * shade[:, None])[ids[on]]
    img[_edges(ids, near, n, group, 6 * 2 * half_h / h)] *= 0.35
    return np.clip(img.reshape(H, s, W, s, 3).mean((1, 3)), 0, 255).astype(np.uint8)
