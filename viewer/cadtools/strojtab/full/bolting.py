"""Šroubové spoje: díry pro šrouby, zahloubení, prostor pro klíč, hloubky děr pro závrtné šrouby (kniha str. 392-399, 419).

  clearance    ČSN EN 20273 (str. 395-396): through hole D, series fine (H12) / medium (H13) / coarse (H14).
               Book note: chamfer the hole edge so the screw's head fillet does not sit on the edge.
  cb_hex       ČSN 02 1020 (str. 392): counterbore for hex head screw / hex nut with washer:
               d1 hole (fine/medium), d2 max (relief), D1 counterbore, t1 min depth (screw head), t2 min..max (nut+washer), s wrench.
  cb_socket    ČSN 02 1024 (str. 393): counterbore for cylinder heads: d1, D1 (H13 small / H14 large sizes),
               t1 min (ISO 1207 slotted cheese head), t2 min (ČSN 02 1143 = socket head cap screw ~ ISO 4762),
               t3 min (socket head + washer ČSN 02 1740).
  csk          ČSN 02 1023 (str. 394): 90° countersink for countersunk heads: d1 hole, t ~ head depth, t1 cylindrical lip, D1.
  wrench_open  ČSN 23 0605 tab. A (str. 399): space for open-end wrenches (a, R = 7/8 s, b, r; pitch 2s).
  wrench_box   ČSN 23 0605 tab. B: box/socket wrenches: m (wall to centre), r (radius), t (pitch).
  stud_hole    ČSN 02 1051 (str. 419): blind hole for studs: t_min drill depth, b thread depth, by material.
Not modelled: tolerances (H12...), bolt calculations (str. 396-398; brief: no calculations).
"""
from ._core import Src, exact, NotInTable

SRC_CL = Src("Díry pro šrouby", "ČSN EN 20273", 395)
SRC_CBH = Src("Válcové zahloubení pro šestihranné hlavy a matice", "ČSN 02 1020", 392)
SRC_CBS = Src("Válcové zahloubení pro válcové hlavy", "ČSN 02 1024", 393)
SRC_CSK = Src("Kuželové osazené zahloubení", "ČSN 02 1023", 394)
SRC_WR = Src("Prostor pro klíče", "ČSN 23 0605", 399)
SRC_STUD = Src("Hloubka děr pro závrtné šrouby", "ČSN 02 1051", 419)

# Md: (fine, medium, coarse)
CLEARANCE = {
    1.0: (1.1, 1.2, 1.3), 1.2: (1.3, 1.4, 1.5), 1.4: (1.5, 1.6, 1.8), 1.6: (1.7, 1.8, 2.0), 1.8: (2.0, 2.1, 2.2),
    2.0: (2.2, 2.4, 2.6), 2.5: (2.7, 2.9, 3.1), 3.0: (3.2, 3.4, 3.6), 3.5: (3.7, 3.9, 4.2), 4.0: (4.3, 4.5, 4.8),
    4.5: (4.8, 5.0, 5.3), 5.0: (5.3, 5.5, 5.8), 6.0: (6.4, 6.6, 7.0), 7.0: (7.4, 7.6, 8.0), 8.0: (8.4, 9.0, 10.0),
    10.0: (10.5, 11.0, 12.0), 12: (13, 13.5, 14.5), 14: (15, 15.5, 16.5), 16: (17, 17.5, 18.5), 18: (19, 20, 21),
    20: (21, 22, 24), 22: (23, 24, 26), 24: (25, 26, 28), 27: (28, 30, 32), 30: (31, 33, 35), 33: (34, 36, 38),
    36: (37, 39, 42), 39: (40, 42, 45), 42: (43, 45, 48), 45: (46, 48, 52), 48: (50, 52, 56), 52: (54, 56, 62),
    56: (58, 62, 66), 60: (62, 66, 70), 64: (66, 70, 74), 68: (70, 74, 78), 72: (74, 78, 82), 76: (78, 82, 86),
    80: (82, 86, 91), 85: (87, 91, 96), 90: (93, 96, 101), 95: (98, 101, 107), 100: (104, 107, 112),
    105: (109, 112, 117), 110: (114, 117, 122), 115: (119, 122, 127), 120: (124, 127, 132), 125: (129, 132, 137),
    130: (134, 137, 144), 140: (144, 147, 155),
}
SERIES = {"fine": 0, "medium": 1, "coarse": 2, "jemná": 0, "střední": 1, "hrubá": 2}

