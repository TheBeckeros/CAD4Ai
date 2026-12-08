"""Numbers about form, so Claude does not judge surfaces blind (skill cad-form). Every function returns a short dict.

  continuity(step, part)        every edge between two faces: G1 angle, G2 curvature gap, class crease/G0/G1/G2
  curvature(step, part)         per face: smallest radius, mixed Gaussian sign (waviness), flat share
  fairness(step, part, plane)   curves (freeform edges, or the section in a plane): curvature extrema, inflections,
                                fairing energy, log-aesthetic straightness
  draft(step, part, pull, min)  faces with less draft than min against the pull direction
  metrics(step, part)           "is it still a box?": freeform share, radii, faces, silhouette roundness, proportions
  silhouette(step, part, ref)   IoU of the model's silhouette against a reference picture (sketch, photo) + diff PNG
  render(step, part)            one PNG: three silhouettes with a scale, iso shaded, iso zebra, top zebra

Zebra reading (as in Rhino / Alias): stripes broken = G0 (a kink), stripes meet with a corner = G1 (a fillet),
stripes flow on = G2. Edges are the primary signal for Claude; pictures confirm.
"""
import math
import os

import numpy as np

from . import core

CREASE_DEG = 15.0   # angle above which an edge is a deliberate sharp edge, not a failed blend


# ---------------------------------------------------------------- helpers

def _parts(step, part):
    model = core.load(step)
    inst = core.find(model, [part]) if part else list(model)
    if not part:   # the biggest custom parts: a product shell, not its screws
        inst = sorted([i for i in inst if i.type not in ("fastener", "bearing", "purchased", "electrical")],
                      key=lambda i: -core.props(i.shape)[0])[:3] or inst[:1]
    return inst


def _surf(face):
    from OCP.BRep import BRep_Tool
    return BRep_Tool.Surface_s(face)


def _reversed(face):
    from OCP.TopAbs import TopAbs_REVERSED
    return face.Orientation() == TopAbs_REVERSED


def _ftype(face):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType
    t = BRepAdaptor_Surface(face).GetType()
    names = {GeomAbs_SurfaceType.GeomAbs_Plane: "plane", GeomAbs_SurfaceType.GeomAbs_Cylinder: "cylinder",
             GeomAbs_SurfaceType.GeomAbs_Cone: "cone", GeomAbs_SurfaceType.GeomAbs_Sphere: "sphere",
             GeomAbs_SurfaceType.GeomAbs_Torus: "torus", GeomAbs_SurfaceType.GeomAbs_BSplineSurface: "bspline",
             GeomAbs_SurfaceType.GeomAbs_BezierSurface: "bezier",
             GeomAbs_SurfaceType.GeomAbs_SurfaceOfRevolution: "revolution",
             GeomAbs_SurfaceType.GeomAbs_SurfaceOfExtrusion: "extrusion",
             GeomAbs_SurfaceType.GeomAbs_OffsetSurface: "offset"}
    return names.get(t, "other")


def _props_at(face, pnt):
    """(normal, kmax, kmin, dmax, dmin, umbilic) of a face at the point nearest to pnt; normal points out of the
    solid, curvatures signed against it (convex < 0 in OCCT's sign: we flip so convex > 0)."""
    from OCP.GeomLProp import GeomLProp_SLProps
    from OCP.ShapeAnalysis import ShapeAnalysis_Surface
    s = _surf(face)
    uv = ShapeAnalysis_Surface(s).ValueOfUV(pnt, 1e-6)
    pr = GeomLProp_SLProps(s, uv.X(), uv.Y(), 2, 1e-7)
    if not pr.IsNormalDefined():
        return None
    n = pr.Normal()
    sg = -1.0 if _reversed(face) else 1.0
    nv = np.array([n.X(), n.Y(), n.Z()]) * sg
    if not pr.IsCurvatureDefined():
        return nv, 0.0, 0.0, None, None, True
    kmax, kmin = pr.MaxCurvature() * -sg, pr.MinCurvature() * -sg
    if pr.IsUmbilic():
        return nv, kmax, kmin, None, None, True
    from OCP.gp import gp_Dir
    d1, d2 = gp_Dir(), gp_Dir()
    pr.CurvatureDirections(d1, d2)
    return nv, kmax, kmin, np.array([d1.X(), d1.Y(), d1.Z()]), np.array([d2.X(), d2.Y(), d2.Z()]), False


def _normal_curv(p, d):
    """Normal curvature of a surface point (from _props_at) along the unit tangent direction d (Euler)."""
    nv, kmax, kmin, dmax, _, umb = p
    if umb or dmax is None:
        return 0.5 * (kmax + kmin)
    c = float(np.dot(d, dmax))
    c2 = min(1.0, c * c)
    return kmax * c2 + kmin * (1 - c2)


def _edge_faces(shape):
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.TopoDS import TopoDS
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape, TopAbs_EDGE, TopAbs_FACE, m)
    out = []
    for i in range(1, m.Extent() + 1):
        e = TopoDS.Edge_s(m.FindKey(i))
        fl = [TopoDS.Face_s(f) for f in m.FindFromIndex(i)]
        uniq = []
        for f in fl:
            if not any(f.IsSame(g) for g in uniq):
                uniq.append(f)
        out.append((e, uniq))
    return out


def _size(shape):
    b = core.bbox(shape, False) or [0, 0, 0, 1, 1, 1]
    return max(b[3] - b[0], b[4] - b[1], b[5] - b[2]) or 1.0


def _r(x, n=2):
    return None if x is None or not math.isfinite(x) else round(float(x), n)


# ---------------------------------------------------------------- continuity

def visible_faces(shape, n=3):
    """Faces of the outside (A-surface): from some sample point a ray along the outward normal leaves the part
    without hitting it again. The inside of a shell, a cavity or a pocket floor seen only through a hole is not."""
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
    it = IntCurvesFace_ShapeIntersector()
    it.Load(shape, 1e-6)
    eps = 1e-3 * _size(shape)
    c = np.array(core.props(shape)[2])
    out = []
    for f in core.faces(shape):
        vis = False
        for p in _face_samples(f, n) or []:
            pr = _props_at(f, p)
            if pr is None:
                continue
            nv = pr[0]
            if np.dot(nv, np.array([p.X(), p.Y(), p.Z()]) - c) < 0:   # faces the inside: a shell's cavity side
                continue
            o = gp_Pnt(p.X() + nv[0] * eps, p.Y() + nv[1] * eps, p.Z() + nv[2] * eps)
            it.Perform(gp_Lin(o, gp_Dir(*nv)), 0.0, 1e9)
            if it.IsDone() and it.NbPnt() == 0:
                vis = True
                break
        if vis:
            out.append(f)
    return out


