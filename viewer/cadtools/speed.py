"""Slow geometry operations are remembered: a script that runs again computes only what its change touches.

A model script builds everything anew on each run. Measured on a house of 3646 parts (2026-12-13, 168 s for one added
box): cuts and fuses 59 s, sweeps 39 s, bounding boxes 29 s, all with the same inputs as the run before. So the results
of `cut` / `fuse` / `intersect` / `split`, `clean`, `sweep`, `fillet`, `chamfer`, `hollow` (shell) and the exact bounding boxes
are kept in ~/.CAD4Ai/cache/ops/ops.sqlite under a key of the operation, its settings and the full geometry of every
input. Nothing in the script has to be marked, and no change can be missed: another input is another key.

It also makes builds repeatable. A parallel boolean may number the same faces differently on every run, which gave
untouched parts a new shape hash (and sent them through SolidCraft again); a remembered result is always the same one,
and a fresh result is read back from its stored bytes before it is used, so the first run equals the second.

An input that cannot be described exactly (a callback, a foreign object) is simply computed. CAD4AI_NOCACHE=1 turns
the store off."""
import atexit
import functools
import hashlib
import io
import os
import struct
import sys
import threading
import time
import zlib

from . import core, later

DIR = os.path.join(core.CACHE, "ops")
VERSION = 1            # layout of keys and data
MIN_BOX = 0.0005       # [s] a faster bounding box costs less than its lookup next time
MAX_MB = 1500          # the store is trimmed to 2/3 of this, see prune()
KEEP_MB = 0            # a process that builds again and again (buildd, the viewer's runner) keeps this much in memory
PACKED = b"CZ1\0"      # a compressed entry starts with this (a third of the size; 1 ms per 400 kB to read)
STATS = {"hit": 0, "miss": 0, "box_hit": 0, "box": 0}


# ---------------------------------------------------------------- the store

class _Store:
    """key -> bytes in one SQLite file. Writes are collected and go in together, so no process holds the file long.
    Any trouble with the file (locked, damaged, no space) switches the store off for this process."""

    def __init__(self, path):
        self.path, self.db, self.pid, self.off = path, None, None, False
        self.new, self.used, self.lock = {}, set(), threading.RLock()
        self.ram, self.ram_size = {}, 0
        self.notes = later.Notes(self)

    def load_entry(self, key):
        """One entry read past the memory (the notes of later.py)."""
        with self.lock:
            if key in self.new:
                return self.new[key]
            try:
                row = self._open().execute("select d from ops where k = ?", (key,)).fetchone()
                d = row[0] if row else None
                return zlib.decompress(d[len(PACKED):]) if d is not None and d.startswith(PACKED) else d
            except Exception:  # noqa: BLE001 - see the class
                return None

    def _open(self):
        if self.db is None or self.pid != os.getpid():
            import sqlite3
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            db = sqlite3.connect(self.path, timeout=10, check_same_thread=False, isolation_level=None)
            db.execute("pragma journal_mode=wal")
            db.execute("pragma synchronous=off")     # a cache: losing the last entries in a power cut costs nothing
            db.execute("pragma mmap_size=2000000000")   # 5000 reads: 0.24 s instead of 1.3 s
            db.execute("create table if not exists ops (k blob primary key, d blob, t integer) without rowid")
            self.db, self.pid = db, os.getpid()
        return self.db

    def get(self, key):
        with self.lock:
            if self.off:
                return None
            d = self.new.get(key)
            if d is None:
                d = self.ram.get(key)
            if d is None:
                try:
                    row = self._open().execute("select d, t from ops where k = ?", (key,)).fetchone()
                except Exception:  # noqa: BLE001 - see the class
                    self.off = True
                    return None
                if row is None:
                    return None
                d = row[0]
                if d.startswith(PACKED):
                    try:
                        d = zlib.decompress(d[len(PACKED):])
                    except zlib.error:
                        return None
                if time.time() - row[1] > 86400:
                    self.used.add(key)
                self._hold(key, d)
            return d

    def _hold(self, key, d):
        if KEEP_MB:
            if self.ram_size > KEEP_MB * 1e6:
                self.ram, self.ram_size = {}, 0
            self.ram[key] = d
            self.ram_size += len(d) + 100

    def put(self, key, data):
        with self.lock:
            if self.off:
                return
            self.new[key] = data
            self._hold(key, data)
            if len(self.new) >= 500:
                self.flush()

    def flush(self):
        with self.lock:
            if self.off or not (self.new or self.used):
                return
            t = int(time.time())
            try:
                db = self._open()
                rows = [(k, PACKED + zlib.compress(d, 1) if len(d) > 1000 else d, t) for k, d in self.new.items()]
                db.execute("begin immediate")
                db.executemany("insert or replace into ops values (?, ?, ?)", rows)
                db.executemany("update ops set t = ? where k = ?", [(t, k) for k in self.used])
                db.execute("commit")
            except Exception:  # noqa: BLE001 - see the class
                self.off = True
            self.new, self.used = {}, set()

    def prune(self, max_mb=MAX_MB):
        """Trim the store to 2/3 of max_mb; returns how many entries went. First go those with the largest size x time since
        their last use: by time alone one night of organic shapes (1 GB) threw out a house of 9000 small results (70 MB), and
        its next build took 81 s instead of 15."""
        with self.lock:
            try:
                db = self._open()
                total = db.execute("select coalesce(sum(length(d)), 0) from ops").fetchone()[0]
                if total <= max_mb * 1e6:
                    return 0
                out = []
                for k, n in db.execute("select k, length(d) from ops order by (? - t + 3600) * (length(d) + 200) desc",
                                       (int(time.time()),)).fetchall():
                    if total <= max_mb * 1e6 * 2 / 3:
                        break
                    out.append((k,))
                    total -= n
                db.execute("begin immediate")
                db.executemany("delete from ops where k = ?", out)
                db.execute("commit")
                return len(out)
            except Exception:  # noqa: BLE001 - see the class
                return 0

    def close(self):
        with self.lock:
            self.notes.save()
            self.flush()
            if self.db is not None and self.pid == os.getpid():
                self.db.close()
            self.db = None


