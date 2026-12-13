"""History and STEP cache regressions. Run as a script, with a scratch CAD4AI_HOME."""
import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch


def step_cache(root):
    import cadquery as cq
    from cadtools import core, native

    step = root / "plate.step"
    native.write_step(cq.Workplane("XY").box(1, 2, 3), str(step))
    cache = str(root / "conversion")
    converted = native.from_step(step, cache=cache)
    blob = native.pack(converted)
    name = core.load(step)[0].name
    key = core.file_key(step)
    native_key = native.from_step(step)

    step.with_suffix(".parts.json").write_text(json.dumps({"parts": {name: {"material": "S235"}}}))
    assert core.file_key(step) != key
    assert native.from_step(step, cached_only=True, cache=cache) == converted
    assert native.from_step(step, cache=cache) == converted
    assert native.pack(converted, cached_only=True) == blob
    assert native.from_step(step) == native_key
    assert core.load(step)[0].material == "S235"

    native.write_step(cq.Workplane("XY").box(4, 2, 3), str(step))
    assert native.from_step(step, cached_only=True, cache=cache) is None
    assert native.from_step(step, cache=cache) != converted


def paired_snapshots(root):
    import server
    import srv_history as history

    stl, step = root / "part.stl", root / "part.stp"
    stl.write_bytes(b"fixture STL")
    server.STATE["data"] = str(root / "data")
    server.open_model(str(stl))
    hdir = Path(history.history_dir(str(stl)))
    first = history.snapshot_if_changed(server.current())
    assert history.snapshot_if_changed(server.current()) == first

    step.write_bytes(b"first STEP")
    second = history.snapshot_if_changed(server.current())
    before = step.stat()
    step.write_bytes(b"other STEP")
    os.utime(step, ns=(before.st_atime_ns, before.st_mtime_ns + 2_000_000))
    third = history.snapshot_if_changed(server.current())
    assert len({first, second, third}) == 3
    assert (hdir / second / "model.step").read_bytes() == b"first STEP"
    assert (hdir / third / "model.step").read_bytes() == b"other STEP"
    assert history.snapshot_if_changed(server.current()) == third

    step.write_bytes(b"intermediate STEP")
    copy = history.shutil.copy2

    def copy_moving_step(src, dst):
        copy(src, dst)
        if Path(src) == step:
            step.write_bytes(b"final STEP")

    with patch.object(history.shutil, "copy2", copy_moving_step):
        assert history.snapshot_if_changed(server.current()) is None
    assert history.history_versions(hdir) == [first, second, third]
    finished = history.snapshot_if_changed(server.current())
    assert (hdir / finished / "model.step").read_bytes() == b"final STEP"

    step.unlink()
    fourth = history.snapshot_if_changed(server.current())
    assert fourth not in {first, second, third, finished}
    assert not (hdir / fourth / "model.step").exists()

    server.Handler.log_message = lambda *a: None
    with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as httpd:
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        def restore(vid):
            with_connection = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
            try:
                with_connection.request("POST", "/api/history/restore", json.dumps({"id": vid}))
                reply = with_connection.getresponse()
                data = reply.read()
                assert reply.status == 200 and json.loads(data)["ok"], (reply.status, data)
            finally:
                with_connection.close()

        try:
            restore(second)
            assert step.read_bytes() == b"first STEP"
            restore(first)
            assert not step.exists()
            assert stl.read_bytes() == b"fixture STL"
        finally:
            httpd.shutdown()
            thread.join()


def retained_shapes(root):
    import cadquery as cq
    from cadtools import native
    import project
    import srv_history as history

    model = str(root / "model.cad4ai")
    hdir = history.history_dir(model)
    archive = root / "archive"

    def save(width):
        assembly = cq.Assembly(name="model").add(cq.Workplane("XY").box(1, 1, 1), name="Shared")
        assembly.add(cq.Workplane("XY").box(width, 2, 1), name="Changing")
        native.save(assembly, model)
        return history.snapshot_if_changed({"path": model, "format": "cad4ai"})

    first, second, third = (save(width) for width in (2, 3, 4))
    shapes = Path(hdir) / "shapes"
    assert len(list(shapes.glob("*.brep"))) == 4
    entered, finish, pruned = threading.Event(), threading.Event(), threading.Event()
    from cadtools import fsutil
    atomic_copy = fsutil.atomic_copy

    def copy(src, dst):
        if str(dst).startswith(str(archive)) and str(src).endswith(".brep"):
            entered.set()
            assert finish.wait(10)
        return atomic_copy(src, dst)

    def prune():
        try:
            return history.prune_history(hdir, keep=1)
        finally:
            pruned.set()

    with patch.object(fsutil, "atomic_copy", copy), ThreadPoolExecutor(2) as pool:
        export = pool.submit(project.copy_history, hdir, str(archive), True)
        try:
            assert entered.wait(10)
            removing = pool.submit(prune)
            assert not pruned.wait(0.1), "pruning must wait for the archive reader"
        finally:
            finish.set()
        assert export.result(timeout=10) == 3 and removing.result(timeout=10) == 2
    assert history.history_versions(hdir) == [third]
    assert len(list(shapes.glob("*.brep"))) == 2
    assert history.history_versions(archive) == [first, second, third]
    for version in (first, second, third):
        assert native.pack(archive / version, shapes_dir=archive / "shapes")
    project.copy_history(hdir, str(archive), True)
    assert history.history_versions(archive) == [first, second, third]

    bad = Path(hdir) / third / "manifest.json"
    bad.write_text("invalid json")
    orphan = shapes / "0000000000000000.brep"
    orphan.write_bytes(b"fixture shape with unknown references")
    history.prune_history(hdir, keep=1)
    assert orphan.exists(), "a broken retained manifest must block deletion"


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory(prefix="cad4ai-history-test-") as temp:
        root = Path(temp)
        os.environ["CAD4AI_HOME"] = str(root / "home")
        os.environ["CAD4AI_SC_SYNC"] = "0"
        from cadtools import speed

        try:
            for check in (step_cache, paired_snapshots, retained_shapes):
                work = root / check.__name__
                work.mkdir()
                check(work)
                print(f"{check.__name__}: OK")
        finally:
            speed.STORE.close()
