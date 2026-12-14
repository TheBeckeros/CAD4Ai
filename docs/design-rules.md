# CAD4Ai design rules for detailed models

These rules apply whenever Claude builds a model "1:1", "detailed" or "as it would be made". They come from the
benchmark machine (`benchmark/models/frezka`, a 1100-part portal router), where every one of them was broken
once and found only late. The skill `cad-tools` carries a short version; this file gives the reasons.

## 1. Units before geometry

Before the first part, write the table of units into `<model>.context.md`:

| Unit | Name prefix | Carried by | Interfaces | Fitted from |
|---|---|---|---|---|
| Frame | (none) | floor | bolted | - |
| Gantry | `G_` | X carriages | sliding (X rails), bolted to carriages and X nuts | top |
| Y carriage | `Y_` | Y carriages on the gantry | sliding (Y rails), bolted | front |
| ... | | | | |

*Why:* the frame of every later decision (where a screw can go, what moves with what, in which order it is
assembled) is this table. On the benchmark the motion groups, the chain brackets and three assembly faults
all came from deciding it part by part.

## 2. Every part has a holder

A screw, a clamp, a pin, a press fit, a weld, a snap. A part that touches nothing, or only rests on another
"by luck", is a fault. `cad4ai attach` lists parts that touch nothing (`floating`).

A part 0.05 mm off the part it should sit on is not "numeric noise": it is a seat that does not touch (the
benchmark listed "two circlips, 0.05 gap" for weeks; the circlips sat on a step and would slide off).
`cad4ai attach` names the nearest part and the gap (`gaps`).

Flexible parts are parts too: an energy chain has an end bracket at **both** ends, bolted to the carrier
(fixed end) and to the moving part (moving end); cables end in the brackets (strain relief), hoses on
fittings. Use `cadtools.echain`: a whole number of links (a real chain has one), both brackets in place at
every axis position, straight runs of at least one pitch at both ends.

## 3. Every fastener is a joint, made in one call

Holes in **all** parts of the stack (clearance, tapped at the tap drill, counterbore for the head) and the
screw itself come from the same code: `bolt_joint`, the library `cut` tools, or one helper in the script.
A screw placed alone and holes typed by hand drift apart (benchmark: 139 collisions in the first export, half of
them screws or slot nuts at a T-slot height that had changed).

Name every fastener with its size (`..._M5x20_03`) and its unit prefix (rule 7).

## 4. Assemblable and serviceable

- Every screw goes in and out along its axis: room for the head **and** for the screw length on the head
  side; no lip, rail or wall in the way. `cad4ai access` reports the ones that can never come out ("design")
  and the ones that need another part off first ("order"). Benchmark faults it would have caught at once:
  table bolts whose heads sat under the T-slot lip, carriage screws whose counterbore cut into a pocket wall,
  motor-mount screws under the roof of the coupling window.
- Tool access: a hex key needs a straight line to the socket; a spanner needs its swing.
- Parts in T-slots: a slot nut or T-nut slides along the slot to an **open** end; do not put fixing screws in
  the slot the clamps use.
- Linear carriages only slide on / off a rail **end** (they cannot be lifted off): keep one rail end open or
  plan a rail dummy; a carriage between two stops needs the stop removable.
- A part held between two others needs an open side or a split (a ball screw between two end plates comes
  out only with one plate off: say so, or mount the supports so it can).
- Check the sequence: `cad-explode` with `sequence.py` (large assemblies) or `plan` (small).

## 5. Manufacturable

Inner corners with a radius a cutter can make, walls that hold the load and the clamping, holes that a drill
can reach (not from inside a closed cavity), threads with a run-out. `cad4ai dfm PART --process mill|print`.

## 6. Moves with what holds it

