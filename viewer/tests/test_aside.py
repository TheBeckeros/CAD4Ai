"""cadtools.aside: helper processes measure, mesh and write out the new shapes of a build. The saved model is the same file by file, the
builder does none of it itself (counted, not timed), and it does everything itself as soon as a helper is missing."""
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402

from cadtools import aside, core, native, speed  # noqa: E402


@pytest.fixture(scope="module")
def pool():
    p = aside.Pool(2)
    end = time.time() + 60
    while p.ready < 2 and time.time() < end:
        time.sleep(0.05)
    assert p.ready == 2
    yield p
    for x in p.procs:
        x.kill()


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    s = speed._Store(str(tmp_path / "ops.sqlite"))
    monkeypatch.setattr(speed, "STORE", s)
    for n in ("CAD4AI_NOCACHE", "CAD4AI_LATER", "CAD4AI_OUT", "CAD4AI_ASIDE"):
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setattr(aside, "SMALL", 0)
    monkeypatch.setattr(aside, "_Q", {})
    monkeypatch.setattr(aside, "STATS", {"sent": 0, "used": 0})
    speed.install()
    yield
    s.close()


@pytest.fixture
def own(monkeypatch):
    """What the builder computes itself."""
    n = []
    for o, f in ((native, "_shape_entry"), (native, "_local_mesh_blob"), (core, "brep_text")):
        monkeypatch.setattr(o, f, lambda *a, _r=getattr(o, f), _f=f, **k: (n.append(_f), _r(*a, **k))[1])
    return n


def clean():
    for d in (core.PART_BREP, core._COMPOUNDS, core._LOCAL):
        d.clear()
    aside.forget()


def model(d, x):
    """A plate with holes, a fillet and a copy; every part goes to a helper as _watch() does it."""
    plate = cq.Workplane("XY").box(x, 40, 6).faces(">Z").workplane().rarray(12, 12, 3, 2).hole(4).edges("|Z").fillet(3)
    post = cq.Workplane("XY").cylinder(30, 5).cut(cq.Workplane("XY").box(3, 30, 40))
    a = cq.Assembly(name="m")
    for name, w, loc in (("PLATE", plate, None), ("POST", post, cq.Location(cq.Vector(0, 0, 18))), ("POST_2", post, cq.Location(cq.Vector(15, 0, 18)))):
        a.add(w, name=name, **({"loc": loc} if loc else {}))
        if aside.on():
            aside.offer(w.vals())
    return native.save(a, os.path.join(d, "m.cad4ai"))


def files(folder):
    out = {}
    for sub in ("shapes", "mesh"):
        for n in os.listdir(os.path.join(folder, sub)):
            with open(os.path.join(folder, sub, n), "rb") as f:
                out[n] = f.read()
    man = native.read_manifest(folder)
    man.pop("saved")
    return json.dumps(man), out


def twice(d, last):
    """The model, looked at (it has meshes), then another size: what a change of a model on screen does."""
    os.makedirs(d, exist_ok=True)
    clean()
    native.pack(model(d, 60))
    clean()
    return files(model(d, last))


def test_same_files_and_the_builder_does_nothing_itself(tmp_path, monkeypatch, pool, own):
    monkeypatch.setattr(aside, "_POOL", None)
    want = twice(str(tmp_path / "alone"), 60.5)
    assert len(want[1]) == 4 and "_local_mesh_blob" in own
    speed.STORE.new.clear(), speed.STORE.ram.clear(), speed.STORE.notes.all.clear()
    speed.STORE.close()
    monkeypatch.setattr(speed, "STORE", speed._Store(str(tmp_path / "two.sqlite")))     # nothing is known from the first
    monkeypatch.setattr(aside, "_POOL", pool)
    clean()
    os.makedirs(tmp_path / "helped")
    native.pack(model(str(tmp_path / "helped"), 60))
    clean()
    own.clear()
    got = files(model(str(tmp_path / "helped"), 60.5))
    assert got == want
    assert aside.STATS["used"] and not own, own


def test_back_to_the_size_before(tmp_path, monkeypatch, pool, own):
    """Its geometry is remembered, so nothing goes to a helper as it is added; the save sends it."""
    monkeypatch.setattr(aside, "_POOL", pool)
    d = str(tmp_path)
    twice(d, 60.5)
    clean()
    own.clear()
    used = aside.STATS["used"]
    model(d, 60)
    assert aside.STATS["used"] > used and not own, own


def test_a_helper_gives_what_the_builder_would(pool):
    s = cq.Workplane("XY").box(30, 20, 10).edges().fillet(2).cut(cq.Workplane("XY").cylinder(20, 4)).val().wrapped
    data = aside._bytes([s])
    entry, q, mesh, text = aside.work(data, 40)
    c = aside._shape(data)
    assert text == core.brep_text(c) and mesh == native._local_mesh_blob(aside._shape(data), 2 ** 10 / 1000)
    assert entry == native._shape_entry(c, native._face_map(c)) and q == 40


def test_no_text_when_the_shape_read_back_is_written_in_another_order(monkeypatch):
    data = aside._bytes([cq.Solid.makeBox(1, 2, 3).wrapped])
    assert aside.work(data, None)[3]
    monkeypatch.setattr(speed, "_bytes", lambda s: b"another order")
    entry, _, mesh, text = aside.work(data, None)
    assert text is None and mesh is None and entry["solids"] == 1     # the builder writes it


@pytest.mark.parametrize("how", ["off", "not ready", "dead"])
def test_without_helpers_the_builder_does_it(tmp_path, monkeypatch, own, how):
    monkeypatch.setattr(aside, "_POOL", None)
    want = twice(str(tmp_path / "alone"), 61)
    p = aside.Pool(0 if how != "dead" else 1)
    monkeypatch.setattr(aside, "_POOL", p)
    monkeypatch.setattr(aside, "WAIT", 5)
    if how == "off":
        p.ready = 1
        monkeypatch.setenv("CAD4AI_ASIDE", "0")
    if how == "dead":
        end = time.time() + 60
        while not p.ready and time.time() < end:
            time.sleep(0.05)
        p.procs[0].kill()       # it still counts as ready: nobody has noticed
    t = time.time()
    assert twice(str(tmp_path / "helped"), 61) == want
    assert time.time() - t < 20 and not aside.STATS["used"]


def test_nothing_is_kept_after_the_build(pool, monkeypatch):
    monkeypatch.setattr(aside, "_POOL", pool)
    aside.offer([cq.Solid.makeBox(7, 8, 9)])
    assert pool.jobs
    aside.forget()
    assert not pool.jobs and pool.todo.empty()


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
