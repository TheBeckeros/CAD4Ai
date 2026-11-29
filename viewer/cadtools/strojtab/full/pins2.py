"""Další kolíky, třmenové kroužky, nýty, pera výměnná (kniha str. 451-468).

  hardened_pin  ISO 8734 (str. 451 nahoře): d, a, c, l range (hole = d)
  taper_pin     ISO 2339 1:50 (str. 451): d (small end), a, l range, D = clevis diameters it is meant for
  grooved_pin   ISO 8740/8744/8745 (str. 453): d1, c1, c2, a, l ranges per type (hole = d1)
  e_clip        ČSN 02 2929 (str. 455): d1 groove Ø, d2 outer, d3 shaft range, a, m groove width, n edge, s thickness
  rivet_round   ČSN 02 2301 (str. 462): d, D head, k head height, R, e, d2 hole
  rivet_csk     ČSN 02 2311 (str. 463): d, D, k, angle, e, d2 hole
  rivet_tube    ČSN 02 2380 (str. 464): d, D flange, t wall, d1 bore, z
  feather_key   ČSN 02 2570 (2 screws) / 02 2575 (1 screw) (str. 468): shaft range, b, h, l ranges, holes d1/d2/k,
                t shaft depth, t1 hub depth, screw
Rivet lengths (str. 462): 2..10 by 1, 12..42 by 2, 45, 48, 50, 52, 55, 58, 60, 65..100 by 5, 110..180 by 10.
"""
from ._core import Src, exact, in_range, NotInTable

SRC_HP = Src("Válcové kolíky kalené", "ISO 8734", 451)
SRC_TP = Src("Kuželové kolíky nezakalené", "ISO 2339", 451)
SRC_GP = Src("Rýhované kolíky", "ISO 8740 / 8744 / 8745", 453)
SRC_EC = Src("Pojistné třmenové kroužky", "ČSN 02 2929", 455)
SRC_RR = Src("Nýty s půlkulovou hlavou", "ČSN 02 2301", 462)
SRC_RC = Src("Zápustné nýty", "ČSN 02 2311", 463)
SRC_RT = Src("Trubkové nýty", "ČSN 02 2380", 464)
SRC_FK = Src("Pera výměnná", "ČSN 02 2570 / 02 2575", 468)

HARDENED = {1.0: (0.12, 0.5, 3, 10), 1.5: (0.20, 0.6, 4, 16), 2.0: (0.25, 0.8, 5, 20), 2.5: (0.30, 1.0, 6, 24),
            3.0: (0.40, 1.2, 8, 30), 4.0: (0.50, 1.4, 10, 40), 5.0: (0.63, 1.7, 12, 60), 6: (0.8, 2.1, 14, 80),
            8: (1.0, 2.6, 18, 100), 10: (1.2, 3.0, 22, 100), 12: (1.6, 3.8, 26, 100), 16: (2.0, 4.6, 40, 100),
            20: (2.5, 6.0, 50, 100)}
# taper: d: (a, l_min, l_max, clevis D list)
TAPER = {0.6: (0.08, 4, 8, [2]), 0.8: (0.10, 5, 12, [3]), 1.0: (0.12, 6, 16, [4]), 1.2: (0.16, 6, 20, [5]),
         1.5: (0.20, 8, 24, [6]), 2.0: (0.25, 10, 35, [8]), 2.5: (0.30, 10, 35, [10]), 3.0: (0.40, 12, 45, [10]),
         4.0: (0.50, 14, 55, [12, 16]), 5.0: (0.63, 18, 60, [20]), 6.0: (0.80, 22, 90, [25, 30]),
         8.0: (1.00, 22, 120, [35, 40]), 10.0: (1.20, 26, 160, [50, 60]), 12.0: (1.60, 32, 180, [80, 100]),
         16.0: (2.00, 40, 200, [110, 160]), 20.0: (2.50, 45, 200, [160]), 25.0: (3.00, 50, 200, []),
         30.0: (4.00, 55, 200, []), 40.0: (5.00, 60, 200, []), 50.0: (6.30, 65, 200, [])}