# Md: (d1 fine, d1 medium, d2 max or None, D1, t1 min, t2 min, t2 max, wrench s)
CB_HEX = {
    4: (4.3, 4.5, None, 13, 3.5, 5, 10, 7), 5: (5.3, 5.5, None, 15, 4.5, 6, 11, 8),
    6: (6.4, 6.6, None, 18, 5, 8, 13, 10), 7: (7.4, 7.6, None, 20, 6, 9, 19, 11),
    8: (8.4, 9, None, 24, 6.5, 10, 20, 13), 10: (10.5, 11, 11.7, 28, 8, 12, 22, 17),
    12: (13, 14, 15, 34, 9, 15, 25, 19), 14: (15, 16, 17, 36, 10, 17, 27, 22),
    16: (17, 18, 19, 40, 11.5, 19, 29, 24), 18: (19, 20, 21, 43, 13.5, 21, 31, 27),
    20: (21, 22, 23, 48, 14.5, 23, 33, 30), 22: (23, 24, 26, 53, 15.5, 25, 35, 32),
    24: (25, 26, 28, 57, 16.5, 27, 37, 36), 27: (28, 30, 34, 60, 18.5, 30, 40, 41),
    30: (31, 33, 36, 68, 21, 33, 43, 45), 33: (34, 36, 39, 75, 23, 35, 45, 50),
    36: (37, 39, 42, 82, 25, 38, 48, 55), 39: (40, 42, 45, 90, 27, 41, 51, 60),
}
CB_HEX_NOT_RECOMMENDED = [7, 14, 18, 22, 27, 33, 39]

# Md: (d1, d2 max or None, D1, t1 min or None, t2 min or None, t3 min or None)
CB_SOCKET = {
    2: (2.2, None, 4.3, 1.6, None, None), 3: (3.2, None, 6, 2.4, None, None), 4: (4.3, None, 8, 3.2, 4.6, 5.8),
    5: (5.3, None, 10, 4, 5.7, 7.2), 6: (6.4, None, 11, 4.5, 6.8, 8.3), 8: (8.4, None, 15, 6, 9, 11),
    10: (10.5, 11.7, 18, 7, 11, 13.5), 12: (13, 15, 20, 8, 13, 15.5), 14: (15, 17, 24, 9, 15, 18.2),
    16: (17, 19, 26, 10.5, 17.5, 21), 18: (19, 21, 30, 11.5, None, None), 20: (21, 23, 34, 12.5, 21.5, 25),
    24: (25, 28, 40, None, 25.5, 31), 30: (31, 36, 48, None, 32, 38), 36: (37, 42, 57, None, 38, 45),
    42: (43, 48, 68, None, 44, 52),
}
CB_SOCKET_NOT_RECOMMENDED = [14, 18]

# Md: (d1, t ~, t1, D1)
CSK = {1: (1.1, 0.7, 0.2, 2.1), 1.2: (1.3, 0.75, 0.2, 2.4), 1.6: (1.7, 1.0, 0.2, 3.3), 2: (2.2, 1.1, 0.2, 4.0),
       2.5: (2.7, 1.3, 0.2, 4.9), 3: (3.2, 1.65, 0.4, 5.7), 4: (4.3, 2.2, 0.45, 8.7), 5: (5.3, 2.6, 0.5, 9.5),
       6: (6.4, 3.0, 0.5, 11.4), 8: (8.4, 4.0, 0.5, 15.4), 10: (10.5, 5.0, 1, 18.5), 12: (13.0, 5.75, 1, 22.5),
       16: (17.0, 7.25, 1, 28), 20: (21.0, 9, 1, 37)}

# open-end wrench space, s: (a, R = 7/8 s, b, r)   (s/2 and 2s are derived)
WRENCH_OPEN = {5.5: (3.5, 5, 21, 9.5), 6: (4, 5.5, 21, 9.5), 7: (4.5, 6.5, 24, 11), 8: (5, 7, 27, 12.5),
               9: (6, 8, 30, 14), 10: (6.5, 9, 32, 15), 11: (7, 9.5, 35, 16.5), 12: (7.5, 10.5, 39, 18.5),
               13: (8, 11.5, 42, 20), 14: (9, 12.5, 44, 21), 17: (11, 15, 50, 24), 19: (12, 17, 54, 26),
               22: (14, 19.5, 62, 30), 24: (15, 21, 66, 32), 27: (17, 24, 74, 36), 30: (19, 26.5, 82, 40),
               32: (20, 28, 86, 42), 36: (22.6, 31.5, 94, 46), 41: (26, 36, 106, 52), 46: (29, 40.5, 118, 58),
               50: (31.6, 44, 126, 62), 55: (34.5, 48.5, 138, 68), 60: (37.5, 52.5, 160, 79),
               65: (41, 57, 162, 80), 70: (44, 61.5, 172, 85), 75: (47, 66, 184, 91), 80: (50, 70, 196, 97)}
