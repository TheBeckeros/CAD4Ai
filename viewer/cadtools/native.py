"""Native model format: a folder <name>.cad4ai/ = manifest.json (placed instances) + shapes/<h>.brep (each unique
shape once, at identity placement; h = sha1 of its BREP text). Plain OCC BREP and JSON, readable without CAD4Ai.

An instance is one leaf of the assembly as its STEP has it (a node's shapes as one compound); `load` expands it into
named solids exactly as the STEP read does (core.add_leaf). Face colours are keyed by the face's 0-based index in
TopExp.MapShapes(shape, FACE) order (= TopExp_Explorer order without repeats) of the stored shape.

A STEP is read through the same format: `from_step` converts it once per file version into the cache (the manifest
`_write` makes for a save, names by `leaf_name` as the STEP read has always given them) and `load` reads that.
"""
import contextlib
import hashlib
import io
import json
import math
import os
import re
import struct
import sys
import tempfile
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from . import aside, core, fsutil, later, threads, timeline

EXT = ".cad4ai"
MANIFEST = "manifest.json"
IDENTITY = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]]
STATS = {"converted": 0}  # STEP conversions made by this process


def _strip(path):
    p = os.path.normpath(path)
    return os.path.dirname(p) if os.path.basename(p).lower() == MANIFEST else p


def is_native(path):
    """A native model folder, or its manifest."""
    p = _strip(path)
    return p.lower().endswith(EXT) and os.path.isfile(os.path.join(p, MANIFEST))


def folder_of(path):
    """The model folder of a folder path, of its manifest, or of a .step / .stp target (x.step -> x.cad4ai)."""
    p = _strip(path)
    stem, ext = os.path.splitext(p)
    return stem + EXT if ext.lower() in (".step", ".stp") else p


_patient = fsutil.patient


def _read_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _read_bytes(p):
    with open(p, "rb") as f:
        return f.read()


def read_manifest(path):
    return _patient(_read_json, os.path.join(folder_of(path), MANIFEST))


def _model_manifest(folder):
    m = read_manifest(folder)
    if m.get("format") != "cad4ai" or m.get("v") != 1:
        raise ValueError(f"{folder}: not a CAD4Ai model of format v1 (format {m.get('format')!r}, v {m.get('v')!r};"
                         f" a newer v is from a newer CAD4Ai)")
    return m


# ---------------------------------------------------------------- save

_PREVIEW_DEST = None  # set only while the warm runner is building a parameter preview


def save(obj, path):
    """Write a cq.Assembly / Workplane / Shape as the native model `path` (.cad4ai; a .step / .stp target becomes
    <stem>.cad4ai beside it). Returns the folder."""
    folder = folder_of(path)
    if not folder.lower().endswith(EXT):
        raise ValueError(f"a native model is a {EXT} folder (or a .step / .stp target): {path}")
    source = None
    if _PREVIEW_DEST is not None:
        folder, source = _PREVIEW_DEST(path)
    elif out := os.environ.get("CAD4AI_OUT"):
        folder = os.path.join(out, os.path.basename(folder))
    stem = os.path.splitext(os.path.basename(folder))[0]
    timeline.mark("built")
    leaves = _leaves(obj, stem, waiting=True)
    timeline.mark("leaves")
    shapes = _write(folder, stem, leaves, source=source)
    lv = sys.modules.get(__package__ + ".live")
    if lv is not None:
        lv.finish()
    ex = sys.modules.get(__package__ + ".expect")
    if ex is not None:
        ex.record_export(folder)
        if ex._RULES:   # checked when the script ends: on the shapes just written, not read back (4 s on 3600 parts)
            _FRESH.clear()
            _FRESH[folder_of(os.path.abspath(folder))] = shapes
    if _PREVIEW_DEST is None and not os.environ.get("CAD4AI_OUT"):
        _to_solidcraft(folder)
    rc = sys.modules.get(__package__ + ".insight.record")
    if rc is not None:   # safe_cut log and part origins of this build -> <model>.build.json
        rc.flush(folder)
    from . import speed
    speed.STORE.close()   # the build is done: its operations are kept for the next run, the file is let go
    timeline.mark("exported")
    return folder


def _to_solidcraft(folder):
    """A model once shown in SolidCraft is brought up to date there as soon as it is saved: the script's checks, its
    end and the hook come later (12 s on a house). Nothing is waited for, and a failure never reaches the script."""
    if os.environ.get("CAD4AI_SC_SYNC") == "0" or not os.path.isfile(
            os.path.join(os.path.splitext(os.path.abspath(folder))[0] + "_sc", "bridge.json")):
        return
    try:
        from .sc import bridge, writer
        writer.prepare(os.path.abspath(folder))
        bridge.start_sync(folder)
    except Exception:  # noqa: BLE001 - see above
        pass


TRANSLATOR = __import__("re").compile(r"^(NAUO\d*|Open CASCADE STEP translator.*|\s*)$")  # never a user's name


def leaf_name(cands, path, solids_before, stem):
    """The first candidate name that is not generic (core.GENERIC: empty, NAUO<n>, SOLID, Body, the translator's),
    else the file stem at the top level and part<N> below it (N = solids before it + 1): the names the STEP read has
    always given, which every parts / motion / explode file keys on. One rule for a save and a STEP conversion."""
    for c in cands:
        if not core.GENERIC.match(c or ""):
            return c
    return stem if not path else f"part{solids_before + 1}"


def _leaves(obj, stem, waiting=False):
    """The leaves of a model as its STEP export has them: name, shape at identity (a node's shapes as one compound),
    world placement, colour, sub-shape colours [(subshape, colour)], names of the enclosing assemblies.
    `waiting`: a part whose shapes have no geometry yet (later.py) comes as its core.PartBrep instead."""
    import cadquery as cq
    from OCP.TopLoc import TopLoc_Location
    if isinstance(obj, (cq.Workplane, cq.Shape)):
        shapes = obj.vals() if isinstance(obj, cq.Workplane) else [obj]
        comp = cq.Compound.makeCompound([s for s in shapes if isinstance(s, cq.Shape)]).wrapped
        return [{"name": stem, "shape": comp, "loc": TopLoc_Location(), "color": None, "subs": [], "path": []}]
    if not isinstance(obj, cq.Assembly):
        raise TypeError(f"cannot save {type(obj).__name__} as a model")
    out, comps, uncounted, n = [], {}, [], [0]

    def before():
        """Solids of the parts so far; counted only for a part that has no name of its own."""
        n[0] += sum(len(core.solids_of(core.real(s))) for s in uncounted)
        uncounted.clear()
        return n[0]

    def walk(node, loc, path):
        loc = loc * node.loc
        if not path and not node.children:
            path = [stem]  # a lone root part sits in an assembly named after the file, as in its STEP
        # a name the script gave is the user's own (BODY, Body): only an empty one is replaced; the generic-name
        # rule is for what foreign STEP writers put in (leaf_name below, used by the STEP conversion)
        nm = node.name if not TRANSLATOR.match(node.name or "") else leaf_name((node.name,), path, before(), stem)
        if node.obj is not None and node.shapes:
            k = id(node.obj)
            if k not in comps:  # one compound per part object: its copies share the shape (and its hash)
                c = core.part_brep(node.obj, node.shapes)
                comps[k] = (node.obj, c if waiting and c.shapes and all(later.waits(s) for s in c.shapes) else c.comp)
            out.append({"name": f"{node.name}_part" if node.children else nm, "shape": comps[k][1],
                        "loc": loc.wrapped, "color": node.color,
                        "subs": [(s.wrapped, c) for s, c in node._subshape_colors.items()],
                        # a node with own shape and children holds it as "<name>_part"
                        "path": path + [nm] if node.children else path})
            uncounted.append(comps[k][1])
        for ch in node.children:
            walk(ch, loc, path + [nm])
    walk(obj, cq.Location(), [])
    return out