later.speed = sys.modules[__name__]
STORE = _Store(os.path.join(DIR, "ops.sqlite"))
atexit.register(STORE.close)


def _on():
    return os.environ.get("CAD4AI_NOCACHE") != "1" and not STORE.off


# ---------------------------------------------------------------- keys

class _NoKey(Exception):
    pass


def _bytes(wrapped):
    """The complete geometry (placement included, triangles left out: meshing does not change a shape)."""
    from OCP.BinTools import BinTools, BinTools_FormatVersion
    buf = io.BytesIO()
    BinTools.Write_s(wrapped, buf, False, False, BinTools_FormatVersion.BinTools_FormatVersion_CURRENT)
    return buf.getvalue()


def _handle(w):
    return w.Located(w.Location())   # a handle of its own: moving the shape in place does not move it along


def shape_key(shape):
    """Digest of a shape's geometry, kept with the object while that is the same (`IsEqual`)."""
    waits = later.waits(shape)
    if waits is not None:
        return waits.digest
    w = shape.wrapped
    if w is None or w.IsNull():
        raise _NoKey
    memo = shape.__dict__.get("_cad4ai_key")
    if memo is not None and memo[0].IsEqual(w):
        return memo[1]
    k = hashlib.blake2b(_bytes(w), digest_size=16).digest()
    shape.__dict__["_cad4ai_key"] = (_handle(w), k)
    return k


def _describe(h, v, owner):
    """Feed one argument into the hash; _NoKey when it cannot be described exactly."""
    if v is None or isinstance(v, (bool, int, float, str)):
        h.update(f"{type(v).__name__}:{v!r};".encode())
        return
    cq = later.cq
    if cq is None:
        import cadquery as cq
    if isinstance(v, cq.Shape):
        i = owner(v) if owner else 0
        h.update(b"i%d;" % i if i else b"s" + shape_key(v))
    elif isinstance(v, (list, tuple)):
        h.update(b"[")
        for x in v:
            _describe(h, x, owner)
        h.update(b"]")
    elif isinstance(v, cq.Vector):
        h.update(("v" + repr(v.toTuple())).encode())
    else:
        raise _NoKey


