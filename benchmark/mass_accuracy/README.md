# mass_accuracy - how exact are volume and mass of freeform parts

`python benchmark/mass_accuracy/bench.py` (about a minute) compares per shape: OCCT's default volume integration, adaptive
integration (eps 1e-6, the reference: it agrees with a fine mesh to 0.003 %), the triangulation at two deflections and
`core._props` (what summary / mass / the export report use).

## Round 1 (2026-12-14, plugin 3.13.x, Windows)

| shape | default | eps 1e-6 (ref) | mesh 0.1 | mesh 0.02 | props | default err | props err | props ms |
|---|---|---|---|---|---|---|---|---|
| remote solid (examples/ovladac) | 119319.0 | 119870.8 | 119540.3 | 119775.9 | 119319.0 | -0.460 % | -0.460 % | 350 |
| remote shell 2 mm | 31752.1 | 32427.2 | 32380.0 | 32409.2 | 32427.2 | **-2.082 %** | 0.000 % | 11367 |
| capsule (F.capsule) | 68382.1 | 68377.9 | 68158.1 | 68320.7 | 68382.1 | +0.006 % | +0.006 % | 469 |
| box | 6000 | 6000 | 6000 | 6000 | 6000 | 0 | 0 | 1 |

## What we learned
- OCCT's default integration (fixed Gauss points) can be **2 % low on a freeform shell** (offset-like inner walls of a
  lofted body), 0.5 % low on the lofted solid; on analytic faces it is exact.
- Adaptive integration (`VolumeProperties_s(shape, props, 1e-6, False)`) is right but costs 4-9 s per such part: too
  slow for every part of a big model.
- The triangulation volume (`VolumeProperties_s(shape, props, False, False, True)` on a mesh) is 0.1-0.3 % low at the
  deflection `bbox()` already uses, and **worse than the default on a capsule** - so it is a detector, not an answer.
- Rule built into `core._props`: freeform solid -> compare the default with the volume of the triangulation bbox()
  keeps anyway; more than 1 % apart -> adaptive integration (kept when it agrees better with the mesh). Cost only
  where the default is suspect, cached per shape.
- Not caught: errors under ~1 % (the remote solid's -0.46 %); the mesh is not exact enough to tell them apart.
- `cq.Workplane().box(60,40,20).edges().fillet(6).faces(">Z").shell(-2)` gives an INVALID solid (BRepCheck); its
  volume means nothing by any method - check `IsValid` before trusting a mass.
- `F.shell` of a `F.capsule` (a loft closed in points) fails: build hollow capsules from a loft with flat, softly
  filleted ends (examples/ovladac).

## Measuring again
Run the script; compare the `props err` column. A new freeform recipe in `cadtools.form` belongs in `shapes()`.
