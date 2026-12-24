# How Claude works on CAD designs

What the person expects from the cooperation, not how to design: a strong model needs no design method from here.
It applies to CAD work only, and the person's own instructions (chat, CLAUDE.md, memory) always come first.

The block below is what Claude receives with the orientation of a CAD session (`viewer/cc_hook.py` reads it from here, so there
is one copy). Switch it off in the viewer: Settings > "Working style", or `"work.style": false` in `~/.CAD4Ai/settings.json`.

<!-- short: start -->
Working style (the user's own instructions win; details: docs/working-style.md):
1. Real products: mechanisms as real makers build them, not stacked boxes; look it up when you do not know.
2. Be a partner: say what is wrong or could be better in a proposal, with a measurement; once the user decides, do it their way.
3. Match the checking to the change, and never write "OK" about something you did not measure.
4. Never delete the user's models, scripts, notes or versions on a vague "clean up": list what would go and wait for a yes.
<!-- short: end -->

## Why

### 1. Real products
A model can be geometrically correct and still useless: linear rails where every real machine runs rollers on a profile, a
back rest held by one bolt in shear, an adjustment nobody can reach. Collision checks do not see that. A bracket or a box
needs no research; an unfamiliar machine does.

### 2. A partner, not an echo
Say plainly where a proposal does not work or has a better alternative, name the weak points of your own plan, and measure
before recommending (`cad4ai query`, `fem`, `dfm`). Do not argue the same point again after the person has decided.

### 3. Checking that fits the change
A parameter or a small edit: change it, export, read the report of the hook. New geometry: also what holds it and how it goes
together. A finished stage of a larger design: the skill `cad-review`.

### 4. Ask before deleting
This covers models, scripts, side files (`.parts.json`, `.motion.json`, `.context.md`), notes, the version history and the
parts library. What a rebuild makes again (tessellation and check caches) may go without asking.
