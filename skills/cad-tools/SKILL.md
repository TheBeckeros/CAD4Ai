---
name: cad-tools
description: Use whenever you work on a CAD model (STEP, CadQuery script) and would otherwise write a check/measure script, look at a screenshot, debug a failing fillet/boolean, look up standard part sizes, compute stress/deflection, wall thickness, optimise a parameter, or look for a similar part built before. The cad4ai CLI does it locally and returns a few lines of JSON.
---

# cad4ai: local CAD tools (save tokens, spend PC power)

For mechanical design, first read [the engineering workflow](../../docs/engineering-workflow.md).
Apply it before sizing, during modelling and at handoff, including in clients without hooks.

Keep modelling natively: a Python CadQuery script that saves the native model `<name>.cad4ai` (a folder; `assy.export("<name>.cad4ai")` with `cadtools` imported; an old `.export("x.step")` in such a script writes `x.cad4ai` too, `CAD4AI_STEP=1` turns that off). STEP only on request: the viewer's Export menu or `cad4ai export M.cad4ai [--format step] [--out P]`; a foreign STEP is still accepted everywhere (`cad4ai convert X.step` makes a native copy). Every `cad4ai` command takes a `.cad4ai` folder or a STEP. Never read files inside a `.cad4ai` folder as text (the hook denies it): use `cad4ai summary`. Design variants: `<name>@<label>.cad4ai` in one folder. These tools only check and help.

## Signpost: ask the plugin before the web (always)
`docs/CAPABILITIES.md` is one page of what the plugin already does (CLI, library, tables, sheet metal, form, routing,
skills, agents, researched notes). `cad4ai can <words>` (Czech or English) greps it and the part library in one call.
Search the web or write a script only when it finds nothing, and then keep the answer in the plugin.

## Self-enhance log (always, silently)
Log every friction (failed op, fired check, user correction, wrong assumption) with `cad4ai self-enhance add` and run
`cad4ai self-enhance review` at the end of a larger task; propose systemic fixes. See skill `cad-self-enhance`.

## Working style (always, the user's own instructions win)
Research how real manufacturers do it before modelling a machine; question proposals and bring your own measured idea; match
the checks to the size of the change; never delete models or notes without a yes; a fault is an example of a class. The
SessionStart note carries these rules in a CAD folder; in a new, empty folder read `docs/working-style.md` in the plugin
folder before the first model. Skip this section when `~/.CAD4Ai/settings.json` has `"work.style": false`.

## Detailed design: it must fit, hold, move and come apart (always)
A detailed model is a product someone builds and services, not a picture. Full rules with reasons:
`docs/design-rules.md` in the plugin folder. The short version:
1. **Units before geometry.** Write the table first into `<model>.context.md` (below): unit, name prefix, what
   carries it, its interfaces (bolted / sliding / rotating / flexible), from which side it is fitted.
2. **Every part has a holder**: a screw, a clamp, a pin, a press fit, a weld. Nothing floats; nothing
   touches only "by luck". Flexible parts (energy chains, cables, hoses) are bolted at BOTH ends: fixed end to the
   carrier, moving end to the moving part (`cadtools.echain`).
3. **Every fastener as a joint**: holes in all parts of the stack (clearance / tapped / counterbore) and the
   screw placed in the same call (`bolt_joint`, library `cut` tools), never a screw placed on its own.
4. **Assemblable and serviceable**: every screw can be put in and taken out along its axis (head room,
   tool room, no lip or rail in the way); every part can be fitted in some order; rail carriages only slide
   on / off a rail end; a part between two others needs a split or an open side. `cad4ai access` checks screws.
5. **Manufacturable**: inner radii a cutter can make, walls that hold, holes reachable (`cad4ai dfm`).
6. **Moves with what holds it**: motion groups follow the holders (`cad4ai attach`). Nested axes chain with
   `on`; a part with its own joint never sits in another part's `with`.
