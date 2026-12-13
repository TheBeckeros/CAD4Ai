"""TZB: kanalizace (HT/KG se spádem), vodovod (PE-X, rozdělovače, vodoměrná sestava), vzduchotechnika (rekuperace,
rozvody, ventily, mřížky), vytápění a chlazení (split TČ, otopný žebřík), elektro (rozvaděč, kabely, zásuvky,
vypínače, svítidla) a FVE kabeláž.

routes(G) spočítá trasy jen z dispozice G (bez stavby). penetrations(G, R) z nich udělá nástroje prostupů, kterými
se ještě PŘED stavbou vyříznou konstrukce (podlaha, stěny, příčky, podhledy, střecha, nábytek). build(h, G, R)
pak trasy postaví jako trubky + kolena + tvarovky a přidá zařízení.
"""
import math

import cadquery as cq

from lib_common import box, cyl, cyl2, tube2, route, tee_solid, fuse_all, elbow_solid, V

SUB_K = "TZB/Kanalizace"
SUB_V = "TZB/Voda"
SUB_VZT = "TZB/VZT"
SUB_T = "TZB/Vytapeni_chlazeni"
SUB_E = "TZB/Elektro"


def spec(name, pts, od, t, sub, col, mat, std, insul=0.0, gap=5.0, kind="pipe", r=None, typ="purchased", pen=True,
         elbows=True, insul_zmax=None):
    return dict(name=name, pts=[tuple(map(float, p)) for p in pts], od=od, t=t, sub=sub, col=col, mat=mat, std=std,
                insul=insul, gap=gap, kind=kind, r=r, typ=typ, pen=pen, elbows=elbows, insul_zmax=insul_zmax)


def _sloped(p0, moves, z_end, stub=80.0):
    """Body vodorovné trasy z p0 přes tahy moves [('x', dx), ('y', dy)], která skončí na z_end (rovnoměrný spád);
    posledních `stub` mm vodorovně (vstup do hrdla tvarovky)."""
    L = sum(abs(d) for _, d in moves) - stub
    s = (p0[2] - z_end) / L
    pts = [tuple(p0)]
    p = list(p0)
    for i, (ax, d) in enumerate(moves):
        last = i == len(moves) - 1
        dd = d - math.copysign(stub, d) if last else d
        if ax == "x":
            p[0] += dd
        else:
            p[1] += dd
        p[2] -= abs(dd) * s
        pts.append(tuple(p))
    ax, d = moves[-1]
    q = list(p)
    if ax == "x":
        q[0] += math.copysign(stub, d)
    else:
        q[1] += math.copysign(stub, d)
    pts.append(tuple(q))
    return pts, s


# ====================================================================== trasy

