<div align="center">

# CAD4Ai

**An interactive 3D CAD workbench for Claude Code.**
Claude writes parametric CadQuery models; you inspect, measure, cut, tweak and annotate them in a real B-rep viewer
next to the chat, and your notes go straight back to Claude with the exact geometry attached.

[![Version](https://img.shields.io/badge/version-3.69.0-d97757)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-8a63d2)
![CadQuery](https://img.shields.io/badge/CadQuery-.cad4ai-4c8bf5)
![Python 3](https://img.shields.io/badge/python-3.10%2B-3776ab)

![CAD4Ai viewer with the parameters panel](docs/images/viewer.png)

</div>

## Mechanical design in AI clients

Use the full repository or the release archive **cad4ai-ai.zip** for the AI tools.
The separate **cad4ai.zip** installs the SolidCraft panel only.
Claude Code gets a short orientation and its checks through hooks. Codex can load
the bundled skills and AGENTS.md. If your client does not load project instructions,
attach [engineering-workflow.md](docs/engineering-workflow.md) as persistent instructions,
give it access to the extracted folder and specify the folder as the CAD4Ai root.
Running the tools requires a local executor and the Python dependencies. Instructions
alone cannot enforce tool execution in another client.

---

## Contents

- [Why CAD4Ai](#why-cad4ai)
- [Features](#features)
  - [3D viewer](#3d-viewer)
  - [Talking to Claude about geometry](#talking-to-claude-about-geometry)
  - [Parameters, versions and variants](#parameters-versions-and-variants)
  - [Assemblies, motion and exploded views](#assemblies-motion-and-exploded-views)
  - [Models in SolidCraft](#models-in-solidcraft)
  - [Checks and computations on your PC](#checks-and-computations-on-your-pc)
  - [Standard-part library](#standard-part-library)
  - [Construction canvas](#construction-canvas)
- [Installation](#installation)
- [Quick start](#quick-start)
- [How Claude models with CAD4Ai](#how-claude-models-with-cad4ai)
- [The `cad4ai` command line](#the-cad4ai-command-line)
- [Where data is stored](#where-data-is-stored)
- [Repository layout](#repository-layout)
- [Changelog](#changelog) · [License](#license)

## Why CAD4Ai

Language models can write good CAD code, but they cannot *see* what they built, and you cannot easily point at
"this edge here". CAD4Ai closes that loop:

1. **Claude models in plain CadQuery** and saves a native `.cad4ai` model (STEP on request). The viewer reloads by itself.
2. **You work on the real B-rep**: pick exact faces, edges and vertices, measure, section, compare versions,
   move parameter sliders.
3. **You send a note** ("chamfer this edge 2 mm", "this dimension should be 25"). Claude gets a labelled
   screenshot *and* the exact geometry of everything you selected, plus the script and parameters that drive it.
4. **Heavy checks run on your PC**, not in the model's context: collisions, validity, design-intent rules,
   FEM, manufacturability. Claude receives a few lines of JSON instead of reading geometry, which saves tokens.

## Features

### 3D viewer

Opens in a pane next to the chat (`/CAD4Ai`) or standalone in a browser. The local viewer server tessellates
`.cad4ai` models with OpenCascade and caches meshes per shape. STEP inputs are converted and cached on first open.
The browser renders the meshes with three.js and preserves the B-rep face boundaries for selection.

- **Exact selection** of faces, edges and vertices with type, size, axis and clicked point.
- **CAD-style navigation**: orbit about the point under the cursor, zoom to the cursor, grab-pan,
  view cube, saved views, orthographic and perspective modes.
- **Measure like a modern CAD**: auto mode, point–point with snapping to edge midpoints and circle centres,
  angle, Ø / R, single feature (area, length, radius), minimum distance between parts, pitch of parallel axes,
  ΔX ΔY ΔZ legs. Dimensions stay readable at any zoom and can be dragged, copied and deleted.
- **Sections**: X / Y / Z, through a face, at any angle or as a section box; drag the arrow in the view. Hatched cut faces in the
  colours of the parts, slices, parts left whole, several kept planes at once, saved cuts.
- **Analysis overlays**: wall thickness, draft angle and 3D-printing overhang, coloured on the model.
- **Paint** faces or whole parts. Notes then refer to "the purple face".
- **Colours** per face, per solid and per instance (stored in the model; a foreign STEP brings its own, read with OCCT XCAF).
- **Model tabs** at the bottom, like Inventor. Each tab keeps its own camera, and edits go to that model.
- **Dashboard beside SolidCraft**: the same page without the 3D view, in a narrow window next to SolidCraft, which draws
  the model: parts, parameters with sliders, variants, versions, notes, checks and computations. It follows the design in
  front, a part picked in one is marked in the other, and a saved parameter shows in SolidCraft. Open it with **CAD4Ai
  window** on SolidCraft's Model tab or `python viewer/cad4ai.py sc dashboard`. It loads no mesh, so a house of 3,000
  parts opens in under 2 s.
- **Export** to STEP (also with merged cylindrical / planar faces), IGES, BREP, STL, 3MF, OBJ, glTF / GLB,
  AMF and VRML.
- **Save project**: model, script, history, notes and a copy of the viewer in one folder that opens
  offline with `Open model.bat`.

<table>
<tr>
<td width="50%"><img src="docs/images/measure.png" alt="Measuring a diameter on the exact B-rep"><br><sub><b>Measure.</b> Exact Ø picked from the B-rep cylinder.</sub></td>
<td width="50%"><img src="docs/images/section.png" alt="Section through the assembly"><br><sub><b>Section.</b> A cut through the shaft axis, with filled caps and outlines.</sub></td>
</tr>
</table>

### Talking to Claude about geometry

<img src="docs/images/comment.jpg" alt="A place circled on the model with the comment beside it" width="100%">

- **Comment** (C): click a place or draw a circle round it and write what should change right there. Claude gets the parts seen in
  the circle; every pin says whether the comment still waits or Claude has it.
- **Just write "make this bigger".** What you select in the viewer goes along with your next chat message: the hole or face in
  words, the script line, the parameter behind it, and whether you mean this one or all four alike.
- **The bar under the model** names what you clicked, lets you type over its size or its parameter, and has one line for a wish.
- **Claude points back**: it marks places on the model and asks "A or B?"; a click is your answer.
- **After every change** the parts that changed light up; *Compare with before* shows new surface in green and removed in red.
- **Variants side by side**: all designs in one picture, turned together; take one and say what to keep from the others.
- **Pins are conversations**: Claude answers on the pin, you reply there. A note that still waits shows up in later chats too.
- A comment packs what you selected, circled, measured, sectioned and painted into one message (`…` chooses). It includes a screenshot with numbered labels burnt in, so Claude sees what you see.
- The **`cad-annotate` skill** maps every note back to the exact feature of the model and to the line of the
  script that creates it.
- **Quick change** (right-click): one face, the parameters that drive it and one sentence.
- **Show related parameters** (right-click): finds the parameters that drive the clicked part.

### A foreign part becomes your own

`cad4ai retrace X.step` reads a STEP without any history back into a parametric script: outline, steps, hole patterns, countersinks, chamfers
as named sizes. The script is run and compared with the original, so you know how exact it is, and what could not be read stays as it came.

### Parameters, versions and variants

- **Parameters panel**: every `UPPER_CASE = value  # comment [unit] min..max` line of the model script
  becomes a slider. Groups come from `# --- Name ---` lines, and you can search, pin and reset them.
  A warm CadQuery process rebuilds small models in about 0.2 s. A change is only a preview: the files stay as
  they are until **Save changes** (or **Save**) writes what is on screen, and **Discard** goes back.
- **Pack and Go** copies the `.cad4ai` folder, side files, script, local modules, history, notes, viewer state and an offline viewer. You can also include a STEP file for another CAD application.
- **Versions**: every rebuild or export is kept (model and script) and can be compared in 3D or restored.
- **Design variants**: save `part@A-light.cad4ai`, `part@B-ribbed.cad4ai`, … and the viewer shows a switcher.
  You pick one, and Claude continues with it.
- **Parameter sweeps** save variants from one parameter as `model@NAME=value.cad4ai`.

<img src="docs/images/variants.png" alt="Design variant switcher" width="100%">

### Assemblies, motion and exploded views

- **Parts tree** grouped by sub-assembly, part type or flat, driven by `<model>.parts.json`
  (type, standard, material, sub-assembly). You can hide, isolate, make transparent and recolour parts.
- **Automatic motion**: give a moving part one word in `parts.json` (`press`, `rotate`, `hinge`, `slide`, `crank` for a crank - rod - slider linkage, or `free` for a loose part).
  The PC then derives the axis, stroke and collision limits from the geometry and keeps `<model>.motion.json`
  in sync after every rebuild, with no AI step.
- **Motion tab**: joint sliders, Play / Pause, scrubbing and joint axes. The **`cad-motion` skill** writes
  linkages, gears and closed loops on request.
- **Exploded view and disassembly** (`cad-explode` skill, on request): a disassembly order that real parts
  can actually follow, with step list, trail lines and a clear verdict on what cannot come out.

<img src="docs/images/exploded.png" alt="Exploded view with the motion panel" width="100%">

### Models in SolidCraft

Prefer a full CAD window? `cad4ai sc show <model>.cad4ai` opens the model in
[SolidCraft](https://github.com/tangency-labs/solidcraft) (0.62 or newer). Claude keeps writing the script; every export
updates the open design while your hidden parts, colours, notes, sections, exploded views and joint positions stay.
Notes pinned there and the current selection go back to Claude. The optional panel (`solidcraft-plugin/`) changes the
script's parameters from SolidCraft, opens variants, runs the checks and sends Claude a message.

### Checks and computations on your PC

The **Checks** and **Compute** windows (tabs at the top) show what the hooks hand to Claude:

- **Collisions**: exact all-pairs B-rep check, incremental and multi-core. Thread engagements, cables and
  solids of one part are listed separately, so they are not reported as false alarms.
- **Design intent**: `expect()` rules written in the script (size, holes, pitch, mass, clearance, count,
  inside, no collisions) are checked on the saved model after every run.
- **Diff, lint and change guard**: what the rebuild changed, script warnings, and parts that changed although
  their parameters did not.
- **Voxel FEM** with the stress drawn on the model, **DFM** (thin walls, overhangs, draft, radii),
  **parameter optimisation** and **variant comparison**.
- **Form and design** (skill `cad-form`): products that have to look good are built from superellipse lofts,
  parting lines and big surfaces (`cadtools.form`), checked by numbers (`cad4ai form`: G1 / G2 edges, curvature,
  fairness, silhouettes) and by eye (Analysis tab → **Zebra** and **Curvature**), and reviewed by an independent
  `form-critic` agent.

<table>
<tr>
<td width="50%"><img src="docs/images/checks.png" alt="Checks window"><br><sub><b>Checks.</b> Collisions, expect() results, diff, lint and parts.json.</sub></td>
<td width="50%"><img src="docs/images/compute.png" alt="Compute window"><br><sub><b>Compute.</b> FEM, DFM, optimisation and variant comparison, run locally.</sub></td>
</tr>
</table>

### Senior review: the design as a whole

Zero collisions does not mean a design holds, works, can be used and makes sense. `cad4ai inspect` reads the model as
a graph of solids and reports faults grouped by cause, with the script line to fix: groups with no path to the anchor,
cuts that split or notch parts, holes with nothing through them, pipes and cables ending in the air, duplicates,
exceptions in repeated parts, tipping over. The skill `cad-review` goes further: an explainer agent says what every
unit is and why each part exists (what it cannot explain is a fault), its expectations and the life scenarios of the
intent (walk, reach, open, take apart) are measured by the PC, a visual critic looks at a full scan, a devil's
advocate argues why it will fail, a verifier keeps only what the numbers confirm - round after round, until two are
clean. Nothing in the code knows a trade; the Insight tab of the viewer shows the findings and what Claude understood.
See `docs/senior/README.md`.

**Part contracts (2.1).** Every part says what it is for - held by what and how, what it passes through, what it
connects, which zone it stays in, what it needs (power, water, drain) - mostly derived by the PC and from a type
library, the rest in `parts.json` - and geometry has to prove it (`cad4ai contract M`). The inspection catches the
faults a person sees in seconds, in any trade: unfastened parts, cables through window openings or across a
carriage's travel, hoses through beams, two systems in one hole, slivers at the end of a row, accidental 2 mm gaps,
appliances without power, drawers that hit a chair, trade rules broken (rule sets as data). No silent exemptions:
the worst cases of each are always listed. `cad4ai hotspots M` asks narrow yes/no questions on close-ups of the risk
spots, `cad4ai mutate M` seeds faults into a clean model to measure what the checks catch, `cadtools.layout` lays
rows out from their anchors and `cadtools.routing.Router` plans cables, hoses and pipes with clearances, bend radius,
zones and generated wall passages. Plan and results: `docs/design/2026-12-11-part-contracts.md`.

### Standard-part library

More than 135 families placed with one call. Screws use smooth thread cylinders in the body colour. A circular edge marks
the boundary between a partial thread and the plain shank.

| Group | Examples |
|---|---|
| Screws | ISO 4017 / 4014 / 4762 / 7380 / 10642, Torx, set screws, studs, threaded rod, self-tapping |
| Nuts and washers | ISO 4032 / 4035 / 7040, cap nuts, T-slot nuts, KM; ISO 7089 / 7090 / 7093, DIN 127, tab washers |
| Pins, keys, rings | ISO 2338 / 8752, clevis pins, rivets, DIN 6885 / 6888 keys, DIN 471 / 472 circlips |
| Seals | O-rings, DIN 3760 shaft seals, DIN 7603 sealing washers |
| Bearings | 60 / 62 / 63 / 618 / 619, angular contact, self-aligning, thrust, NU / NJ / N, tapered, HK needle |
| Transmission | Involute spur and helical gears, racks, sprockets |
| Profiles | IPE / HEA / HEB / HEM / IPN / UPN / UPE, L, RHS / SHS / CHS, flat and round bar, 40×40 aluminium |
| Motion | HIWIN HG rails and carriages (HGH / HGL / HGW, 15–65), SFU ball nuts, ball screws with machined ends, BK / BF supports, jaw couplings, energy chains, inductive sensors, NEMA steppers |

```python
from cadtools.parts import place, cut, bolt_joint, apply_colors
assy.add(place("6204-2RS", at=(45, 0, 62), up=(1, 0, 0), anchor="centre"), name="BEARING_R")
block = cut(block, "ISO 4762 M6x20", "clearance", at=(45, 42, 24))   # matching hole in the mating part
```

Each part comes with counterpart tools (clearance, tapped, counterbored and countersunk holes, keyseats,
ring grooves, bearing seats). Parts you keep modelling by hand are offered as new library families.
The table values are typed from the standards and marked *unverified*: they are fine for design, but check
them against a catalogue for production.

### Construction canvas

- **Construction canvas** (the *Plátno* tab, address `/canvas`, command `/canvas-open`, skill `cad-canvas`): an engineering whiteboard with
  QuickShape+ (held strokes turn into exact lines, circles and arcs), trim, snapping, dimensions and 9 layers.
  You send a lasso selection to Claude, answer its briefing bubbles pinned to the drawing, and accept or
  reject its proposal.

## Installation

**A new Windows PC, in one step.** `setup/setup.ps1` installs the tools (Git, Python 3.13, GitHub CLI), the Python
packages (`setup/requirements.txt`), the plugin in Claude Code and, when you have access to your private backup
repository, your own data (memory, self-enhance, own part families, history). It never overwrites a file and can run
again:

```powershell
irm https://raw.githubusercontent.com/TheBeckeros/CAD4Ai/main/setup/setup.ps1 | iex
```

`cad4ai setup` checks every piece and names the fix; the first Claude Code session says it when something is missing.
`setup/backup.ps1` collects what is not in this repository into the private backup and pushes it.

**Requirements**

- [Claude Code](https://claude.com/claude-code) (the desktop app for the viewer pane; the viewer also runs
  in any browser)
- Python 3.10+
- [CadQuery](https://cadquery.readthedocs.io/) for parameter rebuilds, exports and the local CAD tools
  (`pip install cadquery`)
- An internet connection on first start (three.js loads from a CDN; a saved project
  bundles them for offline use)

**Install the plugin from GitHub**

```bash
claude plugin marketplace add TheBeckeros/CAD4Ai
claude plugin install CAD4Ai@CAD4Ai --scope user
```

or from a local clone:

```bash
git clone https://github.com/TheBeckeros/CAD4Ai.git
claude plugin marketplace add ./CAD4Ai
claude plugin install CAD4Ai@CAD4Ai --scope user
```

**Run the viewer without Claude** (Windows):

```bat
viewer\start-viewer.bat "C:\path\to\model.cad4ai"
```

or anywhere: `python viewer/server.py --port 8766 --data ~/.cad4ai-viewer --open model.cad4ai`.

## Quick start

1. Ask Claude for a part: *"Model a bearing block for a 6204 bearing on a 220 × 100 base plate, M6 screws."*
2. Type `/CAD4Ai` to open the viewer. It reloads by itself after every export.
3. Press **Comment**, click a face or circle a place, write *"make this 5 mm thicker"* and press **Send to Claude now** (or it goes with your next chat message).
4. Move a slider in **Params** to try sizes yourself, or open **Checks** to see collisions and `expect()` results.
5. When the design is settled, ask for motion, an exploded view or a drawing.

## How Claude models with CAD4Ai

In a CAD session Claude also gets a short [working style](docs/working-style.md): real mechanisms, question proposals, match the
checks to the change, ask before deleting. Your own instructions win; the viewer's Settings switch it off.

The plugin gives Claude a small set of conventions, so models stay editable in the viewer:

```python
# --- Bearing blocks ---
AXIS_H = 50.0   # shaft axis height above the base top [mm] 35..120
BLOCK_T = 24.0  # bearing block thickness along the shaft [mm] 16..40

assy = cq.Assembly(name="shaft_unit")            # unique, stable part names
assy.add(block(), name="BLOCK_L", color=...)
apply_colors(assy); assy.export("shaft_unit.cad4ai")

expect("BASE_PLATE").size(220, 100, 12)          # design intent, checked after every run
expect.no_collisions()
```

- **Native `.cad4ai` model** (a folder) by default; an old `.export("x.step")` in a model script writes `x.cad4ai` too (`CAD4AI_STEP=1` turns that off). STEP and other formats come from the viewer's Export menu or `cad4ai export M.cad4ai --format step`; a foreign STEP still opens everywhere (`cad4ai convert X.step`).
- **Parameters** as `UPPER_CASE` lines with a unit and range, grouped with `# --- Group ---`.
- **Assemblies** with `cq.Assembly`, nested sub-assemblies and `<model>.parts.json` next to the `.cad4ai` folder.
- **Threads**: external thread at the nominal diameter, tapped holes at a real tap-drill size
  (M6 → 5.0), so the overlap is a known thread engagement, not a collision.
- **Token economy**: motion files, exploded views and drawings only when you ask for them.

## The `cad4ai` command line

`python viewer/cad4ai.py <command>` returns short JSON. Claude uses it instead of writing its own analysis
scripts, and it works on its own as well.

| Command | What it does |
|---|---|
| `summary M.cad4ai` | Parts, sizes, mass and hole patterns with PCD / pitch |
| `diff M.cad4ai` | What the last rebuild changed |
| `collide M.cad4ai` | Exact collisions and clearances between all part pairs |
| `holes`, `dist`, `section`, `mass` | Feature queries, distances, SVG sections, mass properties |
| `verify M.cad4ai --level 2/3` | Validity, collisions, dimensions; level 3 adds walls, mass and FEM |
| `doctor S.py` | Why a script fails, and the largest fillet radius that still works |
| `lint S.py` | Script warnings (duplicate names, `hole(5)` for M5, missing units…) |
| `std "ISO 4762 M5x16"`, `std hole M5` | Standard parts, holes and tap drills |
| `fem`, `dfm`, `optimize` | Voxel FEM, manufacturability, parameter optimisation |
| `views M.cad4ai` | One labelled 4-view image |
| `form metrics\|continuity\|curvature\|fairness\|draft\|render M.cad4ai` | Form review (skill cad-form): "still a box?" numbers, G1 / G2 class of every edge, radii and dents, curve fairness, draft, a sheet with silhouettes and zebra |
| `form silhouette M --ref outline.png`, `form sections concept.stl --fit` | Outline against a reference picture; loft stations from a concept mesh |
| `form compare M --ref photo.png` | The model in the photo's camera (fitted), side by side, silhouette and colour-region match: model a product after a picture |
| `find "bearing housing"` | Search your earlier CadQuery scripts |
| `attach M.cad4ai` | What holds every part, and does it move with what holds it |
| `access M.cad4ai` | Can every screw and nut come out along its axis (design fault or assembly order) |
| `retain M.cad4ai` | Is every bearing, circlip, spacer, hub held both ways and fittable; angular pairs opposed; set screws on the shaft |
| `stack M.cad4ai PART` | Every part on the axis of PART: position along it, inner and outer radius |
| `new model.py` | Script skeleton with parameters, assembly, export and `expect()` |

Hooks run the important ones automatically: `doctor` when a script fails, `lint` after a script is written,
and diff / validity / collisions / `expect()` after every model export.

## Where data is stored

This folder holds only the app; working on models never writes into it. The viewer server keeps it that way:
session data aimed here is redirected to `~/.CAD4Ai/sessions`, leftovers are moved there at start, and no
`__pycache__` is written.

| What | Where |
|---|---|
| Models, design variants (`name@label.cad4ai`), side files (`.parts.json`, `.motion.json`, `.explode.json`, `.context.md`) | next to the model |
| Versions of every model (model + script per rebuild or export; older versions compressed), trimmed to *Settings → Versions kept per model* | `~/.CAD4Ai/history/<model key>/` |
| App settings | `~/.CAD4Ai/settings.json` |
| Results of the local CAD tools (digests, collisions, FEM…), trimmed to 2 GB / 60 days | `~/.CAD4Ai/cache/` |
| Stable copy of the helpers for model scripts (`sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))`) | `~/.CAD4Ai/lib/` |
| Own standard-part families | `~/.CAD4Ai/library/families/` |
| Notes for Claude and their screenshots | the Claude session's folder, `<session cwd>/.CAD4Ai/s-xxx/` (a chat opened in the app folder itself uses `~/.CAD4Ai/sessions/<app>/s-xxx/`) |
| Open model tabs, pinned parameters, dimensions, paint | the browser (local storage) |

`CAD4AI_HOME` moves `~/.CAD4Ai` elsewhere. Version histories left in older session folders are moved to
`~/.CAD4Ai/history` when the viewer starts, and empty session folders older than 30 days are removed.

## Repository layout

```
.claude-plugin/   plugin and marketplace manifests
hooks/            Claude Code hooks and the viewer pane mod (register.tsx)
skills/           cad-annotate, cad-tools, cad-form, cad-motion, cad-explode, cad-canvas, cad-review, cad-solidcraft
agents/           form-critic (skill cad-form); design-explainer, life-simulator, visual-critic, devils-advocate,
                  verifier, teacher (skill cad-review)
commands/         /cad-open and /canvas-open: open the viewer or the canvas in the browser pane, with the tablet address
viewer/           viewer server (server.py), web app (viewer.html, app.js), construction canvas,
                  cad4ai.py CLI, the warm check process (checkd.py), the cadtools package
                  (checks, FEM, library, motion…) and start-viewer.bat (starts the viewer without Claude)
viewer/tests/     the Python and JavaScript tests (run from CI)
solidcraft-plugin/ the CAD4Ai panel for SolidCraft (Rust source, package, cad4ai.zip to install)
types/            TypeScript types for the mod
docs/             CAPABILITIES.md (the signpost and the orientation Claude gets), conventions.md (conventions for
                  model scripts and files), design-rules.md (rules for detailed models), working-style.md,
                  design/ (specs and plans of bigger changes, e.g. design/2026-12-11-part-contracts.md),
                  senior/ (the insight core), research/, images/ (screenshots used in this README)
examples/         one model per folder, folder = script name: knihovna (every library family), klikovka (crank),
                  mys, ovladac, plochy (cad-form), krabicka, krabice_stoh, plech
benchmark/        models/ (big models only: frezka - 1:1 portal router ~1100 parts with bench.py; legpress - leg
                  press, 575 solids; dum - container house ~2000 parts; each the newest version + one zaloha/),
                  faults/ (51 built-in design faults incl. the classes T1-T9 and whether the checks catch them;
                  baseline.json for the CI check), cycle/, motion_speed/, sc_chains/ (measuring scripts + README)
```

Keep it lean (checked by `viewer/tests/test_repo_hygiene.py`): `benchmark/` and `examples/` hold models and the
scripts that measure them, never project documents, calculations or drawings, and per model only the newest version
plus one backup.

Tests (CI runs the same):

```bash
python viewer/tests/run_all.py                                   # every viewer/tests/test_*.py and the node tests, one line per file
claude plugin test                                               # the hooks (hooks/*.test.tsx) in the environment of Claude Code
python benchmark/faults/run_faults.py --check --no-log           # the fault benchmark: exit code 1 on a regression (see baseline.json)
```

The Python tests are scripts (each file runs itself), not pytest modules. `tsconfig.json` extends a host base config
(`.claude-plugin/types/tsconfig.json`) that is not part of this repository, so an editor reports it missing in a clean checkout;
`claude plugin test` and `claude plugin validate` do not need it. Python: tested on 3.12 (CI) and 3.13; CadQuery and NumPy are
not pinned (CI installs the current releases).

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE) © TheBeckeros