7. **Purchased parts from the library** (HIWIN rails / carriages, ball screws, BK / BF, couplings, energy
   chains, sensors, motors, bearings, fasteners): real catalogue sizes, not shapes made up.
8. **Check per unit, not at the end**: export, then collisions + `attach` + `access` + `retain` after every unit;
   build the extreme positions of every axis once and check them too.
9. **0 collisions is not "it works"**: for every rotating support walk shaft -> inner ring -> balls -> outer
   ring -> housing: what holds each link left / right, from which side it goes in. Circlip = groove with
   `edge_min` beyond it (`strojtab.circlip`), fixed / floating bearing on purpose, seats open from one side,
   angular pairs opposed, set screws on a shaft flat, KM + MB with a keyway, nut thread up to the journal.
   `cad4ai retain` (loose / groove / mount / tandem / setscrew), `cad4ai stack M.cad4ai PART` (the axis as a table).
10. **Threads, external and internal**: one smooth face marked with its pitch, only where the thread is; the
   viewer draws a helix. No grooves, no rings. Library parts and `tap` tools mark it; own ones
   `screws.mark_thread(body, (r, z0, z1, P))`, `drill(.., P=pitch)`. Mark last (a cut through the face loses it).
11. **Measured, then "done"**: never write "OK" without a measurement; verify each fix the way the fault was
   found; a warning (floating, 0.05 gap, unexpected change) is a fault until explained; look at close-ups of
   the critical details (`cad4ai views --highlight`). Functional reviews: strongest model, high effort.

## The model carries its own record: `<model>.context.md`
Next to the script, kept up to date whenever the structure changes (max ~80 lines). Later sessions read it
before the script. Sections:
- **Units**: the table of rule 1 (unit, prefix, carrier, interfaces, fitted from).
- **Script map**: what each function / module builds, line ranges.
- **Decisions**: sizes and choices with their reason (why HGR20, why the screw sits there).
- **Assembly order**: the sequence in a few lines (also what `sequence.py` of cad-explode checks).
- **Checks and known issues**: last results of collide / attach / access / expect; open faults with their fix.
- **Lessons**: what went wrong while building this model and the rule that prevents it next time.

## Writing a model script
- New model: `cad4ai new model.py` writes a skeleton (parameter block, assembly, export, imports below).
- Import the helpers from the stable copy, never from the plugin folder (its path has a version in it):
  `import os, sys; sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))`.
- Parameters stay plain numbers with a comment (`HOLE = 5.5  # clearance M5 [mm] 3..20`); a computed value
  (`hole("M5")[...]`) is not editable in the viewer - look the number up with `cad4ai std hole M5` instead.
- At the end of the script state the intent; it is checked on the saved model after every run:
  ```python
  from cadtools.expect import expect
  expect("plate").size(100, 60, 5).holes(4, d=5.5, pitch=(80, 40)).mass(max=300)
  expect("shaft", "bearing").clearance(min=0)     # min/max distance, negative = overlap
  expect("bolt").count(4); expect("lid").inside(zmax=120); expect.no_collisions()
  expect("SVORKA_").count(4)                      # name ending "_" = prefix: not SROUB_SVORKA_1
  expect(r"^Y_.*BLK", match="regex").count(4)     # match= "prefix" | "exact" | "regex"
  ```
  Write expect() lines for every dimension or relation the user asked for. A FAIL means the model is wrong
  even though the script ran. Size/hole/mass/clearance rules run at the end of the script (only the named
  parts are measured); `no_collisions()` is checked by the hook after the export (all cores, incremental).
  A name that is not an exact part name reports the parts it caught (`[3 parts: ...]`): check that list.
- `import cadtools` at the top, beside cadquery: from then on every cut, fuse, sweep, fillet, chamfer, shell and bounding
  box is remembered by the geometry of its inputs, so a rebuild computes only what the change touches (a house of 3646
  parts: 168 s -> ~25 s). Imported late, it remembers nothing of what was built before. A rebuild is still slow: look for
  the script's own Python loops over all parts or routes (compare boxes first), not for another cache.
