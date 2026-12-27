"""Worker processes for kernel work that can hang, crash or eat the memory of the PC (the pairs of the collision check).

A pool of the standard library dies as a whole when one worker crashes, waits for ever for a boolean that never ends, and lets
15 workers fill the memory: a building with a terrain grew to 34 GB and one pair ended the check of 731 parts. Here one job
costs at most itself: a job over its time, a crashed worker or one that takes the last memory gives {"error": ..., "gave_up": True}
for that job, a new worker takes over and all the others are measured as usual."""
import os
import sys
import time
from collections import deque

SECONDS = 90.0          # one job; CAD4AI_PAIR_SECONDS changes it
GB = 1 << 30


def seconds():
    try:
        return max(0.1, float(os.environ.get("CAD4AI_PAIR_SECONDS") or SECONDS))
    except ValueError:
        return SECONDS


def memory():
    """(free, total) physical memory in bytes, or None when the system does not say."""
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                    (n, ctypes.c_ulonglong) for n in ("total", "free", "page_total", "page_free", "v_total", "v_free", "ext")]
            s = Status()
            s.length = ctypes.sizeof(s)
            return (s.free, s.total) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else None
        with open("/proc/meminfo", encoding="ascii") as f:
            kb = {ln.split(":")[0]: int(ln.split()[1]) for ln in f}
        return kb["MemAvailable"] * 1024, kb["MemTotal"] * 1024
    except (OSError, KeyError, ValueError, AttributeError, IndexError):
        return None


