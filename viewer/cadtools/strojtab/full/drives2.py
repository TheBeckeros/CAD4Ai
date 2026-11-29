"""Další pohony: úzké klínové řemeny (str. 527), synchronní řemeny a řemenice (str. 546-548),
kladky a bubny pro ocelová lana (str. 566-567).

  narrow_vbelt  ČSN 02 3112: section lp (datum width), l0 top width, h height, angle 40°; groove of the pulley
                is not printed in the book for SP sections -> pulley groove uses the classic table with the same lp
                (SPZ = Z 8.5, SPA = A 11, SPB = B 14, SPC = C 19) but deeper h (flagged).
  timing        ISO 5294/5296: belt (p, ht tooth height, hs belt height, s tooth width, 2 gamma, r_r, r_a), widths b;
                pulley (z min, p, delta, hr groove depth, bg groove width, r1, r2, 2u); dw = z p / pi, da = dw - 2u.
  rope_sheave   ČSN 27 1820 (str. 566): groove no. by rope d -> r, a, b, c, e, r1..r3
  rope_drum     (str. 567): groove r, a, pitch t, r1 for rope d
"""
import math

from ._core import Src, NotInTable

SRC_NV = Src("Úzké klínové řemeny", "ČSN 02 3112", 527)
SRC_TB = Src("Řemenice pro synchronní pohony", "ISO 5294 / 5296", 546)
SRC_RS = Src("Kladky a bubny pro ocelová lana", "ČSN 27 1820", 566)

NARROW = {"SPZ": (8.5, 9.7, 8.0, "Z"), "SPA": (11.0, 12.7, 10.0, "A"), "SPB": (14.0, 16.3, 13.0, "B"), "SPC": (19.0, 22.0, 18.0, "C")}
NARROW_LENGTHS = {"SPZ": [630, 710, 800, 900, 1000, 1120, 1250, 1400, 1600, 1800, 2000],
                  "SPA": [800, 900, 1000, 1120, 1250, 1400, 1600, 1800, 2000],
                  "SPB": [1250, 1400, 1600, 1800, 2000]}
FIXES = {"NARROW groove": "drážka řemenice pro úzké řemeny SP v knize není; použita klasická drážka se stejnou šířkou lp, "
                          "hloubka h dle výšky řemene (mimo knihu)"}

# timing belt: type: (p, ht, hs, s, two_gamma, r_r, r_a, widths b)
TIMING_BELT = {"MXL": (2.032, 0.51, 1.2, 1.14, 40, 0.13, 0.13, [3.2, 4.8, 6.4]),
               "XL": (5.08, 1.27, 2.30, 2.57, 50, 0.38, 0.38, [6.4, 7.9, 9.5]),
               "L": (9.525, 1.91, 3.60, 4.65, 40, 0.51, 0.51, [12.7, 19.1, 25.4]),
               "H": (12.7, 2.29, 4.30, 6.12, 40, 1.02, 1.02, [19.1, 25.4, 38.1, 50.8, 76.2]),
               "XH": (22.225, 6.35, 11.2, 12.57, 40, 1.57, 1.19, [50.8, 76.2, 101.6]),
               "XXH": (31.75, 9.53, 15.70, 19.05, 40, 2.29, 1.52, [50.8, 76.2, 101.6, 127.0])}
# timing pulley: type: (z_min, p, delta_deg, hr, bg, r1, r2, two_u)
TIMING_PULLEY = {"MXL": (10, 2.032, 28, 0.64, 0.61, 0.30, 0.23, 0.508), "XXL": (10, 3.175, 25, 0.84, 0.96, 0.30, 0.28, 0.508),
                 "XL": (10, 5.080, 25, 1.40, 1.27, 0.61, 0.61, 0.508), "L": (10, 9.525, 20, 2.13, 3.10, 0.86, 0.53, 0.762),
                 "H": (14, 12.700, 20, 2.59, 4.24, 1.47, 1.04, 1.372), "XH": (18, 22.225, 20, 6.88, 7.59, 2.01, 1.93, 2.794),
                 "XXH": (18, 31.750, 20, 10.29, 11.61, 2.69, 2.82, 3.048)}
TIMING_NOTE = "MXL z 10-23: delta 28°, bg 0,61; z >= 24: 20°, 0,64. H z 14-19: r2 1,04, z >= 20: 1,42 (str. 547)."

