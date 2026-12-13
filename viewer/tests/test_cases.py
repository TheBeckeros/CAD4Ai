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
gc = next((c for c in cases._read() if "zerodivisionerror" in c.get("sig", "")), {"id": -1})
rc, t = hook("post", run_ev("s3", "python gear.py", "done, exported gear.cad4ai"))
check(f"self-enhance solved {gc['id']}" in t, f"a pass after a failure did not ask to record it: {t}")
rc, t = hook("post", run_ev("s3", "python gear.py", "done"))
check("self-enhance solved" not in t, f"the record prompt came twice: {t}")
with open(cases.STORE, "a", encoding="utf-8") as fh:
    fh.write("garbage\n")
rc, t = hook("post", run_ev("s4", "python gear.py", TB4, "PostToolUseFailure"))
check(rc == 0, "a corrupt store broke the hook")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK solution memory")