- `@cached_part` (from cadtools.cache) on functions that build a finished part: unchanged parts load from
  disk in milliseconds on the next run (key = source + arguments + every global/parameter they use, and the
  content of files the part reads: an imported STEP / BREP / DXF or a parameter file opened with open()).
- Threads (convention, always): screw / stud / external thread = NOMINAL diameter (M4 -> 4.0); tapped hole /
  nut / internal thread = TAP DRILL hole (M4 -> 3.3, `tap_drill("M4")`), always a real drill bit size
  (M3 2.5, M4 3.3, M5 4.2, M6 5.0, M8 6.8, M10 8.5, M12 10.2; fine `tap_drill("M10x1.25")` 8.8), never a
  computed minor diameter such as 4.134; lint warns about one. Their overlap is then an expected
  thread engagement, not a collision. Clearance holes: `cad4ai std hole M4` (4.5). Name screws with their size
  (`SROUB_M4x12`, `ISO 4762 M4x12`) so the check knows the thread.
- `part("ISO 4762 M5x16")`, `tap_drill`, `nominal` from cadtools.std instead of typed numbers.
- A part that has to look good (consumer product, housing people hold or see, soft / organic / freeform form):
  skill **cad-form** first. Proportions before radii, softness in the main surfaces (`from cadtools import form as F`:
  `F.Loft` of superellipse stations, `F.shell`, `F.split`, `F.hero_surface`, `F.height_at`), fillets last; check with
  `cad4ai form metrics|continuity|curvature|fairness|draft|render M`. Never a box with fillets for such a part.
- Bent sheet metal (brackets, angles, channels, Z, covers bent from a strip): `from cadtools import sheet`;
  `p = sheet.Sheet([(x, y), ...], t=3, width=30, material="S235", side=+1)` (one face through the virtual sharps),
  `p.hole(seg, u, d, v)`, `.slot`, `.rect`, `.corners(R)`, `.relief(bend, v0, v1)`; `p.shape(frame=(o, x, y))` = the
  part 1:1 with real radii, `p.flat_shape()` / `p.dxf(path)` = blank by DIN 6935, `p.info()` into parts.json. Never
  two boxes with a sharp corner. Rules and reasons: design-rules section 19; `[sheet]` lines in the output are rule
  violations to fix (min radius, min flange, hole next to a bend). `sheet.nest_check(inner, k, outer, k)` for a bent
  part lying in the bend of another. The lint warns on bracket / hanger functions built from boxes joined at corners.
- `cad4ai joints M` (also inside `function` and the export hook): screw reach (tip engages nothing), single shear on a
  hinge pin, bolts crushing hollow sections - design-rules 18.
- Engineering-table features (strojtab, Czech engineering tables / ČSN, ISO): never type a groove, seat or
  clearance from memory. `from cadtools.strojtab import light as st`, then one call per feature:
  `st.circlip(d)` (groove Ø/width, edge distance), `st.key(d, length)` (keyseat t / hub t1), `st.undercut(d)`,
  `st.bearing("6204"|"7206"|"NU208"|"30208", undercut="F")` (B, shaft/housing shoulder Ø, fillet max),
  `st.thread("M8")` / `st.tapped_hole("M8", 12)` (runouts, drill depth), `st.screw_hole("M8", "socket")`
  (hole + counterbore), `st.stud_hole`, `st.wrench_space(13)`, `st.shaft_seal(d)`, `st.o_ring`, `st.pin`,
  `st.cotter`, `st.spline`, `st.vbelt_pulley`, `st.sprocket("08B", z)`, `st.edge(x)`,
  `st.profile("IPE 200"|"L 50x5"|"JEKL 40x20x2"|"TR 38x2")` + `st.profile_bar(code, length)` for frames,
  `st.sheet(t)`, `st.screw_length(23)`, `st.nut(.., "castle"|"lock")`, `st.e_clip`, `st.rivet`,
  `st.feather_key`, `st.gear_pair(m, z1, z2)` (aw, da, df), `st.bevel_pair`, `st.worm_pair`,
  `st.timing_pulley`, `st.rope_sheave`, `st.disc_spring`, `st.tr_thread`, `st.pipe_thread`; CadQuery cutters
  `st.cut_circlip_groove`, `st.keyseat_cutter`, `st.undercut_cutter`, `st.screw_hole_cutter`.
  Table values win over generic gaps; a size not in a table raises NotInTable (pick a standard size).
  All columns, sources and known misprints: cadtools.strojtab.full, `python -m cadtools.strojtab.validate`.
