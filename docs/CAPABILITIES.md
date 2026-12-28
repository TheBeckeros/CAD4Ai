# CAD4Ai capabilities: the signpost

One page: what the plugin already does, and the one place to look. `cad4ai can <words>` searches this page, the commands,
the tables and the part library in one call; `cad4ai can --full` prints the whole inventory, built live from the sources by
`cadtools/orient.py`; a WebSearch / WebFetch in a CAD folder gets the matching entries added by the PreToolUse hook.
Detail lives in the skill named in the last column; this page only routes. `viewer/tests/test_capabilities.py` fails when a
CLI command, skill, agent or `cadtools` module is missing here, so the page cannot rot.

## 0. Orientation (the SessionStart hook gives Claude exactly this block, with live counts)
<!-- brief: start -->
CAD4Ai ORIENTATION - the CAD tools on this PC. How to design is your judgement; this says what is there to use.
- MODEL: a Python CadQuery script that puts the helpers on its path, `sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))`
  (never the versioned plugin path), imports `cadtools` and ends with `assy.export("<name>.cad4ai")`; variants
  `<name>@<label>.cad4ai`. STEP only on request. The 3D viewer and SolidCraft follow every export.
- LIBRARY, real standard sizes with their counterpart holes: `cadtools.parts` (place / cut / bolt_joint / pin_joint: fasteners, pins, keys,
  circlips, seals, bearings, gears, profiles, linear guides, ball screws, motors, energy chains), `cadtools.shaft` (a shaft from
  the list of what sits on it), `cadtools.strojtab.light`
  (engineering tables: grooves, keyseats, undercuts, bearing seats, threads, pulleys), `cadtools.sheet` (bent sheet metal
  with its flat blank), `cadtools.spring`, `.belt`, `.wood` (found for a force, a ratio, a board; drawn and moving), `cadtools.form` and `cadtools.subd` (soft and organic product shapes), `cadtools.prim`, `.routing`, `.layout`, `.echain`.
- MEASURE: `python "<CLI>" <command>` answers in short JSON; `query M "bbox P" "dist A B" "holes P" "at x,y,z"` takes many
  questions in one call. Never read files inside a .cad4ai folder as text (`summary` instead).
  Will it work: `loads M` (carries, welds, bearings), `effort M` (force to move it), `gap M "A zmax" "B zmin"` (tolerances), `guide M` (how to build it).
- AUTOMATIC: a failing script gets a diagnosis; an export gets validity, diff, expect(), collisions, what holds each part,
  screw access and motion reported back. Zero collisions does not prove that it works, and a check can be wrong too.
- PLACES: what the user selects in the viewer comes with their message ("this" = that). You point back or ask with
  `point M "PART: words" --ask`; `notes M` lists notes that still wait; answer on the pin with `note` (skill cad-annotate).
- CHANGE of an existing model, fast: `where M "window room b"` names the source lines, parameters and parts (instead of searching
  the files); then `change M WALL_T=350` or `change M lib.py:89 "old" "new"` edits, checks and builds in ONE command. The viewer shows it on export; big checks report later, do not wait for them.
- FIND: `cad4ai can <words>` (Czech or English) searches commands, tables and the part library. Syntax and conventions:
  skill cad-tools, before the first model.
<!-- brief: end -->

