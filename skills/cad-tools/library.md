# Library: codes, counterpart tools, table functions

Reference of the skill `cad-tools`. `cad4ai std find "<Czech or English words>"` searches it, `std info CODE` gives sizes,
anchors, tools and the source.

```python
from cadtools.parts import place, cut, bolt_joint, drill, apply_colors
s = place("DIN 933 M8x30", at=(10, 0, 8))              # any code, ISO / DIN synonyms; head seated on the point
b = place("6204-2RS", at=(0, 0, 30), up=(1, 0, 0))     # any axis; anchor= picks the point (std info lists them)
beam = place("IPE 200", at=(0, 0, 0), up=(1, 0, 0), L=1500)   # keyword args go to the family
shaft = cut(shaft, "DIN 6885 A 8x7x40", "shaft", at=(0, 0, 20), up=(0, 0, 1))  # counterpart tools:
shaft = cut(shaft, "DIN 471 20", "groove", at=(0, 0, 35))      #  screws clearance|tap|cbore|csk, keys shaft|hub,
body = cut(body, "ISO 4032 M5", "pocket_open", at=(0, 0, 4))   #  nuts pocket|pocket_open (0.2 mm play, open to +Z),
j = bolt_joint("M6", grip=12, at=(-25, 0, 12))         #  circlips groove, seals housing, bearings *_seat
plate = j.cut(plate, "clearance"); j.add_to(assy, "J1")
p = pin_joint(6, grip=20, at=(0, -10, 30), up=(0, -1, 0))   # a pivot: pin with head, washer, split pin; p.cut(plate) drills the turning hole, p.add_to(assy, "P1")
j2 = bolt_joint("M6", grip=20, at=(25, 0, 20), recess=True); plate = j2.cut(plate, "cbore")   # head sunk below the face
apply_colors(assy); assy.export("m.cad4ai")

from cadtools.shaft import shaft, hub_joint             # a shaft from the list of what sits on it, z upwards
s = shaft([("bearing", "6205-2RS"), ("shoulder", 8), ("hub", 32, 30), ("d", 25, 20), ("bearing", "6205-2RS"), ("ring",)])
gear = s.hubs[0].cut_hub(gear); s.add_to(assy, "SH")   # collars, grooves, keys and parts are placed; s.stations: where what is
```
`cut(.., "cbore")`: `at` is the head's seat, as in place(); with `anchor="flush"` in both it is the surface above the sunk head.
Library (139 families, `cad4ai std find "<Czech or English words>"` gives the code, `std info CODE` the
dimensions, anchors, tools, source): Šrouby - hex 4017/4014/fine 8765/8676/HV 14399-4/flange 4162, socket
4762/7984/10642/7380, slotted 1207/1580/2009/2010, cross 7045/7046, Torx 14580/14583/14581, square DIN 478/479,
wing DIN 316, eye DIN 580, shoulder 7379, set screws 4026-4029 / 4766, 7434-7436, studs DIN 938/939/835/940,
rod DIN 976, self-tapping 7049/7050/1479 (ST4.2x16). Matice - 4032/4035/4033, fine 8673/8675, HV, nyloc
7040/985/10511/10512, all-metal 7042, cap DIN 1587/917, square 557/562, flange 6923, wing 315, coupling 6334,
T-slot 508, KM. Podložky - 7089/7090/7092/7093, HV DIN 6916, spring DIN 127, tooth 6797/6798, tab 93/463/432,
MB, taper 434/435, timber 436/440. Čepy - 2338/8734/8735, taper 2339, spring 8752/13337, grooved 8740,
rivets 1051/661/15977, clevis 2341 A/B, split pin 1234, fork DIN 71752. Pera DIN 6885 A/B/C, Woodruff 6888.
Kroužky DIN 471/472/6799. Těsnění O-ring, DIN 3760, DIN 7603. Profily IPE/HEA/HEB/HEM/IPN/UPN/UPE, L, RHS/SHS/
CHS, FL, KR, ICUSTOM, ALU 4040. Ložiska 60/62/63/618/619/6xx (-2RS/-2Z), 72/73 B, 12/13/22/23, 511/512, NU/NJ/N,
302/303/322, HK, plain bush `ISO 4379 20x24x20`. Převody GEAR m z b d [beta x] (involute), RACK, SPROCKET 08B-1 z17; gear_pair() in
cadtools.lib_gears. `std info` gives the status of a size: "two sources" (a second table agrees), else
"unverified" (profiles: checked by kg/m): say so when the user needs exact catalogue values. Property class: `"grade": "8.8"` in parts.json.
Pohony (catalogue values, lib_motion): linear guides HIWIN HGR15..65 (`HGR20x1000`, `HGR20T` bottom mount,
tool `tap`) and carriages `HGH20CA/HA`, `HGL25CA`, `HGW25CC/CA/CB/HC` (placed in the rail's frame, tool
`clearance`); ball screw nuts `SFU1605` (1205..3210, tools `housing_bore`, `flange_tap`); shafts
`BALLSCREW 1605x600 BK12-BF12` (ends machined for the supports); supports `BK10..40`, `BF10..40` (tool
`base_tap`); couplings `JAW D25L30 10x8`; energy chains `ECHAIN 40x28 P33` (`END F` / `END M` brackets;
whole chains with `cadtools.echain.lay_chain`); sensors `SENSOR M12x60`; motors `NEMA23 x76` (flange relief
for the screw heads).

