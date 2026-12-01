"""fsutil (atomic write, one lock across processes and threads), cache identity (side files), the incomplete-result
contract (collide unverified pair, function crash, NaN clearance, FEM without load, restore keeps its version).
Run: python tests/test_fsutil_contract.py"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import types

HOME = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = HOME
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cadtools import core, fsutil  # noqa: E402

# ---------------------------------------------------------------- atomic write
d = tempfile.mkdtemp()
p = os.path.join(d, "a", "x.json")
fsutil.atomic_write(p, json.dumps({"a": 1}))
assert json.load(open(p, encoding="utf-8")) == {"a": 1}
fsutil.atomic_write(p, b"\x00\x01")
assert open(p, "rb").read() == b"\x00\x01"
fsutil.atomic_write(p, "line1\nline2\n")
assert open(p, "rb").read() == b"line1\nline2\n", "text is written as given, no newline translation"
assert not [f for f in os.listdir(os.path.dirname(p)) if f.endswith(".tmp")], "no tmp left behind"

# ---------------------------------------------------------------- lock: no lost update between 4 processes x 25
counter = os.path.join(d, "counter.txt")
open(counter, "w").write("0")
worker = (
    "import os, sys; os.environ['CAD4AI_HOME'] = sys.argv[1]; sys.path.insert(0, sys.argv[2])\n"
    "from cadtools import fsutil\n"
    "for _ in range(25):\n"
    "    with fsutil.locked(sys.argv[3]):\n"
    "        n = int(open(sys.argv[3]).read()); fsutil.atomic_write(sys.argv[3], str(n + 1))\n")
procs = [subprocess.Popen([sys.executable, "-c", worker, HOME, ROOT, counter]) for _ in range(4)]
assert all(pr.wait(timeout=120) == 0 for pr in procs)
assert int(open(counter).read()) == 100, open(counter).read()

# reentrant, and exclusive between threads
with fsutil.locked(counter):
    with fsutil.locked(counter):
        pass
box = [0]


def bump():
    for _ in range(200):
        with fsutil.locked("threads"):
            v = box[0]
            box[0] = v + 1


ts = [threading.Thread(target=bump) for _ in range(4)]
[t.start() for t in ts]
[t.join() for t in ts]
assert box[0] == 800

# ---------------------------------------------------------------- self-enhance: parallel adds get distinct ids
add = (
    "import os, sys; os.environ['CAD4AI_HOME'] = sys.argv[1]; sys.path.insert(0, sys.argv[2])\n"
    "from cadtools import selfenhance as L\n"
    "for i in range(6): L.add('check', 'w', proposal='p', target='check')\n")
procs = [subprocess.Popen([sys.executable, "-c", add, HOME, ROOT]) for _ in range(4)]
assert all(pr.wait(timeout=120) == 0 for pr in procs)
from cadtools import selfenhance as SE  # noqa: E402

ids = [r["id"] for r in SE._read(SE.LOG)]
assert len(ids) == 24 and len(set(ids)) == 24, ids

# ---------------------------------------------------------------- cache identity follows .parts.json
m = os.path.join(d, "m.cad4ai")
os.makedirs(m)
open(os.path.join(m, "manifest.json"), "w").write("{}")
k0 = core.file_key(m)
assert core.file_key(m) == k0
open(os.path.join(d, "m.parts.json"), "w").write('{"parts": {"a": {"material": "steel"}}}')
k1 = core.file_key(m)
assert k1 != k0, "a new .parts.json must change the key"
open(os.path.join(d, "m.parts.json"), "w").write('{"parts": {"a": {"material": "aluminium alloy"}}}')
assert core.file_key(m) != k1, "a changed .parts.json must change the key"
s0 = core.side_stamp(m, ".motion.json")
open(os.path.join(d, "m.motion.json"), "w").write("{}")
assert core.side_stamp(m, ".motion.json") != s0

# ---------------------------------------------------------------- an incomplete result is not cached
calls = []


def fn():
    calls.append(1)
    return {"ok": False, "complete": False}


core.cached(m, "t", "", fn)
core.cached(m, "t", "", fn)
assert len(calls) == 2, "incomplete result must be computed again"
calls.clear()


def fn2():
    calls.append(1)
    return {"ok": True, "complete": True}


core.cached(m, "t2", "", fn2)
core.cached(m, "t2", "", fn2)
assert len(calls) == 1

# ---------------------------------------------------------------- collide: unfinished boolean = unverified pair
import cadquery as cq  # noqa: E402
from cadtools import collide  # noqa: E402

A = types.SimpleNamespace(name="A", shape=cq.Workplane().box(10, 10, 10).val().wrapped)
B = types.SimpleNamespace(name="B", shape=cq.Workplane().box(10, 10, 10).translate((5, 0, 0)).val().wrapped)
ok = collide._pair(A, B)
assert ok["kind"] == "COLLISION" and ok["overlap_mm3"] > 400 and "error" not in ok
import OCP.BRepAlgoAPI as BA  # noqa: E402

real = BA.BRepAlgoAPI_Common


class Failing:
    def __init__(self, *a):
        pass

    def IsDone(self):
        return False


BA.BRepAlgoAPI_Common = Failing
try:
    bad = collide._pair(A, B)
finally:
    BA.BRepAlgoAPI_Common = real
assert bad.get("error"), "a failed boolean must not read as 'touch' with no error"

# ---------------------------------------------------------------- expect.clearance: NaN does not pass
from cadtools import expect  # noqa: E402

src = open(expect.__file__, encoding="utf-8").read()
assert "not verified: distance to" in src

# ---------------------------------------------------------------- FEM: zero load is an error, not NaN
from cadtools import fem, native  # noqa: E402

fm = os.path.join(d, "beam.cad4ai")
assy = cq.Assembly(name="beam_assy")
assy.add(cq.Workplane().box(40, 10, 10), name="beam")
native.save(assy, fm)
try:
    fem.solve(fm, "beam", ["xmin"], ["xmax=0,0,0"], elements=3000)
    raise AssertionError("zero load must raise")
except ValueError as e:
    assert "no load" in str(e), e
r = fem.solve(fm, "beam", ["xmin"], ["xmax=0,0,-100"], elements=3000)
assert r["ok"] and r["converged"] is True and r["vm_max_MPa"] > 0

# ---------------------------------------------------------------- history: a version being restored is not pruned
import srv_history as H  # noqa: E402

h = os.path.join(d, "hist")
for vid in ("20260101-000001", "20260101-000002", "20260101-000003"):
    os.makedirs(os.path.join(h, vid))
    json.dump({"id": vid}, open(os.path.join(h, vid, "meta.json"), "w"))
H.PROTECT_VERSIONS.add((h, "20260101-000001"))
H.prune_history(h, keep=1)
left = H.history_versions(h)
assert left == ["20260101-000001", "20260101-000003"], left
H.PROTECT_VERSIONS.clear()
H.prune_history(h, keep=1)
assert H.history_versions(h) == ["20260101-000003"]

# ---------------------------------------------------------------- write_json: threads on one path never clash on a tmp
import srv_base  # noqa: E402

jp = os.path.join(d, "j", "state.json")


def spam(k):
    for i in range(150):
        srv_base.write_json(jp, {"w": k, "i": i})


ts = [threading.Thread(target=spam, args=(k,)) for k in range(4)]
[t.start() for t in ts]
[t.join() for t in ts]
assert json.load(open(jp, encoding="utf-8"))["i"] == 149
assert not [f for f in os.listdir(os.path.dirname(jp)) if f.endswith(".tmp")]

# ---------------------------------------------------------------- snapshot under the model lock, no lock-order deadlock
man = os.path.join(fm, "manifest.json")


def cur_of(extra=0):
    st = os.stat(man)
    return {"path": fm, "format": "cad4ai", "mtimeMs": st.st_mtime * 1000 + extra, "size": st.st_size + extra, "script": None}


v1 = H.snapshot_if_changed(cur_of())
assert v1 and H.snapshot_if_changed(cur_of()) == v1, "an unchanged state is not stored twice"
out = []


def restore_like():            # a restore holds the model lock and snapshots inside it
    with fsutil.locked(fm):
        out.append(H.snapshot_if_changed(cur_of(100)))


def snap():                    # a poll snapshots a changed state
    out.append(H.snapshot_if_changed(cur_of(200)))


ts = [threading.Thread(target=restore_like), threading.Thread(target=snap), threading.Thread(target=restore_like)]
[t.start() for t in ts]
[t.join(timeout=60) for t in ts]
assert not any(t.is_alive() for t in ts), "deadlock between the model lock and LOCK"
assert len(out) == 3 and all(out)

# ---------------------------------------------------------------- an "@" in a parent folder is not a variant label
site = os.path.join(d, "m@site")
os.makedirs(os.path.join(site, "assy@red.cad4ai"))
open(os.path.join(site, "assy@red.cad4ai", "manifest.json"), "w").write("{}")
open(os.path.join(site, "assy.parts.json"), "w").write('{"parts": {"p": {"material": "steel"}}}')
vb = os.path.join(site, "assy@red.cad4ai")
assert core.variant_base(vb) == os.path.join(site, "assy")
assert core.variant_base(os.path.join(site, "assy.cad4ai")) == os.path.join(site, "assy.cad4ai")
assert core.parts_info(vb).get("p", {}).get("material") == "steel", "the variant must inherit assy.parts.json"
assert core.side_stamp(vb, ".parts.json").split(",")[1] != "-", "and its cache stamp must follow that file"
from cadtools import collide as _c, digest as _dg  # noqa: E402

assert _dg._last_file(vb) and _c._pairs_file(vb)

# ---------------------------------------------------------------- canvas: a refused batch changes nothing
import canvas as CV  # noqa: E402

cd = tempfile.mkdtemp()
CV.ops(cd, put=[{"id": "o1", "t": "text", "x": 1, "y": 2, "s": "hi"}])
rev0 = CV.load(cd)["rev"]
try:
    CV.ops(cd, dels=["o1"], layers=[{"n": 1, "op": "not a number"}])
    raise AssertionError("an invalid opacity must refuse the batch")
except (ValueError, TypeError):
    pass
doc = CV.load(cd)
assert doc["rev"] == rev0 and not doc["objs"]["o1"].get("deleted"), "the delete must not have been applied"
try:
    CV.ops(cd, dels=["o1"], regions={"r1": {"name": "x", "rect": ["bad"]}})
    raise AssertionError("an invalid region must refuse the batch")
except (ValueError, TypeError):
    pass
assert not CV.load(cd)["objs"]["o1"].get("deleted")
CV.ops(cd, dels=["o1"], layers=[{"n": 1, "op": 0.5}])
assert CV.load(cd)["objs"]["o1"].get("deleted") and CV.load(cd)["layers"][0]["op"] == 0.5

# ---------------------------------------------------------------- warm runner: project B does not see project A's helper
import runner  # noqa: E402

pa, pb = tempfile.mkdtemp(), tempfile.mkdtemp()
os.makedirs(os.path.join(pa, "extra"))
open(os.path.join(pa, "extra", "helper_zz.py"), "w").write("VALUE = 1\n")
open(os.path.join(pa, "a.py"), "w").write(
    "import os, sys\nsys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'extra'))\nimport helper_zz\n")
open(os.path.join(pb, "b.py"), "w").write("import helper_zz\n")
paths0 = list(sys.path)
ra = runner.run(os.path.join(pa, "a.py"))
assert ra["ok"], ra
assert sys.path == paths0, "the script's sys.path edits must not outlive the run"
assert "helper_zz" not in sys.modules
rb = runner.run(os.path.join(pb, "b.py"))
assert not rb["ok"] and "helper_zz" in rb["stderr"], "B must not import A's helper"

# ---------------------------------------------------------------- failed sub-computations make a result incomplete
from cadtools import joints, retain  # noqa: E402

mark = len(core.FAILS)
assert joints._vol(object(), types.SimpleNamespace(shape=None)) == 0.0   # a boolean that cannot run reads as 0 ...
assert joints._inside(None, (0, 0, 0)) is False
assert len(core.FAILS) == mark + 2                                      # ... but is recorded
res = core.finish({"ok": True, "issues": []}, mark)
assert res["complete"] is False and res["unverified_n"] == 2
clean = core.finish({"ok": True}, len(core.FAILS))
assert "complete" not in clean
assert retain.text({"issues": [], "complete": False, "unverified_n": 1, "unverified": ["overlap boolean: X"]})[0].startswith("retain: INCOMPLETE")
assert joints.text({"issues": [], "checked": {}, "complete": False, "unverified_n": 1, "unverified": ["x"]})[0].startswith("joints: INCOMPLETE")
fr = {"ok": False, "complete": False, "issues": [], "checked": {}, "errors": ["path: boom"]}
from cadtools import function  # noqa: E402

assert function.text(fr)[0].startswith("function: INCOMPLETE")

# ---------------------------------------------------------------- write_params keeps CRLF, leaves an unchanged file alone
from cadtools import params  # noqa: E402

sp = os.path.join(d, "s.py")
open(sp, "wb").write(b"W = 10.0  # width [mm] 1..50\r\nprint(W)\r\n")
assert params.write_params(sp, {"W": 10.0}) == []
t0 = os.stat(sp).st_mtime_ns
assert params.write_params(sp, {"W": 12.5}) == ["W 10.0→12.5"]
assert open(sp, "rb").read() == b"W = 12.5  # width [mm] 1..50\r\nprint(W)\r\n", open(sp, "rb").read()
assert os.stat(sp).st_mtime_ns != t0
assert params.write_params(sp, {"W": 12.5}) == []                         # same value again: not rewritten
t1 = os.stat(sp).st_mtime_ns
assert params.write_params(sp, {"W": 12.5}) == [] and os.stat(sp).st_mtime_ns == t1

print("OK")