## 1. "I need to know something about a model" -> `cad4ai` CLI (never a throwaway CadQuery script)
| Need | Command | Skill |
|---|---|---|
| What is in it, what changed, short report | `summary`, `diff`, `after`, `check`, `report`, `variants` | cad-tools |
| Any geometry question (box, size, mass, faces, holes, distance, overlap, section, "what is at x,y,z") | `query M "bbox P" "dist A B" ...` (many per call), `dist`, `section`, `mass`, `holes`, `stack` | cad-tools |
| Collisions / clearances (kolize), fastener reach and shear | `collide`, `joints` | cad-tools |
| Does it hold, come apart, work (not only fit); a shaft that slides out of its housing, a shaft seal the wrong way round (gufero obráceně, posuvná hřídel; `cadtools/axial.py`, in `retain`) | `attach`, `access`, `retain`, `function`, `verify` | cad-tools, design-rules 4, 11, 18 |
| Point at a place on the model or ask which one is meant; notes that wait, answers on their pins (ukaž na modelu, zeptej se kde, poznámky, připomínky) | `point M "PART: words" --ask`, `notes M`, `note M PIN done "text"` (`cadtools/talk.py`, skill cad-annotate) | 
| Several designs side by side in the viewer, the user takes one and says what to keep from the others (varianty vedle sebe, návrhy na výběr, porovnat designy) | `point M --variants --say "Which?"` (viewer `appjs/27-gallery.js`) | cad-annotate |
| Where is it made: the line, parameter and parts to change for a wish in everyday words (kde to je v kódu, uprav okno, změň rozměr, find in script) | `where M "okno pokoj b"` (`cadtools/where.py`) | cad-tools |
| Change a value and build, in one command (uprav a postav, změň rozměr, edit and rebuild); nothing is built when an edit does not fit | `change M WALL_T=350`, `change M lib.py:89 "old" "new"`, several at once (`cadtools/change.py`) | cad-tools |
| Rebuilds that take a second instead of a fresh Python (rychlost, pomalý skript, warm) | by itself: `python model.py` runs in the warm process `viewer/buildd.py` once it was built before (`cadtools/warm.py`; off: `CAD4AI_WARM=0`) | cad-tools |
| A mechanism of links that closes on itself: toggle clamp, scissor lift, four bars (pákový mechanismus, čtyřkloub, nůžkový zvedák, upínka) | parts.json `"motion": {"type": "linkage", "links": [..]}` (`cadtools/linkage.py`), its pivots `parts.pin_joint` | cad-tools |
| Edit parts.json / motion.json | `set` (validated; never a json script), `partsjson`, `motion` | cad-tools |
| Script fails, or check before running | `doctor`, `lint` | cad-tools |
| New script skeleton, picture of a model | `new`, `views` | cad-tools |
| Stress, printability / millable / mouldable, best parameter (pevnost, tisk, podkos, úkos, jde to vyjmout z formy, tenké stěny, undercut, draft) | `fem`, `dfm`, `optimize` | cad-tools |
| Is a custom part really custom? Is a feature by the tables? (a washer, pin, nut or sheet in an odd size; circlip grooves, keyseats, undercuts, bearing shoulders typed from memory; design rule 21 "standard first") | `standard` (also in the after-export report; `cadtools/standard.py`; silenced by "custom_reason") | cad-tools |
| Standard part sizes, holes, keys | `std` (`std find "czech or english words"`, `std info CODE`) | cad-tools |
| A foreign part or a model without its script back as a parametric script: outlines, holes, patterns, chamfers as named sizes, run and compared with the original (cizí STEP, přepiš na parametrický, uprav cizí díl, reverse engineering, redraw) | `retrace X.step [PART]` (`cadtools/retrace.py`, `redraw.py`) | cad-tools |
| A vendor's STEP (motor, rail) / foreign STEP / STEP out | `vendor`, `convert`, `export` | cad-tools |
| Built something similar before? | `index`, `find` | cad-tools |
| Own library families | `lib` | cad-tools |
| Datasheet PDF as pictures + text | `pdf` | cad-tools |
| How does it look: a studio photograph with materials and light (fotka, render, vizualizace) | `photo M [--view=-58,14] [--look studio|dark|warm] [--finish "PART=gloss #c8442b"]` (`cadtools/photo.py`, own path tracer `trace`, no other program) | cad-form |
| CAD4Ai as a program of its own: a window without the browser around it, recent projects, no Claude session needed (aplikace, ikona na ploše, exe) | `app [M] [--shortcut]` (`cadtools/appwin.py`; `--shortcut` only when the person asks) | cad-tools |
| What it takes to build it: buy list, cut list with a cutting plan, made parts, open questions (kusovník, nákupní seznam, co mám koupit, řezný plán, výroba, BOM) | `bom M [--stock 6000] [--kerf 3] [--set 2] [--csv F] [--html F] [--lang cs]` (`cadtools/bom.py`) | cad-tools |
| In what order it goes together, sub-assemblies, what cannot be assembled; exploded view without tokens (postup montáže, rozklad, návod, exploded view) | `assembly M [--write] [--base PART]` (`cadtools/assemble.py`, kernel `_block`) | cad-explode |
| A workshop drawing of a made part: views, section, dimensions, holes, threads, title block (výkres, kóty, dílenský výkres, DXF, drawing) | `drawing M [PART ...] [--out F.svg|.dxf|.html] [--sheet A3] [--lang cs]` (`cadtools/drawing.py`) | cad-tools |
| The whole assembly on paper: item numbers, parts list, exploded picture for a manual (výkres sestavy, pozice, kusovník, návod k montáži) | `drawing M --assembly` or `--exploded` (`cadtools/asmdraw.py`) | cad-tools |
| How is each part made, can it be made as drawn, in how many set-ups, which holes to drill and tap; printed fits (vyrobitelnost, technologický postup, čím to vyrobit, soustružit, frézovat, laser, tisk, vůle u tisku, manufacturable) | `make M` (`cadtools/make.py`); after an export by itself for parts that state a `process` | cad-tools |
| One building guide of the whole design: what to buy and cut, how to make every part, assembly with pictures, keys and torques (návod na výrobu, návod k sestavení, jak to postavit, stavební návod, build guide, manual) | `guide M --lang cs` (`cadtools/guide.py`) | cad-tools |
| The work on one part step by step, a picture of every set-up (pracovní postup, technologický postup, upnutí, návodka, svěrák, routing sheet, setup sheet) | `work M PART --lang cs` (`cadtools/work.py`) | cad-tools |
| How big a weld or glue between two parts must be, and whether it holds (svar, svařenec, tloušťka svaru, koutový svar, lepený spoj, lepidlo, fillet weld, throat, glue) | `loads.json` `"joined": ["POST + BASE weld 4"]` (`cadtools/weld.py`, inside `loads M`) | cad-tools |
| A belt drive: whole teeth, exact axle distance, belt and pulleys drawn, wheels turning together (řemen, řemenový převod, ozubený řemen, klínový řemen, řemenice, délka řemene, osová vzdálenost, napínák, timing belt, V-belt, GT2, HTD, idler) | `cadtools.belt` (`cadtools/belt.py`) | cad-tools |
| Furniture and carpentry: chipboard screws, confirmats, dowels with their holes, boards sawn from whole sheets with a plan, strength of wood (nábytek, truhlařina, vrut do dřeva, konfirmát, kolík, překližka, lamino, MDF, nářezový plán desek, formátování, skříň, police, wood screw, cabinet, plywood, cutting plan) | `cadtools.wood` (`cadtools/wood.py`), families `WOODSCREW`, `CONFIRMAT`, `DOWEL` (`lib_wood`); the plan in `bom M` | cad-tools |
| Gears in mesh: they turn together with the right ratio by themselves, forces on teeth and shafts, tooth root and flank; life of ball bearings, pressure on keys (ozubená kola, převodovka, převodový poměr, pevnost zubu, životnost ložiska, otlačení pera, gearbox, tooth strength, bearing life) | `cadtools.lib_gears.gear_pair`, `cadtools/geartrain.py`, `loads M` with `"rpm"` and `"hours"` | cad-tools |
| How hard a mechanism is to move and what it does when let go: hand force, motor torque, balance of a lid or an arm with its spring (ovládací síla, moment motoru, vyvážení, spadne víko, udrží se, effort, actuation force, counterbalance) | `effort M` (`cadtools/effort.py`) | cad-tools |
| Tolerance chain between two faces, worst case and likely; bearings pinched on a shaft (rozměrový řetězec, tolerance, vůle, sevře se, axiální vůle, tolerance stack-up) | `gap M A B` (`cadtools/tolerance.py`); pinched bearings by itself after an export | cad-tools |
| See the model in its real materials while turning and moving it (skutečný vzhled, materiály, barvy, dřevo, lesk v prohlížeči, realistic view) | viewer: Display menu, look Real (`appjs/30-real.js`, `cadtools.photo.looks`); colours by parts.json `"material"` and `"finish"` | cad-form |
| A folded sheet box, cover, drawer, enclosure with lips, vents and holes, its blank (plechová krabice, rozvaděč, skříňka, víko, kryt, zásuvka, ohýbaný box, enclosure, cabinet, chassis) | `cadtools.tray` (`cadtools/tray.py`) | cad-tools |
| A gas spring and where its studs go, for a lid, flap or folding bed (plynová vzpěra, plynová pružina, víko, výklop, sklápěcí postel, gas strut, lid stay) | `cadtools.gas` (`cadtools/gas.py`) | cad-tools |
| A spring found for its forces and room, drawn, squeezed by the motion, its force in the strength check (pružina tlačná, tažná, zkrutná, tuhost, vinutá, compression, extension, torsion spring, spring rate) | `cadtools.spring` (`cadtools/spring.py`) | cad-tools |
| A snap fit that bends in, holds and does not crack, with its window (západka, zacvaknutí, klips, zaklapávací spoj, snap fit, clip, cantilever) | `cadtools.snap.hook` (`cadtools/snap.py`) | cad-tools |
| Does a motion pinch or crush a finger, hand or body (skřípnutí, bezpečnost, mezera, přimáčknutí, crushing, pinch point, safety) | `hazard M` (`cadtools/hazard.py`); after an export by itself | cad-tools |
| Does the design carry its loads: force through every contact, screw and part, the weakest link, what nothing holds (zatížení, pevnost sestavy, unese to, nosnost, šroub udrží, zlomí se, load path, strength) | `loads M` with `<name>.loads.json` (`cadtools/loads.py`); after an export by itself | cad-tools |
| Does it stand, when does it tip over: leaned on, tilted, a weight on the edge, door open or drawer out (stabilita, převrhne se, těžiště, tipping, centre of mass) | `stand M [--load PART=KG]` (`cadtools/stand.py`) | cad-tools |
| Can a real key, socket or spanner get at every screw and turn it, and fingers at buttons, knobs, handles (dostane se klíč ke šroubu, prostor pro klíč, prst, ruka, madlo, ergonomie, tool access, reach) | `reach M` (`cadtools/reach.py`, kernel `_near`; the faults come by themselves after an export) | cad-tools |
| The flat blank of a bent sheet part from its shape, also a foreign STEP (rozvin plechu, DXF na laser, unfold) | `unfold M PART [--out F.dxf]` (`cadtools/unfold.py`) | cad-tools |
| Which fits a part needs, from the bearings, pins, seals and keys on it (uložení, tolerance, k6, H7, lícování) | `fits M [PART]` (`cadtools/fits.py`); the drawing writes them in brackets until confirmed | cad-tools |
| Surface quality, form numbers | `form` (continuity, curvature, fairness, draft, metrics, render) | cad-form |
| Whole-design review | `inspect`, `review`, `scan`, `understand`, `ask`, `contract`, `hotspots`, `mutate` | cad-review |
| Friction and lessons | `self-enhance` (add, learn, review, analyze, lessons) | cad-self-enhance |
| Is CAD4Ai set up on this PC? A new PC, restoring the person's own data (nový počítač, instalace, obnova zálohy) | `setup [--fix]` (`cadtools/setupcheck.py`); a new PC: `setup/setup.ps1` does everything, `setup/backup.ps1` keeps the private backup; SessionStart says it when the setup is missing | - |
| Was this failure solved before? How is this done (a recipe)? Results of past test runs and optimisations (vyřešené chyby, postupy) | `self-enhance cases <words>`, `self-enhance solved ID`, `self-enhance recipe` (`cadtools/cases.py`; the hooks recall them by themselves) | cad-self-enhance |
| Show it in SolidCraft, its notes and selection | `sc` (show, check, notes, selection, resolve, sync, dashboard) | cad-solidcraft |
| Find in this page and the part library | `can` | this page |

