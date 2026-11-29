"""Výběhy a drážky metrického závitu (kniha str. 388-391).

  runout_ext  ČSN ISO 3508 (str. 388): x = incomplete thread at the end of an external thread
              (normal ~2.5P, short ~1.25P); a = distance thread end -> head/shoulder for screws threaded
              to the head (normal 3P, short ~2P, long ~4P).
  runout_int  ČSN 02 1034 (str. 389): blind tapped hole; x max = incomplete thread, a min = drill depth beyond
              the full thread (drill depth = full thread length + a). Point 120°, countersink max 1.05 d.
  groove_ext  ČSN ISO 4755 (str. 390): undercut for an external thread up to a shoulder: dg = d - dg_sub,
              g1 min, g2 max (~3P; 2.5P/3.5P allowed), R ~0.5P, 30° flank.
  groove_int  ČSN 02 1037 (str. 391): undercut at the bottom of an internal thread: dg = d + dg_add,
              normal / narrow (g1 max, g2 min), R ~0.5P.
"""
from ._core import Src, exact, NotInTable
import re

SRC_ROE = Src("Výběhy vnějšího metrického závitu", "ČSN ISO 3508", 388)
SRC_ROI = Src("Výběhy vnitřního metrického závitu", "ČSN 02 1034", 389)
SRC_GE = Src("Drážky vnějšího metrického závitu", "ČSN ISO 4755", 390)
SRC_GI = Src("Drážky vnitřního metrického závitu", "ČSN 02 1037", 391)

COARSE = {0.8: 0.2, 1: 0.25, 1.2: 0.25, 1.4: 0.3, 1.6: 0.35, 1.8: 0.35, 2: 0.4, 2.2: 0.45, 2.5: 0.45, 3: 0.5,
          3.5: 0.6, 4: 0.7, 4.5: 0.75, 5: 0.8, 6: 1, 7: 1, 8: 1.25, 10: 1.5, 12: 1.75, 14: 2, 16: 2, 18: 2.5,
          20: 2.5, 22: 2.5, 24: 3, 27: 3, 30: 3.5, 33: 3.5, 36: 4, 39: 4, 42: 4.5, 45: 4.5, 48: 5, 52: 5,
          56: 5.5, 60: 5.5, 64: 6, 68: 6}

# P: (x_normal, x_short, a_normal, a_short, a_long)
RUNOUT_EXT = {0.2: (0.5, 0.25, 0.6, 0.4, 0.8), 0.25: (0.6, 0.3, 0.75, 0.5, 1.0), 0.3: (0.75, 0.4, 0.9, 0.6, 1.2),
              0.35: (0.9, 0.45, 1.05, 0.7, 1.4), 0.4: (1.0, 0.5, 1.2, 0.8, 1.6), 0.45: (1.1, 0.6, 1.35, 0.9, 1.8),
              0.5: (1.25, 0.7, 1.5, 1.0, 2.0), 0.6: (1.5, 0.75, 1.8, 1.2, 2.4), 0.7: (1.75, 0.9, 2.1, 1.4, 2.8),
              0.75: (1.9, 1.0, 2.25, 1.5, 3.0), 0.8: (2.0, 1.0, 2.4, 1.6, 3.2), 1: (2.5, 1.25, 3.0, 2.0, 4.0),
              1.25: (3.2, 1.6, 4.0, 2.5, 5.0), 1.5: (3.8, 1.9, 4.5, 3.0, 6.0), 1.75: (4.3, 2.2, 5.3, 3.5, 7.0),
              2: (5.0, 2.5, 6.0, 4.0, 8.0), 2.5: (6.3, 3.2, 7.5, 5.0, 10.0), 3: (7.5, 3.8, 9.0, 6.0, 12.0),
              3.5: (9.0, 4.5, 10.5, 7.0, 14.0), 4: (10.0, 5.0, 12.0, 8.0, 16.0), 4.5: (11.0, 5.5, 13.5, 9.0, 18.0),
              5: (12.5, 6.3, 15.0, 10.0, 20.0), 5.5: (14.0, 7.0, 16.5, 11.0, 22.0), 6: (15.0, 7.5, 18.0, 12.0, 24.0)}
