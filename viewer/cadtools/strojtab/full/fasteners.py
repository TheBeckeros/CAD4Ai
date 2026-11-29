"""Šrouby, matice, podložky: rozměry pro model (kniha str. 406, 414, 416, 426, 438).

  hex_screw    ISO 4014/4017 (ČSN EN 24014.., str. 406): s across flats, k head height, e min (A for <= M24,
               else B/C), dw bearing-face diameter, b thread length for l<=125 / 125<l<=200 / l>200.
  socket_screw ISO 4762 (ČSN 02 1143, str. 414): dk head dia, k = d, s socket, t socket depth min, da max, b.
  csk_screw    ISO 2009 slotted countersunk (str. 416): dk actual max, dk theoretical, k, b min.
  nut          ISO 4032 type 1 (m1), ISO 4033 type 2 (m2), ISO 4035 thin (m3); s, e min, dw (str. 426).
  washer       ISO 7089 / 7090 (str. 438): d1, d2, h.
CAD4Ai convention stays: screw shank = nominal d, nut / tapped hole = tap drill.
"""
from ._core import Src, exact

SRC_HEX = Src("Šrouby se šestihrannou hlavou", "ISO 4014/4017 (ČSN EN 24014)", 406)
SRC_SOC = Src("Šrouby s válcovou hlavou s vnitřním šestihranem", "ISO 4762 (ČSN 02 1143)", 414)
SRC_CSK = Src("Šrouby se zápustnou hlavou", "ISO 2009 (ČSN 02 1151)", 416)
SRC_NUT = Src("Šestihranné matice", "ISO 4032/4033/4035", 426)
SRC_WSH = Src("Ploché kruhové podložky", "ISO 7089/7090 (ČSN 02 1702)", 438)

# Md: (s, k, e_min, dw, b1, b2, b3)   b = None where the table has no value
HEX = {
    1.6: (3.2, 1.1, 3.41, 2.27, 9, None, None), 2: (4.0, 1.4, 4.32, 3.07, 10, None, None),
    2.5: (5.0, 1.7, 5.45, 4.07, 11, None, None), 3: (5.5, 2.0, 6.01, 4.47, 12, None, None),
    3.5: (6.0, 2.4, 6.58, 5.07, 13, None, None), 4: (7.0, 2.8, 7.66, 5.88, 14, None, None),
    5: (8.0, 3.5, 8.79, 6.88, 16, None, None), 6: (10.0, 4.0, 11.05, 8.88, 18, None, None),
    8: (13.0, 5.3, 14.38, 11.63, 22, 28, None), 10: (16.0, 6.4, 17.77, 14.63, 26, 32, None),
    12: (18.0, 7.5, 20.03, 16.63, 30, 36, None), 14: (21.0, 8.8, 23.36, 19.37, 34, 40, None),
    16: (24.0, 10.0, 26.75, 22.49, 38, 44, None), 18: (27.0, 11.5, 30.14, 25.34, 42, 48, None),
    20: (30.0, 12.5, 33.53, 28.19, 46, 52, None), 22: (34.0, 14.0, 37.72, 31.71, 50, 56, 69),
    24: (36.0, 15.0, 39.98, 33.61, 54, 60, 73), 27: (41.0, 17.0, 45.20, 38.00, 60, 66, 79),
    30: (46.0, 18.7, 50.85, 42.75, 66, 72, 85), 33: (50.0, 21.0, 55.37, 46.55, None, 78, 91),
    36: (55.0, 22.5, 60.79, 51.11, None, 84, 97), 39: (60.0, 25.0, 66.44, 55.86, None, 90, 103),
    42: (65.0, 26.0, 71.30, 59.95, None, 96, 109), 45: (70.0, 28.0, 76.95, 64.70, None, 102, 115),
    48: (75.0, 30.0, 82.60, 69.45, None, 108, 121), 52: (80.0, 33.0, 88.25, 74.20, None, 116, 129),
    56: (85.0, 35.0, 93.56, 78.66, None, None, 137), 60: (90.0, 38.0, 99.21, 83.41, None, None, 145),
    64: (95.0, 40.0, 104.86, 88.16, None, None, 153),
}
# Md: (dk, k, s, t_min, da_max, b)
SOCKET = {3: (5.5, 3, 2.5, 1.3, 3.6, 18), 4: (7.0, 4, 3, 2.0, 4.7, 20), 5: (8.5, 5, 4, 2.5, 5.7, 22),
          6: (10.0, 6, 5, 3.0, 6.8, 24), 8: (13.0, 8, 6, 4.0, 9.2, 28), 10: (16.0, 10, 8, 5.0, 11.2, 32),
          12: (18.0, 12, 10, 6.0, 13.7, 36), 16: (24.0, 16, 14, 8.0, 17.7, 44), 20: (30.0, 20, 17, 10.0, 22.4, 52),
          24: (36.0, 24, 19, 12.0, 26.4, 60), 30: (45.0, 30, 22, 15.5, 33.4, 72)}
# Md: (dk actual max, dk theoretical max, k, b_min, l_min, l_max)
CSK = {1.6: (3.00, 3.60, 1.00, 25, 2.5, 16), 2: (3.80, 4.40, 1.20, 25, 3, 20), 2.5: (4.70, 5.50, 1.50, 25, 4, 25),
       3: (5.50, 6.30, 1.65, 25, 5, 30), 3.5: (7.30, 8.20, 2.35, 38, 6, 35), 4: (8.40, 9.40, 2.70, 38, 6, 40),
       5: (9.30, 10.40, 2.70, 38, 8, 50), 6: (11.30, 12.60, 3.30, 38, 8, 60), 8: (15.80, 17.30, 4.65, 38, 10, 80),
       10: (18.30, 20.00, 5.00, 38, 12, 80)}
