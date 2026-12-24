"""Solution memory (cadtools/cases.py, docs/design/2026-12-13-solution-memory-design.md): failures become cases with cause,
fix and what did not help; procedures become recipes; the hooks bring both back. Run: python tests/test_cases.py"""
import json
import os
import subprocess
import sys
import tempfile

HOME = tempfile.mkdtemp(prefix="cad4ai-cases-")
os.environ["CAD4AI_HOME"] = HOME
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from cadtools import cases  # noqa: E402

bad = []


def check(cond, msg):
    if not cond:
        bad.append(msg)


TB1 = 'Traceback (most recent call last):\n  File "C:\\a\\b.py", line 12, in <module>\nValueError: bad radius 2.5 at C:\\a\\b.py line 12'
TB2 = 'Traceback (most recent call last):\n  File "D:\\x.py", line 99, in f\nValueError: bad radius 3.75 at D:\\x.py line 99'
MODEL_DIR = tempfile.mkdtemp(prefix="model-")

# --- Task 1: signatures, parsing, store, recall
check(cases.normalize("ValueError: bad radius 2.5 at C:\\a\\b.py line 12")
      == cases.normalize("ValueError: bad radius 3.75 at D:\\x.py line 99"), "paths and numbers are not normalized away")
n = cases.normalize("AttributeError: module 'cadtools.cases' has no attribute 'recipe'")
check("has no attribute" in n and "'recipe'" in n, f"text between two quoted names was swallowed: {n}")
check(cases.normalize("KeyError: 'a very long quoted message with many words inside it'") == "keyerror: <s>",
      "long quoted text is not replaced")
f1 = cases.parse(TB1, "python part.py", MODEL_DIR)["failures"]
f2 = cases.parse(TB2, "python part.py", MODEL_DIR)["failures"]
check(len(f1) == 1 and f1[0]["subject"] == "script:part.py", f"traceback not parsed: {f1}")
c1 = cases.observe(f1[0], MODEL_DIR)
c2 = cases.observe(f2[0], MODEL_DIR)
check(c1["id"] == c2["id"] and c2["seen"] == 2, f"two runs of one failure are not one case: {c1['id']} {c2}")
check(c2["scope"] == "model", "a failure outside the plugin must have scope model")
check(cases.parse("grep: no match", "grep x f", MODEL_DIR)["failures"] == [], "a non-Python failure opened a case")
runner = ("FAIL test_a.py (3 s)\nTraceback (most recent call last):\nAssertionError: x\nok   test_b.py (1 s)\n"
          "FAIL test_c.py (1 s)\nKeyError: 'k'\n2 file(s) failed")
p = cases.parse(runner, "python viewer/tests/run_all.py", ROOT)
check({x["subject"] for x in p["failures"]} == {"test:test_a.py", "test:test_c.py"}, f"runner failures: {p['failures']}")
check("test:test_b.py" in p["passes"] and "test:test_a.py" not in p["passes"], f"runner passes: {p['passes']}")
pj = cases.parse('{"ok":false,"error":"NotInTable: M7"}', 'python viewer/cad4ai.py std "M7"', MODEL_DIR)["failures"]
check(pj and pj[0]["subject"] == "cad4ai:std", f"cad4ai error not parsed: {pj}")
check(cases.parse("all good", "python part.py", MODEL_DIR)["passes"] == ["script:part.py"], "a clean script run is a pass")

r = cases.solve(c1["id"], "cause X", "fix Y", ["tried Z"])
check(r["ok"] and r["todo"] == [], f"solve of a model case: {r}")
rec = cases.recall(f1[0]["sig"])
check(rec and rec[0]["fix"] == "fix Y", f"recall after solve: {rec}")
h = cases.hint(rec[0])
check(all(s in h for s in ("cause X", "fix Y", "tried Z")), f"hint lacks cause / fix / tried: {h}")
r2 = cases.solve(c1["id"], "", "", failed=True)
check(r2["case"]["status"] == "open" and "fix Y" in r2["case"]["tried"], f"--failed did not reopen: {r2}")
cases.solve(c1["id"], "cause X", "fix Y2")