- Library parts preserve standard geometry and thread lengths. Screw threads use a smooth cylinder at the
  nominal diameter. Call `apply_colors(assy)` before export to apply family colours, seals, inserts and
  balls. Threads need no colours: the viewer draws the helix on the marked faces (rule 10).
- Conventions in full (files, variants, assemblies, parts.json, parameters, what not to build): `docs/conventions.md`.
- parts.json: missing entries are added automatically after each export (type, standard, subassembly);
  write only what cannot be guessed (material, special types).
- Moving parts: put one word in parts.json while modelling, nothing else:
  `"BTN_": {"motion": "press"}`, `"KNOB": {"motion": "rotate"}`, `"LID": {"motion": "hinge"}`,
  `"DRAWER": {"motion": "slide"}`, `"BALL": {"motion": "free"}` for a loose part held by nothing (keys are name
  prefixes, so one line covers all buttons). Only parts that move against the rest of the product in use:
  never screws, nuts, rivets, pins, welded or fixed parts; a door's screws go in its `"with"` list.
  Crank - rod - slider (engine, pump, press): `"CRANK": {"motion": {"type": "crank", "rod": "ROD", "slider": "PISTON"}}`;
  give each of the three its own `subassembly` so pins, rings, bolts, flywheel move along. Parts are linked for dragging;
  never write an animation with a model ("make it work" means links, not an animation).
  In the viewer the user drags a part along its joint (left button) and turns a free part (right button).
  The PC derives axis, pivot, stroke and limits from the geometry and writes `<model>.motion.json` after every
  rebuild (also when the user changes a parameter in the viewer): no motion file to write, no tokens.
  Optional overrides in a dict: `axis` ("X"/"-Z"/[x,y,z]), `origin`, `range` [min,max], `travel`, `max`, `on`
  (carrier part), `drive` {"part", "ratio"}, `group`. The hook prints the derived joints in one line; check it.
  Doors and lids: `"with": ["DOOR_"]` carries the leaf, lock, screws, seal (or give them the door's own
  `subassembly`); `"home": 80` when the model is saved open; `"pin": "HINGE_PIN"` only if the axis comes out
  wrong (it is found from the knuckle bore on the fixed pin). Buttons: put `press` on the cap, not the switch.
  All solids of one part (`KNOB#1`, `KNOB#2`) move as one joint.
  Stacked axes (portal: gantry X carries carriage Y carries slide Z): every axis its own `slide` key with
  `"on": "<carrier part>"` and a `with` that does NOT reach a part that has its own joint (the hook warns:
  such a joint is dropped). Energy chains: `parts.json` top level `"chains": [spec]` from `cadtools.echain`
  (`lay_chain` returns the spec); the viewer re-lays the links and bends the cables when the axis moves.

