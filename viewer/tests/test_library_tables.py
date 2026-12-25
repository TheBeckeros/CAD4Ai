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

# every bearing both have (audit 2026-12-25: 73xx had the sizes of 72xx, 23xx the widths of 63xx, 30202 those of 30302)
from cadtools import famreg, lib_shaft  # noqa: E402
n = 0
for series in ("60", "62", "63", "72", "73", "12", "13", "22", "23", "NU2", "NU3", "NU22", "NJ2", "NJ3", "N2", "N3", "302", "303", "322"):
    for k in range(21):
        code = f"{series}{k:02d}"
        try:
            d, t = famreg.lookup(code)[1], st.bearing(code)
        except Exception:  # noqa: BLE001 - only one of them has it
            continue
        n += 1
        if (d["d"], d["D"], d["B"]) != (t.d, t.D, t.B):
            bad.append(f"bearing {code}: library {d['d']} x {d['D']} x {d['B']}, table {t.d} x {t.D} x {t.B}")
if n < 280:
    bad.append(f"only {n} bearings compared")
if famreg.lookup("30202")[1]["D"] != 35:
    bad.append("30202 is 15 x 35 x 11.75 (NSK)")
# keys and circlips: the tables give the library's standard by default, for every size of the library
for (b, h), (t1, t2, lo, hi) in lib_shaft.KEYS.items():
    k = st.key(hi)
    if (k.b, k.h, k.t, k.t1) != (b, h, t1, t2):
        bad.append(f"key {b}x{h}: library {t1} / {t2}, table {k.t} / {k.t1}")
for tab, bore in ((lib_shaft.D471, False), (lib_shaft.D472, True)):
    for d, (g, m, s, a) in tab.items():
        c = st.circlip(d, bore)
        if (c.groove_d, c.groove_w, c.ring_s) != (g, m, s):
            bad.append(f"circlip {d}: library {g} x {m}, table {c.groove_d} x {c.groove_w}")

# a typo in any table is noticed (strojtab/lock.py)
from cadtools.strojtab import lock  # noqa: E402
from cadtools.strojtab.full import profiles  # noqa: E402
if lock.changed():
    bad.append(f"tables changed since they were accepted: {lock.changed()}")
row = profiles.BAR_FLAT[100]
profiles.BAR_FLAT[100] = [21 if x == 12 else x for x in row]
if not any("BAR_FLAT" in x for x in lock.changed()):
    bad.append("a 21 typed for a 12 in the flats is not noticed")
profiles.BAR_FLAT[100] = row

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK library and tables agree")
