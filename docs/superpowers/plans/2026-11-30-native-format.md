# Native model format (.cad4ai) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** CAD4Ai saves models as `<name>.cad4ai/` folders, every tool / hook / viewer path reads them, STEP only via Export.

**Architecture:** one new module `viewer/cadtools/native.py` owns the format (save from a `cq.Assembly` tree, load
into `core.Inst`, convert STEP, rebuild an assembly for export, build the viewer mesh pack). Everything else calls
it: `core.load` dispatches to it, a patch installed by the `cadtools` package redirects STEP exports to it, the
server builds `/api/meshcache` packs with it.

**Tech Stack:** Python 3.13, CadQuery 2.8 / OCP, numpy; viewer `app.js` (three.js); tests are scripts
`viewer/test_*.py` run as `python test_x.py [name...]`.

**Spec:** `docs/superpowers/specs/2026-11-30-native-format-design.md`

## Global Constraints

- Folder extension `.cad4ai`; layout `manifest.json`, `shapes/<h>.brep`, `mesh/<h>-<q>.bin`; `h = sha1(BREP text)[:16]`.
- Manifest keys exactly as in the spec: `format: "cad4ai"`, `v: 1`, `name`, `units: "mm"`, `saved`, `plugin`,
  `source`, `shapes{h: solids, faces, vol, area, com, bbox, face_colors}`, `instances[{name, shape, m, color, path}]`
  (`m` = 3×4 row matrix; optional per-instance `face_colors`). Readers ignore unknown keys.
