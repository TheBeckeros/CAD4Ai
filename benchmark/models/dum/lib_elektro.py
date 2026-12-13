"""Elektro (V1, V3): hvězdicová instalace z rozvaděče na příčce obytná / zádveří.

Pravidla tras (proto tento modul vznikl – dřív všech 25 kabelů vedlo v jedné ose a procházelo vzduchotechnikou):
- každý kabel má vlastní dráhu (rozteč LANE), svazek vede v kabelovém žlabu NAD vzduchotechnikou,
- výškové vrstvy nad sníženým podhledem: voda (osa zup) < kabely (Z_E) < potrubí VZT < žlab (Z_TRAY),
- ve stropním roštu jdou úseky podél y v mezeře mezi latěmi (z ZY), úseky podél x nad nimi (z ZX) – křížení bez doteku,
- ve stěně jde kabel dutinou roštu svisle nad vývodem, k vývodu pod oknem z boku vodorovně.
"""
import math

import cadquery as cq

from lib_common import box, cyl, cyl2, tube2, fuse_all

SUB_E = "TZB/Elektro"
OD = 10.0            # kabel CYKY 3x1,5 / 3x2,5 [mm]
LANE = 14.0          # rozteč kabelů ve žlabu [mm]
ROW = 16.0           # rozteč kabelů v dutinách (prostupy se nedotýkají) [mm]
NCOL = 9             # kabelů vedle sebe ve žlabu


def zones(G):
    """Výšky a polohy společných prvků."""
    z = {}
    z["xc"] = G.X_LIVING + G.PT / 2                 # osa dutiny příčky s rozvaděčem
    z["tray"] = (2788.0, 2800.0, 2776.0)            # vrstvy kabelů ve žlabu (střed, horní, dolní)
    z["layers"] = (2800.0, 2788.0, 2776.0)          # od horní: nejdřív ty, které odbočí nejdřív
    z["tz0"], z["tz1"] = 2768.5, 2812.5             # žlab
    z["hall_x"] = [G.X_LIVING + G.PT + 24 + LANE * k for k in range(NCOL)]
    z["kast_y"] = [2700.0 + LANE * (NCOL - 1 - k) for k in range(NCOL)]
    z["yb"] = [G.board.y0 + 16 + 34.0 * k for k in range(NCOL)]
    z["ZE"] = G.ZCEIL_LOW + 104.5                   # kabely do zádveří a koupelny (pod VZT, nad vodou)
    z["ZY"], z["ZX"] = G.ZC - 21.0, G.ZC - 9.0      # stropní rošt: úseky podél y / podél x
    z["yd"] = (G.y_sup + G.y_eta) / 2               # průchod mezi přívodem a odvodem VZT dolů pod průvlak
    z["yu"] = G.soffit[2] + 52.0                    # výstup vzhůru na jižní straně průvlaku
    z["zlow"] = G.soffit_zb + 24.5                  # podchod pod průvlakem
    return z


def _dedup(pts):
    o = []
    for p in pts:
        if not o or math.dist(o[-1], p) > 0.5:
            o.append(tuple(float(c) for c in p))
    r = [o[0]]
    for i in range(1, len(o) - 1):
        a, b, c = r[-1], o[i], o[i + 1]
        u = [y - x for x, y in zip(a, b)]
        v = [y - x for x, y in zip(b, c)]
        cr = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        if math.sqrt(sum(x * x for x in cr)) < 1e-6 and sum(x * y for x, y in zip(u, v)) > 0:
            continue
        r.append(b)
    r.append(o[-1])
    return r


class Lanes:
    """Volné souřadnice (osy x úseků podél y), každá nejméně ROW od ostatních ve stejném pásmu a mimo latě."""

    def __init__(self, lo_ko):
        self.used = []
        self.lo_ko = lo_ko

    def take(self, want, zone, laths=(), lo=None, hi=None, avoid=()):
        if zone == "KO" and lo is None:
            lo = self.lo_ko
        for k in range(0, 400):
            for s in ((1, -1) if k else (1,)):
                x = want + s * k * 2.0
                if lo is not None and x < lo or hi is not None and x > hi:
                    continue
                if any(abs(x - l) < 25 + 8 for l in laths):
                    continue
                if any(a - 8 < x < b + 8 for a, b in avoid):
                    continue
                if any(zz == zone and abs(x - u) < ROW for zz, u in self.used):
                    continue
                self.used.append((zone, x))
                return x
        raise ValueError(f"elektro: žádná volná dráha u x = {want} ({zone})")


