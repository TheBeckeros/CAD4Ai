# The cad4ai command line

Reference of the skill `cad-tools`: `python "<CAD4Ai>/viewer/cad4ai.py" <command> ...`. Results are cached per file version, so
repeating a call is free.

Easily overlooked, each replaces a throwaway script:
- About to `place()` a part in a script just to see its size: `std CODE` gives `envelope` (box in the place() frame).
- The user asks for weight, centre of gravity or "how heavy": `mass M.cad4ai` (materials from parts.json). Its
  `warnings` name parts whose material the density table lacks (counted as steel: fix the name). Freeform volumes
  are checked against the mesh and integrated exactly when OCCT's default is off by 1 %+; errors under ~1 % remain -
  how exact it is and why: `benchmark/mass_accuracy/README.md`.
- Decide how a part is made before its details (`"process"` in parts.json, `make M` proposes one); then `dfm M.cad4ai PART --process ...` before saying done.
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
| All checks of a changed model in one call (level 3 with stress) | `verify M.cad4ai --level 2` / `--level 3 [--fem "part=P fix=xmin load=xmax=0,0,-100"]` |
| Check a script before running | `lint S.py [--info]` |
| Fill parts.json | `partsjson M.cad4ai` (also automatic) |
| Script fails (fillet, chamfer, boolean, shell...) | `doctor S.py`: failing line, category, largest radius that works, whether removing the line helps. **Run it before trying fixes by hand.** |
| Standard parts | `std "ISO 4762 M5x16"`, `std hole M5`, `std key 30`, `std 6204`, `std NEMA17`, `std list` |
| Purchased part from a vendor STEP | `vendor V.step`: envelope, mounting faces, hole patterns, shafts |
| Stress / deflection | `fem M.cad4ai PART --fix hole:6.6 --load "zmax=0,0,-200" [--material al]` |
| Manufacturability | `dfm M.cad4ai PART --process print|mill|mould` (mould: draft over the whole surface, undercuts with places; `--up` = the pull) |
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
| How the product looks: a studio photograph | `photo M [--view=-58,14] [--look studio|dark|warm] [--finish "BODY=gloss #e8e6e0" "GRIP=rubber"] [--focus PART]`; a part's own `"finish"` in parts.json |
| The person wants CAD4Ai as an app: its own window, a desktop icon | `app [M]` opens it on the recent projects; `app --shortcut` makes the icon (only when they ask) |
| The design is done, or the person asks what to buy, cut or make | `bom M [--csv F] [--html F] [--lang cs]`: counted from the model; settle its `open` list (designations, materials) before handing over. parts.json `"item": "name"` joins solids bought as one thing |
| How is each part made: process, set-ups, holes, what stops it, other ways; printed fits that jam | `make M [PART..]` [--full]; say it in parts.json `"process": "print | mill | turn | laser | bend | cast .."`, `"print": {"up": [0,0,1]}`: then every export checks it. Between two printed parts 0.2 mm a side slides, 0.1 jams |
| One file to build the whole thing by: buy, cut, the work on every part, assembly step by step with pictures, keys and torques, open questions | `guide M [--lang cs] [--out F.html]` |
| The work on one part with a picture of every set-up (what is up, what holds it, what is cut, holes and threads) | `work M PART [--lang cs] [--out F.html]`: a proposal for the workshop beside the `drawing` |
| Does a moving part close on a finger, a hand, a body | `hazard M` (needs motion.json; `"driven": true` for a motor); gaps of ISO 13854; a crank moves with its rod and slider |
| How hard is it to move, does it stay, does it fall shut; what a motor or a hand needs; the gain of a clamp or jack | `effort M` (every driving joint over its range with weights and springs; loads of `loads.json` on moving parts) |
| Does this gap survive the tolerances | `gap M "BLOCK zmax" "ROOF zmin"` (or `"PART z=12.5"`): the chain of sizes through touching parts, worst case and likely; a size with its own tolerance: parts.json `"tol": {"50": 0.05}`. Shafts whose bearings are pinched are said after an export |
| A spring: push, pull or turn back | `from cadtools import spring; s = spring.compression(F1=10, L1=30, F2=25, L2=20, over=8, inside=16)`, `.extension(F1, L1, F2, L2, outer)`, `.torsion(M1, M2, angle, over)`: finds wire and turns, `s.text()` = rate, stress, buckling, what is wrong; `s.place(at, to, ends=("BODY", "PLUNGER"))` draws it, squeezes it with the motion, says its force over the travel and gives it to `loads`; `spring.balance(weight_Nmm, (5, 75), hook=95, arm=(45, 130))` = the spring and hooks that carry a lamp arm or a lid in every position |
| A gas spring for a lid, a flap, a folding bed | `from cadtools import gas; g = gas.find(weight=42000, angles=(0, 85), body=((20, 150), (-260, -60)), lid=((80, 260), -10), pair=2)` (moment of the level lid [Nmm] from `effort M`; studs from the hinge, numbers or ranges it may choose from), `g.text()` = size, studs, hand force over the way; `g.add_to(assy, "STRUT", hinge, out, up, ends=("BOX", "LID"), angle=0)`: tube and rod telescope with the motion |
| A belt round its pulleys | `from cadtools import belt; b = belt.timing("5M", [("SMALL", (0,0,0), 20), ("BIG", (120,0,0), 60), ("IDLER", (55,34,0), 22, "back")], width=15, axis=(0,0,1), move="BIG")` | `.vee("SPA", ..)` | `.flat(..)`: whole teeth, the moved wheel's centre in `b.at["BIG"]` (put its shaft there), `b.belt()`, `b.pulley("BIG", bore=12)` drawn tooth in groove, `b.text(Nm=1.2)`; wheels with `"motion": "rotate"` turn together |
| Furniture, boards, timber | material `"překližka"`, `"lamino"`, `"MDF"`, `"smrk"`: `from cadtools import wood; j = wood.screw("CONFIRMAT 7x50", at, up, through=18, into=600)` (`WOODSCREW 4x40`, or `"WOODSCREW"` to have it chosen), `side = j.cut(side); shelf = j.cut(shelf, "pilot"); j.add_to(assy, "J1")`; `wood.dowel("DOWEL 8x35", at, up, first=12)`; `bom` saws the boards from whole sheets with a picture; `"grain": false` lets a plywood part be turned |
| A snap fit for a print | `from cadtools import snap; s = snap.hook(undercut=1.5, width=8, material="PETG")`: `s.body`, `s.window(wall=2)`, `s.text()` = stretch and forces on a tight, a usual and a loose printer |
| Does the whole design carry what its life brings, and what gives first | `loads M` [--full] [--out F.html] with `<name>.loads.json`: 5 to 9 loads at their real peak (the job at full effort, clumsy use, jammed, leaned on, dropped), each with where it lands. `hold` = what the world holds, `joined` = `"A + B weld 4"` (throat mm) or `"glue 5"` (MPa), without a size it says what is needed, `"rpm": 900, "hours": 5000` = the life of the ball bearings; keys and the teeth of library gears in mesh are judged too, `locked` = a joint that is held; `"drop_m": 1` instead of a force = it falls and lands there (the force is worked out). `--out F.html` = a picture of the weakest part under each load. `loads M --draft` writes a first list by what the model is: correct every guess. An estimate: flat walls, beams and holes within 8 %, round thin tubes up to 33 % high, small radii up to 40 % low (`benchmark/loads/`) |
| Something that stands (furniture, appliance, stand, machine): does it tip over | `stand M --load SEAT=100`: tilt, push at the top, weight on the edge, and the same at the ends of every joint; it is taken as not fixed to anything |
| Can a tool get at every screw | `reach M`: `design` = no tool can turn it even without the parts put on later (a fault), `later` = tighten it before the named part goes on; `hands` = buttons, knobs, handles (known by their names) that fingers do not get at |
| Can it be put together, in what order | `assembly M`: steps from the base outwards, `bench` = put together aside, `locked` = cannot be assembled as modelled (a fault: fix it), `no_order` = goes in only as one. `--write` gives the viewer its exploded view |
| The person wants drawings, or parts go to a workshop | `drawing M [PART]` (no part: all made ones in one .html). Fits are proposed from the bearings, pins, seals and keys on the part (`fits M PART` gives the reasons) and stand in brackets until confirmed. Read its `ask`: put fits, tolerance, roughness, edges and notes into parts.json `"drawing": {"fits": {"25": "k6"}, "tolerance": "ISO 2768-mK", "ra": 3.2, "edges": "0.2-0.5", "notes": []}` from the function of the part, and draw again. Look at the picture before handing it over |
| A foreign part has to be changed and has no script | `retrace X.step [PART]` writes `X_param.py`: it says how far off the redrawn solid is, which sizes break it and what it could not read (that part then stays as it came). Give the sizes that matter names of their function, and use the library for what it calls a standard part |
| A bent sheet part goes to the laser, or a foreign STEP has to be unfolded | `unfold M PART --out blank.dxf` (CUT and BEND layers); parts built with `cadtools.sheet` have their own `dxf()` |
| A close-up of a detail, or a look inside | `views M.cad4ai --focus PART_ PREFIX2 [--margin 15]` frames those parts (others grey, cut to the frame); `--clip "y>=0"` cuts the model by a plane and keeps that side (keep the far side of the view you want to look into). Never an own matplotlib render |
| Built something similar before? | `find "bearing housing 6204"` (`index` rebuilds the index) |
| A big machine (hundreds of parts) | in the script: `from cadtools.prim import Builder, frame, move, box, cyl, cut_all, hole_tools, tslot_tool, prism, revolve_z, TAP, CLR, CB`: instanced library parts placed by anchor, parts.json records, tapped holes with thread marks, one boolean for many holes (the frezka / legpress helpers; never copy them into the project) |

Notes
- Part names: exact, or a case-insensitive substring; `*` = all.
- Standard parts in a script: `std` prints the import line; `part(code)` returns a cq.Workplane (screws: head on Z=0, shank to -Z). Threads are not modelled; fastener overlaps are listed apart from real collisions (by parts.json `type: fastener` or a name like M5x16 / ISO 4762).
- FEM regions: `xmin..zmax`, `plane:Z=20`, `box:x0,y0,z0,x1,y1,z1`, `hole:6.6`, `hole:6.6@x,y,z`. Voxel FEM: good for comparing variants (±10-30 %), not for certification; report `vm_p99_5_MPa` rather than the raw maximum.
- `doctor` and `optimize` run sandbox copies of the script: the real model files are never overwritten (exports are redirected). `optimize --apply` writes the best values into the script.
- Long jobs (fem with many elements, optimize, index): run in the background.
