"""A .cad4ai model as SolidCraft design files.

    write_parts(model, folder) -> {"files": [...], "changed": [...], "removed": [...], ...}

`folder` (<model>_sc/) gets parts/<chunk>.sc, one design per chunk of sub-assemblies, and bridge.json with the state.
A .sc file is a ZIP: container.json, document.json (the parametric document) and blobs/<sha256>.step.

Rules found by measuring (docs/research/2026-12-12-solidcraft.md):
- Ids are permanent. SolidCraft keeps notes, colours, exploded views and joints by the numbers inside the linked
  design, so every component / occurrence / feature keeps the number its name got first (bridge.json "ids").
- One STEP per shape, cached by the shape's hash: a rebuild converts only new shapes.
- A chunk whose content did not change is not rewritten, so SolidCraft does not read it again.
- SolidCraft checks every imported shape once and a link waits for it, so a shape with very many faces goes into a
  chunk of its own and does not hold up the parts beside it."""
import hashlib
import io
import json
import os
import re
import zipfile

from .. import core, fsutil, native
from . import motion, records

FORMAT = "solidcraft/89"          # document format written; a newer SolidCraft migrates it when it opens the file
STEP_CACHE = os.path.join(core.CACHE, "sc_step")
CHUNK_PARTS = 200                 # a model with more instances is split into several parts files
ROOM = 40                         # parts in one of those files: SolidCraft reads a changed file again as a whole, in
                                  # 1.2 s + 5..60 ms per part (381 parts of a terrace: 7 s, 765 of the wiring: 23 s)
INLINE = 800                      # STEP files written one after another (17 ms each); more of them on all cores, where
                                  # every process first loads the CAD kernel (~15 s together)
HEAVY_FACES = 400               # a shape with more faces gets a chunk of its own
IDENT = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
STATE = "bridge.json"
NO_STEP = f"blobs/{hashlib.sha256(b'').hexdigest()}.step"   # how SolidCraft stores "no STEP text" beside records


def sc_folder(model):
    """<dir>/<name>_sc beside the model folder."""
    f = os.path.abspath(native.folder_of(model))   # SolidCraft runs in another folder: never a relative path
    return os.path.splitext(f)[0] + "_sc"


