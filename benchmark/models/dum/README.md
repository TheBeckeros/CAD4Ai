# dum - container house (big real model for testing the tools)

A snapshot of the house made of two 40' HC containers from `Desktop/KONTEJNER DUM` (the working project stays there,
with its documents, calculations and electrical drawings). About 2000 parts: a large real design for testing the
plugin's tools, checks and speed. Only the model is here.

| File | What it is |
|---|---|
| `dum.py` | the script (`VARIANTA` 1 / 2 / 3 -> `dum@V1-vnejsi`, `dum@V2-vnitrni`, `dum@V3-hybrid`) |
| `lib_*.py` | structure, envelope, interior, furniture, HVAC / plumbing (`lib_tzb_v2.py` for V2), electrics, exterior, joints |
| `dispozice.py` | the floor-plan layout model |
| `dum.context.md`, `dum@V1-vnejsi.{intent.md,waivers.json}` | the model's record and inputs of the review (`dum.parts.json` is written by the script, not kept in git) |
| `zaloha/` | the one backup (state before the speed work of 2026-12-13) |

## Build

    DUM_VARIANTA=1 python dum.py       # DUM_STAGE=1..6 builds only the first stages; repeated build ~25 s