## Engineering tables, sheet metal, joints
- Bent sheet metal (brackets, angles, channels, Z, covers bent from a strip): `from cadtools import sheet`;
  `p = sheet.Sheet([(x, y), ...], t=3, width=30, material="S235", side=+1)` (one face through the virtual sharps),
  `p.hole(seg, u, d, v)`, `.slot`, `.rect`, `.corners(R)`, `.relief(bend, v0, v1)`; `p.shape(frame=(o, x, y))` = the
  part 1:1 with real radii, `p.flat_shape()` / `p.dxf(path)` = blank by DIN 6935, `p.info()` into parts.json. Never
  two boxes with a sharp corner. Rules and reasons: design-rules section 19; `[sheet]` lines in the output are rule
  violations to fix (min radius, min flange, hole next to a bend). `sheet.nest_check(inner, k, outer, k)` for a bent
  part lying in the bend of another. A folded box, cover or drawer (walls on 2 to 4 sides, lips):
  `from cadtools import tray; b = tray.Tray(300, 200, 90, t=1.5, lip=15); b.hole("back", u, v, d); b.vents("left", ..)`, `b.shape()`, `tray.lid(b, 20)`. The lint warns on bracket / hanger functions built from boxes joined at corners.
- `cad4ai joints M` (also inside `function` and the export hook): screw reach (tip engages nothing), single shear on a
  hinge pin, bolts crushing hollow sections - design-rules 18.
- Engineering-table features (strojtab, Czech engineering tables / ČSN, ISO): never type a groove, seat or
  clearance from memory. `from cadtools.strojtab import light as st`, then one call per feature:
  `st.circlip(d)` (groove Ø/width, edge distance), `st.key(d, length)` (keyseat t / hub t1), `st.undercut(d)`,
  `st.bearing("6204"|"7206"|"NU208"|"30208", undercut="F")` (B, shaft/housing shoulder Ø, fillet max),
  `st.thread("M8")` / `st.tapped_hole("M8", 12)` (runouts, drill depth), `st.screw_hole("M8", "socket")`
  (hole + counterbore), `st.stud_hole`, `st.wrench_space(13)`, `st.shaft_seal(d)`, `st.o_ring`, `st.pin`,
  `st.cotter`, `st.spline`, `st.vbelt_pulley`, `st.sprocket("08B", z)`, `st.edge(x)`,
  `st.profile("IPE 200"|"L 50x5"|"JEKL 40x20x2"|"TR 38x2")` + `st.profile_bar(code, length)` for frames,
  `st.sheet(t)`, `st.screw_length(23)`, `st.nut(.., "castle"|"lock")`, `st.e_clip`, `st.rivet`,
  `st.feather_key`, `st.gear_pair(m, z1, z2)` (aw, da, df), `st.bevel_pair`, `st.worm_pair`,
  `st.timing_pulley`, `st.rope_sheave`, `st.disc_spring`, `st.tr_thread`, `st.pipe_thread`; CadQuery cutters
  `st.cut_circlip_groove`, `st.keyseat_cutter`, `st.undercut_cutter`, `st.screw_hole_cutter`.
  Which size carries it: `st.bearing_for(d, P, rpm, hours)`, `st.bearing_life(code, P, rpm)`, `st.key_pressure(d, T, L)`.
  Keys and circlips are DIN by default like the library parts (`std="CSN"`: the book); never mix the two in one joint.
  Table values win over generic gaps; a size not in a table raises NotInTable (pick a standard size).
  All columns, sources and known misprints: cadtools.strojtab.full, `python -m cadtools.strojtab.validate`.
- Library parts preserve standard geometry and thread lengths. Screw threads use a smooth cylinder at the
  nominal diameter. Call `apply_colors(assy)` before export to apply family colours, seals, inserts and
  balls. Threads need no colours: the viewer draws the helix on the marked faces (rule 10).
- Conventions in full (files, variants, assemblies, parts.json, parameters, what not to build): `docs/conventions.md`.

## Growing the library
- A family belongs in the library only when it is standardised or a real maker's catalogue part, used widely, with a
  source for its sizes; a part of one project stays in that project (a shape repeated in one model is not a
  candidate until a second model uses it). Prefer more sizes in a standard family over a new family.
- After an export the hook may report `[library] candidate '<title>' ...`: parts the library lacks (profiles,
  rails, hinges, springs...) or a custom shape used in 2 models. If it qualifies by the rule above, ask the user ONCE,
  in one short question, whether to create that library family; then `cad4ai lib accept "<id>"` (writes a skeleton
  ~/.CAD4Ai/library/families/<id>.py) or `cad4ai lib dismiss "<id>"`. Do not ask again for the same id.
- Filling a family: put the sizes the user uses into FAMILY["rows"] with the real source of the values
  (catalogue, drawing; status "unverified" until checked), write dims() and part() in the library
  convention (main axis local +Z, bottom at Z=0). It is then found by place()/part()/std info and listed
  in the viewer's Settings -> Libraries tab. `cad4ai lib families` lists own families.