# rope sheave groove: no.: (r, rope d list, a, b, c, e, r1, r2, r3)
SHEAVE = {1: (2.0, [3.55, 4], 15, 10.0, 4.0, None, 5, 1.5, 1.0), 2: (2.7, [4.5, 5], 18, 12.5, 4.0, None, 6, 1.5, 1.0),
          3: (3.5, [6.3], 22, 15.0, 5.0, None, 8, 2.5, 1.5), 4: (5.0, [8, 9, 9.5], 28, 18.0, 6.0, 0.5, 10, 2.5, 1.5),
          5: (6.0, [10, 10.6, 11.2], 32, 22.0, 7.0, 0.5, 10, 2.5, 2.0), 6: (6.5, [11.8], 34, 24.0, 7.0, 1.0, 10, 2.5, 2.0),
          7: (7.0, [12.5, 13.2], 36, 25.0, 7.0, 1.0, 11, 3.0, 2.0), 8: (7.5, [14], 38, 26.0, 7.5, 1.0, 12, 3.0, 2.5),
          9: (8.5, [15, 16], 45, 30.0, 8.0, 1.0, 14, 4.0, 2.5), 10: (9.5, [17, 18], 50, 32.0, 9.0, 1.0, 16, 4.0, 3.5),
          11: (10.6, [19, 20], 54, 36.0, 10.0, 1.0, 18, 5.0, 4.0), 12: (11.8, [21.2, 22.4], 60, 39.0, 10.0, 1.5, 20, 5.0, 4.0),
          13: (13.2, [23.6, 25], 64, 43.0, 11.0, 1.5, 22, 6.0, 4.0), 14: (15.0, [26.5, 28], 72, 50.0, 12.0, 1.5, 24, 6.0, 4.0),
          15: (17.0, [30, 31.5], 82, 54.0, 12.0, 1.5, 27, 6.0, 4.0), 16: (19.0, [33.5, 35.5], 92, 63.0, 14.0, 1.5, 30, 6.0, 4.5),
          17: (21.2, [37.5, 40], 100, 67.5, 14.0, 1.5, 34, 6.0, 4.5), 18: (24.0, [42.5, 45], 110, 77.5, 16.0, 2.0, 38, 7.0, 5.0),
          19: (27.0, [47.5, 50], 125, 85.0, 18.0, 2.5, 40, 8.0, 6.0)}
# drum groove: r: (a, t, r1)
DRUM = {2.0: (1.5, 4.5, 0.5), 2.7: (2.0, 6.0, 0.5), 3.5: (2.5, 7.5, 0.5), 5.0: (3.0, 10.5, 1.0), 6.0: (3.5, 12.5, 1.0),
        6.5: (3.5, 13.0, 1.0), 7.0: (4.0, 15.0, 2.0), 7.5: (4.0, 16.0, 2.0), 8.5: (5.0, 18.0, 2.0), 9.5: (5.5, 20.0, 2.5),
        10.6: (6.0, 22.0, 2.5), 11.8: (6.5, 25.0, 3.5), 13.2: (7.5, 27.5, 3.5), 15.0: (8.5, 31.0, 3.5), 17.0: (9.0, 35.0, 4.5),
        19.0: (10.5, 40.0, 5.5), 21.2: (12.0, 45.0, 6.0), 24.0: (13.0, 50.0, 6.5), 27.0: (14.0, 55.0, 6.5)}


def narrow_vbelt(section):
    s = section.upper()
    if s not in NARROW:
        raise NotInTable(f"úzký klínový řemen {section}: SPZ, SPA, SPB, SPC")
    lp, l0, h, classic = NARROW[s]
    return dict(section=s, lp=lp, l0=l0, h=h, angle=40, classic_groove=classic, lengths=NARROW_LENGTHS.get(s, []),
                src=repr(SRC_NV))


def timing_pulley(kind, z, width=None):
    k = kind.upper()
    if k not in TIMING_PULLEY:
        raise NotInTable(f"synchronní řemenice {kind}: {list(TIMING_PULLEY)}")
    zmin, p, delta, hr, bg, r1, r2, two_u = TIMING_PULLEY[k]
    if z < zmin:
        raise NotInTable(f"řemenice {k}: nejméně {zmin} zubů")
    if k == "MXL" and z >= 24:
        delta, bg = 20, 0.64
    if k == "H" and z >= 20:
        r2 = 1.42
    dw = z * p / math.pi
    belt = TIMING_BELT.get(k)
    out = dict(kind=k, z=z, p=p, dw=round(dw, 3), da=round(dw - two_u, 3), groove_depth=hr, groove_w=bg, flank_deg=delta,
               r1=r1, r2=r2, src=repr(SRC_TB))
    if belt:
        out.update(belt_widths=belt[7], belt_hs=belt[2], belt_ht=belt[1])
        if width is not None and width not in belt[7]:
            raise NotInTable(f"řemen {k}: šířky {belt[7]}")
    return out


def timing_center_distance(kind, z1, z2, Lw):
    """Actual centre distance for belt length Lw (book formula str. 548)."""
    p = TIMING_PULLEY[kind.upper()][1]
    dw1, dw2 = z1 * p / math.pi, z2 * p / math.pi
    K = Lw / 4 - 0.393 * (dw1 + dw2)
    return round(K + math.sqrt(K * K - (dw2 - dw1) ** 2 / 8), 3)


def rope_sheave(rope_d):
    for no, (r, ds, a, b, c, e, r1, r2, r3) in SHEAVE.items():
        if rope_d in ds:
            return dict(rope_d=rope_d, groove_no=no, r=r, a=a, b=b, c=c, e=e, r1=r1, r2=r2, r3=r3, src=repr(SRC_RS))
    raise NotInTable(f"lano Ø{rope_d}: průměry {[d for v in SHEAVE.values() for d in v[1]]}")


def rope_drum(rope_d):
    s = rope_sheave(rope_d)
    a, t, r1 = DRUM[s["r"]]
    return dict(rope_d=rope_d, r=s["r"], a=a, pitch=t, r1=r1, src=repr(SRC_RS))
