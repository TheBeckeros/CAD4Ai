"""python viewer/tests/test_sc_writer.py : a .cad4ai model as SolidCraft design files (cadtools.sc.writer).

files     the parts file is a SolidCraft container: document, one STEP blob per shape, sub-assemblies as components,
          placements, colours, several solids of one part, a part repeated by name
ids       a part added, removed or moved never changes the numbers of the others; a name that comes back gets its old
repeat    an unchanged model rewrites nothing; a moved part rewrites only its chunk and converts no shape
chunks    a big model is split by sub-assembly, a shape with very many faces is kept apart, a small model is one file
place     a part never changes its parts file, a new one goes where there is room; lift: the file comes to stand for a
          shorter path; prepare: the saving process makes the STEP files
colours   coloured faces travel in the STEP, the same shape with other colours is another STEP
shell     a freeform shell (offset surfaces) arrives whole and its hole is still a cylinder
merge     a shape the fast reader refuses is written again with split faces merged, once, with the same volume
solidcraft (only where SolidCraft is installed) it opens the file: names, volumes, places and colours agree
"""
import json
import os
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_SC_SYNC"] = "0"      # no background process from a test

import cadquery as cq  # noqa: E402
from cadtools import native  # noqa: E402
from cadtools.sc import client, writer  # noqa: E402

TMP = tempfile.mkdtemp(prefix="sc čeština ")


def model(name="stroj", dx=0.0, extra=False, leg=True):
    a = cq.Assembly(name="STROJ")
    frame = cq.Assembly(name="RAM")
    frame.add(cq.Workplane("XY").box(100, 60, 10), name="DESKA", color=cq.Color(0.2, 0.4, 0.8))
    post = cq.Workplane("XY").cylinder(40, 5)
    for k, x in enumerate((-40, 40)):
        if leg or k == 0:
            frame.add(post, name=f"SLOUPEK_{k + 1}", loc=cq.Location(cq.Vector(x + dx * k, 0, 25)))
    if extra:
        frame.add(cq.Workplane("XY").box(7, 7, 7), name="NOVY", loc=cq.Location(cq.Vector(0, 0, 60)))
    a.add(frame)
    two = cq.Workplane("XY").newObject([cq.Solid.makeBox(5, 5, 5), cq.Solid.makeBox(5, 5, 5, cq.Vector(20, 0, 0))])
    a.add(two, name="PAR", loc=cq.Location(cq.Vector(0, 100, 0), cq.Vector(0, 0, 1), 90))
    return native.save(a, os.path.join(TMP, name + ".cad4ai"))


def doc(r, chunk=None):
    f = r["chunks"][chunk or next(iter(r["chunks"]))]["file"]
    with zipfile.ZipFile(os.path.join(r["folder"], f)) as z:
        return json.loads(z.read("document.json")), z.namelist()


def ids(d):
    return {c["name"]: c["id"] for c in d["components"]} | {o["name"]: o["id"] for o in d["occurrences"]}


def test_files():
    r = writer.write_parts(model())
    d, names = doc(r)
    assert r["folder"].endswith("stroj_sc") and list(r["chunks"]) == ["stroj"], r["chunks"]
    bodies = [n for n in names if n.startswith("blobs/") and n != writer.NO_STEP]
    assert len(bodies) == 4, names            # the two posts share one, PAR has two
    assert not client.find_cli() or all(n.endswith(".records") for n in bodies), names
    comp = {c["name"]: c for c in d["components"]}
    assert comp["DESKA"]["parent"] == comp["RAM"]["id"] and comp["RAM"]["parent"] == comp["PAR"]["parent"] == 0
    assert "STROJ" not in comp, "the model's top assembly is the file itself"
    assert [f["body_names"] for f in d["features"]][-2:] == [["PAR#1"], ["PAR#2"]], "each solid is an import of its own"
    assert d["body_components"]["PAR#2"] == comp["PAR"]["id"]
    occ = {o["name"]: o for o in d["occurrences"]}
    assert occ["SLOUPEK_2:1"]["transform"][3] == [40.0, 0.0, 25.0, 1.0]
    x = occ["PAR:1"]["transform"]
    assert abs(x[0][1] - 1) < 1e-9 and abs(x[1][0] + 1) < 1e-9, x                    # a quarter turn, column by column
    assert d["appearances"]["bodies"]["DESKA"]["color"] == [51, 102, 204]
    assert d["next_id"] > max(ids(d).values())


