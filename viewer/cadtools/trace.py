"""A small path tracer for studio photographs (cadtools/photo.py): triangles with exact normals, area lights, plastics, metals,
rubber, glass, softened edges, AgX tones. Needs numba, no other program; runs on all processor cores."""
import math
import os

import numpy as np

os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(os.environ.get("CAD4AI_HOME") or os.path.expanduser("~/.CAD4Ai"), "cache", "numba"))
from numba import njit, prange  # noqa: E402

J = dict(cache=True, fastmath=True, nogil=True)
INF = 1e30


# ---------------------------------------------------------------- bounding volume hierarchy

@njit(**J)
def _build(lo, hi, cen, leaf):
    """Binned surface-area splits. Node: box, and either (left child, -1) with the right child behind it or (first, count)."""
    n = len(cen)
    order = np.arange(n)
    box = np.empty((2 * n + 1, 6), np.float64)
    ref = np.empty((2 * n + 1, 2), np.int64)
    stack = [(0, 0, n)]
    used = 1
    B = 16
    while stack:
        node, a, b = stack.pop()
        for k in range(3):
            l, h = INF, -INF
            for i in range(a, b):
                l = min(l, lo[order[i], k])
                h = max(h, hi[order[i], k])
            box[node, k], box[node, 3 + k] = l, h
        if b - a <= leaf:
            ref[node, 0], ref[node, 1] = a, b - a
            continue
        best, bk, bp = INF, -1, 0.0
        for k in range(3):
            l, h = INF, -INF
            for i in range(a, b):
                c = cen[order[i], k]
                l, h = min(l, c), max(h, c)
            if h - l < 1e-12:
                continue
            cnt = np.zeros(B, np.int64)
            bb = np.empty((B, 6))
            bb[:, :3], bb[:, 3:] = INF, -INF
            for i in range(a, b):
                t = order[i]
                q = min(B - 1, int(B * (cen[t, k] - l) / (h - l)))
                cnt[q] += 1
                for m in range(3):
                    bb[q, m] = min(bb[q, m], lo[t, m])
                    bb[q, 3 + m] = max(bb[q, 3 + m], hi[t, m])
            for s in range(1, B):
                ca = cb = 0
                A = np.array([INF, INF, INF, -INF, -INF, -INF])
                C = A.copy()
                for q in range(B):
                    if not cnt[q]:
                        continue
                    if q < s:
                        ca += cnt[q]
                        for m in range(3):
                            A[m], A[3 + m] = min(A[m], bb[q, m]), max(A[3 + m], bb[q, 3 + m])
                    else:
                        cb += cnt[q]
                        for m in range(3):
                            C[m], C[3 + m] = min(C[m], bb[q, m]), max(C[3 + m], bb[q, 3 + m])
                if not ca or not cb:
                    continue
                x, y, z = A[3] - A[0], A[4] - A[1], A[5] - A[2]
                u, v, r = C[3] - C[0], C[4] - C[1], C[5] - C[2]
                cost = ca * (x * y + y * z + z * x) + cb * (u * v + v * r + r * u)
                if cost < best:
                    best, bk, bp = cost, k, l + (h - l) * s / B
                    bl, bh = l, h
                    bs = s
        m = a
        if bk >= 0:
            j = b - 1
            while m <= j:
                q = min(B - 1, int(B * (cen[order[m], bk] - bl) / (bh - bl)))
                if q < bs:
                    m += 1
                else:
                    order[m], order[j] = order[j], order[m]
                    j -= 1
        if m == a or m == b:
            m = (a + b) // 2
        ref[node, 0], ref[node, 1] = used, -1
        stack.append((used, a, m))
        stack.append((used + 1, m, b))
        used += 2
    return order, box[:used].copy(), ref[:used].copy()