def _num(v, n=6):
    if isinstance(v, (list, tuple)):
        return [_num(x, n) for x in v]
    return core.r(float(v), n) if math.isfinite(v) else 0.0


def _rgb(c):
    if c is None:
        return None
    return _num((c.toTuple() if hasattr(c, "toTuple") else tuple(c))[:3])


def _matrix(loc):
    t = loc.Transformation()
    return [[t.Value(r, c) + 0.0 for c in range(1, 5)] for r in range(1, 4)]


def _face_map(shape):
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    m = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape, TopAbs_FACE, m)
    return m


def _face_colors(fmap, subs):
    """{face index: rgb} of sub-shape colours; a coloured solid / shell colours its faces, a face's own colour wins."""
    from OCP.TopAbs import TopAbs_FACE
    out = {}
    for s, c in sorted(subs, key=lambda sc: int(sc[0].ShapeType())):  # containers first, faces last
        for f in ([s] if s.ShapeType() == TopAbs_FACE else core.faces(s)):
            i = fmap.FindIndex(f)
            if i:
                out[i - 1] = _rgb(c)
    return {str(i): out[i] for i in sorted(out)}


def _put_shape(sdir, shape):
    """Write the shape as shapes/<h>.brep (core.brep_text) unless that file exists; returns h."""
    part = core.compound_brep(shape)   # its digest may be known from an earlier run: then nothing is written out
    data = None if part is not None else core.brep_text(shape)
    h = (part.sha1 if part is not None else hashlib.sha1(data).hexdigest())[:16]
    p = os.path.join(sdir, h + ".brep")
    if not os.path.isfile(p):
        fsutil.atomic_write(p, data if part is None else part.data)
    return h


PROPS = ("solids", "faces", "vol", "area", "com", "bbox")


def _known(part, subs, prev, there):
    """The hash of a part without geometry (core.PartBrep) that the model holds already, measured and written, else None. Not for
    one with coloured faces, nor for one that may have thread marks of this run (threads.py): those are read off the geometry.
    `there`: the files of its shapes folder (asked one by one: 50 ms for a house)."""
    h = part.memo.get()
    h = h and h[:16]
    e = prev.get(h) if h else None
    if subs or not isinstance(e, dict) or not all(k in e for k in PROPS) or h + ".brep" not in there:
        return None
    if threads.MARKS or threads.SCOPED:
        have = later.radii(part.shapes)
        if have is None or threads.radii().intersection(have):
            return None
    return h


def _part(shape):
    """The core.PartBrep of a leaf's shape, or None."""
    return shape if isinstance(shape, core.PartBrep) else core.compound_brep(shape)


def _shape_entry(shape, fmap):
    vol, area, com = core.props(shape)
    bb = core.bbox(shape)
    return {"solids": len(core.solids_of(shape)), "faces": fmap.Extent(), "vol": _num(vol), "area": _num(area),
            "com": _num(com), "bbox": _num(bb) if bb else None}


def _plugin_version():
    try:
        return _read_json(os.path.join(os.path.dirname(core.HERE), ".claude-plugin", "plugin.json")).get("version")
    except (OSError, ValueError):
        return None


def _source(folder, main=None):
    main = main or getattr(sys.modules.get("__main__"), "__file__", None)
    if not main:
        return {}
    try:
        rel = os.path.relpath(os.path.abspath(main), os.path.dirname(os.path.abspath(folder)))
    except ValueError:  # another drive
        rel = os.path.abspath(main)
    return {"script": rel.replace(os.sep, "/")}


def _write(folder, name, leaves, source=None, known=None):
    """`_write_locked` under the model's write lock: two saves (or a save and a history restore) of one model never
    interleave, so one's pruning cannot delete a shape the other's manifest has just chosen."""
    with fsutil.locked(folder):
        return _write_locked(folder, name, leaves, source, known)


