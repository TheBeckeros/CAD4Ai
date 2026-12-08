"""A mesh as a scaffold for a clean form (skill cad-form, phase "concept from a picture or a generated mesh").

A generated or scanned mesh (STL / OBJ / GLB from an image-to-3D service, a sculpt) is never the product: it has soft
edges, wavy flats and no B-rep. Its sections are good guides though: slice it at stations along an axis, fit one
superellipse station to each, and build the real body with form.Loft from those numbers.

    cad4ai form sections concept.stl --axis x --n 9 --fit
"""
import numpy as np

AX = {"x": (0, 1, 2), "y": (1, 0, 2), "z": (2, 0, 1)}   # axis index, section u, section v (as form.AXES)


def fit_superellipse(u, v):
    """(cu, cv, a, b, n, rms) of the superellipse that best fits section points (u, v): centre and half sizes from the
    extent, exponent n by a search over 2..8 (rms of the implicit residual)."""
    cu, cv = (u.max() + u.min()) / 2, (v.max() + v.min()) / 2
    a, b = (u.max() - u.min()) / 2, (v.max() - v.min()) / 2
    if a <= 0 or b <= 0:
        return None
    x, y = np.abs((u - cu) / a), np.abs((v - cv) / b)
    best = None
    for n in np.arange(2.0, 8.01, 0.1):
        r = (x ** n + y ** n) ** (1 / n) - 1
        rms = float(np.sqrt((r ** 2).mean()))
        if best is None or rms < best[1]:
            best = (round(float(n), 1), rms)
    return cu, cv, a, b, best[0], best[1]


def _outline(u, v, n=200):
    """The outer outline of section points: their convex hull resampled evenly (a shell's cavity, inner walls and
    loose parts inside drop out). A concave section (a waist across the section) is bridged: its rms shows it."""
    from scipy.spatial import ConvexHull
    pts = np.stack([u, v], -1)
    if len(pts) < 4:
        return u, v
    h = pts[ConvexHull(pts).vertices]
    h = np.vstack([h, h[:1]])
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(h, axis=0), axis=1))])
    t = np.linspace(0, L[-1], n, endpoint=False)
    return np.interp(t, L, h[:, 0]), np.interp(t, L, h[:, 1])


def sections(path, axis="x", n=9, fit=True):
    import trimesh
    m = trimesh.load(path, force="mesh")
    ia, iu, iv = AX[axis]
    lo, hi = m.bounds[0][ia], m.bounds[1][ia]
    L = hi - lo
    normal = np.zeros(3)
    normal[ia] = 1
    rows = []
    for k in range(n):
        s = lo + L * (0.03 + 0.94 * k / max(n - 1, 1))
        origin = np.zeros(3)
        origin[ia] = s
        seg = trimesh.intersections.mesh_plane(m, normal, origin)
        if not len(seg):
            continue
        P = seg.reshape(-1, 3)
        u, v = _outline(P[:, iu], P[:, iv])
        row = {"s": round(float(s), 2), "points": int(len(P))}
        if fit:
            f = fit_superellipse(u, v)
            if f:
                cu, cv, a, b, ne, rms = f
                row.update({"a": round(a, 2), "b": round(b, 2), "n": ne, "dy": round(cu, 2), "dz": round(cv, 2),
                            "rms": round(rms, 3)})
        rows.append(row)
    code = None
    if fit and rows:
        code = "F.Loft([" + ", ".join(f"F.St({r['s']}, {r['a']}, {r['b']}, {r['n']}, dy={r['dy']}, dz={r['dz']})"
                                      for r in rows if "a" in r) + f"], axis=\"{axis}\")"
    return {"ok": True, "mesh": path, "axis": axis, "length": round(float(L), 2), "ends": [round(float(lo), 2), round(float(hi), 2)],
            "stations": rows, "loft_code": code,
            "read": "rms < 0.03: the section is a clean superellipse; larger = a section with a flat, a notch or an "
                    "asymmetric bulge: model it with a profile_wire or an extra station. Round the numbers, check the "
                    "proportions against the brief, and treat the mesh only as a guide"}
