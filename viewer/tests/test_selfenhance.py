"""cadtools.selfenhance: severity, theme recurrence, UI data, done / reopen; server routes. Run: python tests/test_selfenhance.py"""
import json
import os
import sys
import tempfile
import threading
import urllib.request

HOME = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = HOME
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cadtools import selfenhance as L  # noqa: E402

assert L.LOG.startswith(HOME)
a = L.add("check", "missed fault A", cause="c", proposal="p", target="check", cost=1, sev="high", theme="missed-check")
assert a["ok"] and "recurrence" not in a
b = L.add("method", "missed fault B", proposal="p2", target="lint", cost=3, theme="missed-check")
assert "2x missed-check" in b["recurrence"], b          # same theme, other cat/target: still a recurrence
c = L.add("code", "unicode crash", target="lint", cost=2)
assert L.set_fields(c["id"], sev="medium", theme="non-ascii")["sev"] == "medium"
d = L.ui_data()
e = {x["id"]: x for x in d["entries"]}
assert e[a["id"]]["recurrence"] == 2 and e[b["id"]]["sev"] == "high"          # cost 3 -> high
assert e[c["id"]]["theme"] == "non-ascii" and e[c["id"]]["status"] == "noted"
assert d["groups"][0]["theme"] == "missed-check" and d["groups"][0]["count"] == 2
assert L.done(a["id"], "built")["status"] == "done"
assert L.reopen(a["id"])["status"] == "open"
assert L.set_fields(999)["ok"] is False

# server routes
import server as S  # noqa: E402

S.STATE["data"] = tempfile.mkdtemp()
srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
got = json.loads(urllib.request.urlopen(base + "/api/self-enhance").read())
assert len(got["entries"]) == 3
req = urllib.request.Request(base + "/api/self-enhance", data=json.dumps({"id": b["id"], "status": "rejected"}).encode(),
                             headers={"Content-Type": "application/json"})
assert json.loads(urllib.request.urlopen(req).read())["status"] == "rejected"
js = urllib.request.urlopen(base + "/appjs.js").read().decode("utf-8")
assert "function renderSelfEnhanceWin" in js and "selfenhance: renderSelfEnhanceWin" in js
assert 'data-win="selfenhance"' in urllib.request.urlopen(base + "/").read().decode("utf-8")
srv.shutdown()

# lessons: kept only when written into the plugin where a session finds it (checked live against the files)
P = tempfile.mkdtemp()
L.PLUGIN = P
os.makedirs(os.path.join(P, "skills", "area"))
os.makedirs(os.path.join(P, "benchmark", "topic"))


def put(rel, text):
    with open(os.path.join(P, rel), "w", encoding="utf-8") as fh:
        fh.write(text)


put("skills/area/SKILL.md", "# area\n")
put("CLAUDE.md", "# rules\n")
r = L.learn("clamped links make piecewise motion", "sc-mechanisms", "C:/Users/u/AppData/Local/Temp/scratchpad/notes.md")
assert not r["kept"] and "write it into a file of the plugin" in r["todo"][0] and "--when" in r["todo"][-1], r
r = L.learn("clamped links make piecewise motion", "sc-mechanisms", "skills/area/topic.md",
            tool="C:/x/scratchpad/bench.py", when="a motion that is not one joint")
assert r["todo"] == ["skills/area/topic.md does not exist",
                     "the tool C:/x/scratchpad/bench.py is not in the plugin: move it to benchmark/<topic>/ or cadtools with a README"], r
put("skills/area/topic.md", "the recipe\n")
L.learn("x", "sc-mechanisms", "skills/area/topic.md", tool="benchmark/topic", when="w")
st = {x["id"]: x for x in L.lessons()}
assert any("does not point to topic.md" in t for x in st.values() for t in x["todo"]), st   # unreachable
put("skills/area/SKILL.md", "# area\nA motion that is not one joint: read topic.md first.\n")
st = L.lessons("sc-mechanisms")
assert [x["kept"] for x in st] == [False, False, True], st   # the second still has its tool in a scratch folder
os.makedirs(os.path.join(P, "docs"))
put("docs/far.md", "x")
far = L.lesson_state({"into": "docs/far.md", "when": "w"})
assert not far["kept"] and "nothing a session reads points to docs/far.md" in far["todo"][0], far
put("CLAUDE.md", "see docs/far.md\n")
assert L.lesson_state({"into": "docs/far.md", "when": "w"})["kept"]
assert [x["id"] for x in L.lessons(missing_only=True)] == [st[0]["id"], st[1]["id"]]
assert len(L.review()["lessons_not_kept"]) == 2
print("OK")
