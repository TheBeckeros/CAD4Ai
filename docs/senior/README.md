# Senior review: the design understood and checked as a whole

Zero collisions does not mean a design holds, works, can be used and makes sense. Version 2.0.0 adds a layer that
reads a model the way a senior engineer reads a drawing - what it is, what each part is for, what holds what, what
flows where, how people use it - and checks it as a whole, for any trade (machine, product, furniture, building).

## Principles

1. **Everything is explained.** Every part, contact, gap and hole has a reason ("holds X", "carries water to Y",
   "clearance to open"). What cannot be explained is a fault, even when no check names it.
2. **The design survives a simulation of its life:** it is built, taken apart, loaded, used along its scenarios and
   serviced. Where the simulation gets stuck, there is a fault.
3. **Nobody trusts their own work.** Author and reviewers are different agents with fresh contexts; reviewers look
   for why it will not work; every claim is measured before anything is fixed.
4. **No trade in the code.** The code knows geometry, topology and physics only. Knowledge of a trade enters through
   the model's intent file and the explainer agent's expectations - never as part names or limits in the checks.
5. **The PC computes, the AI reads summaries.** Agents get compressed facts (a unit at a time), never thousands of
   parts; understanding is stored and only changed units are explained again.

## Architecture (`viewer/cadtools/insight/`)

```
intent (<model>.intent.md)
   |
facts (graph.py: solids, contacts, gaps, gravity side, anchor)   build records (record.py: safe_cut, part origin)
   |                                   |
inspector.py + checks.py  ------  understanding (understand.py: units, levels, claims, ask)
   |                                   |
expectations.py (predicates measured)  life.py (walk, reach, opens, disassemble)  render.py (eyes)
   |
review.py: rounds, verified claims, stop rule        skill cad-review + agents
```

| Module | What it does |
|---|---|
| `graph.py` | the model as a graph of **solids** (a piece cut off a part is an island of its own): bbox, volume, centre, shape class, contacts (overlap / touch / near up to 20 mm), the side of a contact against gravity, the anchor |
| `intent.py` | `<model>.intent.md` with a `json intent` block: purpose, users, `up` (null = no gravity), `anchor` (name patterns), scenarios, must-not |
| `record.py` | `safe_cut(part, tools, target=..., carriers=[...])`: every boolean cut with the line it is cut for; warns when a part falls apart or a load-bearing part is notched; part origin (script file:line) -> `<model>.build.json` |
| `inspector.py` | islands without a path to the anchor, split parts, joints without hardware, cut faults, grouping by cause, waivers with a geometry fingerprint, report `<model>.inspect.md / .json`, one line for the hook |
| `checks.py` | duplicates, parts inside parts, lines ending in the air, exceptions in repeated patterns, almost flush faces, tipping over, parts held only sideways, holes with nothing through them |
| `understand.py` | units and systems from the model's structure, a description by levels, packets for the explainer agent, ingest of its claims, user corrections (always win), roles to parts.json, `ask` |
| `expectations.py` | predicates measured by the PC: touches, held, gap, height, count, spacing, connected, clearance, inside, slope; unexplained parts; a library of unit types (`~/.CAD4Ai/library/expectations/`) |
| `life.py` | walk (2.5-D grid over the floor), reach, opens (motion.json range), disassemble (removal along the axes with exact overlap checks) |
| `render.py` | offscreen VTK: colour and ID picture from one camera (pixel -> solid), scale bar, up arrow, lettered grid; crops per finding; a full scan (gestalt views, peeling by occlusion, tiles, coverage) |
| `review.py` | rounds, verified claims, stop rule (two clean rounds = done, six = handover) |

## Levels

| Level | When | Content | Cost |
|---|---|---|---|
| 0 | after every export (hook) | contacts only: islands, split parts, cut records | seconds from cache, one line |
| 1 | after a piece of work | + gaps up to 20 mm and the check families | under a minute, PC only |
| 2 | after a gate | + expectations of the understanding, life scenarios, unexplained parts | PC; agents only for changed units |
| eyes | before showing a person | the full visual scan + critic | ~260 tokens per picture, cheaper model |

## Commands

```
cad4ai inspect M [--level 0|1|2] [--images] [--waive Fn --reason "..."]
cad4ai understand M [--prepare | --ingest | --library]
cad4ai ask M "holds X" | "without X" | "why X" | "where X" | "line X"
cad4ai scan M [--max-images N]
cad4ai review M [--reset]
```

## Agents (`agents/`)

`design-explainer` (what each unit is, why each part exists, expectations), `life-simulator` (scenarios as
predicates), `visual-critic` (pictures with a grid), `devils-advocate` (why it will fail), `verifier` (measures every
claim), `teacher` (turns a fault that slipped through into a rule and two seeded cases). The skill `cad-review` runs
them in rounds; see `skills/cad-review/SKILL.md`.

## Tests

`viewer/tests/test_insight_s1.py` ... `s7.py`; `benchmark/faults/cases_insight.py` holds every fault kind in two
trades (a faulty model and its corrected control).
