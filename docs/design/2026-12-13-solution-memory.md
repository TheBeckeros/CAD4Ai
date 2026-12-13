# Solution memory Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** failures of scripts, tests and `cad4ai` commands are remembered with cause, fix and what did not help, procedures a session worked out are kept as recipes, and the hooks bring both back by themselves the next time they apply; a fixed plugin bug gets a test.

**Architecture:** one new module `viewer/cadtools/cases.py` owns the store (`~/.CAD4Ai/self-enhance/cases.jsonl`), the failure parser, signatures, search and recall. `cc_hook.py post()` calls it on every Bash/PowerShell result; `cad4ai self-enhance solved|cases`, `optimize`, `run_all.py`, `orient.search` and `selfenhance.review` use it.

**Tech Stack:** Python 3 standard library only (json, re, hashlib, time, os). Script-style tests like the rest of `viewer/tests/`.

**Spec:** `docs/design/2026-12-13-solution-memory-design.md`

## Global Constraints
- Store: `os.path.join(core.APP_HOME, "self-enhance", "cases.jsonl")`; `CAD4AI_HOME` redirects it (tests use a temp dir).
- Nothing about cases is written inside the plugin repository.
- Symptom kept at most 300 characters; similarity threshold 0.6 (word overlap, Jaccard on normalized tokens).
- A hint about one case at most once per session; the "now passes, record it" prompt at most once per case per session.
- "Passes later" counts within 7 days, any session, same folder or same plugin.
- Hook output lines start with `[CAD4Ai memory]`.
- Edits with the Edit tool only (CLAUDE.md).

## Review Focus
- A command that fails without a Python/test/cad4ai failure (`grep` exit 1, `git status` error) opens no case - test in Task 1.
- The same traceback from two runs with different paths, line numbers and numbers is ONE case with `seen == 2` - Task 1.
- `run_all.py` output with several FAIL blocks opens one case per failing test file, and `ok test_x.py` later counts as a pass for that file only - Task 1.
- A solved case whose fix later fails again (`--failed`) goes back to `open` with the old fix in `tried` - Task 2.
- A hook error must never break Claude's tool call: `cases` errors are swallowed in `post()` - Task 3 (hook test with a corrupt cases.jsonl line still returns normally).

---

### Task 1: the store, failure parser and recall (`cadtools/cases.py`)

**Files:**
- Create: `viewer/cadtools/cases.py`
- Test: `viewer/tests/test_cases.py`

**Interfaces:**
- Produces:
  - `STORE: str`; `normalize(line: str) -> str`; `tokens(text: str) -> set[str]`
  - `parse(output: str, command: str = "", cwd: str = "") -> dict` = `{"failures": [Failure], "passes": [subject: str]}`;
    Failure = `{"sig": str, "subject": str, "kind": "error"|"test", "symptom": str}`. Subjects: `script:<basename>`,
    `test:<test file>`, `cad4ai:<subcommand>`.
  - `observe(fail: dict, cwd: str) -> dict` opens or bumps a case (`seen += 1`, `last = now`), returns the case.
  - `recall(sig: str, limit: int = 2) -> list[dict]`: solved cases with the same sig first, then solved/open similar (>= 0.6).
  - `open_for(subject: str, cwd: str, days: int = 7) -> list[dict]`: open cases of that subject seen within `days`.
  - `solve(cid: int, cause: str, fix: str, tried: list[str] | None = None, test: str = "", failed: bool = False) -> dict`
    returns `{"ok", "case", "todo": [..]}`; `todo` contains `"add a regression test (viewer/tests or benchmark/faults) and pass --test"` when `case["scope"] == "plugin"` and no test.
  - `measure(subject: str, summary: str, evidence: dict) -> dict` (kind `measure`, status `solved`).
  - `search(words: list[str], limit: int = 8) -> list[dict]`; `hint(case: dict) -> str` (one line: seen N x, last date, cause, worked, did not help, test).
  - `review_items() -> dict` = `{"plugin_without_test": [..], "make_permanent": [..]}` (seen >= 3 or solved twice).

- [ ] **Step 1: Write the failing tests** `test_cases.py` (script style, `os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()` before importing cadtools):
  - two tracebacks ending `ValueError: bad radius 2.5 at C:\a\b.py line 12` and `ValueError: bad radius 3.75 at D:\x.py line 99` give the same `normalize` result; `observe` both -> one case, `seen == 2`
  - `parse("grep: no match", "grep x f")["failures"] == []`
  - `parse` of runner text `"FAIL test_a.py (3 s)\nTraceback...\nAssertionError: x\nok   test_b.py (1 s)\nFAIL test_c.py (1 s)\nKeyError: 'k'"` -> failures subjects `{"test:test_a.py", "test:test_c.py"}`, passes contains `"test:test_b.py"`
  - `parse('{"ok":false,"error":"NotInTable: M7"}', 'python viewer/cad4ai.py std "M7"')` -> subject `cad4ai:std`
  - after `solve(id, "cause X", "fix Y", ["tried Z"])`, `recall(sig)[0]["fix"] == "fix Y"` and `hint(...)` contains `"cause X"`, `"fix Y"`, `"tried Z"`
  - `solve(..., failed=True)` on a solved case -> status `open`, old fix in `tried`
  - a case observed with `cwd` = the plugin root -> `scope == "plugin"`, `solve` without test -> `todo` non-empty; with `test="viewer/tests/test_x.py"` -> `todo == []`
  - a corrupt line in cases.jsonl is skipped by every reader
