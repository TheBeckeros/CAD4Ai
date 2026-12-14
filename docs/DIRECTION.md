# CAD4Ai development compass

<!-- reviewed: 3.21.0 -->
Where the plugin goes, what it stands on, how it got here and what comes next. Read it before proposing or starting
work on the plugin; update it at every minor release (`tests/test_direction.py` fails when it falls more than two minor
versions behind `.claude-plugin/plugin.json`). The CHANGELOG says what changed; this page says why it fits together.

## 1. North star
**Claude designs real products the way a senior design engineer does - parts that can be made, bought, assembled,
serviced and that work - at the speed of a conversation.** The person decides, the PC computes, Claude reasons.
Every doubt is decided by four principles (the orientation carries them, `docs/CAPABILITIES.md`):
1. the PC computes, Claude decides; 2. nothing from memory; 3. measured, then done; 4. what a session learns stays.

## 2. Pillars (what serves the north star, how far it is, what is missing)
| Pillar | Serves it | State (3.20) | Gap |
|---|---|---|---|
| **P1 Sees and measures** | native `.cad4ai`, viewer, `cad4ai` CLI (query, collide, section, views --focus/--clip), SolidCraft | strong; Claude measures by CLI, not by scripts | viewer slow on 4600 parts (self-enhance #74); SolidCraft is the main window for big models |
| **P2 Nothing from memory** | library (137 families, place/cut/bolt_joint), engineering tables (62 functions), `sheet`, `form`, rule 21 + `cad4ai standard` | the data is rich; since 3.19 the standard check brings it to every export | usage was near zero (tables in 0 of 102 scripts); own families not in the orientation; holes vs screws, bushings not checked |
| **P3 Works, not just fits** | collisions, attach, access, retain, function, joints, insight / cad-review with agents, fault benchmark T1-T9 | checks run after every export | the cad-review loop and review / scan / ask / mutate were used 0 times in 90 days; attach false "floating" on the house (#66, #71) |
| **P4 Moves** | automatic motion from one word, SolidCraft joints, energy chains | 25 of 25 scenarios right, house 27.5 s, remote 37 s | chains do not bend their cables in SolidCraft; freeform hinges have no distance screen |
| **P5 Learns** | self-enhance (log, lessons, miners, roadmap), solution memory (cases, recipes), orientation + `cad4ai can`, lean repo | the loops exist and catch their own faults | the effect is not measured yet (web searches, scratch scripts per session); recipes barely recorded |
| **P6 Fast enough for the flow** | speed cache, `@cached_part`, incremental collisions, hook budgets, workers | hooks ~0.35 s, house rebuild ~25 s | the house model load (20-40 s) is the floor |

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
| 3.21 | Direction | this compass; self-enhance ideas tagged by pillar |

**The pattern (use it to predict):** every stage built a capability, then found it was not USED - the tables in 0 of
102 models, the review loop never run, 17 of 49 commands untouched for 90 days, lessons left in scratch folders. The
next stage then made it reach Claude at the moment it matters: a hook, the orientation, a check after the export.
So: **a capability is not done until something brings it to the moment of use and a number shows it is used.** When
proposing new work, ask first whether an existing capability only lacks that path.

## 4. Decisions and dead ends (keep them, so nobody walks them again)
Decisions: native `.cad4ai` instead of STEP as the working format (0.40, `docs/design/2026-11-30-native-format*.md`);
SolidCraft as the window for big models, the viewer stays (3.0, `docs/design/2026-12-12-solidcraft-most.md`); hooks
inform and rarely block (the Stop hook blocks once per tool family); releases local first, GitHub now and then (3.11);
the solution memory is private (`~/.CAD4Ai`), lessons go into the public plugin; standard first (rule 21, 3.19).
Dead ends (with the number that killed them): adaptive volume integration everywhere (40x slower), the mesh volume as
the answer (worse than OCCT on a capsule), `BRepExtrema_ShapeProximity` (no Python binding for its result), world-box
filters for turned parts (a door went through a rod again), caching by `id(shape.TShape())` (wrong answers), the
distance screen for analytic parts (plain slides 2-4x slower). Details in `benchmark/*/README.md`.

## 5. The frontier (next steps, each with its hypothesis and measure)
| # | Step | Pillar | Hypothesis | Measure |
|---|---|---|---|---|
| F1 | Measure the effect of 3.10-3.20 (from 2026-12-20) | P5 | orientation, `can` and memory cut web searches and scratch scripts per CAD session by a third | miners over transcripts, before / after 3.10 |
| F2 | Make the review loop reachable or cut it | P3 | the loop is unused because nothing offers it at the right moment | review runs per larger model |
| F3 | Command surface: merge / hide the unused (waits for the person's yes) | P1, P5 | fewer, clearer commands get used more | commands used / commands offered |
| F4 | Standard first, wider: screw holes vs the joint's screw, bushings and thick rings, own families in the orientation | P2 | most custom parts are standard ones in disguise | `standard:` findings per model (solution memory) |
| F5 | A real project with the new tools: the container house V1 repair | all | real work finds what benchmarks do not | frictions logged, faults the person still finds |
| F6 | Motion: distance screen for freeform hinges; cables bending in SolidCraft | P4 | | scenarios + benchmark rounds |

## 6. Keeping it alive
At a minor release: move the `reviewed` mark, add the stage to the arc when a new theme starts, update the pillar's
state and gap, strike or add frontier steps (what was learned goes into section 4). `cad4ai self-enhance roadmap`
names the pillar of each idea, so the machine-ranked ideas can be read against this page.