Motion groups follow the holders: a screw belongs to the part its head clamps, a carriage to the plate it is
bolted to (not to the rail), a bearing to its housing. Stacked axes chain with `on` (X carries Y carries Z);
a part with its own joint never sits in another part's `with` (it would lose its joint).
A part fitted into a bore of one moving part (pin, bushing, bearing) is carried with it by itself; `with` on any
part's own entry counts for every motion type (a crank's rod and slider too); unknown motion keys and a `with`
that nothing reads are reported, and joints computed for another geometry are not applied (2026-12: a wrist pin
stayed in the air twice).
`cad4ai attach` reports parts that ride on a group they do not move with (`misgroup`) and contacts between
groups that are no moving interface (`cross`).

Instances: when one shape is placed many times (instances in the model), every instance keeps its own name;
the viewer reads instance names from the server (it used to show 40 screws under the first one's name, so
946 of 1108 parts moved with the wrong unit).

## 7. Names say the unit

Prefix = unit (`G_`, `Y_`, `Z_` ...), then the part, then the size for fasteners. Motion keys, `with` lists,
checks and the disassembly sequence all work on name prefixes; a screw named after a different unit moves
with that unit.

## 8. Purchased parts from the library, with catalogue sizes

Rails and carriages (HIWIN HG), ball screw nuts and shafts, BK / BF supports, couplings, energy chains,
sensors, motors, bearings and fasteners: `place("HGH20CA", ...)`. Their anchors and counterpart tools give
the holes in the mounting parts. A purchased part made up by hand gets the details wrong that matter for
assembly (motor flange without room for the screw heads, sensor cap larger than its nut, BF bore).

## 9. Check per unit and at the extremes

After every unit: export, collisions (hook), `attach`, `access`, `retain`, `expect()`. Build every moving axis at both
ends of its travel once (parameters `X_POS`... at 0 and max) and check collisions there too; drag every axis
in the viewer once.

## 10. The model carries its record

`<model>.context.md` next to the script: units table, script map, decisions with reasons, assembly order,
last check results and open faults, lessons from this model. Update it when the structure changes and after
every review; the next session reads it before the script.

## 11. Shaft parts are held both ways and can be fitted

Zero collisions does not mean it works. The benchmark passed collide, attach, access and expect with four
gross faults; the user found the first one by looking at the model. For every rotating support walk the chain
**shaft -> inner ring -> rolling elements -> outer ring -> housing** and write down, for each link, what holds it
on the left, what on the right, and from which side it went in:

- **Circlip = a groove with full material beyond it**: groove diameter and width and the edge `edge_min` from the
  tables (`strojtab.light.circlip(d)` / `circlip(d, bore=True)`). A circlip on a step (end thinner than the
  groove) slides off. The ring sits on the groove bottom (a hair of preload, never a gap).
- **Fixed bearing**: inner ring clamped (shoulder + nut / spacer), outer ring clamped (lip + cover).
  **Floating bearing**: one ring fixed, the other free to slide with a stated room both ways.
- **Shoulders** from the tables (`strojtab.light.bearing(code).shaft_shoulder_d` / `housing_shoulder_D`); a thread
  end is no shoulder - put a spacer of the shoulder diameter there.
- **Way in**: a bearing seat is open from one side (bore larger than the bearing up to the seat), retained by a
  snap ring or cover - never a recess between two smaller bores. A nut is fitted from the shaft end: its thread
  must run up to the journal it comes over (a plain diameter in between stops it).
- `cad4ai retain M.cad4ai` checks this: `loose` (slides one way), `groove` (circlip not in a groove), `mount`
  (boxed in by its housing / shaft). `cad4ai stack M.cad4ai PART` lists everything on the axis of PART (position
  along the axis, inner / outer radius): read it like a section drawing before calling a shaft done.

## 12. Pairs, couplings and lock nuts that work

- Angular contact and tapered bearings come in **opposed pairs** (face to face DF / back to back DB); a tandem pair
  carries axial load one way only. `retain` reports `tandem` (from the cage position).
- A **set screw** must reach the shaft: tapped hole through to the bore, the tip on a flat of the shaft, the
  screw turned towards the access window of the bracket. `retain` reports `setscrew` when the tip touches nothing.
