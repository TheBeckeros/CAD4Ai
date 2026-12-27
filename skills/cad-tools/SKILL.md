---
name: cad-tools
description: Use before building, changing or measuring a CAD model on this PC (CadQuery script, .cad4ai, STEP) - the syntax of the CAD4Ai part library, engineering tables, sheet metal, model checks and the cad4ai command line, and the file conventions the viewer and the checks rely on.
---

# CAD4Ai tools: syntax and conventions

A manual of the tools, not a design method: design as you judge best. More detail, read when you need it:

| File | When |
|---|---|
| `commands.md` | any command beyond the few below: FEM, DFM, optimisation, views, vendor STEP, big machines |
| `library.md` | codes and counterpart tools of all part families, the engineering-table functions, sheet metal |
| `moving-parts.md` | anything more than one motion word: doors that carry parts, stacked axes, cranks, energy chains |
| `engines.md` | an engine, pump or compressor with a crank |
| [engineering workflow](../../docs/engineering-workflow.md) | a client without hooks, or a design whose sizing must be documented for someone else |
| `docs/design-rules.md` in the plugin | faults earlier models had, each with its reason; a check names a rule, or a machine review |

## A model script
```python
import os, sys; sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))   # never the versioned plugin path
import cadtools                      # at the top: from here on every boolean / fillet is remembered, rebuilds are fast
import cadquery as cq
from cadtools.parts import place, cut, bolt_joint, pin_joint, drill, apply_colors
from cadtools.strojtab import light as st
from cadtools.expect import expect

# --- Plate ---
PLATE_T = 8.0      # plate thickness [mm] 5..15

assy = cq.Assembly()
plate = cq.Workplane("XY").box(80, 60, PLATE_T, centered=(True, True, False))
j = bolt_joint("M6", grip=PLATE_T, at=(-25, 0, PLATE_T))     # screw + matching holes in one call
plate = j.cut(plate, "clearance"); j.add_to(assy, "J1")
assy.add(plate, name="PLATE")
expect("PLATE").size(80, 60, 8)
apply_colors(assy); assy.export("bracket.cad4ai")
```
`cad4ai new S.py` writes this. What the viewer and the checks rely on:
- **Parameters**: `UPPER_CASE = number  # what [unit] lo..hi`, one per line, plain numbers (a computed value cannot be edited
  in the viewer), grouped under `# --- Name ---`.
- **Names**: every part a unique name, stable between versions; a prefix per unit (`Y_...`), the size in a fastener's name
  (`..._M5x20`). Checks, motion, notes and SolidCraft find parts by name.
- **Files**: `<name>.cad4ai` is a folder; variants `<name>@<label>.cad4ai` get a switcher in the viewer. STEP or other formats
  only on request (`cad4ai export M --format step`). Motion files, exploded views and drawings only on request.
- **`<name>.parts.json`** beside it, only what cannot be guessed: `{"parts": {"PLATE": {"material": "S235", "subassembly":
  "Frame"}}}`; missing entries are filled in after each export. `"custom_reason": "..."` silences the standard-part check.
- **`<name>.loads.json`** for anything that bears force: write its loads before you settle the parts and follow each through every
  part and joint; after an export the weakest one is reported against its margin.
- **`expect()`** states what the user asked for and is checked on the saved model: `.size() .holes(4, d=5.5, pitch=(80, 40))
  .mass(max=300) .count(4) .inside(zmax=120)`, `expect("A", "B").clearance(min=0)`, `expect.no_collisions()`; a name ending
  with `_` is a prefix.
- **Threads are cosmetic**: a smooth face marked with its pitch. A screw is modelled at its
  nominal diameter, a tapped hole at its tap drill (M4 -> 3.3, `tap_drill("M4")`); that overlap is a thread, not a collision.
  Library parts mark it; your own: `drill(.., P=pitch)`, or last of all `screws.mark_thread(body, (r, z0, z1, P))`.
- `@cached_part` (`cadtools.cache`) on a function that builds a finished part loads it from disk when nothing changed.
- A larger model keeps `<name>.context.md` (units, what holds what, decisions with reasons, open faults) for later sessions.

