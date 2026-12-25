# How a model should be stored: many shape files against one database

Measured 2026-12-25 on `benchmark/models/dum/dum@V1-vnejsi.cad4ai` (3646 parts, 3554 unique shapes), Windows 11.

| loading all shapes, files already read once | time |
|---|---|
| text BREP, one file per shape (format v1) | 1.89 s |
| binary BREP (`BinTools`), one file per shape | 1.08 s |
| binary BREP in one SQLite file | 0.64 s |

| 400 new shapes (two rounds) | write | first read | second read |
|---|---|---|---|
| one file per shape, text or binary, any extension | 0.14-0.17 s | 2.6-3.3 s | 0.04-0.05 s |
| one SQLite file | 0.01 s | 0.005 s | not measured |

- The first read of a file just written costs about 7 ms, whatever its content. Probably the virus scanner; not verified.
  It is paid once per new file, so small changes hardly notice it and a change of 1000+ shapes pays seconds.
- Writing one changed shape: file 0.6 ms, SQLite commit 4 ms. Reading 10 shapes instead of 3554: 7 ms, against 1.9 s for all.
- Binary is not smaller (37.6 MB against 31.9 MB of text). The volumes of 300 shapes were equal after the round trip.
- Not measured: commands of the plugin on such a store, two processes writing, the mesh files, a synced (OneDrive) folder.

Again: copy a `.cad4ai` folder to `t.cad4ai` in an empty scratch folder and run there `bench_formats.py`, then
`bench_first_read.py` (it reads the binary files the first one wrote). Together under two minutes; both write only there.
