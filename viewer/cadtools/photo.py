"""A studio photograph of a model (own path tracer, cadtools/trace.py): what a product looks like, not how it measures.

    cad4ai photo M.cad4ai [--view hero|front|back|left|right|top|low|AZ,EL] [--look studio|dark|warm] [--size 1000 | --draft]
                          [--finish "BODY=gloss #c8442b" "KNOB=rubber"] [--focus PART]

Finish of a part: --finish, else `"finish"` in parts.json, else from its material (S235, 6082 -> metal, ABS -> plastic, NBR -> rubber,
glass, wood) and its colour in the model. Words: matte, satin, gloss, metal, brushed, chrome, rubber, glass, wood, plus a #rrggbb.
Normals come from the exact surfaces, so highlights show the real curvature, not triangles. Pictures are cached per model version."""
import hashlib
import json
import math
import os
import re

import numpy as np

from . import core

VERSION = 3
VIEWS = {"hero": (-38, 20), "front": (-90, 6), "back": (90, 6), "left": (180, 6), "right": (0, 6), "top": (-90, 80), "low": (-50, 4)}
#           roughness, metallic, transmission, coat
FINISH = {"matte": (.62, 0, 0, 0), "satin": (.38, 0, 0, .1), "gloss": (.16, 0, 0, .6), "metal": (.32, 1, 0, 0), "brushed": (.42, 1, 0, 0),
          "chrome": (.05, 1, 0, 0), "rubber": (.85, 0, 0, 0), "glass": (.03, 0, 1, 0), "wood": (.5, 0, 0, .15)}
BY_MATERIAL = [(r"glass|sklo|pmma|plexi", "glass", None), (r"nbr|epdm|rubber|pryž|guma|silik|tpu", "rubber", (.03, .03, .032)),
               (r"lamino|\bltd\b", "satin", (.80, .80, .78)), (r"\bmdf|\bhdf", "matte", (.40, .27, .16)), (r"\bdtd|dřevotř|chipboard|particle", "matte", (.52, .39, .24)),
               (r"překliž|preklizk|plywood|multiplex|\bosb", "wood", (.66, .47, .27)), (r"smrk|borov|spruce|pine|\bc24|\bkvh|\bbsh", "wood", (.66, .44, .22)),
               (r"dub\b|oak", "wood", (.38, .23, .11)), (r"buk\b|beech", "wood", (.56, .33, .19)), (r"wood|dřev", "wood", (.46, .27, .13)), (r"brass|mosaz", "metal", (.78, .57, .24)),
               (r"copper|měď|bronz", "metal", (.80, .42, .26)), (r"alu|60[68]\d|7075|en aw", "brushed", (.80, .81, .83)),
               (r"s\d{3}|c\d{2}\b|steel|ocel|1\.\d{4}|16mn|42crmo|100cr|\b8\.8", "metal", (.56, .57, .59)),
               (r"abs|pla\b|petg|pc\b|pp\b|pa\d|asa|pom|plast", "satin", None)]


