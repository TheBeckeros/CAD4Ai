"""Geometry that is known already is made only when somebody looks at it.

A script that runs again builds every part anew, although a change touches a few of them. Measured on the house of 3646 parts
(2026-12-25): of 4.9 s only 0.4 s were the script's own arithmetic, the rest made, read, moved and measured shapes that came out
as before. Here an operation (a box, a cut, a sweep, a move ...) whose inputs were seen before gives a shape without geometry: its class
and the digest of its result. The script goes on with it as with any other; the next operation needs only the digest for its own key,
a volume, a box or the number of solids is noted under the digest, and the save recognises the unchanged part (native._write_locked).
The first access to `.wrapped` makes the real shape, from the store of speed.py or by the operation itself.

The script always runs whole, so nothing has to be known about what reads which parameter: another value is another input, another
key, and is computed. What cannot be described exactly is computed too. Off: CAD4AI_LATER=0 (or CAD4AI_NOCACHE=1).

The notes ({key: result}) are kept per script as one entry of speed's store, so a fresh process reads them in one go."""
import marshal
import os
import sys
import threading

_ENV, _KEYS = getattr(os.environ, "_data", None), None   # os.environ.get costs 4 us, asked 40 000 times a build
_IN = threading.local()     # inside an operation: what it calls itself is not noted
MAX_NOTES = 400000          # a lasting process forgets all beyond this
MAX_SUBS = 500              # a shape with more solids is not noted: a digest of each
CLASSES = {}                # name -> class of CadQuery's shapes, filled by install()
speed = cq = downcast = None   # set by speed.py and install(): an import inside a function costs 3 us, asked as often


def _set(name):
    global _KEYS
    if _ENV is None:
        return os.environ.get(name)
    if _KEYS is None:
        _KEYS = {n: os.environ.encodekey(n) for n in ("CAD4AI_NOCACHE", "CAD4AI_LATER")}
    v = _ENV.get(_KEYS[name])
    return v.decode() if isinstance(v, bytes) else v


def on():
    return _set("CAD4AI_NOCACHE") != "1" and _set("CAD4AI_LATER") != "0" and not speed.STORE.off \
        and not getattr(_IN, "depth", 0)


# ---------------------------------------------------------------- notes

class Notes:
    """{key: plain data} of one store. `used`: what the running script asked for or added; that is written back."""

    def __init__(self, store):
        self.store, self.all, self.used, self.key, self.new = store, {}, {}, None, False

    @staticmethod
    def _script():
        f = getattr(sys.modules.get("__main__"), "__file__", None) or ""
        h = speed._hash("notes")
        h.update(f"{sys.version}|{os.path.normcase(os.path.abspath(f))}".encode())
        return h.digest()

    def _load(self):
        self.key = self._script()
        if self.key in self.all:     # read by an earlier run of this process
            return
        self.all[self.key] = True
        try:
            d = self.store.load_entry(self.key)
            if d is not None:
                self.all.update(marshal.loads(d))
        except (ValueError, EOFError, TypeError):
            pass   # damaged: as if there were none

    def get(self, key):
        if self.key is None:
            self._load()
        r = self.all.get(key)
        if r is not None:
            self.used[key] = r
        return r

    def put(self, key, rec):
        if self.key is None:
            self._load()
        self.all[key] = self.used[key] = rec
        self.new = True

    def save(self):
        """Give the notes of the running script to the store (called before it is written)."""
        if self.new and not self.store.off:
            self.store.new[self.key] = marshal.dumps(self.used)
        self.new = False

    def end(self):
        """The script is over: the next one of this process has its own."""
        if self.new:
            self.save()
            self.store.flush()
        self.used, self.key = {}, None
        if len(self.all) > MAX_NOTES:
            self.all = {}


def notes():
    return speed.STORE.notes


# ---------------------------------------------------------------- shapes without geometry

class Cell:
    """The result of an operation: its digest, and how to make it. Shared by all objects that stand for it, so it is made once."""
    __slots__ = ("digest", "make", "value")

    def __init__(self, digest, make):
        self.digest, self.make, self.value = digest, make, None

    def get(self):
        if self.value is None:
            depth, _IN.depth = getattr(_IN, "depth", 0), 0
            try:
                self.value = self.make().wrapped
            finally:
                _IN.depth = depth
            self.make = None
        return self.value


