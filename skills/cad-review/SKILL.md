---
name: cad-review
description: Use when the user asks for a review or a check of a whole CAD design ("zkontroluj návrh", "dává to smysl", "dotáhni to", "senior review"), or before handing over a larger assembly. Gives the CAD4Ai tools that judge the design as a whole - what holds it, cuts and holes, lines that end in the air, risk spots, seeded faults - and what each of them cannot see.
---

# cad-review: does the design hold, work and make sense

Zero collisions does not mean that it works. You are the reviewer; these tools do the measuring. Use the ones that fit the design
and its risk, in any order. `cad4ai <cmd> M`, M = the `.cad4ai` model.

| Question | Tool | Know this |
|---|---|---|
| Faults of the whole, grouped by cause with the script line | `inspect M --level 1 [--images]` | level 0 already runs after every export; needs to know what stands still: `anchor` in `<model>.intent.md` or `"role": "anchor"` |
| Where to look, with a close-up and one yes / no question each | `hotspots M --images [--top 12]` | the best use of pictures: narrow questions, not "is it fine?" |
| Pictures of everything | `scan M`, `views M --focus ..`, `--clip ..` | small geometry is judged poorly by eye: confirm with `query` |
| What holds X, what falls without it, where does a line go | `ask M "holds X"`, `"without X"`, `"line X"`, `"why X"` | |
| Is each part's purpose proved by geometry | `contract M [--faults]` | from parts.json `kind`, `held_by`, `through`, `connects`, `needs`, `gap`, `service` |
| Fasteners out, shaft parts held both ways, motion and end stops | `access M`, `retain M`, `function M`, `stack M PART` | |
| Would the checks notice a fault in this model at all | `mutate M` | a miss is a blind spot: look there yourself |

What no tool here sees, so think it through yourself: the order of assembly, a hand and a tool reaching in, what the user will do
with it, stiffness, and loads nobody listed (`loads M` follows the listed ones), wear, leaks, heat, and the part every real design of this kind has and
this one does not. `docs/design-rules.md` lists faults that passed all checks once.

- For a documented handover, [the engineering workflow](../../docs/engineering-workflow.md) lists the evidence to record.
- A claim, yours or a tool's, is a hypothesis until a number confirms it (`query`, `dist`, `holes`, a section).
- Fix the cause (the parameter or rule in the script), so that every instance is fixed, and measure again the way the fault
  was found. An intended finding: `inspect M --waive F3 --reason "..."`.
- Tell the user what you checked, what you did not, and what remains.

## Independent eyes (optional)
For a big or risky design, when the user wants it, a reviewer that has not seen your reasoning finds other faults than you do. Give it
the model path, the intent and pictures, never the script or your explanation: agent `visual-critic` (pictures or
`hotspots.md`), `devils-advocate` (why it will fail), `verifier` (measures claims). The full machinery with unit explanations,
life scenarios and counted rounds (`understand`, `inspect --level 2`, `review M`) is in `rounds.md` beside this file.

A fault that a person found and the checks did not: propose a check for it and a case in `benchmark/faults/`.
