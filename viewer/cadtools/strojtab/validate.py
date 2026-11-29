"""Self-check of the full library: physical consistency + monotonic series. Run: python -m cadtools.strojtab.validate  (from viewer/ or ~/.CAD4Ai/lib)
Exit code 1 on any error. Catches typos in transcribed tables (a wrong digit breaks a series or a fit).
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from cadtools.strojtab.full import circlips as C, keys as K, edges as E, shafts as S, threads as T, bearings as B  # noqa: E402

ERR, WARN = [], []


def err(m):
    ERR.append(m)


def mono(name, seq, strict=False, tol=0.0):
    for i in range(1, len(seq)):
        a, b = seq[i - 1][1], seq[i][1]
        if (b < a - tol) or (strict and b <= a):
            err(f"{name}: řada neroste u {seq[i - 1][0]} -> {seq[i][0]} ({a} -> {b})")


# --- circlips
for d in C.SHAFT_SIZES:
    r = C.shaft(d)
    if not r["d3"] < r["d2"] < d: err(f"kroužek hřídel {d}: musí platit d3 < d2 < d1 ({r['d3']}, {r['d2']})")
    if not 0 < r["m"] - r["s"] <= 0.3 + 1e-9: err(f"kroužek hřídel {d}: m - s = {r['m'] - r['s']:.2f} mimo (0; 0,3]")
    if not r["d4"] > d: err(f"kroužek hřídel {d}: d4 {r['d4']} <= d1")
    if not 0.15 <= r["depth"] <= 0.06 * d + 1.5: err(f"kroužek hřídel {d}: hloubka drážky {r['depth']} podezřelá")
    if not 0 < d - r["d3"] <= 0.12 * d + 2: err(f"kroužek hřídel {d}: d1-d3 = {d - r['d3']:.2f} podezřelé")
for d in C.BORE_SIZES:
    r = C.bore(d)
    if not d < r["d2"] < r["d3"]: err(f"kroužek díra {d}: musí platit d1 < d2 < d3 ({r['d2']}, {r['d3']})")
    if not 0 < r["m"] - r["s"] <= 0.3 + 1e-9: err(f"kroužek díra {d}: m - s mimo (0; 0,3]")
    if not r["d4"] < d: err(f"kroužek díra {d}: d4 >= d1")
    if not 0.15 <= r["depth"] <= 0.06 * d + 1.5: err(f"kroužek díra {d}: hloubka drážky {r['depth']} podezřelá")
for col in ("d2", "d3", "d4", "s", "m", "n"):
    mono(f"kroužek hřídel {col}", [(d, C.shaft(d)[col]) for d in C.SHAFT_SIZES], strict=col in ("d2", "d3", "d4"))
    mono(f"kroužek díra {col}", [(d, C.bore(d)[col]) for d in C.BORE_SIZES], strict=col in ("d2", "d3", "d4"))
# depth must not jump around: neighbours within factor 2
for name, fn, sizes in (("hřídel", C.shaft, C.SHAFT_SIZES), ("díra", C.bore, C.BORE_SIZES)):
    for a, b in zip(sizes, sizes[1:]):
        da, db = fn(a)["depth"], fn(b)["depth"]
        if db < da * 0.6 or db > da * 2.0:
            err(f"kroužek {name}: skok hloubky drážky {a}->{b}: {da} -> {db}")

# --- keys
prev = None
for row in K.PARALLEL:
    lo, hi, b, h, f, lmin, lmax, t, t1, R1 = row
    if prev and prev[1] != lo: err(f"pero: rozsahy navazují špatně {prev[:2]} -> {(lo, hi)}")
    if not -1e-9 <= t + t1 - h <= 0.5: err(f"pero {b}x{h}: t + t1 = {t + t1:.2f} mimo [h; h+0,5] (přesah nebo velká mezera)")
    if not t < h: err(f"pero {b}x{h}: t >= h")
    if lmin not in K.LENGTHS or lmax not in K.LENGTHS: err(f"pero {b}x{h}: krajní délka mimo řadu délek")
    if not R1 <= b / 2: err(f"pero {b}x{h}: R1 > b/2")
    prev = row
mono("pero b", [(r[0], r[2]) for r in K.PARALLEL], strict=True)
mono("pero t", [(r[0], r[7]) for r in K.PARALLEL], tol=0.25)  # 38-44 has t smaller than 30-38? no: checked
for lo, hi, b, f, c, rows in K.WOODRUFF:
    for h, D, l, t in rows:
        if not t < h: err(f"Woodruff {b}x{h}: t >= h")
        if not t + c >= h - 0.01: err(f"Woodruff {b}x{h}: t + t1 = {t + c} < h (přesah)")
        if not l < D: err(f"Woodruff {b}x{h}: l >= D")

# --- undercuts / edges
for tab, name in ((E.UC_FG, "zápich F/G"), (E.UC_FG_ALT, "zápich F/G stříd."), (E.UC_D, "zápich D")):
    for col in range(2, len(tab[0])):
        mono(f"{name} sloupec {col}", [(r[0], r[col]) for r in tab])
if sorted(E.EDGE_R1) != E.EDGE_R1: err("řada zaoblení 1 neseřazena")

# --- shaft ends
mono("konec hřídele l dlouhá", [(g[0], g[2]) for g in S.END_L], strict=True)
mono("konec hřídele l krátká", [(g[0], g[3]) for g in S.END_L if g[3]], strict=True)
for d in S.END_D1 + S.END_D2:
    e = S.shaft_end(d)
    if e["l_short"] and e["l_short"] >= e["l_long"]: err(f"konec hřídele {d}: krátká >= dlouhá")
mono("středicí důlek A D2", sorted((k, v[1]) for k, v in S.CENTER.items()), strict=True)

# --- threads
Ps = sorted(T.RUNOUT_EXT)
for i in range(5):
    mono(f"výběh vnější sl.{i}", [(P, T.RUNOUT_EXT[P][i]) for P in Ps])
for i in range(6):
    mono(f"výběh vnitřní sl.{i}", [(P, T.RUNOUT_INT[P][i]) for P in sorted(T.RUNOUT_INT)])
for i in range(4):
    mono(f"drážka vnější sl.{i}", [(P, T.GROOVE_EXT[P][i]) for P in sorted(T.GROOVE_EXT)])
for i in range(6):
    mono(f"drážka vnitřní sl.{i}", [(P, T.GROOVE_INT[P][i]) for P in sorted(T.GROOVE_INT)])
for P, (sub, g1, g2, R) in T.GROOVE_EXT.items():
    if not g1 < g2: err(f"drážka vnější P{P}: g1 >= g2")
for P, r in T.GROOVE_INT.items():
    if not (r[0] < r[1] and r[2] < r[3]): err(f"drážka vnitřní P{P}: g1 >= g2")
for d, P in T.COARSE.items():
    for tab in (T.RUNOUT_EXT, T.RUNOUT_INT):
        if P not in tab and P != 0.2: err(f"M{d}: stoupání {P} chybí ve výbězích")

# --- bearings
for ser in ("60", "62", "63", "64"):
    codes = sorted(c for c in B.BALL if c.startswith(ser))
    mono(f"ložiska {ser} d", [(c, B.BALL[c][0]) for c in codes], strict=True)
    mono(f"ložiska {ser} D", [(c, B.BALL[c][1]) for c in codes], strict=True)
    mono(f"ložiska {ser} B", [(c, B.BALL[c][2]) for c in codes])
    mono(f"ložiska {ser} r", [(c, B.BALL[c][3]) for c in codes])
    mono(f"ložiska {ser} hmotnost", [(c, B.BALL[c][6]) for c in codes], strict=True)
for c in B.BALL:
    r = B.ball(c)
    if not r["da_min"] < r["Da_max"]: err(f"ložisko {c}: osazení na hřídeli a v tělese se překrývají")
    if r["ras_max"] > r["r_s_min"] + 1e-9: err(f"ložisko {c}: zaoblení osazení > sražení ložiska")
    nn = int(c[2:])
    if nn >= 4 and r["d"] != 5 * nn: err(f"ložisko {c}: d = {r['d']} != 5 x {nn}")

# --- bolting + fasteners
from cadtools.strojtab.full import bolting as BO, fasteners as FA  # noqa: E402
for d, (f, m, c) in BO.CLEARANCE.items():
    if not d < f <= m <= c: err(f"díra pro šroub M{d}: musí platit d < jemná <= střední <= hrubá")
for i in range(3):
    mono(f"díra pro šroub řada {i}", sorted((d, v[i]) for d, v in BO.CLEARANCE.items()), strict=True)
for d, (d1f, d1m, d2, D1, t1, t2a, t2b, s) in BO.CB_HEX.items():
    if not (d1f == BO.CLEARANCE[d][0] and d1m == BO.CLEARANCE[d][1]): WARN.append(f"zahloubení šestihran M{d}: d1 {d1f}/{d1m} (ČSN 02 1020, 1983) != díra ČSN EN 20273 {BO.CLEARANCE[d][:2]}")
    if d in FA.HEX and not D1 > FA.HEX[d][2]: err(f"zahloubení šestihran M{d}: D1 {D1} <= e hlavy {FA.HEX[d][2]}")
    if d in FA.HEX and FA.HEX[d][0] != s: WARN.append(f"zahloubení šestihran M{d}: klíč {s} (stará ČSN řada) != s ISO {FA.HEX[d][0]}")
    if d in FA.HEX and not D1 > max(FA.HEX[d][2], 1.155 * s): err(f"zahloubení šestihran M{d}: D1 {D1} nepojme hlavu")
    if d in FA.HEX and not t1 >= FA.HEX[d][1] - 0.5: err(f"zahloubení šestihran M{d}: t1 {t1} << k hlavy")
    if not t2a < t2b: err(f"zahloubení šestihran M{d}: t2 min >= max")
mono("zahloubení šestihran D1", sorted((d, v[3]) for d, v in BO.CB_HEX.items()), strict=True)
for d, (d1, d2, D1, t1, t2, t3) in BO.CB_SOCKET.items():
    if d1 != BO.CLEARANCE[d][0]: err(f"zahloubení válcová hlava M{d}: d1 != jemná díra")
    if d in FA.SOCKET:
        dk, k = FA.SOCKET[d][:2]
        if not D1 > dk: err(f"zahloubení M{d}: D1 {D1} <= dk {dk} (hlava se nevejde)")
        if t2 is not None and not t2 >= k: err(f"zahloubení M{d}: t2 {t2} < k {k} (hlava vyčnívá)")
        if t3 is not None and t2 is not None and not t3 > t2: err(f"zahloubení M{d}: t3 <= t2")
mono("zahloubení válc. D1", sorted((d, v[2]) for d, v in BO.CB_SOCKET.items()), strict=True)
for d, (d1, t, t1, D1) in BO.CSK.items():
    if d in FA.CSK and not D1 >= FA.CSK[d][0]: WARN.append(f"kuželové zahloubení M{d}: D1 {D1} < dk šroubu {FA.CSK[d][0]}")
mono("kuželové zahloubení D1", sorted((d, v[3]) for d, v in BO.CSK.items()), strict=True)
for name, tab in (("klíč otevřený", BO.WRENCH_OPEN), ("klíč zavřený", BO.WRENCH_BOX)):
    for i in range(len(next(iter(tab.values())))):
        mono(f"{name} sl.{i}", sorted((s, v[i]) for s, v in tab.items()))
for s, (a, R, b, r) in BO.WRENCH_OPEN.items():
    if abs(R - 7 / 8 * s) > 0.6: err(f"klíč otevřený s={s}: R {R} != 7/8 s")
for i in range(6):
    mono(f"závrt sl.{i}", sorted((d, v[i]) for d, v in BO.STUD.items() if v[i] is not None))
for d, v in BO.STUD.items():
    for j in (0, 2, 4):
        if v[j] is not None and not v[j] > v[j + 1]: err(f"závrt M{d}: hloubka díry <= hloubka závitu")
for i in range(4):
    mono(f"šroub šestihran sl.{i}", sorted((d, v[i]) for d, v in FA.HEX.items()), strict=i != 1)
for d, (s, k, e, dw, *b) in FA.HEX.items():
    if not dw < s < e: err(f"šroub M{d}: musí platit dw < s < e ({dw}, {s}, {e})")
    if not 1.05 * s < e < 1.16 * s: err(f"šroub M{d}: e/s = {e / s:.3f} mimo šestihran")
for d, (dk, k, s, t, da, b) in FA.SOCKET.items():
    if k != d or not dk > da > d or not s < dk: err(f"ISO 4762 M{d}: nekonzistentní hlava")
for d, (s, e, dw, m1, m2, m3) in FA.NUT.items():
    if s != FA.HEX[d][0]: err(f"matice M{d}: s {s} != s šroubu {FA.HEX[d][0]}")
    if not m3 < m1 or (m2 and not m2 > m1): err(f"matice M{d}: výšky m3 < m1 < m2 neplatí")
for i in (0, 1, 2, 3, 5):
    mono(f"matice sl.{i}", sorted((d, v[i]) for d, v in FA.NUT.items()), strict=i in (0, 1))
for d, (d1, d2, h) in FA.WASHER.items():
    if not d < d1 < d2: err(f"podložka M{d}: d < d1 < d2 neplatí")
    if d in BO.CLEARANCE and d1 != BO.CLEARANCE[d][0]: WARN.append(f"podložka M{d}: d1 {d1} != jemná díra {BO.CLEARANCE[d][0]}")
for i in range(3):
    mono(f"podložka sl.{i}", sorted((d, v[i]) for d, v in FA.WASHER.items()), strict=i < 2)

# --- other bearings + seals
from cadtools.strojtab.full import bearings2 as B2, seals as SE  # noqa: E402
ser_ang = {}
for c, (d, D, B_, r, r1) in B2.ANGULAR.items():
    ser_ang.setdefault(c[:2], []).append((c, d, D, B_, r))
    if not (D > d and r1 <= r): err(f"kosoúhlé {c}: nekonzistentní")
    bc = "6" + c[1:]
    if bc in B.BALL and B.BALL[bc][:3] != (d, D, B_): err(f"kosoúhlé {c}: d/D/B {d, D, B_} != kuličkové {bc} {B.BALL[bc][:3]} (stejná rozměrová řada)")
for k_, rows in ser_ang.items():
    mono(f"kosoúhlé {k_} D", [(c, D) for c, d, D, b, r in sorted(rows)], strict=True)
for ser, tab in B2.CYL.items():
    nn = sorted(tab)
    mono(f"válečkové {ser} d", [(n, tab[n][0]) for n in nn], strict=True)
    mono(f"válečkové {ser} D", [(n, tab[n][1]) for n in nn], strict=True)
    mono(f"válečkové {ser} B", [(n, tab[n][2]) for n in nn])
    for n in nn:
        d, D, B_, r, r1 = tab[n]
        if n >= 4 and d != 5 * n: err(f"válečkové {ser}{n:02d}: d != 5 x {n}")
        if r1 > r: err(f"válečkové {ser}{n:02d}: r1 > r")
        bc = "6" + ser + f"{n:02d}" if len(ser) == 1 else None
        if bc in B.BALL and B.BALL[bc][:3] != (d, D, B_): err(f"válečkové NU{ser}{n:02d}: d/D/B != {bc} (stejná řada)")
    if ser in ("22", "23"):
        for n in nn:
            if n in B2.CYL[ser[1]] and not (tab[n][:2] == B2.CYL[ser[1]][n][:2] and tab[n][2] > B2.CYL[ser[1]][n][2]):
                err(f"válečkové {ser}{n:02d}: d/D má být jako řada {ser[1]} a B větší")
for c, (d, D, B_, C_, T_, r1, r2) in B2.TAPER.items():
    if not (C_ < B_ < T_ and D > d and r2 <= r1): err(f"kuželíkové {c}: musí platit C < B < T, r2 <= r1")
    if int(c[3:]) >= 4 and d != 5 * int(c[3:]): err(f"kuželíkové {c}: d != 5 x {c[3:]}")
for pre in ("302", "303", "313", "322", "323"):
    cs = sorted(c for c in B2.TAPER if c.startswith(pre))
    for i in (1, 4):
        mono(f"kuželíkové {pre} sl.{i}", [(c, B2.TAPER[c][i]) for c in cs], strict=i == 1)
for c, (d, D1, D, d1, H, r) in B2.THRUST.items():
    if not (d < D1 < d1 <= D): err(f"axiální {c}: musí platit d < D1s < d1s <= D ({d}, {D1}, {d1}, {D})")
for pre in ("811", "812"):
    cs = sorted((c for c in B2.THRUST if c.startswith(pre)), key=lambda c: B2.THRUST[c][0])
    for i in range(5):
        mono(f"axiální {pre} sl.{i}", [(c, B2.THRUST[c][i]) for c in cs], strict=i in (0, 1))
prev = None
for d, D, b, gp in SE.SHAFT_SEAL:
    if not D - d >= 8: err(f"těsnicí kroužek {d}x{D}: D - d < 8")
    if prev and (d, D) <= prev: err(f"těsnicí kroužek {d}x{D}: pořadí / duplicita")
    prev = (d, D)
mono("těsnicí kroužek b", [(f"{d}x{D}", b) for d, D, b, g in SE.SHAFT_SEAL])
for d1, d2 in SE.O_RING:
    if d2 not in SE.GLAND: err(f"O-kroužek {d1}x{d2}: neznámý průřez")
mono("O-kroužek d1", [(f"{a}x{b}", a) for a, b in SE.O_RING])

# --- pins, clevis, cotters, spring washers
from cadtools.strojtab.full import pins as PI  # noqa: E402
for i in range(4):
    mono(f"kolík ISO 2338 sl.{i}", sorted((d, v[i]) for d, v in PI.CYL_PIN.items()))
for d, (a, c, lmin, lmax) in PI.CYL_PIN.items():
    if lmin not in PI.PIN_LENGTHS or lmax not in PI.PIN_LENGTHS: err(f"kolík {d}: krajní délka mimo řadu")
    if not a < c < d: err(f"kolík {d}: a < c < d neplatí")
for i in range(9):
    mono(f"čep ISO 2340/1 sl.{i}", sorted((d, v[i]) for d, v in PI.CLEVIS.items()))
for d, v in PI.CLEVIS.items():
    d1, c, le, lmin, lmax, dk, k, R, e = v
    if not (d1 < d / 2 + 1e-9 or d <= 4) or not dk > d or not le > d1 / 2: err(f"čep {d}: nekonzistentní")
    if d1 not in PI.COTTER: err(f"čep {d}: díra {d1} není velikost závlačky")
    elif PI.cotter_for(d, "clevis") != d1: WARN.append(f"čep {d}: díra pro závlačku {d1}, tabulka závlaček doporučuje {PI.cotter_for(d, 'clevis')}")
for i in range(8):
    mono(f"pružný kolík sl.{i}", sorted((d, v[i]) for d, v in PI.SPRING_PIN.items()))
for d, v in PI.SPRING_PIN.items():
    if not (d < v[0] < v[1]) or not v[2] < d: err(f"pružný kolík {d}: d < d1min < d1max neplatí")
for i in range(5):
    mono(f"závlačka sl.{i}", sorted((d, v[i]) for d, v in PI.COTTER.items()))
for d0, v in PI.COTTER.items():
    if not v[1] < v[0] < d0: err(f"závlačka {d0}: d min < d max < d0 neplatí")
prev_hi = None
for d0, v in sorted(PI.COTTER.items()):
    if prev_hi is not None and v[5] != prev_hi: err(f"závlačka {d0}: rozsahy šroubů nenavazují")
    prev_hi = v[6]
for i in (0, 1, 3, 6):
    mono(f"pružná podložka sl.{i}", sorted((d, v[i]) for d, v in PI.SPRING_WASHER.items() if v[i] is not None))
for d, v in PI.SPRING_WASHER.items():
    if not d < v[0] < v[1]: err(f"pružná podložka M{d}: d < d1 < d2 neplatí")
    if abs((v[1] - v[0]) / 2 - v[3]) > 0.15: err(f"pružná podložka M{d}: (d2-d1)/2 {(v[1]-v[0])/2:.2f} != b1 {v[3]}")

# --- drives
from cadtools.strojtab.full import drives as DR  # noqa: E402
for d, (lt, md) in DR.SPLINE.items():
    for name, row in (("lehká", lt), ("střední", md)):
        if row is None:
            continue
        N, D, B_ = row
        if not D > d or not B_ * N < math.pi * d: err(f"drážkování {name} {d}: D <= d nebo zuby se nevejdou")
    if lt and md and not (lt[0] == md[0] and lt[1] < md[1] and lt[2] == md[2]): err(f"drážkování {d}: lehká má mít menší D, stejné N a B")
mono("drážkování střední D", sorted((d, v[1][1]) for d, v in DR.SPLINE.items()), strict=True)
secs = ["Z", "A", "B", "C", "D", "E"]
for i in range(6):
    mono(f"řemenice sl.{i}", [(s_, DR.VBELT[s_][i]) for s_ in secs], strict=i != 5)
for s_, rows in DR.VBELT_ANGLE.items():
    for (a1, lo1, hi1), (a2, lo2, hi2) in zip(rows, rows[1:]):
        if not (a2 == a1 + 2 and lo2 > hi1): err(f"řemenice {s_}: úhly / rozsahy dp nenavazují")
codes_b = [c for c in DR.CHAIN if c.endswith("B")]
for i in (0, 2, 3):
    mono(f"řetěz B sl.{i}", sorted((DR.CHAIN[c][0], DR.CHAIN[c][i]) for c in codes_b), strict=i == 0)
for c, (P, b1, d1, d2, b2, b4, b5, b6, e, g) in DR.CHAIN.items():
    if not (d2 < d1 < P and b1 < b2 < b4 and d1 < g): err(f"řetěz {c}: nekonzistentní (d2<d1<P, b1<b2<b4, d1<g)")
    if b5 and not (abs(b5 - b4 - e) < 2.0 and abs(b6 - b5 - e) < 2.0): err(f"řetěz {c}: b5/b6 nesedí s roztečí řad e")
    elif b5 and not (abs(b6 - b5 - e) < 1.2): WARN.append(f"řetěz {c}: b6 - b5 = {b6 - b5:.1f} vs e {e} (kniha, max. hodnota; ověřeno ve skenu)")
import math as _m  # noqa: E402
sp = DR.sprocket("08B", 17)
if abs(sp["d"] - 69.12) > 0.05: err(f"řetězové kolo 08B z17: d {sp['d']} != 69,12")

# --- informative: compare with the cadtools library typed from general knowledge
try:
    from cadtools import std as STD
    for m, v in STD.THREAD.items():
        d = float(m[1:]); d = int(d) if d == int(d) else d
        if d in BO.CLEARANCE and tuple(v[2:5]) != BO.CLEARANCE[d]:
            WARN.append(f"cadtools std díra {m} {v[2:5]} vs kniha {BO.CLEARANCE[d]}")
    for name, tab, idx, ref in (("ISO4762", STD.ISO4762, (0, 1, 2, 3), lambda d: FA.SOCKET.get(d) and (FA.SOCKET[d][0], FA.SOCKET[d][1], FA.SOCKET[d][2], FA.SOCKET[d][3])),
                                ("ISO4017", STD.ISO4017, (0, 1), lambda d: FA.HEX.get(d) and FA.HEX[d][:2]),
                                ("ISO4032", STD.ISO4032, (0, 1), lambda d: FA.NUT.get(d) and (FA.NUT[d][0], FA.NUT[d][3])),
                                ("ISO7089", STD.ISO7089, (0, 1, 2), lambda d: FA.WASHER.get(d))):
        for m, v in tab.items():
            d = float(m[1:]); d = int(d) if d == int(d) else d
            r = ref(d)
            if r and any(abs(v[i] - r[i]) > 0.05 for i in range(len(r))):
                WARN.append(f"cadtools std {name} {m} {tuple(v)} vs kniha {tuple(r)}")
except Exception as e:  # noqa: BLE001
    WARN.append(f"srovnání s cadtools.std přeskočeno: {e}")
try:
    from cadtools import lib_shaft as L
    for d, (d2, m, s, a) in L.D471.items():
        if d in C.SHAFT_SIZES:
            r = C.shaft(d)
            if abs(r["d2"] - d2) > 0.05 or abs(r["m"] - m) > 0.05 or abs(r["s"] - s) > 0.05:
                WARN.append(f"cadtools DIN 471 {d}: d2/m/s {d2}/{m}/{s} vs kniha {r['d2']}/{r['m']}/{r['s']}")
    for d, (d2, m, s, a) in L.D472.items():
        if d in C.BORE_SIZES:
            r = C.bore(d)
            if abs(r["d2"] - d2) > 0.05 or abs(r["m"] - m) > 0.05 or abs(r["s"] - s) > 0.05:
                WARN.append(f"cadtools DIN 472 {d}: d2/m/s {d2}/{m}/{s} vs kniha {r['d2']}/{r['m']}/{r['s']}")
    for (b, h), (t1, t2, lo, hi) in L.KEYS.items():
        row = next((r for r in K.PARALLEL if r[2] == b), None)
        if row and (abs(row[7] - t1) > 0.05 or abs(row[8] - t2) > 0.05 or row[3] != h):
            WARN.append(f"cadtools pero {b}x{h} (DIN 6885) t/t1 {t1}/{t2} vs kniha ČSN {row[3]}: {row[7]}/{row[8]}")
except Exception as e:  # noqa: BLE001
    WARN.append(f"srovnání s cadtools přeskočeno: {e}")

if __name__ == "__main__":
    for w in WARN:
        print("INFO ", w)
    for e in ERR:
        print("CHYBA", e)
    print(f"{len(ERR)} chyb, {len(WARN)} rozdílů vůči cadtools")
    sys.exit(1 if ERR else 0)
