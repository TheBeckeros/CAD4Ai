"""A nut pocket cut with parts.cut(code, "pocket" | "pocket_open") sits exactly around the nut place() puts there, in any
orientation: hand-made pockets (Workplane.polygon(6)) were 30 deg off from library nuts (self-enhance #47).
Run: python tests/test_nut_pocket.py"""
import os
import sys
import tempfile

os.environ.setdefault("CAD4AI_HOME", tempfile.mkdtemp(prefix="cad4ai-pocket-"))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
import cadquery as cq  # noqa: E402
from cadtools.parts import cut, place  # noqa: E402

bad = []
for code, at, up in (("ISO 4032 M5", (10, 5, 2), (0, 0, 1)), ("ISO 4035 M8", (0, 0, 10), (1, 0, 0)),
                     ("DIN 985 M6", (3, -4, 6), (0, -1, 0))):
    plate = cq.Workplane().box(60, 60, 40).translate((0, 0, 10))
    nut = place(code, at=at, up=up)
    for kind in ("pocket", "pocket_open"):
        body = cut(plate, code, kind, at=at, up=up)
        clash = body.intersect(nut).val().Volume() if body.intersect(nut).vals() else 0.0
        if clash > 1e-3:
            bad.append(f"{code} {kind} up={up}: the nut overlaps the pocket by {clash:.3f} mm3")
        removed = plate.val().Volume() - body.val().Volume()
        if removed < nut.val().Volume():
            bad.append(f"{code} {kind}: the pocket ({removed:.1f}) is smaller than the nut ({nut.val().Volume():.1f})")
    closed = plate.val().Volume() - cut(plate, code, "pocket", at=at, up=up).val().Volume()
    from cadtools import std  # noqa: E402
    d = std.dims(code)
    hex_prism = 0.8660254 * d["s"] ** 2 * d["m"]   # the nut's solid envelope (the nut itself has a hole and chamfers)
    if not hex_prism < closed < hex_prism * 1.35:
        bad.append(f"{code}: a closed pocket removes {closed:.0f} mm3; the nut's hex prism is {hex_prism:.0f}")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK nut pockets fit the library nuts")