def test_ids():
    r = writer.write_parts(model("ids"))
    a = ids(doc(r)[0])
    b = ids(doc(writer.write_parts(model("ids", extra=True, leg=False)))[0])
    assert "SLOUPEK_2" not in b and "NOVY" in b
    assert all(b[k] == v for k, v in a.items() if k in b), (a, b)
    assert b["NOVY"] not in a.values()
    c = ids(doc(writer.write_parts(model("ids")))[0])
    assert c == a, "a part that comes back gets its old numbers"


def test_repeat():
    m = model("rep")
    assert writer.write_parts(m)["changed"] == ["rep"]
    r = writer.write_parts(m)
    assert r["changed"] == [] and r["steps_made"] == 0, r
    r = writer.write_parts(model("rep", dx=3))
    assert r["changed"] == ["rep"] and r["steps_made"] == 0, r


def test_chunks():
    keep = writer.CHUNK_PARTS, writer.HEAVY_FACES
    a = cq.Assembly(name="TOP")
    for g in ("A", "B"):
        s = cq.Assembly(name=g)
        for k in range(3):
            s.add(cq.Workplane("XY").box(2, 2, 2 + k), name=f"{g}_{k}", loc=cq.Location(cq.Vector(5 * k, 0, 0)))
        a.add(s)
    a.add(cq.Workplane("XY").box(50, 50, 4).rarray(8, 8, 5, 5).hole(3), name="SITO")
    m = native.save(a, os.path.join(TMP, "ch.cad4ai"))
    try:
        assert list(writer.write_parts(m)["chunks"]) == ["ch"]
        writer.CHUNK_PARTS, writer.HEAVY_FACES = 4, 20
        r = writer.write_parts(m)
        assert {k: v["parts"] for k, v in r["chunks"].items()} == {"A": 3, "B": 3, "SITO": 1}, r["chunks"]
        assert r["removed"] == ["ch"]
    finally:
        writer.CHUNK_PARTS, writer.HEAVY_FACES = keep


def test_place():
    """A part stays in its parts file for good; a new one goes where there is room; only the files touched are written."""
    keep = writer.CHUNK_PARTS, writer.ROOM
    m = os.path.join(TMP, "misto.cad4ai")
    where = lambda r: {n: (k, i) for k in r["chunks"] for n, i in ids(doc(r, k)[0]).items() if ":" in n}  # noqa: E731

    def save(names):
        a = cq.Assembly(name="TOP")
        for g in dict.fromkeys(n[0] for n in names):
            s = cq.Assembly(name=g)
            for n in names:
                if n[0] == g:
                    s.add(cq.Workplane("XY").box(2, 2, 2 + int(n[1:])), name=n)
            a.add(s)
        return native.save(a, m)
    try:
        writer.CHUNK_PARTS, writer.ROOM = 5, 4
        full = [f"A{k}" for k in range(6)] + [f"B{k}" for k in range(3)] + ["C0", "D0"]
        r = writer.write_parts(save(full))
        a = where(r)
        assert {k: v["parts"] for k, v in r["chunks"].items()} == {"misto": 2, "A": 4, "A (2)": 2, "B": 3}, r["chunks"]
        r = writer.write_parts(save(full + ["B9"]))                 # there is room
        assert r["changed"] == ["B"] and r["chunks"]["B"]["parts"] == 4
        r = writer.write_parts(save(full + ["B9", "B8"]))           # there is none
        assert r["changed"] == ["B (2)"], r["changed"]
        r = writer.write_parts(save([n for n in full if n != "A1"]))   # one gone: nobody moves up
        assert r["changed"] == ["A", "B"] and r["removed"] == ["B (2)"], r
        b = where(r)
        assert all(b[k] == v for k, v in a.items() if k != "A1:1"), (a, b)
        r = writer.write_parts(save(full))
        assert where(r) == a, "a part that comes back is where it was"
    finally:
        writer.CHUNK_PARTS, writer.ROOM = keep