def read_state(folder):
    try:
        with open(os.path.join(folder, STATE), encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(folder, state):
    fsutil.atomic_write(os.path.join(folder, STATE), json.dumps(state, ensure_ascii=False, separators=(",", ":")))


# ---------------------------------------------------------------- one STEP per shape

def _step_key(h, colours):
    """Cache name of a shape's STEP: face colours are written into the file, so they are a part of it."""
    if not colours:
        return h
    # ("f1": up to 3.2.0 the colour was on the face before the right one, and such files are still in the cache)
    return h + "-f1" + hashlib.sha1(json.dumps(colours, sort_keys=True).encode()).hexdigest()[:8]


def _without_offsets(raw):
    """The shape with its offset surfaces (a shell's inner walls) as B-splines: SolidCraft's fast reader leaves such
    faces out. Planes, cylinders and the rest stay what they are, so holes still measure as holes. Fitted within
    0.001 mm: the exact conversion of one remote-control shell gave a 22 MB STEP (28 s to read), this one 1.5 MB (12 s)."""
    from OCP.BRep import BRep_Tool
    from OCP.GeomAbs import GeomAbs_C1
    from OCP.ShapeCustom import ShapeCustom, ShapeCustom_RestrictionParameters
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    it = TopExp_Explorer(raw, TopAbs_FACE)
    while it.More():
        if "Offset" in BRep_Tool.Surface_s(TopoDS.Face_s(it.Current())).DynamicType().Name():
            p = ShapeCustom_RestrictionParameters()
            p.ConvertOffsetSurf = True
            return ShapeCustom.BSplineRestriction_s(raw, 1e-3, 1e-3, 8, 200, GeomAbs_C1, GeomAbs_C1, True, True, p)
        it.Next()
    return raw


def _make_step(job):
    folder, h, key, colours, rgb, solid = job
    import cadquery as cq
    out = os.path.join(STEP_CACHE, key + ".step")
    os.makedirs(STEP_CACHE, exist_ok=True)
    raw = native._read_shape(folder, h)
    if solid is not None:
        raw = core.solids_of(raw)[solid]
    plain = raw if colours else _without_offsets(raw)   # (coloured faces are found by their index in the stored shape)
    shape = cq.Shape.cast(plain)
    if plain is not raw or solid is not None:   # the volume to check against: the stored one is of the whole shape, and
        from OCP.BRepGProp import BRepGProp     # up to 2 % off on a shell (OCCT's plain integration of offset surfaces)
        from OCP.GProp import GProp_GProps
        g = GProp_GProps()
        BRepGProp.VolumeProperties_s(plain, g, 1e-5)
        fsutil.atomic_write(os.path.join(STEP_CACHE, key + ".vol"), repr(g.Mass()))
    tmp = f"{out}.{os.getpid()}.step"
    try:
        if colours:   # coloured faces travel inside the STEP; SolidCraft reads them as the import's own colours
            fmap = native._face_map(raw)
            a = cq.Assembly(name=h)
            a.add(cq.Workplane("XY").newObject([shape]), name="part", color=cq.Color(*rgb) if rgb else None)
            for i, c in colours.items():
                a.children[-1].addSubshape(cq.Face(fmap.FindKey(int(i) + 1)), color=cq.Color(*c))
            native.write_step(a, tmp)
        else:
            native.write_step(cq.Workplane("XY").newObject([shape]), tmp)
        fsutil.patient(os.replace, tmp, out)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return key


def _merge(job):
    """Rewrite the shape's STEP with the faces and edges that lie on one surface / curve merged. False when that was
    done before, or the volume would change."""
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    import cadquery as cq
    folder, h, key, _, _, solid = job
    done = os.path.join(STEP_CACHE, key + ".merged")
    if os.path.exists(done):
        return False
    fsutil.atomic_write(done, "")

    def vol(s):
        g = GProp_GProps()
        BRepGProp.VolumeProperties_s(s, g, 1e-5)
        return g.Mass()
    raw = native._read_shape(folder, h)
    raw = _without_offsets(core.solids_of(raw)[solid] if solid is not None else raw)
    u = ShapeUpgrade_UnifySameDomain(raw, True, True, False)
    u.Build()
    new = u.Shape()
    if abs(vol(new) - vol(raw)) > 1e-4 * max(1.0, abs(vol(raw))):
        return False
    out = os.path.join(STEP_CACHE, key + ".step")
    tmp = f"{out}.{os.getpid()}.step"
    native.write_step(cq.Workplane("XY").newObject([cq.Shape.cast(new)]), tmp)
    fsutil.patient(os.replace, tmp, out)
    return True


def _volume(key, stored):
    try:
        with open(os.path.join(STEP_CACHE, key + ".vol"), encoding="utf-8") as f:
            return float(f.read())
    except (OSError, ValueError):
        return stored


def _steps(folder, jobs):
    """Make the missing STEP files; many of them on all cores."""
    todo = [j for j in jobs if not os.path.isfile(os.path.join(STEP_CACHE, j[2] + ".step"))]
    if len(todo) > INLINE:
        with core.pool() as ex:
            list(ex.map(_make_step, todo, chunksize=8))
    else:
        for j in todo:
            _make_step(j)
    return len(todo)


# ---------------------------------------------------------------- chunks

def _safe(name):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")[:80] or "part"


def _path(row):
    return tuple(row[0].get("path") or ())


def _label(names):
    return names[0][:-2] if len(names) > 1 else names[0]   # the instance's unique name (SCREW~2), not a solid's


def _key(row):
    return "/".join(_path(row) + (_label(row[2]),))


def _heavy(row):
    return row[1].get("faces", 0) > HEAVY_FACES


def _room():
    return min(ROOM, CHUNK_PARTS)


def _single(rows):
    """A small model that does not move stays one file."""
    return len(rows) <= CHUNK_PARTS and 0 < sum(not _heavy(r) for r in rows) and sum(map(_heavy, rows)) <= 3


def _split_groups(rows, name, group):
    """`_split` of what stands still and of every group that moves together: [(chunk name, path, group or None, rows)]."""
    by = {}
    for r in rows:
        by.setdefault(group.get(_label(r[2])), []).append(r)
    for g in sorted(by, key=lambda g: g is not None):   # (stable: what stands still first)
        for title, top, rs in _split(by[g], g or name):
            yield (title if g in (None, title) or _heavy(rs[0]) else f"{g} - {title}"), top, g, rs


def _split(rows, name):
    """[(chunk name, path the chunk stands for, rows)], by sub-assembly and at most ROOM parts each; small
    neighbours share a chunk of their parent. A shape with very many faces is alone."""
    out, room = [], _room()

    def pack(title, top, groups):
        box = []
        for g in groups + [None]:
            if box and (g is None or len(box) + len(g) > room):
                out.append((title, top, box))
                box = []
            box = box + (g or [])
            while len(box) > room:
                out.append((title, top, box[:room]))
                box = box[room:]

    def split(rows, top, title):
        groups = {}
        for r in rows:
            p = _path(r)
            groups.setdefault(p[len(top)] if len(p) > len(top) else None, []).append(r)
        if len(groups) == 1 and None not in groups:   # one sub-assembly holds it all (the model's own top): no name
            split(rows, top + (next(iter(groups)),), title)
        elif len(rows) <= room or list(groups) == [None]:
            pack(title or name, top, [rows])
        else:
            small = [g for k, g in groups.items() if k is None or len(g) <= room // 2]
            pack(title or name, top, small)
            for k, g in groups.items():
                if not (k is None or len(g) <= room // 2):
                    split(g, top + (k,), f"{title} - {k}" if title else k)
    light = [r for r in rows if not _heavy(r)]
    if light:
        split(light, (), "")
    return out + [(r[2][0], _path(r), [r]) for r in rows if _heavy(r)]


def chunks(manifest, state=None, group=None):
    """[(chunk name, path it stands for, [(instance, shape entry, solid names)])]: which parts file holds which part.

    A part stays in the file it was put into first (state["place"]): its notes and looks in SolidCraft hang on the
    numbers inside that file. Only a new part is placed: into a file of its sub-assembly that has room, else into
    a new one. So nothing else is written or read again when a part comes or goes.
    `group` {part: what it moves with} (motion.plan): a file never mixes two groups, so a joint can take whole files; a
    part that moves with something else than before counts as new."""
    rows, group = list(native._named_instances(manifest)), group or {}
    if not rows:
        raise ValueError("the model has no solids")
    state = {} if state is None else state
    name, place = manifest.get("name") or "model", state.get("place") or {}
    one = next((p for p in place.values() if p.get("single")), None)
    if not group and _single(rows) and (one or not place):
        top = tuple(os.path.commonprefix([_path(r) for r in rows]))
        if one:
            top = tuple(os.path.commonprefix([tuple(one["top"]), top]))
        state["place"] = {name: {"top": list(top), "single": True}}
        return [(name, top, rows)]
    if one:
        place = {}   # grown over one file, or it moves now
    home = {k: n for n, p in place.items() for k in p["parts"]}
    got = {n: [] for n in place}
    new = []
    for r in rows:
        k = _key(r)
        n, g = home.get(k), group.get(_label(r[2]))
        if n is not None and place[n].get("group") != g:
            place[n]["parts"].remove(k)
            n = None
        (new if n is None else got[n]).append(r)
    used = {n.lower() for n in got}
    fresh = {id(r) for r in new}
    for title, top, g, rs in _split_groups(rows, name, group) if new else []:   # of the whole model: the same
        for r in (r for r in rs if id(r) in fresh):                             # sub-assembly, the same name
            n, k = title, 2
            while n.lower() in used and not (n in got and place[n]["top"] == list(top) and len(got[n]) < _room()
                                             and place[n].get("group") == g
                                             and not _heavy(r) and not any(map(_heavy, got[n]))):
                n, k = f"{title} ({k})", k + 1
            if n not in got:
                used.add(n.lower())
                got[n], place[n] = [], {"top": list(top), "parts": [], **({"group": g} if g else {})}
            got[n].append(r)
            place[n]["parts"].append(_key(r))
    state["place"] = place
    return [(n, tuple(place[n]["top"]), rs) for n, rs in got.items() if rs]


# ---------------------------------------------------------------- the document

class _Ids:
    """Permanent numbers by key; one counter per chunk file."""

    def __init__(self, known):
        self.map = dict(known or {})
        self.next = max(self.map.values(), default=0) + 1

    def lift(self, old, new):
        """The chunk stands for `new`, a shorter path than `old`: the same parts have longer keys now."""
        more = "/".join(old[len(new):])
        if more:
            kinds = ("C:", "O:", "F:")
            self.map = {k[:2] + more + "/" + k[2:] if k[:2] in kinds else k: v for k, v in self.map.items()}

    def __call__(self, key):
        if key not in self.map:
            self.map[key] = self.next
            self.next += 1
        return self.map[key]


def _transform(m):
    """Our 3x4 row matrix as SolidCraft's 4x4, column by column."""
    return [[float(m[r][c]) for r in range(3)] + [1.0 if c == 3 else 0.0] for c in range(4)]


def _look(rgb):
    return {"color": [max(0, min(255, round(255 * v))) for v in rgb[:3]], "name": "Custom", "opacity": 1.0}


def document(name, top, rows, ids, blobs_of):
    """document.json of one chunk, which stands for the assembly levels `top`. `blobs_of(instance, its names)` ->
    ([(blob path in the ZIP, the names of its bodies)], colours are in the STEP)."""
    comps, occs, feats, owner, looks, nodes = [], [], [], {}, {}, {}

    def component(key, label, parent, transform, grounded=False):
        c, o = ids("C:" + key), ids("O:" + key)
        comps.append({"id": c, "identification_color_index": len(comps), "name": label, "parent": parent})
        occs.append({"component": c, "grounded": grounded, "id": o, "name": label + ":1", "parent": parent,
                     "transform": transform})
        return c

    def node(path):
        if not path:
            return 0
        if path not in nodes:
            parent = node(path[:-1])
            nodes[path] = component("/".join(path) + "/", path[-1], parent, IDENT, grounded=parent == 0)
        return nodes[path]

    for ins, entry, names in rows:
        path = tuple(ins.get("path") or ())[len(top):]
        label = _label(names)
        key = "/".join(path + (label,))
        c = component(key, label, node(path), _transform(ins["m"]), grounded=not path)
        pieces, coloured = blobs_of(ins, names)
        for n in names:
            owner[n] = c
            if ins.get("color") and not coloured:
                looks[n] = _look(ins["color"])
        for blob, bodies in pieces:
            own = key if bodies[0] == names[0] else key + "#" + bodies[0]
            feats.append({"body_names": bodies, "component": c, "components": [], "file": ins["shape"] + ".step",
                          "id": ids("F:" + own), "made_component": c, "name": bodies[0] if len(pieces) > 1 else label,
                          "step": "", "suppressed": False, "type": "import",
                          **({"records": None, "records_blob": blob, "step_blob": NO_STEP}
                             if blob.endswith(".records") else {"step_blob": blob})})
    doc = {"body_components": owner, "components": comps, "features": feats, "format": FORMAT, "name": name,
           "next_component_color_index": len(comps), "next_id": ids.next, "occurrences": occs, "params": [],
           "units": "mm"}
    if looks:
        doc["appearances"] = {"bodies": looks}
    return doc


def container(doc, blobs):
    """Bytes of the .sc file; the same content gives the same bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        def put(name, data):
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data)
        put("container.json", '{"format":"solidcraft-container/1","generator":{"name":"CAD4Ai"}}')
        put("document.json", json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
        for name in sorted(blobs):
            put(name, blobs[name])
    return buf.getvalue()


def write_parts(model, folder=None):
    """Write the parts of `model` into `folder` (default: <model>_sc). One writer at a time."""
    folder = folder or sc_folder(model)
    with fsutil.locked(folder):
        for retry in (False, True):
            try:
                return _write_parts(os.path.abspath(native.folder_of(model)), folder)
            except FileNotFoundError:   # a re-save pruned a shape of the manifest just read
                if retry:
                    raise


def _jobs(src, manifest, plan):
    """What the parts files need: {id(instance): (keys of its geometry, coloured)} and {key: job of `_make_step`}."""
    steps, jobs = {}, {}
    for _, _, rows in plan:
        for ins, entry, names in rows:
            h = ins["shape"]
            fc = ins.get("face_colors", entry.get("face_colors")) or {}
            rgb = ins.get("color") if fc else None
            key = _step_key(h, [fc, rgb] if fc else None)
            # several solids: one STEP each, the fast reader drops some of them from a common one
            keys = [key] if fc or len(names) == 1 else [f"{h}.{k}" for k in range(len(names))]
            steps[id(ins)] = (keys, bool(fc))
            for k, x in enumerate(keys):
                jobs[x] = (src, h, x, fc, rgb, k if len(keys) > 1 else None)
    return steps, jobs


def _known(state):
    """{key: blob name} of the geometry already converted by the SolidCraft installed now."""
    b = state.get("blobs") or {}
    return b.get("names") or {} if b.get("version") == records.version() else {}


def prepare(src):
    """The STEP files the next `write_parts` will need, made by the process that has just built the model: it has the
    CAD kernel loaded, a process of its own needs 5 s only for that. Many shapes are left to write_parts (all cores)."""
    folder = sc_folder(src)
    manifest, state = native._model_manifest(src), read_state(folder)
    _, jobs = _jobs(src, manifest, [(None, None, list(native._named_instances(manifest)))])
    known = _known(state)
    todo = [j for k, j in jobs.items() if k not in known and not os.path.isfile(os.path.join(STEP_CACHE, k + ".step"))]
    if len(todo) <= INLINE:
        for j in todo:
            _make_step(j)


def _moved(folder, old, before, plan):
    """{body: the look its old file gave it, or None} of the parts that go over into another parts file now. `before`:
    {part: the file it was in}."""
    out, docs = {}, {}
    for name, _, rows in plan:
        for r in rows:
            n = before.get(_key(r), before.get(None))
            if n in (None, name) or n not in old:
                continue
            if n not in docs:
                docs[n] = _looks_in(os.path.join(folder, old[n]["file"]))
            out.update({b: docs[n][b] for b in r[2] if b in docs[n]})
    return out


def _looks_in(path):
    """{body: the look the parts file gives it, or None}."""
    try:
        with zipfile.ZipFile(path) as z:
            d = json.loads(z.read("document.json"))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return {}
    return {b: d.get("appearances", {}).get("bodies", {}).get(b) for b in d.get("body_components", {})}


def looks(folder, names):
    """`_looks_in` of these chunks together."""
    now = read_state(folder).get("chunks", {})
    return {b: v for n in names for b, v in _looks_in(os.path.join(folder, now[n]["file"])).items()}


def _write_parts(src, folder):
    manifest = native._model_manifest(src)
    state = read_state(folder)
    all_ids, old = state.setdefault("ids", {}), state.get("chunks", {})
    tops = {n: p["top"] for n, p in (state.get("place") or {}).items()}
    group, joints, skipped = motion.plan(src, [(_label(n), n) for _, _, n in native._named_instances(manifest)])
    before = {k: n for n, p in (state.get("place") or {}).items() for k in p.get("parts", [None])}   # (None: one file)
    plan = chunks(manifest, state, group)
    place = state["place"]
    moved = {k: v for k, v in _moved(folder, old, before, plan).items() if k not in state.get("moved", {})}
    if moved:   # until the design has them (bridge._reconcile)
        state["moved"] = {**state.get("moved", {}), **moved}
    steps, jobs = _jobs(src, manifest, plan)
    blobs = {k: v for k, v in _known(state).items() if k in jobs}   # key -> blob name
    raws, made = {}, 0   # key -> its bytes: read only for a parts file that is written

    def ensure(keys):
        return records.ensure([(k, os.path.join(STEP_CACHE, k + ".step"), _volume(k, manifest["shapes"][jobs[k][1]]["vol"]))
                               for k in keys])

    def fetch(keys):
        n = _steps(src, [jobs[k] for k in keys])
        exact = ensure([k for k in keys if not jobs[k][3]])   # coloured faces stay a STEP: records do not carry them
        # refused: once more with split faces and edges merged (the same geometry); the cut-up insulation of a house
        # needs it
        # (without SolidCraft nothing was refused: the STEP stays as it is)
        again = [k for k, v in exact.items() if v is None and _merge(jobs[k])] if records.version() else []
        if again:
            records.forget(again)
            exact.update(ensure(again))
        for k in keys:
            raw, kind = exact.get(k), "records"
            if raw is None:
                kind = "step"
                with open(os.path.join(STEP_CACHE, k + ".step"), "rb") as f:
                    raw = f.read()
            blobs[k], raws[k] = f"blobs/{hashlib.sha256(raw).hexdigest()}.{kind}", raw
        return n
    new = [k for k in jobs if k not in blobs]
    if new:
        made = fetch(new)

    def blobs_of(ins, names):
        keys, coloured = steps[id(ins)]
        if len(keys) == 1:
            return [(blobs[keys[0]], list(names))], coloured
        return [(blobs[k], [n]) for k, n in zip(keys, names)], coloured

    os.makedirs(os.path.join(folder, "parts"), exist_ok=True)
    now, changed, files = {}, [], set()
    for name, top, rows in plan:
        ids = _Ids(all_ids.get(name))
        ids.lift(tops.get(name, top), top)
        make = lambda: document(name, top, rows, ids, blobs_of)  # noqa: E731, B023
        doc = make()
        all_ids[name] = ids.map
        stem = _safe(name)
        if stem.lower() in files:   # two names that differ only in characters a file name cannot have
            stem += "-" + hashlib.sha1(name.encode()).hexdigest()[:6]
        files.add(stem.lower())
        file = "parts/" + stem + ".sc"
        mark = hashlib.sha1(json.dumps(doc, sort_keys=True).encode()).hexdigest()
        path = os.path.join(folder, file)
        now[name] = {"file": file, "mark": mark, "parts": len(rows), "group": place[name].get("group")}
        if old.get(name, {}).get("mark") == mark and os.path.isfile(path):
            continue
        mine = list(dict.fromkeys(k for i, _, _ in rows for k in steps[id(i)][0]))
        names_ = [blobs[k] for k in mine]
        unread = [k for k in mine if k not in raws]
        if unread:
            fetch(unread)
        if [blobs[k] for k in mine] != names_:   # a cache emptied meanwhile was filled with other bytes
            doc = make()
            now[name]["mark"] = hashlib.sha1(json.dumps(doc, sort_keys=True).encode()).hexdigest()
        need = {blobs[k]: raws[k] for k in mine}
        if any(b.endswith(".records") for b in need):
            need[NO_STEP] = b""
        fsutil.atomic_write(path, container(doc, need))
        changed.append(name)
    removed = [n for n in old if n not in now]
    state.update(v=1, model=src, chunks=now, saved=manifest.get("saved"),
                 blobs={"version": records.version(), "names": blobs})
    write_state(folder, state)
    return {"folder": folder, "chunks": now, "changed": changed, "removed": removed, "steps_made": made,
            "parts": sum(len(r) for _, _, r in plan), "joints": joints, "still": skipped,
            "names": [n for _, _, rs in plan for _, _, names in rs for n in names], "saved": manifest.get("saved")}