## Standard parts: never model them, one call from the library (cadtools.parts)
```python
from cadtools.parts import place, cut, bolt_joint, drill, apply_colors
s = place("DIN 933 M8x30", at=(10, 0, 8))              # any code, ISO / DIN synonyms; head seated on the point
b = place("6204-2RS", at=(0, 0, 30), up=(1, 0, 0))     # any axis; anchor= picks the point (std info lists them)
beam = place("IPE 200", at=(0, 0, 0), up=(1, 0, 0), L=1500)   # keyword args go to the family
shaft = cut(shaft, "DIN 6885 A 8x7x40", "shaft", at=(0, 0, 20), up=(0, 0, 1))  # counterpart tools:
shaft = cut(shaft, "DIN 471 20", "groove", at=(0, 0, 35))      #  screws clearance|tap|cbore|csk, keys shaft|hub,
body = cut(body, "ISO 4032 M5", "pocket_open", at=(0, 0, 4))   #  nuts pocket|pocket_open (0.2 mm play, open to +Z),
j = bolt_joint("M6", grip=12, at=(-25, 0, 12))         #  circlips groove, seals housing, bearings *_seat
plate = j.cut(plate, "clearance"); j.add_to(assy, "J1")
apply_colors(assy); assy.export("m.cad4ai")
```
Library (136 families, `cad4ai std find "<Czech or English words>"` gives the code, `std info CODE` the
dimensions, anchors, tools, source): Šrouby - hex 4017/4014/fine 8765/8676/HV 14399-4/flange 4162, socket
4762/7984/10642/7380, slotted 1207/1580/2009/2010, cross 7045/7046, Torx 14580/14583/14581, square DIN 478/479,
wing DIN 316, eye DIN 580, shoulder 7379, set screws 4026-4029 / 4766, 7434-7436, studs DIN 938/939/835/940,
rod DIN 976, self-tapping 7049/7050/1479 (ST4.2x16). Matice - 4032/4035/4033, fine 8673/8675, HV, nyloc
7040/985/10512, all-metal 7042, cap DIN 1587/917, square 557/562, flange 6923, wing 315, coupling 6334,
T-slot 508, KM. Podložky - 7089/7090/7092/7093, HV DIN 6916, spring DIN 127, tooth 6797/6798, tab 93/463/432,
MB, taper 434/435, timber 436/440. Čepy - 2338/8734/8735, taper 2339, spring 8752/13337, grooved 8740,
rivets 1051/661/15977, clevis 2341 A/B, split pin 1234, fork DIN 71752. Pera DIN 6885 A/B/C, Woodruff 6888.
Kroužky DIN 471/472/6799. Těsnění O-ring, DIN 3760, DIN 7603. Profily IPE/HEA/HEB/HEM/IPN/UPN/UPE, L, RHS/SHS/
CHS, FL, KR, ICUSTOM, ALU 4040. Ložiska 60/62/63/618/619/6xx (-2RS/-2Z), 72/73 B, 12/22, 511/512, NU/NJ/N,
302/303/322, HK. Převody GEAR m z b d [beta x] (involute), RACK, SPROCKET 08B-1 z17; gear_pair() in
cadtools.lib_gears. Values are "unverified" (typed from general knowledge; profiles checked by kg/m): fine
for design, say so when the user needs exact catalogue values.
Pohony (catalogue values, lib_motion): linear guides HIWIN HGR15..65 (`HGR20x1000`, `HGR20T` bottom mount,
tool `tap`) and carriages `HGH20CA/HA`, `HGL25CA`, `HGW25CC/CA/CB/HC` (placed in the rail's frame, tool
`clearance`); ball screw nuts `SFU1605` (1205..3210, tools `housing_bore`, `flange_tap`); shafts
`BALLSCREW 1605x600 BK12-BF12` (ends machined for the supports); supports `BK10..40`, `BF10..40` (tool
`base_tap`); couplings `JAW D25L30 10x8`; energy chains `ECHAIN 40x28 P33` (`END F` / `END M` brackets;
whole chains with `cadtools.echain.lay_chain`); sensors `SENSOR M12x60`; motors `NEMA23 x76` (flange relief
for the screw heads).

