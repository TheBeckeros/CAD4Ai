---
name: cad-review
description: Use to take a CAD design to "done" without a person checking it - after a larger stage of modelling, before showing a design to the user, when the user asks for a review, a check of the whole design, "does it make sense", "is anything weird", "senior review", "zkontroluj návrh", "dotáhni to", or when the after-export line "inspect L0" reports faults. Runs the insight loop - intent, inspection, understanding, life scenarios, eyes, devil's advocate, verifier - in rounds until two independent rounds find nothing. Works for any design (machine, product, furniture, building).
---

# cad-review: the senior engineer's loop

For mechanical designs, check the evidence in [the engineering workflow](../../docs/engineering-workflow.md).
Report missing calculations, table lookups and validation explicitly before closing the review.

Zero collisions does not mean the design works. This loop makes the model explain itself, lives it through and
looks at it, with independent agents, and fixes CAUSES until two rounds in a row are clean. The PC does the heavy
work (0 tokens); agents run in fresh contexts on a cheaper model and see only compressed outputs; you (the author)
get only verified causes.

CLI: `python "<plugin>/viewer/cad4ai.py" <cmd> M` with M the `.cad4ai` model.

## 0. Intent (the one step that needs the person)
`<model>.intent.md` says what the design is for, who uses it, where is up and what holds it (`anchor` name
patterns), scenarios and what must never happen. If it is missing, write a proposal (`cadtools.insight.intent.write`)
from the conversation and ask the person to confirm it in one question. Without it the checks still run, weaker.

## 0b. Contracts first, then geometry (part contracts, docs/design/2026-12-11-part-contracts.md)
Before the geometry of a part, write what it is for in `<model>.parts.json` - most comes by itself (a fastener, a
moving part, a flexible line), the rest you declare: `"kind"` (type library `cadtools/insight/library.py`: needs,
opens, stroke, service), `"held_by": [{"part": "FRAME", "using": "screw|weld|glue|rests|..."}]`, `"through": ["WALL"]`,
`"connects": ["TANK", "PUMP"]`, `"within": ["TRAY"]`, `"needs": ["power"]`, `"medium": "water"`,
`"gap": {"FRAME": "expansion"}`, `"service": {"side": "-Y", "depth": 600}`, `"class": "flexible|soft"`; top level
`"rules"` / `"rulesets": ["railing"]`. `cad4ai contract M [--faults]` shows each part's contract and what geometry did
not prove. Inspect level 1 checks every class T1-T9: unfastened parts, paths through openings, across motion or out of
their zone, flexible parts through rigid ones, shared passages, slivers, accidental 0.5-4 mm gaps, missing connections,
blocked motion and service space, broken trade rules. Every exemption has a measurable rule and the worst cases
are always listed (`samples` in `<model>.inspect.json`); a waiver needs a reason, a note is a fault at the detail gate.
Rows of boards / tiles / battens: `cadtools.layout.layout()` / `even()`, after a cut `check_pieces()`. Paths:
`cadtools.routing.Router` (ports, zones, keep-outs, clearances, bend radius, holes and fixings generated).

## 1. Gates (top down; a gate is passed only when its round is clean)
concept -> load-bearing structure -> systems and flows (pipes, cables, drives) -> detail. Review after each gate,
not after every edit: the hook already runs level 0 after every export (one line `inspect L0: ...`). After every
edit, check the changed region and its surroundings (`hotspots M` lists the parts changed since the last run).

## 2. One round
1. `inspect M --level 1 --images` - numeric families, findings grouped by cause, a picture per fault.
2. Understanding (changed units only, 0 tokens when nothing changed): `understand M --prepare`, then start the
   **design-explainer** agent with the packet paths (batches of ~10 packets per agent), then `understand M --ingest`.
   After a clean final round: `understand M --library` (unit types for the next design).
3. Life: once per gate, start **life-simulator** with the intent and `<model>.understanding.md`; it writes
   `<model>.insight/answers/_life.json`; `understand M --ingest`.
4. `inspect M --level 2` - expectations and life scenarios measured, unexplained parts as faults.
5. Eyes on risk spots first: `hotspots M --images` (holes, line ends, crossings, thin pieces, unfastened contacts,
   moving parts, changed parts - each with a narrow yes/no question and a close-up), then **visual-critic** in narrow
   mode with `<model>.insight/hotspots.md`; every answer that differs from the fine one is a claim. The general scan
   (before showing the person, and at the detail gate): `scan M`, then **visual-critic** with batches of 6-8
   pictures from `<model>.insight/scan/`; map its claims to parts with `cadtools.insight.review.map_cells` and save
   them to `<model>.insight/claims/critic_<n>.json`.
6. **devils-advocate** with the understanding, the intent and the open findings; save to `claims/devil_<n>.json`.
7. **verifier** with every claim of 5-6 (model path + claims); write its verdicts back into the claim files
   (`"verdict": "confirmed|refuted|unverifiable"`). Never fix a claim that is not confirmed.
8. `review M` - records the round and answers `continue`, `done` or `handover` with the verified causes.

## 3. Fix causes, not parts
For each verified cause: open its `origin` (script file:line), change the rule or function that made it
(a parameter, a placement rule, a missing part family) so every instance is fixed. A finding that is intended:
`inspect M --waive Fn --reason "..."` (it comes back when those parts change). A wrong understanding:
`cadtools.insight.understand.correct(M, unit, what=..., expectations=[...])` - the person's word wins.

## 4. Stop
`done` = two rounds in a row with no verified fault. `handover` after 6 rounds: tell the person what is left, with
the reasons and pictures (`<model>.inspect.md`, `<model>.insight/crops/`). Unverifiable claims go to the person.

## 5. Learn
A fault the person finds after `done` (or one the agents found but no check did): start **teacher** with the fault;
add its two cases to `benchmark/faults/cases_<family>.py`, log it with `cad4ai self-enhance add`.
`mutate M` seeds faults of known classes into copies of a clean model and reports the catch rate per class: a miss
is a blind spot of the checks (a proposal for the self-enhance), not of the model.

## Cost
Level 0/1 and the scan: PC only. Understanding: ~2-3 k tokens per unit once, then only changed units. Critic: ~260
tokens per picture. Run agents on sonnet (haiku for the critic on big scans), never in the author's long context.
Questions without tokens: `ask M "holds X" | "without X" | "why X" | "where X" | "line X"`.