@njit(**J)
def _hit(ox, oy, oz, dx, dy, dz, tmax, box, ref, V, skip_glass, tm, glass, stack):
    """Nearest triangle: (t, triangle, u, v), triangle = -1 for none."""
    ix = 1 / dx if abs(dx) > 1e-12 else 1e12
    iy = 1 / dy if abs(dy) > 1e-12 else 1e12
    iz = 1 / dz if abs(dz) > 1e-12 else 1e12
    sp, best, tri, bu, bv = 0, tmax, -1, 0.0, 0.0
    node = 0
    while True:
        r0, r1 = ref[node, 0], ref[node, 1]
        if r1 >= 0:
            for i in range(r0, r0 + r1):
                e1x, e1y, e1z = V[i, 3], V[i, 4], V[i, 5]
                e2x, e2y, e2z = V[i, 6], V[i, 7], V[i, 8]
                px, py, pz = dy * e2z - dz * e2y, dz * e2x - dx * e2z, dx * e2y - dy * e2x
                det = e1x * px + e1y * py + e1z * pz
                if abs(det) < 1e-18:
                    continue
                inv = 1 / det
                tx, ty, tz = ox - V[i, 0], oy - V[i, 1], oz - V[i, 2]
                u = (tx * px + ty * py + tz * pz) * inv
                if u < 0 or u > 1:
                    continue
                qx, qy, qz = ty * e1z - tz * e1y, tz * e1x - tx * e1z, tx * e1y - ty * e1x
                v = (dx * qx + dy * qy + dz * qz) * inv
                if v < 0 or u + v > 1:
                    continue
                t = (e2x * qx + e2y * qy + e2z * qz) * inv
                if 1e-7 < t < best and not (skip_glass and glass[tm[i]]):
                    best, tri, bu, bv = t, i, u, v
                    if skip_glass:
                        return best, tri, bu, bv
        else:
            b = box[r0 + 0]
            a0, a1 = (b[0] - ox) * ix, (b[3] - ox) * ix
            b0, b1 = (b[1] - oy) * iy, (b[4] - oy) * iy
            c0, c1 = (b[2] - oz) * iz, (b[5] - oz) * iz
            lo = max(min(a0, a1), min(b0, b1), min(c0, c1), 0.0)
            hi = min(max(a0, a1), max(b0, b1), max(c0, c1), best)
            d0 = lo if lo <= hi * 1.0000001 else INF
            b = box[r0 + 1]
            a0, a1 = (b[0] - ox) * ix, (b[3] - ox) * ix
            b0, b1 = (b[1] - oy) * iy, (b[4] - oy) * iy
            c0, c1 = (b[2] - oz) * iz, (b[5] - oz) * iz
            lo = max(min(a0, a1), min(b0, b1), min(c0, c1), 0.0)
            hi = min(max(a0, a1), max(b0, b1), max(c0, c1), best)
            d1 = lo if lo <= hi * 1.0000001 else INF
            if d0 < INF or d1 < INF:
                if d0 <= d1:
                    node = r0
                    if d1 < INF:
                        stack[sp] = r0 + 1
                        sp += 1
                else:
                    node = r0 + 1
                    if d0 < INF:
                        stack[sp] = r0
                        sp += 1
                continue
        if sp == 0:
            return best, tri, bu, bv
        sp -= 1
        node = stack[sp]


# ---------------------------------------------------------------- shading

@njit(**J)
def _frame(nx, ny, nz):
    s = 1.0 if nz >= 0 else -1.0
    a = -1 / (s + nz)
    b = nx * ny * a
    return 1 + s * nx * nx * a, s * b, -s * nx, b, s + ny * ny * a, -ny


@njit(**J)
def _ggx(nh, a):
    d = nh * nh * (a * a - 1) + 1
    return a * a / (math.pi * d * d)


@njit(**J)
def _g1(c, a):
    return 2 * c / (c + math.sqrt(a * a + (1 - a * a) * c * c))


