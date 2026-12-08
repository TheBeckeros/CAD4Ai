# Programmable / scriptable CAD environments for AI-driven freeform (design-quality) modelling

Scope: CadQuery, build123d, raw OCP/OCCT, FreeCAD, Onshape, Autodesk Fusion, SolidWorks/Creo/NX, Plasticity, Shapr3D (Rhino and Blender are out of scope, covered elsewhere). Research date: 2026-12-08. Every finding in "Cited Findings" has a source. Items under "Inferences" marked **[prior knowledge, not re-verified]** come from the researcher's background knowledge of the APIs. They are very likely correct but were not confirmed against a fetched page in this session; the report writer should treat them as such.

## 1. CadQuery, build123d and raw OCP/OpenCascade: freeform tools, robustness, add-on libraries

### Takeaway
The OCCT stack already exposes a usable freeform toolkit: interpolating/approximating splines, N-sided filling surfaces with G0/G1/G2 constraints, ruled surfaces, lofts, sweeps, thickening, Gordon surfaces (build123d, via the `ocp_gordon` add-on) and Bezier/point-grid surfaces. The weak spots are the operations that come after the surface is built: fillets on freeform or B-spline geometry, and booleans and validity on complex surface layouts. OCCT's tracker records many radius-dependent and topology-dependent fillet failures that are still open. build123d has pulled ahead of CadQuery on surface-specific helpers: Gordon surfaces, surface patches and a surface-modelling tutorial.

