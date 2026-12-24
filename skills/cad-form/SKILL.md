---
name: cad-form
description: Use whenever a CAD model has to look good, not only fit - a consumer product, a housing or cover people see or hold, anything handheld, "designový", "hezký tvar", soft / organic / flowing shapes, splines, lofts, surfaces, zebra, curvature, or a product modelled from a photo or sketch. Gives tested freeform recipes for CadQuery (cadtools.form), measured surface quality (cad4ai form) and the limits of the kernel.
---

# cad-form: soft shapes that OCCT can really build

**Handles, spouts, grips, branches, figures, a mesh or a Blender cage as CAD: read `organic.md` first** (`cadtools.subd`; the recipes
below are for bodies along one axis). Judge the look with `cad4ai photo M` (a studio photograph).

The taste is yours and the user's; this file is about what the kernel can do. Booleans of boxes with fillets on top end as "a box
with fillets", because OCCT fillets are tangent only (the highlight breaks at every edge) and often fail on freeform faces. So
**put the softness into the main surfaces**: a loft of superellipse sections is soft without one fillet; fillets last and few.
A technical, faceted or minimal look is just as valid when it suits the product; then plain solids are right.

When the look is open, a few clearly different variants (`<name>@A-calm.cad4ai`, `@B-..`) with `form render` pictures tell the
user more than one finished model.

## Recipes: `from cadtools import form as F` (cadquery shapes, mm)
```python
# elongated product with round ends (mouse, remote, shaver, handle): smooth functions of the length -> capsule
half_w = F.profile([(0, 20), (38, 26), (66, 30), (100, 27)])       # half width at x (natural cubic, clamped)
top = F.profile([(0, 9), (35, 28), (66, 33), (100, 19)])           # top line
st = lambda x: F.St(x, half_w(x), top(x) * 0.7, 2.5, dz=top(x) * 0.3, b2=top(x) * 0.3 + 3, n2=3.0)  # domed top, full lower half
body = F.capsule(st, 0, 100, nose=22, tail=18, n=16).solid         # cosine-spaced stations, closed in points
body, _ = F.split(body, z=0)                                       # flat base (keep the upper half)
top_p, band_p, skirt = F.band(body, lambda x, y: lo(x), lambda x, y: hi(x))   # colour split by two surfaces z=f(x,y)
seam = F.outline_xy([[(55, -40), (51, 0), (55, 40)], [(55, 40), (-20, 40)], [(-20, 40), (-20, -40)], [(-20, -40), (55, -40)]])
keys = top_p.intersect(F.prism_xy(seam, -5, 50))                   # smooth seam: spline + lines, never a polygon
# main volume from stations: along s, half width a, half height b, exponent n (2 ellipse, 2.5-3 soft, 4+ technical)
solid = F.Loft([F.St(0, 15, 8, 2.5), F.St(45, 23, 11, 3.0, dz=0.6), F.St(85, 20.5, 10.5, 3.0),   # waist = grip
                F.St(125, 22, 11, 3.0), F.St(150, 16, 8, 2.5)], axis="x").solid                   # loft + two end caps
ends = [f for f in solid.Faces() if f.geomType() == "PLANE"]
solid, r = F.soft_fillet(solid, [e for f in ends for e in f.Edges()], 5)   # r = the radius it really took
hollow = F.shell(solid, 2.0).solid                        # .method says "offset" or the fallback used
top, bottom = F.split(hollow, z=-2)                       # parting line (or face=F.hero_surface(...))
p = F.height_at(solid, x, y)                              # seat a button / logo on the freeform top
grip = F.Loft([F.St(0, 14, 14, 2.2), F.St(.5, 17, 15, 2.6), F.St(1, 13, 13, 2.2)], spine=[(0,0,0), (40,0,15), (90,0,10)])
shell0 = F.two_view(side_pts_xz, top_pts_xy)              # side and top outline intersected
dome = F.hero_surface(lambda x, y: 20 + 4 * math.cos(x / 50) - 0.004 * y * y, (-5, 155, -30, 30))
body2 = F.cut_by_surface(block, dome, keep="below")       # one big surface as a cut
edge = F.fair_curve(pts, smooth=(0, 0.4, 0.6))            # a fair curve near hand-picked points
F.patch(edges, continuity="G1"); F.stats(shape)           # N-sided fill; freeform share, radii, faces
```
Worked examples: `examples/ovladac/ovladac.py` (remote: loft, shell, parting line, buttons on the surface), `examples/mys/mys.py`
(mouse after a photo). `F.gordon(profiles, guides)` needs `pip install ocp-gordon`.

Traps, each measured:
- Hand-typed stations with uneven steps give waves; 4 to 7 stations with smoothly changing a, b, n, dz, or profiles + capsule.
- A polygon seam gives kinks (`outline_xy`). A fillet on the cut base of a capsule fails: `soft_fillet(..., required=False)`, or
  build the radius into the sections.
- Parts are solid: a wheel in a body needs its own clearance cylinder.

## Numbers for what a picture does not show: `cad4ai form <cmd> M [--part P]`
| Command | Answers | Typical good value |
|---|---|---|
| `render` | one PNG: silhouettes with scale, iso, zebra | stripes flow; broken = gap in tangency (G0), a corner in them = tangent only (G1) |
| `continuity` | every outside edge G0 / G1 / G2, worst first | no unintended G0 |
| `metrics` | freeform share, radii, silhouette numbers, L:W:H | depends on the look; > 0.5 freeform for a soft product |
| `curvature` | tightest radius, dents per face | no unintended dent; radius above the process limit |
| `fairness [--plane Z=10]` | curvature extrema, inflections of curves | 0 to 2 extrema per span |
| `draft --pull 0,0,1 --min 1` | faces under the draft angle | none on moulded parts |
| `compare --ref photo.png [--az --el --persp]` | fitted camera, silhouette and colour-region IoU, 4-panel PNG | silhouette > 0.92 |
| `silhouette --ref outline.png --view front` | IoU with a drawn outline | > 0.9 |
| `sections concept.stl --fit` | stations of a mesh as `F.St(...)` code | rms < 0.03 |

## A model after a photo
Express the main volume as smooth functions of the length, then `form compare`. Fit the camera **once on a rough model and keep it**
(`--az --el --persp`): a free camera turns the model to hide form errors. The silhouette alone is ambiguous (a taller model seen
from lower looks the same), so add the colour split or seams early and watch the colour-region IoU. Change one family of
parameters per round and stop when two rounds bring nothing.

`reference.md`: process limits (moulding, printing, milling), grip and key sizes, character words mapped to parameters. The agent
`form-critic` can judge renders without knowing your intent; its advice is a hypothesis (on the mouse its band heights halved the
colour IoU and were reverted). Keep decisions about the form in `<model>.context.md`, so that the next session continues them.