def used(pid):
    """Memory a process holds [bytes], 0 when unknown."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                    (n, ctypes.c_size_t) for n in ("peak", "now", "a", "b", "c", "d", "page", "page_peak")]
            k = ctypes.windll.kernel32
            k.OpenProcess.restype = wintypes.HANDLE
            h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return 0
            try:
                c = Counters()
                c.cb = ctypes.sizeof(c)
                k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
                return c.now if k.K32GetProcessMemoryInfo(h, ctypes.byref(c), c.cb) else 0
            finally:
                k.CloseHandle.argtypes = [wintypes.HANDLE]
                k.CloseHandle(h)
        with open(f"/proc/{pid}/statm", encoding="ascii") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, AttributeError, IndexError):
        return 0


class Kept:
    """Answers about single parts, kept over exports: a part that did not change is not worked out again. One JSON file per answer, named by what
    it depends on; the oldest go when there are many."""

    def __init__(self, kind, version, limit=4000):
        from . import core
        self.dir, self.version, self.limit, self.made = os.path.join(core.CACHE, "parts_" + kind), str(version), limit, 0

    def _file(self, key):
        import hashlib
        return os.path.join(self.dir, hashlib.sha1(f"{self.version}|{key}".encode()).hexdigest()[:24] + ".json")

    def get(self, key):
        import json
        try:
            with open(self._file(key), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def put(self, key, value):
        import json
        from . import fsutil
        os.makedirs(self.dir, exist_ok=True)
        if not self.made:
            old = [f.path for f in os.scandir(self.dir) if f.name.endswith(".json")]
            if len(old) > self.limit:
                for f in sorted(old, key=lambda f: os.path.getmtime(f) if os.path.exists(f) else 0)[:len(old) // 4]:
                    try:
                        os.remove(f)
                    except OSError:
                        pass
        self.made += 1
        fsutil.atomic_write(self._file(key), json.dumps(value))


def attempt(fn, job):
    """fn(job), or {"error": ...}: one failing job says so and does not end the others."""
    try:
        return fn(job)
    except Exception as e:  # noqa: BLE001 - the kernel raises its own types (StdFail_NotDone, Standard_*)
        return {"error": f"{type(e).__name__}: {e}".strip(": ")[:160]}


def _serve(conn, init, initargs, fn):
    init(*initargs)
    conn.send(None)                                # ready: the clock of the first job starts here
    while True:
        try:
            jobs = conn.recv()
        except (EOFError, OSError):
            return
        for j in jobs:
            conn.send((attempt(fn, j),))


class _Worker:
    def __init__(self, ctx, init, initargs, fn):
        self.conn, child = ctx.Pipe()
        self.p = ctx.Process(target=_serve, args=(child, init, initargs, fn), daemon=True)
        self.p.start()
        child.close()                              # so that a dead worker reads as the end of the pipe
        self.jobs, self.since, self.ready, self.done = deque(), 0.0, False, 0

    def give(self, chunk):
        self.jobs, self.since = deque(chunk), time.monotonic()
        try:
            self.conn.send([j for _, j in chunk])
        except OSError:
            pass                                   # it died meanwhile: its pipe tells the loop

    def stop(self):
        self.p.kill()
        self.p.join(5)
        self.conn.close()


def run(fn, chunks, n, init, initargs=(), limit=None, reserve=None):
    """[fn(job) for every job of every chunk], in order, by n worker processes. A job that takes longer than `limit` s, crashes
    its worker or leaves less than `reserve` bytes of memory free gives {"error": .., "gave_up": True}."""
    import multiprocessing as mp
    from multiprocessing.connection import wait
    ctx = mp.get_context("spawn")
    limit = limit or seconds()
    m = memory()
    if reserve is None:
        reserve = min(4 * GB, 0.1 * m[1]) if m else 0
    if m:                                          # a worker with the kernel and the parts of a few pairs: about half a GB
        n = max(1, min(n, int((m[0] - reserve) // (GB // 2))))
    n = min(n, 60)                                 # Windows waits for 63 pipes at most
    out, todo, k = [], deque(), 0
    for c in chunks:
        todo.append([(k + i, j) for i, j in enumerate(c)])
        k += len(c)
    out = [None] * k
    workers, stillborn, looked = [], 0, 0.0

    def give_up(w, why):
        """The job the worker is at gets no answer; the rest of its chunk goes back."""
        workers.remove(w)
        w.stop()
        if w.jobs:
            i, _ = w.jobs.popleft()
            out[i] = {"error": why, "gave_up": True}
        if w.jobs:
            todo.appendleft(list(w.jobs))

    try:
        while todo or any(w.jobs for w in workers):
            idle = sum(1 for w in workers if not w.jobs)
            while len(workers) < n and len(todo) > idle:
                workers.append(_Worker(ctx, init, initargs, fn))
                idle += 1
            for w in workers:
                if w.ready and not w.jobs and todo:
                    w.give(todo.popleft())
            for conn in wait([w.conn for w in workers], timeout=0.25):
                w = next(x for x in workers if x.conn is conn)
                try:
                    got = conn.recv()
                    while True:
                        if got is None:
                            w.ready = True
                        else:
                            i, _ = w.jobs.popleft()
                            out[i], w.since, w.done = got[0], time.monotonic(), w.done + 1
                        if not conn.poll():
                            break
                        got = conn.recv()
                except (EOFError, OSError):
                    if not w.ready:                # it did not even start: not the fault of a job
                        stillborn += 1
                        if stillborn > 2:
                            raise RuntimeError("the worker processes do not start") from None
                    give_up(w, "the geometry kernel crashed on this pair")
            now = time.monotonic()
            for w in [w for w in workers if w.jobs and now - w.since > limit]:
                give_up(w, f"no result within {limit:g} s")
            if now - looked > 0.5 and reserve:
                looked = now
                m = memory()
                w = max((w for w in workers if w.jobs), key=lambda w: used(w.p.pid), default=None) if m and m[0] < reserve else None
                if w and used(w.p.pid) > GB:       # smaller workers are not what fills the PC
                    n = max(1, len(workers) - 1)   # and one fewer from now on
                    if w.done:                     # maybe the jobs before left it that big: this one again, in a new worker
                        workers.remove(w)
                        w.stop()
                        todo.appendleft(list(w.jobs))
                    else:
                        give_up(w, "needs more memory than is free")
    finally:
        for w in list(workers):
            w.stop()
    return out
