"""Pohony: rovnoboké drážkování, řemenice pro klínové řemeny, válečkové řetězy a řetězová kola
(kniha str. 174, 529-530, 554-555, 558-559).

  spline     ISO 14 (str. 174): N x d x D, B tooth width; light / medium series; inner centring on d.
  vbelt      ČSN 02 3179 (str. 529-530): groove per belt section: Wp datum width, b above, h below datum,
             e groove pitch, f edge-to-first-groove, R top edge radius; groove angle by dp; preferred dp series.
             Pulley width M = (n - 1) e + 2 f.
  chain      ČSN 02 3311 roller chains B (str. 555): P, b1 inner width, d1 roller, d2 pin, b2, b4/b5/b6 widths
             over 1/2/3 strands, e strand pitch, g plate height.
  sprocket   ČSN 01 4811 (str. 558-559): formulas of the book, computed for a given chain and tooth count.
"""
import math

from ._core import Src, exact, NotInTable

SRC_SPL = Src("Rovnoboké drážkování", "ČSN ISO 14", 174)
SRC_VB = Src("Řemenice pro klínové řemeny", "ČSN 02 3179", 529)
SRC_CH = Src("Válečkové řetězy", "ČSN 02 3311", 555)
SRC_SP = Src("Řetězová kola", "ČSN 01 4811", 558)

# d: (light (N, D, B) or None, medium (N, D, B))
SPLINE = {11: (None, (6, 14, 3)), 13: (None, (6, 16, 3.5)), 16: (None, (6, 20, 4)), 18: (None, (6, 22, 5)),
          21: (None, (6, 25, 5)), 23: ((6, 26, 6), (6, 28, 6)), 26: ((6, 30, 6), (6, 32, 6)),
          28: ((6, 32, 7), (6, 34, 7)), 32: ((8, 36, 6), (8, 38, 6)), 36: ((8, 40, 7), (8, 42, 7)),
          42: ((8, 46, 8), (8, 48, 8)), 46: ((8, 50, 9), (8, 54, 9)), 52: ((8, 58, 10), (8, 60, 10)),
          56: ((8, 62, 10), (8, 65, 10)), 62: ((8, 68, 12), (8, 72, 12)), 72: ((10, 78, 12), (10, 82, 12)),
          82: ((10, 88, 12), (10, 92, 12)), 92: ((10, 98, 14), (10, 102, 14)), 102: ((10, 108, 16), (10, 112, 16)),
          112: ((10, 120, 18), (10, 125, 18))}

# section: (Wp, b min, h min, e, f, R)
VBELT = {"Z": (8.5, 2.5, 7, 12, 8, 0.5), "A": (11, 3.3, 8.7, 15, 10, 1), "B": (14, 4.2, 10.8, 19, 12.5, 1),
         "C": (19, 5.7, 14.3, 25.5, 17, 1.5), "D": (27, 8.1, 19.9, 37, 24, 2), "E": (32, 9.6, 23.4, 44.5, 29, 2)}
# section: [(angle, dp_min, dp_max or None)]
VBELT_ANGLE = {"Z": [(34, 50, 71), (36, 80, 100), (38, 112, 160), (40, 180, None)],
               "A": [(34, 75, 112), (36, 125, 160), (38, 180, 400), (40, 450, None)],
               "B": [(34, 125, 160), (36, 180, 224), (38, 250, 500), (40, 560, None)],
               "C": [(36, 200, 315), (38, 335, 630), (40, 710, None)],
               "D": [(36, 315, 450), (38, 500, 900), (40, 1000, None)],
               "E": [(36, 500, 560), (38, 630, 1120), (40, 1250, None)]}
DP_SERIES = [50, 56, 63, 71, 80, 90, 100, 112, 125, 140, 160, 180, 200, 224, 250, 280, 315, 355, 400, 450, 500,
             560, 630, 710, 800, 900, 1000, 1120, 1250, 1400, 1600, 1800, 2000, 2240, 2500]
DP_NOT_RECOMMENDED = [28, 32, 36, 40, 45, 53, 60, 67, 75, 85, 95, 106, 118, 132, 150, 170, 190, 212, 236, 265, 300,
                      335, 375, 425, 475, 530, 600, 670, 750, 850, 950, 1060, 1180, 1320, 1500, 1700, 1900, 2120,
                      2360, 2650, 2800, 3000, 3150, 3350, 3750, 4000]
UNCERTAIN = ["úhel drážky: mezi rozsahy dp (např. Z 72-79) kniha nic neuvádí; light bere nejbližší vyšší rozsah"]

