"""Live steps: every geometry operation of a running script (an extrusion, a loft, a cut, a fillet ...) shows in the
live view the moment it is computed, not only the finished part. The script needs nothing.

The view holds what the script has on its bench: a result takes the place of the shapes it was made from, a cutter is
there until it has cut, a lone surface until the next result, a finished part goes over to the assembly.

The script only writes the bytes of a new shape (a freeform body of 1.5 MB: 7 ms); a helper process
(helper(), of normal priority: at a lower one the parallel booleans of the script left it nothing for 40 s) meshes them and writes the live model, always from the newest state of the bench, so what came and went in
the meantime is skipped. Meshing in the script itself showed 3 of 82 steps of a freeform grip within the time budget.
"""
import functools
import json
import os
import subprocess
import sys
import time

from . import fsutil, install

KEEP = 8        # shapes on the bench; the oldest goes first (a result nothing used)
MODES = ("new", "always", "off")   # new: scripts without a saved model; always: a rebuild too; off: parts only
_BUSY = [0]     # > 0: inside a watched operation, its inner operations are not steps


def mode():
    try:
        with open(os.path.join(install.APP_HOME, "settings.json"), encoding="utf-8") as f:
            m = json.load(f).get("live.steps")
    except (OSError, ValueError, AttributeError):
        m = None
    return m if m in MODES else MODES[0]


def _ids(shape):
    """Identity (shape and place) of a shape and its solids: a solid taken out of a result is the same piece."""
    from OCP.TopAbs import TopAbs_ShapeEnum as T
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    m = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape.wrapped, T.TopAbs_SOLID, m)
    return {hash(shape.wrapped)} | {hash(m.FindKey(i)) for i in range(1, m.Extent() + 1)}, m.Extent()


def _bare(shape):
    """The shape without its place: a moved copy takes the place of the piece it is a copy of."""
    from OCP.TopLoc import TopLoc_Location
    return hash(shape.wrapped.Located(TopLoc_Location()))


def _shapes(x):
    """The solids and surfaces among the arguments or results of an operation (Workplane, list, Shape); no edges."""
    if hasattr(x, "ShapeType"):
        w = x.wrapped
        return [x] if w is not None and not w.IsNull() and int(w.ShapeType()) <= 4 else []
    if hasattr(x, "newObject"):
        x = x.objects
    return [s for y in x for s in _shapes(y)] if isinstance(x, (list, tuple)) else []


class Bench:
    def __init__(self):
        self.items = []     # [{ids, solid, entry}]
        self.n = 0
        self.dirty = False
        self.sent = 0       # shapes written for the helper
        self.proc = None

    def send(self, live):
        """Hand the bench over to the helper process (started with the first step)."""
        if not self.dirty:
            return
        from . import speed
        d = os.path.join(live.dir, "steps")
        os.makedirs(d, exist_ok=True)
        rows = []
        for i in self.items:
            if "file" not in i:
                shape, i["file"] = i["entry"], None
                if not live._heavy(sys.modules[__package__ + ".native"], shape):
                    self.sent += 1
                    i["file"] = f"{self.sent}.bin"
                    fsutil.atomic_write(os.path.join(d, i["file"]), speed._bytes(shape.wrapped))
            if i["file"]:
                rows.append([i["name"], i["file"]])
        fsutil.atomic_write(os.path.join(d, "bench.json"), json.dumps(rows))
        if self.proc is None:
            code = "import sys; sys.path.insert(0, sys.argv[1]); from cadtools.live_steps import helper; helper(*sys.argv[2:])"
            log = open(os.path.join(live.dir, "helper.log"), "w")   # why the helper ended, if it did
            self.proc = subprocess.Popen([sys.executable, "-c", code, os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                          live.dir, live.script, str(os.getpid())], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=log, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                         env={**os.environ, "CAD4AI_LIVE": "0", "CAD4AI_NOCACHE": "1"})
            log.close()
        self.dirty = False

    def ready(self, live):
        return self.proc is not None and self.proc.poll() is None and os.path.exists(os.path.join(live.dir, "ready"))

    def stop(self):
        """The helper ends before anything else is written to its folder."""
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait(5)
            self.proc = None

    def take(self, shapes):
        """These shapes were used up (by an operation, by an assembly); returns the items that left the bench."""
        gone = set()
        for s in shapes:
            gone |= _ids(s)[0]
        keep = [i for i in self.items if not i["ids"] & gone]
        out = [i for i in self.items if i["ids"] & gone]
        self.dirty |= bool(out)
        self.items = keep
        return out

    def put(self, name, used, made):
        """One operation: `used` leave the bench, `made` come. True: something new is there."""
        new = []
        for s in made:
            ids, solids = _ids(s)
            kind = int(s.wrapped.ShapeType())
            if (solids or kind == 3 or (kind == 4 and name == "surface")) and not any(ids & i["ids"] for i in self.items):
                new.append((s, ids, solids))
        if not new:   # a selection, a result equal to its input: what is on the bench stays
            return False
        gone = self.take(used)
        if name in ("clean", "fix") and gone:   # tidies the result of the step before: that step's name says more
            name = gone[-1]["name"].split(" ", 2)[2]
        bare = {_bare(n[0]) for n in new}
        self.items = [i for i in self.items if i["bare"] not in bare]
        if any(n[2] for n in new):
            self.items = [i for i in self.items if i["solid"]]
        self.n += 1
        for k, (s, ids, solids) in enumerate(new):
            label = f"step {self.n} {name}" + (f" {k + 1}" if len(new) > 1 else "")
            self.items.append({"ids": ids, "bare": _bare(s), "solid": bool(solids),
                               "entry": s, "name": label})
        self.items = self.items[-KEEP:]
        self.dirty = True
        return True


