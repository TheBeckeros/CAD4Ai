# motion_speed - speed and correctness of the automatic motion (cadtools/motion.py)

    python benchmark/motion_speed/scenarios.py [names] [--force]   # models with a KNOWN answer -> %TEMP%/cad4ai_motion_speed
    python benchmark/motion_speed/run.py --label R1 [names]        # results/<label>.md + .csv
    python benchmark/motion_speed/recheck_real.py dump out.json    # real models (frezka, klikovka, ovladac + CAD4AI_MOTION_RECHECK), build() only
    python benchmark/motion_speed/recheck_real.py cmp a.json b.json

The models live outside the repository (`CAD4AI_MOTION_BENCH` to move them): the export hook checks every model it
sees changed in the background, and that polluted the first measurement (`big` cold 34 s instead of 3-22 s).
`CAD4AI_MOTION_PLUGIN=<dir>` measures another checkout (an earlier commit as a baseline: `git archive <rev> viewer`).

Scenarios (25): doors at 4 orientations incl. mirror, exported 60 deg open (2x), lid without a pin (2x), slides
1/2/3 m (+ tilted), lift-and-slide door, wide drawer, press (plain, tilted, freeform cap), knob (wrap), knob driving
a slide by a ratio, knob on a door (`on`), crank, freeform door, 1 mm rod a 5 deg step jumps over, 100 identical
doors, 3046 fixed solids with 6 movers. Hinge stops are computed by a 0.02 deg 2D sweep of the polygons.

## Round 1 (commit 1ce6635): no boolean when no box meets the moved box by more than TOL

The moved box comes from the 8 corners of the home box (no moved copy, no tight box of the moved shape - on a
freeform cap that was 2.5 of 3.8 s), the box intersection volume bounds the common volume, the home overlaps are
measured only when a pose needs that part. Every joint identical (scenarios; house, frezka, klikovka, ovladac
number for number).

| | R0 (6026dbd) | R1 |
|---|---|---|
| one-process total (25 scenarios) | 33.7 s | 25.5 s |
| cold total (with workers) | 44.6 s | 22.1 s (noisy, see below) |
| press_freeform | 3.8 s | 1.3 s |
| many_doors (100 doors, one process) | 18.6 s | 14.0 s |
| house / frezka / ovladac (cold) | 26.4 / 7.8 / 43.5 s | 26.1 / 5.8 / 44.6 s |

## Round 2 (2026-12-14, results/R2-thin-steps): a step no longer jumps over a thin part
`thin_obstacle` is right now (door stops at 43.1 deg, was 180 through a 1 mm rod). Rule in `motion._free`: after a
collision-free coarse step, `_Group.near_between` looks for parts **thinner than the step's travel minus the mover's
thickness** (smallest box extent < r * step - 2V/A) whose box meets the swept boxes; only then the step is walked
again in fine steps (no point moves further than the mover is thick), testing only those thin parts. Every other
answer identical (the same 4 known failures below).
| | R1 | R2 |
|---|---|---|
| one-process total (25 scenarios) | 25.5 s | 32.5 s |
| sliding_door_hs / freeform_door / many_doors | 0.37 / 1.02 / 14.0 s | 1.09 / 2.52 / 17.5 s |
| tilted doors (door_tilt, door_mirror, door_home60_tilt) | 0.4 s | 0.4 s (2.8 s with the first version, see below) |
What did not work: (1) fine steps whenever ANY part meets the sweep - tilted doors 7x slower (their world box always
meets the frame); fixed by the thickness filter. (2) skipping parts whose box meets the mover's box at both poses - the
box of a turned door holds the rod at both poses, the door went through it again. The extra time left is real fine
booleans against thin parts in the sweep (rails, thin stops); a cheaper exact test there is the next speed step.

## Round 3 (2026-12-14, results/R3-own-box): a turned part gets its own axes
`lid_nopin_tilt` and `slide_2m_tilt` are right now. `motion._obb` gives the oriented box (BRepBndLib.AddOBB) of a solid
whose box axes are not the world's; the slide axis (longest side), the press direction without a cylinder (thinnest
side) and the hinge edge without a knuckle (the 4 long edges of its own box) come from it. A solid aligned with the world
returns None there and keeps the old path: every other answer identical. Total one process 32.5 -> 35.7 s
(slide_2m_tilt 0.7 -> 2.6 s: its true stroke along the tilted axis is measured now). Left: `drawer_wide` (a rule) and
`nested`.

