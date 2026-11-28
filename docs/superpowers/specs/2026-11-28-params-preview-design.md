# Parameters: preview, then save (approved 2026-11-28)

**Intent:** trying parameter values must not change the model. `Save changes` writes exactly the geometry
on screen into the STEP, and it stays.

- `Preview` (and Live): runs a temporary copy of the script; every file it writes goes to a temp folder;
  the viewer shows that STEP, marked "not saved". Script and model files stay untouched.
- `Save changes`: writes the values into the script and copies the previewed files over the originals.
  No second rebuild. The previous state stays in Versions.
- `Discard`: back to the saved model. A preview is also dropped on server restart, or when the script or
  model is changed by something else.

**Approaches:** (A) sandbox preview + copy on save (picked); (B) rebuild again on save: double wait, not
guaranteed identical; (C) write at once with undo: does not meet the intent.

**Constraints:** writes made by libraries (Excel, DXF, PDF) are redirected too; runs in a warm runner.
Writes by subprocesses of a script are not caught. Export and Claude see the saved model until saving.
