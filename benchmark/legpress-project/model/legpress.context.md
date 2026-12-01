# legpress: context (read before the script)

45° plate-loaded leg press, 1:1, gym machine (v3). 496 named parts, 575 solids, ~810 kg with 8 plates.
`legpress.py` (assembly) + `lp_geo.py` (rounded RHS, mitre trims, bent tubes, coils, spring collar, sawtooth rack,
pads) + `lp_hw.py` (joint / hole registry, finalize) + `lp_common.py`.
Parameters: `SLED_S` 182..645, `FP_DEG` -10/0/10/20, `BACK_DEG` 45..70 step 5, `PLATES_N`, `INC_DEG`.

## Units
| Unit | Prefix | Carried by | Interfaces | Fitted from |
|---|---|---|---|---|
| Side frames L/R (base beam 100x60, rail 80x60 + 12 mm head plate, posts at X 600 / 1120, outriggers, feet, wheel fork), welded, mitred | `FR_SIDE_` | 6 levelling feet | floor cross tubes + rail cross bars bolted between them (M10, sleeve) | - |
| Safety rack (sawtooth, pitch 50) on rail cross bars 1 + 2 | `FR_RACK` | cross bars (M10 from below, tapped) | pawl | top |
| Sled (carriage beams, cheeks, front cross tube with horn plates, hinge lugs, shaft brackets) | `SL_` | 4 flanged PU wheels (2x 6203-2RS, M16 axle) on the head plates | rolling; rubber end stops | slid on from the lower rail end |
| Foot plate (plate + frame + hinge tube + index sector, tread pad) | `FP_` | pin d25 in the sled lugs | hinge; 1 index plunger (right side) in the sector | front |
| Safety release (cross shaft d25, pawl, 2 handles with grips) | `SR_` | 2 brackets under the carriage beams | pawl rides the rack; handles lift it | side (shaft slid through, pawl + handles spring-pinned) |
| Seat frame (welded: side tubes, 3 cross tubes, pivot lugs, bent grab handles, index bracket), board, pad | `SE_` | floor cross tubes (M12 + sleeve) | bolted | top |
| Backrest (welded frame on a d40 pivot shaft, keyed index disc, board, pad) | `BK_` | bronze bushings in the seat lugs | hinge; 1 index plunger beside the right hip | front |

Motion (parts.json): SL_FRAME slide; FP_FRAME hinge on the sled; SR_SHAFT rotate on the sled; BK_FRAME hinge.

## Decisions (research: commercial roller presses, RitFit BLP02 manual: safety handrail + spring + pegs, pop pins)
- Safety stop operable from the seat and self-engaging: pawl drops into the rack whenever the sled goes down; one
  shaft, handles both sides beside the knees, lift either one to release. Pawl angle is solved against the rack
  profile at every `SLED_S`, the handles turn with it.
- One knob per adjustment: foot plate and backrest each use one spring index plunger (M20 body, d16 pin) in a
  sector / keyed disc; torque goes through the welded hinge tube / pivot shaft to the one pin.
- Side frames in one plane under each rail (base, rail, posts), mitred rounded RHS: no stacked base plates.
- Plates held by Olympic spring collars (no tools); horns hard chrome.
- Seat / back: plywood board + PU pad with radiused edges and a sewn seam groove, screwed from below / behind.

## Assembly order
Side frames + floor cross tubes + rail cross bars -> feet, wheels -> rack -> sled slid on from the lower end (wheels on
the head plates) -> lower end stops -> safety shaft through the brackets, pawl + handles pinned, circlips, spring ->
foot plate on its pin (washers, circlips), index plunger -> horns, plates, collars -> seat frame, board, pad ->
backrest shaft through the bushings, circlip, disc + key + end washer, index plunger -> end caps.

## Checks (last run)
- collide: 0 real collisions in the base pose and in 6 variants (sled 182 / 645, foot plate -10 / +20, backrest 45 / 70).
- attach: no floating / misgroup; cross contacts only at the joints (wheels / rails, pivots, thrust faces).
- retain: only the spring collars are "loose" along the horn (they hold by spring preload: friction, by design).
- access: "order" only (axle bolts behind the plates, stop screws behind the foot plate at the low end, jam nuts).
- Not checked: strength (FEM), pawl spring force, wheel / bearing life. Pawl spring sits ~1 mm off the pawl.

## Lessons
- A pie sector whose angles cross +-180 deg self-intersects: unwrap the angles relative to the first hole.
- Cap stems in rounded tubes need rounded corners (inner radius = t), flange no bigger than the tube.
- A key exactly as wide as its keyway and a keyway starting at the bore radius both leave small overlaps.
- `cadtools.retain` crashed on an empty probe tube (Bnd_Box void): fixed in viewer/cadtools/retain.py (`_fastbox`).
