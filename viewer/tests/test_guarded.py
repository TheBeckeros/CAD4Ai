"""One bad pair costs at most itself (3.43): a job that hangs, crashes its worker, raises or takes the memory leaves the others
measured, is reported as unverified, is not waited for again, and nobody calls the model free of collisions."""
import ctypes
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ.setdefault("CAD4AI_HOME", tempfile.mkdtemp())
import cadtools  # noqa: E402,F401
from cadtools import guarded  # noqa: E402


def init(*_):
    pass


def bad_init():
    os._exit(4)


def job(x):
    if x == "hang":
        time.sleep(60)
    if x == "crash":
        os._exit(3)
    if x == "raise":
        raise RuntimeError("StdFail_NotDone")
    if x == "eat":
        keep = ctypes.create_string_buffer(1200 << 20)
        ctypes.memset(keep, 1, len(keep))
        time.sleep(60)
    return {"x": x}


def _collide_job(pair):
    """collide._job of a worker, with one pair that never ends (the name is what the check pickles)."""
    from cadtools import collide
    if set(pair) == {"A", "B"}:
        time.sleep(60)
    return collide._measure(collide._W["m"][pair[0]], collide._W["m"][pair[1]])


def test_the_others_are_measured():
    t = time.time()
    got = guarded.run(job, [[1, "hang", 2], ["crash", 3], ["raise", 4], [5, 6]], 3, init, limit=1.5, reserve=0)
    assert [g.get("x") for g in got] == [1, None, 2, None, 3, None, 4, 5, 6], got
    assert got[1]["gave_up"] and "1.5 s" in got[1]["error"] and got[3]["gave_up"] and "crashed" in got[3]["error"]
    assert "StdFail_NotDone" in got[5]["error"] and not got[5].get("gave_up")      # it answered: worth another try next time
    assert time.time() - t < 40


def test_memory():
    free, total = guarded.memory()
    assert 0 < free <= total and guarded.used(os.getpid()) > 10 << 20
    if free < 6 << 30:
        return                                       # not on a PC that is short of memory already
    real = guarded.memory
    guarded.memory = lambda: (1 << 20, total) if time.time() > start + 1 else (free, total)     # "no memory left" after a while
    start = time.time()
    try:
        got = guarded.run(job, [[7, "eat", 8]], 1, init, limit=30, reserve=1 << 30)
    finally:
        guarded.memory = real
    assert got[0] == {"x": 7} and got[2] == {"x": 8} and "memory" in got[1]["error"], got


def test_no_workers():
    try:
        guarded.run(job, [[1]], 1, bad_init, limit=5, reserve=0)
    except RuntimeError:
        return
    raise AssertionError("workers that never start must not be waited for")


def test_check_goes_on():
    import cadquery as cq
    from cadtools import attach, collide, core, native, report
    p = os.path.join(tempfile.mkdtemp(), "m.cad4ai")
    a = cq.Assembly(name="m")
    for i, n in enumerate("ABCDEFGHIJKL"):
        # A is lower: the pair A | B is one of its own, the others are all the same pair for the cache
        a.add(cq.Workplane("XY").box(10, 10, 8 if n == "A" else 10), name=n, loc=cq.Location(cq.Vector(10 * i, 0, 0)))
    native.save(a, p)
    real, os.environ["CAD4AI_PAIR_SECONDS"] = collide._job, "6"
    collide._job = _collide_job
    try:
        r = collide.check(p, 0.0)
        assert r["pairs_checked"] == 11 and r["touching_n"] == 10 and not r["complete"], r
        assert [(u["a"], u["b"]) for u in r["unverified"]] == [("A", "B")] and r["unverified_parts"] == ["A", "B"]
        t = time.time()
        again = collide.check(p, 0.0)                # known: not waited for a second time, and still not called clear
        assert time.time() - t < 1 and again["unverified_n"] == 1 and again["pairs_reused"] == 10, again
        att = attach.attach(p)
        assert att["floating"] == [] and att["unclear"] == ["A"], att          # B is held by C, A maybe by B
        assert not collide.rule_verdict(r)[0] and report.variants(p)["variants"][0]["unverified"] == 1
        with open(collide._pairs_file(p), encoding="utf-8") as f:
            assert len(json.load(f)["gave_up"]) == 1
    finally:
        collide._job = real
    os.environ["CAD4AI_PAIR_SECONDS"] = "30"         # more time allowed: measured now
    try:
        r = collide.check(p, 0.0)
        assert r["complete"] and r["touching_n"] == 11 and attach.attach(p).get("unclear") is None, r
    finally:
        del os.environ["CAD4AI_PAIR_SECONDS"]
    assert core.cached and collide.rule_verdict(r) == (True, [])


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
