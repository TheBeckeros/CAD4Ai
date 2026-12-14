"""`cad4ai setup [--fix]`: is CAD4Ai set up on this PC, and what fixes the rest (setup/setup.ps1 does it all on a new PC).

Items: python (version), packages (setup/requirements.txt importable), app folder (~/.CAD4Ai and the helpers' copy in
~/.CAD4Ai/lib), claude plugin (installed in Claude Code), private data (restored from the private backup),
solidcraft panel (optional). --fix does the safe part here: pip install of what is missing, the app folder, the lib copy.
Nothing here imports CadQuery (a missing package must not break the check)."""
import importlib.util
import json
import os
import re
import subprocess
import sys

from . import core

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REQ = os.path.join(PLUGIN, "setup", "requirements.txt")
MODULE = {"cadquery-ocp": "OCP", "scikit-learn": "sklearn", "pillow": "PIL", "pymupdf": "fitz"}
SETUP = f'powershell -ExecutionPolicy Bypass -File "{os.path.join(PLUGIN, "setup", "setup.ps1")}"'


def _packages():
    names = []
    try:
        with open(REQ, encoding="utf-8") as f:
            names = [re.split(r"[=<>\[ ]", ln.strip())[0] for ln in f if ln.strip() and not ln.startswith("#")]
    except OSError:
        pass
    missing = [n for n in names if importlib.util.find_spec(MODULE.get(n.lower(), n.replace("-", "_"))) is None]
    return names, missing


def check(fix=False):
    items = []

    def item(what, ok, detail="", fix_=""):
        items.append({"what": what, "ok": bool(ok), "detail": detail, **({"fix": fix_} if not ok else {})})

    v = sys.version_info
    item("python", v >= (3, 11), f"{v.major}.{v.minor}", "install Python 3.13 (winget install Python.Python.3.13)")

    names, missing = _packages()
    if missing and fix:
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", REQ])
        names, missing = _packages()
    item("packages", not missing, f"{len(names) - len(missing)} of {len(names)} from setup/requirements.txt" +
         (f"; missing {', '.join(missing)}" if missing else ""), f'{sys.executable} -m pip install -r "{REQ}"')

    lib = os.path.join(core.APP_HOME, "lib", "cadtools")
    if fix:
        os.makedirs(core.APP_HOME, exist_ok=True)
        try:
            from . import install
            install.sync()
        except Exception:  # noqa: BLE001
            pass
    item("app folder", os.path.isdir(lib), core.APP_HOME, "python viewer/cad4ai.py setup --fix")

    inst = os.path.join(os.path.expanduser("~"), ".claude", "plugins", "installed_plugins.json")
    try:
        with open(inst, encoding="utf-8") as f:
            has = "CAD4Ai@CAD4Ai" in json.load(f).get("plugins", {})
    except (OSError, ValueError):
        has = False
    item("claude plugin", has, "CAD4Ai@CAD4Ai in Claude Code",
         f'claude plugin marketplace add "{PLUGIN}"; claude plugin install CAD4Ai@CAD4Ai --scope user')

    log = os.path.join(core.APP_HOME, "self-enhance", "log.jsonl")
    backup = os.path.join(os.path.expanduser("~"), "Documents", "CAD4Ai-zaloha")
    item("private data", os.path.isfile(log), "self-enhance log, solution memory, own families (from the private backup)",
         f"{SETUP}   (restores them when you have access to the private backup repository)")

    sc = os.path.join(os.environ.get("LOCALAPPDATA", ""), "SolidCraft")
    if os.path.isdir(sc):
        item("solidcraft panel", os.path.isdir(os.path.join(sc, "plugins", "cad4ai")), "optional",
             f"SolidCraft > Preferences > Plugins > Install plugin: {os.path.join(PLUGIN, 'solidcraft-plugin', 'cad4ai.zip')}")
    return {"ok": all(i["ok"] for i in items), "items": items, "backup_repo": os.path.isdir(os.path.join(backup, ".git")),
            "setup": SETUP}


def needed():
    """A cheap test for the SessionStart hook: is the minimum missing (CadQuery or the helpers' copy)?"""
    return importlib.util.find_spec("cadquery") is None or not os.path.isdir(os.path.join(core.APP_HOME, "lib", "cadtools"))
