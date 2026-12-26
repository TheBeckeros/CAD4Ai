"""Guards born from the self-enhance log: things that broke once and must not break silently again.
 - every viewer file is in the pack list (or on the short list of files that are not packed)  [log 2]
 - library code prints only ASCII, and importing cadtools makes stdout tolerant                [log 8]
Run: python tests/test_guards.py"""
import ast
import glob
import os
import subprocess
import tempfile
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VIEWER = os.path.dirname(HERE)
sys.path.insert(0, VIEWER)
import project as P  # noqa: E402

# 1. pack list
NOT_PACKED = {"cc_hook.py", "checkd.py", "buildd.py"}     # run from the plugin, not part of a project's viewer copy
files = sorted(f for f in os.listdir(VIEWER) if os.path.isfile(os.path.join(VIEWER, f)) and f.endswith((".py", ".js", ".html")))
missing = [f for f in files if f not in P.VIEWER_FILES and f not in NOT_PACKED]
assert not missing, f"not in project.VIEWER_FILES (a saved project's viewer would break): {missing}"
assert os.path.isdir(os.path.join(VIEWER, "appjs")), "appjs/ is copied by project.save"
print("pack list ok")

# 2. ASCII output of library code
EXEMPT = {os.path.join("strojtab", "validate.py")}     # a maintenance CLI with Czech output, never run inside a model script
bad = []
for f in glob.glob(os.path.join(VIEWER, "cadtools", "**", "*.py"), recursive=True):
    if any(f.endswith(e) for e in EXEMPT):
        continue
    for n in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print":
            for c in ast.walk(n):
                if isinstance(c, ast.Constant) and isinstance(c.value, str) and any(ord(ch) > 127 for ch in c.value):
                    bad.append(f"{os.path.relpath(f, VIEWER)}:{n.lineno}")
                    break
assert not bad, f"non-ASCII text in print() of library code (crashes on a cp1250 console): {bad}"
env = dict(os.environ, PYTHONIOENCODING="cp1250")
r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import cadtools; print('\u00d8 5.5')" % VIEWER],
                   capture_output=True, env=env)
assert r.returncode == 0 and b"5.5" in r.stdout, r.stderr
print("ascii ok")
print("OK")

# 3. lint: a bracket drawn as boxes joined at sharp corners is reported, unless it says it is not bent  [log 9]
from cadtools import lint  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    f = os.path.join(d, "m.py")
    body = "def hanger():\n    {doc}\n    return box(0, 10, 0, 10, 0, 3).union(box(0, 3, 0, 10, 0, 40))\n"
    open(f, "w", encoding="utf-8").write(body.format(doc='"""A hanger."""'))
    assert any("boxes joined at sharp corners" in m for _, _, m in lint.lint(f)), lint.lint(f)
    open(f, "w", encoding="utf-8").write(body.format(doc='"""Machined hanger (not bent)."""'))
    assert not any("boxes joined" in m for _, _, m in lint.lint(f)), lint.lint(f)
    # a cut tool as big as the body itself goes right through it (a piston crown went); a pocket does not
    src = ('D = 50.0  # diameter [mm]\nH = 40.0  # height [mm]\nT = 10.0  # slot [mm]\n'
           'p = cq.Workplane().circle(D / 2).extrude(H)\np = p.cut(cq.Workplane("XZ").rect({}).extrude(T))\n')
    open(f, "w", encoding="utf-8").write(src.format("D, H"))
    assert any("spans the full D x H" in m for _, _, m in lint.lint(f)), lint.lint(f)
    open(f, "w", encoding="utf-8").write(src.format("T, H - 8"))
    assert not any("spans the full" in m for _, _, m in lint.lint(f)), lint.lint(f)
    # cadtools imported after the model is built: nothing of it is remembered (a house: 168 s instead of 20 s per run)
    for top, warned in (("", True), ("import cadtools\n", False)):
        open(f, "w", encoding="utf-8").write(top + "import cadquery as cq\ndef main():\n    from cadtools.expect import expect\n")
        assert any("only inside a function" in m for _, _, m in lint.lint(f)) == warned, lint.lint(f)
assert lint._odd_hole("TAPER_D0", 26) is None and lint._odd_hole("TAP_D", 26)      # a taper is no tap  [log 96]
print("lint ok")

# 4. retain: a part whose joint moves it along the axis it slides on (piston, button) is not "loose";
#    the report says how to fix each kind; attach calls a sheet of parts standing apart a catalogue
import json  # noqa: E402
from cadtools import retain, attach, motion as mo  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    step = os.path.join(d, "m.cad4ai")
    with open(mo.motion_file(step), "w", encoding="utf-8") as fh:
        json.dump({"joints": [{"name": "PISTON", "type": "prismatic", "parts": ["PISTON", "PIN"], "axis": [0, 0, 1]}]}, fh)
    res = {"ok": True, "checked": 3, "issues": [
        {"part": "PISTON", "kind": "loose", "axis": [0, 0, -1], "note": "slides"},
        {"part": "PIN", "kind": "loose", "axis": [0, 1, 0], "note": "slides"},
        {"part": "SHAFT", "kind": "loose", "axis": [0, 0, 1], "note": "slides"}]}
    out = retain._drop_designed_motion(step, res)
    assert [x["part"] for x in out["issues"]] == ["PIN", "SHAFT"] and out["moving"] == 1, out
    assert any(line.startswith("  fix loose:") for line in retain.text(out)), retain.text(out)
    cat = attach.text(step, {"floating": [f"P{i}" for i in range(20)], "parts": 21, "gaps": [], "misgroup": [],
                             "cross": {}, "motion": False})
    assert cat and "catalogue layout" in cat[0] and "P3" not in cat[0], cat
print("retain / attach ok")

# 5. stdout of a JSON command is one parsable document even when the library prints; the collision report names
#    the usual cause; python -c with mixed quotes gets a hint; prim.tube is hollow
import subprocess  # noqa: E402
cli = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cad4ai.py")
r = subprocess.run([sys.executable, cli, "std", "6204"], capture_output=True, text=True, encoding="utf-8")
assert json.loads(r.stdout)["ok"], r.stdout
import cad4ai as C  # noqa: E402
hints = C._coll_hints([{"a": "SL_CAPBA_L", "b": "SL_FRAME", "overlap_mm3": 22592.6},
                       {"a": "SL_CAPBA_R", "b": "SL_FRAME", "overlap_mm3": 22592.6}])
assert hints and "hollow" in hints[0], hints
import cc_hook  # noqa: E402
assert cc_hook._quote_trap("python -c \"print(f'{d[\"a\"]}')\"") and not cc_hook._quote_trap('python -c "print(1)"')
from cadtools import prim  # noqa: E402
t = prim.tube((0, 0, 0), (0, 0, 100), 40, 20, 2)
assert t.isValid() and abs(t.Volume() - (40 * 20 - 36 * 16) * 100) < 1, t.Volume()
print("stdout / hints / tube ok")
print("OK")