def _watch(live, real, name, uses_self):
    @functools.wraps(real)
    def op(self, *a, **k):
        if _BUSY[0] or not live.watching():
            return real(self, *a, **k)
        _BUSY[0] += 1
        try:
            live.before_step()   # what is on the bench is shown before an operation that may take long
            out = real(self, *a, **k)
            live.step(name(a) if callable(name) else name, lambda: (_shapes(self) if uses_self else []) + _shapes(a), out)
            return out
        finally:
            _BUSY[0] -= 1
    op._live = True
    return op


def helper(folder, script, pid):
    """The process beside the script `pid`: live model = the parts the script has finished (parts.json) + its bench."""
    import io
    from OCP.BinTools import BinTools      # the kernel alone: CadQuery (with vtk) would take seconds to load
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.TopoDS import TopoDS_Shape
    from . import live, native
    steps, model = os.path.join(folder, "steps"), os.path.join(folder, "live.cad4ai")
    sdir, done, meshed, old, quality = os.path.join(model, "shapes"), {}, set(), None, 0
    os.makedirs(sdir, exist_ok=True)

    files = os.path.join(steps, "bench.json"), os.path.join(folder, "parts.json")

    def read(path):
        def get():
            with open(path, "rb") as f:
                return f.read()
        try:
            return fsutil.patient(get)   # another process (a virus scanner) may hold a fresh file for a moment
        except FileNotFoundError:
            return None

    def stamp(path):   # only looked at, not opened: an open file would make the script wait to replace it
        try:
            s = os.stat(path)
            return s.st_mtime_ns, s.st_size, s.st_ino
        except OSError:
            return None

    open(os.path.join(folder, "ready"), "w").close()   # from here on this process alone writes the live model
    while live._alive(int(pid)):
        now = [stamp(f) for f in files]
        if now == old:
            time.sleep(0.03)
            continue
        rows, man = json.loads(read(files[0]) or b"[]"), json.loads(read(files[1]) or b"null")
        man = man or {"format": "cad4ai", "v": 1, "name": "live", "units": "mm", "saved": time.strftime("%Y-%m-%dT%H:%M:%S"),
                      "plugin": None, "source": {}, "shapes": {}, "instances": []}
        for name, file in rows:
            if file not in done:
                shape = TopoDS_Shape()
                BinTools.Read_s(shape, io.BytesIO(read(os.path.join(steps, file))))
                box = Bnd_Box()
                BRepBndLib.AddClose_s(shape, box)   # the exact box and the mass take seconds on a freeform body
                fmap = native._face_map(shape)
                done[file] = shape, native._put_shape(sdir, shape), {
                    "solids": len(native.core.solids_of(shape)), "faces": fmap.Extent(), "vol": 0, "area": 0,
                    "com": [0, 0, 0], "bbox": native._num(box.Get()), "face_colors": {}}
            _, h, entry = done[file]
            man["shapes"].setdefault(h, entry)
            man["instances"].append({"name": name, "shape": h, "m": [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]],
                                     "color": None, "path": [name]})
        if man["instances"]:
            quality = man["mesh_q"] = man.get("mesh_q") or max(quality, live.octave(native._mesh_quality(list(native._named_instances(man)))))
            for _, file in rows:
                shape, h, _ = done[file]
                if (h, quality) not in meshed:
                    meshed.add((h, quality))
                    native._write_mesh_cache(os.path.join(model, "mesh", f"{h}-q{quality}.bin"),
                                             native._local_mesh_blob(shape, 2 ** (quality / 4) / 1000))
            fsutil.atomic_write(os.path.join(model, "manifest.json"), json.dumps(man, ensure_ascii=False))
            fsutil.atomic_write(os.path.join(folder, "state.json"), json.dumps(
                {"pid": int(pid), "script": script, "t": time.time(), "done": False,
                 "part": man["instances"][-1]["name"], "n": len(man["instances"])}))
        old = now
        done = {f: v for f, v in done.items() if any(f == r[1] for r in rows)}


