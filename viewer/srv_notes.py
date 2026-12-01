"""Server: project notes and 3D annotations.

Split out of server.py; server.py re-exports every name, so `server.X` still works."""
import math
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assist  # noqa: E402,F401
import canvas as CV  # noqa: E402,F401
import project as PROJ  # noqa: E402,F401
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


def annotations_for(model):
    inbox = os.path.join(data_dir(), "inbox")
    status = read_json(os.path.join(data_dir(), "status.json"), {})
    out = []
    try:
        names = sorted(n for n in os.listdir(inbox) if n.endswith(".json"))
    except OSError:
        names = []
    norm = os.path.normcase(os.path.abspath(model)) if model else None
    for n in names:
        a = read_json(os.path.join(inbox, n), None)
        if not a:
            continue
        a["id"] = a.get("id") or n[:-5]
        if norm and os.path.normcase(os.path.abspath(a.get("model") or "")) != norm:
            continue
        out.append(a)
    for a in out:
        s = status.get(a["id"], {})
        a["status"] = s.get("status", "open")
        a["statusNote"] = s.get("note", "")
    have = {a["id"] for a in out}
    for a in project_notes(model):
        if a["id"] in have:
            continue
        s = status.get(a["id"])   # a note from the project keeps the status it was saved with until changed here
        if s or "status" not in a:
            a["status"] = (s or {}).get("status", "open")
            a["statusNote"] = (s or {}).get("note", "")
        out.append(a)
    out.sort(key=lambda a: str(a["id"]))
    for i, a in enumerate(out, 1):
        a["number"] = i
    return out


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
    write_json(os.path.join(data_dir(), "inbox", f"{sid}.json"), {
        "id": sid, "kind": "batch", "model": str(body.get("model") or ""), "name": str(body.get("name") or ""),
        "step": body.get("step") or None,
        "comment": ("; ".join(f"{m['label']}: {m['note'] or '(no note)'}" for m in out))[:4000],
        "markers": out, "camera": body.get("camera") if isinstance(body.get("camera"), dict) else None,
        "parts": [str(p) for p in body.get("parts") or []][:500],
        "anchor": out[0]["points"][0], "anchorPart": out[0]["part"], "created": time.time()})
    return sid