def _write_locked(folder, name, leaves, source=None, known=None):
    """New shapes first, then the manifest (atomic: the commit point of the save), then prune unused shapes and
    meshes; a reader of the previous manifest that finds its shape gone reads the new one. A shape the previous
    manifest (or `known`, {h: entry} measured elsewhere) already has (same h = same BREP text) keeps its measured
    properties: a re-save measures only what changed. `source`: what the model was made from (default: the running
    script). Returns {h: shape} of the model."""
    sdir = os.path.join(folder, "shapes")
    os.makedirs(sdir, exist_ok=True)
    try:
        prev = read_manifest(folder)
        prev = prev.get("shapes", {}) if prev.get("v") == 1 else {}
    except (OSError, ValueError, AttributeError):
        prev = {}
    prev = {**(known or {}), **prev}
    shapes, instances, done, fcs, unmeasured = {}, [], {}, {}, []
    there = set(os.listdir(sdir))      # (under the lock: nobody takes one away meanwhile)
    aside.rest((_part(lf["shape"]) for lf in leaves), prev)
    for lf in leaves:
        shp = lf["shape"]
        if id(shp) not in done and isinstance(shp, core.PartBrep):
            h = _known(shp, lf["subs"], prev, there)
            if h is not None:     # as in the manifest before: nothing of it is looked at
                if h not in shapes:
                    shapes[h] = {k: prev[h][k] for k in (*PROPS, "threads") if prev[h].get(k) is not None or k in PROPS}
                done[id(shp)] = (shp, h, None)
        if id(shp) not in done:
            asked, shp = shp, core.real(shp)
            fmap = _face_map(shp)
            h = _put_shape(sdir, shp)
            if h not in shapes:
                e = prev.get(h)
                ok = isinstance(e, dict) and all(k in e for k in PROPS)
                shapes[h] = {k: e[k] if ok else None for k in PROPS}
                if not ok:
                    unmeasured.append((h, asked, fmap))
                # cosmetic threads {face index: [pitch, r, start, axis, length]}; a shape re-saved by another process keeps them
                th = threads.entries(shp, fmap) or (e.get("threads") if ok else None)
                if th:
                    shapes[h]["threads"] = th
            done[id(asked)] = (asked, h, fmap)  # the shape is kept so its id is not reused meanwhile
        shp, h, fmap = done[id(lf["shape"])]
        k = (id(shp), id(lf["subs"]))  # a STEP part label's instances share one list of coloured sub-shapes
        if k not in fcs:
            fcs[k] = _face_colors(fmap or _face_map(core.real(shp)), lf["subs"]) if lf["subs"] else {}
        fc = fcs[k]
        shapes[h].setdefault("face_colors", fc)  # the shape's colours are its first instance's
        ins = {"name": lf["name"], "shape": h, "m": _matrix(lf["loc"]), "color": _rgb(lf["color"]), "path": lf["path"]}
        if fc != shapes[h]["face_colors"]:
            ins["face_colors"] = fc
        instances.append(ins)
    for h, shp, fmap in unmeasured:     # last: the helpers (aside.py) go on with them while the texts are written
        shapes[h].update(aside.entry(_part(shp)) or _shape_entry(core.real(shp), fmap))
    man = {"format": "cad4ai", "v": 1, "name": name, "units": "mm", "saved": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "plugin": _plugin_version(), "source": _source(folder) if source is None else source, "shapes": shapes,
           "instances": instances}
    timeline.mark("shapes")
    _mesh_new(folder, man, {h: shp for shp, h, _ in done.values()})
    timeline.mark("meshes")
    fsutil.atomic_write(os.path.join(folder, MANIFEST), json.dumps(man, ensure_ascii=False, separators=(",", ":")))
    timeline.saved(folder)
    for sub, h_of in (("shapes", lambda f: f[:-5] if f.endswith(".brep") else None),
                      ("mesh", lambda f: f.split("-", 1)[0] if f.endswith(".bin") else None)):
        try:
            files = os.listdir(os.path.join(folder, sub))
        except OSError:
            continue
        for f in files:
            if h_of(f) is not None and h_of(f) not in shapes:
                try:
                    os.remove(os.path.join(folder, sub, f))
                except OSError:
                    pass  # open in a reader (Windows): the next save removes it
    return {h: shp for shp, h, _ in done.values()}


def _mesh_new(folder, man, shapes, budget=4.0):
    """The meshes of the new shapes of a model that is looked at (it has meshes), made here, where the kernel is loaded. The viewer
    started a Python of its own for them: 3 to 4 s after every save of a changed part. What is not done in `budget` seconds it still
    does itself."""
    try:
        q, end = _mesh_quality(list(_named_instances(man))), time.time() + budget
        aside.quality(q)
        there = set(os.listdir(os.path.join(folder, "mesh")))
        if not there or os.environ.get("CAD4AI_OUT"):
            return
        todo = [h for h in shapes if f"{h}-q{q}.bin" not in there]
        if len(todo) > len(shapes) / 2 and len(todo) > 50:   # nearly all new (another size of the model): not in a save
            return
        from . import speed
        for h in todo:
            if time.time() > end:
                break
            blob = aside.mesh(_part(shapes[h]), q)
            if blob is None:
                # on a copy: the shape of the script stays without triangles
                s = core.real(shapes[h])
                own = speed._shape_of(speed._bytes(s.wrapped if hasattr(s, "wrapped") else s)).wrapped
                blob = _local_mesh_blob(own, 2 ** (q / 4) / 1000)
            _write_mesh_cache(os.path.join(folder, "mesh", f"{h}-q{q}.bin"), blob)
    except Exception:  # noqa: BLE001 - only a head start for the viewer, never a reason for a failed save
        pass


# ---------------------------------------------------------------- load

_FRESH = {}  # folder -> {h: shape} of the STEP this process just converted: its load needs no read-back


def _read_shape(folder, h, shapes_dir=None):
    from OCP.BRep import BRep_Builder
    from OCP.BRepTools import BRepTools
    from OCP.TopoDS import TopoDS_Shape
    p = os.path.join(shapes_dir or os.path.join(folder, "shapes"), h + ".brep")
    s = TopoDS_Shape()
    BRepTools.Read_s(s, io.BytesIO(_patient(_read_bytes, p)), BRep_Builder())
    if s.IsNull():
        raise ValueError(f"cannot read shape {p}")
    return s


_BY_HASH = {}   # h -> shape read in this process: a long-lived process (checkd) reads an unchanged shape once,
# and the same TShape keeps bbox / props / pair results that core and collide remember per TShape


def _shape_by_hash(folder, h):
    s = _BY_HASH.get(h)
    if s is not None and not os.path.isfile(os.path.join(folder, "shapes", h + ".brep")):
        raise FileNotFoundError(h)   # pruned by a re-save: the caller reads the new manifest
    if s is None:
        s = _read_shape(folder, h)
        if len(_BY_HASH) > 5000:
            _BY_HASH.clear()
        _BY_HASH[h] = s
    return s


def _mkey(m):
    return ",".join(repr(round(x, 6) + 0.0) for row in m for x in row)


def _located(shape, m):
    if m == IDENTITY:
        return shape
    from OCP.gp import gp_Trsf
    from OCP.TopLoc import TopLoc_Location
    t = gp_Trsf()
    t.SetValues(*m[0], *m[1], *m[2])
    return shape.Moved(TopLoc_Location(t))


def load(path, side=None):
    """Native model -> list[core.Inst]: solids placed in the assembly, named as the STEP read names them, `fp` =
    shape hash + rounded matrix (no measuring), `info` from <name>.parts.json beside the folder (beside `side`
    instead: the STEP a cached conversion was made from)."""
    folder = folder_of(path)
    fresh = _FRESH.pop(folder, {})
    for retry in (False, True):
        m = _model_manifest(folder)
        try:
            shapes = {h: fresh[h] if h in fresh else _shape_by_hash(folder, h)
                      for h in dict.fromkeys(i["shape"] for i in m["instances"])}
            break
        except FileNotFoundError:
            if retry:
                raise
            # a re-save pruned a shape of the manifest just read; its new manifest is already in place
    info = core.parts_info(side or folder)
    out, used = [], {}
    for ins in m["instances"]:
        h, mx = ins["shape"], ins["m"]
        path, fp = "/".join(ins.get("path") or []), f"{h}|{_mkey(mx)}"
        if isinstance(shapes[h], core.PartBrep):   # just saved, its geometry never made: a check of three parts makes three
            core.add_waiting(out, used, info, ins["name"], lambda s=shapes[h], mx=mx: _located(s.comp, mx),
                             m["shapes"][h]["solids"], h, path, fp)
            continue
        core.add_leaf(out, used, info, ins["name"], _located(shapes[h], mx), h, path, fp)
    return out


