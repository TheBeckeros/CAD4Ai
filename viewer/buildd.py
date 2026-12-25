"""Warm build process: model scripts run here when `python model.py` hands itself over (cadtools/warm.py, the reasons are there).

One script at a time, in the main thread, by runner.run (its own modules are imported fresh on each run). Protocol on a local
socket: one JSON line {key, script, argv, cwd, env}; answers {"ok": true} or {"busy": true}, then {"o": text} / {"e": text} as the script
prints, {"end": exit code}. The key is in <home>/cache/buildd.json, readable by the user only like the rest of the home folder. A
caller that goes away (Ctrl+C, a timeout) ends the process and with it the build, as it would end a script of its own.
It leaves after IDLE seconds without work, when its code changed, and with much memory in use (another takes its place)."""
import contextlib
import json
import os
import queue
import secrets
import socket
import sys
import threading
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
IDLE = 45 * 60
MAX_MB = 2500


def memory_mb():
    if os.name != "nt":
        with contextlib.suppress(OSError, ValueError, IndexError):
            with open("/proc/self/statm") as f:
                return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e6
        return 0
    import ctypes
    from ctypes import wintypes as w

    class Counters(ctypes.Structure):
        _fields_ = [("cb", w.DWORD), ("faults", w.DWORD)] + [(n, ctypes.c_size_t) for n in (
            "peak", "now", "a", "b", "c", "d", "pagefile", "peak_pagefile")]
    k, c = ctypes.windll.kernel32, Counters()
    k.GetCurrentProcess.restype = w.HANDLE
    k.K32GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(Counters), w.DWORD]
    return c.now / 1e6 if k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), ctypes.sizeof(c)) else 0


class Tee:
    """What the script prints goes to the caller line by line as it comes."""
    encoding = "utf-8"
    errors = "replace"

    def __init__(self, send, kind):
        self.send, self.kind = send, kind

    def write(self, s):
        if s:
            self.send({self.kind: str(s)})
        return len(s)

    def flush(self):
        pass

    def isatty(self):
        return False

    def reconfigure(self, **_):
        pass


def main():
    import runner   # imports CadQuery
    from cadtools import aside, collide, expect, live, native, speed, warm  # noqa: F401 - what a build uses, imported before the first one
    speed.KEEP_MB = 400
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(8)
    key, code, jobs, busy = secrets.token_hex(16), warm.stamp(HERE), queue.Queue(), threading.Event()
    p = warm.info_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + f".{os.getpid()}.tmp", "w", encoding="utf-8") as f:
        json.dump({"port": srv.getsockname()[1], "pid": os.getpid(), "code": code, "python": sys.executable, "key": key}, f)
    os.replace(p + f".{os.getpid()}.tmp", p)
    with contextlib.suppress(OSError):
        os.remove(warm.starting())     # here: nobody waits for one on its way any more
    aside.start()     # the first build does not wait for them

    def listen():
        while True:
            c, _ = srv.accept()
            try:
                c.settimeout(3)
                f = c.makefile("rw", encoding="utf-8", newline="\n")
                req = json.loads(f.readline())
                ok = secrets.compare_digest(str(req.get("key")), key) and not busy.is_set()
                if ok:
                    busy.set()
                f.write(json.dumps({"ok": True} if ok else {"busy": True}) + "\n")
                f.flush()
                if ok:
                    c.settimeout(None)
                    jobs.put((c, f, req))
                else:
                    c.close()
            except (OSError, ValueError, TypeError):
                with contextlib.suppress(OSError):
                    c.close()
    threading.Thread(target=listen, daemon=True).start()
    last = time.time()
    while time.time() - last < IDLE:
        try:
            c, f, req = jobs.get(timeout=5)
        except queue.Empty:
            try:
                with open(p, encoding="utf-8") as fh:
                    if json.load(fh).get("pid") != os.getpid():
                        return   # another one took over
            except (OSError, ValueError):
                return
            if warm.stamp(HERE) != code:
                break
            continue
        build(runner, warm, c, f, req)
        runner.forget()   # the caller has its answer already
        last = time.time()
        busy.clear()
        if memory_mb() > MAX_MB:
            with contextlib.suppress(OSError):
                os.remove(p)
            warm.start(HERE)
            return
    with contextlib.suppress(OSError):
        os.remove(p)


def build(runner, warm, c, f, req):
    from cadtools import aside
    done, lock = threading.Event(), threading.Lock()

    def send(d):
        with lock:
            f.write(json.dumps(d) + "\n")
            f.flush()

    def watch():   # the caller sends nothing more: the end of its stream means that it is gone
        with contextlib.suppress(OSError):
            while c.recv(1024):
                pass
        if not done.is_set():
            with contextlib.suppress(OSError):
                os.remove(warm.info_path())
            os._exit(3)
    threading.Thread(target=watch, daemon=True).start()
    env, cwd, t = dict(os.environ), os.getcwd(), time.time()
    try:
        os.environ.clear()
        os.environ.update(req["env"])
        r = runner.run(req["script"], out=Tee(send, "o"), err=Tee(send, "e"), argv=req.get("argv") or [], cwd=req.get("cwd"))
        if r["ok"]:
            warm.remember(req["script"], time.time() - t, aside.last_quality(req["script"]))
        done.set()
        send({"end": r["code"]})
    except (OSError, ValueError):
        done.set()
    finally:
        os.environ.clear()
        os.environ.update(env)
        os.chdir(cwd)
        with contextlib.suppress(OSError):
            c.close()


if __name__ == "__main__":
    main()
