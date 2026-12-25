# From a change to the picture

What a person waits for after "make that window wider", measured on the container house (`benchmark/models/dum`, 3646 parts, 4608 solids),
and how fast the viewer draws it, with a section too. Always on a **copy** of the model (a run writes the model, its side files and its script).

    node page.mjs COPY/dum@V1-vnejsi.cad4ai section.js shot            frames, the section, dragging it; shot.png
    node page.mjs COPY/dum@V1-vnejsi.cad4ai --change COPY/dum.py COPY/lib_layout.py '("OKNO_POKOJ_B_JIH", "S", 1400, )\d+' 2650 2520

`serve.py` is the viewer's server with a home of its own; the page runs in a headless Chrome on the real graphics card. Set `DUM_VARIANTA=1`.
Run nothing beside it: a test suite in the background doubles every number (the first runs of 2026-12-25 showed 30 s for 9).

## By sections: `measure.mjs`
Every build leaves a time line (`viewer/cadtools/timeline.py`; `python -B timeline.py MODEL` prints the last one; 3.5 ms for the house, off:
`CAD4AI_TIMELINE=0`). `measure.mjs CASE` changes a copy in a home of its own, run by run, and prints the sections; first
`node measure.mjs cube --prepare` (once, fills the caches). `turns.py TRANSCRIPT words` splits a turn with Claude into tools and model.

3.37.0 before any change, 2026-12-25, house V1, median of 5 runs (min .. max) [s]:

| | cube | cube, page hidden, checks started | window | cold: no warm process | small model |
|---|---|---|---|---|---|
| Python starts, hands over | 0.19 | 0.20 | 0.18 | 3.77 | 0.16 |
| script builds | 4.86 | 5.39 | 6.80 | 6.33 | 0.04 |
| save (parts, shapes, meshes, manifest) | 0.69 | 0.67 | 2.71 | 0.81 | 0.02 |
| page is told | 0.05 | 0.69 | 0.05 | 0.12 | 0.08 |
| page fetches, makes, draws | 0.76 | 0.42 (no frame) | 1.07 | 0.66 | 0.03 |
| **start to picture** | **6.70** (6.1 .. 8.2) | **7.68** (6.7 .. 9.3) | **11.04** (9.8 .. 13.3) | **11.81** (9.4 .. 12.1) | **0.35** (0.31 .. 0.42) |

- "checks started" covers only the first minute of the checks: each export replaces the job of the one before, none came to its end.
- The hook passes over variants (`name@label`), so exports of the house start no checks at all; `--checks` starts the job itself.
- A real turn ("remove the cube", 102 s): tools 74.7 s, model 27.7 s; one of its two builds (20.3 s) ran with the old value.

### Known geometry is made only when somebody looks at it (`viewer/cadtools/later.py`, 2026-12-25)
Of the 4.9 s of the script only 0.4 s were its own arithmetic (sampled); the rest made, read, moved and measured shapes that came out as
before. So the script still runs whole, and an operation with known inputs gives a shape without geometry, with the digest of its result.
No bookkeeping of which function reads which parameter is needed, and no change can be missed: another value is another key. Off:
`CAD4AI_LATER=0`. Runs in turn with it on and off (`measure.mjs CASE --against CAD4AI_LATER=0`), median (min .. max) [s], start to picture:

| | runs | off | on | goal |
|---|---|---|---|---|
| cube | 5 | 6.65 (6.47 .. 8.28) | **2.83** (2.63 .. 3.16) | 3, met |
| window | 4 | 10.69 (8.73 .. 10.97) | **7.01** (6.53 .. 7.14) | 5, met in 3.41 (4.6) |
| cold | 3 | 9.62 (9.57 .. 9.63) | **7.00** (6.92 .. 7.68) | 6, met by the next section (5.6) |
| small model | 7 | 0.30 (0.26 .. 0.34) | 0.33 (0.30 .. 0.91) | 0.5, met; no difference beyond the spread |

- "Off" has the rarer garbage collection too (`runner.run`): alone 2.55 -> 2.18 s for a whole run of the cube (5 runs each, no overlap).
- What holds the window: script 3.3 (new geometry of the wall), shapes and meshes 2.0, the page 1.7. Cold: 2.7 before the script starts.
- The milling machine (1092 parts) gains nothing: 1.31 on, 1.30 off.
- After the save `expect()` loaded the whole model; it makes only the parts it names now (`core.WaitingInst`).
- An `import` inside a function costs about 3 us and the runner's tracking of imports more: none in the paths taken 40 000 times.
- **The same model?** `same.py SCRIPT FILE OLD NEW` builds a change fast and in full in two copies and compares parts, placement, colours,
  volumes, boxes, records and output. No difference on 2026-12-25: house with the cube and with `X_LIVING` 8350 -> 8290 (3531 shape files the
  same as without `later.py`), house `X_LIVING`, milling machine `BEAM_Y` and the small model against builds that remember nothing.
  With nothing remembered the files may differ in the numbering of faces (parallel booleans), the measured parts may not. Two builds that
  compute the same new operation at the same time also number differently: repeat `--exact` once.