class Some:
    """Solids of a model read one by one as they are asked for, {name: core.Inst}, named as `load` names them. A worker process with
    100 pairs of a house read all of its 3500 shapes first: fifteen of them at once, half a minute of work each."""

    def __init__(self, path):
        self.folder, self.got = folder_of(path), {}
        self.info = core.parts_info(self.folder)
        self.at = {n: (ins, found) for ins, _, found in _named_instances(_model_manifest(self.folder)) for n in found}

    def __getitem__(self, name):
        if name not in self.got:
            ins, found = self.at[name]
            shp, one = _located(_shape_by_hash(self.folder, ins["shape"]), ins["m"]), []
            core.add_leaf(one, {}, self.info, ins["name"], shp, ins["shape"], "/".join(ins.get("path") or []), f"{ins['shape']}|{_mkey(ins['m'])}")
            if len(one) != len(found):
                raise ValueError(f"wrong solid count for shape {ins['shape']}")
            for i, n in zip(one, found):
                i.name = n
                self.got[n] = i
        return self.got[name]


# ---------------------------------------------------------------- viewer mesh pack

MESH_ANGLE = 0.3
MESH_VERSION = 1  # layout of the private, shape-local cache


def _linear_rgb(rgb):
    if rgb is None:
        return None
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]


def _named_instances(manifest):
    used = {}
    for ins in manifest["instances"]:
        shape = manifest["shapes"][ins["shape"]]
        _, names = core.leaf_names(used, ins["name"], shape["solids"])
        if names:
            yield ins, shape, names


def colors(path):
    """Native names and linear part colours in the same solid order as load and pack."""
    out = {"names": [], "colors": {}}
    for ins, _, names in _named_instances(_model_manifest(folder_of(path))):
        out["names"].extend(names)
        if (color := _linear_rgb(ins.get("color"))) is not None:
            out["colors"].update(dict.fromkeys(names, color))
    return out


def parts_list(path):
    """The parts as the viewer's 3D view names them, from the manifest alone (no mesh, no OCCT): name, path, linear
    colour, bbox and centre of mass in the assembly, vol, area, faces. The manifest measures a part of `n` solids as
    one: each of them gets its box, the first one its volume, area and faces, the others 0."""
    out = []
    for ins, shape, names in _named_instances(_model_manifest(folder_of(path))):
        m, bb = ins["m"], shape.get("bbox")
        at = lambda p: [sum(r[k] * p[k] for k in range(3)) + r[3] for r in m]  # noqa: E731, B023
        box = None
        if bb:
            c = at([(bb[k] + bb[k + 3]) / 2 for k in range(3)])
            h = [sum(abs(r[k]) * (bb[k + 3] - bb[k]) / 2 for k in range(3)) for r in m]
            box = [round(c[k] - h[k], 4) for k in range(3)] + [round(c[k] + h[k], 4) for k in range(3)]
        com = [round(x, 4) for x in at(shape["com"])] if shape.get("com") else None
        for i, name in enumerate(names):
            out.append({"name": name, "path": ins.get("path") or [], "color": _linear_rgb(ins.get("color")), "bbox": box,
                        "com": com, "n": len(names), **{k: (shape.get(k) or 0) if i == 0 else 0 for k in ("vol", "area", "faces")}})
    return out


def boxes(path):
    """{solid name: (box in the assembly, exact)} from the manifest alone, the names `load` gives. exact: the box is the
    one core.bbox measures (one solid, placed by a matrix that only swaps or flips axes); else it holds the solid
    (the box of the whole part, turned), good for a near / far test without measuring. {} when there is no manifest."""
    try:
        man = _model_manifest(folder_of(path))
    except (OSError, ValueError):
        return {}
    out = {}
    for ins, shape, names in _named_instances(man):
        bb, m = shape.get("bbox"), ins["m"]
        if not bb:
            continue
        c = [sum(r[k] * (bb[k] + bb[k + 3]) / 2 for k in range(3)) + r[3] for r in m]
        h = [sum(abs(r[k]) * (bb[k + 3] - bb[k]) / 2 for k in range(3)) for r in m]
        box = [c[k] - h[k] for k in range(3)] + [c[k] + h[k] for k in range(3)]
        exact = len(names) == 1 and all(min(abs(r[k]), abs(abs(r[k]) - 1)) < 1e-9 for r in m for k in range(3))
        for n in names:
            out[n] = (box, exact)
    return out


def _mesh_quality(instances):
    """Quarter-octave bins of model deflection in micrometres; local meshes use the binned value."""
    import numpy as np
    rows = [(ins["m"], shape["bbox"]) for ins, shape, _ in instances if shape["bbox"] is not None]
    diag = 0.0
    if rows:    # all at once: a house of 3646 parts took 58 ms one by one, 7 ms so; the save and the server both ask
        mx = np.array([m for m, _ in rows], dtype=float)
        lo, hi = np.moveaxis(np.array([b for _, b in rows], dtype=float).reshape(-1, 2, 3), 1, 0)
        r = mx[:, :, :3]
        center = np.einsum("nij,nj->ni", r, (lo + hi) / 2) + mx[:, :, 3]
        half_extent = np.einsum("nij,nj->ni", np.abs(r), (hi - lo) / 2)
        diag = np.linalg.norm((center + half_extent).max(axis=0) - (center - half_extent).min(axis=0))
    return round(4 * math.log2(max(1e-4, 0.0015 * diag) * 1000))


def _mesh_blob(header, arrays):
    """Little-endian header and aligned position, normal and index buffers (app.js unpackMesh)."""
    head = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return b"".join([struct.pack("<I", len(head)), head, bytes(-len(head) % 4), *arrays])