@njit(**J)
def _bsdf(m, rgb, nl, nv, nh, vh):
    """(r, g, b, pdf) of the opaque materials: diffuse + base reflection (GGX) + a clear coat."""
    rough, metal, coat = m[3], m[4], m[6]
    a = max(rough * rough, 0.0016)
    f5 = (1 - vh) ** 5
    d, g = _ggx(nh, a), _g1(nl, a) * _g1(nv, a)
    spec = d * g / (4 * nl * nv + 1e-9)
    fc = coat * (0.04 + 0.96 * f5)
    ac = 0.0064
    dc = _ggx(nh, ac)
    cs = fc * dc * _g1(nl, ac) * _g1(nv, ac) / (4 * nl * nv + 1e-9)
    pd, ps, pc = _lobes(m)
    pdf = pd * nl / math.pi + (ps * d + pc * dc) * nh / (4 * vh + 1e-9)
    a0, a1, a2 = 0.04 * (1 - metal) + rgb[0] * metal, 0.04 * (1 - metal) + rgb[1] * metal, 0.04 * (1 - metal) + rgb[2] * metal
    a0, a1, a2 = a0 + (1 - a0) * f5, a1 + (1 - a1) * f5, a2 + (1 - a2) * f5
    kd, kc = (1 - metal) / math.pi, 1 - fc
    return ((kd * (1 - a0) * rgb[0] + a0 * spec) * kc + cs, (kd * (1 - a1) * rgb[1] + a1 * spec) * kc + cs,
            (kd * (1 - a2) * rgb[2] + a2 * spec) * kc + cs, pdf)


@njit(**J)
def _lobes(m):
    pc = 0.25 * m[6]
    ps = (1 - pc) * (0.3 + 0.7 * m[4])
    return 1 - pc - ps, ps, pc


ALPHA = np.array([math.sqrt(p) % 1 for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101,
                                             103, 107, 109, 113, 127, 131, 137, 139, 149, 151, 157, 163, 167, 173, 179, 181, 191, 193, 197, 199, 211,
                                             223, 227, 229, 233, 239, 241, 251, 257, 263, 269, 271, 277, 281, 283, 293, 307, 311)])


@njit(**J)
def _rnd(px, dim, s):
    h = (px * 374761393 + dim * 668265263) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 16)) * 2246822519) & 0xFFFFFFFF
    return ((h ^ (h >> 13)) / 4294967296.0 + s * ALPHA[dim & 63]) % 1.0


