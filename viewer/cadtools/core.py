"""Shared core of the CAD4Ai tools: read a model (a native <name>.cad4ai folder, or a STEP converted to one) into
named, placed part instances; cache results on disk.

Every tool works on `Model` = list of `Inst` (unique name, solid placed in the assembly, the shape key
shared by instances of one part, parts.json info). Results that are expensive to compute are cached by
(file path, mtime, size, tool, args) under ~/.CAD4Ai/cache, so a second call is instant.
"""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_HOME = os.environ.get("CAD4AI_HOME") or os.path.join(os.path.expanduser("~"), ".CAD4Ai")
CACHE = os.path.join(APP_HOME, "cache")
FASTENER = __import__("re").compile(
    r"(^|[^A-Za-z])M\d+(\.\d+)?x\d+|ISO ?(4762|4017|4014|4032|7089|7380|10642|4026|4027|4028|4029)|DIN ?(912|933|931|934|125|7991|7984|985|6325|471|472)|"
    r"UNI ?\d{4}|screw|bolt|nut|washer|šroub|matice|podlo[žz]ka|kolík|rivet|nýt", 2)


def _tools_version():
    """Newest change of any cadtools file. Kept for old callers; caches use module_version / code_version, so a
    change of a library family does not throw away the collision pairs of every model."""
    d = os.path.dirname(os.path.abspath(__file__))
    return str(max(os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d) if f.endswith(".py")))


TOOLS_VERSION = _tools_version()
PKG = os.path.dirname(os.path.abspath(__file__))
_IMPORTS = __import__("re").compile(r"^\s*from \.(\w*) import ([\w, ()]+)", __import__("re").M)
_MV = {}


def _snapshot():
    """The sources of this package as this process loaded them (read once at import). A long-running process (the
    viewer server, the warm check process) keeps running the code it imported; hashing the files on disk after
    they were edited put results of the old code under the new code's cache key (a freeform part's stale box
    survived every later fresh run)."""
    out = {}
    try:
        for f in os.listdir(PKG):
            if f.endswith(".py"):
                with open(os.path.join(PKG, f), "rb") as fh:
                    out[f[:-3]] = fh.read()
    except OSError:
        pass
    return out


_SNAP = _snapshot()


def module_version(name, pkg=PKG):
    """Hash of one tool module's source and of the cadtools modules it imports itself (at the top or inside a
    function), not of everything in the package. For this package the sources are the ones this process loaded."""
    name = name.rsplit(".", 1)[-1]
    if os.path.normcase(os.path.abspath(pkg)) == os.path.normcase(PKG) and name in _SNAP:
        k = ("snap", name)
        if k not in _MV:
            h = hashlib.sha1(_SNAP[name])
            mods = [name]
            for sub, names in _IMPORTS.findall(_SNAP[name].decode("utf-8", "replace")):
                mods += [sub] if sub else [n.split()[0] for n in names.strip("()").split(",") if n.strip()]
            if "core" in mods:
                mods.append("native")
            for m in sorted(set(mods) - {name}):
                if m in _SNAP:
                    h.update(m.encode() + b"\0" + _SNAP[m])
            _MV[k] = (h.hexdigest()[:16],)
        return _MV[k][0]

    def stamp(paths):
        out = []
        for p in paths:
            try:
                st = os.stat(p)
                out.append((p, st.st_mtime_ns, st.st_size))
            except OSError:
                out.append((p, 0, 0))
        return out
    k = (name, pkg)
    if k in _MV and stamp(p for p, _, _ in _MV[k][1]) == _MV[k][1]:
        # a stamp is trusted only for files that were already a while old when the hash was made: two writes within the
        # clock tick of the file system (about 16 ms on Windows) share one mtime, and a same-size edit would go unseen
        built = _MV[k][2]
        if all(m < built - 2_000_000_000 for _, m, _ in _MV[k][1]):
            return _MV[k][0]
    h = hashlib.sha1()
    mods = [name]
    try:
        with open(os.path.join(pkg, name + ".py"), "rb") as f:
            src = f.read()
    except OSError:
        src = b""
    h.update(src)
    for sub, names in _IMPORTS.findall(src.decode("utf-8", "replace")):
        mods += [sub] if sub else [n.split()[0] for n in names.strip("()").split(",") if n.strip()]
    if "core" in mods:
        mods.append("native")  # core.load reads every model through native (STEP conversion, names)
    files = [os.path.join(pkg, name + ".py")]
    for m in sorted(set(mods) - {name}):
        p = os.path.join(pkg, m + ".py")
        try:
            with open(p, "rb") as f:
                h.update(m.encode() + b"\0" + f.read())
            files.append(p)
        except OSError:
            pass  # a package or a name, not a module file
    _MV[k] = (h.hexdigest()[:16], stamp(files), time.time_ns())
    return _MV[k][0]


def code_version(*objs):
    """Hash of the source of exactly these functions / classes: for caches whose values only those compute."""
    import inspect
    h = hashlib.sha1()
    for o in objs:
        try:
            h.update(inspect.getsource(o).encode())
        except (OSError, TypeError):
            h.update(repr(o).encode())
    return h.hexdigest()[:16]

