"""python viewer/tests/test_native.py [name ...] : native model format <name>.cad4ai/ (PLAN.md phase F1).

roundtrip  save -> load gives the names, owners, volumes, centres and parts.json info of today's STEP read; real
           sub-assembly paths
repeat     a sub-assembly placed twice: name~2 (the STEP read gives a number there)
colours    part colours and thread-ring face colours are stored; the face indices name the ring faces of the BREP
dedup      instances of one shape share one file; a re-save writes and measures only what changed and prunes the
           rest; a reader holding the previous manifest retries
czech      diacritics and spaces in part names and folder paths
lone       a lone Workplane / one-node assembly is named as its STEP; .step targets and manifest paths map to the
           folder; a manifest of another format version is refused
from_step  core.load(STEP) converts once per file version into the cache and reads it as a native model: names, owners,
           paths and solids of the pre-F1 STEP read (generic names included), colours, Czech path; a new version
           replaces the old conversion and measures only new shapes; a partly deleted conversion is made again; STL
           still refused
fp         collide.fingerprint is the instance's fp (no measuring): equal for two saves, differs only for a moved part
parts_info <name>.parts.json next to the folder (folder / manifest / trailing separator); for a converted STEP next to
           the STEP (and its @variant fallback), never from the cache; file_key of a folder follows its manifest
convrace   two processes converting one STEP version at once: one converts, the other waits and reads its result
prune      prune_cache removes an old conversion as a whole folder and keeps a recent one
redirect   a model script (outside viewer/) that exports STEP saves <name>.cad4ai/ instead: Assembly.export / save,
           exporters.export, Shape.exportStep, a .cad4ai target; other formats untouched; CAD4AI_STEP=1, tests inside
           viewer/ and write_step keep real STEP; cadtools imported before or after cadquery; runpy
sandbox    a sandbox / preview run (CAD4AI_OUT) never writes the real model, in either import order
fidelity   STEP written from a native save (cad4ai export CLI, export.export) equals the STEP 0.39 wrote directly:
           names, paths, volumes, read_colors, styled-item colour histogram, STEP instancing; Czech names; convert CLI;
           other formats from a folder; convert never overwrites without --force. fidelity_router (slow, argument `slow`): frezka.py built both ways
multiroot  a STEP with two free root assemblies converts and exports with the same names, paths and both roots free
expect     expect() rules are evaluated on the native folder at exit; result file for the .cad4ai path
pack       viewer binary mesh v1: native names and groups, placements, face ranges and linear colours, shape reuse
history    native versions share shapes, can be compared and restored, and can restore an older STEP version
"""
import json
import os
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/ (the tests live in viewer/tests/)
sys.path.insert(0, HERE)


def _demo(post_h=30):
    """Sub-assembly Frame (RAIL + 3 library screws), POST (a union, turned), PAIR (2 solids), ARM
    with its own shape and a child TIP (turned)."""
    import cadquery as cq
    from cadtools import famreg
    from cadtools.std import part
    a = cq.Assembly(name="demo")
    fr = cq.Assembly(name="Frame", loc=cq.Location((0, 0, 10)))
    fr.add(cq.Workplane().box(100, 20, 10), name="RAIL", color=cq.Color(0.3, 0.3, 0.35))
    s = part("ISO 4762 M5x16")
    for k in range(3):
        fr.add(s, name=f"RAIL_M5x16_{k}", loc=cq.Location((-30 + 30 * k, 0, 5)))
    a.add(fr)
    post = cq.Workplane().box(10, 10, post_h).union(cq.Workplane().cylinder(8, 4).translate((0, 0, post_h / 2 + 4)))
    a.add(post, name="POST", loc=cq.Location((60, 0, 0), (0, 0, 1), 30))
    pair = cq.Workplane().box(5, 5, 5).add(cq.Workplane().box(5, 5, 5).translate((20, 0, 0)).vals())
    a.add(pair, name="PAIR", loc=cq.Location((0, 40, 0)))
    arm = cq.Assembly(cq.Workplane().box(40, 5, 5), name="ARM", loc=cq.Location((0, -40, 0), (1, 0, 0), 15))
    arm.add(cq.Workplane().sphere(3), name="TIP", loc=cq.Location((20, 0, 0)))
    a.add(arm)
    famreg.apply_colors(a)
    return a


def _export_step(a, tmp, name):
    """STEP written by CadQuery, as 0.39 saved models."""
    p = os.path.join(tmp, name + ".step")
    a.export(p)
    return p


def _same_solids(S, N):
    from cadtools import core
    for a_, b_ in zip(S, N):
        va, _, ca = core.props(a_.shape)
        vb, _, cb = core.props(b_.shape)
        assert abs(va - vb) < 1e-6 * max(1, va) and max(abs(x - y) for x, y in zip(ca, cb)) < 1e-6, (a_.name, va, vb,
                                                                                                    ca, cb)


def test_roundtrip_names(tmp):
    from cadtools import core, native
    a = _demo()
    step = _export_step(a, tmp, "demo")
    f = native.save(a, os.path.join(tmp, "demo.cad4ai"))
    assert f == os.path.join(tmp, "demo.cad4ai") and native.is_native(f)
    with open(os.path.join(tmp, "demo.parts.json"), "w", encoding="utf-8") as fh:   # side file next to the folder
        json.dump({"parts": {"POST": {"material": "S235"}}}, fh)
    S, N = core.load(step), native.load(f)
    assert [i.material for i in N] == [i.material for i in S] == ["", "", "", "", "S235", "", "", "", ""]
    assert [i.name for i in N] == [i.name for i in S], ([i.name for i in N], [i.name for i in S])
    assert [i.name for i in N] == ["RAIL", "RAIL_M5x16_0", "RAIL_M5x16_1", "RAIL_M5x16_2", "POST", "PAIR#1", "PAIR#2",
                                   "ARM_part", "TIP"]
    assert [i.owner for i in N] == [i.owner for i in S]
    assert N[0].path == "demo/Frame", N[0].path
    paths = {i.name: i.path for i in N}
    assert paths["POST"] == "demo" and paths["TIP"] == paths["ARM_part"] == "demo/ARM", paths
    _same_solids(S, N)
    assert len({i.fp for i in N}) == len(N), [i.fp for i in N]               # tools key caches on it
    keys = {i.name: i.key for i in N}
    assert keys["RAIL_M5x16_0"] == keys["RAIL_M5x16_2"] != keys["RAIL"]       # shape key shared by copies


def test_repeat(tmp):
    """A sub-assembly placed twice: its leaf name repeats (name~2), paths keep the real names. The STEP round trip
    loses the second leaf's name (an unnamed NAUO, read back as its id "3") - native keeps it."""
    import cadquery as cq
    from cadtools import core, native
    a = cq.Assembly(name="demo")
    wheel = cq.Assembly(name="Wheel").add(cq.Workplane().cylinder(4, 10), name="HUB")
    a.add(wheel, name="W1", loc=cq.Location((-80, 0, 0)))
    a.add(wheel, name="W2", loc=cq.Location((-80, 30, 0), (0, 1, 0), 90))
    a.add(cq.Workplane().box(3, 3, 3), name="BOX")
    S, N = core.load(_export_step(a, tmp, "rep")), native.load(native.save(a, os.path.join(tmp, "rep.cad4ai")))
    assert [(i.name, i.owner, i.path) for i in N] == [("HUB", "HUB", "demo/W1"), ("HUB~2", "HUB~2", "demo/W2"),
                                                      ("BOX", "BOX", "demo")], [(i.name, i.path) for i in N]
    assert [i.name for i in S][1].isdigit(), [i.name for i in S]               # what the STEP read gives instead
    _same_solids(S, N)
    assert N[0].key == N[1].key and N[0].fp != N[1].fp


def _face_sig(face):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    g = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face, g)
    c = g.CentreOfMass()
    return tuple(round(v, 5) + 0.0 for v in (g.Mass(), c.X(), c.Y(), c.Z()))


