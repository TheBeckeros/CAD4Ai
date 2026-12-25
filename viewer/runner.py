"""Warm script runner for the Parameters tab.

The viewer server keeps one of these processes alive: CadQuery (and OCP) are imported once, so a
parameter change only runs the model script itself instead of paying the 2-10 s import every time.

Protocol: one JSON request per stdin line {"script": "<abs path>"} (optionally "preview": {values, out}: run
the source with those parameter values and stage outputs in `out`, reply has files {target: preview}); the reply is one line on stdout
starting with RESULT followed by JSON {ok, code, stdout, stderr, ms}. Anything else the script or
OpenCascade writes straight to the file descriptor arrives as other lines and is ignored by the server.
"""
import builtins
import contextlib
import gc
import importlib
import io
import json
import os
import runpy
import sys
import tempfile

sys.dont_write_bytecode = True  # no __pycache__ inside the app folder
import time
import traceback
from types import ModuleType

RESULT = "\x1eCAD4AI-RESULT "

try:  # warm up: the expensive part of every run
    import cadquery  # noqa: F401
except Exception:  # noqa: BLE001 - a script without CadQuery still runs
    pass

_out = sys.stdout
LAST_MODULES = []   # files of the script's own modules imported by the last run


def _below(p, folder):
    return os.path.normcase(p).startswith(os.path.normcase(folder) + os.sep)


# Python itself, installed packages, the plugin and ~/.CAD4Ai: never the script's own files, even when the script
# sits in a folder above them (a model in the home folder must not re-import CadQuery on every run)
_FOREIGN = [os.path.normcase(os.path.abspath(p)) for p in (sys.prefix, sys.base_prefix, os.path.dirname(os.path.abspath(__file__)),
                                                           os.path.join(os.path.expanduser("~"), ".CAD4Ai"),
                                                           os.environ.get("CAD4AI_HOME")) if p]


def _foreign(p):
    n = os.path.normcase(p)
    return "site-packages" in n or any(n == f or n.startswith(f + os.sep) for f in _FOREIGN)


def _exec_source(script, source):
    """Run revised source with the original script's identity."""
    main = sys.modules["__main__"]
    module = ModuleType("__main__")
    module.__file__ = script
    module.__package__ = ""
    sys.modules["__main__"] = module
    try:
        exec(compile(source, script, "exec"), module.__dict__)
    finally:
        sys.modules["__main__"] = main


def run(script, source=None, out=None, err=None, argv=None, cwd=None):
    """`out`, `err`: where the script prints (buildd.py sends it on); without them the end of it is in the result."""
    from cadtools import native, timeline
    from cadtools.insight import record

    record.reset()   # what an earlier script of this process added
    timeline.begin(script)
    folder, args, start = os.path.dirname(os.path.abspath(script)), argv or [], cwd
    out, err = out or io.StringIO(), err or io.StringIO()
    code, t0 = 0, time.time()
    cwd, argv = os.getcwd(), sys.argv
    path_before = list(sys.path)   # the whole import path comes back after the run: this process is shared by projects
    sys.path.insert(0, folder)
    os.chdir(start or folder)
    sys.argv = [script, *args]
    # CadQuery's patched export functions survive between runs. A pure CadQuery script must still write STEP.
    real_import, real_import_module = builtins.__import__, importlib.import_module
    previous_redirect = native._RUN_REDIRECT
    native._RUN_REDIRECT = False

    def track_import(load):
        def importing(name, *a, **k):
            result = load(name, *a, **k)
            if name == "cadtools" or name.startswith("cadtools."):
                native._RUN_REDIRECT = True
            return result
        return importing

    # Python looks for unused objects 300 times while a house is built: seldom instead, 2.55 -> 2.18 s. forget() cleans up after the run.
    often = gc.get_threshold()
    gc.set_threshold(100000, 20, 100)
    builtins.__import__ = track_import(real_import)
    importlib.import_module = track_import(real_import_module)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            if source is None:
                runpy.run_path(script, run_name="__main__")
            else:
                _exec_source(script, source)
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if e.code not in (None, 0) and not isinstance(e.code, int):
            err.write(str(e.code) + "\n")
    except BaseException:  # noqa: BLE001 - report every failure of the user's script
        traceback.print_exc(file=err)
        code = 1
    finally:
        gc.set_threshold(*often)
        builtins.__import__ = real_import
        importlib.import_module = real_import_module
        ex = sys.modules.get("cadtools.expect")  # design-intent checks of this run (see cadtools/expect.py)
        if ex is not None:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), contextlib.suppress(Exception):
                ex.flush()
        timeline.end()
        os.chdir(cwd)
        sys.argv = argv
        native._RUN_REDIRECT = previous_redirect
        # folders the script added to sys.path itself (sys.path.insert(0, "lib")) are its own: gone with the run, like
        # the modules imported from them, or the next project would import this one's helper of the same name
        roots = [folder] + [os.path.abspath(p) for p in sys.path if p not in path_before and not _foreign(os.path.abspath(p))]
        sys.path[:] = path_before
        # helper modules next to the script or in its subfolders (lib/) are imported fresh next time, so edits
        # to them count; their files are the script's own modules (a saved project needs them)
        mods = []
        for name, mod in list(sys.modules.items()):
            f = getattr(mod, "__file__", None)
            if f and any(_below(os.path.abspath(f), r) for r in roots) and not _foreign(os.path.abspath(f)):
                mods.append(os.path.abspath(f))
                del sys.modules[name]
        LAST_MODULES[:] = mods
    text = lambda s: s.getvalue()[-4000:] if isinstance(s, io.StringIO) else ""  # noqa: E731
    return {"ok": code == 0, "code": code, "stdout": text(out), "stderr": text(err),
            "ms": int((time.time() - t0) * 1000), "warm": True}