def _local_mesh_blob(shape, deflection, parallel=True):
    """(`parallel` or not: the same bytes, compared over the 3546 shapes of a house)"""
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.BRepLib import BRepLib_ToolTriangulatedShape
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_REVERSED
    from OCP.TopLoc import TopLoc_Location

    fmap = _face_map(shape)
    BRepMesh_IncrementalMesh(shape, deflection, False, MESH_ANGLE, parallel)
    parts, arrays = [], []
    for solid in core.solids_of(shape):
        positions, normals, triangles, ranges = [], [], [], []
        for face in core.faces(solid):
            loc = TopLoc_Location()
            tri = BRep_Tool.Triangulation_s(face, loc)
            if tri is None or not tri.NbTriangles():
                continue
            BRepLib_ToolTriangulatedShape.ComputeNormals_s(face, tri)
            trsf = loc.Transformation()
            reverse = face.Orientation() == TopAbs_REVERSED
            start, first = len(positions), len(triangles)
            if loc.IsIdentity():   # the usual face: nothing to move, half the calls
                for k in range(1, tri.NbNodes() + 1):
                    positions.append(tri.Node(k).Coord())
                    direction = tri.Normal(k)
                    normals.append((direction.Reversed() if reverse else direction).Coord())
            else:
                for k in range(1, tri.NbNodes() + 1):
                    positions.append(tri.Node(k).Transformed(trsf).Coord())
                    direction = tri.Normal(k).Transformed(trsf)
                    normals.append((direction.Reversed() if reverse else direction).Coord())
            for k in range(1, tri.NbTriangles() + 1):
                a, b, c = tri.Triangle(k).Get()
                triangles.append((start + a - 1, start + (c if reverse else b) - 1, start + (b if reverse else c) - 1))
            ranges.append([first, len(triangles) - 1, str(fmap.FindIndex(face) - 1)])
        parts.append({"fr": ranges, "np": 3 * len(positions), "nn": 3 * len(normals), "ni": 3 * len(triangles)})
        arrays.extend((np.asarray(positions, dtype="<f4").tobytes(), np.asarray(normals, dtype="<f4").tobytes(),
                       np.asarray(triangles, dtype="<u4").tobytes()))
    return _mesh_blob({"v": MESH_VERSION, "angle": MESH_ANGLE, "parts": parts}, arrays)


def _read_local_mesh(blob):
    import numpy as np
    size, = struct.unpack_from("<I", blob)
    head = json.loads(blob[4:4 + size])
    if (head["v"], head["angle"]) != (MESH_VERSION, MESH_ANGLE):
        raise ValueError("shape mesh cache version")
    offset, parts = 4 + size + (-size % 4), []
    for h in head["parts"]:
        positions = np.frombuffer(blob, dtype="<f4", count=h["np"], offset=offset).reshape(-1, 3)
        offset += 4 * h["np"]
        normals = np.frombuffer(blob, dtype="<f4", count=h["nn"], offset=offset).reshape(-1, 3)
        offset += 4 * h["nn"]
        end = offset + 4 * h["ni"]
        parts.append((h, positions, normals, memoryview(blob)[offset:end]))
        offset = end
    if offset != len(blob):
        raise ValueError("shape mesh cache size")
    return parts


def _write_mesh_cache(path, blob):
    tmp = None
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=os.path.dirname(path), suffix=".tmp", delete=False) as f:
            tmp = f.name
            f.write(blob)
        os.replace(tmp, path)
    except OSError:
        pass  # a read-only project can still be rendered
    finally:
        if tmp:
            with contextlib.suppress(OSError):
                os.remove(tmp)


MESH_MEMO = None    # the viewer server sets an OrderedDict: meshes stay in memory (the files are named by their content)
MESH_MEMO_MAX = 300e6   # [bytes]
_MEMO_LOCK, _MEMO_SIZE = threading.Lock(), [0]


def _mesh_bytes(mesh):
    return sum(p.nbytes + n.nbytes + i.nbytes for _, p, n, i in mesh)


def _shape_mesh(folder, h, quality, cached_only, shapes_dir):
    """A model of 3500 shapes read 3500 files (0.7 s) for every update of the page; from memory it takes 0.05 s."""
    if MESH_MEMO is None:
        return _shape_mesh_file(folder, h, quality, cached_only, shapes_dir)
    key = (h, quality)
    with _MEMO_LOCK:
        got = MESH_MEMO.get(key)
        if got is not None:
            MESH_MEMO.move_to_end(key)
            return got
    got = _shape_mesh_file(folder, h, quality, cached_only, shapes_dir)
    if got is not None:
        size = _mesh_bytes(got)
        with _MEMO_LOCK:
            if key in MESH_MEMO:   # another request was faster
                return got
            MESH_MEMO[key] = got
            _MEMO_SIZE[0] += size
            while _MEMO_SIZE[0] > MESH_MEMO_MAX and len(MESH_MEMO) > 1:
                _MEMO_SIZE[0] -= _mesh_bytes(MESH_MEMO.popitem(last=False)[1])
    return got


def _shape_mesh_file(folder, h, quality, cached_only, shapes_dir):
    if not re.fullmatch(r"[0-9a-f]{16}", h):
        raise ValueError(f"invalid shape hash: {h}")
    root = os.path.dirname(shapes_dir) if shapes_dir else folder
    path = os.path.join(root, "mesh", f"{h}-q{quality}.bin")
    try:
        return _read_local_mesh(_read_bytes(path))
    except (OSError, ValueError, KeyError, struct.error):
        if cached_only:
            return None
    shape = _read_shape(folder, h, shapes_dir)
    blob = _local_mesh_blob(shape, 2 ** (quality / 4) / 1000)
    _write_mesh_cache(path, blob)
    return _read_local_mesh(blob)


def _read_ahead(folder, hashes, quality, shapes_dir):
    """The meshes that are not in memory yet, read side by side: the first opening of a file just written takes 6 to 20 ms on Windows
    (the virus scanner looks at it), one after another a second for the 47 of a wider window. What cannot be read is left to _pack."""
    if MESH_MEMO is None:
        return
    with _MEMO_LOCK:
        new = [h for h in hashes if (h, quality) not in MESH_MEMO]
    if len(new) > 1:
        with ThreadPoolExecutor(16) as ex:
            list(ex.map(lambda h: _shape_mesh(folder, h, quality, True, shapes_dir), new))


PACKED = OrderedDict()   # tag -> the ids of the meshes a pack held (the last few): what the page that names it has
PACKED_MAX = 8


