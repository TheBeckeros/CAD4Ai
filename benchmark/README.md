# benchmark/

| Folder | Measures |
|---|---|
| `loads/` | the stress in `cad4ai loads` against eleven textbook cases, and what the solver is wrong about |
| `models/frezka/`, `models/legpress/` | big models: speed (`frezka/bench.py`, `cycle/`) and what the checks say about a real design |
| `models/dum/` | container house (~2000 parts): the script and its libraries, a big real model |
| `change_speed/` | from a change of a script to the picture; frames of the viewer with a section (the house, real graphics card) |
| `trials/` | eight designs made with the tools, every check run on them, with what they have to be told and how long it takes |
| `retrace/` | how many foreign parts come back as a script that gives the same solid, and how many of its sizes can be changed |
| `effect/` | does a version change how Claude works: rates per 1000 tool calls from the transcripts on this PC |
| `cycle/`, `motion_speed/`, `sc_chains/` | measuring scripts with their README: edit cycle, motion search, SolidCraft energy chains |

Only models and the scripts that measure them live here: no project documents, calculations or drawings, and per model
only the newest version plus one `zaloha/` (checked by `viewer/tests/test_repo_hygiene.py`).
| `designer/` | **does Claude design better with this version?** 31 briefs in 11 areas with criteria fixed beforehand (Czech) |
| `faults/` | **reliability (R8): how many seeded functional faults do the checks catch?** |

## faults/ - fault-catch benchmark

Zero collisions does not mean the design works (rule 5 of the plan, `docs/design-rules.md` 11, 12, 17). This benchmark
counts it: each case is a small model with ONE fault that earlier passed the checks and was wrong anyway (or that a
design rule names), plus the same model corrected as a control.

    python benchmark/faults/run_faults.py                 # table, "CAUGHT X of N", misses; appends a line to results.jsonl
    python benchmark/faults/run_faults.py --only screw_too_short --no-log
    python benchmark/faults/run_faults.py --self-enhance       # also writes every miss to the self-enhance as a check proposal

A case is **caught** when its detector reports the fault on the faulty model and stays silent on the control
(**noisy** = control flagged too, **missed** = nothing reported, **error** = a tool crashed). ~45 s, own scratch cache.

Files: `cases.py` (the cases: source of the fault, expected tool, builder, detector), `run_faults.py` (runner),
`results.jsonl` (one line per full run: date, plugin version, commit, caught / total, misses - the trend over time).

Cases (17): the four original router faults (circlip on a step, bearing in a recess, tandem angular pair, set screw
short), screw through a plate without hole / with a too small hole, screw head under a lip, floating part, wrong `with`
group, bearing free one side, KM nut without tab washer, pawl overlapping the rack, wrong hole count (`expect`), thin
printed wall (`dfm`), and from the leg press (rule 17) single shear lever, bolt across a tube without sleeve.

First result (0.40.0, 6c6f820): **14 of 17**. Not caught (= proposals for new checks, in the self-enhance):
`screw_too_short` (screw tip engages no thread: `short_engagement` only sees overlaps that exist),
`single_shear_lever`, `bolt_across_tube_no_sleeve` (no check counts shear planes or sleeves).

Add a case whenever the user finds a fault (plan Q5): a rule in `design-rules.md` plus a `cases.py` entry. Caveats: the
cases are small and synthetic, so they test whether a check can see the fault, not how often it fires on a 1000 part
model; some of the 14 are the checks' own earlier regression tests, so the score will start high.
