"""Verify cache hits, changing project data and repeated script polling."""
import builtins
import os
from pathlib import Path
import sys
import tempfile
import types
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def check_inputs(root):
    import cadquery as cq
    from cadtools import cache

    cfg = types.ModuleType("settings")
    cfg.width = 10
    file = root / "width.txt"
    file.write_text("10")

    @cache.cached_part
    def by_module():
        return cq.Solid.makeBox(cfg.width, 1, 1)

    @cache.cached_part
    def by_path():
        return cq.Solid.makeBox(float(file.read_text()), 1, 1)

    @cache.cached_part(dependencies=lambda: os.environ["CAD4AI_TEST_SIZE"])
    def by_dependency():
        return cq.Solid.makeBox(float(os.environ["CAD4AI_TEST_SIZE"]), 1, 1)

    @cache.cached_part
    def dynamic():
        return cq.Solid.makeBox(getattr(cfg, "width"), 1, 1)

    with patch.dict(os.environ, {"CAD4AI_TEST_SIZE": "10", "CAD4AI_NOCACHE": "0"}):
        def widths():
            return [round(f().BoundingBox().xlen) for f in (by_module, by_path, by_dependency, dynamic)]

        assert widths() == [10] * 4
        before = cache.STATS.copy()
        assert widths() == [10] * 4
        assert cache.STATS["hit"] == before["hit"] + 3, cache.STATS
        assert cache.STATS["skip"] == before["skip"] + 1
        cfg.width = 123
        file.write_text("123")
        os.environ["CAD4AI_TEST_SIZE"] = "123"
        assert widths() == [123] * 4
        assert widths() == [123] * 4


def check_library_parts():
    """A part drilled with cadtools' own tools is cached (its tables have no key), and a new library rebuilds it."""
    import cadquery as cq
    from cadtools import cache, prim, std
    from cadtools.prim import cut_all, hole_tools

    def points():
        return [(0, 0, 5)]

    @cache.cached_part
    def by_name():
        return cut_all(cq.Workplane("XY").box(20, 20, 10), hole_tools(points(), 5.0, 5, (0, 0, -1)))

    @cache.cached_part
    def by_module():
        prim.unit((1, 0, 0))
        std.dims("ISO 4762 M5x16")
        return cq.Solid.makeBox(7, 1, 1)

    with patch.dict(os.environ, {"CAD4AI_NOCACHE": "0"}):
        for part in (by_name, by_module):
            before = cache.STATS.copy()
            part()
            part()
            assert cache.STATS["skip"] == before["skip"], (part.__name__, cache.STATS)
            assert cache.STATS["hit"] == before["hit"] + 1, (part.__name__, cache.STATS)
            with patch.object(cache, "_library_version", lambda: "another"):
                part()
            assert cache.STATS["miss"] == before["miss"] + 2, (part.__name__, cache.STATS)


def check_discovery(root):
    from srv_base import find_script
    script = root / "shape.py"
    other = root / "helper.py"
    step = str(root / "shape.step")
    script.write_text('cq.exporters.export(w, Path(__file__).with_suffix(".step"))')
    other.write_text("# innocent helper")
    with patch("builtins.open", wraps=builtins.open) as op:
        assert find_script(step) == str(script)
        assert op.call_count == 2
        op.reset_mock()
        assert find_script(step) == str(script)
        assert op.call_count == 0
        other.write_text('cq.exporters.export(w, "shape.step")')
        assert find_script(step) == str(script)
        assert op.call_count == 1
        script.unlink()
        assert find_script(step) == str(other)
        other.write_text("# no export")
        assert find_script(step) is None
        script.write_text('asm.save("shape.step")')
        assert find_script(step) == str(script)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ["CAD4AI_HOME"] = str(root / "home")
        from cadtools import speed
        try:
            check_inputs(root)
            check_library_parts()
            check_discovery(root)
        finally:
            speed.STORE.close()
    print("OK")
