# From a change to the picture

What a person waits for after "make that window wider", measured on the container house (`benchmark/models/dum`, 3646 parts, 4608 solids),
and how fast the viewer draws it, with a section too. Always on a **copy** of the model (a run writes the model, its side files and its script).

    node page.mjs COPY/dum@V1-vnejsi.cad4ai section.js shot            frames, the section, dragging it; shot.png
    node page.mjs COPY/dum@V1-vnejsi.cad4ai --change COPY/dum.py COPY/lib_layout.py '("OKNO_POKOJ_B_JIH", "S", 1400, )\d+' 2650 2520

`serve.py` is the viewer's server with a home of its own; the page runs in a headless Chrome on the real graphics card. Set `DUM_VARIANTA=1`.
Run nothing beside it: a test suite in the background doubles every number (the first runs of 2026-12-25 showed 30 s for 9).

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
  interpreter. Wrapping the suspects with `perf_counter` gave the truth. The garbage collector, the first suspect, takes 0.2 s.
- Splitting blobs from the index of the SQLite store: no gain (72 instead of 71 us a read).
- Collision workers read only the parts of their pairs now; the check of a changed window still takes about 60 s, nearly all of it
  distances of wall-sized parts to their hundreds of neighbours. It runs below normal priority, nobody waits for it.
