"""Eyes of the inspector (docs/senior/README.md): an offscreen VTK renderer that makes, from one camera,
a colour picture and an ID picture (every solid its own flat colour, no antialiasing) pixel for pixel, so a place
the critic points at (a grid cell) maps back to solids.

Scene(step).render(names, cam, size, mode)   colour / id image (numpy HxWx3)
crop(step, parts, out)                       a picture around some parts, the parts red, scale bar, up arrow
finding_crops(step, res, folder)             one crop per open finding (attached as "image")
scan(step, folder)                           the full visual scan: gestalt views, peeling by occlusion from 6 sides,
                                             tiles where small parts need it, coverage of every solid; scan.json maps
                                             each image's grid cells to the solids seen there
Pictures carry a scale bar, an up arrow and (for the critic) a lettered grid; no part labels.
"""
import glob
import hashlib
import json
import math
import os
import subprocess
import sys
import time

import numpy as np

from .. import core, fsutil
from . import graph

GRID = (8, 6)   # columns A..H, rows 1..6 of the critic's grid
PAL = {"plate": (180, 170, 150), "rod": (120, 150, 190), "tube": (100, 170, 170), "block": (190, 160, 120),
       "complex": (170, 140, 180)}
ROLE = {"structure": (150, 120, 90), "infill": (215, 205, 150), "cover": (190, 190, 200), "connector": (90, 90, 90),
        "moving": (110, 160, 110), "line": (90, 140, 200), "consumer": (200, 150, 90), "control": (200, 90, 90)}


def _unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) or 1)


_PROBE = "import vtk; w = vtk.vtkRenderWindow(); w.SetOffScreenRendering(1); w.Render(); w.Finalize()"
_can = None
_drawn = []


