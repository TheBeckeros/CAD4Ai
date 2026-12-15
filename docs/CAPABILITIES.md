# CAD4Ai capabilities: the signpost (read this before you search the web or write a script)

One page: what the plugin already does, and the one place to look. Rule: **a CAD question is answered from here first**
(`cad4ai can <words>` searches this page, the commands, the tables and the part library in one call; `cad4ai can --full`
prints the whole inventory, built live from the sources by `cadtools/orient.py`; a WebSearch / WebFetch in a CAD folder
gets the matching entries added by the PreToolUse hook); the web only when nothing here covers it, and then
write the answer back into the plugin (CLAUDE.md, "What a session learns stays in the plugin").
Detail lives in the skill named in the last column; this page only routes. `viewer/tests/test_capabilities.py` fails when a
CLI command, skill, agent or `cadtools` module is missing here, so the page cannot rot.

## 0. Orientation (the SessionStart hook gives Claude exactly this block, with live counts)
<!-- brief: start -->
CAD4Ai ORIENTATION - what this plugin is and how to work with it (know this before the first step):
- Mechanical design: read docs/engineering-workflow.md before sizing. Record calculations, actual table
  lookups and checks in <model>.context.md. Run checks manually if hooks are unavailable.
- WHY IT EXISTS: so that Claude designs real products the way a senior design engineer does - parts that can be
  made, bought, assembled, serviced and that work - instead of guessing. Four principles follow from it and decide
  every doubt: (1) the PC computes, Claude decides - geometry, checks, tables and search run locally and come back as
  a few lines, so tokens go to thinking, not to measuring scripts and screenshots; (2) nothing from memory - sizes come
  from the standard-part library and the engineering tables, mechanisms from how real makers build them; (3) measured,
  then done - every claim is backed by a check (collisions, what holds each part, access, function, review); (4) what a
  session learns stays in the plugin (self-enhance), so the next one starts smarter.
