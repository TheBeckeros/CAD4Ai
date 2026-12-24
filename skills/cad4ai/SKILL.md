---
name: cad4ai
description: Only for Codex and other clients without Claude Code hooks (in Claude Code use cad-tools). Design or modify mechanical parts and assemblies, build or check CadQuery models, open CAD4Ai preview or canvas, send to SolidCraft (SC), read CAD notes. Návrh a konstrukce dílů a sestav, náhled CAD, plátno, připoj SC.
---
Use the plugin root two directories above this skill. Run from the user's project.
Before mechanical design read [the engineering workflow](../../docs/engineering-workflow.md)
and follow it through handoff. Run can before geometry and record inputs, calculations and table results.
Run python -B "<root>/preview.py" [absolute-model-path] and open the printed URL in the Codex right browser panel via open_in_codex. Append canvas for the drawing canvas. Verify api/latest for the requested model. Reuse this project data at .CAD4Ai-Codex. Check notes and inbox there on relevant turns.
Use python -B "<root>/viewer/cad4ai.py" for cad4ai commands. Follow bundled skills and docs relative to root. Replace Claude Browser with the Codex browser. Claude hooks do not run here. Manually run lint on edited scripts, after on exported models, doctor on failures. Use summary for native models. Keep stable component names.
For SolidCraft use cad-solidcraft, sc show only on request, then sc check, sc notes and sc selection. Prefer the live window. Run outside sandbox if local IPC or ~/.CAD4Ai writes are blocked. Never overwrite an unrelated design.
