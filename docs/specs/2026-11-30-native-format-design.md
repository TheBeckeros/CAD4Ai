# Native model format (`<model>.cad4ai/` folder) — PLAN.md phase F1

## Intent

CAD4Ai stops using STEP as its working file. A model is saved as a folder `<model>.cad4ai/` (unique exact
shapes + a manifest of placed instances); tools, hooks and the viewer read that folder; STEP is made only on
request (viewer Export menu, `cad4ai export`). Why: big assemblies must be fast to edit and check, and the saved
model must be able to carry meaning later (design journal R2, part origin R3), which STEP cannot.

Decided by the user (2026-11-30, PLAN.md R1/V9, this conversation):
- own native format like .sldprt / .ipt; **Save and Save As write only the native format; STEP only from Export**;
- the format is a **folder** `<model>.cad4ai/`; transfer to another PC by **Pack and Go** (today's project
  Save As in `viewer/project.py`, renamed and adapted);
- side files (`<model>.parts.json`, `.motion.json`, `.explode.json`, `.context.md`) **stay next to the folder**;
- **switch everything at once** (approach A below), not in stages.

Measured on the router benchmark (1129 solids, 144 unique shapes, throwaway spike):

| | STEP today | native folder |
|---|---|---|
| load for the tools | 6.9 s | 1.4 s |
| part fingerprints (diff, collision cache) | 9.8 s (props of every instance) | free (shape hash + transform) |
| size | 36 MB | 7.6 MB BREP |
| write | ~4 s STEP export | 0.8 s |
| viewer | WASM parses all 36 MB in the browser (tens of s) + server parses it again for colours | server sends ready meshes |

Volume and centre of all 1129 instances were identical after the round trip.

## Goals

1. **Save.** A model script that imports any `cadtools` module saves `<name>.cad4ai/` when it exports. Existing
   calls `assy.export("x.step")`, `assy.save("x.step")`, `cq.exporters.export(..., "x.step")`,
   `Shape.exportStep("x.step")` in such scripts write `x.cad4ai/` instead, with one printed line saying so.
   New scripts write `assy.export("<name>.cad4ai")`.
2. **Read.** Every `cad4ai` command, the hook and the viewer accept a `.cad4ai` folder. A `.step` / `.stp`
   (foreign STEP, output of a pure-CadQuery script, an old model) is converted once per file version into the
   cache and then handled exactly like a native model.
3. **Export.** The Export menu and `cad4ai export M.cad4ai --format step [--out P]` write STEP (and the other
   formats) from the native folder. The STEP is as faithful as today's: same solids, instance names,
   sub-assembly paths, part and face colours (thread rings), shape reuse (STEP instancing).
4. **Viewer.** Shows a native model without parsing STEP in the browser: the server builds the mesh pack from
   per-shape meshes. Names and colours come from the manifest (no `stepcolors` fix-ups).
5. **Everything else switched**: version history, variants `<name>@<label>.cad4ai`, `/api/open`, Open dialog,
   Pack and Go, parameter preview / sandbox runs, `cad4ai new` template, lint, the system instructions
   (`hooks/register.tsx`), skills (cad-tools, cad-motion, cad-explode, cad-annotate), README, design rules.
6. **Measured** before and after: `bench.py --cycle` and the viewer load of the router.

## Non-goals (F1)

- Content of the design journal (R2) and part origin (R3): the manifest only reserves room (`"journal"`,
  `"origin"` keys may appear later; readers ignore unknown keys).
- **Proposed split (my call, to confirm):** R6 (pair cache by relative position), R9 (foreign STEP as read-only
  context with datums) and V7 instanced drawing (`THREE.InstancedMesh`) move to a follow-up **F1b**. They build on
  this format but are separate features; F1 is already the largest change of the plugin. F1 itself shares one
  geometry per shape between its instances in the viewer where that is free, but keeps one mesh object per part.
- No change of the modelling API (cadtools families, `place`, `bolt_joint`) beyond the save call.

## Anti-goals (a failure even if it works)

- Losing anything the STEP path carries today: a part, a name, a colour, a face colour, a sub-assembly level,
  shape reuse.
- A model nobody can get out of CAD4Ai: Export must always work, and the folder stays readable without CAD4Ai
  (plain OCC BREP files + JSON).
- An existing user model (`.step` + `.parts.json` + script) that no longer opens or rebuilds.
- A sandbox / preview run that overwrites the real model (today guaranteed by `sandbox.py`).

## Approaches

- **A. Switch at once (chosen by the user).** Writer, reader, converter, export, viewer, history, hooks and
  instructions change in one release; the old STEP path remains only as the converter input. One clear rule for
  Claude and the user from day one; risk: everything must be ready before release, so the work ends with a full
  test pass and the benchmark.
- B. Staged (native written beside the STEP, tools first, viewer next, STEP switched off last): rejected by the
  user in favour of one switch.
