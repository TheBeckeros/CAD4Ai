"""An update of a model on screen brings only its new meshes (native._pack `have`), the page puts it together with those it holds
(tests/shortpack.test.mjs), and meshes just written are read side by side, not one after another."""
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
from collections import OrderedDict

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import cadquery as cq  # noqa: E402

from cadtools import native  # noqa: E402


def save(d, x):
    a = cq.Assembly(name="m")
    for i in range(6):
        a.add(cq.Workplane("XY").box(5 + i, 5, 5), name=f"P{i}", loc=cq.Location(cq.Vector(20 * i, 0, 0)))
    a.add(cq.Workplane("XY").box(x, 9, 9).edges().fillet(1), name="NEW")
    return native.save(a, os.path.join(str(d), "m.cad4ai"))


def head(pack):
    return json.loads(pack[4:4 + struct.unpack_from("<I", pack)[0]])


@pytest.fixture
def memo(monkeypatch):
    monkeypatch.setattr(native, "MESH_MEMO", OrderedDict())
    monkeypatch.setattr(native, "PACKED", OrderedDict())
    monkeypatch.setattr(native, "_MEMO_SIZE", [0])


def test_only_the_new_mesh_travels(tmp_path, memo, monkeypatch):
    first = native.pack(save(tmp_path, 10))
    tag = head(first)["tag"]
    m = save(tmp_path, 10.5)
    full, short = native.pack(m), native.pack(m, have=tag)
    assert [bool(h.get("have")) for h in head(short)["meshes"]] == [True] * 6 + [False]
    assert len(short) < len(full) and head(short)["parts"] == head(full)["parts"] and head(short)["tag"] == head(full)["tag"] != tag
    assert native.pack(m, have="unknown") == full          # the server was started anew
    monkeypatch.setenv("CAD4AI_SHORT_PACK", "0")
    assert native.pack(m, have=tag) == full
    for n, b in (("first", first), ("full", full), ("short", short)):
        (tmp_path / n).write_bytes(b)
    if shutil.which("node"):
        r = subprocess.run(["node", os.path.join(HERE, "tests", "shortpack.test.mjs"), str(tmp_path)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr


def test_only_a_few_tags_are_kept(tmp_path, memo):
    for i in range(native.PACKED_MAX + 3):
        native.pack(save(tmp_path, 10 + i / 10))
    assert len(native.PACKED) == native.PACKED_MAX


def test_new_meshes_are_read_side_by_side(tmp_path, memo, monkeypatch):
    m = save(tmp_path, 10)
    full = native.pack(m)
    native.MESH_MEMO.clear()
    who, real = [], native._shape_mesh_file
    monkeypatch.setattr(native, "_shape_mesh_file", lambda *a: (who.append(threading.current_thread() is threading.main_thread()), real(*a))[1])
    assert native.pack(m) == full and len(who) == 7 and not any(who)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
