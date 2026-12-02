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

## Before calling a change done
- `python viewer/tests/run_all.py` (every `viewer/tests/test_*.py`; CI runs the same on Windows and Ubuntu).
- A viewer change: also load the viewer page (headless smoke test `tests/test_viewer_smoke.py` covers the windows).
- Friction while working: `python viewer/cad4ai.py self-enhance add ...` (skill `cad-self-enhance`).
