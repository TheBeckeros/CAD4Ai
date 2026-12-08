# Generative AI for 3D shapes and CAD, and implicit/SDF modelling: ingredients for an AI-driven design-quality modelling pipeline (CAD4Ai)

Research date: 2026-12-08. Sources were read in this session through web search and fetch (about 17 tool calls). Search snippets were checked against primary pages where possible: the GitHub READMEs for TRELLIS.2, Hunyuan3D-2.1 and fogleman/sdf, the Meshy pricing docs and arXiv abstracts. Where only an aggregator was available, the bullet says so. Items marked "[background, unverified]" come from prior knowledge and were not re-checked this session.

---

## 1. Text/image-to-CAD products (Zoo/KCL, Autodesk Bernini, Adam, Backflip and others), 2025–2026

### Takeaway
Only a few commercial products output real B-rep/parametric CAD from text: Zoo Text-to-CAD (KCL code, then STEP) and Adam (parametric, chat plus sliders). Backflip does mesh/scan-to-parametric CAD. Autodesk's Project Bernini is still a research proof of concept that outputs shapes, not B-rep, and it is not available. All of these are tuned for mechanical, prismatic parts. None is known to produce flowing consumer-product surfaces.

### Cited Findings
- **Zoo (formerly KittyCAD) Text-to-CAD** turns text into "a fully parametric CAD model, written in KCL", Zoo's own CAD programming language. Generated code runs through Zoo's geometry engine, and errors are fed back to refine it. Zoo's docs say Text-to-CAD is now available exclusively in Zoo Design Studio, and they also describe an API. — [Zoo docs: Text-to-CAD](https://docs.zoo.dev/text-to-cad); [Zoo research: Introducing Text-to-CAD](https://docs.zoo.dev/research/introducing-text-to-cad)
- Zoo's output is B-rep, not mesh, and can be exported as STEP and edited in other CAD tools. The ML API is branded "ML-ephant". Enterprise customers can get custom training on their own CAD data. — [Develop3D on the Zoo ecosystem](https://develop3d.com/cad/zoo-ecosystem-lays-foundation-for-modern-hardware-design-toolkit/); [3DPrint.com](https://3dprint.com/306632/zoo-aims-to-disrupt-manufacturing-with-text-to-cad-and-other-hardware-design-tools/)
- The sources disagree on openness. 3D Printing Industry called it "free-to-access, open-source", while the current Zoo docs centre on the Design Studio app. — [3D Printing Industry](https://3dprintingindustry.com/news/open-source-ai-text-to-cad-software-by-zoo-unlocks-accessible-3d-design-236964/) vs. [Zoo docs](https://docs.zoo.dev/text-to-cad)
- **Autodesk Project Bernini** (announced May 2024) is an experimental proof of concept, "not commercially available technology". Inputs: text, one or more images, 2D sketches, voxels, point clouds, and text plus sketch. It was trained on about 10 million shapes (public data, CAD objects, organic shapes) and has more than 3 billion parameters. It aims at "functional" shapes, for example a pitcher that is hollow and watertight. Shape and texture are generated separately. — [Autodesk Research](https://www.research.autodesk.com/?p=5064); [Autodesk News](https://adsknews.autodesk.com/en/?p=48194); [Axios, 2024-05-08](https://www.axios.com/2024/05/08/autodesk-ai-3d-models-bernini)
- **Adam** (Y Combinator W25) has a text-to-CAD web editor that generates a parametric CAD file from a prompt, supports conversational edits and parametric sliders, and is building a copilot for professional CAD. — [Y Combinator: Adam](https://www.ycombinator.com/companies/adam)
- **Backflip AI** was founded by the former Markforged founders Greg Mark and David Benhaim. Its early "Idea-to-Mesh" turned text into STL/OBJ/GLB/PLY. In March 2025 it launched mesh-to-CAD, trained on "over 100 million unique 3D geometries" (synthetic), with a SolidWorks plug-in and a web app. A second-generation model (coverage dated 2026) turns scans and STL files into editable parametric models "with complete feature trees", and there is an Autodesk Fusion add-in. — [Develop3D: Backflip mesh-to-CAD](https://develop3d.com/cad/backflip-introduces-mesh-to-cad/); [3D Printing Industry](https://3dprintingindustry.com/news/backflip-ai-cuts-part-digitization-from-1500-to-10-with-new-cad-foundation-model-253596/); [Autodesk Fusion blog: Backflip add-in](https://www.autodesk.com/products/fusion-360/blog/backflip-add-in-autodesk-fusion/); [Engineering.com](https://www.engineering.com/backflips-back-is-the-mesh-to-cad-ai-real-this-time/)
- **Research product: STEP-LLM** generates CAD STEP models directly from natural language (arXiv 2601.12641, January 2026). — [alphaXiv: STEP-LLM](https://www.alphaxiv.org/abs/2601.12641.md)

### Inferences
- Zoo's design (an LLM writes code in a CAD DSL, the engine executes it, errors go back to the model) is the same loop CAD4Ai already runs with Claude and CadQuery. Zoo offers no capability CAD4Ai lacks. Its strength is a model fine-tuned on KCL, not better freeform geometry.
- Backflip-style mesh-to-feature-tree tools target scanned mechanical parts (prismatic features). For a smooth consumer shell they would most likely produce either a poor feature tree or a dense surface patchwork. No source reports results on organic/consumer shapes.
- Bernini cannot be used in a pipeline today.

### Gaps
- No primary source found for Zoo Text-to-CAD pricing as of late 2026, or for Adam's or Backflip's pricing.
- I did not verify Autodesk's later AI features (e.g. "neural CAD" foundation models announced around Autodesk University 2025 [background, unverified]) or products such as CADAgent, Leo AI, or SolidWorks/Onshape AI assistants.
- No source reports freeform or consumer-product quality for any of these products.

---

## 2. Research on LLM/VLM CAD code generation: freeform capability and reported accuracy

### Takeaway
The 2024–2026 literature is dominated by sketch-plus-extrude datasets (DeepCAD, Fusion 360 Gallery, Text2CAD annotations), so almost all code-generation models (CAD-Recode, CAD-Coder, Text-to-CadQuery, CADmium, CAD-MLLM, FlexCAD) only produce prismatic extrusions. Freeform B-spline geometry appears only in direct B-rep generative models (BrepGen, DTGBrepGen, AutoBrep), which are unconditional or weakly conditioned and not code-based. Benchmarks consistently find CadQuery to be the best representation for LLMs. Visual self-verification loops (CADCodeVerify) give modest gains.

### Cited Findings
- **CAD-Recode** (Rukhovich et al., ICCV 2025) turns point clouds into executable CadQuery Python. It fine-tunes Qwen2-1.5B with a point-cloud projector on 1 million procedurally generated CAD sequences. The authors report about 10× lower mean Chamfer distance than prior state of the art on DeepCAD and Fusion360, and robustness on real CC3D scans. The supplement warns that Chamfer distance is very sensitive to outliers. — [arXiv 2412.14042](https://arxiv.org/abs/2412.14042v1); [ICCV 2025 poster](https://iccv.thecvf.com/virtual/2025/poster/612); [Supplement](https://openaccess.thecvf.com/content/ICCV2025/supplemental/Rukhovich_CAD-Recode_Reverse_Engineering_ICCV_2025_supplemental.pdf)
- **CAD-Coder** (NeurIPS 2025) converts Text2CAD data into CadQuery code and trains with chain-of-thought plus a geometric reward. Mean Chamfer distance: 6.54 vs. 29.29 for the Text2CAD baseline. — [NeurIPS 2025 paper](https://proceedings.neurips.cc/paper_files/paper/2025/file/564a224e88f2490f3c1deaae877d37e3-Paper-Conference.pdf); [arXiv 2505.19713](https://arxiv.org/html/2505.19713v3)
- **Text-to-CadQuery** (Xie and Ju, 2025): fine-tuning LLMs on about 170K text–CadQuery pairs gives consistent gains as model size grows. — [arXiv 2505.06507](https://arxiv.org/html/2505.06507v1)
- **Text2CAD-Bench** (arXiv 2605.18430, May 2026) compares Text2CAD, Text2CADQuery and CADFusion. Gemini3-Flash reaches a Chamfer distance of 193.45 with command-sequence output vs. 88.57 with CadQuery output (2.2× worse). This supports CadQuery as the better LLM representation. — [arXiv 2605.18430](https://arxiv.org/html/2605.18430v1)
- **BenchCAD** (arXiv 2605.10865, May 2026) is a programmatic-CAD benchmark covering visual QA, code QA, image-to-code and code editing. Direct access to CadQuery code substantially improves performance. — [arXiv 2605.10865](https://arxiv.org/html/2605.10865v1)
- Further 2026 work in the same line: Zero-to-CAD (agentic synthesis of million-scale CAD programs without real data, [arXiv 2604.24479](https://arxiv.org/pdf/2604.24479)); CADENA (step-by-step reverse engineering, [arXiv 2608.00799](https://arxiv.org/pdf/2608.00799)); verifier-free test-time scaling by consensus selection ([arXiv 2608.09706](https://arxiv.org/pdf/2608.09706)); GOPR-CAD (graph-of-operations reasoning, [arXiv 2611.11470](https://arxiv.org/pdf/2611.11470)); MUSE (rubric-based VLM judge for functional, manufacturable, assemblable text-to-CAD, [arXiv 2605.28579](https://arxiv.org/pdf/2605.28579)).
- **CADCodeVerify** (ICLR 2025) has a VLM inspect renders of the generated object, ask and answer verification questions, and feed corrections back. With GPT-4 it gave a 7.30% reduction in point-cloud distance and a 5.5% improvement in compile rate over prior work. — [arXiv 2410.05340](https://arxiv.org/html/2410.05340v1); [ICLR 2025 paper](https://proceedings.iclr.cc/paper_files/paper/2025/file/81a934cd364e18ea6fdeaf57a93c17d4-Paper-Conference.pdf)
- **Query2CAD**: GPT-4 can generate executable FreeCAD macros from natural-language descriptions (cited in CAD-MLLM and in surveys). — [CAD-MLLM paper, arXiv 2411.04954](https://arxiv.org/html/2411.04954v3)
- **CAD-MLLM** generates CAD from multiple input types (text, images, point clouds) and introduces the Omni-CAD dataset (453,220 models after augmentation). The authors claim robustness to noise and missing points. — [arXiv 2411.04954](https://arxiv.org/html/2411.04954v3)
- **CADmium** (arXiv 2507.09792) frames CAD generation as text-to-text by fine-tuning code LLMs for sequential CAD. Code, data and models are public on GitHub and Hugging Face. — [arXiv 2507.09792](https://arxiv.org/html/2507.09792v1)
- **FlexCAD** uses a hierarchical text representation of CAD sequences for controllable generation (mentioned in the CAD-MLLM paper). — [arXiv 2411.04954](https://arxiv.org/html/2411.04954v3)
- **BrepGen** (Xu et al.) is a diffusion model that generates B-rep directly as a hierarchical tree with latent geometry. It was the first to include "free-form and doubly-curved surfaces" and trimming curves. Earlier methods such as SolidGen lack freeform surface and curve types. — [arXiv 2401.15563](https://arxiv.org/html/2401.15563v3)
- **DTGBrepGen** (2025) generates topology first, then geometry with B-spline faces. Its authors report better topological validity and geometric accuracy than BrepGen, which "struggles with reliably reconstructing topology". **AutoBrep** (arXiv 2512.03018) does autoregressive B-rep generation with unified topology and geometry. — [arXiv 2503.13110](https://arxiv.org/html/2503.13110v1); [arXiv 2512.03018](https://arxiv.org/pdf/2512.03018)

### Inferences
- [background, unverified] DeepCAD, SkexGen, Text2CAD (NeurIPS 2024) and most derived datasets use only line/arc/circle sketches with extrude operations. So the reported Chamfer distances say nothing about lofts, sweeps or splines. CAD-Recode's generator also produces sketch-extrude CadQuery.
- No published model generates freeform CadQuery (spline lofts, `Workplane.spline`, `interpPlate`, sweeps). For CAD4Ai's consumer-product problem, the research in this section offers no ready-made model. The usable lessons are methods: (a) CadQuery is the right representation; (b) verification loops (render, VLM critique, repair) and test-time multi-sample consensus give measurable gains; (c) rubric-based VLM judges are more stable than holistic scoring (MUSE).
- BrepGen and DTGBrepGen show B-spline-face B-rep can be generated, but they are class-level generators trained on ABC/DeepCAD data. They are not controllable enough to make "a handheld speaker with a soft pebble form".

### Gaps
- CAD-Assistant, CAD-GPT, Text2CAD (original) and SkexGen were not directly verified in this session.
- No benchmark found that evaluates freeform/surface-modelling CAD code generation.

---

## 3. Mesh/3D generative models (Hunyuan3D, TRELLIS.2, Meshy, Tripo, Rodin and others): product-like quality, weights, local GPU, API price

### Takeaway
Image-to-3D models now produce detailed, mostly watertight meshes in seconds to a minute. TRELLIS.2 (MIT, 4B parameters) is the strongest permissive open option but needs a 24 GB NVIDIA GPU and is tested only on Linux. Hunyuan3D 2.x runs on Windows with 10 GB VRAM for shape only, but its licence excludes the EU, which matters for a Czech user. Cloud APIs (Meshy, Tripo, Rodin) cost roughly $0.2–0.6 per model. All of them output triangle meshes (GLB/OBJ/STL), never B-rep. Product-like hard surfaces come out "sculpted": soft, with lumpy flats and imprecise edges.

### Cited Findings
- **TRELLIS.2** (Microsoft, arXiv 2512.14692, late 2025): 4B-parameter image-to-3D model. Output is a PBR-textured mesh as GLB, using an internal "O-Voxel" sparse representation at 512³–1536³ resolution. Needs an NVIDIA GPU with at least 24 GB, verified on A100/H100, tested only on Linux. MIT licence. Inference on an H100: about 3 s at 512³, about 17 s at 1024³, about 60 s at 1536³. The project claims it handles "complex topologies, sharp features" and open or non-manifold surfaces. No hard-surface benchmark is given. — [GitHub microsoft/TRELLIS.2](https://github.com/microsoft/TRELLIS.2)
- **Hunyuan3D 2.1** (Tencent, released 2025-06-13): the first release with full weights and training code. VRAM: 10 GB for shape, 21 GB for texture, 29 GB for both. Supports Windows, macOS and Linux. — [GitHub Tencent-Hunyuan/Hunyuan3D-2.1](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1). Hunyuan3D 2.0 needed about 6 GB for shape and 16 GB for shape plus texture — [Hunyuan3D 2.0 paper/README](https://arxiv.org/html/2501.12202v3); [GitHub Tencent/Hunyuan3D-2](https://github.com/Tencent/Hunyuan3D-2)
- **Hunyuan licence:** the Tencent Hunyuan 3D 2.0 Community License defines its Territory as worldwide **except the European Union, the United Kingdom and South Korea**. Use outside the Territory is unlicensed. Secondary sources say the same exclusion applies to 2.1 and Omni. — [Hugging Face Hunyuan3D-2 LICENSE](https://huggingface.co/tencent/Hunyuan3D-2/blob/main/LICENSE); [ScanCode LicenseDB](https://scancode-licensedb.aboutcode.org/tencent-hunyuan-3d-2.0-cla.html); [DeepWiki: Hunyuan3D-Omni licensing](https://deepwiki.com/Tencent-Hunyuan/Hunyuan3D-Omni/6.1-licensing-and-legal) (secondary)
- **Hunyuan3D 3.0**: the system card (2025-09-16) describes an image-to-3D model focused on geometric detail and surface smoothness. Notebookcheck reported the platform was free to use and an open-source release was "planned". I found no confirmation that 3.0 weights were released. — [Hunyuan3D 3.0 System Card](https://zeqiang-lai.github.io/assets/pdf/Hunyuan3D_3_0_System_Card.pdf); [Notebookcheck](https://www.notebookcheck.net/Tencent-s-new-Hunyuan-3D-3-0-brings-realistic-AI-model-generation-to-developers-and-creators.1116964.0.html). A secondary source mentions "HY3D 3.6" — [i-scoop](https://www.i-scoop.eu/tencent-hy3d-3-6/) (not verified)
- **Hunyuan3D Studio** (arXiv 2509.12815) is Tencent's end-to-end asset pipeline (generation, retopology, UV and so on). — [arXiv 2509.12815](https://arxiv.org/html/2509.12815v1)
- A third-party comparison site (unaffiliated) calls Hunyuan 2.x outputs "more watertight-biased" and says TRELLIS.2's high voxel resolution helps hard-surface detail. This is qualitative and not authoritative. — [trellis2.app](https://trellis2.app/blog/trellis-2-vs-hunyuan-3d)
- **Meshy API (official docs):** prepaid credits. Text-to-3D preview (mesh) costs 20 credits on Meshy-6 or low-poly and 5 credits on other models. Refine (texture) costs 10 credits at 2K/4K and 15 at 8K. — [Meshy API pricing](https://docs.meshy.ai/en/api/pricing)
- **Tripo / Rodin (third-party, inconsistent):** Tripo about 15 credits per generation, roughly $0.20–0.30 per textured model. Rodin API access reportedly requires the Business plan ($120/month), at about $0.50 per model. Meshy about $0.60 per textured model at Pro rates. — [apicostcalc](https://apicostcalc.com/meshy-vs-tripo3d-vs-rodin-3d-model-cost-calculator.html); [3daistudio pricing comparison (prices checked 2026-11-01)](https://www.3daistudio.com/3d-generator-ai-comparison-alternatives-guide/ai-3d-generator-pricing-compared); [ModelsLab](https://modelslab.com/meshy-api-alternative) (vendor marketing; treat as rough)

### Inferences
- Local on the user's Windows PC: Hunyuan3D 2.0/2.1 shape-only (6–10 GB VRAM) runs technically, but the EU exclusion makes its use legally unlicensed for an EU-based user. TRELLIS.2 is permissive (MIT) but needs 24 GB and Linux, so on Windows realistically WSL2 with an RTX 3090/4090/5090-class card, or a cloud GPU. The original TRELLIS (v1) and Stable Fast 3D are lighter alternatives [background, unverified].
- For CAD4Ai the useful role of these models is form exploration and reference: generate a concept mesh from a sketch or render, show it in the viewer next to the CAD model, and let Claude measure proportions and sections from it. They cannot be the final geometry, because the meshes are not exact, not parametric, and their flats and edges are soft.

### Gaps
- No primary benchmarks found comparing hard-surface/product quality (flatness, edge sharpness, symmetry) across these models.
- Official Tripo and Rodin pricing pages, and Stable Fast 3D / SPAR3D licence and VRAM, were not verified.

---

## 4. Mesh-to-CAD / reverse engineering: is "generate a mesh concept, then reconstruct B-rep in OCCT" realistic?

### Takeaway
Fully automatic and *clean*: no, not for freeform consumer shapes. Research methods (Point2CAD, ComplexGen, Mesh2Brep, CAD-Recode) work on ABC-style mechanical parts and struggle with smooth blends. The practical freeform route is quad remeshing, then SubD, then NURBS (Rhino QuadRemesh, ToSubD, ToNURBS), which gives a valid but patchy surface. Experienced users treat it as a reference to remodel over, not as final CAD. The realistic CAD4Ai pattern is "mesh as a scaffold": extract sections and silhouettes from the AI mesh and have Claude rebuild clean CadQuery lofts and sweeps through them.

### Cited Findings
- **Point2CAD** (CVPR 2024): segments a point cloud into surface clusters with a pretrained network, fits each surface (including a new neural representation for freeform surfaces), and intersects neighbouring surfaces to recover edges and corners, giving a full B-rep. State of the art on the ABC benchmark. — [arXiv 2312.04962](https://arxiv.org/html/2312.04962v1); [CVPR paper](https://openaccess.thecvf.com/content/CVPR2024/papers/Liu_Point2CAD_Reverse_Engineering_CAD_Models_from_3D_Point_Clouds_CVPR_2024_paper.pdf)
- **Mesh2Brep** (IEEE, 2025-01-06) targets smoothly blended regions, where earlier methods struggle to separate primitives. It claims better efficiency and accuracy than classical and learning-based methods. — [IEEE 10824954](https://ieeexplore.ieee.org/document/10824954)
- **ComplexGen** directly generates B-rep by identifying geometric primitives and their relationships (described in the DTGBrepGen related work). — [arXiv 2503.13110](https://arxiv.org/html/2503.13110v1)
- **BrepGaussian** (arXiv 2602.21105, 2026) reconstructs B-rep from multi-view images with Gaussian splatting, without point-cloud supervision. — [arXiv 2602.21105](https://www.arxiv.org/pdf/2602.21105)
- **BR-DF** (arXiv 2511.14870) pairs an SDF with per-face unsigned distance functions and extends marching cubes to output a watertight but *faceted* B-rep. That still has to go through standard mesh-to-B-rep conversion. — [arXiv 2511.14870](https://arxiv.org/html/2511.14870v1)
- **breptile** (PyPI) is a Python STL-to-STEP converter (AP214/AP242) that reports deviation from the source mesh. — [PyPI breptile](https://pypi.org/project/breptile/)
- **Rhino QuadRemesh, ToSubD, ToNURBS:** ToNURBS converts mesh and SubD objects to NURBS. Generally one NURBS face per SubD quad, with a "packed" option that merges faces into larger surfaces. Reported problems: dense meshes can crash or fail (one workaround was keeping QuadRemesh at 30,000 faces or fewer); results can be "thousands of individual polys"; detail softens or looks "melted". McNeel developers stress good guide curves. A common recommendation is to treat the SubD as a concept and build a new NURBS design that captures its essential features. — [McNeel ToNURBS docs (Rhino 8)](https://docs.mcneel.com/rhino/8/help/en-us/commands/tonurbs.htm); [McNeel forum: SubD to NURBS workflow](https://discourse.mcneel.com/t/subd-to-nurbs-workflow/174665); [McNeel forum: ToNurbs limits](https://discourse.mcneel.com/t/what-is-tonurbss-limit/219422); [Novedge tip](https://novedge.com/blogs/design-news/rhino-3d-tip-subd-to-nurbs-best-practices-for-cad-cam-bim-handoffs)
- Backflip's commercial mesh-to-parametric-CAD service (see section 1) is the main commercial automatic option, aimed at scanned mechanical parts. — [Develop3D](https://develop3d.com/cad/backflip-introduces-mesh-to-cad/)

### Inferences
- A generated mesh, auto-converted to SubD and NURBS, then imported into OCCT as STEP, is technically achievable today (Rhino through rhino3dm/Rhino.Compute, or commercial tools). But the result is a patchwork of hundreds of patches with poor topology. Filleting, shelling, adding ribs, bosses and parting lines on top of it in CadQuery would be fragile. A "design-quality" pipeline should not depend on it.
- More robust hybrid for CAD4Ai: (1) AI mesh as a form concept; (2) slice it automatically at N planes (trimesh) to get section curves, plus top/side silhouettes; (3) fit smooth 2D splines to the sections (few control points, symmetry enforced); (4) Claude writes CadQuery `loft`/`sweep`/`interpPlate` through those curves, then shells, fillets and adds mechanical features. This keeps the B-rep clean and parametric and uses the mesh only as a proportion and form reference. OCCT itself has point-to-B-spline surface approximation (`GeomAPI_PointsToBSplineSurface`) for single patches [background, unverified].

### Gaps
- NVDNet was not found in searches; I can't characterise it.
- No quantitative studies found of AI-generated mesh to B-rep conversion quality (patch count, deviation, G1/G2 continuity) on consumer-product shapes.
- Geomagic Design X, QuadRemesher (Exoside) and Fusion mesh-to-T-spline/"Convert Mesh" workflows were not verified this session.

---

## 5. Implicit / SDF modelling (libfive, fogleman/sdf, nTop, Womp, Curv, Fidget): route to manufacturable output and fit for LLM code

### Takeaway
SDF code is very LLM-friendly (a few primitives, `min`/`max`, smooth-min blends with one `k` parameter) and makes organic, blended forms trivial. But open-source SDF tools output only meshes (marching cubes / dual contouring to STL/OBJ). There is no open route to analytic STEP. Getting to B-rep means mesh-to-NURBS conversion (nTop has a commercial path, or breptile/Rhino as above) and yields faceted or patchy surfaces. SDF is good for 3D-printed organic parts and form studies. It is weak for injection-moulded consumer products, which need STEP with clean faces.

### Cited Findings
- **fogleman/sdf** (Python, MIT, about 2k stars): primitives (sphere, box, rounded box, torus, capsule, cylinders, cones, ellipsoid and others), booleans with smooth variants written `a | b.k(0.25)` or `union(a, b, k=0.25)`, a `blend()` function, transforms, repetition, shell/dilate/erode/elongate/twist/bend, and 2D extrude/revolve. Meshing is parallel batched marching cubes. Output: binary STL natively, about 20 more formats via meshio (OBJ, PLY, VTK). **No STEP export.** Sparse sampling can leave holes with inexact SDFs unless `sparse=False`. — [GitHub fogleman/sdf](https://github.com/fogleman/sdf)
- **Fidget** (Rust, Matt Keeter) is experimental infrastructure for closed-form implicit surfaces with an interpreter and a JIT. Its JIT is nearly competitive with GPU MPR, and its meshing is "much less battle-tested than libfive". The author describes libfive (C++ kernel) as hard to hack on. In implicits, CSG union is simply `min(a,b)`, "trivial" compared with mesh or NURBS booleans. — [Fidget project page](https://mattkeeter.com/projects/fidget); [Fidget GitHub](https://www.github.com/mkeeter/fidget); [Fidget 2024 paper](https://mattkeeter.com/research/fidget-2024.pdf)
- libfive's mesher is based on Manson and Schaefer's "Isosurfaces Over Simplicial Partitions of Multiresolution Grids" (2010). — [Curv group discussion: Triangulation of SDFs](https://groups.google.com/g/curv/c/rCCaSLflgrU?pli=1)
- **PyFRep** (arXiv 2504.14216) does shape modelling with a differentiable function representation (FRep) in Python. — [arXiv 2504.14216](https://arxiv.org/html/2504.14216v1)
- **nTop** has a documented workflow to "export geometry as a CAD part (STEP or Parasolid)" from implicit/mesh bodies, producing a B-rep with NURBS aligned to body features (per the search snippet; the page returned 403 on fetch). — [nTop support article](https://support.ntop.com/hc/en-us/articles/7323484481555)
- In BR-DF research, SDF to B-rep goes through faceted B-rep and then still needs standard mesh-to-B-rep conversion. — [arXiv 2511.14870](https://arxiv.org/html/2511.14870v1)

### Inferences
- For CAD4Ai, the cheapest way to get "organic blends" may not need an SDF engine at all. An SDF smooth union corresponds to a variable-radius blend. In OCCT the closest analogues are fillets (`BRepFilletAPI_MakeFillet`, including variable radius), lofts between sections, and `BRepOffsetAPI_MakeFilling`/`interpPlate` patches. An SDF side channel could still serve as a *form sketchpad*: Claude writes a 20-line fogleman/sdf script, the viewer shows the mesh, the user approves the form, then Claude rebuilds it in CadQuery from sections (as in section 4).
- An SDF-only output path (STL/3MF) is acceptable for FDM/SLA-printed products, which may cover many CAD4Ai hobby users. A product type flag (3D-print vs. moulded) could select between the SDF mesh route and the B-rep route.
- nTop is commercial and aimed at enterprises; its Python/Automate API was not verified. It is unlikely to fit a local Claude Code plugin cost-wise.

### Gaps
- Womp (cloud SDF modeller with a consumer focus) and Curv were not researched this session; neither, as far as I know [background, unverified], exports analytic STEP.
- No source confirms smooth-blend functions in libfive's or Fidget's standard library (they are common in the SDF literature).
- nTop's API, pricing and STEP export quality could not be fetched (403).

---

## 6. LLMs and design aesthetics (form, proportion) rather than functional geometry

### Takeaway
Research on *aesthetic* AI form design is thin and mostly evaluates rendered images. VLMs are used as aesthetic or semantic judges and as RL rewards, image diffusion models are fine-tuned on human aesthetic ratings, and rubric-based VLM judging beats holistic scoring. No work found shows an LLM producing aesthetically strong CAD code for consumer products.

### Cited Findings
- **COrigami** (arXiv 2606.26299, 2026) uses a VLM as an automated aesthetic and semantic judge and as the RL reward for origami design. The judge scores rendered meshes, misses physical constraints, and high-scoring designs can still need manual fixes. — [arXiv 2606.26299](https://arxiv.org/pdf/2606.26299)
- **Aesthetic LoRA fine-tuning** (Liao, Lomas and Yu, arXiv 2507.02865) tunes Stable Diffusion with human aesthetic ratings to make AI-generated physical product designs (lamps) more appealing. — [arXiv 2507.02865](https://arxiv.org/pdf/2507.02865)
- **MUSE** (arXiv 2605.28579): a rubric-based VLM judge for text-to-CAD agrees well with humans. Direct holistic VLM scoring "can be unstable". — [arXiv 2605.28579](https://arxiv.org/pdf/2605.28579)
- **Human-in-the-loop evaluation of LLM-generated 3D/CAD** (Sadik and Bujny, arXiv 2509.07010): a generation, evaluation and feedback framework, arguing that the lack of rigorous evaluation protocols blocks engineering adoption. — [arXiv 2509.07010](https://arxiv.org/html/2509.07010v1)
- **Design-MLLM** (arXiv 2603.13312) does reinforcement alignment for verifiable and aesthetic interior design: a scene graph is rendered to a top-down view and a VLM checks it against the instruction. — [arXiv 2603.13312](https://arxiv.org/pdf/2603.13312)

### Inferences
- The transferable recipe for CAD4Ai is: render the model from standard views, score it with a VLM against an explicit design rubric (silhouette continuity, proportion ratios, consistent radius language, highlight/zebra flow, visual weight, parting-line placement), and iterate. Use rubric items rather than one "is it beautiful?" score, per MUSE. Multi-sample generation with selection (the test-time scaling papers in section 2) can be applied to form variants too.
- A second lever is to separate form ideation from CAD execution: an image model (or image-to-3D model) proposes form, and Claude, which is strong at precise code, executes it. This plays to each tool's strengths and matches the "concept mesh as scaffold" pipeline in section 4.

### Gaps
- No peer-reviewed study found that measures how well VLM aesthetic judgments agree with industrial designers on consumer product forms.
- No work found on LLMs learning surface-quality concepts (G2 continuity, highlight lines) for CAD code.
