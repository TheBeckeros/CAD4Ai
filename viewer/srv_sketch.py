"""Server: the sketch pad (items, changes, snap proposals, Claude requests).

Split out of server.py; server.py re-exports every name, so `server.X` still works."""
import base64
import hashlib
import importlib
import json
import math
import os
import re
import sys
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assist  # noqa: E402,F401
import canvas as CV  # noqa: E402,F401
import project as PROJ  # noqa: E402,F401
from srv_base import LOCK, STATE, current, data_dir, read_json, stamp, write_json  # noqa: E402,F401


# ---------------------------------------------------------------- sketch (infinite canvas)
# <data>/sketch.json = {"v": 2, "rev": n, "items": {id: item}, "snaps": {id: snap}}. Every change bumps rev and stamps the
# changed items / snaps with it, so a tab asks only for what changed since its last rev; deletions stay as tombstones.

SKETCH_V = 2


SNAP_MODEL = "claude-opus-5-5"


ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


COLOR_RE = re.compile(r"^(ink|#[0-9a-fA-F]{6})$")


IMG_RE = re.compile(r"^[0-9a-f]{40}\.(png|jpg|webp)$")


IMG_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


SNAP_STATUS = ("pending", "proposed", "accepted", "rejected", "error")


SKETCH_COND = threading.Condition(LOCK)


def sketch_path():
    return os.path.join(data_dir(), "sketch.json")


def load_sketch():
    p = sketch_path()
    c = STATE.get("sk")
    if c and c[0] == p:
        return c[1]
    sk = read_json(p, None)
    if not isinstance(sk, dict) or sk.get("v") != SKETCH_V:
        if os.path.isfile(p):  # a sketch from the old pad: keep it aside instead of overwriting it
            os.replace(p, os.path.join(data_dir(), "sketch.v1.json"))
        sk = {"v": SKETCH_V, "rev": 0, "items": {}, "snaps": {}}
    STATE["sk"] = (p, sk)
    return sk


def _num(v, lim=1e7):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or abs(v) > lim:
        raise ValueError(f"bad number {v!r}")
    return round(float(v), 2)


def _color(v):
    v = v or "ink"
    if not isinstance(v, str) or not COLOR_RE.match(v):
        raise ValueError(f"bad color {v!r}")
    return v


def clean_item(it):
    """One canvas item as the pad stores it; raises ValueError on anything malformed."""
    if not isinstance(it, dict) or not ID_RE.match(str(it.get("id", ""))):
        raise ValueError("bad item id")
    t = it.get("t")
    out = {"id": it["id"], "t": t, "z": _num(it.get("z", 0), 1e15)}
    if t == "stroke":
        pts = it.get("pts")
        if not isinstance(pts, list) or not 1 <= len(pts) <= 20000 or not all(isinstance(p, list) and len(p) >= 2 for p in pts):
            raise ValueError("bad stroke points")
        out["pts"] = [[_num(p[0]), _num(p[1]), min(1.0, max(0.0, _num(p[2] if len(p) > 2 else 0.5)))] for p in pts]
        out["w"] = min(400.0, max(0.1, _num(it.get("w", 2))))
        out["tool"] = "hl" if it.get("tool") == "hl" else "pen"
        out["color"] = _color(it.get("color"))
    elif t == "text":
        if not isinstance(it.get("s"), str):
            raise ValueError("text needs s")
        out.update(x=_num(it.get("x")), y=_num(it.get("y")), s=it["s"][:5000], size=min(2000.0, max(2.0, _num(it.get("size", 18)))),
                   color=_color(it.get("color")))
    elif t == "image":
        src = str(it.get("src", ""))
        if not src.startswith("/api/sketch/image?f=") or not IMG_RE.match(src[20:]):
            raise ValueError("bad image src")
        out.update(src=src, x=_num(it.get("x")), y=_num(it.get("y")), w=max(1.0, _num(it.get("w"))), h=max(1.0, _num(it.get("h"))))
    else:
        raise ValueError(f"bad item type {t!r}")
    return out