def routes(G):
    P = G.P
    R = {"pipes": [], "info": {}, "pen_extra": []}
    W, L = G.W, G.L
    ZF = G.ZF
    yi1, yi2 = G.YI["K1"], G.YI["K2"]
    xe = G.XI[1]
    add = R["pipes"].append

    # ------------------------------------------------------------ kanalizace
    sx, sy = G.stack.x, G.stack.y
    yc = 2 * W - 576.0            # sběrné potrubí pod K1 (mezi řadami zemních vrutů)
    zN = -285.0                   # osa uzlu (spodní tvarovka) pod podlahou
    z110 = -235.0                 # nejvyšší osa DN110 pod podlahou (izolace 20 mm)
    z50 = -205.0                  # nejvyšší osa DN50/40 pod podlahou
    R["info"].update(sx=sx, sy=sy, yc=yc, zN=zN)
    # WC: odpad z mísy vodorovně do předstěny, svisle dolů pod podlahu, pod podlahou k uzlu
    ww = G.wc_wall
    wx = ww.x0 - 8.0
    xw = G.bay(xe - 100)
    nodeE = sx + 55 + 3.5 + 2       # konec větve u uzlu (na hrdle tvarovky)
    pts_b, s_b = _sloped((xw, G.wc.y, z110), [("y", yc - G.wc.y), ("x", nodeE - xw)], zN)
    add(spec("KAN_VETEV_KOUPELNA", [(wx, G.wc.y, ZF + 230), (xw, G.wc.y, ZF + 230)] + pts_b, 110, 2.7, SUB_K, "ht",
             "PP-HT", "HT DN110", insul=20, r=90, insul_zmax=0.0))
    R["info"]["s_bath"] = s_b

    def zb_at(x):   # osa hlavní větve koupelny v místě x (úsek podél -x)
        return pts_b[1][2] - s_b * (xw - x)
    # sprcha a umyvadlo: svisle pod podlahu, šikmo (spád) k hlavní větvi, posledních 80 mm vodorovně do odbočky
    yend = yc - 55 - 3.5 - 2
    main0 = pts_b[1]                      # roh hlavní větve (xw, yc)
    main1 = pts_b[-2]                     # konec spádového úseku
    R["tees"] = []
    xs, ys = G.shower_drain
    xb = G.bay(G.basin.x)
    yb = G.basin.y + 8 + 225
    for nm, x0_, y0_, ztop_, od, std in (("SPRCHA", xs, ys, ZF, 50, "HT DN50"),
                                         ("UMYVADLO", xb, yb, ZF + 800, 40, "HT DN40")):
        zt = zb_at(x0_)
        add(spec(f"KAN_{nm}", [(x0_, y0_, ztop_), (x0_, y0_, z50), (x0_, yend - 80, zt), (x0_, yend, zt)], od, 1.8,
                 SUB_K, "ht", "PP-HT", std, insul=20, r=od, insul_zmax=0.0))
        R["info"][f"s_{nm.lower()}"] = (z50 - zt) / (yend - 80 - y0_)
        R["tees"].append((f"KAN_ODBOCKA_{nm}", main0, main1, (x0_, yc, zt), 110, (0, -1, 0), od))
    # kuchyňský dřez
    sxk, syk, szk = G.sink_out_pt
    xk = G.bay(sxk)
    yk = G.kitchen.y1 - 100
    nodeW = sx - 55 - 3.5 - 2
    pts_k, s_k = _sloped((xk, yk, z50), [("y", yc - yk), ("x", nodeW - xk)], zN)
    add(spec("KAN_VETEV_KUCHYNE", [(sxk, syk, szk), (sxk, syk, ZF + 450), (xk, yk, ZF + 450)] + pts_k, 50, 1.8, SUB_K,
             "ht", "PP-HT", "HT DN50", insul=20, r=50, insul_zmax=0.0))
    R["info"]["s_kitchen"] = s_k

    def zk_at(x):   # osa kuchyňské větve v místě x (úsek podél +x na y = yc)
        return pts_k[1][2] - s_k * (x - xk)
    yend_k = yc - 25 - 3.5 - 2
    # pojistný ventil bojleru: nálevka HL21 pod ventilem, DN40 svisle pod podlahu a se spádem do kuchyňské větve
    b = G.boiler
    xv = G.bay(b.x + 70)
    yv = max(G.meter.y0 + 40, b.y + b.r + 40)   # osa vodorovného úseku studené vody k bojleru (za bojlerem)
    R["info"]["safety"] = (xv, yv)
    zt = zk_at(xv)
    add(spec("KAN_POJISTNY_VENTIL", [(xv, yv, ZF + 120), (xv, yv, z50), (xv, yend_k - 80, zt), (xv, yend_k, zt)], 40,
             1.8, SUB_K, "ht", "PP-HT", "HT DN40", insul=20, r=40, insul_zmax=0.0))
    R["info"]["s_pojistny"] = (z50 - zt) / (yend_k - 80 - yv)
    R["tees"].append(("KAN_ODBOCKA_POJISTNY_VENTIL", pts_k[1], pts_k[-2], (xv, yc, zt), 50, (0, -1, 0), 40))
    # myčka: odpadní hadice do odbočky na svislém odpadu dřezu (nad sifonem, s obloukem nad úrovní dna myčky)
    zmy = ZF + 560
    xmy = sxk + 25 + 3.5 + 2
    xdw = G.kitchen.x0 + 1800 + 2          # levý bok myčky
    add(spec("KAN_MYCKA", [(xmy, syk, zmy), (xdw - 150, syk, zmy), (xdw - 150, yk - 20, zmy), (xdw, yk - 20, zmy)], 22,
             2.0, SUB_K, "ht", "PP", "odpadní hadice myčky 22", r=30))
    R["tees"].append(("KAN_ODBOCKA_MYCKA", (sxk, syk, zmy - 100), (sxk, syk, zmy + 100), (sxk, syk, zmy), 50, (1, 0, 0),
                      22))
    # stoupačka (odvětrání nad střechu) + patní koleno k uzlu
    z_top = G.z_roof_top_est(sy) + 450
    ynode = yc + 55 + 3.5 + 2
    add(spec("KAN_STOUPACKA", [(sx, sy, z_top), (sx, sy, zN), (sx, ynode, zN)], 110, 2.7, SUB_K,
             "ht", "PP-HT", "HT DN110", r=90))
    R["info"]["z_vent_top"] = z_top
    # pračka: sifon HL na čele šachty stoupačky ve výšce ~0,7 m (výtlak čerpadla pračky max. ~1 m),
    # krátká DN50 skrz SDK šachty do odbočky na stoupačce
    zw_ = ZF + 700
    y_face = sy - 90.0            # líc SDK šachty do zádveří (build_stack_box: y0 = sy - 90)
    R["info"].update(z_wash=zw_, y_wash=y_face)
    add(spec("KAN_PRACKA", [(sx, sy - 55 - 3.5 - 2, zw_), (sx, y_face, zw_)], 50, 1.8, SUB_K, "ht", "PP-HT",
             "HT DN50", r=50, elbows=False))
    R["tees"].append(("KAN_ODBOCKA_PRACKA", (sx, sy, zw_ - 200), (sx, sy, zw_ + 200), (sx, sy, zw_), 110, (0, -1, 0), 50,
                      sy - y_face - 5))
    # kondenzát rekuperace: hrdlo z čela jednotky do suché zápachové uzávěrky vedle ní (nad CD profilem podhledu,
    # pod jednotkou je jen ~30 mm), z uzávěrky krátce vodorovně do odbočky na stoupačce
    rk = G.rek
    xs0, xs1 = rk.x1 + 8, sx - 55 - 23
    zc1 = rk.z0 + 15
    xc1 = sx - 55 - 3.5 - 2
    R["info"].update(cond=(xs0, xs1, sy, rk.z0, zc1))
    R["pen_extra"].append(box(xs0, xs1, sy - 20, sy + 20, rk.z0, rk.z0 + 80))   # uzávěrka: závěsy podhledu mimo
    add(spec("KAN_KONDENZAT_REKUPERACE", [(xs1, sy, zc1), (xc1, sy, zc1)], 20, 1.8, SUB_K, "ht", "PP",
             "PP 20 kondenzát", elbows=False))
    R["tees"].append(("KAN_ODBOCKA_KONDENZAT", (sx, sy, zc1 - 100), (sx, sy, zc1 + 100), (sx, sy, zc1), 110, (-1, 0, 0),
                      20, sx - xs1 - 2))
    # svodné potrubí KG do terénu (nezámrzná hloubka) a ven na sever
    L_kg = 2 * W + 3500 - yc
    R["info"]["s_svodne_kg"] = 0.02
    add(spec("KAN_SVODNE_KG", [(sx, yc, zN - 55 - 3.5 - 2 - 1), (sx, yc, -1500), (sx, 2 * W + 3500, -1500 - 0.02 * L_kg)],
             125, 3.2, SUB_K, "kg", "PVC-U", "KG DN125 SN8", r=125))

    # ------------------------------------------------------------ voda
    m = G.meter
    xr = G.X_TECH - 60.0
    y_ri = m.y0 + 30
    zm = (m.z0 + m.z1) / 2
    add(spec("VODA_PRIPOJKA_PE32", [(xr - 300, 2 * W + 3500, -1300), (xr - 300, y_ri, -1300), (xr, y_ri, -1300),
                                    (xr, y_ri, zm), (xr, m.y1 - 30, zm), (xr, m.y1 - 30, ZF + 800 - 16)], 32, 3.0, SUB_V,
             "pe_water", "PE100", "PE 32x3,0 SDR11", r=50))
    R["info"]["meter"] = (xr, y_ri, m.y1 - 30, zm)
    zc_h, zh_h = ZF + 800, ZF + 950
    hy0, hy1 = m.y0 + 40, m.y1 - 20
    R["info"]["headers"] = (xr, hy0, hy1, zc_h, zh_h)

    def line(nm, pts, hot):
        add(spec(nm, pts, 16, 2.2, SUB_V, "pex_hot" if hot else "pex_cold", "PE-Xa", "PE-Xa 16x2,2",
                 insul=6 if hot else 0, gap=3))

    zup = G.ZCEIL_LOW + 80      # nad sníženým podhledem
    xpc = G.X_TECH + G.PT / 2   # dutina příčky zádveří / koupelna: stoupačky z rozdělovače (ne volně po stěně)
    xbath = G.X_TECH + G.PT + 50
    xrs = xr - 90.0
    ys_cav = yi1[0] - 27.0      # osa dutiny roštu jižní stěny koupelny
    xe_cav = L - G.END_IN - 15.0
    yn_cav = yi1[1] + 27.0
    bx = G.basin.x
    # umyvadlo c/h
    for j, (hot, dx) in enumerate(((False, -40), (True, 40))):
        y0 = hy0 + 30 + j * 30
        zh = zh_h if hot else zc_h
        line(f"VODA_UMYVADLO_{'T' if hot else 'S'}", [(xr + 16, y0, zh), (xpc, y0, zh), (xpc, y0, zup + j * 25),
                                                      (xbath, y0, zup + j * 25), (xbath, ys_cav, zup + j * 25),
                                                      (bx + dx, ys_cav, zup + j * 25), (bx + dx, ys_cav, ZF + 550),
                                                      (bx + dx, yi1[0] + 20, ZF + 550)], hot)
    # sprcha c/h (východní stěna)
    ysh = (G.shower.y0 + G.shower.y1) / 2
    for j, hot in enumerate((False, True)):
        y0 = hy0 + 90 + j * 30
        zh = zh_h if hot else zc_h
        yy = ysh + (-40 if not hot else 40)
        line(f"VODA_SPRCHA_{'T' if hot else 'S'}", [(xr + 16, y0, zh), (xpc, y0, zh), (xpc, y0, zup + 50 + j * 25),
                                                    (xbath + 60, y0, zup + 50 + j * 25),
                                                    (xbath + 60, yy, zup + 50 + j * 25), (xe_cav, yy, zup + 50 + j * 25),
                                                    (xe_cav, yy, ZF + 1100), (xe - 8, yy, ZF + 1100)], hot)
    # WC
    line("VODA_WC_S", [(xr + 16, hy0 + 150, zc_h), (xpc, hy0 + 150, zc_h), (xpc, hy0 + 150, zup),
                       (xbath + 120, hy0 + 150, zup), (xbath + 120, G.wc.y + 275, zup),
                       (xe_cav, G.wc.y + 275, zup), (xe_cav, G.wc.y + 275, ZF + 1150),
                       (ww.x1 - 87, G.wc.y + 275, ZF + 1150), (ww.x1 - 87, G.wc.y + 150, ZF + 1150),
                       (ww.x1 - 87, G.wc.y + 150, ZF + 1080)], False)   # shora do nádržky modulu
    # kuchyně c/h: přes zádveří nad podhledem, v dutině severní stěny
    xk_up = G.X_LIVING + G.PT + 60
    ycorr = 3650.0 if G.ext else yi1[0] + 1130
    xtall = G.kitchen.x1 - 450
    for j, hot in enumerate((False, True)):
        y0 = hy0 + 195 + j * 30
        zh = zh_h if hot else zc_h
        zz = zup + j * 40
        xs_ = G.kitchen.sink_x + (-60 if not hot else 60)
        xkr = xrs - 60 - j * 35
        xd = xtall + (40 if not hot else 0)
        zl = ZF + (450 if not hot else 490)
        line(f"VODA_KUCHYNE_{'T' if hot else 'S'}", [(xr + 16, y0, zh), (xpc, y0, zh), (xpc, y0, zz), (xkr, y0, zz),
                                                     (xkr, ycorr + j * 30, zz), (xk_up + j * 30, ycorr + j * 30, zz),
                                                     (xk_up + j * 30, yn_cav, zz), (xd, yn_cav, zz), (xd, yn_cav, zl),
                                                     (xs_, yn_cav, zl), (xs_, yi1[1] - 25, zl)], hot)
    # myčka: přívodní hadice z rohového ventilu dřezu (ventil s odbočkou pro myčku) skrz bok skříňky
    xs_c = G.kitchen.sink_x - 60
    zl_c = ZF + 450
    yv_c = yi1[1] - 25 - 45
    add(spec("VODA_MYCKA_HADICE", [(xs_c + 11, yv_c + 15, zl_c), (xs_c + 40, yv_c + 15, zl_c), (xs_c + 40, yv_c + 15, zl_c + 70),
                                   (G.kitchen.x0 + 1802, yv_c + 15, zl_c + 70)], 18, 2.0, SUB_V, "pex_cold", "PVC",
             "přívodní hadice myčky 3/4\"", r=25, gap=3))
    # flexi hadice z rohových ventilů do baterií (dřez, umyvadlo) – skrz desku / umyvadlo do otvoru baterie
    kz_top = G.kitchen.z_top
    for j, hot in enumerate((False, True)):
        xv_ = G.kitchen.sink_x + (60 if hot else -60)
        zv_ = ZF + (490 if hot else 450)
        yt_ = yi1[1] - 25 - 45
        add(spec(f"VODA_FLEXI_DREZ_{'T' if hot else 'S'}", [(xv_, yt_, zv_), (xv_, yt_ - 15, zv_),
                                                             (xv_, yt_ - 15, kz_top - 110),
                                                             (G.kitchen.sink_x + (8 if hot else -8), yt_ - 15, kz_top - 110),
                                                             (G.kitchen.sink_x + (8 if hot else -8), yt_ - 15, kz_top)],
                 10, 1.0, SUB_V, "chrome", "nerez opletení", "flexi hadice 3/8\" 500", r=15, gap=2))
        xb_ = G.basin.x + (40 if hot else -40)
        ybt = yi1[0] + 20 + 45
        yfb = yi1[0] + 8 + 30                     # osa baterie umyvadla
        add(spec(f"VODA_FLEXI_UMYVADLO_{'T' if hot else 'S'}", [(xb_, ybt, ZF + 550), (xb_, ybt + 15, ZF + 550),
                                                                 (xb_, ybt + 15, ZF + 760), (G.basin.x + (8 if hot else -8), ybt + 15, ZF + 760),
                                                                 (G.basin.x + (8 if hot else -8), yfb, ZF + 760),
                                                                 (G.basin.x + (8 if hot else -8), yfb, ZF + 850)],
                 10, 1.0, SUB_V, "chrome", "nerez opletení", "flexi hadice 3/8\" 400", r=15, gap=2))
    # pračka (v dutině příčky nad dveřmi koupelny, pak podél severní stěny)
    wsh = G.washer
    xp_cav = G.X_TECH + G.PT / 2
    # v příčce nad dveřmi koupelny, za zárubní dolů do šachty, ventil na čele šachty vedle sifonu (dřív volně pod stropem)
    yw_f = G.stack.y - 90.0                      # líc SDK šachty
    yv_ = yw_f + 21.5                            # za deskou šachty, před stoupačkou
    xw_ = G.stack.x + 30
    # v příčce: vstup za kabely z rozvaděče, svisle těsně u zárubně koupelny, nad nadpražím (pod VZT) přes dveře
    y_up = G.doors_int["KOUPELNA"][1] - 62
    zrun = ZF + G.P.DOOR_RO_H + 140
    line("VODA_PRACKA_S", [(xr + 16, hy1 - 35, zc_h), (xp_cav, hy1 - 35, zc_h), (xp_cav, y_up, zc_h),
                           (xp_cav, y_up, zrun), (xp_cav, yv_, zrun), (xp_cav, yv_, ZF + 900), (xw_, yv_, ZF + 900),
                           (xw_, yw_f - 2, ZF + 900)], False)
    # bojler: studená dole, teplá nahoře
    b = G.boiler
    yb_s = b.y + b.r
    xv, yv = R["info"]["safety"]
    xin = xv - 60
    y_in = b.y + math.sqrt(b.r ** 2 - (abs(xin - b.x) - 8) ** 2)     # hrdlo dosedá na plášť
    pts_b = [(xr - 16, hy0, zc_h), (xr - 190, hy0, zc_h), (xr - 190, hy0, ZF + 250)]
    if abs(yv - hy0) > 1:
        pts_b.append((xr - 190, yv, ZF + 250))
    line("VODA_BOJLER_S", pts_b + [(xin, yv, ZF + 250), (xin, y_in, ZF + 250)], False)
    add(spec("VODA_BOJLER_T", [(b.x + b.r, b.y, ZF + 1250), (G.X_TECH - 18, b.y, ZF + 1250),
                               (G.X_TECH - 18, hy0 + 15, ZF + 1250), (G.X_TECH - 18, hy0 + 15, zh_h),
                               (xr + 16, hy0 + 15, zh_h)], 20, 2.8, SUB_V, "pex_hot", "PE-Xa", "PE-Xa 20x2,8", gap=3))

    # ------------------------------------------------------------ VZT
    rk = G.rek
    zd = G.ZCEIL - 115.0          # osa rozvodů DN125 v kastlíku a nad podhledy
    G.zduct = zd
    zfl = G.soffit_zb + 12.5 + 26 + 2  # osa plochého kanálu pod průvlakem
    y_sup, y_eta = G.y_sup, G.y_eta
    xsup = rk.x0 - 222.0
    xeta = rk.x0 - 422.0
    ylsup = rk.y0 + 150
    yleta = rk.y1 - 150

    def duct(nm, pts, d=125, ins=0.0, sub=SUB_VZT):
        add(spec(nm, pts, d, 0.6, sub, "duct", "pozink", f"SPIRO DN{d}", insul=ins, gap=10, kind="duct", r=d * 0.75,
                 typ="purchased"))
    # přívod (SUP): rekuperace -> obytná kuchyně, pokoj A (konec), odbočky pokoj B, ložnice
    duct("VZT_PRIVOD_HLAVNI", [(rk.x0, ylsup, zd), (xsup, ylsup, zd), (xsup, y_sup, zd),
                               (G.X_ROOMS + G.PT - 12, y_sup, zd), (G.X_ROOMS, y_sup, zd)])
    xa_lv = G.X_ROOMS + G.PT + 1800
    duct("VZT_PRIVOD_OBYVAK", [(xa_lv, y_sup, zd - 62.5 - 3), (xa_lv, y_sup, G.soffit_zb - 12.5)], 100)
    xz_v, yz_v = xeta, (yi1[0] + G.rek.y0) / 2
    duct("VZT_ODVOD_ZADVERI", [(xz_v, yz_v, zd - 62.5 - 3), (xz_v, yz_v, G.ZCEIL_LOW)], 100)
    R["vzt_valves"] = dict(zadveri=(xz_v, yz_v))
    R["vzt"] = dict(zd=zd, zfl=zfl, y_sup=y_sup, y_eta=y_eta, xsup=xsup, xeta=xeta, xa_lv=xa_lv,
                    xb_br=G.X_ROOMS + G.PT + 250, xl_br=G.X_LIVING - 200, y_br=G.y_br)
    # plochý kanál 132x52 pod průvlakem: pokoj B a ložnice (obdélníkové díly v build), prostupy příčkami
    v = R["vzt"]
    for x_br, x_end in ((v["xb_br"], G.X_ROOMS - 1), (v["xl_br"], G.X_LIVING + G.PT + 1)):
        R["pen_extra"].append(box(min(x_br - 71, x_end - 5), max(x_br + 71, x_end + 5), v["y_br"] - 71,
                                  v["y_br"] + 71, zfl - 31, zfl + 31))
        R["pen_extra"].append(box(x_br - 75, x_br + 75, v["y_br"] - 71, y_sup + 35, zfl - 31, zd - 60))
    # odvod (ETA): kuchyň (konec v kastlíku), zádveří (odbočka), koupelna (samostatně z druhého konce)
    xk_eta = G.kitchen.x0 + 1700
    duct("VZT_ODVOD_HLAVNI", [(rk.x0, yleta, zd), (xeta, yleta, zd), (xeta, y_eta, zd), (xk_eta, y_eta, zd),
                              (xk_eta, y_eta, G.soffit_zb - 12.5)])
    duct("VZT_ODVOD_KOUPELNA", [(rk.x1, ylsup, zd), (G.bath.x0 + 400, ylsup, zd),
                                (G.bath.x0 + 400, ylsup, G.ZCEIL_LOW)])
    # venkovní vzduch / odpadní vzduch DN160 izolované, prostup severní stěnou
    yout = 2 * W + G.FAC + 20
    duct("VZT_SANI_ODA", [(rk.x0 + 250, rk.y1, (rk.z0 + rk.z1) / 2), (rk.x0 + 250, yout, (rk.z0 + rk.z1) / 2)], 160,
         ins=25)
    # výfuk z východního čela jednotky nad podhledem koupelny a ven severní stěnou ~1,8 m od sání (zkrat vzduchu)
    ze = (rk.z0 + rk.z1) / 2
    ye = G.stack.y - 55 - 105 - 5
    xe_out = G.X_TECH + G.PT + 700
    if ye >= G.wc.y + 275 + 8 + 105 + 3:      # mezi stoupačkou a vodou k WC je místo (V1, V3)
        duct("VZT_VYFUK_EHA", [(rk.x1, ye, ze), (xe_out, ye, ze), (xe_out, yout, ze)], 160, ins=25)
        R["info"]["vzt_oda_eha"] = xe_out - (rk.x0 + 250)
    else:                                     # V2 (užší vnitřek): výfuk zůstává vedle sání – otevřený bod
        duct("VZT_VYFUK_EHA", [(rk.x1 - 250, rk.y1, ze), (rk.x1 - 250, yout, ze)], 160, ins=25)
        R["info"]["vzt_oda_eha"] = rk.x1 - rk.x0 - 500
        print("!!! VZT: výfuk jen", rk.x1 - rk.x0 - 500 - 260, "mm od sání (V2), min. 1 m")

    R["rek_hangers"] = []
    for (xx, yy) in ((rk.x0 + 60, rk.y0 + 60), (rk.x1 - 60, rk.y0 + 60), (rk.x0 + 60, rk.y1 - 60),
                     (rk.x1 - 60, rk.y1 - 60)):
        R["rek_hangers"].append((xx, yy))
        R["pen_extra"].append(cyl2((xx, yy, rk.z1), (xx, yy, G.ZC + 2), 7))
    # ------------------------------------------------------------ chlazení / vytápění: split TČ
    ac = G.ac_in
    zac = G.ZCEIL - 260
    yac_out = 2 * W + G.FAC + 60
    add(spec("TC_CHLADIVO", [(ac.x1 - 60, ac.y, zac), (ac.x1 - 60, yac_out, zac), (ac.x1 - 60, yac_out, G.Z_GROUND + 650),
                             (ac.x1 - 60, yac_out + 300, G.Z_GROUND + 650)], 32, 0, SUB_T, "insul_pipe",
             "Cu 1/4\" + 3/8\" v izolaci", "svazek chladivo + kondenzát + kabel", gap=12, r=60))

    # ------------------------------------------------------------ elektro: přívod a okruhy
    xb_c = G.X_TECH + G.PT / 2
    yb_c = (G.board.y0 + G.board.y1) / 2
    add(spec("KABEL_PRIVOD_CYKY4x16", [(xb_c, 2 * W + 4500, -800), (xb_c, yb_c, -800), (xb_c, yb_c, G.board.z0 + 10)],
             22, 0, SUB_E, "cable", "Cu", "CYKY-J 4x16", gap=3, kind="cable", r=100, typ="electrical"))
    R["cables"] = _circuits(G, R)
    for c in R["cables"]:
        add(c)
    return R


