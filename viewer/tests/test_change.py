"""`cad4ai change`: values changed, read back and built in one command. A change that does not fit writes nothing and builds nothing (a script
built the old value for 20 s after an edit that had not happened); the build is the one a person would start, and the hook sees it."""
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from cadtools import change, timeline, where  # noqa: E402

SRC = f'''import os, sys
sys.path.insert(0, {HERE!r})
import cadtools
import cadquery as cq
from lib_room import WINDOWS

# --- Room ---
WALL_T = 300  # tloušťka zdi [mm] 200..500
OPEN = True  # otevřené
BUILDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "builds.txt")

with open(BUILDS, "a") as f:
    f.write(f"{{WALL_T}} {{OPEN}} {{WINDOWS}} {{os.environ.get('ROOM_KIND')}} {{sys.argv[1:]}}\\n")
a = cq.Assembly(name="room")
for name, x0, x1 in WINDOWS:
    a.add(cq.Workplane("XY").box(x1 - x0, WALL_T, 50), name=name)
if x1 == 666:
    raise ValueError("no such window")
print("Žluťoučký pokoj")
a.export(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"room@{{os.environ.get('ROOM_KIND', 'A')}}.cad4ai"))
'''
LIB = 'WINDOWS = [\r\n    ("OKNO_JIH", 1400, 2600),   # 1400\r\n    ("OKNO_SEVER", 400, 600),\r\n]\r\n'


@pytest.fixture
def room(tmp_path, monkeypatch):
    monkeypatch.setenv("CAD4AI_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CAD4AI_WARM", "0")
    monkeypatch.setenv("CAD4AI_LIVE", "0")
    monkeypatch.delenv("ROOM_KIND", raising=False)
    d = tmp_path / "work"
    d.mkdir()
    (d / "room.py").write_text(SRC, encoding="utf-8")
    (d / "lib_room.py").write_bytes(LIB.encode())
    return d


def builds(d):
    p = d / "builds.txt"
    return p.read_text().splitlines() if p.exists() else []


def cli(d, *args):
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cad4ai.py"), "change", *args], cwd=d, capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout + r.stderr


def test_changes_files_and_builds_once(room):
    s = str(room / "room.py")
    code, out = cli(room, s, "lib_room.py:2", "1400, 2600", "1200, 2800", "WALL_T=350", "OPEN=false", "--env", "ROOM_KIND=B")
    assert code == 0, out
    assert (room / "lib_room.py").read_bytes() == LIB.replace("1400, 2600", "1200, 2800").encode()      # line ends and the comment stay
    assert builds(room) == ["350 False [('OKNO_JIH', 1200, 2800), ('OKNO_SEVER', 400, 600)] B []"]
    assert "Žluťoučký pokoj" in out and "room@B.cad4ai: 2 parts, new model" in out and f"script: {s}" in out

    # from the model: its script is found, and it is built as the last time (variant B, not A)
    m = str(room / "room@B.cad4ai")
    code, out = cli(room, m, "lib_room.py:3", "600", "700")
    assert code == 0 and "room@B.cad4ai: 1 parts changed (OKNO_SEVER)" in out, out
    assert builds(room)[1].endswith("('OKNO_SEVER', 400, 700)] B []") and not (room / "room@A.cad4ai").exists()

    # nothing in the model depends on it
    code, out = cli(room, m, "OPEN=true")
    assert code == 0 and "NO PART CHANGED" in out
    # what `where` prints is what this command takes
    w = where.where(m, ["okno", "sever"])
    assert w["lines"][0]["at"] == "lib_room.py:3" and f'change "{m}" lib_room.py:3 ' in "\n".join(where.text(w)), where.text(w)


