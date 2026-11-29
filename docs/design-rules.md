# CAD4Ai design rules for detailed models

These rules apply whenever Claude builds a model "1:1", "detailed" or "as it would be made". They come from the
benchmark machine (`benchmark/frezka-project`, a 1100-part portal router), where every one of them was broken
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
`cad4ai attach` reports parts that ride on a group they do not move with (`misgroup`) and contacts between
groups that are no moving interface (`cross`).

Instances: when one shape is placed many times (instances in the STEP), every instance keeps its own name;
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

After every unit: export, collisions (hook), `attach`, `access`, `expect()`. Build every moving axis at both
ends of its travel once (parameters `X_POS`... at 0 and max) and check collisions there too; drag every axis
in the viewer once.

## 10. The model carries its record

`<model>.context.md` next to the script: units table, script map, decisions with reasons, assembly order,
last check results and open faults, lessons from this model. Update it when the structure changes and after
every review; the next session reads it before the script.