- Write order: new shapes, then `manifest.json` via tmp + `os.replace`, then prune unreferenced shapes / meshes.
- Instance and solid naming = today's STEP read: leaf `node.name`; a node with own shape and children →
  `<node.name>_part` inside that node's path; several solids → `name#k`; repeated name → `name~k`; a lone shape saved
  alone → the file stem. `path` holds real assembly names (today's STEP read returns numbers for sub-assemblies).
- Side files `<name>.parts.json|.motion.json|.explode.json|.context.md` next to the folder.
- Viewer mesh: deflection 0.0015 × model box diagonal, angle 0.3 rad; pack format v1 as `packMesh` in `app.js`.
- `CAD4AI_OUT` (sandbox) is honoured inside `native.save`.
- Release 0.40.0; `test_motion.py` (fails before F0) is the only allowed failing test.

## Review Focus

1. Czech names with diacritics and spaces in folder paths (`ŠROUB M5 č.1`, `C:\Users\x\Moje modely\`) must survive save,
   load, export and the mesh pack → Task 1, Task 7 tests use such names.
2. A re-save while a reader (viewer, hook job) reads the previous version: no crash, no half model → Task 1 test.
3. Old `name.step` next to a new `name.cad4ai`: the viewer and the hook take the newer native one, tools still accept
   the STEP path → Task 6 and Task 7 tests.
4. Sandbox / preview run must never write the real model, whatever import order of the sandbox header and cadtools
   → Task 3 test (both orders).
5. Router-size model in the viewer: mesh pack built and served within a request (measured, cached per shape) →
   Task 7 slow test on the router STEP.

---

### Task 1: `native.save` / `native.load` (format core)

**Files:**
- Create: `viewer/cadtools/native.py`
- Modify: `viewer/cadtools/core.py` (`Inst.__slots__` + `fp`, `GENERIC`, walker helpers stay importable)
- Test: `viewer/test_native.py` (script style like `test_cycle_f0.py`, `TESTS = {...}`, `CAD4AI_HOME` temp)

**Interfaces:**
- Produces: `EXT = ".cad4ai"`; `is_native(path: str) -> bool` (folder with `manifest.json`, or that manifest);
  `folder_of(path: str) -> str`; `save(obj, path: str) -> str` (obj: `cq.Assembly | cq.Workplane | cq.Shape`;
  path ending `.cad4ai`, `.step` or `.stp` → `<stem>.cad4ai`; returns the folder); `read_manifest(path) -> dict`;
  `load(path) -> list[core.Inst]` (solids placed, `Inst.fp = f"{h}|{rounded m}"`, `info` from parts.json).

- [ ] **Step 1: Write the failing tests** `test_roundtrip_names`, `test_colours`, `test_dedup_and_resave`, `test_czech`

```python
def test_roundtrip_names(tmp):          # demo assembly: sub-assembly "Frame" with RAIL + 3 screws, POST (union),
    a = _demo()                         # PAIR (2 solids), node with own shape and children (ARM + TIP)
    step = _export_step(a, tmp, "demo")                     # cq export, as 0.39 did
    f = native.save(a, os.path.join(tmp, "demo.cad4ai"))
    S, N = core.load(step), native.load(f)
    assert [i.name for i in N] == [i.name for i in S]       # RAIL, RAIL_M5x16_0.., POST, PAIR#1, PAIR#2, ARM_part, TIP
    assert [i.owner for i in N] == [i.owner for i in S]
    assert N[0].path == "demo/Frame"
    for a_, b_ in zip(S, N):
        va, _, ca = core.props(a_.shape); vb, _, cb = core.props(b_.shape)
        assert abs(va - vb) < 1e-6 * max(1, va) and max(abs(x - y) for x, y in zip(ca, cb)) < 1e-6

def test_colours(tmp):                  # node colour and thread-ring face colours (apply_colors) are stored
    m = native.read_manifest(native.save(_demo(), os.path.join(tmp, "c.cad4ai")))
    rail = next(i for i in m["instances"] if i["name"] == "RAIL")
    assert rail["color"] == [0.3, 0.3, 0.35]
    screw = m["shapes"][next(i for i in m["instances"] if i["name"] == "RAIL_M5x16_0")["shape"]]
    assert screw["face_colors"] and all(len(c) == 3 for c in screw["face_colors"].values())

def test_dedup_and_resave(tmp):         # 3 screws share one shape file; re-save keeps it, prunes what is unused
    f = native.save(_demo(), os.path.join(tmp, "d.cad4ai"))
    m = native.read_manifest(f)
    assert len({i["shape"] for i in m["instances"] if i["name"].startswith("RAIL_M5")}) == 1
    assert len(os.listdir(os.path.join(f, "shapes"))) == len(m["shapes"])
    old = set(os.listdir(os.path.join(f, "shapes")))
    native.save(_demo(post_h=40), f)                         # POST changed
    new = set(os.listdir(os.path.join(f, "shapes")))
    assert len(old - new) == 1 and len(new - old) == 1
    assert native.load(f)                                    # a reader never sees a half-written model

def test_czech(tmp):
    d = os.path.join(tmp, "Moje modely"); os.makedirs(d, exist_ok=True)
    a = cq.Assembly(name="sestava"); a.add(cq.Workplane().box(5, 5, 5), name="ŠROUB M5 č.1")
    assert [i.name for i in native.load(native.save(a, os.path.join(d, "držák.cad4ai")))] == ["ŠROUB M5 č.1"]
```

- [ ] **Step 2: Run** `python viewer/test_native.py roundtrip colours dedup czech` — Expected: FAIL (`No module named 'cadtools.native'`).
- [ ] **Step 3: Implement `native.py` save / load.** Walk the `cq.Assembly` tree (node loc composed with parents'),
  leaf shapes as one compound per node, colours from `node.color` and `node._subshape_colors` mapped to face indices
  with `TopTools_IndexedMapOfShape` of the shape at identity; shape = `compound.Located(identity)` written with
  `BRepTools.Write_s` to a temp name, hashed, renamed; shape props at identity from `core.props` / `core.bbox`.
  `load` reads each shape once (dict by `h`), places with `gp_Trsf.SetValues`, expands solids with the naming rules
  of Global Constraints (shared helper with `core._load`). Writes are atomic (Global Constraints).
- [ ] **Step 4: Run** the same command — Expected: 4 × ok.
- [ ] **Step 5: Commit** `F1 task 1: native.save / native.load`.

### Task 2: STEP conversion and `core.load` dispatch

**Files:**
- Modify: `viewer/cadtools/native.py` (`from_step`), `viewer/cadtools/core.py` (`load`, `file_key`, `parts_info`),
  `viewer/cadtools/collide.py` (`fingerprint` uses `inst.fp`)
- Test: `viewer/test_native.py`

**Interfaces:**
- Consumes: Task 1 `save`, `load`, `is_native`, `folder_of`.
- Produces: `from_step(step: str) -> str` (native folder in `~/.CAD4Ai/cache/native/<sha of file_key>/`, made once per
  STEP version; counts in `native.STATS = {"converted": 0}`); `core.load(path)` accepts folder / manifest /
  `.step` / `.stp` (STL still raises); `core.file_key`
  of a folder = its manifest's stat; `collide.fingerprint(inst)` returns `inst.fp` when set.

- [ ] **Step 1: Failing tests** `test_from_step` (`core.load(step)` names equal Task 1's expected list and the
  second `core.load` of the same STEP version does not convert again: `native.STATS["converted"] == 1`),
  `test_fingerprint_free` (two saves of the same assembly → identical `fp` per instance; one moved part → only its
  `fp` differs), `test_parts_info` (`demo.parts.json` next to `demo.cad4ai` → `Inst.info["material"]`).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.** `from_step` reads with `STEPCAFControl_Reader` (names + colours, logic of `core._load` and
  `stepcolors.read_colors`: instance colour, face sub-label colours → face indices), builds the same manifest as
  `save`. `core._load` becomes `native.load(native.from_step(step))`.
- [ ] **Step 4: Run** `test_native.py` and `test_cycle_f0.py` — Expected: all ok.
- [ ] **Step 5: Commit** `F1 task 2: STEP conversion, core.load reads native`.

### Task 3: Export redirect, sandbox, expect

**Files:**
- Modify: `viewer/cadtools/__init__.py` (install the patch), `viewer/cadtools/native.py` (`install_redirect()`,
  `write_step()`), `viewer/cadtools/expect.py` (record `.cad4ai`), `viewer/cadtools/sandbox.py` (collect native outputs)
- Test: `viewer/test_native.py`

**Interfaces:**
- Produces: `install_redirect() -> None` (idempotent; wraps `cq.Assembly.save/export`, `cq.exporters.export` and
  `cadquery.occ_impl.exporters.export`, `cq.Shape.exportStep`; targets `.step/.stp/.cad4ai` → `save`, prints
  `[CAD4Ai] saved <name>.cad4ai (native model; STEP via the viewer's Export menu)`);
  `write_step(obj_or_folder, out: str) -> str` (real STEP, no redirect).

- [ ] **Step 1: Failing tests** `test_redirect_script` (a script in a temp folder that imports `cadtools.parts` and calls
  `assy.export("m.step")` and `cq.exporters.export(wp, "p.step")` → `m.cad4ai/` and `p.cad4ai/` exist, no `.step`),
  `test_sandbox_never_real` (the same script run through `sandbox.run` twice: header first / script importing
  cadtools before calling export → outputs only in the sandbox folder, the real folder's mtime unchanged),
  `test_expect_native` (`expect("RAIL").count(1)` in the script → `expect.result_file` written for the `.cad4ai`).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** (CAD4AI_OUT → `os.path.join(OUT, basename)` inside `save`).
- [ ] **Step 4: Run** `test_native.py`, `test_params_preview.py`, `test_params.py` — Expected: ok.
- [ ] **Step 5: Commit** `F1 task 3: STEP exports save native, sandbox-safe`.

### Task 4: Export from native, `cad4ai export` / `convert`, STEP fidelity

**Files:**
- Modify: `viewer/cadtools/native.py` (`to_assembly`), `viewer/export.py` (source may be `.cad4ai`),
  `viewer/cad4ai.py` (commands `export`, `convert`)
- Test: `viewer/test_native.py` (`fidelity`, slow `fidelity_router` behind argument `slow`)

**Interfaces:**
- Produces: `to_assembly(path) -> cq.Assembly` (one `cq.Shape` object per shape hash reused by its instances, nested
  assemblies by `path`, colours and face colours); `export.export(src, fmt, out, quality)` accepts a folder;
  CLI `cad4ai export M.cad4ai [--format step] [--out P]`, `cad4ai convert X.step [--out X.cad4ai]`.

- [ ] **Step 1: Failing test** `test_fidelity`: STEP from the demo assembly (0.39 path) vs STEP written by
  `cad4ai export` from its native save: equal `core.load` names and per-instance volumes; `stepcolors.read_colors`
  equal; the styled-item colour histogram equal (helper from the F0 B2 check); number of distinct shape labels
  (`Inst.key` prefixes) equal. `fidelity_router` does the same on `benchmark/frezka-project/model/frezka.py` output.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python viewer/test_native.py fidelity` and once `fidelity_router` — Expected: ok.
- [ ] **Step 5: Commit** `F1 task 4: export STEP from native, fidelity`.

### Task 5: Tools and side files on native models

**Files:**
- Modify: `viewer/cad4ai.py` (help texts `M.cad4ai`), `viewer/cadtools/report.py` (variants `@*.cad4ai`),
  `viewer/assist.py:226` (accept `.cad4ai`), `viewer/cadtools/lint.py:157-161` (export check accepts `.cad4ai`),
  `viewer/cadtools/scaffold.py:143` (template `assy.export("{name}.cad4ai")`), `viewer/cadtools/guard.py:30` and
  `viewer/server.py:466` (script finding by `"<stem>.cad4ai"`), `viewer/cadtools/views.py`, `measure.py` (paths only)
- Test: `viewer/test_native.py`

- [ ] **Step 1: Failing tests** `test_cli_after` (`cad4ai after demo.cad4ai` in a subprocess prints
  `[CAD4Ai] demo.cad4ai:` and `collisions:`), `test_summary_motion` (`summary` works; parts.json with `"motion":
  "rotate"` on `KNOB` → `demo.motion.json` written next to the folder), `test_lint_native` (a script exporting
  `.cad4ai` gets no "no export" warning), `test_new_template` (`cad4ai new` script contains `.cad4ai`).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `test_native.py`, `test_lib_motion.py`, `test_cycle_f0.py` — Expected: ok.
- [ ] **Step 5: Commit** `F1 task 5: tools on native models`.

### Task 6: Hook

**Files:**
- Modify: `viewer/cc_hook.py` (`_recent_steps` → `_recent_models`, `_is_cad_folder`, `pre`, `CAD_EXT`)
- Test: `viewer/test_cycle_f0.py` (`hook` keeps passing on STEP), `viewer/test_native.py` (`hook_native`)

**Interfaces:**
- Produces: `_recent_models(cwd: str, since: float, limit=4000) -> list[str]` (`.cad4ai` folders whose manifest mtime
  > since, and `.step/.stp` > since with no newer `.cad4ai` of the same stem; variants `@` skipped as today).

- [ ] **Step 1: Failing tests** `test_hook_native` (command writes `m.cad4ai` → report `[CAD4Ai] m.cad4ai`; old `m.step`
  touched by nobody next to it is not reported), `test_hook_read_denied` (PreToolUse Read of `m.cad4ai/manifest.json`
  → deny with `cad4ai summary`).
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** `test_native.py hook_native hook_read`,
  `test_cycle_f0.py hook` — ok. **Step 5: Commit** `F1 task 6: hook on native saves`.

### Task 7: Server: mesh pack, model detection, open, colours

**Files:**
- Modify: `viewer/cadtools/native.py` (`pack`), `viewer/server.py` (`MODEL_EXT` handling of folders, model listing
  ~520-546, `current()` ~580, variants ~772-790, `/api/open`, `/api/file`, `/api/meshcache` ~1650, `/api/stepcolors`
  ~1660, Open dialog ~1730)
- Test: `viewer/test_native.py` (`pack`, slow `pack_router`), `viewer/test_meshcache_server.py` (native case)

**Interfaces:**
- Produces: `pack(path: str) -> bytes` (pack format v1: header `{v:1, parts:[{name, path, color, fr, np, nn, ni}]}`,
  float32 positions / normals, uint32 index; one part per solid in `load` order; `path` = assembly path list;
  face ranges cover every triangle; per-shape mesh cached as `mesh/<h>-<q>.bin`); server serves it for a folder;
  `/api/stepcolors` for a folder answers `{colors, names}` from the manifest; `current()` reports `format`.

- [ ] **Step 1: Failing tests** `test_pack` (unpack in Python like `unpackMesh`: names == `load` names incl. Czech one;
  colours == manifest; every pack part's vertex box inside the instance box grown by the deflection; face ranges
  contiguous and complete), `test_server_native` (server on a temp data dir: `POST /api/open {"path": "<x.cad4ai>"}`
  → 200; `GET /api/meshcache?path=` → 200 pack; a folder `name.cad4ai` and an older `name.step` list as one model with
  the native path), `pack_router` (router native folder: pack < 20 s cold, < 1 s warm; print both).
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement** (numpy transform; meshing with `BRepMesh_IncrementalMesh` on the
  shape at identity). **Step 4: Run** `test_native.py pack server_native`, `test_meshcache_server.py`,
  `test_opened_server.py`, `test_origin_server.py` — ok. **Step 5: Commit** `F1 task 7: server serves native models`.

### Task 8: Viewer (`app.js`)

**Files:**
- Modify: `viewer/app.js` (`readStep` ~241: skip name / colour fix-ups for native; load path ~354: native →
  `readStepParts`, label `CAD4Ai (exact faces and edges)`; `meshTol` ~3981 on an `exact` flag; variants text
  `name@label.cad4ai`; Export menu enabled for native; history texts), `viewer/index.html` if texts live there

- [ ] **Step 1: Check** `node --input-type=module --check < viewer/app.js` — passes before and after.
- [ ] **Step 2: Implement.**
- [ ] **Step 3: Verify in the browser pane:** start the viewer (`.claude/launch.json` / `start-viewer.bat`), open the
  demo `.cad4ai` and the router native folder: parts tree names, colours (thread rings dark), a motion drag, Export →
  STEP; note the load time of the router (before: STEP, after: native).
- [ ] **Step 4: Commit** `F1 task 8: viewer shows native models`.

### Task 9: History, Pack and Go, parameter preview

**Files:**
- Modify: `viewer/server.py` (`snapshot_if_changed` ~730, `compress_history`, restore ~2120), `viewer/project.py`
  (`save` → Pack and Go: native folder, option `with_step`), `viewer/app.js` (button text "Pack and Go…", checkbox
  "add STEP for other CAD"), `viewer/runner.py` (preview outputs native)
- Test: `viewer/test_project_portable.py`, `viewer/test_project_save.py`, `viewer/test_native.py` (`history`)

**Interfaces:**
- Produces: history version folder with `manifest.json` + `script.py` + `meta.json` (`"hasNative": true`), shapes in
  `history/<model>/shapes/<h>.brep`; `hist_restore` rebuilds `<name>.cad4ai`; `project.save(..., with_step=False)`.

- [ ] **Step 1: Failing tests** `test_history` (two saves → two versions, shapes stored once; restore of the first
  gives its manifest back), portable test packs a native model (with and without STEP) and rebuilds it in a clean
  folder.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** those tests + `test_params_preview.py` — ok.
- [ ] **Step 5: Commit** `F1 task 9: history and Pack and Go on native models`.

### Task 10: Instructions, skills, docs, release

**Files:**
- Modify: `hooks/register.tsx` (system text: save `assy.export("<name>.cad4ai")` with cadtools imported; variants
  `<name>@<label>.cad4ai`; `/api/open` with the folder path; STEP only via Export / `cad4ai export`), `hooks/preview.test.tsx`
  if it asserts that text, `viewer/cc_hook.py` `start` text, `skills/cad-tools/SKILL.md`, `skills/cad-motion/SKILL.md`,
  `skills/cad-explode/SKILL.md`, `skills/cad-annotate/SKILL.md`, `README.md`, `docs/design-rules.md`,
  `.claude-plugin/plugin.json` + `marketplace.json` (0.40.0), `CHANGELOG.md`

- [ ] **Step 1:** `grep -rn "\.step\b"` over these files; every instruction to *save* a model names `.cad4ai`; mentions of
  STEP as input / export stay.
- [ ] **Step 2:** run the TS tests if the repo runs them (`hooks/*.test.tsx`), else `node --check` equivalents.
- [ ] **Step 3: Commit** `F1 task 10: instructions and docs for native models, 0.40.0`.

### Task 11: Full suite, benchmark, PLAN.md

- [ ] **Step 1:** every `viewer/test_*.py` → ok except `test_motion.py` (pre-existing).
- [ ] **Step 2:** `benchmark/cycle/profile_cycle.py` and `bench.py` levels: the router now saves
  `frezka_prof.cad4ai` / `frezka_dN.cad4ai` (the `.step` target is redirected), so the checks run on the folder and
  the `[T] export` marker times the native save. Then `python benchmark/frezka-project/model/bench.py --cycle` →
  note build / save / `after` times; router viewer load from Task 8.
- [ ] **Step 3:** PLAN.md: F1 checklist (R6, R9, V7 moved to F1b), diary with numbers; commit `F1: native format
  measured`.
