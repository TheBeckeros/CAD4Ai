# cad-form reference

Sources: the research report `docs/research/reports/AI a volnotvaré modelování.md` (Dec 2026) and its notes. Values
marked *heuristic* are studio practice without an empirical source: the critic checks them, they are not hard limits.

## 1. Character pairs -> form parameters (Kansei map)
Ask the user for 3-5 pairs, then set the parameters; show 2-3 variants that span the uncertain ones.

| pair (left ... right) | superellipse n | radii | continuity | sections / lines | proportions |
|---|---|---|---|---|---|
| soft ... technical | 2.3-2.8 ... 3.8-6 | big (>= 0.3 x section) ... small | G2 main surfaces ... G1 / creases allowed | rounded ends ... flat faces with crisp edges | |
| friendly ... aggressive | lower n, convex everywhere ... higher n, concave flanks, wedges | big ... small, sharp creases | G2 ... creases | domed top ... falling top line, forward lean | short, high ... long, low |
| light ... massive | thin edges, undercut base, taper to the ends ... full sections, vertical flanks | | | | base inset (shadow gap) ... base flush |
| calm ... dynamic | constant n, symmetric stations ... changing n, offset dz, tilted (rot) stations | | | parallel lines ... converging lines | |
| organic ... geometric | spine loft, changing sections ... straight axis, constant sections | | G2 ... G1 | | |

Semantics of edges (MIT 2.744): C0 / sharp reads precise or technical ("dangerous" on handheld products), a tangent
(G1) fillet reads utilitarian, a curvature-continuous (G2) blend reads refined and inviting. Keep one family of edge
treatment per product.

## 2. Surface layout rules (Alias / class-A practice, codified)
- A few master curves define the form (top spine, shoulder line, optional lower taper line); surfaces derive from them.
- Fewer, longer surfaces; a boundary only at a real crease, a parting line or a material change.
- Big surfaces first, then trim, then blend; never patch small pieces together.
- G2 only where the eye reads highlights (visible top, flanks); a deliberate G1 edge where an edge should be seen.
- Every line continues, runs parallel or ends on another line (*heuristic*).
- One dominant volume; secondary forms are subordinate in size and contrast (*heuristic*).
- Concave fillets before convex rounds; check that the form survives a parameter change ("late change test").

## 3. Process limits
| process | rule | value |
|---|---|---|
| injection moulding | draft | >= 1 deg, 0.5 deg/side minimum, 2-3 deg better; textured faces + 1 deg per 0.025 mm texture depth |
| | wall | 2-4 mm, uniform (+-10 %); transitions 3:1 taper |
| | inner radius | 0.5-1 x wall (sources differ: Stratasys 0.5 t, GrabCAD >= 1 t); outer = inner + wall |
| | ribs | 40-60 % of wall thick, root fillet 0.25-0.4 x wall, height <= 3 x wall |
| | bosses | outer d 2 x screw d, wall 60 % of nominal, tied to a wall by ribs |
| | parting line | on a crease or a key line, never through a smooth highlight |
| FDM print | overhang | <= 45 deg from vertical without support; min wall 1.2 mm (3 perimeters at 0.4) |
| | fillet vs chamfer | bottom edges chamfer 45 deg (no elephant foot on a fillet), top edges fillet |
| CNC milling | inner radius | >= tool radius + 10 % (6 mm tool -> r >= 3.3); deep pockets <= 4 x tool d |
| | freeform | ball-nose finishing: the smallest concave radius >= ball radius |

## 4. Ergonomics (hand)
| item | value | source |
|---|---|---|
| power grip diameter | 25-40 mm, 35 mm rated most comfortable; two-handle tools strongest at 50-60 mm span | Edgren et al. 2004, NIOSH |
| handle length | >= 100-120 mm (palm width 95th percentile ~ 90 mm + margin) | ergonomics handbooks (*check*) |
| thumb reach on a handheld | keys within ~ 60-70 mm arc from the thumb root | *heuristic* |
| key size | >= 9 mm diameter, >= 2.5 mm apart edge to edge; travel 0.5-3 mm | consumer electronics practice |
| edges in the hand | no radius < 1 mm on gripped edges; waist where the fingers close | |

## 5. Critic rubric (form-critic answers yes / no / unsure, then max 3 priorities)
1. Proportions match the spec (key ratios within 5 %)?
2. One dominant volume; secondary forms clearly subordinate?
3. The top / side silhouettes are calm fair curves (no bumps, no flat spots, no kinks)?
4. Zebra stripes flow on the main visible surfaces (no breaks, no wobble)?
5. Edges: one consistent family (all G2-soft or deliberately crisp); radii in 2-3 levels?
6. Lines continue, run parallel or end on another line?
7. Parting line on a key line, not across a highlight?
8. Details (keys, logos, vents) sit on the surface and follow its curvature?
9. Reads as the character pairs of the spec (e.g. soft, friendly)?
10. Not "a box with fillets" (metrics: freeform share, silhouettes)?
11. Manufacturable as specified (draft, walls, radii)?
12. Ergonomic where held (grip size, edges)?

## 6. What the evidence supports (do not overclaim)
- Strong: example code + a procedure changes the output far more than prose rules (Chen et al. 2026); a separate
  visual judge with kernel numbers fixes complex parts (CADSmith 2026: Chamfer distance 18.19 -> 0.74).
- Strong: fair curves = few curvature extrema; log-aesthetic curves (Harada, Miura) and Euler spirals (Levien) read calm.
- Weak: VLMs judge fine geometry poorly (Pearson 0.26-0.37 with humans): numbers first, images confirm.
- Contested: golden ratio preference (studies split; 1:1 often preferred). Never a rule; use the user's choice.
- Unsourced: radius hierarchy ratios, "one dominant form", line continuity: heuristics for the critic.
