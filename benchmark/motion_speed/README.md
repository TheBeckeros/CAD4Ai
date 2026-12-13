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

## Found, not fixed yet (the next rounds)

Correctness (old results proved wrong by the scenarios):
- `thin_obstacle`: a door opens 180 deg through a 1 mm rod (truth 43.1 deg): the 5 deg hinge step jumps over it.
  Proposal: between coarse steps sample at the step where the farthest point moves no more than the mover's
  thickness (2V/A), only where the box test lets a part near; results stay identical where nothing is skipped.
- `nested`: a knob on a door (`on`) does not move with the door in the door's search: the door opens 104.9 deg,
  truth 95.7 (the knob hits the stop). Proposal: a joint's search carries its children's solids at home.
- `lid_nopin_tilt`, `slide_2m_tilt`: slide axis / lid edge come from the world box, so a part turned in the model
  gets a world axis. Proposal: the part's oriented box (BRepBndLib.AddOBB) when it is not world-aligned (aligned
  parts keep the old path: identical).
- `drawer_wide`: a drawer wider than deep slides along its width (longest extent rule); a rule, not a bug - give
  "axis" or derive it from the rails (open question).
- freeform door: correct (70.8 vs 70.78 deg); the first answer was a bug of the generator, fixed.

Speed:
- worker start: cold vs one process differs by seconds when the caller finishes before a worker is registered
  (race in `_parallel`: a worker not yet in `idle` is not killed and is waited for until it has read the model):
  `nested` 0.2 vs 2.1 s, `big` 2.3 vs 22 s in one run. Proposal: start workers only after ~1.5 s of work
  (threading.Timer) and kill every worker that has not taken a joint.
- what is left is the exact booleans themselves (many_doors: 1500 x 6.7 ms); the house and ovladac (5 freeform
  press buttons, 44 s) were not profiled yet.
