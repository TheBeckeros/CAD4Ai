"""New shapes of a build are measured, meshed and written out beside it, in helper processes of the warm process (buildd.py).

A window of the house made wider gives 47 new shapes; measuring them (volume, area, box), meshing them and writing their text took 1.7 s of
the save, one after another. Threads do not help: the kernel's calls keep Python's lock (8 threads: the same time as one). So a helper gets
the bytes of a shape the moment the script adds the part, while the script goes on, and the save collects what came of it. All of it is what
the building process would make (compared over the 3554 shapes of the house, 2026-12-25). Only a text may differ, when a shape read back
lists its faces in another order: the helper sees that and leaves it to the builder (work()).

Everything has a way without it: no helper there (a script in its own process), none ready yet, one that died or takes too long: the
save does the work itself. Off: CAD4AI_ASIDE=0."""
import os
import pickle
import queue
import struct
import subprocess
import sys
import threading

from . import timeline

HELPERS = 2         # three were no faster; 230 MB each
SMALL = 0           # [bytes] a shape with less is done by the builder itself (all of a window to helpers: 0.1 s less than from 20 kB on)
WAIT = 20           # [s] a result that takes longer is not waited for
_POOL = None
_Q = {}             # script -> mesh quality of its last save: what the parts will most likely be meshed with
STATS = {"sent": 0, "used": 0}


class _Job:
    __slots__ = ("data", "quality", "done", "result")

    def __init__(self, data, quality):
        self.data, self.quality, self.done, self.result = data, quality, threading.Event(), None