def save_sketch_doc(sk):
    write_json(sketch_path(), sk)
    SKETCH_COND.notify_all()


def sketch_ops(put=(), dels=(), snaps=(), by=""):
    """Apply one batch atomically (all validated first): deletions, then puts, then snap status changes."""
    items = [clean_item(i) for i in put or []]
    ids = [str(i) for i in dels or []]
    if not all(ID_RE.match(i) for i in ids):
        raise ValueError("bad id to delete")
    sn = [s for s in snaps or [] if isinstance(s, dict) and s.get("status") in SNAP_STATUS]
    by = str(by)[:40]
    with SKETCH_COND:
        sk = load_sketch()
        sk["rev"] += 1
        r = sk["rev"]
        for i in ids:
            sk["items"][i] = {"id": i, "deleted": True, "rev": r, "by": by}
        for it in items:
            sk["items"][it["id"]] = {**it, "rev": r, "by": by}
        for s in sn:
            if s.get("id") in sk["snaps"]:
                sk["snaps"][s["id"]].update(status=s["status"], rev=r)
        save_sketch_doc(sk)
        return r


def sketch_changes(since, wait=0):
    with SKETCH_COND:
        if wait and load_sketch()["rev"] <= since:
            SKETCH_COND.wait_for(lambda: load_sketch()["rev"] != since, timeout=min(wait, 25))
        sk = load_sketch()
        items = [i for i in sk["items"].values() if i["rev"] > since and not (since == 0 and i.get("deleted"))]
        return {"v": SKETCH_V, "rev": sk["rev"], "items": items, "snaps": [s for s in sk["snaps"].values() if s["rev"] > since],
                "api": api_available()}


def api_available():
    import importlib.util  # noqa: PLC0415
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and importlib.util.find_spec("anthropic") is not None


def save_data_url(url, folder, name=None):
    """data:image/...;base64 -> file in <data>/<folder>; returns the file name (content hash) or raises ValueError."""
    m = re.match(r"^data:image/(png|jpeg|webp);base64,", url or "")
    if not m:
        raise ValueError("image must be a PNG, JPEG or WebP data URL")
    raw = base64.b64decode(url[m.end():])
    if len(raw) > 20 * 1024 * 1024:
        raise ValueError("image too large")
    ext = "jpg" if m.group(1) == "jpeg" else m.group(1)
    name = (name or hashlib.sha1(raw).hexdigest()) + "." + ext
    os.makedirs(os.path.join(data_dir(), folder), exist_ok=True)
    with open(os.path.join(data_dir(), folder, name), "wb") as f:
        f.write(raw)
    return name


def _shape_pts(raw):
    """Proposal shorthands (line / rect / ellipse) become stroke points."""
    t = raw.get("t")
    if t == "line":
        return [raw["a"], raw["b"]]
    x, y, w, h = (raw[k] for k in ("x", "y", "w", "h"))
    if t == "rect":
        return [[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]]
    if t == "ellipse":
        return [[x + w / 2 + w / 2 * math.cos(k * math.pi / 32), y + h / 2 + h / 2 * math.sin(k * math.pi / 32)] for k in range(65)]
    raise ValueError(f"bad proposal item type {t!r}")


