# klikovka: single-cylinder crank mechanism 56 x 50
X = crank axis, Z = cylinder axis, saved at TDC.
## Units
Klika (rotates in 2x 6206), Ojnice (rod on crank pin shells + piston pin), Pist (slides in VALEC), Skrin (fixed, split at X=0).
## Assembly order
Shells + rod + cap on the crank -> bearings into case halves from inside -> halves over the crank, dowels, M6 ->
seals from outside -> piston, pin, DIN 472 -> cylinder from above over the rings, M8 -> keys, flywheel, washer, nut.
## Decisions
CW_R 56 = 36 % of the reciprocating mass balanced; skirt shortened at +-X for it. Bearings 0.1 mm axial play each side.
## Checks
SWEEP=1 python klikovka.py: 24 positions, no overlap (cylindrical clearances 0.03 to 0.05).
Reported but explained: dowels (case is split), shells (rod is split), bush (press fit), rod path (closed loop), pin (two bosses).
Not modelled: cylinder head, valves, spark plug, gaskets, oil drain. Strength not calculated.