@njit(parallel=True, **J)
def _render(W, H, spp, cam, box, ref, V, N, tm, tp, mats, glass, lights, sky, floor_mat, bevel, s0):
    """Sums over samples s0 .. s0 + spp: colour, squared brightness, and the first hit's colour, normal and depth (for denoising)."""
    img = np.zeros((H, W, 3))
    sq = np.zeros((H, W))
    aux = np.zeros((H, W, 7))
    nl_ = len(lights)
    for y in prange(H):
        rgb, thr, stack = np.empty(3), np.empty(3), np.empty(96, np.int64)
        for x in range(W):
            pix = y * W + x
            for s in range(s0, s0 + spp):
                jx, jy = _rnd(pix, 0, s), _rnd(pix, 1, s)
                sx, sy = (2 * (x + jx) / W - 1) * cam[12], (1 - 2 * (y + jy) / H) * cam[13]
                ox, oy, oz = cam[0], cam[1], cam[2]
                dx = cam[9] + sx * cam[3] + sy * cam[6]
                dy = cam[10] + sx * cam[4] + sy * cam[7]
                dz = cam[11] + sx * cam[5] + sy * cam[8]
                l = 1 / math.sqrt(dx * dx + dy * dy + dz * dz)
                dx, dy, dz = dx * l, dy * l, dz * l
                thr[:] = 1.0
                cr = cg = cb = 0.0
                pdf_b, spec_path, dim = 0.0, True, 2
                for depth in range(9):
                    t, i, u, v = _hit(ox, oy, oz, dx, dy, dz, INF, box, ref, V, False, tm, glass, stack)
                    # the lamps are seen only by reflected light, not by the camera
                    if depth:
                        for q in range(nl_):
                            L = lights[q]
                            dn = dx * L[9] + dy * L[10] + dz * L[11]
                            if dn >= -1e-6:
                                continue
                            tl = ((L[0] - ox) * L[9] + (L[1] - oy) * L[10] + (L[2] - oz) * L[11]) / dn
                            if tl <= 1e-5 or tl >= t:
                                continue
                            hx, hy, hz = ox + tl * dx - L[0], oy + tl * dy - L[1], oz + tl * dz - L[2]
                            a = (hx * L[3] + hy * L[4] + hz * L[5])
                            b = (hx * L[6] + hy * L[7] + hz * L[8])
                            if abs(a) > L[12] or abs(b) > L[13]:
                                continue
                            w = 1.0
                            if not spec_path:
                                pl = tl * tl / (-dn * 4 * L[12] * L[13]) / nl_
                                w = pdf_b * pdf_b / (pdf_b * pdf_b + pl * pl)
                            cr += thr[0] * L[14] * w
                            cg += thr[1] * L[15] * w
                            cb += thr[2] * L[16] * w
                    if i < 0:
                        cr += thr[0] * sky[0]
                        cg += thr[1] * sky[1]
                        cb += thr[2] * sky[2]
                        break
                    m = mats[tm[i]]
                    px, py, pz = ox + t * dx, oy + t * dy, oz + t * dz
                    w0 = 1 - u - v
                    nx = w0 * N[i, 0] + u * N[i, 3] + v * N[i, 6]
                    ny = w0 * N[i, 1] + u * N[i, 4] + v * N[i, 7]
                    nz = w0 * N[i, 2] + u * N[i, 5] + v * N[i, 8]
                    gx = V[i, 4] * V[i, 8] - V[i, 5] * V[i, 7]
                    gy = V[i, 5] * V[i, 6] - V[i, 3] * V[i, 8]
                    gz = V[i, 3] * V[i, 7] - V[i, 4] * V[i, 6]
                    l = 1 / math.sqrt(gx * gx + gy * gy + gz * gz + 1e-300)
                    gx, gy, gz = gx * l, gy * l, gz * l
                    if nx * gx + ny * gy + nz * gz < 0:       # the triangle may be listed the other way round
                        gx, gy, gz = -gx, -gy, -gz
                    l = nx * nx + ny * ny + nz * nz
                    if l < 1e-12:
                        nx, ny, nz = gx, gy, gz
                    else:
                        l = 1 / math.sqrt(l)
                        nx, ny, nz = nx * l, ny * l, nz * l
                    # soft edges: now and then take the normal of the surface found close by, as a real edge is never sharp
                    if bevel > 0 and depth < 2 and tm[i] != floor_mat and m[5] == 0:
                        r1, r2, r3 = _rnd(pix, dim, s), _rnd(pix, dim + 1, s), _rnd(pix, dim + 2, s)
                        ax, ay, az, bx, by, bz = _frame(gx, gy, gz)
                        if r3 < 0.5:
                            ux, uy, uz, ex, ey, ez, fx, fy, fz = gx, gy, gz, ax, ay, az, bx, by, bz
                        elif r3 < 0.75:
                            ux, uy, uz, ex, ey, ez, fx, fy, fz = ax, ay, az, bx, by, bz, gx, gy, gz
                        else:
                            ux, uy, uz, ex, ey, ez, fx, fy, fz = bx, by, bz, gx, gy, gz, ax, ay, az
                        rr, ph = bevel * r1, 2 * math.pi * r2
                        ca, sa = rr * math.cos(ph), rr * math.sin(ph)
                        qx = px + ca * ex + sa * fx + bevel * ux
                        qy = py + ca * ey + sa * fy + bevel * uy
                        qz = pz + ca * ez + sa * fz + bevel * uz
                        t2, i2, u2, v2 = _hit(qx, qy, qz, -ux, -uy, -uz, 2 * bevel, box, ref, V, False, tm, glass, stack)
                        if i2 >= 0 and tp[i2] == tp[i]:
                            w2 = 1 - u2 - v2
                            mx = w2 * N[i2, 0] + u2 * N[i2, 3] + v2 * N[i2, 6]
                            my = w2 * N[i2, 1] + u2 * N[i2, 4] + v2 * N[i2, 7]
                            mz = w2 * N[i2, 2] + u2 * N[i2, 5] + v2 * N[i2, 8]
                            l = mx * mx + my * my + mz * mz
                            if l > 1e-9 and mx * nx + my * ny + mz * nz > -0.3:
                                mx, my, mz = mx + nx, my + ny, mz + nz
                                l = 1 / math.sqrt(mx * mx + my * my + mz * mz)
                                nx, ny, nz = mx * l, my * l, mz * l
                    dim += 3
                    for k in range(3):
                        rgb[k] = m[k]
                    if m[7] > 0:      # wood, in the part's own way [mm]: la along it, lb across, lc through its thickness; every part from another log
                        qx, qy, qz, big = (px - m[8]) * m[17], (py - m[9]) * m[17], (pz - m[10]) * m[17], m[18]
                        la = qx * m[11] + qy * m[12] + qz * m[13]
                        lc = qx * m[14] + qy * m[15] + qz * m[16]
                        ux, uy, uz = m[12] * m[16] - m[13] * m[15], m[13] * m[14] - m[11] * m[16], m[11] * m[15] - m[12] * m[14]
                        lb = qx * ux + qy * uy + qz * uz
                        fib = .025 * math.sin(2.1 * lb + 4 * math.sin(.021 * la + big)) + .02 * math.sin(5.3 * lb + 1.7 * lc + 3 * math.sin(.013 * la))
                        if m[7] > 1.5 and abs(nx * m[14] + ny * m[15] + nz * m[16]) < .5:      # the edge of plywood: its veneers
                            g = (lc / 1.4) % 2.0
                            f = .98 if g < 1 else .7
                        elif m[7] > 1.5:                                                       # its face: a veneer peeled off a log, broad waves
                            g = lb / 26 + 1.1 * math.sin(la / 210 + big) + .55 * math.sin(lb / 43 + la / 390 + 2 * big) + .15 * math.sin(la / 47)
                            f = .97 - .13 * (g % 1.0) ** 2
                        else:                                                                  # sawn: rings round a pith beside the board, a little askew
                            wb, wc = lb - 23 * math.sin(big), lc + 55 + 25 * math.sin(3 * big) + .035 * la + 3 * math.sin(la / 130 + big)
                            g = math.sqrt(wb * wb + wc * wc) / 4.6 + .35 * math.sin(la / 90 + 2 * big) + .2 * math.sin(lb / 11 + la / 60)
                            f = 1.02 - .38 * (g % 1.0) ** 3
                        f += fib
                        for k in range(3):
                            rgb[k] *= f
                    if m[5] > 0:      # glass: mirror or refract
                        c = dx * nx + dy * ny + dz * nz
                        eta = 1 / 1.47
                        if c > 0:
                            nx, ny, nz, eta = -nx, -ny, -nz, 1.47
                        else:
                            c = -c
                        k2 = 1 - eta * eta * (1 - c * c)
                        if k2 <= 0:
                            fr = 1.0
                        else:
                            ct = math.sqrt(k2)
                            a = (eta * c - ct) / (eta * c + ct)
                            b = (c - eta * ct) / (c + eta * ct)
                            fr = .5 * (a * a + b * b)
                        if depth == 0:
                            aux[y, x, 0] += .9
                            aux[y, x, 1] += .9
                            aux[y, x, 2] += .9
                            aux[y, x, 3] += nx
                            aux[y, x, 4] += ny
                            aux[y, x, 5] += nz
                            aux[y, x, 6] += t
                        if _rnd(pix, dim, s) < fr:
                            dx, dy, dz = dx + 2 * c * nx, dy + 2 * c * ny, dz + 2 * c * nz
                        else:
                            dx = eta * dx + (eta * c - ct) * nx
                            dy = eta * dy + (eta * c - ct) * ny
                            dz = eta * dz + (eta * c - ct) * nz
                            for k in range(3):
                                thr[k] *= math.sqrt(rgb[k])
                        l = 1 / math.sqrt(dx * dx + dy * dy + dz * dz)
                        dx, dy, dz = dx * l, dy * l, dz * l
                        ox, oy, oz, spec_path = px + 1e-5 * dx, py + 1e-5 * dy, pz + 1e-5 * dz, True
                        dim += 1
                        continue
                    vx, vy, vz = -dx, -dy, -dz
                    if gx * vx + gy * vy + gz * vz < 0:
                        gx, gy, gz = -gx, -gy, -gz
                        nx, ny, nz = -nx, -ny, -nz
                    nv = nx * vx + ny * vy + nz * vz
                    if nv < 0.02:     # a soft normal must not look away from the eye
                        nx, ny, nz = nx + (0.02 - nv) * vx, ny + (0.02 - nv) * vy, nz + (0.02 - nv) * vz
                        l = 1 / math.sqrt(nx * nx + ny * ny + nz * nz)
                        nx, ny, nz = nx * l, ny * l, nz * l
                        nv = max(nx * vx + ny * vy + nz * vz, 0.01)
                    if depth == 0:
                        for k in range(3):
                            aux[y, x, k] += rgb[k]
                        aux[y, x, 3] += nx
                        aux[y, x, 4] += ny
                        aux[y, x, 5] += nz
                        aux[y, x, 6] += t
                    bx0, by0, bz0 = px + 2e-5 * gx, py + 2e-5 * gy, pz + 2e-5 * gz
                    # one lamp, one point on it
                    q = min(int(_rnd(pix, dim, s) * nl_), nl_ - 1)
                    L = lights[q]
                    a, b = (2 * _rnd(pix, dim + 1, s) - 1) * L[12], (2 * _rnd(pix, dim + 2, s) - 1) * L[13]
                    lx = L[0] + a * L[3] + b * L[6] - px
                    ly = L[1] + a * L[4] + b * L[7] - py
                    lz = L[2] + a * L[5] + b * L[8] - pz
                    d2 = lx * lx + ly * ly + lz * lz
                    dl = math.sqrt(d2)
                    lx, ly, lz = lx / dl, ly / dl, lz / dl
                    nl = nx * lx + ny * ly + nz * lz
                    cl = -(lx * L[9] + ly * L[10] + lz * L[11])
                    if nl > 0 and cl > 0 and gx * lx + gy * ly + gz * lz > 0:
                        t3, i3, _, _ = _hit(bx0, by0, bz0, lx, ly, lz, dl - 1e-4, box, ref, V, True, tm, glass, stack)
                        if i3 < 0:
                            hx, hy, hz = lx + vx, ly + vy, lz + vz
                            l = 1 / math.sqrt(hx * hx + hy * hy + hz * hz)
                            nh, vh = (nx * hx + ny * hy + nz * hz) * l, (vx * hx + vy * hy + vz * hz) * l
                            fr_, fg_, fb_, pb = _bsdf(m, rgb, nl, nv, min(max(nh, 0), 1), min(max(vh, 0), 1))
                            pl = d2 / (cl * 4 * L[12] * L[13]) / nl_
                            w = nl / pl * pl * pl / (pl * pl + pb * pb)
                            cr += thr[0] * fr_ * L[14] * w
                            cg += thr[1] * fg_ * L[15] * w
                            cb += thr[2] * fb_ * L[16] * w
                    # onwards
                    r0, r1, r2 = _rnd(pix, dim + 3, s), _rnd(pix, dim + 4, s), _rnd(pix, dim + 5, s)
                    dim += 6
                    ax, ay, az, bx, by, bz = _frame(nx, ny, nz)
                    pd, ps, pc = _lobes(m)
                    ph = 2 * math.pi * r2
                    if r0 < pd:
                        rr = math.sqrt(r1)
                        cx, cy, cz = rr * math.cos(ph), rr * math.sin(ph), math.sqrt(max(0, 1 - r1))
                        dx, dy, dz = cx * ax + cy * bx + cz * nx, cx * ay + cy * by + cz * ny, cx * az + cy * bz + cz * nz
                    else:
                        al = max(m[3] * m[3], 0.0016) if r0 < pd + ps else 0.0064
                        ct = math.sqrt((1 - r1) / (1 + (al * al - 1) * r1))
                        st = math.sqrt(max(0, 1 - ct * ct))
                        cx, cy = st * math.cos(ph), st * math.sin(ph)
                        hx, hy, hz = cx * ax + cy * bx + ct * nx, cx * ay + cy * by + ct * ny, cx * az + cy * bz + ct * nz
                        vh = vx * hx + vy * hy + vz * hz
                        dx, dy, dz = 2 * vh * hx - vx, 2 * vh * hy - vy, 2 * vh * hz - vz
                    nl = nx * dx + ny * dy + nz * dz
                    if nl <= 0 or gx * dx + gy * dy + gz * dz <= 0:
                        break
                    hx, hy, hz = dx + vx, dy + vy, dz + vz
                    l = 1 / math.sqrt(hx * hx + hy * hy + hz * hz + 1e-300)
                    nh, vh = (nx * hx + ny * hy + nz * hz) * l, (vx * hx + vy * hy + vz * hz) * l
                    fr_, fg_, fb_, pdf_b = _bsdf(m, rgb, nl, nv, min(max(nh, 0), 1), min(max(vh, 0), 1))
                    if pdf_b < 1e-9:
                        break
                    thr[0] *= fr_ * nl / pdf_b
                    thr[1] *= fg_ * nl / pdf_b
                    thr[2] *= fb_ * nl / pdf_b
                    p = max(thr[0], thr[1], thr[2])
                    if depth > 2:
                        p = min(p, 0.95)
                        if _rnd(pix, dim, s) > p:
                            break
                        thr /= p
                    dim += 1
                    ox, oy, oz, spec_path = bx0, by0, bz0, False
                # a stray bright path would leave a speck
                b = max(cr, cg, cb)
                if b > 12:
                    cr, cg, cb = cr * 12 / b, cg * 12 / b, cb * 12 / b
                img[y, x, 0] += cr
                img[y, x, 1] += cg
                img[y, x, 2] += cb
                l = .3 * cr + .6 * cg + .1 * cb
                sq[y, x] += l * l
    return img, sq, aux


