---
name: cad-self-enhance
description: Use in every CAD project, silently, whenever something cost extra rounds (a failed fillet/boolean, a check that fired, a user correction, a repeated attempt, a wrong assumption, a hook false alarm, a missing tool), and at the end of each larger task. Keeps a self-enhance log and turns recurring problems into proposed fixes of the method, the code, the checks or the tools.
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
   --cost <extra rounds> --sev critical|high|medium|low --theme <short-slug>
```
Severity (`--sev`): critical = unsafe or wrong product, high = a rule or check was blind and the user found it or it cost 3+
rounds, medium = cost 2 rounds, low = small. Theme (`--theme`): a short slug for the KIND of problem, reuse an existing one from
`self-enhance list` (e.g. missed-check, sheet-as-boxes): the recurrence warning and the viewer's colours follow the theme.
The viewer shows everything in the Self-enhance window (red/orange/yellow/grey bar = severity, x2 / x3 chips = recurrence).
Categories: method = how the design was approached; code = bug in cadtools/viewer; check = a missing or noisy check;
tool = missing CLI/library function; knowledge = wrong fact or standard; workflow = order of steps, tokens, time.
Always give a `--cause` (a symptom alone teaches nothing) and a `--proposal` when one is visible.

## Recurrence rule
`self-enhance add` answers with `recurrence` when the same cat/target is open again. Then do not just fix the instance:
propose the systemic change (a new design rule with its reason, a lint/check, a library function, a skill line)
and ask the user for a yes before editing the plugin.

## End of every larger task (and at the start of a new project)
Run `self-enhance review`. It ranks open proposals by cost and recurrence and shows failures the hooks counted by
themselves (`doctor_failures_by_project`). Tell the user in 3-5 lines: what hurt most, what you propose, what it
would cost. When a proposal is built: `self-enhance done ID --note ...` (or `--rejected` when the user declines).

## Rules
- Log facts, no excuses and no blame; short; Czech or English as the project goes.
- Never put secrets or customer data into the log (it is shared by all projects).
- A proposal changes the plugin only after the user agrees; the log itself needs no asking.
