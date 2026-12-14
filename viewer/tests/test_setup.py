"""The plugin sets itself up on a new PC from its own folder: setup/ holds the bootstrap, the backup and the Python
requirements (ASCII scripts: Windows PowerShell 5.1 reads them as ANSI), and `cad4ai setup` checks every piece and
names the fix. Run: python tests/test_setup.py"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
ROOT = os.path.dirname(HERE)
bad = []
for f in ("setup.ps1", "backup.ps1", "requirements.txt"):
    p = os.path.join(ROOT, "setup", f)
    if not os.path.isfile(p):
        bad.append(f"setup/{f} is missing")
        continue
    raw = open(p, "rb").read()
    if f.endswith(".ps1") and any(b > 127 for b in raw):
        bad.append(f"setup/{f} has non-ASCII bytes (PowerShell 5.1 would garble them)")
    # the scripts must parse in Windows PowerShell 5.1 ("$name:" inside a string is a drive reference, a parse error)
    if f.endswith(".ps1") and os.name == "nt":
        ps = ("$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile('%s',[ref]$null,[ref]$e); "
              "$e | ForEach-Object { $_.Message + ' line ' + $_.Extent.StartLineNumber }" % p)
        err = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
        if err:
            bad.append(f"setup/{f} does not parse in PowerShell: {err[:300]}")
req = open(os.path.join(ROOT, "setup", "requirements.txt"), encoding="utf-8").read()
if "cadquery" not in req:
    bad.append("setup/requirements.txt lacks cadquery")

out = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cad4ai.py"), "setup"], capture_output=True, text=True,
                     encoding="utf-8", errors="replace").stdout
try:
    r = json.loads(out)
except ValueError:
    r = {}
    bad.append("cad4ai setup printed no JSON: " + out[-300:])
items = {i["what"]: i for i in r.get("items", [])}
for what in ("python", "packages", "app folder", "claude plugin", "private data"):
    if what not in items:
        bad.append(f"cad4ai setup does not check '{what}': {sorted(items)}")
for i in r.get("items", []):
    if not i.get("ok") and not i.get("fix"):
        bad.append(f"'{i['what']}' is not ok and names no fix")
if items.get("packages", {}).get("ok") is not True:
    bad.append(f"the packages of this PC were not found: {items.get('packages')}")

# a PC without the helpers' copy: SessionStart says first that CAD4Ai is not set up and how to set it up
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    code = ("import sys; sys.path.insert(0, r'%s'); import cc_hook; print(repr(cc_hook._setup_hint()))" % HERE)
    hint = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env={**os.environ, "CAD4AI_HOME": tmp}).stdout
    if "NOT SET UP" not in hint or "setup.ps1" not in hint:
        bad.append("SessionStart does not say that a new PC needs setup: " + hint[-300:])
code = "import sys; sys.path.insert(0, r'%s'); import cc_hook; print(repr(cc_hook._setup_hint()))" % HERE
if subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True).stdout.strip() != "''":
    bad.append("SessionStart asks for setup on a PC that is set up")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK the plugin sets itself up")
