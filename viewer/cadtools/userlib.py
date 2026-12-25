"""User part families: your own library areas next to the built-in standard parts.

Each family is one Python file in ~/.CAD4Ai/library/families/<id>.py (outside the app folder, kept across
plugin updates) with:

    FAMILY = {"id": "alu30", "title": "Al profile 30x30 (own)", "aliases": "profil hlinik 30x30 item",
              "pattern": r"ALU30", "source": "where the values come from", "status": "unverified",
              "columns": ["code", "w", "slot"], "rows": [["ALU30 x500", 30, 8.2]],
              "example": "ALU30 x500"}
    def dims(code): ...   -> dict of dimensions for a code matching `pattern`
    def part(code): ...   -> cq.Workplane in the library conventions (main axis local +Z, bottom at Z=0)

std.dims() / std.part() / parts.place() find these families automatically (after the built-in ones), and
the viewer's Libraries tab lists them. `cad4ai lib new <id>` writes a skeleton to fill in.
"""
import contextlib
import importlib.util
import os
import re
import sys

from . import core

DIR = os.path.join(core.APP_HOME, "library", "families")
_CACHE = {"stamp": None, "fams": []}
_TRACE = []


def directories(model_dir=None):
    """Project families take precedence for a packed model, with the user's library as fallback."""
    if model_dir is None:
        # runpy supplies the model script here only during a rebuild. Browsing a pack must not import its Python.
        script = getattr(sys.modules.get("__main__"), "__file__", None)
        model_dir = os.path.dirname(os.path.abspath(script)) if script else ""
    if os.path.basename(model_dir).lower() == "model":
        root = os.path.dirname(model_dir)
        if os.path.isfile(os.path.join(root, "viewer-state.json")):
            return (os.path.join(root, "library", "families"), DIR)
    return (DIR,)


@contextlib.contextmanager
def trace_usage():
    """Record only families selected during a traced build and their family-relative inputs."""
    seen = set()
    _TRACE.append(seen)
    _CACHE["stamp"] = None  # capture import-time dependencies, even in an already-warm runner
    try:
        yield seen
    finally:
        _TRACE.pop()


def _trace_reads():
    if _TRACE:
        from . import preview
        return preview.trace()
    return contextlib.nullcontext(())


def _remember(path, reads=()):
    if not _TRACE:
        return
    folder = os.path.realpath(os.path.dirname(path))
    for file in (path, *reads):
        resolved = os.path.realpath(file)
        if not os.path.normcase(resolved).startswith(os.path.normcase(folder) + os.sep) or not os.path.isfile(file):
            continue
        relative = os.path.relpath(file, os.path.dirname(path))
        if "__pycache__" not in relative.split(os.sep):
            for trace in _TRACE:
                trace.add((file, relative))


def families(reload=False):
    """Loaded user families (re-read when a file changed; the folders are looked at no more than every 2 s: every
    library lookup asks here first, thousands of times in a big model)."""
    import time
    if not reload and _CACHE.get("fams") is not None and time.monotonic() - _CACHE.get("checked", -1e9) < 2.0:
        return _CACHE["fams"]
    _CACHE["checked"] = time.monotonic()
    files, names = [], set()
    for folder in directories():
        try:
            entries = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in entries:
            key = os.path.normcase(name)
            if name.endswith(".py") and not name.startswith("_") and key not in names:
                files.append(os.path.join(folder, name))
                names.add(key)
    stamp = [(p, os.path.getmtime(p)) for p in files]
    if not reload and _CACHE["stamp"] == stamp:
        return _CACHE["fams"]
    fams, ids = [], set()
    for p in files:
        f = os.path.basename(p)
        try:
            spec = importlib.util.spec_from_file_location(f"cad4ai_userfam_{f[:-3]}", p)
            mod = importlib.util.module_from_spec(spec)
            with _trace_reads() as reads:
                spec.loader.exec_module(mod)
            fam = dict(getattr(mod, "FAMILY", {}))
            fam.setdefault("id", f[:-3])
            fam["_mod"], fam["_file"], fam["_reads"] = mod, p, tuple(reads)
        except Exception as e:  # noqa: BLE001 - a broken user file must not break the library
            fam = {"id": f[:-3], "title": f"{f} (error: {type(e).__name__}: {e})", "_file": p, "broken": True}
        if fam["id"] not in ids:
            fams.append(fam)
            ids.add(fam["id"])
    _CACHE.update(stamp=stamp, fams=fams)
    return fams


