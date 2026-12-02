# Self-enhance 2: the plugin watches how we work and proposes what to build next

## Goal
Until 1.5 the self-enhance log only held what Claude chose to report. Version 2 also **finds what nobody reported**.
It reads the evidence the work leaves behind and turns recurring patterns into ranked, evidence-backed **ideas**:
- improvements of existing library functions and the know-how (skills, design rules)
- new tools (CLI commands, cadtools functions)
- procedures and automation
- **computations to hand over to the PC** (what Claude now works out in throwaway scripts)

The user accepts or rejects each idea. Accepted ideas become open proposals in the log, and the effect of a built
idea is measured: does its pattern really go down afterwards?

## Division of work
- **The PC (cheap, mechanical): `cadtools/selfmine.py`** mines the sources, clusters the patterns, counts and ranks
  them, and keeps the evidence. No tokens are spent.
- **Claude (judgement):** reads the short brief (`self-enhance analyze`), sharpens a generic idea into a concrete
  design (`self-enhance refine KEY --proposal ..`), and asks the user before anything is built.

## Sources (all local, nothing leaves the PC)
| Source | Where | Signal |
|---|---|---|
| Claude Code session transcripts | `~/.claude/projects/*/*.jsonl` | throwaway Python (`python -c`, heredocs, scratch scripts), `cad4ai` usage and errors, tool errors, user corrections, model-script rebuild churn |
| CadQuery script corpus | Documents, Desktop | helper functions repeated across projects (library candidates), reimplementations of existing cadtools functions, hard-coded standard parts |
| Hook log | `~/.CAD4Ai/cache/hook/log.jsonl` | lint rules and doctor categories that keep firing (prevent instead of detect) |
| Self-enhance log | `~/.CAD4Ai/self-enhance/log.jsonl` | recurring themes (as before) |

Transcripts are parsed once per file (cache keyed by size + mtime). Only short snippets (at most 160 characters) are
kept as evidence.

## Idea kinds
`compute` (hand it to the PC), `tool` (new command), `library` (new or better cadtools function), `knowhow` (skill,
design rule, hint: "the tool exists but is not used"), `automation` (a repeated multi-step chore), `workflow`
(order of steps, tool errors), `code` (a recurring bug).

## Lifecycle
`new` -> `accepted` (a log entry with the proposal is opened, theme = idea key) -> `done` (via the log entry) or
`rejected`. A rejected idea comes back only when its evidence has doubled since the rejection. Every analyze run
adds a point to the idea's trend, so a done idea shows whether its pattern dropped.

## Interfaces
- CLI: `self-enhance analyze | ideas | roadmap | accept KEY | reject KEY | refine KEY --proposal ..`
- Viewer: the Self-enhance window gets the tabs Log / Ideas / Roadmap, with Accept / Reject buttons and an
  Analyze now button (`POST /api/self-enhance {analyze:true}`, `{key, decision}`).
- Hook: the daily background job runs the analysis; SessionStart says in one line how many new ideas wait.