@pytest.mark.parametrize("args, says", [
    (["lib_room.py:2", "1500, 2600", "1200, 2800"], "is there 0 times. The line: (\"OKNO_JIH\", 1400, 2600)"),
    (["lib_room.py:2", "1400", "1200"], "is there 2 times"),
    (["lib_room.py:3", "00", "11"], "is there 0 times"),          # a piece of a number is no number
    (["lib_room.py:2", "1400, 2600)", "1200, 2800"], "would not be Python"),
    (["lib_room.py:99", "1", "2"], "lines, not 99"),
    (["lib_room.py:2", "1400"], "needs the text"),
    (["other.py:2", "1", "2"], "not a file of this model"),
    (["WALL=3"], "of no file"),
    (["WALL_T=thick"], "is a int"),
    (["WALL_T=350", "WALL_T=360"], "changed twice"),
    (["WALL_T=300"], "there already"),
    (["WALL_T=350", "lib_room.py:2", "9", "8"], "is there 0 times"),     # the first of two fits: it is not written either
    (["what"], "neither NAME=VALUE"),
])
def test_what_does_not_fit_changes_and_builds_nothing(room, args, says):
    code, lines = change.change(str(room / "room.py"), args, ["ROOM_KIND=B"])
    assert code == 1 and says in "\n".join(lines) and "NOTHING CHANGED" in lines[0], lines
    assert not builds(room) and (room / "lib_room.py").read_bytes() == LIB.encode() and (room / "room.py").read_text(encoding="utf-8") == SRC


def test_a_script_that_asks_is_not_built_by_guess(room, monkeypatch):
    s = str(room / "room.py")
    code, lines = change.change(s, ["WALL_T=350"])
    assert code == 1 and "ROOM_KIND" in lines[0] and not builds(room)
    monkeypatch.setenv("ROOM_KIND", "C")       # set for this command: that is the answer
    assert change.change(s, ["WALL_T=350"])[0] == 0 and builds(room)[-1].endswith("C []")


def test_a_write_that_did_not_happen_builds_nothing(room, monkeypatch):
    from cadtools import fsutil
    real, n = fsutil.atomic_write, []

    def second_fails(p, data):
        n.append(p)
        if len(n) == 2:
            raise PermissionError("read-only")
        real(p, data)
    monkeypatch.setattr(fsutil, "atomic_write", second_fails)
    code, lines = change.change(str(room / "room.py"), ["WALL_T=350", "lib_room.py:3", "600", "700"], ["none"])
    assert code == 1 and "NOTHING CHANGED" in lines[0] and not builds(room)
    assert (room / "room.py").read_text(encoding="utf-8") == SRC and (room / "lib_room.py").read_bytes() == LIB.encode()


def test_a_build_that_fails_says_so(room):
    code, out = cli(room, str(room / "room.py"), "lib_room.py:3", "600", "666", "--env", "none")
    assert code == 1 and "no such window" in out and "BUILD FAILED" in out and "stays in the file" in out


def test_a_range_is_said_not_enforced(room):
    code, lines = change.change(str(room / "room.py"), ["WALL_T=600"], ["none"])
    assert code == 0 and any("outside the range" in x and "200 .. 500" in x for x in lines)


def test_the_hook_finds_the_script_it_built(room, tmp_path):
    """The model lies outside the session's folder and the command names no .py: its checks would not start."""
    import cc_hook
    s = str(room / "room.py")
    ev = {"tool_input": {"command": 'python "C:/x/cad4ai.py" change "D:/m/room@B.cad4ai" WALL_T=350'}, "tool_response": {"stdout": f"script: {s}\nroom.py:8: a -> b\nTraceback (most recent call last):"}}
    assert cc_hook._script_dirs(ev, str(tmp_path)) == [str(room)] and cc_hook._failed_script(ev, str(tmp_path))[0] == s
    ev["tool_input"]["command"] = "echo change"
    assert cc_hook._script_dirs(ev, str(tmp_path)) == []


def test_secrets_are_not_noted(tmp_path):
    p = tmp_path / "s.py"
    p.write_text('import os\na = os.environ["KIND"], os.environ.get("MY_API_KEY"), os.getenv("DB_PASSWORD", ""), os.environ.get("CAD4AI_HOME")\n')
    assert timeline.asks(str(p)) == ["KIND"]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