# ---------------------------------------------------------------- noise and tones

@njit(parallel=True, **J)
def _atrous(c, var, alb, nor, dep, step, kc):
    """One pass of an edge-keeping blur (SVGF): stops at other normals, depths, colours and at brightness steps beyond the noise."""
    H, W, _ = c.shape
    out, vo = np.empty_like(c), np.empty_like(var)
    k1 = np.array([1 / 16, 1 / 4, 3 / 8, 1 / 4, 1 / 16])
    for y in prange(H):
        for x in range(W):
            lp = .3 * c[y, x, 0] + .6 * c[y, x, 1] + .1 * c[y, x, 2]
            sv = kc * math.sqrt(max(var[y, x], 0)) + 1e-4
            sw = r = g = b = vs = 0.0
            for j in range(-2, 3):
                yy = y + j * step
                if yy < 0 or yy >= H:
                    continue
                for i in range(-2, 3):
                    xx = x + i * step
                    if xx < 0 or xx >= W:
                        continue
                    w = k1[j + 2] * k1[i + 2]
                    if i or j:
                        dn = nor[y, x, 0] * nor[yy, xx, 0] + nor[y, x, 1] * nor[yy, xx, 1] + nor[y, x, 2] * nor[yy, xx, 2]
                        if dn <= 0:
                            continue
                        w *= dn ** 96
                        w *= math.exp(-abs(dep[y, x] - dep[yy, xx]) / (0.012 * step * dep[y, x] * .1 + 1e-6))
                        da = abs(alb[y, x, 0] - alb[yy, xx, 0]) + abs(alb[y, x, 1] - alb[yy, xx, 1]) + abs(alb[y, x, 2] - alb[yy, xx, 2])
                        w *= math.exp(-da * 30)
                        l = .3 * c[yy, xx, 0] + .6 * c[yy, xx, 1] + .1 * c[yy, xx, 2]
                        w *= math.exp(-abs(lp - l) / sv)
                    sw += w
                    r += w * c[yy, xx, 0]
                    g += w * c[yy, xx, 1]
                    b += w * c[yy, xx, 2]
                    vs += w * w * var[yy, xx]
            out[y, x, 0], out[y, x, 1], out[y, x, 2] = r / sw, g / sw, b / sw
            vo[y, x] = vs / (sw * sw)
    return out, vo