def _ceiling_gap_x(G, x, y):
    """B1: kabel vedený ve stropě podél y nesmí jít v ose latě roštu (latě á 400 podél y, viz build_ceilings).
    Vrátí x středu nejbližší mezery mezi latěmi v místnosti, kde (x, y) leží; mimo rošt vrátí x."""
    if not G.ext:
        return x
    from lib_interier import _rooms_ceiling
    for nm, x0, x1, y0, y1, zc, low in _rooms_ceiling(G):
        if low or not (x0 <= x <= x1 and y0 - 100 <= y <= y1 + 100):
            continue
        laths = []
        xl = x0 + 30
        while xl < x1 - 30:
            laths.append(xl)
            xl += 400
        if all(abs(x - xl) > 25 + 12 for xl in laths):
            return x
        gaps = [(a + b) / 2 for a, b in zip(laths, laths[1:])]
        return min(gaps, key=lambda g: abs(g - x)) if gaps else x
    return x


def _circuits(G, R):
    """Okruhy z rozvaděče: páteř v příčce -> nad podhledem zádveří -> kastlík v obytné kuchyni (pod průvlakem),
    odtud do dutin stropů (rošt) a dutin stěn k vývodům. Vrací kabely; vývody (svítidla, zásuvky, vypínače) do
    R['outlets'] = (název, druh, bod na líci, normála do místnosti)."""
    W = G.W
    ZF = G.ZF
    yi1, yi2 = G.YI["K1"], G.YI["K2"]
    xi0, xi1 = G.XI
    T = G.PT
    XR, XL, XT = G.X_ROOMS, G.X_LIVING, G.X_TECH
    b = G.board
    bx = XT + T / 2
    by = b.y1 - 40
    zcav = (G.ZC - 15.0) if G.ext else (G.ZCEIL + 40.0)
    zt = G.ZCEIL_LOW + 140                    # páteř nad sníženým podhledem a v kastlíku
    ytr = G.y_sup + 80.0                      # osa páteře v kastlíku
    off = 19.0 if G.ext else 12.5 + 25.0      # osa dutiny stěny od líce místnosti
    out, outlets = [], []
    n = [0]

    def cable(nm, pts, std="CYKY-J 3x1,5"):
        n[0] += 1
        out.append(spec(f"KABEL_{n[0]:02d}_{nm}", _dedup(pts), 10, 0, SUB_E, "cable", "Cu", std, gap=2, kind="cable",
                        r=30, typ="electrical"))

    up = [(bx, by, b.z1 - 5), (bx, by, zt)]
    to_soffit = up + [(XL + T + 100, by, zt), (XL + T + 100, ytr, zt), (XL - 100, ytr, zt)]

    def via_k1(x):           # z kastlíku do dutiny stropu na straně K1 (sever): stoupá uvnitř kastlíku u bočnice
        return to_soffit + [(x, ytr, zt), (x, G.soffit[3] - 20, zt), (x, G.soffit[3] - 20, zcav)]

    def via_k2(x):           # na straně K2 (jih): stoupá uvnitř kastlíku u jižní bočnice, do stropu nad bočnicí
        return to_soffit + [(x, ytr, zt), (x, G.soffit[2] + 20, zt), (x, G.soffit[2] + 20, zcav)]

    xb_ = XR + T + 400                        # přechod pod průvlakem do pokoje B (mimo plochý kanál)
    xl_ = XL - 400                            # přechod pro ložnici
    # ---- svítidla
    L_ = {}
    L_["SVETLO_POKOJ_A"] = (via_k1(XR + T + 150), ((xi0 + XR) / 2, (yi1[0] + yi1[1]) / 2))
    L_["SVETLO_POKOJ_B"] = (via_k2(xb_), ((xi0 + XR) / 2, (yi2[0] + yi2[1]) / 2))
    L_["SVETLO_LOZNICE"] = (via_k2(xl_), ((XL + T + xi1) / 2, (yi2[0] + yi2[1]) / 2))
    L_["SVETLO_JIDELNA"] = (via_k1(XL - 1350), (XL - 1350, G.soffit[3] + 150))   # nad severní hranou stolu
    L_["SVETLO_KUCHYNE"] = (via_k1(G.kitchen.x0 + 900), (G.kitchen.x0 + 900, yi1[1] - 900))
    L_["SVETLO_OBYVAK"] = (via_k2(XR + T + 1500), (XR + T + 1500, yi2[0] + 900))
    for nm, (pre, (x, y)) in L_.items():
        last = pre[-1]
        xg = _ceiling_gap_x(G, x, y)
        pts = pre + [(xg, last[1], zcav), (xg, y, zcav), (x, y, zcav), (x, y, G.ZCEIL - 3)]
        cable(nm, pts)
        outlets.append((nm, "light", (x, y, G.ZCEIL), (0, 0, -1)))
    for nm, (x, y) in {"SVETLO_ZADVERI": ((XL + T + XT) / 2 - 100, yi1[0] + 1350),
                       "SVETLO_KOUPELNA": ((XT + T + xi1) / 2 - 150, yi1[0] + 1200)}.items():
        cable(nm, up + [(x, by, zt), (x, y, zt), (x, y, G.ZCEIL_LOW - 3)])
        outlets.append((nm, "light", (x, y, G.ZCEIL_LOW), (0, 0, -1)))

    # ---- zásuvky ve stěnách (dutina roštu / předstěny) a vypínače v příčkách
    def wall_outlet(nm, kind, pre, x, y_face, s, z, std="CYKY-J 3x2,5"):
        """Vývod na podélné stěně: líc místnosti y_face, s = +1 když místnost je na +y od líce."""
        yc = y_face - s * off
        last = pre[-1]
        # okno nad vývodem: svod v dutině vedle okna, do krabice z boku (ne přes parapet)
        xd, side_in = x, None
        face = "N" if abs(y_face - yi1[1]) < 1 else ("S" if abs(y_face - yi2[0]) < 1 else None)
        for op in G.openings:
            if face and op[1] == face and op[2] - 150 < x < op[3] + 150 and op[5] > z + 34 and op[4] < zcav:
                xd = op[2] - 150 if (x - op[2]) < (op[3] - x) else op[3] + 150
                side_in = -1 if xd < x else 1
        xg = _ceiling_gap_x(G, xd, y_face + s * 60)
        yj = y_face + s * 60
        if side_in is None:
            pts = pre + [(xg, last[1], zcav), (xg, yj, zcav), (x, yj, zcav), (x, yc, zcav),
                         (x, yc, z + 34)]   # shora do krabice (horní povrch Ø68)
        else:
            pts = pre + [(xg, last[1], zcav), (xg, yj, zcav), (xd, yj, zcav), (xd, yc, zcav), (xd, yc, z),
                         (x + side_in * 34, yc, z)]
        cable(nm, pts, std)
        outlets.append((nm, kind, (x, y_face, z), (0, s, 0)))

    def part_outlet(nm, kind, pre, xp, y, s, z):
        """Vývod na příčce s osou xp (střed dutiny), líc na straně s (-1 = -x)."""
        last = pre[-1]
        pts = pre + [(xp, last[1], zcav), (xp, y, zcav), (xp, y, z + 34)]
        cable(nm, pts, "CYKY-J 3x1,5")
        outlets.append((nm, kind, (xp + s * T / 2, y, z), (s, 0, 0)))

    zs = ZF + 300
    pa, pb = via_k1(XR + T + 150), via_k2(xb_)
    wall_outlet("ZAS_POKOJ_A_STUL", "socket", pa, xi0 + 2950, yi1[1], -1, zs)
    wall_outlet("ZAS_POKOJ_A_POSTEL", "socket", pa, xi0 + 600, yi1[0], +1, zs)
    wall_outlet("ZAS_POKOJ_B_STUL", "socket", pb, xi0 + 2950, yi2[0], +1, zs)
    wall_outlet("ZAS_POKOJ_B_POSTEL", "socket", pb, xi0 + 600, yi2[1], -1, zs)
    pl = via_k2(xl_)
    wall_outlet("ZAS_LOZNICE_POSTEL", "socket", pl, xi1 - 700, yi2[1], -1, zs)
    wall_outlet("ZAS_LOZNICE_JIH", "socket", pl, XL + T + 700, yi2[0], +1, zs)
    po = via_k2(XR + T + 1500)
    wall_outlet("ZAS_OBYVAK_ZAPAD", "socket", po, XR + T + 250, yi2[0], +1, zs)
    hs = [op for op in G.openings if op[0] == "HS_PORTAL"][0]
    wall_outlet("ZAS_OBYVAK_VYCHOD", "socket", po, hs[3] + 180, yi2[0], +1, zs)
    pk = via_k1(G.kitchen.x0 + 900)
    zk = G.kitchen.z_top + 85
    wall_outlet("ZAS_KUCHYNE_1", "socket_k", pk, G.kitchen.x0 + 800, yi1[1], -1, zk)
    wall_outlet("ZAS_KUCHYNE_2", "socket_k", pk, G.kitchen.x0 + 2200, yi1[1], -1, zk)
    wall_outlet("ZAS_KUCHYNE_SPOTREBICE", "socket_low", pk, G.kitchen.x0 + 300, yi1[1], -1, ZF + 400,   # za troubou pod deskou
                "CYKY-J 5x2,5 (deska 400 V)")
    # koupelna: zásuvka u zrcadla (IP44)
    pbath = up + [(XT + T + 100, by, zt), (XT + T + 100, yi1[0] + 300, zt)]
    xz = min(G.basin.x + 330, G.shower.x0 - 80)
    cable("ZAS_KOUPELNA", pbath + [(xz, yi1[0] + 300, zt), (xz, yi1[0] - off, zt), (xz, yi1[0] - off, ZF + 1200 + 34)])
    outlets.append(("ZAS_KOUPELNA", "socket_t", (xz, yi1[0], ZF + 1200), (0, 1, 0)))
    # vypínače u dveří (v příčkách)
    zsw = ZF + 1100
    dA, dB, dL, dK = (G.doors_int[k] for k in ("POKOJ_A", "POKOJ_B", "LOZNICE", "KOUPELNA"))
    part_outlet("SPINAC_POKOJ_A", "switch", pa, XR + T / 2, dA[1] - 150, -1, zsw)
    part_outlet("SPINAC_POKOJ_B", "switch", pb, XR + T / 2, dB[2] + 150, -1, zsw)
    part_outlet("SPINAC_LOZNICE", "switch", pl, XL + T / 2, dL[1] - 105, +1, zsw)
    part_outlet("SPINAC_KOUPELNA", "switch", up + [(bx, dK[1] - 110, zt)], XT + T / 2, dK[1] - 110, -1, zsw)   # mimo vodu a zárubeň
    part_outlet("SPINAC_OBYVAK", "switch", to_soffit, XL + T / 2, G.doors_int["ZADVERI"][1] - 150, -1, zsw)
    # ---- napájení spotřebičů a technických zařízení (dřív chybělo)
    pre_h = lambda x: up + [(x, by, zt)]          # z rozvaděče do podhledu zádveří
    wsh = G.washer
    wall_outlet("ZAS_PRACKA_SUSICKA", "socket", pre_h((wsh.x0 + wsh.x1) / 2), (wsh.x0 + wsh.x1) / 2, yi1[1], -1,
                ZF + 2000)
    wall_outlet("ZAS_BOJLER", "socket", pre_h(G.boiler.x), G.boiler.x, yi1[0], +1, ZF + 1900)
    wall_outlet("ZAS_LEDNICE", "socket", pk, G.kitchen.x1 - 300, yi1[1], -1, ZF + 2250)
    wall_outlet("ZAS_DIGESTOR", "socket", pk, G.kitchen.x0 + 300, yi1[1], -1, ZF + 2250)
    rk = G.rek
    cable("REKUPERACE", up + [(rk.x1 + 40, by, zt), (rk.x1 + 40, rk.y0 + 40, zt), (rk.x1, rk.y0 + 40, zt)],
          "CYKY-J 3x1,5 + ovládací kabel")
    # elektrický žebřík: přípojná krabice IP44 nad žebříkem v příčce koupelny (mimo vodu v příčce)
    yz = min(yi1[0] + 480 + 65, G.meter.y0 + 40 - 45)    # mimo stoupačky vody v příčce (V2 má rozdělovač jinde)
    zz_ = ZF + 1560
    cable("ZEBRIK_KOUPELNA", up + [(XT + T + 100, by, zt), (XT + T + 100, yz, zt), (XT + T - 20, yz, zt),
                                   (XT + T - 20, yz, zz_ + 34)], "CYKY-J 3x1,5")   # svod u desky, do krabice shora
    outlets.append(("ZAS_ZEBRIK", "socket_t", (XT + T, yz, zz_), (1, 0, 0)))
    # venkovní svítidlo u vstupu: ze stropu zádveří do dutiny severní stěny a skrz stěnu ke svítidlu
    ent = [op for op in G.openings if op[0] == "DVERE_VSTUP"][0]
    xo = ent[3] + 170
    yfl = 2 * W + G.FAC - (0.0 if G.ext else 5.0)
    cable("SVETLO_VENKU_VSTUP", up + [(xo, by, zt), (xo, by, zcav), (xo, yi1[1] + off, zcav), (xo, yi1[1] + off, ZF + 2000),
                                      (xo, yfl, ZF + 2000)], "CYKY-J 3x1,5")
    R["outlets"] = outlets
    return out