pc = cases.observe(cases.parse("Traceback\nKeyError: 'axis'", "python viewer/cad4ai.py motion m", ROOT)["failures"][0], ROOT)
check(pc["scope"] == "plugin", "a failure in the plugin must have scope plugin")
check(cases.solve(pc["id"], "c", "f")["todo"], "a plugin bug solved without a test must answer todo")
check(cases.solve(pc["id"], "c", "f", test="viewer/tests/test_x.py")["todo"] == [], "with a test there is no todo")

with open(cases.STORE, "a", encoding="utf-8") as fh:
    fh.write("{not json\n")
check(len(cases.search(["radius"])) >= 1, "a corrupt line breaks the reader")
check(cases.open_for("script:part.py", MODEL_DIR) == [], "a solved case is not open")

dc = cases.observe(cases.parse("Traceback\nImportError: cannot import name 'x'", "python t.py", MODEL_DIR)["failures"][0],
                   MODEL_DIR)
dr = cases.solve(dc["id"], dismiss=True, cause="a planned failing step of a new test")
check(dr["case"]["status"] == "dismissed" and cases.open_for("script:t.py", MODEL_DIR) == []
      and dr["todo"] == [], f"a dismissed case still nags: {dr}")

# --- Task 2: the commands
CLI = os.path.join(HERE, "cad4ai.py")


def cli(*args):
    p = subprocess.run([sys.executable, "-B", CLI, *args], capture_output=True, text=True, encoding="utf-8",
                       env=dict(os.environ, CAD4AI_HOME=HOME))
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {"raw": p.stdout[-300:] + p.stderr[-300:]}


nc = cases.observe(cases.parse("Traceback\nRuntimeError: fillet radius too big for edge", "python box.py",
                               MODEL_DIR)["failures"][0], MODEL_DIR)
out = cli("self-enhance", "solved", str(nc["id"]), "--cause", "radius over half the wall", "--fix", "radius 1.5",
          "--tried", "radius 2.9")
check(out.get("ok") and out["case"]["fix"] == "radius 1.5" and "radius 2.9" in out["case"]["tried"], f"solved CLI: {out}")
out = cli("self-enhance", "cases", "fillet")
check(any(c["id"] == nc["id"] for c in out.get("cases", [])), f"cases CLI search: {out}")
m = cases.measure("run_all", "57 ok, 0 failed", {"seconds": 400})
m = cases.measure("run_all", "56 ok, 1 failed: test_x.py", {"failed": ["test_x.py"]})
check(m["seen"] == 2 and "test_x.py" in m["symptom"], f"measure is not one record per subject: {m}")

# --- Task 3: the hook captures and recalls
HOOK = os.path.join(HERE, "cc_hook.py")


def hook(mode, ev):
    p = subprocess.run([sys.executable, "-B", HOOK, mode], input=json.dumps(ev).encode("utf-8"), capture_output=True,
                       env=dict(os.environ, CAD4AI_HOME=HOME, CAD4AI_HOOK_WAIT="0"))
    s = p.stdout.decode("utf-8", "replace").strip()
    try:
        return p.returncode, (json.loads(s)["hookSpecificOutput"].get("additionalContext", "") if s else "")
    except ValueError:
        return p.returncode, "RAW:" + s[-300:]


def run_ev(session, cmd, output, event="PostToolUse"):
    return {"session_id": session, "cwd": MODEL_DIR, "hook_event_name": event, "tool_name": "Bash",
            "tool_input": {"command": cmd}, "tool_response": {"stdout": output, "stderr": ""}}


