# Solution memory: the plugin remembers what was solved and brings it back by itself

Status: design for approval, 2026-12-13.

## Why
Every session troubleshoots from zero. The self-enhance log (88 entries) is write-only: when the same fillet, boolean,
test or tool fails again, nothing looks up whether it was solved before. Results of tests, benchmarks and
optimisations are not kept as "symptom -> cause -> fix", and the most valuable part, **what was tried and did not
help**, is lost. Goal: a known failure costs one round, not a fresh investigation; a fixed plugin bug cannot come back
unnoticed.

Not only failures: **procedures** too. When a session works out how something is done (how joints are built in
SolidCraft, which commands in which order, what the app needs first), the next session must know it at once instead of
exploring again.

## Goals
- Remember every failure that was solved: its signature, cause, the fix that worked, what did not work, evidence.
- Remember every procedure a session worked out (a recipe: when it applies, the steps, the pitfalls, the tool), and
  catch the moment it was worked out without relying on Claude to think of it.
- Bring it back without being asked, at the moment the same failure appears (hook), and on a search.
- Keep measured results (optimisation, test runs) where they can be found again.
- A fixed bug of the plugin gets a regression test (or a fault case); the system nags until it has one.
- Cases that repeat become permanent knowledge (a check, a test, a skill line) through the existing self-enhance flow.

## Non-goals
- No viewer window for cases in this round (the Self-enhance window can show them later).
- No semantic/embedding search: normalized signatures + word overlap are enough and run offline in milliseconds.
- No change to the existing log, lessons and miners beyond linking to cases.

## Anti-goals (failure even if it works)
- Noise: a case opened for every `grep` with exit 1 or a git message. Only real failures count.
- Nagging: the same reminder in every tool result. Each hint at most once per case per session.
- Private data in the public repo. The memory stays in `~/.CAD4Ai`.
- Wrong advice: a stale fix offered as truth. A hint always says how often and when it worked and is marked as a
  lead to check, not an order.

## Approaches (picked: 1)
1. **Solution memory with automatic capture and recall (picked)**: cases captured at failure -> success, recalled by
   the hooks on the next failure. Works without Claude having to remember to search, which is exactly what fails today.
2. Extend the log + a search command: cheap, but depends on Claude remembering to search. Rejected.
3. A full development process (hypothesis -> measurement -> decision record -> mandatory test): heavier on every small
   change. Only its cheapest part is taken: **a fixed bug gets a test**.

## Design
**Store**: `~/.CAD4Ai/self-enhance/cases.jsonl` (private, already in the backup). One case:
`{id, sig, kind (error|test|measure), subject, scope (plugin|model), first, last, seen, status (open|solved|stale),
symptom (<=300 chars), cause, fix, tried [..], evidence, test, area, log_id}`. Module `cadtools/cases.py`.

**Signature**: from the output of a failed command: the last `XxxError: message` / `FAIL test_x.py` / cad4ai
`"error"` line, normalized (paths, numbers, hex ids, quotes -> placeholders) + the subject kind (script name, test file,
cad4ai subcommand). Same normalized text = same case; otherwise word overlap >= 0.6 = "similar".

**What counts as a failure** (anything else is ignored): a Python traceback, a test runner `FAIL` line, a cad4ai
`{"ok": false}`; in a Bash/PowerShell command, PostToolUse or PostToolUseFailure.

**Capture**
- On a failure the hook opens the case (or bumps `seen`) and remembers `subject -> case` for this session.
- When the same subject later runs without failure in the same session, the hook says once:
  `[CAD4Ai memory] <subject> failed with "<sig>" and now passes: record it - cad4ai self-enhance solved N --cause ..
  --fix .. [--tried ..] [--test <path>]`.
- `cad4ai optimize` and `run_all.py` append their outcome as `measure` / `test` cases (best values, failing files,
  times), so a later session finds "this was tried, these were the numbers".

