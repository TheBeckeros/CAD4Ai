"""Kolíky, čepy, závlačky, pružné podložky (kniha str. 441, 445, 448-452).

  cyl_pin     ISO 2338 (str. 450): d, a ~ (end chamfer form A), c ~ (form B), l range. Hole = nominal d (fit not modelled).
  clevis      ISO 2340 without head / ISO 2341 with head (str. 448-449): d, d1 cotter-pin hole, c chamfer,
              le min (hole centre from the end), l range; head dk, k, R, e.
  spring_pin  ISO 8752 slotted (str. 452): nominal = hole diameter; d1 before mounting (larger), s wall, l range.
  cotter      ISO 1234 (str. 445): d0 nominal = hole; d max, a max, b, c max, which bolt / clevis it suits, v min.
  spring_washer ČSN 02 1740 (square) / 02 1741 (rectangular) (str. 441): d1, outer d2/d3, section, free height h1/h2.
"""
from ._core import Src, exact, NotInTable

SRC_CYL = Src("Válcové kolíky nezakalené", "ISO 2338", 450)
SRC_CLV = Src("Čepy bez hlavy / s hlavou", "ISO 2340 / ISO 2341", 448)
SRC_SPR = Src("Pružné kolíky se štěrbinou", "ISO 8752", 452)
SRC_COT = Src("Závlačky", "ISO 1234", 445)
SRC_SW = Src("Pružné podložky", "ČSN 02 1740 / 02 1741", 441)

# ISO 2338: d: (a, c, l_min, l_max)
CYL_PIN = {0.6: (0.08, 0.12, 2, 6), 0.8: (0.10, 0.16, 2, 8), 1.0: (0.12, 0.20, 4, 10), 1.2: (0.16, 0.25, 4, 12),
           1.5: (0.20, 0.30, 4, 16), 2.0: (0.25, 0.35, 6, 20), 2.5: (0.30, 0.40, 6, 24), 3.0: (0.40, 0.50, 8, 30),
           4.0: (0.50, 0.63, 8, 40), 5.0: (0.63, 0.80, 10, 50), 6.0: (0.80, 1.20, 12, 60), 8.0: (1.00, 1.60, 14, 80),
           10.0: (1.20, 2.00, 18, 95), 12.0: (1.60, 2.50, 22, 140), 16.0: (2.00, 3.00, 26, 180),
           20.0: (2.50, 3.50, 35, 200), 25.0: (3.00, 4.00, 50, 200), 30.0: (4.00, 5.00, 60, 200),
           40.0: (5.00, 6.30, 80, 200), 50.0: (6.30, 8.00, 95, 200)}
PIN_LENGTHS = [2, 3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 35, 40, 45, 50, 55, 60, 65, 70, 75,
               80, 85, 90, 95, 100, 120, 140, 160, 180, 200]
# ISO 2340/2341: d: (d1 cotter hole, c max, le min, l_min, l_max, dk, k, R, e)
CLEVIS = {3: (0.8, 1, 1.6, 6, 30, 5, 1.0, 0.6, 0.5), 4: (1.0, 1, 2.2, 8, 40, 6, 1.0, 0.6, 0.5),
          5: (1.2, 2, 2.9, 10, 50, 8, 1.6, 0.6, 1.0), 6: (1.6, 2, 3.2, 12, 60, 10, 2.0, 0.6, 1.0),
          8: (2.0, 2, 3.5, 16, 80, 14, 3.0, 0.6, 1.0), 10: (3.2, 2, 4.5, 20, 100, 18, 4.0, 0.6, 1.0),
          12: (3.2, 3, 5.5, 24, 120, 20, 4.0, 0.6, 1.6), 16: (4.0, 3, 6.0, 32, 160, 25, 4.5, 0.6, 1.6),
          20: (5.0, 4, 8.0, 40, 200, 30, 5.0, 1.0, 2.0), 24: (6.3, 4, 9.0, 50, 200, 36, 6.0, 1.0, 2.0),
          30: (8.0, 4, 10.0, 60, 200, 44, 8.0, 1.0, 2.0), 36: (8.0, 4, 10.0, 70, 200, 50, 8.0, 1.0, 2.0),
          40: (8.0, 4, 10.0, 80, 200, 55, 8.0, 1.0, 2.0), 50: (10.0, 4, 12.0, 100, 200, 66, 11.0, 1.0, 2.0),
          60: (10.0, 6, 14.0, 120, 200, 78, 13.0, 1.0, 3.0), 80: (13.0, 6, 16.0, 160, 200, 100, 13.0, 1.0, 3.0),
          100: (13.0, 6, 16.0, 180, 200, 120, 13.0, 1.0, 3.0)}