def _dedup(pts):
    o = []
    for p in pts:
        if not o or math.dist(o[-1], p) > 0.5:
            o.append(p)
    # sloučit kolineární body
    r = [o[0]]
    for i in range(1, len(o) - 1):
        a, b, c = r[-1], o[i], o[i + 1]
        u = tuple(y - x for x, y in zip(a, b))
        v = tuple(y - x for x, y in zip(b, c))
        cr = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        if math.sqrt(sum(x * x for x in cr)) < 1e-6 and sum(x * y for x, y in zip(u, v)) > 0:
            continue
        r.append(b)
    r.append(o[-1])
    return r


# ====================================================================== prostupy

def penetrations(G, R):
    """Nástroje prostupů. Souběžné úseky na stejné přímce (svazky kabelů, souběh trubek) se sloučí do jednoho
    válce – shodné válcové plochy by booleany extrémně zpomalily."""
    out = []
    lines = {}
    bends = {}
    for s in R["pipes"]:
        if not s["pen"]:
            continue
        d = s["od"] + 2 * s["insul"] + 2 * s["gap"]
        for a, b in zip(s["pts"], s["pts"][1:]):
            L = math.dist(a, b)
            if L < 1:
                continue
            u = tuple((b[i] - a[i]) / L for i in range(3))
            if max(u, key=abs) < 0:
                u = tuple(-c for c in u)
            # nejbližší bod přímky k počátku = klíč přímky
            t0 = sum(a[i] * u[i] for i in range(3))
            foot = tuple(round(a[i] - t0 * u[i], 0) for i in range(3))
            key = (tuple(round(c, 3) for c in u), foot)
            ta = sum(a[i] * u[i] for i in range(3))
            tb = sum(b[i] * u[i] for i in range(3))
            lines.setdefault(key, []).append((min(ta, tb), max(ta, tb), d / 2, a, u, t0))
        # kolena: nástroj = obálka kolena (stejný poloměr ohybu jako route), ne koule – koule vykousla díry
        # i do desek, kterými trasa neprochází (prázdné otvory)
        if s["elbows"]:
            rb = s["r"] or max(s["od"] * 0.75, 8.0)
            if s["insul"] > 0:
                rb = max(rb, s["od"] / 2 + s["insul"] + 1.0)
            pts = s["pts"]
            for i in range(1, len(pts) - 1):
                k = tuple(round(c, 0) for c in pts[i - 1] + pts[i] + pts[i + 1])
                if k not in bends or bends[k][0] < d:
                    bends[k] = (d, pts[i - 1], pts[i], pts[i + 1], rb)
    for key, segs in lines.items():
        segs.sort()
        cur = None
        for t0_, t1_, r, a, u, base in segs:
            if cur and t0_ <= cur[1] + 1:
                cur = [cur[0], max(cur[1], t1_), max(cur[2], r), cur[3], cur[4], cur[5]]
            else:
                if cur:
                    out.append(_line_cyl(cur))
                cur = [t0_, t1_, r, a, u, base]
        if cur:
            out.append(_line_cyl(cur))
    for d, a, c, b, rb in bends.values():
        # koule posunutá dovnitř kolena (k oblouku): vně rohu nesahá dál než válce úseků, takže nevykousne
        # prázdnou díru do desky vedle trasy; přesná obálka kolena (sweep) dělala booleany 10x pomalejší
        u = [c[i] - a[i] for i in range(3)]
        v = [b[i] - c[i] for i in range(3)]
        nu = math.sqrt(sum(x * x for x in u)) or 1
        nv = math.sqrt(sum(x * x for x in v)) or 1
        bis = [v[i] / nv - u[i] / nu for i in range(3)]
        nb = math.sqrt(sum(x * x for x in bis))
        if nb < 1e-6:
            continue
        # plochý válec v rovině ohybu: mimo rovinu nesahá dál než válce úseků (d/2)
        nrm = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        nn = math.sqrt(sum(x * x for x in nrm))
        if nn < 1e-9:
            continue
        nrm = [x / nn for x in nrm]
        off = 0.3 * rb
        cc = [c[i] + bis[i] / nb * off for i in range(3)]
        base = V(*[cc[i] - nrm[i] * d / 2 for i in range(3)])
        out.append(cq.Solid.makeCylinder(d / 2 + 0.12 * rb, d, base, V(*nrm)))
    # ploché kanály, krabice zásuvek a vypínačů
    out += R.get("pen_extra", [])
    for nm, kind, (x, y, z), nv in R.get("outlets", []):
        if kind == "light":
            continue
        fin = {"socket_k": 10.0, "socket_t": 8.0}.get(kind, 0.0)
        p = (x + nv[0] * (fin + 12), y + nv[1] * (fin + 12), z)
        out.append(cyl2((p[0] - nv[0] * 58, p[1] - nv[1] * 58, z), p, 35.5))
        out.append(box(x - 41 if nv[0] == 0 else min(x, p[0]), x + 41 if nv[0] == 0 else max(x, p[0]),
                       y - 41 if nv[1] == 0 else min(y, p[1]), y + 41 if nv[1] == 0 else max(y, p[1]), z - 41, z + 41))
    return out