def clean_proposal(raws, snap, space="world"):
    """Proposal items -> pad items in world units. Items with nothing inside the region are dropped; the pad clips the rest
    exactly to the region when it shows and accepts them."""
    rx, ry, rw, rh = snap["rect"]
    sc = snap.get("scale") or 1
    if space not in ("world", "rect", "image"):
        raise ValueError("space must be world, rect or image")
    k = 1 / sc if space == "image" else 1
    ox, oy = (0, 0) if space == "world" else (rx, ry)
    to_w = lambda p: [ox + _num(p[0]) * k, oy + _num(p[1]) * k] + ([_num(p[2])] if len(p) > 2 else [])  # noqa: E731
    inside = lambda p: rx - 1 <= p[0] <= rx + rw + 1 and ry - 1 <= p[1] <= ry + rh + 1  # noqa: E731
    out = []
    for n, raw in enumerate(raws if isinstance(raws, list) else []):
        if not isinstance(raw, dict):
            raise ValueError("proposal items must be objects")
        it = {"id": f"{snap['id']}-{snap.get('round', 1)}-{n}", "z": time.time() + n * 1e-4, "color": raw.get("color", "ink")}
        if raw.get("t") == "text":
            x, y = to_w([raw.get("x"), raw.get("y")])
            it.update(t="text", x=x, y=y, s=raw.get("s"), size=_num(raw.get("size", 18)) * k)
            if not inside([x, y]):
                continue
        else:
            try:
                pts = [to_w(p) for p in (raw["pts"] if raw.get("t", "stroke") == "stroke" else _shape_pts(raw))]
            except (KeyError, TypeError, IndexError) as e:
                raise ValueError(f"proposal item {n}: missing or malformed {e}") from None
            if not any(inside(p) for p in pts):
                continue
            lw = raw.get("lw", 2) if raw.get("t") in ("rect", "ellipse") else raw.get("lw", raw.get("w", 2))  # rect / ellipse use w for the box
            it.update(t="stroke", pts=pts, w=_num(lw) * k, tool="hl" if raw.get("tool") == "hl" else "pen")
        out.append(clean_item(it))
    return out


def sketch_snap(body):
    """A snap request: the region image, the instruction and the region's items go to Claude; returns the snap id."""
    rect = [_num(v) for v in body.get("rect") or []]
    text = str(body.get("text", "")).strip()[:4000]
    if len(rect) != 4 or rect[2] <= 0 or rect[3] <= 0 or not text:
        raise ValueError("snap needs rect [x, y, w, h] and text")
    sid = "snap-" + stamp()
    png = os.path.join(data_dir(), "shots", save_data_url(body.get("image"), "shots", sid))
    with SKETCH_COND:
        sk = load_sketch()
        ids = [i for i in body.get("ids") or [] if i in sk["items"] and not sk["items"][i].get("deleted")]
        region = [sk["items"][i] for i in ids]
        sk["rev"] += 1
        snap = {"id": sid, "rect": rect, "text": text, "ids": ids, "scale": _num(body.get("scale", 1)), "status": "pending",
                "round": 1, "rev": sk["rev"], "created": time.time()}
        sk["snaps"][sid] = snap
        outside = [i for i in sk["items"].values() if not i.get("deleted") and i["id"] not in ids]
        save_sketch_doc(sk)
    req = {"id": sid, "instruction": text, "rect": rect, "scale": snap["scale"], "image": png,
           "items": [{k: v for k, v in i.items() if k not in ("rev", "by")} for i in region],
           "outsideBounds": [b for b in body.get("outside") or []][:500], "outsideCount": len(outside),
           "answer": f"POST /api/sketch/proposal {{\"snap\": \"{sid}\", \"space\": \"world|rect|image\", \"items\": [...]}}"}
    req_file = os.path.join(data_dir(), "snaps", f"{sid}.json")
    write_json(req_file, req)
    if body.get("direct") and api_available():
        threading.Thread(target=snap_direct, args=(sid, req), daemon=True).start()
    else:
        write_json(os.path.join(data_dir(), "inbox", f"{sid}.json"), {
            "id": sid, "kind": "snap", "model": current().get("path", ""), "name": current().get("name", ""), "comment": text,
            "rect": rect, "scale": snap["scale"], "screenshot": png, "sketch": req_file, "created": time.time()})
    return sid


def sketch_proposal(sid, raws, space="world", note=""):
    with SKETCH_COND:
        sk = load_sketch()
        snap = sk["snaps"].get(sid)
        if not snap:
            raise KeyError("no such snap")
        if snap["status"] not in ("pending", "proposed", "error"):
            raise ValueError(f"snap is already {snap['status']}")
        items = clean_proposal(raws, snap, space)
        sk["rev"] += 1
        snap.update(status="proposed", proposal=items, note=str(note)[:1000], rev=sk["rev"])
        save_sketch_doc(sk)
        return len(items)


