"""Parameter previews stage file operations and reject stale or partial saves."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def files_below(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def check_preview_io(root):
    import runner

    script = root / "report.py"
    script.write_text(
        'import os, sys\n'
        'from pathlib import Path\n'
        'assert Path("../outside-input.txt").read_text() == "fixture"\n'
        'W = 10\n'
        'source = Path("result.csv")\n'
        'assert source.is_file()\n'
        'source.replace("result.old.csv")\n'
        'assert not source.exists()\n'
        'assert Path("result.old.csv").read_text() == "saved"\n'
        'Path("remove.csv").unlink()\n'
        'assert not Path("remove.csv").exists()\n'
        'assert Path(sys.argv[0]) == Path(__file__)\n'
        'output = Path(__file__).with_suffix(".csv")\n'
        'fd = os.open(output, os.O_CREAT | os.O_WRONLY)\n'
        'with os.fdopen(fd, "w") as stream:\n'
        '    stream.write(str(W))\n'
        'if W == 20:\n'
        '    raise RuntimeError("build failed after file operations")\n',
        encoding="utf-8",
    )
    (root / "result.csv").write_text("saved", encoding="utf-8")
    (root / "remove.csv").write_text("keep", encoding="utf-8")
    (root.parent / "outside-input.txt").write_text("fixture", encoding="utf-8")
    before = files_below(root)
    paths = list(sys.path)
    with tempfile.TemporaryDirectory(prefix="cad4ai-preview-") as out:
        result = runner.run_preview(str(script), {"W": 15}, out)
        assert result["ok"], result["stderr"]
        assert files_below(root) == before
        assert Path(result["files"][str(root / "result.old.csv")]).read_text() == "saved"
        assert Path(result["files"][str(root / "report.csv")]).read_text() == "15"
        assert str(root / "result.csv") not in result["files"]
        assert str(root / "remove.csv") not in result["files"]
    with tempfile.TemporaryDirectory(prefix="cad4ai-preview-") as out:
        result = runner.run_preview(str(script), {"W": 20}, out)
        assert not result["ok"] and "build failed after file operations" in result["stderr"], result
    with tempfile.TemporaryDirectory(prefix="cad4ai-preview-") as out:
        result = runner.run_trace(str(script), out)
        assert result["ok"], result
    assert files_below(root) == before
    assert sys.path == paths, sys.path


def check_everyday_file_calls(root):
    """What scripts do around an export works in a preview as in a plain run, and leaves the project alone."""
    import runner

    (root / "keep.txt").write_text("saved", encoding="utf-8")
    (root / "sub").mkdir()
    (root / "sub" / "a.txt").write_text("a", encoding="utf-8")
    cases = {
        "folders": 'for _ in range(2):\n    os.makedirs("out/deep", exist_ok=True)\n    os.makedirs("out/b", exist_ok=True)\n'
                   '    Path("p").mkdir(exist_ok=True)\nassert os.path.isdir("out/deep") and os.path.isdir("p")\n',
        "written": 'open("new.txt", "w").write(str(W))\nassert os.path.exists("new.txt") and os.path.isfile("new.txt")\n'
                   'assert Path("new.txt").exists() and open("new.txt").read() == str(W)\n',
        "removed": 'os.remove("keep.txt")\nassert not os.path.exists("keep.txt") and not Path("keep.txt").is_file()\n'
                   'if os.path.exists("keep.txt"):\n    os.remove("keep.txt")\n',
        "fresh folder": 'if os.path.isdir("sub"):\n    shutil.rmtree("sub")\nos.makedirs("sub")\nopen("sub/b.txt", "w").write("b")\n'
                        'assert not os.path.exists("sub/a.txt") and os.path.exists("sub/b.txt")\n',
        "copies": 'shutil.copy("keep.txt", "c1.txt")\nshutil.copy2("keep.txt", "c2.txt")\nshutil.copyfile("keep.txt", "c3.txt")\n'
                  'shutil.copytree("sub", "sub2")\nshutil.copy2("sub/a.txt", "keep.txt")\n'
                  'assert all(open(f"c{i}.txt").read() == "saved" for i in (1, 2, 3))\n'
                  'assert open("sub2/a.txt").read() == "a" and open("keep.txt").read() == "a"\n',
        "modes": 'os.utime("keep.txt", (1, 1))\nos.chmod("keep.txt", 0o444)\nassert not os.path.exists("")\n',
    }
    before, stat_before = files_below(root), (root / "keep.txt").stat()
    here = os.getcwd()
    for name, body in cases.items():
        script = root / "everyday.py"
        script.write_text("import os, shutil\nfrom pathlib import Path\nos.chdir(os.path.dirname(os.path.abspath(__file__)))\n"
                          "W = 10\n" + body, encoding="utf-8")
        try:
            with tempfile.TemporaryDirectory(prefix="cad4ai-preview-") as out:
                result = runner.run_preview(str(script), {"W": 15}, out)
        finally:
            os.chdir(here)
        assert result["ok"], (name, result["stderr"])
        script.unlink()
        assert files_below(root) == before, (name, sorted(files_below(root)))
        assert sorted(p.name for p in root.iterdir()) == ["keep.txt", "sub"], name
        stat = (root / "keep.txt").stat()
        assert (stat.st_mode, stat.st_mtime_ns) == (stat_before.st_mode, stat_before.st_mtime_ns), name


def check_native_concurrency(root):
    import cadquery as cq
    import runner
    import srv_runner
    from cadtools import fsutil, native

    script, target = root / "assembly.py", root / "assembly.cad4ai"
    script.write_text(
        'import cadquery as cq\n'
        'from cadtools import native\n'
        'W = 10\n'
        'native.save(cq.Workplane("XY").box(W, 1, 1), "assembly.cad4ai")\n',
        encoding="utf-8",
    )
    assert runner.run(str(script))["ok"]
    model = {"path": str(target), "script": str(script), "format": "cad4ai"}

    def prepare(value):
        def run(script, preview):
            return runner.run_preview(script, preview["values"], preview["out"])
        with patch.object(srv_runner.RUNNER, "run", side_effect=run):
            result, staged = srv_runner.prepare_preview(model, {"W": value})
        assert result["ok"], result["stderr"]
        return staged

    def write_model(edge):
        part = cq.Workplane("XY").box(edge, 1, 1)
        native._write(str(target), target.stem, native._leaves(part, target.stem), source={})

    staged = prepare(12)
    manifest_ready = threading.Event()
    resume = threading.Event()
    export_entered = threading.Event()
    export_done = threading.Event()
    errors = []
    real_atomic_write = fsutil.atomic_write
    applied = []

    def delayed_write(path, data):
        if threading.current_thread() is saving and Path(path) == target / native.MANIFEST:
            manifest_ready.set()
            if not resume.wait(10):
                raise TimeoutError("Preview publication did not resume")
        return real_atomic_write(path, data)

    def save():
        try:
            applied.append(srv_runner.commit_preview(staged))
        except Exception as exc:
            errors.append(exc)

    def export():
        try:
            export_entered.set()
            write_model(15)
        except Exception as exc:
            errors.append(exc)
        finally:
            export_done.set()

    saving = threading.Thread(target=save, daemon=True)
    exporting = threading.Thread(target=export, daemon=True)
    try:
        with patch.object(fsutil, "atomic_write", delayed_write):
            saving.start()
            try:
                assert manifest_ready.wait(5), errors
                exporting.start()
                assert export_entered.wait(5)
                assert not export_done.wait(0.3), "the export bypassed the preview's model lock"
            finally:
                resume.set()
                saving.join(10)
                if exporting.ident:
                    exporting.join(10)
        assert not errors, errors
        assert applied and applied[0]["ok"], applied
        assert export_done.is_set()
        assert native.pack(str(target))
    finally:
        shutil.rmtree(staged["out"])

    staged = prepare(18)
    try:
        write_model(21)
        unchanged = files_below(root)
        assert srv_runner.commit_preview(staged) is None
        assert files_below(root) == unchanged
    finally:
        shutil.rmtree(staged["out"])


def check_panel_failure(root):
    import runner
    import srv_runner
    from cadtools import native, params
    from cadtools.sc import panel, serve

    script, target = root / "part.py", root / "part.cad4ai"
    script.write_text(
        'import cadquery as cq\n'
        'from cadtools import native\n'
        'W = 10\n'
        'native.save(cq.Workplane("XY").box(W, 1, 1), "part.cad4ai")\n'
        'if W == 12:\n'
        '    raise ValueError("postprocessing failed")\n',
        encoding="utf-8",
    )
    assert runner.run(str(script))["ok"]
    old_script = script.read_bytes()
    old_manifest = native.read_manifest(str(target))

    def run(script, preview):
        return runner.run_preview(script, preview["values"], preview["out"])

    with patch.object(srv_runner.RUNNER, "run", side_effect=run), patch.object(serve, "_script", return_value=str(script)), \
            patch.object(serve, "publish"), patch.object(serve, "refresh"), \
            patch.object(serve, "update", return_value={"open": True}) as sync, patch.object(panel, "snapshot"):
        for value in (12, 14):
            with patch.object(srv_runner, "write_params", side_effect=OSError("script is locked")):
                try:
                    serve.set_params("demo", str(target), {"W": value})
                except ValueError as exc:
                    assert ("postprocessing failed" if value == 12 else "script is locked") in str(exc), exc
                else:
                    raise AssertionError("SolidCraft reported success despite the failed edit")
            assert script.read_bytes() == old_script
            assert native.read_manifest(str(target)) == old_manifest
            assert native.pack(str(target))
        sync.assert_not_called()
        serve.set_params("demo", str(target), {"W": 14})
        sync.assert_called_once()
        assert params.parse_params(str(script))[0]["value"] == 14
        shape = native.load(str(target))[0].shape
        assert abs(native.core.props(shape)[0] - 14) < 1e-8


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="cad4ai-preview-integrity-") as td:
        root = Path(td)
        with patch.dict(os.environ, {"CAD4AI_HOME": str(root / "home"), "CAD4AI_SC_SYNC": "0"}):
            from cadtools import speed

            try:
                for check in (check_preview_io, check_everyday_file_calls, check_native_concurrency, check_panel_failure):
                    folder = root / check.__name__
                    folder.mkdir()
                    check(folder)
            finally:
                speed.STORE.close()
    print("test_preview_integrity: ok")
