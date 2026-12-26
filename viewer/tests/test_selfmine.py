"""cadtools.selfmine + selfenhance ideas: miners on synthetic transcripts / scripts / hook log, the idea lifecycle
(new -> accepted -> log entry -> done -> effect; reject; a source that did not run marks nothing stale), server routes.
Run: python tests/test_selfmine.py"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request

HOME = tempfile.mkdtemp()
TR = tempfile.mkdtemp()
DOCS = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = HOME
os.environ["CAD4AI_TRANSCRIPTS"] = TR
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cadtools import selfenhance as L, selfmine as M  # noqa: E402

assert M.CLAUDE_PROJECTS == TR and L.INSIGHTS.startswith(HOME)


def ts(k):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.localtime(time.time() - 3600 + k))


def session(name, cwd, events):
    d = os.path.join(TR, "C--work-" + name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name + ".jsonl"), "w", encoding="utf-8") as f:
        for k, (typ, content) in enumerate(events):
            f.write(json.dumps({"type": typ, "cwd": cwd, "timestamp": ts(k), "message": {"content": content}}) + "\n")
            # the same message once more as an api-request-blob: must not be counted twice
            f.write(json.dumps({"type": "api-request-blob", "message": {"content": content}}) + "\n")


def bash(i, cmd):
    return ("assistant", [{"type": "tool_use", "id": f"t{i}", "name": "Bash", "input": {"command": cmd}}])


def err(i, text):
    return ("user", [{"type": "tool_result", "tool_use_id": f"t{i}", "is_error": True, "content": text}])


MEASURE = 'python -c "import cadquery as cq; s=cq.importers.importStep(\'a.step\'); bb = s.val().BoundingBox(); print(bb.xlen)"'
STRESS = ("python - <<'EOF'\nF = 1200.0  # N\nM = F * 250  # bending moment\nWo = 3.14 * 20**3 / 32\n"
          "sigma = M / Wo  # MPa\nprint('stress', sigma, 'MPa', 'safety factor', 235 / sigma)\nEOF")
for s in range(4):
    ev = [("user", "vymodeluj držák"), bash(1, MEASURE), bash(2, STRESS), bash(3, 'python "C:/x/viewer/cad4ai.py" summary m.cad4ai'),
          bash(4, 'python "C:/x/viewer/cad4ai.py" collide m.cad4ai'), err(4, "Traceback\nValueError: no model 12 found"),
          bash(5, 'python "C:/x/viewer/cad4ai.py" collide m.cad4ai'), err(5, "Traceback\nValueError: no model 13 found"),
          ("user", "to je špatně, díra nesedí na šroub"), ("user", "díky, pěkné")]
    ev += [bash(10 + k, "python drzak.py") for k in range(13)]
    session(f"cad{s}", f"C:\\work\\proj{s}", ev)
session("other", "C:\\music", [("user", "napiš text písně"), ("assistant", [{"type": "text", "text": "ok"}])])

# lessons: a session that probed / measured with scratch scripts and kept nothing is an idea; one that ran
# `self-enhance learn` or wrote a skill reference file is not (kept apart from TR: the counts below stay as they are)
PROBE = tempfile.mkdtemp()


def probe(name, extra):
    p = os.path.join(PROBE, name + ".jsonl")
    scratch = "C:/Users/u/AppData/Local/Temp/claude/s/1/scratchpad"
    ev = [("user", "zkus jestli jde rozpohybovat řetězy")] + [bash(k, f'python "{scratch}/try{k}.py"') for k in range(4)]
    ev += [("assistant", [{"type": "tool_use", "id": "w", "name": "Write",
                           "input": {"file_path": f"{scratch}/bench.py", "content": "print(1)"}}])] + extra
    with open(p, "w", encoding="utf-8") as fh:
        for k, (typ, content) in enumerate(ev):
            fh.write(json.dumps({"type": typ, "cwd": M.PLUGIN, "timestamp": ts(k), "message": {"content": content}}) + "\n")
    return M.session_features(p)


lost, learned, kept = probe("lost", []), probe("learned", [bash(20, 'cad4ai self-enhance learn --what x --area a')]), \
    probe("kept", [("assistant", [{"type": "tool_use", "id": "e", "name": "Write", "input": {
        "file_path": "C:/plugin/skills/cad-solidcraft/mechanisms.md", "content": "x"}}])])
assert len(lost["scratch"]) == 5 and lost["ask"].startswith("zkus") and not lost["learned"] and not lost["kept"], lost
assert learned["learned"] == 1 and kept["kept"] == 1
skill_line = probe("skill_line", [("assistant", [{"type": "tool_use", "id": "e", "name": "Edit", "input": {
    "file_path": "C:/plugin/skills/cad-solidcraft/SKILL.md", "old_string": "a", "new_string": "b"}}])])
assert not skill_line["kept"], "one line in SKILL.md is not a kept lesson"
ideas = M.mine_lessons([lost, learned, kept, skill_line])
assert len(ideas) == 1 and ideas[0]["key"] == "knowhow:lessons-not-kept" and ideas[0]["evidence"]["sessions"] == 2, ideas

# a forked session starts with a copy of the old one under the same uuids: the copy is not counted again
FORK = tempfile.mkdtemp()
os.makedirs(os.path.join(FORK, "p"))
for name, n in (("old", 6), ("fork", 9)):
    with open(os.path.join(FORK, "p", name + ".jsonl"), "w", encoding="utf-8") as fh:
        for k in range(n):
            u = f"aaaaaaaa-{k:04d}" if k < 5 else f"{'bbbbbbbb' if name == 'old' else 'cccccccc'}-{k:04d}"
            typ, content = bash(k, MEASURE) if k else ("user", "změř to")
            fh.write(json.dumps({"parentUuid": None, "type": typ, "message": {"content": content}, "uuid": u, "cwd": "C:\\w",
                                 "timestamp": ts(k)}, separators=(",", ":")) + "\n")
fs = M.sessions(30, FORK)
assert len(fs) == 2 and sum(f["tools"] for f in fs) == 5 + 4, [f["tools"] for f in fs]   # 13 with the copies
assert sum(f["users"] for f in fs) == 1 and sum(len(f["inline"]) for f in fs) == 9


# the effect of a built idea is a rate: the same habit in twice the work is not worse, half the habit is better
def work(day, n_scripts, tools=100):
    t = time.time() - day * 86400
    return {"cad": True, "dev": False, "file": f"{day}-{n_scripts}", "project": "p", "t0": t, "t1": t + 60, "tools": tools,
            "cad_cmds": {}, "inline": [{"topics": {"measure": "x"}, "sig": [], "first": "", "t": t}] * n_scripts}


cut = time.time() - 10 * 86400
before = [work(20 + k, 4) for k in range(5)]
same = M.effect("knowhow:measure", cut, before + [work(k / 2, 4) for k in range(10)])
assert same["verdict"] == "not working" and same["at_done"] == same["now"] == 40.0 and same["cases"] == [20, 40], same
less = M.effect("knowhow:measure", cut, before + [work(k / 2, 2) for k in range(12)])     # 24 cases, more than the 20 before
assert less["verdict"] == "better" and less["now"] == 20.0, less
assert M.effect("knowhow:measure", cut, before + [work(1, 0)])["verdict"] == "too early"
assert M.effect("knowhow:measure", cut, [work(k / 2, 2) for k in range(9)])["verdict"] == "not measurable"
assert M.effect("knowhow:measure", cut, before + [work(k / 2, 0) for k in range(9)])["verdict"] == "gone"
assert M.effect("knowhow:unused-cli", cut, before) is None                                 # a stock, not a rate
# a fault missing from the hook log is gone only when the log reaches back to the change
hk = {"key": "method:check:retain", "src": "hooklog", "count_at_done": 14, "done_t": cut, "trend": [[cut, 14]]}
assert L._effect(hk, False, [], cut + 3600)["verdict"] == "not measurable"
assert L._effect(hk, False, [], cut - 3600)["verdict"] == "gone"

f0 = M.session_features(os.path.join(TR, "C--work-cad0", "cad0.jsonl"))
assert f0["cad"] and not f0["dev"] and f0["cad_cmds"] == {"summary": 1, "collide": 2}, f0["cad_cmds"]
assert f0["cad_errs"] == {"collide": 2} and f0["runs"]["drzak.py"] == 13
assert len(f0["corrections"]) == 1 and "nesedí" in f0["corrections"][0]["text"]   # "díky" and the request are not
topics = [t for x in f0["inline"] for t in x["topics"]]
assert "measure" in topics and "stress" in topics, topics
assert M.session_features(os.path.join(TR, "C--work-cad0", "cad0.jsonl")) == f0          # cached

# the script corpus: two projects share helpers (library candidate); a backup inside one project does not count
for proj, fn in (("frezka", "fz_common.py"), ("lis", "lp_common.py"), ("lis", "lp_common_zaloha.py")):
    os.makedirs(os.path.join(DOCS, proj), exist_ok=True)
    with open(os.path.join(DOCS, proj, fn), "w", encoding="utf-8") as f:
        f.write("import cadquery as cq\n\n"
                "def slot_cutter(w, h):\n    a = cq.Workplane().box(w, h, 1)\n    b = a.faces('>Z')\n    c = b.hole(3)\n    return c\n\n"
                "def rounded_block(a, b, c):\n    w = cq.Workplane().box(a, b, c)\n    w = w.edges('|Z').fillet(1)\n    w = w.translate((0, 0, 1))\n    return w\n\n"
                "def prism(a, b, c):\n    w = cq.Workplane().box(a, b, c)\n    w = w.edges('|Z').fillet(1)\n    w = w.translate((0, 0, 1))\n    return w\n\n"
                "result = rounded_block(1, 2, 3)\ncq.exporters.export(result, 'x.step')\n")
os.makedirs(os.path.join(DOCS, "solo"), exist_ok=True)
with open(os.path.join(DOCS, "solo", "a.py"), "w", encoding="utf-8") as f:
    f.write("import cadquery as cq\n\ndef only_here(x):\n    a = 1\n    b = 2\n    c = 3\n    return a + b + c + x\n"
            "cq.exporters.export(cq.Workplane().box(1, 1, 1), 'a.step')\n")

# hook log: attach/access skipped after exports
os.makedirs(os.path.dirname(M.HOOKLOG), exist_ok=True)
with open(M.HOOKLOG, "w", encoding="utf-8") as f:
    for k in range(5):
        f.write(json.dumps({"t": time.time() - k * 7200, "kind": "checks", "cwd": "C:\\work\\proj0",
                            "text": "[CAD4Ai] m.cad4ai: 12 parts\n  attach / access not run after export (12 parts): run them"}) + "\n")

b = L.analyze(30, folders=[DOCS], limit=50)
keys = {i["key"]: i for i in b["new"]}
assert b["stats"]["sessions"] == 5 and b["stats"]["cad_sessions"] == 4, b["stats"]
assert "knowhow:measure" in keys and keys["knowhow:measure"]["evidence"]["count"] == 4, keys.keys()
assert "compute:stress" in keys and "bending moment" in json.dumps(keys["compute:stress"]["evidence"]["examples"], ensure_ascii=False)
assert "code:cli-errors:collide" in keys
assert "workflow:rebuild-churn" in keys and "knowhow:corrections" in keys
assert "automation:checks-skipped" in keys
lib = [i for i in b["new"] if i["key"].startswith("library:helpers:")]
# prism() is in cadtools.prim now: a copy of it is "rewritten although the library has it", not a new candidate
assert len(lib) == 1 and sorted(lib[0]["evidence"]["helpers"]) == ["rounded_block", "slot_cutter"], lib
assert "knowhow:reimpl:prism" in keys, keys.keys()
assert not any("only_here" in json.dumps(i) for i in b["new"])

# lifecycle: refine, accept -> a log entry with theme = key; done on the log closes the idea; reject is remembered
assert L.refine("knowhow:measure", proposal="skill: measure with cad4ai summary --json", effort="S")["ok"]
assert L.refine("knowhow:measure", effort="XL")["ok"] is False
a = L.decide("knowhow:measure", "accept")
assert a["status"] == "accepted" and a["log_id"]
row = [r for r in L._read(L.LOG) if r["id"] == a["log_id"]][0]
assert row["theme"] == "knowhow:measure" and row["proposal"].startswith("skill: measure") and row["status"] == "open"
assert L.done(a["log_id"], "built")["status"] == "done"
i = L._load_insights()["ideas"]["knowhow:measure"]
assert i["status"] == "done" and i["count_at_done"] == 4
assert L.decide("compute:stress", "reject", "later")["status"] == "rejected"
r2 = L.analyze(30, folders=[DOCS], transcripts=False, scripts=False)            # only the hook log ran
d = L._load_insights()["ideas"]
assert d["compute:stress"]["status"] == "rejected" and not d["compute:stress"].get("stale")   # transcripts did not run
assert d["knowhow:measure"]["status"] == "done"
L.analyze(30, folders=[DOCS])
assert L._load_insights()["ideas"]["knowhow:measure"]["effect"]["verdict"] == "too early"
rm = L.roadmap()
assert rm["steps"] and all(s["status"] in ("accepted", "new") for s in rm["steps"]) and rm["done"][0]["key"] == "knowhow:measure"
assert L.decide("nope", "accept")["ok"] is False and L.decide("knowhow:corrections", "maybe")["ok"] is False
assert any(x["key"] == "compute:stress" for x in L.ideas_list(status="rejected"))
assert L.review()["ideas"]["new"] >= 3

# CLI
import subprocess  # noqa: E402
cli = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cad4ai.py")
out = subprocess.run([sys.executable, cli, "self-enhance", "ideas", "--status", "done"], capture_output=True, text=True,
                     env=dict(os.environ))
assert json.loads(out.stdout)[0]["key"] == "knowhow:measure", out.stdout + out.stderr

# server routes
import server as S  # noqa: E402

S.STATE["data"] = tempfile.mkdtemp()
srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"


def post(body):
    req = urllib.request.Request(base + "/api/self-enhance", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req).read())


got = json.loads(urllib.request.urlopen(base + "/api/self-enhance").read())
assert got["ideas"] and got["ideas_run"]["stats"] is not None and "steps" in got["roadmap"]
assert post({"key": "automation:checks-skipped", "decision": "accept"})["status"] == "accepted"
assert post({"key": "automation:checks-skipped", "decision": "new"})["status"] == "new"
assert post({"analyze": True, "days": 30})["ok"]
js = urllib.request.urlopen(base + "/appjs.js").read().decode("utf-8")
assert "function slIdeas" in js and "function slRoadmap" in js and "data-sltab" in js
srv.shutdown()
print("OK")
