---
name: cad-self-enhance
description: Use in every CAD project and in work on the CAD4Ai plugin, silently, whenever something cost extra rounds (a failed fillet/boolean, a check that fired, a user correction, a repeated attempt, a wrong assumption, a hook false alarm, a missing tool), whenever a probe, experiment, benchmark or research taught something new (a technique that works, a limit of a tool, a measured number, an approach that failed and why), and at the end of each larger task. Keeps a self-enhance log and turns recurring problems into proposed fixes of the method, the code, the checks or the tools. Also when SessionStart says mined improvement ideas wait, or the user asks what the plugin could learn, automate, compute or add next: judge, sharpen and present the ideas (self-enhance analyze / refine / accept).
---

# Self-enhance log (cad4ai self-enhance)

Do not try to foresee every flaw. Watch your own work and fix the system when the same kind of friction repeats.

## When to log (one line each, at once, not at the end)
- a script/boolean/fillet failed or needed a second attempt; a `collide/retain/access/attach/dfm/expect` check fired
- the user corrected you or said "that is wrong / not like that" (the most valuable signal)
- you assumed a size, direction or standard and it was wrong; a rule of `docs/design-rules.md` would have prevented it
- a hook or lint gave a false alarm, or missed something you then found by hand
- you wrote a throwaway check script that the CLI should have had

```
python "<plugin>/viewer/cad4ai.py" self-enhance add --cat method|code|check|tool|knowledge|workflow \
   --what "symptom" --cause "root cause" --fix "what I did now" \
   --proposal "systemic change so it cannot recur" --target design-rules|lint|check|cadtools|skill|hook|viewer \
   --cost <extra rounds> --sev critical|high|medium|low --theme <short-slug> \
   --benefit "what gets better for the user once it is built (first-time-right, fewer rounds, safer product)"
```
Severity (`--sev`): critical = unsafe or wrong product, high = a rule or check was blind and the user found it or it cost 3+
rounds, medium = cost 2 rounds, low = small. Theme (`--theme`): a short slug for the KIND of problem, reuse an existing one from
`self-enhance list` (e.g. missed-check, sheet-as-boxes): the recurrence warning and the viewer's colours follow the theme.
The viewer shows everything in the Self-enhance window (red/orange/yellow/grey bar = severity, x2 / x3 chips = recurrence).
Categories: method = how the design was approached; code = bug in cadtools/viewer; check = a missing or noisy check;
tool = missing CLI/library function; knowledge = wrong fact or standard; workflow = order of steps, tokens, time.
Always give a `--cause` (a symptom alone teaches nothing) and a `--proposal` when one is visible.

### Log the general cause, not the model
The log is read in later projects with other parts. An entry about "the pin did not move with the piston" teaches
nothing there; "a link key in the wrong place is ignored silently, so a carried part stays behind" does. So:
- `--what`: the CLASS of failure in general words (a carried part, a clearance cut, a mating face), never only this
  model's part names. Name the concrete case at most as "e.g. ..." at the end.
- `--cause`: why the system let it happen (an undocumented key, no validation, no check, an unclear rule, a habit
  of skipping a step), not what you typed wrong this once.
- `--proposal`: improve the whole area so the next model is right the first time: one consistent rule, validation
  that names the right fix, automatic inference, a check that would have caught every instance of the class.
  A fix that only repairs the current model belongs in `--fix`, not in `--proposal`.
- `--theme`: the area (motion-links, clearance-cuts), so recurrences of the class meet under one theme.
`self-enhance add` warns when `--what`/`--proposal` read as model-specific (UPPER_CASE part names); rewrite them.