def can_vtk():
    """VTK can draw on this computer. Without a graphics driver (a server, a bare virtual machine) it does not raise but
    takes the whole process down, so it is tried in a process of its own and the answer kept for a day. A driver can also break
    later (an update): a process that went down while drawing leaves its "trying" file behind, and the answer is no from then on."""
    global _can
    if _can is None:
        mark = _mark()
        left = [f for f in glob.glob(mark + ".*.trying") if time.time() - _age(f) > 20]
        if left:
            fsutil.atomic_write(mark, "no")
            for f in left:
                _drop(f)
        try:
            with open(mark, encoding="utf-8") as f:
                said = f.read()
            _can = None if time.time() - os.path.getmtime(mark) > 86400 else said == "yes"
        except OSError:
            pass
        if _can is None:
            try:
                _can = subprocess.run([sys.executable, "-c", _PROBE], capture_output=True, timeout=120,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                _can = False
            fsutil.atomic_write(mark, "yes" if _can else "no")
    return _can


def _mark():
    return os.path.join(core.CACHE, "vtk-" + hashlib.sha1(sys.executable.encode()).hexdigest()[:8])


def _age(f):
    try:
        return os.path.getmtime(f)
    except OSError:
        return time.time()


def _drop(f):
    try:
        os.remove(f)
    except OSError:
        pass


_own = None


def _draw_own(items, cams, size, flat=False):
    """`draw` by cadtools/_raster.py; None where numba is missing."""
    global _own
    try:
        from .. import _raster
    except ImportError:
        _own = False
        return None
    _own = True
    items = [(np.asarray(p, float), np.asarray(t), c) for p, t, c in items if len(t)]
    tri = np.concatenate([p[t] for p, t, _ in items]) if items else np.zeros((0, 3, 3))
    count = [len(t) for _, t, _ in items]
    rgb = np.repeat(np.array([c for _, _, c in items], float).reshape(-1, 3), count, 0)
    group = np.repeat(np.arange(len(items)), count)
    out = []
    for cam in cams:
        d, u = _unit(cam["dir"]), _unit(cam["up"])
        out.append(_raster.picture(tri, rgb, group, np.cross(u, d), u, d, np.asarray(cam["center"], float), cam["half_h"], size, flat))
    return out


def _draw_plain(items, cams, size, flat=False):
    """`draw` without a graphics driver: matplotlib paints the triangles from the back to the front (slow on a big
    model, no edges)."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.collections import PolyCollection
    from matplotlib.figure import Figure
    W, H = size
    tri = [p[t] for p, t, _ in items if len(t)]
    tri = np.vstack(tri).astype(float) if tri else np.zeros((0, 3, 3))
    rgb = np.vstack([np.tile(np.array(c, float) / 255, (len(t), 1)) for _, t, c in items if len(t)] or [np.zeros((0, 3))])
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    out = []
    for cam in cams:
        d, u = _unit(cam["dir"]), _unit(cam["up"])
        r, ctr, hh = np.cross(u, d), np.asarray(cam["center"], float), cam["half_h"]
        order = np.argsort((tri @ d).max(1))
        order = order[np.abs(n[order] @ d) > 1e-6]
        c = rgb[order] if flat else rgb[order] * (0.35 + 0.65 * np.abs(n[order] @ d))[:, None]
        fig = Figure(figsize=(W / 100, H / 100), dpi=100, facecolor="black" if flat else "white")
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes((0, 0, 1, 1))
        ax.axis("off")
        ax.set_xlim(-hh * W / H, hh * W / H)
        ax.set_ylim(-hh, hh)
        q = tri[order] - ctr
        ax.add_collection(PolyCollection(np.stack([q @ r, q @ u], -1), facecolors=c, edgecolors="none", antialiased=False))
        canvas.draw()
        out.append(np.asarray(canvas.buffer_rgba())[..., :3].copy())
    return out


def draw(items, cams, size, flat=False):
    """One picture (numpy HxWx3) per camera of `items` [(points Nx3, triangles Mx3, rgb)]. `flat`: the exact colours on
    black, no light and no edges (an ID picture)."""
    if _own is None or _own:                                   # our own depth buffer: right, quick, and no graphics driver to go down with
        got = _draw_own(items, cams, size, flat)
        if got is not None:
            return got
    if not can_vtk():
        return _draw_plain(items, cams, size, flat)
    import vtk
    from vtk.util import numpy_support as ns
    pts_all, tri_all, col_all, off = [], [], [], 0
    for p, t, c in items:
        if not len(t):
            continue
        pts_all.append(p)
        tri_all.append(t + off)
        col_all.append(np.tile(np.array(c, np.uint8), (len(t), 1)))
        off += len(p)
    W, H = size
    ren = vtk.vtkRenderer()
    ren.SetBackground(0, 0, 0) if flat else ren.SetBackground(1, 1, 1)
    if pts_all:
        T = np.vstack(tri_all)
        pd = vtk.vtkPolyData()
        vp = vtk.vtkPoints()
        vp.SetData(ns.numpy_to_vtk(np.vstack(pts_all), deep=True))
        pd.SetPoints(vp)
        cells = np.hstack([np.full((len(T), 1), 3), T]).astype(np.int64).ravel()
        ca = vtk.vtkCellArray()
        ca.SetCells(len(T), ns.numpy_to_vtkIdTypeArray(cells, deep=True))
        pd.SetPolys(ca)
        cc = ns.numpy_to_vtk(np.vstack(col_all), deep=True)
        cc.SetName("c")
        pd.GetCellData().SetScalars(cc)
        m = vtk.vtkPolyDataMapper()
        m.SetInputData(pd)
        m.SetColorModeToDirectScalars()
        m.SetScalarModeToUseCellData()
        a = vtk.vtkActor()
        a.SetMapper(m)
        pr = a.GetProperty()
        if flat:
            pr.LightingOff()
            pr.SetInterpolationToFlat()
        else:
            pr.SetAmbient(0.35)
            pr.SetDiffuse(0.7)
        ren.AddActor(a)
        if not flat:   # outline edges: what a drawing would show
            fe = vtk.vtkFeatureEdges()
            fe.SetInputData(pd)
            fe.BoundaryEdgesOn()
            fe.FeatureEdgesOn()
            fe.SetFeatureAngle(35)
            fe.ManifoldEdgesOff()
            fe.NonManifoldEdgesOff()
            fe.ColoringOff()
            em = vtk.vtkPolyDataMapper()
            em.SetInputConnection(fe.GetOutputPort())
            em.ScalarVisibilityOff()
            ea = vtk.vtkActor()
            ea.SetMapper(em)
            ea.GetProperty().SetColor(0.15, 0.15, 0.15)
            ren.AddActor(ea)
    rw = vtk.vtkRenderWindow()
    rw.SetOffScreenRendering(1)
    rw.SetMultiSamples(0)
    rw.AddRenderer(ren)
    rw.SetSize(W, H)
    c = ren.GetActiveCamera()
    c.ParallelProjectionOn()
    out = []
    for cam in cams:
        ctr, d, dist = np.asarray(cam["center"], float), _unit(cam["dir"]), cam.get("dist", 1e5)
        c.SetFocalPoint(*ctr)
        c.SetPosition(*(ctr + d * dist))
        c.SetViewUp(*_unit(cam["up"]))
        c.SetParallelScale(cam["half_h"])
        c.SetClippingRange(1, dist * 3)
        if not _drawn:                                        # the first picture of this process may take it down
            trying = f"{_mark()}.{os.getpid()}.trying"
            os.makedirs(os.path.dirname(trying), exist_ok=True)
            with open(trying, "w", encoding="utf-8"):
                pass
            rw.Render()
            _drop(trying)
            _drawn.append(True)
        else:
            rw.Render()
        w2i = vtk.vtkWindowToImageFilter()
        w2i.SetInput(rw)
        w2i.SetInputBufferTypeToRGB()
        w2i.ReadFrontBufferOff()
        w2i.Update()
        out.append(ns.vtk_to_numpy(w2i.GetOutput().GetPointData().GetScalars()).reshape(H, W, 3)[::-1].copy())
    rw.Finalize()
    return out


class Scene:
    def __init__(self, step, f=None):
        self.step = step
        self.model = {i.name: i for i in core.load(step)}
        self.f = f or graph.facts(step)
        self.names = sorted(self.f["solids"])
        self.idx = {n: k + 1 for k, n in enumerate(self.names)}
        self._mesh = {}

    def mesh(self, n):
        if n not in self._mesh:
            from OCP.BRep import BRep_Tool
            from OCP.BRepMesh import BRepMesh_IncrementalMesh
            from OCP.TopLoc import TopLoc_Location
            sh = self.model[n].shape
            bb = self.f["solids"][n]["bbox"]
            diag = math.dist(bb[0], bb[1])
            BRepMesh_IncrementalMesh(sh, max(0.2, diag * 0.004), False, 0.4, True)
            pts, tris = [], []
            for face in core.faces(sh):
                loc = TopLoc_Location()
                tri = BRep_Tool.Triangulation_s(face, loc)
                if tri is None:
                    continue
                t = loc.Transformation()
                base = len(pts)
                pts += [tri.Node(k).Transformed(t).Coord() for k in range(1, tri.NbNodes() + 1)]
                tris += [tuple(base + i - 1 for i in tri.Triangle(k).Get()) for k in range(1, tri.NbTriangles() + 1)]
            self._mesh[n] = (np.array(pts, float).reshape(-1, 3), np.array(tris, int).reshape(-1, 3))
        return self._mesh[n]

    def colour(self, n):
        s = self.f["solids"][n]
        return ROLE.get(s["info"].get("role")) or PAL.get(s["class"], (170, 170, 170))

    def bbox(self, names):
        bbs = [self.f["solids"][n]["bbox"] for n in names]
        return np.array([min(b[0][i] for b in bbs) for i in range(3)]), np.array([max(b[1][i] for b in bbs) for i in range(3)])

    def render(self, names, cam, size=(512, 384), mode="color", highlight=(), ghost=()):
        hl, gh = set(highlight), set(ghost)
        items = []
        for n in names:
            p, t = self.mesh(n)
            if mode == "id":
                k = self.idx[n]
                c = (k & 255, (k >> 8) & 255, (k >> 16) & 255)
            else:
                c = (220, 40, 40) if n in hl else ((225, 225, 225) if n in gh else self.colour(n))
            items.append((p, t, c))
        return draw(items, [cam], size, flat=mode == "id")[0]

    def decode(self, idimg):
        k = idimg[..., 0].astype(np.int64) | (idimg[..., 1].astype(np.int64) << 8) | (idimg[..., 2].astype(np.int64) << 16)
        return k   # 0 = background, else index into self.names (k - 1)


def camera_for(lo, hi, d, up=(0, 0, 1), aspect=4 / 3, margin=1.08):
    """An orthographic camera along direction d (towards the viewer) that frames the box lo..hi."""
    d = _unit(d)
    up = _unit(up)
    if abs(np.dot(d, up)) > 0.98:
        up = _unit([0, 1, 0]) if abs(d[1]) < 0.9 else _unit([1, 0, 0])
    r = _unit(np.cross(up, d))
    u = np.cross(d, r)
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    ctr = (np.asarray(lo) + np.asarray(hi)) / 2
    w = np.ptp(corners @ r) / 2
    h = np.ptp(corners @ u) / 2
    return {"center": ctr.tolist(), "dir": d.tolist(), "up": u.tolist(),
            "half_h": float(max(h, w / aspect) * margin + 1e-6), "dist": float(np.linalg.norm(np.asarray(hi) - lo) * 2 + 1000)}


def _nice(x):
    e = 10 ** math.floor(math.log10(max(x, 1e-9)))
    return next(m * e for m in (1, 2, 5, 10) if m * e >= x)


def annotate(img, cam, out, grid=True, locator=None):
    """Scale bar, up arrow and the lettered grid drawn on the colour picture; saved as PNG."""
    from PIL import Image, ImageDraw
    H, W = img.shape[:2]
    im = Image.fromarray(img)
    dr = ImageDraw.Draw(im)
    mm_px = 2 * cam["half_h"] / H
    L = _nice(W * 0.18 * mm_px)
    px = L / mm_px
    dr.rectangle([10, H - 18, 10 + px, H - 12], fill=(0, 0, 0))
    dr.text((12 + px, H - 24), f"{L:g} mm", fill=(0, 0, 0))
    up = np.array([0, 0, 1.0])
    d, u = _unit(cam["dir"]), _unit(cam["up"])
    r = np.cross(u, d)
    sx, sy = float(np.dot(up, r)), float(np.dot(up, u))
    if abs(sx) + abs(sy) > 0.15:
        n = math.hypot(sx, sy)
        x0, y0 = W - 24, 34
        x1, y1 = x0 + 16 * sx / n, y0 - 16 * sy / n
        dr.line([x0, y0, x1, y1], fill=(0, 0, 200), width=2)
        dr.ellipse([x1 - 3, y1 - 3, x1 + 3, y1 + 3], fill=(0, 0, 200))
        dr.text((x0 - 12, y0 + 4), "up", fill=(0, 0, 200))
    if grid:
        cw, ch = W / GRID[0], H / GRID[1]
        for i in range(1, GRID[0]):
            dr.line([i * cw, 0, i * cw, H], fill=(200, 200, 230))
        for j in range(1, GRID[1]):
            dr.line([0, j * ch, W, j * ch], fill=(200, 200, 230))
        for i in range(GRID[0]):
            for j in range(GRID[1]):
                dr.text((i * cw + 2, j * ch + 1), f"{chr(65 + i)}{j + 1}", fill=(120, 120, 170))
    if locator is not None:
        loc = Image.fromarray(locator).resize((W // 5, int(W // 5 * locator.shape[0] / locator.shape[1])))
        im.paste(loc, (W - loc.width - 2, H - loc.height - 2))
        dr.rectangle([W - loc.width - 2, H - loc.height - 2, W - 2, H - 2], outline=(0, 0, 0))
    im.save(out)
    return out


def cells(scene, ids, top=3):
    """{"A1": [part, ...]} - the solids most present in each grid cell of an ID image."""
    k = scene.decode(ids)
    H, W = k.shape
    out = {}
    for i in range(GRID[0]):
        for j in range(GRID[1]):
            blk = k[int(j * H / GRID[1]):int((j + 1) * H / GRID[1]), int(i * W / GRID[0]):int((i + 1) * W / GRID[0])]
            v, c = np.unique(blk[blk > 0], return_counts=True)
            if len(v):
                order = np.argsort(-c)[:top]
                out[f"{chr(65 + i)}{j + 1}"] = [scene.f["solids"][scene.names[v[o] - 1]]["owner"] for o in order]
    return out


def crop(step, parts, out, size=(512, 384), scene=None, d=(1, -1, 0.8), context=1.8):
    """A picture of `parts` (owner names) in their surroundings: parts red, the rest as it is."""
    sc = scene or Scene(step)
    mine = [n for n in sc.names if sc.f["solids"][n]["owner"] in set(parts)]
    if not mine:
        return None
    lo, hi = sc.bbox(mine)
    c, h = (lo + hi) / 2, np.maximum((hi - lo) / 2 * context, 50)
    lo2, hi2 = c - h, c + h
    near = [n for n in sc.names if all(sc.f["solids"][n]["bbox"][0][k] <= hi2[k] and sc.f["solids"][n]["bbox"][1][k] >= lo2[k]
                                       for k in range(3))]
    cam = camera_for(lo2, hi2, d, aspect=size[0] / size[1])
    img = sc.render(near, cam, size, highlight=mine)
    return annotate(img, cam, out, grid=False)


def finding_crops(step, res, folder, top=12, scene=None):
    os.makedirs(folder, exist_ok=True)
    sc = scene or Scene(step)
    n = 0
    for x in res["findings"]:
        if n >= top or not x.get("parts") or x["severity"] < 2:
            continue
        p = crop(step, x["parts"][:40], os.path.join(folder, f"{x['id']}.png"), scene=sc)
        if p:
            x["image"] = p
            n += 1
    return n


def scan(step, folder, min_px=8, max_images=150, size=(512, 384), layers=4):
    """The full visual scan. Returns {"images": [...], "coverage": share of solids seen >= min_px wide}."""
    os.makedirs(folder, exist_ok=True)
    sc = Scene(step)
    S = sc.f["solids"]
    names = list(sc.names)
    seen = {n: 0 for n in names}
    images = []
    LO, HI = sc.bbox(names)
    loc_cam = camera_for(LO, HI, (0, 0, 1), aspect=size[0] / size[1])
    locator = sc.render(names, loc_cam, (128, 96))

    def shoot(vis, cam, tag, hl=()):
        if len(images) >= max_images:
            return False
        ids = sc.render(vis, cam, size, mode="id")
        k = sc.decode(ids)
        v, c = np.unique(k[k > 0], return_counts=True)
        new = 0
        for idx, cnt in zip(v, c):
            n = names[idx - 1]
            w = math.sqrt(cnt)   # side of a square of that many pixels
            if w >= min_px and seen[n] < min_px:
                new += 1
            seen[n] = max(seen[n], w)
        if new == 0 and tag != "gestalt":
            return True
        col = sc.render(vis, cam, size, highlight=hl)
        p = os.path.join(folder, f"{len(images):03d}_{tag}.png")
        annotate(col, cam, p, grid=True, locator=locator)
        images.append({"file": p, "tag": tag, "new": new, "cells": cells(sc, ids)})
        return True

    # 1. gestalt: the whole from natural directions
    for d in ((1, -1, 0.7), (-1, 1, 0.7), (1, 1, 0.5), (0, 0, 1)):
        shoot(names, camera_for(LO, HI, d, aspect=size[0] / size[1]), "gestalt")
    # 2. peeling by occlusion from 6 sides, tiles where the smallest parts need more pixels
    for d in ((0, -1, 0), (0, 1, 0), (-1, 0, 0), (1, 0, 0), (0, 0, 1), (0, 0, -1)):
        left = [n for n in names]
        for layer in range(layers):
            if not left or len(images) >= max_images:
                break
            lo, hi = sc.bbox(left)
            cam = camera_for(lo, hi, d, aspect=size[0] / size[1])
            small = sorted(min(np.subtract(S[n]["bbox"][1], S[n]["bbox"][0])[k] for k in range(3) if abs(d[k]) < 0.5)
                           for n in left)
            s_small = max(small[len(small) // 10] if small else 1, 1)
            need = min_px / s_small                        # px per mm needed
            have = size[1] / (2 * cam["half_h"])
            nt = min(4, max(1, math.ceil(need / have)))    # tiles per side
            ids_all = set()
            r = _unit(np.cross(cam["up"], cam["dir"]))
            u = _unit(cam["up"])
            for ti in range(nt):
                for tj in range(nt):
                    c = np.asarray(cam["center"]) + r * (ti - (nt - 1) / 2) * 2 * cam["half_h"] * size[0] / size[1] / nt \
                        + u * (tj - (nt - 1) / 2) * 2 * cam["half_h"] / nt
                    tc = dict(cam, center=c.tolist(), half_h=cam["half_h"] / nt)
                    ids = sc.render(left, tc, (size[0] // 4, size[1] // 4), mode="id")
                    k = sc.decode(ids)
                    if not (k > 0).any():
                        continue
                    shoot(left, tc, f"side{''.join('+-'[x < 0] + 'XYZ'[i] for i, x in enumerate(d) if x)}_L{layer}"
                          + (f"_t{ti}{tj}" if nt > 1 else ""))
                    ids_all |= {names[i - 1] for i in np.unique(k[k > 0])}
            left = [n for n in left if n not in ids_all]
    cov = sum(1 for n in names if seen[n] >= min_px) / max(1, len(names))
    unseen = sorted({S[n]["owner"] for n in names if seen[n] < min_px})
    res = {"ok": True, "images": images, "coverage": round(cov, 3), "unseen": unseen[:200], "n_unseen": len(unseen)}
    with open(os.path.join(folder, "scan.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    return res