## 2. "I need a part or a standard feature" -> library, never modelled by hand
- **A shaft with its bearings, hub, key and circlips** (Czech: hřídel, náboj, uložení, osazení, spojení hřídele s nábojem): `cadtools.shaft`
  (`shaft([...])`, `hub_joint(d, L)`), example in library.md. Which bearing for a load and life (životnost, únosnost): `st.bearing_for`.
- **Standard parts, 139 families** (Czech: šrouby, matice, podložky, čepy, nýty, pera, kroužky, ložiska, převody,
  ozubená kola, řetězová kola, profily, vedení, kuličkový šroub, spojka, motor)
  (`from cadtools.parts import place, cut, bolt_joint, pin_joint, drill, apply_colors`):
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
- **Organic shapes** (Czech: organický tvar, madlo, hubice, rukojeť, postava, socha, volná plocha; handle, spout, grip, figure, sculpt,
  subdivision, mesh or scan or Blender to CAD): `cadtools.subd` - a coarse cage becomes an exact solid; `Cage.tune` (the person pulls the shape in the viewer: tahat tvar myší); `skin`, `lattice` (struts melted into one body: mřížka, výplň, větvená konzola); `from_mesh`, `from_blend`,
  even walls, two-material layers, textures. `free` measures such bodies quickly. Guide: `skills/cad-form/organic.md`.
