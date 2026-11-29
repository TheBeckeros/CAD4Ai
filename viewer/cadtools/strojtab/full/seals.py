"""Těsnění: hřídelové těsnicí kroužky (ČSN 02 9401, str. 520-521) a O-kroužky (Rubena, str. 514-515).

  shaft_seal  d (shaft) x D (housing bore) x b (width): preferred sizes only. Housing bore H8, shaft h8..h11
              (tolerances not modelled). Variant G = basic, GP = with dust lip (GP sizes marked).
  o_ring      d1 inner diameter x d2 cord. The book gives NO groove dimensions: gland() below is NOT from the
              book (ISO 3601-2 style rule, flagged) - see FIXES.
"""
from ._core import Src, NotInTable

SRC_SEAL = Src("Hřídelové těsnicí kroužky", "ČSN 02 9401", 520)
SRC_OR = Src("Kroužky kruhového průřezu", "Rubena Náchod (katalog)", 514)

# (d, D, b, has_GP)
SHAFT_SEAL = [
    (6, 16, 7, 0), (6, 22, 7, 0), (7, 22, 7, 0), (8, 16, 7, 0), (8, 22, 7, 0), (8, 24, 7, 0), (9, 22, 7, 0),
    (9, 24, 7, 0), (9, 26, 7, 0), (10, 19, 7, 0), (10, 22, 7, 0), (10, 24, 7, 0), (10, 26, 7, 0), (11, 22, 7, 0),
    (11, 26, 7, 0), (12, 22, 7, 0), (12, 24, 7, 0), (12, 28, 7, 0), (12, 30, 7, 0), (14, 24, 7, 0), (14, 28, 7, 0),
    (14, 30, 7, 0), (14, 35, 7, 0), (15, 24, 7, 0), (15, 26, 7, 0), (15, 30, 7, 0), (15, 32, 7, 0), (15, 35, 7, 0),
    (16, 28, 7, 0), (16, 30, 7, 0), (16, 32, 7, 0), (16, 35, 7, 0), (17, 28, 7, 0), (17, 30, 7, 0), (17, 32, 7, 0),
    (17, 35, 7, 0), (17, 40, 7, 0), (18, 30, 7, 0), (18, 32, 7, 0), (18, 35, 7, 0), (18, 40, 7, 0), (20, 30, 7, 0),
    (20, 32, 7, 0), (20, 35, 7, 0), (20, 40, 7, 0), (20, 47, 7, 0), (22, 32, 7, 0), (22, 35, 7, 0), (22, 40, 7, 1),
    (22, 47, 7, 0), (24, 35, 7, 0), (24, 40, 7, 0), (24, 47, 7, 0), (25, 35, 7, 0), (25, 40, 7, 0), (25, 42, 7, 0),
    (25, 47, 7, 0), (25, 52, 7, 0), (26, 37, 7, 0), (26, 42, 7, 0), (26, 47, 7, 0), (28, 40, 7, 0), (28, 47, 7, 1),
    (28, 52, 7, 0), (30, 40, 7, 0), (30, 42, 7, 0), (30, 47, 7, 0), (30, 52, 7, 0), (30, 62, 7, 0), (32, 45, 7, 0),
    (32, 47, 7, 0), (32, 52, 7, 0), (35, 47, 7, 0), (35, 50, 7, 0), (35, 52, 7, 0), (35, 55, 7, 0), (35, 62, 7, 1),
    (36, 52, 7, 0), (36, 62, 7, 0), (38, 52, 7, 0), (38, 55, 7, 0), (38, 58, 7, 0), (38, 62, 7, 1), (40, 52, 7, 0),
    (40, 55, 7, 0), (40, 62, 7, 1), (40, 72, 7, 1), (42, 55, 8, 0), (42, 62, 8, 0), (42, 72, 8, 0), (45, 60, 8, 0),
    (45, 62, 8, 1), (45, 65, 8, 0), (45, 72, 8, 1), (48, 62, 8, 0), (48, 72, 8, 1), (50, 65, 8, 0), (50, 68, 8, 0),
    (50, 72, 8, 1), (50, 80, 8, 1), (52, 68, 8, 0), (52, 72, 8, 1), (55, 70, 8, 0), (55, 72, 8, 0), (55, 80, 8, 1),
    (55, 85, 8, 0), (56, 72, 8, 0), (56, 80, 8, 0), (58, 72, 8, 0), (58, 80, 8, 1), (60, 75, 8, 0), (60, 80, 8, 1),
    (60, 85, 8, 0), (60, 90, 8, 0), (62, 85, 10, 0), (62, 90, 10, 0), (63, 90, 10, 0), (65, 85, 10, 0),
    (65, 90, 10, 1), (65, 100, 10, 1),
]
# (d1, d2)
O_RING = [(4.0, 1.8), (5.0, 1.8), (6.0, 1.8), (6.9, 1.8), (8.0, 1.8), (9.0, 1.8), (10.0, 1.8), (11.2, 1.8), (11.8, 1.8),
          (12.5, 1.8), (14.0, 1.8), (14.0, 2.65), (15.0, 2.65), (15.0, 1.8), (16.0, 1.8), (16.0, 2.65), (18.0, 2.65),
          (18.0, 3.55), (20.0, 2.65), (20.0, 3.55), (22.4, 2.65), (22.4, 3.55), (25.0, 2.65), (25.0, 3.55),
          (28.0, 2.65), (28.0, 3.55), (31.5, 2.65), (31.5, 3.55), (33.5, 3.55), (34.5, 2.65), (35.5, 2.65),
          (35.5, 3.55), (40.0, 3.55), (40.0, 5.30), (42.5, 3.55), (45.0, 3.55), (45.0, 5.30), (50.0, 3.55),
          (50.0, 5.30), (53.0, 5.30), (56.0, 3.55), (56.0, 5.30), (63.0, 3.55), (63.0, 5.30), (69.0, 3.55),
          (69.0, 5.30), (73.0, 3.55), (80.0, 3.55), (80.0, 5.30), (90.0, 3.55), (90.0, 5.30), (100.0, 3.55),
          (100.0, 5.30), (109.0, 3.55), (109.0, 5.30), (112.0, 7.00), (125.0, 3.55), (125.0, 7.00), (140.0, 3.55),
          (140.0, 7.00), (145.0, 7.00), (160.0, 3.55), (160.0, 7.00), (180.0, 3.55), (180.0, 7.00), (185.0, 7.00),
          (200.0, 3.55), (200.0, 7.00), (218.0, 7.00), (236.0, 7.00), (250.0, 7.00), (280.0, 7.00), (307.0, 7.00),
          (315.0, 7.00), (355.0, 7.00), (387.0, 7.00), (400.0, 7.00), (450.0, 7.00), (487.0, 7.00), (500.0, 7.00),
          (550.0, 7.00), (630.0, 7.00)]
