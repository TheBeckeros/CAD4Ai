# ovladac (remote control): example of the cad-form method

## Form
Purpose / use: TV remote, held in one hand, thumb on 5 keys at the head, lies on a sofa table
Character: soft (not technical) · friendly · light · calm   -> one superellipse exponent n = 3.0, G2 main surfaces
Key sizes: L 150, W 46 head / 41 waist, H 22; L:W about 3:1; waist at 58 % of L (where the fingers close)
Parting line: z = -2 (below the equator: the top reads as one piece, the seam sits in the shadow)
Material / process: PC/ABS moulded, wall 2.0 (keys TPE)
Checks: [x] top silhouette one calm curve  [x] no G0 on the top (form continuity)  [x] keys seated on the surface
        [ ] draft on the parting faces (ends are planar after the split: 0 deg, add draft before tooling)

## Script map
- stations -> `F.Loft` (main volume, no fillet) -> `F.soft_fillet` on the two end caps -> `F.shell` (OCCT's join
  refuses the filleted loft, the per-face offset takes over) -> `F.split` at PART_Z
- keys: hole through the top shell, cap seated with `F.height_at`, collar under the shell found by rays from below

## Decisions
- 5 stations with the same n: the first version had 7 stations with n and dz changing between neighbours; the zebra
  in `cad4ai form render` showed waves on the top. Fewer stations, smooth changes -> stripes flow.

## Checks and known issues
- collisions none; `attach` reports the keys as resting on the shell only (a real remote has a rubber keypad under
  them: not modelled in this example)

## Lessons
- Softness from the stations, not from fillets: the only fillet is on the two end caps.
