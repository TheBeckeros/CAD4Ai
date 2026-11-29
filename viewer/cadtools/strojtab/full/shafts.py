"""Válcové konce hřídelů (ČSN 01 4990, kniha str. 176-177) a středicí důlky (ČSN EN ISO 6411, str. 152-153).

Shaft end: l long/short length, s end chamfer (30°, see figure), R shoulder radius (watch notch effect),
fit field (js6 / k6 / m6, information only). Diameters series 1 preferred.
"""
from ._core import Src, in_range, NotInTable

SRC_END = Src("Válcové konce hřídelů", "ČSN 01 4990", 176)
SRC_CTR = Src("Středicí důlky", "ČSN EN ISO 6411", 152)

END_D1 = [6, 7, 8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 25, 28, 30, 32, 35, 40, 45, 50, 55, 60, 63, 70, 71, 80, 90,
          100, 110, 125, 140, 160]
END_D2 = [19, 24, 38, 42, 48, 53, 56, 65, 75, 85, 95, 105, 120, 130, 150]
# length groups: (d_first, d_last, l_long, l_short or None)
END_L = [(6, 7, 16, None), (8, 9, 20, None), (10, 11, 23, 20), (12, 14, 30, 25), (16, 19, 40, 28),
         (20, 24, 50, 36), (25, 28, 60, 42), (30, 38, 80, 58), (40, 56, 110, 82), (60, 75, 140, 105),
         (80, 95, 170, 130), (100, 120, 210, 165), (125, 150, 250, 200), (160, 160, 300, 240)]
END_S = [(6, 7, 0.25), (8, 18, 0.6), (19, 53, 1.0), (55, 90, 1.6), (95, 140, 2.5), (150, 160, 4.0)]
END_R = [(6, 8, 0.6), (9, 16, 1.0), (18, 28, 1.6), (30, 65, 2.5), (70, 110, 4.0), (120, 160, 6.0)]
END_FIT = [(6, 30, "js6"), (32, 53, "k6"), (55, 160, "m6")]
UNCERTAIN = ["s, R a toleranční pole jsou ze sloučených buněk; hranice skupin odečteny ze skenu"]


def _grp(spec, d):
    for a, b, *v in spec:
        if a <= d <= b:
            return v if len(v) > 1 else v[0]
    raise NotInTable(f"konec hřídele {d}: mimo tabulku")


def shaft_end(d):
    if d not in END_D1 and d not in END_D2:
        raise NotInTable(f"konec hřídele {d} není v řadách; řada 1: {END_D1}")
    l_long, l_short = _grp(END_L, d)
    return dict(d=d, series=1 if d in END_D1 else 2, l_long=l_long, l_short=l_short, s=_grp(END_S, d),
                R=_grp(END_R, d), fit=_grp(END_FIT, d), src=repr(SRC_END))


# centre holes: d: (R: D1, A: D2, A: t, B: D3, B: t); None = not in that type
CENTER = {0.5: (None, 1.06, 0.5, None, None), 0.63: (None, 1.32, 0.6, None, None), 0.8: (None, 1.70, 0.7, None, None),
          1.0: (2.12, 2.12, 0.9, 3.15, 0.9), 1.25: (2.65, 2.65, 1.1, 4, 1.1), 1.6: (3.35, 3.35, 1.4, 5, 1.4),
          2.0: (4.25, 4.25, 1.8, 6.3, 1.8), 2.5: (5.3, 5.30, 2.2, 8, 2.2), 3.15: (6.7, 6.70, 2.8, 10, 2.8),
          4.0: (8.5, 8.50, 3.5, 12.5, 3.5), 5.0: (10.6, 10.60, 4.4, 16, 4.4), 6.3: (13.2, 13.20, 5.5, 18, 5.5),
          8.0: (17.0, 17.00, 7.0, 22.4, 7.0), 10.0: (21.2, 21.20, 8.7, 28, 8.7)}
CENTER_NOT_RECOMMENDED = [0.5, 0.63, 0.8, 1.25, 5.0, 8.0]
# shaft diameter -> centre hole d: NOT in the book (DIN 332-1 style guidance, flagged)
CENTER_FOR_SHAFT = [(None, 6, 1.0), (6, 10, 1.6), (10, 25, 2.0), (25, 40, 2.5), (40, 63, 3.15), (63, 100, 4.0),
                    (100, 160, 6.3), (160, None, 10.0)]
FIXES = {"CENTER_FOR_SHAFT": "kniha neuvádí volbu důlku podle průměru hřídele; přiřazení je orientační (mimo knihu)"}


def center_hole(d, kind="A"):
    if d not in CENTER:
        raise NotInTable(f"středicí důlek d={d}; řada {sorted(CENTER)}")
    R, A_D, A_t, B_D, B_t = CENTER[d]
    kind = kind.upper()
    D, t = {"R": (R, None), "A": (A_D, A_t), "B": (B_D, B_t)}[kind]
    if D is None:
        raise NotInTable(f"důlek typu {kind} pro d={d} není")
    return dict(kind=kind, d=d, D=D, t=t, angle=60, recommended=d not in CENTER_NOT_RECOMMENDED,
                designation=f"ISO 6411 - {kind} {d}/{D}", src=repr(SRC_CTR))


def center_for_shaft(D_shaft):
    return in_range(CENTER_FOR_SHAFT, D_shaft, "středicí důlek pro hřídel")[2]