# density [g/cm3] by material name (lower-case substring match); default steel
DENSITY = {
    "s235": 7.85, "s355": 7.85, "11 3": 7.85, "ocel": 7.85, "steel": 7.85, "c45": 7.85, "42crmo4": 7.85,
    "nerez": 7.9, "1.4301": 7.9, "1.4404": 7.95, "aisi": 7.9, "stainless": 7.9,
    "al": 2.70, "hlin": 2.70, "6061": 2.70, "6082": 2.70, "7075": 2.81, "5754": 2.67,
    "en aw": 2.70, "aw-": 2.70, "alumin": 2.70, "5083": 2.66, "aw-5083": 2.66, "aw-7075": 2.81, "5052": 2.68, "6060": 2.70, "6063": 2.69, "2017": 2.79,
    "2024": 2.78, "gd-al": 2.68, "alsi": 2.68, "pa6 gf": 1.36, "pa66": 1.14, "100cr6": 7.81, "suj2": 7.81,
    "mosaz": 8.5, "brass": 8.5, "bronz": 8.8, "měď": 8.96, "copper": 8.96, "cu": 8.96,
    "litina": 7.2, "gjl": 7.2, "gg25": 7.2, "gg 25": 7.2, "cast iron": 7.2, "titan": 4.43, "ti": 4.43,
    "pla": 1.24, "petg": 1.27, "abs": 1.04, "asa": 1.07, "pa12": 1.01, "pa6": 1.14, "nylon": 1.14,
    "pom": 1.41, "pe": 0.95, "pp": 0.91, "pc": 1.2, "ptfe": 2.2, "pmma": 1.18, "tpu": 1.21,
    "dřevo": 0.6, "wood": 0.6, "pryž": 1.3, "rubber": 1.3, "nbr": 1.25, "fkm": 1.85, "viton": 1.85,
    "hardox": 7.85, "dc01": 7.85, "dc04": 7.85, "dx51": 7.85, "c22": 7.85, "16mncr5": 7.85, "x5crni": 7.9,
    # packaging, boards and building materials (typical values; a cardboard box once weighed 107 kg as steel)
    "karton": 0.7, "lepenka": 0.7, "cardboard": 0.7, "vlnitá lepenka": 0.15, "corrugated": 0.15,
    "papír": 0.8, "paper": 0.8, "mdf": 0.75, "hdf": 0.9, "dtd": 0.65, "dřevotříska": 0.65, "particle board": 0.65,
    "překližka": 0.6, "plywood": 0.6, "osb": 0.62, "sklo": 2.5, "glass": 2.5, "beton": 2.4, "concrete": 2.4,
    "železobeton": 2.5, "pórobeton": 0.5, "porobeton": 0.5, "ytong": 0.5, "aerated concrete": 0.5, "kamenivo": 1.8, "štěrk": 1.8,
    "smrk": 0.45, "spruce": 0.45, "c24": 0.45, "borovic": 0.52, "pine": 0.52, "kvh": 0.45, "bsh": 0.45, "buk": 0.72, "beech": 0.72, "d35": 0.72, "dub": 0.7, "oak": 0.7,
    "d30": 0.7, "lamino": 0.68, "ltd": 0.68, "chipboard": 0.65, "multiplex": 0.68, "preklizk": 0.6, "překližk": 0.6,
    "gravel": 1.8, "dlažba": 2.2, "cihla": 1.8, "brick": 1.8, "eps": 0.02, "polystyren": 0.02, "xps": 0.035,
    "minerální vata": 0.1, "mineral wool": 0.1, "rock wool": 0.1, "čedičová vata": 0.1, "pur pěna": 0.04,
    "sádrokarton": 0.8, "plasterboard": 0.8, "drywall": 0.8, "pvc": 1.4, "epdm": 1.2, "silikon": 1.15,
    "silicone": 1.15, "zinek": 7.13, "zinc": 7.13, "olovo": 11.34, "lead": 11.34,
}
STEEL_DEFAULT = 7.85
# E [MPa], nu, yield [MPa]
MECH = {
    "steel": (210000, 0.30, 235), "s355": (210000, 0.30, 355), "c45": (210000, 0.30, 430),
    "stainless": (195000, 0.30, 210), "al": (69000, 0.33, 240), "7075": (71700, 0.33, 500),
    "42crmo4": (210000, 0.30, 650),     # +QT, 40 to 100 mm (EN 10083-3 by two suppliers' tables; 750 below 40 mm)
    "brass": (100000, 0.34, 200), "titan": (114000, 0.34, 830), "pla": (3500, 0.36, 50),
    "petg": (2100, 0.38, 45), "abs": (2200, 0.35, 40), "pa12": (1700, 0.4, 45), "pom": (2900, 0.37, 60),
    "pc": (2400, 0.37, 60), "asa": (2000, 0.35, 45), "pa6": (3000, 0.38, 80), "pa66": (3100, 0.38, 85),
}


