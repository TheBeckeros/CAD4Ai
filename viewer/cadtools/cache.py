"""@cached_part: rebuild only the parts whose inputs changed (disk cache of B-rep results).

    from cadtools.cache import cached_part

    @cached_part
    def housing():          # returns a finished cq.Workplane or cq.Shape
        return cq.Workplane("XY").box(W, D, H)...

The key is the function's source, its arguments, and the values of every global it uses (parameters,
constants) and the source of every module-level function it calls, followed recursively. Change any of
those and the part is rebuilt; otherwise it is read back from ~/.CAD4Ai/cache/parts in milliseconds.
Rules: the function must return a finished part (Workplane or Shape); a Workplane comes back on the XY
plane with the same solids. Anything else (Assembly, tuples...) is not cached. CAD4AI_NOCACHE=1 turns it off.
If an input cannot be fingerprinted (e.g. a cq object passed in), the part is simply built every time.
Files the part reads while it is built (an imported STEP / BREP / DXF, a parameter file opened with open() or pathlib)
are remembered with their content hash: a new revision of the file rebuilds the part.
For other inputs use @cached_part(dependencies=lambda: (...,)) to add values to the key on every call.
"""
import builtins
import dis
import functools
import hashlib
import inspect
import io
import json
import marshal
import os
import sys
import types

from . import core

DIR = os.path.join(core.CACHE, "parts")
_SIMPLE = (int, float, str, bool, type(None), complex, bytes)
STATS = {"hit": 0, "miss": 0, "skip": 0}
_READS = []          # one set of read files per cached part being built (nested parts: all of them)
_SKIP_DIRS = tuple(os.path.normcase(os.path.abspath(d)) + os.sep
                   for d in {sys.prefix, sys.base_prefix, core.PKG, core.APP_HOME} if d)


def _note(path):
    if not _READS or not isinstance(path, (str, os.PathLike)):
        return
    try:
        p = os.path.abspath(os.fspath(path))
    except (TypeError, ValueError):
        return
    if os.path.normcase(p).startswith(_SKIP_DIRS) or not os.path.isfile(p):
        return
    for s in _READS:
        s.add(p)


def _patched():
    """Wrap open() and the CadQuery importers so reads are noted while a cached part is built."""
    import cadquery as cq
    from cadquery.occ_impl import importers as imp
    saved = []

    def wrap(owner, name):
        f = owner.__dict__.get(name) if isinstance(owner, type) else getattr(owner, name, None)
        if f is None:
            return
        real = f.__func__ if isinstance(f, (classmethod, staticmethod)) else f
        skip = 1 if isinstance(f, classmethod) else 0   # cls comes first

        def w(*a, **k):
            first = a[skip] if len(a) > skip else None
            _note(k.get("fileName") or k.get("filename") or k.get("path") or first)
            return real(*a, **k)
        saved.append((owner, name, f))
        setattr(owner, name, classmethod(w) if isinstance(f, classmethod) else
                staticmethod(w) if isinstance(f, staticmethod) else w)

    def tracking(opener):
        def op(file, mode="r", *a, **k):
            if "r" in mode and "+" not in mode:
                _note(file)
            return opener(file, mode, *a, **k)
        return op

    for owner in (builtins, io):  # pathlib uses io.open. Preserve preview redirection.
        saved.append((owner, "open", owner.open))
        owner.open = tracking(owner.open)
    for n in ("importStep", "importBrep", "importDXF", "importBin", "importShape"):
        wrap(imp, n)
    for n in ("importBrep", "importBin"):
        if n in cq.Shape.__dict__:
            wrap(cq.Shape, n)

    def undo():
        for owner, name, f in reversed(saved):
            setattr(owner, name, f)
    return undo


