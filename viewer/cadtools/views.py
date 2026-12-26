"""One labelled 2x2 picture (front, top, right, iso) of a model, drawn offscreen with VTK.

Replaces several viewer screenshots: one small PNG with edges, the names of the biggest parts on what is seen of them and the
dimensions of the envelope. Optional: --highlight parts drawn in red, others greyed. The meshes are the viewer's own
(native.pack: every shape once, kept beside the model), so 1130 parts take seconds.
"""
import hashlib
import json
import os
import re
import struct
from types import SimpleNamespace

import numpy as np

from . import core, native

VIEWS = {  # name: (view direction towards the viewer, up)
    "front (-Y)": ((0, -1, 0), (0, 0, 1)),
    "top (+Z)": ((0, 0, 1), (0, 1, 0)),
    "right (+X)": ((1, 0, 0), (0, 0, 1)),
    "iso": ((1, -1, 1), (0, 0, 1)),
}
PAL = [(91, 140, 201), (224, 160, 64), (107, 179, 107), (201, 107, 107), (154, 127, 196), (79, 176, 176), (201, 163, 91),
       (140, 140, 140), (212, 127, 176), (127, 160, 212)]
RED, GREY = (208, 64, 64), (200, 200, 200)
HEAD, TITLE = 18, 14   # [px] heights of the picture's headline and of a view's title


def meshes(step):
    """[(part, points Nx3, triangles Mx3)] in model coordinates."""
    blob = native.expand_pack(native.pack(step if native.is_native(step) else native.from_step(step)))
    size, = struct.unpack_from("<I", blob)
    head, o, out = json.loads(blob[4:4 + size]), 4 + size + (-size % 4), []
    for h in head["parts"]:
        pos = np.frombuffer(blob, "<f4", count=h["np"], offset=o).reshape(-1, 3)
        o += 4 * (h["np"] + h["nn"])
        tri = np.frombuffer(blob, "<u4", count=h["ni"], offset=o).reshape(-1, 3)
        o += 4 * h["ni"]
        out.append((h["name"], pos, tri.astype(np.int64)))
    return out


def _visible(img):
    """{item number: (pixels, (x, y) of one in the middle, highest y)} of a flat picture whose colours are the numbers + 1."""
    k = img[..., 0].astype(np.int64) | (img[..., 1].astype(np.int64) << 8) | (img[..., 2].astype(np.int64) << 16)
    ys, xs = np.nonzero(k)
    order = np.argsort(k[ys, xs], kind="stable")
    ys, xs = ys[order], xs[order]
    ids, start = np.unique(k[ys, xs], return_index=True)
    out = {}
    for i, x, y in zip(ids, np.split(xs, start[1:]), np.split(ys, start[1:])):
        near = np.argmin((x - x.mean()) ** 2 + (y - y.mean()) ** 2)
        out[int(i) - 1] = (len(x), (int(x[near]), int(y[near])), int(y.min()))
    return out


def _labels(dr, seen, names, first, count, font):
    """Names on what is seen of the parts: those in `first` (above the part, so its red is seen), then the biggest; one
    that would cover another is left out."""
    taken = []
    for k, (n, at, high) in sorted(seen.items(), key=lambda i: (names[i[0]] not in first, -i[1][0])):
        mine = names[k] in first
        if len(taken) >= count or (n < 12 and not mine):
            break
        if mine:
            at = (at[0], max(8, high - 8))
        text = re.sub(r"\s+", " ", names[k])[:24]
        x0, y0, x1, y1 = dr.textbbox(at, text, font=font, anchor="mm")
        box = (x0 - 2, y0 - 1, x1 + 2, y1 + 1)
        if any(box[0] < t[2] and t[0] < box[2] and box[1] < t[3] and t[1] < box[3] for t in taken):
            continue
        taken.append(box)
        dr.rectangle(box, fill=(255, 255, 255, 200))
        dr.text(at, text, font=font, fill=(0, 0, 0, 255), anchor="mm")
    return len(taken)


