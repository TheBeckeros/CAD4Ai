"""TZB: kanalizace (HT/KG se spádem), vodovod (PE-X, rozdělovače, vodoměrná sestava), vzduchotechnika (rekuperace,
rozvody, ventily, mřížky), vytápění a chlazení (split TČ, otopný žebřík), elektro (rozvaděč, kabely, zásuvky,
vypínače, svítidla) a FVE kabeláž.

routes(G) spočítá trasy jen z dispozice G (bez stavby). penetrations(G, R) z nich udělá nástroje prostupů, kterými
se ještě PŘED stavbou vyříznou konstrukce (podlaha, stěny, příčky, podhledy, střecha, nábytek). build(h, G, R)
pak trasy postaví jako trubky + kolena + tvarovky a přidá zařízení.
"""
import math

import cadquery as cq

from lib_common import box, cyl, cyl2, tube2, route, tee_solid, fuse_all, cut_many, V
import lib_elektro
import lib_klima
import lib_prostupy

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
    yb = G.basin.y + 8 + 225       # výpust umyvadla
    yb_z = G.basin.y + 116.5       # svislý odpad u zdi za zkrácenou zásuvkou (dřív vedl skrz zásuvku)
    R["info"]["basin"] = (G.basin.x, yb, xb, yb_z)
    R["pen_extra"].append(cyl2((G.basin.x, yb, ZF + 742), (G.basin.x, yb, ZF + 802), 26))   # výpust skrz skříňku
    for nm, x0_, y0_, ztop_, od, std in (("SPRCHA", xs, ys, ZF, 50, "HT DN50"),
                                         ("UMYVADLO", xb, yb_z, ZF + 560, 40, "HT DN40")):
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
    szk -= 120.0                  # výstup lahvového sifonu pod dřezem
    R["info"]["sink"] = (sxk, syk, szk)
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
    # myčka: odpadní hadice na boční nátrubek sifonu dřezu (před vodním uzávěrem, oblouk nad dnem myčky)
    zmy = szk + 85
    xdw = G.kitchen.x0 + 1800 + 2          # levý bok myčky
    add(spec("KAN_MYCKA", [(sxk + 35, syk, zmy), (xdw - 150, syk, zmy), (xdw - 150, yk - 20, zmy), (xdw, yk - 20, zmy)], 22,
             2.0, SUB_K, "ht", "PP", "odpadní hadice myčky 22", r=30))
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

    def line(nm, pts, hot, insul=5):
        # i studená má izolaci: nad podhledem a v dutinách by se rosila
        add(spec(nm, pts, 16, 2.2, SUB_V, "pex_hot" if hot else "pex_cold", "PE-Xa", "PE-Xa 16x2,2",
                 insul=insul, gap=1.5))

    zup = G.ZCEIL_LOW + 60.0    # jediná vrstva vody nad sníženým podhledem (kabely a VZT jsou nad ní)
    R["info"]["zup"] = zup
    xpc = G.X_TECH + G.PT / 2   # dutina příčky zádveří / koupelna: stoupačky z rozdělovače (rozvaděč je jinde)
    ys_cav = yi1[0] - 27.5      # osa dutiny roštu jižní stěny koupelny
    xe_cav = L - G.END_IN - 15.0
    yn_cav = yi1[1] + 27.5
    bx = G.basin.x
    # vývody z rozdělovačů po 30 mm; pořadí od jihu = pořadí, ve kterém trasy odbočují (žádné křížení ve vrstvě)
    y_o = [hy0 + 16 + 30 * i for i in range(8)]
    up = lambda i, hot: [(xr + 16, y_o[i], zh_h if hot else zc_h), (xpc, y_o[i], zh_h if hot else zc_h),   # noqa: E731
                         (xpc, y_o[i], zup)]
    # umyvadlo c/h: rovnou v ose vývodu do dutiny jižní stěny
    for i, (hot, dx) in enumerate(((False, -40), (True, 40))):
        line(f"VODA_UMYVADLO_{'T' if hot else 'S'}", up(i, hot) + [
            (bx + dx, y_o[i], zup), (bx + dx, ys_cav, zup), (bx + dx, ys_cav, ZF + 550), (bx + dx, yi1[0] + 20, ZF + 550)], hot)
    # sprcha c/h (východní stěna)
    ysh = (G.shower.y0 + G.shower.y1) / 2
    for i, (hot, xs_, yy) in enumerate(((False, xe - 170, ysh - 40), (True, xe - 130, ysh + 40)), 2):
        line(f"VODA_SPRCHA_{'T' if hot else 'S'}", up(i, hot) + [
            (xs_, y_o[i], zup), (xs_, yy, zup), (xe_cav, yy, zup), (xe_cav, yy, ZF + 1100), (xe - 8, yy, ZF + 1100)], hot)
    # WC
    xw_ = G.X_TECH + G.PT + 650
    line("VODA_WC_S", up(4, False) + [(xw_, y_o[4], zup), (xw_, G.wc.y + 275, zup), (xe_cav, G.wc.y + 275, zup),
                                      (xe_cav, G.wc.y + 275, ZF + 1150), (ww.x1 - 87, G.wc.y + 275, ZF + 1150),
                                      (ww.x1 - 87, G.wc.y + 150, ZF + 1150), (ww.x1 - 87, G.wc.y + 150, ZF + 1080)], False)
    # kuchyně c/h: nad podhledem zádveří do příčky, v její dutině dolů a nízko za linkou (nekříží kabely na severní stěně)
    xc_l = G.X_LIVING + G.PT / 2
    for i, (hot, xn, yn, dzl) in enumerate(((False, 8690.0 - 8350 + G.X_LIVING, yi1[1] - 190, 450),
                                            (True, 8722.0 - 8350 + G.X_LIVING, yi1[1] - 150, 490)), 5):
        xs_ = G.kitchen.sink_x + (60 if hot else -60)
        zl = ZF + dzl
        line(f"VODA_KUCHYNE_{'T' if hot else 'S'}", up(i, hot) + [
            (xn, y_o[i], zup), (xn, yn, zup), (xc_l, yn, zup), (xc_l, yn, zl), (xc_l, yn_cav, zl), (xs_, yn_cav, zl),
            (xs_, yi1[1] - 25, zl)], hot)
    # myčka: přívodní hadice z rohového ventilu dřezu pod teplou vodou skrz bok skříňky
    xs_c = G.kitchen.sink_x - 60
    zl_c = ZF + 450
    yv_c = yi1[1] - 25 - 45
    add(spec("VODA_MYCKA_HADICE", [(xs_c + 11, yv_c + 15, zl_c), (xs_c + 40, yv_c + 15, zl_c), (xs_c + 40, yv_c + 15, zl_c - 60),
                                   (G.kitchen.x0 + 1802, yv_c + 15, zl_c - 60)], 18, 2.0, SUB_V, "pex_cold", "PVC",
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
    # pračka: nad podhledem zádveří do šachty stoupačky, dolů vedle ní a ventil na čele šachty
    yw_f = G.stack.y - 90.0                      # líc SDK šachty
    yv_ = yw_f + 28.5                            # za deskou šachty, před stoupačkou
    xw_ = G.stack.x + 50
    R["info"]["x_wash_valve"] = xw_
    line("VODA_PRACKA_S", up(7, False) + [(xw_, y_o[7], zup), (xw_, yv_, zup), (xw_, yv_, ZF + 900), (xw_, yw_f - 2, ZF + 900)],
         False)
    # bojler: studená dole, teplá nahoře
    b = G.boiler
    xv, yv = R["info"]["safety"]
    xin = xv - 60
    y_in = b.y + math.sqrt(b.r ** 2 - (abs(xin - b.x) - 8) ** 2)     # hrdlo dosedá na plášť
    pts_b = [(xr - 16, hy0, zc_h), (xr - 190, hy0, zc_h), (xr - 190, hy0, ZF + 250)]
    if abs(yv - hy0) > 1:
        pts_b.append((xr - 190, yv, ZF + 250))
    line("VODA_BOJLER_S", pts_b + [(xin, yv, ZF + 250), (xin, y_in, ZF + 250)], False, insul=0)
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

    def duct(nm, pts, d=125, ins=0.0, sub=SUB_VZT, std=None):
        add(spec(nm, pts, d, 0.6, sub, "duct", "pozink", std or f"SPIRO DN{d}", insul=ins, gap=10, kind="duct", r=d * 0.75,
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
    xk_eta = G.kitchen.x0 + 1670
    duct("VZT_ODVOD_HLAVNI", [(rk.x0, yleta, zd), (xeta, yleta, zd), (xeta, y_eta, zd), (xk_eta, y_eta, zd),
                              (xk_eta, y_eta, G.soffit_zb - 12.5)])
    duct("VZT_ODVOD_KOUPELNA", [(rk.x1, ylsup, zd), (G.bath.x0 + 400, ylsup, zd),
                                (G.bath.x0 + 400, ylsup, G.ZCEIL_LOW)])
    # venkovní vzduch / odpadní vzduch DN160 izolované, prostup severní stěnou
    yout = 2 * W + G.FAC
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
        R["pen_extra"].append(cyl2((xx, yy, rk.z1), (xx, yy, G.ZC + 1), 5.5))
    R["vzt"].update(ylsup=ylsup, yleta=yleta)
    lib_klima.routes(G, R, spec, add, duct)
    # ------------------------------------------------------------ elektro
    for c in lib_elektro.circuits(G, R, spec):
        add(c)
    return R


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
            if s["kind"] == "cable" and _skipped(a, b, R):
                continue                  # kabely ve žlabu a za rozvaděčem mají společný otvor (pen_extra)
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
                if s["kind"] == "cable" and (_skipped(pts[i], pts[i], R) or min(
                        math.dist(pts[i - 1], pts[i]), math.dist(pts[i], pts[i + 1])) < 20):
                    continue
                if G.Z_FLOOR_BOT - 120 < pts[i][2] < G.Z_FLOOR_BOT:
                    continue              # koleno těsně pod podlahou: v podlaze je jen kruhový prostup svislé trubky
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
        # malé trasy: válec posunutý tak, aby vně rohu nesahal dál než přímé úseky (jinak by prokousl plech stěny)
        k_ = (0.12 if d > 40 else 0.35) * rb
        off = 0.3 * rb if d > 40 else math.sqrt(2) * k_
        cc = [c[i] + bis[i] / nb * off for i in range(3)]
        base = V(*[cc[i] - nrm[i] * d / 2 for i in range(3)])
        out.append(cq.Solid.makeCylinder(d / 2 + k_, d, base, V(*nrm)))
    # ploché kanály, krabice zásuvek a vypínačů
    out += R.get("pen_extra", [])
    for nm, kind, (x, y, z), nv in R.get("outlets", []):
        if kind == "light":
            continue
        fin = {"socket_k": 10.0, "socket_t": 8.0}.get(kind, 0.0)
        p = (x + nv[0] * (fin + 12), y + nv[1] * (fin + 12), z)
        out.append(cyl2((p[0] - nv[0] * 53.5, p[1] - nv[1] * 53.5, z), p, 35.5))   # 41,5 mm: nesahá do plechu
        out.append(box(x - 41 if nv[0] == 0 else min(x, p[0]), x + 41 if nv[0] == 0 else max(x, p[0]),
                       y - 41 if nv[1] == 0 else min(y, p[1]), y + 41 if nv[1] == 0 else max(y, p[1]), z - 41, z + 41))
    return out


# ====================================================================== stavba

def _skipped(a, b, R):
    return any(all(lo - 0.1 <= p[i] <= hi + 0.1 for p in (a, b) for i, (lo, hi) in
                   enumerate(((z[0], z[1]), (z[2], z[3]), (z[4], z[5])))) for z in R.get("pen_skip", []))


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
    fit.append(box(0, G.L, 0, 2 * G.W, G.Z_FLOOR_BOT - 4, 0))      # v podlaze je místo izolace ucpávka a manžeta
    for _, hp in heat_paths(G, R):          # drážka v izolaci pro topný kabel
        for a, b in zip(hp, hp[1:]):
            fit.append(cyl2(a, b, 5.0))
        fit.append(cq.Solid.makeSphere(26.0, V(*hp[3]), V(0, 0, 1), -90, 90, 360))
    for s in R["pipes"]:
        route(h, s["name"], s["pts"], s["od"], s["t"], s["sub"], s["col"], s["mat"], s["std"], r_bend=s["r"],
              typ=s["typ"], elbows=s["elbows"], insul=s["insul"],
              insul_col="duct_insul" if s["kind"] == "duct" else "insul_pipe", insul_zmax=s["insul_zmax"],
              insul_cut=fit if s["sub"] == SUB_K else None, insul_elbows=True)
    _drain_fittings(h, G, R)
    _drain_hangers(h, G, R)
    _water_equipment(h, G, R)
    _vzt_equipment(h, G, R)
    lib_klima.build(h, G, R)
    lib_elektro.build(h, G, R)
    lib_klima.hangers(h, G, R)
    lib_prostupy.build(h, G, R)


def _seg_gap(p1, q1, p2, q2):
    """Nejmenší vzdálenost dvou úseček a místo."""
    d1, d2, r = ([b[i] - a[i] for i in range(3)] for a, b in ((p1, q1), (p2, q2), (p2, p1)))
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))   # noqa: E731
    cl = lambda x: max(0.0, min(1.0, x))   # noqa: E731
    a, e, f, c, b = dot(d1, d1), dot(d2, d2), dot(d2, r), dot(d1, r), dot(d1, d2)
    den = a * e - b * b
    s = cl((b * f - c * e) / den) if den > 1e-9 else 0.0
    t = (b * s + f) / e
    if t < 0:
        t, s = 0.0, cl(-c / a)
    elif t > 1:
        t, s = 1.0, cl((b - c) / a)
    x = [p1[i] + s * d1[i] for i in range(3)]
    y = [p2[i] + t * d2[i] for i in range(3)]
    return math.dist(x, y), x


def crossings(G, R, min_gap=0.3):
    """Křížení tras: každá dvojice vedení (kabel, voda, odpad, VZT, chladivo) musí mít mezi povrchy mezeru. Kontrola
    kolizí CAD4Ai kabely bere jako ohebné a vypisuje zvlášť, takže „0 kolizí“ o nich nic neříká. Napojení ve
    společné tvarovce (odbočky odpadů, sedlové odbočky VZT) se nepočítá."""
    out, ps = [], R["pipes"]
    segs = [[(a, b) for a, b in zip(s["pts"], s["pts"][1:]) if math.dist(a, b) > 0.5] for s in ps]
    for i, a in enumerate(ps):
        for j in range(i + 1, len(ps)):
            b = ps[j]
            if a["sub"] == b["sub"] and a["sub"] in (SUB_K, SUB_VZT):
                continue
            ra, rb = ((s["od"] / 2 + (s["insul"] if s["insul_zmax"] is None else 0.0)) for s in (a, b))
            lim = ra + rb + min_gap
            near = [_seg_gap(u, v, w, z) for u, v in segs[i] for w, z in segs[j]
                    if all(min(u[k], v[k]) - max(w[k], z[k]) < lim and min(w[k], z[k]) - max(u[k], v[k]) < lim
                           for k in (0, 1, 2))]          # úseky s obálkami dál než lim se křížit nemohou
            if not near:
                continue
            g, p = min(near, key=lambda t_: t_[0])
            if g - ra - rb < min_gap:
                out.append((a["name"], b["name"], round(g - ra - rb, 1), tuple(round(c) for c in p)))
    return out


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
              (b.x - b.r, b.x + b.r, b.y - b.r, b.y + b.r, G.ZF + 1700, G.ZCEIL_LOW + 20),   # vzduchovody nad bojlerem
              (b.x - b.r - 80, G.X_TECH, b.y - b.r, max(m.y0 + 80, b.y + b.r + 100), G.ZF, G.ZF + 1500)]
    out = []
    _m = math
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
                hb = R["info"]["heat_box"]
                if abs(p[0] - hb[0]) < 75 and abs(p[1] - hb[1]) < 100:       # ne přes krabici topných kabelů
                    t += 130.0 / L
                    p = [a[j] + t * (b[j] - a[j]) for j in range(3)]
                u = [(b[j] - a[j]) / L for j in range(3)]
                q0, q1 = [tuple(p[j] + sg * 15 * u[j] for j in range(3)) for sg in (-1, 1)]
                core = cyl2(tuple(p[j] - 60 * u[j] for j in range(3)), tuple(p[j] + 60 * u[j] for j in range(3)), rr)
                s_ = tube2(q0, q1, 2 * rr + 5, 2.5).fuse(cyl(4, z_top - p[2], tuple(p)).cut(core),
                                                          box(p[0] - 25, p[0] + 25, p[1] - 25, p[1] + 25, z_top - 4, z_top))
                n += 1
                h.add(f"KAN_ZAVES_{n:02d}", s_.clean(), SUB_K, "galv", "purchased",
                      "objímka s pryží + závitová tyč M8 + přírubová destička, 2 vruty do CETRIS a příčníku", "ocel Zn")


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
    xvw = I["x_wash_valve"]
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
    h.add("KAN_CISTICI_KUS", tube2((sx_, yc, -462), (sx_, yc, -372), 145, 10), SUB_K, "kg", "purchased",
          "čisticí kus KG DN125 nad terénem (přístup dvířky v soklu)", "PVC-U")
    # sifony dřezu a umyvadla (vodní uzávěr 50 mm)
    xk_, yk_, zk_ = I["sink"]
    trap = cyl(35, 120, (xk_, yk_, zk_)).cut(cyl(31, 112, (xk_, yk_, zk_ + 4)))
    trap = trap.fuse(tube2((xk_ + 30, yk_, zk_ + 85), (xk_ + 35, yk_, zk_ + 85), 28, 5))
    h.add("KAN_SIFON_DREZ", trap.cut(cyl2((xk_ + 25, yk_, zk_ + 85), (xk_ + 40, yk_, zk_ + 85), 9)), SUB_K, "ht", "purchased",
          "lahvový sifon dřezu 50 s nátrubkem pro myčku", "PP")
    xu_, yu_, xz_, yz_ = I["basin"]
    zu0 = G.ZF + 560
    zh_ = G.ZF + 762.0
    fl = tube2((xu_, yu_, zh_ - 18), (xu_, yu_, G.ZF + 800), 50, 0)                       # plochá výpust
    arm = cyl2((xu_, yu_, zh_), (xz_, yz_, zh_), 16)
    drop = cyl2((xz_, yz_, zh_ + 18), (xz_, yz_, zu0 + 90), 18.5)
    bot = cyl(27, 92, (xz_, yz_, zu0))
    h.add("KAN_SIFON_UMYVADLO", fl.fuse(arm, drop, bot).clean(), SUB_K, "ht", "purchased",
          "prostorově úsporný sifon umyvadla: uzávěr u zdi za zásuvkou", "PP")
    # topné kabely odpadů: pod trubkou UVNITŘ izolace, studené konce z krabice u prostupu přívodu
    for nm, pts in heat_paths(G, R):
        route(h, f"TOPNY_KABEL_{nm}", pts, 8, 0, SUB_K, "black", "samoregulační kabel 10 W/m", "Cu + PE",
              r_bend=25, typ="electrical")


def heat_paths(G, R):
    """Trasy topných kabelů: (jméno, body). Běží pod osou trubky mezi trubkou a izolací, mimo hrdla odboček."""
    I = R["info"]
    P = {s["name"]: s for s in R["pipes"]}
    xh, yh, zh = I["heat_box"]
    yc = I["yc"]
    k = P["KAN_VETEV_KUCHYNE"]["pts"]
    k0, k1 = next((a, b) for a, b in zip(k, k[1:]) if b[0] - a[0] > 1500)
    b = P["KAN_VETEV_KOUPELNA"]["pts"]
    b0, b1 = next((p, q) for p, q in zip(b, b[1:]) if p[0] - q[0] > 800)

    def under(p, q, x, od):
        t = (x - p[0]) / (q[0] - p[0])
        return p[2] + t * (q[2] - p[2]) - od / 2 - 8.5
    xa = xh - 170
    zc = zh - 21.0
    kuch = [(xh - 45, yh, zc), (xa, yh, zc), (xa, yh, under(k0, k1, xa, 50)), (xa, yc, under(k0, k1, xa, 50)),
            (k0[0] + 70, yc, under(k0, k1, k0[0] + 70, 50))]
    xb = b1[0] + 40
    ky = yh - 35
    koup = [(xh + 45, ky, zc), (xb, ky, zc), (xb, ky, under(b0, b1, xb, 110)), (xb, yc, under(b0, b1, xb, 110)),
            (b0[0] - 130, yc, under(b0, b1, b0[0] - 130, 110))]
    return [("KUCHYNE", kuch), ("KOUPELNA", koup)]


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
        h.add(f"VZT_REKUPERACE_ZAVES_{j + 1}", cyl(5, lib_klima.roof_under(G, xx, 5) - rk.z1, (xx, yy, rk.z1)), SUB_VZT, "galv", "purchased",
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
    # venkovní žaluzie sání / výfuku (límec v potrubí, lamely se spádem ven, síťka)
    zc = (rk.z0 + rk.z1) / 2
    for nm, x in (("SANI", rk.x0 + 250), ("VYFUK", rk.x0 + 250 + R["info"]["vzt_oda_eha"])):
        lib_klima.facade_louvre(h, f"VZT_FASADNI_{nm}", "y", (x, zc), 2 * W + G.FAC, 230.0, 158.8, SUB_VZT,
                                f"fasádní žaluzie 230x230 se sítí ({'sání' if nm == 'SANI' else 'výfuk'} rekuperace)")
