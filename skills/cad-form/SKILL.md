---
name: cad-form
description: Use whenever a CAD model has to look good, not only fit - a consumer product, a housing or cover people see or hold, anything handheld or ergonomic, "designový", "hezký tvar", "ať to ladí oku", soft / organic / flowing / freeform shapes, splines, lofts, sweeps, surfaces, zebra, curvature, proportions, a product from a sketch or a picture. Gives the designer's method (proportions before radii), tested form recipes (cadtools.form) and the numbers that replace looking blind (cad4ai form ...).
---

# cad-form: design a form, not a box with fillets

A mechanical part is right when it fits, holds and moves (skill cad-tools). A product people see and hold is also
right when its **form** is: proportions, a calm silhouette, surfaces whose highlights flow. Claude's default -
boolean of boxes, then fillets - gives "a box with fillets" every time. The cause is method, not the kernel:
OCCT builds aircraft skins; with a code recipe and a procedure, a model's freeform share went from 2 % to 77 %
(Chen et al. 2026), prose rules alone reached 18 %. So: follow the stages, use the recipes, measure.

## The rule that changes everything
**Softness is built into the main surfaces, never added by fillets.** OCCT fillets are tangent only (G1: the
highlight breaks at every fillet edge) and fail on freeform faces. A loft of superellipse sections is soft without
one fillet. Fillets come last, few, and in a hierarchy.

## Stages (one export + numbers per stage; the user signs off the stage marked ✋)
1. **Brief -> form spec** in `<model>.context.md`, section **Form** (template below): purpose, how it is held /
   seen, 3-5 character pairs (soft-technical, friendly-aggressive, light-massive, calm-dynamic, organic-geometric)
   with the user's choice, key sizes and their ratios, the parting line, the material (moulded / printed / milled),
   yes/no checks the result must pass. Ask what you cannot infer; map the pairs with the table in `reference.md`.
2. **Proportions and silhouettes** ✋: the envelope, the side and top outline as fair curves (`F.two_view` or the
   stations of a `F.Loft`), nothing else. Export 2-3 variants (`<name>@A-calm.cad4ai`, `@B-dynamic` ...),
   `cad4ai form render` each, let the user pick. Never detail a form whose silhouette is not approved.
3. **Main volume**: one `F.Loft` (or two_view / hero surface + cut). Few stations (4-7), parameters that change
   smoothly between them (n, a, b, dz): a jump between neighbours makes a wave the zebra shows at once.
   Check: `cad4ai form metrics` (freeform_share > 0.5, no "rectangle" flag) and `cad4ai form render` (zebra).
4. **Secondary surfaces**: parting line (`F.split` by a plane or a freeform face), a sculpted top
   (`F.hero_surface` + `F.cut_by_surface`), a grip waist, a face for the display. Each is a big surface, then
   trimmed. Check: `cad4ai form continuity` (no G0 where it should be smooth), `form curvature` (no wavy faces).
