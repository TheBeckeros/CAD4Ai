"""Pera těsná (ČSN 02 2562, kniha str. 467) a pera Woodruffova (ČSN 30 1385, str. 469).

Pera těsná (parallel keys): for shaft d in (lo, hi]:
  b x h key section, f key edge chamfer, l length range,
  t shaft keyseat depth, t1 hub keyway depth (from the hub bore), R1 keyseat bottom radius.
  Book nominal: t + t1 = h exactly; the real top clearance comes from the depth tolerances
  (t +0.1/+0.2, t1 +0.1..+0.4). Modelling: key touches both side walls (width = b), top face touches the hub
  keyway bottom at nominal; no interference.
  Key ends rounded R = b/2 (form shown in the book). Widths e7/h9, keyseat P9 (not modelled).
"""
from ._core import Src, in_range, NotInTable

SRC = Src("Pera těsná", "ČSN 02 2562", 467)
SRC_WR = Src("Pera Woodruffova", "ČSN 30 1385", 469)

# (d_lo, d_hi, b, h, f, l_min, l_max, t, t1, R1)
PARALLEL = [
    (6, 8, 2, 2, 0.25, 8, 20, 1.1, 0.9, 0.2),
    (8, 10, 3, 3, 0.25, 8, 36, 1.7, 1.3, 0.2),
    (10, 12, 4, 4, 0.5, 10, 45, 2.4, 1.6, 0.4),
    (12, 17, 5, 5, 0.5, 12, 56, 2.9, 2.1, 0.4),
    (17, 22, 6, 6, 0.5, 16, 70, 3.5, 2.5, 0.4),
    (22, 30, 8, 7, 0.5, 20, 90, 4.1, 2.9, 0.4),
    (30, 38, 10, 8, 0.7, 25, 110, 4.7, 3.3, 0.6),
    (38, 44, 12, 8, 0.7, 32, 110, 4.9, 3.1, 0.6),
    (44, 50, 14, 9, 0.7, 40, 140, 5.5, 3.5, 0.6),
    (50, 58, 16, 10, 0.7, 45, 180, 6.2, 3.8, 0.6),
    (58, 65, 18, 11, 0.7, 50, 200, 6.8, 4.2, 0.6),
    (65, 75, 20, 12, 0.7, 56, 220, 7.4, 4.6, 0.6),
    (75, 85, 22, 14, 0.7, 63, 250, 8.5, 5.5, 0.6),
    (85, 95, 25, 14, 0.7, 70, 280, 8.7, 5.5, 0.6),
    (95, 110, 28, 16, 1.2, 80, 315, 9.9, 6.1, 1.0),
]
LENGTHS = [8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32, 36, 40, 45, 50, 56, 63, 70, 80, 90, 100, 110, 125, 140,
           160, 180, 200, 220, 250, 280, 315, 355, 400]

FIXES = {
    "22x14 t1": "kniha: t = 8,5, t1 = 5,3 -> t + t1 = 13,8 < h = 14 (pero by zasahovalo do náboje); "
                "t1 zvýšeno na 5,5 (v toleranci t1 +0,2..+0,4 z knihy, shodně s perem 25x14)",
    "LENGTHS 56": "řada délek ve skenu: '... 40, 45, 50, 63, 70 ...'; 56 doplněno (tabulka sama používá l_min = 56 u pera 20x12)",
}
UNCERTAIN = ["f a R1 jsou ze sloučených buněk (řádky 6-10: 0,25/0,2; 10-30: 0,5/0,4; 30-95: 0,7/0,6; 95-110: 1,2/1,0)"]


def parallel(d):
    r = in_range(PARALLEL, d, "Pero těsné, průměr hřídele")
    lo, hi, b, h, f, lmin, lmax, t, t1, R1 = r
    return dict(d=d, d_range=(lo, hi), b=b, h=h, f=f, l_min=lmin, l_max=lmax, t=t, t1=t1, R1=R1,
                lengths=[L for L in LENGTHS if lmin <= L <= lmax], src=repr(SRC))


def key_length(d, wanted):
    """Largest standard length <= wanted within the key's range (fails if even l_min does not fit)."""
    k = parallel(d)
    ok = [L for L in k["lengths"] if L <= wanted + 1e-9]
    if not ok:
        raise NotInTable(f"pero {k['b']}x{k['h']}: nejkratší délka {k['l_min']} > {wanted}")
    return ok[-1]


# Woodruff: (d_lo, d_hi, b, f, c_add, [(h, D, l, a_sub), ...]); shaft depth t = a_sub, hub depth t1 = c_add
WOODRUFF = [
    (10, 12, 3, 0.2, 1.1, [(3.7, 10, 9.66, 2.7), (5, 13, 12.65, 4), (6.5, 16, 15.72, 5.5)]),
    (12, 17, 4, 0.2, 1.7, [(5, 13, 12.65, 3.5), (6.5, 16, 15.72, 5), (7.5, 19, 18.67, 6)]),
    (17, 22, 5, 0.4, 2.2, [(6.5, 16, 15.72, 4.5), (7.5, 19, 18.67, 5.5), (9, 22, 21.63, 7)]),
    (22, 30, 6, 0.4, 2.7, [(9, 22, 21.63, 6.5), (10, 25, 24.49, 7.5), (11, 28, 27.35, 8.5), (13, 32, 31.43, 10.5)]),
    (30, 38, 8, 0.4, 3.2, [(11, 28, 27.85, 8), (13, 32, 31.43, 10), (15, 38, 37.15, 12), (16, 45, 43.08, 13)]),
    (38, 44, 10, 0.6, 3.2, [(16, 45, 43.08, 13), (19, 65, 59.13, 16), (24, 80, 73.32, 21)]),
    (44, 50, 12, 0.6, 3.2, [(19, 65, 59.13, 16), (24, 80, 73.32, 21)]),
]


def woodruff(d, h=None):
    lo, hi, b, f, c_add, rows = in_range(WOODRUFF, d, "Pero Woodruffovo, průměr hřídele")
    pick = rows[0] if h is None else next((r for r in rows if abs(r[0] - h) < 1e-9), None)
    if pick is None:
        raise NotInTable(f"Woodruff b={b}: h={h} není; možné {[r[0] for r in rows]}")
    hh, D, l, t = pick
    return dict(d=d, b=b, h=hh, D=D, l=l, f=f, t=t, t1=c_add, options=[r[0] for r in rows], src=repr(SRC_WR))
