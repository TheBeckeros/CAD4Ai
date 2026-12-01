"""One way to write a file atomically and one lock for read-modify-write of a shared thing (a model folder, the
self-enhance log, a version history). Before this, ~34 places wrote `tmp` + `os.replace` by hand and only the cache
had a lock, so two writers (hook, viewer, script) could interleave a save and a cleanup.

    atomic_write(path, data)              # str -> text (UTF-8), bytes -> binary; tmp file + replace
    with locked(path): ...                # one writer at a time for `path`, across processes and threads; reentrant

The lock file lives under ~/.CAD4Ai/locks (not beside the model), is taken over after `stale` seconds (a crashed
process's), and a writer that waits more than ~15 min goes on unlocked rather than hang a save for ever."""
import contextlib
import hashlib
import os
import threading
import time

from . import core

LOCKS = os.path.join(core.APP_HOME, "locks")
_TLOCKS = {}          # lock file -> [RLock, depth]
_GUARD = threading.Lock()


def patient(fn, *a, tries=50):
    """fn(*a), waiting out a Windows sharing violation while another process has the file open."""
    for k in range(tries):
        try:
            return fn(*a)
        except PermissionError:
            if k == tries - 1:
                raise
            time.sleep(0.1)


def atomic_write(path, data, encoding="utf-8"):
    """Write `data` (str or bytes) to `path` so that a reader sees the old or the new file, never half of it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        if isinstance(data, str):
            with open(tmp, "w", encoding=encoding, newline="") as f:
                f.write(data)
        else:
            with open(tmp, "wb") as f:
                f.write(data)
        patient(os.replace, tmp, path)
    finally:
        with contextlib.suppress(OSError):
            if os.path.exists(tmp):
                os.remove(tmp)


def atomic_copy(src, dst):
    """Copy the file `src` to `dst` so that a reader sees the old or the whole new file."""
    import shutil
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    tmp = f"{dst}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        shutil.copyfile(src, tmp)
        patient(os.replace, tmp, dst)
    finally:
        with contextlib.suppress(OSError):
            if os.path.exists(tmp):
                os.remove(tmp)


def lock_file(path):
    key = hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode()).hexdigest()[:20]
    return os.path.join(LOCKS, key + ".lock")


@contextlib.contextmanager
def locked(path, stale=600):
    """Exclusive access to `path` (any file or folder) for read-modify-write. Reentrant in this process; other
    processes and other threads wait. Yields True when the lock is held, False when the wait gave up."""
    lf = lock_file(path)
    with _GUARD:
        ent = _TLOCKS.setdefault(lf, [threading.RLock(), 0])
    ent[0].acquire()
    try:
        ent[1] += 1
        fd = None
        held = False
        if ent[1] == 1:
            try:
                os.makedirs(LOCKS, exist_ok=True)
                fd, _ = core.lock(lf, lambda: None, stale=stale)
                held = fd is not None
            except OSError:
                fd = None  # a read-only home: no cross-process lock, the thread lock still holds
        try:
            yield held or ent[1] > 1
        finally:
            if ent[1] == 1:
                core.unlock(fd, lf)
    finally:
        ent[1] -= 1
        ent[0].release()


def locking(path_of):
    """Decorator: run the function under locked(path_of(*args, **kwargs))."""
    def deco(fn):
        import functools

        @functools.wraps(fn)
        def inner(*a, **k):
            with locked(path_of(*a, **k)):
                return fn(*a, **k)
        return inner
    return deco