- A **lock nut** (KM) gets its tab washer (MB) and the keyway for the tab in the shaft.
- A **holding brake** on a vertical axis whose screw can be back-driven (ball screws can).

## 13. A thread looks like a thread

Every thread, external or internal, is one smooth cylinder face (nominal diameter / tap drill) marked with its pitch, only
where the thread is; the viewer draws the helix. Never model grooves or split the face into rings. Library parts, the
`tap` tools of `parts.cut`, `Joint.cut(.., "tap")`, `drill(.., P=pitch)` and `prim.hole_tools` mark it. Own thread about
the Z axis: an edge at each end of the threaded length (`revolve(..., clean=False)`), then
`screws.mark_thread(body, (r, z0, z1, P))`. Mark last: a later cut through the marked face loses the mark.

## 14. Tables, measurements, then "done"

- Sizes from `cadtools.strojtab` (holes, counterbores, tapped depths, grooves, shoulders, keys), not from memory
  (why and in which order: rule 21).
- Never write "OK" / "in order" into a note without a measurement (`stack`, `dist`, `holes`, an overlap) - a
  groove read off the code looked right and had no outer wall. In notes, keep "measured" apart from "assumed".
- Verify every fix with the same measurement that found the fault, then call it fixed (a fix applied to the
  wrong side of a bearing looked done).
- A warning (floating, a gap, "geometry changed but the script did not") is a fault until it is explained.
- Functional reviews of mechanisms need the strongest model at high effort; dimension chores do not.

## 15. Look at it

After the checks, look at close-ups of the critical details (bearing seats, couplings, end stops, threads):
`cad4ai views M.cad4ai --highlight A B`. The circlip fault was obvious in one look and invisible in the numbers.
"Fast" or "quick" from the user shortens the design, not this look: one `views` of every new custom part before
saying done. A clearance cut sized by a full rect went through a piston crown and reached the user; lint now warns
when a cut tool spans the body's full sizes (2026-12).

## 16. Shaft stacks from one place, purchased units from the library

- Build a shaft and what sits on it in **one frame**, element after element from their widths (circlip,
  bearing, spacer, tab washer, nut, hub), not as hand-computed offsets in three frames: every later mistake on
  the benchmark (nut path, spacer side) came from mapping positions between frames.
- Use the library families (`BALLSCREW`, `BK` / `BF`, `SFU`, `JAW`, `ECHAIN`, `SENSOR` / `SNUT`) instead of own
  copies; a fault fixed in the library is fixed everywhere.
- (Plugin) A family with a counterpart is tested together with it (screw + circlip + support, nut + tab washer,
  hub + set screw): `test_lib_motion.test_retain`.

## 17. Machines for people: adjustments, safety and frames (leg press, 2026-12)

Lessons from the leg press benchmark (`benchmark/models/legpress`), where the first two versions were "correct" and
still wrong as a product. Check these before calling a machine finished.

- **One hand, no tools.** Every adjustment a user makes sitting in the machine (angle, tilt, release) is one spring
  index plunger or one handle, within reach from the seat. A grub screw, a cross pin or two linked struts that must be
  moved together is a design fault, not a detail. Plate collars are spring clips, not a ring with a set screw.
- **A safety must engage by itself.** A catch that the user has to remember to set is not a safety: use a pawl that
  rides a ratchet / rack and is lifted to release (leg press sled, lifts, ladders). Solve the pawl angle against the
  rack profile at every position of the carriage, not once.
- **No single bolt in single shear carries a lever.** A hinged part with a load lever (backrest, foot plate, flap) turns
  on a welded shaft or tube in bushings / lugs (double shear) and is held at its angle by one hardened pin in a
  sector, with the torque going through the shaft; support from behind or below, not by the pivot alone.
- **Frame like a machine, not like a pile of boxes.** Each side is one planar welded frame of rounded, mitred RHS
  (`rtube` + `trim` in the benchmark helpers); cross members are separate bolted parts with end plates only where
  the machine must be transported. Hardware plates are no wider than the profile they sit on.
