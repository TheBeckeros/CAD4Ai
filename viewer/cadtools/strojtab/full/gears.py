"""Ozubená kola: moduly (ČSN 01 4608, kniha str. 159) a geometrie podle vzorců knihy
(čelní přímá str. 568-569, šikmá str. 571, kuželová str. 589, šneková str. 593-594).

Standard basic rack: alpha = 20°, ha* = 1, hf* = 1.25 (c* = 0.25). For the model the teeth are usually
represented by tip/root cylinders (or a real involute by another tool); what matters for the assembly is
d, da, df, b and the centre distance a - all from here.
Undercut: z >= 14 needs no correction (book: z1 >= 14 practically, z >= 17 theoretically); x = (14 - z) / 17.
"""
import math

from ._core import Src, NotInTable

SRC_M = Src("Ozubená kola. Moduly", "ČSN 01 4608", 159)
SRC_SP = Src("Výpočet čelních ozubených kol", "ČSN 01 4686", 568)
SRC_BV = Src("Kuželová soukolí", "ČSN 01 4686", 589)
SRC_WM = Src("Šneková soukolí", "ČSN 01 4780", 593)

MODULE_1 = [0.05, 0.06, 0.08, 0.1, 0.12, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0,
            4.0, 5, 6, 8, 10, 12, 16, 20, 25, 32, 40, 50, 60, 80, 100]
MODULE_2 = [0.055, 0.07, 0.09, 0.11, 0.14, 0.18, 0.22, 0.28, 0.35, 0.45, 0.55, 0.7, 0.9, 1.125, 1.375, 1.75, 2.25,
            2.75, 3.5, 4.5, 5.5, 7.0, 9.0, 11.0, 14.0, 18.0, 22.0, 28.0, 36.0, 45.0, 55.0, 70.0, 90.0]
MODULE_EXTRA = [3.75, 4.25, 6.5]  # allowed in tractor industry
HA, HF, ALPHA = 1.0, 1.25, 20.0
# worm drive choice (str. 594): u: (z1, z2, q)
WORM_CHOICE = {8: (4, 32, 8), 10: (4, 40, 10), 12.5: (4, 50, 12.5), 16: (2, 32, 8), 20: (2, 40, 10), 25: (2, 50, 12.5),
               31.5: (1, 32, 8), 40: (1, 40, 10), 50: (1, 50, 12.5), 63: (1, 63, 16)}


def check_module(m):
    if m in MODULE_1:
        return 1
    if m in MODULE_2 or m in MODULE_EXTRA:
        return 2
    near = sorted(MODULE_1 + MODULE_2, key=lambda v: abs(v - m))[:3]
    raise NotInTable(f"modul {m} není normalizovaný; nejbližší {near}")


def inv(a):
    return math.tan(a) - a


def spur(m, z, x=0.0, beta=0.0, b=None):
    """One cylindrical gear (straight beta = 0 or helical beta in degrees, m = normal module)."""
    series = check_module(m)
    if z < 14 and x < (14 - z) / 17 - 1e-9:
        raise NotInTable(f"z = {z} < 14 podřezání: posunutí x >= {(14 - z) / 17:.3f} (kniha: x = (14 - z)/17)")
    cb = math.cos(math.radians(beta))
    d = z * m / cb
    return dict(m=m, module_series=series, z=z, x=x, beta=beta, d=round(d, 3), da=round(d + 2 * m * (HA + x), 3),
                df=round(d - 2 * m * (HF - x), 3), db=round(d * math.cos(math.atan(math.tan(math.radians(ALPHA)) / cb)), 3),
                p=round(math.pi * m, 4), s=round(m * (math.pi / 2 + 2 * x * math.tan(math.radians(ALPHA))), 4),
                h=round(m * (HA + HF), 3), b=b, src=repr(SRC_SP))


def spur_pair(m, z1, z2, x1=0.0, x2=0.0, beta=0.0):
    """Gear pair: centre distance a (zero shift) / aw (with shift, book formulas), tip shortening dy."""
    a_rad = math.radians(ALPHA)
    cb = math.cos(math.radians(beta))
    at = math.atan(math.tan(a_rad) / cb)
    a = m * (z1 + z2) / (2 * cb)
    xs = x1 + x2
    if abs(xs) < 1e-12:
        aw, dy = a, 0.0
    else:
        inv_w = 2 * xs * math.tan(a_rad) / (z1 + z2) + inv(at)
        lo, hi = 0.0, 1.5
        for _ in range(80):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if inv(mid) < inv_w else (lo, mid)
        aw = a * math.cos(at) / math.cos(lo)
        dy = xs - (aw - a) / m
    g1, g2 = spur(m, z1, x1, beta), spur(m, z2, x2, beta)
    g1["da"] = round(g1["da"] - 2 * m * dy, 3)
    g2["da"] = round(g2["da"] - 2 * m * dy, 3)
    return dict(m=m, z1=z1, z2=z2, u=round(z2 / z1, 4), a=round(a, 3), aw=round(aw, 3), dy=round(dy, 4),
                gear1=g1, gear2=g2, src=repr(SRC_SP))


def bevel_pair(m, z1, z2, b=None, sigma=90.0):
    """Straight bevel pair, outer (normalized) module m. delta = pitch cone angles, Re outer cone distance."""
    check_module(m)
    S = math.radians(sigma)
    u = z2 / z1
    d1 = math.atan(math.sin(S) / (u + math.cos(S)))
    d2 = S - d1
    de1, de2 = m * z1, m * z2
    Re = 0.5 * de1 / math.sin(d1)
    if b is not None and b > Re / 3 + 1e-9:
        raise NotInTable(f"šířka b {b} > Re/3 = {Re / 3:.1f} (běžná mez pro kuželová kola)")
    return dict(m=m, z1=z1, z2=z2, u=round(u, 4), delta1=round(math.degrees(d1), 4), delta2=round(math.degrees(d2), 4),
                de1=de1, de2=de2, Re=round(Re, 3), dae1=round(de1 + 2 * m * math.cos(d1), 3),
                dae2=round(de2 + 2 * m * math.cos(d2), 3), b_max=round(Re / 3, 2), src=repr(SRC_BV))


def worm_pair(m, u=None, z1=None, z2=None, q=None, x=0.0):
    """Worm + worm wheel (axial module m). Choose u (book table) or z1, z2, q."""
    check_module(m)
    if u is not None:
        if u not in WORM_CHOICE:
            raise NotInTable(f"šnekový převod u = {u}: {sorted(WORM_CHOICE)}")
        z1, z2, q = WORM_CHOICE[u]
    d1 = q * m
    d2 = z2 * m
    a = 0.5 * (d1 + d2) + x * m
    vstar = {1: 1.0, 2: 0.75, 4: 0.5}.get(z1, 0.75)
    da2 = d2 + 2 * m * (1 + x)
    b1 = (11 + 0.06 * z2) * m if z1 <= 2 else (12.5 + 0.09 * z2) * m
    b2 = 0.75 * (1 + 2 / q) * m * q if z1 <= 3 else 0.67 * (1 + 2 / q) * m * q
    return dict(m=m, z1=z1, z2=z2, q=q, u=round(z2 / z1, 3), d1=d1, da1=d1 + 2 * m, df1=d1 - 2.4 * m, d2=d2,
                da2=round(da2, 3), dae2=round(da2 + 2 * vstar * m, 3), df2=round(d2 - 2 * m * (1.2 - x), 3),
                a=round(a, 3), gamma=round(math.degrees(math.atan(z1 / q)), 3), b1=round(b1, 1), b2=round(b2, 1),
                src=repr(SRC_WM))
