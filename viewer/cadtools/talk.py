"""The person and Claude meaning the same place on the model, in both directions.

pointed()   what the person has selected, marked, measured or cut in the viewer right now, as a few lines for Claude.
            The page reports it (/api/pointing), the server keeps it in <data>/pointing.json and the plugin adds it to
            the next chat message, so "make this one bigger" needs no formal note.
say()       Claude points: names or points of the model get a letter and a sentence in the viewer
            (`cad4ai point M ...`); with ask=True the person answers by clicking one.
notes()     the notes of a model from all chats of the folder, with the talk under each (`cad4ai notes M`,
            `cad4ai note M PIN done|ask|doing "text"`).
"""
import fnmatch
import glob
import hashlib
import json
import os
import re
import sys
import time

from . import core, fsutil, install

STATUS = ("open", "doing", "question", "done", "hidden")
SAID_FOR = 6 * 3600   # [s] what Claude pointed at is not shown any more after this long
MAX_MARKS = 12


def _read(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


_SEEN = {}


def _note(path):
    """A note's file, read once: the viewer asks for all notes every few seconds."""
    try:
        t = os.stat(path).st_mtime_ns
    except OSError:
        return None
    if _SEEN.get(path, (0,))[0] != t:
        if len(_SEEN) > 2000:
            _SEEN.clear()
        a = _read(path)
        if isinstance(a, dict):
            a.pop("image", None)
        _SEEN[path] = (t, a)
    a = _SEEN[path][1]
    return dict(a) if isinstance(a, dict) else None


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fsutil.atomic_write(path, json.dumps(data, ensure_ascii=False))


def _norm(path):
    return os.path.normcase(os.path.abspath(str(path or "")))


def _num(v):
    return f"{v:.2f}".rstrip("0").rstrip(".") if isinstance(v, (int, float)) else str(v)


def _pt(p):
    return "(" + ", ".join(_num(c) for c in p) + ")"


# ---------------------------------------------------------------- the person points

AXES = (("+X", (1, 0, 0)), ("-X", (-1, 0, 0)), ("+Y", (0, 1, 0)), ("-Y", (0, -1, 0)), ("+Z", (0, 0, 1)), ("-Z", (0, 0, -1)))


def _axis(v):
    return max(AXES, key=lambda a: sum(x * y for x, y in zip(a[1], v)))[0]


def screen(camera):
    """Which model direction is right, up and away on the person's screen: their "left" is not the model's."""
    d, up = camera.get("viewDir"), camera.get("up")
    if not d or not up:
        return ""
    right = [d[1] * up[2] - d[2] * up[1], d[2] * up[0] - d[0] * up[2], d[0] * up[1] - d[1] * up[0]]
    n = sum(c * c for c in right) ** .5
    if n < 1e-6:
        return ""
    right = [c / n for c in right]
    real_up = [right[1] * d[2] - right[2] * d[1], right[2] * d[0] - right[0] * d[2], right[0] * d[1] - right[1] * d[0]]
    return f"on their screen right is {_axis(right)}, up is {_axis(real_up)}, away is {_axis(d)} (nearest axes)"


def places(model, parts):
    """{part: "file.py:line"}: the source line that adds each part (<model>.build.json, insight/record.py)."""
    origin = (_read(core.side_base(model) + ".build.json", {}) or {}).get("origin", {})
    return {p: origin[p] for p in parts if p in origin}


def drivers(script, part, values, top=4):
    """The parameters most likely to drive a part or a size: [{name, value, unit}]."""
    if not script:
        return []
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        import assist
        from .params import parse_params
        ps = parse_params(script)
        rel, _ = assist.related_for(script, [part], values, ps, assist.load_settings())
    except Exception:  # noqa: BLE001 - a script that does not parse: the place alone still helps
        return []
    by = {p["name"]: p for p in ps}
    rel = [r for r in rel if r["name"] in by and r["score"] >= .3]
    return [{k: by[r["name"]].get(k) for k in ("name", "value", "unit")} for r in fitting(rel)][:top]


def fitting(rel):
    """Of the related parameters those that feed the part AND have the very size of the place, else those that feed it. An
    equal number alone is chance: the height of another door (2100) stood at a sash of 2096 mm."""
    feeds = [r for r in rel if not r["why"].startswith("value ") or " · " in r["why"]]
    return [r for r in feeds if r["why"].startswith("value ")] or feeds


def _feature(f):
    at = f.get("point") or f.get("centroid")
    out = f"{f.get('words') or f.get('title') or f.get('type')} of {f.get('part')}" + (f" (in {f['group']})" if f.get("group") else "")
    if at:
        out += f" at {_pt(at)}"
    n = f.get("same") or 0
    if n > 1:
        what = "equal ones in this part" if f.get("type") != "part" else "equal parts"
        out += {"all": f"; they mean ALL {n} {what}", "one": f"; they mean ONLY this one of {n} {what}"}.get(
            f.get("scope"), f"; one of {n} {what} (they did not say whether all are meant)")
    return out


def pointed(p, script=None):
    """The lines for Claude. Empty when nothing is selected, marked, measured, cut or hidden."""
    out, model = [], p.get("model") or ""
    feats = p.get("features") or []
    where = places(model, {f.get("part") for f in feats})
    for i, f in enumerate(feats[:8], 1):
        line = f"{i}) {_feature(f)}"
        if f.get("part") in where:
            line += f"; added at {where[f['part']]}"
        d = drivers(script, f.get("part"), f.get("values") or []) if i <= 2 else []
        if d:
            line += "; parameters that may drive it: " + ", ".join(f"{x['name']}={x['value']}" for x in d)
        out.append(line)
    if len(feats) > 8:
        out.append(f"(+{len(feats) - 8} more selected)")
    for m in (p.get("measurements") or [])[:6]:
        out.append(f"dimension {m.get('index')}: {m.get('text')} ({' to '.join(str(r) for r in m.get('refs') or [])})")
    for s in (p.get("strokes") or [])[:4]:
        seen = ", ".join(f"{x['part']} {x['share']} % at {_pt(x['point'])}" for x in s.get("inside") or [])
        out.append(("circled by hand, seen in the loop: " if s.get("closed") else "a line drawn by hand over: ") + (seen or f"nothing, beside the model near {_pt(s['center'])}"))
    if p.get("section"):
        out.append(f"cut open: {p['section']}")
    if p.get("hidden"):
        h = p["hidden"]
        out.append(f"hidden: {', '.join(h[:5])}" + (f" and {p.get('hiddenCount', len(h)) - 5} more" if p.get("hiddenCount", len(h)) > 5 else ""))
    if not out:
        return ""
    s = screen(p.get("camera") or {})
    head = f"In the CAD4Ai viewer the user is pointing at this in {os.path.basename(model)} (\"this\", \"here\", \"it\" in their message most likely mean it; mm, model coordinates):"
    return "\n".join([head, *out] + ([s] if s else []))


# ---------------------------------------------------------------- Claude points

def _said_file(model):
    return os.path.join(install.APP_HOME, "talk", hashlib.sha1(_norm(model).encode()).hexdigest()[:16] + ".json")


def _instances(model):
    from . import native
    return native.read_manifest(native.folder_of(os.path.abspath(model)))["instances"]


def say(model, marks, title="", ask=False, variants=False):
    """variants: the viewer opens the design variants side by side. marks: ["PART*", "B=PART: this rib gets thicker", "10,20,5: or here?"]. Letters are given in order when missing."""
    names, out = [i["name"] for i in _instances(model)], []
    if not (0 < len(marks) <= MAX_MARKS or variants and not marks):
        raise ValueError(f"1 to {MAX_MARKS} places")
    used = {m.group(1) for m in (re.match(r"([A-Z])=", x) for x in marks) if m}
    free = iter(c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c not in used)
    for raw in marks:
        m = re.match(r"(?:([A-Z])=)?(.*?)(?::\s+(.*))?$", raw.strip(), re.S)
        label, target, text = m.group(1) or next(free), m.group(2).strip(), (m.group(3) or "").strip()
        rec = {"label": label, "text": text[:200], "parts": [], "at": None}
        nums = re.fullmatch(r"\(?\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)?", target)
        if nums:
            rec["at"] = [float(c) for c in nums.groups()]
        else:
            rec["parts"] = list(dict.fromkeys([n for n in names if n == target] or [n for n in names if fnmatch.fnmatchcase(n.lower(), target.lower())]))
            if not rec["parts"]:
                import difflib
                near = difflib.get_close_matches(target, names, 3, .5)
                raise ValueError(f"no part is called {target}" + (f" (did you mean {', '.join(near)}?)" if near else "") + "; a part, a pattern like PIN_*, or x,y,z")
        out.append(rec)
    if len({r["label"] for r in out}) != len(out):
        raise ValueError("each letter only once")
    rec = {"id": time.strftime("%Y%m%d-%H%M%S-") + f"{time.time_ns() % 1000000:06d}", "time": time.time(), "model": os.path.abspath(model),
           "title": title[:300], "ask": bool(ask), "marks": out, **({"variants": True} if variants else {})}
    _write(_said_file(model), rec)
    return rec


def unsay(model):
    try:
        os.remove(_said_file(model))
    except FileNotFoundError:
        pass


def said(model):
    """What Claude points at now, or None: not once the model has been saved again, nor hours later."""
    rec = _read(_said_file(model))
    if not rec or time.time() - rec.get("time", 0) > SAID_FOR:
        return None
    man = os.path.join(model, "manifest.json")
    try:
        if os.path.getmtime(man if os.path.isfile(man) else model) > rec["time"]:
            return None
    except OSError:
        return None
    return rec


# ---------------------------------------------------------------- notes of a model, from every chat

def siblings(data):
    """The data folders of the other chats of this folder (<project>/.CAD4Ai/s-*): a note outlives its chat."""
    data = os.path.abspath(data)
    if not os.path.basename(data).startswith("s-"):
        return [data]
    return [data] + [d for d in sorted(glob.glob(os.path.join(glob.escape(os.path.dirname(data)), "s-*"))) if _norm(d) != _norm(data) and os.path.isdir(os.path.join(d, "inbox"))]


def data_dirs(model):
    """Without a server: the chats' data folders above the model and above the current folder, and the app's own."""
    out, seen = [], set()
    for start in (os.path.dirname(os.path.abspath(model)), os.getcwd()):
        d = start
        while True:
            if d not in seen:
                seen.add(d)
                out += glob.glob(os.path.join(glob.escape(d), ".CAD4Ai", "s-*"))
            if os.path.dirname(d) == d:
                break
            d = os.path.dirname(d)
    out += glob.glob(os.path.join(glob.escape(install.APP_HOME), "sessions", "*", "s-*"))
    return [d for d in dict.fromkeys(out) if os.path.isdir(os.path.join(d, "inbox"))]


PINNED = (None, "quick", "batch")   # the kinds that mark a place; the others are requests that need no pin


def notes(model, dirs):
    """[{..., dir, status, statusNote, thread, number}] oldest first. `number` stays with a note (its `pin`)."""
    want, out = _norm(model), []
    for d in dirs:
        status = _read(os.path.join(d, "status.json"), {}) or {}
        for f in glob.glob(os.path.join(glob.escape(d), "inbox", "*.json")):
            a = _note(f)
            if not a or a.get("kind") not in PINNED or _norm(a.get("model")) != want:
                continue
            a["id"] = str(a.get("id") or os.path.basename(f)[:-5])
            s = status.get(a["id"], {})
            a.update(dir=d, status=s.get("status", "open"), statusNote=s.get("note", ""), thread=s.get("thread", []))
            out.append(a)
    return number(out)


def number(rows):
    rows.sort(key=lambda a: str(a["id"]))
    taken = {a["pin"] for a in rows if isinstance(a.get("pin"), int)}
    n = 0
    for a in rows:
        if isinstance(a.get("pin"), int):
            a["number"] = a["pin"]
            continue
        n += 1
        while n in taken:
            n += 1
        a["number"] = n
    return rows


def next_pin(model, dirs):
    return max((a["number"] for a in notes(model, dirs)), default=0) + 1


def project_notes(model):
    """The notes a saved project carries, as rows of notes(); their state is kept in their own file (`file`)."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if here not in sys.path:
        sys.path.insert(0, here)
    import project
    root, out = project.project_root(model), []
    for f in sorted(glob.glob(os.path.join(glob.escape(root), "notes", "*.json"))) if root else []:
        a = _note(f)
        if a and a.get("kind") in PINNED:
            out.append({"status": "open", "statusNote": "", "thread": [], **a, "id": str(a.get("id") or os.path.basename(f)[:-5]), "model": model, "file": f, "dir": None})
    return out


def all_notes(model):
    """For the command line: the chats' notes and those only the saved project has."""
    rows = notes(model, data_dirs(model))
    have = {a["id"] for a in rows}
    return number(rows + [a for a in project_notes(model) if a["id"] not in have])


def answer(a, status, text):
    """Claude's word on a note of all_notes()."""
    if a["dir"]:
        return set_status(a["dir"], a["id"], status, text, before=a.get("thread"))
    new = _said_on(a, status, text, "claude")
    raw = _read(a["file"], {})
    _write(a["file"], {**raw, "status": new["status"], "statusNote": new["note"], "thread": new["thread"]})
    return new


def _said_on(cur, status, text, who):
    if status not in STATUS:
        raise ValueError("status: " + ", ".join(STATUS))
    thread = list(cur.get("thread") or [])
    was = cur.get("note") or cur.get("statusNote")
    if not thread and was:
        thread.append({"who": "claude", "text": was, "time": cur.get("time", 0)})
    text = str(text or "").strip()[:2000]
    if text:
        thread.append({"who": who, "text": text, "time": time.time()})
    last = next((t["text"] for t in reversed(thread) if t["who"] == "claude"), "")
    return {"status": status, "note": last, "time": time.time(), "thread": thread[-40:]}


def set_status(data, sid, status, text="", who="claude", before=None):
    """The state of a note and what was said with it; the talk is kept, the last word is `note`. `before`: the talk a
    note brought along from a saved project."""
    path = os.path.join(data, "status.json")
    with fsutil.locked(path):
        all_ = _read(path, {}) or {}
        all_[sid] = _said_on(all_.get(sid) or {"thread": before}, status, text, who)
        _write(path, all_)
    return all_[sid]


def find(rows, key):
    """A note by its pin number or its id."""
    key = str(key).lstrip("#")
    hit = [a for a in rows if a["id"] == key] or [a for a in rows if str(a["number"]) == key]
    return hit[-1] if hit else None


def reply_text(a, text):
    """The person answered on a pin: the message says which note it was and what was said, as another chat may read it."""
    out = [f"Reply on pin {a['number']} of {os.path.basename(str(a.get('model')))}: {text}", f"The note was: {a.get('comment') or '(marked places)'}"]
    feats = a.get("features") or []
    if feats:
        out.append("It points at: " + "; ".join(_feature(f) for f in feats[:4]))
    elif a.get("anchor"):
        out.append(f"It points at: {a.get('anchorPart') or 'the model'} {_pt(a['anchor'])}")
    if a.get("statusNote"):
        out.append(f"You last said: {a['statusNote']}")
    out.append(f"Model: {a.get('model')}\nNote ID: {a['id']} (answer on the pin: cad4ai note M {a['number']} done|ask|doing \"text\", skill cad-annotate)")
    return "\n".join(out)


def text(rows, all_=False):
    show = [a for a in rows if all_ or a["status"] in ("open", "doing", "question")]
    out = []
    for a in show:
        out.append(f"pin {a['number']} [{a['status']}] {a.get('comment') or '(marked places)'}")
        out += [f"   at: {_feature(f)}" for f in (a.get("features") or [])[:4]]
        out += [f"   marker {m.get('label')} on {m.get('part')}: {m.get('note') or '(no note)'}" for m in (a.get("markers") or [])[:8]]
        out += [f"   {'you' if t['who'] == 'claude' else 'the user'}: {t['text']}" for t in a.get("thread", [])[-4:]]
        out.append(f"   data: {a.get('file') or os.path.join(a['dir'], 'inbox', a['id'] + '.json')}")
    rest = len(rows) - len(show)
    return (out or ["no open notes on this model"]) + ([f"({rest} done or hidden: --all)"] if rest else [])