def install_steps(live):
    """Watch the operations of CadQuery. What a CadQuery version does not have, or has in another form, is left out."""
    import cadquery as cq
    from cadquery.occ_impl import shapes as S

    def wrap(owner, attr, name, uses_self=True):
        raw = owner.__dict__.get(attr)
        real = raw.__func__ if isinstance(raw, classmethod) else raw
        if not callable(real) or type(real).__name__ != "function" or getattr(real, "_live", False):
            return
        w = _watch(live, real, name, uses_self)
        setattr(owner, attr, classmethod(w) if isinstance(raw, classmethod) else w)

    kinds = {"BRepAlgoAPI_Cut": "cut", "BRepAlgoAPI_Fuse": "fuse", "BRepAlgoAPI_Common": "intersect"}
    wrap(cq.Shape, "_bool_op", lambda a: kinds.get(type(a[2]).__name__, "boolean") if len(a) > 2 else "boolean")
    for n in ("fillet", "chamfer", "hollow"):
        wrap(S.Mixin3D, n, n)
    for n in ("transformShape", "transformGeometry", "located", "translate", "rotate", "mirror", "scale", "clean", "fix"):
        wrap(cq.Shape, n, n)
    for n in ("makeBox", "makeCylinder", "makeCone", "makeSphere", "makeTorus", "makeWedge", "extrudeLinear",
              "extrudeLinearWithRotation", "revolve", "makeLoft", "sweep", "sweep_multi"):
        wrap(cq.Solid, n, n.replace("make", "").replace("Linear", "").lower(), uses_self=False)
    for n in ("makeSplineApprox", "makeNSidedSurface"):
        wrap(cq.Face, n, "surface", uses_self=False)
    wrap(cq.Workplane, "newObject", "shape")

    # Shape.cast: how a script (and cadtools.form) brings in a result of the kernel itself; CadQuery's own calls and
    # the plugin's readers only wrap what is there already
    raw = cq.Shape.__dict__.get("cast")
    if isinstance(raw, classmethod) and not getattr(raw.__func__, "_live", False):
        real, own = raw.__func__, (S.__file__, os.path.join(os.path.dirname(__file__), "native.py"))

        def cast(cls, obj, *a, **k):
            out = real(cls, obj, *a, **k)
            if not _BUSY[0] and obj is not None and int(obj.ShapeType()) <= 3 and live.watching() \
                    and sys._getframe(1).f_code.co_filename not in own:
                live.step("kernel shape", list, out)
            return out
        cast._live = True
        cq.Shape.cast = classmethod(cast)


__all__ = ["Bench", "install_steps", "mode"]
