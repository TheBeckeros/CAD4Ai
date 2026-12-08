# mys (computer mouse after reference.png): example of the cad-form photo workflow

## Form
Purpose / use: compact wireless mouse, palm / claw grip, right or left hand (symmetric)
Reference: reference.png (one 3/4 view from the front-left, rendered, light background)
Character: soft · friendly · light · dynamic (the red swoosh rising to the back)
Key sizes: L 100, W 60 (at 66 % of L), H 33 (hump at 66 % of L); front low and narrow, back blunt and full
Colour split: silver top (two keys + rear top), red band (a swoosh: high at the nose, lowest at 45 %, rising over the
  back), dark skirt (thin at the front, half the side height at the back)
Parting lines: key end line across at 55 % (bows forward 4 mm), key split along the middle, both 0.5 mm gaps
Material / process: ABS moulded, wheel TPE
Checks: [x] silhouette IoU >= 0.9 at the fitted camera  [x] colour regions follow the reference (dark 0.41, silver
  0.67, red 0.28 IoU)  [x] no G0 on visible seams  [x] zebra flows over the top  [ ] base edge radius (OCCT refuses
  the fillet on the cut base, skipped)

## Script map
- profiles of the length (half width, top line) -> `F.capsule` (rounded nose / tail) of `superellipse2` sections
  (domed upper half n 2.5, fuller lower half n 2.8 -> 3.6 front to back) -> flat base by `F.split`
- `F.band` by two surfaces z = f(x) -> TOP / BAND / SKIRT; keys by `F.outline_xy` + `F.prism_xy`; wheel in its own
  clearance cylinder

## Decisions (iterations against the photo, `cad4ai form compare`)
1. Hand-typed stations, uneven spacing -> waves between stations: chord-length loft + stations sampled from smooth
   profiles (`F.profile`, `F.stations`, `F.capsule`).
2. Round ends from `round_end` made a shoulder -> `F.capsule` (ellipse-quadrant envelope over the whole end).
3. Silhouette fit at 0.96 IoU came with a wrong camera (el 13 deg: a tall model seen from low): the colour regions
   decided the camera and showed the dark skirt at 5 % instead of 38 % of the picture.
4. The camera kept going low -> the model was too tall: H 37 -> 33 raised the fitted elevation and every IoU.
5. Lower half too tucked -> no visible skirt: n2 up to 3.6 at the back; the nose kept a softer lower half.
6. Critic round 1 (form-critic agent): kept - rounder, higher nose (FRONT_H 0.36, NOSE 18), fuller rear (BACK_H 0.62,
   n2 3.2), key end at 58 %, the wheel in an oval recess; reverted - its band heights (lower swoosh): colour-region
   IoU fell from 0.41 / 0.28 (dark / red) to 0.16 / 0.16. Final: silhouette 0.92, regions dark 0.40, silver 0.69,
   red 0.31 at the fitted camera az 220, el 20, perspective 4.
Remaining differences: the photo's band is narrower and higher at the nose and climbs over the rear top; the model's
band wraps the nose wider. A band edge that is a function of x only cannot climb over the rear top while staying low
on the flanks: next step would be z = f(x, y) for the band edges.

## Checks and known issues
- The keys rest on the band (no inner chassis): `attach` reports them held only by the housing; the wheel has no
  axle. Outer geometry only, as asked.

## Lessons
- One photo cannot separate height from camera elevation: use colour regions / seams (form compare) and keep the
  camera fixed once fitted.