# P: (x_n, a_n, x_short, a_short, x_long, a_long)
RUNOUT_INT = {0.2: (0.4, 1.6, 0.3, 1.0, 0.8, 2.0), 0.25: (0.5, 1.8, 0.3, 1.2, 1.0, 2.5), 0.3: (0.6, 2.0, 0.4, 1.2, 1.2, 2.8),
              0.35: (0.7, 2.2, 0.4, 1.5, 1.4, 3.2), 0.4: (0.8, 2.5, 0.6, 1.5, 1.6, 3.5), 0.45: (0.9, 3.0, 0.6, 2.0, 1.8, 4.0),
              0.5: (1.0, 3.0, 0.8, 2.0, 2.0, 5.0), 0.6: (1.2, 3.5, 0.8, 2.5, 2.4, 5.5), 0.7: (1.4, 3.5, 1.0, 2.5, 2.8, 6.0),
              0.75: (1.5, 4.0, 1.0, 2.5, 3.0, 7.0), 0.8: (1.6, 4.0, 1.2, 2.5, 3.2, 8.0), 1: (2.0, 6.0, 1.5, 4.0, 4.0, 10.0),
              1.25: (2.5, 8.0, 1.8, 4.0, 5.0, 12.0), 1.5: (3.0, 9.0, 2.0, 4.0, 6.0, 13.0), 1.75: (3.5, 11.0, 2.5, 5.0, 7.0, 16.0),
              2: (4.0, 11.0, 3.0, 5.0, 8.0, 16.0), 2.5: (5.0, 12.0, 3.5, 6.0, 10.0, 18.0), 3: (6.0, 15.0, 4.0, 7.0, 12.0, 22.0),
              3.5: (7.0, 17.0, 5.0, 8.0, 14.0, 25.0), 4: (8.0, 19.0, 6.0, 9.0, 16.0, 28.0), 4.5: (9.0, 23.0, 6.0, 11.0, 18.0, 33.0),
              5: (10.0, 26.0, 7.0, 12.0, 20.0, 37.0), 5.5: (11.0, 28.0, 8.0, 13.0, 22.0, 40.0), 6: (12.0, 28.0, 9.0, 13.0, 24.0, 42.0)}
# P: (dg_sub, g1_min, g2_max, R)
GROOVE_EXT = {0.25: (0.4, 0.40, 0.75, 0.12), 0.3: (0.5, 0.50, 0.90, 0.16), 0.35: (0.6, 0.60, 1.05, 0.16),
              0.4: (0.7, 0.60, 1.20, 0.20), 0.45: (0.7, 0.70, 1.35, 0.20), 0.5: (0.8, 0.80, 1.50, 0.20),
              0.6: (1.0, 0.90, 1.80, 0.40), 0.7: (1.1, 1.10, 2.10, 0.40), 0.75: (1.2, 1.20, 2.25, 0.40),
              0.8: (1.3, 1.30, 2.40, 0.40), 1: (1.6, 1.60, 3.00, 0.60), 1.25: (2.0, 2.00, 3.75, 0.60),
              1.5: (2.3, 2.50, 4.50, 0.80), 1.75: (2.6, 3.00, 5.25, 1.00), 2: (3.0, 3.40, 6.00, 1.00),
              2.5: (3.6, 4.40, 7.50, 1.20), 3: (4.4, 5.20, 9.00, 1.60), 3.5: (5.0, 6.20, 10.50, 1.60),
              4: (5.7, 7.00, 12.00, 2.00), 4.5: (6.4, 8.00, 13.50, 2.00), 5: (7.0, 9.00, 15.00, 2.50),
              5.5: (7.7, 11.00, 17.50, 3.20), 6: (8.3, 11.00, 18.00, 3.20)}
