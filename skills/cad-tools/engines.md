# Crank, rod and piston (single-cylinder engines, pumps, compressors)

Learned on `jednovalec_250` (2026-12-15, a 249 cc motorcycle single after the Honda XR250 class: bore 73, stroke 59.5,
rod 105, crankpin 32, needle cage 32x41x17.8, pin 18). Build time 45 s, first export without a boolean failure.

## How the trade builds it (do not invent)
- **Built-up crank** for a single: two round flywheels with integral main shafts, a crankpin pressed into both
  (pin length = 2 x web thickness + rod width + side play, flush with the outer faces), a one-piece rod on a needle
  cage (K cage, rollers run directly on the hardened pin and rod bore). Split rod with cap + shells only for plain
  bearings on a one-piece crank (example `examples/klikovka`).
- Main bearings: deep-groove balls (6206 / 6306 C3), the heavier one on the primary-drive side. Inner ring against a
  hub shoulder of `st.bearing(code).shaft_shoulder_d` .. inner-ring OD; on the drive side the sprocket / gear / washer /
  nut stack clamps the inner ring; the other side holds by its press fit and the case.
- Magneto end: seal track, taper for the rotor with a Woodruff key (`DIN 6888`), fine thread. Drive end: keyed seat
  (`DIN 6885` shaft + hub tools), library sprocket and gear, `ISO 7089` washer, `ISO 8673` fine nut.
- Piston: ring belt full round (top land 4-5 mm, 1.2 / 1.2 / 2.5 grooves, groove depth 3.3 for a 73 bore, oil drain
  holes in the oil groove root at the pin sides), lands 0.15-0.3 mm under the bore, skirt 0.06 mm; slipper skirt on
  the thrust sides only, box walls carrying the pin bosses, pin-side recess below the ring belt; floating hollow pin
  with circlips (`DIN 472` + `groove` tool); valve reliefs square to the tilted valves, deepest at the outer edge.
- Three-piece oil ring (two rails + expander), Napier second ring, ring gaps staggered (30 / 150 / 250 / 290 deg),
  never over the pin or on the thrust side.

## Numbers that decide the layout (compute, do not look)
- **Flywheel vs skirt at BDC**: crank axis sits `ROD_L - STROKE/2` below the pin at BDC. Cut the piston with a
  cylinder of radius `flywheel R + 2..3 mm` about that axis: the skirt gets the real arched lower edge and the check
  holds by construction (here 2.5 mm). Flywheel radius >= crank radius + pin radius + 7..9 mm wall.
- **Balance factor** = (crank counterweight moment - rotating mass x r) / (reciprocating mass x r); rotating = cage,
  needles, rod share (rod CoG from the big end c: rotating m(L-c)/L, reciprocating m c/L). 50-60 % for a single
  without a balancer. Round flywheels are symmetric: the counterweight comes from a relief on the pin side of the
  outer faces (keep a full-thickness boss around the pin) and tungsten slugs (17.6 g/cm3) opposite. Compute it in the
  script from volumes and centres of mass and print it (here 287 g piston group, 287 g rod, 57 %).
- Rod side play 0.2 mm each side, needle radial play 0.005-0.01, pin in piston 0.0075, pin in rod 0.015.

## Checks that matter here
- `SWEEP=1 python model.py`: min distances over a full turn every 15 deg (rod-webs = side play, piston-flywheel at
  BDC, rod-piston at TDC). The export check sees one pose only.
- parts.json: crank / rod / piston each their own `subassembly` (the crank unit then moves whole even when it holds
  most of the parts); main bearings `"role": "anchor"` and a subassembly of their own ("Skrin") when the case is not
  modelled: they then stand still, and SolidCraft has a fixed part to join the crank to.
- Library gaps met here (custom with `custom_reason`): radial needle cages K (ISO 3030), piston rings (ISO 6622/6626),
  wire circlips (DIN 73130), hollow piston pins.
