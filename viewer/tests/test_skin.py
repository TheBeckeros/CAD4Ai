"""The look switch: the whole CAD4Ai environment (viewer, dashboard beside SolidCraft, canvas) can wear the SolidCraft
look - its colours measured from the SolidCraft window - and back. Run: python tests/test_skin.py"""
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
bad = []
src = lambda f: open(os.path.join(HERE, f), encoding="utf-8").read()

skin = src("skin.js") if os.path.isfile(os.path.join(HERE, "skin.js")) else ""
if not skin:
    bad.append("viewer/skin.js is missing")
# the SolidCraft palette, measured from its window (2026-12-14): ribbon/panels, viewport, input, accent, active tab
for name, col in (("panel", "#262a33"), ("viewport", "#2d333f"), ("input", "#20242d"), ("accent", "#3689ef"),
                  ("active tab text", "#b0d5fe"), ("text", "#e8ecf4"), ("dim text", "#9fa3ae"), ("divider", "#3f434e")):
    if col not in skin.lower():
        bad.append(f"skin.js lacks the SolidCraft {name} colour {col}")
for page in ("viewer.html", "canvas.html"):
    html = src(page)
    head = html[:html.find("</head>")] if "</head>" in html else html[:html.find("<body")]
    if '<script src="/skin.js"></script>' not in head:
        bad.append(f"{page} does not load /skin.js in its head (the look must apply before the first paint)")
import server  # noqa: E402
if server.STATIC.get("/skin.js") != "skin.js":
    bad.append("the server does not serve /skin.js")
import assist  # noqa: E402
if assist.DEFAULTS.get("ui.skin") != "claude":
    bad.append("settings lack 'ui.skin' (default 'claude'), so the choice is not shared by every page and browser")
core = src(os.path.join("appjs", "01-core.js"))
if not re.search(r"CAD4AI_SKIN", core):
    bad.append("the 3D view (appjs/01-core.js) does not take its background, grid and selection colours from the skin")
if "solidcraft" not in skin or "setSkin" not in skin:
    bad.append("skin.js has no setSkin('solidcraft' | 'claude') switch")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK the SolidCraft look switch")