def _denoise(img, var, aux):
    img, var, aux = (np.ascontiguousarray(a, np.float64) for a in (img, var, aux))
    alb = np.maximum(aux[..., :3], 0.02)
    n = aux[..., 3:6]
    nor = n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-9)
    dep = np.where(aux[..., 6] > 0, aux[..., 6], 1e3)
    c = img / alb
    v = var / (alb.mean(2) ** 2)
    # the noise estimate itself is noisy: average it a little
    from scipy.ndimage import uniform_filter
    v = uniform_filter(v, 5)
    for k, step in enumerate((1, 2, 4, 8)):
        c, v = _atrous(*(np.ascontiguousarray(a) for a in (c, v, alb, nor, dep)), step, 3.0)
    return c * alb


def agx(rgb):
    """AgX tones (as in Blender's default view), with a little more contrast."""
    A = np.array([[.842479062253094, .0784335999999992, .0792237451477643], [.0423282422610123, .878468636469772, .0791661274605434],
                  [.0423756549057051, .0784336, .879142973793104]])
    x = np.log2(np.maximum(rgb @ A.T, 1e-10))
    x = np.clip((x + 12.47393) / (4.026069 + 12.47393), 0, 1)
    y = 15.5 * x ** 6 - 40.14 * x ** 5 + 31.96 * x ** 4 - 6.868 * x ** 3 + .4298 * x ** 2 + .1191 * x - .00232
    l = (y @ [.2126, .7152, .0722])[..., None]
    y, l = np.maximum(y, 0) ** 1.18, np.maximum(l, 0)
    y = l ** 1.18 + 1.18 * (y - l ** 1.18)
    B = np.array([[1.19687900512017, -.0980208811401368, -.0990297440797205], [-.0528968517574562, 1.15190312990417, -.0989611768448433],
                  [-.0529716355144438, -.0980434501171241, 1.15107367264116]])
    return np.clip(np.maximum(y, 0) @ B.T, 0, 1)