CLEVIS_LENGTHS = [6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85,
                  90, 95, 100, 120, 140, 160, 180, 200]
# ISO 8752: nominal: (d1 min, d1 max, d2 ~, a min, a max, s, l_min, l_max)
SPRING_PIN = {1.0: (1.2, 1.3, 0.8, 0.15, 0.35, 0.2, 4, 20), 1.5: (1.7, 1.8, 1.1, 0.25, 0.45, 0.3, 4, 20),
              2.0: (2.3, 2.4, 1.5, 0.35, 0.55, 0.4, 4, 30), 2.5: (2.8, 2.9, 1.8, 0.40, 0.60, 0.5, 4, 30),
              3.0: (3.3, 3.5, 2.1, 0.50, 0.70, 0.6, 4, 40), 3.5: (3.8, 4.0, 2.3, 0.60, 0.80, 0.75, 4, 40),
              4.0: (4.4, 4.6, 2.8, 0.65, 0.85, 0.8, 4, 50), 4.5: (4.9, 5.1, 2.9, 0.80, 1.00, 1.0, 5, 50),
              5.0: (5.4, 5.6, 3.4, 0.90, 1.10, 1.0, 5, 80), 6.0: (6.4, 6.7, 4.0, 1.20, 1.40, 1.2, 10, 100),
              8.0: (8.5, 8.8, 5.5, 2.00, 2.40, 1.5, 10, 120), 10.0: (10.5, 10.8, 6.5, 2.00, 2.40, 2.0, 10, 160),
              12.0: (12.5, 12.8, 7.5, 2.00, 2.40, 2.5, 10, 180), 13.0: (13.5, 13.8, 8.5, 2.00, 2.40, 2.5, 10, 180),
              14.0: (14.5, 14.8, 8.5, 2.00, 2.40, 3.0, 10, 200), 16.0: (16.5, 16.8, 10.5, 2.00, 2.40, 3.0, 10, 200),
              18.0: (18.5, 18.9, 11.5, 2.00, 2.40, 3.5, 10, 200), 20.0: (20.5, 20.9, 12.5, 3.00, 3.40, 4.0, 10, 200),
              21.0: (21.5, 21.9, 13.5, 3.00, 3.40, 4.0, 14, 200), 25.0: (25.5, 25.9, 15.5, 3.00, 3.40, 5.0, 14, 200),
              28.0: (28.5, 28.9, 17.5, 3.00, 3.40, 5.5, 14, 200), 30.0: (30.5, 30.9, 18.5, 3.00, 3.40, 6.0, 14, 200)}
SPRING_PIN_LENGTHS = [4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 35, 40, 45, 50, 55, 60, 65, 70, 75,
                      80, 85, 90, 95, 100, 120, 140, 160, 180, 200]
