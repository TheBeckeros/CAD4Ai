"""cadtools.later: known geometry is made when somebody looks at it. The same model comes out, a change is always seen, and a
rebuild makes the changed part only (counted, not timed: a clock says nothing on a busy PC)."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402

from cadtools import core, later, native, speed, threads  # noqa: E402

V = cq.Vector


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    s = speed._Store(str(tmp_path / "ops.sqlite"))
    monkeypatch.setattr(speed, "STORE", s)
    for n in ("CAD4AI_NOCACHE", "CAD4AI_LATER", "CAD4AI_OUT"):
        monkeypatch.delenv(n, raising=False)
    speed.install()
    yield s
    s.close()


@pytest.fixture
def made(monkeypatch):
    """How many shapes got their geometry later."""
    n, real = [], later.Cell.get
    monkeypatch.setattr(later.Cell, "get", lambda self: (n.append(1) if self.value is None else None, real(self))[1])
    return n


def plate(d=2.0, x=20):
    s = cq.Solid.makeBox(x, 10, 4).cut(cq.Solid.makeCylinder(d, 20, V(5, 5, -5)), cq.Solid.makeCylinder(1, 20, V(14, 5, -5)))
    return s.fuse(cq.Solid.makeBox(3, 3, 9, V(0, 0, 0))).clean()


def same(a, b):
    assert type(a) is type(b) and speed._bytes(a.wrapped) == speed._bytes(b.wrapped)


# ---------------------------------------------------------------- the same shape

def test_second_time_without_geometry_then_the_same(made):
    a = plate()
    assert not later.waits(a)
    made.clear()
    b = plate()
    assert later.waits(b) and not made
    assert a.Volume() == b.Volume()
    v = a.BoundingBox()          # noted under the digest: also for the one without geometry
    w = b.BoundingBox()
    assert (v.xmin, v.zmax, v.wrapped.GetGap()) == (w.xmin, w.zmax, w.wrapped.GetGap()) and not made
    assert len(b.Solids()) == len(a.Solids()) == 1
    same(a, b)


@pytest.mark.parametrize("build", [
    lambda: cq.Workplane().box(20, 20, 10).edges("|Z").fillet(2).faces(">Z").shell(-1).faces("<Z").workplane().hole(3).val(),
    lambda: cq.Workplane().polyline([(0, 0), (9, 0), (4, 7)]).close().extrude(5).translate((1, 2, 3)).rotate((0, 0, 0), (0, 1, 1), 33).val(),
    lambda: cq.Workplane().circle(9).circle(4).extrude(6).mirror("XZ").val(),
    lambda: cq.Compound.makeCompound(s for s in (cq.Solid.makeSphere(3), cq.Solid.makeTorus(9, 2).moved(cq.Location(V(1, 2, 3), V(0, 1, 0), 20)))),
    lambda: cq.Workplane().rect(30, 30, forConstruction=True).vertices().circle(2).extrude(4).combine().val(),
    lambda: cq.Solid.sweep(cq.Wire.makeCircle(3, V(), V(0, 0, 1)), [cq.Wire.makeCircle(2, V(), V(0, 0, 1))],
                           cq.Wire.assembleEdges([cq.Edge.makeThreePointArc(V(0, 0, 0), V(3, 0, 7), V(10, 0, 10))])),
])
def test_what_scripts_build(build, monkeypatch):
    monkeypatch.setenv("CAD4AI_LATER", "0")
    old = build()
    monkeypatch.delenv("CAD4AI_LATER")
    first, again = build(), build()
    for s in (first, again):
        assert type(s) is type(old) and s.isValid() == old.isValid() and s.forConstruction == old.forConstruction
        assert abs(s.Volume() - old.Volume()) < 1e-9 and (s.Center() - old.Center()).Length < 1e-9
        assert [len(getattr(s, n)()) for n in ("Solids", "Faces", "Edges", "Vertices")] == [len(getattr(old, n)()) for n in ("Solids", "Faces", "Edges", "Vertices")]


def test_the_members_share_their_faces():
    """Two halves of one split: made later they still are two solids of one shape."""
    def halves():
        c = cq.Solid.makeBox(10, 10, 10).fuse(cq.Solid.makeBox(10, 10, 10, V(20, 0, 0)))
        return c, c.Solids()
    halves()
    c, (a, b) = halves()
    assert later.waits(a) and later.waits(b)
    assert [s.wrapped.IsSame(w) for s, w in zip((a, b), c._entities("Solid"))] == [True, True]


# ---------------------------------------------------------------- a change is seen

def test_every_other_input_is_another_shape():
    plate(), plate(2.5), plate(2.0, 21)
    assert plate(2.5).Volume() < plate(2.0).Volume() < plate(2.0, 21).Volume()
    assert abs(plate(2.000001).Volume() - plate(2.0).Volume()) > 1e-6


def test_moved_in_place_after_it_was_used():
    """The operation is made later, but on what its inputs were when the script asked for it."""
    def build():
        a, t = cq.Solid.makeBox(10, 10, 10), cq.Solid.makeCylinder(2, 30, V(5, 5, -5))
        r = a.moved(cq.Location(V(1, 0, 0)))
        c = a.cut(t)
        a.move(cq.Location(V(100, 0, 0)))
        t.locate(cq.Location(V(0, 50, 0)))
        return a, r, c, a.cut(t)
    first = build()
    speed.STORE.close()
    os.remove(speed.STORE.path)       # nothing but the notes is left: everything is made by the operation itself
    again = build()
    assert later.waits(again[1]) and later.waits(again[2])
    for x, y in zip(first, again):
        p, q = x.BoundingBox(), y.wrapped and cq.Shape.cast(y.wrapped).BoundingBox()
        assert abs(p.xmin - q.xmin) < 1e-9 and abs(p.ymax - q.ymax) < 1e-9 and abs(x.Volume() - y.Volume()) < 1e-9


def test_moving_one_leaves_its_twin():
    cq.Solid.makeBox(1, 2, 3)
    a = cq.Solid.makeBox(1, 2, 3)
    c = cq.Compound.makeCompound([a])
    a.move(cq.Location(V(50, 0, 0)))
    assert abs(a.BoundingBox().xmin - 50) < 1e-6 and abs(c.BoundingBox().xmin) < 1e-6


def test_lost_or_damaged_entries_are_computed(store):
    v = plate().Volume()
    for k in list(store.new):
        store.new[k] = b"rubbish"
    b = plate()
    assert later.waits(b) and abs(cq.Shape.cast(b.wrapped).Volume() - v) < 1e-9


def test_damaged_notes_are_none(store):
    plate()
    store.close()
    k = store.notes.key
    store._open().execute("update ops set d = ? where k = ?", (b"rubbish", k))
    fresh = speed._Store(store.path)
    assert fresh.notes.get(("Volume",)) is None
    fresh.close()


def test_a_new_process_reads_the_notes(store, monkeypatch):
    a = plate()
    store.close()
    fresh = speed._Store(store.path)
    monkeypatch.setattr(speed, "STORE", fresh)
    b = plate()
    assert later.waits(b)
    same(a, b)
    fresh.close()


@pytest.mark.parametrize("name, value", [("CAD4AI_LATER", "0"), ("CAD4AI_NOCACHE", "1")])
def test_switched_off(monkeypatch, name, value):
    plate()
    monkeypatch.setenv(name, value)
    assert not later.waits(plate())


def test_a_missing_attribute_is_missing():
    cq.Solid.makeBox(1, 1, 1)
    for s in (cq.Solid.makeBox(1, 1, 1), cq.Workplane().box(3, 3, 3).val()):
        assert getattr(s, "_nothing", 7) == 7 and not hasattr(s, "nothing")


def test_an_operation_that_fails_fails_again():
    for _ in range(2):
        with pytest.raises(Exception):
            cq.Solid.makeBox(-1, 1, 0)


# ---------------------------------------------------------------- the save

def model(folder, n=30, change=5.0, thread=False):
    a = cq.Assembly(name="m")
    for i in range(n):
        s = cq.Solid.makeBox(10, 10, change if i == 7 else 5).cut(cq.Solid.makeCylinder(1 + i / 20, 20, V(5, 5, -5)))
        if thread and i == 3:
            threads.mark_axis(s, [((5, 5, 0), (0, 0, 1), 1 + i / 20, -1, 20, 0.7)])
        a.add(s, name=f"P{i:02d}", loc=cq.Location(V(20 * i, 0, 0)), color=cq.Color(0.2, 0.4, 0.6))
    out = native.save(a, os.path.join(folder, "m.cad4ai"))
    core.PART_BREP.clear()
    core._COMPOUNDS.clear()
    return out


def manifest(folder):
    with open(os.path.join(folder, native.MANIFEST), encoding="utf-8") as f:
        m = json.load(f)
    return m["instances"], m["shapes"]


def test_a_rebuild_makes_the_changed_part_only(tmp_path, made, monkeypatch):
    model(tmp_path)
    made.clear()     # (the box all of them start from is known from the second part on)
    model(tmp_path)
    assert not made, "an unchanged model was made anew"
    out = model(tmp_path, change=6.0)
    assert len(made) <= 4, f"{len(made)} shapes made for one changed part of 30"
    fast = manifest(out)
    monkeypatch.setenv("CAD4AI_NOCACHE", "1")
    full = manifest(model(tmp_path / "full", change=6.0))
    assert fast == full
    assert set(os.listdir(os.path.join(out, "shapes"))) == {h + ".brep" for h in fast[1]}


def test_into_an_empty_folder_everything_is_written(tmp_path):
    a = manifest(model(tmp_path / "a"))
    out = model(tmp_path / "b")
    assert manifest(out) == a
    assert len(core.load(out)) == 30 and abs(core.props(core.load(out)[0].shape)[0] - a[1][a[0][0]["shape"]]["vol"]) < 0.01


def test_a_thread_mark_is_kept_and_taken_away(tmp_path):
    clear = lambda: (threads.MARKS.clear(), threads.SCOPED.clear())  # noqa: E731
    clear()
    try:
        model(tmp_path)
        inst, shapes = manifest(model(tmp_path, thread=True))
        assert [i["name"] for i in inst if "threads" in shapes[i["shape"]]] == ["P03"]
        inst, shapes = manifest(model(tmp_path, thread=True))
        assert [i["name"] for i in inst if "threads" in shapes[i["shape"]]] == ["P03"]
    finally:
        clear()


def test_parts_without_a_name_and_coloured_faces(tmp_path, monkeypatch):
    def build(folder):
        a = cq.Assembly(name="m")
        two = cq.Compound.makeCompound([cq.Solid.makeBox(1, 1, 1), cq.Solid.makeBox(1, 1, 1, V(5, 0, 0))])
        a.add(two, name="TWO")
        a.add(cq.Solid.makeBox(2, 2, 2), name="NAUO1")
        s = cq.Solid.makeBox(3, 3, 3)
        a.add(s, name="RED")
        a.objects["RED"]._subshape_colors[s.Faces()[0]] = cq.Color(1, 0, 0)
        out = native.save(a, os.path.join(folder, "m.cad4ai"))
        core.PART_BREP.clear()
        return manifest(out)
    first, again = build(tmp_path), build(tmp_path)
    monkeypatch.setenv("CAD4AI_LATER", "0")
    old = build(tmp_path / "old")
    assert first == again == old and [i["name"] for i in old[0]] == ["TWO", "part3", "RED"]
    assert old[1][old[0][2]["shape"]]["face_colors"]


def test_a_check_after_the_save_makes_what_it_names(tmp_path, made):
    model(tmp_path)
    made.clear()
    a = cq.Assembly(name="m")
    for i in range(30):
        a.add(cq.Solid.makeBox(10, 10, 5).cut(cq.Solid.makeCylinder(1 + i / 20, 20, V(5, 5, -5))), name=f"P{i:02d}")
    folder = str(tmp_path / "m.cad4ai")
    leaves = native._leaves(a, "m", waiting=True)
    native._FRESH[native.folder_of(folder)] = native._write(folder, "m", leaves, source={})
    got = native.load(folder)
    assert len(got) == 30 and not made
    assert core.bbox(got[4].shape)[5] == pytest.approx(5) and 0 < len(made) <= 6


if __name__ == "__main__":     # run_all.py and CI run every file as a script
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