def laths_of(G, x0, x1):
    from lib_klima import ceiling_laths
    return ceiling_laths(G, x0, x1)


def circuits(G, R, spec):
    """Vrátí trasy kabelů; vývody do R['outlets'], otvory společných prostupů do R['pen_extra']."""
    Z = zones(G)
    ZF, T = G.ZF, G.PT
    XR, XL, XT = G.X_ROOMS, G.X_LIVING, G.X_TECH
    yi1, yi2 = G.YI["K1"], G.YI["K2"]
    xi0, xi1 = G.XI
    b = G.board
    xc, ZY, ZX, ZE = Z["xc"], Z["ZY"], Z["ZX"], Z["ZE"]
    off = 19.0
    ln = Lanes(G.X_ROOMS + G.PT + 62)
    out, outlets = [], []
    n = [0]
    L_A, L_O, L_L = laths_of(G, xi0, XR), laths_of(G, XR + T, XL), laths_of(G, XL + T, xi1)
    ops = {o[0]: o for o in G.openings}
    valves = [(R["vzt"]["xa_lv"] - 75, R["vzt"]["xa_lv"] + 75),
              (R["vzt"]["xb_br"] - 75, R["vzt"]["xb_br"] + 75), (R["vzt"]["xl_br"] - 75, R["vzt"]["xl_br"] + 75)]
    zavesy = [(x - 25, x + 25) for x in R.get("trapeze_x", [])]

    def cable(nm, pts, std, od=OD, pen=True):
        n[0] += 1
        out.append(spec(f"KABEL_{n[0]:02d}_{nm}", _dedup(pts), od, 0, SUB_E, "cable", "Cu", std, gap=2, kind="cable",
                        r=20, typ="electrical", pen=pen))

    # ------------------------------------------------ západ a ložnice: přes žlab v kastlíku
    west = []       # (jméno, x odbočení, funkce(x_odb, y_lane, z_lane) -> zbytek trasy, vodič)

    def down_wall(x, xd, yf, s, z):
        """Z úseku podél y (xd, ZY) do dutiny stěny a k vývodu (x, z)."""
        yc = yf - s * off
        if abs(x - xd) < 1:
            return [(xd, yc, ZY), (xd, yc, z + 34)]
        return [(xd, yc, ZY), (xd, yc, z), (x + math.copysign(34, xd - x), yc, z)]

    def k1(nm, xd, rest, std="CYKY-J 3x2,5", od=OD):
        west.append((nm, xd, lambda xx, y, z: [(xx, y, z), (xx, y, ZY)] + rest(xx), std, od))

    def k2(nm, xd, rest, std="CYKY-J 3x2,5", od=OD):
        west.append((nm, xd, lambda xx, y, z: [(xx, y, z), (xx, y, ZY), (xx, Z["yd"], ZY), (xx, Z["yd"], Z["zlow"]),
                                               (xx, Z["yu"], Z["zlow"]), (xx, Z["yu"], ZY)] + rest(xx), std, od))

    def sock(nm, kind, x, yf, s, z):
        outlets.append((nm, kind, (x, yf, z), (0, s, 0)))

    kt = G.kitchen
    zs = ZF + 300
    # --- obytná kuchyně, strana K1: vývody na severní stěně, sestup v mezeře mezi latěmi mimo okno
    for nm, kind, x, xd_want, z, std in (
            ("ZAS_LEDNICE", "socket", kt.x1 - 300, kt.x1 - 300, ZF + 2250, "CYKY-J 3x2,5"),
            ("ZAS_MYCKA", "socket", kt.x0 + 1710, kt.x0 + 2610, ZF + 740, "CYKY-J 3x2,5"),
            ("ZAS_KUCHYNE_2", "socket_k", kt.x0 + 2200, kt.x0 + 2570, kt.z_top + 85, "CYKY-J 3x2,5"),
            ("ZAS_KUCHYNE_1", "socket_k", kt.x0 + 800, kt.x0 + 430, kt.z_top + 85, "CYKY-J 3x2,5"),
            ("ZAS_DIGESTOR", "socket", kt.x0 + 300, kt.x0 + 300, ZF + 2250, "CYKY-J 3x1,5"),
            ("ZAS_KUCHYNE_SPOTREBICE", "socket_low", kt.x0 + 300, kt.x0 + 160, ZF + 400, "CYKY-J 5x2,5 (deska 400 V)")):
        xd = ln.take(xd_want, "KO", L_O, avoid=zavesy)
        xo = xd if abs(xd - x) < 30 else x
        k1(nm, xd, lambda xx, xo=xo, z=z: down_wall(xo, xx, yi1[1], -1, z), std, 12.0 if "400 V" in std else OD)
        sock(nm, kind, xo, yi1[1], -1, z)
    # světla obytné kuchyně
    for nm, x, y, side in (("SVETLO_JIDELNA", G.X_LIVING - 1450, G.soffit[3] + 150, "K1"),
                           ("SVETLO_KUCHYNE", kt.x0 + 900, yi1[1] - 900, "K1"),
                           ("SVETLO_OBYVAK", XR + T + 1500, yi2[0] + 900, "K2")):
        xd = ln.take(x, "KO", L_O, avoid=valves + zavesy if side == "K2" else zavesy)
        (k1 if side == "K1" else k2)(nm, xd, lambda xx, y=y: [(xx, y, ZY), (xx, y, G.ZCEIL)], "CYKY-J 3x1,5")
        outlets.append((nm, "light", (xd, y, G.ZCEIL), (0, 0, -1)))
    # venkovní jednotka TČ: v dutině severní stěny ke společnému prostupu chladiva
    tc = R["tc"]
    xd = ln.take(tc["x_cab"], "KO", L_O, avoid=zavesy)
    R["tc"]["x_cab_in"] = xd
    k1("TC_VENKOVNI_JEDNOTKA", xd, lambda xx: [(xx, yi1[1] + off, ZY), (xx, yi1[1] + off, tc["z_cab"])] + tc["cab_tail"](xx))
    # pokoj A (řady podél x severně od kastlíku)
    y_row = G.soffit[3] + 27.0
    rooms_a = [("SVETLO_POKOJ_A", "light", (xi0 + XR) / 2), ("ZAS_POKOJ_A_STUL", "n", xi0 + 2950),
               ("ZAS_POKOJ_A_POSTEL", "s", xi0 + 600)]
    for i, (nm, kind, x) in enumerate(rooms_a):
        yr = y_row + {"s": 0, "light": 1, "n": 2}[kind] * ROW
        xd = ln.take(XR + T + 120 + i * ROW, "KO", L_O, avoid=zavesy)
        xg = ln.take(x, "A", L_A)
        if kind == "light":
            yl = (yi1[0] + yi1[1]) / 2
            k1(nm, xd, lambda xx, yr=yr, xg=xg, yl=yl: [(xx, yr, ZY), (xx, yr, ZX), (xg, yr, ZX), (xg, yr, ZY), (xg, yl, ZY),
                                                 (xg, yl, G.ZCEIL)], "CYKY-J 3x1,5")
            outlets.append((nm, "light", (xg, yl, G.ZCEIL), (0, 0, -1)))
        else:
            yf, s = (yi1[1], -1) if kind == "n" else (yi1[0], 1)
            k1(nm, xd, lambda xx, yr=yr, xg=xg, yf=yf, s=s: [(xx, yr, ZY), (xx, yr, ZX), (xg, yr, ZX), (xg, yr, ZY)]
               + down_wall(xg, xg, yf, s, zs))
            sock(nm, "socket", xg, yf, s, zs)
    dA, dB, dL, dK, dZ = (G.doors_int[k] for k in ("POKOJ_A", "POKOJ_B", "LOZNICE", "KOUPELNA", "ZADVERI"))
    zsw = ZF + 1100
    ysw = dA[1] - 150
    xd = ln.take(XR + T + 90, "KO", L_O, avoid=zavesy)
    k1("SPINAC_POKOJ_A", xd, lambda xx: [(xx, ysw, ZY), (xx, ysw, ZX), (XR + T / 2, ysw, ZX), (XR + T / 2, ysw, zsw + 34)],
       "CYKY-J 3x1,5")
    outlets.append(("SPINAC_POKOJ_A", "switch", (XR, ysw, zsw), (-1, 0, 0)))
    # --- strana K2: obývací část
    avo = valves + zavesy
    xz, yz0 = XR + T + 250, yi2[0] + 60        # vývod vedle portálu: nad ním už je rám, odbočka vede kolem VZT
    xd = ln.take(XR + T + 370, "KO", L_O, avoid=avo)
    k2("ZAS_OBYVAK_ZAPAD", xd, lambda xx: [(xx, yz0, ZY), (xx, yz0, ZX), (xz, yz0, ZX), (xz, yz0, ZY)]
       + down_wall(xz, xz, yi2[0], 1, zs))
    sock("ZAS_OBYVAK_ZAPAD", "socket", xz, yi2[0], 1, zs)
    hs, ob = ops["HS_PORTAL"], ops.get("OKNO_OBYVAK_JIH")
    xw = (hs[3] + ob[2]) / 2 if ob else hs[3] + 180
    xz2 = ln.take(xw, "KO", L_O, avoid=avo)
    k2("ZAS_OBYVAK_VYCHOD", xz2, lambda xx: down_wall(xx, xx, yi2[0], 1, zs))
    sock("ZAS_OBYVAK_VYCHOD", "socket", xz2, yi2[0], 1, zs)
    # pokoj B a ložnice: řady podél x jižně od kastlíku
    y_row2 = G.soffit[2] - 18.0
    rooms_b = [("SVETLO_POKOJ_B", "light", (xi0 + XR) / 2, "B", L_A), ("ZAS_POKOJ_B_STUL", "s", xi0 + 2950, "B", L_A),
               ("ZAS_POKOJ_B_POSTEL", "n", xi0 + 600, "B", L_A),
               ("SVETLO_LOZNICE", "light", (XL + T + xi1) / 2, "L", L_L), ("ZAS_LOZNICE_JIH", "s", XL + T + 700, "L", L_L),
               ("ZAS_LOZNICE_POSTEL", "n", xi1 - 700, "L", L_L)]
    for i, (nm, kind, x, rm, la) in enumerate(rooms_b):
        yr = y_row2 - {"n": 0, "light": 1, "s": 2}[kind] * ROW
        xd = ln.take((XR + T + 350 + i * ROW) if rm == "B" else (XL - 300 - i * ROW), "KO", L_O, avoid=avo)
        xg = ln.take(x, rm, la)
        head = lambda xx, yr=yr, xg=xg: [(xx, yr, ZY), (xx, yr, ZX), (xg, yr, ZX), (xg, yr, ZY)]   # noqa: E731
        if kind == "light":
            yl = (yi2[0] + yi2[1]) / 2
            k2(nm, xd, lambda xx, hd=head, xg=xg, yl=yl: hd(xx) + [(xg, yl, ZY), (xg, yl, G.ZCEIL)], "CYKY-J 3x1,5")
            outlets.append((nm, "light", (xg, yl, G.ZCEIL), (0, 0, -1)))
        else:
            yf, s = (yi2[1], -1) if kind == "n" else (yi2[0], 1)
            k2(nm, xd, lambda xx, hd=head, xg=xg, yf=yf, s=s: hd(xx) + down_wall(xg, xg, yf, s, zs))
            sock(nm, "socket", xg, yf, s, zs)
    for nm, xp, y, s, xw_ in (("SPINAC_POKOJ_B", XR + T / 2, dB[2] + 150, -1, XR + T + 190),
                              ("SPINAC_LOZNICE", XL + T / 2, dL[1] - 105, 1, XL - 120)):
        xd = ln.take(xw_ if xw_ < XL - 200 else XL - 420, "KO", L_O, avoid=avo)
        k2(nm, xd, lambda xx, xp=xp, y=y: [(xx, y, ZY), (xx, y, ZX), (xp, y, ZX), (xp, y, zsw + 34)], "CYKY-J 3x1,5")
        outlets.append((nm, "switch", (xp + s * T / 2, y, zsw), (s, 0, 0)))

    # rozdělení do žlabu: co odbočí nejdřív (největší x), leží nahoře
    west.sort(key=lambda w: -w[1])
    yso = dZ[1] - 150
    slots = [(k, l) for l in range(3) for k in range(NCOL)]
    slots.remove((0, 0))                              # dráha (0, 0): vypínač obývací části (odbočí už v zádveří)

    def feeder(k, l):
        """Z rozvaděče dutinou příčky vzhůru a po žlabu v zádveří na jih."""
        zl = Z["layers"][l]
        xr_ = xc - 15 + 15 * l
        y = Z["yb"][k]
        zs_ = b.z1 - 54 + 16 * l
        return [(XL + T, y, zs_), (xr_, y, zs_), (xr_, y, zl), (Z["hall_x"][k], y, zl)], zl
    f0, z0 = feeder(0, 0)
    cable("SPINAC_OBYVAK", f0 + [(Z["hall_x"][0], yso, z0), (xc, yso, z0), (xc, yso, zsw + 34)], "CYKY-J 3x1,5")
    outlets.append(("SPINAC_OBYVAK", "switch", (XL, yso, zsw), (-1, 0, 0)))
    for (nm, xd, tail, std, od), (k, l) in zip(west, slots):
        f, zl = feeder(k, l)
        y = Z["kast_y"][k]
        cable(nm, f + [(Z["hall_x"][k], y, zl)] + tail(xd, y, zl), std, od)
    R["info"]["tray_x_end"] = min(w[1] for w in west) - 40
    R["info"]["n_west"] = len(west) + 1

    # ------------------------------------------------ zádveří a koupelna: pod VZT, nad vodou
    east = []
    rk, wsh = G.rek, G.washer
    ent = ops["DVERE_VSTUP"]
    up_n = lambda x, z: (lambda yr: [(x, yr, ZE), (x, yr, G.ZC - 26), (x, yi1[1] + off, G.ZC - 26),   # noqa: E731
                                     (x, yi1[1] + off, z)])
    ylz = yi1[0] + 1350
    xlz = (XL + T + XT) / 2 - 100
    east.append(("SVETLO_ZADVERI", lambda yr: [(xlz, yr, ZE), (xlz, ylz, ZE), (xlz, ylz, G.ZCEIL_LOW)], "CYKY-J 3x1,5"))
    outlets.append(("SVETLO_ZADVERI", "light", (xlz, ylz, G.ZCEIL_LOW), (0, 0, -1)))
    xbo = G.boiler.x + 45
    east.append(("ZAS_BOJLER", lambda yr: [(xbo, yr, ZE), (xbo, yi1[0] - off, ZE), (xbo, yi1[0] - off, ZF + 1934)],
                 "CYKY-J 3x2,5"))
    sock("ZAS_BOJLER", "socket", xbo, yi1[0], 1, ZF + 1900)
    ysk, xsk = dK[1] - 102, XT - 25
    east.append(("SPINAC_KOUPELNA", lambda yr: [(xsk, yr, ZE), (xsk, ysk, ZE), (XT + T / 2, ysk, ZE),
                                                (XT + T / 2, ysk, zsw + 34)], "CYKY-J 3x1,5"))
    outlets.append(("SPINAC_KOUPELNA", "switch", (XT, ysk, zsw), (-1, 0, 0)))
    yz, zz_ = yi1[0] + 545, ZF + 1560
    east.append(("ZEBRIK_KOUPELNA", lambda yr: [(XT + T + 50, yr, ZE), (XT + T + 50, yz, ZE), (XT + T - 20, yz, ZE),
                                                (XT + T - 20, yz, zz_ + 34)], "CYKY-J 3x1,5"))
    outlets.append(("ZAS_ZEBRIK", "socket_t", (XT + T, yz, zz_), (1, 0, 0)))
    xl, yl_ = (XT + T + xi1) / 2 - 170, yi1[0] + 1200
    east.append(("SVETLO_KOUPELNA", lambda yr: [(xl, yr, ZE), (xl, yl_, ZE), (xl, yl_, G.ZCEIL_LOW)], "CYKY-J 3x1,5"))
    outlets.append(("SVETLO_KOUPELNA", "light", (xl, yl_, G.ZCEIL_LOW), (0, 0, -1)))
    xzk = min(G.basin.x + 330, G.shower.x0 - 80)
    east.append(("ZAS_KOUPELNA", lambda yr: [(xzk, yr, ZE), (xzk, yi1[0] - off, ZE), (xzk, yi1[0] - off, ZF + 1234)],
                 "CYKY-J 3x2,5"))
    outlets.append(("ZAS_KOUPELNA", "socket_t", (xzk, yi1[0], ZF + 1200), (0, 1, 0)))
    xm = (wsh.x0 + wsh.x1) / 2
    for nm, x in (("ZAS_PRACKA", xm - 20), ("ZAS_SUSICKA", xm + 80)):
        east.append((nm, (lambda f: f)(up_n(x, ZF + 2034)), "CYKY-J 3x2,5"))
        sock(nm, "socket", x, yi1[1], -1, ZF + 2000)
    xo = ent[3] + 170
    yfl = 2 * G.W + G.FAC
    east.append(("SVETLO_VENKU_VSTUP", lambda yr: up_n(xo, ZF + 2000)(yr) + [(xo, yfl, ZF + 2000)], "CYKY-J 3x1,5"))
    east.append(("REKUPERACE", lambda yr: [(rk.x0 + 80, yr, ZE), (rk.x0 + 80, rk.y0, ZE)],
                 "CYKY-J 3x1,5 + ovládací kabel"))
    ytop = rk.y0 - 14.0
    for m, (nm, tail, std) in enumerate(east):
        yb_ = Z["yb"][0] + 17 + 34 * m
        yr = ytop - ROW * (len(east) - 1 - m)
        xs = XL + T + 230 + ROW * m
        cable(nm, [(XL + T, yb_, b.z1 - 38), (xc, yb_, b.z1 - 38), (xc, yb_, ZE), (xs, yb_, ZE), (xs, yr, ZE)] + tail(yr),
              std)

    # ------------------------------------------------ pod rozvaděčem: vypínač zádveří, střídač, přívod, topné kabely
    ysz = b.y0 + 35
    cable("SPINAC_ZADVERI", [(XL + T, ysz, b.z0 + 30), (xc, ysz, b.z0 + 30), (xc, ysz, zsw + 34)], "CYKY-J 3x1,5")
    outlets.append(("SPINAC_ZADVERI", "switch", (XL + T, ysz, zsw), (1, 0, 0)))
    iv = G.inverter
    cable("FVE_AC", [(XL + T, b.y0 + 90, b.z0 + 30), (xc, b.y0 + 90, b.z0 + 30), (xc, b.y0 + 90, iv.z1 - 40),
                     (XL + T, b.y0 + 90, iv.z1 - 40)], "CYKY-J 3x2,5")
    xfl = XL + T - 25.0                              # svislé prostupy podlahou vedle příčníku
    yc_ = R["info"]["yc"]
    cable("TOPNE_KABELY_PRIVOD", [(XL + T, b.y0 + 216, b.z0 + 30), (xfl, b.y0 + 216, b.z0 + 30),
                                  (xfl, b.y0 + 216, G.Z_FLOOR_BOT - 25)], "CYKY-J 3x1,5")
    R["info"]["heat_box"] = (xfl, b.y0 + 216, G.Z_FLOOR_BOT)
    ys_ = b.y0 + 135
    x_out = G.X_LIVING - 450
    R["info"]["supply"] = (xfl, ys_)
    R["info"]["pillar_x"] = x_out
    out.append(spec("KABEL_PRIVOD_CYKY4x16", [(x_out, 2 * G.W + 4500, -800), (x_out, ys_, -800), (xfl, ys_, -800),
                                              (xfl, ys_, b.z0 + 60), (XL + T, ys_, b.z0 + 60)], 22, 0, SUB_E, "cable",
                    "Cu", "CYKY-J 4x16", gap=3, kind="cable", r=60, typ="electrical"))
    # FVE: stejnosměrné vodiče ze střechy v ochranné trubce dutinou příčky do střídače
    ydc = Z["yb"][0] + 346.0
    xdc = xc - 15
    zr = lambda y: G.z_roof_top_est(y)   # noqa: E731
    yp = G.ROOF_Y0 + 450 + 2 * 1134 + 300 - 120
    out.append(spec("FVE_DC_CHRANICKA", [(XL + T, ydc, iv.z1 - 40), (xdc, ydc, iv.z1 - 40), (xdc, ydc, zr(ydc) + 160),
                                         (xdc, ydc - 120, zr(ydc) + 160), (xdc, ydc - 120, zr(ydc - 120) + 16),
                                         (xdc, yp, zr(yp) + 16)], 20, 1.5, "TZB/FVE", "cable", "PA UV + 4x H1Z2Z2-K 6",
                    "ohebná trubka 20 s DC vodiči FVE", gap=3, kind="cable", r=40, typ="electrical"))
    R["info"]["dc"] = (xdc, ydc)

    # společné otvory: dutina za rozvaděčem bez MW, štěrbina za skříní, vstup do žlabu, žlab skrz příčku do kastlíku
    y0_, y1_ = Z["yb"][0] - 12, Z["yb"][-1] + 34 + 12
    hx, ky = Z["hall_x"], Z["kast_y"]
    R["pen_extra"] += [
        box(XL + 12.6, XL + T - 12.6, y0_, y1_, b.z1 - 70, Z["tz1"] + 2),
        box(XL + T - 13, XL + T + 1, y0_, y1_, b.z1 - 70, b.z1 - 10),
        box(XL + T - 13, XL + T + 1, y0_, Z["yb"][-1] + 12, Z["tz0"], Z["tz1"] + 2),
        box(XL + T + 10, hx[-1] + 14, ky[-1] - 12, Z["yb"][-1] + 16, Z["tz0"] - 6, Z["tz1"] + 2),
        box(R["info"]["tray_x_end"] - 5, XL + T + 12, ky[-1] - 14, ky[0] + 14, Z["tz0"] - 6, Z["tz1"] + 2)]
    R["pen_skip"] = R.get("pen_skip", []) + [
        (XL + 12, hx[-1] + 14, y0_, y1_ + 2, b.z1 - 75, Z["tz1"] + 2),
        (XL + T, hx[-1] + 14, ky[-1] - 12, Z["yb"][-1] + 16, Z["tz0"], Z["tz1"] + 2),
        (R["info"]["tray_x_end"] - 5, hx[-1] + 14, ky[-1] - 14, ky[0] + 14, Z["tz0"], Z["tz1"] + 2)]
    R["outlets"] = outlets
    R["elz"] = Z
    return out