**Recall**
- On a failure with a solved or similar case the hook adds, once per case per session:
  `[CAD4Ai memory] seen 3x (last 2026-12-10): cause ..; worked: ..; did not help: ..; test: ..`.
- `cad4ai self-enhance cases [words]` lists and searches; `cad4ai can <words>` and the web-search hint include
  matching solved cases.

**Recipes (procedures)**
- Kind `recipe`: `{title, when (the situation in words), tool (a tool family: "solidcraft", "cad4ai:motion",
  "viewer", ...), steps [..], pitfalls [..], evidence, used, worked}`. Recorded with
  `cad4ai self-enhance recipe --title .. --when .. --tool .. --step ..* --pitfall ..*` (same id again = update).
- **Capture by detection (Stop hook)**: when Claude ends a turn, the hook reads the session transcript since its last
  look and scores exploration per tool family: calls to one MCP server or one cad4ai subcommand, failed calls among
  them, look-ups (`find_commands`, `skill_reference`, `--help`, describe), probe scripts in a scratch folder, web
  searches. Over the threshold (my call: 8+ calls of one family with 2+ failures or look-ups, or 3+ probe scripts) and
  no `recipe` / `learn` recorded for that family in this session, the hook blocks the stop once with: "You worked out
  how to do <family> (12 calls, 4 failed, 3 look-ups): record the procedure - cad4ai self-enhance recipe ...".
  Once per family per session; never when `stop_hook_active`.
- **Recall**: (1) UserPromptSubmit: a prompt whose words match a recipe's title / when / tool gets the recipe (top 2,
  once per session); (2) PreToolUse on the first call of a tool family in a session (matcher widened to `mcp__.*`)
  gets the recipes of that family; (3) `cad4ai can` and the web-search hint list them.
- **Promotion**: a recipe recalled and confirmed (`self-enhance recipe ID --worked`) twice is listed by `review` to
  be written into the skill of its area (the public plugin) through the existing `learn` flow; `--failed` marks a
  step as wrong and asks for the correction.

**Regression-test rule**
- A solved case with scope `plugin` (the subject is inside the plugin repository) needs `--test` (a file in
  `viewer/tests/` or a case in `benchmark/faults/`). Without it `solved` accepts but answers `todo: add a test`, and
  `self-enhance review` and SessionStart list such cases until they have one. CLAUDE.md gets the rule.

**Promotion**
- A case seen 3+ times or solved twice is listed by `review` as "make it permanent": a check, lint, test or skill
  line, via the existing `self-enhance add` / `learn` (the case keeps the `log_id`).
- A case whose fix was later reported as not working (`self-enhance solved N --failed`) goes back to `open` with the
  old fix moved to `tried`.

## Decided by the builder (my calls)
- Similarity threshold 0.6 and the 300-char symptom limit; tuned by the tests.
- Session memory of "subject -> case" and "hint already given" in `~/.CAD4Ai/cache/hook/` like the other hook state.
- Measure cases from `optimize` and `run_all.py` only (benchmarks already keep `results.jsonl`).
- "Passes later" is not limited to one session: an open case whose subject runs cleanly within 7 days in any session
  of that folder gets the prompt (a fix often lands in the next session).
- A subject passes when the command ran the same script / the same test file (`ok test_x.py` in the runner output)
  / the same cad4ai subcommand on the same model, and its output has no failure signature.

## Tests
`viewer/tests/test_cases.py`: signature normalization (two tracebacks differing in paths/numbers = one case), a
non-failure (`grep` exit 1) opens nothing, failure -> pass prompts once, recall after `solved` shows cause / fix /
tried, the plugin-scope rule answers `todo`, `can` finds a solved case, hints are not repeated in one session.
Recipes: a synthetic transcript with 10 `mcp__solidcraft__*` calls, 3 failed and 2 `find_commands` makes the Stop hook
block once (not twice, not with `stop_hook_active`); a recorded recipe comes back on a matching prompt and on the first
`mcp__solidcraft__` call of a new session, and not on an unrelated prompt.
