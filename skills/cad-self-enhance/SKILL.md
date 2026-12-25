---
name: cad-self-enhance
description: Use when developing the CAD4Ai plugin itself, or when the user asks what CAD4Ai could learn, automate, improve or add next, or to log a problem with it. Keeps the log of frictions, lessons, solved failures and recipes, and turns mined patterns into ranked ideas. Not part of a design session.
---

# Self-enhance: how the plugin improves

`cad4ai self-enhance <command>`; the store is private (`~/.CAD4Ai/self-enhance/`). During a design nothing here is a duty: the hooks
store failures and recall solved ones by themselves, and a daily miner reads the transcripts, the scripts and the hook log on this
PC. If a CAD4Ai tool itself was wrong or missing, tell the user in one line and log it with `add`.

## Commands
```
self-enhance add --cat method|code|check|tool|knowledge|workflow --what ".." --cause ".." --fix ".." --proposal ".."
    --target lint|check|cadtools|skill|hook|viewer --sev critical|high|medium|low --theme <slug> [--benefit ".."] [--cost N]
self-enhance learn --what ".." --area <slug> --into <file> --when ".." [--tool benchmark/<topic>/] [--evidence ".."]
self-enhance solved ID --cause ".." --fix ".." [--tried ".."] [--test <path>] | --dismiss | --failed
self-enhance recipe --title ".." --when "Czech and English words" --tool <family> --step ".." [--pitfall ".."] | ID --worked
self-enhance cases <words> | review | list | done ID --note ".." | lessons --open
self-enhance analyze | refine KEY --proposal ".." --effort S|M|L | accept|reject KEY | roadmap
```

## What makes an entry useful later
It is read in other projects with other parts, so describe the class of the problem, not this model:
- `--what`: "a carried part stays behind", not "the pin did not move with the piston".
- `--cause`: why the system let it happen (an undocumented key, no validation, a blind check).
- `--proposal`: the change after which the whole class cannot recur. What repairs only this model belongs in `--fix`.
- Severity: critical = unsafe or wrong product, high = a check was blind and the user found it, medium = 2 rounds, low = small.
`add` answers with `recurrence` when the same area is open again: then change the system, not the instance.

## A lesson is kept only where a session reads it
A technique, a limit of a tool or a measured number goes into the reference file of its area, that area's SKILL.md says when to
read it, the measuring scripts go to `benchmark/<topic>/` with a README, and `learn` logs it (its `todo` names what is missing).
Before adding a line to a SKILL.md ask whether a strong model would get it wrong without the line. Facts about our tools: yes. General
engineering advice: no. Better than a line is a check, a validation or a default that makes the line unnecessary.
A slow viewer, rebuild or hook: `benchmark/change_speed/README.md` (what cost what, how to measure, where the profilers lie).

## Ideas
`analyze` ranks patterns (repeated scripts, unused functions, checks that keep firing). They are patterns, not designs: read the
evidence, reject what is a false match or a one-off, turn the rest into a concrete function, command or check, and show the
user the best three with evidence, gain and effort. Build after a yes; `done ID` then lets later analyses measure the effect.
A fixed plugin bug gets a regression test (`viewer/tests/` or `benchmark/faults/`). Never log secrets or customer data.