# ====================================================================== stavba

def _line_cyl(c):
    t0, t1, r, a, u, base = c
    ta = sum(a[i] * u[i] for i in range(3))
    p0 = tuple(a[i] + (t0 - ta) * u[i] for i in range(3))
    p1 = tuple(a[i] + (t1 - ta) * u[i] for i in range(3))
    return cyl2(p0, p1, r)


def build(h, G, R):
    fit = []
    I = R["info"]
    fit.append(cyl2((I["sx"], I["yc"], I["zN"] - 120), (I["sx"], I["yc"], I["zN"] + 120), 160))
    for nm, m0, m1, at, odm, bd, odb, *_ in R["tees"]:
        d = [m1[i] - m0[i] for i in range(3)]
        n_ = math.sqrt(sum(c * c for c in d))
        d = [c / n_ for c in d]
        fit.append(cyl2(tuple(at[i] - d[i] * 70 for i in range(3)), tuple(at[i] + d[i] * 70 for i in range(3)), 110))
        fit.append(cyl2(tuple(at), tuple(at[i] + bd[i] * 135 for i in range(3)), odb / 2 + 25))
    for s in [p for p in R["pipes"] if not _is_circuit(p)] + _cable_runs(R):
        route(h, s["name"], s["pts"], s["od"], s["t"], s["sub"], s["col"], s["mat"], s["std"], r_bend=s["r"],
              typ=s["typ"], elbows=s["elbows"], insul=s["insul"],
              insul_col="duct_insul" if s["kind"] == "duct" else "insul_pipe", insul_zmax=s["insul_zmax"],
              insul_cut=fit if s["sub"] == SUB_K else None)
    _drain_fittings(h, G, R)
    _drain_hangers(h, G, R)
    _water_equipment(h, G, R)
    _vzt_equipment(h, G, R)
    _heating(h, G, R)
    _electro(h, G, R)