TB3 = "Traceback (most recent call last):\nStdFail_NotDone: BRep_API: command not done"
rc, t = hook("post", run_ev("s1", "python wheel.py", TB3, "PostToolUseFailure"))
check(rc == 0 and "[CAD4Ai memory]" not in t, f"a new failure gave a memory hint: {t}")
wc = next((c for c in cases._read() if "brep_api" in c.get("sig", "")), None)
check(wc is not None, "the hook did not store the failure")
if wc:
    cases.solve(wc["id"], "fillet over a seam edge", "fillet before the cut", ["smaller radius"])
    rc, t = hook("post", run_ev("s2", "python wheel.py", TB3, "PostToolUseFailure"))
    check("[CAD4Ai memory]" in t and "fillet before the cut" in t and "smaller radius" in t, f"no recall: {t}")
    rc, t = hook("post", run_ev("s2", "python wheel.py", TB3, "PostToolUseFailure"))
    check("[CAD4Ai memory]" not in t, f"the same hint came twice in one session: {t}")
TB4 = "Traceback (most recent call last):\nZeroDivisionError: division by zero in gear pitch"
hook("post", run_ev("s3", "python gear.py", TB4, "PostToolUseFailure"))
rc, t = hook("post", run_ev("s3", "python gear.py", "done, exported gear.cad4ai"))
check("self-enhance solved" not in t, f"a design session was asked to do the plugin's book-keeping: {t}")
in_repo = lambda *a: dict(run_ev(*a), cwd=ROOT)  # noqa: E731 - the plugin's own repository
TB5 = "Traceback (most recent call last):\nIndexError: list index out of range in rack teeth"
hook("post", in_repo("s3r", "python rack.py", TB5, "PostToolUseFailure"))
rc, t = hook("post", in_repo("s3r", "python rack.py", "done"))
check("self-enhance solved" in t, f"a pass after a failure in the plugin's repository did not ask to record it: {t}")
rc, t = hook("post", in_repo("s3r", "python rack.py", "done"))
check("self-enhance solved" not in t, f"the record prompt came twice: {t}")
with open(cases.STORE, "a", encoding="utf-8") as fh:
    fh.write("garbage\n")
rc, t = hook("post", run_ev("s4", "python gear.py", TB4, "PostToolUseFailure"))
check(rc == 0, "a corrupt store broke the hook")

# --- Task 3b: recipes
def hook_raw(mode, ev):
    p = subprocess.run([sys.executable, "-B", HOOK, mode], input=json.dumps(ev).encode("utf-8"), capture_output=True,
                       env=dict(os.environ, CAD4AI_HOME=HOME))
    s = p.stdout.decode("utf-8", "replace").strip()
    return json.loads(s) if s.startswith("{") else {}


def transcript(path, n_calls=8, n_lookups=2, n_failed=3):
    rows, k = [], 0
    for i in range(n_calls + n_lookups):
        name = "mcp__solidcraft__find_commands" if i < n_lookups else "mcp__solidcraft__call_command"
        rows.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": name,
                                                                   "input": {"id": "joint.revolute"}}]}})
        err = i >= n_lookups and k < n_failed
        k += err
        rows.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}",
                                                              "is_error": err, "content": "no" if err else "ok"}]}})
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(json.dumps(r) for r in rows) + "\n")


TR = os.path.join(HOME, "t.jsonl")
transcript(TR)
stop_ev = {"session_id": "r1", "transcript_path": TR, "stop_hook_active": False, "cwd": ROOT}
o = hook_raw("stop", stop_ev)
check(o.get("decision") == "block" and "self-enhance recipe" in o.get("reason", "") and "solidcraft" in o.get("reason", ""),
      f"exploration did not ask for a recipe: {o}")
check(hook_raw("stop", stop_ev) == {}, "the recipe request came twice")
check(hook_raw("stop", dict(stop_ev, session_id="r1m", cwd=MODEL_DIR)) == {}, "a design session was held up at its end")
check(hook_raw("stop", dict(stop_ev, session_id="r2", stop_hook_active=True)) == {}, "blocked with stop_hook_active")
TR2 = os.path.join(HOME, "t2.jsonl")
transcript(TR2, n_calls=3, n_lookups=0, n_failed=0)
check(hook_raw("stop", dict(stop_ev, session_id="r3", transcript_path=TR2)) == {}, "a short tool use asked for a recipe")