- **Roller carriages.** A sled that rolls on wheels needs flanged wheels (lateral guidance), two bearings per wheel with
  circlips, and a rubber end stop that the wheel meets; slide-on assembly from one rail end. Posts under the rail forbid
  hooks under it (lift-off protection needs the posts moved) - decide that before drawing the posts.
- **Through-bolts across a hollow tube** always have a sleeve between the walls whose outer diameter fits the tube
  interior (widen the tube, not the sleeve) and the nut on the far side.
- **Pads are products too:** board + radiused foam + a sewn seam groove, screwed from below / behind; a plain box
  reads as unfinished in the viewer.
- Name screws and nuts with the size (`..._M12x70`, `..._NUT_M12`), otherwise `collide` reports the overlap with a
  tapped hole as a collision instead of a thread engagement.
- Build a variant at every extreme of every adjustment (sled ends, tilt ends, backrest ends) and collide each one.

## 18. Valid geometry is not a working product: function checks (`cad4ai function`)

Leg press v1 and v2 passed collide, attach, access, retain and expect and were still unreal. Those checks prove the
geometry; these four prove the function. They run after every export (condensed), in `verify` and alone
(`cad4ai function M.cad4ai`, full result as JSON with a reason per issue). Plugin code: `cadtools/function.py`.

- **Motion path and end stops.** For every joint of `<model>.motion.json` the moving group is swept from home to both
  ends of its range; it must not pass through another part, and one step beyond each end something must block it
  (rest end of a press and an unlimited rotate excepted). *Why:* a range that is only typed into parts.json ("range")
  is never searched for collisions, and a carriage without an end stop leaves its rail on the first hard push. A lock
  pin, pawl or rack in the path is a warning, not a fault (it retracts or the part has a notch). Energy-chain links
  and parts engaged at home (pin, shaft, shank) are no obstacles.
- **Sizes against the machine type.** parts.json top-level `"machine": "leg_press"` (or a model name that contains
  the type) selects the bounds of `cadtools/function_limits.py`: grip diameter, handle height, seat height, mass.
  Extend without editing the plugin: `~/.CAD4Ai/function_limits.json` or `<model>.limits.json`
  (`{"machines": {"<type>": {"aliases": [...], "rules": [{"label", "measure", "part", "min", "max", "why"}]}}}`).
  *Why:* the bounds catch unit slips and toy proportions (a 700 mm "grip"), they are not standards. No type, no bounds.
- **Adjustments by one hand, no tool.** An adjustable part carries `"adjust": {"how": "spring index plunger",
  "parts": ["PLUNGER_"], "hands": 1}` in parts.json. A grub screw, bolt, nut or cross pin as the lock, `"tools": true`
  or two linked actions is a **fail**; an `adjust` that says nothing about its operation is a warning.
  *Why:* section 17 first rule; it was found by the user, not by a check.
- **Boxes instead of a mechanism.** In a model with 8 or more drawn parts: 40 % or more plain boxes (6 faces, no
  hole, no radius), a solid bar 6:1 with a 25 mm cross-section where a tube belongs, or a drawn part that touches
  nothing (no holder, no seat) is reported. A model where most parts touch nothing is a part layout (catalogue), not
  an assembly, and is not judged. *Why:* "no collisions" is also true of a pile of boxes.


## 19. Bent sheet metal as the press brake makes it (`cadtools.sheet`)

A bracket bent from a strip is not two boxes glued at a sharp corner: the inside has the punch radius r, the outside
r + t, holes next to the bend go oval, and the flat blank is shorter than the outer dimensions. Model bent parts with
`cadtools.sheet` (one face drawn as an open polyline through the virtual sharps, thickness, width, material); it builds
the part 1:1, the flat pattern (`flat_shape()`, `dxf()` with bend lines UP / DOWN, angle, R) and checks the rules below
when the solid is built (`[sheet] ...` lines in the script output). Data and sources: `cadtools/sheet_rules.py`.

