"""The work on one part, step by step, with a picture of every set-up: which side is up, what holds it, what is cut there, which holes.

    cad4ai work M PART [--out F.html] [--lang cs]
People copy the set-up they see, so the picture shows the part as it lies on the machine, seen from the tool: orange is cut now, grey is done,
pale is still to come. The order is a proposal: the side from which most can be reached first. Feeds, tools and tolerances are the shop's."""
import base64
import html
import io
import math
import os

import numpy as np

from . import core, make

T = {"en": {"saw": "Saw off {}: {} mm", "board": "board {} mm", "stock": "Stock", "raw": "raw block, {} mm", "setup": "Set-up {}", "up": "{} up", "vise": "in a vise on the two faces {} mm apart", "rawvise": "raw block in the vise, grip the lower {} mm",
            "vee": "lying in V-blocks (or a dividing head)", "bore": "{}x bore d{}{}", "table": "clamped on the table (no parallel faces for a vise)", "cut": "cut the orange faces ({} mm2)", "hole": "{}x hole d{}{}", "thr": " through", "deep": " {} deep", "tap": ", tap {}",
            "turn1": "First chucking", "turn2": "Second chucking", "bar": "bar d{} x {}", "chuck": "in the chuck, {} out", "turned": "turn the orange faces", "bed": "On the bed", "print": "{}, support {} mm2",
            "sheet": "Sheet {} mm", "flat": "cut the outline and the holes in one go", "bend": "Bends", "bends": "{} bend(s), blank by `cad4ai unfold`", "after": "Finish", "burr": "deburr all edges, check the sizes of the drawing",
            "no": "it cannot be made like this as drawn: {}", "legend": "orange: made in this step, grey: done, pale: still to come"},
     "cs": {"saw": "Uříznout {}: {} mm", "board": "deska {} mm", "stock": "Polotovar", "raw": "hranol {} mm", "setup": "Upnutí {}", "up": "nahoře {}", "vise": "ve svěráku za dvě plochy {} mm od sebe", "rawvise": "hranol ve svěráku, držet za spodních {} mm",
            "vee": "v prizmatech (nebo v dělicím přístroji)", "bore": "{}x vyvrtat na d{}{}", "table": "upínkami na stole (nemá rovnoběžné plochy pro svěrák)", "cut": "obrobit oranžové plochy ({} mm2)", "hole": "{}x díra d{}{}", "thr": " skrz", "deep": " hloubka {}", "tap": ", závit {}",
            "turn1": "První upnutí", "turn2": "Druhé upnutí", "bar": "tyč d{} x {}", "chuck": "ve sklíčidle, ven míří {}", "turned": "soustružit oranžové plochy", "bed": "Na podložce", "print": "{}, podpory {} mm2",
            "sheet": "Plech {} mm", "flat": "vypálit obrys i díry najednou", "bend": "Ohyby", "bends": "{} ohyb(ů), rozvin: `cad4ai unfold`", "after": "Dokončení", "burr": "odjehlit hrany, zkontrolovat rozměry podle výkresu",
            "no": "takhle to podle modelu vyrobit nejde: {}", "legend": "oranžová: vzniká v tomto kroku, šedá: hotovo, světlá: teprve přijde"}}
NOW, DONE, LATER = (240, 140, 40), (150, 156, 166), (226, 230, 236)


