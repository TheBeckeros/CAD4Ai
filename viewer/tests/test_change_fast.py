"""From a change to the picture and back to the conversation (3.35): what must not wait for what.
- a save makes the meshes of its new shapes for a model that is looked at (the viewer started a Python of its own for them: 3 s);
- the page gets its answer before the version is stored (8 s for a house), the version comes all the same;
- the hook does not wait for checks that took too long last time (25 s for every small change);
- workers of the collision check read the parts of their pairs, not the whole model, and find the same;
- the line that makes a part is the one that called the project's helper, not the helper's own."""
import json
import os
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
import cadtools  # noqa: E402,F401
import cadquery as cq  # noqa: E402
import numpy as np  # noqa: E402
from cadtools import collide, core, native  # noqa: E402
from cadtools.insight import record  # noqa: E402

tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "m.cad4ai")


def model(n=3, w=10):
    a = cq.Assembly(name="m")
    a.add(cq.Workplane("XY").box(w, 10, 10), name="A")
    for i in range(n):
        a.add(cq.Workplane("XY").box(5, 5, 5).edges("|Z").chamfer(0.5 + i / 50).translate((100 * i + 6, 0, 0)), name=f"B{i}")
    return a


def split(blob):
    size, = struct.unpack_from("<I", blob)
    return json.loads(blob[4:4 + size]), np.frombuffer(blob, "<f4", offset=4 + size + (-size % 4))


def test_meshes():
    native.save(model(), path)
    assert not os.path.isdir(os.path.join(path, "mesh")), "a model nobody looks at gets no meshes"
    first = native.pack(path)
    native.save(model(w=11), path)
    assert native.pack(path, cached_only=True), "the mesh of the changed part is missing"
    shape = cq.Workplane("XY").box(3, 3, 3).cut(cq.Workplane("XY").cylinder(9, 1))
    a = model(w=11)
    a.add(shape, name="C")
    native.save(a, path)
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    assert all(BRep_Tool.Triangulation_s(f.wrapped, TopLoc_Location()) is None for f in shape.val().Faces()), "the script's shape was meshed"
    made = native.pack(path, cached_only=True)
    for f in os.listdir(os.path.join(path, "mesh")):
        os.remove(os.path.join(path, "mesh", f))
    own = native.pack(path)     # from the saved text of the shapes: the same but for the last bits
    assert own != first and split(made)[0] == split(own)[0]
    assert np.allclose(split(made)[1], split(own)[1], atol=1e-4), "another mesh than the viewer's own"


def test_workers_read_their_parts():
    native.save(model(8), path)
    some, all_ = native.Some(path), {i.name: i for i in core.load(path)}
    assert some.at.keys() == all_.keys()
    for n in ("A", "B3"):
        assert some[n].fp == all_[n].fp and core.bbox(some[n].shape) == core.bbox(all_[n].shape)
    assert set(some.got) == {"A", "B3"}
    a, b = collide.check(path, 0.5, parallel=False), None
    collide._init(path)
    got = [collide._job(p) for p in (("A", "B0"), ("B1", "B2"))]
    assert [r["kind"] for r in got] == ["COLLISION", "clearance"] and len(a["collisions"]) == 1, (got, a, b)


def test_version_later():
    import server as S
    import srv_history as H
    S.STATE["data"] = tempfile.mkdtemp()
    native.save(model(2), path)
    S.open_model(path)
    keep = H._snapshot_locked
    H._snapshot_locked = lambda *a: (time.sleep(0.8), keep(*a))[1]
    try:
        t = time.time()
        assert H.snapshot_soon(S.current()) is None and time.time() - t < 0.6
        assert H.snapshot_soon(S.current()) is None, "asked again while it is stored"
        H._SOON[os.path.normcase(os.path.abspath(path))].join(10)
        v = H.snapshot_soon(S.current())
        assert v and os.path.isfile(os.path.join(H.history_dir(path), v, "meta.json")) and len(H.history_versions(H.history_dir(path))) == 1
    finally:
        H._snapshot_locked = keep
    native.save(model(1), path)
    H._SLOW.clear()
    assert H.snapshot_soon(S.current(), wait=20) not in (None, v), "a small model has its version at once"


def test_hook_patience():
    import cc_hook as C
    p = C._took_file(path)
    assert C._patience([path], 25.0) == 25.0
    os.makedirs(os.path.dirname(p), exist_ok=True)
    for took, wait in ((96, 1.0), (4, 25.0)):
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"step": path, "s": took}, f)
        assert C._patience([path], 25.0) == wait
    assert C._patience([path], 0.0) == 0.0


def test_origin_is_the_caller():
    record.reset()
    a = cq.Assembly(name="h")

    def helper(name):
        a.add(cq.Workplane("XY").box(1, 1, 1), name=name)
    line = sys._getframe().f_lineno
    helper("P1")
    helper("P2")
    helper("P3")
    for i in range(4):
        helper(f"Q{i}")
    o = record._origins()
    me = os.path.basename(__file__)
    assert [o[k] for k in ("P1", "P2", "P3")] == [f"{me}:{line + i}" for i in (1, 2, 3)] and o["Q0"] == o["Q3"] == f"{me}:{line + 5}", o
    record.reset()
    assert record._origins() == {}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(name, "ok")
    print("OK")