def warm():
    """Compile once in the background (a minute after an update), so that the first photograph does not wait for it."""
    P = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
    F = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    cam = np.array([3, 3, 3, -.7, .7, 0, -.4, -.4, .8, -.58, -.58, -.58, .2, .15], float)
    lamp = np.array([[0, 0, 5, 1, 0, 0, 0, 1, 0, 0, 0, -1, 1, 1, 5, 5, 5]], float)
    render(P, P, F, np.zeros(4, int), np.zeros(4, int), np.array([[.5, .5, .5, .5] + [0] * 15], float), cam, lamp, np.ones(3), (16, 12), 16)


def render(P, N, F, tri_mat, tri_part, mats, cam, lights, sky, size, samples, bevel=0.0, floor_mat=-1, exposure=0.0, noise=0.08, seconds=40):
    """P, N: points and normals, F: triangles, mats: rows [r, g, b, rough, metal, glass, coat, wood (2 = plywood), 3 its origin, 3 its long way, 3 through its thickness, mm per unit, a number of
    its own], cam: _camera(), lights: _light() rows.
    Goes on in rounds until the mean noise is below `noise`, `samples` are reached or the time is up. -> (8-bit image, info)"""
    import time
    t0 = time.time()
    T = P[F]
    lo, hi = T.min(1), T.max(1)
    order, box, ref = _build(*(np.ascontiguousarray(a, np.float64) for a in (lo, hi, (lo + hi) / 2)), 4)
    T = T[order]
    V = np.concatenate([T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]], 1).astype(np.float64)
    M = N[F][order].reshape(-1, 9).astype(np.float64)
    tm, tp = np.asarray(tri_mat)[order], np.asarray(tri_part)[order]
    W, H = size
    f8, i8 = (lambda a: np.ascontiguousarray(a, np.float64)), (lambda a: np.ascontiguousarray(a, np.int64))
    # exactly one signature: any other type or memory layout would compile for a minute again
    args = (int(W), int(H), 1, f8(cam), f8(box), i8(ref), f8(V), f8(M), i8(tm), i8(tp), f8(mats), np.ascontiguousarray(mats[:, 5] > 0),
            f8(lights), f8(sky), int(floor_mat), float(bevel))
    img = sq = aux = 0
    n, step = 0, 16
    while n < samples:
        k = min(step, samples - n)
        a, b, c = _render(*args[:2], k, *args[3:], n)
        img, sq, aux, n = img + a, sq + b, aux + c, n + k
        mean = img / n
        l = mean @ [.3, .6, .1]
        var = np.maximum(sq / n - l * l, 0) / max(n - 1, 1)
        err = float(np.mean(np.sqrt(var) / (l + .05)))
        if err < noise or time.time() - t0 > seconds:
            break
    out = _denoise(mean, var, aux / n)
    out = agx(out * 2 ** exposure)
    return (out * 255 + .5).astype(np.uint8), {"samples": n, "noise": round(err, 4), "seconds": round(time.time() - t0, 1), "triangles": len(F)}