- **Big machines, frames, rows, routes** (Czech: stroj, rám, kabely, hadice, potrubí, vedení kabelů): `prim` (Builder, frames, hole cutters), `layout` (rows from anchors),
  `routing.Router` (cables, hoses, pipes), `echain` (energy chains bolted at both ends).
- **Threads**: cosmetic only (`threads`, `screws.mark_thread`): a smooth face with a pitch mark, the viewer draws the helix.
- **Recognition**: `stock` (a part that is a length of bought section: jekl, trubka, úhelník, nařezat z tyče), `same` (equal parts wherever they stand, and mirror images: a left and a right one are not "2x"; zrcadlový díl, levý a pravý kus), `alike` (a nameless part of a foreign STEP known by its shape as a standard screw, nut, washer or bearing; neznámý šroub, cizí STEP; used by every check).
- **Speed and records**: `cache` (`@cached_part`), `speed` (remembered booleans), `later` (known geometry is made only when somebody looks at it; off:
  `CAD4AI_LATER=0`), `aside` (helper processes measure and mesh new shapes beside the build; off: `CAD4AI_ASIDE=0`), `timeline` (where the time of a build went, up to the picture: `python -B timeline.py MODEL`), `live` and `live_steps` (parts and every
  geometry step appear while the script runs; setting `live.steps`: new | always | off), `expect` (design intent in the script), `params` (the UPPER_CASE parameter block), `guard`, `explain`,
  `native` (the `.cad4ai` folder format), `function_limits` (size bounds per machine type), `selfenhance` (the log).