# P: (g1_max normal, g2_min normal, g1_max narrow, g2_min narrow, dg_add, R)
GROOVE_INT = {0.2: (0.8, 1.2, 0.5, 0.9, 0.1, 0.1), 0.25: (1.0, 1.4, 0.6, 1.0, 0.1, 0.12), 0.3: (1.2, 1.6, 0.75, 1.25, 0.1, 0.15),
              0.35: (1.4, 1.9, 0.9, 1.4, 0.2, 0.17), 0.4: (1.6, 2.2, 1.0, 1.6, 0.2, 0.20), 0.45: (1.8, 2.4, 1.1, 1.7, 0.2, 0.22),
              0.5: (2.0, 2.7, 1.25, 2.0, 0.3, 0.25), 0.6: (2.4, 3.3, 1.5, 2.4, 0.3, 0.3), 0.7: (2.8, 3.8, 1.75, 2.75, 0.3, 0.35),
              0.75: (3.0, 4.0, 1.9, 2.9, 0.3, 0.4), 0.8: (3.2, 4.2, 2.0, 3.0, 0.3, 0.4), 1: (4.0, 5.2, 2.5, 3.7, 0.5, 0.5),
              1.25: (5.0, 6.7, 3.2, 4.9, 0.5, 0.6), 1.5: (6.0, 7.8, 3.8, 5.6, 0.5, 0.75), 1.75: (7.0, 9.1, 4.3, 6.4, 0.5, 0.9),
              2: (8.0, 10.3, 5.0, 7.3, 0.5, 1.0), 2.5: (10.0, 13, 6.3, 9.3, 0.5, 1.25), 3: (12.0, 15.2, 7.5, 10.7, 0.5, 1.5),
              3.5: (14.0, 17.7, 9.0, 12.7, 0.5, 1.75), 4: (16.0, 20, 10.0, 14, 0.5, 2.0), 4.5: (18.0, 23, 11.0, 16, 0.5, 2.25),
              5: (20.0, 26, 12.5, 18.5, 0.5, 2.5), 5.5: (22.0, 28, 14.0, 20, 0.5, 2.75), 6: (24.0, 30, 15.0, 21, 0.5, 3.0)}

FIXES = {("GROOVE_INT", 4.5, "g2_min narrow"): "sken: 10; mezi 14 (P4) a 18,5 (P5), g2-g1 je jinde 3,5..6: použito 16 (tisková chyba)"}


def parse(size):
    """'M10' -> (10, 1.5); 'M10x1.25' -> (10, 1.25); number -> coarse."""
    if isinstance(size, (int, float)):
        d, P = float(size), None
    else:
        m = re.fullmatch(r"\s*M?\s*([\d.]+)\s*(?:[xX×]\s*([\d.]+))?\s*", str(size).replace(",", "."))
        if not m:
            raise ValueError(f"závit {size!r}: čekám např. 'M10' nebo 'M10x1.25'")
        d, P = float(m.group(1)), (float(m.group(2)) if m.group(2) else None)
    d = int(d) if d == int(d) else d
    if P is None:
        P = exact(COARSE, d, "Hrubý metrický závit")
    return d, P


def runout_ext(size, kind="normal"):
    d, P = parse(size)
    x_n, x_s, a_n, a_s, a_l = exact(RUNOUT_EXT, P, "Výběh vnějšího závitu (stoupání)")
    x = {"normal": x_n, "short": x_s, "long": x_n}[kind]
    a = {"normal": a_n, "short": a_s, "long": a_l}[kind]
    return dict(d=d, P=P, x=x, a=a, kind=kind, src=repr(SRC_ROE))


def runout_int(size, kind="normal"):
    d, P = parse(size)
    r = exact(RUNOUT_INT, P, "Výběh vnitřního závitu (stoupání)")
    i = {"normal": 0, "short": 2, "long": 4}[kind]
    return dict(d=d, P=P, x=r[i], a=r[i + 1], kind=kind, countersink_max=round(1.05 * d, 2), point=120, src=repr(SRC_ROI))


def groove_ext(size):
    d, P = parse(size)
    sub, g1, g2, R = exact(GROOVE_EXT, P, "Drážka vnějšího závitu (stoupání)")
    return dict(d=d, P=P, dg=round(d - sub, 3), g1=g1, g2=g2, R=R, flank=30, src=repr(SRC_GE))


def groove_int(size, narrow=False):
    d, P = parse(size)
    g1n, g2n, g1s, g2s, add, R = exact(GROOVE_INT, P, "Drážka vnitřního závitu (stoupání)")
    g1, g2 = (g1s, g2s) if narrow else (g1n, g2n)
    return dict(d=d, P=P, dg=round(d + add, 3), g1=g1, g2=g2, R=R, narrow=narrow, src=repr(SRC_GI))
