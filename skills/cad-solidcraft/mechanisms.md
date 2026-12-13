# Mechanisms in SolidCraft: what its joints can do and how to bring a new kind of motion

Read this before you make a kind of motion move in SolidCraft that `motion.json` does not carry yet (a flexible part,
a belt, a hose, a telescopic cover, a scissor lift, anything whose parts do not move rigidly with one joint), and
before you change `cadtools/sc/motion.py` or `bridge._join`. Everything here was measured on SolidCraft 0.62 (2026-12-13).

## What SolidCraft gives you

| Tool | What it does | Limits that matter |
|---|---|---|
| Joint types | rigid, revolute, slider, cylindrical, pin_slot, planar (x, y, angle), ball | values count from the pose the joint is made in; limits must contain 0, else the part jumps to a limit at once |
| `joint.motion_link {a, b, ratio, offset, ia, ib}` | b = ratio * a + offset | **linear only**, but the result is **clamped to b's limits** (the reply warns "held at the limit"; that is not a fault). One link per *value*: a planar joint takes one on x (`ib` 0) and one on its angle (`ib` 2) |
| `joint.gear` / `rack_pinion` / `screw` | a motion link whose ratio comes from sizes | still linear |
| `joint.cam {a, b, profile}` | any function of a turn, from a closed profile | the driver must be a **revolute** joint |
| A closed loop of joints | solved to the nearest pose | fine for a crank (1 dof); a loop with spare dof (a chain of hinged links between two ends) takes any shape, never the right one |
| Bodies | rigid | **nothing bends**: a flexible part is rigid pieces or it stays still |
| `component.create` with no bodies | an occurrence joints can hang on | it shows in the bill of materials: `occurrence.bom_type reference` takes it out |

So a motion that is not one joint must be built from **rigid pieces, each moved by joints whose values are clamped
linear functions of the one joint that drives it**.

## The recipe: piecewise-linear motion from clamped links

1. Write the motion of one piece as a function of the driving joint `d`. Cut it where it changes character (straight
   run / bend / straight run). Each segment that is linear in `d` (a translation, a turn at a steady rate) is one
   clamped motion link: ratio = slope, offset = value at `d = 0`, limits = the segment's range.
2. One clamped value has one ramp between two flats. A piece needs a **joint per ramp that can overlap in time**. Stack
   them: joint 1 on the carrier, a bodiless helper component, joint 2 on the helper, the piece on joint 2. A planar
   joint carries an x ramp and an angle ramp at once (two links, `ib` 0 and 2, y held by limits [0, 0]).
3. Turning about a point that moves with the piece's own ramp (rolling) is a planar joint whose origin is that point
   at home: SolidCraft turns the piece about the joint origin, then moves it by x, y.
4. Values count from the saved pose: the link's offset is the value the formula gives at home minus that home value,
   and the limits are shifted the same way, so 0 lies inside them.
5. Accept a small error where a rigid piece stands for a curved one, and measure it (below).

## Worked example: an energy chain (`motion._chain_rows`, 3.8.0)

Path: fixed run (w = 0) - half circle of radius R - moving run (w = 2R), u along the runs. The moving end travels
du; the bend travels du / 2. A link's arc position past the start of the bend: t = t0 + k * d, k = (drive axis . U) / 2.

| Joint | On | Value | Clamp |
|---|---|---|---|
| slider along U ("CHX 01 roll", helper without bodies) | the chain's carrier | 2 * max(t - pi R, 0) | [0, big] |
| planar, origin at the bend centre at home, z = W x U | the helper | x = clamp(t, 0, pi R), angle = clamp(t / R, 0, pi) | [0, pi R], [0, 180 deg], y [0, 0] |

The home value t0 comes from the chord direction of the link at home (fixed run, in the bend, moving run). Measured
on the milling machine (59 links, 3 chains): within 1.8-3.5 mm of the exact chain the viewer lays out (a rigid link
cannot follow the chord exactly), no conflicts. The cables inside do not bend yet; the plan is to cut each cable at the
link pivots when the parts files are written and put every piece into its link's file (no new joints).

What did not work or was not used: a chain of revolute joints closed at both ends (spare dof, the solver takes any
shape), `joint.cam` (needs a turning driver; the drive is a slide), one planar joint per link alone (the moving run is
a third ramp: two flats and a ramp cannot make flat - ramp - ramp).

## What it costs (milling machine, rigid chains A vs rolling chains B)

| | A | B |
|---|---|---|
| dragging the gantry in a window, median frame | 14 ms | 21 ms |
| sync after one part changed | 0.5-0.9 s | 0.7-1.1 s |
| sync, nothing changed | 0.2 s | 0.5 s |
| open the design | 2.4 s | 5.0 s |
| first conversion | 22.9 s | 31.4 s |
| **motion.json changed: every joint made again** | **0.8 s** | **10.2 s** |
| files / joints / motion links | 40 / 10 / 0 | 93 / 128 / 177 |

Cost grows with the number of joints and helpers, not with bodies: put more bodies on an existing joint (a cable
piece in its link's file) rather than a new joint. The expensive case is a change of `motion.json`, because
`bridge._release` / `_join` remake all joints of the model; remaking only the joints whose rows changed would remove
most of it (open idea, 2026-12-13).

## How to check and measure a new mechanism

- Correctness: drive the joint in a headless design (`client.Client(headless=True)`, `joint.drive`) to several values
  and compare piece positions with the exact formula, as `test_chain` in `viewer/tests/test_sc_bridge.py` does. A
  headless `joint.drive` time says nothing about dragging.
- Cost: `benchmark/sc_chains/` (README there): conversion, open, sync, motion change, edit of one part, and a real
  mouse drag in a test window of SolidCraft of its own (never the person's window).
- Look: `motion.export_animation` (camera angles in radians; the path must be inside a folder the client allows).
- After the work: write what you learned into this file (what worked, what did not, the numbers). A finding that
  stays in a scratch folder or a chat is lost for the next session.
