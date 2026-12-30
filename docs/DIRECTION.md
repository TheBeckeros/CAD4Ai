# CAD4Ai development compass

<!-- reviewed: 3.69.0 -->
Where the plugin goes, what it stands on, how it got here and what comes next. Read it before proposing or starting
work on the plugin; update it at every minor release (`tests/test_direction.py` fails when it falls more than two minor
versions behind `.claude-plugin/plugin.json`). The CHANGELOG says what changed; this page says why it fits together.

## 1. North star
**Claude designs real products the way a senior design engineer does - parts that can be made, bought, assembled,
serviced and that work, and that look as good as they work - at the speed of a conversation.** CAD4Ai is to be the universal
tool that makes Claude the best design engineer and designer in the world (the person, 2026-12-24); no ability may depend on Blender. The person decides, the PC computes, Claude reasons.
Every doubt is decided by four principles:
1. the PC computes, Claude decides; 2. nothing from memory; 3. measured, then done; 4. what a session learns stays.

## 2. Pillars (what serves the north star, how far it is, what is missing)
| Pillar | Serves it | State (3.20) | Gap |
|---|---|---|---|
| **P1 Sees and measures** | native `.cad4ai`, viewer, `cad4ai` CLI (query, collide, section, views --focus/--clip), SolidCraft | strong; Claude measures by CLI, not by scripts | 4600 parts: 9 ms a frame, also with a section (3.35); opening them 5.5 s |
| **P2 Nothing from memory** | library (139 families, place/cut/bolt_joint), engineering tables (65 functions), `shaft`, `sheet`, `form`, rule 21 + `cad4ai standard` | since 3.36 part, counterpart, table and check use one standard and every counterpart is tested with its part | tables in 5 of 307 scripts, but most of those are buildings: count machines only; few values have a second source; the book's scan is lost |
| **P3 Works, not just fits** | collisions, attach, access, retain, function, joints, insight / cad-review with agents, fault benchmark T1-T9 | checks run after every export | the cad-review loop and review / scan / ask / mutate were used 0 times in 90 days; attach false "floating" on the house (#66, #71) |
| **P4 Moves** | automatic motion from one word, SolidCraft joints, energy chains | 25 of 25 scenarios right, house 27.5 s, remote 37 s | chains do not bend their cables in SolidCraft; freeform hinges have no distance screen |
| **P5 Learns** | self-enhance (log, lessons, miners, roadmap), solution memory (cases, recipes), orientation + `cad4ai can`, lean repo | the loops exist and catch their own faults | the effect is measured since 3.42.1 (`benchmark/effect/`) and small: web searches and throwaway scripts as before 3.10, library lookups up since 3.24 (8 sessions); recipes barely recorded |
| **P6 Fast enough for the flow** | speed cache, `@cached_part`, incremental collisions, hook budgets, workers | hooks ~0.35 s; from the start of the script to the picture: one part of the house 2.4 s, a window made wider 4.6 s, the first change after a pause 5.0 s, a small model 0.3 s (`benchmark/change_speed/`); known geometry is made only when somebody looks at it (`later.py`) | a live change with a person timed end to end; the cuts of a wall (1.3 s, on all cores already); checks of the house ~95 s in the background, none by itself for variants |

## 3. The arc (how it got here)
| Versions | Stage | What it added |
|---|---|---|
| 0.23-0.37 | See and measure | viewer, parameters, save, `cad4ai` local tools, `expect()`, library V1, automatic motion, checks |
| 0.38-0.40 | Own ground | engineering tables (strojtab), native `.cad4ai` format |
| 1.0-1.11 | Learn and look good | self-log -> self-enhance with miners, `sheet` metal, `query`, cosmetic threads, `cad-form` |
| 2.0-2.1 | Works as a whole | insight core, intent, part contracts, fault classes T1-T9, review with independent agents |
| 3.0-3.8 | SolidCraft | models, panel, dashboard, motion and energy chains in SolidCraft |
| 3.9-3.13 | Knowing itself | lessons kept, orientation, lean repository, solution memory and recipes |
| 3.14-3.18 | Right by measurement | exact freeform mass, unknown materials, motion 25/25, hooks and house 2x faster |
| 3.19-3.20 | Standard first | why the library exists, the order of choice, parts and features checked against the tables |
| 3.21-3.23 | Direction | this compass; self-enhance ideas tagged by pillar; setup on a new PC; the SolidCraft look |
| 3.24 | Tools, not lessons | guidance cut to a manual of the tools for a strong model; a library part is known to the checks under any name |
| 3.25 | Any shape | organic solids from a cage, meshes to CAD, own studio photographs, fast checks of freeform parts |
| 3.26 | Watch it being built | every geometry step of a running script in the viewer, drawn by a helper process |
| 3.27 | The viewer as a CAD window | start page with pictures, browser tree, named versions, `cad4ai app`; an update of 1130 parts in 0.3 s, a frame in 4 ms |
| 3.28 | A design one can hold and make | the person pulls an organic body in the view, lattices and strut nets, buy / cut / make lists with open questions |
| 3.29 | From the model to the workshop | order of assembly with sub-assemblies, workshop drawings, fits proposed from what sits on a part |
| 3.30 | To the workshop | `unfold` (flat blank from the shape), assembly drawing with item numbers, foreign STEP names read, the assembly check runs after exports |
| 3.31 | Nothing silent | a rebuild swaps parts in the model on the screen, `alike` knows nameless standard parts by shape, checks that saw nothing say so |
| 3.32 | Try it | `reach`: real keys at every screw, fingers at buttons, knobs and handles, drawn in the viewer; `function` names what it could not judge |
| 3.33 | Standing | `stand`: tilt, push and weight that tip it over; checks after an export keep what did not change, freeform distances faster and exact |
| 3.34 | Small screens | panels of any width, buttons of a row always visible, collapse all, display style of a sub-assembly |
| 3.35 | No waiting | a wish in words -> `where` -> warm build -> picture; sections of big models at full speed, hatched, dragged in the view |
| 3.36 | It fits | every counterpart tool cut, filled with its part and measured; one standard for part, table and check; a shaft from a list; bearing life |
| 3.39-3.42 | Only what changed | a rebuild makes only the geometry a change touches; every build leaves a time line up to the picture; a warm process ready after a pause; new shapes finished by helpers while the script goes on; `change` edits, checks and builds in one command |
| 3.43 | One bad pair | a pair of parts that hangs, crashes or eats the memory costs only itself; a pair without a result is never "no collisions" |
| 3.44 | It carries | the loads of a design's life are listed first, then followed through every contact, screw and part to the weakest one |
| 3.45 | It can be made, it does not bite | the process belongs to the part: what stops it, set-ups, operations, printed fits; gaps that a motion closes on a finger (ideas from Claude 3D Builds) |
| 3.46 | As it is really made | work steps with a picture of every set-up; prints judged with walls, infill and layers; snap fits for three printers |
| 3.47 | It falls | the force of a fall from its energy and how much the design gives; thin shells solved 9x faster; a page with the stress on the part that gives first (3.48); a first list of loads drafted from the model (3.49) |
| 3.50 | One guide | everything to build a design by in one file, put together from bom, work, assembly and loads; pictures without a graphics driver (3.51) |
| 3.54 | The same place | a selection travels with every message, Claude points and asks on the model, pins are conversations, a save shows what it changed |
| 3.55 | One's own again | a foreign STEP read back into a script with named sizes, run and compared with the original (89 of 95 parts the same solid) |
| 3.56 | It works like the real thing | any flat linkage from the names of its bodies, pivots in one call, pins judged by bending; found by designing a toggle clamp with the tools |
| 3.57 | It pushes back | springs found for a force and a room, squeezed by the motion and counted in the loads; mirrored parts are not "2x" |
| 3.58 | What joins and what drives | welds and glue sized from the load; belts with whole teeth, their pulleys and the ratio in the motion |
| 3.59 | From the shop floor | sections are sawn, keyways broached, weldments go in as one body and the part that shuts the others in is named; found by designing a conveyor |
| 3.60 | Wood | boards sawn from whole sheets with a picture, screws, confirmats and dowels in one call, strength of wood; found by designing a cabinet |
| 3.61 | The machine elements are judged | life of bearings, pressure on keys, teeth of gears inside the load path; gears in mesh turn together unasked; wood looks like wood |
| 3.62 | What a senior asks | how hard is it to move and does it stay; does the gap survive the tolerances; a shaft pinched between its bearings is said unasked |
| 3.63 | Faster and balanced | the strength check 5x faster and only for what changed; a spring that carries an arm in every position; a session hears of the new tools at its start |
| 3.64 | As it will look | the viewer shows every part in its material and finish while it moves |
| 3.65 | Read as the workshop would | eight trial designs (`benchmark/trials`), every line of the checks read: six kinds of false alarms gone |
| 3.66 | Boxes from sheet | walls on every side, lips, vents, a cover; strength of the soft sheets and profiles people really buy |
| 3.67 | A lid that stays up | gas springs found with the places of their studs, telescoping in the motion, felt by the hand and the hinge |
| 3.68 | A comment arrives | one tool to click or circle a place and write there; every waiting comment goes with the next message, and the pin says how far it got; one button starts Claude on them (3.69) |

**Design something with the tools and read all they say** (the night of 2026-12-28): each trial from another trade (clamp, conveyor, cabinet, lamp, gearbox)
found three to eight faults or gaps within half an hour, more than the tests or a list of ideas. It is the best first step of a session with a free hand:
a trade not in `benchmark/trials` yet, one design, every line of every check read as the person who has to build it.

**The pattern (use it to predict):** every stage built a capability, then found it was not USED - the tables in 0 of
102 models, the review loop never run, 17 of 49 commands untouched for 90 days, lessons left in scratch folders. The
next stage then made it reach Claude at the moment it matters: a hook, the orientation, a check after the export.
So: **a capability is not done until something brings it to the moment of use and a number shows it is used.** When
proposing new work, ask first whether an existing capability only lacks that path.

**The counterweight (3.24):** the path is a check, a default or a validation, not one more paragraph. Every stage above also
added text, until three overlapping briefings and 16 000 words of skills stood before the first line of a model, much of it
general engineering that the model knows. A line in a SKILL.md earns its place only when a strong model would get it wrong
without it: facts about our tools yes, design lessons no (they stay in `docs/design-rules.md`, where a check names them).
And **a check must say what it did not check**: "OK (0 parts)" had passed for a good result.

## 4. Decisions and dead ends (keep them, so nobody walks them again)
Decisions: native `.cad4ai` instead of STEP as the working format (0.40, `docs/design/2026-11-30-native-format*.md`);
SolidCraft as the window for big models, the viewer stays (3.0, `docs/design/2026-12-12-solidcraft-most.md`); hooks
inform and rarely block (the Stop hook blocks once per tool family); releases local first, GitHub now and then (3.11);
the solution memory is private (`~/.CAD4Ai`), lessons go into the public plugin; standard first (rule 21, 3.19).
Measured, not decided: shapes of a `.cad4ai` in one SQLite file as binary BREP load 3x faster than one text file per
shape, and thousands of new files cost about 7 ms each at their first read (`benchmark/storage/README.md`).
Precision before width (3.36): on the real models all 10 findings of the standard check were false; a new check runs over saved
real models before it ships, and the share of useful findings decides. Library and tables are DIN by default, ČSN on request.
An effect is a rate, never a count (3.42.1): counts grow with the work, so self-enhance had called nearly every built idea "not working", and
faults cut off with the end of a log "gone". Orientation, `can` and memory (3.10) did not cut web searches or scratch scripts by a third.
Not built because the measurement said no (3.43): counterbores against their screw (29 of 59 saved models looked at: 4 counterbores, all of the right
diameter) and keys shorter than the table's shortest (Ganter and Misumi sell 8x7 from 12 mm, our ČSN table begins at 20).
Partial rebuild (3.39): the script always runs whole and known operations give shapes without geometry; tracking which function reads which
parameter was dropped before it was built, the script's own arithmetic is 0.4 of 4.9 s.
Dead ends (with the number that killed them): adaptive volume integration everywhere (40x slower), the mesh volume as
the answer (worse than OCCT on a capsule), `BRepExtrema_ShapeProximity` (no Python binding for its result), world-box
filters for turned parts (a door went through a rod again), caching by `id(shape.TShape())` (wrong answers), the
distance screen for analytic parts (plain slides 2-4x slower), threads for kernel work (they keep Python's lock: 8 as slow as 1), the next
cuts of a script guessed and begun in another process (0 of 5 right, and its faces are numbered differently). Details in `benchmark/*/README.md`.

## 5. The frontier (next steps, each with its hypothesis and measure)
| # | Step | Pillar | Hypothesis | Measure |
|---|---|---|---|---|
| F1 | Effect of 3.10-3.20: done, the hypothesis failed (section 4). Next: the same for 3.24+ once it has 20 model sessions (8 on 2026-12-26) | P5 | short guidance and the check paths bring Claude to the library more often (2 -> 19 lookups per 1000 calls so far) | `benchmark/effect/measure.py` |
| F0 | Compare 3.23, 3.24 and no plugin on `benchmark/designer/` (31 briefs, 11 areas, quick set of 9) with the current model | all | shorter guidance designs at least as well with fewer tokens | findings, library parts used, time, tokens; several runs each |
| F2 | The review loop with agents: `cad-review` is now tools first, the loop is in `rounds.md`; cut the agents nobody starts (waits for the person's yes) | P3 | one independent look finds what matters, the counted rounds do not pay | faults found per review |
| F7 | A "try it" scene: the product in use (loads, motion, a hand, the user's reach), not only drag along a joint. Done: tools at every screw, fingers at buttons, knobs and handles (`reach`), drawn in the viewer (Build window); standing and tipping over (`stand`); next: reach of a standing or seated person; strength in use is `loads` (3.44, `--draft` since 3.49): watch whether sessions write the file | P4 | a person sees a wrong function in seconds | faults found before making |
| F8 | "Build it", what is left: `bom`, `assembly` and `drawing` are done; `fits` and the assembly drawing are done too; one guide for the whole design (`guide`, 3.50); missing: prices; `unfold` is done | P2, P3 | a design ends as something one can make | questions left before making (milling machine: 22) |
| F9 | Done: every check names what it could not judge (`retain`, `access`, `function`, motion; `inspect` did already); nameless parts are known by shape (`alike.py`). Watch new checks for it | P3 | silent gaps mislead more than false alarms | seeded models with nothing recognised |
| F10 | What Claude 3D Builds does better (`docs/design/2026-12-27-loads.md`): done: loads (3.44), how each part is made, pinch gaps (3.45), work steps, printed strength, snap fits (3.46). Next: a scene with real physics once it is shown which faults it finds | P3, P2 | decisions made before the shape beat checks after it | designs with loads.json; faults found by `loads` |
| F11 | Meaning the same place (3.54). Before: 3 notes in all recorded sessions, none about a model, while 95 of 1465 short messages came with a picture: a note was a form to fill in, and pins were off. Then the notes that were written did not arrive (3.68: the path to the chat hung on a timer, and the page said "sent"): part of "nobody uses it" was "it does not work", so measure anew from 3.68. Next, if it is used: options as live models side by side, a drawing as the limit of a change | P1, P6 | people point and write one sentence; they do not fill in forms | `benchmark/effect/places.py`: messages with a selection, Claude's questions answered by a click |
| F12 | Foreign parts (3.55). Standard parts of a foreign assembly are placed from the library. Next: parts milled from many sides (piston 17 % off); bent sheet as `cadtools.sheet` | P1, P2 | most changes a person wants are on parts that came without a script | `benchmark/retrace/measure.py`; `retrace` in the transcripts |
| F13 | Machine elements and trades (3.57 to 3.66): springs, belts, gears, bearings, keys, welds, wood, folded sheet are found, drawn and judged. Next: thin sheet parts as shells (the voxel solver of `loads` says "falls apart" of a 1.5 mm box), roller chains round their sprockets, hinges, weld symbols in the drawing, a guard against the draught of a fan or heat | P2, P3 | a design fails at its joints and bought parts, not in its solids | `benchmark/trials/run.py`; `spring`, `belt`, `wood`, `tray`, `effort`, `gap` in the transcripts |
| F3 | Command surface: merge / hide the unused (waits for the person's yes) | P1, P5 | fewer, clearer commands get used more | commands used / commands offered |
| F4 | Standard first, wider. Done in 3.36: empty screw holes, bearing seats, plain bushes, own families found. Done in 3.37: a shaft seal the wrong way round, a shaft loose in its housing. Done in 3.38: 68 families against a second source, lengths nobody sells, property class in the bill. Next: whether `shaft` is used in the next machine; a library part covered only by a prefix entry in parts.json (`"Y_"`) still gets no standard of its own | P2 | most custom parts are standard ones in disguise | `standard:` findings per model (solution memory) |
| F5 | A real project with the new tools: the container house V1 repair | all | real work finds what benchmarks do not | frictions logged, faults the person still finds |
| F6 | Motion: distance screen for freeform hinges; cables bending in SolidCraft | P4 | | scenarios + benchmark rounds |

## 6. Keeping it alive
At a minor release: move the `reviewed` mark, add the stage to the arc when a new theme starts, update the pillar's
state and gap, strike or add frontier steps (what was learned goes into section 4). `cad4ai self-enhance roadmap`
names the pillar of each idea, so the machine-ranked ideas can be read against this page.