def _owner(shape):
    """Position of a sub-shape (an edge to round, a face to open) in the shape it belongs to."""
    maps = {}

    def index(sub):
        from OCP.TopExp import TopExp
        from OCP.TopTools import TopTools_IndexedMapOfShape
        t = sub.wrapped.ShapeType()
        if t not in maps:
            maps[t] = TopTools_IndexedMapOfShape()
            TopExp.MapShapes_s(shape.wrapped, t, maps[t])
        i = maps[t].FindIndex(sub.wrapped)
        if not i:
            raise _NoKey   # not a part of it: let CadQuery say what it thinks of that
        return i
    return index


@functools.lru_cache(1)
def _kernel():
    import cadquery
    import OCP
    return f"{VERSION}|{cadquery.__version__}|{getattr(OCP, '__version__', '')}|"


def _hash(name):
    h = hashlib.blake2b(digest_size=20)
    h.update((_kernel() + name + "|").encode())
    return h


class _TextMemo:
    """Digest of the BREP text of a part made of certain shapes, remembered by their geometry."""

    def __init__(self, key):
        self.key = key

    def get(self):
        if not self.key:
            return None
        d = STORE.notes.get(self.key) if later.on() else None
        if d is None:
            d = STORE.get(self.key)
            if d is None or len(d) != 20:
                return None
            if later.on():
                STORE.notes.put(self.key, d)
        return d.hex()

    def put(self, sha1):
        if self.key:
            STORE.put(self.key, bytes.fromhex(sha1))
            if later.on():
                STORE.notes.put(self.key, bytes.fromhex(sha1))


def text_memo(shapes):
    key = None
    if _on():
        try:
            h = _hash("text")
            _describe(h, list(shapes), None)
            key = h.digest()
        except Exception:  # noqa: BLE001 - not describable: the text is written
            pass
    return _TextMemo(key)


# ---------------------------------------------------------------- remembered operations

def _shape_of(data):
    import cadquery as cq
    from OCP.BinTools import BinTools
    from OCP.TopoDS import TopoDS_Shape
    s = TopoDS_Shape()
    BinTools.Read_s(s, io.BytesIO(data))
    if s.IsNull():
        raise ValueError("empty cache entry")
    return cq.Shape.cast(s)


def _remember(key, run, cls=None, again=None):
    """The stored result of `key`, else run() stored. `cls`: class of the result (None: what the shape is). `again()` gives the
    run of an operation on its inputs as they are now: a result that is known then comes without its geometry (later.py)."""
    if again is not None and later.on():
        try:
            def make():
                same = again()
                return lambda: _remember(key, same, cls)
            out = later.recall(key, make)
        except Exception:  # noqa: BLE001 - as without the note
            out = None
        if out is not None:
            STATS["hit"] += 1
            return out
        return later.note(key, _remember(key, run, cls))

    def give(data):
        out = _shape_of(data)
        if cls is not None and type(out) is not cls:
            out = cls(out.wrapped)
        # the key of the bytes it came from: the same whether this run computed it, read it or found it too fast to keep
        out.__dict__["_cad4ai_key"] = (_handle(out.wrapped), hashlib.blake2b(data, digest_size=16).digest())
        return out
    data = STORE.get(key)
    if data is not None:
        try:
            out = give(data)
            STATS["hit"] += 1
            return out
        except Exception:  # noqa: BLE001 - a damaged entry is computed again
            pass
    res = run()
    STATS["miss"] += 1
    if res is None or res.wrapped is None or res.wrapped.IsNull():
        return res
    # every result is kept, also a fast one: "only the slow ones" changed from run to run with the timing, and with it
    # the way the same part is written (its hash)
    try:
        data = _bytes(res.wrapped)
        out = give(data)
    except Exception:  # noqa: BLE001 - keep what was computed
        return res
    STORE.put(key, data)
    return out


def _bool_op(real):
    def op_(self, args, tools, op, *rest, **kw):
        args, tools = list(args), list(tools)
        key = None
        if _on():
            try:
                h = _hash("bool:" + type(op).__name__)
                glue = op.Glue() if hasattr(op, "Glue") else ""
                h.update(f"{op.FuzzyValue()!r}|{glue}|".encode())   # (parallel or not: the same geometry)
                _describe(h, args, None)
                h.update(b"|")
                _describe(h, tools, None)
                key = h.digest()
            except Exception:  # noqa: BLE001 - not describable: compute
                key = None
        run = lambda: real(self, args, tools, op, *rest, **kw)  # noqa: E731

        def again():
            s, a, t = later._still(self), later._still(args), later._still(tools)
            return lambda: real(s, a, t, op, *rest, **kw)
        return _carry(run() if key is None else _remember(key, run, None, again), [self] + args + tools)   # (a compound is given as its solids)
    return op_