def _tray(x0, x1, y0, y1, z0, z1, t=1.5, open_=()):
    s = box(x0, x1, y0, y1, z0, z1).cut(box(x0 + t if "x0" not in open_ else x0 - 1, x1 - t if "x1" not in open_ else x1 + 1,
                                            y0 + t if "y0" not in open_ else y0 - 1, y1 - t if "y1" not in open_ else y1 + 1,
                                            z0 + t, z1 + 1))
    return s


def build(h, G, R):
    Z = R["elz"]
    XL, T, ZF = G.X_LIVING, G.PT, G.ZF
    hx, ky = Z["hall_x"], Z["kast_y"]
    tz0, tz1 = Z["tz0"], Z["tz1"]
    # kabelový žlab: část v zádveří (podél y) + část v kastlíku (podél x), dno leží na závěsech společných s VZT
    hall = _tray(hx[0] - 10, hx[-1] + 10, ky[-1] - 9, Z["yb"][-1] + 12, tz0, tz1)
    kast = _tray(R["info"]["tray_x_end"], hx[0] - 8, ky[-1] - 9, ky[0] + 9, tz0, tz1, open_=("x1",))
    hall = hall.cut(box(hx[0] - 12, hx[0] - 7, ky[-1] - 7.5, ky[0] + 40, tz0 + 1.5, tz1 + 1))          # napojení kastlíku
    hall = hall.cut(box(hx[0] - 12, hx[0] - 7, Z["yb"][0] - 8, Z["yb"][-1] + 8, tz0 + 1.5, tz1 + 1))    # vstup z rozvaděče
    yso = G.doors_int["ZADVERI"][1] - 150
    hall = hall.cut(box(hx[0] - 12, hx[0] - 7, yso - 8, yso + 40, tz0 + 1.5, tz1 + 1))
    h.add("KABELOVY_ZLAB", hall.fuse(kast).clean(), SUB_E, "galv", "purchased", "drátěný / plechový žlab 50 mm",
          "ocel Zn")
    b = G.board
    h.add("ROZVADEC_RE", box(b.x, b.x + 115, b.y0, b.y1, b.z0, b.z1), SUB_E, "electro", "electrical",
          "rozvaděč nástěnný 3x18 modulů (jističe, chrániče 30 mA, SPD, relé světel)", "plast")
    h.add("ROZVADEC_DVIRKA", box(b.x + 115, b.x + 125, b.y0 + 10, b.y1 - 10, b.z0 + 10, b.z1 - 10), SUB_E, "white",
          "electrical", "dvířka rozvaděče", "plast")
    for j, zp in enumerate((b.z0 + 60, b.z1 - 100)):
        h.add(f"ROZVADEC_ZAVES_{j + 1}", cyl(5, 40, (b.x + 120, b.y0 + 5, zp)).fuse(
            box(b.x + 115, b.x + 125, b.y0, b.y0 + 10, zp, zp + 40)).clean(), SUB_E, "white", "electrical",
              "závěs dvířek", "plast")
    h.motion["ROZVADEC_DVIRKA"] = {"motion": {"type": "hinge", "range": [0, 110], "pin": "ROZVADEC_ZAVES_1"}}
    # hybridní střídač pod rozvaděčem na montážní liště
    iv = G.inverter
    h.add("FVE_STRIDAC_LISTA", box(iv.x, iv.x + 12, iv.y0 + 40, iv.y1 - 40, iv.z1 - 130, iv.z1 - 70), "TZB/FVE", "galv",
          "purchased", "montážní lišta střídače (vruty do CW/UA a výztuhy v příčce)", "ocel Zn")
    body = box(iv.x + 12, iv.x + 180, iv.y0, iv.y1, iv.z0, iv.z1)
    fins = [box(iv.x + 11, iv.x + 40, iv.y0 + 30 + i * 30, iv.y0 + 48 + i * 30, iv.z0 + 40, iv.z1 - 150)
            for i in range(int((iv.y1 - iv.y0 - 60) // 30))]
    body = body.cut(*fins)
    bus = box(iv.x, iv.x + 12, b.y0 + 60, iv.y1 - 20, iv.z1 - 60, iv.z1 - 15)       # kabelový vstup do stěny
    h.add("FVE_STRIDAC", body.fuse(bus).clean(), "TZB/FVE", "furn_dark", "electrical", "hybridní střídač 4 kW", "Al")
    for nm, kind, (x, y, z), nv in R.get("outlets", []):
        if kind == "light":
            s = cyl(150, 50, (x, y, z - 50))
            h.add(nm, s, SUB_E, "white", "electrical", "LED svítidlo přisazené Ø300", "Al + PMMA")
            continue
        fin = {"socket_k": 10.0, "socket_t": 8.0}.get(kind, 0.0)
        p = (x + nv[0] * fin, y + nv[1] * fin, z)
        h.add(f"{nm}_KRABICE", cyl2((p[0] - nv[0] * 40, p[1] - nv[1] * 40, z), p, 34), SUB_E, "white", "electrical",
              "přístrojová krabice do dutých stěn 68/40", "PVC")
        q = (p[0] + nv[0] * 10, p[1] + nv[1] * 10, z)
        a0 = [min(p[i], q[i]) for i in range(3)]
        a1 = [max(p[i], q[i]) for i in range(3)]
        for i in range(2):
            if nv[i] == 0:
                a0[i] -= 40
                a1[i] += 40
        pl = box(a0[0], a1[0], a0[1], a1[1], z - 40, z + 40)
        if kind != "switch":       # zásuvka: miska s dutinkami, ať je poznat od vypínače
            pl = pl.cut(cyl2(tuple(p[i] + nv[i] * 4 if i < 2 else z for i in range(3)),
                             tuple(p[i] + nv[i] * 12 if i < 2 else z for i in range(3)), 20))
        h.add(nm, pl, SUB_E, "white", "electrical", "vypínač řazení 1" if kind == "switch" else (
            "zásuvka 230 V IP44" if kind == "socket_t" else "zásuvka 230 V 16 A"), "plast")
    # elektroměrový pilíř u hranice pozemku (kabel vstupuje do základu pilíře)
    xp = R["info"]["pillar_x"]
    h.add("ELEKTROMEROVY_PILIR", box(xp - 300, xp + 300, 2 * G.W + 4500, 2 * G.W + 4800, G.Z_GROUND - 600,
                                     G.Z_GROUND + 1400), SUB_E, "concrete", "electrical",
          "elektroměrový pilíř s HDS a RE", "beton / plast")
    # odbočná krabice topných kabelů odpadů: IP68, přišroubovaná zespodu na CETRIS
    xh, yh, zh = R["info"]["heat_box"]
    h.add("KRABICE_TOPNE_KABELY", box(xh - 45, xh + 45, yh - 45, yh + 45, zh - 42, zh).cut(
        box(xh - 41, xh + 41, yh - 41, yh + 41, zh - 38, zh - 4), cyl(5.2, 6, (xh, yh, zh - 5))), SUB_E, "black", "electrical",
          "odbočná krabice IP68 (termostat topných kabelů)", "PC")
    # průchodka DC vodičů střechou + podložky trubky na fólii
    xd, yd = R["info"]["dc"]
    zr = G.z_roof_top(yd)
    pads = []
    for i in range(5):
        y = yd - 420 - i * 400
        pads.append(box(xd - 40, xd + 40, y - 30, y + 30, G.z_roof_top(y - 30), G.z_roof_top(y) + 22).cut(
            cyl2((xd, y - 60, G.z_roof_top(y - 60) + 16), (xd, y + 60, G.z_roof_top(y + 60) + 16), 10)))
    h.add("FVE_DC_PODLOZKY", cq.Compound.makeCompound(pads), "TZB/FVE", "rubber", "purchased",
          "5x EPDM podložka s příchytkou trubky, á 400", "EPDM", pieces=True)
    h.add("FVE_PROSTUP_STRECHOU", tube2((xd, yd, zr + 4.2), (xd, yd, zr + 110), 60, 19.5).fuse(
        tube2((xd, yd, zr + 4.2), (xd, yd, zr + 7.2), 160, 69.5)).clean(), "TZB/FVE", "pvc_roof", "purchased",
          "kabelová průchodka s manžetou mPVC, navařená na hydroizolaci", "mPVC")