class Pool:
    def __init__(self, n):
        self.jobs, self.todo, self.ready, self.procs = {}, queue.Queue(), 0, []
        for _ in range(n):
            threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        """One helper: gives it a job, waits for the answer."""
        code = "import sys; sys.path.insert(0, sys.argv[1]); from cadtools.aside import helper; helper()"
        try:
            p = subprocess.Popen([sys.executable, "-B", "-c", code, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 env={**os.environ, "OPENBLAS_NUM_THREADS": "1"},    # numpy reserves 400 MB for its threads
                                 creationflags=0x08000000 if os.name == "nt" else 0)
            self.procs.append(p)
            if _read(p.stdout) != b"ready":
                return
        except (OSError, EOFError):
            return
        self.ready += 1
        job = None
        try:
            while True:
                job = self.todo.get()
                _write(p.stdin, pickle.dumps((job.data, job.quality)))
                job.data = None
                job.result = pickle.loads(_read(p.stdout))
                job.done.set()
        except (OSError, EOFError, ValueError, pickle.UnpicklingError):
            self.ready -= 1       # it died: the builder does this one itself, the others do the rest
            job.done.set()
            if not self.ready:
                self.forget()

    def forget(self):
        """The build is over: what nobody has asked for goes."""
        jobs, self.jobs = self.jobs, {}
        while True:
            try:
                self.todo.get_nowait()
            except queue.Empty:
                break
        for j in jobs.values():
            j.done.set()


def _write(f, data):
    f.write(struct.pack("<Q", len(data)) + data)
    f.flush()


def _read(f):
    head = f.read(8)
    if len(head) < 8:
        raise EOFError
    n = struct.unpack("<Q", head)[0]
    data = f.read(n)
    if len(data) < n:
        raise EOFError
    return data


# ---------------------------------------------------------------- the builder's side

def start(n=HELPERS):
    """Called by the warm process; the helpers end with it (their input closes)."""
    global _POOL
    if _POOL is None and n > 0 and os.environ.get("CAD4AI_ASIDE") != "0":
        _POOL = Pool(n)
        _watch()
    return _POOL


def on():
    return _POOL is not None and _POOL.ready > 0 and os.environ.get("CAD4AI_ASIDE") != "0" and not os.environ.get("CAD4AI_OUT")


def _script():
    return os.path.normcase(os.path.abspath(getattr(sys.modules.get("__main__"), "__file__", None) or ""))


def _watch():
    """A part whose shapes this run has computed goes to a helper as the script adds it."""
    import cadquery as cq
    real = cq.Assembly.add

    def add(self, arg, *a, **k):
        out = real(self, arg, *a, **k)
        if on() and not isinstance(arg, cq.Assembly):
            try:
                offer([s for s in (arg.vals() if isinstance(arg, cq.Workplane) else [arg]) if isinstance(s, cq.Shape)])
            except Exception:  # noqa: BLE001 - only a head start
                pass
        return out
    for n in ("__name__", "__qualname__", "__doc__", "_cad4ai_origin", "_live"):
        if hasattr(real, n):
            setattr(add, n, getattr(real, n))
    cq.Assembly.add = add


def offer(shapes):
    from . import later, speed
    if not shapes or any(later.waits(s) is not None for s in shapes):
        return      # known from an earlier build: most likely in the model already
    memo = speed.text_memo(shapes)
    if memo.key is None or memo.key in _POOL.jobs or memo.get():
        return
    send(memo.key, _bytes([s.wrapped for s in shapes]), last_quality(_script()))


def rest(parts, known):
    """The save begins: what is new in the model and no helper has yet. (A window made as wide as it was before: its geometry is
    remembered, so offer() passed it over, but the measures and meshes went with the model that had them.) `known`: {h: entry}."""
    if not on():
        return
    from . import speed
    try:
        q, seen = last_quality(_script()), set()
        for p in parts:
            if p is None or p.memo.key is None or p.memo.key in seen or p.memo.key in _POOL.jobs:
                continue
            seen.add(p.memo.key)
            h = p.memo.get()
            if not h or h[:16] not in known:
                send(p.memo.key, speed._bytes(p.comp), q)
    except Exception:  # noqa: BLE001 - only a head start
        pass


def _bytes(shapes):
    """The bytes of the compound the save makes of them (made here past CadQuery, so nothing is noted under its name)."""
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    from . import speed
    c, b = TopoDS_Compound(), BRep_Builder()
    b.MakeCompound(c)
    for s in shapes:
        b.Add(c, s)
    return speed._bytes(c)


def send(key, data, quality):
    pool = _POOL
    if len(data) < SMALL or key in pool.jobs:
        return
    job = pool.jobs[key] = _Job(data, quality)
    pool.todo.put(job)
    STATS["sent"] += 1


def _result(part):
    pool, key = _POOL, getattr(getattr(part, "memo", None), "key", None)
    job = pool.jobs.get(key) if pool is not None and key is not None and on() else None
    if job is None or not job.done.wait(WAIT):
        return None
    return job.result


def entry(part):
    """{"solids", "faces", "vol", ...} of a part (core.PartBrep) as native._shape_entry gives it, or None: do it yourself."""
    r = _result(part)
    if r is None:
        return None
    STATS["used"] += 1
    timeline.helped()
    return dict(r[0])


def mesh(part, quality):
    """Its mesh in the given quality, or None."""
    r = _result(part)
    return r[2] if r is not None and r[1] == quality else None


def text(part):
    """Its BREP text (core.brep_text), or None."""
    r = _result(part)
    return r[3] if r is not None else None


def quality(q):
    """The save tells the quality it needed; the next build of the script meshes with that one ahead."""
    if _POOL is not None:
        _Q[_script()] = q


def last_quality(script):
    """Of the last save of the script; after a new start of this process the one warm.py noted."""
    k = os.path.normcase(os.path.abspath(script))
    if k not in _Q:
        from . import warm
        _Q[k] = warm.last_quality(k)
    return _Q[k]


def forget():
    if _POOL is not None:
        _POOL.forget()


# ---------------------------------------------------------------- the helper's side

def helper():
    out, sys.stdout = sys.stdout.buffer, sys.stderr      # nothing else may get between the answers
    from OCP.BinTools import BinTools   # noqa: F401 - the kernel alone, without CadQuery: 1 s to be ready
    from . import native   # noqa: F401
    import OCP.BRepBndLib, OCP.BRepGProp, OCP.BRepLib, OCP.BRepMesh  # noqa: E401, F401
    import numpy  # noqa: F401
    _write(out, b"ready")
    while True:
        try:
            data, q = pickle.loads(_read(sys.stdin.buffer))
        except EOFError:
            return
        try:
            res = work(data, q)
        except Exception:  # noqa: BLE001 - the builder does it itself and says what is wrong
            res = None
        _write(out, pickle.dumps(res))


def _shape(data):
    import io
    from OCP.BinTools import BinTools
    from OCP.TopoDS import TopoDS_Shape
    s = TopoDS_Shape()
    BinTools.Read_s(s, io.BytesIO(data))
    if s.IsNull():
        raise ValueError("no shape")
    return s


def work(data, q):
    """(entry, quality, mesh, text). The text only when the shape read here writes the very bytes it came from: then its faces are in the
    order the builder has them. True for 3606 of 3681 shapes of two models, and their text was the builder's each time."""
    from . import core, native, speed
    s = _shape(data)
    core._LOCAL.clear()
    text = core.brep_text(s) if speed._bytes(s) == data else None
    e = native._shape_entry(s, native._face_map(s))
    # on one core: the cuts of the script beside it need the others
    return e, q, None if q is None else native._local_mesh_blob(_shape(data), 2 ** (q / 4) / 1000, False), text
