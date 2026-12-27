"""docs/CAPABILITIES.md (the signpost) names every CLI command, skill, agent and cadtools module, and `cad4ai can` finds rows.
Run: python tests/test_capabilities.py"""
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
ROOT = os.path.dirname(HERE)
with open(os.path.join(ROOT, "docs", "CAPABILITIES.md"), encoding="utf-8") as f:
    page = f.read()
bad = []

# CLI commands: every subcommand of cad4ai appears in the page as `name` or inside a backticked list
help_txt = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cad4ai.py"), "--help"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout
cmds = re.search(r"\{([a-z0-9,\-]+)\}", help_txt).group(1).split(",")
for c in cmds:
    if not re.search(r"`[^`\n]*\b%s\b[^`\n]*`" % re.escape(c), page):
        bad.append(f"CLI command '{c}' is not in docs/CAPABILITIES.md")

for d in sorted(glob.glob(os.path.join(ROOT, "skills", "*"))):
    n = os.path.basename(d)
    if n not in page:
        bad.append(f"skill '{n}' missing")
for p in sorted(glob.glob(os.path.join(ROOT, "agents", "*.md"))):
    n = os.path.basename(p)[:-3]
    if n not in page:
        bad.append(f"agent '{n}' missing")

# cadtools modules: lib_* and the rest, except pure plumbing
PLUMBING = {"__init__", "core", "catalog", "fsutil", "install", "preview", "sandbox", "digest", "libscan", "selfmine",
            "setjson", "guarded", "_raster"}   # internals: reached through a CLI command that the page names
for p in sorted(glob.glob(os.path.join(HERE, "cadtools", "*.py"))):
    n = os.path.basename(p)[:-3]
    if n not in PLUMBING and not re.search(r"\b%s\b" % re.escape(n), page):
        bad.append(f"cadtools module '{n}' is not in docs/CAPABILITIES.md (add it, or list it as plumbing in this test)")

# the live inventory and the search
sys.path.insert(0, HERE)
from cadtools import orient  # noqa: E402

inv = orient.inventory()
full = orient.full_text(inv)
for c in inv["commands"]:
    if f"`{c['name']}`" not in full:
        bad.append(f"can --full misses command {c['name']}")
if sum(len(v) for v in inv["families"].values()) < 100 or len(inv["strojtab"]) < 40:
    bad.append("inventory lost the part families or the table functions")
b = orient.brief()
if "CAD4Ai ORIENTATION" not in b or "Live inventory" not in b or len(b) > 3200:
    bad.append(f"brief missing or too long ({len(b)} chars)")
r = orient.search(["pojistný kroužek na hřídeli"], min_hits=2)
if not any(s.startswith("st.circlip") for s in r.get("strojtab", [])):
    bad.append("Czech search 'pojistný kroužek na hřídeli' does not find st.circlip: " + json.dumps(r, ensure_ascii=False)[:300])
if orient.web_hint("weather in Prague tomorrow"):
    bad.append("web hint fires on a query that has nothing to do with CAD")
if "HGR" not in orient.web_hint("HIWIN HGR20 rail dimensions"):
    bad.append("web hint misses the HIWIN rail family")

# the hooks: SessionStart carries the brief in the plugin repo; a Czech web search (UTF-8 on stdin) gets a hint
def hook(mode, ev):
    p = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cc_hook.py"), mode], input=json.dumps(ev).encode("utf-8"),
                       capture_output=True)
    s = p.stdout.decode("utf-8", "replace").strip()
    return json.loads(s)["hookSpecificOutput"].get("additionalContext", "") if s else ""


if "CAD4Ai ORIENTATION" not in hook("start", {"cwd": ROOT, "hook_event_name": "SessionStart"}):
    bad.append("SessionStart in the plugin repo does not give the orientation")
h = hook("pre", {"cwd": ROOT, "tool_name": "WebSearch", "tool_input": {"query": "zápich pro pojistný kroužek na hřídeli"}})
if "st.circlip" not in h:
    bad.append("PreToolUse before a Czech WebSearch gives no plugin hint: " + h[:200])
if "never the versioned plugin path" not in b or "cadtools.parts" not in b:
    bad.append("the orientation lost the library or the import path")

# a session in an empty folder gets the orientation with its first CAD prompt, once; a non-CAD prompt gets nothing
import tempfile  # noqa: E402
import uuid  # noqa: E402
empty = tempfile.mkdtemp()
sid = "test-" + uuid.uuid4().hex
if hook("start", {"cwd": empty, "session_id": sid, "hook_event_name": "SessionStart"}):
    bad.append("SessionStart in an empty folder should stay silent")
if hook("prompt", {"cwd": empty, "session_id": sid, "prompt": "what is the capital of France?"}):
    bad.append("a non-CAD prompt got the orientation")
if "CAD4Ai ORIENTATION" not in hook("prompt", {"cwd": empty, "session_id": sid, "prompt": "namodeluj držák na zeď s plechu"}):
    bad.append("the first CAD prompt in an empty folder did not get the orientation")
if hook("prompt", {"cwd": empty, "session_id": sid, "prompt": "přidej šroub M6"}):
    bad.append("the orientation came twice in one session")
sid2 = "test-" + uuid.uuid4().hex
hook("start", {"cwd": ROOT, "session_id": sid2, "hook_event_name": "SessionStart"})
if hook("prompt", {"cwd": ROOT, "session_id": sid2, "prompt": "namodeluj hřídel"}):
    bad.append("a session oriented at its start got the orientation again with a prompt")

hooks_json = json.load(open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8"))
if not any("WebSearch" in (it.get("matcher") or "") for it in hooks_json["hooks"]["PreToolUse"]):
    bad.append("hooks.json PreToolUse does not match WebSearch")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK capabilities page covers %d commands, skills, agents and library modules" % len(cmds))