rp = cases.recipe("Joints in SolidCraft", "build joints / vazby / motion links in SolidCraft", "solidcraft",
                  ["joint.revolute needs two components", "set limits after the joint"], ["select Parts mode first"])
check(rp["kind"] == "recipe" and rp["id"] > 0, f"recipe not stored: {rp}")
rc, t = hook("prompt", {"session_id": "q1", "cwd": MODEL_DIR, "prompt": "udělej vazby v SolidCraftu"})
check("Joints in SolidCraft" in t and "joint.revolute needs two components" in t, f"recipe not recalled on prompt: {t[:300]}")
rc, t = hook("prompt", {"session_id": "q1", "cwd": MODEL_DIR, "prompt": "ještě vazby v SolidCraftu pro víko"})
check("Joints in SolidCraft" not in t, "the recipe came twice in one session")
rc, t = hook("prompt", {"session_id": "q2", "cwd": MODEL_DIR, "prompt": "what is the weather tomorrow"})
check("Joints in SolidCraft" not in t, "an unrelated prompt got the recipe")
pre_ev = {"session_id": "q3", "cwd": MODEL_DIR, "tool_name": "mcp__solidcraft__call_command", "tool_input": {}}
rc, t = hook("pre", pre_ev)
check("Joints in SolidCraft" in t, f"no recipe on the first SolidCraft call: {t[:200]}")
rc, t = hook("pre", pre_ev)
check("Joints in SolidCraft" not in t, "the recipe came again on the second call")
fb = cases.recipe_feedback(rp["id"], worked=True)
check(fb["worked"] == 1, f"feedback not counted: {fb}")
out = cli("self-enhance", "recipe", "--title", "Section in the viewer", "--when", "cut a section", "--tool", "viewer",
          "--step", "open Section", "--step", "drag the plane")
check(out.get("ok") and out["recipe"]["steps"] == ["open Section", "drag the plane"], f"recipe CLI: {out}")

# --- Task 4: recall everywhere else
from cadtools import orient, selfenhance  # noqa: E402
sr = orient.search(["radius"])
check(any("fix Y2" in s or "radius" in s for s in sr.get("cases", [])), f"can does not find solved cases: {sr.get('cases')}")
check(any("Joints in SolidCraft" in s for s in orient.search(["vazby", "solidcraft"]).get("recipes", [])),
      "can does not find recipes")
pw = cases.observe(cases.parse("Traceback\nIndexError: list index out of range in joints", "python viewer/cad4ai.py joints m",
                               ROOT)["failures"][0], ROOT)
cases.solve(pw["id"], "empty joint list", "guard the empty list")
rv = selfenhance.review()
check(any(x["id"] == pw["id"] for x in rv.get("cases", {}).get("plugin_without_test", [])),
      f"review does not list a plugin fix without a test: {rv.get('cases')}")
cases.recipe_feedback(rp["id"], worked=True)
check(any(x["id"] == rp["id"] for x in cases.review_items()["recipes_to_skill"]),
      "a recipe that worked twice is not offered for the skill")