def waits(shape):
    """The Cell of a shape that has no geometry yet, else None."""
    d = shape.__dict__
    return None if "wrapped" in d else d.get("_cad4ai_later")


def digest(shape):
    """The digest of a shape when it is known without writing the shape out, else None."""
    d = shape.__dict__
    w = d.get("wrapped")
    if w is None:
        c = d.get("_cad4ai_later")
        return c.digest if c is not None else None
    memo = d.get("_cad4ai_key")
    return memo[1] if memo is not None and memo[0].IsEqual(w) else None


def _new(cls, cell, construction=False):
    s = cls.__new__(cls)
    d = s.__dict__
    d["forConstruction"], d["label"], d["_cad4ai_later"] = construction, "", cell
    return s


def _getattr(self, name):
    """Only called for what an object does not have: `.wrapped` of a shape that waits."""
    if name == "wrapped":
        c = self.__dict__.get("_cad4ai_later")
        if c is not None:
            w = c.get()
            d = self.__dict__
            d["wrapped"] = out = downcast(speed._handle(w))     # its own handle: moved in place it leaves the others alone
            d["_cad4ai_key"] = (speed._handle(w), c.digest)
            return out
    raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")


def _still(v):
    """An argument as it is now: the script may move the shape in place before the operation is really made."""
    if isinstance(v, cq.Shape):
        c = waits(v)
        if c is not None:
            return _new(type(v), c, v.forConstruction)
        s = type(v)(speed._handle(v.wrapped))
        s.forConstruction = v.forConstruction
        return s
    if isinstance(v, (list, tuple)):
        return type(v)([_still(x) for x in v]) if type(v) in (list, tuple) else v
    if isinstance(v, cq.Vector):
        return cq.Vector(v)     # (Vector.x can be set)
    return v


def recall(key, make):
    """The shape noted under `key`, waiting; None when there is no note. make() gives the function that makes it."""
    rec = notes().get(key)
    if rec is None:
        return None
    return _new(CLASSES[rec[0]], Cell(rec[2], make()), rec[1])


def note(key, shape):
    """Remember what came out. Only plain CadQuery shapes with nothing else on them."""
    if shape is None or CLASSES.get(type(shape).__name__) is not type(shape) or getattr(shape, "label", ""):
        return shape
    try:
        notes().put(key, (type(shape).__name__, bool(shape.forConstruction), speed.shape_key(shape)))
    except speed._NoKey:
        pass
    return shape


class _NotPlain(Exception):
    pass


def _plain(v):
    """An argument as plain data that names it exactly."""
    t = type(v)
    if t is float or t is int or t is str or t is bool or v is None:
        return v
    if isinstance(v, float):     # numpy's
        return float(v)
    if isinstance(v, cq.Vector):
        return ("v", *v.toTuple())
    if isinstance(v, (list, tuple)):
        return ("l", *[_plain(x) for x in v])
    if isinstance(v, cq.Shape):
        return ("s", t.__name__, speed.shape_key(v))
    if isinstance(v, cq.Location):
        t = v.wrapped.Transformation()
        return ("m", *[t.Value(r, c) for r in (1, 2, 3) for c in (1, 2, 3, 4)])
    return _no()


def _no():
    raise _NotPlain


def _made(real, name, on_class):
    """An operation that gives one shape. Its result is not stored, only noted: it is quick to make again."""
    def op(self, *a, **kw):
        if not on() or (on_class and CLASSES.get(self.__name__) is not self):
            return real(self, *a, **kw)
        # a generator can be read once
        a = [x if isinstance(x, (str, list, tuple)) or not hasattr(x, "__next__") else list(x) for x in a]
        try:
            key = (name, self.__name__ if on_class else _plain(self), *[_plain(x) for x in a],
                   *[(k, _plain(kw[k])) for k in sorted(kw)])
            hit = recall(key, lambda: _again(real, self if on_class else _still(self), [_still(x) for x in a],
                                             {k: _still(v) for k, v in kw.items()}))
        except Exception:  # noqa: BLE001 - not describable: compute
            return real(self, *a, **kw)
        if hit is not None:
            return hit
        res = _inside(real, self, a, kw)
        return note(key, res)
    return op


def _again(real, self, a, kw):
    return lambda: _inside(real, self, a, kw)