def _pack(folder, cached_only, shapes_dir, have=None):
    """Pack v2: every solid's mesh once (in its shape's frame) + the parts placing it (3x4 matrix, colours). The
    browser places the copies itself (app.js unpackMesh): a model of many equal parts sends each mesh once.
    `have`: the tag of the pack the page holds: its meshes are only named (a wider window of a house sent 21 MB for 1). A tag that is
    not known here gets everything."""
    short = os.environ.get("CAD4AI_SHORT_PACK") != "0"
    known = PACKED.get(have) if have and short else None
    man = _model_manifest(folder)
    instances = list(_named_instances(man))
    quality = man["mesh_q"] if "mesh_q" in man else _mesh_quality(instances)   # mesh_q: a live view (live.py)
    if short:
        _read_ahead(folder, {i["shape"] for i, _, _ in instances}, quality, shapes_dir)
    meshes = {}
    heads, faces, arrays, parts = [], [], [], []
    for ins, shape, names in instances:
        h = ins["shape"]
        if h not in meshes:
            local = _shape_mesh(folder, h, quality, cached_only, shapes_dir)
            if local is None:
                return None
            ids = []
            for k, (head, positions, normals, index) in enumerate(local):
                ids.append(len(heads))
                # id: the same mesh in the next pack has the same id, so the page keeps what it made of it
                mid = f"{h}-{quality}-{k}"
                if known and mid in known:      # the page has its arrays and its faces
                    heads.append({"id": mid, "have": 1})
                else:
                    heads.append({"id": mid, "np": head["np"], "nn": head["nn"], "ni": head["ni"],
                                  "fr": [[first, last] for first, last, _ in head["fr"]]})
                    arrays.extend((positions.astype("<f4").tobytes(), normals.astype("<f4").tobytes(), index))
                faces.append(head["fr"])
                th = shape.get("threads")
                found = [[j, *th[f]] for j, (_, _, f) in enumerate(head["fr"]) if f in th] if th else None
                if found:
                    heads[-1]["th"] = found     # [face range, pitch, r, start, axis, length] in the shape's frame
            meshes[h] = ids
        ids = meshes[h]
        if len(ids) != len(names):
            raise ValueError(f"wrong solid count for shape {h}")
        color = _linear_rgb(ins.get("color"))
        face_colors = ins.get("face_colors", shape.get("face_colors", {}))
        m = [x for row in ins["m"] for x in row]
        for name, mi in zip(names, ids):
            fc = [_linear_rgb(face_colors.get(f)) for _, _, f in faces[mi]] if face_colors else ()
            parts.append({"name": name, "path": list(ins.get("path") or []), "color": color, "mesh": mi, "m": m,
                          "fc": fc if any(fc) else None})
    # Hide the common enclosing assembly in the parts tree, as for the browser's STEP reader.
    common = list(os.path.commonprefix([part["path"] for part in parts])) if parts else []
    for part in parts:
        part["path"] = part["path"][len(common):]
    ids = frozenset(hd["id"] for hd in heads)
    tag = hashlib.sha1("|".join(sorted(ids)).encode()).hexdigest()[:16]
    with _MEMO_LOCK:
        PACKED[tag] = ids
        PACKED.move_to_end(tag)
        while len(PACKED) > PACKED_MAX:
            PACKED.popitem(last=False)
    return _mesh_blob({"v": 2, "tag": tag, "meshes": heads, "parts": parts}, arrays)


def expand_pack(blob):
    """A v2 pack as the v1 pack it stands for (one mesh per part, placed): what app.js unpackMeshV2 makes of it."""
    import numpy as np
    size, = struct.unpack_from("<I", blob)
    head = json.loads(blob[4:4 + size])
    if head["v"] != 2:
        return blob
    o, meshes = 4 + size + (-size % 4), []
    for h in head["meshes"]:
        pos = np.frombuffer(blob, "<f4", count=h["np"], offset=o).reshape(-1, 3)
        o += 4 * h["np"]
        nor = np.frombuffer(blob, "<f4", count=h["nn"], offset=o).reshape(-1, 3)
        o += 4 * h["nn"]
        idx = blob[o:o + 4 * h["ni"]]
        o += 4 * h["ni"]
        meshes.append((h, pos, nor, idx))
    parts, arrays = [], []
    for p in head["parts"]:
        h, pos, nor, idx = meshes[p["mesh"]]
        m = np.asarray(p["m"], dtype=float).reshape(3, 4)
        fc = p.get("fc") or [None] * len(h["fr"])
        parts.append({"np": h["np"], "nn": h["nn"], "ni": h["ni"], "name": p["name"], "path": p["path"],
                      "color": p["color"], "fr": [[a, b, c] for (a, b), c in zip(h["fr"], fc)]})
        arrays.extend(((pos @ m[:, :3].T + m[:, 3]).astype("<f4").tobytes(), (nor @ m[:, :3].T).astype("<f4").tobytes(), idx))
    return _mesh_blob({"v": 1, "parts": parts}, arrays)


def pack(path, *, cached_only=False, shapes_dir=None, have=None):
    """Build the browser's v1 mesh pack. History can supply a shared shapes_dir beside its mesh cache. `have`: see _pack.

    The cache-only path never imports OCCT and returns None on a miss.
    """
    folder = folder_of(path)
    try:
        return _pack(folder, cached_only, shapes_dir, have)
    except FileNotFoundError:
        # A save can replace the manifest and prune an old shape while the pack is reading it.
        return _pack(folder, cached_only, shapes_dir, have)


def prebuilt_pack_path(path):
    """The portable browser pack for this exact manifest, readable with the Python standard library."""
    folder = folder_of(path)
    manifest = _patient(_read_bytes, os.path.join(folder, MANIFEST))
    version = hashlib.sha256(manifest).hexdigest()[:16]
    return os.path.join(folder, "mesh", f"view-{version}.bin")


# ---------------------------------------------------------------- STEP conversion

def _step_leaves(step, stem):
    """The leaves of a STEP read into XCAF, walked as the STEP read (core._load before F1) always walked it: names by
    `leaf_name` (the label's, else its shape's), enclosing assembly names as the path, placements, shape reuse (one
    shape per part label). Colours as stepcolors.read_colors gives them: the instance's own, else its shape's, else
    a coloured solid of a multi-solid part, else the enclosing assembly's; coloured face / solid sub-labels become
    face colours (a coloured face alone does not colour the part)."""
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Quantity import Quantity_Color, Quantity_TypeOfColor
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDF import TDF_Label, TDF_LabelSequence
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    rd = STEPCAFControl_Reader()
    rd.SetColorMode(True)
    rd.SetNameMode(True)
    if rd.ReadFile(step) != IFSelect_RetDone or not rd.Transfer(doc):
        raise RuntimeError(f"cannot read STEP {step}")
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    types = (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen)
    srgb = Quantity_TypeOfColor.Quantity_TOC_sRGB  # the manifest keeps colours as cq.Color gives them (sRGB)

    def name(lab):
        a = TDataStd_Name()
        return a.Get().ToExtString() if lab.FindAttribute(TDataStd_Name.GetID_s(), a) else ""

    def colour(lab):
        c = Quantity_Color()
        for t in types:
            if ct.GetColor_s(lab, t, c):
                return c.Values(srgb)
        return None

    def shape_colour(lab):
        """Colour bound to the label's located shape (how some readers store instance colours); a search through the
        document, so only asked when no label has a colour (1 s of the router's 1.3 s walk otherwise)."""
        c, shp = Quantity_Color(), st.GetShape_s(lab)
        if not shp.IsNull():
            for t in types:
                if ct.GetColor(shp, t, c):
                    return c.Values(srgb)
        return None

    protos, out, n = {}, [], [0]

    def proto(ref):
        """(shape, coloured sub-shapes, colour of a coloured solid, solid count) of a part label, once per label."""
        k = ref.Tag()
        if k not in protos:
            seq = TDF_LabelSequence()
            st.GetSubShapes_s(ref, seq)
            subs = []
            for i in range(1, seq.Length() + 1):
                c = colour(seq.Value(i))
                if c:
                    subs.append((st.GetShape_s(seq.Value(i)), c))
            shp = st.GetShape_s(ref)
            # a face colour (thread ring) is not the part's colour: it stays a face colour
            protos[k] = (shp, subs, next((c for s, c in subs if s.ShapeType() != TopAbs_FACE), None),
                         len(core.solids_of(shp)))
        return protos[k]

    def walk(lab, loc, path, inherited):
        ref = lab
        if st.IsReference_s(lab):
            ref = TDF_Label()
            st.GetReferredShape_s(lab, ref)
            loc = loc.Multiplied(st.GetLocation_s(lab))
        nm = leaf_name((name(lab), name(ref)), path, n[0], stem)
        col = colour(lab) or colour(ref) or shape_colour(lab) or shape_colour(ref)
        if st.IsAssembly_s(ref):
            seq = TDF_LabelSequence()
            st.GetComponents_s(ref, seq)
            for i in range(1, seq.Length() + 1):
                walk(seq.Value(i), loc, path + [nm], col or inherited)
            return
        shp, subs, solid_col, k = proto(ref)
        out.append({"name": nm, "shape": shp, "loc": loc, "color": col or solid_col or inherited, "subs": subs,
                    "path": path})
        n[0] += k

    roots = TDF_LabelSequence()
    st.GetFreeShapes(roots)
    for i in range(1, roots.Length() + 1):
        walk(roots.Value(i), TopLoc_Location(), [], None)
    return out


