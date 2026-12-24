"""Live view: while a model script runs, every part it adds to a cq.Assembly appears in the viewer, and before that
every geometry step the part is made of (live_steps.py; setting "live.steps": new | always | off).

The script needs nothing: Assembly.add and the operations are watched. The parts go into a temporary native model
(~/.CAD4Ai/live/<pid>/live.cad4ai) and state.json beside it; the server (active()) shows that folder instead of the
saved model of the same script until the script exports or ends. The saved model is never touched, so a run that
fails leaves it as it was.

Cost: at most one write per GAP seconds and never more than SHARE of the run, so a script that builds everything
first and adds it at the end pays almost nothing. Off: CAD4AI_LIVE=0, sandbox runs (CAD4AI_OUT), the plugin's own
tools, the warm runner.
"""
import atexit
import glob
import json
import math
import os
import shutil
import sys
import time

from . import fsutil, install, live_steps

GAP = 0.7       # [s] shortest time between two writes
SHARE = 0.08    # part of the run the live view may use (0.25 cost a 30 s rebuild 8 s)
WAIT = 60.0     # [s] a script that has a saved model (a rebuild) shows nothing live before this: the whole model stays on
                # screen instead of its first 80 parts, and most rebuilds are done by then
HEAVY = 3000   # [faces] a part with more is not computed for the live view
KEEP = 1800    # [s] a left-over folder of an ended run is removed after this long; an older state is not shown


def root():
    return os.path.join(install.APP_HOME, "live")


def octave(q):
    return 4 * math.ceil(q / 4)


def _alive(pid):
    """Is the process running? (os.kill(pid, 0) would END a process on Windows.)"""
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except OSError:
            return True
    import ctypes
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not h:
        return False
    try:
        return k.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT: still running
    finally:
        k.CloseHandle(h)


def _states():
    try:
        pids = os.listdir(root())
    except OSError:
        return
    for pid in pids:
        d = os.path.join(root(), pid)
        try:
            with open(os.path.join(d, "state.json"), encoding="utf-8") as f:
                yield d, json.load(f)
        except (OSError, ValueError):
            continue


def active(script, folder=None):
    """The newest running live view of `script`, or of a script in `folder` that has no saved model yet:
    {model, script, part, n, t, new} or None."""
    key, best = script and os.path.normcase(os.path.abspath(script)), None
    folder = folder and os.path.normcase(os.path.abspath(folder))
    for d, st in _states():
        own = st.get("script") == key
        new = not own and os.path.dirname(st.get("script", "")) == folder \
            and not os.path.exists(os.path.splitext(st["script"])[0] + ".cad4ai")
        if st.get("done") or not (own or new) or (best and st["t"] <= best["t"]) or time.time() - st["t"] > KEEP \
                or not _alive(st["pid"]):
            continue
        model = os.path.join(d, "live.cad4ai")
        if os.path.isfile(os.path.join(model, "manifest.json")):
            best = {"model": model, "script": st["script"], "new": new, "part": st.get("part"), "n": st.get("n"), "t": st["t"]}
    return best


def prune():
    for d, st in list(_states()):
        if time.time() - st.get("t", 0) > KEEP and not _alive(st.get("pid", 0)):
            shutil.rmtree(d, ignore_errors=True)