## Standard first (design rules, rule 21) and growing the library
- Why the library exists: standard and catalogue parts are bought not made, proven, have tools and spares and read
  the same on every drawing. Order: library part as is -> adapt the design to its nearest standard size (never an
  invented 8.5 x 15 washer) -> standard part modified -> custom part only with `"custom_reason"` in parts.json.
  The same for features and sizes: `strojtab` grooves, keyseats, undercuts, bearing seats, thread runouts, tapped
  depths; sheet thickness `st.sheet`, real drills, profile series. The `standard` check after an export names custom
  parts and hand-typed features that match a standard.
- A family belongs in the library only when it is standardised or a real maker's catalogue part, used widely, with a
  source for its sizes; a part of one project stays in that project (a shape repeated in one model is not a
  candidate until a second model uses it). Prefer more sizes in a standard family over a new family.
- After an export the hook may report `[library] candidate '<title>' ...`: parts the library lacks (profiles,
  rails, hinges, springs...) or a custom shape used in 2 models. If it qualifies by the rule above, ask the user ONCE,
  in one short question, whether to create that library family; then `cad4ai lib accept "<id>"` (writes a skeleton
  ~/.CAD4Ai/library/families/<id>.py) or `cad4ai lib dismiss "<id>"`. Do not ask again for the same id.
- Filling a family: put the sizes the user uses into FAMILY["rows"] with the real source of the values
  (catalogue, drawing; status "unverified" until checked), write dims() and part() in the library
  convention (main axis local +Z, bottom at Z=0). It is then found by place()/part()/std info and listed
  in the viewer's Settings -> Libraries tab. `cad4ai lib families` lists own families.
- The viewer shows everything, so point the user there instead of explaining it in chat: Window tabs at the
  top - Checks (collisions with "show", expect(), diff, lint, unexpected changes, parts.json editor, hook
  log), Compute (FEM / DFM with results drawn on the model, optimisation, variant comparison), System
  (versions, CLAUDE.md, retro log, script search); Settings dialog - presets, libraries with 3D preview,
  candidates, rules, tools, skills & hooks, data.

## Hooks (automatic, nothing to call)
- Script run fails -> doctor result arrives with the tool output: failing line, cause, a value that works.
  Apply it instead of guessing.
- A .cad4ai (or .step) changed -> diff, validity, expect() results, collisions, unexpected changes (parts that changed
  although the parameters driving them did not). Models changed by the viewer or the user between commands are
  not checked here. A big model whose checks take longer than ~25 s: the hook says they go on in the
  background and the report comes with a later command (marked "background check of an earlier export";
  "outdated" if the model changed since). Do not wait for it or rerun the checks by hand.
  Not counted as collisions (listed apart): solids of one
  part overlapping each other, cables/straps/hoses, a thread engagement (screw at nominal diameter in a
  tap-drill hole or nut). A screw through material with no hole, or in a hole smaller than the tap drill, IS reported. This covers the "always run the collision check" rule: no own check needed.
- A CadQuery script was written/edited -> lint warnings (duplicate names, fillet without selector,
  hole(5) for M5, parameters without comment/unit, unused parameters).

## Commands

Run `python "<CAD4Ai>/viewer/cad4ai.py" <command> ...` (the SessionStart note gives the exact path).
Prefer these over writing your own analysis scripts, reading model files, or screenshots.
Results are cached per file version, so repeating a call is free.

Reach for these at the moment they fit (they were never called in 38 CAD sessions, while throwaway scripts did their job):
- About to `place()` a part in a script just to see its size: `std CODE` gives `envelope` (box in the place() frame).
- The user asks for weight, centre of gravity or "how heavy": `mass M.cad4ai` (materials from parts.json). Its
  `warnings` name parts whose material the density table lacks (counted as steel: fix the name). Freeform volumes
  are checked against the mesh and integrated exactly when OCCT's default is off by 1 %+; errors under ~1 % remain -
  how exact it is and why: `benchmark/mass_accuracy/README.md`.