# chain: (P, b1 min, d1, d2, b2 max, b4 max, b5 max, b6 max, e, g max)
CHAIN = {"05B": (8.00, 3.00, 5.00, 2.31, 4.77, 8.6, None, None, None, 7.2),
         "06B": (9.525, 5.72, 6.35, 3.28, 8.53, 13.5, 23.8, 34.0, 10.24, 8.4),
         "081": (12.70, 3.30, 7.75, 3.66, 5.80, 10.2, None, None, None, 10),
         "086": (12.70, 5.21, 8.51, 4.45, 9.00, 14.5, None, None, None, 12),
         "08B": (12.70, 7.75, 8.51, 4.45, 11.45, 17.0, 31.0, 44.9, 13.92, 12),
         "101": (15.875, 6.48, 10.16, 5.08, 10.15, 16.4, None, None, None, 14.8),
         "10B": (15.875, 9.65, 10.16, 5.08, 13.28, 19.6, 36.2, 52.8, 16.59, 14.8),
         "12B": (19.05, 11.68, 12.07, 5.72, 15.62, 22.7, 42.2, 61.7, 19.46, 16.4),
         "16B": (25.40, 17.02, 15.88, 8.28, 25.45, 36.1, 68.0, 99.9, 31.88, 21.08),
         "20B": (31.75, 19.56, 19.05, 10.19, 29.01, 43.2, 79.7, 118.0, 36.45, 27),
         "24B": (38.10, 25.40, 25.40, 14.63, 38.50, 55.0, 104.0, 152.5, 48.36, 36),
         "28B": (44.45, 30.99, 27.94, 15.90, 46.58, 67.0, 127.5, 187.5, 59.56, 41),
         "32B": (50.80, 30.99, 29.21, 17.81, 46.10, 67.4, 126.0, 185.0, 58.55, 44),
         "40B": (63.50, 38.10, 39.37, 22.89, 55.75, 82.6, 154.9, 227.2, 72.29, 60),
         "48B": (76.20, 45.72, 48.26, 29.24, 71.60, 102.0, 194.0, 287.0, 91.21, 70)}


def spline(d, series="medium"):
    light, medium = exact(SPLINE, d, "Rovnoboké drážkování")
    row = light if series == "light" else medium
    if row is None:
        raise NotInTable(f"drážkování d={d}: lehká řada není (jen střední)")
    N, D, B = row
    return dict(d=d, N=N, D=D, B=B, series=series, designation=f"{N} x {d} x {D}", src=repr(SRC_SPL))


def vbelt_groove(section, dp):
    sec = section.upper()
    if sec not in VBELT:
        raise NotInTable(f"profil {section}: Z, A, B, C, D, E")
    Wp, b, h, e, f, R = VBELT[sec]
    rows = VBELT_ANGLE[sec]
    if dp < rows[0][1]:
        raise NotInTable(f"řemenice {sec}: dp {dp} < nejmenší {rows[0][1]}")
    angle = next(a for a, lo, hi in rows if hi is None or dp <= hi)
    return dict(section=sec, dp=dp, Wp=Wp, b=b, h=h, e=e, f=f, R=R, angle=angle,
                da=dp + 2 * b, recommended=dp in DP_SERIES, src=repr(SRC_VB))


def chain(code):
    c = str(code).upper().replace(" ", "").replace("-1", "").replace("-2", "").replace("-3", "")
    if c not in CHAIN:
        raise NotInTable(f"řetěz {code}: {sorted(CHAIN)}")
    P, b1, d1, d2, b2, b4, b5, b6, e, g = CHAIN[c]
    return dict(code=c, P=P, b1=b1, d1=d1, d2=d2, b2=b2, b4=b4, b5=b5, b6=b6, e=e, g=g, src=repr(SRC_CH))


def sprocket(code, z, strands=1):
    """Sprocket geometry from the book formulas (str. 558-559) for chain `code` and z teeth."""
    ch = chain(code)
    P, d1, b1 = ch["P"], ch["d1"], ch["b1"]
    d = P / math.sin(math.pi / z)
    k = {1: (0.93, 0.95), 2: (0.91, 0.93), 3: (0.88, 0.93)}[strands][0 if P <= 12.7 else 1]
    bf1 = k * b1
    e = ch["e"] if strands > 1 else None
    width = bf1 + (strands - 1) * e if strands > 1 else bf1
    return dict(code=ch["code"], z=z, P=P, d=round(d, 3), df=round(d - d1, 3),
                da_min=round(d + 0.5 * d1, 3), da_max=round(d + 1.25 * P - d1, 3),
                ri_min=round(0.505 * d1, 3), bf1=round(bf1, 2), width=round(width, 2), strands=strands,
                rx=round(1.5 * d1, 2), ba=round(0.125 * d1, 2), dg_max=round(d - 2 * 0.7 * P, 2),
                alpha_min=round(120 - 90 / z, 2), src=repr(SRC_SP))
