# frezka: context (read before the script)

Portal CNC router 1000 x 600 x 150 mm, 1:1, CAD4Ai benchmark (~1100 parts, DETAIL 3). Axis positions are
parameters (X_POS, Y_POS, Z_POS); the model is built in that pose, the viewer moves it from there.

## Units
| Unit | Prefix | Carried by | Interfaces | Fitted from |
|---|---|---|---|---|
| Frame (beams 80x160, end plates, feet, table) | `BEAM_`, `END_`, `FOOT_`, `TABLE_` | floor | bolted (core holes M8, T-slots) | - |
| X axis L / R (rails, ball screws, BF/BK, motors) | `X_RAIL_`, `SCREW_X`, `XL_`/`XR_` | frame | rails bolted; screw turns in BF/BK | top; screws from the front (end plate off) |
| Gantry (feet, side plates, beam, Y rails, Y screw, X nuts) | `G_` | 4 X carriages + 2 X nuts | sliding X, bolted from the foot plate top | top (lifted on as one piece) |
| Y carriage (plate, Z rails, Z screw, motor bracket) | `Y_` | 4 Y carriages + Y nut (adapter) | sliding Y | front |
| Z slide (plate, spindle holder, Z carriages, Z nut) | `Z_` | 4 Z carriages on Y_ZRAIL + Z nut | sliding Z | front |
| Spindle rotor | `SPR_` | Z slide | rotating | below |
| Energy chains X / Y / Z | `CHX_`, `CHY_`, `CHZ_`, `CABLE_CH*` | brackets at both ends | flexible (parts.json "chains") | - |
| Workholding | `WORKPIECE`, `CLAMP_`, `WRENCH_ER20` | table | loose / clamped | top |

Motion: G_SIDE_L slide X (with G_), Y_CARRIAGE slide Y on G_SIDE_L (with Y_), Z_PLATE slide Z on Y_CARRIAGE
(with Z_), SPR_ROTOR rotate on Z_PLATE, SCREW_X* / SCREW_Y / SCREW_Z rotate; chains re-laid by the viewer.

## Script map
- `frezka.py` 1-67 parameters, frames GL / YL / ZL (gantry / Y carriage / Z slide offsets), `fast()` (fasteners only from DETAIL 2)
- 75-160 frame: `frame_beam`, `end_plate`, feet, X stops; 162-236 table: supports, `angle_bracket`, `slot_nut_at`, `table_bar`
- 238-272 workholding; 274-411 X axis: `rail_set`, `block_set`, `screw_axis`, `bk_set`, `bf_set`, `coupling_set`, `motor_set`, `nut_set`
- 413-516 gantry: `gantry_foot`, `gantry_side`, `gantry_beam`, Y rails, Y screw; 518-619 Y carriage: `carriage`, `y_adapter`, `motor_bracket`
- 621-683 Z slide: `z_plate`, `spindle_holder`, spindle; 685-872 energy chains (`chain()`, trough, tray, brackets, hanger)
- 874-915 limit sensors; 916-960 export, parts.json (motion + chains), expect()
- `fz_parts.py` custom parts in local frames (rail, block, ball screw, nut, housing, BK / BF, coupling, motor, extrusions, spindle, chain link / end, sensor); `fz_common.py` Builder (instances, names, parts.json records), `frame()`, `cut_all()` (separate tools!), hole tools; `fz_chain.py` ChainPath (fixed link count).
  The library now has most of these as catalogue families (lib_motion, cadtools.echain): use them in a rebuild.

## Decisions
- HGR20 / HGH20CA everywhere (load and size class of 1000 x 600 hobby-pro routers); rails 1300 / 820 / 500.
- SFU1605 with BK12 / BF12 (in the model: BF12 sketched with a 6001 on Ø12; the catalogue BF12 is 6000 on Ø10).
- Two X motors (gantry squareness), X screws outside the beams at Y ±530, X nuts hang under the foot plates.
- Y screw in a channel in the beam front face; the nut housing on a 16 mm adapter behind the carriage.
- Z: rails on the carriage, carriages on the Z slide; screw in a pocket of the carriage; motor on top.
- Chain brackets: countersunk M5 from inside the bracket, never a thread in the plastic flange.
- Chains: X in a trough beside the left beam, Y in a tray on the beam top, Z hanging beside the slide; fixed end
  of X / Y in the middle of the travel, link counts 25 / 19 / 15.

## Assembly order
Frame + table -> X rails, stops -> X carriages slid on from the front -> X screw units (front end plate off) and
motors -> gantry (pre-assembled: side plates, beam, Y rails + carriages, Y screw, tray) lowered onto the X
carriages and nuts -> Y carriage plate, Z rails, Z screw, motor bracket -> Z carriages from the top, Z slide
with holder -> sensors, chains (brackets bolted), spindle, workholding. Checked sequence: cad-explode
`sequence.py` (bench_out/frezka_x1000.explode.json, 91 steps).

## Checks (2026-11-29, after the engineering-table pass) and open faults
- Collisions 0 (526 thread engagements), expect 10/10, both extreme poses (0/0/0, 1000/600/150) collision free.
- attach: no misgroup / cross; floating = spindle rotor parts only (spindle bearings not modelled).
- access: 0 fasteners that can never come out (was 58), 97 need another part first (order).
- Thread audit: every screw in an own aluminium part engages >= the ČSN 02 1051 depth (2d); left: KM1 nuts on the
  steel ball screws (not an Al thread).

## Engineering tables (cadtools.strojtab), applied 2026-11-29
- `fz_common.py`: CLR / CB / TAP come from the tables (ČSN 02 1021 holes, 02 1024 counterbores t2; the M3 row has
  no t2: head + 0.4); `tap_depth(m)` = blind tapped hole in Al (02 1051). No hole sizes written by hand.
- Tapped holes deepened / screws lengthened: feet stud M12x80 through the 30 mm beam wall, stops M6x50, motor
  M5x20, gantry side M8 from below (counterbored, pocket raised to Z 300..390), Y supports M5x55 (through to the
  beam cavity), Y nut adapter M6x40 (through), holder M6x35, flag M4x12.
- Z supports on the 9 mm carriage pocket wall: through-bolts with nuts behind (BK also through the Y chain leg).
- BK spacer sleeve OD = 7201 shaft shoulder 16.5 (ČSN 02 4625); BF 6001 seat / shoulders and DIN 471 12 groove
  checked against the tables (in tolerance).
- Fixed faults (1)-(5): table bars bolted from under the supports (M6x85, counterbored, tapped bar floor);
  Y carriages at Y ±56; motor mount access holes Ø11 for all four screws; every chain bracket fastened by
  countersunk screws from inside (tapped part or nut outside); limit sensors = library SENSOR M12x80.
- Open: sensor nuts are ISO 8675 M12x1.25 (the library has no M12x1 sensor nut); edge chamfers not moved to
  the preferred series (cosmetic).

## Lessons (from building this model)
- Holes and screws made separately drifted apart: 139 collisions in the first export. Make joints in one call.
- `cut` with overlapping tools in one compound ADDS the tools: cut with separate tools (`cut_all`).
- A chamfer on a union also fills concave edges: chamfer the body before the union.
- Chains were first a path without brackets and with a varying link count: brackets at both ends, fixed count.
- Motion: nested axes need `on`; the viewer named instances after their shape (fixed in the viewer).
- Assembly was never designed: three faults found only by the disassembly plan. Run `cad4ai access` per unit.
