---
name: cad-solidcraft
description: Use when the user wants to see or work with a CAD4Ai model in SolidCraft ("ukaž to v SolidCraftu", "otevři v SC", "show it in SolidCraft"), refers to something they selected or noted there, when a message starts with "From SolidCraft", or when a model has a <name>_sc folder beside it.
---

# A CAD4Ai model in SolidCraft

You keep modelling as always: a CadQuery script that exports `<name>.cad4ai`. SolidCraft is a window onto that model,
never a second place to model in. Do not change the geometry through SolidCraft's MCP tools: the next export would
overwrite it.

| | |
|---|---|
| `cad4ai sc show M.cad4ai` | open the model in SolidCraft (starts the app when needed). Only when the user asks. |
| (nothing) | after that every export updates the open design by itself, in the background: on screen 3..4 s after the save, also on a house; the design is saved after 15 s of quiet |
| `cad4ai sc check M.cad4ai` | did everything arrive: parts, volumes, places, joints. Every update already checks parts and joints; a line "SolidCraft does not show all of it" after an export names what is missing: say so, do not call the model shown |
| `cad4ai sc notes M.cad4ai [--all]` | the review notes pinned in SolidCraft: text, part, point `at` in model coordinates |
| `cad4ai sc selection M.cad4ai` | what is selected there now: "this part", "this face" |
| `cad4ai sc resolve M.cad4ai ID --reason "wall now 4 mm"` | close a note once the change is exported |

## What the person has there
- `<name>_sc/<name>.sc` is their design: hidden parts, looks, notes, sections, views, exploded views and joint positions
  stay in it across your changes. `<name>_sc/parts/` is ours and is rewritten; never edit either by hand.
  A cut the person made with Edit in Place is saved there and is lost at the next change of that file: read it
  (`inspect_design`), say so, and offer to put it into the script.
- Parts are recognised by **name and sub-assembly path**. Keep names stable: a renamed part is a new part there and loses
  its notes and looks.
- `motion.json` arrives as joints on a model of any size: revolute, prismatic, limits, parent, `drive` ratios, crank
  linkages, `free` parts. The person drags a part, or uses Drive Joints for an exact value. What stands still is grounded.
  Dragging jerks (one or two frames a second) while a **face or an edge of the moving part is selected**: Esc first, or
  set the selection mode to Parts (a click then takes the part: 14 ms a frame on a milling machine, Faces 465, Bodies 37).
  A design an older version linked is changed over when the panel's process starts; `cad4ai sc sync M` does it at once. SolidCraft then redraws the whole model at every frame; nothing on our side helps.
  What moves is linked as one component, its parts are bodies in it (files an exploded view takes apart keep them as
  components and drag slowly). The links of an energy chain roll round its bend as the axis moves
  (each on a slider and a planar joint with clamped motion links, bodiless helper components under "CAD4Ai energy
  chain helpers", out of the BOM; a rigid link deviates up to ~2-3 mm from the exact chain the viewer shows); its
  cables do not bend yet and ride on the carrier. **A kind of motion that is not one joint (flexible parts, belts,
  hoses, covers) or a change of the joint transfer: read `mechanisms.md` beside this file first** (what SolidCraft's
  joints can do, the clamped-link recipe, the measured costs, how to test). After editing a motion.json or explode.json by hand run
  `cad4ai sc sync M.cad4ai`; its `not_moving` names joints that could not be made. `explode.json` is the exploded view
  "CAD4Ai disassembly".
- A lead screw turns with its slide only when parts.json says so: on the screw `"motion": {"type": "rotate",
  "drive": {"part": "<slide>", "ratio": -360 / lead}}` [deg per mm; minus for a right-hand thread with both axes pointing the same way].
- The **CAD4Ai panel** also has the viewer's Open / Save / Pack and Go / Export, versions, exploded views, Checks,
  Compute and the self-enhance log (`cadtools/sc/panel.py`).
- The **CAD4Ai panel** (plugin in `solidcraft-plugin/`) changes script parameters itself: read the script again before
  you edit it. Its **Message** button puts a draft "From SolidCraft, model ..." with the selection and the open notes
  into this chat.

## Checks stay ours
`cad4ai collide` and the checks after an export decide, not SolidCraft's Interference: it finds the same overlaps, but
reports every screw in its tapped hole as unintended (528 on a milling machine with no real collision). Its
`joint.find_limits` may not come back on freeform parts (10 minutes without an answer): never start it on the person's window.

## Working on notes
1. `cad4ai sc notes M` and, for "this", `cad4ai sc selection M`.
2. Find the feature from part + point (`cad4ai query M "at x,y,z"`), change the script, run it.
3. `cad4ai sc resolve M ID --reason "..."` with one short sentence (280 characters at most) on what changed.

## The dashboard
`cad4ai sc dashboard [M.cad4ai]` opens our viewer without 3D in a narrow window beside SolidCraft (parts, parameters with
sliders, variants, versions, notes, checks, computations); the user has the button **CAD4Ai window** on SolidCraft's Model
tab (plugin 0.3.0). It follows the design in front, the selection goes both ways, a saved parameter shows in SolidCraft.
Open it when the user asks for it or misses the viewer's tools in SolidCraft. Its server is its own (port 8768).

## When it does not show
- "not running, or ... 'Let AI agents connect' is off": the user turns it on in SolidCraft, Preferences > AI.
- "no free connection": too many open chats hold SolidCraft's MCP server. The user closes some or turns that server off
  where it is not needed (CAD4Ai has its own client); the change then appears by itself, do not retry.
- A freeform shell takes its time once (tens of seconds) while SolidCraft's reader converts it; unchanged shapes are
  cached. Say so instead of retrying.
- The panel is empty: the plugin is not installed. The user installs `solidcraft-plugin/cad4ai.zip` in Preferences >
  Plugins > Install plugin and gives it the folder `~/.CAD4Ai/sc-bridge`. Never install it without their yes.
  Reinstalling a newer panel from code (`cadtools.sc.client.Client(allow=[...])`) needs the folder
  `%LOCALAPPDATA%\SolidCraft\plugins\cad4ai` in `allow` and an active design in SolidCraft.
