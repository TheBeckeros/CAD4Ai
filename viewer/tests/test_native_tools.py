"""python viewer/tests/test_native_tools.py [name ...] : CLI tools, side files and the Claude Code hook on native models (F1 tasks 5, 6).

cli_after        `cad4ai after demo.cad4ai` (folder, trailing separator, manifest) reports `[CAD4Ai] demo.cad4ai:` and collisions
summary_motion   summary works; parts.json "motion": "rotate" on KNOB -> demo.motion.json next to the folder, also via
                 the manifest path; Czech name with a space
lint_native      a script exporting .cad4ai gets no "no export" warning
new_template     `cad4ai new` script exports .cad4ai
hook_native      a command that writes m.cad4ai is reported as [CAD4Ai] m.cad4ai; an old m.step beside it is not;
                 a STEP newer than the manifest is
hook_read_denied PreToolUse Read of m.cad4ai/manifest.json is denied and points to cad4ai summary; session hint
                 says .cad4ai; a folder with only a .cad4ai counts as a CAD folder
variants         variant checks choose the newest exact model, including .stp
"""
import json
import os
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/ (the tests live in viewer/tests/)
sys.path.insert(0, HERE)
CLI = os.path.join(HERE, "cad4ai.py")


def _cli(*args, check=True):
    e = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-B", CLI] + list(args), capture_output=True, text=True, encoding="utf-8",
                       env=e, timeout=300)
    if check:
        assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout + r.stderr


def _model(folder, name, gap=5.0):
    """Two solids, BASE and KNOB, saved natively as <folder>/<name>.cad4ai."""
    import cadquery as cq
    from cadtools import native
    os.makedirs(folder, exist_ok=True)
    a = cq.Assembly(name="demo")
    a.add(cq.Workplane().box(40, 40, 10), name="BASE")
    a.add(cq.Workplane().cylinder(10, 5), name="KNOB", loc=cq.Location((0, 0, 10 + gap)))
    return native.save(a, os.path.join(folder, name + ".cad4ai"))


def test_cli_after(tmp):
    f = _model(os.path.join(tmp, "after"), "demo")
    for p in (f, f + os.sep, os.path.join(f, "manifest.json")):
        out = _cli("after", p)
        assert "[CAD4Ai] demo.cad4ai:" in out and "collisions" in out, (p, out)


def test_summary_motion(tmp):
    d = os.path.join(tmp, "sm")
    f = _model(d, "demo")
    out = _cli("summary", f)
    assert "KNOB" in out and "BASE" in out, out
    with open(os.path.join(d, "demo.parts.json"), "w", encoding="utf-8") as fh:
        json.dump({"parts": {"KNOB": {"motion": "rotate"}}}, fh)
    _cli("motion", f)
    assert os.path.isfile(os.path.join(d, "demo.motion.json")), os.listdir(d)
    d2 = os.path.join(tmp, "sm čeština")             # Czech + space, through the manifest path
    f2 = _model(d2, "kolo ž")
    with open(os.path.join(d2, "kolo ž.parts.json"), "w", encoding="utf-8") as fh:
        json.dump({"parts": {"KNOB": {"motion": "rotate"}}}, fh)
    _cli("motion", os.path.join(f2, "manifest.json"))
    assert os.path.isfile(os.path.join(d2, "kolo ž.motion.json")), os.listdir(d2)
    assert not any(n.startswith("manifest") for n in os.listdir(d2)), os.listdir(d2)
    from cadtools import core, motion
    for p in (f2, f2 + os.sep, os.path.join(f2, "manifest.json")):
        assert motion.motion_file(p) == os.path.join(d2, "kolo ž.motion.json"), p
        assert core.side_base(p) == os.path.join(d2, "kolo ž"), p


def test_lint_native(tmp):
    from cadtools import lint
    d = os.path.join(tmp, "lint")
    os.makedirs(d)
    body = 'import cadquery as cq\nL = 10\na = cq.Assembly()\na.add(cq.Workplane().box(L, 1, 1), name="A")\n'
    p = os.path.join(d, "a.py")
    with open(p, "w") as f:
        f.write(body)
    assert any("no export" in m for _, _, m in lint.lint(p)), "baseline: no export warns"
    with open(p, "w") as f:
        f.write(body + 'a.export("a.cad4ai")\n')
    bad = [m for _, _, m in lint.lint(p) if "no export" in m or "models are exported" in m]
    assert not bad, bad


def test_new_template(tmp):
    p = os.path.join(tmp, "nt", "thing.py")
    os.makedirs(os.path.dirname(p))
    _cli("new", p)
    src = open(p, encoding="utf-8").read()
    assert 'assy.export("thing.cad4ai")' in src and ".step" not in src, src