def test_colours(tmp):
    import cadquery as cq
    from OCP.BRep import BRep_Builder
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.BRepTools import BRepTools
    from OCP.TopoDS import TopoDS_Shape
    from cadtools import core, famreg, native, screws
    from cadtools.std import part
    a = _demo()
    nut = part("ISO 4032 M5")
    a.add(nut, name="NUT")
    a.add(part("ISO 4014 M8x50"), name="PARTIAL", color=cq.Color(0.2, 0.3, 0.5))
    famreg.apply_colors(a)
    f = native.save(a, os.path.join(tmp, "c.cad4ai"))
    m = native.read_manifest(f)
    rail = next(i for i in m["instances"] if i["name"] == "RAIL")
    assert max(abs(x - y) for x, y in zip(rail["color"], [0.3, 0.3, 0.35])) < 1e-6 and len(rail["color"]) == 3, rail
    assert next(i for i in m["instances"] if i["name"] == "POST").get("color") is None
    for inst in (i for i in m["instances"] if i["name"].startswith("RAIL_M5x16_")):
        assert all(abs(x - y) < 1e-6 for x, y in zip(inst["color"], screws.METAL)), inst
        fc = m["shapes"][inst["shape"]]["face_colors"]    # only the thread zone: a shade of the screw colour
        shade = [round(v * famreg.THREAD_FACTOR, 4) for v in screws.METAL]
        assert fc and all(max(abs(x - y) for x, y in zip(c, shade)) < 1e-3 for c in fc.values()), (inst, fc)
    partial = next(i for i in m["instances"] if i["name"] == "PARTIAL")
    assert all(abs(x - y) < 1e-6 for x, y in zip(partial["color"], (0.2, 0.3, 0.5))), partial
    pfc = m["shapes"][partial["shape"]]["face_colors"]   # the thread zone, a shade of the part's own blue
    assert len(pfc) == 1 and max(abs(x - y * famreg.THREAD_FACTOR) for x, y in zip(next(iter(pfc.values())), (0.2, 0.3, 0.5))) < 1e-3, pfc
    shape = cq.Shape.cast(next(i.shape for i in native.load(f) if i.name == "PARTIAL"))
    assert shape.isValid()
    shank = [face for face in shape.Faces() if face.geomType() == "CYLINDER"
             and abs(BRepAdaptor_Surface(face.wrapped).Cylinder().Radius() - 4.0) < 1e-6]
    thread_end = -50 + screws.thread_length("ISO 4014", 8, 50)
    assert len(shank) == 2
    boundary = [edge for edge in shape.Edges() if edge.geomType() == "CIRCLE"
                and abs(BRepAdaptor_Curve(edge.wrapped).Circle().Location().Z() - thread_end) < 1e-6]
    assert len(boundary) == 1
    assert all(any(e.wrapped.IsSame(boundary[0].wrapped) for e in face.Edges()) for face in shank)
    inst = next(i for i in m["instances"] if i["name"] == "NUT")
    nut_shape = m["shapes"][inst["shape"]]
    assert nut_shape["face_colors"] and all(len(c) == 3 for c in nut_shape["face_colors"].values())
    rings = next(n for k, n in a.traverse() if k == "NUT")._subshape_colors
    assert len(nut_shape["face_colors"]) == len(rings), (len(nut_shape["face_colors"]), len(rings))
    assert all(max(abs(x - y * famreg.THREAD_FACTOR) for x, y in zip(c, screws.METAL)) < 1e-3 for c in nut_shape["face_colors"].values())
    assert not any("face_colors" in i for i in m["instances"])               # copies coloured as their shape
    # the indices name the ring faces of the stored BREP as any OCC reader sees it (TopExp_Explorer order, no repeats)
    shp = TopoDS_Shape()
    BRepTools.Read_s(shp, os.path.join(f, "shapes", inst["shape"] + ".brep"), BRep_Builder())
    order = []
    for fc in core.faces(shp):
        if not any(fc.IsSame(o) for o in order):
            order.append(fc)
    assert len(order) == nut_shape["faces"]
    assert sorted(_face_sig(order[int(k)]) for k in nut_shape["face_colors"]) == sorted(_face_sig(s.wrapped) for s in rings)


def test_dedup_and_resave(tmp):
    from cadtools import core, native
    f = native.save(_demo(), os.path.join(tmp, "d.cad4ai"))
    m = native.read_manifest(f)
    assert len({i["shape"] for i in m["instances"] if i["name"].startswith("RAIL_M5")}) == 1
    assert len(os.listdir(os.path.join(f, "shapes"))) == len(m["shapes"])
    old = set(os.listdir(os.path.join(f, "shapes")))
    real_entry, measured = native._shape_entry, []
    native._shape_entry = lambda *a: measured.append(1) or real_entry(*a)
    try:
        native.save(_demo(post_h=40), f)                                     # POST changed
    finally:
        native._shape_entry = real_entry
    new = set(os.listdir(os.path.join(f, "shapes")))
    assert len(old - new) == 1 and len(new - old) == 1, (old - new, new - old)
    assert len(measured) == 1, measured                                      # only the new shape is measured again
    m2 = native.read_manifest(f)
    assert {h: m["shapes"][h] for h in m["shapes"] if h in m2["shapes"]} == {h: m2["shapes"][h] for h in m["shapes"]
                                                                             if h in m2["shapes"]}
    assert native.load(f)
    # a reader that read the manifest before the re-save finds its POST shape pruned: it reads the new model
    real, calls = native.read_manifest, []

    def stale(p):
        calls.append(p)
        return m if len(calls) == 1 else real(p)
    native.read_manifest = stale
    try:
        post = next(i for i in native.load(f) if i.name == "POST")
    finally:
        native.read_manifest = real
    assert len(calls) == 2, calls
    assert abs(core.props(post.shape)[0] - (10 * 10 * 40 + 3.141592653589793 * 16 * 8)) < 1e-3


def test_race(tmp):
    """Another process re-saves the model (POST 40 <-> 30 mm: a shape written and one pruned each time) while this
    one keeps loading it: every load is a whole model of one version or the other (Windows sharing included)."""
    import subprocess
    from cadtools import core, native
    f = native.save(_demo(), os.path.join(tmp, "race.cad4ai"))
    names = [i.name for i in native.load(f)]
    code = ("import sys, time; sys.path[:0] = [%r, %r]; import test_native as t; from cadtools import native\n"
            "for k in range(10):\n    native.save(t._demo(post_h=40 - 10 * (k %% 2)), %r); time.sleep(0.2)\n" % (os.path.join(HERE, "tests"), HERE, f))
    p = subprocess.Popen([sys.executable, "-B", "-c", code], stderr=subprocess.PIPE)
    vols = [10 * 10 * h + 3.141592653589793 * 16 * 8 for h in (30, 40)]
    seen, loads = set(), 0
    while p.poll() is None:
        N = native.load(f)
        assert [i.name for i in N] == names, [i.name for i in N]
        v = core.props(next(i for i in N if i.name == "POST").shape)[0]
        assert min(abs(v - x) for x in vols) < 1e-3, v
        seen.add(round(v))
        loads += 1
    assert p.returncode == 0, p.stderr.read().decode(errors="replace")
    assert len(seen) == 2 and loads > 20, (seen, loads)


def test_czech(tmp):
    import cadquery as cq
    from cadtools import native
    d = os.path.join(tmp, "Moje modely")
    os.makedirs(d, exist_ok=True)
    a = cq.Assembly(name="sestava")
    a.add(cq.Workplane().box(5, 5, 5), name="ŠROUB M5 č.1")
    f = native.save(a, os.path.join(d, "držák.cad4ai"))
    N = native.load(f)
    assert [i.name for i in N] == ["ŠROUB M5 č.1"] and N[0].path == "sestava", [(i.name, i.path) for i in N]
    assert native.read_manifest(os.path.join(f, "manifest.json"))["name"] == "držák"


