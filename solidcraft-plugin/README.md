# CAD4Ai plugin for SolidCraft

A docked panel for a model that Claude wrote with CAD4Ai and shows in [SolidCraft](https://github.com/tangency-labs/solidcraft):

- **CAD4Ai window** (Model tab, and Dashboard in the panel): the viewer's panels in a narrow window beside SolidCraft. It
  follows the design in front and the selection. **Save model** and **Message to Claude** are on the Model tab too.
- **Open, Save, Pack and Go, Export** as in the viewer; the dialogs open on this computer. Save writes the
  SolidCraft design, the project the model is in and a version. The `.cad4ai` model itself is written by the script:
  geometry edited by hand in SolidCraft does not go back into it.
- **Parameters** of the model's script with their ranges and a search (Find). A double-click opens the value.
- **Variants** and **Versions**: a double-click opens one in its own tab (a version can also give its parameters back).
- **Explode**: radial, or the disassembly plan step by step (assembly: the same backwards). Without a plan the button
  asks Claude for one.
- **Checks**, **Compute** (FEM, DFM, optimisation, variants) and the self-enhance **Log**.
- **Message**: a text for Claude with what is selected and the open notes, as a draft in the chat. **Undo** takes the
  last parameter change back.

## Install
1. SolidCraft 0.62 or newer. Preferences > AI > "Let AI agents connect" on.
2. Preferences > Plugins > **Install plugin...**, pick `cad4ai.zip`.
3. It asks for one folder, `bridge`: choose `<your user folder>\.CAD4Ai\sc-bridge`.
4. In Claude ask to show a model in SolidCraft (`cad4ai sc show <model>.cad4ai`).

## How it works
The plugin has no network and starts no programs; SolidCraft does not allow either. It reads `<key>/state.json` in the
granted folder and writes `<key>/request-*.json` there. CAD4Ai's own process (`viewer/cadtools/sc/serve.py`, started with
the model, ends after 24 idle hours) does the work. A request can only name a parameter of its own model.
The plugin asks for one SolidCraft command (`document.inspect`, to find the model's key) and no command group.

## Build
`python build.py` (Rust with `wasm32-unknown-unknown`, `wasm-tools`): component, `plugin check`, `plugin test
--require-cases`, `cad4ai.zip`. `python build.py --no-cargo` only checks, tests and packs.

`src/wit/plugin.wit` is SolidCraft's interface file (MIT OR Apache-2.0).

## Known limits (SolidCraft 0.62)
- No sliders: they exist only in panel version 2, which a plugin with its own code cannot declare yet.
- The panel shows the design it was last refreshed for. After switching tabs press **Refresh**: a change listener may
  not read files.