def _complete(folder):
    """A model folder whose manifest and every shape it names are in place."""
    try:
        m = read_manifest(folder)
    except (OSError, ValueError):
        return False
    sdir = os.path.join(folder, "shapes")
    return m.get("v") == 1 and all(os.path.isfile(os.path.join(sdir, h + ".brep")) for h in m.get("shapes") or {})


def from_step(step, *, cached_only=False, cache=None):
    """The native model of a STEP, converted once per file version (and converter code) into
    CACHE/native/<model key>-<version key>/<stem>.cad4ai; the conversions of older versions of that STEP are removed.
    Several processes at once (hook job, viewer, CLI): the first converts under a lock file, the others wait and take
    its folder (a crashed converter's lock is taken over after 2 min). Correctness does not rest on the lock: the
    manifest, written last and atomically, makes a folder complete, and shape files are content-addressed, so two
    writers of one version write the same files. Side files stay next to the STEP (core.load passes it as `side`).
    With cached_only, return None if this STEP version has no complete native conversion. Give a preview's
    temporary cache folder for ephemeral inputs."""
    step = os.path.abspath(step)
    stem = os.path.splitext(os.path.basename(step))[0]
    mk = core.model_key(step)
    unit = mk + "-" + hashlib.sha1(f"{core.geometry_key(step)}|{core.module_version(__name__)}".encode()).hexdigest()[:16]
    root = os.path.join(core.CACHE, "native") if cache is None else cache
    folder = os.path.join(root, unit, stem + EXT)
    if _complete(folder):
        return folder
    if cached_only:
        return None
    os.makedirs(root, exist_ok=True)
    lk = os.path.join(root, unit + ".lock")
    fd, done = core.lock(lk, lambda: folder if _complete(folder) else None, stale=120)
    if done:
        return done
    try:
        older = [os.path.join(root, d) for d in os.listdir(root)  # conversions of older versions of this STEP
                 if d.startswith(mk + "-") and d != unit and os.path.isdir(os.path.join(root, d))]
        if not _complete(folder):
            known = {}
            for d in older:  # the shapes they measured: an edit measures only what it changed
                try:
                    known.update(read_manifest(os.path.join(d, stem + EXT)).get("shapes") or {})
                except (OSError, ValueError, AttributeError):
                    pass
            shapes = _write(folder, stem, _step_leaves(step, stem), source={"step": step}, known=known)
            STATS["converted"] += 1
            _FRESH.clear()
            _FRESH[folder_of(folder)] = shapes
        for d in older:
            core.remove_models(d)
    finally:
        core.unlock(fd, lk)
    return folder


# ---------------------------------------------------------------- STEP exports of model scripts save native

_VIEWER = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))  # plugin's viewer/ (or ~/.CAD4Ai/lib)
_BYPASS = [0]
_DONE = [False]


def _inside(path, root):
    try:
        a, b = os.path.normcase(os.path.realpath(path)), os.path.normcase(root)
        return os.path.commonpath([a, b]) == b
    except ValueError:
        return False


_RUN_REDIRECT = None  # the warm runner starts each script before it imports cadtools


def redirect_active():
    """Checked at call time. Off for write_step, with CAD4AI_STEP=1, and when the running __main__ script is one of the
    plugin's own tools / tests (inside viewer/); a model script (also run by runpy) or python -c: on."""
    if _BYPASS[0] or _RUN_REDIRECT is False or os.environ.get("CAD4AI_STEP") == "1":
        return False
    f = getattr(sys.modules.get("__main__"), "__file__", None)
    return not (f and _inside(f, _VIEWER))


def _as_obj(obj):
    import cadquery as cq
    if isinstance(obj, (cq.Assembly, cq.Workplane, cq.Shape)):
        return obj
    return cq.Compound.makeCompound([s for s in obj if isinstance(s, cq.Shape)])


def _redirected(path, et):
    """None: not ours; else the path to save to."""
    p = str(path)
    ext = os.path.splitext(p)[1].lower()
    if ext == EXT:
        return p
    if ext in (".step", ".stp") and (et is None or str(et).upper() == "STEP") and redirect_active():
        return p
    return None


def _say(folder):
    print(f"[CAD4Ai] saved {os.path.basename(folder)} (native model; STEP via the viewer's Export menu)", flush=True)


def install_redirect():
    """Idempotent: STEP exports (and .cad4ai targets) of CadQuery objects save the native model instead."""
    if _DONE[0]:
        return
    import cadquery as cq
    from cadquery import exporters as exs
    _DONE[0] = True

    def fn_wrap(orig):
        def export(w, fname, exportType=None, *a, **k):
            t = _redirected(fname, exportType)
            if t is None:
                return orig(w, fname, exportType, *a, **k)
            _say(save(_as_obj(w), t))
        return export

    def meth_wrap(orig, kind):
        def g(self, path, *a, **k):
            et = k.get("exportType", a[0] if a and kind == "assy" else None)
            t = _redirected(path, et)
            if t is None:
                return orig(self, path, *a, **k)
            _say(save(self, t))
            return self
        return g

    def step_wrap(orig):
        def g(self, fileName, *a, **k):
            t = _redirected(fileName, "STEP")
            if t is None:
                return orig(self, fileName, *a, **k)
            _say(save(self, t))
            from OCP.IFSelect import IFSelect_RetDone
            return IFSelect_RetDone
        return g

    f = fn_wrap(exs.export)
    exs.export = f
    cq.exporters.export = f
    for mod in (sys.modules.get("cadquery.occ_impl.exporters"),):
        if mod is not None:
            mod.export = f
    for n in ("save", "export"):
        setattr(cq.Assembly, n, meth_wrap(getattr(cq.Assembly, n), "assy"))
    if hasattr(cq.Workplane, "export"):
        cq.Workplane.export = meth_wrap(cq.Workplane.export, "wp")
    cq.Shape.exportStep = step_wrap(cq.Shape.exportStep)