def test_lone(tmp):
    import cadquery as cq
    from cadtools import core, native
    wp = cq.Workplane().box(10, 20, 30).faces(">Z").hole(4)
    step = os.path.join(tmp, "kostka.step")
    cq.exporters.export(wp, step)
    f = native.save(wp, step)                                                # a .step target -> kostka.cad4ai
    assert f == os.path.join(tmp, "kostka.cad4ai") and os.path.isfile(step)  # the STEP itself is not touched
    S, N = core.load(step), native.load(f)
    assert [(i.name, i.path) for i in N] == [(i.name, i.path) for i in S] == [("kostka", "")]
    _same_solids(S, N)
    solo = cq.Assembly(cq.Workplane().sphere(5), name="KULICKA", loc=cq.Location((1, 2, 3)))
    S, N = core.load(_export_step(solo, tmp, "solo")), native.load(native.save(solo, os.path.join(tmp, "solo.stp")))
    assert [(i.name, i.path) for i in N] == [(i.name, i.path) for i in S], ([(i.name, i.path) for i in N],
                                                                          [(i.name, i.path) for i in S])
    _same_solids(S, N)
    man = os.path.join(f, "manifest.json")
    assert native.is_native(f) and native.is_native(man) and native.is_native(f + os.sep)
    assert not native.is_native(step) and not native.is_native(tmp)
    assert native.folder_of(man) == native.folder_of(f + os.sep) == native.folder_of(step) == f
    assert native.read_manifest(man)["format"] == "cad4ai" and native.read_manifest(f)["v"] == 1
    native.save(cq.Workplane().box(1, 1, 1).val(), f)                        # a bare cq.Shape
    assert [i.name for i in native.load(man)] == ["kostka"]
    try:
        native.save(wp, os.path.join(tmp, "x.stl"))
        raise AssertionError("saved a native model under a mesh name")
    except ValueError:
        pass
    m = native.read_manifest(f)
    m.update(v=2, future={"key": 1})                                         # an incompatible layout is refused
    with open(man, "w", encoding="utf-8") as fh:
        json.dump(m, fh)
    try:
        native.load(f)
        raise AssertionError("read a v2 model as v1")
    except ValueError as e:
        assert "newer" in str(e), e


def _old_read(step):
    """list[core.Inst] of a STEP exactly as core._load read it before F1 - the reference a conversion must match
    (every parts / motion / explode file keys on these names)."""
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDF import TDF_Label, TDF_LabelSequence
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from cadtools import core
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    rd = STEPCAFControl_Reader()
    rd.SetNameMode(True)
    assert rd.ReadFile(step) == IFSelect_RetDone and rd.Transfer(doc), step
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())

    def name(lab):
        a = TDataStd_Name()
        return a.Get().ToExtString() if lab.FindAttribute(TDataStd_Name.GetID_s(), a) else ""
    out, used = [], {}

    def walk(lab, loc, path):
        ref = lab
        if st.IsReference_s(lab):
            ref = TDF_Label()
            st.GetReferredShape_s(lab, ref)
            loc = loc.Multiplied(st.GetLocation_s(lab))
        nm = name(lab)
        if not nm or core.GENERIC.match(nm):
            nm = name(ref)
        if not nm or core.GENERIC.match(nm):
            nm = os.path.splitext(os.path.basename(step))[0] if not path else f"part{len(out) + 1}"
        if st.IsAssembly_s(ref):
            seq = TDF_LabelSequence()
            st.GetComponents_s(ref, seq)
            for i in range(1, seq.Length() + 1):
                walk(seq.Value(i), loc, path + [nm])
            return
        shp = st.GetShape_s(ref)
        if not loc.IsIdentity():
            shp = shp.Moved(loc)
        core.add_leaf(out, used, {}, nm, shp, str(ref.Tag()), "/".join(path))
    roots = TDF_LabelSequence()
    st.GetFreeShapes(roots)
    for i in range(1, roots.Length() + 1):
        walk(roots.Value(i), TopLoc_Location(), [])
    return out


def _nop(model):
    return [(i.name, i.owner, i.path) for i in model]


def _new_version(p):
    """Same content, new file version (a script re-exporting an unchanged model)."""
    st = os.stat(p)
    t = max(time.time_ns(), st.st_mtime_ns + 1_000_000)
    os.utime(p, ns=(t, t))


def _generic():
    """Names the STEP read replaces: generic root (-> file stem), generic part / sub-assembly (-> part<N>), a
    multi-solid leaf under a generic name, the translator's default name."""
    import cadquery as cq
    g = cq.Assembly(name="Body")
    g.add(cq.Workplane().box(4, 4, 4), name="SOLID")
    sub = cq.Assembly(name="NAUO3", loc=cq.Location((20, 0, 0)))
    sub.add(cq.Workplane().box(2, 2, 2).add(cq.Workplane().box(2, 2, 2).translate((5, 0, 0)).vals()), name="body")
    sub.add(cq.Workplane().sphere(2), name="BALL", loc=cq.Location((0, 10, 0)))
    g.add(sub)
    g.add(cq.Workplane().box(1, 1, 1), name="Open CASCADE STEP translator 7.8 1", loc=cq.Location((0, -10, 0)))
    return g


def test_from_step(tmp):
    import cadquery as cq
    from cadtools import core, native
    d = os.path.join(tmp, "Moje modely")
    os.makedirs(d, exist_ok=True)
    step = _export_step(_demo(), d, "držák")
    n0 = native.STATS["converted"]
    N = core.load(step)
    assert [i.name for i in N] == ["RAIL", "RAIL_M5x16_0", "RAIL_M5x16_1", "RAIL_M5x16_2", "POST", "PAIR#1", "PAIR#2",
                                   "ARM_part", "TIP"], [i.name for i in N]
    old = _old_read(step)
    assert _nop(N) == _nop(old), (_nop(N), _nop(old))
    _same_solids(old, N)
    assert native.STATS["converted"] - n0 == 1
    folder = native.from_step(step)                                          # the cached conversion
    assert native.STATS["converted"] - n0 == 1
    cache = os.path.join(core.CACHE, "native")
    assert native.is_native(folder) and os.path.dirname(os.path.dirname(folder)) == cache, folder
    assert os.path.basename(folder) == "držák.cad4ai" and native.read_manifest(folder)["name"] == "držák"
    m = native.read_manifest(folder)
    assert m["source"] == {"step": os.path.abspath(step)}, m["source"]
    rail = next(i for i in m["instances"] if i["name"] == "RAIL")            # colours of the STEP (stepcolors logic)
    assert max(abs(x - y) for x, y in zip(rail["color"], [0.3, 0.3, 0.35])) < 1e-3, rail
    screw = m["shapes"][next(i for i in m["instances"] if i["name"] == "RAIL_M5x16_0")["shape"]]
    saved = native.read_manifest(native.save(_demo(), os.path.join(tmp, "dfs.cad4ai")))
    sscrew = saved["shapes"][next(i for i in saved["instances"] if i["name"] == "RAIL_M5x16_0")["shape"]]
    assert screw["face_colors"] and sorted(screw["face_colors"]) == sorted(sscrew["face_colors"]), (screw, sscrew)
    assert next(i for i in m["instances"] if i["name"] == "POST").get("color") is None
    core._LOADED.clear()                                                     # a fresh process: reads the cache
    N2 = core.load(step)
    assert native.STATS["converted"] - n0 == 1 and _nop(N2) == _nop(N)
    _same_solids(old, N2)                                                    # the stored BREP, not the STEP shapes
    assert [i.fp for i in N2] == [i.fp for i in N] and all(i.fp for i in N)
    _new_version(step)                                                       # a new version: converted again,
    core._LOADED.clear()
    real_entry, measured = native._shape_entry, []
    native._shape_entry = lambda *a: measured.append(1) or real_entry(*a)
    try:
        N3 = core.load(step)
    finally:
        native._shape_entry = real_entry
    assert not measured, measured                                            # ... measuring only new shapes
    assert native.STATS["converted"] - n0 == 2 and _nop(N3) == _nop(N)
    assert [i.fp for i in N3] == [i.fp for i in N]                           # same content -> same fingerprints
    assert not os.path.exists(folder), "the old version's conversion is replaced"
    mine = [x for x in os.listdir(cache) if x.startswith(core.model_key(step) + "-") and not x.endswith(".lock")]
    assert mine == [os.path.basename(os.path.dirname(native.from_step(step)))], mine
    f3 = native.from_step(step)
    os.remove(os.path.join(f3, "shapes", m["instances"][0]["shape"] + ".brep"))   # trimmed by hand / half deleted
    core._LOADED.clear()
    assert _nop(core.load(step)) == _nop(N) and native.STATS["converted"] - n0 == 3
    # generic names: the same names from the STEP (pre-F1 reader) and from a native save
    gstep = _export_step(_generic(), tmp, "gen")
    G, old = core.load(gstep), _old_read(gstep)
    assert _nop(G) == _nop(old), (_nop(G), _nop(old))
    assert [i.name for i in G] == ["part1", "part2#1", "part2#2", "BALL", "part5"], _nop(G)
    S = native.load(native.save(_generic(), os.path.join(tmp, "gen.cad4ai")))
    # a native save keeps the names the script gave (SOLID, body, BODY are the user's own); only the STEP
    # translator's leftovers (NAUO<n>, "Open CASCADE STEP translator", empty) get part<N> as in the STEP read
    assert [i.name for i in S] == ["SOLID", "body#1", "body#2", "BALL", "part5"], _nop(S)
    _same_solids(G, S)
    solo = cq.Assembly(cq.Workplane().sphere(5), name="Body", loc=cq.Location((1, 2, 3)))  # lone generic root part
    s1 = _export_step(solo, tmp, "sologen")
    assert _nop(core.load(s1)) == _nop(_old_read(s1))
    assert [i.name for i in native.load(native.save(solo, os.path.join(tmp, "sologen2.cad4ai")))] == ["Body"]
    try:
        core.load(os.path.join(tmp, "x.stl"))
        raise AssertionError("loaded an STL")
    except ValueError as e:
        assert "STL" in str(e), e


