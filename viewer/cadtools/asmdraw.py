"""The drawing of the whole assembly: a picture in space with item numbers and the parts list, `cad4ai drawing M.cad4ai --assembly [--exploded]`.

Item numbers point at the place where the part is best seen (a depth picture of all parts decides), so a number never points at something
hidden; what cannot be seen at all is named in the answer. Exploded: the way out comes from assemble.py, no plan has to exist."""
import math
import os

import numpy as np

from . import bom, core
from . import drawing as D

MANY = 160        # bodies; with more the edges come from triangles
BALL = 3.6        # [mm] radius of an item number
T = {"en": {"no": "No.", "n": "Pcs", "name": "Name, designation", "mat": "Material"}, "cs": {"no": "Poz.", "n": "Ks", "name": "Název, označení", "mat": "Materiál"}}


def items(step, r):
    """[(names, pieces, text, material)] numbered: made parts, bars, bought ones."""
    info = core.parts_info(step) or {}
    out = [(x["all"], x["n"], x["name"], x["material"] or "?") for x in r["make"]]
    out += [(p["all"], p["n"], f"{c['section']} – {p['len']:g} mm", c["material"] or "?") for c in r["cut"] for p in c["pieces"]]
    for x in r["buy"]:
        size = " (" + " × ".join(f"{v:g}" for v in x["size"]) + ")" if x.get("size") else ""
        mat = (core._info_for(info, x["all"][0]) or {}).get("material") if x["all"] else None
        out.append((x["all"], x["n"], (x["code"] or x["name"]) + size, mat or ""))
    return out


def _lines(shapes, R, tol, many):
    """Visible edges of all bodies together."""
    if not many:
        import cadquery as cq
        return D._project(cq.Compound.makeCompound([cq.Shape.cast(s) for s in shapes]).wrapped, R, tol, hidden=False)
    from OCP.BRep import BRep_Tool
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.HLRBRep import HLRBRep_PolyAlgo, HLRBRep_PolyHLRToShape
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_VERTEX
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    a = HLRBRep_PolyAlgo()
    for s in shapes:
        core.mesh(s, tol * 25)
        a.Load(s)
    a.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*R[2]), gp_Dir(*R[0]))))
    a.Update()
    to = HLRBRep_PolyHLRToShape()
    to.Update(a)
    out = {"vis": [], "thin": [], "hid": []}
    for get in (to.VCompound, to.OutLineVCompound):
        c = get()
        e = TopExp_Explorer(c, TopAbs_EDGE) if c is not None and not c.IsNull() else None
        while e is not None and e.More():
            v, p = TopExp_Explorer(e.Current(), TopAbs_VERTEX), []
            while v.More():
                q = BRep_Tool.Pnt_s(TopoDS.Vertex_s(v.Current()))
                p.append((q.X(), q.Y()))
                v.Next()
            if len(p) > 1:
                out["vis"].append(np.array(p[:2]))
            e.Next()
    return out


def _anchors(tris, group, R, n, px=900):
    """For every item the point in the middle of its largest visible patch, in the plane of the picture. {item: (x, y)}"""
    from scipy import ndimage

    from . import _block
    L = np.concatenate(tris) @ R.T
    who = np.concatenate([np.full(len(t), g) for t, g in zip(tris, group)])
    lo, hi = L.min((0, 1)), L.max((0, 1))
    k = px / max(hi[0] - lo[0], hi[1] - lo[1])
    W, H = int((hi[0] - lo[0]) * k) + 3, int((hi[1] - lo[1]) * k) + 3
    ids = _block.picture((L - lo) * np.array([k, k, 1.0]) + np.array([1.0, 1.0, 0]), who, W, H)
    out = {}
    for g in range(n):
        m = ids == g
        if m.sum() < 6:
            continue
        i, j = np.nonzero(m)
        s = (slice(max(i.min() - 1, 0), i.max() + 2), slice(max(j.min() - 1, 0), j.max() + 2))
        d = ndimage.distance_transform_edt(np.pad(m[s], 1))[1:-1, 1:-1]
        a, b = np.unravel_index(int(np.argmax(d)), d.shape)
        out[g] = (np.array([a + s[0].start - .5, b + s[1].start - .5]) / k + lo[:2], float(d[a, b]) / k)
    return out