def edge_continuity(shape, samples=9, g1_tol=1.0, g2_tol=0.15, outside_only=True):
    """Per edge between two different faces: worst G1 angle (deg), worst relative G2 gap of the normal curvature
    across the edge, class. A degenerate or seam edge (one face) is skipped; with outside_only only edges between
    two outside (A-surface) faces count."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRep import BRep_Tool
    size = _size(shape)
    kref = 1.0 / size   # curvature small against the part counts as flat
    vis = visible_faces(shape) if outside_only else None
    rows = []
    for k, (e, fl) in enumerate(_edge_faces(shape)):
        if len(fl) != 2 or BRep_Tool.Degenerated_s(e):
            continue
        if vis is not None and not all(any(f.IsSame(g) for g in vis) for f in fl):
            continue
        c = BRepAdaptor_Curve(e)
        a, b = c.FirstParameter(), c.LastParameter()
        ang, gap, at, ks = 0.0, 0.0, None, (0.0, 0.0)
        ok = 0
        for j in range(samples):
            t = a + (b - a) * (j + 0.5) / samples
            p = c.Value(t)
            tv = c.DN(t, 1)
            tan = np.array([tv.X(), tv.Y(), tv.Z()])
            if np.linalg.norm(tan) < 1e-12:
                continue
            tan /= np.linalg.norm(tan)
            p1, p2 = _props_at(fl[0], p), _props_at(fl[1], p)
            if p1 is None or p2 is None:
                continue
            ok += 1
            cosang = float(np.clip(np.dot(p1[0], p2[0]), -1, 1))
            g1 = math.degrees(math.acos(cosang))
            cross = np.cross(p1[0], tan)
            cross /= (np.linalg.norm(cross) or 1)
            k1, k2 = _normal_curv(p1, cross), _normal_curv(p2, cross)
            g2 = abs(k1 - k2) / max(abs(k1), abs(k2), kref)
            if g1 > ang or (g1 >= ang - 1e-9 and g2 > gap):
                at = (p.X(), p.Y(), p.Z())
            ang, gap = max(ang, g1), max(gap, g2)
            if g2 >= gap - 1e-12:
                ks = (k1, k2)
        if not ok:
            continue
        cls = "crease" if ang > CREASE_DEG else "G0" if ang > g1_tol else "G1" if gap > g2_tol else "G2"
        rows.append({"edge": k, "class": cls, "g1_deg": _r(ang), "g2_gap_pct": _r(100 * gap, 1),
                     "radius_across": [_r(1 / x, 1) if abs(x) > 1e-9 else None for x in ks],
                     "faces": [_ftype(fl[0]), _ftype(fl[1])], "length": _r(c.Value(a).Distance(c.Value(b)), 1),
                     "at": [_r(v, 2) for v in at] if at else None})
    return rows


def continuity(step, part=None, samples=9, g1_tol=1.0, g2_tol=0.15, top=12):
    out = {"ok": True, "tolerances": {"G1_deg": g1_tol, "G2_gap_pct": 100 * g2_tol, "crease_deg": CREASE_DEG},
           "parts": []}
    sev = {"G0": 3, "G1": 2, "crease": 1, "G2": 0}
    for inst in _parts(step, part):
        rows = edge_continuity(inst.shape, samples, g1_tol, g2_tol)
        cnt = {k: sum(1 for r in rows if r["class"] == k) for k in ("crease", "G0", "G1", "G2")}
        worst = sorted(rows, key=lambda r: (-sev[r["class"]], -(r["g1_deg"] or 0) if r["class"] == "G0" else
                                            -(r["g2_gap_pct"] or 0)))
        out["parts"].append({"part": inst.name, "edges": len(rows), "classes": cnt,
                             "smooth_share": _r((cnt["G1"] + cnt["G2"]) / max(1, len(rows) - cnt["crease"]), 2),
                             "worst": [r for r in worst if r["class"] in ("G0", "G1")][:top]})
    out["read"] = ("G0 = kink in a surface meant to be smooth (fix the blend); G1 = tangent but the curvature jumps "
                   "(every fillet; visible as a highlight break on glossy parts); G2 = curvature continuous; "
                   "crease = a deliberate sharp edge")
    return out


# ---------------------------------------------------------------- curvature

def _face_samples(face, n=7):
    """Points inside a face on an n x n grid of its (u, v) box."""
    from OCP.BRepTools import BRepTools
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.gp import gp_Pnt2d
    from OCP.TopAbs import TopAbs_IN
    u0, u1, v0, v1 = BRepTools.UVBounds_s(face)
    s = _surf(face)
    pts = []
    for i in range(n):
        for j in range(n):
            u, v = u0 + (u1 - u0) * (i + 0.5) / n, v0 + (v1 - v0) * (j + 0.5) / n
            if BRepClass_FaceClassifier(face, gp_Pnt2d(u, v), 1e-7).State() == TopAbs_IN:
                pts.append(s.Value(u, v))
    return pts


def curvature(step, part=None, n=7, top=10):
    out = {"ok": True, "parts": []}
    for inst in _parts(step, part):
        size = _size(inst.shape)
        faces = []
        for k, f in enumerate(core.faces(inst.shape)):
            ks, gs = [], []
            for p in _face_samples(f, n):
                pr = _props_at(f, p)
                if pr is None:
                    continue
                ks.append(max(abs(pr[1]), abs(pr[2])))
                gs.append(pr[1] * pr[2])
            if not ks:
                continue
            kmax = max(ks)
            g = np.array(gs)
            thr = (0.02 / size) ** 2
            mixed = bool((g > thr).any() and (g < -thr).any())
            faces.append({"face": k, "type": _ftype(f), "min_radius": _r(1 / kmax, 2) if kmax > 1e-9 else None,
                          "mixed_gauss": mixed, "kvar": _r(float(np.std(ks) * size), 3)})
        free = [f for f in faces if f["type"] in ("bspline", "bezier", "revolution", "extrusion", "offset", "other")]
        rads = [f["min_radius"] for f in faces if f["min_radius"]]
        out["parts"].append({
            "part": inst.name, "faces": len(faces), "freeform_faces": len(free),
            "min_radius": min(rads) if rads else None,
            "wavy_faces": [f for f in free if f["mixed_gauss"]][:top],
            "tightest": sorted([f for f in faces if f["min_radius"]], key=lambda f: f["min_radius"])[:top]})
    out["read"] = ("min_radius = the tightest bend of a face; mixed_gauss on a freeform face that should be domed = "
                   "a dent or a wave (saddle and dome mixed); kvar = how much the curvature changes over the face "
                   "(relative to the part size)")
    return out


# ---------------------------------------------------------------- fairness

def curve_fairness(edge_or_pts, plane_normal=None, samples=200):
    """Fairness numbers of one curve (a cq/OCP edge or an Nx3 point polyline): curvature extrema, inflections (only
    with plane_normal: the curve lies in that plane), fairing energy L^3 * int (dk/ds)^2 ds, and the R^2 of a
    straight log-curvature graph on each monotone stretch (log-aesthetic curves: Harada, Miura; 1 = ideal)."""
    if hasattr(edge_or_pts, "wrapped") or hasattr(edge_or_pts, "TShape"):
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        e = getattr(edge_or_pts, "wrapped", edge_or_pts)
        c = BRepAdaptor_Curve(e)
        a, b = c.FirstParameter(), c.LastParameter()
        P = np.array([[c.Value(t).X(), c.Value(t).Y(), c.Value(t).Z()] for t in np.linspace(a, b, samples)])
    else:
        P = np.asarray(edge_or_pts, float)
    d = np.diff(P, axis=0)
    seg = np.linalg.norm(d, axis=1)
    keep = seg > 1e-9
    if keep.sum() < 5:
        return None
    if plane_normal is None and len(P) > 3:   # a planar curve gets a signed curvature (inflections) by itself
        Q = P - P.mean(0)
        _, sv, vt = np.linalg.svd(Q, full_matrices=False)
        if sv[2] < 1e-4 * max(sv[0], 1e-12) * len(P) ** 0.5 and sv[1] > 1e-3 * sv[0]:
            plane_normal = vt[2]
    s = np.concatenate([[0], np.cumsum(seg)])
    L = s[-1]
    # discrete curvature by the turning of the tangent between neighbours (robust for any parametrisation)
    T = d / np.maximum(seg[:, None], 1e-12)
    cr = np.cross(T[:-1], T[1:])
    turn = np.arctan2(np.linalg.norm(cr, axis=1), np.clip((T[:-1] * T[1:]).sum(1), -1, 1))
    ds = 0.5 * (seg[:-1] + seg[1:])
    k = turn / np.maximum(ds, 1e-12)
    if plane_normal is not None:
        k = k * np.sign((cr @ np.asarray(plane_normal, float)) + 1e-15)
    sm = np.convolve(k, np.ones(5) / 5, mode="same")   # the polyline's own noise is not a wiggle
    kabs = np.abs(sm)
    if kabs.max() * L < 0.05:   # practically straight
        return {"length": _r(L, 1), "straight": True}
    dk = np.diff(sm)
    tol = 0.02 * kabs.max()
    sig = np.sign(np.where(np.abs(dk) < tol * 0.05, 0, dk))
    nz = np.nonzero(sig)[0]
    ext = [int(nz[i + 1]) for i in range(len(nz) - 1) if sig[nz[i]] != sig[nz[i + 1]]]
    # ripples: extremum pairs whose curvature differs by < 10 % of the range (a wave on a calm curve); the large
    # extrema are the form itself (a superellipse has 8: four corners, four flanks)
    vals = [float(sm[i]) for i in ext]
    rng_k = float(sm.max() - sm.min()) or 1.0
    ripples = 0
    while len(vals) > 1:
        dif = [abs(vals[i] - vals[i + 1]) for i in range(len(vals) - 1)]
        j = int(np.argmin(dif))
        if dif[j] >= 0.1 * rng_k:
            break
        del vals[j:j + 2]
        ripples += 1
    extrema = len(vals)
    infl = None
    if plane_normal is not None:
        ks = np.sign(np.where(np.abs(sm) < tol, 0, sm))
        ks = ks[ks != 0]
        infl = int((np.diff(ks) != 0).sum())
    sm_s = 0.5 * (s[1:-1][1:] + s[1:-1][:-1])
    energy = float(((np.diff(sm) / np.maximum(np.diff(s[1:-1]), 1e-12)) ** 2 * np.diff(sm_s, prepend=sm_s[0])).sum())
    # log-aesthetic: on a monotone stretch, log(rho) against log(ds/dlog(rho)) is a straight line
    r2s = []
    rho = 1 / np.maximum(kabs, 1e-12)
    lr = np.log(rho)
    edges_ = [0] + [i + 1 for i in range(len(dk) - 1) if np.sign(dk[i]) != np.sign(dk[i + 1]) and dk[i] != 0] + [len(sm)]
    for i0, i1 in zip(edges_, edges_[1:]):
        if i1 - i0 < 12:
            continue
        x = lr[i0:i1]
        dlr = np.gradient(x)
        mask = np.abs(dlr) > 1e-6
        if mask.sum() < 8:
            continue
        y = np.log(np.maximum(ds[i0:i1][mask] / np.abs(dlr[mask]), 1e-12))
        xx = x[mask]
        if np.ptp(xx) < 0.1:
            continue
        A = np.vstack([xx, np.ones_like(xx)]).T
        coef, res, *_ = np.linalg.lstsq(A, y, rcond=None)
        ss = ((y - y.mean()) ** 2).sum()
        r2s.append(1 - (res[0] / ss if len(res) and ss > 0 else 0))
    return {"length": _r(L, 1), "straight": False, "curvature_extrema": extrema, "ripples": ripples, "inflections": infl,
            "min_radius": _r(1 / kabs.max(), 2), "energy": _r(energy * L ** 3, 1),
            "lac_r2": _r(min(r2s), 3) if r2s else None}


def _section_wires(shape, plane):
    """Edges of the section of a shape by "Z=10" / "X=0" / "Y=-5"."""
    import cadquery as cq
    axis, val = plane.replace(" ", "").upper().split("=")
    val = float(val)
    n = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[axis]
    b = core.bbox(shape, False)
    m = 4 * _size(shape)
    c = [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2]
    c["XYZ".index(axis)] = val
    face = cq.Face.makePlane(m, m, cq.Vector(*c), cq.Vector(*n))
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    sec = BRepAlgoAPI_Section(shape, face.wrapped)
    sec.Build()
    return cq.Shape.cast(sec.Shape()).Edges(), n


def fairness(step, part=None, plane=None, top=12):
    """Fairness of the freeform edges of a part (plane=None) or of the outline cut by a plane ("Z=10")."""
    out = {"ok": True, "parts": []}
    for inst in _parts(step, part):
        import cadquery as cq
        shape = cq.Shape.cast(inst.shape)
        if plane:
            edges, pn = _section_wires(inst.shape, plane)
        else:   # freeform edges of the outside faces (the cavity of a shell repeats them)
            vis = [cq.Face(f) for f in visible_faces(inst.shape)]
            seen, edges = [], []
            for f in vis:
                for e in f.Edges():
                    if e.geomType() in ("BSPLINE", "BEZIER", "OFFSET", "OTHER") and not any(e.isSame(g) for g in seen):
                        seen.append(e)
                        edges.append(e)
            pn = None
        rows = []
        for k, e in enumerate(edges):
            if e.Length() < 0.02 * _size(inst.shape):
                continue
            f = curve_fairness(e, pn)
            if f and not f.get("straight"):
                c = e.Center()
                rows.append({"curve": k, **f, "at": [_r(c.x, 1), _r(c.y, 1), _r(c.z, 1)]})
        bad = sorted(rows, key=lambda r: (-(r["ripples"] or 0), -(r["curvature_extrema"] or 0)))
        out["parts"].append({"part": inst.name, "curves": len(rows), "plane": plane,
                             "wiggly": sum(1 for r in rows if (r["ripples"] or 0) > 0), "worst": bad[:top]})
    out["read"] = ("ripples: small waves in the curvature (wiggle from hand-picked points or uneven stations: use "
                   "form.fair_curve smooth=..., fewer / smoother stations); 0 is fair. curvature_extrema: the large "
                   "ones that make the form (an open span 0-2, a closed superellipse 8). inflections: S-bends. "
                   "lac_r2 near 1 = log-aesthetic (clothoid-like) stretches; energy: lower is calmer, compare versions")
    return out


# ---------------------------------------------------------------- draft

def draft(step, part=None, pull=(0, 0, 1), min_deg=1.0, n=5, top=12):
    pull = np.asarray(pull, float)
    pull /= np.linalg.norm(pull)
    out = {"ok": True, "pull": pull.tolist(), "min_deg": min_deg, "parts": []}
    for inst in _parts(step, part):
        bad, area_bad, area = [], 0.0, 0.0
        import cadquery as cq
        for k, f in enumerate(core.faces(inst.shape)):
            a = cq.Face(f).Area()
            area += a
            angs = []
            for p in _face_samples(f, n):
                pr = _props_at(f, p)
                if pr is not None:
                    angs.append(math.degrees(math.asin(float(np.clip(np.dot(pr[0], pull), -1, 1)))))
            if not angs:
                continue
            worst = min(angs, key=abs)
            if abs(worst) < min_deg:
                area_bad += a
                c = cq.Face(f).Center()
                bad.append({"face": k, "type": _ftype(f), "draft_deg": _r(worst, 2), "area": _r(a, 1),
                            "at": [_r(c.x, 1), _r(c.y, 1), _r(c.z, 1)]})
        out["parts"].append({"part": inst.name, "faces_under_min": len(bad),
                             "area_share_under_min": _r(area_bad / area if area else 0, 3),
                             "worst": sorted(bad, key=lambda r: -r["area"])[:top]})
    out["read"] = "draft_deg 0 = a wall parallel to the pull (sticks in the mould); moulding needs >= 1 deg (2-3 better)"
    return out


# ---------------------------------------------------------------- silhouettes and metrics

VIEWS = {"front": ((0, -1, 0), (1, 0, 0), (0, 0, 1)), "top": ((0, 0, 1), (1, 0, 0), (0, 1, 0)),
         "right": ((1, 0, 0), (0, 1, 0), (0, 0, 1))}


def _mesh_all(insts):
    Vs, Ts, off = [], [], 0
    for i in insts:
        V, T = core.mesh(i.shape)
        Vs.append(V)
        Ts.append(T + off)
        off += len(V)
    return np.vstack(Vs), np.vstack(Ts)


def silhouette_mask(V, T, view, px=400, pad=4):
    """Binary mask (H x W numpy) of the projection of a mesh in a view, and mm per pixel."""
    from PIL import Image, ImageDraw
    _, ux, uy = VIEWS[view]
    P = np.stack([V @ np.array(ux, float), V @ np.array(uy, float)], -1)
    lo, hi = P.min(0), P.max(0)
    sc = (px - 2 * pad) / max(hi - lo)
    W, H = int((hi[0] - lo[0]) * sc) + 2 * pad, int((hi[1] - lo[1]) * sc) + 2 * pad
    img = Image.new("L", (max(W, 1), max(H, 1)), 0)
    dr = ImageDraw.Draw(img)
    Q = (P - lo) * sc + pad
    Q[:, 1] = H - Q[:, 1]
    for t in T:
        dr.polygon([tuple(Q[t[0]]), tuple(Q[t[1]]), tuple(Q[t[2]])], fill=255)
    return np.array(img) > 127, 1 / sc


def _outline(mask):
    """The longest outline polyline of a mask (pixel coords), from contourpy."""
    import contourpy
    g = contourpy.contour_generator(z=mask.astype(float))
    lines = g.lines(0.5)
    if not lines:
        return None
    return max(lines, key=len)


def outline_stats(mask, mmpx):
    """Roundness numbers of a silhouette: fill of its bounding box (box 1.0, ellipse 0.785), share of the outline
    that is straight, sharp corners, aspect."""
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    w, h = np.ptp(xs) + 1, np.ptp(ys) + 1
    fill = mask.sum() / float(w * h)
    line = _outline(mask)
    straight, corners = None, None
    if line is not None and len(line) > 20:
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
        step = max(2.0, L[-1] / 240)
        si = np.arange(0, L[-1], step)
        pts = np.stack([np.interp(si, L, line[:, 0]), np.interp(si, L, line[:, 1])], -1)
        d = np.diff(pts, axis=0)
        ang = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
        turn = np.abs(np.diff(ang))
        turn_s = np.convolve(turn, np.ones(3), mode="same")
        straight = float((turn_s < math.radians(2.5)).mean())
        # a corner: the direction turns > 40 deg within +-3 samples (~2.5 % of the outline), one per +-6 samples
        k = 3
        a2 = np.r_[ang[-k:], ang, ang[:k]] if len(ang) > 2 * k else ang
        big = np.abs(a2[2 * k:] - a2[:-2 * k]) if len(a2) > 2 * k else np.zeros(0)
        peaks = []
        for i in np.argsort(-big):
            if big[i] < math.radians(40):
                break
            if all(min(abs(i - j), len(big) - abs(i - j)) > 6 for j in peaks):
                peaks.append(int(i))
        corners = len(peaks)
    return {"aspect": _r(w / h, 3), "box_fill": _r(fill, 3), "straight_share": _r(straight, 2),
            "sharp_corners": corners, "size_mm": [_r(w * mmpx, 1), _r(h * mmpx, 1)]}


def _nice_ratio(x):
    best = min(((a, b) for a in range(1, 9) for b in range(1, 9)), key=lambda ab: abs(ab[0] / ab[1] - x))
    return f"{best[0]}:{best[1]}"


def metrics(step, part=None):
    """'Not a box' numbers of the main part(s): freeform area share, faces, distinct radii, silhouette roundness in
    three views, proportions of the envelope."""
    import cadquery as cq
    from . import form
    insts = _parts(step, part)
    out = {"ok": True, "parts": []}
    for inst in insts:
        st = form.stats(cq.Shape.cast(inst.shape))
        V, T = core.mesh(inst.shape)
        views = {}
        for v in VIEWS:
            m, mmpx = silhouette_mask(V, T, v, 360)
            views[v] = outline_stats(m, mmpx)
        b = core.bbox(inst.shape)
        L = sorted([b[3] - b[0], b[4] - b[1], b[5] - b[2]], reverse=True)
        flags = []
        if st["plane_share"] > 0.6:
            flags.append(f"{int(100 * st['plane_share'])} % of the area is flat")
        if st["freeform_share"] < 0.2 and st["faces"] > 6:
            flags.append("almost no freeform surface: the form comes from fillets, not from the main surfaces")
        boxy = [v for v, s in views.items() if s and s["box_fill"] and s["box_fill"] > 0.93 and (s["straight_share"] or 0) > 0.6]
        if boxy:
            flags.append("silhouette reads as a rectangle in " + ", ".join(boxy))
        if len(st["radii"]) > 5:
            flags.append(f"{len(st['radii'])} different fillet radii: keep a hierarchy of 2-3 (big / medium / small)")
        out["parts"].append({"part": inst.name, **{k: st[k] for k in ("faces", "freeform_share", "plane_share", "radii")},
                             "proportions": {"sizes_mm": [_r(x, 1) for x in L],
                                             "L:W": _nice_ratio(L[0] / L[1]) if L[1] else None,
                                             "W:H": _nice_ratio(L[1] / L[2]) if L[2] else None},
                             "silhouettes": views, "flags": flags})
    out["read"] = ("box_fill: rectangle 1.0, superellipse n=3 ~0.9, ellipse 0.785. straight_share: part of the "
                   "outline without curvature. A soft product has freeform_share > 0.5 and 2-3 radii.")
    return out


def silhouette(step, ref, view="front", part=None, px=360):
    """Compare the model's silhouette with a reference picture (a dark shape on a light background: a canvas
    export, a photo cut-out). Both are scaled to their own bounding box; returns IoU, aspect of both, a diff PNG
    (grey both, blue model only, red reference only)."""
    from PIL import Image
    insts = _parts(step, part)
    V, T = _mesh_all(insts)
    m, _ = silhouette_mask(V, T, view, px)
    im = Image.open(ref).convert("L")
    a = np.array(im)
    r = a < (a.mean() * 0.7 if a.mean() > 60 else 128)

    def crop(x):
        ys, xs = np.nonzero(x)
        return x[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    mc, rc = crop(m), crop(r)
    S = (256, 256)
    A = np.array(Image.fromarray((mc * 255).astype(np.uint8)).resize(S)) > 127
    B = np.array(Image.fromarray((rc * 255).astype(np.uint8)).resize(S)) > 127
    iou = float((A & B).sum() / max(1, (A | B).sum()))
    rgb = np.full(S + (3,), 255, np.uint8)
    rgb[A & B] = (150, 150, 150)
    rgb[A & ~B] = (60, 110, 220)
    rgb[~A & B] = (220, 70, 60)
    d = core.out_dir(step, "form")
    p = os.path.join(d, f"silhouette_{view}.png")
    Image.fromarray(rgb).resize((512, 512), Image.NEAREST).save(p)
    return {"ok": True, "view": view, "iou": _r(iou, 3), "aspect_model": _r(mc.shape[1] / mc.shape[0], 3),
            "aspect_ref": _r(rc.shape[1] / rc.shape[0], 3), "diff_image": p,
            "read": "IoU > 0.9 close, 0.8-0.9 recognisable, < 0.8 a different outline; blue = model only, red = "
                    "reference only (each scaled to its own box: compare the aspects separately)"}


# ---------------------------------------------------------------- compare with a photo / rendering

def _cam(az, el):
    a, e = math.radians(az), math.radians(el)
    return np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])


def _project(V, r, u, dd, persp=0.0):
    """Screen coordinates of points: orthographic (persp 0) or a pinhole camera persp x the model size away from
    the model's centre (2-4 is a typical product photo; a far telephoto shot tends to 0)."""
    X, Y = V @ r, V @ u
    if persp and persp > 0:
        c = V.mean(0)
        size = float(np.ptp(V, 0).max()) or 1.0
        depth = (V - c) @ dd   # towards the camera
        k = (persp * size) / np.maximum(persp * size - depth, 1e-6)
        X, Y = (X - c @ r) * k, (Y - c @ u) * k
    return X, Y


