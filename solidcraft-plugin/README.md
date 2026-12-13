# CAD4Ai plugin for SolidCraft

A docked panel for a model that Claude wrote with CAD4Ai and shows in [SolidCraft](https://github.com/tangency-labs/solidcraft):

- **Parameters** of the model's script with their ranges. A double-click opens the value; Apply rebuilds the model.
- **Variants** (`name@label.cad4ai`): a double-click opens one in its own tab.
- **Checks**: collisions and the other checks CAD4Ai runs after an export.
- **Message**: a text for Claude, with what is selected and the open review notes, as a draft in the chat.
- **Undo** takes the last parameter change back.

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