# ---------------------------------------------------------------- hook

def _hook(home, mode, ev):
    e = dict(os.environ, CAD4AI_HOME=home, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cc_hook.py"), mode], input=json.dumps(ev),
                       capture_output=True, text=True, encoding="utf-8", env=e, timeout=300)
    if not r.stdout.strip():
        return "", {}
    o = json.loads(r.stdout)["hookSpecificOutput"]
    return o.get("additionalContext") or o.get("permissionDecisionReason") or "", o


def _cmd(home, proj, tid, command, during=None):
    ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_use_id": tid, "cwd": proj,
          "tool_input": {"command": command}}
    _hook(home, "pre", ev)
    if during:
        during()
    return _hook(home, "post", dict(ev, hook_event_name="PostToolUse", tool_response={"stdout": ""}))[0]


def test_hook_native(tmp):
    home = os.path.join(tmp, "hookhome")
    proj = os.path.join(tmp, "hproj")
    os.makedirs(proj)
    stp = os.path.join(proj, "m.step")
    with open(stp, "w") as f:
        f.write("OLD")
    time.sleep(1.1)
    _cmd(home, proj, "t0", "ls")
    out = _cmd(home, proj, "t1", "python m.py", during=lambda: _model(proj, "m"))
    assert "[CAD4Ai] m.cad4ai" in out and "m.step" not in out, out
    out = _cmd(home, proj, "t2", "python m.py", during=lambda: (time.sleep(1.1), _model(proj, "m@A")))
    assert "m@A" not in out, out                      # variants are skipped as before
    import cc_hook
    cc_hook.APP_HOME = home
    since = time.time() - 3600
    names = [os.path.basename(p) for p in cc_hook._recent_models(proj, since)]
    assert names == ["m.cad4ai"], names              # an older STEP loses to the native model
    time.sleep(1.1)
    with open(stp, "w") as f:                          # a STEP written after the manifest is a fresh export
        f.write("NEW")
    names = [os.path.basename(p) for p in cc_hook._recent_models(proj, since)]
    assert names == ["m.step"], names
    os.makedirs(os.path.join(proj, "m.cad4ai", "deep", "x.step"), exist_ok=True)   # never descended into
    assert all("deep" not in p for p in cc_hook._recent_models(proj, since))
    k = cc_hook._fkey(os.path.join(proj, "m.cad4ai"))
    assert k and k.split("|")[1] == str(os.stat(os.path.join(proj, "m.cad4ai", "manifest.json")).st_mtime_ns), k


def test_hook_read_denied(tmp):
    home = os.path.join(tmp, "hookhome2")
    proj = os.path.join(tmp, "rproj")
    f = _model(proj, "m")
    for p in (os.path.join(f, "manifest.json"), os.path.join(f, "shapes", "x.brep"), f, "m.cad4ai/manifest.json"):
        txt, o = _hook(home, "pre", {"tool_name": "Read", "cwd": proj, "tool_input": {"file_path": p}})
        assert o.get("permissionDecision") == "deny" and "cad4ai" in txt and "summary" in txt, (p, txt)
    txt, o = _hook(home, "pre", {"tool_name": "Read", "cwd": proj,
                                 "tool_input": {"file_path": os.path.join(proj, "m.parts.json")}})
    assert not o, txt                                  # side files stay readable
    txt, o = _hook(home, "start", {"cwd": proj})       # a folder with a model only still counts as CAD
    assert 'export("<name>.cad4ai")' in txt, txt


def test_variants(tmp):
    import cadquery as cq
    from cadtools import native, report

    d = os.path.join(tmp, "variants")
    main = _model(d, "demo")
    var = _model(d, "demo@light")
    step = os.path.join(d, "demo@light.stp")
    native.write_step(cq.Workplane().box(2, 3, 4), step)
    mtime = os.path.getmtime(os.path.join(var, native.MANIFEST))
    os.utime(step, (mtime + 2, mtime + 2))
    rows = report.variants(main)["variants"]
    assert [(r["file"], r["parts"]) for r in rows] == [(main, 2), (step, 1)], rows
    os.utime(step, (mtime - 2, mtime - 2))
    assert report.variants(main)["variants"][1]["file"] == var


TESTS = {"cli_after": test_cli_after, "summary_motion": test_summary_motion, "lint_native": test_lint_native,
         "new_template": test_new_template, "hook_native": test_hook_native, "hook_read_denied": test_hook_read_denied,
         "variants": test_variants}

if __name__ == "__main__":
    pick = sys.argv[1:] or list(TESTS)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")
        for n in pick:
            t0 = time.time()
            TESTS[n](tmp)
            print(f"{n} ok ({time.time() - t0:.1f} s)")
    print("OK")