# Md: (s, e_min, dw, m1 type1, m2 type2 or None, m3 thin)
NUT = {1.6: (3.2, 3.41, 2.4, 1.3, None, 1.0), 2: (4.0, 4.32, 3.1, 1.6, None, 1.2), 2.5: (5.0, 5.45, 4.1, 2.0, None, 1.6),
       3: (5.5, 6.01, 4.6, 2.4, None, 1.8), 3.5: (6.0, 6.58, 5.0, 2.8, None, 2.0), 4: (7.0, 7.66, 5.9, 3.2, None, 2.2),
       5: (8.0, 8.79, 6.9, 4.7, 5.1, 2.7), 6: (10.0, 11.05, 8.9, 5.2, 5.7, 3.2), 8: (13.0, 14.38, 11.6, 6.8, 7.5, 4.0),
       10: (16.0, 17.77, 14.6, 8.4, 9.3, 5.0), 12: (18.0, 20.03, 16.6, 10.8, 12.0, 6.0),
       14: (21.0, 23.35, 19.6, 12.8, 14.1, 7.0), 16: (24.0, 26.75, 22.5, 14.8, 16.4, 8.0),
       18: (27.0, 29.56, 24.9, 15.8, 17.6, 9.0), 20: (30.0, 32.95, 27.7, 18.0, 20.3, 10.0),
       22: (34.0, 37.29, 31.4, 19.4, 21.8, 11.0), 24: (36.0, 39.55, 33.3, 21.5, 23.9, 12.0),
       27: (41.0, 45.20, 38.0, 22.5, 26.7, 13.5), 30: (46.0, 50.85, 42.8, 25.6, 28.6, 15.0),
       33: (50.0, 55.37, 46.6, 28.7, 32.5, 16.5), 36: (55.0, 60.79, 51.1, 31.0, 34.7, 18.0),
       39: (60.0, 66.44, 55.9, 33.4, None, 19.5), 42: (65.0, 71.03, 60.0, 34, None, 21.0),
       45: (70.0, 76.95, 64.7, 36, None, 22.5), 48: (75.0, 82.60, 69.5, 38, None, 24.0),
       52: (80.0, 88.25, 74.2, 42, None, 26.0), 56: (85.0, 93.56, 78.7, 45, None, 28.0),
       60: (90.0, 99.21, 83.4, 48, None, 30.0), 64: (95.0, 104.86, 88.2, 51, None, 32.0)}
NUT_NOT_RECOMMENDED = [3.5, 14, 18, 22, 27, 33, 39, 45, 52, 60]
# Md: (d1, d2, h)
WASHER = {1.6: (1.7, 4, 0.3), 2: (2.2, 5, 0.3), 2.5: (2.7, 6, 0.5), 3: (3.2, 7, 0.5), 3.5: (3.7, 8, 0.5),
          4: (4.3, 9, 0.8), 5: (5.3, 10, 1.0), 6: (6.4, 12, 1.6), 7: (7.4, 14, 1.6), 8: (8.4, 16, 1.6),
          10: (10.5, 20, 2.0), 12: (13.0, 24, 2.5), 14: (15.0, 28, 2.5), 16: (17.0, 30, 3.0), 18: (19.0, 34, 3.0),
          20: (21.0, 37, 3.0), 22: (23.0, 39, 3.0), 24: (25.0, 44, 4.0), 27: (28.0, 50, 4.0), 30: (31.0, 56, 4.0),
          33: (34.0, 60, 5.0), 36: (37.0, 66, 5.0), 39: (40.0, 72, 6.0), 42: (43.0, 78, 7.0), 45: (46.0, 85, 7.0),
          48: (50.0, 92, 8.0)}
UNCERTAIN = ["matice M27 m1 = 22,5 podle knihy (ISO 4032 uvádí 23,8)",
             "šroub ISO 4014: b pro l > 200 u M20 v knize chybí (ISO: 65)"]


def _md(size):
    from .threads import parse
    return parse(size)[0]


def hex_screw(size, length=None):
    d = _md(size)
    s, k, e, dw, b1, b2, b3 = exact(HEX, d, "Šroub se šestihrannou hlavou")
    b = None
    if length is not None:
        b = b1 if length <= 125 else (b2 if length <= 200 else b3)
        if b is not None and b >= length:
            b = None  # fully threaded (ISO 4017)
    return dict(d=d, s=s, k=k, e_min=e, dw=dw, b=b, b_by_length=(b1, b2, b3), src=repr(SRC_HEX))


def socket_screw(size):
    d = _md(size)
    dk, k, s, t, da, b = exact(SOCKET, d, "Šroub ISO 4762")
    return dict(d=d, dk=dk, k=k, s=s, t_min=t, da_max=da, b=b, src=repr(SRC_SOC))


def csk_screw(size):
    d = _md(size)
    dk, dkt, k, b, lmin, lmax = exact(CSK, d, "Šroub se zápustnou hlavou ISO 2009")
    return dict(d=d, dk=dk, dk_theoretical=dkt, k=k, b_min=b, l_range=(lmin, lmax), angle=90, src=repr(SRC_CSK))


def nut(size, kind="normal"):
    d = _md(size)
    s, e, dw, m1, m2, m3 = exact(NUT, d, "Šestihranná matice")
    m = {"normal": m1, "type2": m2, "thin": m3}[kind]
    return dict(d=d, s=s, e_min=e, dw=dw, m=m, m1=m1, m2=m2, m3=m3, recommended=d not in NUT_NOT_RECOMMENDED,
                src=repr(SRC_NUT))


def washer(size):
    d = _md(size)
    d1, d2, h = exact(WASHER, d, "Podložka ISO 7089")
    return dict(d=d, d1=d1, d2=d2, h=h, src=repr(SRC_WSH))