def _offsets(step):
    """{part name: how far it stands away} in the exploded picture."""
    from . import assemble
    r = core.cached(step, "assembly", "v5|None", lambda: assemble._plain(assemble.order(step)))
    out = {}
    for s in assemble.explode(r)["steps"]:
        for n in s["parts"]:
            out[n] = np.array(s["direction"]) * s["distance"]
    return out


def sheet(step, size=None, lang="en", exploded=False):
    model, r, t = core.load(step), bom.bom(step, lang=lang), T[lang]
    rows = items(step, r)
    of = {n: g for g, (names, _, _, _) in enumerate(rows) for n in names}
    off = _offsets(step) if exploded else {}
    shapes, tris, group = [], [], []
    for i in model:
        s = i.shape
        if i.name in off:
            from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
            from OCP.gp import gp_Trsf, gp_Vec
            m = gp_Trsf()
            m.SetTranslation(gp_Vec(*map(float, off[i.name])))
            s = BRepBuilderAPI_Transform(s, m, False).Shape()
        V, F = core.mesh(s)
        shapes.append(s)
        tris.append(V[F])
        group.append(of.get(i.owner, len(rows)))
    z = D._u(np.array([.62, -1.0, .62]))
    x = D._u(np.cross([0, 0, 1.0], z))
    R = np.array([x, np.cross(z, x), z])
    diag = float(np.linalg.norm(np.ptp(np.concatenate(tris).reshape(-1, 3), axis=0)))
    geo = _lines(shapes, R, max(.004, diag * 4e-5), len(shapes) > MANY)
    at = _anchors(tris, group, R, len(rows))
    P = np.concatenate(tris).reshape(-1, 3) @ R[:2].T
    lo, hi = P.min(0), P.max(0)

    nm = size or ("A3" if len(rows) <= 44 else "A2")
    W, H = D.SHEETS[nm]
    sh, lw, rh = D.Sheet(W, H), 132, 4.6
    sh.line([(10, 10), (W - 10, 10), (W - 10, H - 10), (10, H - 10), (10, 10)], "frame")
    fit = int((H - 20 - 32 - 6) // rh)                  # lines of the list beside the picture; the rest goes to a list of its own
    first, more = rows[:fit], rows[fit:]
    box = (10 + 16, 10 + 14, W - 10 - lw - 14, H - 10 - 12)
    s = min((box[2] - box[0]) / (hi - lo)[0], (box[3] - box[1]) / (hi - lo)[1])
    nice = next((q for q in (20, 10, 5, 2, 1, .5, .2, .1, .05, .02, .01) if q <= s), s)
    s = nice if nice > .72 * s else s
    c = np.array([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2])
    put = lambda p: (np.asarray(p) - (lo + hi) / 2) * s + c  # noqa: E731
    for key in ("thin", "vis"):
        for p in geo[key]:
            sh.line(put(p), "thin" if key == "thin" else "fine")
    _numbers(sh, {g: put(p) for g, (p, _) in at.items()}, box)
    _list(sh, first, 0, W - 10 - lw, 10 + 32, lw, rh, t)
    sheets = [sh]
    while more:
        n = int((H - 34) // rh)
        q = D.Sheet(W, H)
        q.line([(10, 10), (W - 10, 10), (W - 10, H - 10), (10, H - 10), (10, 10)], "frame")
        start = len(rows) - len(more)
        _list(q, more[:n], start, 14, 14, W - 28, rh, t)
        more = more[n:]
        sheets.append(q)
    name = os.path.splitext(os.path.basename(os.path.normpath(step)))[0]
    info = core.parts_info(step) or {}
    kg = sum(q["vol"] * core.density_of((core._info_for(info, q["name"]) or {}).get("material")) for q in bom._pieces(step)) / 1e6
    D._title_block(sh, name, "", f"{D._fmt(kg, lang)} kg" if kg else "-", (f"{D._fmt(s, lang)}:1" if s >= 1 else f"1:{D._fmt(1 / s, lang)}") if abs(s - nice) < 1e-9 else "-",
                   {"tolerance": "-", "edges": "-"}, "-", nm, lang)
    hidden = [rows[g][2] for g in range(len(rows)) if g not in at]
    return sheets, {"sheet": nm, "items": len(rows), "numbered": len(at), "exploded": exploded, "hidden": hidden, "pages": len(sheets), "open": r["open"]}


def write(step, out, size=None, lang="en", exploded=False):
    """.html (all pages, to print), .svg or .dxf (the first page)."""
    from . import fsutil
    ext = os.path.splitext(out)[1].lower()
    if ext not in (".svg", ".dxf", ".html"):
        raise ValueError("--out is a .svg, .dxf or .html file")
    sheets, r = sheet(step, size, lang, exploded)
    if ext == ".dxf":
        sheets[0].dxf(out)
    else:
        fsutil.atomic_write(out, sheets[0].svg() if ext == ".svg" else D.to_html([(s, s.svg()) for s in sheets], os.path.basename(step)))
    return {"ok": True, "file": os.path.abspath(out), **r}


def _numbers(sh, at, box):
    """Item numbers round the picture: each on the side it is nearest to, in the order of their points, so leaders do not cross."""
    if not at:
        return
    x0, y0, x1, y1 = box
    L, R = x0 - 9, x1 + 9
    B, U = y0 - 7, y1 + 6
    side = {"l": [], "r": [], "b": [], "u": []}
    cap = {"l": int((y1 - y0) // (2 * BALL + 1.6)), "r": int((y1 - y0) // (2 * BALL + 1.6)), "b": int((x1 - x0) // (2 * BALL + 1.6)), "u": int((x1 - x0) // (2 * BALL + 1.6))}
    for g, p in sorted(at.items(), key=lambda kv: min(kv[1][0] - x0, x1 - kv[1][0], kv[1][1] - y0, y1 - kv[1][1])):
        way = sorted((("l", p[0] - x0), ("r", x1 - p[0]), ("b", (p[1] - y0) * 1.3), ("u", (y1 - p[1]) * 1.3)), key=lambda t: t[1])
        k = next((k for k, _ in way if len(side[k]) < cap[k]), None)
        if k:
            side[k].append((g, p))
    for k, v in side.items():
        a = 1 if k in "lr" else 0
        v.sort(key=lambda t: t[1][a])
        lo, hi = (y0, y1) if a else (x0, x1)
        pos = D._spread([p[a] for _, p in v], 2 * BALL + 1.6)
        if pos:
            shift = max(0, lo - pos[0]) or min(0, hi - pos[-1])
            pos = D._spread([min(max(q + shift, lo), hi) for q in pos], 2 * BALL + 1.6)
        for (g, p), q in zip(v, pos):
            c = np.array([L if k == "l" else R, q] if a else [q, B if k == "b" else U])
            d = c - p
            d /= np.linalg.norm(d) or 1
            sh.dot(p)
            sh.line([p, c - d * BALL], "dim")
            w = np.linspace(0, 2 * math.pi, 33)
            sh.line(np.c_[c[0] + BALL * np.cos(w), c[1] + BALL * np.sin(w)], "thin")
            sh.text(c[0], c[1] - 1.1, g + 1, 2.8, "middle")


def _list(sh, rows, start, x, y, w, rh, t):
    """The parts list, from the bottom up as on every assembly drawing."""
    cols = (9, 10, w - 9 - 10 - 34, 34)
    xs = np.r_[x, x + np.cumsum(cols)]
    for i, (_, n, text, mat) in enumerate(rows):
        yy = y + i * rh
        sh.line([(x, yy), (x + w, yy)], "dim")
        for a, v, wide in zip(xs, (start + i + 1, n, text, mat), cols):
            v = str(v)
            most = int((wide - 2) / (2.1 * .72))
            sh.text(a + 1, yy + 1.3, v if len(v) <= most else v[:most - 1] + "…", 2.1)
    top = y + len(rows) * rh
    sh.line([(x, top), (x + w, top)], "frame")
    for a, v in zip(xs, (t["no"], t["n"], t["name"], t["mat"])):
        sh.text(a + 1, top + 1.3, v, 2.1, bold=True)
    for a in xs:
        sh.line([(a, y), (a, top + rh)], "dim")
    sh.line([(x, top + rh), (x + w, top + rh)], "frame")