- WHAT: Claude as a CAD engineer. A model is a Python CadQuery script (sizes as UPPER_CASE parameters with a comment)
  that saves a native `<name>.cad4ai` folder; the 3D viewer (/CAD4Ai, http://127.0.0.1:9770) shows it live and lets the
  person measure, cut sections, edit parameters, drag moving parts and pin notes; SolidCraft can show it too.
- THE PC DOES THE HEAVY WORK: the local CLI `python "<CLI>" <command>` answers geometry and engineering questions
  as short JSON (query, collide, holes, section, mass, fem, dfm, optimize, std, vendor, ...). Never a throwaway
  CadQuery script, never reading model files, never screenshots to measure.
- HOOKS CHECK AUTOMATICALLY: a failing script -> doctor; every export -> diff, validity, expect(), collisions,
  attach (what holds each part), access (can screws come out), motion; every script write -> lint. Read their report.
- STANDARD FIRST (docs/design-rules.md rule 21): a standard part or table feature is bought not made, proven, has
  tools and spares, reads the same on every drawing. Order: library part as is -> adapt the design to its nearest
  standard size (never invent an 8.5 x 15 washer) -> standard part modified -> custom part only with
  "custom_reason" in parts.json. Sizes too: sheet thickness, drill sizes, profiles, preferred numbers.
- NEVER MODEL BY HAND what the library has: standard parts (`cadtools.parts` place / cut / bolt_joint: screws,
  nuts, washers, pins, keys, circlips, seals, bearings, gears, profiles, HIWIN rails, ball screws, motors, energy
  chains), engineering-table features (`cadtools.strojtab.light`: grooves, keyseats, undercuts, bearing seats,
  threads, pulleys, gear pairs), bent sheet metal (`cadtools.sheet`), product form (`cadtools.form`), frames and
  machines (`cadtools.prim`), cable / hose routes (`cadtools.routing`), rows (`cadtools.layout`).
- WORKFLOW: research how real makers solve it -> `cad4ai new S.py` -> units table in `<model>.context.md` -> parts
  from the library, features from the tables -> export, read the hook report -> measure with `cad4ai query` ->
  parts.json (type, material, motion word) -> skill cad-review before calling it done -> self-enhance log.
- SKILLS: cad-tools (every model), cad-form (looks), cad-review (take it to done), cad-motion / cad-explode (only on
  request), cad-annotate (marked places), cad-canvas (sketch canvas), cad-solidcraft, cad-self-enhance (always).
- WHERE IS WHAT: `cad4ai can <words>` (Czech or English) answers "does the plugin already do this?" from the
  signpost, the commands, the tables and the part library in one call: ask it BEFORE a web search or a script (a web
  search gets the hits added automatically). `cad4ai can --full` = the whole inventory; signpost: docs/CAPABILITIES.md.
  Working ON the plugin: docs/DIRECTION.md first (north star, pillars, arc, dead ends, frontier).
<!-- brief: end -->

## 1. "I need to know something about a model" -> `cad4ai` CLI (never a throwaway CadQuery script)
| Need | Command | Skill |
|---|---|---|
| What is in it, what changed, short report | `summary`, `diff`, `after`, `check`, `report`, `variants` | cad-tools |
| Any geometry question (box, size, mass, faces, holes, distance, overlap, section, "what is at x,y,z") | `query M "bbox P" "dist A B" ...` (many per call), `dist`, `section`, `mass`, `holes`, `stack` | cad-tools |
| Collisions / clearances (kolize), fastener reach and shear | `collide`, `joints` | cad-tools |
| Does it hold, come apart, work (not only fit) | `attach`, `access`, `retain`, `function`, `verify` | cad-tools, design-rules 4, 11, 18 |
| Edit parts.json / motion.json | `set` (validated; never a json script), `partsjson`, `motion` | cad-tools |
| Script fails, or check before running | `doctor`, `lint` | cad-tools |
| New script skeleton, picture of a model | `new`, `views` | cad-tools |
| Stress, printability / millable / mouldable, best parameter | `fem`, `dfm`, `optimize` | cad-tools |
| Is a custom part really custom? Is a feature by the tables? (a washer, pin, nut or sheet in an odd size; circlip grooves, keyseats, undercuts, bearing shoulders typed from memory; design rule 21 "standard first") | `standard` (also in the after-export report; `cadtools/standard.py`; silenced by "custom_reason") | cad-tools |
| Standard part sizes, holes, keys | `std` (`std find "czech or english words"`, `std info CODE`) | cad-tools |
| A vendor's STEP (motor, rail) / foreign STEP / STEP out | `vendor`, `convert`, `export` | cad-tools |
| Built something similar before? | `index`, `find` | cad-tools |
| Own library families | `lib` | cad-tools |
| Datasheet PDF as pictures + text | `pdf` | cad-tools |
| Surface quality, form numbers | `form` (continuity, curvature, fairness, draft, metrics, render) | cad-form |
| Whole-design review | `inspect`, `review`, `scan`, `understand`, `ask`, `contract`, `hotspots`, `mutate` | cad-review |
| Friction and lessons | `self-enhance` (add, learn, review, analyze, lessons) | cad-self-enhance |
| Is CAD4Ai set up on this PC? A new PC, restoring the person's own data (nový počítač, instalace, obnova zálohy) | `setup [--fix]` (`cadtools/setupcheck.py`); a new PC: `setup/setup.ps1` does everything, `setup/backup.ps1` keeps the private backup; SessionStart says it when the setup is missing | - |
| Was this failure solved before? How is this done (a recipe)? Results of past test runs and optimisations (vyřešené chyby, postupy) | `self-enhance cases <words>`, `self-enhance solved ID`, `self-enhance recipe` (`cadtools/cases.py`; the hooks recall them by themselves) | cad-self-enhance |
| Show it in SolidCraft, its notes and selection | `sc` (show, check, notes, selection, resolve, sync, dashboard) | cad-solidcraft |
| Find in this page and the part library | `can` | this page |

## 2. "I need a part or a standard feature" -> library, never modelled by hand
- **Standard parts, 136 families** (Czech: šrouby, matice, podložky, čepy, nýty, pera, kroužky, ložiska, převody,
  ozubená kola, řetězová kola, profily, vedení, kuličkový šroub, spojka, motor)
  (`from cadtools.parts import place, cut, bolt_joint, drill, apply_colors`):
  screws `lib_screws`, nuts `lib_nuts`, washers `lib_washers`, pins and rivets `lib_pins`, keys and circlips `lib_shaft`,
  bearings `lib_bearings`, gears / racks / sprockets `lib_gears`, profiles IPE / HEA / UPN / L / RHS / ALU 4040
  `lib_profiles`, HIWIN guides, ball screws, BK/BF, couplings, energy chains, sensors, NEMA motors `lib_motion`.
  Code list and counterpart tools (clearance, tap, groove, seat): `std find`, `std info`; the generator behind them
  `std`, `famreg`, `userlib`.
- **Engineering-table features** (Czech: strojnické tabulky, zápich, drážka, pero, uložení ložiska, závit, těsnění;
  grooves, keyseats, undercuts, bearing seats, thread runouts, seals, O-rings, splines,
  pulleys, gear pairs, ...): `from cadtools.strojtab import light as st` (Czech tables, ISO, with sources; full columns in
  `strojtab/full`, `strojtab/README.md` has the table "need -> function"). Never type such a value from memory.
- **Bent sheet metal** (Czech: ohýbaný plech, ohyb, rozvin, držák; brackets, angles, channels, covers): `cadtools.sheet`, rules `sheet_rules`
  (radii, DIN 6935 flat blank, holes by a bend; design-rules 19).
- **Products that must look good** (Czech: design, tvar, plynulé plochy, křivost): `cadtools.form` (superellipse lofts, split, hero surfaces), `formcheck`,
  `formscaffold` (a mesh as a scaffold). Skill cad-form; agent form-critic.
- **Big machines, frames, rows, routes** (Czech: stroj, rám, kabely, hadice, potrubí, vedení kabelů): `prim` (Builder, frames, hole cutters), `layout` (rows from anchors),
  `routing.Router` (cables, hoses, pipes), `echain` (energy chains bolted at both ends).
- **Threads**: cosmetic only (`threads`, `screws.mark_thread`): a smooth face with a pitch mark, the viewer draws the helix.
- **Speed and records**: `cache` (`@cached_part`), `speed` (remembered booleans), `live` (parts appear while the script
  runs), `expect` (design intent in the script), `params` (the UPPER_CASE parameter block), `guard`, `explain`,
  `native` (the `.cad4ai` folder format), `function_limits` (size bounds per machine type), `selfenhance` (the log).

## 3. Skills (invoke instead of improvising)
cad-tools (every model) · cad-form (looks) · cad-review (take it to done) · cad-motion (animation / kinematics, only on
request) · cad-explode (exploded view, only on request) · cad-annotate (a place the user marked) · cad-canvas
(construction canvas) · cad-solidcraft (the model in SolidCraft) · cad-self-enhance (always, silently).

## 4. Agents (the review loop, skill cad-review)
design-explainer · life-simulator · visual-critic · devils-advocate · verifier · teacher · form-critic.

## 5. What is already researched, written down (read before searching)
`docs/design-rules.md` (20 rules, each with its reason) · `docs/conventions.md` · `docs/working-style.md` ·
`skills/cad-solidcraft/mechanisms.md` (what SolidCraft joints can do) · `docs/research/` · `docs/senior/` (the insight
core) · `benchmark/*/README.md` (measured numbers: legpress, milling machine, house, motion speed, energy chains).

## 6. SolidCraft MCP (`mcp__solidcraft__*`) and the viewer
SolidCraft is a window onto the `.cad4ai` model; geometry is changed in the script, not through SolidCraft's tools (the
next export overwrites it). Its tools are for looking: `screenshot`, `inspect_design`, `measure`, notes, selection.
The viewer (`/CAD4Ai`) shows Checks, Compute (FEM / DFM), versions, Parameters, Settings -> Libraries / Rules / Tools.
