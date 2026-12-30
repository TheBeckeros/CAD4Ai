# Changelog

All notable changes to CAD4Ai are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/) (0.x: the plugin is still evolving, minor versions may change behaviour).

## [Unreleased]

## [3.69.0] - 2026-12-30

### Added
- **Send to Claude now**: the waiting comments become a message of their own and Claude starts on them. The page says "sent" only when the chat has taken
  them; without an answer in 15 s it says what to do instead, and a late chat does not start on its own.

### Changed
- A comment is no longer written into the message box: it waits for the button or for your next message.

## [3.68.0] - 2026-12-30

### Added
- **Comment** (C), one tool in place of Draw, Markers and the note dialog: click a place or draw a circle round it, write beside it, Enter. The circle becomes
  a line in space, so the view stays free to turn, and Claude gets the parts seen inside it with their share ("Y_CHY_BRACKET 73 %, Y_CARRIAGE 22 %").
- A circled place goes with the next chat message even before it is a comment, as a selection does.
- Each comment says how far it got: waits for your message, in your message, Claude has it.

### Fixed
- Comments from the viewer never reached the chat although the page said "Sent to Claude": they depended on a timer that does not run in every session of the
  desktop app. The next message now takes every waiting comment along by itself, and a timer that stopped or hangs is started again.

### Removed
- Draw (pen, its colours, the locked view) and Markers with their letters and `/api/annotate-batch`. Older notes made with them still show.

## [3.67.3] - 2026-12-28

### Changed
- The first collision check of a middle-sized model is a third faster (115 parts: 17.9 to 11.6 s): as many worker processes as the work pays for, not one
  for every core.

## [3.67.2] - 2026-12-28

### Added
- A board as long as the whole sheet (floors, sheathing) is planned with the factory edges instead of being "larger than a board".
- `setup/slim_cache.py`: a local marketplace copies the generated models of `benchmark/` and the worktrees into every installed version (600 MB for a plugin of
  9 MB); this lists them per version and takes them out of the versions named with `--do`.

## [3.67.1] - 2026-12-28

### Changed
- The report after an export says each thing once: loads that pass in one line with the nearest one in full, one line for joints that cannot be welded for
  the same reason; belts, springs and lengths of bought sections are no longer offered as new library families.

## [3.67.0] - 2026-12-28

### Added
- **Gas springs** (`cadtools/gas.py`): for a lid's moment the size, force and stroke, and the places of both studs in the ranges they may have, so that the
  hand does as little as it can: shut it stays shut, open it stays open. Tube and rod are drawn, telescope with the motion in the viewer, count in `effort`
  and `loads`, are one line in the parts list, and `motion` warns when the lid goes further than they reach.

## [3.66.0] - 2026-12-28

Found by designing a box for controls from sheet.

### Added
- **Folded boxes** (`cadtools/tray.py`): a floor with walls on two to four sides, their edges folded in again, mitred corners, holes, windows and vents on any
  wall, a cover that goes over it; real radii, the blank by DIN 6935 (the finished shape unfolds to the same one), what the brake cannot do is said.
- Strength of DC01, DX51D, S275, S420, S460, AlMg3 (5754), 5083, 1050, 6060, 6063 and Hardox.

### Fixed
- "EN AW-5083" or "EN AW-6060" counted with the strength of a heat-treated 6082 (240 MPa instead of 125 and 150), "EN AW-7075" with less than its own.
- A hexagon spacer was taken for a nut of a wrong height. Sheet materials are known by their usual names (AlMg3, nerez, DX51D).

## [3.65.0] - 2026-12-28

### Added
- `benchmark/trials/`: eight designs made with the tools as a designer would, run through every check with what they have to be told; reading all of it at
  once found more faults of the checks than the tests did.

### Fixed
- False alarms after an export: a washer under a nut of two solids "can never come out"; the pins, spacers and washers of a linkage and the teeth of gears in
  mesh as contacts "that are no moving interface"; a toothed wheel closing on whatever stands beside it; a lamp shade as a dowel pin, a d14 shaft as a
  bad 12 mm pin.
- A keyseat on a stepped shaft was compared with the table for another step's diameter.
- Cast iron (EN-GJL, EN-GJS, litina) had no strength; `cut(.., "tapped")` and other usual words for a hole's kind are understood.
- A part drawn under a name that a library part had in an earlier model of the same script took over its designation.

## [3.64.0] - 2026-12-28

### Added
- The viewer's look **Real** (Display menu): every part in the colour and gloss of its material and `"finish"`, reflecting a studio, wood with its own grain
  and plywood with its veneers, live while the mechanism moves.

## [3.63.0] - 2026-12-28

### Added
- `spring.balance(weight, angles, hook, arm)`: a pull spring and its two hooks that carry an arm or a lid in every position, with what is left for friction.

### Changed
- `loads` solves its contacts four to five times faster with the same result, keeps the contact of every pair of parts that did not change, and does not
  measure anything again when only parts.json changed: the checks after an export of a conveyor of 115 parts went from 85 to 15 s.
- A session starts with the names of the new tools: springs, belts, wood, `loads`, `effort`, `gap`, `guide`.
- A belt that is only drawn is asked about after the export, as a spring is.

### Fixed
- Any strength or tolerance check of a model with a coiled spring took minutes: points are now judged against its triangles.
- A hinge pin kept by a split pin was reported as "can NEVER come out", and as a contact between moving groups that is no interface.

## [3.62.0] - 2026-12-28

### Added
- **`effort M`**: how hard every mechanism is to move, from the energy in its weights and springs: the most it takes, the force at the handle, where it
  falls by itself and where it stays, and what each load of `loads.json` on a moving part asks of the drive. Linkages, cranks, gears and belts included.
- **`gap M "PART side" "PART side"`**: the tolerance chain between two faces, found through the parts that touch, with the worst case, the likely one and
  the size that matters most. Tolerances by the drawing, the process, the standard part, or said in parts.json.
- After an export: a shaft whose shoulders push both bearings against their housings with no play is said, with how much it is pinched at the worst.

## [3.61.0] - 2026-12-28

### Added
- **Bearings, keys and gears are judged in the load path**: `loads` says what every bearing carries across and along its axis, its static safety and, with
  `"rpm"` (and `"hours"`), its life by ISO 281; the pressure of a parallel key on its hub; the root and flanks of the teeth of library gears in mesh.
  Teeth push along the line of action, so shafts and bearings get the textbook forces.
- **Library gears in mesh turn together by themselves** (`cadtools/geartrain.py`): the ratio and sense are found from where they stand, trains too.
- Photographs: every wooden part has its own grain along its longest side, plywood shows its veneers on the edge; spruce, oak, beech, MDF and laminated
  board have their colours.

### Fixed
- `gear_pair` turned a second gear with an odd number of teeth tooth against tooth.

## [3.60.0] - 2026-12-28

Found by designing a plywood cabinet with the tools.

### Added
- **Wood** (`cadtools/wood.py`, library families `WOODSCREW`, `CONFIRMAT`, `DOWEL`): a joint in one call with the holes in both parts, the screw chosen
  for the boards; warnings when it holds too little or comes out. `loads` knows wood, plywood, MDF, chipboard and OSB (also for a load that stays for
  years) and judges whether a wood screw pulls out or its hole gives way.
- **Sawing plan for boards**: `bom`, the guide and the Build window lay parts of plywood, MDF, chipboard and OSB on whole sheets with guillotine cuts, saw
  kerf and grain, one picture per sheet.
- `reach` judges cross, star and slotted heads (screwdriver, stubby one).

### Fixed
- A screw named after the part it holds (`SHELF_1_L0_...`) took over the material of `"SHELF_"` in parts.json and had no designation of its own.
- Spruce, oak, beech and laminated chipboard weighed as much as steel.
- `make` cut wooden boards with a laser "from sheet"; they are sawn.

## [3.59.0] - 2026-12-28

Found by designing a belt conveyor with the tools.

### Added
- **Sawn stock** (`cadtools/stock.py`): a made part that is a length of hollow section, tube or angle is sawn, not "milled out of a block"; plain lengths go
  to the cut list with their bars. A size nobody rolls, and a sheet in an odd thickness, are said with the nearest one.
- `make` knows a keyway in a bore (broached) instead of calling its corners impossible.
- **Weldments in the assembly**: what `loads.json` calls a weld goes in as one body, the guide says what to weld first. When something is shut in, the part
  that causes it is named (a roller welded to its shaft between two plates that are welded together) instead of 55 locked parts.
- `hazard` says where an open belt draws a finger in.

### Fixed
- The order of assembly started from the largest part even when that was a belt or a motor; washers inside a narrow frame still came before their bolts.
- A belt's own wheels were reported as walls that pinch.
- `loads` says once that a3 is enough for all small welds, not five lines of it.

## [3.58.0] - 2026-12-28

### Added
- **Belt drives** (`cadtools/belt.py`): toothed (T5, T10, 2GT, 3M, 5M, 8M, XL, L, H), narrow V- and flat belts round any number of wheels, idlers on the back
  too: a whole number of teeth or a length one can buy, the axle distance that follows, teeth in the belt, the pull on the shafts. Belt and pulleys are
  drawn tooth in groove, the wheels turn together with the right ratio and sense, and the belt runs in the viewer.
- **Welds and glue are judged** (`cadtools/weld.py`): `loads.json` `"joined": ["POST + BASE weld 4", "LID + BOX glue 5"]`. The seam is found on the shapes,
  the force and moment through the joint are spread along it, and `loads` says the factor, or the throat or glue strength it needs when no size is
  given. Steels that crack beside a weld and pairs that do not weld together are said. The building guide lists the welds with their lengths.

## [3.57.0] - 2026-12-28

### Added
- **Springs** (`cadtools/spring.py`): compression, extension and torsion springs found for their forces, lengths and room, judged (stress, solid length,
  buckling, preload, hooks, endless life), drawn as they are at any length and ordered by their designation. The viewer squeezes them with the mechanism,
  `motion` says length and force over the travel and warns when the turns touch, `loads` counts them as forces and not as posts. A spring that is only
  drawn is asked about after the export. Rates agree with a maker's catalogue to 0.2 %; allowed stresses are handbook values, not read from the paid norm.
- Motion types `prismatic`, `linear` and `revolute` are understood; an unknown type is said instead of "no part has a motion key".
- **Equal parts and mirror images are told apart** (`cadtools/same.py`): `bom`, `make`, `guide` and `drawing` list a part drawn several times once, and
  name the mirrored ones; a left and a right bent bracket used to be "2x like this", which makes two left ones. A mirrored part has its own drawing.
- Drawings and flat blanks give the corners of slanted outlines, so that such a part can be made from the paper.
- The building guide says how each part is made in its list.

### Fixed
- The order of assembly put a loose washer in its place before the bolt or pin that carries it.
- `make` proposed to bend a thick flat plate ("0 bends"); it is cut from sheet.

## [3.56.0] - 2026-12-28

Linkages in one word.

### Added
- **Motion kind `linkage`**: any closed loop in one plane (toggle clamp, scissors, four and six bars, a crank with a slide) from the names of its moving
  bodies. The pivots are found from the holes they share, the loop is solved through dead centres, its ends are where something collides, and every link
  can be dragged in the viewer. `hazard` moves it as a whole; what has two ways to move, or none, is refused with the reason.
- **`parts.pin_joint(d, grip, at, up)`**: a pivot in one call - pin with a head, washer, split pin in stock sizes that fit each other, and the turning hole.
- **`loads` judges pins and rivets** by bending and shear (they were "by its maker's data"), with the advice that fits: thicker, or the plates closer together.
- `loads` counts the toughness of a material in a fall (equal energy rule): a small PETG case no longer "breaks" at every drop; across the layers of a print nothing
  is added. It says that a fall is an upper estimate.
- `loads`: a part that nothing holds may lean on what is up to 0.6 mm away; it is said after how much play.

### Fixed
- `loads` named parts "joined but not touching" only when no joined pair touched at all.
- `function` called a pin with a head a screw without a nut that crushes the walls; it now asks for the split pin when there is none. Names like `PIN_1` count as pins.
- A part placed from the library is known by what the script placed, not by a guess from its name, also before parts.json is written.
- `motion` said "no part has a motion key" when a linkage could not be built; it gives the reason. `joints.py` takes points that begin with a minus.

## [3.55.0] - 2026-12-28

A foreign part becomes one's own.

### Added
- **`retrace X.step [PART]` reads a foreign part back into a parametric script**: outline, steps, holes with their pattern and distance from the edge,
  countersinks, pockets, turned profiles, chamfers and roundings, hexagons worked off by a cone. Sizes are named parameters with a hint
  ("clearance for M6"). Screws, nuts, washers and bearings a nameless assembly holds come from the library, in their place. The script is run and compared with the original, every size is tried 5 % larger, and what could not be
  read is said; such a part stays as it came. Of an assembly equal parts are written once. 89 of 95 parts of the examples come back as the same solid.
- A STEP opened in the viewer, `where` and `change` on a model without a script now point to it.
- **Design variants side by side**: all `NAME@label` models in one picture, turned together, each with a line for what is good or bad about it; one
  message brings the choice and the words. By the button beside the variants, or `cad4ai point M --variants --say "Which way?"`.
- `benchmark/retrace/`: the measurement and what was learned.

### Fixed
- **91 of the 112 circlips of the library (DIN 471 / 472) were closed rings**: the gap was not cut right through.
- A screw recognised by its shape as ISO 7380 or ISO 10642 has to have the head of that size: a low-head M8 passed for an M10.

## [3.54.0] - 2026-12-27

The person and Claude mean the same place.

### Added
- **What is selected in the viewer goes along with the next chat message** by itself: the hole, face, edge or part in words, the
  source line that adds it, the parameter that drives it, dimensions, markers, the section, what is hidden, and which axis is
  "right" and "up" on the person's screen. "Make this bigger" needs no note.
- **A bar under the model** names what was clicked ("rim of hole Ø6.6, 8 long of PLATE"), asks "only this" or "all 4 the same", lets its size
  (a wish to Claude) or its parameters (a preview at once, Save / Undo) be typed over, and has one line for a wish. Enter opens it.
- **Claude points at the model**: `cad4ai point M "A=PLATE: this one" "B=PIN_*: or these" --say "Which?" --ask`; a click answers in the chat.
- **What a save changed** lights up and is named ("2 parts changed, 1 new"), with *Show* and *Compare with before*.
- **Pins are conversations**: a reply field on every pin, `cad4ai note M PIN done|ask|doing "text"`, new words of Claude shown as a message.
- `cad4ai notes M`: the notes that wait, also those of the folder's other chats; the viewer shows them too.
- `benchmark/effect/places.py` counts whether all this is used.

### Changed
- A selection survives a rebuild: the same feature, facing the same way, is selected again.
- A click on something too small to aim at (a door handle on a whole house) takes the part, and leaves its neighbours alone.
- A pin keeps its number, and the message to Claude names it. The skill cad-annotate is written anew around these ways.

### Fixed
- **Pins were switched off by default**, so nobody saw Claude's answers on them.
- Notes of an earlier chat disappeared from the viewer although they were still open.
- The search for the parameters behind a part took 1.4 s on the house at every click, now 0.2 s, and its order no longer varies.

## [3.53.1] - 2026-12-27

### Fixed
- `loads --draft` pushed a round part at the corner of its box, in the air, and the check then refused the list.
- A thing that only stands and is pushed over is said to tip or slide, not that "nothing carries it".
- The advice on a part that is nearly strong enough says at least 1.1x.

## [3.53.0] - 2026-12-27

### Added
- **`hazard` judges cranks**: the crank, its rod and its slider move together over a whole turn, each against all that does not move with it.
- The page of `loads --out` in Czech (`--lang cs`), with the weakest place in words; the viewer opens it in the language of the Build window.

## [3.52.1] - 2026-12-27

### Changed
- The cad-tools skill says in what order the new tools lead from a wish to something one can build.

### Fixed
- Grey cast iron by its designation (EN-GJL-250, GG25) has its density.

## [3.52.0] - 2026-12-27

### Added
- **The viewer's Build window opens the building guide, the steps of every made part and the loads with pictures** by a button, in English or
  Czech; without a list of loads it says what to ask Claude for.
- `benchmark/loads/`: the stress in `loads` against eleven textbook cases.

## [3.51.0] - 2026-12-27

Pictures that cannot go down.

### Changed
- **`views`, `scan`, `work`, `guide` and `loads --out` draw with a renderer of their own** (a compiled depth buffer): no graphics driver is needed any
  more, with outlines, 0.2 s for 96 000 triangles. The old way round a missing driver took 2.7 s and could show a part behind another one in front.