def test_fingerprint_free(tmp):
    import cadquery as cq
    from cadtools import collide, core, native
    A = native.load(native.save(_demo(), os.path.join(tmp, "fp1.cad4ai")))
    B = native.load(native.save(_demo(), os.path.join(tmp, "fp2.cad4ai")))
    moved = _demo()
    moved.objects["POST"].loc = cq.Location((70, 0, 0), (0, 0, 1), 30)
    C = native.load(native.save(moved, os.path.join(tmp, "fp3.cad4ai")))
    real = core.props, core.bbox

    def no(*a, **k):
        raise AssertionError("measured a part for its fingerprint")
    core.props = core.bbox = no
    try:
        fa, fb, fc = ([collide.fingerprint(i) for i in M] for M in (A, B, C))
    finally:
        core.props, core.bbox = real
    assert fa == [i.fp for i in A] and len(set(fa)) == len(fa), fa
    assert fa == fb, [(x, y) for x, y in zip(fa, fb) if x != y]
    assert [i.name for i, x, y in zip(A, fa, fc) if x != y] == ["POST"], (fa, fc)
    # a part without a known fingerprint (built in memory) is measured as before
    i = core.Inst("X", A[0].shape, "k", {}, "")
    assert i.fp is None and len(collide.fingerprint(i).split("|")) == 11


def test_parts_info(tmp):
    import shutil
    import cadquery as cq
    from cadtools import core, native
    d = os.path.join(tmp, "pi")
    os.makedirs(d, exist_ok=True)
    f = native.save(_demo(), os.path.join(d, "demo.cad4ai"))
    with open(os.path.join(d, "demo.parts.json"), "w", encoding="utf-8") as fh:
        json.dump({"parts": {"POST": {"material": "S235"}, "RAIL": {"material": "AW-6082"}}}, fh)
    man = os.path.join(f, "manifest.json")
    for p in (f, man, f + os.sep):
        core._LOADED.clear()
        m = {i.name: i for i in core.load(p)}
        assert m["POST"].info["material"] == "S235" and m["RAIL"].material == "AW-6082", p
    k = core.file_key(f)
    assert k == core.file_key(man) == core.file_key(f + os.sep) and "manifest.json" in k, k
    moved = _demo()
    moved.objects["POST"].loc = cq.Location((70, 0, 0))
    time.sleep(0.02)
    native.save(moved, f)                                                    # re-saved: a new key, not the memo
    assert core.file_key(f) != k
    post = next(i for i in core.load(f) if i.name == "POST")
    assert abs(core.props(post.shape)[2][0] - 70) < 1e-6
    # a converted STEP: side files next to the STEP (and the @variant fallback), never next to the cache folder
    step = _export_step(_demo(), d, "kus")
    with open(os.path.join(d, "kus.parts.json"), "w", encoding="utf-8") as fh:
        json.dump({"parts": {"POST": {"material": "S235"}}}, fh)
    var = os.path.join(d, "kus@lehky.step")
    shutil.copy(step, var)
    for p in (step, var):
        decoy = os.path.splitext(native.from_step(p))[0] + ".parts.json"
        with open(decoy, "w", encoding="utf-8") as fh:
            json.dump({"parts": {"POST": {"material": "DECOY"}}}, fh)
        core._LOADED.clear()
        assert next(i for i in core.load(p) if i.name == "POST").material == "S235", p
    assert native.read_manifest(native.from_step(var))["name"] == "kus@lehky"


