# Part contracts: a check layer that keeps the author from making mistakes (plan)

Status: built 2026-12-11 as 2.1.0 (K0-K7; results in section 8, what is left in section 9).
Goal: a general system that keeps the author of a model (Claude) from making mistakes in **any** CAD model - machine
assembly, product, furniture, electronics, vehicle, building - and finds them before a person does.

---

## 1. Problem

A model can pass every current check (0 collisions, 0 floating parts, a clean inspection, agent review rounds) and a
person still sees trivial faults in it within seconds. They always fall into the same **fault classes**, independent
of the trade:

| Class | Description | Examples from different trades |
|---|---|---|
| T1 unfastened part | the part only touches (leans on, lies next to) - no joint | a post leaning on an edge; a bracket without screws; a board only laid on a frame; a clamp without a thread |
| T2 path outside its allowed space | a run goes where it must not | a cable through free air or through a window opening; a hose across a moving part; a wire outside its channel |
| T3 path through a rigid part | a flexible element passes through a solid one | a cable through a pipe; a hose through a frame; a belt through a cover; a harness through sheet metal |
| T4 shared or ill-fitting passage | two things through one hole, a carrier outside its hole, a hole without a carrier | water and power through one hole; a screw beside its hole; a grommet without a cable |
| T5 senseless piece | a strip, sliver or unfastenable piece left after a cut / split | a strip of a board at an opening; a thin row of tiles; a thin web after milling; a leftover batten without support |
| T6 accidental gap | 0.5-4 mm where there should be contact or a deliberate gap | parts "almost" flush; a panel 2 mm off its frame; a gap between a hose and its socket |
| T7 missing connection | a device without supply / drain / power; a run that ends at nothing | an appliance without a socket; a motor without a cable; a valve without a hose; a pipe ending 90 mm from its tank |
| T8 conflict in use | it cannot be used, opened or serviced | a drawer hits a chair; a door hits a pipe; a window hits a rod; a service hatch covered; a control behind a part |
| T9 broken trade rule | a size / clearance / slope outside a standard or custom | gaps in a railing; height above a hob; distance between air intake and exhaust; hose bend radius |

### Causes (general)
1. **Geometry without intent.** The script says where a part is, not what it is for and how it relates to others
   (held by, passes through, connected to, moves along). The checks have nothing to compare with.
2. **Checks are negative lists.** They find only what someone wrote them for.
3. **Silent exemptions.** "Flexible", "made of pieces", a waived finding, a note - excused once, never checked again.
4. **Uncoordinated shared space.** Everything that is a path (cable, hose, pipe, belt, chain, rope, wire harness,
   duct) is drawn on its own from hand-picked points; crossings are accidents.
5. **No manufacturing sense.** The result of a subtraction is not judged; repeated patterns are not anchored to the
   decisive edges; accidental gaps are tolerated.
6. **The author does not see as a person does.** A general visual scan with an open question on small pictures does
   not work; a person looks closely at a specific place with a specific question.

More detail does not help by itself: more parts = more places for these faults. The rules must live in the tool, not
in the author's memory.

---

## 2. Measures of success

| Measure | Target |
|---|---|
| Catch rate of seeded faults in the benchmark (all classes T1-T9, >= 3 trades) | >= 90 % |
| Silent exemptions (an excuse without a measurable rule) | 0 |
| Faults a person finds on the first look at a finished model | falls steadily; each one becomes a new check |
| False alarms on the clean benchmark models | <= 10 % of findings |
| Cost | PC checks seconds to tens of seconds; AI only at risk spots, cheaper model |

---

## 3. Pillars

### P1 Honest checks (no silent exemptions) - T3, T6
- Material classes: **rigid / flexible / soft** (insulation, seals, foam). Each has a **penetration budget**: a
  flexible part may touch and bend, it may not sink into a rigid part deeper than ~1/4 of its section; a soft part may
  be compressed by a given %.
- Every exemption class (flexible contacts, "pieces", waivers, notes) has a measurable rule and **sampling**: the PC
  always shows the N worst cases (penetration depth, piece size, gap width).