def test_lift():
    """A part outside the sub-assembly the one file stood for: the others keep their numbers."""
    def save(more):
        a = cq.Assembly(name="TOP")
        s = cq.Assembly(name="S")
        for k in range(2):
            s.add(cq.Workplane("XY").box(2, 2, 2 + k), name=f"P{k}")
        a.add(s)
        if more:
            a.add(cq.Workplane("XY").box(9, 9, 9), name="VEN")
        return native.save(a, os.path.join(TMP, "lift.cad4ai"))
    a = ids(doc(writer.write_parts(save(False)))[0])
    b = ids(doc(writer.write_parts(save(True)))[0])
    assert "S" in b and all(b[k] == v for k, v in a.items()), (a, b)


def test_prepare():
    """The process that saved the model makes the STEP files; the parts are then written without the CAD kernel, and a
    cache that was emptied meanwhile is filled again."""
    m = model("pripr")
    writer.write_parts(m)
    b = cq.Assembly(name="STROJ")
    b.add(cq.Workplane("XY").box(11, 12, 13), name="JINY")
    native.save(b, m)
    writer.prepare(m)
    r = writer.write_parts(m)
    assert r["steps_made"] == 0 and r["changed"] == ["pripr"], r
    b.add(cq.Workplane("XY").box(14, 12, 13), name="DALSI")
    native.save(b, m)
    for d in (writer.STEP_CACHE, os.path.join(os.path.dirname(writer.STEP_CACHE), "sc_rec")):
        for root, _, files in os.walk(d):
            for f in files:
                os.remove(os.path.join(root, f))
    r = writer.write_parts(m)
    d, names = doc(r)
    assert len([n for n in names if n.startswith("blobs/") and n != writer.NO_STEP]) == 2, names
    assert {f.get("records_blob") or f["step_blob"] for f in d["features"]} <= set(names)


def test_colours():
    def save(c):
        b = cq.Workplane("XY").box(10, 10, 10)
        a = cq.Assembly(name="K")
        a.add(b, name="KOSTKA", color=cq.Color(0.5, 0.5, 0.5))
        a.children[-1].addSubshape(b.faces(">Z").val(), color=cq.Color(*c))
        return native.save(a, os.path.join(TMP, "col.cad4ai"))
    r = writer.write_parts(save((1, 0, 0)))
    d, names = doc(r)
    assert "appearances" not in d, "the colours are in the STEP"
    with zipfile.ZipFile(os.path.join(r["folder"], "parts", "col.sc")) as z:
        step = z.read(next(n for n in names if n.startswith("blobs/"))).decode("latin-1")
    assert "STYLED_ITEM" in step
    assert writer.write_parts(save((0, 1, 0)))["steps_made"] == 1
    man = native._model_manifest(os.path.join(TMP, "col.cad4ai"))
    i = man["instances"][0]
    key = writer._step_key(i["shape"], [man["shapes"][i["shape"]]["face_colors"], i["color"]])
    back = cq.Assembly.importStep(os.path.join(writer.STEP_CACHE, key + ".step"))
    tops = [s.Center().z for o in back.objects.values() for s, c in (getattr(o, "_subshape_colors", None) or {}).items()]
    assert tops == [5.0], f"the top face is the coloured one, not its neighbour: {tops}"


