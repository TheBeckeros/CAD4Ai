"""Další šrouby, matice a podložky (kniha str. 412-443) + jmenovité délky šroubů (str. 420).

  screw_lengths   ČSN ISO 888 (str. 420): nominal screw lengths (bracketed = avoid), thread length b = 2d+6/12/25
  cheese_head     ISO 1207 slotted cheese head (str. 413): D, k, n, t
  small_cyl_head  ČSN 02 1130 small cylinder head (str. 412): D, k
  pan_head        ČSN 02 1146 round head (str. 415): D, k, b
  stud            ČSN 02 1174/1176/1178 studs (str. 418): b (l<=150 / >150), e (screw-in end) for steel / cast iron / Al
  castle_nut      ČSN 02 1411 (str. 429): D1 crown, e, h total, m thread height, n slot, s, cotter pin
  lock_nut        ISO 7040 nylon insert (str. 434): m1 max (total height), m2, e, s
  tab_washer      ČSN 02 1753 with nose (str. 442): d, D, f, l, h, t, d2/h2 hole for the nose in the part
"""
from ._core import Src, exact, NotInTable

SRC_LEN = Src("Jmenovité délky pro šrouby", "ČSN ISO 888", 420)
SRC_CH = Src("Šrouby s válcovou hlavou", "ISO 1207", 413)
SRC_SCH = Src("Šrouby s malou válcovou hlavou", "ČSN 02 1130", 412)
SRC_PAN = Src("Šrouby s půlkulovou hlavou", "ČSN 02 1146", 415)
SRC_STUD = Src("Závrtné šrouby", "ČSN 02 1174/1176/1178", 418)
SRC_CN = Src("Korunové matice", "ČSN 02 1411", 429)
SRC_LN = Src("Samojistné šestihranné matice", "ISO 7040", 434)
SRC_TW = Src("Pojistné podložky s nosem", "ČSN 02 1753", 442)

SCREW_LENGTHS = [2, 2.5, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 25, 28, 30, 32, 35, 38, 40, 45, 50,
                 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 105, 110, 115, 120, 125, 130, 140, 150, 160, 170, 180,
                 190, 200, 220, 240, 260, 280, 300] + list(range(320, 501, 20))
SCREW_LENGTHS_AVOID = [7, 9, 11, 18, 22, 28, 32, 38, 95, 105, 115, 125]

# ISO 1207: d: (P, D max, k max, n nominal, t min, b min)
CHEESE = {1.6: (0.35, 3.00, 1.10, 0.4, 0.45, 25), 2: (0.40, 3.80, 1.40, 0.5, 0.60, 25), 2.5: (0.45, 4.50, 1.80, 0.6, 0.70, 25),
          3: (0.50, 5.50, 2.00, 0.8, 0.85, 25), 3.5: (0.60, 6.00, 2.40, 1.0, 1.00, 38), 4: (0.70, 7.00, 2.60, 1.2, 1.10, 38),
          5: (0.80, 8.50, 3.30, 1.2, 1.30, 38), 6: (1.00, 10.00, 3.90, 1.6, 1.60, 38), 8: (1.25, 13.00, 5.00, 2.0, 2.00, 38),
          10: (1.50, 16.00, 6.00, 2.5, 2.40, 38)}
# ČSN 02 1130: d: (D, k, l_min, l_max)
SMALL_CYL = {2.5: (3.5, 1.6, 5, 10), 3: (4.0, 1.8, 6, 12), 3.5: (4.5, 2.0, 7, 14), 4: (5.5, 2.4, 8, 16), 5: (6.5, 2.7, 9, 18)}
# ČSN 02 1146: d: (D, k, b)
PAN = {3: (5.0, 2.5, 12), 4: (7.0, 3.5, 14), 5: (8.5, 4.2, 16), 6: (10.0, 5.0, 18)}
# studs: d: (b<=150, b>150 or None, e steel, e cast iron, e Al or None)
STUD = {3: (12, None, 3, 4.0, 6), 4: (14, None, 4, 5.0, 8), 5: (16, None, 5, 6.5, 10), 6: (18, None, 6, 7.5, 12),
        8: (22, None, 8, 10, 16), 10: (26, 36, 10, 12, 20), 12: (30, 36, 12, 15, 24), 14: (34, 40, 14, 18, 28),
        16: (38, 44, 16, 20, 32), 18: (42, 48, 18, 22, 36), 20: (46, 52, 20, 25, 40), 22: (50, 56, 22, 28, 44),
        24: (54, 60, 24, 30, 48), 27: (60, 66, 27, 35, None), 30: (66, 72, 30, 38, None), 33: (72, 78, 33, 42, None),
        36: (78, 84, 36, 45, None), 39: (84, 90, 39, 50, None), 42: (90, 96, 42, 52, None), 45: (96, 102, 45, 58, None),
        48: (102, 108, 48, 60, None), 52: (110, 116, 52, 65, None)}