def _inside(real, self, a, kw):
    depth = getattr(_IN, "depth", 0)
    _IN.depth = depth + 1
    try:
        return real(self, *a, **kw)
    finally:
        _IN.depth = depth


def _subs(real, name, as_iter=False):
    """The solids (the members) of a shape: a list of classes and digests."""
    def subs(self):
        dg = digest(self) if on() else None
        if dg is None:
            return real(self)
        key = (name, dg)
        rec = notes().get(key)
        if rec is None:
            out = list(real(self))
            if len(out) <= MAX_SUBS and all(CLASSES.get(type(s).__name__) is type(s) for s in out):
                notes().put(key, tuple((type(s).__name__, speed.shape_key(s)) for s in out))
        else:
            got, me = [], _still(self)

            def member(i):
                if not got:
                    got.extend(real(me))      # one list for all: they share the faces they share
                return got[i]
            out = [_new(CLASSES[c], Cell(k, lambda i=i: member(i))) for i, (c, k) in enumerate(rec)]
        return iter(out) if as_iter else out
    return subs


def _fact(real, name, vector=False):
    """A number measured on a shape."""
    def fact(self, *a, **kw):
        dg = digest(self) if on() else None
        if dg is None:
            return real(self, *a, **kw)
        try:
            key = (name, type(self).__name__, dg, *[_plain(x) for x in a], *[(k, _plain(kw[k])) for k in sorted(kw)])
        except _NotPlain:
            return real(self, *a, **kw)
        rec = notes().get(key)
        if rec is None:
            v = real(self, *a, **kw)
            notes().put(key, v.toTuple() if vector else v)
            return v
        return cq.Vector(*rec) if vector else rec
    return fact


def _shape_type(real):
    def ShapeType(self):
        n = type(self).__name__
        return n if waits(self) is not None and n in CLASSES else real(self)
    return ShapeType


def radii(shapes):
    """The radii of the cylinder faces of a part (rounded as threads.py does), noted under its shapes; None: not known."""
    ds = [digest(s) for s in shapes]
    if None in ds or not on():
        return None
    key = ("radii", *ds)
    rec = notes().get(key)
    if rec is None:
        from .threads import _cyl
        rec = tuple(sorted({round(c.Radius(), 4) for s in shapes for f in s.Faces() for _, c in [_cyl(f)] if c is not None}))
        notes().put(key, rec)
    return rec


def install(wrap):
    """Put it into CadQuery, over what speed.py has put there. `wrap`: speed._wrap."""
    global cq, downcast
    import cadquery as cq
    from cadquery.occ_impl import shapes as S
    downcast = S.downcast
    if "__getattr__" in cq.Shape.__dict__:
        return
    for n in ("Vertex", "Edge", "Wire", "Face", "Shell", "Solid", "CompSolid", "Compound"):
        c = getattr(S, n, None)
        if c is not None and c.__init__ is cq.Shape.__init__ and "__getattr__" not in vars(c):
            CLASSES[n] = c
    cq.Shape.__getattr__ = _getattr
    for owner, names in ((S.Solid, "makeBox makeCylinder makeCone makeSphere makeTorus extrudeLinear revolve"),
                         (S.Wire, "makeCircle makePolygon assembleEdges"), (S.Face, "makeFromWires"),
                         (S.Edge, "makeThreePointArc makeLine makeCircle"), (S.Compound, "makeCompound")):
        for n in names.split():
            wrap(owner, n, lambda f, n=n: _made(f, n, True), "_cad4ai_later")
    for n in ("translate", "rotate", "mirror", "moved", "located", "transformShape"):
        wrap(cq.Shape, n, lambda f, n=n: _made(f, n, False), "_cad4ai_later")
    wrap(cq.Shape, "Solids", lambda f: _subs(f, "Solids"), "_cad4ai_later")
    for c in (cq.Shape, S.Compound):
        wrap(c, "__iter__", lambda f: _subs(f, "iter", True), "_cad4ai_later")
    for n in ("Volume", "Area", "isValid"):
        wrap(cq.Shape, n, lambda f, n=n: _fact(f, n), "_cad4ai_later")
    wrap(cq.Shape, "Center", lambda f: _fact(f, "Center", True), "_cad4ai_later")
    wrap(cq.Shape, "ShapeType", _shape_type, "_cad4ai_later")