5. **Shell and details**: `F.shell` (falls back to a per-face offset when OCCT's join refuses), bosses, ribs,
   buttons seated on the surface (`F.height_at`), split-line lip. Mechanical rules of cad-tools apply from here
   (holders, fasteners, access, dfm).
6. **Fillets last**: concave before convex, 2-3 radii in a hierarchy (big : medium : small about 4 : 2 : 1, a
   heuristic), `F.soft_fillet` (falls back to smaller radii and says when the form should carry the softness).
7. **Review** ✋: `cad4ai form render` + `form metrics` + `form continuity`, then the critic (below), then the user.
   Compare versions side by side; the user decides taste, numbers decide geometry.

## Model from a reference picture (photo, render, screenshot): the loop
1. Copy the picture next to the script (`reference.png`), read it, write the form spec (sizes from the product's
   datasheet if known, else proportions from the picture), list what you see: main volume, ends, waist, hump,
   colour split, seams, keys, details.
2. **Main volume as smooth functions of the length** - never hand-typed stations:
   `F.profile` for half width, top line (3-5 control points each), `F.capsule` for rounded ends,
   `superellipse2` sections (`St(..., b2=, n2=)`: domed top, fuller lower half) and a flat base by `F.split`.
3. `cad4ai form compare M --ref reference.png` (fits az / el / perspective, then shows reference | model in that
   view with part colours | silhouette diff | colour regions). **Fit the camera once on a rough model, then pass
   `--az --el --persp` and keep it**: a free camera turns the model to hide form errors.
4. Silhouette IoU is ambiguous (a taller model seen from lower looks the same): add the colour split / seams early
   (`F.band`, `F.outline_xy` + `F.prism_xy`) and use the colour-region IoU; if the fitted camera keeps sinking while
   the picture clearly shows the top, the model is too tall (or too short: too frontal an azimuth).
5. Change one family of parameters per round (proportions, then ends, then sections, then split heights), keep the
   numbers of each round in context.md (Decisions). Stop when IoU stops improving for two rounds; then
   `form render` (zebra) + `form continuity` (no G0 on seams) + the critic, then the user.
Worked example with every round documented: `examples/form_mys` (mouse after a photo).

## Recipes: `from cadtools import form as F` (all return cadquery shapes, mm)
```python
# elongated product with round ends (mouse, remote, shaver, handle): smooth functions of the length -> capsule
half_w = F.profile([(0, 20), (38, 26), (66, 30), (100, 27)])       # plan half width at x (natural cubic, clamped)
top = F.profile([(0, 9), (35, 28), (66, 33), (100, 19)])          # top line
st = lambda x: F.St(x, half_w(x), top(x) * 0.7, 2.5, dz=top(x) * 0.3, b2=top(x) * 0.3 + 3, n2=3.0)  # domed top, full lower half
body = F.capsule(st, 0, 100, nose=22, tail=18, n=16).solid         # cosine-spaced stations, closed in points
body, _ = F.split(body, z=0)                                       # flat base (keep the upper half)
top_p, band_p, skirt = F.band(body, lambda x, y: lo(x), lambda x, y: hi(x))   # colour split by two surfaces z=f(x,y)
seam = F.outline_xy([[(55, -40), (51, 0), (55, 40)], [(55, 40), (-20, 40)], [(-20, 40), (-20, -40)], [(-20, -40), (55, -40)]])
keys = top_p.intersect(F.prism_xy(seam, -5, 50))                   # smooth seam: spline + lines, never a polygon
# main volume: stations along X (s mm), half width a, half height b, exponent n (2 ellipse, 2.5-3 soft, 4+ technical)
body = F.Loft([F.St(0, 15, 8, 2.5), F.St(45, 23, 11, 3.0, dz=0.6), F.St(85, 20.5, 10.5, 3.0),   # waist = grip
               F.St(125, 22, 11, 3.0), F.St(150, 16, 8, 2.5)], axis="x")
solid = body.solid                                        # 3 faces: loft + two end caps
ends = [f for f in solid.Faces() if f.geomType() == "PLANE"]
solid, r = F.soft_fillet(solid, [e for f in ends for e in f.Edges()], 5)   # soft ends; r = radius it took
hollow = F.shell(solid, 2.0).solid                        # .method says "offset" or the fallback used
top, bottom = F.split(hollow, z=-2)                       # parting line (or face=F.hero_surface(...))
p = F.height_at(solid, x, y)                              # seat a button / logo on the freeform top
# curved product: sections follow a spine (s = 0..1 along it)
grip = F.Loft([F.St(0, 14, 14, 2.2), F.St(.5, 17, 15, 2.6), F.St(1, 13, 13, 2.2)], spine=[(0,0,0), (40,0,15), (90,0,10)])
# side + top outline intersected (car-like start); outlines are fair periodic splines through the points
shell0 = F.two_view(side_pts_xz, top_pts_xy)
# one big surface, then cut: a domed top
dome = F.hero_surface(lambda x, y: 20 + 4 * math.cos(x / 50) - 0.004 * y * y, (-5, 155, -30, 30))
body2 = F.cut_by_surface(block, dome, keep="below")
edge = F.fair_curve(pts, smooth=(0, 0.4, 0.6))            # a fair curve near hand-picked points (no wiggles)
F.patch(edges, continuity="G1")                           # N-sided fill where three surfaces meet
F.stats(shape)                                            # freeform share, radii, faces
```
Full examples: `examples/form_ovladac/ovladac.py` (remote control: loft, soft ends, shell, parting line, buttons on
the surface) and `examples/form_mys/mys.py` (mouse after a photo: capsule, superellipse2, colour band, smooth key
seam, wheel). `F.gordon(profiles, guides)` needs `pip install ocp-gordon`.

Traps learned (each cost rounds): uneven hand-typed stations -> waves (use profiles + stations / capsule); a polygon
seam -> G0 kinks (outline_xy); a profile used past its points ran away (now clamped); a fillet on the cut base of a
capsule fails (`soft_fillet(..., required=False)`, or build the radius into the sections); parts are solid, so a
wheel needs its own clearance cylinder, not a short slot.

## Numbers instead of looking blind: `cad4ai form ... M.cad4ai [--part P]`
| command | answers | good result |
|---|---|---|
| `form metrics` | freeform share, plane share, distinct radii, silhouette box_fill / straight share / corners per view, L:W:H | freeform > 0.5, 2-3 radii, box_fill < 0.93 or straight < 0.6, no flags |
| `form continuity` | every outside edge: G1 angle, G2 gap, class crease / G0 / G1 / G2, worst first | no G0 on smooth regions; G1 only where a fillet is meant |
| `form curvature` | per face: tightest radius, mixed Gaussian sign (dent or intended waist), variation | no unintended mixed faces; min radius >= the process limit |
| `form fairness [--plane Z=10]` | curves: curvature extrema, inflections, energy, log-aesthetic R² | 0-2 extrema per span, no unintended inflections; compare energy between versions |
| `form draft --pull 0,0,1 --min 1` | faces under the draft angle | none on moulded parts (except shut-offs) |
| `form render` | one PNG: 3 silhouettes with scale, iso, iso zebra, top zebra | Read the PNG: stripes flow, silhouettes match the spec |
| `form silhouette --ref outline.png --view front` | IoU against a reference picture + diff PNG | > 0.9 close; check the aspects |
| `form compare --ref photo.png [--az --el --persp]` | fitted camera, silhouette IoU, colour-region IoU per part colour, where the outlines differ, 4-panel PNG | silhouette > 0.92, regions rising round by round; Read the PNG |
| `form sections concept.stl --fit` | stations of a mesh (generated / scanned concept) as `F.St(...)` code | rms < 0.03 per station; round the numbers |

Zebra in the viewer (Analysis tab -> Zebra, Curvature) is for the user and for a final look; the edge table is the
signal for Claude. Broken stripes = G0, stripes with a corner = G1, flowing = G2.

## The critic (step 7)
Start the `form-critic` agent (this plugin's agents) with ONLY: the form spec from context.md, the `form render`
PNG(s), the `form metrics` + `form continuity` JSON - not the script, not your intent. It answers the rubric in
`reference.md` with yes/no and returns at most three priorities. A finding that repeats after two fixes means:
change the construction (other stations, a hero surface, a different split), not the numbers. Variants: ask the
critic and the user pairwise ("A or B: which reads calmer?"), not for a score.
The critic's priorities are hypotheses: apply them one family at a time and keep a change only when the numbers
(`form compare` regions / silhouette, `form continuity`) do not drop. On the mouse the critic's band heights (read by
eye) halved the colour-region IoU and were reverted; its nose, rear and wheel-recess advice was kept.

## Form spec template (`<model>.context.md`, section **Form**)
```
## Form
Purpose / use: remote control, held in one hand, thumb on 5 keys, lies on a sofa table
Character: soft (not technical) · friendly · light · calm   -> n 2.6-3.0, big radii, G2 main surfaces
Key sizes: L 150, W 46 head / 41 waist, H 22; L:W 7:2; waist at 56 % of L (grip)
Parting line: z = -2 (below the equator: the top reads as one piece)
Material / process: PC/ABS moulded, wall 2.0, draft 1.5 deg, inner r >= 1
Checks: [ ] silhouette top reads as one calm curve  [ ] no G0 on the top  [ ] keys sit on the surface
Decisions: (stage 2) variant A-calm chosen over B-dynamic: user preferred the straight back
```

## Process limits and ergonomics
`reference.md`: moulding (draft, walls, radii), printing, milling; grip diameters, thumb reach, key sizes;
Kansei map of character pairs to parameters; the critic rubric; what the literature does and does not support
(the golden ratio is not a rule).
