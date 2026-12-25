"""Self-check of the full library: physical consistency + monotonic series. Run: python -m cadtools.strojtab.validate  (from viewer/ or ~/.CAD4Ai/lib)
Exit code 1 on any error. Catches typos in transcribed tables (a wrong digit breaks a series or a fit).
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from cadtools.strojtab.full import circlips as C, keys as K, edges as E, shafts as S, threads as T, bearings as B  # noqa: E402
COARSE_SET = set(T.COARSE)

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

# --- profiles: area from geometry and mass from area (steel 7.85)
from cadtools.strojtab.full import profiles as PR  # noqa: E402
_r = PR.RHO * 1000
def _near(name, est, val, tol):
    if val and abs(est - val) / val > tol: err(f"{name}: {est:.1f} vs tabulka {val} (odchylka {abs(est - val) / val:.0%})")
for h_, v in PR.I.items(): _near(f"I {h_} hmotnost z plochy", v[6] * _r, v[5], 0.035)
for h_, (b_, t1, t2, Rr, m, A) in PR.IPE.items():
    _near(f"IPE {h_} hmotnost z plochy", A * _r, m, 0.035)
    _near(f"IPE {h_} plocha z rozměrů", 2 * b_ * t2 + (h_ - 2 * t2) * t1 + (4 - math.pi) * Rr ** 2, A, 0.03)
for h_, v in PR.U.items(): _near(f"U {h_} hmotnost z plochy", v[6] * _r, v[5], 0.035)
for h_, (b_, t1, t2, Rr, R1, A, e) in PR.UE.items():
    _near(f"UE {h_} plocha z rozměrů", 2 * b_ * t2 + (h_ - 2 * t2) * t1, A, 0.06)
for h_, v in PR.T.items(): _near(f"T {h_} hmotnost z plochy", v[5] * _r, v[4], 0.035)
for (b_, t_), (Rr, R1, e, A) in PR.L_EQ.items():
    _near(f"L {b_}x{t_} plocha z rozměrů", t_ * (2 * b_ - t_) + (1 - math.pi / 4) * (Rr ** 2 - 2 * R1 ** 2), A, 0.04)
for (a_, b_, t_), (Rr, ex, ey, A) in PR.L_UNEQ.items():
    _near(f"L {a_}x{b_}x{t_} plocha z rozměrů", t_ * (a_ + b_ - t_) + (1 - math.pi / 4) * (Rr ** 2 / 2), A, 0.05)
    if not ex > ey: err(f"L {a_}x{b_}x{t_}: těžiště e_x <= e_y")
mono("L rovnoramenné e", sorted(((b_, t_), v[2]) for (b_, t_), v in PR.L_EQ.items()))
for k_, (A, m, Rr, src) in PR.HOLLOW.items():
    if src != "TK" or A is None:
        continue
    h_, b_, t_ = k_
    _near(f"jekl {h_}x{b_}x{t_} plocha z rozměrů", 2 * t_ * (h_ + b_ - 2 * t_) - (4 - math.pi) * 3 * t_ ** 2, A, 0.045)
    if not 0.97 <= m / (A * _r) <= 1.14 and k_ != (80, 35, 2.0):
        err(f"jekl {h_}x{b_}x{t_}: hmotnost {m} vs plocha {A} mimo obvyklý poměr knihy (0,97-1,14)")
for dn, (inch, Dx, Dn, t_, m) in PR.PIPE.items():
    D_ = (Dx + Dn) / 2
    _near(f"trubka DN{dn} hmotnost", math.pi * (D_ ** 2 - (D_ - 2 * t_) ** 2) / 4 * _r, m, 0.05)
mono("trubka DN D", sorted((dn, v[1]) for dn, v in PR.PIPE.items()), strict=True)

# --- threads (formulas vs table samples) + more fasteners
from cadtools.strojtab.full import threads2 as T2, fasteners2 as F2  # noqa: E402
for (d_, P_), (d2, d1, d3) in T2.METRIC_SAMPLES.items():
    r = T2.metric(d_, P_)
    if max(abs(r["d2"] - d2), abs(r["d1"] - d1), abs(r["d3"] - d3)) > 0.002: err(f"M{d_}x{P_}: vzorec nesedí s tabulkou")
for d_, ps in T2.METRIC_P.items():
    if ps != sorted(ps, reverse=True): err(f"M{d_}: stoupání nejsou sestupně")
    if d_ in COARSE_SET and d_ not in T2.NO_COARSE and abs(ps[0] - T.COARSE[d_]) > 1e-9: err(f"M{d_}: hrubé stoupání {ps[0]} != {T.COARSE[d_]}")
for (d_, P_), (D4, d2, d3, D1) in T2.TR_SAMPLES.items():
    r = T2.trapezoidal(d_, P_)
    if (r["D4"], r["d2"], r["d3"], r["D1"]) != (D4, d2, d3, D1): err(f"Tr {d_}x{P_}: vzorec {r['D4'], r['d2'], r['d3'], r['D1']} != tabulka")
for s_, (P_, d_) in T2.PIPE_G.items():
    if abs(T2.pipe_g(s_)["d1"] - T2.PIPE_G_D1[s_]) > 0.002: err(f"G {s_}: d1 ze vzorce nesedí s tabulkou")
mono("G d", [(s_, v[1]) for s_, v in T2.PIPE_G.items()], strict=True)
mono("délky šroubů", [(i, L) for i, L in enumerate(F2.SCREW_LENGTHS)], strict=True)
for name, tab, cols in (("ISO 1207", F2.CHEESE, range(6)), ("malá válcová", F2.SMALL_CYL, range(2)), ("půlkulová", F2.PAN, range(3)),
                        ("korunová matice", F2.CASTLE, (1, 2, 3, 5)), ("samojistná", F2.LOCK, (1, 2, 3)), ("podložka s nosem", F2.TAB, (0, 1, 3))):
    for c in cols:
        mono(f"{name} sl.{c}", sorted((d_, v[c]) for d_, v in tab.items() if v[c] is not None))
for d_, v in F2.CHEESE.items():
    if not v[1] > d_ or v[4] >= v[2]: err(f"ISO 1207 M{d_}: hlava menší než závit nebo drážka hlubší než hlava")
for d_, (D1, e, h, m, n, s_, cot) in F2.CASTLE.items():
    if s_ != FA.NUT[d_][0]: err(f"korunová M{d_}: s {s_} != šestihranná matice {FA.NUT[d_][0]}")
    if not m < h or cot[0] > n: err(f"korunová M{d_}: m >= h nebo závlačka širší než drážka")
    if cot[0] not in PI.COTTER: err(f"korunová M{d_}: závlačka {cot[0]} není ve velikostech")
for d_, (e, m1, m2, s_) in F2.LOCK.items():
    if s_ != FA.NUT[d_][0] or not m1 > FA.NUT[d_][3]: err(f"samojistná M{d_}: s nebo výška nesedí s maticí ISO 4032")
for d_, v in F2.TAB.items():
    if v[0] != BO.CLEARANCE[d_][0]: err(f"podložka s nosem M{d_}: díra {v[0]} != jemná díra pro šroub")
for d_, v in F2.STUD.items():
    if v[2] != d_: err(f"závrtný šroub M{d_}: e do oceli má být d")
    if not v[3] > v[2] or (v[4] and not v[4] > v[3]): err(f"závrtný šroub M{d_}: e ocel < litina < hliník neplatí")

# --- pins2: hardened / taper / grooved pins, e-clips, rivets, feather keys
from cadtools.strojtab.full import pins2 as P2  # noqa: E402
for name, tab, cols in (("kolík kalený", P2.HARDENED, (0, 1, 2)), ("kuželový kolík", P2.TAPER, (0, 1)),
                        ("rýhovaný kolík", P2.GROOVED, (0, 1, 2)), ("třmenový", P2.E_CLIP, (0, 1, 2, 3, 4, 5, 6)),
                        ("nýt půlkulový", P2.RIVET_ROUND, (0, 1, 3)), ("nýt zápustný", P2.RIVET_CSK, (0, 1, 3)),
                        ("nýt trubkový", P2.RIVET_TUBE, (0, 2))):
    for c in cols:
        mono(f"{name} sl.{c}", sorted((d_, v[c]) for d_, v in tab.items()))
for g, (d2, lo, hi, a, m, n, s_) in P2.E_CLIP.items():
    if not (g < lo and a < g and d2 > hi and m > s_): err(f"třmenový {g}: d1 < d3 < d2, a < d1, m > s neplatí")
prev = None
for g, v in sorted(P2.E_CLIP.items()):
    if prev and abs(prev - v[1]) > 1e-9: err(f"třmenový {g}: rozsahy hřídelů nenavazují")
    prev = v[2]
for tab, name in ((P2.RIVET_ROUND, "půlkulový"), (P2.RIVET_CSK, "zápustný")):
    for d_, v in tab.items():
        hole = v[-1]
        if not d_ < hole <= d_ + 1.01 + 1e-9: err(f"nýt {name} {d_}: díra {hole} mimo (d; d+1]")
        if not v[0] > hole: err(f"nýt {name} {d_}: hlava menší než díra")
for d_ in P2.RIVET_ROUND:
    if d_ in P2.RIVET_CSK and P2.RIVET_ROUND[d_][3] != P2.RIVET_CSK[d_][3]: err(f"nýt {d_}: díra se liší mezi půlkulovým a zápustným")
prev = None
for row in P2.FEATHER:
    lo, hi, b_, h_, l1, l2, d1, d2, k_, t_, t1, scr = row
    if prev is not None and prev != lo: err(f"pero výměnné {b_}: rozsahy nenavazují")
    prev = hi
    if not -0.15 <= t_ + t1 - h_ <= 0.5: err(f"pero výměnné {b_}x{h_}: t + t1 = {t_ + t1:.1f} vs h")
    if not d2 < d1 < b_ or k_ >= h_ / 2 + 1: err(f"pero výměnné {b_}x{h_}: díry pro šroub se nevejdou")
    pk = next(r for r in K.PARALLEL if r[2] == b_)
    if pk[3] != h_: err(f"pero výměnné {b_}x{h_}: h != pero těsné {pk[3]}")

# --- more bearings: envelopes must equal the matching dimension series
for c, (d_, D_, B_, r) in B2.SELF_ALIGN.items():
    if c[:2] in ("12", "13"):
        ref = B.BALL.get("6" + c[1:])
        if ref and ref[:4] != (d_, D_, B_, r): err(f"naklápěcí {c}: d/D/B/r {d_, D_, B_, r} != 6{c[1:]} {ref[:4]}")
    else:
        ref = B2.CYL[c[:2]].get(int(c[2:]))
        if ref and ref[:3] != (d_, D_, B_): err(f"naklápěcí {c}: d/D/B != NU{c} {ref[:3]}")
    if int(c[2:]) >= 4 and d_ != 5 * int(c[2:]): err(f"naklápěcí {c}: d != 5 x {c[2:]}")
for c, (d_, D_, B_, r) in B2.SPHERICAL.items():
    ref = B2.CYL[c[1:3]].get(int(c[3:]))
    if ref and ref[:4] != (d_, D_, B_, r): err(f"soudečkové {c}: d/D/B/r != NU{c[1:]} {ref[:4]}")
for c, (d_, D_, B_, a_, r, r1) in B2.THRUST_ANG.items():
    ref = B.BALL["62" + c[4:]]
    if ref[:4] != (d_, D_, B_, r): err(f"axiální kosoúhlé {c}: obálka != 62{c[4:]}")
    if not d_ < a_ < D_: err(f"axiální kosoúhlé {c}: a mimo d..D")

# --- flat sealing rings
for (d_, d1_), (t_, t1_, R_) in SE.FLAT_RING.items():
    if not 4 <= d1_ - d_ <= 10: err(f"těsnicí kroužek {d_}x{d1_}: šířka mezikruží {d1_ - d_} mimo 4..10")
mono("těsnicí kroužek t", [((d_, d1_), v[0]) for (d_, d1_), v in sorted(SE.FLAT_RING.items())])
for d_, D_, t_, lt, hv in SE.UNION_RING:
    if not D_ > d_: err(f"kroužek šroubení {d_}x{D_}: D <= d")

# --- drives2: narrow V-belts, timing pulleys, rope sheaves / drums
from cadtools.strojtab.full import drives2 as D2  # noqa: E402
for k_, (lp, l0, h_, cl) in D2.NARROW.items():
    if lp != DR.VBELT[cl][0] or not l0 > lp or not h_ < l0: err(f"úzký řemen {k_}: lp != klasická drážka {cl} nebo l0/h")
for k_, v in D2.TIMING_PULLEY.items():
    if k_ in D2.TIMING_BELT and abs(D2.TIMING_BELT[k_][0] - v[1]) > 1e-9: err(f"synchronní {k_}: rozteč řemene != řemenice")
    if not v[3] > (D2.TIMING_BELT.get(k_, (0, 0))[1]) - 0.05: err(f"synchronní {k_}: drážka mělčí než zub řemene")
mono("synchronní rozteč", [(k_, v[1]) for k_, v in sorted(D2.TIMING_PULLEY.items(), key=lambda kv: kv[1][1])], strict=True)
for i in (0, 2, 3, 4, 6, 7):
    mono(f"kladka sl.{i}", sorted((no, (v[i] or 0)) for no, v in D2.SHEAVE.items()))
for no, v in D2.SHEAVE.items():
    if not all(v[0] >= d_ / 2 for d_ in v[1]): err(f"kladka č.{no}: poloměr drážky r < poloměr lana")
    if not all(v[0] <= d_ / 2 * 1.25 for d_ in v[1]): err(f"kladka č.{no}: r > 1,25 x poloměr lana")
for r_, (a_, t_, r1) in D2.DRUM.items():
    if not t_ >= 2 * r_: err(f"buben r={r_}: rozteč drážek {t_} < 2r (drážky by se překrývaly)")
mono("buben t", sorted((r_, v[1]) for r_, v in D2.DRUM.items()), strict=True)
if abs(D2.timing_center_distance("L", 20, 20, 609.6) - (609.6 - 20 * 9.525) / 2) > 0.5: err("synchronní: vzorec osové vzdálenosti")

# --- gears + springs
from cadtools.strojtab.full import gears as GE, springs as SP  # noqa: E402
if sorted(GE.MODULE_1) != GE.MODULE_1 or sorted(GE.MODULE_2) != GE.MODULE_2: err("moduly: řady neseřazeny")
for a_, b_ in zip(GE.MODULE_1, GE.MODULE_1[1:]):
    if not any(a_ < m2 < b_ for m2 in GE.MODULE_2) and b_ <= 50: err(f"moduly: mezi {a_} a {b_} chybí hodnota řady 2")
_g = GE.spur_pair(2, 20, 40)
if (_g["a"], _g["gear1"]["da"], _g["gear1"]["df"]) != (60.0, 44.0, 35.0): err("ozubení: m2 z20/40 a/da/df nesedí (60/44/35)")
_g = GE.spur_pair(3, 12, 50, x1=(14 - 12) / 17)
if not _g["aw"] > _g["a"]: err("ozubení: kladné posunutí musí zvětšit osovou vzdálenost")
_b = GE.bevel_pair(3, 20, 20)
if abs(_b["delta1"] - 45) > 1e-6: err("kuželové: z1 = z2 musí dát 45°")
_w = GE.worm_pair(4, u=20)
if _w["a"] != 0.5 * (_w["d1"] + _w["d2"]): err("šnek: a != (d1 + d2)/2")
for u_, (z1_, z2_, q_) in GE.WORM_CHOICE.items():
    if abs(z2_ / z1_ - u_) > 0.6: err(f"šnek u={u_}: z2/z1 = {z2_ / z1_}")
for (D_, d_, t_), (H_, F_) in SP.DISC.items():
    if not (d_ < D_ and H_ > t_ and t_ < D_ / 10): err(f"talířová {D_}x{d_}x{t_}: d < D, H > t neplatí")
    if not 1.2 <= D_ / d_ <= 4: err(f"talířová {D_}x{d_}x{t_}: poměr D/d {D_ / d_:.2f} mimo 1,2..4")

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
try:  # heads and pins that must match the book (same ISO standard in both)
    from cadtools import lib_screws as LS, lib_pins as LP
    for m, (dk, k, n, t) in LS.CHEESE.items():
        r = F2.CHEESE.get(float(m[1:]))
        if r and (abs(r[1] - dk) > 0.05 or abs(r[2] - k) > 0.05):
            WARN.append(f"cadtools ISO 1207 {m}: dk/k {dk}/{k} vs kniha {r[1]}/{r[2]}")
    for d_, (s_, _sl) in LP.SPRING_S.items():
        r = PI.SPRING_PIN.get(float(d_))
        if r and abs(r[5] - s_) > 0.05:
            WARN.append(f"cadtools ISO 8752 {d_}: s {s_} vs kniha {r[5]}")
except Exception as e:  # noqa: BLE001
    WARN.append(f"srovnání hlav / kolíků přeskočeno: {e}")

from cadtools.strojtab import lock  # noqa: E402
for t in lock.changed():
    err(f"tabulka {t} se změnila od posledního potvrzení: ověř hodnoty u zdroje, pak python -m cadtools.strojtab.lock --accept")

if __name__ == "__main__":
    for w in WARN:
        print("INFO ", w)
    for e in ERR:
        print("CHYBA", e)
    print(f"{len(ERR)} chyb, {len(WARN)} rozdílů vůči cadtools")
    sys.exit(1 if ERR else 0)
