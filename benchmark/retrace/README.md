# retrace: a foreign part back as a script

`measure.py` reads every different single solid of the given models with `cad4ai retrace`, runs the script it wrote, compares the two
solids by volume and changes every size by 5 %.

| Date | Parts | The same solid | Within 1 % | Sizes that can be changed |
|---|---|---|---|---|
| 2026-12-27, `examples/` (screws, bearings, profiles, a small engine), 75 s | 95 | 89 | 91 | 768 of 807 |

Tried beside it on vendors' and customers' STEP files that are not in the repository (extrusions with 184 faces, plastic covers, clamps, sensors):
8 of 11 the same solid, two sensors within 0.1 %, one moulded part refused.

## What was learned
- **Verify by running.** Every reading is built and compared; a wrong guess costs a try, never a wrong answer.
- **Rough first.** Reading every direction to the end took 60 s for a part of 43 faces, all directions roughly and the best one in full 7 s. Nearly all
  of it is OCCT's defeaturing.
- **All digits or none.** A number rounded to 0.0001 mm leaves a skin that thin where two cuts should meet, and faces 1e-6 to 1e-4 mm apart are what
  OCCT's booleans fail on (they find no common body at all). Round numbers stay short, others are written in full.
- **An outline runs counter-clockwise**, else the extruded solid is inside out and its volume still looks right.
- Holes are told by their walls, not by the shape of what they took away: a hole across a shaft has round ends. A lump that ends on round skin is one
  pass of a tool that runs out into the air.
- Not read: freeform skins, helical parts, parts milled from many sides (a piston: 17 % off when the time is up).
- Found on the way: 91 of 112 circlips of the library were closed rings, and a low-head M8 screw was taken for an ISO 7380 M10.
