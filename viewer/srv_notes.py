"""Server: project notes and 3D annotations.

Split out of server.py; server.py re-exports every name, so `server.X` still works."""
import math
import os
import sys
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assist  # noqa: E402,F401
import canvas as CV  # noqa: E402,F401
import project as PROJ  # noqa: E402,F401
from cadtools import talk  # noqa: E402
from srv_base import data_dir, read_json, stamp, write_json  # noqa: E402,F401


# ---------------------------------------------------------------- notes

def project_notes(model):
    """Notes a saved project carries (<root>/notes/*.json): the notes of this model from wherever it was saved,
    also on another PC. Their screenshots are inside the project."""
    root = PROJ.project_root(model) if model else None
    ndir = os.path.join(root, "notes") if root else ""
    out = []
    for n in sorted(os.listdir(ndir)) if ndir and os.path.isdir(ndir) else []:
        a = read_json(os.path.join(ndir, n), None) if n.endswith(".json") else None
        if not isinstance(a, dict):
            continue
        a["id"] = a.get("id") or n[:-5]
        shot = a.get("screenshot")
        if shot and not os.path.isabs(shot):
            a["screenshot"] = os.path.join(root, *shot.split("/"))
        a["model"] = model
        out.append(a)
    return out


def note_dirs():
    return talk.siblings(data_dir()) if data_dir() else []


def annotations_for(model):
    """The model's notes: all of this chat, those of the folder's other chats that still wait, and the project's own."""
    if not model:
        return []
    mine = data_dir()
    out = [a for a in talk.notes(model, note_dirs()) if a["dir"] == os.path.abspath(mine) or a["status"] in ("open", "doing", "question")]
    status = read_json(os.path.join(mine, "status.json"), {})
    have = {a["id"] for a in out}
    for a in project_notes(model):
        if a["id"] in have:
            continue
        s = status.get(a["id"])   # a note from the project keeps the status it was saved with until changed here
        if s or "status" not in a:
            a["status"] = (s or {}).get("status", "open")
            a["statusNote"] = (s or {}).get("note", "")
            a["thread"] = (s or {}).get("thread", [])
        a["dir"] = mine
        out.append(a)
    return talk.number(out)


def note_dir(sid):
    """The data folder a note lives in: its state belongs beside it, whichever chat asks."""
    for d in note_dirs():
        if os.path.isfile(os.path.join(d, "inbox", sid + ".json")):
            return d
    return data_dir()


def note_status(sid, status, text, model):
    a = next((n for n in annotations_for(model) if n["id"] == sid), {}) if model else {}
    return talk.set_status(note_dir(sid), sid, status, text, before=a.get("thread"))


def note_reply(sid, text, model):
    """The person's answer on a pin: kept with the note, which opens again, and sent to the chat."""
    a = next((n for n in annotations_for(model) if n["id"] == sid), None)
    if not a:
        raise ValueError("this note is gone")
    talk.set_status(note_dir(sid), sid, "open", text, who="user", before=a.get("thread"))
    new = stamp()
    write_json(os.path.join(data_dir(), "inbox", f"{new}.json"), {"id": new, "kind": "ask", "model": "", "name": "reply",
                                                                   "comment": talk.reply_text(a, text), "created": time.time()})
    return new


def answer_said(model, label, text=""):
    """The person clicked one of the places Claude asked about."""
    rec = talk.said(model)
    m = next((x for x in (rec or {}).get("marks", []) if x["label"] == label), None)
    if not m:
        raise ValueError("Claude does not ask about this any more")
    what = ", ".join(m["parts"][:5]) or f"the point {tuple(m['at'])}"
    new = stamp()
    write_json(os.path.join(data_dir(), "inbox", f"{new}.json"), {
        "id": new, "kind": "ask", "model": "", "name": "answer", "created": time.time(),
        "comment": f"Answer on the model {os.path.basename(model)}: {label} = {what}" + (f" ({m['text']})" if m["text"] else "")
                   + (f". Your question: {rec['title']}" if rec.get("title") else "") + (f"\nThey add: {text}" if text else "")})
    talk.unsay(model)
    return new


POINT_LOCK = threading.Lock()


def keep_pointing(body, script):
    """What the person points at in the viewer now, with the text the plugin puts into their next message."""
    data = data_dir()
    path = os.path.join(data, "pointing.json")
    page = str(body.get("page") or "")[:40]
    with POINT_LOCK:
        old = read_json(path, {})
        if body.get("gone"):   # a page closed: only what that page pointed at goes
            if old.get("page") == page:
                write_json(path, {"page": page, "id": stamp(), "text": "", "time": time.time()})
            return ""
        seq = body.get("seq") if isinstance(body.get("seq"), (int, float)) else 0
        if old.get("page") == page and old.get("seq", 0) > seq:   # an older report that took longer
            return old.get("text", "")
    at, text = time.time(), ""
    for s in (None, script) if script else (None,):   # the place at once, its parameters as soon as they are found
        text = talk.pointed(body, s)
        with POINT_LOCK:
            now = read_json(path, {})
            if now.get("page") == page and now.get("seq", 0) > seq or now.get("page") != page and now.get("time", 0) > at:
                return now.get("text", "")
            write_json(path, {"page": page, "seq": seq, "id": stamp(), "model": body.get("model"), "text": text, "time": at})
    return text


MARK_POINTS = {"point": (1, 1), "line": (2, 2), "area": (3, 200)}


def _vec3(v):
    v = [float(c) for c in v]
    if len(v) != 3 or not all(math.isfinite(c) for c in v):
        raise ValueError("a point needs 3 finite coordinates")
    return v


def annotate_batch(body):
    """All viewer markers (point / line / area, a note each) as one inbox note with kind batch. A bad marker rejects all."""
    markers = body.get("markers")
    if not isinstance(markers, list) or not 0 < len(markers) <= 200:
        raise ValueError("markers: 1 to 200 expected")
    out = []
    for m in markers:
        typ = m.get("type") if isinstance(m, dict) else None
        if typ not in MARK_POINTS:
            raise ValueError("marker type must be point, line or area")
        pts = [_vec3(p) for p in m.get("points") or []]
        lo, hi = MARK_POINTS[typ]
        if not lo <= len(pts) <= hi:
            raise ValueError(f"a {typ} marker needs {lo}{'' if lo == hi else f' to {hi}'} points")
        out.append({"label": str(m.get("label") or "")[:8], "type": typ, "points": pts,
                    "faceNormal": _vec3(m.get("faceNormal") or [0, 0, 0]),
                    "part": None if m.get("part") is None else str(m["part"])[:200], "note": str(m.get("note") or "")[:4000]})
    sid = stamp()
    model = str(body.get("model") or "")
    write_json(os.path.join(data_dir(), "inbox", f"{sid}.json"), {
        "id": sid, "kind": "batch", "model": model, "pin": talk.next_pin(model, note_dirs()), "name": str(body.get("name") or ""),
        "step": body.get("step") or None,
        "comment": ("; ".join(f"{m['label']}: {m['note'] or '(no note)'}" for m in out))[:4000],
        "markers": out, "camera": body.get("camera") if isinstance(body.get("camera"), dict) else None,
        "parts": [str(p) for p in body.get("parts") or []][:500],
        "anchor": out[0]["points"][0], "anchorPart": out[0]["part"], "created": time.time()})
    return sid
