"""Mass from materials: a stated material the density table does not know is reported, never silently steel (a cardboard
box once weighed 107 kg), and common packaging, board and building materials are in the table.
Run: python tests/test_mass.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
os.environ.setdefault("CAD4AI_HOME", tempfile.mkdtemp(prefix="cad4ai-mass-"))
sys.path.insert(0, HERE)
from cadtools import core  # noqa: E402

bad = []


def check(cond, msg):
    if not cond:
        bad.append(msg)


for mat, lo, hi in (("karton", 0.5, 0.9), ("vlnitá lepenka", 0.08, 0.3), ("MDF", 0.6, 0.85), ("překližka", 0.5, 0.75),
                    ("OSB", 0.55, 0.7), ("sklo", 2.4, 2.6), ("beton C25/30", 2.2, 2.5), ("EPS", 0.01, 0.05),
                    ("EN-GJL-250", 7.1, 7.3),
                    ("pórobeton P2-400", 0.35, 0.7), ("Ytong", 0.35, 0.7), ("železobeton", 2.4, 2.6), ("štěrk 16/32", 1.5, 2.0),
                    ("minerální vata", 0.02, 0.2), ("sádrokarton", 0.6, 1.0), ("PVC", 1.3, 1.5), ("EPDM", 1.1, 1.3)):
    d, known = core.density_info(mat)
    check(known and lo <= d <= hi, f"{mat}: density {d} known={known}, expected {lo}..{hi}")
d, known = core.density_info("unobtainium 42")
check(not known and d == 7.85, f"an unknown material must be reported as unknown: {d} {known}")
check(core.density_info("") == (7.85, True), "no material stated = the steel default, not a warning")
check(core.density_of("S235") == 7.85 and core.density_of("hliník 6082") == 2.70, "known densities changed")
for mat, want in (("AlMg3", 2.70), ("CuZn37", 8.96), ("TiAl6V4", 4.43), ("Al 6060", 2.70)):
    check(core.density_info(mat) == (want, True), f"an alloy name starting with a short key: {mat} -> {core.density_info(mat)}")

# mass_table names the parts whose stated material is unknown
import cadquery as cq  # noqa: E402
import cadtools  # noqa: E402,F401
d = tempfile.mkdtemp(prefix="mass-")
assy = cq.Assembly()
assy.add(cq.Workplane().box(100, 100, 100), name="BOX_A")
assy.add(cq.Workplane().box(10, 10, 10).translate((200, 0, 0)), name="BOX_B")
m = os.path.join(d, "m.cad4ai")
assy.export(m)
with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": {"BOX_A": {"material": "unobtainium"}, "BOX_B": {"material": "karton"}}}, f)
from cadtools import measure  # noqa: E402
t = measure.mass_table(m)
w = " ".join(t.get("warnings", []))
check("BOX_A" in w and "unobtainium" in w and "BOX_B" not in w, f"mass_table warnings: {t.get('warnings')}")
a = next(r for r in t["parts"] if r["part"] == "BOX_A")
check(a.get("density_unknown") is True, f"the row of an unknown material is not marked: {a}")

# volume of a freeform shell: OCCT's default integration read the remote-control shell 2.1 % low (31752 instead of
# 32427 mm3; adaptive integration eps 1e-6 and a fine mesh agree on 32427/32428). A box stays exact and fast.
import time  # noqa: E402
from cadtools import form as F  # noqa: E402
LEN, hw, ww, hh, N = 150.0, 23.0, 20.5, 11.0, 3.0
st = [F.St(0, .8 * ww, .78 * hh, N), F.St(.25 * LEN, hw, hh, N), F.St(.58 * LEN, ww, .96 * hh, N),
      F.St(.86 * LEN, .98 * hw, .98 * hh, N), F.St(LEN, .82 * hw, .8 * hh, N)]
solid = F.Loft(st, axis="x").solid
ends = [f for f in solid.Faces() if f.geomType() == "PLANE"]
solid, _ = F.soft_fillet(solid, [e for f in ends for e in f.Edges()], 5.0)
hollow = F.shell(solid, 2.0).solid
v = core.props(hollow.wrapped)[0]
check(abs(v - 32427) / 32427 < 0.003, f"freeform shell volume {v:.0f}, expected 32427 within 0.3 %")
t0 = time.perf_counter()
vb = core.props(cq.Workplane().box(10, 20, 30).val().wrapped)[0]
check(abs(vb - 6000) < 1e-6 and time.perf_counter() - t0 < 0.5, f"a box: {vb} in {time.perf_counter() - t0:.2f} s")

# the report after an export (what the hook shows) says it too
import subprocess  # noqa: E402
out = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cad4ai.py"), "after", m], capture_output=True, text=True,
                     encoding="utf-8", errors="replace").stdout
check("unobtainium" in out and "density table" in out, f"the after-export report does not name the unknown material:\n{out[-400:]}")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK mass from materials")
