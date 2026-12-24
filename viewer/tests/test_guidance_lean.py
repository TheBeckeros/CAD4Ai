"""The guidance stays a manual of the tools (2026-12-24): what every session pays for has a budget, long reference texts are files
that a SKILL.md points to, and the plugin's book-keeping stays out of design sessions. Run: python tests/test_guidance_lean.py"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
ROOT = os.path.dirname(HERE)
bad = []


def read(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


# the section of the mod is in EVERY chat, CAD or not
hint = re.search(r"const openHint = .*?\n\n", read("hooks/register.tsx"), re.S).group(0)
text = "".join(re.findall(r"^\s*`(.*)`", hint, re.M))
if not text or len(text) > 600:
    bad.append(f"the section the mod adds to every chat has {len(text)} characters (budget 600)")

# SKILL.md budgets in words; the rest belongs into a file beside it that the SKILL.md names
BUDGET = {"cad-tools": 1250, "cad-form": 1150, "cad-review": 700, "cad-self-enhance": 650}
for p in sorted(glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md"))):
    n, t = os.path.basename(os.path.dirname(p)), open(p, encoding="utf-8").read()
    if len(t.split()) > BUDGET.get(n, 1900):
        bad.append(f"skills/{n}/SKILL.md has {len(t.split())} words (budget {BUDGET.get(n, 1900)})")
    for q in glob.glob(os.path.join(os.path.dirname(p), "*.md")):
        if os.path.basename(q) != "SKILL.md" and os.path.basename(q) not in t:
            bad.append(f"skills/{n}/{os.path.basename(q)}: its SKILL.md does not point to it")

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    home, cad = os.path.join(tmp, "home"), os.path.join(tmp, "cad")
    os.makedirs(os.path.join(home, "cache", "hook"))
    os.makedirs(os.path.join(cad, "part.cad4ai"))
    with open(os.path.join(home, "cache", "hook", "daily.stamp"), "w") as f:   # no background job in the test
        f.write(str(time.time()))
    env = {**os.environ, "CAD4AI_HOME": home, "HOME": home, "USERPROFILE": home, "PYTHONIOENCODING": "utf-8"}
    env.pop("CAD4AI_HOOKS", None)

    def start(cwd):
        r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cc_hook.py"), "start"], input=json.dumps({"cwd": cwd}),
                           capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

    ctx = re.sub(r"^CAD4Ai IS NOT SET UP.*?\n\n", "", start(cad), flags=re.S)
    if len(ctx) > 3600:
        bad.append(f"a CAD session starts with {len(ctx)} characters of guidance (budget 3600)")
    if "elf-enhance" in ctx:
        bad.append("a design session is asked to keep the self-enhance log")
    if "elf-enhance" not in start(ROOT):
        bad.append("a session in the plugin's repository does not hear about self-enhance")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK")
