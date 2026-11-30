"""Native model format: a folder <name>.cad4ai/ = manifest.json (placed instances) + shapes/<h>.brep (each unique
shape once, at identity placement; h = sha1 of its BREP text). Plain OCC BREP and JSON, readable without CAD4Ai.

An instance is one leaf of the assembly as its STEP has it (a node's shapes as one compound); `load` expands it into
named solids exactly as the STEP read does (core.add_leaf). Face colours are keyed by the face's 0-based index in
TopExp.MapShapes(shape, FACE) order (= TopExp_Explorer order without repeats) of the stored shape.
"""
import hashlib
import io
import json
import math
import os
import sys
import time

from . import core

EXT = ".cad4ai"
MANIFEST = "manifest.json"
IDENTITY = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]]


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


def _patient(fn, *a):
    """fn(*a), waiting out a Windows sharing violation while another process has the file open."""
    for k in range(50):
        try:
            return fn(*a)
        except PermissionError:
            if k == 49:
                raise
            time.sleep(0.1)


def _read_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _read_bytes(p):
    with open(p, "rb") as f:
        return f.read()


def read_manifest(path):
    return _patient(_read_json, os.path.join(folder_of(path), MANIFEST))


# ---------------------------------------------------------------- save

def save(obj, path):
    """Write a cq.Assembly / Workplane / Shape as the native model `path` (.cad4ai; a .step / .stp target becomes
    <stem>.cad4ai beside it). Returns the folder."""
    folder = folder_of(path)
    if not folder.lower().endswith(EXT):
        raise ValueError(f"a native model is a {EXT} folder (or a .step / .stp target): {path}")
    stem = os.path.splitext(os.path.basename(folder))[0]
    _write(folder, stem, _leaves(obj, stem))
    return folder


def _leaves(obj, stem):
    """The leaves of a model as its STEP export has them: name, shape at identity (a node's shapes as one compound),
    world placement, colour, sub-shape colours [(subshape, colour)], names of the enclosing assemblies."""
    import cadquery as cq
    from OCP.TopLoc import TopLoc_Location
    if isinstance(obj, (cq.Workplane, cq.Shape)):
        shapes = obj.vals() if isinstance(obj, cq.Workplane) else [obj]
        comp = cq.Compound.makeCompound([s for s in shapes if isinstance(s, cq.Shape)]).wrapped
        return [{"name": stem, "shape": comp, "loc": TopLoc_Location(), "color": None, "subs": [], "path": []}]
    if not isinstance(obj, cq.Assembly):
        raise TypeError(f"cannot save {type(obj).__name__} as a model")
    out, comps = [], {}

    def walk(node, loc, path):
        loc = loc * node.loc
        if node.obj is not None and node.shapes:
            k = id(node.obj)
            if k not in comps:  # one compound per part object: its copies share the shape (and its hash)
                comps[k] = (node.obj, cq.Compound.makeCompound(node.shapes).wrapped)
            out.append({"name": f"{node.name}_part" if node.children else node.name, "shape": comps[k][1],
                        "loc": loc.wrapped, "color": node.color,
                        "subs": [(s.wrapped, c) for s, c in node._subshape_colors.items()],
                        # a node with own shape and children holds it as "<name>_part"; a lone root part sits in an
                        # assembly named after the file, as in its STEP
                        "path": path + [node.name] if node.children else (path or [stem])})
        for ch in node.children:
            walk(ch, loc, path + [node.name])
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
    """Write the shape as shapes/<h>.brep unless that file exists; returns h. BREP version 1 without triangles: read
    by every OCC version, and its text does not change when the shape has been meshed (version 3 text does)."""
    from OCP.BRepTools import BRepTools
    from OCP.TopTools import TopTools_FormatVersion
    buf = io.BytesIO()
    BRepTools.Write_s(shape, buf, False, False, TopTools_FormatVersion.TopTools_FormatVersion_VERSION_1)
    data = buf.getvalue()
    h = hashlib.sha1(data).hexdigest()[:16]
    p = os.path.join(sdir, h + ".brep")
    if not os.path.isfile(p):
        tmp = f"{p}.{os.getpid()}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        _patient(os.replace, tmp, p)
    return h


PROPS = ("solids", "faces", "vol", "area", "com", "bbox")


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