# grooved: d1: (c1, c2, a, (8740 lmin, lmax), (8744), (8745))
GROOVED = {1.5: (0.12, 0.6, 0.2, (8, 20), (8, 20), (8, 20)), 2.0: (0.18, 0.8, 0.25, (8, 30), (8, 30), (8, 30)),
           2.5: (0.25, 1.0, 0.3, (10, 30), (10, 30), (8, 30)), 3.0: (0.30, 1.2, 0.4, (10, 40), (8, 40), (8, 30)),
           4.0: (0.40, 1.4, 0.5, (10, 60), (8, 60), (8, 40)), 5.0: (0.50, 1.7, 0.63, (14, 60), (8, 60), (10, 60)),
           6.0: (0.60, 2.1, 0.8, (14, 80), (10, 80), (10, 60)), 8.0: (0.80, 2.6, 1.0, (14, 100), (12, 100), (10, 80)),
           10.0: (1.00, 3.0, 1.2, (14, 100), (14, 120), (14, 100)), 12.0: (1.20, 3.8, 1.6, (18, 100), (14, 120), (14, 200)),
           16.0: (1.60, 4.6, 2.0, (22, 100), (24, 120), (18, 200)), 20.0: (2.00, 6.0, 2.5, (26, 100), (26, 120), (26, 200)),
           25.0: (2.50, 7.5, 3.0, (26, 100), (26, 120), (26, 200))}
FIXES = {"GROOVED 12-25": "sloupce délek 8745 u 12-16 čteny z hustého skenu (14..200, 18..200); obálka kolíku se tím nemění"}
# e-clip: d1 groove: (d2, d3 lo, d3 hi, a, m, n, s)
E_CLIP = {1.9: (4.5, 2.2, 2.8, 1.6, 0.55, 1.0, 0.5), 2.3: (6.0, 2.8, 3.9, 1.9, 0.55, 1.0, 0.5),
          3.2: (7.0, 3.9, 4.8, 2.7, 0.55, 1.0, 0.5), 4.0: (9.0, 4.8, 6.0, 3.3, 0.85, 1.2, 0.8),
          5.0: (11.0, 6.0, 7.0, 4.2, 0.85, 1.2, 0.8), 6.0: (12.0, 7.0, 8.0, 5.0, 0.85, 1.2, 0.8),
          7.0: (14.0, 8.0, 10.2, 5.9, 1.10, 1.6, 1.0), 9.0: (18.5, 10.2, 13.4, 7.6, 1.10, 2.0, 1.0),
          12.0: (23.0, 13.4, 16.5, 10.1, 1.60, 2.5, 1.5), 15.0: (29.0, 16.5, 20.6, 12.6, 1.60, 3.0, 1.5),
          19.0: (37.0, 20.6, 25.0, 16.0, 2.10, 4.0, 2.0)}
# rivets round head: d: (D, k, R, d2)
RIVET_ROUND = {1.0: (1.8, 0.6, 1.0, 1.1), 1.2: (2.1, 0.7, 1.2, 1.3), 1.4: (2.5, 0.8, 1.4, 1.5), 1.6: (2.9, 1.0, 1.6, 1.7),
               2.0: (3.5, 1.2, 1.9, 2.2), 2.5: (4.4, 1.5, 2.4, 2.7), 3.0: (5.3, 1.8, 2.9, 3.2), 3.5: (6.3, 2.1, 3.4, 3.7),
               4.0: (7.1, 2.4, 3.8, 4.3), 5.0: (8.8, 3.0, 4.7, 5.3), 6.0: (11.0, 3.6, 6.0, 6.4), 8.0: (14.0, 4.8, 7.5, 8.4),
               10.0: (16.0, 6.0, 9.0, 11.0), 12.0: (19.0, 7.2, 10.0, 13.0), 14.0: (22.0, 8.4, 11.4, 15.0),
               16.0: (25.0, 9.5, 13.0, 17.0), 18.0: (27.0, 11.0, 13.8, 19.0), 20.0: (30.0, 12.0, 15.4, 21.0),
               22.0: (35.0, 13.0, 18.0, 23.0), 24.0: (37.0, 16.0, 19.5, 25.0)}