## 3. Skills (invoke instead of improvising)
cad-tools (every model) · cad-form (looks) · cad-review (take it to done) · cad-motion (animation / kinematics, only on
request) · cad-explode (exploded view, only on request) · cad-annotate (a place the user marked) · cad-canvas
(construction canvas) · cad-solidcraft (the model in SolidCraft) · cad-self-enhance (work on the plugin itself).

## 4. Agents (the review loop, skill cad-review)
design-explainer · life-simulator · visual-critic · devils-advocate · verifier · teacher · form-critic.

## 5. What is already researched, written down (read before searching)
`docs/design-rules.md` (21 rules, each with its reason) · `docs/engineering-workflow.md` (sizing, evidence and handoff for clients
without hooks, skill `cad4ai`) · `docs/conventions.md` · `docs/working-style.md` ·
`skills/cad-solidcraft/mechanisms.md` (what SolidCraft joints can do) · `docs/research/` · `docs/senior/` (the insight
core) · `benchmark/*/README.md` (measured numbers: legpress, milling machine, house, motion speed, energy chains).

## 6. SolidCraft MCP (`mcp__solidcraft__*`) and the viewer
SolidCraft is a window onto the `.cad4ai` model; geometry is changed in the script, not through SolidCraft's tools (the
next export overwrites it). Its tools are for looking: `screenshot`, `inspect_design`, `measure`, notes, selection.
The viewer (`/CAD4Ai`) shows Checks, Compute (FEM / DFM), versions, Parameters, Settings -> Libraries / Rules / Tools.