def _finish(words, material, rgb, purchased):
    """(kind, linear rgb)"""
    t = (words or "").lower()
    kind = next((k for k in FINISH if k in t), None)
    m = re.search(r"#([0-9a-f]{6})", t)
    col = tuple((int(m.group(1)[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) if m else None
    if not kind:
        for rx, k, c in BY_MATERIAL:
            if material and re.search(rx, material.lower()):
                kind, col = k, col or (c if rgb is None or c is not None and k in ("metal", "brushed") else rgb)
                break
    if not kind and purchased:
        kind, col = "metal", col or (.55, .56, .58)
    return kind or "satin", tuple(col or rgb or (.55, .57, .6))


def looks(step):
    """{part as the viewer names it: {"rgb": linear, "rough", "metal", "glass", "wood": 0 | 1 | 2 = plywood}}: the materials of a photograph without taking it."""
    from . import native, scaffold
    info, out = core.parts_info(step), {}
    c = native.colors(step)
    for name in c["names"]:
        d = scaffold.known(name, core._info_for(info, name)) or {}
        m = d.get("material") or ""
        kind, rgb = _finish(d.get("finish"), m, c["colors"].get(name), d.get("type") in ("fastener", "bearing"))
        rough, metal, trans, _ = FINISH[kind]
        out[name] = {"rgb": [round(float(x), 4) for x in rgb[:3]], "rough": rough, "metal": metal, "glass": trans,
                     "wood": 0 if kind != "wood" else 2 if re.search(r"překliž|preklizk|plywood|multiplex", m, re.I) else 1}
    return out


def _mesh(shape, defl):
    """Triangles with the normals of the exact surface: (points, normals, faces)."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepGProp import BRepGProp_Face
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt, gp_Vec
    BRepMesh_IncrementalMesh(shape, defl, False, 0.12, True)
    P, N, F, n = [], [], [], 0
    e = TopExp_Explorer(shape, TopAbs_FACE)
    while e.More():
        f = TopoDS.Face_s(e.Current())
        e.Next()
        loc = TopLoc_Location()
        t = BRep_Tool.Triangulation_s(f, loc)
        if t is None:
            continue
        tr, g, rev = loc.Transformation(), BRepGProp_Face(f), f.Orientation() == TopAbs_REVERSED
        p, v = gp_Pnt(), gp_Vec()
        for i in range(1, t.NbNodes() + 1):
            q = t.Node(i).Transformed(tr)
            P.append((q.X(), q.Y(), q.Z()))
            try:
                uv = t.UVNode(i)
                g.Normal(uv.X(), uv.Y(), p, v)
                m = v.Magnitude()
                N.append((v.X() / m, v.Y() / m, v.Z() / m) if m > 1e-12 else (0, 0, 0))
            except Exception:  # noqa: BLE001 - a pole without a normal
                N.append((0, 0, 0))
        for i in range(1, t.NbTriangles() + 1):
            a, b, c = t.Triangle(i).Get()
            F.append((n + a - 1, n + c - 1, n + b - 1) if rev else (n + a - 1, n + b - 1, n + c - 1))
        n += t.NbNodes()
    return np.array(P, np.float32), np.array(N, np.float32), np.array(F, np.int32)


LOOKS = {
    "studio": {"sky": (.9, .93, 1), "ambient": .35, "floor": (.62, .63, .65), "exposure": .1,
               "lights": [[-55, 48, 5, [3.2, 3.2], 330], [70, 25, 5, [1.2, 4], 150], [170, 40, 5, [4, 1], 260]]},
    "dark": {"sky": (.5, .6, 1), "ambient": .03, "floor": (.018, .019, .022), "exposure": .2,
             "lights": [[-80, 35, 5, [.8, 4.5], 420], [95, 25, 5, [.6, 4.5], 380], [175, 60, 5, [4, .8], 420], [0, 80, 5, [2, 2], 60]]},
    "warm": {"sky": (1, .9, .78), "ambient": .45, "floor": (.62, .5, .38), "exposure": 0,
             "lights": [[-60, 32, 5, [1.6, 1.6], 420, [1, .84, .66]], [80, 30, 5, [4, 4], 90, [.75, .86, 1]], [165, 45, 5, [3, 1], 160]]}}


def _board(P, F):
    """(middle, the way its grain runs, the way through its thickness) of a wooden part: along its longest side, by its own flat faces."""
    T = P[F]
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    a = np.linalg.norm(n, axis=1)
    ways = []
    for k in np.argsort(-a)[:4000]:                              # the largest faces first
        if a[k] <= 0 or len(ways) == 3:
            break
        d = n[k] / a[k]
        if all(abs(d @ w) < .02 for w in ways):
            ways.append(d)
    if len(ways) == 2:
        ways.append(np.cross(*ways))
    ways = ways if len(ways) == 3 else list(np.eye(3))
    s = sorted(ways, key=lambda d: float(np.ptp(P @ d)))
    u = s[2]
    w = s[0] - (s[0] @ u) * u
    return (P.min(0) + P.max(0)) / 2, u, w / np.linalg.norm(w)


def photo(step, view="hero", look="studio", size=1000, samples=256, finish=(), focus=None, out=None, bevel=0.35, noise=0.075):
    try:
        from . import trace      # sets the folder of the compiled code BEFORE numba is loaded: do not import numba here
    except ImportError:
        raise RuntimeError("photo needs numba: pip install numba (or cad4ai setup --fix)") from None
    from . import native
    az, el = VIEWS[view] if view in VIEWS else map(float, view.split(","))
    model = core.load(step)
    try:
        col = native.colors(step)["colors"]
    except Exception:  # noqa: BLE001 - a STEP read without colours
        col = {}
    want = dict(x.split("=", 1) for x in finish)
    info = core.parts_info(step)
    key = hashlib.sha1(json.dumps([core.file_key(step), view, look, size, samples, sorted(want.items()), focus, bevel, noise, info, LOOKS, VERSION],
                                  sort_keys=True, default=str).encode()).hexdigest()[:14]
    d = os.path.join(core.CACHE, "photo")
    os.makedirs(d, exist_ok=True)
    png = out or os.path.join(d, f"{os.path.splitext(os.path.basename(step))[0]}_{key}.png")
    if not out and os.path.isfile(png):
        return {"ok": True, "image": png, "cached": True}
    ins = [i for i in model if not focus or i.owner.startswith(focus)]
    if not ins:
        raise ValueError(f"no part begins with {focus}")
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    for i in ins:
        BRepBndLib.AddOptimal_s(i.shape, b, False, False)
    x = b.Get()
    diag = float(np.linalg.norm(np.subtract(x[3:], x[:3])))
    woods = {}
    parts, mats, P_, N_, F_, tm, tp, pts, n0 = [], [], [], [], [], [], [], [], 0
    for n, i in enumerate(ins):
        P, N, F = _mesh(i.shape, diag / 6000)
        if not len(F):
            continue
        inf = i.info or {}
        w = next((v for k, v in sorted(want.items(), key=lambda q: -len(q[0])) if i.owner.startswith(k)), inf.get("finish"))
        kind, rgb = _finish(w, i.material, col.get(i.name) or col.get(i.owner), inf.get("type") in ("fastener", "bearing"))
        rough, metal, trans, coat = FINISH[kind]
        row = [*map(float, rgb[:3]), rough, metal, trans, coat, 0.0]
        if kind == "wood":
            row[7] = 2.0 if re.search(r"překliž|preklizk|plywood|multiplex", i.material or "", re.I) else 1.0
            woods[len(mats)] = (row, _board(P, F))
            row = [*row, n]                                      # every board its own
        if row not in mats:
            mats.append(row)
        P_.append(P)
        N_.append(N)
        F_.append(F + n0)
        n0 += len(P)
        tm.append(np.full(len(F), mats.index(row)))
        tp.append(np.full(len(F), n))
        if kind == "wood":
            row.pop()
        pts.append(P[:: max(1, len(P) // 400)])
        parts.append(i.name)
    k = 2.0 / diag                                              # the scene is about 2 units big, its foot at the origin
    c0 = np.array([(x[0] + x[3]) / 2, (x[1] + x[4]) / 2, x[2]])
    P = (np.vstack(P_).astype(float) - c0) * k
    L, a = LOOKS[look], math.radians(az)
    height = (x[5] - x[2]) * k
    fp, fn, ff = _backdrop(a)
    for j, (_, (o, u, w)) in woods.items():                     # where its grain runs, in the scene
        mats[j] = [*mats[j][:8], *((o - c0) * k), *u, *w, 1 / k, 1.7 * j + 1]
    mats = [m + [0.0] * (19 - len(m)) for m in mats]
    mats.append([*L["floor"], .55] + [0] * 15)
    F = np.vstack([np.vstack(F_), ff + len(P)])
    N = np.vstack([np.vstack(N_), fn])
    tm = np.concatenate([*tm, np.full(len(ff), len(mats) - 1)])
    tp = np.concatenate([*tp, np.full(len(ff), -1)])
    P = np.vstack([P, fp])
    W, H = int(size), int(size * .75)
    mid = np.array([0, 0, height / 2])
    cam = _camera(a, math.radians(el), mid, (np.concatenate(pts) - c0) * k, W, H)
    img, info2 = trace.render(P, N, F, tm, tp, np.array(mats, float), cam, np.array([_light(a, mid, *q) for q in L["lights"]]),
                              np.array(L["sky"]) * L["ambient"], (W, H), samples, bevel * k, len(mats) - 1, L.get("exposure", 0), noise)
    from PIL import Image
    Image.fromarray(img).save(png)
    return {"ok": True, "image": png, "parts": len(parts), **info2}


def _backdrop(az):
    """A floor that runs up into a wall without a corner, square to the view."""
    R, dep, wid, seg, top = 2.0, 7.0, 16.0, 24, 9.0
    prof = [(-dep, 0.0)] + [(4 + R * math.sin(b), R - R * math.cos(b)) for b in np.linspace(0, math.pi / 2, seg + 1)] + [(4 + R, top)]
    f = np.array([-math.cos(az), -math.sin(az), 0])
    r = np.array([-f[1], f[0], 0])
    P = np.array([f * u + r * s * wid + [0, 0, z] for u, z in prof for s in (-1, 1)])
    nrm = [np.array([0, 0, 1.0])] + [-f * math.sin(b) + np.array([0, 0, math.cos(b)]) for b in np.linspace(0, math.pi / 2, seg + 1)] + [-f]
    N = np.array([n for n in nrm for _ in (0, 1)])
    F = np.array([q for j in range(len(prof) - 1) for q in ((2 * j, 2 * j + 1, 2 * j + 3), (2 * j, 2 * j + 3, 2 * j + 2))])
    return P, N, F


def _axes(d):
    """Right and up of a view along -d."""
    r = np.cross([0, 0, 1.0], d)
    r = r / np.linalg.norm(r) if np.linalg.norm(r) > 1e-9 else np.array([1.0, 0, 0])
    return r, np.cross(d, r)


def _camera(az, el, mid, pts, W, H, lens=85.0):
    d = np.array([math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)])
    r, u = _axes(d)
    q = pts - mid
    a, b, c = q @ r, q @ u, q @ d
    ta = 18 / lens
    tb = ta * H / W
    x0, y0 = (a.min() + a.max()) / 2, (b.min() + b.max()) / 2
    dist = max((np.abs(a - x0) / ta + c).max(), (np.abs(b - y0) / tb + c).max()) * 1.16
    eye = mid + x0 * r + y0 * u + dist * d
    return np.array([*eye, *r, *u, *-d, ta, tb], float)


def _light(az, mid, a, el, dist, size, power, col=(1, 1, 1)):
    """A rectangular lamp aimed at the middle of the model: [middle, axis u, axis v, normal, half sizes, radiance]."""
    a, e = az + math.radians(a), math.radians(el)
    d = np.array([math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)])
    u, v = _axes(d)
    rad = power / (math.pi * size[0] * size[1])
    return [*(mid + dist * d), *u, *v, *-d, size[0] / 2, size[1] / 2, *(rad * np.array(col, float))]
