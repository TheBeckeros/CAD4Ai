"""The plugin stays lean (user rule 2026-12-13): only what the plugin needs, models in benchmark/ and examples/ without
project documents, calculations or drawings, and per model the newest version plus at most one backup folder.
Run: python tests/test_repo_hygiene.py"""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
ROOT = os.path.dirname(HERE)

ROOT_OK = {".claude-plugin", ".codex-plugin", "AGENTS.md", "preview.py", ".github", ".gitignore", ".git", ".claude", "CHANGELOG.md", "CLAUDE.md", "LICENSE",
           "README.md", "agents", "benchmark", "commands", "docs", "examples", "hooks", "setup", "skills", "solidcraft-plugin",
           "tsconfig.json", "types", "viewer"}
DOC_EXT = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ods", ".odt", ".ppt", ".pptx", ".dxf", ".dwg", ".zip", ".7z"}
DOC_DIRS = {"docs", "doc", "vypocty", "vypocet", "elektro", "notes", "poznamky", "vykresy", "drawings", "pdf", "dxf",
            "reserse", "tests_fixtures"}
GENERATED = (".cad4ai", "_sc", ".insight", "__pycache__", "bench_out", "history", ".viewer-data", ".CAD4Ai", "viewer",
             "node_modules")
BACKUP = ("zaloha", "backup", "old", "stare", "archiv")

bad = []
for n in sorted(os.listdir(ROOT)):
    if n not in ROOT_OK:
        bad.append(f"root: '{n}' does not belong to the plugin (move it out, or add it to ROOT_OK with a reason)")

for area in ("benchmark", "examples"):
    base = os.path.join(ROOT, area)
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if not d.endswith(GENERATED)]
        rel = os.path.relpath(dirpath, ROOT).replace("\\", "/")
        for d in dirs:
            if d.lower() in DOC_DIRS:
                bad.append(f"{rel}/{d}/: project documents do not belong in {area}/ (keep them in the project folder)")
        backups = [d for d in dirs if d.lower().startswith(BACKUP)]
        if len(backups) > 1:
            bad.append(f"{rel}: {len(backups)} backup folders {backups}; keep the newest version plus ONE backup")
        if os.path.basename(dirpath).lower().startswith(BACKUP):
            nested = [d for d in dirs if d.lower().startswith(BACKUP)]
            if nested:
                bad.append(f"{rel}: a backup inside a backup {nested}")
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in DOC_EXT:
                bad.append(f"{rel}/{f}: documents / drawings / archives do not belong in {area}/")
            if ext in (".png", ".jpg", ".jpeg") and not f.lower().startswith("reference"):
                bad.append(f"{rel}/{f}: only reference pictures of a model (reference*.png) belong in {area}/")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK the plugin is lean: root, benchmark/ and examples/ hold only what belongs there")