def check_routes(G, R, stub=150.0, step=40.0):
    """Kontrola tras rozvodů (bez geometrie, jen z bodů tras): úsek, který vede volně vzduchem místnosti, nebo
    otvorem okna/dveří, je nedodělek (kabel z krabice do vzduchu, zkratka přes místnost). Krajní úseky `stub`
    u zařízení se nepočítají. Vrací seznam (trasa, druh, bod)."""
    W, L = G.W, G.L
    low = {"ZADVERI_TECHNIKA", "KOUPELNA_WC"}
    rooms = []
    for nm, (x0, x1, y0, y1) in G.rooms.items():
        zc = G.ZCEIL_LOW if nm in low else G.ZCEIL
        rooms.append((nm, x0 + 8, x1 - 8, y0 + 8, y1 - 8, G.ZF + 8, zc - 8))
    xi0, xi1 = G.XI
    ops = []
    for op in G.openings:
        nm, f, u0, u1, z0, z1, kind = op
        if f == "N":
            ops.append((nm, u0, u1, G.YI["K1"][1] - 40, 2 * W + G.FAC + 40, z0, z1))
        elif f == "S":
            ops.append((nm, u0, u1, -G.FAC - 40, G.YI["K2"][0] + 40, z0, z1))
        elif f == "W":
            ops.append((nm, -G.FAC - 40, xi0 + 40, u0, u1, z0, z1))
        else:
            ops.append((nm, xi1 - 40, L + G.FAC + 40, u0, u1, z0, z1))
    # schované prostory (ne vzduch místnosti): kastlík, šachta, předstěna WC, skříňky pod dřezem a umyvadlem,
    # technický kout (rozdělovače, vodoměr) a připojení bojleru
    sx, sy = G.stack.x, G.stack.y
    ww, kt, bs, b, m = G.wc_wall, G.kitchen, G.basin, G.boiler, G.meter
    so = G.soffit
    hidden = [(so[0], so[1], so[2], so[3], so[4] - 20, G.ZCEIL + 20),
              (sx - 90, G.X_TECH, sy - 90, G.YI["K1"][1], G.ZF, G.ZCEIL_LOW + 20),
              (ww.x0 - 10, ww.x1, ww.y0, ww.y1, G.ZF, G.ZF + 1240),
              (kt.x0, kt.x1, kt.y0 - 20, kt.y1, G.ZF, kt.z_top),
              (bs.x - 260, bs.x + 260, bs.y, bs.y + 440, G.ZF, G.ZF + 820),
              (G.X_TECH - 80, G.X_TECH, m.y0 - 60, m.y1 + 60, G.ZF, G.ZF + 1000),
              (b.x - b.r - 80, G.X_TECH, b.y - b.r, max(m.y0 + 80, b.y + b.r + 100), G.ZF, G.ZF + 1500)]
    out = []
    import math as _m
    for sp in R["pipes"]:
        pts = sp["pts"]
        if len(pts) < 2:
            continue
        cum = [0.0]
        for a, b in zip(pts, pts[1:]):
            cum.append(cum[-1] + _m.dist(a, b))
        total = cum[-1]
        hit = None
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            L_ = _m.dist(a, b)
            n = max(1, int(L_ // step))
            for k in range(n + 1):
                t = k / n
                d = cum[i] + t * L_
                if d < stub or d > total - stub:
                    continue
                p = [a[j] + t * (b[j] - a[j]) for j in range(3)]
                if any(h0 <= p[0] <= h1 and h2 <= p[1] <= h3 and h4 <= p[2] <= h5 for h0, h1, h2, h3, h4, h5 in hidden):
                    continue
                for nm, x0, x1, y0, y1, z0, z1 in rooms:
                    if x0 < p[0] < x1 and y0 < p[1] < y1 and z0 < p[2] < z1:
                        hit = ("ve vzduchu místnosti " + nm, p)
                        break
                if not hit:
                    for nm, x0, x1, y0, y1, z0, z1 in ops:
                        if x0 < p[0] < x1 and y0 < p[1] < y1 and z0 < p[2] < z1:
                            hit = ("v otvoru " + nm, p)
                            break
                if hit:
                    break
            if hit:
                break
        if hit:
            out.append((sp["name"], hit[0], tuple(round(c) for c in hit[1])))
    return out


def _is_circuit(s):
    return s["kind"] == "cable" and s["name"][6:8].isdigit()


def _cable_runs(R):
    """Okruhy mají společné úseky (páteř z rozvaděče, kastlík). Společný úsek se postaví jednou jako svazek
    KABEL_SVAZEK_nn (ve standardu čísla kabelů), každý kabel jen svůj vlastní konec. Prostupy se počítají dál
    z tras jednotlivých kabelů (penetrations)."""
    cab = [s for s in R["pipes"] if _is_circuit(s)]

    def key(p):
        return tuple(round(c, 1) for c in p)
    users = {}
    for s in cab:
        for a, b in zip(s["pts"], s["pts"][1:]):
            users.setdefault(frozenset((key(a), key(b))), set()).add(s["name"])
    own, bundles = [], {}
    for s in cab:
        pts = s["pts"]
        runs = []
        for i in range(len(pts) - 1):
            u = frozenset(users[frozenset((key(pts[i]), key(pts[i + 1])))])
            if runs and runs[-1][0] == u:
                runs[-1][1].append(pts[i + 1])
            else:
                runs.append([u, [pts[i], pts[i + 1]]])
        k = 0
        for u, rp in runs:
            if len(u) == 1:
                k += 1
                d = dict(s, pts=rp, name=s["name"] if k == 1 else f"{s['name']}_{k}")
                own.append(d)
            else:
                bundles.setdefault(tuple(key(p) for p in rp), (rp, u, s))
    out = []
    for j, (rp, u, s) in enumerate(bundles.values()):
        nums = ", ".join(sorted(n[6:8] for n in u))
        out.append(dict(s, pts=rp, name=f"KABEL_SVAZEK_{j + 1:02d}", std=f"svazek {len(u)} kabelů (č. {nums})"))
    R["info"]["cable_bundles"] = len(out)
    return out + own


def _drain_hangers(h, G, R):
    """Odpady pod domem visí na závitových tyčích M8 s objímkou á ~1 m, tyč přišroubovaná zespodu do CETRIS."""
    z_top = G.Z_FLOOR_BOT
    n = 0
    for s in R["pipes"]:
        if s["sub"] != SUB_K or s["insul"] <= 0:
            continue
        pts = s["pts"]
        rr = s["od"] / 2 + s["insul"]
        for a, b in zip(pts, pts[1:]):
            L = math.dist(a, b)
            if L < 400 or max(a[2], b[2]) > z_top - rr - 10:
                continue
            if abs(b[2] - a[2]) > 0.2 * L:          # svislé a strmé úseky ne
                continue
            k = max(1, int(L // 1000))
            for i in range(k):
                t = (i + 0.5) / k
                p = [a[j] + t * (b[j] - a[j]) for j in range(3)]
                sl = abs(b[2] - a[2]) / L
                z0 = p[2] + rr * math.sqrt(1 + sl * sl) + 4 * sl   # dosedne na horní povrch izolace (i ve spádu)
                n += 1
                h.add(f"KAN_ZAVES_{n:02d}", cyl(4, z_top - z0, (p[0], p[1], z0)), SUB_K, "galv", "purchased",
                      "závitová tyč M8 + objímka s pryží (objímka v izolaci)", "ocel Zn")


def _drain_fittings(h, G, R):
    I = R["info"]
    sx, yc, zN = I["sx"], I["yc"], I["zN"]
    # uzel: kříž DN110 se 3 hrdly a výstupem dolů
    body = tube2((sx, yc, zN - 55 - 3.5 - 2 - 1), (sx, yc, zN + 55 + 8), 110 + 7, 3.5)
    for d in ((-1, 0, 0), (1, 0, 0), (0, 1, 0)):
        p1 = (sx + d[0] * (55 + 3.5 + 2 + 40), yc + d[1] * (55 + 3.5 + 2 + 40), zN)
        p0 = (sx + d[0] * 30, yc + d[1] * 30, zN)
        body = body.fuse(tube2(p0, p1, (110 if d != (-1, 0, 0) else 50) + 7, 3.5))
    # spodní redukce na KG DN125: límec Ø125, na který dosedá hrdlo svodného potrubí
    zb_ = zN - 55 - 3.5 - 2 - 1
    body = body.fuse(tube2((sx, yc, zb_), (sx, yc, zb_ + 5), 125, 10))
    body = body.cut(cyl2((sx, yc, zN - 200), (sx, yc, zN + 70), 55))
    for d, od in (((-1, 0, 0), 50), ((1, 0, 0), 110), ((0, 1, 0), 110)):
        body = body.cut(cyl2((sx, yc, zN), (sx + d[0] * 200, yc + d[1] * 200, zN), od / 2))
    h.add("KAN_UZEL_DVOJODBOCKA", body.clean(), SUB_K, "ht", "purchased", "HT dvojodbočka DN110/110/50 + redukce KG",
          "PP-HT")
    for nm, m0, m1, at, odm, bd, odb, *lb in R["tees"]:
        s = tee_solid(m0, m1, at, odm, bd, odb, length_branch=lb[0] if lb else None)
        h.add(nm, s, SUB_K, "ht", "purchased", f"HT odbočka DN{odm}/{odb}", "PP-HT")
    # sifony a výpustě
    xs, ys = G.shower_drain
    h.add("KAN_SIFON_SPRCHA", tube2((xs, ys, G.Z_OSB0 + 10), (xs, ys, G.ZF + 40), 90, 3).fuse(
        tube2((xs, ys, G.Z_OSB0 + 10), (xs, ys, G.Z_OSB0 + 30), 90, 20)).clean(), SUB_K, "ht", "purchased",
          "podlahový sifon sprchové vaničky DN50", "PP")
    sx_, sy_ = I["sx"], I["sy"]
    zw_, yw_ = I["z_wash"], I["y_wash"]
    # pračka: odpadní hadice z boku pračky (smyčka) do boku sifonu, přívodní hadice z ventilu na čele šachty
    wsh_ = G.washer
    yh2 = yw_ - 22
    route(h, "KAN_PRACKA_HADICE", [(wsh_.x1, yh2, G.ZF + 200), (wsh_.x1 + 40, yh2, G.ZF + 200), (wsh_.x1 + 40, yh2, zw_),
                                   (sx_ - 40, yh2, zw_)], 22, 2.0, SUB_K, "white", "PVC", "odpadní hadice pračky 22",
          r_bend=25)
    xvw = sx_ + 30
    route(h, "VODA_PRACKA_HADICE", [(xvw, yw_ - 47, G.ZF + 900), (xvw, wsh_.y0 + 290, G.ZF + 900),
                                    (xvw, wsh_.y0 + 290, G.ZF + 750), (wsh_.x1, wsh_.y0 + 290, G.ZF + 750)],
          18, 2.0, SUB_V, "pex_cold", "PVC",
          "přívodní hadice pračky 3/4\"", r_bend=25)
    # kondenzát sušičky s TČ: hadice 12 z boku sušičky do druhého vstupu sifonu pračky HL 400
    wsh = G.washer
    yh = yw_ - 22
    route(h, "KAN_SUSICKA_HADICE", [(wsh.x1, yh, G.ZF + 1000), (sx_ - 20, yh, G.ZF + 1000), (sx_ - 20, yh, zw_ + 80)],
          12, 1.5, SUB_K, "white", "PVC", "hadice odvodu kondenzátu sušičky 12", r_bend=25)
    h.add("KAN_SIFON_PRACKA", box(sx_ - 40, sx_ + 40, yw_ - 45, yw_, zw_ - 80, zw_ + 80), SUB_K, "white",
          "purchased", "sifon pračky HL 400 se zpětnou klapkou", "PP")
    zt = I["z_vent_top"]
    h.add("KAN_ODVETRAVACI_HLAVICE", tube2((sx_, sy_, zt - 60), (sx_, sy_, zt + 220), 160, 25).fuse(
        cyl(95, 15, (sx_, sy_, zt + 220))).clean(), SUB_K, "black", "purchased", "odvětrávací hlavice DN110", "PP")
    zr = G.z_roof_top(sy_)
    h.add("KAN_PROSTUP_MANZETA", tube2((sx_, sy_, zr + 6), (sx_, sy_, zr + 120), 140, 15), SUB_K, "pvc_roof",
          "purchased", "prostupová manžeta mPVC", "mPVC")
    # čisticí tvarovka na stoupačce v šachtě (za revizními dvířky pod sifonem pračky)
    zc_ = G.ZF + 350
    h.add("KAN_CISTICI_TVAROVKA_STOUPACKA", tube2((sx_, sy_, zc_), (sx_, sy_, zc_ + 120), 124, 7).fuse(
        box(sx_ - 35, sx_ + 35, sy_ - 72, sy_ - 55, zc_ + 20, zc_ + 100)).clean(), SUB_K, "ht", "purchased",
          "čisticí tvarovka HT DN110 s víčkem", "PP-HT")
    # čisticí tvarovka na svodném KG u terénu
    h.add("KAN_CISTICI_KUS", tube2((sx_, yc, -700), (sx_, yc, -500), 145, 6), SUB_K, "kg", "purchased",
          "čisticí kus KG DN125 (revize)", "PVC-U")
    # topné kabely pod podlahou podél větví (samoregulační)
    for nm, sp in (("KUCHYNE", "KAN_VETEV_KUCHYNE"), ("KOUPELNA", "KAN_VETEV_KOUPELNA")):
        s = next(p for p in R["pipes"] if p["name"] == sp)
        pts = [(x, y, z - s["od"] / 2 - s["insul"] - 6) for x, y, z in s["pts"]]
        route(h, f"TOPNY_KABEL_{nm}", pts, 8, 0, SUB_K, "black", "samoregulační kabel 10 W/m", "Cu + PE",
              r_bend=40, typ="electrical")


def _water_equipment(h, G, R):
    xr, y0, y1, zm = R["info"]["meter"]
    zz = zm
    items = [("HLAVNI_UZAVER", 55, 95, "kulový kohout DN25"), ("FILTR", 100, 150, "filtr mechanický"),
             ("VODOMER", 155, 235, "vodoměr Qn 2,5"), ("ZPETNA_KLAPKA", 240, 258, "zpětná klapka")]
    for nm, a, b, std in items:
        if y0 + b > y1:
            b = y1 - y0 - 5
        h.add(f"VODA_{nm}", box(xr - 30, xr + 30, y0 + a, y0 + b, zz - 30, zz + 45).cut(cyl2((xr, y0 - 10, zz), (xr, y1 + 10, zz), 16)), SUB_V, "brass", "purchased",
              std, "mosaz")
    xh, hy0, hy1, zc, zh = R["info"]["headers"]
    for nm, z, col in (("ROZDELOVAC_STUDENA", zc, "pex_cold"), ("ROZDELOVAC_TEPLA", zh, "pex_hot")):
        h.add(f"VODA_{nm}", tube2((xh, hy0 - 10, z), (xh, hy1, z), 32, 4), SUB_V, "brass", "purchased",
              "rozdělovač 1\" s ventily", "mosaz")
        for j, yk in enumerate((hy0 - 4, hy1 - 15)):     # konzoly mimo vývody do příčky
            h.add(f"VODA_{nm}_KONZOLA_{j + 1}", box(xh + 16, G.X_TECH, yk - 6, yk + 6, z - 15, z + 15), SUB_V, "galv",
                  "purchased", "konzola rozdělovače", "ocel Zn")
    yrr = y1
    h.add("VODA_REDUKCNI_VENTIL", box(xh - 25, xh + 25, yrr - 25, yrr + 25, zc - 160, zc - 90).cut(
        cyl2((xh, yrr, zc - 200), (xh, yrr, zc), 16)), SUB_V, "brass", "purchased", "redukční ventil 3 bar", "mosaz")
    # rohové ventily / baterie na koncích přípojek
    for s in R["pipes"]:
        if s["sub"] == SUB_V and s["od"] == 16 and not any(k in s["name"] for k in ("SPRCHA", "BOJLER", "_WC_")):
            x, y, z = s["pts"][-1]
            a, b_ = s["pts"][-2], s["pts"][-1]
            d = [b_[i] - a[i] for i in range(3)]
            n = math.sqrt(sum(c * c for c in d)) or 1
            d = [c / n for c in d]
            p1 = (x + d[0] * 45, y + d[1] * 45, z + d[2] * 45)
            hd = (0, 0, 1) if abs(d[2]) < 0.5 else (1, 0, 0)
            pm = (x + d[0] * 30, y + d[1] * 30, z + d[2] * 30)
            hb = (pm[0] + hd[0] * 10, pm[1] + hd[1] * 10, pm[2] + hd[2] * 10)
            h.add(f"{s['name']}_VENTIL", tube2((x, y, z), p1, 22, 0).fuse(cyl2(hb, (hb[0] + hd[0] * 25, hb[1] + hd[1] * 25,
                                                                                hb[2] + hd[2] * 25), 9)).clean(),
                  SUB_V, "chrome", "purchased", "rohový ventil 1/2\"", "mosaz Cr")
    # sprchová baterie a tyč se sprchou na východní stěně
    xe = G.XI[1] - 8
    ysh = (G.shower.y0 + G.shower.y1) / 2
    zb = G.ZF + 1100
    h.add("SAN_BATERIE_SPRCHA", box(xe - 70, xe, ysh - 120, ysh + 120, zb - 40, zb + 40), "Sanita/Koupelna", "chrome",
          "purchased", "termostatická sprchová baterie", "mosaz Cr")
    h.add("SAN_SPRCHOVA_TYC", box(xe - 40, xe, ysh + 150, ysh + 175, zb + 200, zb + 1100), "Sanita/Koupelna", "chrome",
          "purchased", "sprchová tyč 900", "Cr")
    h.add("SAN_SPRCHOVA_HLAVICE", cyl(60, 25, (xe - 120, ysh + 162, zb + 1000), (1, 0, 0)).fuse(
        box(xe - 95, xe - 40, ysh + 152, ysh + 172, zb + 990, zb + 1010)).clean(), "Sanita/Koupelna", "chrome",
          "purchased", "ruční sprcha", "plast Cr")
    # pojistný ventil bojleru na studené vodě a nálevka HL21 s volným výtokem (vzduchová mezera 25 mm)
    xv, yv = R["info"]["safety"]
    zp = G.ZF + 250
    h.add("VODA_BOJLER_POJISTNY_VENTIL", box(xv - 20, xv + 20, yv - 20, yv + 20, zp - 25, zp + 25).cut(
        cyl2((xv - 30, yv, zp), (xv + 30, yv, zp), 8)).fuse(tube2((xv, yv, zp - 25), (xv, yv, G.ZF + 215), 20, 0)).clean(),   # volný výtok 25 mm nad nálevkou (EN 1717 AA)
          SUB_V, "brass", "purchased", "pojistný ventil 6 bar 1/2\"", "mosaz")
    h.add("KAN_NALEVKA_HL21", tube2((xv, yv, G.ZF + 120), (xv, yv, G.ZF + 190), 70, 4).fuse(
        tube2((xv, yv, G.ZF + 120), (xv, yv, G.ZF + 124), 70, 15),
        tube2((xv, yv, G.ZF + 100), (xv, yv, G.ZF + 121), 46, 3)).clean(), SUB_K, "ht", "purchased",
          "odpadní nálevka HL21 DN40", "PP")
    # ochranná trubka přípojky pod domem (izolovaná, s topným kabelem)
    h.add("VODA_CHRANICKA_POD_DOMEM", tube2((xr, y0, G.Z_GROUND - 300), (xr, y0, G.Z_FLOOR_BOT - 8), 110, 30),
          SUB_V, "insul_pipe", "purchased", "chránička PE 110 + izolace + topný kabel", "PE")


def _vzt_equipment(h, G, R):
    rk = G.rek
    v = R["vzt"]
    h.add("VZT_REKUPERACNI_JEDNOTKA", box(rk.x0, rk.x1, rk.y0, rk.y1, rk.z0, rk.z1), SUB_VZT, "white", "purchased",
          "podstropní rekuperační jednotka 200 m3/h, ef. 90 %", "EPP + plech")
    for j, (xx, yy) in enumerate(R["rek_hangers"]):
        h.add(f"VZT_REKUPERACE_ZAVES_{j + 1}", cyl(5, G.ZC - rk.z1, (xx, yy, rk.z1)), SUB_VZT, "galv", "purchased",
              "závitová tyč M10 + silentblok", "ocel Zn")
    xs0, xs1, yc0, zr0, zc1 = R["info"]["cond"]
    h.add("VZT_KONDENZAT_SIFON", box(xs0, xs1, yc0 - 20, yc0 + 20, zr0, zr0 + 80), SUB_VZT, "white",
          "purchased", "suchá zápachová uzávěrka kondenzátu (boční výstup)", "PP")
    h.add("VZT_KONDENZAT_HRDLO", tube2((rk.x1, yc0, zr0 + 60), (xs0, yc0, zr0 + 60), 20, 2), SUB_VZT, "white",
          "purchased", "hrdlo odvodu kondenzátu", "PP")
    zd = v["zd"]
    # talířové ventily (kuchyň, obývák) a mřížky na příčkách (pokoje, ložnice)
    W = G.W
    zb = G.soffit_zb
    xk = [s for s in R["pipes"] if s["name"] == "VZT_ODVOD_HLAVNI"][0]["pts"][-1]
    h.add("VZT_VENTIL_ODVOD_KUCHYNE", cyl(75, 25, (xk[0], xk[1], xk[2] - 25)), SUB_VZT, "white", "purchased",
          "talířový ventil odvodní DN125", "ocel lak")
    pb = [s for s in R["pipes"] if s["name"] == "VZT_ODVOD_KOUPELNA"][0]["pts"][-1]
    h.add("VZT_VENTIL_ODVOD_KOUPELNA", cyl(75, 25, (pb[0], pb[1], G.ZCEIL_LOW - 25)), SUB_VZT, "white", "purchased",
          "talířový ventil odvodní DN125", "ocel lak")
    # obývák: odbočka z přívodu dolů do kastlíku
    xa = v["xa_lv"]
    h.add("VZT_ODBOCKA_OBYVAK", tee_solid((xa - 100, v["y_sup"], zd), (xa + 100, v["y_sup"], zd), (xa, v["y_sup"], zd),
                                          125, (0, 0, -1), 100, wall=1.5), SUB_VZT, "duct", "purchased",
          "sedlová odbočka 125/100", "pozink")
    h.add("VZT_VENTIL_PRIVOD_OBYVAK", cyl(75, 25, (xa, v["y_sup"], zb - 25 - 12.5)), SUB_VZT, "white", "purchased",
          "talířový ventil přívodní DN100", "ocel lak")
    # pokoj A: koncová mřížka na příčce
    h.add("VZT_MRIZKA_POKOJ_A", box(G.X_ROOMS - 20, G.X_ROOMS, G.YI["K1"][0] + 6, v["y_sup"] + 110, zd - 75, zd + 75),
          SUB_VZT, "white", "purchased", "přívodní mřížka 300x150", "Al")
    # pokoj B a ložnice: ploché kanály 132x52 pod průvlakem + mřížky
    zf_ = v["zfl"]
    for nm, x_br, x_end, x_face in (("POKOJ_B", v["xb_br"], G.X_ROOMS, G.X_ROOMS),
                                    ("LOZNICE", v["xl_br"], G.X_LIVING + G.PT, G.X_LIVING + G.PT)):
        yb = v["y_br"]
        # přechod z kruhu do plochého (pod hlavním kanálem)
        h.add(f"VZT_PRECHOD_{nm}", box(x_br - 70, x_br + 70, v["y_sup"] - 30, v["y_sup"] + 30, zf_ + 26,
                                       zd - 62.5 - 1), SUB_VZT, "duct", "purchased", "přechod DN125 / plochý 132x52",
              "PE")
        h.add(f"VZT_PLOCHY_{nm}_1", box(x_br - 66, x_br + 66, yb, v["y_sup"] + 30, zf_ - 26, zf_ + 26), SUB_VZT, "duct",
              "purchased", "plochý kanál 132x52", "PE")
        h.add(f"VZT_PLOCHY_{nm}_2", box(min(x_br + 66, x_end), max(x_br - 66, x_end), yb - 66, yb + 66, zf_ - 26,
                                        zf_ + 26), SUB_VZT, "duct", "purchased", "plochý kanál 132x52", "PE")
        h.add(f"VZT_PLOCHY_{nm}_KOLENO", box(x_br - 66, x_br + 66, yb - 66, yb, zf_ - 26, zf_ + 26), SUB_VZT, "duct",
              "purchased", "koleno plochého kanálu", "PE")
        xg0, xg1 = (x_face - 20, x_face) if nm == "POKOJ_B" else (x_face, x_face + 20)
        h.add(f"VZT_MRIZKA_{nm}", box(xg0, xg1, yb - 120, min(yb + 65, G.YI["K2"][1] - 3), zf_ - 50, zf_ + 50), SUB_VZT, "white", "purchased",
              "přívodní mřížka 300x100", "Al")
    # zádveří: odvodní ventil v podhledu (odbočka z odvodu)
    xz_v, yz_v = R["vzt_valves"]["zadveri"]
    h.add("VZT_VENTIL_ODVOD_ZADVERI", cyl(60, 25, (xz_v, yz_v, G.ZCEIL_LOW - 25)), SUB_VZT, "white", "purchased",
          "talířový ventil DN100 (odvod zádveří)", "ocel lak")
    h.add("VZT_ODBOCKA_ZADVERI", tee_solid((xz_v, yz_v - 100, zd), (xz_v, yz_v + 100, zd), (xz_v, yz_v, zd), 125,
                                           (0, 0, -1), 100, wall=1.5), SUB_VZT, "duct", "purchased",
          "sedlová odbočka 125/100", "pozink")
    # venkovní žaluzie sání / výfuku
    yo = 2 * W + G.FAC + 20
    zc = (rk.z0 + rk.z1) / 2
    for nm, x in (("SANI", rk.x0 + 250), ("VYFUK", rk.x0 + 250 + R["info"]["vzt_oda_eha"])):
        h.add(f"VZT_FASADNI_{nm}", box(x - 130, x + 130, yo, yo + 60, zc - 130, zc + 130), SUB_VZT, "zinc", "purchased",
              "fasádní žaluzie 260x260 se sítí", "Al")


def _heating(h, G, R):
    ac = G.ac_in
    zt = G.ZCEIL - 40
    h.add("TC_VNITRNI_JEDNOTKA", box(ac.x0, ac.x1, ac.y - 210, ac.y, zt - 290, zt), SUB_T, "white", "purchased",
          "split TČ vnitřní nástěnná 3,5 kW", "plast")
    yo = 2 * G.W + G.FAC + 60
    x = ac.x1 - 60
    zg = G.Z_GROUND
    h.add("TC_VENKOVNI_JEDNOTKA", box(x - 400, x + 400, yo + 300, yo + 600, zg + 300, zg + 850), SUB_T, "white",
          "purchased", "split TČ venkovní 3,5 kW (R32)", "plech")
    h.add("TC_KONZOLA", box(x - 450, x + 450, yo + 280, yo + 620, zg, zg + 300).cut(
        box(x - 400, x + 400, yo + 270, yo + 630, zg + 60, zg + 300)), SUB_T, "galv", "purchased",
          "podlahový stojan s antivibračními podložkami", "ocel Zn")
    zac = G.ZCEIL - 260
    yf = 2 * G.W + G.FAC    # V2: lišta přišroubovaná na vnější vlny plechu
    if not G.ext:
        # V2: lišta je nad žlabem vlny -> 2 distanční konzoly na dno žlabu (žlaby á 278, střed 352 + k*278, líc 2W-41)
        import lib_kontejner as K_
        tc = 352.0 + K_.SIDE_PITCH * round((x - 352.0) / K_.SIDE_PITCH)
        yt = 2 * G.W - K_.SIDE_OUT - K_.SIDE_D
        for j, zz in enumerate((zg + 900, zac - 250)):
            h.add(f"TC_KRYT_KONZOLA_{j + 1}", box(max(tc - 30, x - 45), min(tc + 30, x + 45), yt, yf, zz, zz + 40),
                  SUB_T, "galv", "purchased", "distanční konzola lišty", "ocel Zn")
    h.add("TC_KRYT_VEDENI", box(x - 45, x + 45, yf, yo + 55, zg + 720, zac - 70).cut(
        box(x - 42, x + 42, yf + 3, yo + 52, zg + 700, zac)), SUB_T, "white",
          "purchased", "kryt vedení 90x60 (lišta)", "PVC")
    # otopný žebřík v koupelně (elektrický) na příčce
    xf = G.X_TECH + G.PT
    y0 = G.YI["K1"][0] + 480
    zf = G.ZF
    lad = [box(xf + 30, xf + 55, y0, y0 + 25, zf + 300, zf + 1500), box(xf + 30, xf + 55, y0 + 475, y0 + 500, zf + 300,
                                                                       zf + 1500)]
    for i in range(14):
        z = zf + 340 + i * 80
        lad.append(box(xf + 35, xf + 50, y0 + 25, y0 + 475, z, z + 22))
    h.add("ZEBRIK_KOUPELNA", fuse_all(lad), SUB_T, "white", "purchased", "elektrický otopný žebřík 500x1200, 400 W",
          "ocel lak")
    for j, z in enumerate((zf + 400, zf + 1400)):
        h.add(f"ZEBRIK_DRZAK_{j + 1}", box(xf, xf + 30, y0 + 5, y0 + 20, z, z + 30), SUB_T, "white", "purchased",
              "držák žebříku", "ocel")


def _electro(h, G, R):
    b = G.board
    h.add("ROZVADEC_RE", box(b.x - 115, b.x, b.y0, b.y1, b.z0, b.z1), SUB_E, "electro", "electrical",
          "rozvaděč nástěnný 3x18 modulů (jističe, chrániče 30 mA, SPD)", "plast")
    h.add("ROZVADEC_DVIRKA", box(b.x - 125, b.x - 115, b.y0 + 10, b.y1 - 10, b.z0 + 10, b.z1 - 10), SUB_E, "white",
          "electrical", "dvířka rozvaděče", "plast")
    for j, zp in enumerate((b.z0 + 60, b.z1 - 100)):
        h.add(f"ROZVADEC_ZAVES_{j + 1}", cyl(5, 40, (b.x - 120, b.y0 + 5, zp)).fuse(
            box(b.x - 125, b.x - 115, b.y0, b.y0 + 10, zp, zp + 40)).clean(), SUB_E, "white", "electrical",
              "závěs dvířek", "plast")
    h.motion["ROZVADEC_DVIRKA"] = {"motion": {"type": "hinge", "range": [0, 110], "pin": "ROZVADEC_ZAVES_1"}}
    # FVE střídač (hybridní) na příčce zádveří
    xs = G.X_LIVING + G.PT
    y0 = G.doors_int["ZADVERI"][2] + 80
    h.add("FVE_STRIDAC", box(xs, xs + 180, y0, y0 + 450, G.ZF + 1300, G.ZF + 1750), "TZB/FVE", "furn_dark",
          "electrical", "hybridní střídač 4 kW", "Al")
    for nm, kind, (x, y, z), nv in R.get("outlets", []):
        if kind == "light":
            h.add(nm, cyl(150, 50, (x, y, z - 50)), SUB_E, "white", "electrical", "LED svítidlo přisazené Ø300",
                  "Al + PMMA")
            continue
        fin = {"socket_k": 10.0, "socket_t": 8.0}.get(kind, 0.0)     # zástěna / obklad před lícem
        p = (x + nv[0] * fin, y + nv[1] * fin, z)
        h.add(f"{nm}_KRABICE", cyl2((p[0] - nv[0] * 45, p[1] - nv[1] * 45, z), p, 34), SUB_E, "white", "electrical",
              "přístrojová krabice KPR 68 (SDK)", "PVC")
        q = (p[0] + nv[0] * 10, p[1] + nv[1] * 10, z)
        a0 = [min(p[i], q[i]) for i in range(3)]
        a1 = [max(p[i], q[i]) for i in range(3)]
        for i in range(2):
            if nv[i] == 0:
                a0[i] -= 40
                a1[i] += 40
        h.add(nm, box(a0[0], a1[0], a0[1], a1[1], z - 40, z + 40), SUB_E, "white", "electrical",
              "vypínač řazení 1" if kind == "switch" else ("zásuvka 230 V IP44" if kind == "socket_t" else
                                                         "zásuvka 230 V 16 A"), "plast")
    # elektroměrový pilíř u hranice pozemku
    h.add("ELEKTROMEROVY_PILIR", box(G.X_TECH + G.PT / 2 - 300, G.X_TECH + G.PT / 2 + 300, 2 * G.W + 4500,
                                     2 * G.W + 4800, G.Z_GROUND - 600, G.Z_GROUND + 1400), SUB_E, "concrete",
          "electrical", "elektroměrový pilíř s HDS a RE", "beton / plast")