def _file_hash(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _files_meta(paths):
    out = {}
    for p in sorted(paths):
        st = os.stat(p)  # a disappeared input invalidates the whole entry
        out[p] = [st.st_mtime_ns, st.st_size, _file_hash(p)]
    return out


def _files_same(meta):
    """Are the files a cached part read when it was built still the same? (stat first, hash only if it moved)"""
    for p, (mt, size, h) in (meta or {}).items():
        try:
            st = os.stat(p)
        except OSError:
            return False
        if (st.st_mtime_ns, st.st_size) == (mt, size):
            continue
        if st.st_size != size or _file_hash(p) != h:
            return False
    return True


class _NoKey(Exception):
    pass


@functools.lru_cache(maxsize=1)
def _library_version():
    """Hash of the cadtools sources a part can be built with (not the SolidCraft bridge or the design checks)."""
    h = hashlib.sha1()
    for folder, dirs, names in os.walk(core.PKG):
        dirs[:] = sorted(d for d in dirs if d not in ("sc", "insight", "__pycache__"))
        for n in sorted(names):
            if n.endswith(".py"):
                h.update(os.path.relpath(os.path.join(folder, n), core.PKG).encode() + b"\0")
                with open(os.path.join(folder, n), "rb") as f:
                    h.update(f.read())
    return h.hexdigest()[:16]


def _library(v):
    """A function or class of cadtools itself: named with the library's version, not followed into its globals
    (hole_tools reaches table objects that have no key, and every part with a screw hole was then never cached)."""
    mod = getattr(v, "__module__", None)
    return (isinstance(mod, str) and mod.partition(".")[0] == __package__.partition(".")[0]
            and (isinstance(v, (types.FunctionType, type)) or hasattr(v, "cache_info")))


def _val(v, g, seen, depth=0):
    if depth > 6:
        raise _NoKey
    if isinstance(v, _SIMPLE):
        return repr(v)
    if isinstance(v, os.PathLike):
        return "path:" + repr(os.fspath(v))
    if isinstance(v, (list, tuple, set, frozenset)):
        items = sorted(v, key=repr) if isinstance(v, (set, frozenset)) else v
        return type(v).__name__ + "[" + ",".join(_val(x, g, seen, depth + 1) for x in items) + "]"
    if isinstance(v, dict):
        return "{" + ",".join(f"{_val(k, g, seen, depth + 1)}:{_val(x, g, seen, depth + 1)}" for k, x in sorted(v.items(), key=lambda kv: repr(kv[0]))) + "}"
    if isinstance(v, functools.partial):
        return "partial(" + _val(v.func, g, seen, depth + 1) + _val(v.args, g, seen, depth + 1) + _val(v.keywords, g, seen, depth + 1) + ")"
    if _library(v):
        return f"cadtools:{v.__module__}.{v.__qualname__}:{_library_version()}"
    if isinstance(v, types.FunctionType):
        inner = getattr(v, "__wrapped__", v)
        return _fn(inner, seen)
    if isinstance(v, types.ModuleType):
        raise _NoKey   # a module passed as a value has no known set of attributes
    if isinstance(v, type):
        return "class:" + v.__module__ + "." + v.__qualname__
    if isinstance(v, (types.BuiltinFunctionType, types.MethodType)):
        return "builtin:" + getattr(v, "__qualname__", repr(v))
    raise _NoKey


def _names(code):
    out = set(code.co_names)
    for c in code.co_consts:
        if isinstance(c, types.CodeType):
            out |= _names(c)
    return out


def _attributes(code, name):
    """Direct reads such as cfg.width, including those in comprehensions."""
    instructions = iter(dis.get_instructions(code))
    for op in instructions:
        if op.opname in ("LOAD_GLOBAL", "LOAD_DEREF", "LOAD_NAME") and op.argval == name:
            attr = next(instructions, None)
            if attr is None or attr.opname not in ("LOAD_ATTR", "LOAD_METHOD"):
                raise _NoKey  # e.g. getattr(cfg, dynamic_name)
            yield attr.argval
    for child in code.co_consts:
        if isinstance(child, types.CodeType):
            yield from _attributes(child, name)


def _binding(fn, name, value, seen):
    if not isinstance(value, types.ModuleType):
        return _val(value, fn.__globals__, seen)
    mod = vars(value)
    label = "module:" + value.__name__ + ":" + str(mod.get("__version__", ""))
    if value.__name__.partition(".")[0] in sys.stdlib_module_names | {"cadquery", "OCP", "numpy"}:
        return label
    attrs = sorted(set(_attributes(fn.__code__, name)))
    if not attrs or any(a not in mod for a in attrs):
        raise _NoKey
    # A project helper can itself depend on globals in its own module.
    return label + repr([(a, _val(mod[a], mod, seen)) for a in attrs])


def _fn(fn, seen):
    if id(fn) in seen:
        return "fn:" + fn.__qualname__
    seen.add(id(fn))
    try:
        src = inspect.getsource(fn)
    except (OSError, TypeError):
        src = marshal.dumps(fn.__code__).hex()  # include literals as well as instructions
    parts = [src, _val(fn.__defaults__ or (), fn.__globals__, seen), _val(fn.__kwdefaults__, fn.__globals__, seen)]
    g = fn.__globals__
    for n in sorted(_names(fn.__code__)):
        if n in g:
            parts.append(f"{n}={_binding(fn, n, g[n], seen)}")
    if fn.__closure__:
        for n, c in zip(fn.__code__.co_freevars, fn.__closure__):
            parts.append(f"{n}={_binding(fn, n, c.cell_contents, seen)}")
    return "fn:" + hashlib.sha1("\n".join(parts).encode()).hexdigest()


def _key(fn, args, kwargs, dependencies=None):
    import cadquery
    seen = set()
    s = "|".join(["part-v2", _fn(fn, seen), _val(args, fn.__globals__, seen), _val(kwargs, fn.__globals__, seen),
                  _val(dependencies() if dependencies else None, fn.__globals__, seen),
                  getattr(cadquery, "__version__", "")])
    return hashlib.sha1(s.encode()).hexdigest()[:24]


def cached_part(fn=None, *, dependencies=None):
    if fn is None:
        return functools.partial(cached_part, dependencies=dependencies)
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if os.environ.get("CAD4AI_NOCACHE") == "1":
            return fn(*args, **kwargs)
        try:
            key = _key(fn, args, kwargs, dependencies)
        except _NoKey:
            STATS["skip"] += 1
            return fn(*args, **kwargs)
        import cadquery as cq
        from . import threads
        brep, meta = os.path.join(DIR, key + ".brep"), os.path.join(DIR, key + ".json")
        if os.path.isfile(brep) and os.path.isfile(meta):
            try:
                with open(meta, encoding="utf-8") as f:
                    m = json.load(f)
                if not _files_same(m.get("files")):
                    raise LookupError("a file the part read has changed")
                shp = cq.Shape.importBrep(brep)
                if "threads" not in m:
                    raise LookupError("saved before thread marks")
                threads.load(m["threads"])
                STATS["hit"] += 1
                for s in _READS:          # an outer cached part depends on the files of this one too
                    s.update(m.get("files") or {})
                if m["kind"] == "shape":
                    return shp
                vals = list(shp) if m.get("n", 1) > 1 and hasattr(shp, "__iter__") else [shp]
                return cq.Workplane("XY").newObject(vals)
            except Exception:  # noqa: BLE001 - a broken or outdated cache entry is just rebuilt
                pass
        reads = set()
        undo = _patched() if not _READS else None
        _READS.append(reads)
        try:
            res = fn(*args, **kwargs)
        finally:
            _READS.pop()   # two nested sets can have equal contents
            if undo:
                undo()
        STATS["miss"] += 1
        try:
            if isinstance(res, cq.Workplane):
                vals = [v for v in res.vals() if isinstance(v, cq.Shape)]
                if not vals:
                    return res
                shp = vals[0] if len(vals) == 1 else cq.Compound.makeCompound(vals)
                kind, n = "workplane", len(vals)
            elif isinstance(res, cq.Shape):
                shp, kind, n = res, "shape", 1
            else:
                return res
            os.makedirs(DIR, exist_ok=True)
            files = _files_meta(reads)
            tmp = brep + ".tmp"
            shp.exportBrep(tmp)
            os.replace(tmp, brep)
            with open(meta, "w", encoding="utf-8") as f:
                json.dump({"kind": kind, "n": n, "fn": fn.__qualname__, "files": files,
                           "threads": threads.dump(shp)}, f)
        except Exception:  # noqa: BLE001 - caching must never break the model
            pass
        return res
    wrapper.__wrapped__ = fn
    return wrapper