- C. Native only as a hidden cache, STEP stays the saved file: contradicts "Save writes the native format".

## Format v1

```
<name>.cad4ai/
  manifest.json          written last (tmp + replace): the commit point of a save
  shapes/<h>.brep        one per unique shape, at identity placement; h = sha1(BREP text)[:16]
  mesh/<h>-<q>.bin       viewer mesh of shape h at quality q (written by the server on demand, may be deleted)
```

`manifest.json`:

```json
{"format": "cad4ai", "v": 1, "name": "frezka", "units": "mm", "saved": "2026-12-01T10:00:00",
 "plugin": "0.40.0", "source": {"script": "frezka.py"},
 "shapes": {"<h>": {"solids": 1, "faces": 212, "vol": 1234.5, "area": 987.6, "com": [0, 0, 5],
                    "bbox": [-5, -5, 0, 5, 5, 10], "face_colors": {"17": [0.08, 0.08, 0.09]}}},
 "instances": [{"name": "X_RAIL_L_M5x20_01", "shape": "<h>", "m": [[1,0,0,0],[0,1,0,0],[0,0,1,0]],
                "color": [0.3, 0.31, 0.33], "path": ["frezka", "X axis"]}]}
```

- An **instance** is one leaf of the assembly as today's STEP has it (a node's shape; a node with several shapes
  is one compound). `core.load` expands it into solids exactly as it does from STEP today (`name`, `name#k`,
  `name~k`, `owner`), so every tool and every name in parts / motion / explode files stays the same.
- `m` is the 3×4 placement matrix (rows), mm. `path` = names of the enclosing assemblies (what the STEP gives
  today as the instance path).
- Face colours are stored per shape, by face index in `TopExp_Explorer(FACE)` order of the BREP; an instance whose
  face colours differ from its shape's (rare) stores its own `face_colors`.
- Shape properties at identity (`vol`, `area`, `com`, `bbox`) are written with the shape, so tools get instance
  fingerprints (shape hash + rounded matrix) and placed properties (transformed centre, box of transformed
  corners) without computing them.
- Readers must accept unknown keys and newer minor additions; `v` changes only for incompatible layouts, and the
  reader keeps reading v1.
- Writing: new shapes first (`shapes/<h>.brep`, skipped when present), then `manifest.json` atomically, then
  delete shapes and meshes no longer referenced. A reader that finds a referenced shape missing retries once.

## Parts of the how

**`cadtools/native.py` (new):** `save(assy_or_shape, path)`, `load(path)`, `from_step(step_path)` (cached),
`to_assembly(path)` (for export), `pack(path, quality)` (viewer mesh pack). The STEP reader logic of
`core._load` (names, paths, `GENERIC` names) moves here, so names from a converted STEP and from a native save
are produced by one function.

**One code path for names, paths and colours:** `save` builds the XCAF document with CadQuery's own `toCAF`
(the document the STEP writer serialises today) and walks it with the same walker as `from_step` walks a STEP
read into XCAF: labels and references give names, paths, placements and shape reuse; `XCAFDoc_ColorTool` gives
instance colours and the colours of face sub-labels, mapped to face indices with `TopTools_IndexedMapOfShape`.
A single `Workplane` / `Shape` saved alone becomes a one-instance model named after the file stem, as its STEP
export is today. This makes "the same as the STEP" true by construction; the fidelity test proves it.

**Not touched:** internal STEP caches that are not models (`std.py` standard-part cache), STL models (stay as
mesh-only models), `vendor` input (a foreign STEP, read through `from_step`).

**Small places that also change** (found by grep, not exhaustive): `server.current()` uses the manifest's stat
for a folder (change detection); `assist.check_model` and `report.py` variant globbing accept `.cad4ai`;
`cc_hook._is_cad_folder` counts `.cad4ai` folders; `sandbox.py` collects native outputs; `guard.py` and
`server` script-finding match `"<stem>.cad4ai"` in sources as they match `"<stem>.step"` today.

**Redirect of exports:** installed when any `cadtools` module is imported (package `__init__`), wrapping
`cq.Assembly.save/export`, `cq.exporters.export` (both module paths, as `sandbox.py` does) and
`cq.Shape.exportStep`: a target ending `.step`/`.stp`/`.cad4ai` → `native.save(...)` to `<stem>.cad4ai`.
`CAD4AI_OUT` (sandbox / preview runs) is honoured by `native.save` itself, so the redirect can never reach the
real model whatever order the sandbox header and the cadtools patch are installed in. `export.py` and
`cad4ai export` write real STEP through an explicit bypass. `expect` records native saves as exports.