SNAP_SYSTEM = """You redraw one rectangular region of an engineer's hand-drawn sketch on an infinite canvas.
You get the region as an image, the instruction, and the region's items. Return the complete new content of the
region (it replaces everything drawn there): pen strokes as point lists in IMAGE PIXELS of the given image (0,0 = top-left),
straight parts as few points, curves as enough points to look smooth; text as {t: text, x, y, s, size}.
Keep what the instruction does not ask to change, stay inside the image, use color "ink" unless asked otherwise."""


SNAP_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["items", "note"],
    "properties": {
        "note": {"type": "string"},
        "items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["t"],
            "properties": {
                "t": {"type": "string", "enum": ["stroke", "text"]},
                "pts": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
                "w": {"type": "number"}, "color": {"type": "string"},
                "x": {"type": "number"}, "y": {"type": "number"}, "s": {"type": "string"}, "size": {"type": "number"},
            }}},
    },
}


def snap_direct(sid, req):
    """ANTHROPIC_API_KEY set: ask the model directly; the proposal (or the error) lands on the snap like one from the chat."""
    try:
        import anthropic  # noqa: PLC0415
        with open(req["image"], "rb") as f:
            img = base64.b64encode(f.read()).decode()
        items = json.dumps(req["items"], separators=(",", ":"))[:60000]
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": img}},
                   {"type": "text", "text": f"Instruction: {req['instruction']}\nImage scale: {req['scale']} px per world unit, "
                                            f"region {req['rect']} (world x, y, w, h).\nRegion items (world units): {items}"}]
        client = anthropic.Anthropic(max_retries=1, timeout=180)
        r = client.beta.messages.create(
            model=SNAP_MODEL, max_tokens=16000, system=SNAP_SYSTEM, messages=[{"role": "user", "content": content}],
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SNAP_SCHEMA}},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        if r.stop_reason in ("refusal", "max_tokens"):
            raise RuntimeError(f"no usable reply ({r.stop_reason})")
        data = json.loads(next(b.text for b in r.content if b.type == "text"))
        sketch_proposal(sid, data.get("items", []), "image", data.get("note", ""))
    except Exception as e:  # noqa: BLE001  (shown on the snap in the pad)
        with SKETCH_COND:
            sk = load_sketch()
            snap = sk["snaps"].get(sid)
            if snap and snap["status"] == "pending":
                sk["rev"] += 1
                snap.update(status="error", note=f"AI call failed: {str(e)[:300]}", rev=sk["rev"])
                save_sketch_doc(sk)


def sketch_send(body):
    """The whole canvas as a brief for Claude: a PNG plus a text list of what is on it."""
    sid = stamp()
    png = os.path.join(data_dir(), "shots", save_data_url(body.get("image"), "shots", "sketch-" + sid))
    with SKETCH_COND:
        live = [i for i in load_sketch()["items"].values() if not i.get("deleted")]
    count = {t: sum(1 for i in live if i["t"] == t) for t in ("stroke", "text", "image")}
    lines = [f"{count['stroke']} strokes, {count['text']} texts, {count['image']} images"]
    lines += [f'text at ({i["x"]:.0f}, {i["y"]:.0f}): {i["s"][:300]}' for i in sorted(live, key=lambda i: i.get("z", 0)) if i["t"] == "text"][:80]
    write_json(os.path.join(data_dir(), "inbox", f"{sid}.json"), {
        "id": sid, "kind": "sketch", "model": current().get("path", ""), "name": current().get("name", ""),
        "comment": str(body.get("text", ""))[:4000], "summary": "\n".join(lines), "screenshot": png, "sketch": sketch_path(),
        "created": time.time()})
    return sid