def test_convert_race(tmp):
    import subprocess
    from cadtools import native
    step = _export_step(_demo(), tmp, "crace")
    code = ("import sys, json, time; sys.path.insert(0, %r); from cadtools import core, native\n"
            "real = native._step_leaves\n"
            "native._step_leaves = lambda *a: (time.sleep(3), real(*a))[1]   # a slow conversion\n"
            "N = core.load(%r)\n"
            "print(json.dumps([native.STATS['converted'], [i.name for i in N]]))\n" % (HERE, step))
    ps = [subprocess.Popen([sys.executable, "-B", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
          for _ in range(2)]
    res = []
    for p in ps:
        out, err = p.communicate(timeout=300)
        assert p.returncode == 0, err.decode(errors="replace")
        res.append(json.loads(out.decode().strip().splitlines()[-1]))
    assert sorted(r[0] for r in res) == [0, 1], res                          # one converted, the other waited
    assert res[0][1] == res[1][1] and len(res[0][1]) == 9, res
    assert native.is_native(native.from_step(step))


def test_prune(tmp):
    from cadtools import core, native
    old = native.from_step(_export_step(_demo(), tmp, "stare"))
    new = native.from_step(_export_step(_demo(), tmp, "nove"))
    unit = os.path.dirname(old)
    t = time.time() - 100 * 86400
    for root, _, fs in os.walk(unit):
        for x in fs:
            os.utime(os.path.join(root, x), (t, t))
    core.prune_cache()
    assert not os.path.exists(unit), os.listdir(unit)                       # whole folder, no half model left
    assert native.is_native(new)
    core.prune_cache(max_mb=0)                                               # over the size limit: all of it goes
    assert not os.path.exists(os.path.dirname(new))


def _script(folder, name, body, first="cadtools"):
    """A model script outside viewer/ importing the repo's cadtools (before or after cadquery)."""
    os.makedirs(folder, exist_ok=True)
    imp = ("from cadtools import native\nimport cadquery as cq\n" if first == "cadtools"
           else "import cadquery as cq\nfrom cadtools import native\n")
    p = os.path.join(folder, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(f"import sys\nsys.path.insert(0, {HERE!r})\n{imp}{body}")
    return p


def _run(script, env=None):
    import subprocess
    e = dict(os.environ, PYTHONIOENCODING="utf-8")
    e.pop("CAD4AI_OUT", None)
    e.pop("CAD4AI_STEP", None)
    e.update(env or {})
    r = subprocess.run([sys.executable, "-B", script], cwd=os.path.dirname(script), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=e)
    assert r.returncode == 0, r.stderr
    return r


_BODY = """
a = cq.Assembly(name="m")
a.add(cq.Workplane().box(10, 10, 10), name="RAIL")
a.export("m.step")
cq.exporters.export(cq.Workplane().box(5, 5, 5), "p.step")
cq.Workplane().box(5, 5, 5).val().exportStep("s.stp")
a.save("n.step", "STEP")
cq.exporters.export(cq.Workplane().box(5, 5, 5), "q.stl")
a.export("k.cad4ai")
"""


def test_redirect_script(tmp):
    import subprocess
    from cadtools import native
    for first in ("cadtools", "cadquery"):
        d = os.path.join(tmp, "red_" + first)
        r = _run(_script(d, "x.py", _BODY, first))
        for n in ("m", "p", "s", "n", "k"):
            assert native.is_native(os.path.join(d, n + ".cad4ai")), (first, n, os.listdir(d))
        assert not [f for f in os.listdir(d) if f.endswith((".step", ".stp"))], os.listdir(d)
        assert os.path.isfile(os.path.join(d, "q.stl"))
        assert "[CAD4Ai] saved m.cad4ai (native model; STEP via the viewer's Export menu)" in r.stdout, r.stdout
    d = os.path.join(tmp, "red_env")                       # CAD4AI_STEP=1: real STEP
    _run(_script(d, "x.py", _BODY), {"CAD4AI_STEP": "1"})
    assert os.path.isfile(os.path.join(d, "m.step")) and os.path.isfile(os.path.join(d, "s.stp"))
    assert not os.path.exists(os.path.join(d, "m.cad4ai")) and native.is_native(os.path.join(d, "k.cad4ai"))
    d = os.path.join(tmp, "red_ws")                        # write_step: real STEP, redirect untouched; Czech + space
    d2 = os.path.join(d, "složka s mezerou")
    _run(_script(d, "x.py", f"""
import os
os.makedirs({d2!r}, exist_ok=True)
a = cq.Assembly(name="m"); a.add(cq.Workplane().box(10, 10, 10), name="RAIL")
native.write_step(a, {os.path.join(d2, "w.step")!r})
native.write_step(cq.Workplane().box(5, 5, 5), {os.path.join(d2, "v.step")!r})
a.export({os.path.join(d2, "č.step")!r})
native.write_step({os.path.join(d2, "č.cad4ai")!r}, {os.path.join(d2, "f.step")!r})            # a folder: task 4
"""))
    assert all(os.path.isfile(os.path.join(d2, f)) for f in ("w.step", "v.step", "f.step"))
    assert native.is_native(os.path.join(d2, "č.cad4ai")) and not os.path.exists(os.path.join(d2, "č.step"))
    code = (f"import sys; sys.path.insert(0, {HERE!r})\nimport cadquery as cq\n"        # python -c: no __file__, active
            "from cadtools import native\ncq.exporters.export(cq.Workplane().box(1,1,1), 'c.step')")
    subprocess.run([sys.executable, "-B", "-c", code], cwd=tmp, check=True, capture_output=True)
    assert native.is_native(os.path.join(tmp, "c.cad4ai")) and not os.path.exists(os.path.join(tmp, "c.step"))
    # this process is a test inside viewer/: no redirect here
    import cadquery as cq
    a = cq.Assembly(name="m")
    a.add(cq.Workplane().box(10, 10, 10), name="RAIL")
    p = os.path.join(tmp, "inside.step")
    a.export(p)
    assert os.path.isfile(p)
    d = os.path.join(tmp, "red_runpy")                     # runpy as runner.py does: __main__ is the model script
    s = _script(d, "x.py", "print('MAINFILE', sys.modules['__main__'].__file__)\n" + _BODY)
    code = (f"import sys, runpy; sys.path.insert(0, {HERE!r})\nfrom cadtools import native\n"
            f"runpy.run_path({s!r}, run_name='__main__')")
    rr = subprocess.run([sys.executable, "-B", "-c", code], cwd=d, capture_output=True, text=True, encoding="utf-8")
    assert rr.returncode == 0, rr.stderr
    assert "MAINFILE " + s in rr.stdout and native.is_native(os.path.join(d, "m.cad4ai")), rr.stdout


def test_sandbox_never_real(tmp):
    import shutil
    from cadtools import native, sandbox
    real = os.path.join(tmp, "sb_real")
    for first in ("cadtools", "cadquery"):
        d = os.path.join(real, first)
        s = _script(d, "x.py", _BODY, first)
        res = sandbox.run(s, keep=True)                    # the header (imports cadquery) comes first
        try:
            assert res["ok"], res["stderr"]
            assert sandbox.main_step(res["files"], s) is not None
            for n in ("m", "p", "s", "n", "k"):
                assert native.is_native(os.path.join(res["out_dir"], n + ".cad4ai")), (first, res["files"])
        finally:
            shutil.rmtree(res["out_dir"], ignore_errors=True)
        assert os.listdir(d) == ["x.py"], os.listdir(d)    # the real folder is untouched
        out = os.path.join(tmp, "sb_out_" + first)         # no header: CAD4AI_OUT alone, native.save honours it
        os.makedirs(out)
        _run(s, {"CAD4AI_OUT": out})
        assert native.is_native(os.path.join(out, "m.cad4ai")), os.listdir(out)
        assert sorted(os.listdir(d)) == ["q.stl", "x.py"], os.listdir(d)   # only the STL (no header = not rewritten)
    assert sandbox.main_step(["a.step", "x.cad4ai", "x.step"], "x.py") == "x.cad4ai"
    assert sandbox.main_step(["m.step"], "x.py") == "m.step"


def test_expect_native(tmp):
    from cadtools import core, expect
    d = os.path.join(tmp, "exp")
    body = """
from cadtools.expect import expect
a = cq.Assembly(name="m")
a.add(cq.Workplane().box(10, 10, 10), name="RAIL")
a.export("m.step")
expect("RAIL").count(1)
expect("RAIL").size(10, 10, 10)
expect("NOPE").size(1, 1, 1)
"""
    env = {"CAD4AI_HOME": os.environ["CAD4AI_HOME"]}
    r = _run(_script(d, "x.py", body), env)
    assert "[expect] 2/3 OK (m.cad4ai)" in r.stderr + r.stdout, (r.stdout, r.stderr)
    rf = expect.result_file(os.path.join(d, "m.cad4ai"))
    assert os.path.isfile(rf), rf
    j = json.load(open(rf, encoding="utf-8"))
    assert j["n"] == 3 and j["ok"] == 2 and j["key"] == core.file_key(os.path.join(d, "m.cad4ai")), j
    for first in ("cadtools", "cadquery"):                 # an old m.step beside the model must not be checked
        d3 = os.path.join(tmp, "exp_old_" + first)
        os.makedirs(d3)
        with open(os.path.join(d3, "m.step"), "w") as f:
            f.write("STALE")
        _run(_script(d3, "x.py", body, first), env)
        rf3 = expect.result_file(os.path.join(d3, "m.cad4ai"))
        assert os.path.isfile(rf3) and not os.path.exists(expect.result_file(os.path.join(d3, "m.step"))), first
        assert json.load(open(rf3, encoding="utf-8"))["ok"] == 2
        assert open(os.path.join(d3, "m.step")).read() == "STALE"
    os.remove(rf)                                          # a direct native.save is an export too
    r = _run(_script(d, "y.py", body.replace('a.export("m.step")', 'native.save(a, "m.cad4ai")')), env)
    assert os.path.isfile(rf)


# ---------------------------------------------------------------- fidelity (task 4)

def _entities(step):
    """{id: (NAME, args text)} of a STEP's DATA section."""
    import re
    text = open(step, encoding="utf-8", errors="replace").read()
    data = text[text.index("DATA;"):]
    return {int(m.group(1)): (m.group(2).upper(), m.group(3))
            for m in re.finditer(r"#(\d+)\s*=\s*([A-Za-z0-9_]+)\s*\((.*?)\)\s*;", data, re.S)}


def _style_hist(step):
    """Histogram {(r, g, b): n} of the colours that STYLED_ITEMs reference: follows the references of a styled item's
    style list (all arguments but the styled item itself) down to COLOUR_RGB."""
    import re
    ent = _entities(step)
    hist = {}
    for _, (nm, args) in ent.items():
        if nm != "STYLED_ITEM":
            continue
        refs = [int(x) for x in re.findall(r"#(\d+)", args)[:-1]]  # the last reference is the styled item
        seen, todo, cols = set(), refs, set()
        while todo:
            i = todo.pop()
            if i in seen or i not in ent:
                continue
            seen.add(i)
            n, a = ent[i]
            if n == "COLOUR_RGB":
                cols.add(tuple(round(float(x), 6) for x in a.split(",")[1:4]))
            else:
                todo += [int(x) for x in re.findall(r"#(\d+)", a)]
        for c in cols:
            hist[c] = hist.get(c, 0) + 1
    return hist


def _step_counts(step):
    """STEP instancing as the file has it: entity counts (representations, products, usages, solids) and the number of
    distinct referred shape labels / placed references of an XCAF read."""
    from collections import Counter
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDF import TDF_Label, TDF_LabelSequence
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    c = Counter(n for n, _ in _entities(step).values())
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    rd = STEPCAFControl_Reader()
    rd.SetNameMode(True)
    assert rd.ReadFile(step) == IFSelect_RetDone and rd.Transfer(doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    labels, parts, refs = set(), set(), [0]

    def walk(lab):
        ref = lab
        if st.IsReference_s(lab):
            ref = TDF_Label()
            st.GetReferredShape_s(lab, ref)
            refs[0] += 1
        labels.add(ref.Tag())
        if not st.IsAssembly_s(ref):
            parts.add(ref.Tag())
        if st.IsAssembly_s(ref):
            seq = TDF_LabelSequence()
            st.GetComponents_s(ref, seq)
            for i in range(1, seq.Length() + 1):
                walk(seq.Value(i))
    roots = TDF_LabelSequence()
    st.GetFreeShapes(roots)
    for i in range(1, roots.Length() + 1):
        walk(roots.Value(i))
    return {"products": c["PRODUCT"], "nauo": c["NEXT_ASSEMBLY_USAGE_OCCURRENCE"], "solids": c["MANIFOLD_SOLID_BREP"],
            "shape_reps": c["SHAPE_REPRESENTATION"] + c["ADVANCED_BREP_SHAPE_REPRESENTATION"],
            "labels": len(labels), "parts": len(parts), "refs": refs[0]}


def _compare_steps(ref, new, rel=1e-9, max_merged=0):
    """Everything the 0.39 STEP carries, compared between two STEP files. Returns (worst relative volume diff,
    colour histogram, instancing counts)."""
    import stepcolors
    from cadtools import core
    A, B = core.load(ref), core.load(new)

    def sig(i):  # a sub-assembly the STEP writer leaves unnamed reads back as its entity number: not comparable
        return i.name, "/".join("#" if x.isdigit() else x for x in i.path.split("/")), i.owner
    assert [sig(i) for i in A] == [sig(i) for i in B], [(sig(x), sig(y)) for x, y in zip(A, B) if sig(x) != sig(y)][:5]
    worst = 0.0
    for a_, b_ in zip(A, B):
        va, _, ca = core.props(a_.shape)
        vb, _, cb = core.props(b_.shape)
        d = abs(va - vb) / max(1.0, abs(va))
        worst = max(worst, d)
        assert d < rel and max(abs(x - y) for x, y in zip(ca, cb)) < 1e-3, (a_.name, va, vb, ca, cb)
    ca, cb = stepcolors.read_colors(ref), stepcolors.read_colors(new)
    assert ca.keys() == cb.keys() and all(max(abs(x - y) for x, y in zip(ca[k], cb[k])) < 1e-6 for k in ca), (ca, cb)
    ha, hb = _style_hist(ref), _style_hist(new)
    na, nb = _step_counts(ref), _step_counts(new)
    # A native model stores a shape once per content (BREP hash): part objects of the model script that are distinct
    # but identical in content were separate STEP labels in 0.39 and are one label now (fewer, never more, and no
    # more than `max_merged`). Placed references and usages are equal.
    merged = na["parts"] - nb["parts"]
    assert 0 <= merged <= max_merged, (na, nb)
    for k in ("labels", "products", "shape_reps"):
        assert na[k] - nb[k] == merged, (k, na, nb)
    assert nb["refs"] == na["refs"] and nb["nauo"] == na["nauo"] and nb["solids"] <= na["solids"], (na, nb)
    na["merged"] = merged
    # the styled items of a merged label go with it: equal colour histograms unless labels merged, then the new one is
    # smaller in exactly the colours of the merged parts (no colour appears, none vanishes)
    diff = {k: ha.get(k, 0) - hb.get(k, 0) for k in set(ha) | set(hb)}
    assert all(v >= 0 for v in diff.values()) and set(hb) == set(ha), diff
    assert merged or not any(diff.values()), diff
    assert sum(diff.values()) >= merged and sum(1 for v in diff.values() if v) <= merged, (diff, merged)
    return worst, ha, na


def _cli(*args):
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(HERE, "cad4ai.py"), *args], capture_output=True, text=True,
                       encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    return r


def test_fidelity(tmp):
    import cadquery as cq
    import export
    from cadtools import core, native
    d = os.path.join(tmp, "Moje modely")
    os.makedirs(d, exist_ok=True)
    a = _demo()
    a.children[0].add(cq.Workplane().box(5, 5, 5), name="ŠROUB M5 č.1", loc=cq.Location((20, 0, 0)))  # in Frame
    a.add(cq.Workplane().box(5, 5, 5), name="ŠROUB M5 č.1", loc=cq.Location((0, 0, 50)), color=cq.Color(0.2, 0.4, 0.6))
    ref = os.path.join(d, "držák 0.39.step")
    a.export(ref)                                           # inside viewer/: real STEP, as 0.39 wrote it
    f = native.save(a, os.path.join(d, "držák.cad4ai"))
    new = os.path.join(d, "držák nový.step")
    export.export(f, "step", new)
    worst, hist, counts = _compare_steps(ref, new)
    assert len(hist) >= 3 and counts["refs"] > counts["labels"] - 1 and counts["labels"] >= 5, (hist, counts)
    print(f"  demo: {len(core.load(ref))} solids, worst relative volume diff {worst:.2e}, colours {len(hist)}, {counts}")
    # the CLI: default out next to the folder; manifest path accepted; one short line
    r = _cli("export", os.path.join(f, "manifest.json"))
    assert r.returncode == 0 and r.stdout.strip() == f"exported {os.path.join(d, 'držák.step')}", (r.stdout, r.stderr)
    _compare_steps(ref, os.path.join(d, "držák.step"))
    # convert: a faithful copy of the converted folder
    out = os.path.join(d, "kopie.cad4ai")
    r = _cli("convert", ref, "--out", out)
    assert r.returncode == 0 and r.stdout.strip() == f"converted {out}", (r.stdout, r.stderr)
    r = _cli("convert", ref)
    dflt = os.path.join(d, "držák 0.39.cad4ai")
    assert r.returncode == 0 and os.path.isdir(dflt) and native.is_native(dflt), (r.stdout, r.stderr)
    cache = native.from_step(ref)
    assert native.read_manifest(out) == native.read_manifest(cache) and sorted(
        os.listdir(os.path.join(out, "shapes"))) == sorted(os.listdir(os.path.join(cache, "shapes")))
    # STEP -> folder -> STEP. (CadQuery writes a non-ASCII name as raw UTF-8 bytes and OCC reads them back as Latin-1,
    # so such a name is mojibake in every STEP read; a second trip would encode it again: ASCII model here.)
    asc = os.path.join(d, "ascii.step")
    _demo().export(asc)
    cp = os.path.join(d, "ascii.cad4ai")
    assert _cli("convert", asc).returncode == 0
    back = os.path.join(d, "zpet.step")
    export.export(cp, "step", back)
    _compare_steps(asc, back)
    # a lone shape stays a lone shape; other formats come from the folder
    lone = native.save(cq.Workplane().box(10, 20, 30).faces(">Z").hole(4), os.path.join(d, "kostka.cad4ai"))
    ls = os.path.join(d, "kostka.step")
    export.export(lone, "step", ls)
    assert [(i.name, i.path) for i in core.load(ls)] == [("kostka", "")], [(i.name, i.path) for i in core.load(ls)]
    for fmt, ext in (("stl", ".stl"), ("glb", ".glb"), ("brep", ".brep"), ("step-merged", ".merged.step")):
        o = os.path.join(d, "m" + ext)
        export.export(f, fmt, o)
        assert os.path.getsize(o) > 1000, fmt
    assert _cli("export", ref).returncode != 0              # a STEP is not a folder
    # convert never destroys an existing target: refused without --force, replaced with it, a plain file is an error
    keep = native.read_manifest(out)
    mark = os.path.join(out, "mine.txt")
    with open(mark, "w") as fh:
        fh.write("x")
    r = _cli("convert", asc, "--out", out)
    assert r.returncode != 0 and "refused" in r.stdout and os.path.isfile(mark) and native.read_manifest(out) == keep,         (r.stdout, r.stderr)
    r = _cli("convert", asc, "--out", out, "--force")
    assert r.returncode == 0 and not os.path.exists(mark) and native.read_manifest(out)["name"] == "ascii",         (r.stdout, r.stderr)
    assert not [x for x in os.listdir(d) if x.endswith((".tmp", ".old"))], os.listdir(d)
    blocked = os.path.join(d, "datei.cad4ai")
    with open(blocked, "w") as fh:
        fh.write("x")
    r = _cli("convert", asc, "--out", blocked, "--force")
    assert r.returncode != 0 and open(blocked).read() == "x", (r.stdout, r.stderr)


def test_multiroot(tmp):
    """A STEP with two free root assemblies -> convert -> export: same names and paths, both roots still free."""
    import cadquery as cq
    import export
    from cadquery.occ_impl.assembly import toCAF
    from cadtools import core, native

    def root(n, x):
        a, s = cq.Assembly(name=n), cq.Assembly(name=n + "_SUB")
        s.add(cq.Workplane().box(5, 5, 5), name=n + "_LEAF", color=cq.Color(0.1, 0.2, 0.3), loc=cq.Location((x, 0, 0)))
        s.add(cq.Workplane().sphere(2), name=n + "_BALL", loc=cq.Location((x, 9, 0)))
        a.add(s)
        a.add(cq.Workplane().box(2, 2, 2), name=n + "_TOP", loc=cq.Location((x, 20, 0)))
        return a
    ref = os.path.join(tmp, "dva koreny.step")
    native._write_roots([root("A", 0), root("B", 30)], ref)
    out = os.path.join(tmp, "dva koreny.cad4ai")
    assert _cli("convert", ref, "--out", out).returncode == 0
    m = native.read_manifest(out)
    assert {i["path"][0] for i in m["instances"]} == {"A", "B"}, [i["path"] for i in m["instances"]]
    new = os.path.join(tmp, "dva zpet.step")
    export.export(out, "step", new)
    A, B = core.load(ref), core.load(new)
    sig = lambda i: (i.name, "/".join("#" if x.isdigit() else x for x in i.path.split("/")))  # noqa: E731
    assert [sig(i) for i in A] == [sig(i) for i in B] and len(A) == 6, ([sig(i) for i in A], [sig(i) for i in B])
    assert {sig(i)[1].split("/")[0] for i in B} == {"A", "B"}
    _compare_steps(ref, new)
    one = native.to_assembly(out)                           # the single-assembly form wraps the roots
    assert {c.name for c in one.children} == {"A", "B"}


REL_ROUTER = 1e-9   # measured worst 6.6e-14 (both STEPs come from one writer)


def test_fidelity_router(tmp):
    """frezka.py built twice from a temp copy: CAD4AI_STEP=1 (0.39: real STEP) and normally (native folder)."""
    import shutil
    import subprocess
    import export
    src = os.path.join(os.path.dirname(HERE), "benchmark", "frezka-project", "model")
    runs = {}
    for k, env in (("step", {"CAD4AI_STEP": "1"}), ("native", {})):
        w = os.path.join(tmp, "router_" + k)
        os.makedirs(w)
        for fn in ("fz_common.py", "fz_parts.py", "fz_chain.py"):
            shutil.copy2(os.path.join(src, fn), w)
        with open(os.path.join(src, "frezka.py"), encoding="utf-8") as f:
            source = f.read().replace('os.path.expanduser("~/.CAD4Ai/lib")', repr(HERE), 1)
        script = os.path.join(w, "frezka.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(source)
        e = {**os.environ, **env, "PYTHONIOENCODING": "utf-8", "CAD4AI_HOME": os.path.join(tmp, "home_" + k)}
        e.pop("CAD4AI_OUT", None)
        e.pop("FREZKA_OUT", None)
        if k == "native":
            e.pop("CAD4AI_STEP", None)
        t0 = time.time()
        r = subprocess.run([sys.executable, script], cwd=w, env=e, capture_output=True,
                           text=True, encoding="utf-8")
        runs[k] = time.time() - t0
        assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
        if k == "native":
            assert "[CAD4Ai] saved frezka.cad4ai" in r.stdout, r.stdout[-1500:]
            assert not os.path.exists(os.path.join(w, "frezka.step"))
        else:
            assert os.path.isfile(os.path.join(w, "frezka.step"))
    t0 = time.time()
    new = os.path.join(tmp, "router_export.step")
    export.export(os.path.join(tmp, "router_native", "frezka.cad4ai"), "step", new)
    t_exp = time.time() - t0
    t0 = time.time()
    worst, hist, counts = _compare_steps(os.path.join(tmp, "router_step", "frezka.step"), new, rel=REL_ROUTER, max_merged=10)
    print(f"  router: build STEP {runs['step']:.1f} s, build native {runs['native']:.1f} s, export {t_exp:.1f} s, "
          f"compare {time.time() - t0:.1f} s; worst relative volume diff {worst:.2e}; colours {len(hist)}; {counts}")


def test_pack(tmp):
    import struct
    import numpy as np
    import cadquery as cq
    from cadtools import core, famreg, native
    from cadtools.std import part as std_part
    a = _demo()
    a.add(std_part("ISO 4032 M5"), name="NUT")
    famreg.apply_colors(a)
    wheel = cq.Assembly(name="Wheel").add(cq.Workplane().cylinder(4, 7), name="ŠROUB M5 č.1", color=cq.Color(0.5, 0.5, 0.5))
    a.add(wheel, name="W1", loc=cq.Location((-40, 35, 0)))
    a.add(wheel, name="W2", loc=cq.Location((-40, -35, 0), (0, 1, 0), 90))
    path = native.save(a, os.path.join(tmp, "Moje modely", "držák.cad4ai"))
    assert native.pack(path, cached_only=True) is None
    packed = native.pack(path)
    assert native.pack(path, cached_only=True) == packed
    shapes = native.read_manifest(path)["shapes"]
    cache = os.path.join(path, "mesh")
    assert sorted(n.split("-q")[0] for n in os.listdir(cache)) == sorted(shapes)

    assert json.loads(packed[4:4 + struct.unpack_from("<I", packed)[0]])["v"] == 2   # each mesh once
    packed = native.expand_pack(packed)   # = what the browser builds from it
    size, = struct.unpack_from("<I", packed)
    header = json.loads(packed[4:4 + size])
    loaded = native.load(path)
    names = [p.name for p in loaded]
    assert header["v"] == 1 and [p["name"] for p in header["parts"]] == names
    assert "PAIR#2" in names and "ŠROUB M5 č.1~2" in names
    colors = native.colors(path)
    assert colors["names"] == names
    bounds = np.array([core.bbox(p.shape) for p in loaded]).reshape(-1, 2, 3)
    # Allow the deflection and the conservative boxes of rotated shapes used to choose it.
    tolerance = 0.003 * np.linalg.norm(bounds[:, 1, :].max(axis=0) - bounds[:, 0, :].min(axis=0))
    offset = 4 + ((size + 3) & ~3)
    for part, inst, (lowest, highest) in zip(header["parts"], loaded, bounds):
        name = part["name"]
        assert part["path"] == inst.path.split("/")[1:], part
        assert part["color"] == colors["colors"].get(name)
        positions = np.frombuffer(packed, "<f4", count=part["np"], offset=offset).reshape(-1, 3)
        offset += 4 * part["np"]
        normals = np.frombuffer(packed, "<f4", count=part["nn"], offset=offset).reshape(-1, 3)
        offset += 4 * part["nn"]
        triangles = np.frombuffer(packed, "<u4", count=part["ni"], offset=offset).reshape(-1, 3)
        offset += 4 * part["ni"]
        assert len(positions) == len(normals) and len(triangles) > 0
        assert np.all(positions >= lowest - tolerance) and np.all(positions <= highest + tolerance), name
        assert np.allclose(np.linalg.norm(normals, axis=1), 1), name
        assert triangles.max() < len(positions)
        end = 0
        for first, last, _ in part["fr"]:
            assert first == end and first <= last
            end = last + 1
        assert end == len(triangles)
        if name.startswith("ŠROUB"):
            assert np.allclose(part["color"], [0.21404114] * 3), part
        if name == "RAIL_M5x16_0":
            shaded = [color for _, _, color in part["fr"] if color is not None]   # the thread zone only
            assert part["color"] and len(shaded) == 1, part
        if name == "NUT":
            from cadtools import screws
            face_colors = [color for _, _, color in part["fr"] if color is not None]
            from cadtools import famreg
            expected = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                        for c in (round(v * famreg.THREAD_FACTOR, 4) for v in screws.METAL)]
            assert face_colors and np.allclose(face_colors, expected), part
        if name == "RAIL":  # outward normals and triangle winding agree, including reversed box faces
            pts = positions[triangles]
            cross = np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0])
            assert np.all(np.einsum("ij,ij->i", cross, normals[triangles[:, 0]]) > 0)
    assert offset == len(packed)

    cache_file = os.path.join(cache, os.listdir(cache)[0])
    with open(cache_file, "wb") as f:
        f.write(b"truncated")
    assert native.pack(path, cached_only=True) is None
    assert native.pack(path) == native.pack(path, cached_only=True)


def test_server_native(tmp):
    """The viewer server on a temp data dir: /api/open takes a .cad4ai folder (or its manifest) with a Czech name in a
    folder with a space; /api/latest reports format cad4ai, the folder as path and step, the manifest's times and the
    script that writes <stem>.cad4ai; a folder and an older same-stem .step list as one model with the native path (a
    newer .step wins); shapes/ inside the folder is never listed; variants name@label.cad4ai."""
    import http.client
    import threading
    import cadquery as cq
    from cadtools import native
    import server as S
    S.Handler.log_message = lambda *a: None
    proj = os.path.join(tmp, "srv proj", "Moje modely")
    data = os.path.join(tmp, "srv proj", ".CAD4Ai")
    os.makedirs(data, exist_ok=True)
    S.STATE["data"] = data
    S.assist.APP_HOME = os.path.join(tmp, "srv home")
    step = os.path.join(proj, "držák.step")
    os.makedirs(proj, exist_ok=True)
    with open(step, "w") as fh:
        fh.write("ISO-10303-21; old")
    os.utime(step, (time.time() - 100, time.time() - 100))
    a = cq.Assembly(name="sestava")
    a.add(cq.Workplane().box(5, 5, 5), name="ŠROUB M5 č.1")
    f = native.save(a, os.path.join(proj, "držák.cad4ai"))
    native.save(a, os.path.join(proj, "držák@lehký.cad4ai"))
    with open(os.path.join(proj, "držák.py"), "w", encoding="utf-8") as fh:
        fh.write('assy.export("držák.cad4ai")\n')
    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def req(method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=60)
        c.request(method, path, body=body, headers={"Content-Type": "application/json"} if body is not None else {})
        r = c.getresponse()
        out = r.status, r.read()
        c.close()
        return out
    try:
        for p in (f, os.path.join(f, "manifest.json")):
            st, _ = req("POST", "/api/open", json.dumps({"path": p}))
            assert st == 200, st
            cur = json.loads(req("GET", "/api/latest")[1])
            assert cur["path"] == f and cur["step"] == f and cur["format"] == "cad4ai", cur
            assert cur["name"] == "držák.cad4ai" and cur["script"] == os.path.join(proj, "držák.py"), cur
            mt = os.path.getmtime(os.path.join(f, "manifest.json")) * 1000
            assert abs(cur["mtimeMs"] - mt) < 1 and abs(cur["stepMtimeMs"] - mt) < 1, cur
        assert req("POST", "/api/open", json.dumps({"path": os.path.join(f, "shapes")}))[0] == 404
        lib = json.loads(req("GET", "/api/library")[1])
        mods = [m for m in lib["models"] if m["name"] == "držák"]
        assert len(mods) == 1 and mods[0]["path"] in (f, os.path.join(proj, "držák@lehký.cad4ai")), lib["models"]
        assert mods[0]["variants"] == ["lehký"], mods
        assert not any("shapes" in m["path"] for m in lib["models"]), lib["models"]
        var = json.loads(req("GET", "/api/variants")[1])
        assert sorted(i["label"] for i in var["items"]) == ["base", "lehký"], var
        assert next(i for i in var["items"] if i["label"] == "base")["path"] == f, var
        assert S.current()["format"] == "cad4ai"
        action = {"action": "model-of-script", "path": os.path.join(proj, "držák.py")}
        assert S.plugin_action(action, True)["ok"] and S.current()["path"] == f
        os.utime(step, None)                        # the STEP is now newer than the manifest: it wins
        os.utime(step, (time.time() + 50, time.time() + 50))
        base = next(i for i in json.loads(req("GET", "/api/variants")[1])["items"] if i["label"] == "base")
        assert base["path"] == step, base
        assert S.plugin_action(action, True)["ok"] and S.current()["path"] == step
        st, _ = req("POST", "/api/open", json.dumps({"path": step}))
        assert st == 200 and json.loads(req("GET", "/api/latest")[1])["format"] == "step"
    finally:
        srv.shutdown()
        srv.server_close()


def test_history(tmp):
    import gzip
    import http.client
    import struct
    import threading
    from pathlib import Path

    import cadquery as cq
    from cadtools import native
    import server as S

    root = Path(tmp) / "native-history"
    root.mkdir()
    S.STATE["data"] = str(root / "data")
    S.assist.APP_HOME = str(root / "home")
    S.Handler.log_message = lambda *a: None
    model = root / "table.cad4ai"
    manifest = model / "manifest.json"
    a = cq.Assembly(name="table").add(cq.Workplane().box(20, 15, 2), name="Top")
    native.save(a, model)
    first_data = manifest.read_bytes()
    S.open_model(str(model))
    first = S.snapshot_if_changed(S.current())
    time.sleep(0.02)
    a.add(cq.Workplane().cylinder(10, 1), name="Pin")
    native.save(a, model)
    second_data = manifest.read_bytes()
    second = S.snapshot_if_changed(S.current())
    hdir = Path(S.history_dir(str(model)))
    assert first != second
    assert (hdir / first / "manifest.json").read_bytes() == first_data
    assert (hdir / second / "manifest.json").read_bytes() == second_data
    assert len(list((hdir / "shapes").glob("*.brep"))) == 2

    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def req(method, url, body=None):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=60)
        try:
            c.request(method, url, body=json.dumps(body) if body else None)
            r = c.getresponse()
            data = r.read()
            assert r.status == 200, (r.status, data[:300])
            return data
        finally:
            c.close()

    try:
        versions = json.loads(req("GET", "/api/history"))
        assert [(v["id"], v["hasNative"]) for v in versions] == [(first, True), (second, True)]
        pack = req("GET", f"/api/history/file?id={first}&kind=cad4ai")
        n, = struct.unpack_from("<I", pack)
        assert [p["name"] for p in json.loads(pack[4:4 + n])["parts"]] == ["Top"]
        req("POST", "/api/history/restore", {"id": first})
        assert manifest.read_bytes() == first_data
        assert [p.name for p in native.load(model)] == ["Top"]

        legacy = hdir / "20000101-000000-000"
        legacy.mkdir()
        step = root / "old.step"
        native.write_step(a, str(step))
        (legacy / "model.step.gz").write_bytes(gzip.compress(step.read_bytes()))
        (legacy / "meta.json").write_text('{"time":0,"hasStep":true}', encoding="utf-8")
        req("POST", "/api/history/restore", {"id": legacy.name})
        assert [p.name for p in native.load(model)] == ["Top", "Pin"]

        step = root / "plate.step"
        native.write_step(a, str(step))
        req("POST", "/api/open", {"path": str(step)})
        old = json.loads(req("GET", "/api/latest"))["version"]
        os.utime(step, (time.time() - 2,) * 2)
        native_model = native.save(a, root / "plate.cad4ai")
        req("POST", "/api/open", {"path": native_model})
        assert any(v["id"] == old and v["hasStep"] for v in json.loads(req("GET", "/api/history")))
    finally:
        srv.shutdown()
        srv.server_close()


TESTS = {"roundtrip": test_roundtrip_names, "repeat": test_repeat, "colours": test_colours,
         "dedup": test_dedup_and_resave, "race": test_race, "czech": test_czech, "lone": test_lone,
         "from_step": test_from_step, "fp": test_fingerprint_free, "parts_info": test_parts_info,
         "convrace": test_convert_race, "prune": test_prune, "redirect": test_redirect_script,
         "sandbox": test_sandbox_never_real, "expect": test_expect_native, "fidelity": test_fidelity, "multiroot": test_multiroot,
         "pack": test_pack, "server_native": test_server_native, "history": test_history}
SLOW = {"fidelity_router": test_fidelity_router}

if __name__ == "__main__":
    TESTS.update(SLOW)
    names = [n for n in sys.argv[1:] if n != "slow"]
    pick = names or [n for n in TESTS if n not in SLOW]
    if "slow" in sys.argv[1:] and not any(n in SLOW for n in pick):
        pick += list(SLOW)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")   # caches of this run only
        for n in pick:
            t0 = time.time()
            TESTS[n](tmp)
            print(f"{n} ok ({time.time() - t0:.1f} s)")
    print("OK")
