"""The working style (docs/working-style.md) reaches Claude in a CAD folder, stays out of other projects and can be switched off.
Run: python tests/test_working_style.py"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
ROOT = os.path.dirname(HERE)
DOC = os.path.join(ROOT, "docs", "working-style.md")


def start(home, cwd):
    """The SessionStart context the hook prints for a folder ('' = silent)."""
    env = {**os.environ, "CAD4AI_HOME": home, "HOME": home, "USERPROFILE": home, "PYTHONIOENCODING": "utf-8"}
    env.pop("CAD4AI_HOOKS", None)
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cc_hook.py"), "start"], input=json.dumps({"cwd": cwd}),
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""


with open(DOC, encoding="utf-8") as f:
    text = f.read()
short = re.search(r"<!-- short: start -->\s*(.*?)\s*<!-- short: end -->", text, re.S).group(1)
rules = re.findall(r"^\d+\. .+$", short, re.M)
assert len(rules) == len(re.findall(r"^### \d+\. ", text, re.M)) == 5, "every short rule has its explanation"
assert len(short) < 1500, f"the short block is paid for in every CAD session: {len(short)} characters"

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    home, cad, other = (os.path.join(tmp, d) for d in ("home", "cad", "other"))
    for d in (os.path.join(home, "cache", "hook"), os.path.join(cad, "part.cad4ai"), other):
        os.makedirs(d)
    with open(os.path.join(home, "cache", "hook", "daily.stamp"), "w") as f:   # no background job in the test
        f.write(str(time.time()))

    ctx = start(home, cad)
    assert all(r in ctx for r in rules), "a CAD folder gets every rule"
    assert DOC in ctx, "the hint names the full path of the details"
    assert start(home, other) == "", "a project without CAD stays free of it"

    with open(os.path.join(home, "settings.json"), "w", encoding="utf-8") as f:
        json.dump({"work.style": False}, f)
    ctx = start(home, cad)
    assert "cad4ai" in ctx and "Working style" not in ctx, "switched off: the tools hint stays, the style goes"

print("OK")