- [ ] **Step 2: Run** `python -B viewer/tests/test_cases.py` -> fails (no module).
- [ ] **Step 3: Implement `cadtools/cases.py`** with the interfaces above. `normalize`: paths (`[A-Za-z]:\\...`, `/...` with a separator), hex `0x..`, numbers, quoted strings -> `<p>`, `<n>`, `<s>`; lowercase; collapse spaces. Failure line in a traceback = last line matching `^\s*[\w.]+(Error|Exception|Warning|Interrupt)\b.*`. Scope `plugin` when cwd or the script path is inside `orient.ROOT`. Writes rewrite the file through `fsutil` atomic write (as `selfenhance._write_all`).
- [ ] **Step 4: Run** the test -> `OK`.
- [ ] **Step 5: Commit** `cases.py`, `test_cases.py`.

### Task 2: the commands (`self-enhance solved | cases`, measures from optimize and run_all)

**Files:**
- Modify: `viewer/cad4ai.py` (`cmd_self_enhance`, the `self-enhance` parser: `--tried` (append), `--test`, `--failed`; `cmd_optimize`)
- Modify: `viewer/tests/run_all.py` (`main()` end)
- Test: `viewer/tests/test_cases.py` (CLI part)

**Interfaces:**
- Consumes: Task 1 `solve`, `search`, `measure`.
- Produces: `cad4ai self-enhance solved ID --cause .. --fix .. [--tried ..]* [--test PATH] [--failed]` -> JSON of `solve`; `cad4ai self-enhance cases [words..]` -> `{"ok", "cases": [..]}` (no words: newest 15 open + solved).

- [ ] **Step 1: Failing test:** CLI `self-enhance solved` on a case made by `observe` returns `ok` and the stored fix; `self-enhance cases radius` lists it.
- [ ] **Step 2: Run** -> fails.
- [ ] **Step 3: Implement** the two actions (`id` positional is the case id; `cases` takes the words from `id` + a new `words` nargs `*`). `cmd_optimize`: after `optimise`, `cases.measure("optimize:" + basename(script), "<objective> best <metrics>", res.get("best") or {})` inside `try/except`. `run_all.py`: after the loop, one `measure("run_all", "N ok, M failed: names", {"failed": [...], "seconds": total})`; import guarded so the runner works without it.
- [ ] **Step 4: Run** the test -> OK.
- [ ] **Step 5: Commit.**

### Task 3: the hook captures and recalls (`cc_hook.py post`)

**Files:**
- Modify: `viewer/cc_hook.py` (`post()`, new `_memory(ev, cwd) -> str | None`)
- Test: `viewer/tests/test_cases.py` (hook part, via `subprocess` of `cc_hook.py post` with `CAD4AI_HOME`)

**Interfaces:**
- Consumes: Task 1 `parse`, `observe`, `recall`, `open_for`, `hint`.
- Produces: `_memory(ev, cwd) -> str | None`, the `[CAD4Ai memory]` text appended to `reports` in `post()`.

- [ ] **Step 1: Failing tests:**
  - event with a traceback output and session `s1` -> no hint (new case), case stored
  - after `solve`, the same failure in session `s2` -> text contains `[CAD4Ai memory]` and the fix; a second identical event in `s2` -> no repeat
  - a failure in `s3`, then a clean run of the same script in `s3` -> text contains `self-enhance solved <id>`; a further clean run -> nothing
  - a corrupt cases.jsonl line -> `post` still exits 0
- [ ] **Step 2: Run** -> fail.
- [ ] **Step 3: Implement** `_memory`: `parse(_output_text(ev), command, cwd)`; for each failure `observe` + `recall` (skip the case itself unless solved) and add `hint` once per (session, case id) (state file `cache/hook/memory/<session>.json`); for each pass `open_for(subject)` -> prompt once per (session, case). Whole body in `try/except Exception: return None`. Call it in `post()` before the doctor block; append to `reports`.
- [ ] **Step 4: Run** -> OK; also `python viewer/tests/run_all.py guards cycle_f0 report_repeat` stays green.
- [ ] **Step 5: Commit.**