def _carry(res, sources):
    """The thread marks of the inputs go on to the result (threads.py)."""
    if any("_cad4ai_thread" in s.__dict__ for s in sources):
        from . import threads
        try:
            threads.carry(res, sources)
        except Exception:  # noqa: BLE001 - a missing helix never breaks a build
            pass
    return res


def _found(real):
    """Workplane looks for its solid and packs what it finds into a new compound: that has the thread marks too."""
    def find_type(self, *a, **kw):
        res = real(self, *a, **kw)
        if hasattr(res, "wrapped") and any("_cad4ai_thread" in getattr(o, "__dict__", ()) for o in self.objects):
            res.__dict__["_cad4ai_thread"] = True
        return res
    return find_type


def _moved(real):
    """A placed copy (translate, rotate, mirror, moved ...) still is a shape with thread marks."""
    def placed(self, *a, **kw):
        res = real(self, *a, **kw)
        if "_cad4ai_thread" in self.__dict__ and res is not None and res is not self:
            res.__dict__["_cad4ai_thread"] = True
        return res
    return placed


def _method(real, name, owned=False, same_class=False):
    """A method of a shape (`owned`: its shape arguments are the shape's own edges / faces)."""
    def method(self, *a, **kw):
        key = None
        if _on():
            try:
                h = _hash(name)
                h.update(shape_key(self))
                own = _owner(self) if owned else None
                _describe(h, a, own)
                for k in sorted(kw):
                    h.update(k.encode() + b"=")
                    _describe(h, kw[k], own)
                key = h.digest()
            except Exception:  # noqa: BLE001 - not describable (or an iterator, which is not read here): compute
                key = None
        run = lambda: real(self, *a, **kw)  # noqa: E731

        def again():
            s, b, k = later._still(self), later._still(a), {n: later._still(v) for n, v in kw.items()}
            return lambda: real(s, *b, **k)
        return _carry(run() if key is None else _remember(key, run, type(self) if same_class else None, again), [self])
    return method


def _class_method(real, name):
    def method(cls, *a, **kw):
        key = None
        if _on():
            try:
                h = _hash(name + ":" + cls.__name__)
                _describe(h, a, None)
                for k in sorted(kw):
                    h.update(k.encode() + b"=")
                    _describe(h, kw[k], None)
                key = h.digest()
            except Exception:  # noqa: BLE001 - as above
                key = None
        run = lambda: real(cls, *a, **kw)  # noqa: E731

        def again():
            b, k = later._still(a), {n: later._still(v) for n, v in kw.items()}
            return lambda: real(cls, *b, **k)
        return run() if key is None else _remember(key, run, None, again)
    return method


# ---------------------------------------------------------------- bounding boxes

def _box(real):
    def BoundingBox(self, tolerance=None):
        memo = self.__dict__.get("_cad4ai_box")
        if memo is not None and memo[1] == tolerance and "wrapped" in self.__dict__ and memo[0].IsEqual(self.wrapped):
            return memo[2]
        digest = later.digest(self) if later.on() else None
        if digest is not None:
            v = STORE.notes.get(("box", digest, tolerance))
            if v is not None:
                STATS["box_hit"] += 1
                return _box_of(v)
        box = _stored_box(real, self, tolerance)
        if digest is not None and not box.wrapped.IsVoid():
            STORE.notes.put(("box", digest, tolerance), _box_values(box))
        self.__dict__["_cad4ai_box"] = (_handle(self.wrapped), tolerance, box)
        return box
    return BoundingBox


def _box_of(values):
    from OCP.Bnd import Bnd_Box
    from cadquery import BoundBox
    *v, gap = values
    b = Bnd_Box()
    b.Update(*v)
    b.SetGap(gap)
    return BoundBox(b)


