"""A parallel key (DIN 6885) fits the hub groove cut with the library 'hub' tool: no sliver of hub left beside the key.

The hub cutter began 0.5 mm below the shaft surface, but the bore arc drops below that plane at the key's flanks
(chord sag r - sqrt(r^2 - (b/2)^2) = 0.58 mm for key 8 on a 28 bore), so two slivers of the hub stayed inside the key:
a gear and a sprocket on a crankshaft (jednovalec_250, 2026-12-15) overlapped their key by 0.084 mm.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools.parts import place, cut  # noqa: E402

bad = []
for code, d in (("DIN 6885 A 8x7x18", 28.0), ("DIN 6885 A 6x6x20", 20.0), ("DIN 6885 A 12x8x40", 40.0)):
    b = float(code.split()[3].split("x")[0])
    t1 = {8: 4.0, 6: 3.5, 12: 5.0}[int(b)]
    at = (0, 0, d / 2 - t1)
    hub = cq.Workplane("YZ", origin=(-30, 0, 0)).circle(d).circle(d / 2).extrude(60)
    hub = cut(hub, code, "hub", at=at, up=(0, 0, 1), anchor="bottom")
    key = place(code, at=at, up=(0, 0, 1), anchor="bottom")
    ov = hub.val().intersect(key.val()).Volume()
    if ov > 1e-4:
        bad.append(f"{code} on d{d:g}: key overlaps the hub by {ov:.3f} mm3")
    # the groove must not cut the hub on the far side of the bore
    far = hub.val().BoundingBox().zmin
    if far > -d + 1e-3:
        bad.append(f"{code} on d{d:g}: hub cut on the far side (zmin {far:.2f})")
assert not bad, "\n".join(bad)
print("key hub groove: 3 sizes, no sliver")