- A part will be printed, milled or moulded: `dfm M.cad4ai PART --process ...` before saying done.
- You are trying values of a parameter by hand (rebuild, look, change): `optimize S.py --vary P=a..b ...`.
- A vendor sent a STEP (motor, rail, gearbox): `vendor V.step` for its envelope, mounting holes and shafts;
  a foreign STEP to work on: `convert X.step`.
- Variants were exported (`<name>@<label>`): `variants M` compares them in one table.
- A written summary for someone else: `report M.cad4ai`. Parts list for parts.json by hand: `partsjson M.cad4ai`.
- A PDF (data sheet, drawing) and no poppler on the PC: `pdf FILE --pages 1-3` gives PNG pages and their text.
- A hollow tube or rectangular profile in a script: `cadtools.prim.tube(p0, p1, w, h, t)`; a cap or plug inside a
  solid bar is a collision, the hook says so.

| Need | Command |
|---|---|
| What is in the model (parts, sizes, mass, hole patterns with PCD/pitch) | `summary M.cad4ai` (`--json`, `--full`) |
| What my rebuild changed | `diff M.cad4ai` (the hook already reports this after a Bash run that saves a model) |
| Collisions / clearances (all pairs, all cores) | `collide M.cad4ai --limit 0.5` |
| Holes, shafts, planes of one part | `holes M.cad4ai PART` (planes: outward normal `n`, `d` = n·p, `dev` = flatness; flat B-spline faces of foreign STEPs count, `surface: bspline`) |
| **Any geometry question** (box, size, volume, mass, centre, faces by selector, holes, distance, overlap volume, section, which part is at a point, biggest parts) | `query M.cad4ai "bbox P" "dist A B" "overlap A B" "faces P >Z" "holes P" "section P Z=120" "at x,y,z" "largest 5"`: many questions, one model load, globs (`G_*`) allowed. **Never import the STEP in a throwaway CadQuery script to measure it.** |
| Distance between parts, section, mass | `dist M.cad4ai A B`, `section M.cad4ai "Z=20"` (writes SVG), `mass M.cad4ai` |
| Set a parts.json / motion.json field | `set M.cad4ai parts PART type=fastener standard="ISO 4017 M5x16"`, `set M.cad4ai motion PREFIX motion=hinge` (validated, atomic; `PART key=` removes the key). Never a load-edit-dump json script. |
| CLAUDE.md change mode 2 / 3 | `verify M.cad4ai --level 2` / `--level 3 [--fem "part=P fix=xmin load=xmax=0,0,-100"]` |
| Check a script before running | `lint S.py [--info]` |
| Fill parts.json | `partsjson M.cad4ai` (also automatic) |
| Script fails (fillet, chamfer, boolean, shell...) | `doctor S.py`: failing line, category, largest radius that works, whether removing the line helps. **Run it before trying fixes by hand.** |
| Standard parts | `std "ISO 4762 M5x16"`, `std hole M5`, `std key 30`, `std 6204`, `std NEMA17`, `std list` |
| Purchased part from a vendor STEP | `vendor V.step`: envelope, mounting faces, hole patterns, shafts |
| Stress / deflection | `fem M.cad4ai PART --fix hole:6.6 --load "zmax=0,0,-200" [--material al]` |
| Manufacturability | `dfm M.cad4ai PART --process print|mill|mould` |
| What holds every part, does it move with its holder | `attach M.cad4ai` (floating / misgroup / cross); after every export, any size. A catalogue / layout sheet: `"layout": "catalog"` in parts.json |
| Does the design hold, work and make sense as a whole | `inspect M.cad4ai --level 1 [--images]` (faults by cause with the script line to fix; level 0 runs after every export); `ask M "holds X"`; the whole loop with agents: skill `cad-review` |
| What each part is for and whether geometry proves it | `contract M [--faults]` (parts.json `kind`, `held_by`, `through`, `connects`, `within`, `needs`, `medium`, `gap`, `service`; type library `cadtools/insight/library.py`); checked by `inspect --level 1` (classes T1-T9) |
| Risk spots with a yes/no question each | `hotspots M [--images] [--top 12]` -> `<model>.insight/hotspots.md` for the visual-critic (narrow mode) |
| Do the checks catch faults in THIS model | `mutate M [--classes T1,T5,T6,E,T7,T8]` (seeded faults on copies, catch rate per class) |
| A row of boards / tiles / battens / balusters | `from cadtools.layout import layout, even, check_pieces` - from the anchors, no sliver (`layout(span, module, anchors, min_piece)`), equal gaps (`even(span, member, max_gap=...)`), post-condition after a cut |
| Route a cable / hose / pipe / duct | `from cadtools.routing import Router` - obstacles, keep-outs, zones, passable walls (holes as cutters), clearance, bend radius, space reserved per route, fixings; `r.parts_json()` gives the contracts |
| Cut a hole for a pipe / cable / shaft | `from cadtools.insight.record import safe_cut; safe_cut(part, tools, target="NAME", carriers=["PIPE_1", ...])` - warns when the part falls apart or a load-bearing part is notched; the inspector checks every carrier passes its hole |
| Can every screw / nut come out along its axis | `access M.cad4ai` ("design" = never, blocked by what it holds; "order" = another part first); after every export, only the fasteners near a change are pulled again |
| Is every shaft part held both ways, fittable; pairs opposed; set screws on the shaft | `retain M.cad4ai` (loose / groove / mount / tandem / setscrew) |
| Does it work, not just fit: motion path + end stops, size bounds per machine type, adjustments one hand / no tool, boxes instead of a mechanism | `function M.cad4ai` (also in `verify` and after export; parts.json `"machine"`, `"adjust"`) |
| What sits on this shaft / axis, where, which diameters | `stack M.cad4ai PART` (the axis as a table: t0..t1, inner / outer radius) |
| Find best parameter values | `optimize S.py --vary WALL=1..6 --minimize mass --subject "fem.max_disp_mm<0.2" --fem "..."` |
| A picture is really needed | `views M.cad4ai [--highlight A]` then Read the PNG (one image instead of several screenshots) |
| A close-up of a detail, or a look inside | `views M.cad4ai --focus PART_ PREFIX2 [--margin 15]` frames those parts (others grey, cut to the frame); `--clip "y>=0"` cuts the model by a plane and keeps that side (keep the far side of the view you want to look into). Never an own matplotlib render |
| Built something similar before? | `find "bearing housing 6204"` (`index` rebuilds the index) |
| A big machine (hundreds of parts) | in the script: `from cadtools.prim import Builder, frame, move, box, cyl, cut_all, hole_tools, tslot_tool, prism, revolve_z, TAP, CLR, CB`: instanced library parts placed by anchor, parts.json records, tapped holes with thread marks, one boolean for many holes (the frezka / legpress helpers; never copy them into the project) |

Notes
- Part names: exact, or a case-insensitive substring; `*` = all.
- Standard parts in a script: `std` prints the import line; `part(code)` returns a cq.Workplane (screws: head on Z=0, shank to -Z). Threads are not modelled; fastener overlaps are listed apart from real collisions (by parts.json `type: fastener` or a name like M5x16 / ISO 4762).
- FEM regions: `xmin..zmax`, `plane:Z=20`, `box:x0,y0,z0,x1,y1,z1`, `hole:6.6`, `hole:6.6@x,y,z`. Voxel FEM: good for comparing variants (±10-30 %), not for certification; report `vm_p99_5_MPa` rather than the raw maximum.
- `doctor` and `optimize` run sandbox copies of the script: the real model files are never overwritten (exports are redirected). `optimize --apply` writes the best values into the script.
- Long jobs (fem with many elements, optimize, index): run in the background.