def unfilled(fam):
    """A skeleton nobody has filled in yet (`lib new` / `lib accept`): no sizes and the source still says TODO. It gives no
    part; its pattern (the family's name) used to claim every MOTOR_PLATE and L_BRACKET and handed out a 10 x 10 x 100 box."""
    return not fam.get("rows") and str(fam.get("source", "")).lstrip().upper().startswith("TODO")


def find(words, k=8):
    """Own families that mention the words -> hits as famreg.find gives them."""
    from .famreg import _n
    q = [w[:5] for w in re.split(r"[\s,;/]+", _n(words)) if len(w) > 1]
    out = []
    for f in families():
        if f.get("broken") or unfilled(f):
            continue
        hay = _n(" ".join(str(f.get(x, "")) for x in ("id", "title", "aliases", "example")))
        score = 2 * sum(w in hay for w in q)
        if score:
            out.append({"family": f["id"], "title": f.get("title", f["id"]), "path": "Vlastní", "example": f.get("example", ""),
                        "score": score, "status": f.get("status", "unverified"), "origin": "own"})
    out.sort(key=lambda x: -x["score"])
    return out[:k]


def match(code):
    for fam in families():
        if fam.get("broken") or not fam.get("pattern") or unfilled(fam):
            continue
        if re.search(fam["pattern"], code, re.I):
            _remember(fam["_file"], fam["_reads"])
            return fam
    return None


def dims(code):
    fam = match(code)
    if not fam:
        raise ValueError(f"unknown part code: {code}")
    with _trace_reads() as reads:
        d = dict(fam["_mod"].dims(code))
    _remember(fam["_file"], reads)
    d.setdefault("std", fam.get("title") or fam["id"])
    d.setdefault("family", fam["id"])
    return d


def part(code):
    fam = match(code)
    if not fam:
        raise ValueError(f"no geometry for {code}")
    with _trace_reads() as reads:
        result = fam["_mod"].part(code)
    _remember(fam["_file"], reads)
    return result


TEMPLATE = '''"""{title}

Own part family of the CAD4Ai library. Fill in the table (with the source of the values) and part().
A family belongs in the library only when it is a standard part (ISO / DIN / CSN / EN) or a real maker's catalogue
part that is used widely (design rules, rule 21): a part of one project stays in that project.
"""
import re

import cadquery as cq

FAMILY = {{
    "id": "{fid}",
    "title": "{title}",
    "aliases": "{aliases}",
    "pattern": r"{pattern}",              # codes of this family, e.g. "{pattern} x500"
    "standard": "TODO: ISO / DIN / CSN number or the maker and catalogue series (rule 21)",
    "source": "TODO: catalogue / drawing the values come from",
    "status": "unverified",               # unverified | verified (after checking against the source)
    "columns": ["size", "a", "b"],
    "rows": [],                           # one row per size, used by dims() and shown in the viewer
    "example": "{pattern} x100",
    "note": "{note}",
}}


def dims(code):
    """Dimensions for a code; length from 'x<L>' if the family has one."""
    m = re.search(r"[xX](\\d+(?:\\.\\d+)?)", code)
    L = float(m.group(1)) if m else None
    row = FAMILY["rows"][0] if FAMILY["rows"] else ["?", 10, 10]
    return {{"size": row[0], "a": row[1], "b": row[2], "L": L}}


def part(code):
    """Geometry in the library conventions: main axis = local +Z, bottom at Z=0."""
    d = dims(code)
    return cq.Workplane("XY").rect(d["a"], d["b"]).extrude(d["L"] or 100)
'''


def new_family(fid, title=None, aliases="", note=""):
    fid = re.sub(r"[^a-z0-9_]+", "_", fid.lower()).strip("_") or "family"
    os.makedirs(DIR, exist_ok=True)
    p = os.path.join(DIR, fid + ".py")
    if os.path.exists(p):
        raise FileExistsError(p)
    with open(p, "w", encoding="utf-8") as f:
        f.write(TEMPLATE.format(fid=fid, title=title or fid, aliases=aliases.replace('"', "'"),
                                pattern=fid.upper(), note=note.replace('"', "'")))
    _CACHE["stamp"] = None
    _CACHE["checked"] = -1e9   # look at the folders again now (not after the 2 s throttle)
    return p

