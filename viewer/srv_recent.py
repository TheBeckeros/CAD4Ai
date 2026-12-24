"""Server: the start page (recently opened models with a picture) and what the Versions tab knows about each version
(name, kept for good, picture, what changed against the one before).

Split like the other srv_*.py modules; server.py re-exports every name."""
import base64
import hashlib
import json
import os
import re
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assist  # noqa: E402
import project as PROJ  # noqa: E402
from cadtools import fsutil  # noqa: E402
from srv_base import is_model, model_stat, read_json, write_json  # noqa: E402
from srv_history import history_dir, history_versions  # noqa: E402

KEEP = 60            # models remembered; a pinned one never falls out
THUMB_MAX = 400_000  # [bytes] of one picture
_RECENT_LOCK = threading.Lock()
_LAST = {"path": None}


def _file():
    return os.path.join(assist.APP_HOME, "recent.json")


def _key(path):
    return hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode()).hexdigest()[:16]


def _base(path):
    """Variants (name@label) are one entry of the list."""
    d, n = os.path.split(os.path.abspath(path))
    stem, ext = os.path.splitext(n)
    return os.path.normcase(os.path.join(d, stem.split("@", 1)[0]))


def thumb_file(path):
    return os.path.join(assist.APP_HOME, "thumbs", _key(path) + ".jpg")


def _seed():
    """The first start with this page: the models whose versions are kept already, newest first."""
    root, out = os.path.join(assist.APP_HOME, "history"), {}
    for key in os.listdir(root) if os.path.isdir(root) else []:
        hdir = os.path.join(root, key)
        vids = history_versions(hdir) if os.path.isdir(hdir) else []
        meta = read_json(os.path.join(hdir, vids[-1], "meta.json"), {}) if vids else {}
        if meta.get("model") and is_model(meta["model"]):
            e = out.get(_base(meta["model"]))
            if not e or e["t"] < meta.get("time", 0):
                out[_base(meta["model"])] = {"path": meta["model"], "t": meta.get("time", 0)}
    return sorted(out.values(), key=lambda e: -e["t"])[:KEEP]


def _read():
    got = read_json(_file(), None)
    if got is None:
        got = _seed()
    return [e for e in got if isinstance(e, dict) and e.get("path")] if isinstance(got, list) else []


def recent_touch(path):
    """The model on screen goes to the top of the list. Called with every /api/latest, writes only when it changes."""
    if not path or _LAST["path"] == path:
        return
    with _RECENT_LOCK:
        if _LAST["path"] == path:
            return
        items = _read()
        old = next((e for e in items if _base(e["path"]) == _base(path)), {})
        items = [{**old, "path": os.path.abspath(path), "t": time.time()}] + [e for e in items if e is not old]
        pinned = [e for e in items[KEEP:] if e.get("pinned")]
        write_json(_file(), items[:KEEP] + pinned)
        _LAST["path"] = path


def recent_change(path, **fields):
    """Pin, or forget (gone=True) an entry of the list. Files of the model are never touched."""
    with _RECENT_LOCK:
        items = _read()
        for e in items:
            if _base(e["path"]) == _base(path):
                e.update(fields)
        write_json(_file(), [e for e in items if not e.get("gone")])


def recent_list():
    out = []
    for e in _read():
        p = e["path"]
        if not is_model(p):   # moved, deleted or on a drive that is away: not shown, not forgotten
            continue
        th = thumb_file(p)
        out.append({"path": p, "name": re.sub(r"\.(cad4ai|step|stp|stl)$", "", os.path.basename(p), flags=re.I),
                    "folder": os.path.dirname(p), "opened": e.get("t", 0), "changed": model_stat(p).st_mtime,
                    "pinned": bool(e.get("pinned")), "parts": e.get("parts"),
                    "thumb": int(os.path.getmtime(th)) if os.path.isfile(th) else 0})
    return sorted(out, key=lambda e: (not e["pinned"], -e["opened"]))


