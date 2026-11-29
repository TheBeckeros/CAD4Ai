# frezka — CAD4Ai benchmark model

CAD4Ai project saved 2026-11-28 23:11.

Portal CNC router 1000 × 600 × 150 mm at 1:1 (threads not modelled): aluminium frame and T-slot table,
HGR20 guides, SFU1605 ball screws in BK12 / BF12 supports, four NEMA23 closed-loop steppers, a 2.2 kW spindle Ø80
and energy chains link by link. About 1100 parts, no collisions, 10 joints. Use it to test the plugin's tools
and its speed.

## Benchmark

    python model/bench.py               # builds DETAIL 1 / 2 / 3 into model/bench_out/, times build + tools
    python model/bench.py --levels 3 --warm

Each run adds one row per level to `model/bench_results.csv` (the first rows are the baseline from plugin 0.36.0),
so plugin versions can be compared. `DETAIL` (1..3) and the axis positions `X_POS / Y_POS / Z_POS` are parameters
of `model/frezka.py`.

| Folder / file | What it is |
|---|---|
| `model/` | `frezka.step` (exact B-rep), the parametric script `frezka.py`, variants and side files (`*.parts.json` part types, `*.motion.json` joints, `*.explode.json` disassembly) |
| `history/` | earlier versions kept by the viewer: the script (`script.py`) and `meta.json` of each; to go back to a version, copy its script over the one in `model/` and rebuild |
| `notes/` | notes sent to Claude from the viewer, with screenshots |
| `viewer/` | the CAD4Ai viewer with its libraries (works offline) |
| `viewer-state.json` | what the viewer shows: dimensions, saved views, paint, markers, pinned parameters, hidden parts, explode, joint positions, display and camera; applied when the project opens after a save this browser has not seen (another PC) |
| `Open model.bat` | starts the viewer on this model at http://127.0.0.1:8780/ |

## Open it

Double-click `Open model.bat`. It needs Python 3; changing parameters (Params tab) and exports also need CadQuery
(`pip install cadquery`). Without Claude everything works except sending notes, which are kept in `.viewer-data/inbox`.

## Continue with Claude

Open this folder in Claude Code and say what to change. The model is `model/frezka.step`, its source `model/frezka.py`: change parameters there and run it to re-export the STEP.
Earlier requests and their screenshots are in `notes/`.
