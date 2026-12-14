"""The development compass (docs/DIRECTION.md) stays alive: its `reviewed` mark is at most two minor versions behind the
plugin, it names every pillar and a frontier, and CLAUDE.md points to it. Run: python tests/test_direction.py"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
ROOT = os.path.dirname(HERE)
bad = []
page = open(os.path.join(ROOT, "docs", "DIRECTION.md"), encoding="utf-8").read()
version = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8"))["version"]
m = re.search(r"<!-- reviewed: (\d+)\.(\d+)\.\d+ -->", page)
if not m:
    bad.append("docs/DIRECTION.md has no '<!-- reviewed: X.Y.Z -->' mark")
else:
    major, minor = (int(x) for x in version.split(".")[:2])
    rmaj, rmin = int(m.group(1)), int(m.group(2))
    if (major, minor) != (rmaj, rmin) and (major != rmaj or minor - rmin > 2):
        bad.append(f"docs/DIRECTION.md was reviewed at {rmaj}.{rmin}, the plugin is {version}: update the arc, the pillars "
                   "and the frontier (section 6)")
for word in ("North star", "Pillars", "The arc", "Decisions and dead ends", "The frontier", "P1", "P6"):
    if word not in page:
        bad.append(f"docs/DIRECTION.md lacks '{word}'")
if "DIRECTION.md" not in open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8").read():
    bad.append("CLAUDE.md does not point to docs/DIRECTION.md")

# self-enhance's machine-ranked ideas are read against the compass: each names its pillar
sys.path.insert(0, HERE)
from cadtools import selfenhance  # noqa: E402
for idea, want in (({"key": "motion:slow-house", "kind": "code", "title": "motion.build slow on a house"}, "P6"),
                   ({"key": "knowhow:unused-lib", "kind": "knowhow", "title": "library functions never used"}, "P2"),
                   ({"key": "tool:views", "kind": "tool", "title": "a detail picture"}, "P1"),
                   ({"key": "knowhow:lessons-not-kept", "kind": "knowhow", "title": "Lessons were not kept"}, "P5"),
                   ({"key": "check:attach-float", "kind": "code", "title": "attach reports floating parts"}, "P3"),
                   ({"key": "x:chain", "kind": "code", "title": "energy chain joints in SolidCraft"}, "P4")):
    got = selfenhance.pillar_of(idea)
    if got != want:
        bad.append(f"pillar of {idea['key']}: {got}, expected {want}")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK the development compass is current")
