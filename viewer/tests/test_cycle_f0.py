"""python viewer/tests/test_cycle_f0.py [name ...] : faster edit cycle (PLAN.md phase F0).

b1  collision pair cache is reused across clearance limits
b5  cache versions follow the tool's own code, not every file of cadtools
b2  apply_colors works once per shape, not once per assembly node
b10 @cached_part rebuilds when a file the part read (imported STEP) changed
hook  B4 only STEPs written by the command are checked; B3 a slow check finishes in the background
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


def _boxes(tmp, name="m", gap=0.3):
    """A, B touching (x), C `gap` mm from A and B (y)."""
    import cadquery as cq
    a = cq.Assembly(name=name)
    a.add(cq.Workplane().box(10, 10, 10), name="A", loc=cq.Location((0, 0, 0)))
    a.add(cq.Workplane().box(10, 10, 10), name="B", loc=cq.Location((10, 0, 0)))
    a.add(cq.Workplane().box(10, 10, 10), name="C", loc=cq.Location((0, 10 + gap, 0)))
    p = os.path.join(tmp, name + ".step")
    a.export(p)
    return p


def _new_version(p):
    """Same geometry, new file version (the edit cycle re-exports an unchanged model)."""
    st = os.stat(p)
    t = max(time.time_ns(), st.st_mtime_ns + 1_000_000)
    os.utime(p, ns=(t, t))


def test_b1(tmp):
    from cadtools import collide
    p = _boxes(tmp, "b1")
    r0 = collide.check(p, 0.0, parallel=False)
    assert r0["pairs_checked"] == 1 and r0["pairs_reused"] == 0, r0
    _new_version(p)
    r1 = collide.check(p, 0.5, parallel=False)          # CLI default after the hook's 0.0
    assert r1["pairs_checked"] == 3, r1
    assert r1["pairs_reused"] == 1, r1                   # A|B from the 0.0 run
    assert r1["touching_n"] == 1 and r1["clearance_n"] == 2, r1
    assert all(abs(c["dist"] - 0.3) < 1e-3 for c in r1["clearance_below_limit"]), r1
    _new_version(p)
    r2 = collide.check(p, 0.0, parallel=False)          # hook again: nothing to compute
    assert r2["pairs_reused"] == r2["pairs_checked"] == 1, r2
    assert r2["clearance_n"] == 0 and r2["touching_n"] == 1, r2
    _new_version(p)
    r3 = collide.check(p, 0.5, parallel=False)          # the 0.0 run must not have dropped the 0.5 pairs
    assert r3["pairs_reused"] == 3, r3


def test_b1_tiny_gap(tmp):
    """A gap far below the 0.001 mm the report rounds to is still a gap: not a contact at limit 0, also when the
    distance comes from the pair cache."""
    import math
    import cadquery as cq
    from cadtools import collide
    a = cq.Assembly(name="gap")
    off = (10 + 0.0004) / math.sqrt(3)               # spheres r 5 on the diagonal: boxes overlap, solids 0.0004 apart
    a.add(cq.Workplane().sphere(5), name="S1")
    a.add(cq.Workplane().sphere(5), name="S2", loc=cq.Location((off, off, off)))
    p = os.path.join(tmp, "gap.step")
    a.export(p)
    for k in range(2):                               # computed, then from the cache
        r = collide.check(p, 0.0, parallel=False)
        assert r["pairs_checked"] == 1 and r["pairs_reused"] == k, r
        assert r["clearance_n"] == 0 and r["touching_n"] == 0 and not r["collisions"], r
        _new_version(p)
    r = collide.check(p, 0.01, parallel=False)
    assert r["clearance_n"] == 1, r


def test_b11(tmp):
    """retain reuses the result of every shaft part whose own shape and neighbours did not move; a changed model is
    checked anew."""
    import shutil
    from test_lib_motion import _retain_model
    from cadtools import retain
    d = os.path.join(tmp, "b11")
    os.makedirs(d, exist_ok=True)
    p = _retain_model(d, False)
    r1 = retain.retain(p)
    assert r1["reused"] == 0 and r1["issues"], r1
    _new_version(p)
    r2 = retain.retain(p)
    assert r2["reused"] == r2["checked"] > 0, r2                   # nothing moved: nothing recomputed
    assert sorted(map(str, r2["issues"])) == sorted(map(str, r1["issues"])), (r1, r2)
    good = _retain_model(d, True)
    shutil.copy(good, p)                                          # the same model fixed: new geometry, same path
    _new_version(p)
    r3 = retain.retain(p)
    assert r3["reused"] < r3["checked"], r3
    assert not {x["kind"] for x in r3["issues"]} & {"groove", "mount", "tandem", "setscrew"}, r3


def test_b5(tmp):
    from cadtools import core
    pkg = os.path.join(tmp, "pkg_b5")
    os.makedirs(pkg, exist_ok=True)

    def put(n, src):
        with open(os.path.join(pkg, n), "w", encoding="utf-8") as f:
            f.write(src)
    put("a.py", "from . import b\n\ndef f():\n    from .d import X\n    return X\n")
    put("b.py", "B = 1\n")
    put("c.py", "C = 1\n")
    put("d.py", "X = 1\n")
    v = core.module_version("a", pkg)
    put("c.py", "C = 2\n")                               # unrelated module (a library family)
    assert core.module_version("a", pkg) == v
    put("b.py", "B = 2\n")                               # imported at the top
    v2 = core.module_version("a", pkg)
    assert v2 != v
    put("d.py", "X = 2\n")                               # imported inside a function
    assert core.module_version("a", pkg) != v2
    # the collision pair cache does not depend on library code at all
    from cadtools import collide
    assert collide.PAIRS_VERSION == core.code_version(collide._pair, collide.fingerprint, collide._pose,
                                                      collide.pair_key, core.props, core.bbox, core.r)
    # R6: a pair is keyed by shapes, orientations and the offset between them, not by where it stands
    a, b = "h1|1,0,0,5,0,1,0,0,0,0,1,0", "h2|1,0,0,25,0,1,0,3,0,0,1,0"
    moved = ("h1|1,0,0,105,0,1,0,0,0,0,1,0", "h2|1,0,0,125,0,1,0,3,0,0,1,0")
    assert collide.pair_key(a, b) == collide.pair_key(*moved) == collide.pair_key(b, a)
    assert collide.pair_key(a, b) != collide.pair_key(a, "h2|1,0,0,26,0,1,0,3,0,0,1,0")
    assert collide.pair_key("12.0|3.0", "4.0|5.0") == "§".join(sorted(("12.0|3.0", "4.0|5.0")))   # non-native: as before


def test_b2(tmp):
    import cadquery as cq
    from cadtools import famreg, screws
    from cadtools.std import part
    s = part("ISO 4032 M5")
    a = cq.Assembly(name="b2")
    for k in range(6):
        a.add(s, name=f"S{k}", loc=cq.Location((20 * k, 0, 0)))
    calls = {"tf": 0, "sig": 0}
    real_tf, real_sig = screws.thread_faces, famreg._sig

    def tf(x):
        calls["tf"] += 1
        return real_tf(x)

    def sig(x):
        calls["sig"] += 1
        return real_sig(x)
    screws.thread_faces, famreg._sig = tf, sig
    try:
        n = famreg.apply_colors(a)
    finally:
        screws.thread_faces, famreg._sig = real_tf, real_sig
    assert calls["tf"] <= 1, calls                      # one shape, six nodes (0: remembered on disk by its hash)
    per = [len(ch._subshape_colors) for ch in a.children]
    assert len(set(per)) == 1, per                       # every copy coloured the same (threads: no face colours)
    assert n == sum(per), (n, per)
    assert all(ch.color is not None for ch in a.children)
    sigs = calls["sig"]
    calls["sig"] = 0
    famreg._sig = sig
    try:
        famreg.apply_colors(cq.Assembly(name="one").add(s, name="S"))
    finally:
        famreg._sig = real_sig
    assert calls["sig"] <= sigs, (sigs, calls["sig"])    # six copies cost no more than one (now from the colour cache)


def test_b10(tmp):
    import cadquery as cq
    from cadtools import cache
    f = os.path.join(tmp, "zastavba.step")
    cq.exporters.export(cq.Workplane().box(10, 10, 10), f)

    def env():
        return cq.importers.importStep(f)
    part = cache.cached_part(env)
    assert abs(part().val().Volume() - 1000) < 1e-3
    h0 = cache.STATS["hit"]
    assert abs(part().val().Volume() - 1000) < 1e-3 and cache.STATS["hit"] == h0 + 1   # unchanged file: hit
    cq.exporters.export(cq.Workplane().box(20, 20, 20), f)                              # new revision
    m0 = cache.STATS["miss"]
    assert abs(part().val().Volume() - 8000) < 1e-3, "stale imported STEP served from the cache"
    assert cache.STATS["miss"] == m0 + 1
    with open(os.path.join(tmp, "params.json"), "w") as fh:
        json.dump({"L": 30}, fh)

    def from_json():
        with open(os.path.join(tmp, "params.json")) as fh:
            L = json.load(fh)["L"]
        return cq.Workplane().box(L, 1, 1)
    p2 = cache.cached_part(from_json)
    assert abs(p2().val().Volume() - 30) < 1e-3
    time.sleep(0.01)
    with open(os.path.join(tmp, "params.json"), "w") as fh:
        json.dump({"L": 40}, fh)
    assert abs(p2().val().Volume() - 40) < 1e-3, "stale parameter file served from the cache"


def _hook(home, mode, ev, env=None):
    e = dict(os.environ, CAD4AI_HOME=home, PYTHONIOENCODING="utf-8", **(env or {}))
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cc_hook.py"), mode], input=json.dumps(ev),
                       capture_output=True, text=True, encoding="utf-8", env=e, timeout=300)
    if not r.stdout.strip():
        return ""
    return json.loads(r.stdout)["hookSpecificOutput"].get("additionalContext", "")


def _cmd(home, proj, tid, command, during=None, env=None):
    """One shell command as Claude Code runs it: PreToolUse, the command, PostToolUse."""
    ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_use_id": tid, "cwd": proj,
          "tool_input": {"command": command}}
    _hook(home, "pre", ev, env)
    if during:
        during()
    ev = dict(ev, hook_event_name="PostToolUse", tool_response={"stdout": ""})
    return _hook(home, "post", ev, env)


def test_hook(tmp):
    home = os.path.join(tmp, "hookhome")
    proj = os.path.join(tmp, "proj")
    os.makedirs(proj, exist_ok=True)
    p = _boxes(proj, "hk")
    _cmd(home, proj, "t0", "ls")                         # the hook has run in this folder before
    time.sleep(1.1)
    _new_version(p)                                      # the viewer / the user rebuilt it between commands
    time.sleep(0.3)  # the hook allows 50 ms of clock / mtime slack before a command start; a fast CI spawns within it
    out = _cmd(home, proj, "t1", "ls")
    assert "[CAD4Ai]" not in out, "B4: a STEP the command did not write was checked:\n" + out
    out = _cmd(home, proj, "t2", "python hk.py", during=lambda: (time.sleep(1.1), _boxes(proj, "hk", 0.2)))
    assert "[CAD4Ai] hk.step" in out and "collisions" in out, out
    # B3: a check slower than the hook's wait goes on in the background and comes with a later command
    slow = {"CAD4AI_HOOK_WAIT": "0"}
    out = _cmd(home, proj, "t3", "python hk.py", during=lambda: (time.sleep(1.1), _boxes(proj, "hk", 0.4)), env=slow)
    assert "background" in out and "collisions" not in out, out
    got = ""
    for k in range(120):
        got = _cmd(home, proj, f"t4_{k}", "ls", env=slow)
        if got:
            break
        time.sleep(1)
    assert "[CAD4Ai] hk.step" in got and "collisions" in got, got
    assert "background" in got, got                      # says it is the late report of an earlier export
    assert _cmd(home, proj, "t5", "ls", env=slow) == ""  # delivered once
    # a background report of a version that was replaced meanwhile is not passed off as current
    out = _cmd(home, proj, "t6", "python hk.py", during=lambda: (time.sleep(1.1), _boxes(proj, "hk", 0.6)), env=slow)
    assert "background" in out, out
    time.sleep(1.1)
    _new_version(p)
    time.sleep(0.3)  # same 50 ms mtime slack as above: a fast CI spawned the poll command within it and it was taken for an export
    got = ""
    for k in range(120):
        got = _cmd(home, proj, f"t7_{k}", "ls", env=slow)
        if got:
            break
        time.sleep(1)
    assert "outdated" in got and "collisions" not in got, got


def _named(tmp, name, parts):
    """An assembly of 10 mm cubes: {part name: x position}."""
    import cadquery as cq
    a = cq.Assembly(name=name)
    for n, x in parts.items():
        a.add(cq.Workplane().box(10, 10, 10), name=n, loc=cq.Location((x, 0, 0)))
    os.makedirs(tmp, exist_ok=True)
    p = os.path.join(tmp, name + ".step")
    a.export(p)
    return p


def test_b7(tmp):
    """Copies of one project (benchmark output frame_d2, profiling copy elsewhere, variant @) are one model; a
    different model (other part names) using the same block makes it a library candidate."""
    from cadtools import libscan
    parts = {"FRAME_SIDE": 0, "FRAME_TOP": 20, "FRAME_CAP": 40, "FRAME_PLATE": 60}
    copies = [_named(os.path.join(tmp, "b7", "model"), "frame", parts),
              _named(os.path.join(tmp, "b7", "model"), "frame@B-light", parts),
              _named(os.path.join(tmp, "b7", "model", "bench_out"), "frame_d2", dict(list(parts.items())[:3])),
              _named(os.path.join(tmp, "b7", "prof"), "frame_prof", dict(parts, FRAME_EXTRA=80))]

    def cube():
        return [c for c in libscan._load()["candidates"].values() if c["id"].startswith("shape:1000.0|")][0]
    for s in copies:
        assert not [c for c in libscan.scan(s) if c["kind"] == "reused"]
    assert len(cube()["models"]) == 1 and cube()["status"] == "watch", cube()
    other = _named(os.path.join(tmp, "b7", "other"), "gripper", {"JAW_L": 0, "JAW_R": 20, "GRIP_BASE": 40})
    r = libscan.scan(other)
    assert any(c["kind"] == "reused" for c in r), r
    assert len(cube()["models"]) == 2, cube()


def test_b9(tmp):
    from cadtools import views
    p = _boxes(tmp, "b9")
    r1 = views.render(p, size=300)
    r2 = views.render(p, size=300, highlight=["A"])
    assert r1["image"] != r2["image"], "two different pictures under one file name"
    # both stay readable; the folder keeps the last views.KEEP pictures (test_views)
    assert os.path.isfile(r2["image"]) and os.path.isfile(r1["image"]), "a picture just handed out was deleted"
    r3 = views.render(p, size=300, highlight=["A"])
    assert r3["image"] == r2["image"]                     # same request, same file
    _new_version(p)
    assert views.render(p, size=300, highlight=["A"])["image"] != r2["image"]   # new model version, new file


def test_u2(tmp):
    from cadtools import motion
    p = _named(os.path.join(tmp, "u2"), "knob", {"BASE": 0, "KNOB": 10})
    with open(os.path.join(tmp, "u2", "knob.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": {"KNOB": {"motion": "rotate", "axis": "Z", "range": [0, 90]}}}, f)
    sp = motion.specs(p)
    assert len(sp) == 1, sp
    spec = sp[0][1]
    assert spec.get("axis") == "Z" and spec.get("range") == [0, 90], spec
    _, notes = motion.build(p)
    assert any("KNOB" in n and "inside" in n and "axis" in n for n in notes), notes


def test_u3(tmp):
    from cadtools import expect as E
    p = _named(os.path.join(tmp, "u3"), "clamps", {"SVORKA_1": 0, "SVORKA_2": 20, "SROUB_SVORKA_1": 40})
    rules = [E._Rule(["SVORKA_"]).count(2), E._Rule(["SVORKA"], match="exact").count(0),
             E._Rule([r"^S\w+_1$"], match="regex").count(2), E._Rule(["SVORKA_1"]).count(1)]
    res, _ = E.evaluate(p, rules)
    assert all(ok for ok, _, _ in res), res
    assert "SVORKA_2" in res[0][2], res[0]               # the report says which parts the name caught
    assert "match" in E.expect.__code__.co_varnames or "match" in str(E.expect.__kwdefaults__), "expect(..., match=)"


def test_u4(tmp):
    import server
    assert server.lenient_json('{"path":"C:\\Users\\x\\model.step"}') == {"path": "C:\\Users\\x\\model.step"}
    assert server.lenient_json('{"path":"C:\\\\Users\\\\x.step"}') == {"path": "C:\\Users\\x.step"}
    assert server.lenient_json('{"path":"D:\\new\\top.step"}')["path"] == "D:\\new\\top.step"   # \n, \t in a path
    assert server.lenient_json("") == {}
    # other requests keep their text: a note with a line break, a path next to it
    assert server.lenient_json('{"text":"line 1\\nline 2"}') == {"text": "line 1\nline 2"}
    got = server.lenient_json('{"path":"D:\\new\\top.step","text":"a\\tb"}')
    assert got == {"path": "D:\\new\\top.step", "text": "a\tb"}, got


def test_u5(tmp):
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
    from cadtools import digest
    box = cq.Workplane().box(10, 20, 30).val()
    pl = digest.big_planes(box.wrapped, n=6)
    top = next(x for x in pl if x["normal"] == "Z")
    assert top["n"] == [0, 0, 1] and abs(top["d"] - 15) < 1e-6 and top["dev"] == 0, top
    nurbs = BRepBuilderAPI_NurbsConvert(box.wrapped, True).Shape()           # faces from another CAD as B-splines
    pl = digest.big_planes(nurbs, n=6)
    assert len(pl) == 6, pl
    top = next(x for x in pl if x["normal"] == "Z")
    assert top["surface"] == "bspline" and abs(top["d"] - 15) < 1e-3 and top["dev"] < 1e-3, top


TESTS = {"b1": test_b1, "b1gap": test_b1_tiny_gap, "b11": test_b11, "b5": test_b5, "b2": test_b2, "b10": test_b10, "hook": test_hook, "b7": test_b7,
         "b9": test_b9, "u2": test_u2, "u3": test_u3, "u4": test_u4, "u5": test_u5}

if __name__ == "__main__":
    pick = sys.argv[1:] or list(TESTS)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")   # caches of this run only
        try:
            for n in pick:
                t0 = time.time()
                TESTS[n](tmp)
                print(f"{n} ok ({time.time() - t0:.1f} s)", flush=True)
        finally:                      # also after a failure, or the locked file hides it
            from cadtools import speed
            speed.STORE.close()   # Windows: an open database keeps the folder
    print("OK")