def density_info(material):
    """(density g/cm3, known). The longest table key found in the material name wins; keys of 3 letters or less
    ("al", "pe", "pp", "cu") count only at the start of a word (AlMg3, CuZn37 yes; the "al" of "minerální" no). No
    material stated = the steel default and known; a stated material the table lacks = the steel default, NOT known."""
    import re
    m = (material or "").lower()
    if not m.strip():
        return STEEL_DEFAULT, True
    best = None
    for k, d in DENSITY.items():
        hit = re.search(r"(?<![a-z0-9ěščřžýáíéúůťďň])" + re.escape(k), m) if len(k) <= 3 else (k in m)
        if hit and (best is None or len(k) > len(best[0])):
            best = (k, d)
    return (best[1], True) if best else (STEEL_DEFAULT, False)


def density_of(material):
    return density_info(material)[0]


# Wood, bending along the grain (EN 338: C24, D30, D35), boards across their weaker way (EN 300 OSB/3, EN 312 P2, EN 622-5, a plain plywood): characteristic
# values, typed from general knowledge. Across the grain solid wood splits at about a tenth: loads.py says so.
MECH.update({"c24": (11000, 0.3, 24), "d30": (11000, 0.3, 30), "d35": (12000, 0.3, 35), "plywood": (6500, 0.3, 30), "mdf": (2200, 0.3, 20), "dtd": (1600, 0.3, 11), "osb": (1400, 0.3, 10)})
MECH.update({"gjl": (110000, 0.26, 165), "gjs": (169000, 0.275, 250)})      # grey and ductile cast iron, EN 1561 / 1563: the 0.1 / 0.2 % limit in tension
# sheets and profiles that are softer than their families above (EN 10130, 10346, 485-2, 755-2: the lowest yield as usually delivered)
MECH.update({"dc01": (210000, 0.3, 140), "dc04": (210000, 0.3, 140), "dx51": (210000, 0.3, 140), "s275": (210000, 0.3, 275), "s420": (210000, 0.3, 420), "s460": (210000, 0.3, 460),
             "hardox": (210000, 0.3, 1000), "5754": (70000, 0.33, 130), "5083": (71000, 0.33, 125), "1050": (69000, 0.33, 75), "6060": (69500, 0.33, 150), "6063": (69500, 0.33, 160)})
WOOD = ("c24", "d30", "d35", "plywood", "mdf", "dtd", "osb")
MECH_ALIAS = {"litina": "gjl", "cast iron": "gjl", "gg25": "gjl", "gg 25": "gjl", "gg20": "gjl", "ggg": "gjs", "tvárná": "gjs", "překližk": "plywood", "preklizk": "plywood", "multiplex": "plywood", "hdf": "mdf", "dřevotřísk": "dtd", "drevotrisk": "dtd", "lamino": "dtd", "ltd": "dtd", "chipboard": "dtd",
              "particle": "dtd", "smrk": "c24", "borovic": "c24", "spruce": "c24", "pine": "c24", "bsh": "c24", "kvh": "c24", "dub": "d30", "oak": "d30", "buk": "d35", "beech": "d35",
              "s235": "steel", "ocel": "steel", "11 3": "steel", "nerez": "stainless", "1.4301": "stainless",
              "hlin": "al", "6061": "al", "6082": "al", "en aw": "al", "aw-": "al", "alumin": "al", "almg3": "5754", "almg4.5": "5083", "al99": "1050", "almgsi0.5": "6060", "1.4404": "stainless", "aisi 3": "stainless", "aisi3": "stainless",
              "mosaz": "brass", "ti": "titan"}


def mech_known(material):
    """The key of the strength table for a material, None when it has none (names of 3 letters or less at the start of a word only)."""
    import re
    m = (material or "steel").lower()
    for k in sorted(list(MECH) + list(MECH_ALIAS), key=lambda k: (any(c.isdigit() for c in k), len(k)), reverse=True):      # "EN AW-6060": the number says more than "en aw"
        if (re.search(r"(?<![a-z0-9ěščřžýáíéúůťďň])" + re.escape(k), m) if len(k) <= 3 else k in m):
            return MECH_ALIAS.get(k, k)
    return None


def mech_of(material):
    return MECH[mech_known(material) or "steel"]


# ---------------------------------------------------------------- output

OUT = None        # the real stdout while cad4ai.py holds back other prints (see cad4ai.main)
EMITTED = False   # a JSON answer was written: other stdout text of the command goes to stderr


def emit(obj):
    """One compact JSON document on stdout (what Claude reads)."""
    global EMITTED
    EMITTED = True
    out = OUT or sys.stdout
    out.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    out.flush()


def r(v, n=2):
    if isinstance(v, (list, tuple)):
        return [r(x, n) for x in v]
    if isinstance(v, float):
        x = round(v, n)
        return 0.0 if x == 0 else x
    return v


# ---------------------------------------------------------------- cache

FAILS = []  # failed sub-computations of this process (a boolean that did not finish ...), newest last


def fail(where, exc=None):
    """Record a computation that failed where the code goes on with a neutral value (volume 0, "not inside"): the
    check's result then says it is not complete instead of passing as clean."""
    FAILS.append(f"{where}: {type(exc).__name__}" if exc is not None else where)