# box wrench space, s: (m, r, t)
WRENCH_BOX = {5.5: (5, 7, 11), 7: (6, 7, 12), 8: (8, 9, 15), 9: (8, 9, 15), 10: (10, 10, 16), 11: (12, 11, 18),
              13: (14, 15, 24), 14: (14, 15, 24), 17: (18, 17, 27), 19: (18, 18, 29), 22: (20, 20, 33),
              24: (24, 22, 36), 27: (30, 25, 41), 30: (32, 28, 46), 32: (36, 30, 49), 36: (40, 32, 53),
              41: (43, 36, 60), 46: (50, 40, 67), 50: (54, 44, 73), 55: (60, 48, 80), 60: (65, 53, 88)}
WRENCH_NOT_FOR_NEW = [9, 14]

# stud hole: Md: (steel t_min, steel b, cast iron t_min, b, aluminium t_min, b)  None = not given
STUD = {4: (7.5, 4, 8.5, 5, 11.5, 8), 5: (9, 5, 10.5, 6.5, 14, 10), 6: (12, 6, 13.5, 7.5, 18, 12),
        8: (16, 8, 18, 10, 24, 16), 10: (19, 10, 21, 12, 29, 20), 12: (23, 12, 26, 15, 35, 24),
        14: (25, 14, 29, 18, 39, 28), 16: (27, 16, 31, 20, 43, 32), 18: (30, 18, 34, 22, 48, 36),
        20: (32, 20, 37, 25, 52, 40), 22: (34, 22, 40, 28, 56, 44), 24: (39, 24, 45, 30, 63, 48),
        27: (42, 27, 50, 35, None, None), 30: (47, 30, 55, 38, None, None), 33: (50, 33, 59, 42, None, None),
        36: (51, 36, 60, 45, None, None), 39: (54, 39, 65, 50, None, None), 42: (57, 42, 67, 52, None, None),
        45: (60, 45, 73, 58, None, None), 48: (63, 48, 75, 60, None, None), 52: (67, 52, 80, 65, None, None)}
STUD_NOTE = "M36 a větší: jemný závit x3. Úhel špičky 60°, dovoleno 90° nebo 120°. Zahloubení max 1,05 d."
UNCERTAIN = [
    "ČSN 02 1020 (1983): klíče a díry d1 podle starší ČSN řady (M10 klíč 17, M12 19, M14 22, M22 32); D1 hlavu ISO pojme",
    "ČSN 02 1023: D1 pro M8 = 15,4 je menší než hlava ISO 2009 (dk 15,8); light.csk_hole bere větší hodnotu","prostor pro klíč tab. A: hodnoty a pro s = 36, 50 čteny jako 22,6 a 31,6 (sken)"]


def _md(size):
    from .threads import parse
    return parse(size)[0]


def clearance(size, series="medium"):
    d = _md(size)
    return dict(d=d, D=exact(CLEARANCE, d, "Díra pro šroub")[SERIES[series]], series=series, src=repr(SRC_CL))


def cb_hex(size):
    d = _md(size)
    d1f, d1m, d2, D1, t1, t2a, t2b, s = exact(CB_HEX, d, "Zahloubení pro šestihran")
    return dict(d=d, d1_fine=d1f, d1_medium=d1m, d2_max=d2, D1=D1, t1_min=t1, t2_min=t2a, t2_max=t2b, s=s,
                recommended=d not in CB_HEX_NOT_RECOMMENDED, src=repr(SRC_CBH))


def cb_socket(size):
    d = _md(size)
    d1, d2, D1, t1, t2, t3 = exact(CB_SOCKET, d, "Zahloubení pro válcovou hlavu")
    return dict(d=d, d1=d1, d2_max=d2, D1=D1, t1_min=t1, t2_min=t2, t3_min=t3,
                recommended=d not in CB_SOCKET_NOT_RECOMMENDED, src=repr(SRC_CBS))


def csk(size):
    d = _md(size)
    d1, t, t1, D1 = exact(CSK, d, "Kuželové zahloubení")
    return dict(d=d, d1=d1, t=t, t1=t1, D1=D1, angle=90, src=repr(SRC_CSK))


def wrench_open(s):
    a, R, b, r = exact(WRENCH_OPEN, s, "Prostor pro otevřený klíč")
    return dict(s=s, half=s / 2, pitch=2 * s, a=a, R=R, b=b, r=r, src=repr(SRC_WR))


def wrench_box(s):
    m, r, t = exact(WRENCH_BOX, s, "Prostor pro zavřený klíč")
    return dict(s=s, m=m, r=r, t=t, src=repr(SRC_WR))


def stud_hole(size, material="steel"):
    d = _md(size)
    row = exact(STUD, d, "Hloubka díry pro závrtný šroub")
    i = {"steel": 0, "ocel": 0, "cast_iron": 2, "litina": 2, "aluminium": 4, "hlinik": 4}[material]
    t, b = row[i], row[i + 1]
    if t is None:
        raise NotInTable(f"závrt {size} pro {material} není v tabulce")
    return dict(d=d, material=material, t_min=t, b=b, src=repr(SRC_STUD))