class Live:
    def __init__(self, script):
        self.script = os.path.normcase(os.path.abspath(script))
        self.dir = os.path.join(root(), str(os.getpid()))
        self.model = os.path.join(self.dir, "live.cad4ai")
        self.started = time.time()
        stem = glob.escape(os.path.splitext(os.path.abspath(script))[0])   # its own model or its variants (<stem>@<label>)
        saved = glob.glob(stem + ".cad4ai") or glob.glob(stem + "@*.cad4ai")
        self.mode = live_steps.mode()
        self.wait = WAIT if saved and self.mode != "always" else 0.0
        self.paused = False   # after an export: its checks compute too, that is not the model being built
        self.spent = 0.0
        self.last = 0.0
        self.shown = False
        self.writes = 0
        self.reset()

    def reset(self):
        self.owners = {}    # id(assembly) -> (assembly, [entry])
        self.inside = set()  # assemblies that were added to another one
        self.shapes, self.done = {}, {}
        self.quality, self.meshed, self.copied = 0, set(), {}
        self.drafts = {}    # name -> entry of show()
        self.bench = live_steps.Bench()

    def step(self, name, used, made):
        if self.bench.put(name, used(), live_steps._shapes(made)):
            self.send()

    def send(self):
        t = time.time()
        if self.spent <= SHARE * (t - self.started):
            _DEPTH[0] += 1
            try:
                self.bench.send(self)
            finally:
                _DEPTH[0] -= 1
            self.spent += time.time() - t

    def add(self, assy, obj, entry):
        self.paused = False
        self.bench.take(live_steps._shapes(obj))
        if id(obj) in self.owners:
            self.inside.add(id(obj))
        self.owners.setdefault(id(assy), (assy, []))[1].append({"args": entry, "leaves": None})
        self.tick()

    def draft(self, obj, name):
        self.bench.take(live_steps._shapes(obj))
        self.drafts[name] = {"args": ((obj,), {"name": name}), "leaves": None}
        self.tick()

    def tick(self):
        now = time.time()
        if now - self.last >= GAP and now - self.started >= self.wait and self.spent <= SHARE * (now - self.started):
            _DEPTH[0] += 1
            try:
                self.flush()
            finally:
                _DEPTH[0] -= 1

    def flush(self):
        import cadquery as cq
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
        from . import native
        t0 = time.time()
        sdir = os.path.join(self.model, "shapes")
        os.makedirs(sdir, exist_ok=True)
        ins, part, todo = [], None, []
        for oid, (assy, entries) in list(self.owners.items()):
            if oid in self.inside:
                continue
            todo += entries
        names = {e["args"][1].get("name") for e in todo}
        # what does not fit into this write's time comes with a later one: after a quick stretch thousands of parts wait
        until = t0 + max(GAP, SHARE * (t0 - self.started) - self.spent)
        for e in todo + [e for n, e in self.drafts.items() if n not in names]:
            if e["leaves"] is None:
                if ins and time.time() > until:
                    continue
                tmp = cq.Assembly(name="live")
                a, k = e["args"]
                heavy = self._heavy(native, *a[:1])
                if heavy:
                    e["leaves"] = self._saved(native, k.get("name"))
                else:
                    _ORIG(tmp, *a, **k)
                    e["leaves"] = [self._instance(native, sdir, lf) for lf in native._leaves(tmp, "live")]
                if e["leaves"]:
                    part = e["leaves"][-1]["name"]
            ins += e["leaves"]
        if ins:
            used = {i["shape"] for i in ins}   # a replaced draft leaves its shape behind
            man = {"format": "cad4ai", "v": 1, "name": "live", "units": "mm", "saved": time.strftime("%Y-%m-%dT%H:%M:%S"),
                   "plugin": None, "source": {}, "shapes": {h: s for h, s in self.shapes.items() if h in used}, "instances": ins}
            # meshed here, so the server need not start a process for it; in whole octaves that only grow, so a
            # growing model does not mesh its finished parts again and again
            q = native._mesh_quality(list(native._named_instances(man)))
            self.quality = man["mesh_q"] = max(self.quality, octave(q))
            for shp, h in list(self.done.values()):
                if h in used and (h, self.quality) not in self.meshed:
                    self.meshed.add((h, self.quality))
                    own = BRepBuilderAPI_Copy(shp, True, False).Shape()   # the script's shape stays without a mesh
                    native._write_mesh_cache(os.path.join(self.model, "mesh", f"{h}-q{self.quality}.bin"),
                                             native._local_mesh_blob(own, 2 ** (self.quality / 4) / 1000))
            for h, src in self.copied.items():
                if (h, self.quality) not in self.meshed:
                    self.meshed.add((h, self.quality))
                    fsutil.atomic_copy(src, os.path.join(self.model, "mesh", f"{h}-q{self.quality}.bin"))
            self.shown = True
            fsutil.atomic_write(os.path.join(self.dir, "parts.json"), json.dumps(man, ensure_ascii=False))
            self.bench.send(self)
            if not self.bench.ready(self):   # else the helper shows them together with the bench
                fsutil.atomic_write(os.path.join(self.model, "manifest.json"), json.dumps(man, ensure_ascii=False))
                self._state(part=part, n=len(ins))
            self.writes += 1
        self.last = time.time()
        self.spent += self.last - t0

    @staticmethod
    def _heavy(native, obj):
        vals = obj.vals() if hasattr(obj, "vals") else [obj]
        return sum(native._face_map(v.wrapped).Extent() for v in vals if hasattr(v, "ShapeType")) > HEAVY

    def _saved(self, native, name):
        """A heavy part (a scan, a mesh body) as the last saved model has it: nothing is computed. Not there: it
        appears with the export."""
        folder = os.path.splitext(self.script)[0] + ".cad4ai"
        try:
            man = native.read_manifest(folder)
            ins = next(i for i in man["instances"] if i["name"] == name)
            h = ins["shape"]
            mesh = next(n for n in os.listdir(os.path.join(folder, "mesh")) if n.startswith(h + "-q"))
        except (OSError, ValueError, KeyError, StopIteration):
            return []
        self.shapes[h], self.copied[h] = man["shapes"][h], os.path.join(folder, "mesh", mesh)
        fsutil.atomic_copy(os.path.join(folder, "shapes", h + ".brep"), os.path.join(self.model, "shapes", h + ".brep"))
        return [ins]

    def _instance(self, native, sdir, lf):
        shp = lf["shape"]
        if id(shp) not in self.done:
            fmap = native._face_map(shp)
            h = native._put_shape(sdir, shp)
            if h not in self.shapes:
                self.shapes[h] = native._shape_entry(shp, fmap)
                th = native.threads.entries(shp, fmap)
                if th:
                    self.shapes[h]["threads"] = th
                self.shapes[h]["face_colors"] = native._face_colors(fmap, lf["subs"])
            self.done[id(shp)] = (shp, h)   # the shape is kept so its id is not reused
        return {"name": lf["name"], "shape": self.done[id(shp)][1], "m": native._matrix(lf["loc"]),
                "color": native._rgb(lf["color"]), "path": lf["path"]}

    def _state(self, **kw):
        fsutil.atomic_write(os.path.join(self.dir, "state.json"),
                            json.dumps({"pid": os.getpid(), "script": self.script, "t": time.time(), "done": False, **kw}))

    def finish(self):
        """The model was saved (or the script ends): the viewer goes back to the saved one."""
        helped = self.bench.proc is not None
        self.bench.stop()
        if self.shown or helped:
            for n in ("parts.json", "ready", os.path.join("steps", "bench.json")):   # the next variant of the script starts anew
                try:
                    os.remove(os.path.join(self.dir, n))
                except OSError:
                    pass
            self._state(done=True)
            self.shown = False
        self.paused = True
        self.reset()


