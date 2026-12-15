"""Verify that each distributed entry point leads to the same engineering instructions."""
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[2]
workflow = root / "docs/engineering-workflow.md"
for rel in ("AGENTS.md", "CLAUDE.md", "README.md", "skills/cad4ai/SKILL.md",
            "skills/cad-tools/SKILL.md", "skills/cad-review/SKILL.md"):
    entry = root / rel
    target = entry.read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)]+engineering-workflow\.md)\)", target)
    assert any((entry.parent / link).resolve() == workflow for link in links), rel

page = (root / "docs/CAPABILITIES.md").read_text(encoding="utf-8")
assert "docs/engineering-workflow.md" in page.split("<!-- brief: start -->")[1].split("<!-- brief: end -->")[0]
body = workflow.read_text(encoding="utf-8")
for token in ("strojtab.light", "cadtools.parts", "custom_reason", "cosmetic threads",
              "context.md", "cad-review", "lint <script.py>", "after <model.cad4ai>"):
    assert token in body, token
versions = [json.loads((root / folder / "plugin.json").read_text(encoding="utf-8"))["version"]
            for folder in (".claude-plugin", ".codex-plugin")]
assert versions[0] == versions[1], versions
assert (root / "preview.py").is_file()
print("OK engineering workflow", versions[0])