def finish(res, mark):
    """res of a check that began at len(FAILS) == mark: incomplete (not cached, reported as such) when anything
    failed meanwhile."""
    new = FAILS[mark:]
    if new and isinstance(res, dict):
        res["complete"] = False
        res["unverified"] = sorted(set(new))[:5]
        res["unverified_n"] = len(new)
    return res


def _stamp(p):
    try:
        st = os.stat(p)
        return f"{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        return "-"


def side_stamp(path, *suffixes):
    """Version of the side files a model's results can depend on (e.g. ".parts.json", ".motion.json"); a variant
    <model>@<label> also answers to <model>'s file, as parts_info does."""
    base = side_base(path)
    return ",".join(_stamp(b + sfx) for sfx in suffixes for b in dict.fromkeys((base, variant_base(base))))


def _geometry_path(path):
    if os.path.isdir(path):
        return os.path.join(path, "manifest.json")
    return path


def geometry_key(path):
    """Revision of the geometry file, or the committed manifest of a native model."""
    path = _geometry_path(path)
    st = os.stat(path)
    return f"{os.path.abspath(path).lower()}|{st.st_mtime_ns}|{st.st_size}"


def file_key(path):
    """Geometry and .parts.json revisions for results that depend on material, motion or other part metadata."""
    path = _geometry_path(path)
    return f"{geometry_key(path)}|{side_stamp(path, '.parts.json')}"


def cache_path(path, tool, args="", version=None):
    """version: of the code computing the result (default: the whole package, as before)."""
    h = hashlib.sha1(f"{version or TOOLS_VERSION}|{file_key(path)}|{tool}|{args}".encode()).hexdigest()[:20]
    return os.path.join(CACHE, tool, h + ".json")


def _orphan(path):
    """Remove the lock of a process that is gone. Windows refuses to delete a file its holder still has open, so a lock that can be
    deleted has no holder; elsewhere the number of the process written into it decides."""
    try:
        if os.name != "nt":
            with open(path, encoding="utf-8") as f:
                pid = int(f.read() or 0)
            if not pid:
                return False
            try:
                os.kill(pid, 0)
                return False
            except ProcessLookupError:
                pass
        os.remove(path)
        return True
    except (OSError, ValueError):
        return False


def lock(path, ready, stale=900):
    """Take the lock file `path` (created exclusively) -> (fd, None). While another process holds it, wait for it
    and return (None, result) as soon as ready() gives a result (the other process did the work). The lock of a killed
    process is taken over at once (_orphan), any lock older than `stale` seconds too; after ~15 min (None, None): go on unlocked."""
    for turn in range(3600):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            return fd, None
        except (FileExistsError, PermissionError):   # Windows: a lock file just deleted by its holder says "denied"
            try:
                if time.time() - os.path.getmtime(path) > stale:
                    os.remove(path)
                    continue
            except OSError:
                time.sleep(0.01)
                continue
            if turn and _orphan(path):
                continue
            time.sleep(0.25)
            res = ready()
            if res is not None:
                return None, res
    return None, None


def unlock(fd, path):
    if fd is not None:
        os.close(fd)
        try:
            os.remove(path)
        except OSError:
            pass