def to_roots(path):
    """The model folder as a list of cq.Assembly (one per free root) that export the STEP 0.39 wrote: one part object per shape hash reused by all
    its instances (shared representations in the STEP), a nested assembly per `path` level with the real names, the
    instance's placement, colour and face colours. Instances are walked in manifest order; a new assembly node starts
    wherever the path leaves and re-enters a name, so the order (and the ~k numbering of repeated names) is kept."""
    import cadquery as cq
    from OCP.TopoDS import TopoDS_Iterator
    folder = folder_of(path)
    m = read_manifest(folder)
    if m.get("format") != "cad4ai" or m.get("v") != 1:
        raise ValueError(f"{folder}: not a CAD4Ai model of format v1")
    parts = {}  # h -> (Workplane of the shape's solids, its faces by index)

    def part(h):
        if h not in parts:
            shp = _read_shape(folder, h)
            it, kids = TopoDS_Iterator(shp), []
            while it.More():
                kids.append(cq.Shape.cast(it.Value()))
                it.Next()
            top = [cq.Shape.cast(shp)] if int(shp.ShapeType()) > 0 or not kids else kids  # a compound: its members
            fm = _face_map(shp)
            parts[h] = (cq.Workplane("XY").newObject(top), [cq.Face(fm.FindKey(i)) for i in range(1, fm.Extent() + 1)])
        return parts[h]

    def location(mx):
        from OCP.gp import gp_Trsf
        from OCP.TopLoc import TopLoc_Location
        t = gp_Trsf()
        t.SetValues(*mx[0], *mx[1], *mx[2])
        return cq.Location(TopLoc_Location(t))

    stem = m.get("name") or os.path.splitext(os.path.basename(folder))[0]
    if not m["instances"]:
        raise ValueError(f"{folder}: no instances")
    roots = []  # free roots, each {"name", "kids"}: a STEP with several free shapes has several
    stack = []  # open assembly nodes of the current root, root first
    for ins in m["instances"]:
        names = list(ins.get("path") or []) or [stack[0]["name"] if stack else stem]
        if not stack or stack[0]["name"] != names[0]:  # another root: its first path element is kept
            stack = [{"name": names[0], "kids": []}]
            roots.append(stack[0])
        k = 1
        while k < len(stack) and k < len(names) and stack[k]["name"] == names[k]:
            k += 1
        del stack[k:]
        for nm in names[k:]:
            node = {"name": nm, "kids": []}
            stack[-1]["kids"].append(node)
            stack.append(node)
        stack[-1]["kids"].append(ins)

    def build(node):  # bottom-up: cq.Assembly.add(assembly) copies what it is given
        asm = cq.Assembly(name=node["name"])
        for kid in node["kids"]:
            if "kids" in kid:
                asm.add(build(kid))
                continue
            wp, faces = part(kid["shape"])
            fc = kid.get("face_colors", m["shapes"][kid["shape"]].get("face_colors")) or {}
            rgb = kid.get("color")
            asm.add(wp, name=kid["name"], loc=location(kid["m"]), color=cq.Color(*rgb) if rgb else None)
            for i, c in fc.items():
                asm.children[-1].addSubshape(faces[int(i)], color=cq.Color(*c))
        return asm
    out = []
    for r in roots:
        parts.clear()  # roots are separate documents in the STEP writer: a shape shared by two of them (one TShape)
        out.append(build(r))  # is written once and the second root loses its styles, so each root reads its own
    return out


def to_assembly(path):
    """The model as one cq.Assembly. A model with several free roots (a STEP with several free shapes) gets a top
    assembly named after the model that holds them; write_step keeps the roots free instead (`to_roots`)."""
    import cadquery as cq
    roots = to_roots(path)
    if len(roots) == 1:
        return roots[0]
    top = cq.Assembly(name=read_manifest(path).get("name") or os.path.splitext(os.path.basename(folder_of(path)))[0])
    for r in roots:
        top.add(r)
    return top


def _write_roots(roots, out):
    """One STEP with several free root assemblies: each root through CadQuery's CAF builder into one STEP writer (the
    settings of Assembly.export, so every root is written as 0.39 wrote a single one)."""
    from cadquery.occ_impl.assembly import toCAF
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Interface import Interface_Static
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_StepModelType
    from OCP.XSControl import XSControl_WorkSession
    w = STEPCAFControl_Writer(XSControl_WorkSession(), False)
    w.SetColorMode(True)
    w.SetLayerMode(True)
    w.SetNameMode(True)
    Interface_Static.SetIVal_s("write.surfacecurve.mode", 1)
    Interface_Static.SetIVal_s("write.precision.mode", 0)
    Interface_Static.SetIVal_s("write.stepcaf.subshapes.name", 1)
    Interface_Static.SetCVal_s("xstep.cascade.unit", "MM")
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    docs = []  # alive until Write: a freed document's shape addresses are reused and the writer would take a later
    for r in roots:  # root's shapes for the earlier ones' (the second root vanishes from the file)
        docs.append(toCAF(r, True)[1])
        w.Transfer(docs[-1], STEPControl_StepModelType.STEPControl_AsIs)
    if w.Write(out) != IFSelect_RetDone:
        raise RuntimeError("STEP writer failed")


def write_step(obj, out):
    """A real STEP of a CadQuery object or of a model folder (no native redirect; the sandbox's CAD4AI_OUT rewrite
    still applies)."""
    import cadquery as cq
    if isinstance(obj, str):
        m = read_manifest(obj)
        one = m["instances"][0] if len(m["instances"]) == 1 else {}
        if one and not one.get("path") and one["m"] == IDENTITY and not one.get("color") and not one.get("face_colors")                 and not m["shapes"][one["shape"]].get("face_colors"):
            obj = cq.Shape.cast(_read_shape(folder_of(obj), one["shape"]))  # a lone shape: a STEP without assembly
        else:
            obj = to_roots(obj)
            obj = obj[0] if len(obj) == 1 else obj
    _BYPASS[0] += 1
    try:
        if isinstance(obj, list) and obj and isinstance(obj[0], cq.Assembly):
            _write_roots(obj, out)
        elif isinstance(obj, cq.Assembly):
            obj.export(out, "STEP")
        else:
            cq.exporters.export(_as_obj(obj), out, "STEP")
    finally:
        _BYPASS[0] -= 1
    return out