def _source(folder):
    main = getattr(sys.modules.get("__main__"), "__file__", None)
    if not main:
        return {}
    try:
        rel = os.path.relpath(os.path.abspath(main), os.path.dirname(os.path.abspath(folder)))
    except ValueError:  # another drive
        rel = os.path.abspath(main)
    return {"script": rel.replace(os.sep, "/")}


def _write(folder, name, leaves):
    """New shapes first, then the manifest (atomic: the commit point of the save), then prune unused shapes and
    meshes; a reader of the previous manifest that finds its shape gone reads the new one. A shape the previous
    manifest already has (same h = same BREP text) keeps its measured properties: a re-save measures only what
    changed."""
    sdir = os.path.join(folder, "shapes")
    os.makedirs(sdir, exist_ok=True)
    try:
        prev = read_manifest(folder)
        prev = prev.get("shapes", {}) if prev.get("v") == 1 else {}
    except (OSError, ValueError, AttributeError):
        prev = {}
    shapes, instances, done = {}, [], {}
    for lf in leaves:
        shp = lf["shape"]
        if id(shp) not in done:
            fmap = _face_map(shp)
            h = _put_shape(sdir, shp)
            if h not in shapes:
                e = prev.get(h)
                ok = isinstance(e, dict) and all(k in e for k in PROPS)
                shapes[h] = {k: e[k] for k in PROPS} if ok else _shape_entry(shp, fmap)
            done[id(shp)] = (shp, h, fmap)  # the shape is kept so its id is not reused meanwhile
        _, h, fmap = done[id(shp)]
        fc = _face_colors(fmap, lf["subs"])
        shapes[h].setdefault("face_colors", fc)  # the shape's colours are its first instance's
        ins = {"name": lf["name"], "shape": h, "m": _matrix(lf["loc"]), "color": _rgb(lf["color"]), "path": lf["path"]}
        if fc != shapes[h]["face_colors"]:
            ins["face_colors"] = fc
        instances.append(ins)
    man = {"format": "cad4ai", "v": 1, "name": name, "units": "mm", "saved": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "plugin": _plugin_version(), "source": _source(folder), "shapes": shapes, "instances": instances}
    tmp = os.path.join(folder, f"{MANIFEST}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, separators=(",", ":"))
    _patient(os.replace, tmp, os.path.join(folder, MANIFEST))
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


# ---------------------------------------------------------------- load

def _read_shape(folder, h):
    from OCP.BRep import BRep_Builder
    from OCP.BRepTools import BRepTools
    from OCP.TopoDS import TopoDS_Shape
    p = os.path.join(folder, "shapes", h + ".brep")
    s = TopoDS_Shape()
    BRepTools.Read_s(s, io.BytesIO(_patient(_read_bytes, p)), BRep_Builder())
    if s.IsNull():
        raise ValueError(f"cannot read shape {p}")
    return s


def _mkey(m):
    return ",".join(repr(round(x, 6) + 0.0) for row in m for x in row)


def load(path):
    """Native model -> list[core.Inst]: solids placed in the assembly, named as the STEP read names them, `fp` =
    shape hash + rounded matrix (no measuring), `info` from <name>.parts.json beside the folder."""
    from OCP.gp import gp_Trsf
    from OCP.TopLoc import TopLoc_Location
    folder = folder_of(path)
    for retry in (False, True):
        m = read_manifest(folder)
        if m.get("format") != "cad4ai" or m.get("v") != 1:
            raise ValueError(f"{folder}: not a CAD4Ai model of format v1 (format {m.get('format')!r}, v {m.get('v')!r};"
                             f" a newer v is from a newer CAD4Ai)")
        try:
            shapes = {h: _read_shape(folder, h) for h in dict.fromkeys(i["shape"] for i in m["instances"])}
            break
        except FileNotFoundError:
            if retry:
                raise
            # a re-save pruned a shape of the manifest just read; its new manifest is already in place
    info = core.parts_info(folder)
    out, used = [], {}
    for ins in m["instances"]:
        h, mx = ins["shape"], ins["m"]
        shp = shapes[h]
        if mx != IDENTITY:
            t = gp_Trsf()
            t.SetValues(*mx[0], *mx[1], *mx[2])
            shp = shp.Moved(TopLoc_Location(t))
        core.add_leaf(out, used, info, ins["name"], shp, h, "/".join(ins.get("path") or []), f"{h}|{_mkey(mx)}")
    return out