## From a wish to something one can build
`loads M --draft` at the first shape (correct its guesses), a `"process"` for every made part, then `change` what the report names until
all loads pass. For the person: `guide M`, `loads M --out`.

## Parts that move
One word in parts.json; axis, stroke and limits are derived from the geometry and the user drags the part in the viewer.
Keys are name prefixes: `"BTN_": {"motion": "press"}`, `"KNOB": {"motion": "rotate"}`, `"LID": {"motion": "hinge"}`,
`"DRAWER": {"motion": "slide"}`, `"BALL": {"motion": "free"}` (held by nothing), and
`"CRANK": {"motion": {"type": "crank", "rod": "ROD", "slider": "PISTON"}}`, or for any closed loop (toggle clamp, scissors) `"HANDLE":
{"motion": {"type": "linkage", "links": ["ARM_", ["LINK_", "KNOB"]]}}`: only the moving bodies, the pivots are found. Write it unasked for a part that moves in use, never
for fasteners or fixed parts; animations only on request. A door with its lock and screws, stacked axes, chains:
`moving-parts.md`.

## Library in one look
```python
s = place("DIN 933 M8x30", at=(10, 0, 8))                      # ISO / DIN synonyms; the head sits on the point
b = place("6204-2RS", at=(0, 0, 30), up=(1, 0, 0))             # any axis; anchor= picks the point
beam = place("IPE 200", at=(0, 0, 0), up=(1, 0, 0), L=1500)
shaft = cut(shaft, "DIN 471 20", "groove", at=(0, 0, 35))      # the counterpart: clearance | tap | cbore | csk | groove |
body = cut(body, "ISO 4032 M5", "pocket_open", at=(0, 0, 4))   #   shaft / hub (keys) | pocket | *_seat (bearings) ...
st.circlip(20); st.key(30, 40); st.bearing("6204"); st.tapped_hole("M8", 12); st.sheet(3)   # table values, no geometry
```
`cad4ai std find "<Czech or English words>"` gives the code, `std info CODE` its sizes, anchors and tools. A size that is not in a
table raises NotInTable. Library sizes marked "unverified" are fine for design; say so when exact catalogue values matter.
A standard part or size is the better product when one fits (bought, proven, replaceable); a custom part is fine with a reason.
Bent sheet metal: `cadtools.sheet` (real radii, flat blank by DIN 6935). A part people look at or hold: skill `cad-form`.

## Measure and check
`python "<CAD4Ai>/viewer/cad4ai.py" <command>`; the orientation of the session has the full path.
| Need | Command |
|---|---|
| Any geometry question, many per call | `query M "bbox P" "dist A B" "overlap A B" "faces P >Z" "holes P" "section P Z=120" "at x,y,z" "largest 5"` |
| Point at a place, ask which one; waiting notes | `point M "PART: words" --ask`, `notes M` |
| Where to change it, for a wish in words | `where M "okno pokoj b"` |
| Change values and build at once (`--env NAME=VALUE`) | `change M WALL_T=350`, `change M lib.py:89 "1400, 2600" "1200, 2800"`, several in one call; bigger edits: Edit, then run |
| Foreign STEP into a script with named sizes | `retrace M [PART]` |
| What is in it / what changed | `summary M`, `diff M` |
| Collisions, support, screw access, retention, function | `collide`, `attach`, `access`, `retain`, `function` |
| Pictures: whole, a detail, a cut | `views M [--highlight A] [--focus PART_] [--clip "y>=0"]`, then Read the PNG |
| A failing script | `doctor S.py`: the line, the cause, a value that works |
| Side files | `set M parts PART material=S235`, `set M motion PREFIX motion=hinge` (validated) |
| Does the plugin already do this? | `can <words>` |

After a script run the hook reports by itself: a diagnosis when it failed, otherwise validity, the diff, `expect()`,
collisions, attach, access and the derived joints. A big model finishes in the background and reports with a later
command. Reported overlaps are real unless listed as threads, cables or press fits. A finding can be a false alarm: check it
with `query`. Zero findings is no proof either: look at a picture of what matters.
