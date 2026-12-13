# What a mechanism costs in SolidCraft

Measures the transfer of a model's motion into SolidCraft with energy chains riding rigidly on their carrier (A, as up
to 3.7.1) against links that roll round the bend (B, 3.8.0). Use it again for any new kind of motion in
`cadtools/sc/motion.py` (cables, belts, hoses): compare before and after, write the numbers into
`skills/cad-solidcraft/mechanisms.md`.

```
python benchmark/sc_chains/bench.py                 # headless: conversion, open, syncs, edits, motion change, save
python benchmark/sc_chains/drag.py <out>/A <out>/B  # a real mouse drag in a test window of its own
```

`bench.py` copies the model (default: the milling machine in `benchmark/frezka-project`) twice into `<temp>/cad4ai-sc-chains`
and never touches the original or the person's SolidCraft window. `drag.py` starts a SolidCraft window of its own
(own settings folder, selection mode Parts, frame profiling) and closes it at the end.

## Round 1 (2026-12-13, SolidCraft 0.62, milling machine: 3 chains, 59 links)

| | A rigid | B rolling |
|---|---|---|
| drag the gantry, median frame | 14 ms | 21 ms |
| sync after one part edited | 0.5-0.9 s | 0.7-1.1 s |
| sync, nothing changed | 0.2 s | 0.5 s |
| open the design | 2.4 s | 5.0 s |
| first conversion | 22.9 s | 31.4 s |
| motion.json changed (every joint remade) | 0.8 s | 10.2 s |
| files / joints / motion links | 40 / 10 / 0 | 93 / 128 / 177 |

Open: remaking only the joints whose rows changed would take the 10 s of a motion change down to about the time of A.
