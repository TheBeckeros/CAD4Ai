"""A model script that was built before runs in a warm process: `python model.py` hands itself over at `import cadtools`.

A fresh Python pays 2..4 s for CadQuery and reads every remembered operation from the disk. buildd.py (one process per user,
started in the background, gone after a while without work) has both in memory. House of 3646 parts, a window made wider:
15 s in a fresh process, 6 s here; a small model 3 s -> 0.4 s. What the script prints, its arguments, folder, environment
and exit code are the same.

After a pause no such process is there: the script starts one and waits for it (2.5 s, as long as importing CadQuery itself, and the
build is faster there); the prompt hook usually has it ready before.

The script runs here, as always, when anything speaks for it: its first build or one that took long (the live view shows
the parts as they are made only from the script's own process), CadQuery imported before cadtools, worker processes, a debugger,
another Python, a busy warm process. If the warm process dies on the way, the script starts again here. CAD4AI_WARM=0 turns it off."""
import atexit
import hashlib
import json
import os
import re
import socket
import sys
import time

VIEWER = None
MAX_S = 40          # a build that took longer last time runs in its own process, watched by the live view
READY_S = 8         # a warm process is ready 2.5 s after its start; one that takes longer than this is not waited for
OWN = re.compile(r"multiprocessing|ProcessPool|concurrent\.futures|\binput\s*\(|sys\.stdin|matplotlib|tkinter|CAD4AI_WARM|\bfork\b|os\._exit")
PY = sys.executable


def _home():
    return os.environ.get("CAD4AI_HOME") or os.path.join(os.path.expanduser("~"), ".CAD4Ai")


def info_path():
    return os.path.join(_home(), "cache", "buildd.json")


def _run_file(script):
    k = hashlib.sha1(os.path.normcase(os.path.abspath(script)).encode()).hexdigest()[:16]
    return os.path.join(_home(), "cache", "hook", "builds", k + ".json")


def remember(script, seconds, quality=None):
    """How long the last good build took, and the mesh quality of its model (aside.py)."""
    p = _run_file(script)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"script": os.path.abspath(script), "s": round(seconds, 1), "q": quality}, f)
    except OSError:
        pass