FIXES["RIVET_ROUND 5 d2"] = "sken: d2 = 4,3 (jako u d 4, menší než nýt); podle zápustných nýtů str. 463 použito 5,3"
# rivets countersunk: d: (D, k, angle, d2)
RIVET_CSK = {1.0: (1.9, 0.5, 90, 1.1), 1.2: (2.3, 0.6, 90, 1.3), 1.4: (2.7, 0.7, 90, 1.5), 1.6: (2.9, 0.7, 90, 1.7),
             2.0: (3.9, 1.0, 90, 2.2), 2.5: (4.5, 1.1, 90, 2.7), 3.0: (5.2, 1.2, 90, 3.2), 3.5: (6.1, 1.4, 90, 3.7),
             4.0: (7.0, 1.6, 90, 4.3), 5.0: (8.8, 2.0, 90, 5.3), 6.0: (10.3, 2.4, 90, 6.4), 8.0: (13.9, 3.2, 90, 8.4),
             10.0: (17.0, 4.8, 75, 11.0), 12.0: (20.0, 5.6, 75, 13.0), 14.0: (24.0, 6.8, 75, 15.0),
             16.0: (24.0, 7.2, 60, 17.0), 18.0: (27.0, 8.0, 60, 19.0), 20.0: (30.0, 9.0, 60, 21.0),
             22.0: (33.0, 10.0, 60, 23.0), 24.0: (36.0, 11.0, 60, 25.0)}
RIVET_LENGTHS = list(range(2, 11)) + list(range(12, 43, 2)) + [45, 48, 50, 52, 55, 58, 60] + list(range(65, 101, 5)) + list(range(110, 181, 10))
# tubular rivet ČSN 02 2380: d: (D, t, d1, z, l_min, l_max)
RIVET_TUBE = {2.0: (3.0, 0.25, 2.2, 1.5, 6, 15), 2.5: (3.5, 0.25, 2.8, 1.7, 7, 15), 3.0: (4.5, 0.25, 3.2, 1.8, 7, 32),
              4.0: (6.0, 0.40, 4.3, 2.0, 8, 35), 5.0: (7.5, 0.40, 5.3, 2.3, 8, 38), 6.0: (8.5, 0.40, 6.4, 2.5, 7, 30)}
# feather keys: (d_lo, d_hi, b, h, (l one screw), (l two screws) or None, d1, d2, k, t, t1, screw)
FEATHER = [(22, 30, 8, 7, (20, 36), None, 5.8, 3.2, 2.2, 4.1, 2.9, "M3x8"),
           (30, 38, 10, 8, (25, 45), (50, 110), 5.8, 3.2, 2.2, 4.7, 3.3, "M3x10"),
           (38, 44, 12, 8, (32, 50), (63, 140), 7.4, 4.3, 3.0, 4.9, 3.1, "M4x10"),
           (44, 50, 14, 9, (40, 56), (70, 160), 9.4, 5.3, 3.7, 5.5, 3.5, "M5x10"),
           (50, 58, 16, 10, (45, 63), (80, 180), 9.4, 5.3, 3.7, 6.2, 3.8, "M5x12"),
           (58, 65, 18, 11, (50, 70), (90, 200), 10.5, 6.4, 4.2, 6.8, 4.2, "M6x12"),
           (65, 75, 20, 12, (56, 80), (100, 220), 10.5, 6.4, 4.2, 7.4, 4.6, "M6x12"),
           (75, 85, 22, 14, (63, 90), (125, 250), 10.5, 6.4, 4.2, 8.4, 5.5, "M6x15"),
           (85, 95, 25, 14, (70, 90), (140, 280), 13.5, 8.4, 5.3, 8.7, 5.3, "M8x15"),
           (95, 110, 28, 16, (80, 100), (160, 315), 16.5, 10.5, 6.3, 9.9, 6.1, "M10x18")]
