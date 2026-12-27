# Does the plugin change how Claude works?

`python benchmark/effect/measure.py [--projects]` reads the transcripts on this PC (about 30 s the first time, then 5) and prints
rates per 1000 tool calls for each period of versions. Only model work counts: sessions that called `cad4ai` or ran at least three
CadQuery scripts, without plugin development. A new period is one line in `CUTS`.

## Result of 2026-12-26 (frontier step F1)
Hypothesis: orientation, `can` and the solution memory (3.10) cut web searches and scratch scripts by a third. **Not confirmed.**

| per 1000 tool calls (80 % range) | until 3.9 | 3.10-3.23 | 3.24+ |
|---|---|---|---|
| sessions / tool calls | 30 / 4101 | 5 / 551 | 8 / 375 |
| web searches and pages | 16 (7-26) | 16 (0-46) | 13 (0-28) |
| throwaway scripts | 206 (167-248) | 209 (87-269) | 240 (188-282) |
| scripts in a scratch folder | 24 (19-31) | 11 (6-17) | 59 (44-74) |
| cad4ai commands | 46 (32-64) | 44 (19-57) | 64 (37-97) |
| of them library / table lookups | 2 (1-4) | 0 (0-0) | 19 (5-34) |
| tool errors | 30 (24-36) | 40 (26-68) | 24 (18-30) |
| corrections by the person | 3 (2-4) | 0 (0-0) | 11 (5-17) |

- The library is asked more since 3.24: the one difference outside the ranges that speaks for the plugin.
- Corrections and scratch-folder scripts are higher since 3.24. The tasks differ too (fitting a shape to photographs, STL files of other
  people), so neither the gain nor the loss can be put down to the version alone.
- Half of the throwaway scripts (108 of 205 since 3.10) match none of the miner's topics; those read were mostly pictures, PDF and curve
  fitting. Their number is a poor measure of the plugin; count the kinds that have a tool, before and since 3.10: `measure` 12 -> 11, `interference` 5 -> 8, `model-json` 16 -> 18, `text-edit` 83 -> 71.
- Five and eight sessions are few. Measure again with 20 sessions since 3.24; for a fair comparison of versions use the same tasks
  (`benchmark/designer/`).

## Traps
- **A count is not an effect.** `self-enhance` compared counts over a window longer than the whole history, so nearly every built idea was
  "not working". As a rate, scripted text edits went from 78 to 44 per 1000 calls although their count rose from 341 to 517.
- **A forked session copies the old one.** 16 % of all tool calls stood in two or more files, 69 % in one project. The copies keep their
  `uuid`; the miner counts each once.
- **The hook log holds two weeks** (2 MB, then one older file). "Gone" for six checks meant that the records were gone.

## Places (`places.py`, since 3.54)
How often a message carried a selection from the viewer, notes, replies on pins, Claude's questions on the model and the answers, per week.
Sessions in the plugin's own repository are left out. Before 3.54 (2026-12-27): three notes in all sessions, all sent from the Self-enhance
window, none about a model.