def _sil_dir(V, T, d, up=(0, 0, 1), px=160, persp=0.0):
    """Silhouette mask of a mesh seen from direction d, cropped to its bounding box."""
    from PIL import Image, ImageDraw
    r, u, dd = _frame(d, up if abs(np.dot(_frame(d, (0, 0, 1))[2], up)) < 0.99 else (0, 1, 0))
    P = np.stack(_project(V, r, u, dd, persp), -1)
    lo, hi = P.min(0), P.max(0)
    sc = (px - 2) / max(hi - lo)
    W, H = int((hi[0] - lo[0]) * sc) + 2, int((hi[1] - lo[1]) * sc) + 2
    img = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(img)
    Q = (P - lo) * sc + 1
    Q[:, 1] = H - Q[:, 1]
    for t in T:
        dr.polygon([tuple(Q[t[0]]), tuple(Q[t[1]]), tuple(Q[t[2]])], fill=255)
    return np.array(img) > 127


def reference_mask(path):
    """The product in a picture: transparent pixels, or the light background connected to the border, are
    background; the biggest remaining blob with its holes filled is the product (toolbars and specks drop out)."""
    from PIL import Image
    from scipy import ndimage
    im = Image.open(path)
    a = np.array(im.convert("RGBA")).astype(float)
    if (a[..., 3] < 128).mean() > 0.05:
        fg = a[..., 3] >= 128
    else:
        rgb = a[..., :3]
        light = (rgb.min(-1) > 225) & (rgb.max(-1) - rgb.min(-1) < 18)
        lab, _ = ndimage.label(light)
        border = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])) - {0}
        fg = ~np.isin(lab, list(border))
    lab, n = ndimage.label(fg)
    if n == 0:
        raise ValueError(f"no product found in {path}")
    sizes = ndimage.sum(fg, lab, range(1, n + 1))
    m = lab == (1 + int(np.argmax(sizes)))
    return ndimage.binary_fill_holes(m), a[..., :3] / 255.0


