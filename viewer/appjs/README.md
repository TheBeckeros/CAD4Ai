# viewer/appjs: map of the viewer script

`app.js` (ES module) imports three.js and the addons and puts them on `globalThis`.
The parts below are joined by the server in file-name order into one classic script, `/appjs.js` (so function hoisting
and top-level `let` order work exactly as in the old single file; browser error lines refer to that joined file, the
`// ======== appjs/NN-name.js` marker tells the part).
They share one global scope (top-level `let`/`const`/`function` are visible in all parts), so no code was rewritten.
Order matters only for top-level statements; functions are called later from events.

| part | content |
|---|---|
| 01-core | scene, camera, lights, state, utilities, toast |
| 02-model | model loading, mesh unpacking, model tabs |
| 03-view | camera views, rendering, view cube, axis triad |
| 04-select | selection, the Comment tool (click a place or circle it; the parts seen in the loop) |
| 05-measure | measurement |
| 06-parts | section, parts, exploded view, parts list |
| 07-versions | variants, export, versions, notes and pins |
| 08-paint-params | paint, parameters |
| 09-modal | note modal |
| 10-input | pointer, keyboard, context menu |
| 11-motion | disassembly, motion |
| 12-analysis | analysis, start |
| 13-settings | app settings, token savers |
| 14-windows | Checks, Compute, System windows |
| 15-selfenhance | Self-enhance window (Claude's debugging log, colour by severity and recurrence) |
| 16-threads | cosmetic threads drawn by the graphics card on smooth cylinders (the pack's `th`) |
| 17-insight | Insight tab: inspector findings by cause (click = show their parts), understanding, intent (`/api/insight`) |
| 18-dash | the dashboard beside SolidCraft (`?dash=1`): the page without 3D, rearranged into one column. `DASH` (01-core) also guards what needs a mesh in the other parts; new code that touches geometry or `renderer` must work or return early there |
| 19-batch | big models: chunks of resting parts drawn from one merged copy (`batchTick` before each frame) |
| 20-browser | the model browser (left panel): tree of sub-assemblies, equal parts together, rows written when a group opens |
| 21-home | the start page (recent projects), pictures of models and versions, the Versions tab |
| 22-cage | Shape tab: pull the cage points of an organic body (`subd.Cage.tune`), the surface follows in the page |
| 23-build | Build window: what to buy, cut and make (`cadtools/bom.py`), a click shows the parts |
| 26-talk | the bar under the model (what is selected in words, sizes, parameters, one line to write in), what the chat is told about the selection (`/api/pointing`), places Claude points at or asks about, what the last save changed, talk on a pin, how far a comment got (`delivered.json` of the chat); with the Comment tool the bar is a card at the place |
| 27-gallery | the design variants side by side in one canvas, turned together; one message with the choice and what was said about each |
| 28-springs | springs and gas springs between two moving parts: the wire follows them turn by turn (`motion.json` "springs", from `cadtools/spring.py`; the height of a turn is computed as there) |
| 29-belts | toothed belts running round their wheels (`motion.json` "belts", from `cadtools/belt.py`; the path is computed as there) |
| 30-real | the look "Real" (Display menu): colour and gloss of each part's material, a studio to reflect, wood with its grain |
| 25-section | the cut face (fill, hatching, its depth), the arrow that drags the plane, parts left whole, saved cuts; the planes themselves are in 06-parts, `CLIP` in 01-core holds those that cut now |
| 24-panels | width of the left and right panel, dragged at the edge towards the view, kept in the browser |

A new part: add the file here (name `NN-name.js`; the server and the project copy pick it up, keep each file under ~60 kB).