### Fixed
- The test of the picture scan had been skipped without a word wherever the driver failed; it runs everywhere now.

## [3.50.0] - 2026-12-27

One guide to build it by.

### Added
- **`guide M`**: one HTML file (English or Czech) with what to buy and cut, the work on every made part with a picture of each set-up, the assembly
  step by step (the new part orange, seen from the side it comes from) with the key and the torque of every screw, and what has to be
  decided before one starts.

## [3.49.1] - 2026-12-27

### Changed
- `make` and `loads` keep the answer for every part: an export that changed one part works out that one (`make` on an engine 7.8 s to 0.7 s).

## [3.49.0] - 2026-12-27

A first list, and what to do about it.

### Added
- **`loads M --draft`** writes a first list of loads by what the model is: a thing held in the hand falls and is squeezed, a thing that stands is
  leaned and stepped on, joints are forced past their end, handles pulled hard. Every row stays marked as a guess until it is corrected, and an
  existing list is never written over.
- A part that is too weak says how much thicker it has to be there, and the report names the torque the screws need for the joint to hold.

### Fixed
- **A soft lid no longer makes a fall soft**: the part that lands stops by itself, and what hangs on it pulls at its own joints later.

## [3.48.0] - 2026-12-27

See where it gives.

### Added
- **`loads M --out F.html`**: every load with its verdict and a picture of the weakest part, coloured by its stress, the weakest spot ringed and seen
  from the side it is visible from.

### Fixed
- **Pictures no longer take the whole command down when the graphics driver breaks later.** "VTK works" had been remembered for ever; after a
  driver update `views`, `scan` or `work` ended without a word. It is tried again every day, and a crash while drawing switches to plain drawing.
- `loads`: contacts that open and shut in turn settle now, and a locked joint holds whichever side presses.
- `hazard` names a place once, by the largest part of the body it catches.

## [3.47.0] - 2026-12-27

It falls.

### Added
- **A fall as a load**: `"drop_m": 0.8` with the side or corner it lands on. The force follows from the energy of the fall and how much the parts
  give, the stress in every part and screw from that force.

### Changed
- `loads` solves thin shells nine times faster (48.8 s to 5.5 s for a 150 mm case with 2 mm walls); larger ones got no answer at all before.

### Fixed
- Rubber and foam were as stiff as steel in `loads` and took the load of the parts beside them.
- A moulded PC/ABS part was taken for a filament print.

## [3.46.0] - 2026-12-27

As it is really made.

### Added
- **`work M PART`**: the work on one part step by step as one HTML page: the stock, every set-up with a picture seen from the tool (orange is cut
  now, grey is done, pale is still to come), what holds it, holes and threads. English or Czech.
- **`cadtools.snap`**: a cantilever hook and its window in the other part, long enough not to crack and deep enough to hold on a tight, a usual
  and a loose printer, with the forces in and out.
- **`loads` judges a print as a print**: full walls, the inside as strong as its infill, weaker between the layers ("print" in parts.json: walls,
  infill, up; else 2 walls and 15 %). It had been taken as solid plastic.

## [3.45.0] - 2026-12-27

Can it be made, and does it bite?

### Added
- **`make`**: every made part by its shape - turned, cut from sheet, bent, milled (from how many sides, where no tool reaches, inside corners a
  round cutter cannot leave, radii too deep for their cutter) or printed (which side down, how much support) - with the holes to drill and tap and the
  other ways that would do. A part that states its `"process"` in parts.json is checked after every export; the others get a proposal.
- **Printed fits**: a pin, shaft or knob in a printed hole that will jam or not go together (0.2 mm a side between two printed parts that move).
- **`hazard`**: every joint moved over its range, and the gaps it closes on a finger, a hand or a body (ISO 13854: 25, 100, 500 mm) where one can
  get in from outside. Linkages such as a crank with its rod are named as not judged.
- `loads` judges slender parts under thrust as columns (Euler): a thin strut buckles long before its material gives.

## [3.44.0] - 2026-12-27

Does it carry what its life brings?

### Added
- **`loads`**: the loads of a design (`<model>.loads.json`: the job, clumsy use, a jam, a fall) are followed through the whole assembly. Contacts
  push but do not pull, friction gives way to the key or pin behind it, joints turn unless held. Every screw is judged by its stress area
  and class, every other part by its own stress, against a margin set by what a failure would do. It names the weakest link, parts that
  nothing holds under a load, and what it did not judge. Runs after every export of a model that lists its loads.
- `fem.free_body`: the stress of one part in balance under given forces, with nothing fixed artificially; a tilted part is laid along the grid.
- What was learned from Claude 3D Builds, and what comes next from it: `docs/design/2026-12-27-loads.md`.

### Fixed
- A material without strength data was silently counted as steel S235 ("al" was even found inside "minerální"); 42CrMo4 has its own.

## [3.43.0] - 2026-12-26

One bad pair costs only itself.

### Fixed
- **The collision check always ends.** A pair of parts that hangs (90 s, `CAD4AI_PAIR_SECONDS`), crashes the geometry kernel or takes the
  last free memory is reported as not verified and the rest is measured as usual. On a building of 731 parts one pair ended the whole
  check, and the workers had grown to 34 GB. Such a pair is remembered and not waited for after every export.
- **A pair without a result is never "no collisions"**: `expect().no_collisions()`, the report, the variants table, the optimiser and the
  viewer said OK or 0. A part whose contact could not be measured is "not known whether held", not "touches nothing".
- `views` keeps the last 12 pictures of a model; the second call used to delete the picture just handed out by the first.
- False alarms: `TAPER_D0` is no tap drill; the plier holes of a circlip are not empty holes, and a hole for a medium says so in
  parts.json (`"holes": "oil"`).
- Aerated concrete weighed as much as concrete; gravel, aggregate and paving added.

## [3.42.1] - 2026-12-26

Did it help? Answered with a rate, not a count.

### Fixed
- **The effect of a built idea is measured per piece of work** (cases per 1000 tool calls before and after). Self-enhance compared counts
  that only grow, so almost everything was "not working"; scripted text edits had in truth gone from 78 to 44.
- Messages that a forked session copied from the old one are counted once (16 % of all tool calls stood in two or more files).
- A fault missing from the hook log is "gone" only when the log still reaches back to the change, otherwise "not measurable". The miner
  also reads the older half of the log.

### Added
- `benchmark/effect/`: how Claude works with each period of versions. First result: the orientation and memory of 3.10 did not cut web
  searches or throwaway scripts; the library is asked more since 3.24.

## [3.42.0] - 2026-12-25

Change and build in one command.

### Added
- **`cad4ai change M WALL_T=350`** or `change M lib.py:89 "old" "new"` (several at once): writes the values into the model's source, reads them
  back, builds, and says which parts changed. When one change does not fit, nothing is written and nothing is built. The script gets the
  arguments and environment variables of its last build (a variant stays that variant). Before, it took a read, an edit and a run.
- `where` prints that command with the file, line or parameter it found.

## [3.41.0] - 2026-12-25

A changed wall on the screen sooner.

### Changed
- **New shapes are measured, meshed and written out by two helper processes** beside the running script (`cadtools/aside.py`), so the save of
  a changed house takes 0.5 s instead of 2. They belong to the warm build process and end with it. Off: `CAD4AI_ASIDE=0`.
- **An update brings the page only the meshes it does not have**, and the server opens new mesh files side by side: 1.3 -> 0.4 s. Off:
  `CAD4AI_SHORT_PACK=0`.
- An update of a big model keeps what is drawn merged; every update took all of it apart and drew 3600 parts one by one.
- House of 3646 parts, from the start of the script to the picture: a window wider 7.3 -> 4.6 s, one part 2.4 s, after a pause 5.0 s.

### Fixed
- A build that had to run in its own process, because the PC was too busy for the warm one to come in time, no longer keeps the next builds
  out of the warm process.

## [3.40.0] - 2026-12-25

The first change after a pause.

### Changed
- With no warm build process there, the script starts one, waits for it (2.5 s) and is built there, instead of importing CadQuery itself:
  house of 3646 parts, from the start of the script to the picture 7.1 -> 5.6 s. If none comes within 8 s, the script builds on its own.
- The process gets ready when a prompt is sent in a folder whose script was built in the last 14 days.

### Fixed
- After the PC was switched off (or the process killed) the warm process never started again: its file still named the old one.

## [3.39.0] - 2026-12-25

A rebuild makes only the geometry that changed.

### Changed
- **Known geometry is made only when somebody looks at it** (`cadtools/later.py`): the script runs whole, but an operation whose
  inputs were seen before gives a shape without geometry; the save recognises the unchanged part by its digest. House of 3646 parts, from
  the start of the script to the picture: one part changed 6.7 -> 2.8 s, a window wider 10.7 -> 7.0 s, the first change after a pause
  9.6 -> 7.0 s. Small models and the milling machine take as long as before. Off: `CAD4AI_LATER=0`.
- `expect()` makes only the parts it names, not the whole model again.
- The warm process looks for unused Python objects after the run instead of 300 times during it.

### Added
- A time line of every build up to the picture (`cadtools/timeline.py`), and in `benchmark/change_speed/`: `measure.mjs` (sections of a
  change, before and after in turn), `same.py` (is a fast rebuild the same model as a full build), `turns.py` (tools and model time of a turn).

## [3.38.0] - 2026-12-25

The library's sizes against a second source, and designations one can order by.

### Changed (models with these codes are built differently)
- 68 families were compared with a second source (public tables, for bearings the engineering tables). Wrong and corrected:
  all-metal lock nuts **ISO 7042** (M12 is 13.3 mm high, not 14.9), square head screws **DIN 478 / 479** (DIN 478 had the spanner
  sizes of hexagon heads), low cap nuts **DIN 917**, tab washers **DIN 93 / 432 / 463**, blind rivets **ISO 15977**, heads of
  self-tapping screws **ISO 7049 / 7050 / 1479**; single sizes of ISO 7093 (M5, M20, M24), DIN 127 M8, DIN 436, DIN 508 slot 8,
  DIN 562 M10, DIN 7984 (M16, M20), slot depths of ISO 2009.
- Gone: ISO 7042 M3 and DIN 917 M20 (in no source). **ISO 10511** is a family of its own: thinner than DIN 985 from M8 up.

### Added
- Shoulder screws ISO 7379 with 6.5, 13 and 25 mm (6 and 12 are not in the standard; they stay, marked in `std info`), DIN 478 M24,
  DIN 917 M24, blind rivet d3, sheet 1.2 mm.
- `std info` and the library window say **"two sources"** where a second table gives the same size, "unverified" where not.
- The standard check names library screws, pins and keys in a **length nobody sells** (M8x33: 32 or 35).
- `bom` asks once for the **property class and coating** of screws and nuts; `"grade": "A2-70"` in parts.json or the class in
  the designation answers it.

### Fixed
- Designations that were no code or lost a size: `ISO 7379 10x40` came out as "ISO 7379 M8x53", keys without their form,
  T-slot nuts without the slot, gears, racks and sprockets without width or bore.
- `retain`: a shaft there was no time for is judged at the next look at the same model (it stayed "not judged" until a change).