- **Inner radius from the rules, never 0.** Steel: at least the DIN 6935 table 1 minimum for the thickness class
  (S235 transverse: t 1 -> r 1, 1.5 -> 1.6, 2.5 -> 2.5, 3 -> 3, 4 -> 5, 5 -> 6, 6 -> 8, 8 -> 12, 10 -> 16;
  S355 and bends > 120 deg need more; parallel to the rolling direction more again). Aluminium and stainless: the
  shop's air-bend radius (~1 t; 6082-T6 / 6061-T6 crack: >= 2.5 t). *Why:* below the minimum the outer fibre cracks;
  the shop's die gives about 0.15 x die width anyway, so a sharp inner corner in the model is a lie about the part.
- **Developed length by DIN 6935, not by the outer sizes.** Neutral fibre at K t with K = (0.65 + 0.5 lg(r/t)) / 2
  (0.325 at r = t, 0.5 from r/t > 5); bend allowance = angle x (r + K t). *Why:* outer sizes added up make the
  blank several mm too long per bend (L 60/40, t 3: 94.2 mm, not 100).
- **Every flange at least the die's minimum** (b ~ 0.72 x die width; die 6 t up to 2.5 mm, 8 t up to 8 mm):
  steel t 1 -> 5.9, 2 -> 9.1, 3 -> 12.4, 4 -> 17.7, 5 -> 22.6, 6 -> 29.6 mm, measured to the outer sharp. *Why:* a
  shorter flange falls into the V die and cannot be bent.
- **Holes stay out of the bend.** Hole edge >= 2 t from the bend tangent line (slots 2.5 t); holes over 5 mm also out of
  the minimum flange b; holes within b together <= 10 % of the bend length. If a hole must sit closer: a cut on the
  bend line, width 0.8 t, as long as the hole plus t each side (`p.relief(bend, v0, v1)`). If that cut would take more
  than half of the bend, the fix is a thinner sheet, a moved hole or a longer flange, not a relief.
  *Why:* the material near the bend stretches, the hole goes oval and its position shifts; found on the mill's Z chain
  hanger (6 mm: chain bracket holes 11.8 mm from the bend, the relief would have cut the bend away; 4 mm: OK).
- **Hole edge at least t from a free end; 0.5 mm between a bend and a part of the sheet that stays flat** (relief
  where a bend ends inside the blank: width >= t, depth r + t + 0.5).
- **Model the sheet in the parts.json** with `p.info()` (process, material, t, flat size, bends, mass of the blank),
  so the BOM shows a laser + press brake part with its blank, not a machined block.

- **Joints: reach, shear, crush (`cad4ai joints`, part of `function`).** *Screw reach:* a headed screw whose tip engages no
  thread and no nut within its last 1.2 d is reported; a tip that ends inside a plate's clearance hole is a fail (too
  short, rule 3). *Single shear:* a pin or bolt on the axis of a hinge (`<model>.motion.json`, revolute) that carries the
  moving part through ONE shear plane (fixed parts on one side only) is a fail: use a clevis, a fixed part on both sides
  or a fork around a lug (rule 17). *Crush:* a bolt across a hollow section (tube, box) with air between the walls and no
  sleeve ring, nut or insert there is a fail: tightening crushes the walls. The hinge axis must be right (auto-detected
  from the pin, or given in parts.json `motion: {"type": "hinge", "axis": [...], "origin": [...]}`), or the shear check
  has nothing to judge. *Why:* the benchmark `benchmark/faults` showed all three passing every geometry check.
- **A bent part lies in the bend of another** (trough in a bracket, lid in a tray): the wrapped part's outer radius
  (r + t) must be <= the wrapper's inner radius, else the corners collide (`sheet.nest_check`). *Why:* a 6 mm bracket
  (DIN r 8) around a 2 mm trough corner (outer r 5) did not fit; found by hand on the mill.

## 20. Everything is explained: the design as a whole (`cad4ai inspect`, skill `cad-review`)

