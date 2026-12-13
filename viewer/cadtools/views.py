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


def _file(step, tag):
    """A new name for every model version and request, so an image viewer never shows a stale picture; the older
    pictures of this model go."""
    d = core.out_dir(step, "views")
    p = os.path.join(d, f"views_{hashlib.sha1(tag.encode()).hexdigest()[:10]}.png")
    for f in os.listdir(d):
        if f.endswith(".png") and f != os.path.basename(p):
            try:
                os.remove(os.path.join(d, f))
            except OSError:
                pass
    return p


def render(step, size=900, highlight=None, labels=40, out=None):
    folder = step if native.is_native(step) else native.from_step(step)
    hl = {i.name for i in core.find([SimpleNamespace(name=n) for n in native.colors(folder)["names"]], highlight)} if highlight else None
    p = out or _file(step, f"2|{core.file_key(step)}|{size}|{sorted(hl or [])}|{labels}")
    if not out and os.path.isfile(p):
        return {"ok": True, "image": p, "px": size, "cached": True}
    from PIL import Image, ImageDraw, ImageFont
    from .insight.render import camera_for, draw
    parts = [m for m in meshes(folder) if len(m[2])]
    if not parts:
        raise ValueError("the model has no solids to draw")
    names = [n for n, _, _ in parts]
    lo, hi = (np.array(f([f(p, 0) for _, p, _ in parts], 0), float) for f in (np.min, np.max))
    w, h = size // 2, (size - HEAD) // 2 - TITLE
    cams = [camera_for(lo, hi, d, up, w / h) for d, up in VIEWS.values()]
    pictures = draw([(p, t, PAL[k % len(PAL)] if hl is None else RED if n in hl else GREY)
                     for k, (n, p, t) in enumerate(parts)], cams, (w, h))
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
    dr.text((size / 2, HEAD / 2), f"{os.path.basename(step)}  {sz[0]:.1f} x {sz[1]:.1f} x {sz[2]:.1f} mm, {len(parts)} parts",
            font=font, fill="black", anchor="mm")
    page.save(p)
    res = {"ok": True, "image": p, "px": size, "labels": shown}
    hidden = sorted((hl or set()) - seen)
    if hidden:   # red, but behind other parts in all four views
        res["not_visible"] = hidden[:20]
    return res