KEEP = 12


def _file(step, tag):
    """A new name for every model version and request, so an image viewer never shows a stale picture. The last KEEP pictures of
    this model stay: several are asked for in a row (whole, a detail, a cut) and looked at afterwards."""
    d = core.out_dir(step, "views")
    p = os.path.join(d, f"views_{hashlib.sha1(tag.encode()).hexdigest()[:10]}.png")
    old = []
    for f in os.scandir(d):
        if f.name.endswith(".png") and f.name != os.path.basename(p):
            try:
                old.append((f.stat().st_mtime_ns, f.path))
            except OSError:
                pass
    for _, f in sorted(old, reverse=True)[KEEP - 1:]:
        try:
            os.remove(f)
        except OSError:
            pass
    return p


CLIP = re.compile(r"^\s*([xyz])\s*(<=|>=|<|>)\s*(-?\d+(?:\.\d+)?)\s*$", re.I)


def clip_triangles(pts, tri, axis, op, value):
    """The part of a triangle mesh on one side of the plane `axis` = value (op "<=" / "<" keeps the low side, ">=" /
    ">" the high side). Triangles across the plane are cut exactly (a big flat face is two triangles: dropping by the
    centroid would leave half the face). -> (points, triangles), unused points dropped."""
    s = pts[:, axis] - value
    if op in (">=", ">"):
        s = -s
    inside = s <= 1e-12
    k = inside[tri].sum(1)
    keep = tri[k == 3]
    extra, new = [], []
    n = len(pts)
    for t in tri[(k > 0) & (k < 3)]:
        poly = []
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]
            if s[a] <= 1e-12:
                poly.append(pts[a])
            if (s[a] <= 1e-12) != (s[b] <= 1e-12):
                u = s[a] / (s[a] - s[b])
                poly.append(pts[a] + u * (pts[b] - pts[a]))
        base = n + len(extra)
        extra += poly
        new += [[base, base + j, base + j + 1] for j in range(1, len(poly) - 1)]
    allp = np.vstack([pts] + ([np.array(extra, float)] if extra else []))
    allt = np.vstack([keep.reshape(-1, 3)] + ([np.array(new, np.int64)] if new else []))
    used = np.unique(allt)
    remap = np.full(len(allp), -1, np.int64)
    remap[used] = np.arange(len(used))
    return allp[used], remap[allt]


def _parse_clip(spec):
    m = CLIP.match(spec or "")
    if not m:
        raise ValueError(f"--clip '{spec}': write it like x<=120, z>=-5 (axis x|y|z, <= or >=, a number in mm)")
    return "xyz".index(m.group(1).lower()), m.group(2), float(m.group(3))


def _cut_to_box(pts, tri, lo, hi):
    for ax in range(3):
        if len(tri):
            pts, tri = clip_triangles(pts, tri, ax, ">=", lo[ax])
        if len(tri):
            pts, tri = clip_triangles(pts, tri, ax, "<=", hi[ax])
    return pts, tri