### Cited Findings
**CadQuery (OCP-based)**
- `Edge.makeSpline(listOfVector, tangents=None, periodic=False, parameters=None, scale=True, tol=1e-6)` builds an interpolating spline with optional end tangents and parameters. `Edge.makeSplineApprox(listOfVector, tol=0.001, smoothing=None, minDeg=1, maxDeg=6)` builds an approximating spline, where `smoothing` takes three variational weights. `Edge.makeBezier(points)` builds a Bezier curve. — [CadQuery class reference (latest)](https://cadquery.readthedocs.io/en/latest/classreference.html)
- `Face.makeNSidedSurface(edges, constraints, continuity=GeomAbs_C0, degree=3, nbPtsOnCur=15, nbIter=2, anisotropy=False, tol2d=1e-5, tol3d=1e-4, tolAng=0.01, tolCurv=0.1, maxDeg=8, maxSegments=9)` fills a closed edge boundary and accepts edges, wires or points as extra constraints. This is the CadQuery wrapper of OCCT's N-sided filling (BRepFill_Filling / BRepOffsetAPI_MakeFilling). — [CadQuery class reference](https://cadquery.readthedocs.io/en/latest/classreference.html)
- `Face.makeSplineApprox(points, tol=0.01, smoothing=None, minDeg=1, maxDeg=3)` approximates a surface through a 2D grid of points. The docs text gives a different default maxDeg (6) from the signature (3). `Face.makeRuledSurface(edgeOrWire1, edgeOrWire2)` builds a ruled surface. `Face.thicken(thickness)` returns a Solid. `Face.extend(...)`, `Face.trim(...)` and `Face.isoline(...)` are also available. — [CadQuery class reference](https://cadquery.readthedocs.io/en/latest/classreference.html)
- Validity and repair helpers: `Shape.isValid()` runs BRepCheck_Analyzer, `Shape.fix()` attempts repair, `Shape.clean()` is an "experimental clean using ShapeUpgrade", and `Shell.makeShell(listOfFaces)` builds a shell. — [CadQuery class reference](https://cadquery.readthedocs.io/en/latest/classreference.html)
- CadQuery's newer free-function API provides `spline`, `bezier`, `fill`, `cap`, `loft` (including `cap=True`), `sweep`, `solid` (from faces), `offset2D`, `fillet` and `split`. The docs say "Currently this documentation is incomplete", call history tracking "experimental", and describe booleans as slow and best kept out of loops. — [CadQuery free function API docs](https://cadquery.readthedocs.io/en/latest/free-func.html)

**build123d (OCP-based, Apache-2.0)**
- v0.10.0 added `Face.make_gordon_surface`, which comes with a new pure-Python dependency, `ocp_gordon`, and `Face.make_surface_patch`, a parametric surface bounded by edges or wires. — [build123d v0.10.0 release](https://newreleases.io/project/github/gumyr/build123d/release/v0.10.0); [build123d roadmap](https://github.com/gumyr/build123d/wiki/Roadmap); [Gordon surface issue #831](https://github.com/gumyr/build123d/issues/831)
- The official Spitfire-wing tutorial builds a wing as a Gordon surface from profiles and guides. It notes that Gordon surfaces work best when each profile intersects each guide exactly once. — [build123d Spitfire Wing Gordon tutorial (v0.10.0)](https://build123d.readthedocs.io/en/v0.10.0/tutorial_spitfire_wing_gordon.html)
- The build123d docs include a dedicated Surface Modeling tutorial. Its Face constructors are `make_surface()`, `make_bezier_surface()` and `make_surface_from_array_of_points()`, and the examples use `thicken(face, t)` to turn surfaces into solids. — [build123d Surface Modeling (v0.10.0)](https://build123d.readthedocs.io/en/v0.10.0/tutorial_surface_modeling.html); [Heart Token surface tutorial](https://build123d.readthedocs.io/en/latest/tutorial_surface_heart_token.html); [build123d examples v0.10.0](https://build123d.readthedocs.io/en/v0.10.0/examples_1.html)
- Current stable docs are 0.13.0 and latest is 0.13.1.dev. Operations include `loft()` (3D shape from sections) and `sweep()` (sections along a path). — [build123d examples 0.13.0](https://build123d.readthedocs.io/en/stable/examples_1.html); [build123d operations (latest)](https://build123d.readthedocs.io/en/latest/operations.html)
- An MCP server wrapping build123d exists (`build123d-mcp` on PyPI, 0.3.x series). It reports that on the public CADGenBench leaderboard (June 2026) it raised the same model's score from 0.360 to 0.457 and CAD validity from 88% to 100%. A second one, `@casys/mcp-build123d` on JSR, runs arbitrary Python on the host. — [build123d-mcp on PyPI](https://pypi.org/project/build123d-mcp/0.3.72/); [casys mcp-build123d](https://jsr.io/@casys/mcp-build123d@0.5.0)

**OCCT robustness on freeform**
- OCCT tracker examples:
  - #30208: a fillet fails when the edge is much shorter than the radius. Open, unscheduled.
  - #31209: radius 0.5 fails where 0.2 works.
  - #31764: fails for every radius tested from 0.1 to 20.
  - #31229: geometrically equivalent shapes built differently give different fillet results, one with a B-spline weights error (OCC 7.4).
  - #30836: degenerate fillet attributed to the control-point distribution on a surface of revolution made from a Bezier curve.
  - #23651: crash filleting between a NURBS surface and a surface of revolution, fixed in 6.6.0.
  - A forum user on OCCT 7.6.0 reported that every fillet variant failed on a model AutoCAD handled.

  — [OCCT #30208](https://tracker.dev.opencascade.org/view.php?id=30208); [#31209](https://tracker.dev.opencascade.org/view.php?id=31209); [#31764](https://dev.opencascade.org/doc/mantis-archive/31764/index.html); [#31229](https://dev.opencascade.org/doc/mantis-archive/31229/index.html); [#30836](https://dev.opencascade.org/doc/mantis-archive/30836/index.html); [#23651](https://dev.opencascade.org/doc/mantis-archive/23651/index.html); [OCCT forum "fillet failed"](https://dev.opencascade.org/content/brepfilletapimakefillet-fillet-failed)
- A third-party blog comparing fillet failures across kernels (SolidWorks/Parasolid, Inventor/ShapeManager, FreeCAD/OCCT) covers why blends fail in each kernel. It is a lower-authority source. — [cadshift.com fillet kernel comparison](https://cadshift.com/blog/fillet-kernel-comparison-solidworks-inventor-freecad/)

### Inferences
- **[prior knowledge, not re-verified]** CadQuery Workplane API, beyond what the fetched pages showed:
  - `Workplane.interpPlate(surf_edges, pts, thickness, combine, clean, degree, nbPtsOnCur, nbIter, anisotropy, tol2d, tol3d, tolAng, tolCurv, maxDeg, maxSegments)` wraps BRepOffsetAPI_MakeFilling/GeomPlate.
  - `Workplane.loft(ruled=False, combine=True, clean=True)`.
  - `Workplane.sweep(path, multisection=False, makeSolid=True, isFrenet=False, clean=True, transition='right'|'round'|'transformed', normal=None, auxSpine=None)`, where auxSpine drives profile orientation via BRepOffsetAPI_MakePipeShell's auxiliary-spine mode.
  - `Workplane.parametricCurve`, `Workplane.parametricSurface` and `Workplane.splineApprox`.
  - Variable-radius fillets are not exposed in CadQuery's high-level API. They are available only via raw OCP (`BRepFilletAPI_MakeFillet.Add(r1, r2, edge)` or a law function).
- **[prior knowledge, not re-verified]** Raw OCP/OCCT classes an agent can call directly from Python:
  - `BRepOffsetAPI_ThruSections(isSolid, ruled, pres3d)`, with `SetSmoothing`, `SetContinuity` and `SetParType` for loft control.
  - `BRepOffsetAPI_MakePipeShell`: `SetMode` with an auxiliary spine, a binormal or Frenet; `Add(profile, WithContact, WithCorrection)`; `SetTransitionMode`.
  - `BRepOffsetAPI_MakeFilling` / `BRepFill_Filling`: N-sided patches with per-edge `GeomAbs_C0`/`G1`/`G2` constraints.
  - `GeomFill_BSplineCurves` / `GeomFill_BezierCurves`: Coons, stretch and curved boundary-filled surfaces.
  - `GeomAPI_PointsToBSplineSurface`: point-grid fitting with smoothing.
  - `Geom_BSplineSurface`: direct control-net construction.
  - `BRepBuilderAPI_Sewing`; `BRepOffsetAPI_MakeThickSolid` / `BRepOffsetAPI_MakeOffsetShape` (thicken/offset, which can fail on high-curvature freeform).
  - `BRepFilletAPI_MakeFillet` with the `ChFi3d_Rational`/`QuasiAngular`/`Polynomial` shape options.
  - `ShapeFix_Shape` / `ShapeUpgrade_UnifySameDomain` for cleanup.
  - OCCT has no dedicated "G2 curvature-continuous fillet" or "face blend with G2" operator comparable to Parasolid's curvature-continuous blends. Filling with G2 constraints is the closest substitute.
- For an agent, the robust pattern on OCCT is surface-first: build the main surfaces as B-spline faces (Gordon, filling, loft with controlled sections), sew them, make a solid, then thicken or shell, and keep fillets on freeform edges to a minimum. Where possible, put "fillets" into the surface definition (rounded section profiles in the loft) rather than calling fillet afterwards. This sidesteps the failure class documented in the OCCT tracker.
- The `ocp_gordon` package is pure Python on top of OCP. It can be used from CadQuery as well as build123d, because both use OCP shapes. This is inferred from "pure python dependency" plus the shared OCP base.

### Gaps
- Could not fetch the build123d 0.13 Face API reference (404 on the direct_api_reference URL), so `make_surface_patch` continuity options (G1/G2 to adjacent faces?) are unconfirmed.
- The `cq_warehouse` / `bd_warehouse` freeform helpers were not checked. My understanding is that they focus on fasteners, threads, gears, pipes and flanges rather than surfacing, but this is unverified. The status of "cadquery-plugins" is also unverified.
- No benchmark found that quantifies OCCT loft, sweep and fillet failure rates against Parasolid.

## 2. FreeCAD (Python API, Surface workbench, Curves workbench)

### Takeaway
FreeCAD exposes OCCT plus two surfacing layers. The built-in Surface workbench offers Filling, GeomFillSurface, Sections, Extend and BlendCurve. The external Curves workbench by tomate44 adds Gordon surfaces, BlendSurface, approximation and "BSpline to Console" code generation. Everything is Python-scriptable, but the docs are GUI-oriented and incomplete, and the kernel is still OCCT, so FreeCAD adds tools rather than kernel quality. Several community MCP servers exist.

### Cited Findings
- The Curves workbench is an external, Python-based workbench "with a collection of tools for NURBS curves and surfaces":
  - GordonSurface works over a curve network, with "Max Ctrl Pts" (default 80) and U/V sample settings.
  - BlendSurface creates "a surface between two edges with some continuity with their support faces".
  - "BSpline to Console" generates a Python script for the selected B-spline geometry.
  - The developer notes it was built against FreeCAD 0.21 and OCC 7.6.3, and the wiki says its documentation "is not finished".

  — [FreeCAD wiki: Curves Workbench](https://wiki.freecad.org/Curves_Workbench/en); [Curves GordonSurface](https://wiki.freecad.org/Curves_GordonSurface); [Curves BlendSurf2](https://wiki.freecad.org/Curves_BlendSurf2); [CurvesWB GitHub](https://www.github.com/tomate44/CurvesWB)
- The core Surface BlendCurve can be used from macros and the Python console as `Surface::FeatureBlendCurve`. — [FreeCAD wiki: Surface BlendCurve](https://wiki.freecad.org/Surface_BlendCurve)
- MCP servers:
  - neka-nat/freecad-mcp: an addon plus RPC server, run via `uvx freecad-mcp`, with tools such as `get_objects`, `get_object`, `get_parts_list`, `insert_part_from_library` and `get_view` (screenshot).
  - Alternatives: theosib/FreeCAD-MCP-Server (Claude Code oriented), lucygoodchild/freecad-mcp-server and `freecad-robust-mcp` on PyPI.

  — [neka-nat/freecad-mcp README](https://cdn.jsdelivr.net/gh/neka-nat/freecad-mcp@main/README.md); [theosib/FreeCAD-MCP-Server](https://github.com/theosib/FreeCAD-MCP-Server); [freecad-robust-mcp](https://pypi.org/project/freecad-robust-mcp/0.5.0b0/)
- A DigiKey Maker.io tutorial (2025) covers curved surfaces in FreeCAD. — [Intro to FreeCAD Part 8: curved surfaces](https://www.digikey.com/es/maker/tutorials/2025/intro-to-freecad-part-8-creating-curved-surfaces)

### Inferences
- **[prior knowledge, not re-verified]** FreeCAD has an LGPL licence and runs headless on Windows via `FreeCADCmd.exe`, or by importing `FreeCAD` from its bundled Python. Its Python is tied to the bundled interpreter, which makes it awkward to share an environment with pip-installed CadQuery.
- For CAD4Ai, the main value is algorithms rather than FreeCAD itself. CurvesWB's Gordon, blend-surface and approximation code is open Python on OCCT and could be studied or ported to OCP. Switching environments would add a heavy dependency without improving kernel robustness.

### Gaps
- No documented headless scripting example for Curves BlendSurface was found.
- Maintenance activity of CurvesWB in 2026 and compatibility with FreeCAD 1.x were not verified.

## 3. Onshape, Fusion, SolidWorks/Creo/NX, Plasticity, Shapr3D: freeform plus AI-drivability

### Takeaway
- **Onshape** has the most mature official agent path for code-CAD: PTC's FeatureScript MCP Server, in Onshape Labs since August 2026. FeatureScript exposes surfacing operations, and the UI offers G0–G2 fill, boundary surfaces and G3 bridging curves. However, it is cloud-only and the MCP's purpose is generating custom features, not whole parts.
- **Fusion** has an official local MCP server (since April 2026) plus many community servers. A review explicitly lists surfaces, lofts and organic blends as weak areas, and the Form/T-Splines API is limited.
- **SolidWorks and NX** have only community MCPs, which need a running Windows instance. **Creo** has an experimental CREOSON-based MCP.
- **Plasticity** (Parasolid) and **Shapr3D** (Parasolid) have no public scripting API.

### Cited Findings
**Onshape**
- PTC's FeatureScript MCP Server (blog dated 11 Aug 2026) lets Claude, ChatGPT or Gemini write, insert, run, evaluate and revise FeatureScript, producing reusable parametric custom features. It is available through Onshape Labs ("early-access") and is installed via the Onshape App Store. The post does not mention surface or freeform modelling. — [Onshape blog: FeatureScript MCP Server](https://www.onshape.com/en/blog/featurescript-mcp-server-enables-text-code-cad); [Onshape FeatureScript MCP page](https://www.onshape.com/en/features/featurescript-mcp); [DEVELOP3D](https://develop3d.com/cad/onshape-featurescript-mcp-lets-users-build-custom-cad-features-fast/)
- Sources conflict on status. Leo AI says it reached general availability in August 2026, while Onshape's page still calls it Labs/early access. One source says it is free and subject to API quota. — [Leo AI: Onshape built-in AI](https://www.getleo.ai/blog/onshape-built-in-ai); [Onshape Labs](https://www.onshape.com/en/features/onshape-labs)
- The Onshape forum shows a "FeatureScript MCP server update, action required" thread and community "MCP hello world" threads. — [Onshape forum: update action required](https://forum.onshape.com/discussion/31873/onshape-labs-featurescript-mcp-server-update-action-required); [MCP hello world](https://forum.onshape.com/discussion/31477/mcp-hello-world)
- Onshape surfacing (UI):
  - Fill offers Position (G0), Tangency (G1) and Curvature (G2) to adjacent faces.
  - The surface-modelling guide covers G0–G3, with "Match flow" (G3) in bridging curves, and recommends zebra-stripe checks before completing a Loft or Boundary surface.
  - Onshape published a G3-continuity / reflection-analysis blog.

  — [Onshape Fill help](https://cad.onshape.com/help/Content/PartStudio/fill.htm); [Onshape Surface Modeling help](https://cad.onshape.com/help/Content/PartStudio/surface_modeling.htm); [Onshape G3 blog](https://www.onshape.com/de/blog/surface-design-g3-continuity-curve-connection-reflection-analysis)
- FeatureScript caveats from forum users: the `opLoft()` documentation is called "quite lacking", the UI loft calls `loft()` rather than `opLoft()`, opLoft does not handle the Path option (use sweep), and custom fill features expose per-edge continuity. — [Onshape forum: custom loft/fillet](https://forum.onshape.com/discussion/29486/custom-feature-loft-fillet/p2); [custom tangent fill](https://forum.onshape.com/discussion/30936/custom-feature-tangent-fill)
- ABI Research commented on the Onshape FeatureScript MCP as an industry signal. — [ABI Research insight](https://www.abiresearch.com/market-research/insight/7788464-onshape-featurescript-mcp-highlights-how-c)

**Autodesk Fusion**
- Autodesk's official Fusion MCP server:
  - Built into Fusion desktop in April 2026; listed in Claude's connector directory in May 2026. The web client is not supported.
  - Enabled via Preferences > General > API > "Fusion MCP Server (runs locally on this device)", default `http://127.0.0.1:27182/mcp`.
  - Uses "dynamic tooling". Autodesk's FusionMCPSample reference server on GitHub adds script execution, screenshots and API-doc search.
  - Limits: local only with no auth, scripts run Python with the user's permissions, no undo for Claude, and modal dialogs can hang execution.
  - The review lists surfaces, lofts, organic blends, fully constrained sketches and drafts/snap-fits as weak areas. Autodesk's authors call the sample "a functional sample, not a product".

  — [TechDraw AI: Connect Claude to Fusion 360 (captured Oct 2026, rechecked 27 Nov 2026)](https://techdrawai.com/blog/connect-claude-to-fusion-360). This is a secondary source; no Autodesk primary page was fetched.
- Community Fusion MCPs: faust-machines/fusion360-mcp-server (MIT, about 92–93 tools, tested with Claude Code), AuraFriday (proprietary), ArchimedesCrypto, frankhommers, ndoo/fusion360-mcp-bridge (bearer secret; works with the personal licence) and rahayesj/ClaudeFusion360MCP (with skill files). — [faust-machines](https://github.com/faust-machines/fusion360-mcp-server); [ndoo bridge](https://github.com/ndoo/fusion360-mcp-bridge); [rahayesj/ClaudeFusion360MCP](https://github.com/rahayesj/ClaudeFusion360MCP); [TechDraw AI](https://techdrawai.com/blog/connect-claude-to-fusion-360)
- Fusion Form/T-Splines API:
  - A `TSplineBody` API sample exists.
  - Conversion to B-Rep happens when the Form feature's `finishEdit()` runs. `TSplineBody.bRepBody` is null while editing and is available only after the timeline passes the Form feature.
  - The design must be parametric.
  - In the UI, T-spline edges must not intersect when converting to B-Rep.

  — [Autodesk T-Spline Body API Sample](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/TSplineBodySample_Sample.htm); [TSplineBody Object](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_TSplineBody.htm); [Autodesk forum: TSpline to BRep](https://forums.autodesk.com/t5/fusion-api-and-scripts-forum/tspline-to-brep-convert/m-p/9519210)

**SolidWorks / NX / Creo**
- No vendor MCP for SolidWorks.
  - Community options: a COM-automation server that needs a running SolidWorks on Windows; SolidPilot (AGPL, feature level, Claude adapter, tested on 2025 SP5); and a 3DEXPERIENCE-cloud variant.
  - SolidWorks' own AI assistants roll out with SOLIDWORKS Design 2026 SP3.0 on 3DEXPERIENCE.

  — [Leo AI: CAD MCP server comparison 2026](https://www.getleo.ai/blog/cad-mcp-server-comparison-2026); [Leo AI: SolidWorks MCP](https://www.getleo.ai/blog/solidworks-mcp-ai-agent-access); [mcpservers.org SOLIDWORKS MCP](https://mcpservers.org/servers/cloud-cad-ai/solidworks-mcp)
- NX: a community NX MCP (create/open/save, sketch, extrude, inspect, STEP export via a local NXOpen bridge). Siemens' own NX Design Copilot is a natural-language help assistant. — [Leo AI comparison](https://www.getleo.ai/blog/cad-mcp-server-comparison-2026)
- Creo: no official PTC MCP. CREOSON (community open source) has an experimental MCP layer. PTC's Creo AI tiers are Advise (live), Assist (beta targeted later 2026) and Automate (alpha). — [PTC community: CREOSON AI MCP](https://community.ptc.com/customization-176/creoson-ai-mcp-interface-tested-what-is-next-175408/index2.html); [Leo AI comparison](https://www.getleo.ai/blog/cad-mcp-server-comparison-2026)

**Plasticity / Shapr3D**
- Plasticity (Nick Kallen) runs on Parasolid, having switched from C3D around 2023. It is commercial with a perpetual licence and has a Blender Bridge. No scripting API or plugin SDK was found. — [Wikipedia: Plasticity](https://en.wikipedia.org/wiki/Plasticity_(software)); [Onshape forum on Plasticity kernel](https://forum.onshape.com/discussion/comment/90942)
- Shapr3D has no public API. In a forum reply it said it does not offer a public API for custom interfaces or embedding. The "Mcp api" request thread was active as of Nov 2026. An unofficial `shapr3d-mcp` (macOS) exists and states Shapr3D has "no public scripting API: no AppleScript dictionary, no plugin SDK, no CLI". — [Shapr3D forum: Mcp api](https://discourse.shapr3d.com/t/mcp-api/37502); [Shapr3D forum: Shapr3D API](https://discourse.shapr3d.com/t/shapr3d-api/29917); [glama listing](https://glama.ai/mcp/servers/bb3mv0wujs)

### Inferences
- **[prior knowledge, not re-verified]** Kernels and headless operation:
  - Onshape uses Parasolid in the cloud. It is driven via the REST API (Python clients exist) and FeatureScript, so it is headless by nature but needs an account and network, and a free plan makes documents public.
  - Fusion uses Autodesk ShapeManager (an ACIS fork). It cannot run headless; the GUI must be running and the API is in-process Python.
  - SolidWorks (Parasolid) and NX (Parasolid) need a licensed, running Windows instance via COM/NXOpen. Creo uses its own kernel.
- For an agent writing code, Onshape FeatureScript is the closest analogue to CadQuery: text code, deterministic regeneration and a Parasolid kernel with G2 fill and boundary surfaces. It is the strongest "switch candidate" if kernel quality is the bottleneck. Costs are the cloud dependency, the Onshape subscription and a less common language that LLMs know less well than Python.
- Fusion's official MCP is in-GUI, interactive and local-only. Its own reviewers flag lofts and organic blends as weak, and T-Spline (Form) scripting is limited (convert on finishEdit). It is a poor fit for a headless CadQuery-style pipeline.

### Gaps
- No primary Autodesk page fetched for the Fusion MCP; details rely on TechDraw AI.
- No exact FeatureScript signatures for `opFill`, `opBoundarySurface` or `opSweep` continuity arguments were retrieved.
- Plasticity scripting: no evidence either way beyond the lack of any API mention.
- Pricing of each option in late 2026 was not collected.

## 4. Kernel quality for surfaces: Parasolid vs OpenCascade vs ACIS; evidence of good freeform work in OCCT

### Takeaway
No source directly benchmarks OCCT against Parasolid or ACIS for class-A or G2 surfacing. The evidence is indirect:
- OCCT's tracker has many open fillet and blend failures on B-spline geometry.
- Parasolid-based tools expose curvature-continuous (G2) blends.
- True class-A work is done in dedicated tools (Alias, ICEM Surf), not in any of these kernels' generic APIs.

OCCT can still produce high-quality freeform geometry when surfaces are built explicitly from curve networks. DLR's TiGL builds whole aircraft from Gordon surfaces on OCCT.

### Cited Findings
- OCCT defines G2 for surfaces as matching principal curvatures and directions beyond G1 tangency. — [OCCT Modeling Data guide](https://dev.opencascade.org/doc/overview/html/occt_user_guides__modeling_data.html); [Geom_Surface reference](https://dev.opencascade.org/doc/occt-7.6.0/refman/html/class_geom___surface.html)
- One class-A criterion: G2/G3 across panel boundaries and G1 deviation of no more than 0.1°. — [USPTO document](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11941325); [Wikipedia: Class A surface](https://en.wikipedia.org/wiki/Class_A_surface)
- SolidWorks on Parasolid offers a curvature-continuous fillet that upgrades blends from G1 to G2. This needs higher-order patches and is "significantly more computationally expensive" (lower-authority blog). — [cadshift.com](https://cadshift.com/blog/fillet-kernel-comparison-solidworks-inventor-freecad/)
- Dedicated class-A tools (Alias, CATIA ICEM Surf) are where G0–G3 continuity is controlled manually across every patch boundary. — [demystifyingplm.com 2026](https://www.demystifyingplm.com/best-cad-software-2026)
- OCCT freeform success case: DLR's TiGL builds parametric aircraft (wings, fuselages, flaps, engines) on OpenCASCADE. Its core is a curve-network (Gordon) surface interpolation, with B-spline compatibility handling, curve interpolation/approximation and skinning, plus Python bindings and STEP/IGES export. Published in *Mathematics in Computer Science* (2019). — [arXiv 1810.10795](https://arxiv.org/abs/1810.10795v1); [DLR TiGL page](https://www.dlr.de/en/sc/research-transfer/software-solutions/tigl)
- build123d's Gordon surface (via `ocp_gordon`) brings the same curve-network approach to a pip-installable Python CAD. — [build123d v0.10.0 release](https://newreleases.io/project/github/gumyr/build123d/release/v0.10.0); [Spitfire tutorial](https://build123d.readthedocs.io/en/v0.10.0/tutorial_spitfire_wing_gordon.html)

### Inferences
- OCCT's surface construction (B-splines, Gordon, filling with G2 constraints, approximation) is adequate for "pleasing consumer-product" forms, which are not automotive class A. The real gap is in the derived operations: fillets and blends between freeform faces, offsets and shells of high-curvature surfaces, and booleans on many-patch bodies. Parasolid is widely regarded as more robust there (industry consensus, not benchmarked here).
- The agent problem ("Claude got lost on a consumer product") is likely more methodological than kernel-related. LLMs lack a surface-first workflow: key curves, then curve network, then surfaces, then continuity checks (zebra/curvature), then sew, thicken or shell, then minimal fillets. Switching to Parasolid via Onshape or Fusion would not by itself fix that, and Fusion's own reviewers report weakness exactly in lofts and organic blends.
- Recommended direction for CAD4Ai (inference): stay on OCP. Consider adding build123d or `ocp_gordon` for Gordon surfaces, and wrap raw OCP `BRepOffsetAPI_MakeFilling` (G1/G2), `ThruSections` (smoothing/continuity) and `MakePipeShell` (aux spine) as high-level helpers. Add analysis tools to the viewer (curvature combs, zebra, G1/G2 edge checks via `BRepLProp`/`GeomLProp`) so the agent gets numeric continuity feedback. Optionally prototype the same product in Onshape FeatureScript via its MCP as a Parasolid benchmark.

### Gaps
- No quantitative OCCT vs Parasolid vs ACIS benchmark for G2 blends or fillet success rate was found.
- No public class-A automotive surfacing done in OCCT was found. TiGL is aerospace, outer-mould-line quality, not class A.
- **[prior knowledge, not re-verified]** Licensing and cost:
  - CadQuery, build123d and OCP/OCCT: Apache-2.0 / LGPL-2.1, free, pip/conda installable and headless on Windows.
  - FreeCAD: LGPL, free, headless via FreeCADCmd.
  - Onshape: subscription, cloud only.
  - Fusion: subscription or personal; GUI required, Windows/macOS.
  - SolidWorks and NX: expensive licences, Windows GUI or COM.
  - Plasticity and Shapr3D: no API.

  Exact 2026 prices were not collected.