# Gland rule (NOT in the book): cord d2 -> (static radial groove depth, groove width), ISO 3601-2 / catalogue practice
GLAND = {1.8: (1.35, 2.4), 2.65: (2.0, 3.6), 3.55: (2.75, 4.8), 5.30: (4.2, 7.1), 7.00: (5.6, 9.5)}
FIXES = {
    "seal 26x37": "sken: 26 x 27 (D < d + 8 nedává smysl); podle řady 37",
    "GLAND": "drážky pro O-kroužky v knize nejsou; hodnoty jsou z praxe (ISO 3601-2), mimo knihu",
}
NOTES = ["Pryž je nestlačitelná: drážka musí mít volný objem (výplň drážky max ~85 %).",
         "Hrany drážky zaoblit, stěna těsnění min 1 mm (pokyny pro konstruktéry, str. 515)."]


def shaft_seal(d, D=None):
    rows = [r for r in SHAFT_SEAL if r[0] == d and (D is None or r[1] == D)]
    if not rows:
        sizes = sorted({r[0] for r in SHAFT_SEAL})
        raise NotInTable(f"hřídelový těsnicí kroužek d={d}" + (f", D={D}" if D else "") +
                         f": hřídele v tabulce {sizes}")
    d_, D_, b, gp = rows[0]
    return dict(d=d_, D=D_, b=b, gp=bool(gp), options=[(r[1], r[2]) for r in rows],
                designation=f"{'GP' if gp else 'G'} {d_} - {D_} - {b} NBR ČSN 02 9401.0", src=repr(SRC_SEAL))


def o_ring(d1, d2=None):
    rows = [r for r in O_RING if abs(r[0] - d1) < 1e-9 and (d2 is None or abs(r[1] - d2) < 1e-9)]
    if not rows:
        raise NotInTable(f"O-kroužek {d1}" + (f" x {d2}" if d2 else "") + " není v tabulce")
    a, b = rows[0]
    depth, width = GLAND[b]
    return dict(d1=a, d2=b, cords=[r[1] for r in rows], gland_depth=depth, gland_width=width,
                gland_from_book=False, src=repr(SRC_OR))