class _Faces:
    """The faces of a part with the directions they are reached from."""

    def __init__(self, shape):
        from . import dfm
        self.p = make._Part(shape)
        self.tri, self.n, self.area, self.fid = dfm._facets(shape, 0.1)
        self.ids = np.unique(self.fid)
        self.size = {f: float(self.area[self.fid == f].sum()) for f in self.ids}

    def seen(self, d, share=0.6):
        """The faces a tool from d gets at."""
        out = set()
        for f in self.ids:
            k = np.nonzero(self.fid == f)[0]
            k = k[np.argsort(-self.area[k])[:9]]
            ok = [self.n[i] @ d > -0.02 and self.p.free(self.tri[i].mean(0) + 0.02 * self.n[i], d) for i in k]
            if np.mean(ok) >= share:
                out.add(f)
        return out

    def vise(self, d, done):
        """(width, area) of the best pair of flat parallel faces that stand along d, faces already made first; None without one."""
        best, planes = None, []
        for f in self.ids:
            k = self.fid == f
            m = self.n[k].mean(0)
            if np.linalg.norm(m) > 0.9999 and abs(m @ d) < 0.01 and self.size[f] > 60:
                planes.append((f, m, float(self.tri[k][0, 0] @ m), self.size[f]))
        for i, a in enumerate(planes):
            for b in planes[i + 1:]:
                w = a[2] + b[2]
                wide = float(np.ptp(self.tri.reshape(-1, 3) @ a[1]))       # a thin rib in the middle of a big part is no place for a jaw
                if a[1] @ b[1] < -0.9999 and 2 < w < 200 and w > 0.6 * wide and min(a[3], b[3]) > 0.01 * sum(self.size.values()):
                    s = min(a[3], b[3]) * (3 if a[0] in done and b[0] in done else 1)
                    if best is None or s > best[1]:
                        best = (w, s)
        return best

    def picture(self, up, now, done, px=520):
        from PIL import Image
        from .insight.render import camera_for, draw
        side = np.cross(up, np.eye(3)[int(np.argmin(np.abs(up)))])
        side /= np.linalg.norm(side)
        look = 0.75 * side + 0.45 * np.cross(up, side) + 0.62 * np.asarray(up)
        V = self.tri.reshape(-1, 3)
        items = []
        for which, col in ((now, NOW), (done - now, DONE), (set(self.ids) - now - done, LATER)):
            k = np.isin(self.fid, list(which))
            if k.any():
                items.append((self.tri[k].reshape(-1, 3), np.arange(3 * int(k.sum())).reshape(-1, 3), col))
        img = draw(items, [camera_for(V.min(0), V.max(0), look, up, 4 / 3)], (px, px * 3 // 4))[0]
        b = io.BytesIO()
        Image.fromarray(img).save(b, "PNG")
        return b.getvalue()


def _holes(shape):
    """[(centre, axis, d, length, through)] of the round holes."""
    from .digest import _cyl_features
    out = []
    for c in _cyl_features(shape):
        if c["concave"] and c["ang"] > 1.9 * math.pi and 2 * c["r"] <= 40:
            o, a = np.array(c["foot"]), np.array(c["dir"])
            out.append((o + a * (c["t0"] + c["t1"]) / 2, a, 2 * c["r"], c["t1"] - c["t0"]))
    return out


def plan(step, part, lang="en"):
    """{"part", "process", "steps": [{"title", "hold", "do": [..], "png"}], "why"}"""
    from . import native
    from .std import THREAD
    t = T[lang]
    inst = core.find(core.load(step), [part])[0]
    info = {**(inst.info or {}), **core._info_for(core.parts_info(step), inst.owner)}
    up = (info.get("print") or {}).get("up") if isinstance(info.get("print"), dict) else None
    can = make.shape_of(inst.shape, up)
    can = make.boards(can, inst.shape, info.get("material"))
    how = make.process_of(info) or make.choose(can, info.get("material"))
    out = {"ok": True, "part": inst.owner, "material": info.get("material"), "process": how, "steps": [], "legend": t["legend"], "why": []}
    if how not in can or not can[how]["ok"]:
        out["why"] = [t["no"].format("; ".join((can.get(how) or can["mill"])["why"]) or str(how))]
        if how not in can:
            return out
    f, done = _Faces(inst.shape), set()
    marks = []
    if native.is_native(step):
        s = native._model_manifest(native.folder_of(step))["shapes"].get(str(getattr(inst, "fp", None) or "").split("|")[0], {})
        marks = [2 * r[1] for r in (s.get("threads") or {}).values()]
    taps = {round(v[1], 2): f"M{float(k[1:]):g}" for k, v in THREAD.items()}
    holes, V = _holes(inst.shape), f.tri.reshape(-1, 3)

    def drill(d, left):
        """The holes open towards d, as text; they are taken from `left`."""
        rows = {}
        for h in list(left):
            c, a, dia, long = h
            if abs(a @ d) < 0.9999:
                continue
            top = c + d * (long / 2 - 0.05)
            if not f.p.free(top, d):
                continue
            thr = f.p.free(c - d * (long / 2 - 0.05), -d)
            left[:] = [x for x in left if x is not h]
            tap = taps.get(round(dia, 2)) if any(abs(m - dia) < 0.05 for m in marks) else None
            rows.setdefault((round(dia, 2), round(long, 1), thr, tap), []).append(1)
        return [t["bore" if k[0] > 25 else "hole"].format(len(n), f"{k[0]:g}", t["thr"] if k[2] else t["deep"].format(f"{k[1]:g}")) + (t["tap"].format(k[3]) if k[3] else "") for k, n in rows.items()]

    def add(title, hold, do, d, now):
        out["steps"].append({"title": title, "hold": hold, "do": [x for x in do if x], "up": core.r(np.asarray(d, float).tolist(), 3), "png": f.picture(np.asarray(d, float), now, done)})

    def mills(dirs, first):
        nonlocal done
        for k, d in enumerate(dirs):
            d = np.asarray(d, float)
            now = f.seen(d) - done
            what = drill(d, holes)
            if not now and not what:
                continue
            n = len(out["steps"]) + 1
            v = f.vise(d, done)
            high = float(np.ptp(V @ d))
            hold = t["rawvise"].format(f"{max(3, min(8, 0.25 * high)):.0f}") if first and not k else t["vee"] if how == "turn" and abs(d @ f.p.turned()[0]) < 0.1 else t["vise"].format(f"{v[0]:g}") if v else t["table"]
            add(f"{t['setup'].format(n)}: {t['up'].format(make._side(d))}", hold, [t["cut"].format(round(sum(f.size[x] for x in now))) if now else ""] + what, d, now)
            done |= now
    if how == "mill":
        dirs = [np.array(d) for d in can["mill"]["from"]]
        if dirs:
            z = dirs[0]
            x = np.cross(z, np.eye(3)[int(np.argmin(np.abs(z)))])
            x /= np.linalg.norm(x)
            size = sorted((float(np.ptp(V @ a)) + 4 for a in (x, np.cross(z, x), z)), reverse=True)
            out["stock"] = t["raw"].format(" x ".join(f"{math.ceil(s):g}" for s in size))
        mills(dirs, True)
    elif how == "turn":
        axis = f.p.turned()[0]
        bar = can["turn"]["bar"]
        out["stock"] = t["bar"].format(f"{math.ceil(bar[0] + 2):g}", f"{math.ceil(bar[1] + 4):g}")
        r0 = f.p.turned()[2]
        round_ = set()
        for x in f.ids:                                        # what goes round the axis or stands square to it
            k = f.fid == x
            m, c = f.n[k], f.tri[k].mean(1) - r0
            rad = c - np.outer(c @ axis, axis)
            if np.all(np.abs(m @ axis) > 0.9999) or np.all(np.linalg.norm(np.cross(rad, m), axis=1) < 0.03 * np.linalg.norm(rad, axis=1) + np.abs(m @ axis) * np.linalg.norm(rad, axis=1) + 0.02):
                round_.add(x)
        mid = float(np.median(V @ axis))
        for title, d in ((t["turn1"], axis), (t["turn2"], -axis)):
            now = {x for x in round_ - done if (np.average(f.tri[f.fid == x].mean(1) @ d, weights=f.area[f.fid == x]) >= (mid if d is axis else -mid) - 1e-6) or d is not axis}
            what = drill(d, holes)
            if now or what:
                add(title, t["chuck"].format(make._side(d)), [t["turned"] if now else ""] + what, d, now)
                done |= now
        if set(f.ids) - done:
            mills(can["mill"]["from"], False)
    elif how == "saw":
        q = can["saw"]
        size = f"{q['length']:g}" + (f" x {q['wide']:g}" if "wide" in q else "")
        if "wide" in q:
            q = {**q, "stock": t["board"].format(q["stock"].split()[0])}
        out["stock"] = f"{q['stock']}, {size} mm"
        ends = {x for x in f.ids if abs(np.average(f.n[f.fid == x] @ np.array(q["axis"], float), weights=f.area[f.fid == x])) > .5}
        add(t["saw"].format(q["stock"], size), "", q["why"], np.array(q["axis"], float), ends)
        done = set(f.ids) if q["plain"] else ends
        if not q["plain"]:
            mills(can["mill"]["from"], False)
    elif how in ("laser", "bend"):
        d = f.p.plate()[0] if how == "laser" else f.p.frame()[0]
        th = can[how]["t"]
        out["stock"] = t["sheet"].format(f"{th:g}")
        add(t["sheet"].format(f"{th:g}"), "", [t["flat"]] + (can[how]["why"] if how == "laser" else []), d, set(f.ids))
        done = set(f.ids)
        if how == "bend":
            add(t["bend"], "", [t["bends"].format(can["bend"]["bends"])], d, set())
    elif how == "print":
        q = can["print"]
        add(t["bed"], "", [t["print"].format(t["up"].format(make._side(q["up"])), q["support_mm2"])], q["up"], set(f.ids))
        done = set(f.ids)
    out["steps"].append({"title": t["after"], "hold": "", "do": [t["burr"]], "up": None, "png": None})
    out["left"] = round(sum(f.size[x] for x in set(f.ids) - done))
    out["holes_left"] = len(holes) if how in ("mill", "turn") else 0
    return out


def page(r, lang="en"):
    """One HTML file, pictures inside."""
    e, t = lambda v: html.escape(str(v)), T[lang]
    L = [f"<!doctype html><html lang={lang}><meta charset=utf-8><title>{e(r['part'])}</title><style>body{{font:14px/1.5 'Segoe UI',system-ui,sans-serif;margin:24px auto;max-width:900px;"
         "padding:0 16px;color:#1b1e24;background:#fff}h1{font-size:21px;margin:0}p{margin:2px 0;color:#5a6170}section{display:flex;gap:20px;border-top:1px solid #dfe2e8;padding:14px 0;"
         "break-inside:avoid;flex-wrap:wrap}img{width:340px;max-width:100%;border:1px solid #dfe2e8}h2{font-size:15px;margin:0 0 4px}ul{margin:6px 0;padding-left:18px}</style>",
         f"<h1>{e(r['part'])}</h1><p>{e(r['material'] or '')} · {e(r['process'])}" + (f" · {t['stock'].lower()}: {e(r['stock'])}" if r.get("stock") else "") + f"</p><p>{e(r['legend'])}</p>"]
    L += [f"<p><b>{e(w)}</b></p>" for w in r["why"]]
    for s in r["steps"]:
        img = f"<img alt='' src='data:image/png;base64,{base64.b64encode(s['png']).decode()}'>" if s["png"] else ""
        L.append(f"<section>{img}<div><h2>{e(s['title'])}</h2><p>{e(s['hold'])}</p><ul>" + "".join(f"<li>{e(x)}</li>" for x in s["do"]) + "</ul></div></section>")
    return "\n".join(L) + "</html>"


def write(step, part, out=None, lang="en"):
    r = plan(step, part, lang)
    p = out or os.path.join(core.out_dir(step, "work"), f"{r['part']}.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(page(r, lang))
    return {**{k: v for k, v in r.items() if k not in ("steps", "legend")}, "file": os.path.abspath(p),
            "steps": [{k: v for k, v in s.items() if k != "png" and v} for s in r["steps"]]}