## When we learned something (lessons)
Frictions are half of it. The other half is what now works that did not before, and that must be known in the next
session as if it had always been. A lesson is: a technique that works (and why), a limit of a tool or an app, a
number measured, an approach that failed and why, how to measure it again. It is kept only where a session reads it
by itself at the moment it needs it:
1. Write it into the reference file of that area (`skills/<area>/<topic>.md`, or the area's doc), in general words:
   what the tool can and cannot do, the recipe, a worked example, what failed, the numbers, how to test.
2. Point to it from the SKILL.md that triggers in that situation, with when to read it ("a motion that is not one
   joint: read mechanisms.md first"). A file nobody points to is lost too.
3. Scripts that probed or measured go to `benchmark/<topic>/` with a README (never only in a scratch folder), a
   repeated computation to `cadtools` or a `cad4ai` command.
4. Log it: `cad4ai self-enhance learn --what "the lesson" --area <slug> --into <that file> --when "the situation"
   [--tool benchmark/<topic>/] [--evidence "numbers, how measured"]`. The answer lists what is still missing
   (`todo`); `self-enhance lessons --open` checks all of them against the plugin as it is now.
Do this when the lesson is found, not when the user asks whether anything was learned. SessionStart and `review` show
lessons that are not kept; finish them before new work. The miner flags CAD and plugin sessions that ran probe or
measuring scripts in a scratch folder and kept nothing (`knowhow:lessons-not-kept`): plugin development counts here,
that is where most of what we know about the tools is found.

## Solution memory: never troubleshoot the same thing twice (cases and recipes)
The hooks keep it by themselves (`cadtools/cases.py`, private store `~/.CAD4Ai/self-enhance/cases.jsonl`):
- **A failure** (a Python traceback, a test runner `FAIL`, a cad4ai `"ok": false`) becomes a case. When it was solved
  before, the hook adds `[CAD4Ai memory] ... cause | worked | did not help | test` to the tool result: a lead to check
  first, not an order. When a failed script / test / command passes later, the hook asks once to record it:
  `cad4ai self-enhance solved ID --cause ".." --fix ".." --tried ".." [--tried ".."] [--test <path>]`. Write the cause
  in general words and every attempt that did NOT help: that is what saves the next session. Not a real problem (a
  planned failing test step, a typo): `--dismiss`. A recalled fix that did not hold: `solved ID --failed`.
- **A procedure** a session worked out (how joints are built in SolidCraft, what a command needs first, the order of
  steps) is a recipe: `cad4ai self-enhance recipe --title ".." --when "the situation, Czech and English words"
  --tool <family: solidcraft | mitcad | cad4ai:motion | viewer ..> --step ".." --step ".." [--pitfall ".."]
  [--evidence ".."]`. The Stop hook asks for one when a session made many calls of one tool family with failures or
  look-ups, or ran probe scripts; record it then, or say in one line that nothing general was learned. Recipes come
  back by themselves on a matching prompt and on the first call of that tool family in a session. After following
  one: `recipe ID --worked` (or `--failed --evidence "which step"`); twice worked = `review` offers it for the skill.
- **Results** of `cad4ai optimize` and `run_all.py` are kept as measures (`self-enhance cases <words>` finds them).
- **A fixed plugin bug gets a regression test** (a file in `viewer/tests/` or a case in `benchmark/faults/`), passed
  as `--test`; `review` and SessionStart list fixes without one.
- Search: `cad4ai self-enhance cases <words>`; `cad4ai can <words>` and the web-search hint include solved cases and
  recipes. A recipe proven twice belongs in the skill of its area (the `learn` flow), so it travels with the plugin.

## Recurrence rule
`self-enhance add` answers with `recurrence` when the same cat/target is open again. Then do not just fix the instance:
propose the systemic change (a new design rule with its reason, a lint/check, a library function, a skill line)
and ask the user for a yes before editing the plugin.

## End of every larger task (and at the start of a new project)
Run `self-enhance review`. It ranks open proposals by cost and recurrence and shows failures the hooks counted by
themselves (`doctor_failures_by_project`). Tell the user in 3-5 lines: what hurt most, what you propose, what it
would cost. When a proposal is built: `self-enhance done ID --note ...` (or `--rejected` when the user declines).

## Ideas: what the work leaves behind (self-enhance 2)
The log only holds what you noticed. The miners (`cadtools/selfmine.py`, run daily by the hook and by `analyze`) read
what nobody reported, all on this PC:
- the Claude Code transcripts: throwaway Python (what was computed or measured by hand), `cad4ai` usage and errors,
  tool errors, the user's corrections, model scripts rebuilt by trial and error
- the CadQuery script corpus: helpers copied between projects, reimplementations of cadtools functions, standard parts
  typed by hand
- the hook log: checks and lint rules that keep firing after exports
They turn the patterns into ranked **ideas** of seven kinds: `compute` (hand it to the PC), `tool` (new command),
`library` (new or better cadtools function), `knowhow` (skill line, design rule, "the tool exists but is not used"),
`automation` (a repeated chore), `workflow`, `code`.

The miners see patterns, not designs. Your part is the judgement:
1. `cad4ai self-enhance analyze` (SessionStart says when ideas wait; do it at a natural pause, at the end of a larger
   task, or when the user asks how the plugin could improve; never in the middle of their design work).
2. For each new idea read the evidence (examples, counts, projects) and decide whether it is real. A pattern from
   plugin development (except lessons not kept), a one-off project or a false match is rejected with a note, not
   shown to the user.
3. Turn the real ones into a concrete design: which function or command, its signature and inputs, where it lives,
   what it replaces, how it is tested. `cad4ai self-enhance refine KEY --proposal ".." --effort S|M|L`.
   Think wider than the miner's text: what would make the whole class of work cheaper, not just this instance.
   - compute: what is deterministic and repeated (formulas, standard lookups, sweeps, geometry measures) goes to a
     cadtools function or a `cad4ai` command with units in and out; judgement stays with Claude.
   - knowhow: the cheapest fix is often one line in the skill or the SessionStart hint at the moment it is needed.
   - library: one tested version with parameters for what the copies do differently; the copies then import it.
4. Show the user the best 3 to 5: what, the evidence in one line, the gain, the effort. Accept / reject on their word
   (`self-enhance accept|reject KEY`); accept opens a log entry with theme = KEY. Build only after a yes.
5. When it is built: `self-enhance done ID` on that log entry. The next analyses measure the effect (the pattern's
   count before and after: `better`, `no change yet`, `not working`). A built idea that does not work is a new
   friction to log, with its cause.
`self-enhance roadmap` lists what to build next (accepted first, value per effort) and whether built ideas worked.
The viewer's Self-enhance window shows the same as Ideas / Roadmap / Log, with Accept and Reject buttons.

## Rules
- Log facts, no excuses and no blame; short; Czech or English as the project goes.
- What the user corrects most is time and surprises: say before acting what will be rebuilt, deleted or take long
  (the `workflow:slow-turns` idea measures short requests that took 10+ minutes); change only what was asked.
- Never put secrets or customer data into the log (it is shared by all projects). The miners keep only short
  snippets as evidence and send nothing anywhere; do not copy transcript content into the plugin's code or docs.
- A proposal changes the plugin only after the user agrees; the log itself needs no asking.
