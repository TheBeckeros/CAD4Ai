"""python viewer/test_native.py [name ...] : native model format <name>.cad4ai/ (PLAN.md phase F1).

roundtrip  save -> load gives the names, owners, volumes, centres and parts.json info of today's STEP read; real
           sub-assembly paths
repeat     a sub-assembly placed twice: name~2 (the STEP read gives a number there)
colours    part colours and thread-ring face colours are stored; the face indices name the ring faces of the BREP
dedup      instances of one shape share one file; a re-save writes and measures only what changed and prunes the
           rest; a reader holding the previous manifest retries
czech      diacritics and spaces in part names and folder paths
lone       a lone Workplane / one-node assembly is named as its STEP; .step targets and manifest paths map to the
           folder; a manifest of another format version is refused
"""
import json
import os
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _demo(post_h=30):
    """Sub-assembly Frame (RAIL + 3 library screws with thread rings), POST (a union, turned), PAIR (2 solids), ARM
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
    from OCP.BRep import BRep_Builder
    from OCP.BRepTools import BRepTools
    from OCP.TopoDS import TopoDS_Shape
    from cadtools import core, native, screws
    a = _demo()
    f = native.save(a, os.path.join(tmp, "c.cad4ai"))
    m = native.read_manifest(f)
    rail = next(i for i in m["instances"] if i["name"] == "RAIL")
    assert max(abs(x - y) for x, y in zip(rail["color"], [0.3, 0.3, 0.35])) < 1e-6 and len(rail["color"]) == 3, rail
    assert next(i for i in m["instances"] if i["name"] == "POST").get("color") is None
    inst = next(i for i in m["instances"] if i["name"] == "RAIL_M5x16_0")
    screw = m["shapes"][inst["shape"]]
    assert screw["face_colors"] and all(len(c) == 3 for c in screw["face_colors"].values())
    rings = next(n for k, n in a.traverse() if k == "RAIL_M5x16_0")._subshape_colors
    assert len(screw["face_colors"]) == len(rings), (len(screw["face_colors"]), len(rings))
    assert all(max(abs(x - y) for x, y in zip(c, screws.THREAD_DARK)) < 1e-6 for c in screw["face_colors"].values())
    assert not any("face_colors" in i for i in m["instances"])               # copies coloured as their shape
    # the indices name the ring faces of the stored BREP as any OCC reader sees it (TopExp_Explorer order, no repeats)
    shp = TopoDS_Shape()
    BRepTools.Read_s(shp, os.path.join(f, "shapes", inst["shape"] + ".brep"), BRep_Builder())
    order = []
    for fc in core.faces(shp):
        if not any(fc.IsSame(o) for o in order):
            order.append(fc)
    assert len(order) == screw["faces"]
    assert sorted(_face_sig(order[int(k)]) for k in screw["face_colors"]) == sorted(_face_sig(s.wrapped) for s in rings)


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
    code = ("import sys, time; sys.path.insert(0, %r); import test_native as t; from cadtools import native\n"
            "for k in range(10):\n    native.save(t._demo(post_h=40 - 10 * (k %% 2)), %r); time.sleep(0.2)\n" % (HERE, f))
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


TESTS = {"roundtrip": test_roundtrip_names, "repeat": test_repeat, "colours": test_colours,
         "dedup": test_dedup_and_resave, "race": test_race, "czech": test_czech, "lone": test_lone}

if __name__ == "__main__":
    pick = sys.argv[1:] or list(TESTS)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")   # caches of this run only
        for n in pick:
            t0 = time.time()
            TESTS[n](tmp)
            print(f"{n} ok ({time.time() - t0:.1f} s)")
    print("OK")