- 291 shape files of the house have a text other than the digest they are named after, with and without `later.py`: the text depends on which
  faces a compound shares, the name on the first writing. Read and measured anew they are what the manifest says.
- Measure only on a quiet PC: another session's build made the window take 34 s. `measure.mjs` waits for less than 15 % load before each run
  and prints it. While others edit the repository, measure from a copy of `viewer/` and this folder: a changed file restarts the warm process.
- The house itself: `OKNO_POKOJ_B_JIH` up to x = 2684 ends its script (a console 0 mm long), in 3.37 too.

### After a pause the script waits for a warm process instead of being one (`cadtools/warm.py`, 3.40)
No warm process there (45 minutes without a build, a new day): the script imported CadQuery itself (2.7 s), built slower than the warm process
does (2.7 s, not 1.3) and started that one at its end. A fresh warm process is ready after 2.5 s and its first build is as fast as the next
ones (2.1 to 2.4 s a run). So the script starts it, waits (at most 8 s, then it builds on its own) and hands itself over. Old and new in
turn, two rounds of 3 runs, medians, start to picture: **7.13 and 7.03 -> 5.62 and 5.57 s** (all new runs 5.42 .. 6.14, old 6.98 .. 9.21); goal 6, met.
- The prompt hook starts the process when a script of the session's folder was built in the last 14 days (`warm.prepare`, the hook takes
  181 ms, 180 before). Claude thinks longer than 2.5 s, so the first change should cost what every change does (2.8 s); this last
  step is tested (`test_warm.py`), not timed in a real turn.
- Found on the way: after the PC was switched off, `buildd.json` still named the old process and no new one was ever started. Now it is asked
  whether that process runs.
- Not done: keeping the process alive for good (340 MB) or loading CadQuery without VTK and ezdxf (about 1 s of its import): not needed for the goal.
- To measure an older version from `git archive`, copy `viewer/vendor/` into it: it is not in git.

### A wider window: the save and the page (3.41)
3.40 and 3.41 in turn on a quiet PC, two rounds, median (min .. max) [s], start to picture; every goal is met:

| | 3.40 | 3.41 | goal |
|---|---|---|---|
| window, round 1 (4 and 5 runs) | 7.42 (7.02 .. 10.47) | **4.71** (4.57 .. 6.70) | 5 |
| window, round 2 | 7.23 (6.93 .. 15.61) | **4.57** (3.66 .. 9.28) | 5 |
| cube (4 runs) | 2.79 | 2.39 (2.08 .. 5.45) | 3 |
| after a pause (3 runs) | 5.57 | 4.98 (4.96 .. 8.03) | 6 |
| small model (5 runs) | 0.33 | 0.32 (0.27 .. 0.38) | 0.5 |

Cube, pause and small model of 3.40 are the runs above, not in turn. With another program taking 40 to 100 % of the PC the window takes 7 to 25 s in both.

What it was, each found by measuring its section, not by looking at the code:
- **Fetching, 1.3 s for 1 MB of news**: not the transfer. The first opening of a file just written costs 6 to 20 ms on Windows (most likely
  the virus scanner), and the server opened 47 new meshes one after another; 16 threads read them in a tenth. Then the pack: it names the meshes the page
  has (`native._pack`, `have`) instead of sending 21 MB. Both off: `CAD4AI_SHORT_PACK=0`.
