"""cadtools.speed: remembered operations give what CadQuery gives, notice every change, and never serve a stale box."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402

from cadtools import speed  # noqa: E402

V = cq.Vector


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    """An empty store of its own; every box is slow enough to keep."""
    s = speed._Store(str(tmp_path / "ops.sqlite"))
    monkeypatch.setattr(speed, "STORE", s)
    monkeypatch.setattr(speed, "MIN_BOX", 0.0)
    monkeypatch.delenv("CAD4AI_NOCACHE", raising=False)
    for k in speed.STATS:
        speed.STATS[k] = 0
    yield s
    s.close()


def _box(x=10, at=(0, 0, 0)):
    return cq.Solid.makeBox(x, 10, 10, V(*at))


def _delta(fn):
    a = dict(speed.STATS)
    r = fn()
    return r, {k: speed.STATS[k] - a[k] for k in a}


# ---------------------------------------------------------------- boxes

def test_box_once_and_per_tolerance():
    s = _box()
    _, d = _delta(lambda: [s.BoundingBox() for _ in range(50)])
    assert d["box"] == 1 and d["box_hit"] == 0
    _, d = _delta(lambda: s.BoundingBox(0.1))
    assert d["box"] == 1


def test_box_from_the_store_is_the_same_box():
    c = cq.Solid.makeSphere(7).moved(cq.Location(V(1, 2, 3)))
    a = c.BoundingBox()
    b, d = _delta(lambda: cq.Solid.makeSphere(7).moved(cq.Location(V(1, 2, 3))).BoundingBox())
    assert d["box_hit"] == 1
    for n in ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax", "DiagonalLength"):
        assert abs(getattr(a, n) - getattr(b, n)) < 1e-12
    assert a.wrapped.GetGap() == b.wrapped.GetGap()


def test_moved_in_place_is_measured_again():
    s = _box(1)
    assert abs(s.BoundingBox().xmin) < 1e-6
    s.move(cq.Location(V(10, 0, 0)))          # in place
    assert abs(s.BoundingBox().xmin - 10) < 1e-6
    s.locate(cq.Location(V(0, 5, 0)))
    b = s.BoundingBox()
    assert abs(b.xmin) < 1e-6 and abs(b.ymin - 5) < 1e-6


def test_replaced_wrapped_is_measured_again():
    s = _box(1)
    s.BoundingBox()
    s.wrapped = _box(4).wrapped
    assert abs(s.BoundingBox().xlen - 4) < 1e-6


# ---------------------------------------------------------------- operations

def test_cut_is_remembered_and_a_change_is_seen():
    tool = lambda r: cq.Solid.makeCylinder(r, 30, V(5, 5, -5))  # noqa: E731
    a, d = _delta(lambda: _box().cut(tool(2)))
    assert d["miss"] == 1
    b, d = _delta(lambda: _box().cut(tool(2)))
    assert d == {"hit": 1, "miss": 0, "box_hit": 0, "box": 0}
    assert abs(a.Volume() - b.Volume()) < 1e-9 and len(a.Faces()) == len(b.Faces()) and b.isValid()
    assert type(a) is type(b)
    assert speed._bytes(a.wrapped) == speed._bytes(b.wrapped)     # the first run equals the second
    c, d = _delta(lambda: _box().cut(tool(2.000001)))
    assert d["miss"] == 1 and c.Volume() < b.Volume()
    moved = tool(2).moved(cq.Location(V(0.001, 0, 0)))
    assert _delta(lambda: _box().cut(moved))[1]["miss"] == 1
    assert _delta(lambda: _box().cut(tool(2), tol=0.01))[1]["miss"] == 1      # another setting
    assert _delta(lambda: _box().intersect(tool(2)))[1]["miss"] == 1          # another operation
    assert _delta(lambda: _box().fuse(tool(2)))[1]["miss"] == 1


def test_a_tool_moved_in_place_is_another_tool():
    t = cq.Solid.makeCylinder(2, 30, V(5, 5, -5))
    a = _box().cut(t)
    t.move(cq.Location(V(100, 0, 0)))
    assert abs(_box().cut(t).Volume() - 1000) < 1e-6 and a.Volume() < 1000


def test_chains_and_clean():
    def build():
        return _box().fuse(_box(10, (10, 0, 0))).clean()
    a, _ = _delta(build)
    b, d = _delta(build)
    assert d["hit"] == 2 and d["miss"] == 0
    assert len(a.Faces()) == len(b.Faces()) == 6 and type(a) is type(b)


def test_fillet_edges_are_told_apart():
    def f(i, r=1.0):
        s = _box()
        return s.fillet(r, [s.Edges()[i]])
    a, b = f(0), f(5)
    a2, d = _delta(lambda: f(0))
    assert d["hit"] == 1 and abs(a2.Center().toTuple()[0] - a.Center().toTuple()[0]) < 1e-9
    assert (a.Center() - b.Center()).Length > 1e-4
    assert _delta(lambda: f(0, 1.5))[1]["miss"] == 1


def test_workplane_results():
    def build():
        return cq.Workplane("XY").box(20, 20, 10).edges("|Z").fillet(2).faces(">Z").shell(-1).faces("<Z").workplane().hole(3)
    a = build().val()
    b, d = _delta(lambda: build().val())
    assert d["miss"] == 0 and d["hit"] >= 3
    assert abs(a.Volume() - b.Volume()) < 1e-9 and b.isValid()


def test_sweep():
    def build(r=3):
        path = cq.Wire.assembleEdges([cq.Edge.makeThreePointArc(V(0, 0, 0), V(3, 0, 7), V(10, 0, 10))])
        o = cq.Wire.makeCircle(r, V(0, 0, 0), V(0, 0, 1))
        i = cq.Wire.makeCircle(r - 1, V(0, 0, 0), V(0, 0, 1))
        return cq.Solid.sweep(o, [i], path, makeSolid=True, isFrenet=False)
    a = build()
    b, d = _delta(build)
    assert d["miss"] == 0 and abs(a.Volume() - b.Volume()) < 1e-9
    assert _delta(lambda: build(3.1))[1]["miss"] >= 1


def test_a_failing_operation_fails_again():
    def bad():
        s = _box()
        return s.fillet(80, s.Edges())
    for _ in range(2):
        with pytest.raises(Exception):
            bad()


def test_switched_off(monkeypatch):
    monkeypatch.setenv("CAD4AI_NOCACHE", "1")
    _, d = _delta(lambda: [_box().cut(_box(4)) for _ in range(2)])
    assert not any(d.values())


# ---------------------------------------------------------------- the store

def test_store_survives_the_process_and_damage(tmp_path):
    p = str(tmp_path / "x.sqlite")
    a = speed._Store(p)
    a.put(b"k", b"data")
    a.close()
    b = speed._Store(p)
    assert b.get(b"k") == b"data" and b.get(b"other") is None
    b.close()
    for f in os.listdir(tmp_path):
        if f.startswith("x.sqlite"):
            os.remove(tmp_path / f)
    (tmp_path / "x.sqlite").write_bytes(b"this is no database" * 100)
    c = speed._Store(p)
    assert c.get(b"k") is None and c.off      # switched off, nothing raised
    c.put(b"k", b"1")
    c.close()


def test_damaged_entry_is_computed_again(store, monkeypatch):
    monkeypatch.setenv("CAD4AI_LATER", "0")     # the store itself; with shapes made later: test_later.py
    r = _box().cut(_box(4))
    for k in list(store.new):
        store.new[k] = b"rubbish"
    s, d = _delta(lambda: _box().cut(_box(4)))
    assert d["hit"] == 0 and abs(s.Volume() - r.Volume()) < 1e-9


def test_prune_drops_the_oldest(store):
    for i in range(10):
        store.put(b"%d" % i, bytes(1000))
    store.flush()
    store.db.execute("update ops set t = cast(k as integer)")
    assert store.prune(max_mb=0.006) == 6
    assert store.get(b"0") is None and store.get(b"9") is not None


def test_sub_shapes_are_the_same_list():
    from cadquery.occ_impl.shapes import inverse_shape_LUT
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    s = cq.Workplane().box(5, 5, 5).edges("|Z").fillet(1).faces(">Z").workplane().hole(1).val()
    for kind, n in (("Vertex", 18), ("Edge", 27), ("Wire", 13), ("Face", 11), ("Shell", 1), ("Solid", 1), ("Compound", 1)):
        m = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(s.wrapped, inverse_shape_LUT[kind], m)
        old, got = list(m), s._entities(kind)
        assert len(got) == len(old) == n, (kind, len(got), len(old))
        assert all(a.IsEqual(b) for a, b in zip(old, got)), kind
    assert len(s.Faces()) == 11 and len(s.Solids()) == 1


def test_installed_once():
    f = cq.Shape.BoundingBox
    speed.install()
    assert cq.Shape.BoundingBox is f


if __name__ == "__main__":     # run_all.py and CI run every file as a script
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))


# ---------------------------------------------------------------- 3.35: a house rebuilt in 81 s instead of 15

def test_prune_keeps_the_many_small_ones(store):
    """By time alone one night of big organic shapes threw out all results of a house."""
    for i in range(300):
        store.put(b"house%d" % i, os.urandom(500))
    for i in range(20):
        store.put(b"organic%d" % i, os.urandom(400_000))
    store.flush()
    store._open().execute("update ops set t = t - 864000 where length(d) < 1000")   # the house: ten days ago
    store._open().execute("update ops set t = t - 3600 * 20 where length(d) > 1000")
    n = store.prune(6)
    left = [k for k, in store._open().execute("select k from ops")]
    assert n and sum(k.startswith(b"house") for k in left) == 300 and len(left) > 300


def test_entries_are_packed_and_old_ones_read(store):
    data = b"\n Open CASCADE " + b"0 1 2 3 " * 5000
    store.put(b"k", data)
    store.flush()
    raw, = store._open().execute("select d from ops where k = ?", (b"k",)).fetchone()
    assert raw.startswith(speed.PACKED) and len(raw) < len(data) / 5 and store.get(b"k") == data
    store._open().execute("insert or replace into ops values (?, ?, 0)", (b"old", data))     # written by 3.34
    assert store.get(b"old") == data


def test_a_flat_box_does_not_ask_the_store(store, monkeypatch):
    asked = []
    monkeypatch.setattr(store, "get", lambda k: asked.append(k))
    b = _box(4, (1, 2, 3)).BoundingBox()
    assert not asked and abs(b.xmin - 1) < 1e-6 and abs(b.xmax - 5) < 1e-6
    cq.Solid.makeSphere(3).BoundingBox()
    assert asked


def test_a_lasting_process_keeps_results_in_memory(store, monkeypatch):
    monkeypatch.setattr(speed, "KEEP_MB", 50)
    tool = cq.Solid.makeCylinder(2, 30, V(5, 5, -5))
    a = _box().cut(tool)
    store.flush()
    monkeypatch.setattr(store, "_open", lambda: 1 / 0)      # no question to the disk
    b, d = _delta(lambda: _box().cut(cq.Solid.makeCylinder(2, 30, V(5, 5, -5))))
    assert d["hit"] == 1 and speed._bytes(a.wrapped) == speed._bytes(b.wrapped)