- "Pieces" allows a **number of pieces**, not senseless pieces (every piece still goes through P3).
- **Detail gate:** at the detail stage every note is a fault until fixed or justified by a rule.

### P2 Part contracts (the core) - T1, T4, T7
For every part (for families in bulk) a declaration:
- **role:** load-bearing, cover / skin, path, device, fastener, moving, filler;
- **relations:** `held by X using F` (screw, weld, glue, clamp, snap, rivet), `passes through hole in Y`,
  `port A -> port B`, `moves along joint J`, `lies in zone Z`.

The PC proves each relation with geometry (the contact exists, the fastener goes through both parts, the hole exists
and fits, port meets port, the motion is free). **Inverted logic: every undeclared penetration or contact is a fault;
every declared relation that cannot be proved is a fault.**

To keep it cheap to write:
- default contracts come from the understanding core (roles, unit types) and a **type library** (type "pump" has ports
  suction, delivery, power; type "post" must be held by a fastener; type "cladding board" rests on >= 2 supports);
- the author confirms / corrects; the person's word wins (as `understand.correct`).

### P3 Manufacturing sense - T5, T6
- **Pattern layout from anchors:** a helper `layout(span, module, anchors, min_piece)` for rows of boards, tiles,
  battens, screws, ribs, holes, perforations - aligned to opening edges, corners, part edges; leftovers only where
  wanted, >= 1/2 module, otherwise the pattern is redistributed.
- **Post-conditions after every boolean** (cut, split, pocket): every piece large enough for its material, no sliver,
  the expected number of pieces, minimum wall; a piece that fails is never added silently.
- **Gaps by class:** 0 (contact) or a deliberate gap with a reason (expansion, ventilation, fit clearance);
  accidental 0.5-4 mm = fault.
- **Material rules:** minimum sizes, minimum number of supports and fixings, stock lengths / formats (joints on
  supports, staggered), minimum bend radius, minimum wall.
- **The craftsman's question** as a check: can it be made, carried, assembled, fixed, replaced?

### P4 Holes and passages - T4
- Hole registry: every hole with its carrier(s) (builds on the `safe_cut` carriers of 2.0).
- One system per hole unless explicitly allowed; hole-to-carrier clearance within limits; an empty hole is a fault;
  a carrier outside its hole is a fault.

### P5 Path router - T2, T3, T4
For everything that is a path, in any trade:
- **ports** on parts, a **network** = what connects to what (instead of coordinates);
- **zones** allowed / forbidden (channels, trays, cavities, cable ways; forbidden: the user's free space, openings,
  motion envelopes, load-bearing parts);
- **priority** (large sections and gravity runs first), **clearances** between systems, **crossing rules**, **minimum
  bend radius**, **space reservation** - no accidental crossings;
- geometry, bends, holes (P4) and fixings (at <= a given spacing) are generated from the planned routes.
Own design and spec before implementation (the largest piece; it removes the cause, not only the findings).

### P6 Eyes on risk spots - T1-T8
- The PC finds risk spots: two different systems / materials close together, every hole, path ends, thin walls, small
  pieces, undeclared contacts, places changed by the last edit, motion envelopes.