_LIVE = None
_ORIG = None
_DEPTH = [0]    # > 0: an add made inside add() (add(shape) calls add(Assembly)) or by the live view itself


def finish():
    if _LIVE is not None:
        try:
            _LIVE.finish()
        except Exception:  # noqa: BLE001 - the live view never breaks a model script
            pass


def _wanted():
    if os.environ.get("CAD4AI_LIVE") == "0" or os.environ.get("CAD4AI_OUT") or os.environ.get("CAD4AI_STEP") == "1":
        return None
    f = getattr(sys.modules.get("__main__"), "__file__", None)
    if not f or not f.lower().endswith(".py"):
        return None
    from . import native
    if native._inside(f, native._VIEWER):  # the plugin's tools, the warm runner
        return None
    try:
        with open(os.path.join(os.path.dirname(install.SRC), "SOURCE"), encoding="utf-8") as s:
            if native._inside(f, os.path.dirname(s.read().strip())):
                return None
    except OSError:
        pass
    return f


def install_watch():
    """Watch cq.Assembly.add in a model script (idempotent)."""
    global _LIVE, _ORIG
    if _LIVE is not None:
        return
    script = _wanted()
    if not script:
        return
    import cadquery as cq
    _LIVE, _ORIG = Live(script), cq.Assembly.add
    prune()

    def add(self, arg, *a, **k):
        _DEPTH[0] += 1
        try:
            out = _ORIG(self, arg, *a, **k)
        finally:
            _DEPTH[0] -= 1
        if not _DEPTH[0] and _LIVE is not None:
            try:
                _LIVE.add(self, arg, ((arg,) + a, k))
            except Exception:  # noqa: BLE001 - the live view never breaks a model script: off for the rest of it
                _stop()
        return out
    cq.Assembly.add = add
    if _LIVE.mode != "off":
        live_steps.install_steps(sys.modules[__name__])
    atexit.register(finish)


def watching():
    """Is a step of the script to be shown? (Not inside add() or the live view's own work, nor after the export.)"""
    return _LIVE is not None and not _DEPTH[0] and not _LIVE.paused and time.time() - _LIVE.started >= _LIVE.wait


def before_step():
    try:
        if _LIVE.bench.dirty:
            _LIVE.send()
    except Exception:  # noqa: BLE001 - the live view never breaks a model script
        _stop()


def step(name, used, made):
    """An operation `name` made `made` from used() (live_steps.py)."""
    if _LIVE is not None:
        try:
            _LIVE.step(name, used, made)
        except Exception:  # noqa: BLE001 - the live view never breaks a model script
            _stop()


def _stop():
    global _LIVE
    finish()
    _LIVE = None


def show(obj, name):
    """Show a shape that is still being built (a Workplane or a Shape): `live.show(body, "BODY")` after a step of a
    long part. The same name replaces it; a part of that name added to an assembly takes its place."""
    if _LIVE is not None:
        try:
            _LIVE.draft(obj, name)
        except Exception:  # noqa: BLE001 - the live view never breaks a model script
            _stop()


__all__ = ["active", "finish", "install_watch", "prune", "show"]
