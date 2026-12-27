# How right is the stress in `cad4ai loads`

`python benchmark/loads/textbook.py` (about 20 s) solves simple parts with the solver `loads` uses for every part (`fem.free_body`, 15 000 voxels) and
compares the peak with the formula. Measured with 3.51 on 2026-12-27; above 1 the solver is on the safe side.

| Case | Formula [MPa] | Solver [MPa] | Ratio | Voxel [mm] | s |
|---|---|---|---|---|---|
| bar in tension | 50.0 | 51.3 | 1.03 | 0.87 | 0.5 |
| bar 10 x 10 in bending | 180.0 | 176.7 | 0.98 | 1.10 | 0.5 |
| flat bar 40 x 4 in bending | 84.4 | 78.0 | 0.92 | 1.19 | 0.8 |
| square tube 30 x 3 in bending | 45.2 | 48.1 | 1.06 | 1.03 | 2.5 |
| I beam 50 x 40 in bending | 43.8 | 46.5 | 1.06 | 1.77 | 2.5 |
| round shaft d20 in torsion (von Mises) | 110.3 | 123.4 | 1.12 | 1.36 | 0.5 |
| tube d30 x 3 in torsion (von Mises) | 110.7 | 147.2 | 1.33 | 0.98 | 1.9 |
| plate 40 wide with a hole d10 in tension | 64.5 | 69.0 | 1.07 | 1.23 | 0.6 |
| plate 40 wide with a hole d20 in tension | 86.4 | 90.4 | 1.05 | 1.21 | 0.6 |
| step 30 to 20 with radius 4 in tension | 67.5 | 78.6 | 1.16 | 1.17 | 0.6 |
| step 30 to 20 with radius 1 in tension | 97.5 | 78.6 | 0.81 | 1.17 | 0.6 |

What to take from it:
- Flat walls, bars, tubes with flat sides and holes: within 8 %.
- Round thin tubes and shafts read 12 to 33 % too high: the steps of the grid on a round wall.
- A radius smaller than the voxel reads low (R1: 19 % here, up to 40 % at a shaft shoulder): `loads` says so under every result.
- Beams and shafts are measured in their middle. Where a narrow pad presses on a thin wall the real local stress is higher than the beam formula, and
  the solver shows it (3 times at a 3 mm tube wall): spread the load as it is spread in life ("spread" in loads.json).
- The largest errors come from how a load and a support are described, not from the solver: a part held stiffer than in life reads far too strong.

Tried and dropped: cells at the edge that count only their share of material (voxelised twice as fine). The mean error went from 10.6 to 9.1 % and
the thin tube from 1.33 to 1.24, but a hole in tension from 1.07 to 0.89: the unsafe side.

Not covered: contacts and friction (`viewer/tests/test_loads.py` has the lever, the key, the hinge), prints against real broken prints, falls against a drop test.
