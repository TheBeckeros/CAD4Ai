"""The conventions that several texts restate (docs/conventions.md is the full wording) cannot drift apart: every place that
repeats a fact carries the facts of the canonical block, and the facts agree with the code. Run: python tests/test_conventions.py"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def norm(text):
    """Quotes, backticks, backslashes, string-literal joins ('+') and blanks dropped: the wording is compared, not how a text
    is spread over source lines."""
    return re.sub(r"\s+", "", re.sub(r"[\"'`+\\]", "", text))


doc = read("docs/conventions.md")
facts = json.loads(re.search(r"```json\n(.*?)\n```", doc, re.S).group(1))
LIB, EXPORT, TYPES, MOTIONS, VARIANT = (facts[k] for k in ("lib_path", "export", "part_types", "motions", "variant_pattern"))

# ---- the facts agree with the code
from cadtools import motion  # noqa: E402

assert sorted(set(motion.KINDS.values())) == sorted(MOTIONS), "motion kinds of the code vs docs/conventions.md"
win = read("viewer/appjs/14-windows.js")
tl = re.search(r"TYPES = \[([^\]]*)\]", win).group(1)
assert [t for t in re.findall(r"'([a-z]*)'", tl) if t] == TYPES, "part types of the Checks window vs docs/conventions.md"

# ---- texts that restate the library path / the export call
scaffold = read("viewer/cadtools/scaffold.py")
for rel in ("hooks/register.tsx", "viewer/cc_hook.py", "viewer/cadtools/scaffold.py", "skills/cad-tools/SKILL.md", "README.md", "docs/conventions.md"):
    assert norm(LIB) in norm(read(rel)), f"{rel}: the library path line differs from docs/conventions.md"
for rel in ("hooks/register.tsx", "viewer/cc_hook.py", "docs/conventions.md"):
    assert norm(EXPORT) in norm(read(rel)), f"{rel}: the export call differs from docs/conventions.md"
assert 'assy.export("{name}.cad4ai")' in scaffold, "the skeleton exports the native folder"
for rel in ("hooks/register.tsx", "viewer/cc_hook.py", "skills/cad-tools/SKILL.md"):
    t = norm(read(rel))
    assert norm("@<label>") in t or norm(VARIANT) in t, f"{rel}: variants <name>@<label>.cad4ai are not mentioned"
for rel in ("hooks/register.tsx", "viewer/cc_hook.py"):
    t = norm(read(rel))
    assert norm("Never read files inside a .cad4ai folder as text") in t, f"{rel}: the rule about not reading a .cad4ai folder is missing"
    assert norm("STEP or any other format only when the task asks") in t or norm("STEP only on request") in t, f"{rel}: the 'STEP only on request' rule is missing"

# ---- texts that list the part types / the motion words: all of them, in the same words
reg = read("hooks/register.tsx")
assert "|".join(TYPES) in reg, "part types listed in the session hint"
assert '"motion": "' + "|".join(MOTIONS) + '"' in reg, "motion words listed in the session hint"
anchors = {"hooks/register.tsx": '"motion": "press|', "skills/cad-motion/SKILL.md": '"motion": "press"',
           "skills/cad-tools/SKILL.md": '"BTN_": {"motion": "press"}', "README.md": "**Automatic motion**",
           "docs/conventions.md": '"motion": "press|'}
for rel, anchor in anchors.items():
    t = read(rel)
    assert anchor in t, f"{rel}: anchor {anchor!r} not found (update the test with the text)"
    seg = t[t.index(anchor):][:1300]
    for w in MOTIONS:
        assert re.search(r"\b" + w + r"\b", seg), f"{rel}: the motion word '{w}' is missing next to {anchor!r}"

print("OK")
