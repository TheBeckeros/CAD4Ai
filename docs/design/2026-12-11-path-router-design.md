# Path router: design (part contracts plan, P5 / K6)

Status: built as `viewer/cadtools/routing/__init__.py` (K7, first version), 2026-12-11.

## Why
Faults T2, T3 and T4 (a path through free air or an opening, through a rigid part, two systems in one hole) all come
from one cause: every cable, hose, pipe, duct or belt run is drawn on its own from hand-picked points, so crossings are
accidents. Checks find them afterwards; a router removes the cause.

## Decisions
1. **General, not one trade first.** A path is a round section moved through space with obstacles and zones; a
   cable, a hose, a drain and a duct differ only by data (diameter, clearance, bend radius, gravity, medium).
2. **Orthogonal grid paths (A\* on a voxel grid).** They read like a fitter's run (along walls and frames), every
   bend gets the bend radius, and the search is simple, deterministic and fast enough in Python for models of a few
   metres at a 10-20 mm grid. A turn costs extra (fewer bends); a gravity run is not allowed to climb cheaply.
3. **Boxes as obstacles.** Every solid's box inflated by `d/2 + clearance`. Conservative (a plate with a hole blocks
   the hole) - a passage through a part is declared, never found by accident: `passable(name)` or `through=[...]`.
4. **Ports are free.** The space around a route's own start and end is free (it enters what it connects).
5. **Priority and reservation.** Routes are solved gravity runs first, then by `priority`, then by diameter (big
   sections first); each solved route reserves its run with its clearance for the next ones. Crossings are therefore
   planned, not accidental.
6. **Zones.** `zone(name, box)` is allowed space; a route that names zones stays inside them (cable trays, channels,
   ducts). `keep_out(name, box)` is forbidden space (motion envelopes, openings, the user's free space).
7. **Generated, not drawn:** the swept solid (bends with `bend_r`), cutters for the holes in passable parts (d +
   clearance, P4), fixing points every N mm, and the contract of each route for parts.json (`medium`, `connects`,
   `within`, `through`) so the inspector proves the plan against the geometry.
8. **Honest failure.** A route without a way is reported with the reason (end blocked by X, walled in, node budget);
   it is never drawn through something.

## API
See the module docstring. `Router.from_model(step)` takes the obstacles from a saved model.

## Not yet (next steps)
- Exact obstacles (B-rep distance instead of boxes) for dense machines; a coarse-to-fine grid for long runs.
- Bundles (several cables of one system in one run / tray fill ratio), drag chains for moving ports.
- Slope for gravity runs (now: no climbing; a minimum fall is not enforced).
- Ports on parts as named features (`ports` of the type library) instead of points.