STUD_LENGTHS = [12, 14, 16, 18, 20, 22, 25, 28, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 110]
# castle nut: d: (D1 or None, e, h, m, n, s, cotter (d0, l))
CASTLE = {4: (None, 7.74, 5, 3.2, 1.2, 7, (1, 10)), 5: (None, 8.87, 6, 4, 1.4, 8, (1.2, 12)),
          6: (None, 11.05, 7.5, 5, 2, 10, (1.6, 14)), 8: (None, 14.38, 9.5, 6.5, 2.5, 13, (2, 18)),
          10: (None, 17.77, 12, 8, 2.8, 16, (2.5, 22)), 12: (17, 20.03, 15, 10, 3.5, 18, (3.2, 25)),
          14: (19, 23.36, 16, 11, 3.5, 21, (3.2, 28)), 16: (22, 26.75, 19, 13, 4.5, 24, (4, 32)),
          18: (25, 30.14, 21, 15, 4.5, 27, (4, 36)), 20: (28, 33.53, 22, 16, 4.5, 30, (4, 40)),
          22: (32, 37.98, 26, 18, 5.5, 34, (5, 40)), 24: (34, 39.98, 27, 19, 5.5, 36, (5, 45)),
          27: (38, 45.63, 30, 22, 5.5, 41, (5, 50)), 30: (42, 51.28, 33, 24, 7, 46, (6.3, 56)),
          33: (46, 55.80, 35, 26, 7, 50, (6.3, 63))}
# lock nut ISO 7040: d: (e or None, m1 max, m2 min, s)
LOCK = {4: (None, 6.00, 2.32, 7), 5: (None, 6.80, 3.52, 8), 6: (None, 8.00, 3.92, 10), 8: (None, 9.50, 5.15, 13),
        10: (17.77, 11.90, 6.43, 16), 12: (20.03, 14.90, 8.30, 18), 14: (23.36, 17.00, 9.68, 21),
        16: (26.75, 19.10, 11.28, 24), 20: (32.95, 22.80, 13.52, 30), 24: (39.55, 27.10, 16.16, 36)}
# tab washer with nose: screw d: (d hole, D, f, l, h, t, d2, h2)
TAB = {4: (4.3, 14, 2.5, 5.5, 2.1, 0.3, 3, 2.5), 5: (5.3, 17, 3.5, 7, 2.5, 0.5, 4, 3), 6: (6.4, 18, 3.5, 7.5, 2.5, 0.5, 4, 3),
       8: (8.4, 22, 3.5, 9, 3.6, 0.8, 4, 4), 10: (10.5, 26, 4.5, 10, 4.6, 0.8, 5, 5), 12: (13, 30, 4.5, 12, 5, 1, 5, 6),
       14: (15, 32, 4.5, 13, 5, 1, 5, 6), 16: (17, 36, 5.5, 15, 5, 1, 6, 6), 18: (19, 40, 6, 17, 5, 1, 7, 6),
       20: (21, 42, 6, 18, 5, 1, 7, 6), 22: (23, 46, 7, 20, 5, 1, 8, 6), 24: (25, 50, 7, 21, 6, 1, 8, 7),
       27: (28, 58, 8, 23, 9, 1.5, 9, 10)}


def _md(size):
    from .threads import parse
    return parse(size)[0]


def thread_length(d, l):
    """General-purpose thread length b (ČSN ISO 888)."""
    return 2 * d + (6 if l <= 125 else (12 if l <= 200 else 25))


def screw_length(wanted, allow_avoid=False):
    """Largest standard length <= wanted."""
    ok = [L for L in SCREW_LENGTHS if L <= wanted + 1e-9 and (allow_avoid or L not in SCREW_LENGTHS_AVOID)]
    if not ok:
        raise NotInTable(f"délka šroubu {wanted}: nejkratší {SCREW_LENGTHS[0]}")
    return ok[-1]


def cheese_head(size):
    d = _md(size)
    P, D, k, n, t, b = exact(CHEESE, d, "Šroub s válcovou hlavou ISO 1207")
    return dict(d=d, dk=D, k=k, n=n, t=t, b=b, src=repr(SRC_CH))


def small_cyl_head(size):
    d = _md(size)
    D, k, lmin, lmax = exact(SMALL_CYL, d, "Šroub s malou válcovou hlavou")
    return dict(d=d, dk=D, k=k, l_range=(lmin, lmax), src=repr(SRC_SCH))


def pan_head(size):
    d = _md(size)
    D, k, b = exact(PAN, d, "Šroub s půlkulovou hlavou")
    return dict(d=d, dk=D, k=k, b=b, src=repr(SRC_PAN))


def stud(size, material="steel", length=None):
    d = _md(size)
    b1, b2, es, ec, ea = exact(STUD, d, "Závrtný šroub")
    e = {"steel": es, "ocel": es, "cast_iron": ec, "litina": ec, "aluminium": ea, "hlinik": ea}[material]
    if e is None:
        raise NotInTable(f"závrtný šroub M{d} do hliníku není")
    b = b2 if (length and length > 150 and b2) else b1
    return dict(d=d, e=e, b=b, material=material, lengths=STUD_LENGTHS, std={"steel": "ČSN 02 1174", "cast_iron": "ČSN 02 1176",
                "aluminium": "ČSN 02 1178"}.get(material, ""), src=repr(SRC_STUD))


def castle_nut(size):
    d = _md(size)
    D1, e, h, m, n, s, cot = exact(CASTLE, d, "Korunová matice")
    return dict(d=d, D1=D1, e_min=e, h=h, m=m, n=n, s=s, cotter=cot, src=repr(SRC_CN))


def lock_nut(size):
    d = _md(size)
    e, m1, m2, s = exact(LOCK, d, "Samojistná matice ISO 7040")
    return dict(d=d, e_min=e, m=m1, m2=m2, s=s, src=repr(SRC_LN))


def tab_washer(size):
    d = _md(size)
    dh, D, f, l, h, t, d2, h2 = exact(TAB, d, "Pojistná podložka s nosem")
    return dict(d=d, d1=dh, D=D, f=f, l=l, h=h, t=t, nose_hole_d=d2, nose_hole_depth=h2, src=repr(SRC_TW))