# --- Final review fixes
# I1: the failure memory and the recipe memory must not overwrite each other's session state
rc, t = hook("prompt", {"session_id": "f1", "cwd": MODEL_DIR, "prompt": "udělej vazby v SolidCraftu"})
hook("post", run_ev("f1", "python x.py", "fine"))
rc, t = hook("prompt", {"session_id": "f1", "cwd": MODEL_DIR, "prompt": "další vazby v SolidCraftu"})
check("Joints in SolidCraft" not in t, "a Bash call reset the session's recipe memory: the recipe came again")
# I2: a failed command is never a pass; the subject keeps the script's folder
hook("post", run_ev("f2", "python a/build.py", "Traceback\nOSError: disk full while writing", "PostToolUseFailure"))
rc, t = hook("post", run_ev("f2", "python a/build.py", "Error: file not found", "PostToolUseFailure"))
check("now passes" not in t, f"a failing run counted as a pass: {t}")
check(cases.parse("ok", "python a/build.py", MODEL_DIR)["passes"] == ["script:a/build.py"], "subject lost the folder")
# I3: messages too short to identify a failure stay per subject and are not near-matched
ta = cases.observe(cases.parse("Traceback\nAssertionError", "python t.py", MODEL_DIR)["failures"][0], MODEL_DIR)
tb = cases.observe(cases.parse("Traceback\nAssertionError", "python u.py", MODEL_DIR)["failures"][0], MODEL_DIR)
check(ta["id"] != tb["id"], "bare AssertionErrors of two scripts merged into one case")
ki = cases.observe(cases.parse("Traceback\nKeyError: 'id'", "python k.py", MODEL_DIR)["failures"][0], MODEL_DIR)
cases.solve(ki["id"], "missing id", "add id")
kab = cases.parse("Traceback\nKeyError: 'ab'", "python k.py", MODEL_DIR)["failures"][0]
check(not any(r["id"] == ki["id"] for r in cases.recall(kab["sig"])), "KeyError 'ab' recalled the fix of KeyError 'id'")
# I4: a lock held by a dead process must not stall the hook
from cadtools import fsutil  # noqa: E402
import time as _t  # noqa: E402
lf = fsutil.lock_file(cases.STORE)
os.makedirs(os.path.dirname(lf), exist_ok=True)
open(lf, "w").close()
t0 = _t.time()
rc, t = hook("post", run_ev("f4", "python z.py", "Traceback\nRuntimeError: stuck lock test", "PostToolUseFailure"))
check(rc == 0 and _t.time() - t0 < 6, f"a held store lock stalled the hook for {_t.time() - t0:.1f} s")
if os.path.exists(lf):   # the lock of a dead process is taken over since 3.27
    os.remove(lf)

# --- Deferred minors of the review
# m1: an error line printed after the traceback (a handled retry message) is not the failure
pm = cases.parse("Traceback (most recent call last):\n  File x\nValueError: real cause here\nRuntimeError handled, retrying",
                 "python m1.py", MODEL_DIR)["failures"]
check(pm and "real cause" in pm[0]["sig"], f"the handled line after the traceback became the case: {pm}")
# m1b: a traceback whose head was cut off (| tail -3) is still a failure; a script printing an error-like line is not
cut = ('    r = S.restart_after_code_change(8999, "data")\n        ^^^^^^^^^^^^^^^^^^^^^^^^^^^\n'
       "AttributeError: module 'server' has no attribute 'restart_after_code_change'")
pc2 = cases.parse(cut, "python -B tests/test_x.py 2>&1 | tail -3", MODEL_DIR)["failures"]
check(pc2 and "attributeerror" in pc2[0]["sig"], f"a tail-cut traceback was not seen: {pc2}")
cut2 = '  File "C:\\a\\m.py", line 3, in <module>\nKeyError: \'axis_name\''
check(cases.parse(cut2, "python m.py | tail -2", MODEL_DIR)["failures"], "a cut traceback with a File line was not seen")
check(cases.parse("checking...\nValueError: shown as an example in the help text\ndone", "python help.py",
                  MODEL_DIR)["failures"] == [], "an error-like line in normal output opened a case")

# m1c: in a pipeline the traceback names its own script: an inline `python -c` after a cad4ai command is not cad4ai
pipe = ('Traceback (most recent call last):\n  File "<string>", line 1, in <module>\n'
        "AttributeError: 'list' object has no attribute 'get'")
pf = cases.parse(pipe, 'python cad4ai.py self-enhance list | python -c "import json"', MODEL_DIR)["failures"]
check(pf and pf[0]["subject"] == "inline python", f"a pipeline failure was blamed on the first command: {pf}")
pf2 = cases.parse('Traceback (most recent call last):\n  File "C:\\p\\viewer\\cadtools\\x.py", line 3, in f\nKeyError: '
                  "'axis_name'", "python cad4ai.py motion m.cad4ai", MODEL_DIR)["failures"]
check(pf2 and pf2[0]["subject"] == "cad4ai:motion", f"a cad4ai failure inside cadtools lost its subject: {pf2}")