- A close-up crop with the parts highlighted + a **narrow yes/no question** ("Does the highlighted hose pass through the
  highlighted frame?") -> agent on a cheaper model -> verifier by measurement. Replaces the general scan with an open
  question.

### P7 Use and service - T8, T9
- Motion envelopes (doors, drawers, lids, levers, joints) against their surroundings - `cad4ai motion` reports a
  shortened range as a fault, not a note.
- Service zones: in front of a control, a service hatch, a replaceable part there must be free space (given size).
- Trade rules as data (type library / standards): sizes, clearances, slopes, heights - not hard-coded.

### P8 No fault twice
- Every fault a person finds (or that is found late): general rule without trade words -> 2 test cases in 2 trades ->
  benchmark -> only then the model is fixed (agent teacher).
- The benchmark of seeded faults measures the catch rate of each version; "0 collisions" stops being proof.
- **Mutation test:** the PC seeds a fault of a given class into a clean model and checks that the checks catch it.

### P9 Author discipline (skill)
- Contract first (roles, relations, ports, zones), then geometry.
- After every edit: check the changed region and its surroundings; "done" only after the gates pass.
- Do not skip notes; a waiver only with a measurable rule.

---

## 4. Stages

| Stage | Content | Output | Acceptance |
|---|---|---|---|
| K0 preparation | benchmark of classes T1-T9: per class >= 2 synthetic cases in >= 2 trades + clean twins; 3 real test models (machine / product, furniture or electronics, building) | `benchmark/faults/cases_*` | today's checks **pass** most cases (measured starting blindness) |
| K1 honest checks + holes | P1 + P4 | `insight/honest.py`, changes in `collide` / `inspect` | T3, T4, T6 caught; on the test models it is measured how many findings appear |
| K2 manufacturing sense | P3 | `cadtools/layout.py`, `insight/craft.py` | T5 caught; `layout()` used in all test models |
| K3 part contracts | P2: schema (parts.json + script API), verifier, default contracts, type library with ports | `insight/contract.py`, type library extension | T1, T7 and undeclared contacts caught without special checks |
| K4 eyes | P6: risk-spot generator, crops, narrow questions, link to the verifier | `insight/hotspots.py`, visual-critic agent update | on the test models >= 80 % of the faults a person finds by eye |
| K5 use + learning + skill | P7, P8, P9 | `motion` extension, mutation test, benchmark runner with catch rate, skill updates | catch rate >= 90 %, false alarms <= 10 % |
| K6 path router - design | P5: vision, spec, plan | `docs/design/` | confirmed by the user |
| K7 path router - build | router + generated geometry, holes, fixings | `cadtools/routing/` | paths in all 3 test models generated by the router, checks clean |
| K8 release | CHANGELOG, README, tests; 2.1 (K1-K5), 3.0 (router) | GitHub tags | after the user confirms |

Order by benefit / cost: K1 -> K2 -> K3 -> K4 -> K5, router (K6-K7) after that.
Every stage is verified on the benchmark and on all three test models, never on one trade only.

---

## 5. Principles
- Check code is general: no trade words, no regexes on part names; trade rules only as data.
- Only the plugin and synthetic cases go into this repository; users' private projects are used only as local test
  models outside the repository.
- AI steps in fresh agents on a cheaper model, only at risk spots; the PC does the heavy work.
- After each stage, write the numbers (catch rate, false alarms, time) into this document.

## 6. Open questions - decided 2026-12-11 (the user said: build it all, decide yourself)
1. Numbering: K0-K5 and the first router (K6-K7) together as **2.1.0**; 3.0 stays for the router's next steps
   (exact obstacles, bundles, slopes, named ports) once it routes the real test models.
2. Contracts: **derived first, corrected by the author** - the PC derives what it can (fastener, moving part,
   flexible line), the type library gives the defaults of a `kind`, parts.json declares the rest and wins. Writing
   them by hand in the script would repeat cause 3 (the author writes what they think, not what is there).
3. Router: **general** (a round section through space with obstacles, keep-outs and zones); trades differ by data.
4. Test models: three synthetic clean models in the repository (`benchmark/faults/test_models.py`: a linear axis with
   a motor, cable and hose; a cabinet with drawer, door, shelf and back boards; a wall with a window, penetrations, a
   deck with a railing and cladding). Users' private projects stay outside the repository.

## 8. Results (filled after each stage)

| Stage | Built | Measured |
|---|---|---|
| K0 | `benchmark/faults/cases_contracts.py` (22 cases, 9 classes, 7 trades), `test_models.py` (3 clean models), per-class table in `run_faults.py` | starting blindness of 2.0.0: **0 of 22** |
| K1 | `insight/honest.py` (material classes + penetration budget, accidental gaps, hole registry, passages, samples); `empty_holes` reads the registry | T3, T4, T6 and T2-openings caught |
| K2 | `cadtools/layout.py` (layout, even, check_pieces), `insight/craft.py` | T5 caught; layout / even used in the furniture and building test models |
| K3 | `insight/contract.py`, `insight/library.py` (type library, rule sets as data), `cad4ai contract` | T1, T7, T2-zones caught |
| K4 | `insight/hotspots.py`, `cad4ai hotspots --images`, visual-critic narrow mode | risk spots with yes/no questions and close-ups |
| K5 | `insight/use.py` (motion range as a fault, lines in a travel, service space), `insight/rules.py`, `insight/mutate.py` + `cad4ai mutate`, skills | T8, T9 caught |
| K6-K7 | `docs/design/2026-12-11-path-router-design.md`, `cadtools/routing` | 2 routes with reservation and wall passages in ~2 s |
| all | benchmark T1-T9 | **22 of 22, false alarms on the controls 0 of 22**; whole fault benchmark 51 of 51, no regression; clean test models: 0 contract-layer findings |
| mutation | `test_models.py --mutate` (T1, T5, T6, E, T7, T8 seeded into the 3 clean models) | first 24 of 31 (77 %): the misses showed a real blind spot (an edge of a board along a row of narrow boards covers < 25 % of either face - the gap rule now also takes faces that span one part's full width) and two badly made mutations; after the real-model tuning the planner seeds only real faults (no slivers of bought parts, gaps only between joined parts): **28 of 28**, 0 false alarms |
| real model | leg press (575 parts, `benchmark/legpress-project`) | first run of the layer: **204 findings, nearly all false** - sleeves in tube bores, caps in tube ends, weight plates on a horn, nuts of several solids, sub-assembly prefixes taken for systems, designed motion ranges. Fixed by rules, not exemptions: a part held by form (inside the other in two directions, reaching into it in the third) is held; standard parts are never slivers; only lines form systems (medium or name family); a gap is a fault only between parts that are joined; a range the designer gave is the range. After: **6 findings**, all fair questions (how a knob is held on its pin, a foam grip on its handle). The layer costs ~17 s of the 4 min level-1 inspection (the facts graph is the rest) |

## 7. Where to start
K0 (benchmark of classes T1-T9, choice of test models), then K1. Related: `docs/senior/README.md` (2.0 senior review),
`docs/design-rules.md`, the self-enhance log.

## 9. What is left (where to continue)
1. **False alarms on more real models.** Tuned on the leg press (204 -> 6) and the milling machine (frezka, 1130
   parts: 166 -> 0 unfastened once bought units and type `other` are held the way their maker made them; 7 cables
   of the energy chains reported in the gantry's travel - the chains are modelled static: next, a line carried by a
   chain should move with it, e.g. a contract `"carried_by": "CHZ_*"` or the chain's links in the joint's `with`).
   Measure the user's own projects (outside the repository) the same way and fix by rules. The level-1 facts graph
   (not this layer) takes minutes on such models: a candidate for its own speed-up. `across` has a time budget
   (`CAD4AI_ACROSS_BUDGET`, 90 s; frezka 12 s) and reports when it did not finish.
2. **Mutation catch rate** on the 3 test models (`python benchmark/faults/test_models.py --mutate`): every miss is a
   blind spot of the checks; T8 mutations (an obstacle in a slide's travel) and T1 in a model where fasteners are
   removed completely were the first misses.
3. **Eyes on real pictures:** run `hotspots --images` + visual-critic narrow mode on a real model and measure how many
   faults a person finds by eye it catches (K4 acceptance >= 80 %, not measured yet - needs agent runs).
4. **Router 3.0:** exact obstacles (B-rep distance) for dense machines, bundles / tray fill, a minimum fall for
   gravity runs, named ports from the type library, drag chains for moving ports; route the real test models.
5. **Contracts from the understanding core:** the roles `understand --ingest` writes into parts.json are read as
   contract roles (structure -> load-bearing, line -> path, consumer / control -> device, connector -> fastener,
   infill -> filler). Next: let the explainer propose relations too (`held_by`, `connects`, `needs`), not only roles.
6. More rule sets as data (stairs rise / going, escape widths, clearances of electrical devices) - each with its
   source; never hard-coded.