# --- flat / lens sealing rings ČSN 02 9310 / 02 9311 (str. 519) and rings for pipe unions ČSN 02 9307 (str. 516)
SRC_FLAT = Src("Těsnicí kroužky ploché a čočkovité", "ČSN 02 9310 / 02 9311", 519)
SRC_UNION = Src("Těsnicí kroužky strojírenských šroubení", "ČSN 02 9307", 516)
_FLAT_PAIRS = [(4, 8), (5, 9), (6, 10), (6, 12), (8, 12), (8, 14), (10, 14), (10, 16), (12, 16), (12, 18), (13, 17),
               (13, 19), (14, 18), (14, 20), (16, 20), (16, 22), (17, 22), (17, 24), (18, 22), (18, 24), (20, 24),
               (20, 26), (21, 25), (21, 27), (22, 27), (22, 29), (23, 28), (23, 30), (24, 30), (24, 32), (26, 32),
               (26, 34), (27, 32), (27, 36), (28, 34), (28, 36), (30, 36), (30, 38), (32, 38), (32, 40), (33, 39),
               (33, 43), (35, 41), (35, 43), (36, 42), (36, 44), (38, 44), (38, 46), (39, 46), (39, 48), (40, 47),
               (40, 49), (42, 49), (42, 51), (45, 52), (45, 54), (48, 55), (48, 58), (50, 57), (52, 60), (54, 62),
               (55, 63), (56, 64), (58, 66), (60, 68), (65, 74), (70, 79), (75, 84), (78, 88), (80, 90), (85, 95),
               (90, 100), (95, 105), (100, 110), (105, 115), (110, 120), (115, 125), (120, 130), (125, 135)]


def _flat_t(d, d1):
    """Thickness t of the flat ring (02 9310) and t1 / R of the lens ring (02 9311)."""
    if d <= 10 and (d, d1) != (10, 16):
        t = 1.0
    elif d < 23 or (d, d1) == (22, 29):
        t = 1.5
    elif d < 52:
        t = 2.0
    else:
        t = 2.5
    if (d, d1) == (10, 16):
        t = 1.0
    if d < 20:
        t1, R = 1.5, 4
    elif d < 23:
        t1, R = 1.5, 4
    elif d < 52:
        t1, R = 2.0, 6
    else:
        t1, R = 2.5, 10
    return t, t1, R


FLAT_RING = {pr: _flat_t(*pr) for pr in _FLAT_PAIRS}
FIXES["FLAT_RING t"] = ("hranice tloušťky t u plochých kroužků čteny ze skenu: 4x8 až 10x16 = 1, 12x16 až 22x29 = 1,5, "
                        "23x28 až 50x57 = 2, od 52x60 = 2,5")
# union rings 02 9307: (d, D, t, light DN, heavy DN)
UNION_RING = [(6.5, 11, 1.5, 4, None), (8, 18, 1.5, None, 4), (8.5, 14, 1.5, 6, None), (11, 18, 1.5, 8, None),
              (12, 20, 1.5, None, 6), (13, 20, 1.5, 10, None), (15, 24, 1.5, None, 10), (16, 24, 1.5, 13, None),
              (19, 27, 1.5, 15, None), (19, 30, 1.5, None, 13), (22, 34, 2, None, 15), (23, 30, 2, 20, None),
              (26, 38, 2, None, 20), (29, 38, 2, 25, None), (32, 44, 2, None, 25), (36, 44, 2, 32, None),
              (40, 55, 2, None, 32)]


def flat_ring(d, d1=None, lens=False):
    """Sealing ring under a screw plug / banjo: d bore (= thread d), d1 outer. lens=True -> ČSN 02 9311."""
    opts = [k for k in FLAT_RING if k[0] == d and (d1 is None or k[1] == d1)]
    if not opts:
        raise NotInTable(f"těsnicí kroužek plochý {d}" + (f"x{d1}" if d1 else "") + f": průměry d {sorted({k[0] for k in FLAT_RING})}")
    k = opts[0]
    t, t1, R = FLAT_RING[k]
    return dict(d=k[0], d1=k[1], t=t1 if lens else t, R=R if lens else None, lens=lens, options=[o[1] for o in opts],
                designation=f"TĚSNICÍ KROUŽEK {k[0]} x {k[1]} ČSN 02 {'9311' if lens else '9310'}", src=repr(SRC_FLAT))