- **Every part has a path of contacts to what holds the design** (the anchor of `<model>.intent.md`): a group that
  touches only itself floats, however many parts it has. A joint (motion.json) counts as a holder.
- **A cut never splits a part, never notches a load-bearing one, and every hole has what it was cut for**: cut with
  `safe_cut(..., carriers=[...])`; move the part off the route or the route off it.
- **Every line arrives somewhere**: a pipe, cable, duct or shaft ends at what it connects, not in the air.
- **Every part, contact, gap and hole has a reason**: what cannot be explained (by the explainer agent, by the person)
  is a fault, even when no check names it.
- **Repeated parts are alike**: a member of a row that lacks the support its siblings have is a mistake.
- **Intent first**: purpose, up, anchor, users and scenarios in `<model>.intent.md`; the life scenarios (walk, reach,
  open, take apart) are checked against the geometry.
  *Why:* a large building model with 0 collisions still had floating railings, a drain trap far too high above the
  floor, unconnected drains, a pipe 1 mm short of its manifold and cables drawn as one solid - found by these checks.

## 21. Standard first: parts, features and sizes someone already worked out

The library and the engineering tables are not a modelling shortcut first. They hold what the trade has worked out
and uses every day, and a product built from it is cheaper and better:
- **bought, not made**: a washer costs cents and is in every store; a custom ring needs a drawing, a machine, a week;
- **proven**: strength, tolerances and fits of an ISO screw or a DIN circlip groove were tested for decades;
- **tools and counterparts exist**: a wrench for every hex, a drill for every hole, pliers for every circlip, a
  standard keyway cutter; a 13.7 mm hex or a 7.3 mm hole needs a special tool;
- **interchangeable and serviceable**: a spare from any supplier fits; a custom part is lost with its drawing;
- **documented**: the drawing says "ISO 7089 - 8" instead of a dimensioned detail; everyone reads it the same way.

The order of choice, for parts AND for features and sizes:
1. **A library part as it is** (`place`, `cut`: screws, nuts, washers, pins, keys, circlips, seals, bearings,
   profiles, rails, motors ...), a table feature as it is (`cadtools.strojtab`: circlip groove, keyseat, undercut,
   bearing seat and shoulder, thread runout, tapped hole depth, counterbore, pulley groove, gear pair).
2. **A library part, and the design around it adapted to its nearest standard size**: change the plate, the bore,
   the spacing - not the part. Needed a 8.5 x 15 x 1.2 washer? Use ISO 7089 M8 (8.4 x 16 x 1.6) and give it room.
   Sizes too: sheet thickness from `st.sheet(t)`, a hole a real drill (`std hole M8`, `tap_drill`), a profile
   from the series (`st.profile`), preferred numbers instead of 23.7.
3. **A standard part modified** (a screw cut short, a washer drilled out), said so in the part's name or note.
4. **A custom part only with a reason**: `"custom_reason": "..."` in parts.json (no standard exists for the
   function, the shape is the product itself, a casting) - the check after the export asks for it.

The check after the export (`standard` line of the report, `cad4ai standard M`) compares every custom part by its
SHAPE (a ring, a pin, a hex, a metal plate) with the library and names the nearest standard code; it checks the
features against the tables too: circlip grooves (shaft and bore), keyseats, undercuts at shoulders and the shaft /
housing shoulders beside library bearings. A part with a `custom_reason` is left alone (its features are still
checked).

*Why:* 0 of 102 model scripts used the engineering tables (2026-12-14); grooves, keyseats and washers were typed
from memory or invented in odd sizes, and a web search went out for a washer the library had.

**Growing the library** follows the same reason: a family belongs there only when it is standardised (ISO, DIN, ČSN,
EN) or a real maker's catalogue part, used widely, and its sizes have a source (`FAMILY["source"]`, status
"unverified" until checked). A part of one project stays in that project; a shape repeated across projects is a
candidate only when it matches a standard or a catalogue. Prefer extending a standard family (more sizes) over a
new one.