### Tests
- `test_second_source` (sizes, status, every family's designation opens the same part again); `test_bom`, `test_standard`.

## [3.37.0] - 2026-12-25

A bearing unit judged as a whole.

### Added
- `retain` (after every export) sees two faults no part shows alone: a **shaft that slides out of its housing** with its bearings and rings
  on it (pushed 3 mm each way; what it runs into, what is screwed to it goes along until the housing stops it - a seal does
  not), and a **shaft seal with its lip turned away** from the bearings. Shafts there was no time for are named.

### Fixed
- Tilted bearings and seals are measured standing upright: `collide` on a tilted unit of 9 parts 31 s -> 7 s, `retain` 88 s -> 12 s, with the
  same distances, overlaps and places.
- A library part whose name begins with another part's name (`SEAL_2` beside `SEAL`) gets its own standard in parts.json.

### Tests
- `test_axial`: nine units, right and wrong, straight and tilted.

## [3.36.0] - 2026-12-25

The part, its counterpart and the check agree. An audit of the library and the tables by measurement: every counterpart tool
was cut into a body, the part put in and measured, every size both sources have compared, the standard check run on the real models.

### Changed (models with these codes are built differently)
- **Bearings with wrong sizes**: 73xx had the sizes of 72xx (7305 is 25 x 62 x 17, not 25 x 52 x 15), 23xx the widths of 63xx,
  30202 the sizes of 30302. Head heights of ISO 7379 M10 and M12 (9 and 11 mm).
- **One standard for a joint**: `st.key` and `st.circlip` give DIN by default, as the library part and its tools do; `std="CSN"` gives the
  book. A shaft by one and a hub by the other did not go together (d30: -0.1 mm).
- **Counterparts**: the hole of rivets, clevis and split pins is cut on the shank's side; `cbore` ends at the head's seat
  and has room for the spanner at hexagon heads; `anchor="flush"` in place() and cut() sinks the head below the point;
  square nuts get a square pocket; `shaft_seat` turns the shaft down instead of removing its core. Gone: `cbore` of set, wing and
  eye screws, `pocket` of flange and wing nuts.
- `st.screw_hole(.., "csk")` fits the socket head ISO 10642; slotted, cross and Torx heads: `"csk_slot"`.

### Added
- `cadtools.shaft`: `shaft([("bearing", "6205-2RS"), ("shoulder", 8), ("hub", 32, 30), ("ring",) ...])` gives the shaft with its seats,
  collars, grooves, keys and placed parts; `hub_joint(d, L)` one key for shaft and hub.
- `bolt_joint(.., recess=True)`: the head sunk in its counterbore.
- `st.bearing_life`, `st.bearing_for` (which bearing for a load, speed and life; checked on a maker's worked examples),
  `st.key_pressure`.
- Plain bushes ISO 4379; circlips DIN 471 / 472 in 57 and 55 sizes (33 and 28 before).
- The standard check sees a seat in another size than its bearing and groups of screw holes without a screw.
- Own families are found by `std find` and stand in the orientation.

### Fixed
- The standard check called 26 of 30 keyseats of the library's own tool wrong; it took cables, pipes and studs for dowel pins and
  missed grooves in bores modelled with their clearance.
- Threads are known by the part, not by an "M8" in its name: shoulder screws, KM nuts, sensors, sheet metal screws, inserts and marked own
  threads are no collision.
- A tapped hole keeps its thread in the viewer after a chamfer or a later cut; a plain hole of the same size gets none.
- An own family nobody filled in claimed every name with its word (`MOTOR_PLATE` was a 10 x 10 x 100 box).
- `place()` works without `anchor` for studs, shaft seals, forks and split pins. A 4 mm sheet measured as 4.0000001 is a 4 mm sheet.
- Table functions are found by Czech words (`can`: right one first in 25 of 30 questions, 10 before).
- Self-aligning bearings build in 1 s instead of 6 to 9.

### Tests
- `test_library_pairs` (every counterpart tool fits its part), `test_own_threads`, `test_thread_marks`, `test_shaft`; a fingerprint of every
  table (`strojtab/lock.py`) names a changed number.

## [3.35.0] - 2026-12-25

From a wish to the picture in seconds, and sections one can work with. Numbers: `benchmark/change_speed/`.

### Added
- **Sections**: the cut face in the colours of the parts, each hatched at its own angle (or one colour, without hatching); an arrow in the view drags the plane, six of them the box;
  *Slice* keeps only a layer behind the plane (a floor plan); fasteners or chosen parts can stay whole; *Look at cut*, *Through selection*, steps up to 500 mm or automatic;
  saved cuts, and saved views and projects keep the section. Shift+X shows the other side, `,` and `.` move by a step. A click on the cut face selects the part (which layer of a wall is it).
- **`cad4ai where M "window room b"`**: the source lines, parameters and parts to change for a wish in everyday words, 0.6 s on a house of ten files.
- **Warm builds**: `python model.py` of a script built before runs in a process that has CadQuery and the remembered operations in memory (2 parts 3.2 -> 0.2 s, a house 13 -> 5.7 s).
  Same output, arguments, folder and exit code; `CAD4AI_WARM=0` turns it off.

### Changed
- A section turned on costs a big model nothing: a house of 4608 parts 43 -> 9 ms a frame. The side towards the camera is the one cut away.
- After a save of a changed part the viewer shows it in 1.2 to 1.4 s (4 to 5 before); a house opens in 5.5 s (11 to 24).
- The hook does not wait for checks that took longer than its patience the last time, and all background checks run below normal priority.
- The report after an export says materials without a density in one line when there are many.
- `<model>.build.json` names the line that called a project's own helper instead of the line inside the helper.

### Fixed
- The store of remembered operations was trimmed by age alone: big shapes of one evening threw out all results of another project (its next build took 81 s instead of 15). Entries are compressed too.
- Edges behind a cut face were drawn over it.
- The warm runner of the Parameters tab kept the shapes of every run in memory, and the origin of a part from the first run.

## [3.34.0] - 2026-12-25

The model browser and the panels fit a small screen.

### Added
- **Panels of any width**: drag the edge of the model browser or of the details on the right (150 px up to 45 % of the window); double-click gives the default, the width is
  kept. Long names scroll sideways with a bar that stays at the bottom edge of the panel. The view no longer blinks while its size changes.
- **Collapse all** and **Expand all** stand at the head of the model browser; Collapse also folds sub-assemblies inside folded ones and clears the filter.
- Assemblies and sub-assemblies have a display style (shaded, with edges, wireframe) for all their parts.

### Changed
- The display and transparency buttons of a row in the model browser are always visible, also in a narrow panel, no longer only under the pointer.

## [3.33.1] - 2026-12-25

### Fixed
- `cad4ai can` finds the parts list, the mould check and the recognition of nameless parts also by everyday Czech questions (16 of 16 tried, before 13).

## [3.33.0] - 2026-12-25

Does it stand? And shorter waits after an export.

### Added
- **Does it stand?** (`cad4ai stand M --load PART=KG`): support, centre of mass, the tilt, the push at the top and the weight on the edge that tip it over, also with every
  door open and drawer out. After an export Claude is told when a movement of the product throws it over.

### Changed
- `function` keeps the answer for every joint whose parts and surroundings did not change; joints the hook had no time for are done at the next export (a controller with
  five freeform buttons: 26 s every time and never finished, now 0 s unless a button changes). `assembly`, `reach` and `stand` share one mesh (freeform lamp: 18 to 11 s).
- Distances from big freeform parts: the search for the nearest place is bounded (lamp shade against its bulb 12 to 0.5 s, same result); between nearly parallel
  surfaces it was up to 0.004 mm too long, now exact.

## [3.32.0] - 2026-12-25

Can the key and the hand get there?

### Added
- **Can the key get there?** (`cad4ai reach M`): hex keys (ISO 2936), sockets and spanners in real sizes are put on every screw and nut and turned. A fault when the parts
  the screw holds leave no room; otherwise which part has to wait. After an export of up to 150 parts Claude is told the faults. The same for hands: a finger tip at buttons,
  thumb and finger round knobs, four fingers round handles. Build window, "Tools and hands": Show draws the key or finger in its place, what is in the way turns transparent.

### Fixed
- `function`: a full turn in a hand-written motion.json no longer asks for an end stop (three crank mechanisms); "OK (reach 0 checked ...)" is "nothing checked"; bearings,
  gears and cranks without any described motion are named as not judged; a crash of the motion step is reported, no longer swallowed.

## [3.31.0] - 2026-12-25

Rebuilds stay on the screen, nameless parts are known by their shape.

### Fixed
- The first export after an update waited 11 s for the assembly check to compile: the start of a session prepares it, an earlier export says "not judged yet".

### Changed
- Parts of a foreign model without telling names are known by their shape (`cadtools/alike.py`: screws, nuts, washers, set screws, deep groove bearings, exact sizes
  only), for all checks and the parts list. `access` and `function` say "nothing checked" where they saw nothing, no longer "OK".
- A rebuild stays whole on the screen: the saved model is shown and every changed part takes its new shape as it is built (before: a minute of nothing, then the first
  parts of an empty model). Nothing is written while the parts come out as saved. Setting "Live geometry steps": "Rebuilds from zero" keeps the old way.

## [3.30.0] - 2026-12-25

Flat blanks, assembly drawings, foreign STEP files.

### Changed
- After every export of a model with up to 150 parts Claude is told which parts cannot be put in or taken out as modelled (measured on ten real models: one report, a real fault).
- `bom`, `assembly`, `fits` and drawings read designations from part names of foreign STEP files, take `designation` in parts.json for `standard`, and count a bearing
  drawn as rings and cage once.

### Added
- **Flat blank from the finished shape** (`cad4ai unfold M PART --out F.dxf`, Build window, a page of the drawing): any bent sheet part, also from a foreign STEP, becomes
  its blank with true holes and bend lines (angle, direction, radius). It agrees with the sheet library to 0.001 mm; what is no sheet is refused with the reason.
- **Assembly drawing** (`cad4ai drawing M --assembly | --exploded`, Build window): the machine in space with item numbers and the parts list. A number points where its
  part is really seen; parts that cannot be seen are named. Exploded, the way out is computed by itself. 1092 parts: 87 of 119 items numbered in 100 s, taken apart 110.

## [3.29.0] - 2026-12-25

From a model to the workshop: order of assembly, drawings of made parts, proposed fits.

### Added
- **Workshop drawings** (`cad4ai drawing M [PART]`, Build window): views in first angle projection with hidden edges, a section when the inside matters, running
  dimensions, diameters, holes with depth, counterbore and thread, corner radii, chamfers, a picture in space, a title block; SVG, DXF, or a page per part to print. Every
  number is measured on the exact shape; fits, tolerances and roughness are taken from parts.json or asked for. 23 made parts of a milling machine in 37 s.
- **Fits proposed** (`cad4ai fits M`): bearing seats, dowel pins, shaft seals, keyed hubs, keyways and ring grooves with the reason and its assumption; on the
  drawing in brackets until a person confirms them. Two made parts on one diameter are asked about.
- **Order of assembly, computed** (`cad4ai assembly M [--write]`, "Work out the order" in the Build window and the exploded view): in what order and direction
  the parts go together, which of them form sub-assemblies on the bench, and what cannot be put together as modelled. No tokens; a milling
  machine of 1092 parts takes 72 s. With `--write` the viewer plays it and shows an exploded view in which nothing overlaps.

## [3.28.0] - 2026-12-25

From a shape pulled by hand to the list of what to buy: organic bodies in the hand of the person, lattices, and "Build it".

### Added
- **Pull an organic body by hand** (Shape tab, `Cage.tune`): drag the points of its cage in the view, the smooth surface follows in about 1 ms, then the exact
  model is built with it; mirrored sides, neighbours that follow, undo. The pulls stay beside the script and survive its changes.
- **Build it** (`cad4ai bom M`, Build window): what to buy (counted by designation, rails and screws of one type by length), what to cut from bars with
  a cutting plan and the rest of each bar, what to make with material and mass, and what is still open. Spreadsheet and page to print, Czech or English.
- `subd.skin`: nodes and struts become one smooth solid with melted joints (branched brackets, trees, frames); `subd.lattice`: cubic, bcc and
  diamond lattices for printing, joined to other parts by an ordinary union.

### Changed
- Freeform solids with many faces are built about twice as fast.

## [3.27.0] - 2026-12-25

The viewer as a CAD window: start page, model browser, versions with pictures, and big models at a quarter of the frame time.

### Added
- `subd.from_views`: one or two silhouettes become an organic body; handles and spouts get a round section of their own width.

- **Start page**: recent projects with pictures, search, pin; pictures of models never opened here are made on their own.
- **Model browser** in the left panel: a tree with the document as root, eye in front of every row, equal parts together (`FOOT_PAD x4`),
  named views; a click selects in the view and back. **Title bar** with the file commands and the open documents as tabs.
- **Versions** have a picture, a name, what changed against the one before (added, removed, reshaped, moved) and a star that keeps them for good.
- `cad4ai app`: CAD4Ai in a window of its own without a Claude session; `--shortcut` makes a desktop icon.

### Changed
- `dfm --process mould` judges the whole surface and reports **undercuts** with places and with the other pull directions; before, it looked at the
  middle of each face and called a hollow kettle mouldable. Walls of freeform parts: 12.8 -> 2.5 s.
- Big models are drawn from merged chunks: milling machine 17.6 -> 4.1 ms per frame, 2260 -> 24 draw calls;
  house with 4608 parts: 129 -> 7 ms.
- **The viewer updates only what changed**: parts whose shape, place and colour stayed keep their place in the scene, equal meshes are
  analysed once, and the server announces a change at once instead of being asked every 1.2 s. Milling machine, 1130 parts:
  an update takes 0.3 s (before about 3 s), a complete rebuild of the scene 0.6 s.

### Fixed
- Edges shone through plates and faces flickered after switching tabs or a long zoom: the clip planes now follow the camera.
- Two viewer servers could listen on one port on Windows and answer in turns, the old one with old code (`tests/test_one_server.py`).
- The lock a killed process left blocked others for up to 15 minutes; it is taken over at once (`tests/test_lock.py`).
- `cad4ai photo` compiled its renderer again on every call when numba was loaded before its cache folder was set.

## [3.26.0] - 2026-12-25

### Added
- **Live geometry steps** (`cadtools/live_steps.py`): while a model script runs, every extrusion, loft, surface, cut and
  fillet appears in the viewer the moment it is computed, with nothing to write in the script and no tokens. A result
  takes the place of what it was made from, a cutter is there until it has cut. A helper process draws
  them; meshing inside the script showed 3 states of a freeform grip (97 steps), now 25, for 0.5 s of a 30 s run. Setting "Live geometry steps": new models
  (default), rebuilds too, parts only. The viewer asks every 0.25 s while a script runs (before 1.2 s).

## [3.25.0] - 2026-12-25

Organic shapes as real CAD solids, and photographs to judge them by. Nothing here needs another program.

### Added
- **`cadtools.subd`: a coarse cage becomes an exact B-spline solid.** Handles, spouts and branches that melt into the body, creases from
  soft to sharp, even walls (measured 2.996 to 3.000 for 3 mm), two-material layers that fit without a boolean, surface textures;
  `from_mesh` turns a sculpted or scanned mesh into a solid and says what it lost, `from_blend` reads cages of Blender files.
- **`cad4ai photo M`: a studio photograph** by an own path tracer (`cadtools/trace.py`, numba): plastics, metals, rubber, glass, wood, soft edges.
- Guide `skills/cad-form/organic.md`; examples `konvice` (kettle, 5 parts) and `rukojet` (tool grip with a ribbed rubber layer).
- `benchmark/designer/`: does Claude design better with this version? 28 briefs in 10 areas (sheet metal, standard parts, tables,
  assemblies, mechanisms, frames, form, plastics, judgement) with criteria fixed beforehand, a grader that measures the geometry,
  blind questions for a person and a report per area (`tests/test_designer_bench.py`, `tests/test_designer_refs.py`).

### Changed
- **Checks of freeform parts are 4 to 10 times faster** (`cadtools/free.py`): box and distance come from a triangulation refined on the
  exact surface. Kettle: summary 13.6 -> 3.9 s, collisions 55 -> 15 s. Seated freeform parts are judged by their measured depth, an
  overlap of 0.02 mm is still found (`tests/test_free.py`). The box of a cut freeform body no longer reaches beyond the cut.

## [3.24.0] - 2026-12-24

The guidance becomes a manual of the tools: a strong model needs to know what is here and how it is called, not how to
design. Library, tables, checks, viewer and SolidCraft stay as they were.

### Changed
- **Skills are shorter and state facts.** `cad-tools` 4613 -> about 1100 words, `cad-form` 2002 -> 1000, `cad-review`
  986 -> 550, `cad-self-enhance` 2009 -> 530. Nothing of the reference was dropped: `cad-tools/commands.md`, `library.md`,
  `moving-parts.md` and `cad-review/rounds.md` are read when needed. Prescribed workflows, gates and sign-offs are gone.
- **One orientation instead of three overlapping texts.** The mod no longer adds its CAD conventions to every chat
  (also those without CAD); a CAD session gets one short orientation plus four working rules.
- **Book-keeping stays out of design sessions.** The self-enhance duties, the "record how you solved it" requests and the
  Stop hook that held a session up now apply only in the plugin's repository. Solved failures are still recalled everywhere.
- Library candidates are reported only for the model they are in, two at most; one long turned part is no profile.

### Fixed
- **A library part keeps its identity under any name.** `place("6204-2RS")` added as `BRG_FIXED` was no bearing for the
  checks: `retain` skipped it and answered "OK (0 shaft parts)", the inspector called its balls and rings a split part. The
  export now records what `parts.place()` put there and `parts.json` gets standard, type and pieces
  (`tests/test_library_identity.py`).
- `retain` says "nothing checked" instead of "OK" when it recognised no part.
- A saved portable project lacked `skin.js`, so its viewer would not load (`tests/test_guards.py`).

### Merged
- Two different builds were called 3.23.1: the local one, and the one published on GitHub with Codex support (`AGENTS.md`,
  `.codex-plugin/`, `preview.py`, skill `cad4ai`, `docs/engineering-workflow.md`). 3.24.0 contains both. The workflow document
  is the manual for clients without hooks; Claude Code gets the short orientation instead. The version is one number
  everywhere, checked by `tests/test_engineering_workflow.py` (both manifests, the README badge, this changelog).

### Added
- `tests/test_guidance_lean.py`: budgets for what every session pays for, and no reference file without a pointer.

## [3.23.2] - 2026-12-15

### Fixed
- **An engine without its case moves in SolidCraft.** A part with `"role": "anchor"` (a main bearing whose case is
  not modelled) was carried with the crank by bore inference, so nothing stood still and SolidCraft made no joint.
  An anchor now always stands still (`tests/test_motion.py`).

## [3.23.1] - 2026-12-15

### Fixed
- **Keyed hubs fit their key.** The `DIN 6885` hub tool started the groove 0.5 mm below the shaft surface, but the
  bore arc drops lower at the key flanks (0.58 mm for key 8 in a 28 bore), so slivers of the hub stayed inside the
  key and a gear on a keyed seat collided with it. The groove now starts b/2 low, inside the bore
  (`tests/test_key_hub_groove.py`).
- **A crank unit moves whole.** A crank whose subassembly held half the model or more (a built-up crankshaft with
  needles, bearings and gears) turned alone, because that subassembly was taken for the whole machine. When crank,
  rod and slider each have their own subassembly, the crank's is a unit (`tests/test_motion.py`).

### Added
- `skills/cad-tools/engines.md`: how makers build a crank, rod and piston, the flywheel-vs-skirt and balance-factor
  numbers, and the checks that matter (from the 249 cc single `jednovalec_250`).
## [3.23.1 on GitHub, "for AI clients"] - 2026-12-15

- Shared mechanical design workflow for Claude Code, Codex and clients with project instructions.
  Record sizing, catalogue and table evidence before handoff, including manual checks without hooks.
- Added Codex plugin metadata and a local preview launcher. The SolidCraft panel is unchanged.

## [3.23.0] - 2026-12-14

### Added
- **The SolidCraft look for the whole CAD4Ai environment.** A switch "Vzhled: Claude / SolidCraft" in the status bar
  of every page turns the 3D viewer, the dashboard beside SolidCraft and the construction canvas into SolidCraft's
  window: its slate panels and viewport, blue accent and active-tab pills, ribbon-style group captions, the flat
  Browser tree, its HUD boxes, the view cube, the axis colours, the selection colour and the 3D background and grid.
  The colours were measured pixel by pixel from the SolidCraft window. The choice is the setting `ui.skin`, shared
  by every page and browser (`viewer/skin.js`, `tests/test_skin.py`).

## [3.22.1] - 2026-12-14

### Fixed
- `setup/setup.ps1` and `setup/backup.ps1` did not parse in Windows PowerShell: `"$name:"` in a string is read as a
  drive reference. Written as `${name}:`; `tests/test_setup.py` now parses every setup script with PowerShell's parser.

## [3.22.0] - 2026-12-14

### Added
- **The plugin sets itself up on a new PC.** `setup/setup.ps1` (one line: `irm .../setup/setup.ps1 | iex`) installs
  Git, Python 3.13 and the GitHub CLI by winget, the Python packages of `setup/requirements.txt`, the plugin in Claude
  Code and, with access to the private backup repository, restores the person's own data (memory, self-enhance log and
  solution memory, own part families, history, skills). It never overwrites a file. `setup/backup.ps1` keeps that
  private backup (moved here from the backup repository, which now only points to it; sources over 95 MB are named,
  not pushed).
- `cad4ai setup [--fix]` checks python, packages, app folder, plugin in Claude Code, private data and the SolidCraft
  panel, each with its fix; SessionStart says first that a PC is not set up (`cadtools/setupcheck.py`,
  `tests/test_setup.py`).

### Changed
- Know-how that lived only in memory notes is in the plugin: helper scripts need `if __name__ == "__main__"`, critical
  things are never deleted on a vague "clean up" (CLAUDE.md), how to extend the engineering tables from the book
  (strojtab README), reinstalling the SolidCraft panel from code (skill cad-solidcraft).

## [3.21.0] - 2026-12-14

### Added
- **Development compass `docs/DIRECTION.md`**: the north star, six pillars (what serves each, its state and gap), the
  arc of the stages 0.23-3.21, decisions and dead ends (with the numbers that closed them) and the frontier (next steps,
  each with a hypothesis and a measure). It names the pattern of the history - every stage built a capability that was
  then not used until something brought it to the moment of use - so sessions can predict and judge new work by it.
  CLAUDE.md and the orientation point to it; `tests/test_direction.py` fails when it falls two minor versions behind.
- `cad4ai self-enhance roadmap` names the pillar of each idea (`selfenhance.pillar_of`).

## [3.20.0] - 2026-12-14

### Added
- `cad4ai standard` checks more features against the engineering tables: **keyseats** in shafts (width and depth vs
  `st.key`), **undercuts** at shoulders (depth and width vs `st.undercut`), and the **shaft and housing shoulders beside
  library bearings** (vs `st.bearing`: the inner ring must rest on at least the table's shoulder, the outer ring on at
  most the table's housing shoulder). Circlip grooves are now told from undercuts by their neighbours on the axis
  (same diameter both sides = circlip groove, a shoulder on one side = undercut), on stepped shafts too.

### Fixed
- A long round shaft with a keyseat or a flat was reported as a dowel pin; a short part with pockets (a piston) as a
  shaft with keyseats.

## [3.19.0] - 2026-12-14

### Added
- **Standard first (design rule 21)**: the plugin says WHY the library and the engineering tables exist (bought not
  made, proven, tools and spares, documented) and the order of choice: a library part as is -> adapt the design to its
  nearest standard size -> a standard part modified -> a custom part only with `"custom_reason"` in parts.json. The
  same for features and sizes (strojtab grooves, keyseats, undercuts, sheet thickness, drills). In the orientation,
  skill cad-tools and the design rules.
- **`cad4ai standard M`** (also in the after-export report): custom parts compared by SHAPE with standard ones -
  washers (ISO 7089), dowel pins (ISO 2338), hex nuts (ISO 4032), metal sheet thickness (ČSN series) - and circlip
  grooves on shafts and in bores compared with the tables; the nearest code and the cut to use are named. Library
  parts and parts with `custom_reason` are left alone. Each check is measured in the solution memory.

### Changed
- One source of truth: the library's counterbores for socket screws come from the tables (DIN 974 depths, e.g. M8
  8.6 -> 9 mm); `tests/test_library_tables.py` keeps washers, nuts, circlip grooves, clearance holes and counterbores
  equal in the library and the tables.
- Growing the library: a shape repeated in one model is that project's part (no longer suggested as a family); the
  suggestion and the own-family template ask for the standard or catalogue source.

### Fixed
- Solution memory: a traceback cut before its exception line is no "pass".

## [3.18.1] - 2026-12-14

### Fixed
- The thin-part check of 3.16 made the motion of a big house 3x slower (many thin boards in the doors' sweeps): a thin
  part the mover's own oriented box meets at both poses of a step is left out of the fine steps. House 59 -> 27.5 s
  with workers (163 -> 81 s in one process), every joint the same; scenarios unchanged (benchmark round 7).
- `CAD4AI_MOTION_WORKERS=0` means "this process only" (it was read as the default).

## [3.18.0] - 2026-12-14

### Changed
- **Motion of buttons and slides against freeform parts ~2x faster and complete**: the remote control took 70 s and all
  5 buttons ran into the time budget (stroke guessed); now 37 s with every stroke found. Against a freeform part the
  search measures the exact distance first (no boolean when it is positive) and jumps by it (conservative
  advancement); between analytic parts nothing changed (`benchmark/motion_speed` round 6, all 25 scenarios right).

## [3.17.0] - 2026-12-14

### Fixed
- **Automatic motion: all 25 benchmark scenarios right** (`benchmark/motion_speed`, rounds 4-5):
  - a joint's collision search carries the joints that sit on it (`on`): a knob on a door made the door stop at
    95.7 deg, the search let it open 104.9 deg;
  - a slide blocked both ways along its longest side (a drawer wider than deep) slides along the side it is free
    along, instead of its width.

## [3.16.0] - 2026-12-14

### Added
- **`cad4ai views --focus PART_ [--margin]`**: a detail view framed on those parts, the others cut exactly to the frame
  and drawn grey; **`--clip "x<=120"`** cuts the model by a plane (a cutaway). No more own matplotlib renders for
  detail checks.
- Inspector: `"pieces"` in parts.json may be a list of counts or `{variant: count}` (variants share one parts.json).

### Fixed
- **The motion search jumped over thin parts**: a door opened 180 deg through a 1 mm rod (truth 43 deg). Parts thinner
  than a step's travel that meet the sweep are tested again in fine steps (benchmark round 2: every other answer the
  same, `benchmark/motion_speed/README.md`).
- **A part turned in the model got a world axis**: a tilted carriage slid along X, a tilted lid without a knuckle
  swung about a world edge. The slide axis, the press direction and the hinge edge come from the part's own oriented
  box when it is not aligned with the world (benchmark round 3; aligned parts unchanged).

## [3.15.0] - 2026-12-14

### Added
- **Nut pockets from the library**: `cut(body, "ISO 4032 M5", "pocket" | "pocket_open", at=.., up=..)` for every hex
  nut family, in the nut's own frame (0.2 mm play; the open one reaches +Z). A hand-made `polygon(6)` pocket was 30 deg
  off from the nut `place()` puts there.

### Fixed
- An own library family wins over the built-in code matching: "OKNO 1250x1450" was read as a 12xx bearing and
  "OKNO 912x600" crashed on the "912" of ISO 4762. The own-family folders are checked at most every 2 s, so a library
  lookup costs 0.12 ms instead of 0.56 ms.
- The viewer server starts no successor after a code change in tests and demos (`CAD4AI_NO_RESPAWN=1`, set by
  `run_all.py`): a test's successor once answered instead of the real dashboard.
- Solution memory: a traceback with its head cut off (`| tail`) is still a failure; a failure in a pipeline is blamed
  on the script its traceback names (an inline `python -c` after a cad4ai command is not cad4ai).

## [3.14.0] - 2026-12-14

### Changed
- **`import cadtools` about 190 ms faster** (the cadquery import hook no longer loads importlib.abc): every hook call,
  every cad4ai command and every model script saves it; hooks post 450 -> 381 ms, pre 440 -> 354 ms.
  `tests/test_hook_speed.py` keeps the import light and each hook mode within a budget.
- **Exact volume of freeform shells**: OCCT's default integration read a lofted shell 2.1 % low; `core._props` checks
  freeform solids against the triangulation and integrates adaptively when they differ by more than 1 %
  (`benchmark/mass_accuracy/`).
- Solution memory, from its review: the failure is the line ending the last traceback; all runner passes are checked;
  `cases.prune()` runs daily; the Stop hook reads only new transcript bytes and takes "recorded" from `--tool`; it does
  not ask about non-CAD tool families in the plugin repository; solved cases are not crowded out of searches.

### Fixed
- A stated material missing from the density table was silently steel (a cardboard box weighed 107 kg): `mass` and the
  after-export report now name such parts; the table gains packaging, board and building materials; short keys
  (al, pe, cu, ti) match only at a word start ("minerální" is not aluminium, AlMg3 is).

## [3.13.0] - 2026-12-13

### Added
- **Solution memory: what was solved once is known the next time** (`cadtools/cases.py`, design
  `docs/design/2026-12-13-solution-memory-design.md`). A failure of a script, a test or a cad4ai command becomes a case
  (one signature for runs that differ only in paths and numbers). When it was solved before, the hook adds the cause,
  the fix that worked, what did not help and the regression test to the tool result; when a failed subject passes
  later, it asks once to record how (`self-enhance solved ID --cause --fix --tried --test`, `--failed`, `--dismiss`).
- **Recipes**: procedures a session worked out (how joints are built in SolidCraft, the order a tool needs) are kept
  with `self-enhance recipe --title --when --tool --step --pitfall`. A new Stop hook notices a session that explored
  one tool family (many calls with failures or look-ups, or probe scripts) and asks once to keep the recipe. Recipes
  come back by themselves on a matching prompt and on the first SolidCraft / Mitcad / cad4ai-subcommand call of a
  session; `--worked` twice offers them for the skill.
- Results of `cad4ai optimize` and `run_all.py` are kept as measures; `self-enhance cases <words>` searches all of it,
  `cad4ai can` and the web-search hint include solved cases and recipes.
- Rule "a fixed bug gets a test" (CLAUDE.md): `review` and SessionStart list plugin fixes without a regression test.

## [3.12.0] - 2026-12-13

### Changed
- **Repository tidied and kept lean.** `benchmark/models/{frezka,legpress,dum}/` hold only the models (script,
  libraries, context, parts.json, intent) and one `zaloha/`; measuring scripts stay in `benchmark/{faults,cycle,
  motion_speed,sc_chains}/`. `examples/` = one model per folder, folder = script name (`mys`, `ovladac`, `plochy`
  instead of `form_*`; `knihovna` is the complete library catalogue, replacing `knihovna`, `knihovna_komplet` and
  `katalog`). Specs and plans of bigger changes are together in `docs/design/`. Every reference in code, skills, docs
  and tests follows.
- Generated review outputs (`*.insight/`, `*.inspect.*`, `*.understanding.*`, `*.build.json`, `*.variants.json`) are
  ignored by git.

### Removed
- The house project's documents, calculations, electrical drawings, helper scripts, test fixtures and the older backup
  from `benchmark/` (the project keeps them in its own folder), the review notes of the milling machine (their lessons
  are in `LESSONS.md`), raw research notes (the report stays), `examples/zavit_test`, session notes in the root.

### Added
- `viewer/tests/test_repo_hygiene.py`: fails on a root entry that does not belong to the plugin, on documents,
  drawings or archives in `benchmark/` / `examples/`, and on more than one backup per model. CLAUDE.md: "Keep the
  plugin lean".

## [3.11.0] - 2026-12-13

### Added
- The orientation says why the plugin exists and the four principles every doubt is decided by (the PC computes,
  Claude decides; nothing from memory; measured, then done; what a session learns stays in the plugin).
- The orientation cannot be missed: SessionStart gives it again after /clear and compaction, and a session that started
  outside a CAD folder (a new, empty one) gets it with its first CAD prompt (new UserPromptSubmit hook, once per
  session, Czech and English CAD words). Tested in `tests/test_capabilities.py`.

### Changed
- Releasing: local first (version, commit, `claude plugin update` from this folder), GitHub now and then without
  waiting for CI; tests of the touched area before a local release, the whole suite before a push (CLAUDE.md).

## [3.10.0] - 2026-12-13

### Added
- **Claude knows the whole plugin from the first message.** The SessionStart hook now opens every CAD session (and
  sessions in the plugin repository) with an orientation: what CAD4Ai is, how the PC, the hooks and the viewer share
  the work, what never to model by hand, the workflow, the skills, and live counts (49 commands, 137 part families,
  62 engineering-table functions, skills, agents), built by the new `cadtools/orient.py` from the plugin's own sources,
  so it cannot go stale.
- `cad4ai can` prints that orientation; `cad4ai can --full` the whole inventory (every command with its help, skill,
  agent, part family with an example code, table function, cadtools module, hook); `cad4ai can <words>` (Czech or
  English, word forms folded) finds the matching signpost rows, commands, table functions, modules and part families.
- Before a WebSearch / WebFetch in a CAD folder the PreToolUse hook adds what the plugin already has for the query
  (a "pojistný kroužek na hřídeli" search gets `st.circlip` and DIN 471); a query with nothing in the plugin gets nothing.
- `docs/CAPABILITIES.md`: the signpost "need -> command / library / table / skill" with the orientation block; skill
  cad-tools points to it. `tests/test_capabilities.py` fails when a command, skill, agent or module is missing from it.

### Fixed
- Hooks read their JSON input as UTF-8: on Windows it was read as cp1250, so Czech text in a command, a path or a
  query reached the hooks garbled.

## [3.9.0] - 2026-12-13

### Added
- **Self-enhance keeps what a session learned, not only what went wrong.** `cad4ai self-enhance learn --what ..
  --area .. --into <plugin file> --when <situation> [--tool benchmark/..] [--evidence ..]` logs a lesson (a technique
  that works, a limit of a tool, a measured number, an approach that failed and why). It counts as kept only when the
  file exists in the plugin, the SKILL.md of that area (or CLAUDE.md) points to it, and its measuring tool is in the
  plugin, not in a scratch folder; `self-enhance lessons --open`, `review` and the SessionStart line list what is
  missing. The miner flags CAD and plugin sessions that ran 3+ probe or measuring scripts in a scratch folder and kept
  nothing (`knowhow:lessons-not-kept`; 25 of the last 50 such sessions). Skill cad-self-enhance: "When we learned
  something"; CLAUDE.md: "What a session learns stays in the plugin".
- `skills/cad-solidcraft/mechanisms.md`: what SolidCraft's joints can and cannot do, the clamped-link recipe for a
  motion that is not one joint, the energy chain as the worked example, what did not work, the measured costs and how
  to test; skills cad-solidcraft and cad-motion point to it.
- `benchmark/sc_chains/`: `bench.py` (conversion, open, syncs, one-part edits, motion change, save; rigid against rolling
  chains) and `drag.py` (a real mouse drag in a SolidCraft window of its own), with round 1 in the README.

## [3.8.1] - 2026-12-13

### Changed
- Repository tidy-up: `klikovka/` moved to `examples/klikovka/` and `start-viewer.bat` to `viewer/start-viewer.bat`
  (paths in README, `.gitignore`, `commands/cad-open.md` and the motion benchmark updated). No behaviour change.

## [3.8.0] - 2026-12-13

### Added
- **Energy chains move in SolidCraft.** SolidCraft bends no body and couples joints only linearly, but it clamps a
  coupled value to the joint's limits, and that is enough for a chain: every link gets a slider on a bodiless helper
  component (the moving run, 2 * max(t - pi R, 0)) and a planar joint on it (rolling round the bend: x and angle
  clamped to the half circle), all coupled to the axis that drives the chain's moving end. Dragging the gantry, the Y
  carriage or the Z plate of the milling machine rolls all three chains, 59 links, at 35-42 ms a step; a link stays
  within 1.8-3.5 mm of the exact chain the viewer lays out (a rigid link cannot follow the chord exactly). The helpers
  are under one component "CAD4Ai energy chain helpers", count in no bill of materials and go with the motion.
  The cables inside a chain do not bend yet: they ride on the chain's carrier as before.

## [3.7.1] - 2026-12-13

### Changed
- **Fewer exact booleans in the motion search.** A pose of a moving part needs no boolean against a part whose box meets
  the moved box by no more than the collision tolerance (the common volume is at most the box intersection); the moved
  box comes from the 8 corners of the home box, so most poses also need no moved copy and no measured box, and a home
  overlap is measured only when a pose needs that part. A freeform press cap 3.8 -> 1.3 s, 100 doors in one model
  18.6 -> 14.0 s, the milling machine 7.8 -> 5.8 s; every joint the same, number for number.
- `benchmark/motion_speed`: 25 assemblies with a known answer (doors in 4 orientations and exported open, lids without
  a pin, slides up to 3 m and tilted, buttons, knobs, a knob driving a slide, a knob on a door, a crank, freeform parts,
  a 1 mm rod, 100 doors, 3046 fixed solids) and a runner for speed and correctness. It found, not fixed yet: a 5 deg
  hinge step can swing a door through a thin rod; a knob on a door is not carried in the door's own search; a slide or
  lid turned in the model gets a world axis.

## [3.7.0] - 2026-12-13

### Changed
- **The joints follow an export in seconds, also into SolidCraft.** `motion.json` is derived after every export (in the
  hook, before the joints go to SolidCraft); on the container house (4600 solids, 42 doors, windows and drawers) that took
  78 s each time. A joint whose geometry within its reach did not change now comes from a cache (its key: the spec, the
  moving parts and every part the sweep can touch, by shape and placement), so a house exported after a change in its
  kitchen searches only the kitchen: 3 s. A cold build (a change that moves the whole house, a new version) is shared by
  worker processes and starts with the slow joints: 22 s instead of 78 on the house, 44 s instead of 167 on the freeform
  controller, 7 instead of 12 on the milling machine; a small model is done before a worker is ready. The boxes the
  search needs come from the manifest instead of being measured (16 s of the 78). Every joint of the house, the milling
  machine, the crank and the controller is the same as before, number for number.
- Two builds of one model (the export hook and SolidCraft's own rebuild) no longer run side by side: the second one
  waits and finds the joints done.

### Fixed
- **A knob or wheel (`"motion": "rotate"`) stopped at half a turn**, in the viewer and in SolidCraft (limits -180..180
  deg). It turns round and round now, like a crank; one that drives another joint by a ratio (a screw and its carriage)
  keeps its limits, so the driven part does not jump back by a turn.

## [3.6.2] - 2026-12-13

### Fixed
- **A design saved before 3.6.1 kept dragging slowly** until its model was exported again: the milling machine in
  SolidCraft still drew 2 frames a second days later. The panel's process now brings the design of every model once shown
  up to date when it starts (a new version starts a new process), open or closed. Measured on the milling machine changed
  over this way: 13 ms a frame for the gantry.
- What a click selects decides the speed of a drag: with SolidCraft's selection mode **Faces** a click on the part picks
  a face or a vertex and the drag takes 465 ms a frame; **Parts** 14 ms, **Components** 15, **Bodies** 37. The skill
  says so.

## [3.6.1] - 2026-12-13

### Fixed
- **Dragging a moving part in SolidCraft jerked** (since 3.4.0): a milling machine drew about 2 frames a second, a house
  one. What moves is now linked as one component, so SolidCraft moves it on the graphics card: 18 ms a frame on the milling
  machine (440 before), 28 ms on the house (800 before), measured by a real drag in its window. A design is changed over at its
  next update (4..8 s, once); joints, pose, colours, notes and hidden parts stay. Files that an exploded view takes apart
  keep their parts as components and still drag slowly.
- Known limit of SolidCraft: with a face or an edge of the moving part selected it redraws the whole model at every frame.
  Press Esc before dragging.

## [3.6.0] - 2026-12-13

### Added
- **Every update of a design in SolidCraft is checked**: all parts, parts files and joints must have arrived (under 0.1 s
  on 1,130 parts). What is missing is named in the panel's status line, in the panel's Checks and in the report Claude
  gets after an export. `cad4ai sc check M` also compares every part's volume and the place of those that stand still.
- **Checks in the SolidCraft panel** runs the assembly checks as well: what holds every part, can every screw come out,
  the inspector, shaft parts held and fittable, function. Before it showed collisions, validity and `expect()` only.

### Changed
- **`cad4ai views` is drawn with VTK**: a milling machine of 1,130 parts takes 19 s (57 s the first time) instead of
  5 min 22 s, the same picture again comes at once. Edges are drawn, names stand only on parts that are seen in that view,
  and a highlighted part hidden behind others in every view is reported (`not_visible`).

### Fixed
- `cad4ai convert` gave up with "access denied" when another program held the new folder for a moment; it waits now.

## [3.5.1] - 2026-12-13

An outside audit of 3.3.0 (15 measured findings, 4 risks) and what the check of its fixes turned up.

### Fixed
- **A parameter preview could lose files of the project**: a script that renamed or deleted one did it for real, and
  `shutil.copy2` wrote over the real file. A preview now works on staged copies; the project stays as it was.
- **Saving a preview while the script exported** could leave a model whose manifest named missing shapes. Both use the
  same lock, and a model or script changed in the meantime is not overwritten.
- **A value changed in the SolidCraft panel with a script that failed late** kept the new shape with the old value. The
  build is staged first; script and model are replaced together or not at all.
- `@cached_part` returned the old part when a size came from another module or from a file read with `pathlib`. Other
  inputs can be named: `@cached_part(dependencies=lambda: ...)`. Parts are built once more after an update of the library.
- Collisions in the viewer: crossing bars without a vertex inside each other, and a part wholly inside another one during
  motion, were shown as contact or not at all. Parts touching at home are checked during motion too; a slow pair gets
  the quick test while it moves and is measured when it stops.
- The section outline, zoom to a part and the section range follow the motion of a mechanism.
- A STEP changed beside an unchanged STL is a new version; restoring brings both back.
- Parts of the same name keep their own colour and visibility. A model that fails to load leaves the old one on screen.
- A preview of a script that names its output after itself (`Path(__file__).with_suffix(...)`).

### Changed
- Faster: choosing the pairs to check for collisions, edges under the pointer, finding a model's script, one copy of the
  geometry less in memory; a change of `.parts.json` no longer converts the STEP again.
- Version history deletes shapes that no kept version uses (the versions themselves stay).
- Viewer tests take three.js from `viewer/deps` (`npm ci --prefix viewer/deps`).

## [3.5.0] - 2026-12-13

### Added
- **The dashboard follows SolidCraft**: it shows the model whose design is in front, parts selected in SolidCraft are marked
  in the list, and a click on a part's name selects it there (Ctrl adds). Its line under the title says when SolidCraft is
  closed or has no free connection.
- **CAD4Ai window** and **Save model** on SolidCraft's Model tab, icons on the panel's buttons (SolidCraft plugin 0.3.0:
  install `cad4ai.zip` again). The button starts the dashboard's own server and opens it as a narrow window;
  also `cad4ai sc dashboard [model]`.
- In the dashboard **Save changes** builds and saves in one step; there is no model in it to preview.

### Fixed
- A parameter saved in the viewer, or a version restored there, did not reach SolidCraft.

## [3.4.0] - 2026-12-13

### Added
- **Motion in SolidCraft on models of any size** (until now only up to 200 parts): what moves together gets parts files of
  its own and `motion.json` becomes joints between them, with limits and carried joints. New are gear ratios (motion
  links), crank linkages (a closed loop, the piston can be dragged too) and loose (`free`) parts; an energy chain rides on
  its carrier but does not bend. Checked against the viewer's kinematics on a milling machine (1,130 parts) and a house
  (3,646 parts, 42 doors and drawers). Opening takes as long as before, a change shows about 0.2 s later.
- The pose, the person's own joints and the place of loose parts stay when the motion changes. What stands still is
  grounded. A part that goes over into another parts file keeps its colour, notes and place in exploded views.
- A design that is not open gets new parts files and joints as well (before: only when it was shown again).
- `cad4ai set M motion ...` and a parameter changed in the SolidCraft panel update the joints too.

### Changed
- An existing design is rearranged once, at the first update: about 15 s for the milling machine, 20..50 s for the house.

### Fixed
- **Face colours in SolidCraft** were on the neighbouring face, and a model with its first face coloured did not open.
- Joints of a model whose last `motion` key was taken out stayed in SolidCraft.

## [3.3.0] - 2026-12-13

### Added
- **Dashboard beside SolidCraft** (`?dash=1`): the viewer's page without the 3D view, for a narrow window next to
  SolidCraft, with the same icons and panels: parts, parameters with sliders, variants, versions, notes, disassembly steps,
  mass, checks, computations, insight. No mesh is loaded (`GET /api/partslist` reads the model's manifest): a house of
  3,173 parts opens in about 1.5 s. It does not follow SolidCraft's open design or selection yet.

### Fixed
- **Save in the SolidCraft panel emptied `viewer-state.json`** of a saved project (dimensions, saved views, paint, markers,
  pinned parameters, hidden parts; since 3.1.0). A save that does not know a part of that state now leaves it alone.

## [3.2.1] - 2026-12-13

### Fixed
- **SolidCraft without a free connection** (every open chat with SolidCraft's MCP server holds one) was reported as "not
  running" and the change never reached the design. The message now names the real cause, and CAD4Ai keeps trying and
  updates the design by itself once a connection is free. Save in the panel says when the design was not saved.
- The panel's process keeps one connection to SolidCraft instead of opening one for every action, and opens it again after
  SolidCraft was closed.

### Added
- Design and plan of the dashboard beside SolidCraft (`docs/specs/2026-12-13-dashboard-solidcraft-design.md`); not built yet.

## [3.2.0] - 2026-12-13

Claude works on a design the same way on every computer the plugin is installed on.

### Added
- **Working style** (`docs/working-style.md`): research real machines before modelling one, question proposals and bring own
  measured ideas, match the checks to the size of the change, ask before deleting, turn a fault into a general rule. Claude
  gets the five rules at the start of a session in a CAD folder; in a new folder the skill `cad-tools` points to them. Other
  projects are not affected and the user's own instructions win. Switch: viewer Settings > Working style (`work.style`).

## [3.1.0] - 2026-12-13

The viewer's tools inside SolidCraft.

### Added
- **The viewer's tools in the SolidCraft panel** (plugin 0.2.0, install `solidcraft-plugin/cad4ai.zip` again):
  Open, Save, Pack and Go, Export; parameter search; Versions (open an old one, give its parameters back); exploded
  views (radial, disassembly and assembly step by step); Checks; Compute (FEM, DFM, optimisation, variant comparison);
  the self-enhance log. The same code as in the viewer does the work, on this PC. Open also works from a tab that is no
  CAD4Ai model; SolidCraft's own Open cannot read `.cad4ai`.

## [3.0.0] - 2026-12-13

CAD4Ai + SolidCraft: Claude writes the script, SolidCraft can be the main window. The model opens there as a design,
follows every export, and notes, the selection and parameter changes come back. Rebuilds of large models compute only
what changed. Existing scripts and models keep working; the viewer stays, SolidCraft is optional (0.62 or newer).

### Added
- **Models in SolidCraft** (`cad4ai sc show M.cad4ai`, skill `cad-solidcraft`, plan
  `docs/plans/2026-12-12-solidcraft-most.md`): the model opens as a SolidCraft design and every export updates it there.
  The person's own looks, hidden parts, notes, views, exploded views and joint positions stay. `cad4ai sc notes`,
  `selection` and `resolve` bring the notes and the selection back. `motion.json` arrives as joints, `explode.json` as an
  exploded view.
- **SolidCraft plugin** (`solidcraft-plugin/`): a panel with the script's parameters, variants, checks and a message to
  Claude.
- **Rebuilds compute only what changed** (`cadtools.speed`): cuts, fuses, sweeps, fillets, chamfers, shells and bounding
  boxes are remembered by the full geometry of their inputs. Nothing to mark in the script, only `import cadtools` at the
  top (lint says so when it comes late). One box added to a house of 3646 parts: 168 s before, 18..28 s now. Off:
  `CAD4AI_NOCACHE=1`.

### Changed
- SolidCraft shows a change 3..4 s after the model is saved (a house; before: 46 s): the save itself starts the update,
  a parts file holds at most 40 parts and a part never moves to another one, only new shapes are converted, the design is
  saved after 15 s of quiet (plan `docs/plans/2026-12-13-rychlost-zmen.md`).
- The live view stays out of the first minute of a rebuild: the saved model remains on screen instead of its first parts.

### Fixed
- The same script gave a few parts another shape hash on every run (parallel booleans number faces as they finish).
- The agents `design-explainer` and `life-simulator` lost their description, tools and model at load (a colon in the
  header broke its YAML).

## [2.1.1] - 2026-12-12

### Fixed
- A `.CAD4Ai` folder appeared in every project a chat was opened in, CAD or not: each prompt started the viewer
  server, which created it. The server now starts only when the chat first uses CAD (a model export, `/CAD4Ai`,
  opening or calling the viewer). After returning to a finished CAD project, open the viewer with `/CAD4Ai`.

## [2.1.0] - 2026-12-11

Part contracts: a general check layer that keeps the author from making the trivial mistakes a person sees in
seconds, in any trade (plan `docs/plans/2026-12-11-part-contracts.md`). The rules live in the tool, not in the
author's memory; the trade's knowledge only as data.

### Added
- Fault-class benchmark T1-T9 (`benchmark/faults/cases_contracts.py`): 22 cases in 7 trades, each with its correct
  twin; `run_faults.py` prints the catch rate per class and the false alarms on the controls. Starting blindness of
  2.0.0: 0 of 22. Now: 22 of 22, 0 false alarms.
- Three clean test models (`benchmark/faults/test_models.py`: machine, furniture, building) for false alarms and the
  mutation test.
- `cadtools.insight.honest`: material classes rigid / flexible / soft with a penetration budget (a flexible part may
  sink 1/4 of its section into a rigid one, its own end into what it connects; deeper = through it, T3); accidental
  0.5-4 mm gaps over a shared face (T6); the hole registry with every hole's carriers: two systems through one hole
  (T4), a line through an opening far larger than itself (T2); the worst cases of every exemption are always listed
  (`samples` in the inspection).
- `cadtools.insight.craft`: senseless pieces - a strip left by a cut, a sliver at the end of a row (T5).
- `cadtools.insight.contract` + type library `cadtools.insight.library` (data): per part `role`, `kind`, `held_by`
  (screw / weld / glue / rests ...), `through`, `connects`, `within`, `needs`, `medium`, `gap`, `service`, `class`,
  proved by geometry; the default "held by a fastener" in a design that uses fasteners (T1), side-only parts in one
  that has none; `"strict": true` makes every undeclared contact a note. `cad4ai contract M [--faults]`.
- `cadtools.insight.use`: blocked motion as a FAULT (a hinged part opens >= 90 deg, a slide travels >= 2/3 of its
  length, or the contract's `opens` / `stroke`), lines in the travel of a moving part, blocked service space (T8, T2).
- `cadtools.insight.rules`: trade rules as data (`max_gap`, `min_gap`, `min_dist`, `max_dist`, `height`; rule sets
  `railing`, `kitchen`, `ventilation`) (T9).
- `cadtools.insight.hotspots` / `cad4ai hotspots M [--images]`: risk spots with a narrow yes/no question and a
  close-up each; the `visual-critic` agent has a narrow mode for them.
- `cadtools.insight.mutate` / `cad4ai mutate M`: seeds faults of known classes into copies of a clean model and
  reports the catch rate per class.
- `cadtools.layout`: `layout()` lays a row out from its anchors with no sliver, `even()` spaces members to a maximum
  gap, `check_pieces()` is the post-condition after a boolean.
- `cadtools.routing.Router`: the path router (spec `docs/specs/2026-12-11-path-router-design.md`) - obstacles,
  keep-outs, zones, passable parts with generated hole cutters, clearances, bend radius, priorities and space
  reservation, fixing points, contracts for parts.json.

### Changed
- Inspector level 1 runs the contract layer; a check that cannot run is reported (`check_failed`), never a silent pass.
- `open_end` no longer treats fasteners as lines; the pattern check sees a numbered family (BOARD_1..12) as one
  kind even when its end members are cut to fit the row; `empty_hole` reads the shared hole registry.
- Tuned on the leg press (575 parts): 204 first findings of the new layer -> 6, by rules (parts held by form, standard
  parts never slivers, only lines form systems, gaps only between joined parts, designed motion ranges respected).
- Tools called from a helper script without `if __name__ == "__main__":` run serially with a warning instead of
  hanging the process pool on Windows (`core.spawn_safe`).
- The roles the understanding core writes into parts.json are read as contract roles.
- Skills `cad-review` (contracts first, risk spots, mutation test) and `cad-tools` (new commands).

## [2.0.0] - 2026-12-11

The senior engineer: the design is understood and checked as a whole, not only for collisions
(`docs/senior/README.md`). Zero collisions does not mean it holds, works, can be used and makes sense. Nothing in the
new checks knows a trade: geometry and physics in the code, the trade's knowledge only through the model's intent and
an explainer agent.

### Added
- `cadtools.insight`: a facts graph per solid (contacts, gaps, gravity side, anchor), `<model>.intent.md` (purpose,
  up, anchor, scenarios), build records (`safe_cut` with the carrier of every hole, the script line of every part).
- `cad4ai inspect M [--level 0|1|2] [--images] [--waive Fn --reason]`: faults grouped by cause with the place to fix
  (script file:line) - groups with no path to the anchor, split parts, cuts that split or notch parts, holes with
  nothing through them, lines ending in the air, duplicates, parts inside parts, exceptions in repeated patterns,
  almost flush faces, tipping over, parts held only sideways, joints without hinges; level 2 adds the understanding's
  expectations and unexplained parts. Waivers keep a geometry fingerprint and come back when the parts change.
  Level 0 runs after every export (one line).
- `cad4ai understand M [--prepare|--ingest|--library]`: units and systems, a description by levels, packets for the
  `design-explainer` agent (only changed units), what each unit is, why each part exists, expectations as measurable
  predicates, a library of unit types; `cad4ai ask M "holds X" | "without X" | "why X" | "where X" | "line X"`.
- Life simulation predicates `walk`, `reach`, `opens`, `disassemble`; agent `life-simulator`.
- Eyes: offscreen VTK renderer (colour and ID picture from one camera), a picture per finding, `cad4ai scan M`
  (gestalt views, peeling by occlusion, tiles, coverage, grid cells mapped to parts); agent `visual-critic`.
- The loop: skill `cad-review` (intent, gates, rounds with agents, verifier, fix causes, stop after two clean rounds),
  `cad4ai review M`, agents `devils-advocate`, `verifier`, `teacher`.
- Viewer: Insight tab (findings by cause - a click shows their parts -, the understanding, the intent).
- `benchmark/faults`: 12 insight cases, each kind in two trades (29 of 29 caught).
- Docs: `docs/senior/README.md`, design rule 20.

### Changed
- `attach`: a joint with a measured range is held by the fixed parts it touches (hinged doors and windows were
  reported as cross / misgroup).

## [1.11.1] - 2026-12-08

Surface models (open sheets, trimmed faces).

### Added
- `F.sheet_loft` (an open surface through open section curves) and `F.trim_xy` (a surface cut to a plan outline);
  example `examples/form_plochy` (a lid with a valley, a fender).

### Fixed
- The tools read a part without solids as its shells or faces (`summary` and the others failed on a surface model);
  such a part has volume 0, its centre is the centre of its area.
- Viewer: an open surface is drawn from both sides (it vanished when seen from behind), casts no shadow (dark
  blotches from shadowing itself), has no volume or mass, and the parts list shows its area.

## [1.11.0] - 2026-12-08

Model a product after a photo: learned on a computer mouse (`examples/form_mys`, every round in its context.md).

### Added
- `cad4ai form compare M --ref photo.png [--az --el --persp]`: fits the camera (azimuth, elevation, perspective) to
  the product in a picture (light or transparent background), then draws reference | model in that view with its part
  colours | silhouette diff | colour regions; returns silhouette IoU, IoU per part colour and where the outlines differ.
  Colour regions also steer the camera fit (silhouettes alone cannot tell a taller model seen from lower).
- Form recipes: `F.profile` (smooth clamped function of the length), `F.stations`, `F.capsule` (elongated body with
  round ends, cosine-spaced stations, closed in points), `superellipse2` / `St(b2=, n2=)` (different upper and lower
  half), `Loft(tips=)`, `F.band` (split by two surfaces z = f(x, y): colour bands), `F.outline_xy` + `F.prism_xy`
  (plan regions of lines and fair splines: smooth seams), `soft_fillet(required=False)`.
- Skill cad-form: "Model from a reference picture" loop, the traps it hit, critic advice as hypotheses checked by the
  numbers.

### Fixed
- `core.bbox` of trimmed B-spline faces returned the untrimmed surface box (a body cut flat at z = 0 read 3 mm below
  0): intersected with the box of a fine triangulation. Affects `summary`, sizes and box pre-checks of freeform parts.
- Stale cached results after a code change: a long-running process (viewer server) hashed the files on disk, not the
  code it had loaded; `module_version` now hashes the sources as loaded, and the digest's moved-part map is version
  checked too.
- The export check hung for over 10 minutes on freeform keys: the motion free-travel search has a time budget per
  joint (`CAD4AI_MOTION_BUDGET`, 60 s) and keeps what it found.
- Lofts no longer wave between unevenly spaced stations (chord-length parametrisation).

## [1.10.0] - 2026-12-08

Form and design: products that have to look good, not only fit. Built from the research report
`docs/research/reports/AI a volnotvaré modelování.md` (stay on CadQuery/OCP, add a form layer).

### Added
- Skill **cad-form**: the designer's stages (brief -> form spec -> silhouettes with sign-off -> main volume ->
  secondary surfaces -> shell and details -> fillets last -> review), the rule "softness in the main surfaces, never
  from fillets", a form spec section for `<model>.context.md`, and `reference.md` (character pairs -> parameters,
  surface layout rules, moulding / printing / milling limits, hand ergonomics, the critic rubric, what the evidence
  does and does not support).
- Form recipes `cadtools.form`: `Loft` of superellipse stations along an axis or a curved spine (`.solid`, `.inner`,
  `.shell`, `.section`), `superellipse`, `shell` (OCCT offset, then a per-face offset sewn and converted to B-splines
  when the join refuses a filleted loft, then an inner loft), `split` (parting line by a plane or a freeform face),
  `two_view`, `hero_surface` + `cut_by_surface`, `fair_curve`, `profile_wire`, `height_at` (seat a part on a
  freeform top), `soft_fillet` (falling radii), `patch` (N-sided G0-G2 fill), `gordon` (with `ocp-gordon`), `stats`.
- `cad4ai form continuity|curvature|fairness|draft|metrics|render|silhouette|sections` (`cadtools.formcheck`,
  `cadtools.formscaffold`): G1 angle / G2 curvature gap and class of every outside edge, tightest radius and mixed
  Gaussian sign per face, curve fairness (ripples, curvature extrema, inflections, energy, log-aesthetic R²), draft
  against a pull direction, "is it still a box" metrics (freeform share, radii, silhouette roundness per view,
  proportions), one review PNG (silhouettes with scale, shaded iso, iso and top zebra from per-pixel normals), IoU of
  the silhouette against a reference picture, superellipse stations fitted to the sections of a concept mesh.
- Viewer, Analysis tab: **Zebra** (reflection stripes that follow the view, stripe count and direction) and
  **Curvature** (tightest radius or convex / concave map from the exact normals, radius on hover).
- Agent `form-critic`: an independent review of the render sheet and the numbers against the rubric, at most three
  priorities, or a pairwise A / B choice.
- Example `examples/form_ovladac` (remote control: loft, soft ends, shell, parting line, keys seated on the surface).
- Live view (`cadtools.live`): while a model script runs, every part it adds to a `cq.Assembly` appears in the viewer;
  the saved model stays untouched until the export. `live.show(shape, name)` shows a part that is still being built.
  Off with `CAD4AI_LIVE=0`.

### Removed
- The sketch pad (*Skicák* tab, `/sketch`, `/api/sketch*`, command `/sketch-open`, skill `cad-sketch`, its Snap
  requests in the prompt hook). The construction canvas (*Plátno*) stays and keeps `ink.js`.

### Known limits
- No Rhino SubD bridge (phase 4 of the report): it needs a Rhino licence and was not built; the mesh-scaffold route
  (`form sections`) covers concepts from generated meshes.
- OCCT's volume integration is a few % off on fillet and offset faces (also in `summary` masses); the geometry is right.
- The press-button checks (`attach`) still expect a holder for keys that rest on the shell.

## [1.9.0] - 2026-12-03

### Added
- Cosmetic threads as a helix: every threaded face of the library (screws, nuts, tapped holes, lead and ball screws) stays
  one smooth cylinder marked with its pitch (`cadtools.threads`, `threads` in the manifest); the viewer draws the helix
  on the GPU (`appjs/16-threads.js`). Own threads: `screws.mark_thread`, `drill(.., P=pitch)`.
- Examples `knihovna_komplet` (every library family) and `zavit_test` (rod and tapped block).

### Changed
- Thread faces are no longer darkened by `apply_colors`. Models show the new threads after they are exported again.

### Known limits
- STEP files carry no thread marks; a cut through a marked face loses its mark (mark threads last).

## [1.8.0] - 2026-12-02

Self-enhance rounds 3 and 4: the causes behind repeated corrections, built as general fixes.

### Added
- **Ask Claude** buttons (`→ Claude`) in Settings → Candidates and in the Self-enhance window: one card, a theme or the
  filtered set goes into the chat message box, ready to send (`POST /api/ask`). Both lists have a filter and sorting;
  self-enhance cards read *What it is / What it causes / Solution / Benefit* (`self-enhance add --benefit`).
- Motion: a part fitted into the bore of one moving part (pin, bushing, bearing, screw) is carried with it by itself.
- `cad4ai pdf FILE --pages 1-3`: PDF pages as PNG plus their text without poppler; a PDF Read without poppler is pointed there.
- `cad4ai std CODE` returns the part's `envelope`; `cadtools.prim.tube()` (hollow rectangular or round tube).
- Lint: a cut tool that spans the body's full sizes ("cuts through the part - intended?"); a STEP-generic part name.
- Self-mine: corrections split by theme; `workflow:slow-turns` measures short requests by busy time and where it went.
- Test `test_library_valid`: every library family builds valid B-rep.

### Fixed
- Parameter preview recomputes motion from the previewed geometry (linked parts flew apart); the viewer does not apply
  joints computed for another geometry.
- `"with"` on a part's own parts.json entry counts for every motion type (crank rod and slider too); unknown motion keys,
  an unread `"with"` and fixed parts inside moving ones are reported.
- A native save keeps the names the script gave (`BODY`, `Body`, `SOLID`); only STEP translator leftovers become part<N>.
- retain: no "loose" along a part's own prismatic or free joint; skipped on catalogue sheets; each fault kind says its fix.
- attach: a sheet where most parts stand apart is one "catalogue layout" line. Collision reports name the usual cause.
- JSON commands keep stdout one parsable document (other prints go to stderr).

### Changed
- The after-export report says when it rewrote parts.json / motion.json. A PreToolUse hint catches `python -c` with
  mixed quotes. Self-enhance asks for the general cause, not the model (`too_specific` warning); commands run by hooks
  count as used.

### Also in 1.8.0 (earlier the same day)

#### Added
- Motion kind **`crank`** (parts.json): links crank, rod and slider. Dragging any of them in the viewer moves all three;
  the crank turns without an end stop. Pins, rod length and slide axis are found from the shared cylinders.

#### Fixed
- False alarms: split bearing shells (`retain` mount), plain bushes drawn at press-fit size (`retain` loose), dowels across
  a parting (`access`), a pin held in two bosses of one part (`joints` shear), a piston in its bore (`attach` cross).

#### Changed
- The hook does not repeat attach / access / retain / function findings the session already received word for word within
  the last hour. Collisions, invalid shapes, expect() failures and new findings are always given in full.
- The generated motion file holds joints only. Animations are added with `"animations": true` in parts.json.

## [1.7.0] - 2026-12-02

The first five ideas of the self-enhance analysis, built.

### Added
- **`cad4ai query`**: many geometry questions about one model in one call (one load). Questions: `bbox`, `size`,
  `volume`, `area`, `center`, `mass`, `info`, `faces P >Z` (CadQuery selector), `holes`, `dist A B`, `overlap A B`,
  `section P Z=120`, `at x,y,z` (which part contains or is near a point), `largest N`, `parts GLOB`. Part names accept
  globs. A failing question returns its error and does not stop the others. It replaces the throwaway CadQuery
  scripts that measured models by hand (92 + 39 + 81 found). The SessionStart hint and the skill `cad-tools` now
  point to it.
- **`cad4ai set M parts|motion|model ...`**: changes `parts.json` fields without a JSON script (66 such scripts
  found). Values are checked against the conventions (part types, motion kinds and keys) and the write is atomic.
  `set motion` writes the motion key into `parts.json` and regenerates `motion.json`. It never edits the generated
  file by hand, because that would stop its regeneration. A motion set on a fastener gives a warning.
- **`cadtools.prim`**: the machine helpers that the frezka and legpress benchmarks each carried as an identical
  copy (`fz_common.py`, `lp_common.py`). They are frames, instanced library parts placed by anchor, a `Builder` with
  parts.json records, tapped holes with thread rings, one boolean for many tools, and hole tables M3 to M20. The two
  files now only forward to the library. Both machines were rebuilt with no geometric change.
- `CLAUDE.md` for work on the plugin: edits go through the Edit tool, not through `replace` scripts. The analysis
  found 490 such scripts, and their escapes broke files.

### Changed
- **attach and access run after every export, at any size.** Until now they stopped at 400 parts, which skipped
  them on exactly the big machines (38 times in the hook log). attach reads the contact pairs that the collision
  check already has (0.2 s on 1,143 parts). access keeps each fastener's result while the fastener and the parts
  around it are unchanged: the mill took 60 s once, and 1.5 s when nothing changed.
- attach reports a model whose parts mostly touch nothing in one line (a catalogue sheet, or a model not yet
  assembled). `"layout": "catalog"` in parts.json turns the floating report off for it.

## [1.6.0] - 2026-12-02

### Added
- **Self-enhance 2: the plugin watches how we work and proposes what to build next.** New miners (`cadtools/selfmine.py`)
  read what the work leaves behind, all on this PC. They read the Claude Code transcripts: throwaway Python by topic,
  `cad4ai` usage and error rates, recurring tool errors, the user's corrections, model scripts rebuilt by trial and
  error. They read the CadQuery script corpus: helpers copied between projects, reimplementations of cadtools
  functions, standard parts typed by hand. They also read the hook log: check and lint findings that keep coming back
  after exports. The patterns become ranked **ideas** of seven kinds: hand to the PC, new tool, library, know-how,
  automation, workflow, code fix. Each idea keeps short evidence snippets and a trend.
  - CLI: `cad4ai self-enhance analyze | ideas | roadmap | refine KEY | accept KEY | reject KEY`. Accept opens a log
    entry (theme = the idea). Its `done` closes the idea, and later analyses measure the effect (the pattern's count
    before and after). A rejected idea returns only when its evidence doubles.
  - Viewer: the Self-enhance window has the tabs **Ideas** (filters, Accept / Reject, evidence, trend), **Roadmap**
    (value per effort, did the built ideas work) and **Log**, plus an **Analyze now** button
    (`POST /api/self-enhance {analyze}` / `{key, decision}`).
  - Hook: the daily background job runs the analysis. SessionStart says in one line how many ideas wait. The skill
    `cad-self-enhance` tells Claude to judge each idea, sharpen it into a concrete design (`refine`), and offer the
    best 3 to 5 to the user.
  - Transcripts are parsed once per file (cache by size + mtime): about 10 s for 120 sessions, 8,000 tool calls and
    80 model scripts.

## [1.5.2] - 2026-12-01

### Fixed
- **`module_version` no longer trusts a fresh file stamp:** two writes within the file system's clock tick (about 16 ms on Windows) share one
  modification time, so a same-size edit of a tool module went unseen and its cache version stayed the same. A stamp now counts only for
  files that were already 2 s old when the hash was made.

- **History snapshots in one clock tick:** the version id is a millisecond timestamp; two snapshots of one model within the same
  millisecond used to collide (`FileExistsError`), the second now waits for the next tick (found by the Ubuntu runner).

### Changed
- `claude plugin test` is a blocking CI step (7 tests pass on Ubuntu and Windows).

## [1.5.1] - 2026-12-01

CI and verification release (no behaviour change of the plugin): the viewer node tests find three.js in CI, the fault benchmark is a
blocking step, and the sync and failed-load logic was checked in a real browser.

### Changed
- CI installs three.js and three-mesh-bvh for the viewer node tests (`viewer/vendor` is git-ignored; locally the two tests skip without them).
- The fault benchmark is a blocking CI step (17 of 17 on Ubuntu and Windows); `claude plugin test` runs as a non-blocking step.
- `window.__canvas` (and a longer `window.__sketch`) expose the sync state for checks from the browser console.

### Verified in the viewer
- Two canvas tabs: a change still waiting in the outbox is not overwritten by the other tab; after sending, both tabs and the server agree.
- A model that fails to load keeps the identity of the model on screen and is retried after 15 s.

## [1.5.0] - 2026-12-01

Audit release: one writer at a time, results that cannot pass after a failed computation, a viewer that keeps the identity of the model it draws.

### Fixed
- **One writer at a time:** new `cadtools.fsutil` (`atomic_write`, `locked`, cross-process and reentrant). Saving a native model,
  the self-enhance log and a history restore take the model's lock; a restore protects the version it restores from pruning.
- **Cache identity:** `file_key` includes `.parts.json`; the `function` key also `.motion.json`, limits and `max_parts`.
- **A failed computation is not a pass:** unfinished collision booleans, crashed sub-checks of `function` / `joints`, failed
  booleans in `retain` / `joints` / `access`, NaN clearances, FEM with zero load or without convergence give
  unverified / INCOMPLETE results that are not cached; `verify` fails when the function check crashes.
- Saving parameters: the script is probed before anything is written; if its write fails after the model was saved, the preview
  stays valid for a safe retry. `write_params` keeps CRLF and does not rewrite an unchanged script.
- **History snapshots** copy a changed model under its write lock (they could silently skip a version when a save pruned the shapes
  meanwhile); lock order model lock then `LOCK` everywhere. `write_json` no longer shares one fixed `.tmp` name between threads.
  `fsutil.atomic_copy` replaces two hand-written staged copies.
- **`/CAD4Ai` works again with Claude Code 2.1.330:** the command answers with a `context` list (a plain string was refused); test added.
- **Viewer keeps the identity of the model it draws:** a model that fails to load no longer replaces `model.info` (tabs, markers,
  save and versions followed a model that was not on screen); the failed state is retried after 15 s with one toast.
- **An "@" in a parent folder** (`m@site/assy@red.cad4ai`) is no longer taken for a variant label: `core.variant_base` splits only the
  file name (a variant lost its `.parts.json` and shared caches).
- **A refused canvas batch changes nothing:** layers and regions are validated before the document is touched; canvas files are
  written atomically.
- **The warm runner no longer leaks imports between projects:** the script's `sys.path` edits and the modules imported from the
  folders it added are dropped after the run.
- **Generated `.motion.json` is removed** when the last `motion` key leaves `parts.json` (hand-written ones stay).
- **`optimize --budget` is an upper bound** on the rebuilds (`budget=1` used to build 7 times).
- **Stable `cadtools` copy** detects same-size changes in the same second (exact mtime) and deletes modules the plugin no longer has.
- **Portable projects always carry the geometry of their history versions** (STEP-only models arrived with metadata only).
- **Circlip ring and groove from one standard:** `cadtools.strojtab.light.circlip(d, bore, std="CSN"|"DIN")`; the default says what the
  DIN 471 / 472 part would have (`din_differs`; shaft 65 / 70 differ).
- **Viewer in a moved or turned assembly:** picks, markers, notes, sections and measurements use the part's whole placement.
  The browser collision check finds a part wholly inside another; "touching at home" exceptions reset with the model.
- **Browser collision check no longer misses crossing surfaces:** three-mesh-bvh 0.7.6's `bvhcast` visits only some leaf pairs (two
  cubes overlapping by half gave no intersecting triangle pair); the pairs are now found with `shapecast`.
- **Viewer panels and previews:** the cached Checks report follows the revision of the model (and its STEP and `parts.json`), a
  version comparison is dropped when another model is opened, the overhang preview uses one build plate for the whole assembly.
- **Canvas and sketch pad sync:** an object still waiting in the outbox is not overwritten by another device's edit, a refused
  batch reloads the server state, closing the page with unsent changes asks first.
- **Fault benchmark regression mode:** `python benchmark/faults/run_faults.py --check` exits 1 when a case is not caught and is not in
  `benchmark/faults/baseline.json` (17 of 17 caught now); in CI as a non-blocking step until it has run green on Ubuntu.
- **`/sketch-open`** command and a *Skicák* tab in the viewer and the canvas; `/cad-open` and `/canvas-open` fall back to port 8766.
- Section SVG: part names with `&` or `<` are escaped, any spec is a legal file name; `cad4ai` help lists the real `verify` options;
  README: the real test commands, the benchmarks, the missing `tsconfig` base.
- **One canonical wording of the conventions:** `docs/conventions.md` (files, variants, assemblies, `parts.json`, motion, parameters, what
  not to build) with a facts block; `viewer/tests/test_conventions.py` checks that the session hint, the SessionStart hint, the model
  skeleton, the skills and the README restate the same facts as the code (the README had left out `free`). The texts Claude receives are unchanged.
- `core.lock` on Windows: a just-deleted lock file ("access denied") is waited out instead of read as "cannot lock".

## [1.4.0] - 2026-12-01

Self-enhance: the self-debugging log is renamed and every open proposal of its first day is built.

### Changed
- **Renamed `selflog` to `self-enhance`:** CLI `cad4ai self-enhance` (add / set / list / review / done), skill `cad-self-enhance`,
  module `cadtools/selfenhance.py`, viewer window **Self-enhance** (`#selfenhance`), `GET/POST /api/self-enhance`, data in
  `~/.CAD4Ai/self-enhance/` (the old `selflog/` folder is moved there on first use).
- Importing `cadtools` makes stdout / stderr tolerant of characters the console cannot encode (`?` instead of a crash).

### Added
- `cad4ai joints` (also inside `function`, `verify` and the export hook; `cadtools/joints.py`): screw reach (tip engages no
  thread or nut; a tip in a clearance hole is a fail), single shear on a hinge pin, bolts crushing a hollow section. The fault
  benchmark now catches 17 of 17.
- Lint: warns on bracket / hanger / angle functions built from boxes joined at sharp corners (probably bent sheet metal).
- `sheet.nest_check`: a bent part lying in the bend of another must fit its radius.
- Tests: `test_viewer_smoke.py` (headless Chrome / Edge: viewer, Self-enhance and System windows load a model without an
  uncaught error), `test_guards.py` (pack list covers every viewer file, library output is ASCII, lint rule), `test_joints.py`.
- Viewer deep links `#checks`, `#compute`, `#system`, `#selfenhance` open that window on load.

### Fixed
- `test_motion.py` compares the panel's hinge and knob origins with a regression baseline of the 28.11 model (ANGLE 130), not only the axes.
  It also follows the panel model (`ANGLE`, `DOOR_OPEN` read from `panel.py`): the red baseline was a stale reference, not a
  bug of the motion detection.
- Mill: M5 screws and nuts of the X trough brackets and flag, hanger screw length follow the sheet thicknesses.

## [1.3.0] - 2026-12-01

### Added
- Viewer window **Self-log** (tab next to Checks / Compute / System, `viewer/appjs/15-selflog.js`, `GET/POST /api/selflog`):
  Claude's own debugging log grouped by theme and ranked by score (cost x severity, doubled when recurring). Colour by
  severity (critical / high / medium / low: bar and chip) and by recurrence of the theme (x1 grey, x2 yellow, x3+ red);
  Done / Reject / Reopen per entry; counts of open critical / high and recurring themes; script failures per folder.
- `cad4ai selflog add --sev critical|high|medium|low --theme <slug>` and `selflog set ID`; severity defaults from the cost,
  recurrence is detected by theme (any category / target), `review` ranks by theme. `viewer/tests/test_selflog.py`.

### Changed
- Skill `cad-selflog` explains severity and theme.

## [1.2.1] - 2026-12-01

### Changed
- Mill benchmark: every bent part is built with `cadtools.sheet` (real radii, rules checked): X chain trough (DC01 2 mm,
  r 3), X trough brackets (S235 6 -> 4 mm, r 5: 6 mm needs r 8, which does not fit the trough corner; screws M6x10 /
  M5x10), X sensor brackets and X flag (S235 3 mm; flag holes moved to Z 262, they were 4.75 mm from the bend).
  The Y chain tray is declared an extruded U profile (its countersunk screws sit where a bent tray has its radius);
  the Y chain bracket (T shape, holes in the bend zone) and the cast table angles stay as they are.

## [1.2.0] - 2026-12-01

Bent sheet metal as the press brake makes it.

### Added
- `cadtools.sheet`: bent parts 1:1 from one face drawn as a polyline through the virtual sharps (thickness, width,
  material, side): real inner / outer radii, holes, slots, rectangular cut-outs, rounded free-end corners, relief cuts
  on the bend line (0.8 t); flat pattern by DIN 6935 (K = (0.65 + 0.5 lg(r/t)) / 2) as a solid and as a DXF with bend
  lines (UP / DOWN, angle, R); `info()` for parts.json (blank size, bends, mass).
- `cadtools/sheet_rules.py`: DIN 6935 table 1 minimum radii (S235 / S275 / S355, transverse / parallel, > 120 deg),
  shop air-bend radii and minimum flange lengths with die widths (steel, aluminium, stainless, high strength), hole
  rules near bends. Every broken rule prints `[sheet] ...` when the part is built.
- `docs/design-rules.md` section 19 (bent sheet metal), cad-tools skill entry, strojtab README pointer.
- `examples/plech`: hanger, U channel and Z bracket with their flat patterns and DXFs; `viewer/tests/test_sheet.py`.

### Changed
- Mill benchmark: the Z chain hanger is a bent 4 mm sheet (`HANG_T`) instead of two boxes; at 6 mm its chain holes
  sat 11.8 mm from the bend (they would go oval) and a relief cut would have taken the whole bend.

## [1.1.0] - 2026-12-01

Self-improvement and structure: the plugin watches its own work, measures how reliable its checks are, and the two biggest files are split into modules.

### Added
- Self-debugging log: `cad4ai selflog add|list|review|done` (`~/.CAD4Ai/selflog/log.jsonl`, shared by all projects) and skill
  `cad-selflog`. Claude logs every friction (failed operation, fired check, user correction, wrong assumption) with cause and
  a systemic proposal; a repeated category is flagged, `review` ranks open proposals and counts doctor failures from the hook log.
  The session-start hint shows the number of open proposals.
- `cad4ai function`: checks of function, not only geometry (motion path and end stops, dimension limits per machine type,
  one-hand adjustment, boxes without holders), wired into `verify` and condensed into the export hook.
- `benchmark/faults/`: 17 seeded real faults with correct control models; `python benchmark/faults/run_faults.py` prints
  "caught X of 17" (first result 14 of 17; the three missed ones are proposals for new checks) and appends to `results.jsonl` (R8).
- `viewer/tests/run_all.py`: runs every `tests/test_*.py` and JS test in parallel, one line per file.
- `docs/design-rules.md` section 17: rules from the leg press benchmark (one-hand adjustments, self-engaging
  safety, double-shear hinges, planar mitred frames, roller carriages, sleeves in tubes, finished pads).
- `benchmark/legpress-project`: a 575-solid leg press built with the new helpers (`lp_geo`: rounded RHS with mitre
  trims, bent tubes, coils, spring collar, sawtooth rack, pads; `lp_hw`: joint / hole registry).

### Changed
- `viewer/server.py` split into `srv_base`, `srv_system`, `srv_history`, `srv_notes`, `srv_runner`, `srv_sketch` (2485 -> 1109 lines);
  `server.py` re-exports every name, so `server.X` keeps working. The pack list of a saved project picks up `srv_*.py` by name.
- `viewer/app.js` split into an ES module entry (libraries) and 14 parts `viewer/appjs/NN-*.js`; the server joins the parts into one
  classic script `/appjs.js` (same scope and hoisting as the old single file). The project copy includes `appjs/`; CI checks each part.

### Fixed
- `cad4ai retain` no longer crashes with `Bnd_Box is void` on an empty probe shape.
- CI: `test_cycle_f0.test_hook` was flaky on fast runners (the poll command started within the hook's 50 ms
  mtime slack after a new model version and was taken for an export); the test waits like its first half does.

### Removed
- Design notes of features that shipped in 0.37-0.38 (`docs/specs/` parameters preview, plugin update button, open
  announce): the behaviour is in this changelog; the file history keeps the text.
- `examples/katalog/katalog.parts.json` is no longer tracked (the example script writes it, like `knihovna`).

## [0.40.0] - 2026-11-30

Own model format `<name>.cad4ai/` (PLAN.md phase F1) and a faster edit cycle of big assemblies (phase F0, benchmark router: 1129 parts).

### Changed
- CAD4Ai now has its own model format: a folder `<name>.cad4ai/` (manifest, exact shapes, meshes). Claude saves
  models with `assy.export("<name>.cad4ai")`; the viewer opens it without STEP tessellation. Side files
  (`.parts.json`, `.motion.json`, `.explode.json`, `.context.md`) stay next to the folder; variants are
  `<name>@<label>.cad4ai`.
- Old scripts keep working: `assy.export("x.step")`, `cq.exporters.export(..., "x.step")` and `exportStep("x.step")`
  in a model script write `x.cad4ai` and print a one-line notice. `CAD4AI_STEP=1` turns the redirect off.
- Every `cad4ai` command and the viewer accept a `.cad4ai` folder; a foreign or old STEP is still accepted and
  converted once into the cache. `cad4ai convert X.step` makes a native copy.
- Project *Save As* is now **Pack and Go**: the `.cad4ai` folder, side files, script, local modules, history, notes,
  viewer state and an offline viewer; optionally also a STEP for other CAD.
- Instructions to Claude and the skills (cad-tools, cad-motion, cad-explode, cad-annotate) name `.cad4ai`; files
  inside a `.cad4ai` folder are not read as text (use `cad4ai summary`).
- The hook runs `cad4ai after` as a background job and waits up to 25 s (`CAD4AI_HOOK_WAIT`); a longer check
  goes on and its report comes with a later command, or is marked outdated if the model changed meanwhile (B3).
- `expect(..., match="prefix"|"exact"|"regex")`; a name ending in `_` is a prefix (`SVORKA_` no longer catches
  `SROUB_SVORKA_1`), and a non-exact name lists the parts it caught (U3).
- `motion`: `axis`, `range`, `with`, `on`, `home` written next to `"motion"` instead of inside it are read and
  reported (U2).
- `holes` / `summary` planes carry the outward normal `n`, `d` = n·p and the flatness `dev`; flat B-spline faces of
  foreign STEPs count as planes (U5).

### How to get STEP
- The viewer's Export menu, or `cad4ai export M.cad4ai [--format step|...] [--out P]`.

### Fixed
- Collision pair cache was thrown away whenever the clearance limit differed (hook 0, CLI 0.5): distances are now
  stored for every pair whatever the limit and the limit filters on reading; pairs of all limits are kept (B1).
- `apply_colors` measured every assembly node; a part placed 40 times is now measured once, painted faces are
  pre-filtered by surface type and edge count before their area (router: 62 s -> ~11 s, same colours in the STEP) (B2).
- The hook checked STEPs the command did not write (a model rebuilt by the viewer, yesterday's export after `ls`):
  a PreToolUse record of when the shell command started limits the check to files it wrote (B4).
- Any change of any `cadtools` file emptied every cache: results are versioned by the tool module and the
  modules it imports; the collision pair store only by the functions that compute it (B5).
- `@cached_part` served a stale part after an imported STEP / BREP / DXF or a parameter file changed: the files a
  part reads are recorded with their hash and checked on every hit (B10).
- Library candidates counted copies of one model (benchmark output, profiling copy, variant) as different models:
  a model whose part names overlap a known one by half is that model (B7).
- `views` wrote every picture to one file name; now one name per model version and request, old ones removed (B9).
- `/api/open` with a Windows path in single backslashes failed or mangled `\n`/`\t`; such paths are read leniently,
  `?path=` works too (U4).
- `retain` repeated every boolean check of every shaft part on each new STEP version (router: 2 of the 2.6 min of an
  unchanged re-export); results are kept per part and its neighbourhood, an edit re-checks only what moved (B11).
- Part fingerprints are computed once per process and shared by digest, collide, retain and attach.

### Added
- `bench.py --cycle`: the edit cycle of the router benchmark (build phases, `after`, `collide`, tokens of the files
  Claude reads), one JSON line per run in `benchmark/cycle/cycle_results.jsonl` (R8).

## [0.39.0] - 2026-11-29

### Added
- Cosmetic threads beyond fasteners: ball screws (lead / 2 rings) and their nuts, trapezoidal Tr pitches,
  the M x1 lock-nut zone of BALLSCREW, SENSOR bodies.
- Library family `SNUT`: the thin fine-thread nut of a cylindrical sensor (SNUT M12x1).
- `cad4ai retain`: functional checks of shaft parts that collisions cannot see - a part that slides one way
  (loose), a circlip not in a groove, a bearing boxed in its housing (no way in), angular contact pairs in tandem,
  set screws short of the shaft. Runs in the hook after every export.
- `cad4ai stack M.step PART`: every part on an axis with its position and diameters.
- Design rules 11-16 (`docs/design-rules.md`, skill cad-tools): retention chain of shaft supports, pairs /
  couplings / lock nuts, cosmetic threads everywhere, measured before "done", look at close-ups, shaft stacks
  from one frame - lessons of the benchmark router review.
- `attach` names the nearest part and the gap of a part that touches nothing (a 0.05 gap is a fault).

### Changed
- `access` leaves circlips and tab washers to `retain` and reports set screws and lock nuts behind a tab washer
  as "special" instead of "design".
- `collide` no longer hides overlaps of fasteners without a thread size (circlips, tab washers, pins) above
  0.1 mm3.

### Fixed
- BALLSCREW floating end: the snap-ring groove had no outer wall (the end was thinner than the groove), so the
  ring could slide off; now full seat diameter for edge_min beyond the groove (ČSN 02 2930).
- Benchmark router (`benchmark/frezka-project`): holes, threads and bearings from the engineering tables;
  ball screw supports, couplings and set screws reworked so they work; cosmetic threads everywhere.
- strojtab `screw_hole("M3")`: the counterbore is deep enough for the ISO 4762 head (row without t2).

## [0.38.0] - 2026-11-29

### Added
- **Engineering-table library** `cadtools.strojtab` (ČSN / ISO dimensions): full tables with sources and known
  misprints, one call per feature, CadQuery cutters and a consistency validator. Shafts, bolted joints,
  bearings and seals, pins, splines, belt and chain drives, profiles, threads, fasteners, gears and springs.
- Benchmark `benchmark/katalog`: one part of every standard library family and ČSN profile.
- After a model is opened in the viewer (Open, a tab, a variant), the next message tells Claude which model it
  is, which script builds it and that changes go into the original files.

### Fixed
- Standard parts checked against the tables: pins, rivets, screw heads, the DIN 3760 garter spring, and ball
  bearing cages that came back from STEP invalid or with lost faces.

## [0.37.0] - 2026-11-29

### Added
- **Benchmark model** `benchmark/frezka-project`: a 1:1 portal CNC router (about 1100 parts, energy chains link by
  link) with `bench.py`, which builds it at three detail levels and times the build and the tools
  (`bench_results.csv`). `LESSONS.md` lists what the benchmark found.
- **Motion components library** (lib_motion, catalogue values): HIWIN HG linear guides (rails HGR15–65,
  also bottom mount; carriages HGH / HGL / HGW in C and H lengths, tapped, through-tapped and through-hole
  flanges), SFU ball nuts 1205–3210, ball screw shafts with ends machined for the supports
  (`BALLSCREW 1605x600 BK12-BF12`), BK / BF support units 10–40, jaw couplings, energy chain links and end
  brackets, inductive sensors M8–M30.
- `cadtools.echain`: whole energy chains with a fixed number of links, both end brackets bolted at every
  axis position, cables along the chain, and the description the viewer uses to move them.
- The viewer moves energy chains with their axis (`chains` in `motion.json`, from `parts.json`): the links
  are laid out again and the cables bent.
- Dragging a part that sits on stacked slides (a spindle on Z on Y on X) moves all of them so the point stays
  under the cursor; Shift keeps a single axis.
- `cad4ai attach`: what holds every part (parts that touch nothing), and whether it moves with what holds it
  (motion groups against contacts). `cad4ai access`: whether every screw and nut can come out along its axis,
  either never (a design fault) or only after another part is off (assembly order). Both run after an export
  for models up to 400 parts.
- cad-explode `sequence.py`: checks a disassembly sequence written by units (large assemblies) and writes the
  explode file; locked steps keep the part they hit.
- Design rules for detailed models (`docs/design-rules.md`, short version in the cad-tools skill): units
  before geometry, a holder for every part, joints made in one call, assembly and service access,
  manufacturability, motion groups, checks per unit and at the extreme positions. `<model>.context.md` now
  carries the units, decisions, assembly order, open faults and lessons with the model, and saved projects
  include it.

### Fixed
- The viewer showed every instance of a repeated shape under the first instance's name (40 screws, 12 rail
  carriages), so they moved with the wrong unit. Instance names now come from the server's STEP read.
- Parts made of several solids (bearings) did not move with their joint in the viewer.
- `cad4ai motion` silently dropped the joint of a part that another part's `with` reached; it now warns.
- Mass: EN AW aluminium alloys (5083, 6060, 7075 …) were counted as steel; PA6 got the stiffness of steel.
- Windows: the viewer server no longer flashes console windows, and a server whose tools changed on disk no
  longer regenerates `motion.json` on every poll.
- The library stepper motor (NEMA23 / 34) was a solid block: the flange now has room behind it for the screw
  heads.

## [0.36.0] - 2026-11-28

### Added
- Projects open the same on another PC: **Save As…** builds the model once without touching its files and copies
  everything the build reads into the project (modules in folders like `lib/`, imported STEP parts, data files),
  at the same relative paths. Files the script reads from outside its folder are named in a warning.
- A saved project carries the whole viewer state (pinned parameters, hidden and transparent parts, explode, joint
  positions, display, camera, besides dimensions, views, paint and markers); it is applied when the project opens
  after a save this browser has not seen. Its notes and versions show up there too, and a different plugin version
  is pointed out.
- The viewer's libraries are downloaded once into `viewer/vendor`; from then on the viewer works without internet.
- Tests run on GitHub (Windows and Linux) for every push.

### Changed
- STEP files are read in a background worker: the page no longer freezes while a large assembly loads (a 700-part
  console froze it for 26 s). The parts read are kept in a mesh cache (`~/.CAD4Ai/cache/mesh`): reloading,
  switching tabs or variants, a new chat or a tablet show that version in under a second instead of ~28 s.
- The viewer draws frames only while something changes (a few per second when idle instead of every frame).
- Showing / hiding a part or a group updates only its icons (6 ms instead of ~175 ms for 700 parts).
- A chat starts its viewer server with its first prompt (pre-warmed sessions start none); an unused server stops
  after 30 minutes and the warm script runner after 15 (the next prompt or rebuild starts them again).
- Hooks: a model script run from another folder gets its export shown and checked; the script check (doctor, lint)
  runs only for files that import CadQuery at the top and are not tests.

### Fixed
- Edits to helper modules in a subfolder of the script (`lib/`) are now picked up by parameter rebuilds (the warm
  runner kept the old module).
- Security: the server answers only requests addressed to an IP address or localhost, so a web page cannot reach it
  through DNS rebinding (it could read and overwrite `~/.claude/CLAUDE.md`).

## [0.35.1] - 2026-11-28

### Changed
- Viewer: **Save** never asks for a folder: it saves what is open (and updates its project). Only **Save As…** asks.

## [0.35.0] - 2026-11-28

### Added
- Viewer: parameter changes are a **preview** until you save them. **Preview** (or Live) shows the model with the
  new values while the script and every file it writes (STEP, reports, tables, drawings) stay untouched.

### Changed
- Viewer: the Parameters buttons are now **Discard**, **Preview** and **Save changes** (before: Revert, Apply).
- Viewer: **Save**, **Ctrl+S** and **Save changes** write exactly what is on screen, without a second rebuild.
  A model outside a project is saved in place, with no folder dialog; **Save As…** puts the preview into the new
  project and leaves the original alone.

## [0.34.1] - 2026-11-28

### Added
- Viewer: **Reset parts** button right after Fit (orange, circular arrow) puts every dragged or turned part back
  where the model has it; shown for models with moving parts, greyed out until something moves.

## [0.34.0] - 2026-11-28

### Added
- Viewer: **drag parts with the mouse** (Select tool, hand cursor) as in SolidWorks: a part with a joint moves
  along it (turns about a hinge or knob axis, slides along a rail) and stops at the joint limits; a driven part
  moves its driver. Motion › Home puts everything back.
- `"motion": "free"` in parts.json for a loose part held by nothing: left-drag moves it, right-drag turns it
  about its centre.

### Changed
- Modelling rule: motion keys only for parts that move against the rest of the product in use, never for
  screws, nuts, rivets, pins or fixed parts. The motion generator never gives a fastener a joint of its own
  when a motion key reaches it only as a name prefix.

## [0.33.0] - 2026-11-28

### Added
- Viewer: **Save As…** (Ctrl+Shift+S) saves the project into a chosen folder and continues there; the original stays.
- Viewer: the active CAD4Ai version in the toolbar; a warning when a newer install waits for a restart.
- Settings: button that updates the plugin.
- The `/cad-open` and `/canvas-open` commands ship with the plugin.

### Changed
- Viewer: **Save** (Ctrl+S) updates the open project in place instead of creating another copy.
- Viewer toolbar regrouped: Open and Save highlighted on the right, Fit to screen first in View, undo and clear
  next to the tools.

### Fixed
- Parameters follow the script that builds the model, not one that only reads it.
- Parts and parameter controls stay in view while long lists scroll.
- The R key reloads the model from disk and refits the depth range.
- Saved projects keep only scripts and metadata in `history/`, not a STEP per version.

### Security
- The viewer server refuses POST requests that come from another web page (foreign Origin).

## [0.32.0] - 2026-11-28

### Added
- English README with feature overview and screenshots, this changelog, MIT `LICENSE` file.
- **Automatic motion** from one-word `motion` keys in `parts.json` (`press`, `rotate`, `hinge`, `slide`):
  the PC derives axis, stroke and collision limits from the geometry and regenerates `<model>.motion.json`
  after every rebuild.
- Motion generator: hinge axis from the fixed pin, one joint per STEP instance, carried parts (`with`),
  `home` pose for models exported open, press stroke from the cap.
- Claude writes `parts.json` motion keys while modelling, unasked; hand-written motion, exploded views and
  drawings stay on request.
- **Standard-part library with 127 families** and ISO / DIN synonyms: screws, nuts, washers, pins, rivets,
  keys, retaining rings, seals, structural profiles, ball / roller / tapered / needle bearings, involute
  gears, racks, sprockets. Counterpart tools for clearance / tap / counterbore / countersink holes, keyseats,
  ring grooves, bearing and seal seats. Library browser as a category tree with a 3D preview per size.
- Viewer: orbit about the point under the cursor; zoom to the cursor at 15 % per notch; grab-pan that
  keeps the grabbed point under the cursor.

### Changed
- Tap drill holes always at real drill bit sizes (M2.5 → 2.1); M18–M30 and common fine threads added;
  `tap_drill("M10x1.25")`.
- Bearings: rolling elements and cage are one solid, so a bearing is 2–4 parts.

### Fixed
- Cap nuts: dome centred on the axis, valid after STEP export.
- Tapered roller bearings: raceways no longer overlap the rollers.
- Library preview for codes without spaces.

## [0.31.0] - 2026-11-27

### Added
- **Checks**, **Compute** and **System** windows as tabs at the top: collisions with "show in 3D",
  `expect()`, diff, lint, unexpected changes, library candidates, `parts.json` editor, hook log; voxel FEM
  with stress on the model, DFM markers, optimisation with "apply", variant comparison; plugin versions,
  Python / CadQuery, RAM / disk, CLAUDE.md editor, script search.

### Changed
- Right-panel tools (Select, Measure, Section, Analyze, Notes, Versions, Params, Motion) moved to a thin
  icon rail with badge counters.

### Fixed
- Optimisation conditions such as `collisions==0` were not recognised.

## [0.30.0] - 2026-11-27

### Added
- Standard-part library V1: `place(code, at, up, anchor, spin)`, named anchors, `bolt_joint()` with stock
  length, washers, nut or tapped hole, `drill()` in any direction, catalogue search in Czech and English.
- Library growth: parts the library lacks are suggested once after an export; accepting writes a family
  skeleton to `~/.CAD4Ai/library/families`.
- Settings tabs: presets, libraries, candidates, rules, tools, skills & hooks, data.

## [0.28.2] - 2026-11-27

### Changed
- Collisions: no false alarms from solids of one part, cables / straps / hoses or thread engagements.
- Thread convention: external thread = nominal diameter, tapped hole / nut = tap drill.
- Incremental collision check (re-check 53 s → 8.6 s); shared cache with a lock.
- Model scripts import helpers from the stable `~/.CAD4Ai/lib`.
- Older history STEPs are gzip-compressed; the cache is trimmed; the script index is refreshed daily.

## [0.27.0] - 2026-11-27

### Added
- `expect()` design-intent rules (size, holes, pitch, mass, clearance, count, inside, no collisions),
  checked on the exported STEP after every run.
- Automatic `doctor` on a failing script and `lint` after writing one.
- `@cached_part` disk cache, automatic `parts.json`, `cad4ai new` skeleton, change guard.

## [0.26.0] - 2026-11-27

### Added
- `cad4ai` local CAD tools: digest and diff, all-pairs B-rep collisions, holes, distance, sections, mass,
  verify levels, script doctor, standard parts, vendor part interface, voxel FEM, DFM, optimisation,
  labelled 4-view render, search index of own scripts.
- Token-saving hooks: CAD files are not read as text; diff / validity / collisions are reported after
  a STEP export.
- `cad-tools` skill.

## [0.25.0] - 2026-11-26

### Added
- **Save project**: model, variants, script, history, notes, browser state and an offline copy of the
  viewer in one folder with `Open model.bat`.
- `start-viewer.bat` runs the viewer without Claude.

### Added later the same day (no version bump)
- Model tabs at the bottom; each tab keeps its camera.
- Right-click **Show related parameters** and **Quick change**.
- App-wide settings with explanations; checks after a parameter rebuild; parameter sweeps.
- STEP instance and per-solid colours via OCCT XCAF; axis pitch measuring; merged-face STEP export.
- **Open** button with a native file dialog.

### Changed
- One app home (`~/.CAD4Ai`) for history, settings and cache; the app folder stays clean.
- Motion, exploded views and other extras are only generated on request.

## [0.24.0] - 2026-11-26

### Added
- **Paint** tool for faces or whole parts; notes carry the painted faces with colour names.

## [0.23.0] - 2026-11-26

### Added
- Warm CadQuery process for parameter rebuilds (~3 s → ~0.2 s).
- Parameter groups, ranges, search, filters, pins and reset.

## [0.22.0] - 2026-11-26

### Added
- Dimensions with constant on-screen size, single-feature and min-distance modes, snapping,
  ΔX ΔY ΔZ legs, draggable and deletable labels.

## [0.21.0] - 2026-11-26

### Added
- Parts tree with sub-assemblies, part types and `<model>.parts.json`; group by Assembly / Type / Flat.

## [0.20.0] - 2026-11-26

### Added
- Notes for Claude carry a screenshot with labels, the script and its parameters; markers go through
  the same dialog.

## [0.19.0] - 2026-11-26

### Added
- Per-face STEP colours, axis triad, dark scrollbars.

### Changed
- Grid off by default; parts tree rows scroll sideways for long names.

## [0.18.0] - 2026-11-26

### Changed
- Renamed the plugin from `cad-preview` to **CAD4Ai** (plugin, marketplace, slash command, data folder).

## [0.17.0] and earlier - 2026-11-23

### Added
- First public version as `cad-preview`: STEP / STL viewer pane for Claude Code with parts panel,
  navigation, measurement and a marketplace manifest.

[Unreleased]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.9.0...HEAD
[3.2.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v3.1.0...v3.2.0
[3.1.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v2.1.1...v3.0.0
[2.1.1]: https://github.com/TheBeckeros/CAD4Ai/compare/v2.1.0...v2.1.1
[1.9.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.5.2...v1.6.0
[1.5.2]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.5.1...v1.5.2
[1.5.1]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.2.1...v1.3.0
[1.2.1]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/TheBeckeros/CAD4Ai/compare/v0.40.0...v1.1.0
[0.40.0]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.40.0
[0.39.0]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.39.0
[0.38.0]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.38.0
[0.37.0]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.37.0
[0.36.0]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.36.0
[0.35.1]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.35.1
[0.35.0]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.35.0
[0.34.1]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.34.1
[0.34.0]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.34.0
[0.33.0]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.33.0
[0.32.0]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.32.0
[0.31.0]: https://github.com/TheBeckeros/CAD4Ai/releases/tag/v0.31.0
[0.30.0]: https://github.com/TheBeckeros/CAD4Ai/commit/95c8958
[0.28.2]: https://github.com/TheBeckeros/CAD4Ai/commit/fb29ced
[0.27.0]: https://github.com/TheBeckeros/CAD4Ai/commit/6adc0f7
[0.26.0]: https://github.com/TheBeckeros/CAD4Ai/commit/02dcc3c
[0.25.0]: https://github.com/TheBeckeros/CAD4Ai/commit/f7839bc
[0.24.0]: https://github.com/TheBeckeros/CAD4Ai/commit/b85e1b2
[0.23.0]: https://github.com/TheBeckeros/CAD4Ai/commit/3ee0091
[0.22.0]: https://github.com/TheBeckeros/CAD4Ai/commit/b26bea2
[0.21.0]: https://github.com/TheBeckeros/CAD4Ai/commit/838b8b2
[0.20.0]: https://github.com/TheBeckeros/CAD4Ai/commit/af3c3ae
[0.19.0]: https://github.com/TheBeckeros/CAD4Ai/commit/0480827
[0.18.0]: https://github.com/TheBeckeros/CAD4Ai/commit/2075451
[0.17.0]: https://github.com/TheBeckeros/CAD4Ai/commit/647df5a