def test_shell():
    """A freeform shell has offset surfaces; SolidCraft's fast reader would silently leave those faces out."""
    b = (cq.Workplane("XY").ellipse(30, 20).workplane(offset=15).ellipse(24, 17).workplane(offset=15).ellipse(28, 15)
         .loft(combine=True).faces(">Z").shell(-2)).cut(cq.Workplane("XY").cylinder(80, 3))
    a = cq.Assembly(name="S")
    a.add(b, name="KRYT")
    m = native.save(a, os.path.join(TMP, "kryt.cad4ai"))
    r = writer.write_parts(m)
    d, names = doc(r)
    if not client.find_cli():
        return
    assert "records_blob" in d["features"][0], "the shell came through the fast reader whole"
    with client.Client(headless=True, allow=[TMP]) as c:
        c.tool("open", {"path": os.path.join(r["folder"], "parts", "kryt.sc")})
        g = c.call("inspect.measure")["bodies"][0]
        v, t = b.val().tessellate(0.01, 0.05)   # not Volume(): OCCT is 2 % off on these offset surfaces
        vol = abs(sum(v[i].dot(v[j].cross(v[k])) for i, j, k in t)) / 6
        assert g["closed"] and abs(g["volume_mm3"] / vol - 1) < 2e-3, (g, vol)
        assert g["face_types"].get("cylinder"), "the hole is still a cylinder: " + str(g["face_types"])


def test_merge():
    """A refused shape is written once more with its split faces merged, and only once."""
    b = cq.Workplane("XY").box(10, 10, 10)
    for k in range(1, 4):
        b = b.union(cq.Workplane("XY").box(10, 10, 10).translate((10 * k, 0, 0)), clean=False)
    a = cq.Assembly(name="M")
    a.add(b, name="PAS")
    m = native.save(a, os.path.join(TMP, "pas.cad4ai"))
    h = native.read_manifest(m)["instances"][0]["shape"]
    writer.write_parts(m)
    job, step = (m, h, h, {}, None, None), os.path.join(writer.STEP_CACHE, h + ".step")
    n = lambda: open(step, encoding="latin-1").read().count("ADVANCED_FACE(")  # noqa: E731
    before = n()
    done = os.path.join(writer.STEP_CACHE, h + ".merged")
    if os.path.exists(done):
        os.remove(done)
    assert before > 6 and writer._merge(job) and n() == 6, (before, n())
    assert not writer._merge(job), "not again"


def test_solidcraft():
    if not client.find_cli():
        print("  solidcraft: skipped (not installed)")
        return
    r = writer.write_parts(model("otevri"))
    with client.Client(headless=True, allow=[TMP]) as c:
        o = c.tool("open", {"path": os.path.join(r["folder"], "parts", "otevri.sc")})
        assert o["errors"] == 0, o
        body = {b["name"]: b for b in c.call("inspect.measure")["bodies"]}
        assert set(body) == {"DESKA", "SLOUPEK_1", "SLOUPEK_2", "PAR#1", "PAR#2"}, set(body)
        assert abs(body["DESKA"]["volume_mm3"] - 60000) < 0.1
        assert all(abs(x - y) < 1e-6 for x, y in zip(body["SLOUPEK_2"]["bbox"]["min"], (35, -5, 5))), body["SLOUPEK_2"]
        want = {i.name: i.shape for i in native.load(os.path.join(TMP, "otevri.cad4ai"))}
        bb = cq.Shape.cast(want["PAR#2"]).BoundingBox()
        assert all(abs(x - y) < 1e-4 for x, y in zip(body["PAR#2"]["bbox"]["min"], (bb.xmin, bb.ymin, bb.zmin)))
        assert c.call("appearance.list")["bodies"]["DESKA"]["color"] == "#3366cc"


if __name__ == "__main__":
    want = sys.argv[1:]
    for n, f in list(globals().items()):
        if n.startswith("test_") and (not want or n[5:] in want):
            f()
            print(n[5:] + ": ok", flush=True)
    print("OK")