def forget():
    """The shapes of the last run go: a house left 150 MB behind each time."""
    from cadtools import aside, core, native, speed
    aside.forget()
    core.PART_BREP.clear()
    core._COMPOUNDS.clear()
    core._LOCAL.clear()
    native._FRESH.clear()
    speed.STORE.notes.end()
    gc.collect()


def run_preview(script, values, out):
    """Run the script with other values and redirect its in-process project outputs."""
    from cadtools import preview
    from cadtools.params import set_in_source

    script = os.path.abspath(script)
    LAST_MODULES.clear()
    try:
        with open(script, encoding="utf-8") as f:
            src = f.read()
        if values:
            src = set_in_source(src, values)
        with preview.redirect(os.path.dirname(script), out, script) as files:
            res = run(script, source=src)
        res["files"] = dict(files)
        return res
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "code": 1, "stdout": "", "stderr": f"preview: {e}", "ms": 0, "warm": True, "files": {}}


def run_trace(script, out, values=None):
    """Build once without touching the model's files (writes go to `out`) and list what the build read:
    files and the script's own modules, below its folder (`deps`) or elsewhere (`outside`). A saved project
    copies the deps, so it rebuilds the same on another PC."""
    from cadtools import preview, userlib
    folder = os.path.dirname(os.path.abspath(script))
    family_dirs = tuple(os.path.abspath(p) for p in userlib.directories(folder))
    with userlib.trace_usage() as families, preview.trace() as read:
        res = run_preview(script, values or {}, out)
    deps, outside = set(LAST_MODULES), set()
    for p in read:
        if not os.path.isfile(p) or os.path.basename(p).startswith(".cad4ai_") or "__pycache__" in p \
                or _foreign(p) or _below(p, os.path.abspath(out)) or any(_below(p, d) for d in family_dirs):
            continue
        if _below(p, folder):
            deps.add(p)
        elif not _below(p, tempfile.gettempdir()):  # temp files of libraries are no inputs
            outside.add(p)
    deps.discard(os.path.abspath(script))
    res.pop("files", None)
    res.update(deps=sorted(deps), outside=sorted(outside), families=sorted(families))
    return res


def handle(req):
    if req.get("trace"):
        return run_trace(req["script"], req["trace"]["out"], req["trace"].get("values"))
    pv = req.get("preview")
    return run_preview(req["script"], pv["values"], pv["out"]) if pv else run(req["script"])


def main():
    if sys.argv[1:2] == ["--once"]:  # one request in a fresh process (the warm runner failed)
        res = handle(json.loads(sys.argv[2]))
        _out.write(RESULT + json.dumps(res) + "\n")
        return
    _out.write(RESULT + json.dumps({"ready": True}) + "\n")
    _out.flush()
    try:
        from cadtools import speed
        speed.KEEP_MB = 400   # the remembered operations stay in memory between the runs
    except Exception:  # noqa: BLE001 - only speed
        pass
    for line in sys.stdin:
        try:
            req = json.loads(line)
            res = handle(req)
        except Exception as e:  # noqa: BLE001
            res = {"ok": False, "code": 1, "stdout": "", "stderr": f"runner: {e}", "ms": 0, "warm": True}
        _out.write(RESULT + json.dumps(res) + "\n")
        _out.flush()
        forget()


if __name__ == "__main__":
    main()