## Round 4 (2026-12-14, results/R4-riders): a joint's search carries the joints that sit on it
`nested` is right now (door 95.7 deg: the knob on it hits the stop first). Every plan entry gets "riders": the solids
of joints whose `on` names one of its parts, and theirs, recursively. The collision searches move them at home with the
joint; they stay out of its `parts` (they have their own joint) and out of its axis detection (a knob's cylinder is no
hinge pin); the joint cache key includes them. 24 of 25 scenarios right, total 35.4 s (unchanged). Left: `drawer_wide`.

## Round 5 (2026-12-14, results/R5-free-side): all 25 scenarios right
`drawer_wide`: when a slide is blocked both ways along its longest side (a drawer wider than deep, between the
cabinet's sides), the other sides of its box are tried, longest first, and it slides along the first it is free along.
Only parts blocked on their longest side take this path, so every other answer is the same. Total 36.3 s.

## Round 6 (2026-12-14, results/R6-advance): freeform presses and slides by distance, not by boolean
The remote control (examples/ovladac, 5 cylinder buttons in a lofted shell) took 70 s and every button ran into the
60 s time budget (stroke guessed): one exact boolean button x shell cost 5.4 s. Now, for a slide or press against a
**freeform** part with no overlap at home, `_Scene.hits_at` measures the exact distance first (BRepExtrema, 1.8 s):
a positive distance proves no overlap (no boolean), and `_free` jumps by 0.98 x the distance (conservative
advancement: nothing is nearer, so nothing can be hit on the way), bounded by the box gap to every other near part.
Between analytic parts the boolean stays (cheaper than the distance: making it universal slowed plain slides 2-4x).
| | R5 | R6 |
|---|---|---|
| remote control (5 presses, one process) | 70 s, all 5 hit the budget | 37 s, strokes 1.53 / 2.41 / 2.41 / 1.48 / 1.49 mm found |
| press_freeform | 1.36 s (31 booleans) | 0.73 s (8) |
| 25 scenarios, total one process | 36.3 s | 36.7 s, all right |
What did not work: BRepExtrema_ShapeProximity (mesh-based, would be faster) - its result `OverlapSubShapes1` has no
Python binding in OCP. A cache keyed by `id(shape.TShape())` - the wrapper is new on every call and ids are reused
(wrong answers); the flag lives on the instance now.

## Round 7 (2026-12-14, results/R7-obb-filter): the thin-part check made a house 3x slower; now 2x faster than that
The house (benchmark/models/dum, 3646 parts, 42 joints) has many thin boards in its doors' sweeps: with round 2's fine
steps its build took 163 s in one process (57 s without them), 59 s with workers. A thin part that the mover's own
oriented box (`_obb_any`, tight on a door or plate, moved to the pose by a separating-axis test `_Scene.obb_meets`)
meets at BOTH poses of a step was tested by the boolean at both and is left out of the fine steps; the rod of
`thin_obstacle` is in neither pose's box and is still found. House: 163 -> 81 s one process, 59 -> 27.5 s with 6
workers, all 42 joints identical to the full check. Scenarios: all 25 right, 35.8 s. Measure the house:
`core.load` it, delete the motion cache, `motion.build` (CAD4AI_MOTION_WORKERS=0 = this process only; "0" was read as
the default before).

## Found, not fixed yet (the next rounds)

Correctness (old results proved wrong by the scenarios):
- ~~`thin_obstacle`~~ fixed in round 2 (below).
- ~~`nested`~~ fixed in round 4.
- ~~`lid_nopin_tilt`, `slide_2m_tilt`~~ fixed in round 3.
- ~~`drawer_wide`~~ fixed in round 5.
- freeform door: correct (70.8 vs 70.78 deg); the first answer was a bug of the generator, fixed.

Speed:
- worker start: cold vs one process differs by seconds when the caller finishes before a worker is registered
  (race in `_parallel`: a worker not yet in `idle` is not killed and is waited for until it has read the model):
  `nested` 0.2 vs 2.1 s, `big` 2.3 vs 22 s in one run. Proposal: start workers only after ~1.5 s of work
  (threading.Timer) and kill every worker that has not taken a joint.
- what is left is the exact booleans themselves (many_doors: 1500 x 6.7 ms); the house and ovladac (5 freeform
  press buttons, 44 s) were not profiled yet.