def _box_values(box):
    """(xmin, ymin, zmin, xmax, ymax, zmax, gap): what _box_of makes the same box from."""
    b = box.wrapped
    gap = b.GetGap()
    b.SetGap(0.0)
    v = b.Get()
    b.SetGap(gap)
    return (*v, gap)


def _plain(w):
    """A few flat faces: its box takes 20 us, asking the store for it (which never has it, see MIN_BOX) 170."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType
    from OCP.TopAbs import TopAbs_ShapeEnum
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.TopoDS import TopoDS
    m = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(w, TopAbs_ShapeEnum.TopAbs_FACE, m)
    return 0 < m.Extent() <= 12 and all(
        BRepAdaptor_Surface(TopoDS.Face_s(m.FindKey(i)), False).GetType() == GeomAbs_SurfaceType.GeomAbs_Plane
        for i in range(1, m.Extent() + 1))


def _stored_box(real, shape, tolerance):
    key = None
    try:
        plain = _plain(shape.wrapped)
    except Exception:  # noqa: BLE001 - no shape: the real one says what it thinks of that
        plain = False
    if _on() and not plain:
        try:
            h = _hash("box")
            h.update(shape_key(shape))
            _describe(h, tolerance, None)
            key = h.digest()
            data = STORE.get(key)
            if data is not None:
                box = _box_of(struct.unpack("<7d", data))
                STATS["box_hit"] += 1
                return box
        except Exception:  # noqa: BLE001 - measure it
            pass
    t = time.perf_counter()
    box = real(shape, tolerance)
    STATS["box"] += 1
    slow = time.perf_counter() - t >= MIN_BOX
    if key is not None and (slow or KEEP_MB) and not box.wrapped.IsVoid():
        (STORE.put if slow else STORE._hold)(key, struct.pack("<7d", *_box_values(box)))
    return box


# ---------------------------------------------------------------- sub-shapes

def _entities(real):
    """`Solids()`, `Faces()`, `Edges()` ... walked an OCCT map through its Python iterator: 1..3 ms a call, whatever
    the shape. Asking the same map for its entries one by one gives the same list in 15..140 us."""
    def entities(self, topo_type):
        from OCP.TopExp import TopExp
        from OCP.TopTools import TopTools_IndexedMapOfShape
        from cadquery.occ_impl.shapes import inverse_shape_LUT
        m = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(self.wrapped, inverse_shape_LUT[topo_type], m)
        return [m.FindKey(i) for i in range(1, m.Extent() + 1)]
    return entities


# ---------------------------------------------------------------- install

def _wrap(owner, name, make, mark="_cad4ai"):
    raw = owner.__dict__.get(name)
    if raw is None:
        return
    real = raw.__func__ if isinstance(raw, classmethod) else raw
    if getattr(real, mark, False):
        return
    w = make(real)
    for a in ("__name__", "__qualname__", "__doc__"):
        try:
            setattr(w, a, getattr(real, a))
        except (AttributeError, TypeError):
            pass
    setattr(w, mark, True)
    setattr(owner, name, classmethod(w) if isinstance(raw, classmethod) else w)


def install():
    """Put the remembered versions into CadQuery. An operation this CadQuery version does not have is left out."""
    try:
        import cadquery as cq
        from cadquery.occ_impl import shapes as S
        _wrap(cq.Shape, "BoundingBox", _box)
        if "inverse_shape_LUT" in vars(S):
            _wrap(cq.Shape, "_entities", _entities)
        _wrap(cq.Shape, "_bool_op", _bool_op)
        _wrap(cq.Shape, "clean", lambda f: _method(f, "clean", same_class=True))
        _wrap(cq.Workplane, "_findType", _found)
        later.install(_wrap)     # before _moved, which marks what comes out of it
        for n in ("translate", "rotate", "mirror", "moved", "located", "transformShape", "copy"):
            _wrap(cq.Shape, n, _moved)
        _wrap(cq.Solid, "sweep",lambda f: _class_method(f, "sweep"))
        for n in ("fillet", "chamfer", "hollow"):
            _wrap(S.Mixin3D, n, lambda f, n=n: _method(f, n, owned=True))
    except Exception:  # noqa: BLE001 - never break an import of the tools
        pass
