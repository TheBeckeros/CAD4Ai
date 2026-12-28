"""Standard first (design rule 21): custom parts are compared by SHAPE with the library and the tables, and the nearest
standard code is named; library parts and parts with a "custom_reason" are left alone.
Run: python tests/test_standard.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai-std-")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
import cadquery as cq  # noqa: E402
import cadtools  # noqa: E402,F401
from cadtools import native, standard  # noqa: E402
from cadtools.parts import place  # noqa: E402

bad = []
d = tempfile.mkdtemp(prefix="std-")
a = cq.Assembly()
a.add(cq.Workplane().circle(7.5).circle(4.25).extrude(1.2), name="SPACER_1")                      # 8.5 x 15 x 1.2
from cadtools.shaft import shaft as _shaft  # noqa: E402
two = _shaft([("hub", 15, 34), ("d", 20, 3), ("hub", 25, 30), ("d", 32, 20)])      # two keyseats on two steps, each right for its own diameter
from cadtools import standard as _st  # noqa: E402
assert sorted(k[:2] for k in _st._keyseats(two.body.val().wrapped)) == [(15, 5), (25, 8)] and not _st._keyseat_findings("S", two.body.val().wrapped), _st._keyseats(two.body.val().wrapped)
a.add(cq.Workplane().circle(3).extrude(30).translate((40, 0, 0)), name="ROD_X")                 # d6 x 30 pin
a.add(cq.Workplane().polygon(6, 13 / 0.8660254).circle(3.4).extrude(6.5).translate((80, 0, 0)), name="HEXPART")
a.add(cq.Workplane().box(100, 60, 3.7).translate((0, 100, 0)), name="DESKA")                    # 3.7: no ČSN sheet
a.add(place("ISO 7089 M8", at=(150, 0, 0)), name="PODLOZKA_M8")                                 # from the library
a.add(cq.Workplane().circle(9).circle(5.1).extrude(2).translate((200, 0, 0)), name="SPECIAL_RING")
a.add(cq.Workplane().box(80, 40, 30).translate((0, 200, 0)), name="BLOCK")                        # a block: no finding
a.add(cq.Workplane().circle(28).circle(25.5).extrude(1.5).translate((300, 0, 0)), name="SEAL_RING")  # 51 x 56: no washer
m = native.save(a, os.path.join(d, "std.cad4ai"))
with open(os.path.join(d, "std.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": {"SPECIAL_RING": {"custom_reason": "seal carrier of the customer's pump"},
                         "DESKA": {"material": "S235"}, "BLOCK": {"material": "OSB"},
                         "PODLOZKA_M8": {"type": "fastener", "standard": "ISO 7089 M8"}}}, f)

r = standard.check(m)
by = {x["part"]: x for x in r["findings"]}
want = {"SPACER_1": "ISO 7089 M8", "ROD_X": "ISO 2338 6", "HEXPART": "ISO 4032 M8", "DESKA": "sheet"}
for part, code in want.items():
    if part not in by or code not in by[part]["standard"]:
        bad.append(f"{part}: expected a finding naming {code!r}, got {by.get(part)}")
for part in ("PODLOZKA_M8", "SPECIAL_RING", "BLOCK", "SEAL_RING"):
    if part in by:
        bad.append(f"{part} must be left alone: {by[part]}")
if "SPACER_1" in by and "8.4" not in by["SPACER_1"]["text"]:
    bad.append(f"the finding does not give the standard sizes: {by['SPACER_1']['text']}")

# features by the engineering tables: a circlip groove typed from memory on a shaft is named with the table values
def shaft_with_groove(gd, gw, name, x):
    s = cq.Workplane().circle(10).extrude(100)
    ring = cq.Workplane().workplane(offset=50).circle(11).circle(gd / 2).extrude(gw)
    return s.cut(ring).translate((x, 300, 0))


b = cq.Assembly()
b.add(shaft_with_groove(18.6, 1.0, "W", 0), name="SHAFT_WRONG")
b.add(shaft_with_groove(19.0, 1.3, "R", 60), name="SHAFT_RIGHT")
m2 = native.save(b, os.path.join(d, "grooves.cad4ai"))
g = {x["part"]: x for x in standard.check(m2)["findings"]}
if "SHAFT_WRONG" not in g or "19" not in g["SHAFT_WRONG"]["text"] or "1.3" not in g["SHAFT_WRONG"]["text"]:
    bad.append(f"a circlip groove 18.6 x 1.0 on a 20 mm shaft is not named with the table 19.0 x 1.3: {g.get('SHAFT_WRONG')}")
if "SHAFT_RIGHT" in g:
    bad.append(f"a groove made by the table was reported: {g['SHAFT_RIGHT']}")

# one source of truth: a groove cut with the LIBRARY tool is never reported as wrong by the TABLE check
from cadtools.parts import cut  # noqa: E402
c = cq.Assembly()
for k, dd in enumerate((12, 20, 25, 30, 40)):
    sh = cq.Workplane().circle(dd / 2).extrude(120)
    sh = cut(sh, f"DIN 471 {dd}", "groove", at=(0, 0, 60))
    c.add(sh.translate((k * 80, 500, 0)), name=f"LIBSHAFT_{dd}")
m3 = native.save(c, os.path.join(d, "libgrooves.cad4ai"))
lg = [x["text"] for x in standard.check(m3)["findings"]]
if lg:
    bad.append("grooves cut with the library tool disagree with the table check:\n    " + "\n    ".join(lg))

# keyseats, undercuts and bearing seats by the tables
from cadtools.strojtab import light as st  # noqa: E402
e = cq.Assembly()
k_ok = cq.Workplane().circle(15).extrude(100).cut(st.keyseat_cutter(30, 40, 30))
k_bad = cq.Workplane().circle(15).extrude(100).cut(cq.Workplane().box(8, 12, 40).translate((0, 15 + 6 - 5.0, 50)))
e.add(k_ok.translate((0, 700, 0)), name="KEY_OK")
e.add(k_bad.translate((60, 700, 0)), name="KEY_BAD")
step_shaft = cq.Workplane().circle(20).extrude(40).faces(">Z").workplane().circle(15).extrude(60)   # shoulder at z 40
u_ok = step_shaft.cut(st.undercut_cutter(30, 40, toward=1))
u_bad = step_shaft.cut(cq.Workplane().workplane(offset=40).circle(16).circle(14.2).extrude(1.5))
e.add(u_ok.translate((120, 700, 0)), name="UNDERCUT_OK")
e.add(u_bad.translate((180, 700, 0)), name="UNDERCUT_BAD")
for k, sd in enumerate((22, 26)):
    x = 240 + k * 80
    sh = cq.Workplane().circle(sd / 2).extrude(50).faces(">Z").workplane().circle(10).extrude(40)
    e.add(sh.translate((x, 700, 0)), name=f"SHAFT_SH{sd}")
    e.add(place("6204-2RS", at=(x, 700, 50)), name=f"BRG_{sd}")
piston = cq.Workplane().circle(28).extrude(60).cut(cq.Workplane().box(21, 30, 20).translate((0, 28, 30)))
e.add(piston.translate((400, 700, 0)), name="PISTON_LIKE")   # a short part with a pocket: no keyseat (crank PIST)
m4 = native.save(e, os.path.join(d, "features.cad4ai"))
with open(os.path.join(d, "features.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": {"BRG_22": {"type": "bearing", "standard": "6204-2RS"},
                         "BRG_26": {"type": "bearing", "standard": "6204-2RS"}}}, f)
ff = {}
for x in standard.check(m4)["findings"]:
    ff.setdefault(x["part"], []).append(x)
for part, word in (("KEY_BAD", "key"), ("UNDERCUT_BAD", "undercut"), ("SHAFT_SH22", "26")):
    if part not in ff or not any(word in x["text"] for x in ff[part]):
        bad.append(f"{part}: expected a finding with {word!r}: {ff.get(part)}")
for part in ("KEY_OK", "UNDERCUT_OK", "SHAFT_SH26", "PISTON_LIKE"):
    if part in ff:
        bad.append(f"{part} is made by the table and must not be reported: {ff[part]}")
if any("circlip" in x["text"] for x in ff.get("UNDERCUT_BAD", []) + ff.get("UNDERCUT_OK", [])):
    bad.append("an undercut was read as a circlip groove")

# every keyseat and groove of the library's own tools is right (audit 2026-12-25: 26 of 30 keyseats were called wrong by the
# other standard, and the advice was the same tool); a bore with its running clearance is still judged
from cadtools import lib_shaft as LS  # noqa: E402
g = cq.Assembly()
for k, ((b, h), (t1, t2, lo, hi)) in enumerate(LS.KEYS.items()):
    g.add(cut(cq.Workplane().circle(hi / 2).extrude(6 * hi), f"DIN 6885 A {b}x{h}x{4 * b}", "shaft", at=(hi / 2 - t1, 0, 3 * hi),
              up=(1, 0, 0)).translate((k * 300, 0, 0)), name=f"KEYED_{hi}")
for k, dd in enumerate((8, 65, 70)):
    g.add(cut(cq.Workplane().circle(dd / 2).extrude(200), f"DIN 471 {dd}", "groove", at=(0, 0, 15)).translate((k * 300, 900, 0)), name=f"RINGED_{dd}")
m5 = native.save(g, os.path.join(d, "libkeys.cad4ai"))
lk = [x["text"] for x in standard.check(m5)["findings"]]
if lk:
    bad.append("features cut with the library's tools are reported:\n    " + "\n    ".join(lk))


def bored(groove_d, z):
    b = cq.Workplane().circle(20).circle(10.015).extrude(40)
    return b.cut(cq.Workplane().workplane(offset=z).circle(groove_d / 2).circle(9).extrude(1.1))


q = cq.Assembly()
q.add(bored(21.0, 5), name="BORE_OK")
q.add(bored(20.7, 5).translate((60, 0, 0)), name="BORE_BAD")
q.add(bored(20.7, 19.45).translate((120, 0, 0)), name="OIL_GROOVE")           # in the middle of a bush
q.add(cq.Workplane().circle(4).extrude(900).translate((180, 0, 0)), name="ROD_LONG")
q.add(cq.Workplane().circle(4).extrude(60).translate((200, 0, 0)), name="KABEL_1")
seat = cq.Workplane().circle(12.3).extrude(60).translate((300, 0, 0))
q.add(seat, name="THIN_SHAFT")
q.add(place("6205-2RS", at=(300, 0, 20)), name="BRG_6205")
flange = cq.Workplane().box(80, 80, 10).faces(">Z").workplane().rect(60, 60, forConstruction=True).vertices().hole(6.6)
q.add(flange.translate((450, 0, 0)), name="FLANGE_EMPTY")
q.add(flange.translate((600, 0, 0)), name="FLANGE_SCREWED")
for x in (-30, 30):
    q.add(place("ISO 4762 M6x20", at=(600 + x, 30, 5)), name=f"SCR_M6x20_{x}")
m6 = native.save(q, os.path.join(d, "seats.cad4ai"))
with open(os.path.join(d, "seats.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": {"BRG_6205": {"type": "bearing", "standard": "6205-2RS"}, "SCR_": {"type": "fastener", "standard": "ISO 4762 M6x20"}}}, f)
s6 = {}
for x in standard.check(m6)["findings"]:
    s6.setdefault(x["part"], []).append(x["text"])
for part, word in (("BORE_BAD", "21 x 1.1"), ("THIN_SHAFT", "needs d25"), ("FLANGE_EMPTY", "4 holes d6.6")):
    if not any(word in t for t in s6.get(part, [])):
        bad.append(f"{part}: expected a finding with {word!r}: {s6.get(part)}")
for part in ("BORE_OK", "OIL_GROOVE", "ROD_LONG", "KABEL_1", "FLANGE_SCREWED"):
    if part in s6:
        bad.append(f"{part} must be left alone: {s6[part]}")

# a library part in a length nobody sells; a sheet of 1.2 mm is an ordinary one
q = cq.Assembly()
codes = {"SCR_ODD_1": "ISO 4762 M8x33", "SCR_ODD_2": "ISO 4762 M8x33", "SCR_OK": "ISO 4762 M8x30", "KEY_ODD": "DIN 6885 A 8x7x41", "PIN_ODD": "ISO 2338 8x33",
         "SHOULDER_OK": "ISO 7379 10x40", "ROD_OK": "DIN 976 M8x133", "EYE_OK": "DIN 580 M12", "SCR_CUT": "ISO 4017 M8x33"}
for k, (name, code) in enumerate(codes.items()):
    q.add(place(code, at=(40 * k, 0, 0)), name=name)
q.add(cq.Workplane().box(100, 60, 1.2).translate((0, 200, 0)), name="PLECH_12")
m7 = native.save(q, os.path.join(d, "lengths.cad4ai"))
with open(os.path.join(d, "lengths.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": {**{n: {"standard": c} for n, c in codes.items()}, "SCR_CUT": {"standard": "ISO 4017 M8x33", "custom_reason": "cut to length"},
                         "PLECH_12": {"material": "S235"}}}, f)
s7 = {x["part"]: x for x in standard.check(m7)["findings"]}
if set(s7) != {"SCR_ODD_1", "KEY_ODD", "PIN_ODD"} or "32 or 35 mm" not in s7["SCR_ODD_1"]["text"] or "1 more" not in s7["SCR_ODD_1"]["text"]:
    bad.append(f"lengths nobody sells: {[x['text'] for x in s7.values()]}")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK custom parts are compared with the standard ones")
