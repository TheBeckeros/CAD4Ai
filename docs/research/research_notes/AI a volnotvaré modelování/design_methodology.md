# Design methodology for pleasing product forms (encodable for a code-CAD agent)

Research date: 2026-12-08. Scope: industrial-design (ID) form development and surfacing practice, plus how AI-CAD projects encode design knowledge, condensed into rules a CadQuery/OpenCascade agent can follow. Source quality: mostly vendor documentation, practitioner blogs (Novedge, 2026), forum posts, university course pages and arXiv preprints. Few peer-reviewed sources say anything about form aesthetics. Items under "Inferences" are synthesis or practitioner knowledge that could not be tied to a fetched source. Treat them as proposals to test, not as facts.

## 1. ID workflow from sketch to production surface, and how main volumes and proportions are decided

### Takeaway
Form is built in layers: structure/proportion (skeleton), then surfaces and transitions (character), then details/CMF. The skeleton decides whether a product "looks right". Professionals use a small set of master curves (spine, shoulder line, lower taper line) to drive a few large surfaces. Details and blends come last. The "primary/secondary/tertiary surface" wording is common studio jargon but did not appear in any source I fetched.

### Cited Findings
- MIT 2.744 frames form development as layers. The base layer is structure: "underlying anatomy and proportions", which is critical to making a form "look right". Surface is layered on that structure to define character and style, described as the transitions between faces. Details, color and graphics add character last. The exercise starts from a cube and moves through sketches, then clay surfaces, then surfaces that express six characters (young, old, happy, sad, angry, calm) — [MIT 2.744 Form exercise](https://web.mit.edu/2.744/www/resourceMaterials/ClassExercises/form.html)
- MIT 2.744 gives continuity levels semantic meanings. C0 (sharp) reads as precision, structure and "a sense of danger". C1 (tangent) reads as utility and practicality, with less refinement. C2 (curvature-continuous) reads as sophistication, fluidity and invitation. The page also says a consistent "corner vocabulary" carries brand identity across products — [MIT 2.744](https://web.mit.edu/2.744/www/resourceMaterials/ClassExercises/form.html)
- MIT OCW 15.783 (Product Design & Development) describes the ID process as concept form models, then design-development control drawings, then hard models that represent the final aesthetic and function — [MIT OCW 15.783 ID lecture, 2006](https://www.ocw.mit.edu/courses/15-783j-product-design-and-development-spring-2006/256d46f891aada368fdc5d2b12337420_cls6_id_lct2006_t.pdf)
- Proportion has two kinds. Inherent proportions are the product's own length, width and thickness. Comparative proportions are how sub-elements relate to the whole. Designers have long used mathematical measures for harmony, but every design involves trade-offs, so proportion rules are guidelines — [eCampusOntario, Sensory Aspects of Design 2.6 (search snippet; page returned 403)](https://ecampusontario.pressbooks.pub/sensoryaspectsofdesign/chapter/2-6-proportions-and-transitions/)
- Visual balance is about how elements relate to their visual weight. It can be symmetrical (weight spread around a central axis) or asymmetrical — [Georgia Tech ME capstone ID-Lite deck, Sp2024 (search snippet)](https://mecapstone.gatech.edu/files/2024/01/IDLite_UseContext_Sp24-e21f5c3685b8782a.pdf)
- In a 2024 study, form attributes (height, shape, curvature) combine into a perceptual whole, or "design language", explained with Gestalt Prägnanz — [UTS / Int. J. Industrial Ergonomics 2024](https://opus.lib.uts.edu.au/bitstream/10453/179101/2/Revealing%20the%20synergy%20between%20formal%20aesthetics%20and%20product%20semantics_Exploring%20the%20impact%20of%20visual%20form%20on%20product%20perception.pdf)
- Surfacing practice: keep the master-curve count small, typically a top spine, a key shoulder line and optionally a lower taper line. Define 2–3 primary longitudinal "spines" that follow the strongest reflection and ergonomic lines — [Novedge, Alias Patch Layout Mastery, 2026-03-23](https://novedge.com/blogs/design-news/alias-patch-layout-mastery-5-class-a-strategies-for-clean-highlights-stable-edits-and-engineering-ready-surfaces)
- Tool workflow: SubD (or T-Splines in Fusion) is used for early form exploration and NURBS for production. Practitioners advise staying in SubD while the form is still changing. In Fusion, the sculpted T-Spline body is turned into editable NURBS with "Finish Form" — [Novedge Rhino SubD→NURBS, 2026](https://novedge.com/blogs/design-news/rhino-3d-tip-best-practices-for-converting-subd-to-nurbs-in-rhino); [Autodesk AU PD20930 transcript](https://static.au-uw2-stg.autodesk.com/PD20930_transcript.pdf)
- Converting SubD gives heavy NURBS: each SubD face tends to become its own patch. Some practitioners rebuild the form as a fresh, lean NURBS model instead. Clean conversion needs mostly 4-sided faces, few extraordinary vertices and deliberate crease placement — [McNeel forum, SubD to NURBS workflow](https://discourse.mcneel.com/t/subd-to-nurbs-workflow/174665); [Novedge, 2026-02](https://novedge.com/blogs/design-news/rhino-3d-tip-subd-to-nurbs-best-practices-for-cad-cam-bim-handoffs)

### Inferences
- A workflow the agent can follow by script, mapped onto the ID layers:
  1. **Brief → character.** Pick 1–3 adjectives (for example calm/precise/friendly) and map them to a continuity and radius vocabulary using the MIT semantics above: sharp/C0 = technical, C1 = utilitarian, C2 = soft and premium.
  2. **Package.** List the internal components (battery, PCB, buttons, ports) as boxes with clearances, then the ergonomic envelope (grip, thumb reach). The form wraps the package. Don't start the outer form until the package is known.
  3. **Silhouettes first ("thumbnails" in code).** Write the side view, top view and front view as 2D splines/arcs, each with 3–5 control points. These are the "key lines". Generate 3–5 variants with parameters (for example crown height, taper ratio, belly position), render orthographic silhouettes, and pick one by critique before going to 3D. This is the code equivalent of thumbnail sketching.
  4. **Main volume.** Build one dominant body from the silhouettes. Use a loft through superellipse/rounded sections placed along a spine, or intersect the side-view extrusion with the top-view extrusion and then round it ("two-view intersection"). Only one primary volume. Secondary volumes (buttons, a screen bezel, a foot) must read as subordinate.
  5. **Secondary surfaces.** Cut, offset or trim features that follow the key lines: a parting line, a face plane, a thumb dish. Each one aligns with or is parallel to a key line. No arbitrary orientations.
  6. **Tertiary details.** Buttons, vents, logos, split lines and fillets, sized from a radius hierarchy (see section 3).
  7. **Check.** Render 6+ views plus a zebra-like or curvature analysis where possible, and run the critique checklist.
- "Primary/secondary/tertiary" can be defined operationally: primary = the 1 largest form that sets the silhouette; secondary = 2–5 large surfaces or features that change the silhouette or the main highlights; tertiary = everything that doesn't change the silhouette at arm's length.

### Gaps
- No primary source fetched that formally defines "primary/secondary/tertiary surfaces" or the full thumbnail → side view → key-line sequence (Eissen & Steur "Sketching"/"How to Sketch" were not accessible online).
- No numeric proportion rules (golden ratio and similar) backed by evidence. The sources treat proportion as judgement.

## 2. Surfacing best practice (patch layout, big surfaces first, continuity, blends, draft, highlights)

### Takeaway
Build a few big, fair, untrimmed "hero" surfaces first, from a small number of master curves. Derive the other surfaces from them with explicit continuity targets. Use G2 only where reflections must read as continuous and deliberate G1 or C0 where an edge is meant to be seen. Make concave fillets before convex rounds. Put boundaries where there are real creases, split lines or material changes. Check draft and offsets early.

### Cited Findings
- Alias: curvature continuity, not tangency, is needed for smooth highlights across surface boundaries. G3 is the usual goal for "perfect" highlights, checked with Iso-Angle or Light Tunnel diagnostic shading — [Autodesk Alias, Curvature continuity](https://help.autodesk.com/cloudhelp/2014/ENU/Alias/files/GUID-9DD73E22-A5EF-4952-BB84-2CEE2109993C.htm); [Autodesk Alias, Understanding Class A modeling](https://help.autodesk.com/cloudhelp/2024/ENU/Alias-Getting-Started/files/theory-builders/GUID-64611955-D2CC-44F2-98F0-D4F1FE931D8B.html)
- Alias documentation says there are no absolute rules for continuity or tolerance levels. Each company, especially each automaker, defines its own, usually proprietary — [Autodesk Alias, Understanding Class A modeling (search summary)](https://help.autodesk.com/cloudhelp/2019/ENU/Alias-Tutorials/files/GUID-64611955-D2CC-44F2-98F0-D4F1FE931D8B.htm)
- One published class-A spec quotes G0 gap ≤ 0.01 mm, G1 angle ≤ 6′ (0.1°), and coincident curvature at least every 100 mm of contour between neighbouring patches — [USPTO patent 11941325 (search snippet; not verified in full)](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11941325)
- Patch layout rules from [Novedge, 2026-03-23](https://novedge.com/blogs/design-news/alias-patch-layout-mastery-5-class-a-strategies-for-clean-highlights-stable-edits-and-engineering-ready-surfaces):
  - Prefer fewer, longer patches in the primary direction. Subdivide only for features, transitions or local control. Too many short patches give "accordion" surfaces.
  - Put patch boundaries on or near inflection and flow-transition zones.
  - Keep U/V directions consistent across neighbours, and keep rails fair before adding detailed sections.
  - Build a stable backbone surface first, then derive adjacent surfaces with explicit continuity targets.
  - Use patch borders, not trims, as the edges of key reading lines. Reserve trims for secondary boundaries and cutouts.
  - Place break lines only where a real crease, split line, shadow gap or material change justifies them.
  - Use G2 where reflections must read as continuous and controlled G1 where an intentional edge is wanted. Don't default to G2 everywhere, because over-smoothing removes design intent and makes edits fragile.
  - Keep star points (singularities) off hero/high-gloss zones. Prefer 4-way over 5+-way convergence and add buffer patches. Fix curvature spikes by rerouting, not by adding spans.
  - Patch-first the hero reflection surfaces and blend-first the secondary ergonomic transitions.
  - Highlight bands should run unbroken across the hero zones. Run a "late-change test" (change crown height, thickness or grip width) and confirm the highlights survive without a rebuild.
  - Put patch edges at parting transitions, shutoffs, bosses/snaps and seal lands. Keep key faces untrimmed for stable offsets. Run draft and offset checks early, before the form language is locked. Exported STEP should have no slivers or micro-faces.
- Fillets and blends:
  - Functional parts don't need G2 everywhere. G1 rolling-ball fillets are fine there. Use curvature (G2) blends wherever the eye reads reflections — [Rhino guide, Surface fillets](https://www.rhino3d.com/docs/guides/modeling/fillets/surface-fillets-new/); [Novedge Rhino tip](https://novedge.com/blogs/design-news/rhino-3d-tip-smooth-artifact-free-edge-transitions-in-rhino)
  - A fillet radius larger than the local radius of curvature of a surface self-intersects or fails — [Rhino guide](https://www.rhino3d.com/docs/guides/modeling/fillets/surface-fillets-new/)
  - Practitioners note a near-G2 or G1 blend with better highlight flow can look better than a strict G2. For G2 blends, the adjacent surfaces should themselves have curvature (not be flat), or the highlights "overhang" — [McNeel forum, class-A thread](https://discourse.mcneel.com/t/why-are-class-a-surfaces-such-a-big-deal-for-cars-but-not-industrial-design-architecture/101589?page=10)
  - Create concave fillets before convex fillets (rounds), because the reverse order often fails — [Autodesk Fusion blog, Fillet best practices (search snippet; page 403)](https://www.autodesk.com/products/fusion-360/blog/?p=56896)
  - Use setback control at vertices where more than 2 edges meet, to keep G2 highlight flow at corners — [Novedge Rhino tip (search summary)](https://novedge.com/blogs/design-news/rhino-3d-tip-smooth-artifact-free-edge-transitions-in-rhino)
  - Onshape recommends Face Blend for ID, consumer products and freeform transitions, and ordinary fillets where geometry is mechanical and a constant or variable radius gives the intended result — [Onshape tech tip](https://www.onshape.com/en/resource-center/tech-tips/fillet-face-blend-surface-design-tools)
- Squircle / continuous corners: a rounded rectangle has a curvature jump (0 → 1/r) where the flat meets the arc. A superellipse changes curvature gradually. Apple hardware is reported to use curvature continuity instead of tangent radii (designer Marc Stanton, quoted in 99% Invisible). Exponent figures (n≈4–5) are unofficial approximations — [99% Invisible](https://99percentinvisible.org/article/circling-square-designing-squircles-instead-rounded-rectangles/); [John D. Cook, 2018-02-13](https://www.johndcook.com/blog/2018/02/13/squircle-curvature/); [grida superellipse](https://grida.co/docs/math/superellipse)
- Injection-moulding rules:
  - Draft ≥1° is a target; 0.5°/side if not possible; even 0.25° beats none — [Wikipedia, Design of plastic components](https://www.Wikipedia.org/wiki/Design_of_plastic_components). Fictiv recommends 2–3° for typical parts — [Fictiv](https://www.fictiv.com/specifications/injection-molding). The right amount depends on depth and function — [Stratasys 2017 guide](https://stratasys.com/siteassets/sdm/resources/design-guidelines/injection-molding/injection_molding_design_guidelines_2017.pdf)
  - Uniform walls are the main rule, typically 2–4 mm, with gradual transitions — [GrabCAD tutorial](https://grabcad.com/tutorials/helpful-injection-molding-design-guidelines)
  - Corners: inside radius 0.5×t and outside radius 1.5×t, per [Stratasys 2017](https://stratasys.com/siteassets/sdm/resources/design-guidelines/injection-molding/injection_molding_design_guidelines_2017.pdf). This conflicts with the ≥1×t minimum inside radius in [GrabCAD](https://grabcad.com/tutorials/helpful-injection-molding-design-guidelines). Both keep the outer radius equal to the inner radius plus t, so the wall stays uniform through the corner.
  - Rib-base fillets 0.25–0.4×t, boss-base 0.25–0.5×t — [Wikipedia](https://www.Wikipedia.org/wiki/Design_of_plastic_components). Ribs 40–60% of the wall — [Protolabs](https://www.protolabs.com/resources/design-tips/injection-molding-basics/)

### Inferences (translation to CadQuery/OCC)
- **OCC limits that matter.** The `fillet()` in CadQuery/OCC is a rolling-ball fillet, so at best G1 (tangent) and constant or linear-variable radius. True G2 blends are not available as a one-liner. Code-level ways to get G2-looking softness:
  1. Make the *section profiles* curvature-continuous (superellipse or spline instead of line+arc) and loft/sweep them, so the softness is in the main surface rather than in a fillet.
  2. Replace a fillet with a lofted transition between offset curves. Build the blend surface yourself, for example with `cq.Surface`/`makeSplineApprox` or a loft between edge-offset wires, then sew.
  3. Use larger radii, which keep curvature changes gentle and hide the G1 highlight jump, on hero surfaces, and small radii only on tertiary details.
- **"Big surfaces first" in code** means building the main body as one loft/sweep or one B-spline face set. Don't union many boxes and then fillet the seams, which is what produces the "box with chamfers" look.
- **Fillet order for robustness.** Concave fillets first, then large convex rounds, then small convex rounds. Fillet before shell. Add holes and cutouts after the main rounds, unless their edges themselves need rounding.
- **Continuity semantics as an explicit decision.** For every edge, decide whether it is a deliberate crease (C0, maybe with a small 0.3–0.5 mm "break" radius so it catches light), a utilitarian round (G1 fillet) or a soft transition (built into the profile). Record the decision in a comment table.
- **Draft for moulded consumer parts.** Apply draft relative to a declared pull direction and parting line. Place the parting line on a key line, such as the widest silhouette or a shoulder, so it reads as a design feature and not an accident.

### Gaps
- No authoritative numeric "radius hierarchy" ratio was found. Sources call it a judgement call.
- Exact class-A numbers are proprietary per OEM. The 0.01 mm / 0.1° figures come from one patent snippet only.

## 3. Design-language rules as checklists (proportion, dominance, stance, radii, line continuity, negative space, ergonomics, CMF)

### Takeaway
There is little hard evidence for numeric aesthetic rules. What is documented: layered structure → surface → detail, consistent corner vocabulary, deliberate continuity semantics, Gestalt coherence (Prägnanz), Rams' "as little design as possible", and evidence-based ergonomic numbers (power-grip diameter about 30–40 mm). These can be combined into a self-critique checklist.

### Cited Findings
- Dieter Rams' ten principles: innovative, useful, aesthetic, understandable, unobtrusive, honest, long-lasting, thorough down to the last detail, environmentally friendly, "as little design as possible" — [Vitsœ, Good design](https://www.vitsoe.com/us/about/good-design)
- A consistent corner vocabulary carries identity across a product family — [MIT 2.744](https://web.mit.edu/2.744/www/resourceMaterials/ClassExercises/form.html)
- Gestalt / Prägnanz: form attributes combine into one perceived "design language" — [UTS 2024](https://opus.lib.uts.edu.au/bitstream/10453/179101/2/Revealing%20the%20synergy%20between%20formal%20aesthetics%20and%20product%20semantics_Exploring%20the%20impact%20of%20visual%20form%20on%20product%20perception.pdf)
- Grip ergonomics (all via the search summary of CDC/NIOSH and ergonomics excerpts; primary PDFs not opened):
  - Power-grip handle diameters of 25–40 mm cover most of the optima in published studies.
  - 30 and 40 mm cylinders gave higher grip strength than 50 mm.
  - Force peaked around 25–38 mm and declined towards 76 mm.
  - In a comfort study, 35 mm was rated most comfortable, then 40 mm.
  - Two-handle tools reach maximum strength at a 50–60 mm span.
  - An ergonomic-handle patent specifies 30–45 mm, cylindrical or oval.
  - Sources: [CDC/NIOSH stacks 249579](https://stacks.cdc.gov/view/cdc/249579/cdc_249579_DS1.pdf); [Edgren et al. 2004](https://ergo.wisc.edu/wp-content/uploads/sites/901/2020/04/Edgren-et-al-2004.pdf); [US patent 5829099](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/5829099)

### Inferences (proposed checklist for the agent; practitioner knowledge, needs validation by the user/designers)
- **One dominant form.** Exactly one primary volume sets the silhouette. Count the distinct "visual masses" at a thumbnail-size render: more than 3 means simplify.
- **Silhouette test.** The side view and top view, rendered as black silhouettes, should be recognisable and should not be a plain rectangle. Have at least one deliberate curve (crown, taper or waist) in each principal view, unless "monolithic/minimal" is the declared character.
- **Stance / visual weight.** Put the visual mass low, or deliberately lift it on a recessed foot or shadow gap to make it "float". A shadow line or undercut at the base makes the object look lighter. Taper towards the top or front for direction.
- **Line continuity.** Each feature line (split line, button row, screen edge) should either continue another line, run parallel to one, or end on one. No orphan lines. Lines should flow from end to end of the product, not stop mid-face.
- **Radius hierarchy.** Use 3 tiers at most, for example primary R ≈ 8–15% of the smallest overall dimension, secondary about 1/3 of primary, tertiary/edge breaks 0.3–1 mm. Reuse the same values, and don't use more than about 4 distinct radii on a small product. Bigger radii read softer and cheaper to grip; small radii read precise. (These ratios are a heuristic proposed here, not a sourced rule.)
- **Negative space.** Gaps, split lines and recesses are design elements: keep uniform widths (for example 0.3–0.8 mm split gaps), align recesses to key lines, and leave unbroken fields around the hero surface.
- **Details.** Few, aligned and grouped. Buttons sit on a common line or arc. Ports are grouped on one face. Vents are a pattern aligned to the form flow. Reuse the corner vocabulary.
- **CMF split.** Put material and colour changes on geometric boundaries (split lines, steps, creases), never in the middle of a smooth surface. Two to three CMF zones at most. The darker or softer-touch material goes where the hand grips or where the product touches the ground.
- **Handheld ergonomics.** Grip cross-section about 30–40 mm equivalent diameter, oval rather than round for orientation feel. Avoid sharp edges in the palm contact area (the edge radius in grip zones should be generous). Thumb controls should be within natural thumb sweep. Check against an ergonomic envelope solid.
- **Manufacturability.** Uniform wall, draft on all faces parallel to pull, parting line on a key line, outside radius = inside radius + t.

### Gaps
- Anthropometric hand data (hand length/breadth percentiles, thumb reach) were not retrieved. Use a handbook such as ANSI/HFES 100, Pheasant's "Bodyspace" or DINED as the source.
- No sourced numeric radius ratios, stance rules or negative-space rules. These are studio practice and come from tacit knowledge.

## 4. How code-first / parametric CAD users model organic products

### Takeaway
Few published examples of ergonomic consumer shells exist in CadQuery/build123d. The documented recipes are multi-section lofts (build123d "Multi-Sketch Loft"), rounded-rectangle or "squircle" sections lofted for organic results, spline surfaces via `makeSplineApprox`, and SubD/T-Spline → NURBS in GUI tools. In code, organic form is mostly made by lofting smooth sections along a spine, not by filleting boxes.

### Cited Findings
- The build123d docs include a Multi-Sketch Loft example, and build123d and CadQuery share the OCP wrapper, so geometry can be exchanged between them — [build123d examples](https://build123d.readthedocs.io/en/latest/examples_1.html); [build123d tips](https://build123d.readthedocs.io/en/stable/tips.html)
- A 2026 Fab Academy student lofted between `RectangleRounded` ("squircle-like") cross-sections in build123d (code written with Cursor) and reports a smooth organic result — [Fab Academy 2026, Barcelona](https://fabacademy.org/2026/labs/barcelona/students/leo-cabibihan/prompts/cursor_build123_script_in_leo_cabibihan/)
- CadQuery forum: lofting a closed sequence of sections gave a shell instead of a solid. The fix was repeating the first section at the end with the newer `cadquery.func` loft. Non-planar lofts and sweeps are possible — [CadQuery group, Loft closed curve](https://groups.google.com/g/cadquery/c/3_mgQPGLmrs)
- In an arXiv paper, CadQuery reference surfaces for organic shapes were built with `cq.Face.makeSplineApprox` (Gaussian, saddle, wave and ripple B-spline types) — [Chen et al., arXiv 2603.06894, 2026-03](https://arxiv.org/html/2603.06894v1)
- Fusion: T-Spline sculpting followed by "Finish Form" gives editable NURBS in the timeline. Rhino uses SubD for exploration and NURBS for delivery — [Autodesk AU PD20930](https://static.au-uw2-stg.autodesk.com/PD20930_transcript.pdf); [Novedge 2026](https://novedge.com/blogs/design-news/rhino-3d-tip-best-practices-for-converting-subd-to-nurbs-in-rhino)
- nPower Power Surfacing links SubD sculpting with NURBS inside SolidWorks — [Digital Engineering 24/7](https://www.digitalengineering247.com/article/editors-pick-freeform-surfacing-for-solidworks/uncategorized)

### Inferences (recipe library for CAD4Ai skills, to prototype and test)
1. **Spine + sections loft (the workhorse).**
   - Define a spine (a 3D spline or line) from the side-view key line.
   - At 4–8 stations, place cross-sections whose size and shape are functions of the station (width(s), height(s), squareness exponent n(s)).
   - Loft with `ruled=False` and the same number of points/edges per section, so the surface flows without twist. Avoid adjacent sections that differ abruptly.
   - Use superellipse sections |x/a|^n + |y/b|^n = 1, sampled to a spline, with n = 2 (ellipse, soft) up to 4–5 (squircle, technical). This gives curvature-continuous "corners" without fillets.
2. **Two-view (or three-view) intersection.** Extrude the side-view profile in Y, extrude the top-view profile in Z, intersect, then add large rounds. Fast silhouette control, but it needs fillets afterwards, so the highlight quality is lower.
3. **Revolve + deform.** For bottles and handles: revolve a spline profile, then scale or cut with lofted or offset surfaces.
4. **Hero surface + trim.** Make one large B-spline face (`makeSplineApprox` on a grid of points from a height function, for example a gentle crown z = h·(1−(x/a)²)·(1−(y/b)²)), thicken or extrude to a body and intersect with the plan-view outline. Keyboard tops, mouse shells and remote controls.
5. **Offset-and-shell.** Finish the outer solid (with all big rounds) → `shell(-t)` → inner features. If shell fails on complex lofts, build the inner body as a scaled or offset loft of smaller sections and subtract it.
6. **Split-line and CMF from key lines.** Cut the finished body with a surface lofted through the key line to get the top/bottom shells. Add a uniform gap by offsetting.
7. **SubD-like cage in code.** OCC has no native SubD, so this is not recommended in CadQuery. Option: compute Catmull–Clark in numpy and fit B-spline faces, which is complex. Prefer lofts and spline surfaces.
8. **Verification for organic forms.** Render many views (6–21), silhouettes per axis, and a curvature/zebra proxy (for example a striped environment-map render, or curvature sampling on faces via `BRepLProp`). Keep checking `isValid()` and the face count, since many tiny faces = poor patch layout.

### Gaps
- No public CadQuery/build123d repository of ergonomic consumer-product shells (mouse, shaver, remote) was found in this pass. Onshape FeatureScript product-design examples were not reached.

## 5. How AI-CAD tools and prompts encode design knowledge, and evidence that it helps

### Takeaway
The best evidence is that **concrete code exemplars and a designer-inspired procedure** change LLM output much more than text guidance. In one study, adding a CadQuery reference-surface program plus a procedure raised B-spline face usage from 2% to 77%, while text guidance alone reached only 18%. Visual-judge loops (a separate VLM judge reviewing multi-view renders) help mainly on complex parts. No published system scores *aesthetic* quality in an inference-time CadQuery loop.

### Cited Findings
- Chen et al., "Learning From Design Procedure To Generate CAD Programs for Data Augmentation" (arXiv 2603.06894, March 2026; o3 with high reasoning effort, CadQuery):
  - The prompt has four parts: a prefix system prompt, a design description, a design context (the procedure, informed by a formative study with industrial designers) and a postfix.
  - The procedure: build the part to conform to the curvature of a supplied reference-surface program, then delete the reference surface.
  - Ablation: full method 77% B-spline faces / 89% B-spline curves. Text guidance only: 18% / 27%. No reference surface or design context: 2% / 6%.
  - The full method needed more than 5 regeneration iterations more often (21% vs 12%).
  - [arXiv 2603.06894 HTML](https://arxiv.org/html/2603.06894v1); [abstract](https://arxiv.org/abs/2603.06894)
- The same paper names limited geometric complexity as a key challenge in LLM CAD program generation and notes that open datasets lack spline-based edges and faces — [arXiv 2603.06894](https://arxiv.org/abs/2603.06894)
- CADSmith (arXiv 2603.26512, 2026-03-27):
  - Pipeline: Planner → Coder (RAG over 155 CadQuery Workplane doc entries + 25 error-solution patterns) → Executor (kernel metrics) → Error Refiner → Validator.
  - The validator is a separate VLM judge (Claude Opus, while the generator is Sonnet, to reduce self-confirmation) looking at a 3-view render plus kernel metrics. If an issue persists, it is told to recommend a different construction approach.
  - Results: mean Chamfer Distance 28.37 zero-shot → 18.19 without vision → 0.74 with vision. On complex parts, removing vision raised mean CD from 1.42 to 49.68.
  - Limitation: 3 fixed views missed small gaps.
  - [arXiv 2603.26512](https://arxiv.org/html/2603.26512v1)
- CADDesigner (arXiv 2508.01031): ReAct-style agent with a "Visual Feedback Tool" that returns a pass/fail visual report, on top of CadQuery — [arXiv 2508.01031](https://arxiv.org/html/2508.01031v2)
- Wang et al. (arXiv 2501.19054): text-to-CAD training that rewards sequences rendering into "visually preferred" objects, scored by a vision model. A training-time preference signal — [arXiv 2501.19054](https://arxiv.org/pdf/2501.19054v2)
- Agentic CAD with blueprints (arXiv 2605.17448): CadQuery agent using a 21-view renderer plus FEA feedback, compared with the 4–6 views common in prior work — [arXiv 2605.17448](https://arxiv.org/html/2605.17448v2)
- Multi-agent "From Idea to CAD" suggests adding a coordinate system and dimensions to every rendering for the VLM — [arXiv 2503.04417](https://arxiv.org/pdf/2503.04417)

### Inferences
- For CAD4Ai, the evidence favours:
  1. A **library of exemplar code recipes** (loft-along-spine, superellipse sections, hero spline surface, split-line cut) that the agent copies and adapts, rather than prose aesthetics rules alone.
  2. An explicit **procedure** (brief → package → silhouettes → main volume → secondary → tertiary → critique).
  3. A **separate critique pass** on multi-view and silhouette renders against a checklist, with the instruction to switch construction method when the critique keeps failing. For example, if the result reads as "box with fillets", rebuild the main volume as a loft.
- A "designer persona" alone is unlikely to help much. The text-only guidance variant in Chen et al. was weak.
- Measurable proxies the agent can compute for "not a box": the share of B-spline vs planar faces on the main body, the number of distinct radii, the silhouette curvature in each principal view, and the face count (accordion check).

### Gaps
- No published evidence on moodboards or style-reference images for code-CAD agents. No study measures human-rated attractiveness of LLM-generated CadQuery products.
- Commercial tools' prompts (Zoo Text-to-CAD, Adam/CADAM, etc.) are not public. Not researched.

## 6. Learning references to summarise into a skill

### Takeaway
Freely accessible, citable material: the MIT 2.744 form layers, Alias class-A docs and tutorials (including G2/G3 surface fillet tutorials), Rhino surface-fillet guides, Novedge Alias/Rhino tips (2026), injection-moulding DFM guides (Protolabs, Stratasys, Fictiv), and Rams' principles. The classic books (Eissen & Steur "Sketching" and "How to Sketch", Lefteri / Thompson "Manufacturing Processes for Design Professionals", "Industrial Design Materials and Manufacturing Guide" by Hudson/Lefteri) were not accessed in this pass.

### Cited Findings
- Alias tutorial: "W2.7 Wheel: Surface Fillet for G2 and G3 Radius Blends" — [Autodesk Alias tutorials 2022](https://help.autodesk.com/cloudhelp/2022/ENU/Alias-Tutorials/files/GUID-A691194A-BEAB-44C7-BB19-8D3FCC21F0FC.htm)
- Alias Surface Fillet / Round / Symmetric Fillet reference — [Alias 2024 Surface Fillet](https://help.autodesk.com/cloudhelp/2024/ENU/Alias-Tool-Palette-Reference/files/Surfaces-palette/GUID-05F7F4E3-8BCB-4423-A90D-0D4E8AA2FD9B.html); [Alias Round](https://help.autodesk.com/cloudhelp/2023/ENU/Alias-Tool-Palette-Reference/files/Surfaces-palette/GUID-C40A91F2-2028-4A3C-A329-4E5B6ABC0796.html)
- Rhino surfacing guide on fillets — [rhino3d.com](https://www.rhino3d.com/docs/guides/modeling/fillets/surface-fillets-new/)
- MIT 2.744 form exercise (layers, continuity semantics, character exercise) — [MIT](https://web.mit.edu/2.744/www/resourceMaterials/ClassExercises/form.html)
- Injection moulding basics — [Protolabs](https://www.protolabs.com/resources/design-tips/injection-molding-basics/); [Fictiv IM guide ebook](https://www.fictiv.com/wp-content/uploads/2021/07/IM-Design-Guide-ebook.pdf); [Stratasys 2017](https://stratasys.com/siteassets/sdm/resources/design-guidelines/injection-molding/injection_molding_design_guidelines_2017.pdf)
- Rams' 10 principles — [Vitsœ](https://www.vitsoe.com/us/about/good-design)

### Inferences
- A skill could include:
  - **(a)** a procedure file, based on section 1 above;
  - **(b)** a recipes file with tested CadQuery snippets for the section 4 recipes;
  - **(c)** a critique checklist, from section 3, which the agent applies to silhouette and multi-view renders;
  - **(d)** a DFM table for moulded shells (draft, wall, radii, ribs/bosses);
  - **(e)** an ergonomics table (grip 30–40 mm and so on, extended from a proper anthropometric source);
  - **(f)** a mapping from character adjectives to continuity and radius vocabulary (MIT semantics).

### Gaps
- Book contents (Eissen & Steur; Hudson; Lefteri; Bodyspace) not verified. Core77 and Design Sojourn articles not reached within the tool budget.