**Reader:** `core.load(path)` takes a `.cad4ai` folder, its `manifest.json`, or a STEP (→ `from_step`, cache
`~/.CAD4Ai/cache/native/<key>/`, keyed by the STEP's `file_key`). `core.file_key(folder)` = the manifest's stat.
`Inst` gains the precomputed fingerprint; `collide.fingerprint` and `digest` use it when present.
`core.parts_info`, motion / explode / parts side files: `<name>.<side>.json` next to the folder (unchanged rule
`splitext(path)[0]`).

**CLI:** every command accepts `.cad4ai` or STEP; new `cad4ai convert X.step [--out X.cad4ai]` and
`cad4ai export M.cad4ai [--format step|…] [--out P]`.

**Hook (`cc_hook.py`):** a command that wrote `<x>.cad4ai/manifest.json` (or, for a pure-CadQuery script, a
`.step`) triggers `after` on it; the F0 background job, start-time filter and delivery stay. `pre` refuses
reading anything inside a `.cad4ai` folder as text (manifest included) and points to `cad4ai summary`.

**Viewer / server:**
- A model is a `.cad4ai` folder with `manifest.json`, or `.step`/`.stp`/`.stl` (STEP: converted on open, shown
  from the converted folder). Listing, variants, `/api/open`, the Open dialog (pick the folder or its
  `manifest.json`, or a STEP) recognise it; a `.cad4ai` wins over a `.step` of the same stem.
- `/api/meshcache?path=<x.cad4ai>` returns the existing pack format v1 (`packMesh` in `app.js`) built on the
  server: per-shape meshes (BRepMesh with the deflection the browser uses today: 0.0015 × model box diagonal,
  0.3 rad), instances transformed with numpy, face ranges with face colours, names / paths / colours from the
  manifest. `app.js` then needs no STEP parsing for native models; `readStep`'s name and colour fix-ups are
  skipped for them. The exact-model label in the UI says "CAD4Ai (exact faces and edges)" and the mesh tolerance
  logic that checks `source.startsWith('STEP')` checks "exact model" instead.
- Internal field names (`info.step`, `model.info.step` in ~50 places of `app.js`) may keep meaning "the exact
  model path" with an added `format` field; renaming them is optional cleanup (builder's call).
- **History:** a version stores `manifest.json` + script + meta; shapes go to a content-addressed store per model
  (`history/<model>/shapes/<h>.brep`), so a version costs kilobytes; restore rebuilds the folder. Old versions
  holding `model.step(.gz)` still restore (converted).
- **Pack and Go** replaces today's "Save As" project: copies the `.cad4ai` folder, side files, script and local
  modules, history, notes, viewer state and the offline viewer as today; option "also add STEP for other CAD"
  (exported at packing). Plain "Save" (project state) stays. `test_project_portable.py` covers it.
- Parameter preview and other sandbox runs produce native folders in their temp folder.

**Instructions and docs:** the system text in `hooks/register.tsx` (save `<name>.cad4ai`, variants
`<name>@<label>.cad4ai`, `/api/open` with the folder path, STEP only via Export), the skills, `cad4ai new`
template, lint (export check accepts `.cad4ai`), README, `docs/design-rules.md`.

**Release:** version 0.40.0 (behaviour change), CHANGELOG, PLAN.md diary and F1 checklist.

## Tests and measurement (definition of done)

- New `viewer/test_native.py`: save/load round trip (names, owners, paths, volumes, colours, face colours of
  thread rings); STEP → native → STEP fidelity (part count, instance names, per-instance volume, sub-assembly
  paths, `stepcolors` colours, colour histogram of styled items, shape reuse); export redirect in a cadtools
  script; sandbox run never touches the real model; hook reports a native save and ignores a folder it did not
  write; mesh pack from native matches the pack from the STEP (part count, names, colours, triangle counts within
  tessellation tolerance); history save / restore; old `.step` model opens.
- Router benchmark: fidelity test on `frezka` (STEP from the 0.39 path vs STEP exported from native);
  `bench.py --cycle` before / after (expected: export ~4 → <1 s, `after` 35 → ~15 s; to be measured);
  viewer load of the router (browser pane, once before and after).
- The whole existing suite (`viewer/test_*.py`) passes, except the known `test_motion.py` failure from before F0.

## Risks

- BREP text of an identical rebuilt shape may differ → a new hash: only loses dedup and cache reuse, never
  correctness.
- Folder sync tools (OneDrive) and many small files: 144 shapes for the router is acceptable; Pack and Go is the
  transfer path.
- Viewer mesh pack built on the server must stay fast for the router (meshing 144 shapes + transforming 1129
  instances): measured in the plan; meshes are cached per shape.
- A pure-CadQuery user script keeps writing STEP: handled by conversion; the instructions steer new scripts to
  cadtools.

## Left to the builder

- Order of the work inside the plan, module boundaries beyond `cadtools/native.py`.
- Field naming in `app.js` / `/api/current` (see above).
- Open-dialog UX for picking a folder on Windows.
- Exact mesh pack building and its caching keys (as long as the pack format v1 stays).
