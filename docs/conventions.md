# Conventions for model scripts and files

The one place that states them in full. The short texts that Claude actually receives (the session hint of the mod in
`hooks/register.tsx`, the SessionStart hint of `viewer/cc_hook.py`) and the skills restate parts of it; a test
(`viewer/tests/test_conventions.py`) checks that every restated fact matches the facts below, so they cannot drift apart.
When a convention changes, change it here, in those texts and in the facts block, in one commit.

<!-- facts: the test reads this block; keep it valid JSON -->
```json
{
  "lib_path": "sys.path.insert(0, os.path.expanduser(\"~/.CAD4Ai/lib\"))",
  "export": "assy.export(\"<name>.cad4ai\")",
  "part_types": ["custom", "fastener", "bearing", "seal", "spring", "purchased", "electrical", "other"],
  "motions": ["press", "rotate", "hinge", "slide", "free", "crank", "linkage"],
  "variant_pattern": "<name>@<label>.cad4ai"
}
```

## Files

- **A model is a folder `<name>.cad4ai`** (native format: manifest, B-rep shapes, meshes). The script ends with
  `assy.export("<name>.cad4ai")`; an old `.export("x.step")` in such a script writes `x.cad4ai` too.
- **STEP or any other format only when the task asks** (the viewer's Export menu, or
  `cad4ai export M.cad4ai --format step`). The viewer shows the `.cad4ai` directly; a foreign STEP is still accepted as input.
- **Never read files inside a `.cad4ai` folder as text**; use `cad4ai summary`.
- **Design variants** of one part: export each as `<name>@<label>.cad4ai` in one folder
  (`bracket@A-light.cad4ai`, `bracket@B-ribbed.cad4ai`); the viewer shows a switcher and the user picks one.
- **Helpers:** a model script imports them through `sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))`
  (the stable copy of `cadtools`), never through the versioned plugin path.

## Assemblies and `parts.json`

- Build assemblies with `cq.Assembly`: a unique name for every part, sub-assemblies as nested assemblies, names stable
  between versions (motion and explode files refer to them).
- Add each part to the assembly right after it is built, not all at the end: the viewer shows them live. In a long part
  `from cadtools import live; live.show(body, "BODY")` shows its state after a step.
- Next to the `.cad4ai` folder write `<name>.parts.json`:
  `{"parts": {"<part name>": {"type": "custom|fastener|bearing|seal|spring|purchased|electrical|other",
  "subassembly": "Frame/Cover", "standard": "ISO 4017 M5x16", "material": "S235"}}}` (only the keys you know).
  The viewer groups its parts tree by it; missing entries are added automatically after each export.
- **Moving parts** (a part that moves against the rest of the product in use: button, knob / wheel, lid / door / lever,
  drawer / carriage; a loose part not held at all is `free`) get `"motion": "press|rotate|hinge|slide|free|crank|linkage"` in
  `parts.json` from the first export, unasked. Keys are name prefixes (`"BTN_"`). Never on screws, nuts, rivets, pins or
  anything fixed (a door's screws go in its `"with"`). The PC derives axis, stroke and limits from the geometry and keeps
  `<name>.motion.json` in sync after every rebuild, at no token cost; the user drags these parts along their motion.
  `crank` links crank, rod and slider: `{"type": "crank", "rod": "ROD", "slider": "PISTON"}` on the crank; `linkage` is any flat closed loop: `{"type": "linkage", "links": ["ARM_", ["LINK_", "KNOB"]]}` on the body moved by hand. Animations are
  never made together with a model, only when the user asks (`"animations": true`).
  Details and overrides: skill `cad-motion`.

## Scripts

- Sizes are `UPPER_CASE` parameters at the top, one per line, with a comment
  (`LID_T = 4.0  # lid thickness [mm] 1..10`: unit in brackets, optional range), grouped under `# --- Lid ---` lines.
  The viewer's Parameters tab edits and rebuilds them.

## What to build

- Build only the model and its cheap files (`.cad4ai`, `.parts.json`).
- Never create a hand-written motion file, exploded view or disassembly, drawings or other extras by default, not even after the
  design is done: only when the user asks for them (or confirms the design and says yes to one).
- Do not open the viewer, call it or screenshot it unless asked: every export reloads it by itself.