### Task 3b: recipes - record, detect exploration (Stop hook), recall (prompt, first tool call)

**Files:**
- Modify: `viewer/cadtools/cases.py` (recipes), `viewer/cad4ai.py` (`self-enhance recipe`: `--title --when --tool --step* --pitfall* --worked --failed`)
- Modify: `viewer/cc_hook.py` (new mode `stop`; `prompt()` adds recipe recall; `pre()` recall on the first call of a tool family), `hooks/hooks.json` (`Stop` -> `cc_hook.py stop`; PreToolUse matcher `Read|Bash|PowerShell|WebSearch|WebFetch|mcp__.*`)
- Test: `viewer/tests/test_cases.py` (recipe part)

**Interfaces:**
- Produces in `cases.py`:
  - `recipe(title: str, when: str, tool: str, steps: list[str], pitfalls: list[str], evidence: str = "", rid: int | None = None) -> dict`
  - `recipe_feedback(rid: int, worked: bool, note: str = "") -> dict`
  - `recipes_for(text: str = "", tool: str = "", limit: int = 2) -> list[dict]`; `recipe_text(r: dict) -> str`
  - `family(tool_name: str, command: str = "") -> str | None`: `mcp__solidcraft__x` -> `"solidcraft"`, a `cad4ai.py motion ...` command -> `"cad4ai:motion"`, else None
  - `exploration(transcript_path: str, since_line: int) -> tuple[dict[str, dict], int]`: per family `{"calls", "failed", "lookups", "probes", "web"}` and the new line count
  - `EXPLORE_MIN_CALLS = 8`, `EXPLORE_MIN_SIGNALS = 2`, `EXPLORE_MIN_PROBES = 3`

- [ ] **Step 1: Failing tests:** build a synthetic JSONL transcript (assistant `tool_use` blocks named `mcp__solidcraft__call_command` x8 + `mcp__solidcraft__find_commands` x2, user `tool_result` with `is_error: true` x3); `cc_hook.py stop` with `{"session_id": "r1", "transcript_path": ..., "stop_hook_active": false}` prints `"decision": "block"` with `self-enhance recipe` and `solidcraft`; the same call again prints nothing; with `stop_hook_active: true` prints nothing. After `recipe("Joints in SolidCraft", "build joints / vazby in SolidCraft", "solidcraft", ["..."], ["..."])`: `prompt` with "udělej vazby v SolidCraftu" in a new session returns the recipe; `pre` for `mcp__solidcraft__call_command` in another new session returns it once; prompt "what is the weather" returns nothing.
- [ ] **Step 2: Run** -> fail.
- [ ] **Step 3: Implement.** Stop: offsets per session in `cache/hook/explore/<session>.json`; a family counts as recorded when the transcript since the start has `self-enhance recipe` / `self-enhance learn` with `--tool <family>` or the family name in its text. Recall matching = `orient._stems` overlap on title + when + tool, at least 2 stems or the tool name.
- [ ] **Step 4: Run** -> OK, plus `python viewer/tests/run_all.py capabilities guards`.
- [ ] **Step 5: Commit.**

### Task 4: recall everywhere else, the rule, the docs

**Files:**
- Modify: `viewer/cadtools/orient.py` (`search` adds `"cases"`: solved cases via `cases.search`; `web_hint` includes them)
- Modify: `viewer/cadtools/selfenhance.py` (`review()` adds `"cases": cases.review_items()`)
- Modify: `viewer/cc_hook.py` (`_self_enhance_hint`: `N fixed plugin bug(s) without a regression test`)
- Modify: `CLAUDE.md` (rule "A fixed bug gets a test"), `skills/cad-self-enhance/SKILL.md` (section "Solution memory"), `docs/CAPABILITIES.md` (row), `CHANGELOG.md`, `.claude-plugin/plugin.json` (3.13.0)
- Test: `viewer/tests/test_cases.py`, `viewer/tests/test_capabilities.py` (module `cases` must be on the page)

- [ ] **Step 1: Failing tests:** `orient.search(["radius"])["cases"]` lists a solved case; `selfenhance.review()["cases"]["plugin_without_test"]` lists a plugin case solved without test.
- [ ] **Step 2: Run** -> fail.
- [ ] **Step 3: Implement** the four code changes; write the docs: SKILL.md section (what is captured, `solved` with `--tried` and `--test`, how recall shows up, "a hint is a lead to check"), CLAUDE.md rule, CAPABILITIES row in section 1 (`self-enhance cases / solved`).
- [ ] **Step 4: Run** `python viewer/tests/run_all.py` (whole suite, in the background) -> `ALL OK`.
- [ ] **Step 5: Commit, local release** 3.13.0 (`claude plugin update CAD4Ai@CAD4Ai`).