def last_seconds(script):
    try:
        with open(_run_file(script), encoding="utf-8") as f:
            return float(json.load(f)["s"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def last_quality(script):
    try:
        with open(_run_file(script), encoding="utf-8") as f:
            return json.load(f).get("q")
    except (OSError, ValueError, AttributeError):
        return None


def viewer_dir():
    """The plugin's viewer folder this package belongs to (the copy in ~/.CAD4Ai/lib names it in SOURCE)."""
    here = os.path.dirname(os.path.abspath(__file__))
    d = os.path.dirname(here)
    if not os.path.isfile(os.path.join(d, "buildd.py")):
        try:
            with open(os.path.join(d, "SOURCE"), encoding="utf-8") as f:
                d = os.path.dirname(f.read().strip())
        except OSError:
            return None
    return d if os.path.isfile(os.path.join(d, "buildd.py")) else None


def stamp(viewer):
    """Newest change of the code a build uses."""
    newest = 0
    for root, dirs, files in os.walk(os.path.join(viewer, "cadtools")):
        dirs[:] = [d for d in dirs if not d.startswith((".", "__"))]
        for f in files:
            if f.endswith(".py"):
                try:
                    newest = max(newest, os.stat(os.path.join(root, f)).st_mtime_ns)
                except OSError:
                    pass
    for f in ("runner.py", "buildd.py"):
        try:
            newest = max(newest, os.stat(os.path.join(viewer, f)).st_mtime_ns)
        except OSError:
            pass
    return newest


def _info(viewer):
    try:
        with open(info_path(), encoding="utf-8") as f:
            i = json.load(f)
        return i if i["python"] == PY and _alive(int(i["pid"])) and i["code"] == stamp(viewer) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _alive(pid):
    """Does the process run? The file of one that was killed, or ended with the PC, names it for ever."""
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            pass
        return True
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x00100000, False, pid)      # SYNCHRONIZE
    if not h:
        return ctypes.get_last_error() == 5        # it is there, only not ours to open
    ended = k.WaitForSingleObject(ctypes.c_void_p(h), 0) == 0
    k.CloseHandle(ctypes.c_void_p(h))
    return not ended


def prepare(cwd, viewer=None, days=14):
    """Start the process when a script in `cwd` was built lately and fast enough for it (the prompt hook: Claude thinks longer than the start takes)."""
    d, here = os.path.dirname(_run_file("x")), os.path.normcase(os.path.abspath(cwd)) + os.sep
    try:
        files = [e.path for e in os.scandir(d) if e.stat().st_mtime > time.time() - days * 86400]
    except OSError:
        return False
    for p in files:
        try:
            with open(p, encoding="utf-8") as f:
                b = json.load(f)
            if b["s"] <= MAX_S and os.path.normcase(b["script"]).startswith(here) and os.path.isfile(b["script"]):
                return start(viewer)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return False


def start(viewer=None):
    """Start the warm process in the background when none runs. Only for the person's own home (tests have theirs) unless asked."""
    if os.environ.get("CAD4AI_WARM", "1") == "0" or (os.environ.get("CAD4AI_HOME") and os.environ.get("CAD4AI_WARM") != "1"):
        return False
    viewer = viewer or viewer_dir()
    if not viewer or _info(viewer):
        return False
    if _coming():
        return True
    import subprocess
    kw = {"creationflags": 0x08000000 | 0x00000200 | 0x00000008} if os.name == "nt" else {"start_new_session": True}
    try:
        subprocess.Popen([PY, "-B", os.path.join(viewer, "buildd.py")], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True, cwd=viewer, **kw)
    except OSError:
        return False
    try:
        os.makedirs(os.path.dirname(starting()), exist_ok=True)
        with open(starting(), "w", encoding="utf-8") as f:
            f.write(str(time.time()))
    except OSError:
        pass
    return True


def starting():
    return info_path() + ".starting"


def _coming():
    """Seconds the process that was started a moment ago may still take, 0 when none is on its way."""
    try:
        with open(starting(), encoding="utf-8") as f:
            return max(0.0, min(READY_S, float(f.read()) + READY_S - time.time()))
    except (OSError, ValueError):
        return 0


def _wait(viewer):
    """The warm process that is on its way, or None when it does not come in time."""
    while _coming():
        time.sleep(0.03)
        if os.path.isfile(info_path()) and (i := _info(viewer)):
            return i
    return None


def _main_script():
    """The model script when cadtools is being imported from its top level, else None."""
    m = sys.modules.get("__main__")
    f = getattr(m, "__file__", None)
    if not f or not f.lower().endswith(".py") or getattr(m, "__spec__", None) is not None or sys.flags.interactive:
        return None
    fr = sys._getframe()
    while fr is not None:   # the first frame that is neither this package nor the import system
        n = fr.f_code.co_filename
        if not n.startswith("<frozen") and os.path.dirname(os.path.abspath(n)) != os.path.dirname(os.path.abspath(__file__)):
            break
        fr = fr.f_back
    if fr is None or fr.f_globals is not vars(m) or fr.f_code.co_name != "<module>":
        return None
    return os.path.abspath(f)


def hand_over():
    """Run the calling script in the warm process and end here with its exit code; returns when it has to run here."""
    if os.environ.get("CAD4AI_WARM") == "0" or "cadquery" in sys.modules or sys.gettrace() or sys.getprofile() \
            or any(os.environ.get(k) for k in ("CAD4AI_OUT", "CAD4AI_STEP", "CAD4AI_NOCACHE")):
        return
    script = _main_script()
    if not script:
        return
    viewer = viewer_dir()
    if not viewer or os.path.normcase(script).startswith(os.path.normcase(viewer) + os.sep):
        return
    try:
        with open(script, encoding="utf-8") as f:
            src = f.read()
    except (OSError, ValueError):
        return
    if "cadquery" not in src or OWN.search(src):
        return
    t0, secs = time.time(), last_seconds(script)
    code = None
    if secs is not None and secs <= MAX_S:
        i = _info(viewer) or (start(viewer) and _wait(viewer))   # none there: it is ready before this one had CadQuery itself
        if i:
            code = _send(i, script)
    if code is not None:
        for s in (sys.stdout, sys.stderr):
            try:
                s.flush()
            except (OSError, ValueError):
                pass
        os._exit(code)

    def done():   # built here: next time it is known how long it takes, and the warm process is there
        if getattr(sys, "last_type", None) is None and "cadquery" in sys.modules:
            if secs is not None and secs <= MAX_S:
                start(viewer)   # the warm process did not come or was busy. What it took here says nothing about it: on a loaded
                return          # PC a house took 50 s so, noted that, and was kept out of the warm process (7 s) the next time too
            remember(script, time.time() - t0)
            if time.time() - t0 <= MAX_S:
                start(viewer)
    atexit.register(done)


def _send(info, script):
    """The exit code, or None when the script has to run here."""
    try:
        c = socket.create_connection(("127.0.0.1", info["port"]), timeout=1)
    except OSError:
        return None
    said = False
    try:
        with c:
            c.settimeout(3)
            f = c.makefile("rw", encoding="utf-8", newline="\n")
            from . import timeline
            f.write(json.dumps({"key": info["key"], "script": script, "argv": sys.argv[1:], "cwd": os.getcwd(),
                                "env": {**os.environ, "CAD4AI_TL": timeline.ticket()}}) + "\n")
            f.flush()
            if not json.loads(f.readline() or "{}").get("ok"):
                return None
            said = True
            c.settimeout(None)
            for line in f:
                d = json.loads(line)
                if "end" in d:
                    return int(d["end"])
                s = sys.stdout if "o" in d else sys.stderr
                s.write(d.get("o") or d.get("e") or "")
                s.flush()
    except (OSError, ValueError, KeyError):
        pass
    if said:
        print("[CAD4Ai] the warm build process ended on the way: the script runs again in its own", file=sys.stderr)
    return None