def cached(path, tool, args, fn, version=None):
    """Result of fn() for this exact file version, computed once. A lock file makes a second process that
    asks for the same thing at the same time (hook, viewer, script) wait for the first and reuse its result
    instead of computing it twice. The result is kept until the code of fn's module (or `version`) changes."""
    if version is None and getattr(fn, "__module__", "").startswith("cadtools."):
        version = module_version(fn.__module__)
    cp = cache_path(path, tool, args, version)

    def read():
        try:
            with open(cp, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None
    res = read()
    if res is not None:
        return res
    os.makedirs(os.path.dirname(cp), exist_ok=True)
    lk = cp + ".lock"
    fd, res = lock(lk, read)
    if res is not None:
        return res
    try:
        res = read()
        if res is not None:
            return res
        t0 = time.time()
        res = fn()
        if isinstance(res, dict):
            res.setdefault("seconds", round(time.time() - t0, 1))
            if res.pop("again", False) or res.get("complete") is False:
                return res  # incomplete (a check could not run, or ran out of time and gets further next time): not kept, tried again
        tmp = cp + f".{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False)
        os.replace(tmp, cp)
        return res
    finally:
        unlock(fd, lk)


def remove_models(folder):
    """Delete a folder holding native models: the manifests first (a reader never takes a half model), then the
    rest. Returns the number of files removed; None when a manifest is in use (Windows) and the folder stays."""
    import shutil
    files = [os.path.join(r, f) for r, _, fs in os.walk(folder) for f in fs]
    try:
        for p in files:
            if os.path.basename(p) == "manifest.json":
                os.remove(p)
    except OSError:
        return None
    shutil.rmtree(folder, ignore_errors=True)
    return sum(not os.path.exists(p) for p in files)


def prune_cache(max_mb=2000, max_days=60):
    """Delete cache files older than max_days, then the oldest until the cache is under max_mb.
    The search index and standard parts are kept (rebuilt only on request). A converted STEP (native/<key>/) is one
    item, dated by its newest file and removed whole."""
    keep = {"index", "std", "hook", "ops"}   # ops: one database, it trims itself (below)
    from . import speed
    speed.STORE.prune(0 if max_mb <= 0 else speed.MAX_MB)
    items = []
    for root, dirs, fs in os.walk(CACHE):
        rel = os.path.relpath(root, CACHE).split(os.sep)
        if rel[0] in keep:
            dirs[:] = []
            continue
        if rel[0] == "native" and len(rel) == 2:
            t, size = 0, 0
            for r2, _, f2 in os.walk(root):
                for f in f2:
                    try:
                        st = os.stat(os.path.join(r2, f))
                    except OSError:
                        continue
                    t, size = max(t, st.st_atime, st.st_mtime), size + st.st_size
            items.append((t, size, root))
            dirs[:] = []
            continue
        for f in fs:
            p = os.path.join(root, f)
            try:
                st = os.stat(p)
                items.append((st.st_atime if st.st_atime > st.st_mtime else st.st_mtime, st.st_size, p))
            except OSError:
                pass
    cutoff = time.time() - max_days * 86400
    total = sum(f[1] for f in items)
    removed = 0
    for t, size, p in sorted(items):
        if t < cutoff or total > max_mb * 1e6:
            if os.path.isdir(p):
                n = remove_models(p)
                if n is not None:
                    total -= size
                    removed += n
                continue
            try:
                os.remove(p)
                total -= size
                removed += 1
            except OSError:
                pass
    return removed


def model_key(path):
    """Stable key of a model across versions (same as the history folder idea): its absolute path."""
    base = os.path.abspath(path).lower()
    return hashlib.sha1(base.encode()).hexdigest()[:16]


def out_dir(path, sub):
    d = os.path.join(CACHE, sub, model_key(path))
    os.makedirs(d, exist_ok=True)
    return d


# ---------------------------------------------------------------- model reading

# names a STEP gives a part that has none of its own (native.leaf_name replaces them as the STEP read always has)
GENERIC = __import__("re").compile(r"^(NAUO\d*|Open CASCADE STEP translator.*|SOLID|Body|)$", 2)


METRIC = __import__("re").compile(r"(?:^|[^A-Za-z])M\d|ISO ?\d{4}|DIN ?\d{3}")
FLEX = __import__("re").compile(r"kabel|cable|lank|wire|vodi[cč]|p[aá]sek|strap|hadic|hose|(?<![a-z])lano|(?<![a-z])rope|tkanic|[sš]ňůr", 2)


class Inst:
    __slots__ = ("name", "shape", "key", "info", "path", "owner", "fp")

    def __init__(self, name, shape, key, info, path, owner=None, fp=None):
        self.name, self.shape, self.key, self.info, self.path = name, shape, key, info, path
        self.owner = owner or name  # one STEP instance; its solids share the owner
        self.fp = fp  # placed-part fingerprint known without measuring (native model: shape hash + matrix)

    @property
    def type(self):
        t = (self.info or {}).get("type", "")
        if not t and FASTENER.search(self.name or "") and METRIC.search(self.name or ""):
            return "fastener"  # a fastener word AND a metric size (SROUB_M4x10), not just "bolt_plate"
        return t

    @property
    def flexible(self):
        """Cables, wires, straps, hoses: modelled crossing/clamped, overlaps with them are expected."""
        return bool(FLEX.search(self.name or ""))

    @property
    def material(self):
        return (self.info or {}).get("material", "")


class WaitingInst(Inst):
    """A solid of a part that was just saved without its geometry (later.py): made when a check asks for the shape."""
    __slots__ = ("_make", "_shape")

    @property
    def shape(self):
        if self._shape is None:
            self._shape, self._make = self._make(), None
        return self._shape

    @shape.setter
    def shape(self, make):
        self._make, self._shape = (make, None) if callable(make) else (None, make)


def variant_base(path):
    """`path` without the variant label of its file name: m/assy@red.cad4ai -> m/assy. Only the file name is split:
    an "@" in a parent folder (m@site/assy.cad4ai) is part of the folder, not a variant."""
    d, b = os.path.split(path)
    b = b.split("@", 1)[0]
    return os.path.join(d, b) if d else b


def side_base(path):
    """The path of a model without extension, the stem its side files hang on (<stem>.parts.json, .motion.json,
    .explode.json, .context.md). For a native model every spelling gives the same stem next to the folder:
    x.cad4ai, with a trailing separator, or x.cad4ai/manifest.json."""
    p = os.path.normpath(path)
    if os.path.basename(p).lower() == "manifest.json":
        p = os.path.dirname(p)
    return os.path.splitext(p)[0]


def parts_info(step):
    """`parts` of <model>.parts.json beside the model file or folder (a manifest path means its folder); a variant
    <model>@<label> falls back to <model>.parts.json."""
    base = side_base(step)
    for cand in (base + ".parts.json", variant_base(base) + ".parts.json"):
        try:
            with open(cand, encoding="utf-8") as f:
                return (json.load(f) or {}).get("parts", {}) or {}
        except (OSError, ValueError):
            continue
    return {}


def _info_for(info, name):
    if name in info:
        return info[name]
    # instance names like "Bolt_3" -> "Bolt"; longest matching prefix wins
    best = None
    for k in info:
        if name.startswith(k) and (best is None or len(k) > len(best)):
            best = k
    return info[best] if best else {}


def solids_of(shape):
    """The solids of a shape; a part without any (a surface model: a sheet, a trimmed face) gives its shells, else
    its faces, so the tools see surfaces too (volume 0)."""
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE, TopAbs_SHELL, TopAbs_SOLID
    for kind in (TopAbs_SOLID, TopAbs_SHELL, TopAbs_FACE):
        exp, out = TopExp_Explorer(shape, kind), []
        while exp.More():
            out.append(exp.Current())
            exp.Next()
        if out:
            return out
    return []


def leaf_names(used, name, count):
    """Owner and solid names of a leaf, sharing the same name counter across the model."""
    if not count:
        return name, []
    used[name] = used.get(name, 0) + 1
    owner = name if used[name] == 1 else f"{name}~{used[name]}"
    return owner, [owner] if count == 1 else [f"{owner}#{i + 1}" for i in range(count)]


def add_leaf(out, used, info, nm, shape, key, path, fp=None):
    """Append the named solids of one assembly leaf; the solids of one leaf share the owner."""
    solids = solids_of(shape)
    owner, names = leaf_names(used, nm, len(solids))
    for i, (name, solid) in enumerate(zip(names, solids)):
        out.append(Inst(name, solid, f"{key}:{i}", _info_for(info, nm), path, owner,
                        fp if fp is None or len(solids) == 1 else f"{fp}#{i + 1}"))


def add_waiting(out, used, info, nm, place, count, key, path, fp):
    """add_leaf for a part whose geometry is not made: place() gives its placed shape, `count` is its number of solids."""
    owner, names = leaf_names(used, nm, count)
    got = []

    def solid(i):
        if not got:
            got.extend(solids_of(place()))
        return got[i]
    for i, name in enumerate(names):
        out.append(WaitingInst(name, lambda i=i: solid(i), f"{key}:{i}", _info_for(info, nm), path, owner,
                               fp if count == 1 else f"{fp}#{i + 1}"))


_LOADED = {}


def load(path):
    """Model -> list[Inst] of solid instances in their assembly position (memoised per file version, so
    several tools in one process read a big model once). A native model folder (or its manifest) is read as it is;
    a STEP is converted once per file version (native.from_step) and read the same way, with the side files
    (<name>.parts.json) next to the STEP. STL has no B-rep and is refused."""
    try:
        k = file_key(path)
    except OSError:
        k = path
    if k in _LOADED:
        return _LOADED[k]
    res = _load(path)
    try:
        from . import alike
        alike.tell(path, res)      # a foreign screw "Part17" is a screw for every check
    except Exception:  # noqa: BLE001 - what is not recognised stays as it is
        pass
    _FINE.clear()
    _LOADED.clear()  # keep only the latest model (memory)
    _LOADED[k] = res
    return res


def _load(path):
    from . import native
    p = os.path.normpath(path).lower()
    if p.endswith(".stl"):
        raise ValueError("STL has no B-rep; the tools need a CAD4Ai model or a STEP")
    if p.endswith(native.EXT) or os.path.basename(p) == native.MANIFEST:
        return native.load(path)
    try:
        return native.load(native.from_step(path), side=path)
    except FileNotFoundError:
        if not os.path.isfile(path):
            raise
        # the conversion went away while it was read (a newer version of the STEP replaced it, or the cache was
        # trimmed): convert the STEP as it is now
        return native.load(native.from_step(path), side=path)


def find(model, names):
    """Instances matching names (exact, else case-insensitive substring); '*' = all."""
    if not names or names == ["*"]:
        return list(model)
    res = []
    for n in names:
        ex = [i for i in model if i.name == n]
        if not ex:
            ex = [i for i in model if n.lower() in i.name.lower()]
        if not ex:
            raise SystemExit(json.dumps({"ok": False, "error": f"no part '{n}'",
                                         "parts": [i.name for i in model][:60]}, ensure_ascii=False))
        res += [e for e in ex if e not in res]
    return res


# ---------------------------------------------------------------- geometry helpers

PART_BREP = {}   # id(part object) -> PartBrep: colours and save write its text once
_COMPOUNDS = {}  # id(compound) -> PartBrep


class PartBrep:
    """The compound of a part object's shapes, its BREP v1 text (written when somebody needs it) and the digest of
    that text (remembered over runs by the geometry: a save of an unchanged part writes nothing)."""

    def __init__(self, obj, shapes):
        from . import speed
        self.obj, self.shapes, self._comp, self._data = obj, list(shapes), None, None
        self.memo = speed.text_memo(self.shapes)

    @property
    def comp(self):
        """The compound; made when it is asked for (an unchanged part of a rebuild never is: later.py)."""
        if self._comp is None:
            import cadquery as cq
            self._comp = cq.Compound.makeCompound(self.shapes).wrapped
            _COMPOUNDS[id(self._comp)] = self
        return self._comp

    @property
    def data(self):
        if self._data is None:
            from . import aside
            self._data = aside.text(self) or brep_text(self.comp)
        return self._data

    @property
    def sha1(self):
        h = self.memo.get()
        if h is None:
            import hashlib
            h = hashlib.sha1(self.data).hexdigest()
            self.memo.put(h)
        return h


def brep_text(shape):
    """BREP version 1 without triangles: read by every OCC version, and its text does not change when the shape has been
    meshed (version 3 text does)."""
    import io
    from OCP.BRepTools import BRepTools
    from OCP.TopTools import TopTools_FormatVersion
    buf = io.BytesIO()
    BRepTools.Write_s(shape, buf, False, False, TopTools_FormatVersion.TopTools_FormatVersion_VERSION_1)
    return buf.getvalue()


def part_brep(obj, shapes):
    """PartBrep of a part object, made once per object for apply_colors and the save."""
    hit = PART_BREP.get(id(obj))
    if hit is None or hit.obj is not obj:
        hit = PART_BREP[id(obj)] = PartBrep(obj, shapes)
    return hit


def real(shape):
    """The TopoDS shape of a leaf (native._leaves gives a PartBrep for one whose geometry is not made yet)."""
    return shape.comp if isinstance(shape, PartBrep) else shape


def compound_brep(shape):
    """The PartBrep whose compound is this very shape, or None."""
    hit = _COMPOUNDS.get(id(shape))
    return hit if hit is not None and hit.comp is shape else None


_LOCAL = {}   # (TShape hash, kind) -> (TShape handle, value in the TShape's own frame): placed copies share it


def _placement(shape):
    """(rotation rows, translation) of a shape's location, or None when it has none."""
    loc = shape.Location()
    if loc.IsIdentity():
        return None
    t = loc.Transformation()
    return [[t.Value(r, c) for c in (1, 2, 3)] for r in (1, 2, 3)], [t.Value(r, 4) for r in (1, 2, 3)]


def _local(shape, kind, fn):
    """fn(shape in its TShape frame), computed once per TShape (a model reuses one solid many times)."""
    from OCP.TopLoc import TopLoc_Location
    ts = shape.TShape()
    k = (hash(ts), kind, int(shape.Orientation()))
    hit = _LOCAL.get(k)
    if hit is not None and hit[0] == ts:
        return hit[1]
    if len(_LOCAL) > 20000:
        _LOCAL.clear()
    v = fn(shape.Located(TopLoc_Location()))
    _LOCAL[k] = (ts, v)
    return v


def bbox(shape, tight=True):
    """Axis-aligned box. A placed shape reuses the box of its TShape when the placement only swaps / flips axes
    (then moving the box is exact); any other rotation is measured."""
    pl = _placement(shape)
    if pl is None or all(min(abs(v), abs(abs(v) - 1)) < 1e-9 for row in pl[0] for v in row):
        b = _local(shape, ("bbox", tight), lambda s: _bbox(s, tight))
        if b is None or pl is None:
            return list(b) if b else b
        R, T = pl
        lo, hi = b[:3], b[3:]
        out_lo, out_hi = [], []
        for r in range(3):
            a = sum(R[r][c] * (lo[c] if R[r][c] >= 0 else hi[c]) for c in range(3)) + T[r]
            z = sum(R[r][c] * (hi[c] if R[r][c] >= 0 else lo[c]) for c in range(3)) + T[r]
            out_lo.append(a)
            out_hi.append(z)
        return out_lo + out_hi
    return _bbox(shape, tight)


def _freeform(shape):
    """Does the shape have a face that is not plane / cylinder / cone / sphere / torus (a trimmed B-spline...)."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType as S
    simple = (S.GeomAbs_Plane, S.GeomAbs_Cylinder, S.GeomAbs_Cone, S.GeomAbs_Sphere, S.GeomAbs_Torus)
    return any(BRepAdaptor_Surface(f).GetType() not in simple for f in faces(shape))


def _bbox(shape, tight=True):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    if tight:
        from . import free
        if free.heavy(shape):
            return free.box(shape)
    b = Bnd_Box()
    (BRepBndLib.AddOptimal_s(shape, b, False, False) if tight else BRepBndLib.Add_s(shape, b, True))
    if b.IsVoid():
        return None
    x0, y0, z0, x1, y1, z1 = b.Get()
    out = [x0, y0, z0, x1, y1, z1]
    if tight and _freeform(shape):
        # the exact box of a trimmed B-spline face is the box of the whole untrimmed surface (a mouse shell cut flat
        # at z=0 still read 3 mm below 0): intersect with the box of a fine triangulation (nodes lie on the faces)
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        size = max(x1 - x0, y1 - y0, z1 - z0) or 1.0
        BRepMesh_IncrementalMesh(shape, max(0.005, 0.001 * size), False, 0.3, True)
        bm = Bnd_Box()
        BRepBndLib.AddOptimal_s(shape, bm, True, False)
        if not bm.IsVoid():
            m = bm.Get()
            out = [max(out[0], m[0]), max(out[1], m[1]), max(out[2], m[2]),
                   min(out[3], m[3]), min(out[4], m[4]), min(out[5], m[5])]
    return out


def props(shape):
    """(volume, area, centre of mass): measured once per TShape, the centre moved with the placement."""
    vol, area, com = _local(shape, "props", _props)
    pl = _placement(shape)
    if pl is None:
        return vol, area, list(com)
    R, T = pl
    return vol, area, [sum(R[r][c] * com[c] for c in range(3)) + T[r] for r in range(3)]


def _props(shape):
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    a = GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, a)
    if not TopExp_Explorer(shape, TopAbs_SOLID).More():   # a sheet or a face (no solid in it): no volume
        c = a.CentreOfMass()
        return 0.0, a.Mass(), [c.X(), c.Y(), c.Z()]
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, g)
    if _freeform(shape):
        # OCCT's default (fixed Gauss) integration read a freeform shell 2.1 % low (remote control 31752 instead of
        # 32427 mm3), while adaptive integration (eps) and a fine mesh agree. Adaptive integration costs 4-9 s per such
        # part, so it runs only when the default disagrees with the volume of the triangulation bbox() keeps anyway
        # (that mesh alone is 0.1-0.3 % low, and the default is often better than it). benchmark/mass_accuracy/
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        b = Bnd_Box()
        BRepBndLib.Add_s(shape, b, False)
        x0, y0, z0, x1, y1, z1 = b.Get()
        BRepMesh_IncrementalMesh(shape, max(0.005, 0.001 * (max(x1 - x0, y1 - y0, z1 - z0) or 1.0)), False, 0.3, True)
        gt = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape, gt, False, False, True)
        vt = abs(gt.Mass())
        if vt > 0 and abs(abs(g.Mass()) - vt) / vt > 0.01:
            ge = GProp_GProps()
            BRepGProp.VolumeProperties_s(shape, ge, 1e-6, False)
            if ge.Mass() and abs(abs(ge.Mass()) - vt) / vt < abs(abs(g.Mass()) - vt) / vt:
                g = ge
    c = g.CentreOfMass()
    return abs(g.Mass()), a.Mass(), [c.X(), c.Y(), c.Z()]


def faces(shape):
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopoDS import TopoDS
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        yield TopoDS.Face_s(exp.Current())
        exp.Next()


def mesh(shape, tol=None):
    """Triangulate -> (verts Nx3, tris Mx3) numpy arrays (outward oriented)."""
    import numpy as np
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopAbs import TopAbs_REVERSED
    if tol is None:
        b = bbox(shape, False) or [0, 0, 0, 1, 1, 1]
        tol = max(0.01, 0.002 * max(b[3] - b[0], b[4] - b[1], b[5] - b[2]))
    BRepMesh_IncrementalMesh(shape, tol, False, 0.35, True)
    V, T, off = [], [], 0
    for f in faces(shape):
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is None:
            continue
        trsf = loc.Transformation()
        n = tri.NbNodes()
        for i in range(1, n + 1):
            p = tri.Node(i).Transformed(trsf)
            V.append((p.X(), p.Y(), p.Z()))
        rev = f.Orientation() == TopAbs_REVERSED
        for i in range(1, tri.NbTriangles() + 1):
            a, b_, c = tri.Triangle(i).Get()
            T.append((off + a - 1, off + c - 1, off + b_ - 1) if rev else (off + a - 1, off + b_ - 1, off + c - 1))
        off += n
    return np.array(V, float).reshape(-1, 3), np.array(T, int).reshape(-1, 3)


_FINE = {}       # id(Inst) -> (Inst, verts, tris) of the model loaded last


def fine(inst):
    """mesh(inst.shape, 0.05), kept as long as the model is loaded: several checks look at the same triangles."""
    k = id(inst)
    if k not in _FINE:
        _FINE[k] = (inst, *mesh(inst.shape, 0.05))
    return _FINE[k][1:]


_SPAWN_SAFE = None


def spawn_safe():
    """Can worker processes be spawned? On Windows a worker re-imports the main script: a helper script without
    `if __name__ == "__main__":` would run again in every worker and the pool hangs (self-enhance 54, 73). Such a
    script gets serial work and one warning instead of a hang. No script file (-c, REPL, embedded) is safe."""
    global _SPAWN_SAFE
    if _SPAWN_SAFE is None:
        m = sys.modules.get("__main__")
        f = getattr(m, "__file__", None)
        ok = True
        if f and os.path.isfile(f) and f.endswith(".py"):
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    ok = "__main__" in fh.read()
            except OSError:
                ok = True
        if not ok:
            print(f"cad4ai: {os.path.basename(f)} has no `if __name__ == \"__main__\":` guard - checks run serially "
                  "(a worker process would re-run the script)", file=sys.stderr)
        _SPAWN_SAFE = ok
    return _SPAWN_SAFE


class _Serial:
    """The part of an executor the tools use (map, context manager), in this process."""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def map(self, fn, *its):
        return map(fn, *its)


def pool(n=None):
    if not spawn_safe():
        return _Serial()
    from concurrent.futures import ProcessPoolExecutor
    return ProcessPoolExecutor(max_workers=n or max(1, (os.cpu_count() or 2) - 1))