def render(step, size=900, highlight=None, labels=40, out=None, focus=None, margin=None, clip=None):
    """The 2x2 picture. Detail views: focus = part names / patterns the views frame (bbox + margin, default the bigger
    of 10 mm and half their size); the other parts are cut to that frame and drawn grey. clip = "x<=120" cuts the
    model by a plane (a cutaway)."""
    folder = step if native.is_native(step) else native.from_step(step)
    all_names = [SimpleNamespace(name=n) for n in native.colors(folder)["names"]]
    hl = {i.name for i in core.find(all_names, highlight)} if highlight else None
    fo = {i.name for i in core.find(all_names, focus)} if focus else None
    cl = _parse_clip(clip) if clip else None
    p = out or _file(step, f"3|{core.file_key(step)}|{size}|{sorted(hl or [])}|{labels}|{sorted(fo or [])}|{margin}|{clip}")
    if not out and os.path.isfile(p):
        return {"ok": True, "image": p, "px": size, "cached": True}
    from PIL import Image, ImageDraw, ImageFont
    from .insight.render import camera_for, draw
    parts = [m for m in meshes(folder) if len(m[2])]
    if cl:
        parts = [(n,) + clip_triangles(pt, t, *cl) for n, pt, t in parts]
        parts = [m for m in parts if len(m[2])]
    frame = None
    if fo:
        fp = [m for m in parts if m[0] in fo]
        if not fp:
            raise ValueError(f"--focus {focus}: no part of the model matches (after the clip)")
        flo = np.min([pt.min(0) for _, pt, _ in fp], 0)
        fhi = np.max([pt.max(0) for _, pt, _ in fp], 0)
        mg = float(margin) if margin is not None else max(10.0, 0.5 * float((fhi - flo).max()))
        flo, fhi = flo - mg, fhi + mg
        parts = [m if m[0] in fo else (m[0],) + _cut_to_box(m[1], m[2], flo, fhi) for m in parts]
        parts = [m for m in parts if len(m[2])]
        frame = [[round(float(v), 3) for v in flo], [round(float(v), 3) for v in fhi]]
    if not parts:
        raise ValueError("the model has no solids to draw")
    names = [n for n, _, _ in parts]
    if frame:
        lo, hi = np.array(frame[0]), np.array(frame[1])
    else:
        lo, hi = (np.array(f([f(p, 0) for _, p, _ in parts], 0), float) for f in (np.min, np.max))
    w, h = size // 2, (size - HEAD) // 2 - TITLE

    def colour(k, n):
        if hl is not None:
            return RED if n in hl else GREY
        if fo is not None and n not in fo:
            return GREY
        return PAL[k % len(PAL)]
    cams = [camera_for(lo, hi, d, up, w / h) for d, up in VIEWS.values()]
    pictures = draw([(p, t, colour(k, n)) for k, (n, p, t) in enumerate(parts)], cams, (w, h))
    numbers = draw([(p, t, (k & 255, k >> 8 & 255, k >> 16 & 255)) for k, (_, p, t) in enumerate(parts, 1)], cams, (w, h), flat=True)
    page = Image.new("RGB", (size, size), "white")
    dr, font, small = ImageDraw.Draw(page), ImageFont.load_default(12), ImageFont.load_default(9)
    shown, seen = 0, set()
    for k, (title, picture, number) in enumerate(zip(VIEWS, pictures, numbers)):
        view, vis = Image.fromarray(picture), _visible(number)
        seen |= {names[i] for i in vis}
        if title != "iso":
            shown += _labels(ImageDraw.Draw(view, "RGBA"), vis, names, hl or (), labels if hl is None else min(labels, len(hl) + 10), small)
        x, y = k % 2 * w, HEAD + k // 2 * (h + TITLE)
        dr.text((x + w / 2, y + TITLE / 2), title, font=font, fill="black", anchor="mm")
        page.paste(view, (x, y + TITLE))
    sz = hi - lo
    what = (f"detail of {', '.join(sorted(fo))[:40]}: frame " if fo else "") + f"{sz[0]:.1f} x {sz[1]:.1f} x {sz[2]:.1f} mm"
    dr.text((size / 2, HEAD / 2), f"{os.path.basename(step)}  {what}, {len(parts)} parts" + (f", cut {clip}" if clip else ""),
            font=font, fill="black", anchor="mm")
    page.save(p)
    res = {"ok": True, "image": p, "px": size, "labels": shown}
    if frame:
        res["frame"] = frame
    if clip:
        res["clip"] = clip
    hidden = sorted((hl or set()) - seen)
    if hidden:   # red, but behind other parts in all four views
        res["not_visible"] = hidden[:20]
    return res