# m1d: a traceback cut before its exception line is not a pass, and inline python never passes
cutoff = 'Traceback (most recent call last):\n  File "<string>", line 3, in <module>\n    from x import y'
pr = cases.parse(cutoff, 'python -B -c "from x import y" | head -3', MODEL_DIR)
check(pr["passes"] == [], f"a cut traceback counted as a pass: {pr}")
check(cases.parse("all fine", 'python -B - <<EOF', MODEL_DIR)["passes"] == [], "an inline run produced a pass")

# m2: every pass of a long runner output is checked, not only the first 20
many = "\n".join(f"ok   test_{i:03d}.py (1 s)" for i in range(150))
check(len(cases.parse(many, "python viewer/tests/run_all.py", ROOT)["passes"]) == 150, "runner passes are cut")
lt = cases.observe({"sig": "test:test_140.py|assertionerror: late", "subject": "test:test_140.py", "kind": "test",
                    "symptom": "x"}, ROOT)
rc, t = hook("post", {"session_id": "m2", "cwd": ROOT, "hook_event_name": "PostToolUse", "tool_name": "Bash",
                      "tool_input": {"command": "python viewer/tests/run_all.py"}, "tool_response": {"stdout": many}})
check(f"self-enhance solved {lt['id']}" in t, "a pass after the 20th runner line was not noticed")
# m3: pruning - open model cases unseen for 90 days and dismissed ones after 30 days go
old = cases.observe({"sig": "old|ancient failure of nothing", "subject": "script:old.py", "kind": "error",
                     "symptom": "x"}, MODEL_DIR)
rows = cases._read()
for r in rows:
    if r["id"] == old["id"]:
        r["last"] = r["first"] = 1.0
cases._write(rows)
removed = cases.prune()
check(removed >= 1 and cases.get(old["id"]) is None, f"prune kept an ancient open case ({removed})")
check(cases.get(rp["id"]) is not None, "prune removed a recipe")
# m4 + m5: the Stop hook reads only new transcript lines (byte offset) and 'recorded' means --tool <family>
TR3 = os.path.join(HOME, "t3.jsonl")
transcript(TR3)
with open(TR3, "a", encoding="utf-8") as fh:
    fh.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "r", "name": "Bash",
             "input": {"command": "python cad4ai.py self-enhance recipe --title x --tool check --step y"}}]}}) + "\n")
o = hook_raw("stop", {"session_id": "m5", "transcript_path": TR3, "stop_hook_active": False, "cwd": ROOT})
check(o.get("decision") == "block", f"a recipe for another family counted as recorded for solidcraft: {o}")
counts, off, rec = cases.exploration(TR3, 0)
counts2, off2, _ = cases.exploration(TR3, off, counts)
check(off2 == off and counts2["solidcraft"]["calls"] == counts["solidcraft"]["calls"], "re-reading counted twice")
check(rec == {"check"}, f"recorded families are not taken from --tool: {rec}")
# m6: in the plugin repository a non-CAD tool family is not asked about
TR4 = os.path.join(HOME, "t4.jsonl")
transcript(TR4)
txt = open(TR4, encoding="utf-8").read().replace("mcp__solidcraft__", "mcp__computer-use__")
open(TR4, "w", encoding="utf-8").write(txt)
check(hook_raw("stop", {"session_id": "m6", "transcript_path": TR4, "stop_hook_active": False, "cwd": ROOT}) == {},
      "the plugin repo asked for a recipe of a non-CAD tool family")
# m7: solved entries are found even when many open ones match first
for i in range(12):
    cases.observe({"sig": f"open|widget failure number {i}", "subject": "script:w.py", "kind": "error",
                   "symptom": "widget"}, MODEL_DIR)
ws = cases.observe({"sig": "solved|widget failure solved", "subject": "script:w.py", "kind": "error",
                    "symptom": "widget"}, MODEL_DIR)
cases.solve(ws["id"], "widget cause", "widget fix")
check(any("widget fix" in s for s in orient.search(["widget"]).get("cases", [])), "open cases crowd out the solved one")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK solution memory")
