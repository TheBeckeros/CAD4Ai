"""One source of truth: the library (cadtools.std, used by place / cut) and the engineering tables (cadtools.strojtab)
give the same sizes wherever both have a size: washers ISO 7089, nuts ISO 4032, shaft circlip grooves DIN 471,
clearance holes and counterbores for socket screws. The tables are the book (Leinveber, Vavra; ČSN / DIN) and win.
Run: python tests/test_library_tables.py"""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
from cadtools import std  # noqa: E402
from cadtools.strojtab import light as st  # noqa: E402

bad = []


def same(a, b):
    return abs(float(a) - float(b)) < 1e-6


for m, (d1, d2, h) in std.ISO7089.items():
    try:
        t = st.washer(m)
    except Exception:  # noqa: BLE001 - a size only the library has
        continue
    if not (same(t.d1, d1) and same(t.d2, d2) and same(t.h, h)):
        bad.append(f"washer {m}: library {d1} x {d2} x {h}, table {t.d1} x {t.d2} x {t.h}")
for m, (s, mm) in std.ISO4032.items():
    try:
        t = st.nut(m)
    except Exception:  # noqa: BLE001
        continue
    if not (same(t.s, s) and same(t.m, mm)):
        bad.append(f"nut {m}: library s {s} m {mm}, table s {t.s} m {t.m}")
for d, (gd, gw) in std.DIN471.items():
    try:
        t = st.circlip(d, std="DIN")
    except Exception:  # noqa: BLE001
        continue
    if not (same(t.groove_d, gd) and same(t.groove_w, gw)):
        bad.append(f"circlip groove {d}: library {gd} x {gw}, table {t.groove_d} x {t.groove_w}")
for m in std.THREAD:
    try:
        t = st.screw_hole(m, "socket")
    except Exception:  # noqa: BLE001
        continue
    h = std.hole(m, "all")
    if not same(t.hole_d, h["clearance"]):
        bad.append(f"clearance {m}: library {h['clearance']}, table {t.hole_d}")
    if h.get("cbore_d") and not (same(t.cb_d, h["cbore_d"]) and same(t.cb_depth, h["cbore_depth"])):
        bad.append(f"counterbore {m}: library {h['cbore_d']} / {h['cbore_depth']}, table {t.cb_d} / {t.cb_depth}")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK library and tables agree")