def save_thumb(cur, image, parts=None, version=None):
    """A small picture of the model on screen, for the start page and for the version it shows."""
    head = "data:image/jpeg;base64,"
    if not str(image).startswith(head):
        raise ValueError("a JPEG data URL is expected")
    data = base64.b64decode(image[len(head):], validate=True)
    if len(data) > THUMB_MAX or data[:2] != b"\xff\xd8":
        raise ValueError("not a small JPEG")
    fsutil.atomic_write(thumb_file(cur["path"]), data)
    if isinstance(parts, int):
        recent_change(cur["path"], parts=parts)
    if version and re.fullmatch(r"[0-9-]+", str(version)):
        vdir = os.path.join(history_dir(cur["path"]), version)
        if os.path.isfile(os.path.join(vdir, "meta.json")):
            fsutil.atomic_write(os.path.join(vdir, "thumb.jpg"), data)


# ---------------------------------------------------------------- versions

_PARTS = {}   # (version folder) -> {part name: fingerprint}; a stored version never changes


def _version_parts(vdir):
    if vdir in _PARTS:
        return _PARTS[vdir]
    out = None
    try:
        with open(os.path.join(vdir, "manifest.json"), encoding="utf-8") as f:
            man = json.load(f)
        out = {}
        for ins in man["instances"]:
            key = "/".join([*(ins.get("path") or []), ins["name"]])
            n = 2
            while key in out:
                key = f"{key.split(' ~')[0]} ~{n}"
                n += 1
            out[key] = (ins["shape"], man["shapes"][ins["shape"]].get("solids", 1), tuple(round(x, 5) for row in ins["m"] for x in row))
    except (OSError, ValueError, KeyError, TypeError):
        out = None
    if len(_PARTS) > 400:
        _PARTS.clear()
    _PARTS[vdir] = out
    return out


def version_changes(vdir, before):
    """What a version changed against the one before it: names of added, removed, reshaped and moved parts."""
    a, b = before and _version_parts(before), _version_parts(vdir)
    if a is None or b is None or before is None:
        return None
    name = lambda k: k.rsplit("/", 1)[-1].split(" ~")[0]  # noqa: E731
    both = [k for k in b if k in a]
    got = {"added": [k for k in b if k not in a], "removed": [k for k in a if k not in b],
           "reshaped": [k for k in both if a[k][0] != b[k][0]],
           "moved": [k for k in both if a[k][0] == b[k][0] and a[k][2] != b[k][2]]}
    return {k: {"n": len(v), "names": list(dict.fromkeys(name(x) for x in v))[:6]} for k, v in got.items() if v}


def history_list(path):
    hdir = history_dir(path)
    if not os.path.isdir(hdir):
        return []
    out, before = [], None
    for e in history_versions(hdir):
        vdir = os.path.join(hdir, e)
        meta = read_json(os.path.join(vdir, "meta.json"), None)
        if not meta:
            continue
        parts = _version_parts(vdir)
        out.append({**meta, "parts": None if parts is None else sum(p[1] for p in parts.values()), "changes": version_changes(vdir, before),
                    "thumb": os.path.isfile(os.path.join(vdir, "thumb.jpg"))})
        before = vdir
    return out


def name_version(path, vid, name=None, keep=None):
    """A name of the version and "keep for good" (it is not deleted when the history is trimmed)."""
    hdir = history_dir(path)
    meta_file = os.path.join(hdir, vid, "meta.json")
    with PROJ.locked_history(hdir):
        meta = read_json(meta_file, None)
        if meta is None:
            return None
        if name is not None:
            name = " ".join(str(name).split())[:80]
            meta["name"] = name
            if name and keep is None:
                keep = True   # who names a version wants to find it again
        if keep is not None:
            meta["keep"] = bool(keep)
        write_json(meta_file, meta)
        return meta