FEATHER_LENGTHS = [20, 22, 25, 28, 32, 36, 40, 45, 50, 56, 63, 70, 80, 90, 100, 110, 125, 140, 160, 180, 200, 220, 250,
                   280, 315, 355, 400]
FIXES["FEATHER 22x14"] = "kniha: t + t1 = 8,4 + 5,5 = 13,9 < h 14; ponecháno (pero výměnné má vůli nad perem), viz validate"


def hardened_pin(d):
    a, c, lmin, lmax = exact(HARDENED, d, "Válcový kolík kalený ISO 8734")
    return dict(d=d, hole_d=d, a=a, c=c, l_min=lmin, l_max=lmax, src=repr(SRC_HP))


def taper_pin(d):
    a, lmin, lmax, D = exact(TAPER, d, "Kuželový kolík ISO 2339")
    return dict(d=d, taper=1 / 50, a=a, l_min=lmin, l_max=lmax, for_clevis_d=D, src=repr(SRC_TP))


def grooved_pin(d, kind="8740"):
    c1, c2, a, l40, l44, l45 = exact(GROOVED, d, "Rýhovaný kolík")
    rng = {"8740": l40, "8744": l44, "8745": l45}[str(kind)]
    return dict(d=d, hole_d=d, c1=c1, c2=c2, a=a, l_min=rng[0], l_max=rng[1], std=f"ISO {kind}", src=repr(SRC_GP))


def e_clip(shaft_d=None, groove_d=None):
    """By shaft diameter (picks the clip whose d3 range contains it) or by groove diameter d1."""
    if groove_d is None:
        for g, v in sorted(E_CLIP.items()):
            if v[1] < shaft_d <= v[2]:
                groove_d = g
                break
        else:
            raise NotInTable(f"třmenový kroužek pro hřídel Ø{shaft_d}: rozsah 2,2 až 25")
    d2, lo, hi, a, m, n, s = exact(E_CLIP, groove_d, "Třmenový kroužek")
    return dict(groove_d=groove_d, d_out=d2, shaft_range=(lo, hi), a=a, groove_w=m, edge_min=n, s=s,
                designation=f"KROUŽEK {groove_d} ČSN 02 2929", src=repr(SRC_EC))


def rivet(d, kind="round"):
    if kind == "round":
        D, k, R, d2 = exact(RIVET_ROUND, d, "Nýt s půlkulovou hlavou")
        return dict(d=d, D=D, k=k, R=R, hole_d=d2, kind=kind, lengths=RIVET_LENGTHS, src=repr(SRC_RR))
    if kind == "csk":
        D, k, ang, d2 = exact(RIVET_CSK, d, "Zápustný nýt")
        return dict(d=d, D=D, k=k, angle=ang, hole_d=d2, kind=kind, lengths=RIVET_LENGTHS, src=repr(SRC_RC))
    if kind == "tube":
        D, t, d1, z, lmin, lmax = exact(RIVET_TUBE, d, "Trubkový nýt")
        return dict(d=d, D=D, t=t, bore=d1, z=z, l_min=lmin, l_max=lmax, hole_d=d1, kind=kind, src=repr(SRC_RT))
    raise ValueError("kind: round, csk, tube")


def feather_key(d, screws=2):
    lo, hi, b, h, l1, l2, d1, d2, k, t, t1, screw = in_range(FEATHER, d, "Pero výměnné, průměr hřídele")
    rng = l2 if screws == 2 else l1
    if rng is None:
        raise NotInTable(f"pero výměnné {b}x{h} se dvěma šrouby není (jen s jedním)")
    return dict(d=d, b=b, h=h, l_min=rng[0], l_max=rng[1], lengths=[L for L in FEATHER_LENGTHS if rng[0] <= L <= rng[1]],
                cb_d=d1, hole_d=d2, cb_depth=k, t=t, t1=t1, screw=screw, screws=screws,
                std="ČSN 02 2570" if screws == 2 else "ČSN 02 2575", src=repr(SRC_FK))
