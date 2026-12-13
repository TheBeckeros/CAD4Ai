# Working on the CAD4Ai plugin itself

These rules are for sessions that change the plugin (this repository). Model work in other folders follows the skills.

## Edits
- **Change files with the Edit tool (or Write for a new file), never with a Python or shell script that does
  `s.replace(...)` / `re.sub(...)` and writes the file back.** Scripted edits broke again and again: escapes inside a
  heredoc'd script (`\n`, `\b`, `\\`) turned into real newlines or backspaces in the target, CRLF vs LF made multi-line
  replaces miss, a blanket rename put hyphens into identifiers. The self-enhance analysis counted 490 such scripts in
  31 sessions (idea `workflow:text-edit`; its count shows whether this rule works).
- A rename across many files: Grep for the hits, then one Edit per hit (`replace_all` inside one file is fine).
- Generating a whole new file from code (an HTML preview, a data table) is not an edit: a script may write it.

## What a session learns stays in the plugin
A probe, a benchmark or a measurement is not done until its lesson is written where the next session reads it: what
worked, what did not and why, the numbers, how to measure again. Put it into the skill or doc of that area (and point
to it from the SKILL.md that triggers there), the measuring scripts into `benchmark/<topic>/` with a README, never only
into a scratch folder, a chat or memory, and log it with `cad4ai self-enhance learn` (skill cad-self-enhance,
"When we learned something"), which checks that a session will find it. Example: `skills/cad-solidcraft/mechanisms.md`
+ `benchmark/sc_chains/`.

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
