# Engineering workflow for mechanical design

Use this for new mechanical designs and design changes in any AI client. Resolve paths from
the installed CAD4Ai root. Run `python -B "<root>/viewer/cad4ai.py" <command>` from the model project.
For viewing, explaining or converting an existing design, check only the requested operation.

## Before geometry

1. Read docs/CAPABILITIES.md, docs/design-rules.md, docs/senior/README.md, skills/cad-tools/SKILL.md
   and relevant specialist skills. Check existing context, notes and constraints. Run `can <terms>`
   for each feature family before writing geometry. Look up uncovered questions in primary sources.
2. Record duty, interfaces, scenarios, units, sources, assumptions and acceptance criteria in
   `<model>.context.md`. A 1:1 reproduction needs a specific reference and dimensions. Identify
   which dimensions are inferred. For a new design, compare the architecture with real examples.
3. Size critical sections and joints with calculations before selecting dimensions. Record inputs,
   equations, limits and margins. Consider applicable loads, motion extremes, inertia, fatigue,
   balance, bearing life, lubrication and thermal growth. Include mating parts, assembly order
   and packaging. For example, size each shaft end from its actual hub, retention and tool access.
   Check the duty cycle and reactions before increasing bearing size. Recalculate with CAD masses,
   centres of gravity and actual geometry after export. Explain any unresolved operating assumptions.

## During modelling

4. Run `std find <terms>` and `std info <code>`. Use `cadtools.parts` and matching cutters.
   Apply design rule 21 before custom work. Record exceptions with a specific `custom_reason`
   in `<model>.parts.json`. Check the allowed size series even when the catalogue accepts a code.
5. Call `cadtools.strojtab.light` or the matching catalogue tool for applicable grooves, runouts,
   shoulders, radii, chamfers, fits and tolerances. Use cosmetic threads on smooth cylinders
   via `threads.mark_axis` or `screws.mark_thread` by default. Never simulate turns with separate rings.
   Record each critical decision in the context. Reading a table description alone proves no lookup.

| Feature | Source, function and input | Returned value and units | Applied value | Reason or open issue |
|---|---|---|---|---|
| Example only, bearing shoulder | st.bearing("6306").fillet_max | 1 mm | R0.8 mm | Check actual supplier and fatigue |

Use a traceable alternative when coverage is missing. Explain conflicts between standards.
Keep assumptions separate from measured results.

## Before handoff

6. Verify that checks actually ran. Without hooks run `lint <script.py>` after edits,
   `after <model.cad4ai>` after export and `doctor` on failure. Review every warning.
   Use cad-motion for motion, measure the full range, clearances and extremes, and report sampling.
   Use cad-solidcraft for SolidCraft and test the transferred joints there. Run cad-review and
   follow cad-self-enhance. When independent review is unavailable disclose the missing review.
7. Link the context and report catalogue selections, table lookups, calculations, checks and
   remaining risks. When a tool is unavailable, state which evidence is missing. Never infer
   production readiness from a successful export, collision test or animation. For series release,
   identify outstanding tolerances, material and process controls, test results and approval criteria.