FIXES = {"SPRING_PIN l_max": "kniha uvádí l max až 340 (d 30); řada délek končí 200, l_max oříznuto na 200 (mimo řadu nejsou)"}
# ISO 1234: d0: (d max, d min, a max, b, c max, bolt over, bolt to, clevis over, clevis to, v min)
COTTER = {0.6: (0.5, 0.4, 1.6, 2, 1.0, None, 2.5, None, 2, None), 0.8: (0.7, 0.6, 1.6, 2.4, 1.4, 2.5, 3.5, 2, 3, 2),
          1.0: (0.9, 0.8, 1.6, 3, 1.8, 3.5, 4.5, 3, 4, 2), 1.2: (1.0, 0.9, 2.5, 3, 2.0, 4.5, 5.5, 4, 5, 2.3),
          1.6: (1.4, 1.3, 2.5, 3.2, 2.8, 5.5, 7, 5, 6, 2.3), 2.0: (1.8, 1.7, 2.5, 4, 3.6, 7, 9, 6, 8, 3),
          2.5: (2.3, 2.1, 2.5, 5, 4.6, 9, 11, 8, 9, 3.5), 3.2: (2.9, 2.7, 3.2, 6.4, 5.8, 11, 14, 9, 12, 5),
          4.0: (3.7, 3.5, 4, 8, 7.4, 14, 20, 12, 17, 5), 5.0: (4.6, 4.4, 4, 10, 9.2, 20, 27, 17, 23, 7),
          6.3: (5.9, 5.7, 4, 12.6, 11.8, 27, 39, 23, 29, 8), 8.0: (7.5, 7.3, 4, 16, 15, 39, 56, 29, 44, 10),
          10.0: (9.5, 9.3, 6.3, 20, 19, 56, 80, 44, 69, 12), 13.0: (12.4, 12.1, 6.3, 26, 24.8, 80, 120, 69, 110, 15),
          16.0: (15.4, 15.1, 6.3, 32, 30.8, 120, 170, 110, 160, 15), 20.0: (19.3, 19.0, 6.3, 40, 38.6, 170, None, 160, None, 18)}
COTTER_L = {0.6: (4, 12), 0.8: (5, 16), 1.0: (6, 20), 1.2: (8, 25), 1.6: (8, 32), 2.0: (10, 40), 2.5: (12, 50),
            3.2: (14, 63), 4.0: (18, 80), 5.0: (22, 100), 6.3: (32, 125), 8.0: (40, 160), 10.0: (45, 200),
            13.0: (71, 250), 16.0: (112, 280), 20.0: (160, 280)}
# spring washer: Md: (d1, d2 square, d3 rect, b1=t1 square section, b2 rect width, t2 rect thickness, h1 free, h2 free)
SPRING_WASHER = {3: (3.1, 5.1, 5.7, 1.0, 1.3, 0.8, 2.0, 1.6), 3.5: (3.6, 5.6, 6.2, 1.0, 1.3, 0.8, 2.0, 1.6),
                 4: (4.1, 6.5, 7.1, 1.2, 1.5, 0.9, 2.4, 1.8), 5: (5.1, 8.1, 8.7, 1.5, 1.8, 1.2, 3.0, 2.4),
                 6: (6.1, 9.1, 11.1, 1.5, 2.5, 1.6, 3.0, 3.2), 8: (8.2, 12.2, 14.2, 2.0, 3.0, 2.0, 4.0, 4.0),
                 10: (10.2, 15.2, 17.2, 2.5, 3.5, 2.2, 5.0, 4.4), 12: (12.2, 17.2, 20.2, 2.5, 4.0, 2.5, 5.0, 5.0),
                 14: (14.2, 20.6, 23.2, 3.2, 4.5, 3.0, 6.4, 6.0), 16: (16.3, 23.3, 26.3, 3.5, 5.0, 3.5, 7.0, 7.0),
                 18: (18.3, 25.3, 28.3, 3.5, 5.0, 3.5, 7.0, 7.0), 20: (20.5, 29.5, 32.5, 4.5, 6.0, 4.0, 9.0, 8.0),
                 22: (22.5, 31.5, 34.5, 4.5, 6.0, 4.0, 9.0, 8.0), 24: (24.5, 35.5, 38.5, 5.5, 7.0, 5.0, 11.0, 10.0),
                 27: (27.5, 39.5, 41.5, 6.0, 7.0, 5.0, 12.0, 10.0), 30: (30.5, 42.5, 46.5, 6.0, 8.0, 6.0, 12.0, 12.0),
                 33: (33.5, 45.5, 53.5, 6.0, 10.0, 6.0, 12.0, 12.0), 36: (36.5, 50.5, 56.5, 7.0, 10.0, 6.0, 14.0, 12.0),
                 39: (39.5, 55.5, 59.5, 8.0, 10.0, 6.0, 16.0, 12.0), 42: (42.5, 58.5, None, 8.0, None, None, 16.0, None)}