- **Measuring, meshing, writing out new shapes, 1.7 s**: the kernel's calls keep Python's lock, 8 threads take as long as one. Two helper processes
  (`cadtools/aside.py`) do it while the script goes on; save 2.0 -> 0.5 s. Three were no faster, a lower priority neither. 150 MB each
  (630 with numpy's own threads). Off: `CAD4AI_ASIDE=0`. Same results: 3554 shapes of the house measured from their bytes give the same
  numbers; the text is the same whenever the shape read back writes the same bytes again (3606 of 3681 shapes, no exception), else the
  builder writes it; meshes on one core or many are the same bytes (3546 shapes).
- **The first picture, 0.22 s**: every update wrote the vertex colours of all parts again, which broke all merged chunks, so 3600 parts were
  drawn one by one. Colours that come out the same are left alone now, and a chunk whose parts all stayed is kept (`batchUpdate`): 0.10 s.
- Three questions to the server one after another (reference mesh, project state) go out with the first; the copy into the history waits
  half a second for the picture.

What holds the rest: the cuts of the wall, 1.2 to 1.4 s of the script, on all cores already. Tried and dropped:
- Settings of the kernel (no history, no check for inverted solids, oriented boxes): at most 8 %, within the spread.
- A cut computed aside while the script goes on: the script counts the pieces of every cut at once (`len(shape.Solids())`).
- The next cuts guessed from the last run and begun in the helpers: right in 0 of 5 cases (the consoles move, so the number of tools
  changes), and a cut from another process numbers its faces differently (4 of 5): builds would no longer be repeatable.

Traps: the live view (`live_steps`) runs in a script that is not started through the warm process and makes every shape real: measure
with `CAD4AI_LIVE=0`. Whole numbers for the width ran out (180 values), remembered cuts made runs 1.7 s faster than they are:
`measure.mjs` takes hundredths now. `same.py` builds through the warm process and says how many shapes came from the helpers; with `--exact`
one after the other, because two builds that compute the same cut at the same time number it differently. The same model on 2026-12-25:
window and `X_LIVING` (73 shapes from helpers) with `--exact`, milling machine `BEAM_Y`, small model. Meshes made from a shape and from its text may
divide a face along another diagonal (44 of 3546, in 3.40 too).

### A live change, and `change` (3.42)
"Make the window in room B 1600" on the real house, 2026-12-25, no viewer open: 34 s from the prompt to the saved model. Before the build about
6 s of tools (`where` 1.7, Read 0.2, Edit 1.5 + 1.7, a guarded build that rightly did not start 0.7), the rest Claude thinking and writing. The
build took 14.7 s, not 4.6: the first of this model with 3.39+, nothing noted yet; the same script again 1.8 s.
- `cad4ai change` edits, reads back and builds in one call: 0.35 s before the script starts (4 runs: 4.8 to 5.1 s in all, the script alone
  4.3 to 4.5 s). With `where` (0.7 s) about 1.1 s of tools instead of 6; goal 2 s. Not yet seen in a live turn, hooks not counted.

## Results 2026-12-25 (16 threads, integrated AMD graphics)

| | 3.34 | 3.35 |
|---|---|---|
| a frame with a section, fill on | 43 ms, 4706 draw calls | 9 ms, 148 |
| turning the section on | 530 ms | 151 ms |
| one step of dragging the plane | 73 ms | 33 ms |
| opening the house | 11 to 24 s | 5.5 s |
| script, nothing changed | 13 s | 5.7 s |
| script, a window wider | 15 s | 8.8 to 10.8 s (15 s the first time after a pause: the warm process starts) |
| from the save to the picture | 4 to 5 s | 1.2 to 1.4 s |
| the hook after it | 25 s, without a result | 1 s |
| script after a week of other work | 81 s | as above: its results stay |
| a model of 2 parts, script | 3.2 s | 0.2 s |

## What it was, and what did not help
- **Section**: every part's fill was an object of its own, so the merged chunks (`19-batch.js`) fell apart; and 23 000 materials got a new array for
  each step. Now one array of planes for all, and the fill is the merged mesh drawn once more. Moving the fill's depth to the plane in its
  own shader was wrong: it came through closed walls. The stencil says where a cut is seen, then one full-screen triangle writes the depth.
  Thin sheets need the near plane just before the model (`fitDepth`), else front and back of 1 mm have one depth.
- **Fresh Python**: 3 s of imports, 1.2 s of reading remembered operations: `cadtools/warm.py`, `buildd.py`.
- **The store of operations** (`speed.py`): trimmed by age alone, one night of organic shapes threw the house out. Now by size x age.
- **Bounding boxes**: asking the store for the box of a plain block cost eight times the box.
- **The page** waited for the copy of the version into the history (3500 files) and for a second Python that meshed the new shapes.
- A profile lied twice: cProfile books C calls on the wrong Python line here, and a sampling thread sees mostly calls that release the
  interpreter. Wrapping the suspects with `perf_counter` gave the truth. The garbage collector, the first suspect, takes 0.2 s (measured again later: 0.4 s).
- Splitting blobs from the index of the SQLite store: no gain (72 instead of 71 us a read).
- Collision workers read only the parts of their pairs now; the check of a changed window still takes about 60 s, nearly all of it
  distances of wall-sized parts to their hundreds of neighbours. It runs below normal priority, nobody waits for it.
