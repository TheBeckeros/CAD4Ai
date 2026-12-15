# Working on the CAD4Ai plugin itself

For mechanical model work read [the engineering workflow](docs/engineering-workflow.md)
before sizing parts and follow its evidence requirements through delivery.

These rules are for sessions that change the plugin (this repository). Model work in other folders follows the skills.

## Direction first
`docs/DIRECTION.md` is the development compass: the north star, the six pillars (state and gap), the arc of the
stages, decisions and dead ends, and the frontier (next steps with hypothesis and measure). Read it before proposing
or starting work; judge an idea by the pillar it serves and by its pattern ("a capability is not done until something
brings it to the moment of use and a number shows it is used"). Update it at every minor release (section 6;
`tests/test_direction.py` fails when it falls two minor versions behind).

## Edits
- **Change files with the Edit tool (or Write for a new file), never with a Python or shell script that does
  `s.replace(...)` / `re.sub(...)` and writes the file back.** Scripted edits broke again and again: escapes inside a
  heredoc'd script (`\n`, `\b`, `\\`) turned into real newlines or backspaces in the target, CRLF vs LF made multi-line
  replaces miss, a blanket rename put hyphens into identifiers. The self-enhance analysis counted 490 such scripts in
  31 sessions (idea `workflow:text-edit`; its count shows whether this rule works).
- A rename across many files: Grep for the hits, then one Edit per hit (`replace_all` inside one file is fine).
- Generating a whole new file from code (an HTML preview, a data table) is not an edit: a script may write it.
- A helper script that calls the tools (collide, motion, run_faults ...) needs `if __name__ == "__main__":`: the tools
  start worker processes, and without the guard a pool hung (`core.spawn_safe()` now falls back to one process).
- Things critical to the plugin (memory notes, plans in `docs/design/`, repository files, models, hand-made data) are
  never deleted on a vague "clean up": list exactly what would go and wait for a yes (docs/working-style.md rule 4).
  Regenerable caches may go.

## What a session learns stays in the plugin
A probe, a benchmark or a measurement is not done until its lesson is written where the next session reads it: what
worked, what did not and why, the numbers, how to measure again. Put it into the skill or doc of that area (and point
to it from the SKILL.md that triggers there), the measuring scripts into `benchmark/<topic>/` with a README, never only
into a scratch folder, a chat or memory, and log it with `cad4ai self-enhance learn` (skill cad-self-enhance,
"When we learned something"), which checks that a session will find it. Example: `skills/cad-solidcraft/mechanisms.md`
+ `benchmark/sc_chains/`.

## Keep the plugin lean (the person's standing rule)
- Add a file only when the plugin itself needs it. Project work (a house, a machine for a customer) with its
  documents, calculations, drawings and research lives in the project's own folder, never here.
- `benchmark/models/<name>/` and `examples/<name>/`: one model per folder, folder = script name, snake_case; only the
  model (script, its libraries, `context.md`, `parts.json`, intent) and the scripts that measure it, the newest version
  plus ONE `zaloha/`. A newer version replaces the backup; say what went away.
- Specs and plans of bigger changes: `docs/design/YYYY-MM-DD-<topic>.md`. Session notes, drafts and scratch files
  never go into the repository.
- `viewer/tests/test_repo_hygiene.py` enforces it (root entries, documents, backups).

## A fixed bug gets a test; what was solved is recorded
- Every fixed bug of the plugin gets a regression test that failed before the fix (`viewer/tests/test_*.py` or a case
  in `benchmark/faults/`). Record the fix in the solution memory with it:
  `cad4ai self-enhance solved ID --cause .. --fix .. --tried .. --test <path>` (the hook names the ID).
- A procedure worked out while developing (how an app's API behaves, the order a tool needs) is a recipe
  (`self-enhance recipe`), so the next session does not explore again. Skill cad-self-enhance, "Solution memory".

## Before calling a change done
- The tests of the area you touched: `python viewer/tests/run_all.py <name-filter ...>` (e.g. `capabilities guards`).
  The whole suite (`run_all.py` with no filter, minutes) only before a push to GitHub or when the change touches the
  shared core (`cadtools/core.py`, `native.py`, `cc_hook.py`, the server); run it in the background.
- A viewer change: also load the viewer page (headless smoke test `tests/test_viewer_smoke.py` covers the windows).
- Friction while working: `python viewer/cad4ai.py self-enhance add ...` (skill `cad-self-enhance`).

## Releasing: local first, GitHub now and then
- After a finished change: bump the version in `.claude-plugin/plugin.json` + CHANGELOG, commit only your own files
  (other sessions work in this folder too: check `git status`), then `claude plugin update CAD4Ai@CAD4Ai`. The
  marketplace is this local folder, so the update takes seconds and needs no GitHub.
- GitHub (push, tag, release with `cad4ai.zip` taken from the tag, private backup `backup.ps1`) only when the person
  asks, or at most once a day after larger work. Do not wait for CI: a red run is fixed in the next change.