def _crop(m):
    ys, xs = np.nonzero(m)
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _norm_pair(A, B, w=200):
    """Both masks scaled to the same width w (each keeps its aspect), stacked on a common canvas, centred."""
    from PIL import Image
    out = []
    for M in (A, B):
        M = _crop(M)
        h = max(1, int(round(M.shape[0] * w / M.shape[1])))
        out.append(np.array(Image.fromarray((M * 255).astype(np.uint8)).resize((w, h))) > 127)
    H = max(o.shape[0] for o in out)
    res = []
    for o in out:
        c = np.zeros((H, w), bool)
        y0 = (H - o.shape[0]) // 2
        c[y0:y0 + o.shape[0]] = o
        res.append(c)
    return res


def _iou(A, B):
    a, b = _norm_pair(A, B)
    return float((a & b).sum() / max(1, (a | b).sum())), a, b


def _where(a, b):
    """Words for where the model (a) and the reference (b) differ, on a 3 x 3 grid of the normalised frame."""
    H, W = a.shape
    rows, cols = ["top", "middle", "bottom"], ["left", "centre", "right"]
    out = []
    for i in range(3):
        for j in range(3):
            sa = a[i * H // 3:(i + 1) * H // 3, j * W // 3:(j + 1) * W // 3]
            sb = b[i * H // 3:(i + 1) * H // 3, j * W // 3:(j + 1) * W // 3]
            tot = max(1, (sa | sb).sum())
            more, less = (sa & ~sb).sum() / tot, (~sa & sb).sum() / tot
            if max(more, less) > 0.08:
                out.append((max(more, less), f"{rows[i]}-{cols[j]}: model {'bigger' if more > less else 'smaller'} "
                                             f"({int(100 * max(more, less))} % of the area there)"))
    return [t for _, t in sorted(out, reverse=True)[:5]]


def fit_camera(V, T, Rm, persp=None):
    """(IoU, az, el, persp) of the camera whose silhouette of the mesh matches the mask best: a coarse grid, then
    two refinements; persp None tries orthographic and 3 / 2 model sizes away. A mirror-symmetric product has two
    equal answers (seen from the left or the right): check the picture."""
    ps = [persp] if persp is not None else [0.0, 3.0, 2.0]
    best = (-1, 0, 0, 0.0)
    for p in ps:
        for a_ in range(0, 360, 12):
            for e_ in range(-10, 90, 10):
                s, _, _ = _iou(_sil_dir(V, T, _cam(a_, e_), px=120, persp=p), Rm)
                if s > best[0]:
                    best = (s, a_, e_, p)
    for step_ in (4, 1.5):
        s0, a0, e0, p0 = best
        for a_ in np.arange(a0 - 3 * step_, a0 + 3.01 * step_, step_):
            for e_ in np.arange(e0 - 3 * step_, e0 + 3.01 * step_, step_):
                s, _, _ = _iou(_sil_dir(V, T, _cam(a_, e_), px=200, persp=p0), Rm)
                if s > best[0]:
                    best = (s, float(a_) % 360, float(e_), p0)
    return best


def _label_dir(meshes, labels, d, persp=0.0, px=200):
    """Part-label image of meshes seen from d (painter's order, coarse): for scoring colour regions while the
    camera is searched. labels[i] = palette index of mesh i."""
    from PIL import Image, ImageDraw
    r, u, dd = _frame(d, (0, 0, 1))
    V = np.vstack([m[0] for m in meshes])
    X, Y = _project(V, r, u, dd, persp)
    lo, hi = np.array([X.min(), Y.min()]), np.array([X.max(), Y.max()])
    sc = (px - 2) / max(hi - lo)
    W, H = int((hi[0] - lo[0]) * sc) + 2, int((hi[1] - lo[1]) * sc) + 2
    img = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(img)
    tris, off = [], 0
    for (Vm, Tm), lab in zip(meshes, labels):
        for t in Tm:
            tris.append((t + off, lab))
        off += len(Vm)
    Z = V @ dd
    Q = np.stack([(X - lo[0]) * sc + 1, H - ((Y - lo[1]) * sc + 1)], -1)
    for t, lab in sorted(tris, key=lambda q: Z[q[0]].mean()):
        dr.polygon([tuple(Q[t[0]]), tuple(Q[t[1]]), tuple(Q[t[2]])], fill=int(lab) + 1)
    return np.array(img).astype(int) - 1


def _region_score(lm, lr, k):
    """Mean IoU of the k palette regions of two label images, each normalised to its own silhouette box."""
    from PIL import Image

    def norm(lab, w=160):
        m = lab >= 0
        ys, xs = np.nonzero(m)
        c = lab[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        h = max(1, int(round(c.shape[0] * w / c.shape[1])))
        return np.array(Image.fromarray((c + 1).astype(np.uint8)).resize((w, h), Image.NEAREST)).astype(int) - 1
    A, B = norm(lm), norm(lr)
    H = max(A.shape[0], B.shape[0])
    A = np.pad(A, ((0, H - A.shape[0]), (0, 0)), constant_values=-1)
    B = np.pad(B, ((0, H - B.shape[0]), (0, 0)), constant_values=-1)
    return float(np.mean([((A == i) & (B == i)).sum() / max(1, ((A == i) | (B == i)).sum()) for i in range(k)]))


def compare(step, ref, az=None, el=None, part=None, size=1200, persp=None):
    """Find the view of the model that best matches a reference picture (a photo, a render, a screenshot of the
    product on a light or transparent background), then draw reference | model in that view | silhouette overlay.
    Returns the IoU of the silhouettes, the camera (azimuth from +X towards +Y, elevation, perspective distance in
    model sizes, 0 = orthographic), the aspects and where the outlines differ.
    Fit the camera once on a rough model, then pass az / el / persp so the camera stays put while the form changes:
    a free camera hides form errors by turning the model."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    insts = _parts(step, part) if part else list(core.load(step))
    Vc, Tc = _mesh_all(insts)   # coarse mesh for the search
    Rm, rgb = reference_mask(ref)
    # part colours (sRGB): the render shows the colour split, and the colour regions help to fix the camera
    pal_of = {}
    try:
        from . import native
        if native.is_native(step):
            for nm, c in native.colors(step)["colors"].items():
                pal_of[nm] = tuple(float(np.clip(x, 0, 1)) ** (1 / 2.2) for x in c)
    except Exception:  # noqa: BLE001  a STEP without colours: one grey
        pass
    # colours of small parts (a wheel, a logo: < 5 % of the surface) stay out of the region comparison: their mid
    # tone would take every shaded pixel of the photo; their parts count as the nearest big colour
    true_of = dict(pal_of)   # the render keeps every part's own colour
    area = {}
    for i in insts:
        if i.name in pal_of:
            area[pal_of[i.name]] = area.get(pal_of[i.name], 0.0) + core.props(i.shape)[1]
    tot = sum(area.values()) or 1.0
    pal = sorted(c for c, s in area.items() if s / tot >= 0.05)
    if pal:
        near = lambda c: min(pal, key=lambda p: sum((x - y) ** 2 for x, y in zip(c, p)))  # noqa: E731
        pal_of = {k: (v if v in pal else near(v)) for k, v in pal_of.items()}
    fitted = az is None or el is None
    if fitted:
        sil_best, az, el, persp = fit_camera(Vc, Tc, Rm, persp)
        if len(pal) >= 2:   # silhouettes cannot tell a taller model seen from lower: let the colour regions decide
            pm = [core.mesh(i.shape) for i in insts]
            labs = [pal.index(pal_of[i.name]) if i.name in pal_of else 0 for i in insts]
            lr = _labels(rgb, Rm, pal)
            best = (-1, az, el, persp)
            for p_ in sorted({persp, 2.0, 3.0, 4.0}):
                for a_ in np.arange(az - 12, az + 12.1, 4):
                    for e_ in np.arange(max(-10, el - 8), min(85, el + 16.1), 4):
                        dd_ = _cam(a_, e_)
                        s1, _, _ = _iou(_sil_dir(Vc, Tc, dd_, px=160, persp=p_), Rm)
                        s2 = _region_score(_label_dir(pm, labs, dd_, p_, 160), lr, len(pal))
                        if 0.5 * s1 + 0.5 * s2 > best[0]:
                            best = (0.5 * s1 + 0.5 * s2, float(a_) % 360, float(e_), p_)
            _, az, el, persp = best
    persp = persp or 0.0
    d = _cam(az, el)
    iou, a, b = _iou(_sil_dir(Vc, Tc, d, px=420, persp=persp), Rm)
    meshes = [mesh_normals(i.shape) for i in insts]
    V = np.vstack([m[0] for m in meshes])
    offs = np.cumsum([0] + [len(m[0]) for m in meshes[:-1]])
    T = np.vstack([m[1] + o for m, o in zip(meshes, offs)])
    N = np.vstack([m[2] for m in meshes])
    C = np.vstack([np.tile(true_of.get(i.name, (0.78, 0.8, 0.84)), (len(m[0]), 1)) for i, m in zip(insts, meshes)])
    nimg, mask, _, (r, u, dd), cimg = raster(V, T, N, d, (0, 0, 1), px=size // 3, persp=persp, C=C)
    l1 = np.array([0.3, -0.6, 0.75]) / np.linalg.norm([0.3, -0.6, 0.75])
    l1 = l1 if np.dot(l1, dd) > -0.2 else dd   # light from the camera side
    sh = 0.3 + 0.55 * np.clip(nimg @ l1, 0, 1) + 0.25 * np.clip(nimg @ dd, 0, 1)
    spec = np.clip(nimg @ ((l1 + dd) / np.linalg.norm(l1 + dd)), 0, 1) ** 40
    img = np.where(mask[..., None], np.clip(cimg * sh[..., None] + 0.5 * spec[..., None], 0, 1), 1.0)
    ys, xs = np.nonzero(Rm)
    rc = rgb[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    ov = np.ones(a.shape + (3,))
    ov[a & b] = (0.6, 0.6, 0.6)
    ov[a & ~b] = (0.25, 0.45, 0.85)
    ov[~a & b] = (0.85, 0.3, 0.25)
    regions, rov = _region_compare(cimg, mask, rgb, Rm, pal)
    panels = [(rc, "reference"), (img, f"model az {az:.0f} el {el:.0f} persp {persp:g}"), (ov, f"silhouettes IoU {iou:.3f}")]
    if rov is not None:
        panels.append((rov, "colour regions: model | reference"))
    fig, axs = plt.subplots(1, len(panels), figsize=(size / 100, size / (100 * len(panels))), dpi=100)
    for ax, (im_, t) in zip(axs, panels):
        ax.imshow(im_)
        ax.set_title(t, fontsize=7)
        ax.axis("off")
    fig.tight_layout()
    p = os.path.join(core.out_dir(step, "form"), f"compare_{abs(hash((core.file_key(step), ref, round(az, 1), round(el, 1)))) % 10 ** 8}.png")
    for f in os.listdir(os.path.dirname(p)):
        if f.startswith("compare_") and f != os.path.basename(p):
            try:
                os.remove(os.path.join(os.path.dirname(p), f))
            except OSError:
                pass
    fig.savefig(p, dpi=100)
    plt.close(fig)
    return {"ok": True, "iou": _r(iou, 3), "camera": {"az": _r(az, 1), "el": _r(el, 1), "persp": persp},
            "aspect_model": _r(a.shape[1] / max(1, _crop(a).shape[0]), 3) if a.any() else None,
            "aspect_ref": _r(Rm.shape[1] and _crop(Rm).shape[1] / _crop(Rm).shape[0], 3),
            "differences": _where(a, b), "regions": regions, "image": p,
            "read": "Read the image: the reference, the model in the same view (part colours), the silhouettes (blue = "
                    "model only, red = reference only) and the colour regions side by side. Silhouette IoU alone is "
                    "ambiguous (a taller model seen from lower looks the same): fix the camera by features you can "
                    "see in both (a seam, a key, a wheel, the colour split) and pass --az --el --persp; then compare "
                    "the regions (iou per part colour) and the silhouette."}


def _labels(img, mask, pal):
    """Index of the nearest palette colour per pixel inside mask (-1 outside); brightness-normalised so a shaded
    silver is not taken for a dark part when the palette has a chromatic colour (red) and greys."""
    P = np.array(pal, float)
    X = img[mask]
    d = ((X[:, None, :] - P[None]) ** 2).sum(-1)
    lab = np.full(mask.shape, -1, int)
    lab[mask] = np.argmin(d, 1)
    return lab


def _region_compare(cimg, mask, rgb, Rm, pal):
    """Per part colour: IoU of where the model shows it and where the reference shows the nearest colour, both
    normalised to their own silhouette box. Returns (rows, side-by-side label image) or ([], None)."""
    if len(pal) < 2:
        return [], None
    from PIL import Image
    lm, lr = _labels(cimg, mask, pal), _labels(rgb, Rm, pal)

    def norm(lab, m, w=200):
        ys, xs = np.nonzero(m)
        c = lab[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        h = max(1, int(round(c.shape[0] * w / c.shape[1])))
        return np.array(Image.fromarray((c + 1).astype(np.uint8)).resize((w, h), Image.NEAREST)).astype(int) - 1
    A, B = norm(lm, mask), norm(lr, Rm)
    H = max(A.shape[0], B.shape[0])
    pad = lambda X: np.pad(X, (((H - X.shape[0]) // 2, H - X.shape[0] - (H - X.shape[0]) // 2), (0, 0)), constant_values=-1)  # noqa: E731
    A, B = pad(A), pad(B)
    rows = []
    for k, c in enumerate(pal):
        ia, ib = A == k, B == k
        rows.append({"color": "#%02x%02x%02x" % tuple(int(255 * x) for x in c), "iou": _r((ia & ib).sum() / max(1, (ia | ib).sum()), 3),
                     "model_share": _r(ia.sum() / max(1, (A >= 0).sum()), 3), "ref_share": _r(ib.sum() / max(1, (B >= 0).sum()), 3)})
    colour = np.vstack([np.array(pal), [[1, 1, 1]]])
    img = np.concatenate([colour[A], np.ones((H, 6, 3)), colour[B]], 1)
    return rows, img


# ---------------------------------------------------------------- render

def mesh_normals(shape, tol=None):
    """(V, T, N): a triangulation with normals from the exact surfaces at the nodes (smooth shading, zebra)."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.GeomLProp import GeomLProp_SLProps
    from OCP.TopLoc import TopLoc_Location
    if tol is None:
        tol = max(0.005, 0.0008 * _size(shape))
    BRepMesh_IncrementalMesh(shape, tol, False, 0.15, True)
    V, T, N, off = [], [], [], 0
    for f in core.faces(shape):
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is None:
            continue
        trsf = loc.Transformation()
        s = _surf(f)
        rev = _reversed(f)
        for i in range(1, tri.NbNodes() + 1):
            p = tri.Node(i).Transformed(trsf)
            V.append((p.X(), p.Y(), p.Z()))
            nv = (0.0, 0.0, 1.0)
            if tri.HasUVNodes():
                uv = tri.UVNode(i)
                pr = GeomLProp_SLProps(s, uv.X(), uv.Y(), 1, 1e-7)
                if pr.IsNormalDefined():
                    n = pr.Normal().Transformed(trsf)
                    nv = (-n.X(), -n.Y(), -n.Z()) if rev else (n.X(), n.Y(), n.Z())
            N.append(nv)
        for i in range(1, tri.NbTriangles() + 1):
            a, b, c = tri.Triangle(i).Get()
            T.append((off + a - 1, off + c - 1, off + b - 1) if rev else (off + a - 1, off + b - 1, off + c - 1))
        off += tri.NbNodes()
    return np.array(V, float).reshape(-1, 3), np.array(T, int).reshape(-1, 3), np.array(N, float).reshape(-1, 3)


def raster(V, T, N, d, up, px=420, persp=0.0, C=None):
    """Software z-buffer: per-pixel normals interpolated over each triangle (barycentric), so zebra stripes and
    highlights show the surface and not the triangulation. Returns (normal image H x W x 3, mask H x W, extent,
    frame); with per-vertex colours C also the colour image (flat per triangle, from its first vertex) as a 5th."""
    r, u, dd = _frame(d, up)
    X, Y = _project(V, r, u, dd, persp)
    Z = V @ dd
    cimg = None if C is None else np.ones((1, 1, 3))
    lo, hi = np.array([X.min(), Y.min()]), np.array([X.max(), Y.max()])
    sc = (px - 8) / max(hi - lo)
    W, H = int((hi[0] - lo[0]) * sc) + 8, int((hi[1] - lo[1]) * sc) + 8
    sx, sy = (X - lo[0]) * sc + 4, H - ((Y - lo[1]) * sc + 4)
    zbuf = np.full((H, W), -np.inf)
    nimg = np.zeros((H, W, 3))
    if C is not None:
        cimg = np.ones((H, W, 3))
    for t in T:
        a, b, c = t
        x0, x1 = int(max(0, np.floor(min(sx[a], sx[b], sx[c])))), int(min(W - 1, np.ceil(max(sx[a], sx[b], sx[c]))))
        y0, y1 = int(max(0, np.floor(min(sy[a], sy[b], sy[c])))), int(min(H - 1, np.ceil(max(sy[a], sy[b], sy[c]))))
        if x1 < x0 or y1 < y0:
            continue
        den = (sy[b] - sy[c]) * (sx[a] - sx[c]) + (sx[c] - sx[b]) * (sy[a] - sy[c])
        if abs(den) < 1e-12:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        w0 = ((sy[b] - sy[c]) * (gx - sx[c]) + (sx[c] - sx[b]) * (gy - sy[c])) / den
        w1 = ((sy[c] - sy[a]) * (gx - sx[c]) + (sx[a] - sx[c]) * (gy - sy[c])) / den
        w2 = 1 - w0 - w1
        ins = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not ins.any():
            continue
        z = w0 * Z[a] + w1 * Z[b] + w2 * Z[c]
        sub = zbuf[y0:y1 + 1, x0:x1 + 1]
        upd = ins & (z > sub)
        if not upd.any():
            continue
        sub[upd] = z[upd]
        n = w0[..., None] * N[a] + w1[..., None] * N[b] + w2[..., None] * N[c]
        nimg[y0:y1 + 1, x0:x1 + 1][upd] = n[upd]
        if C is not None:
            cimg[y0:y1 + 1, x0:x1 + 1][upd] = C[a]
    mask = np.isfinite(zbuf)
    nn = np.linalg.norm(nimg, axis=2, keepdims=True)
    nimg = np.where(nn > 1e-12, nimg / np.maximum(nn, 1e-12), 0)
    if C is not None:
        return nimg, mask, (lo, hi, sc), (r, u, dd), cimg
    return nimg, mask, (lo, hi, sc), (r, u, dd)


def _frame(d, up):
    d = np.asarray(d, float)
    d /= np.linalg.norm(d)
    r = np.cross(up, d)
    r /= np.linalg.norm(r)
    return r, np.cross(d, r), d


def render(step, part=None, size=1200, stripes=14, out=None):
    """One PNG for form review: front / top / right silhouettes (black, with a 10 mm scale bar), an iso view in soft
    studio shading, iso zebra and top zebra (stripes from the reflected view vector: kinks show as broken stripes)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    insts = _parts(step, part) if part else list(core.load(step))
    meshes = [mesh_normals(i.shape) for i in insts]
    V = np.vstack([m[0] for m in meshes])
    offs = np.cumsum([0] + [len(m[0]) for m in meshes[:-1]])
    T = np.vstack([m[1] + o for m, o in zip(meshes, offs)])
    N = np.vstack([m[2] for m in meshes])
    fig, axs = plt.subplots(2, 3, figsize=(size / 100, size / 150), dpi=100)
    panels = [("front", "sil", (0, -1, 0), (0, 0, 1)), ("top", "sil", (0, 0, 1), (0, 1, 0)),
              ("right", "sil", (1, 0, 0), (0, 0, 1)), ("iso", "shade", (1, -1, 0.8), (0, 0, 1)),
              ("iso zebra", "zebra", (1, -1, 0.8), (0, 0, 1)), ("top zebra", "zebra", (0.15, -0.25, 1), (0, 1, 0))]
    span = np.ptp(V, 0).max()
    for ax, (title, mode, d, up) in zip(axs.ravel(), panels):
        r, u, dd = _frame(d, up)
        if mode == "sil":
            tri = V[T]
            fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            tri = tri[(fn @ dd) > 0]
            P2 = np.stack([tri @ r, tri @ u], -1)
            ax.add_collection(PolyCollection(P2, facecolors="#1e1e1e", edgecolors="#1e1e1e", linewidths=0.3))
            ax.autoscale_view()
        else:
            nimg, mask, _, (r, u, dd) = raster(V, T, N, d, up, px=size // 3)
            if mode == "shade":
                l1, l2 = np.array([0.3, -0.6, 0.75]), np.array([-0.7, 0.2, 0.4])
                l1, l2 = l1 / np.linalg.norm(l1), l2 / np.linalg.norm(l2)
                sh = 0.25 + 0.6 * np.clip(nimg @ l1, 0, 1) + 0.25 * np.clip(nimg @ l2, 0, 1)
                hv = (l1 + dd) / np.linalg.norm(l1 + dd)
                spec = np.clip(nimg @ hv, 0, 1) ** 40
                img = np.clip(np.array([0.78, 0.8, 0.84]) * sh[..., None] + 0.5 * spec[..., None], 0, 1)
            else:
                refl = -dd + 2 * (nimg @ dd)[..., None] * nimg   # mirror of the view ray
                band = np.floor((refl @ np.array(up, float) + 1) * stripes) % 2
                img = np.where(band[..., None] > 0, 0.08, 0.95) * np.ones(3)
            img = np.where(mask[..., None], img, 1.0)
            ax.imshow(img, interpolation="antialiased")
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(title, fontsize=8)
        if mode == "sil":
            x0, x1 = ax.get_xlim()
            y0, _ = ax.get_ylim()
            bar = 10 if span < 200 else 50
            ax.plot([x0, x0 + bar], [y0, y0], color="#c03030", lw=2)
            ax.text(x0, y0, f" {bar} mm", fontsize=6, va="bottom", color="#c03030")
    lo, hi = V.min(0), V.max(0)
    sz = hi - lo
    fig.suptitle(f"{os.path.basename(step)}  {sz[0]:.1f} x {sz[1]:.1f} x {sz[2]:.1f} mm", fontsize=8)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    p = out or os.path.join(core.out_dir(step, "form"), f"form_{core.model_key(step)[:8]}_{abs(hash(core.file_key(step))) % 10 ** 8}.png")
    if not out:
        for f in os.listdir(os.path.dirname(p)):
            if f.startswith("form_") and f.endswith(".png") and f != os.path.basename(p):
                try:
                    os.remove(os.path.join(os.path.dirname(p), f))
                except OSError:
                    pass
    fig.savefig(p, dpi=100)
    plt.close(fig)
    return {"ok": True, "image": p, "read": "silhouettes = proportions and outline; iso = form; zebra: broken stripes "
                                            "= kink (G0), stripes with a corner = G1 (fillet), flowing = G2"}