UNCERTAIN = ["pružné podložky: h1/h2 jsou jmenovité volné výšky (záporné úchylky se nemodelují)"]


def cyl_pin(d, length=None):
    a, c, lmin, lmax = exact(CYL_PIN, d, "Válcový kolík ISO 2338")
    ls = [L for L in PIN_LENGTHS if lmin <= L <= lmax]
    if length is not None and length not in ls:
        raise NotInTable(f"kolík {d}: délka {length} není v řadě {ls}")
    return dict(d=d, a=a, c=c, l_min=lmin, l_max=lmax, lengths=ls, hole_d=d, l=length,
                designation=f"KOLÍK {d} x {length} ISO 2338" if length else None, src=repr(SRC_CYL))


def clevis(d, head=True):
    d1, c, le, lmin, lmax, dk, k, R, e = exact(CLEVIS, d, "Čep ISO 2340/2341")
    out = dict(d=d, cotter_hole=d1, c=c, le_min=le, l_min=lmin, l_max=lmax,
               lengths=[L for L in CLEVIS_LENGTHS if lmin <= L <= lmax], head=head, src=repr(SRC_CLV))
    if head:
        out.update(dk=dk, k=k, R=R, e=e)
    return out


def spring_pin(d):
    d1a, d1b, d2, amin, amax, s, lmin, lmax = exact(SPRING_PIN, d, "Pružný kolík ISO 8752")
    return dict(d=d, hole_d=d, d1_free=d1b, d1_min=d1a, s=s, a=amax, l_min=lmin, l_max=lmax,
                lengths=[L for L in SPRING_PIN_LENGTHS if lmin <= L <= lmax], src=repr(SRC_SPR))


def cotter(d0):
    dmax, dmin, a, b, c, bo, bt, co, ct, v = exact(COTTER, d0, "Závlačka ISO 1234")
    lmin, lmax = COTTER_L[d0]
    return dict(d0=d0, hole_d=d0, d=dmax, a=a, b=b, c=c, bolt_range=(bo, bt), clevis_range=(co, ct), v_min=v,
                l_min=lmin, l_max=lmax, src=repr(SRC_COT))


def cotter_for(pin_d, kind="clevis"):
    """Cotter pin size for a bolt ('bolt') or clevis pin ('clevis') of diameter pin_d (book ranges: over..to)."""
    i = 7 if kind == "clevis" else 5
    for d0, row in sorted(COTTER.items()):
        lo, hi = row[i], row[i + 1]
        if (lo is None or pin_d > lo) and (hi is None or pin_d <= hi):
            return d0
    raise NotInTable(f"závlačka pro {kind} Ø{pin_d}: mimo tabulku")


def spring_washer(size, section="square"):
    from .threads import parse
    d = parse(size)[0]
    d1, d2, d3, b1, b2, t2, h1, h2 = exact(SPRING_WASHER, d, "Pružná podložka")
    if section == "square":
        return dict(d=d, d1=d1, d_out=d2, b=b1, t=b1, h_free=h1, std="ČSN 02 1740", src=repr(SRC_SW))
    if d3 is None:
        raise NotInTable(f"pružná podložka obdélníková pro M{d} není")
    return dict(d=d, d1=d1, d_out=d3, b=b2, t=t2, h_free=h2, std="ČSN 02 1741", src=repr(SRC_SW))
