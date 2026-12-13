"""Vytápění a chlazení (split TČ s prostupem, krytem vedení a venkovní jednotkou), vzduchovody bojleru s TČ, závěsy VZT,
žlabu a vody pod střešním plechem, otopný žebřík. V1 a V3 (V2 má původní provedení v lib_tzb_v2)."""
import math

import cadquery as cq

from lib_common import box, cyl, cyl2, tube2, fuse_all, cut_many, corrugation, V
import lib_kontejner as K

SUB_T = "TZB/Vytapeni_chlazeni"
SUB_VZT = "TZB/VZT"
SUB_V = "TZB/Voda"


def roof_under(G, x, hw=0.0):
    """Spodní líc střešního plechu kontejneru v místě x (nejnižší bod v pásu x ± hw)."""
    pts = getattr(G, "_roof_pts", None)
    if pts is None:
        pts = G._roof_pts = corrugation(K.REAR_HDR_X, G.L - G.END_IN, K.ROOF_PITCH, K.ROOF_FO, K.ROOF_FI, K.ROOF_D)

    def at(u):
        for (a, wa), (b, wb) in zip(pts, pts[1:]):
            if a <= u <= b and b > a:
                return K.ROOF_TOP - (wa + (wb - wa) * (u - a) / (b - a)) - K.ROOF_T
        return G.ZC
    return min(at(x - hw), at(x), at(x + hw))


def roof_valley(x):
    """Nejbližší střed dolní vlny střechy (plech nejníž, rovná ploška 60 mm) k x."""
    c0 = K.REAR_HDR_X + K.ROOF_FO + (K.ROOF_PITCH - K.ROOF_FO - K.ROOF_FI) / 2 + K.ROOF_FI / 2
    return c0 + K.ROOF_PITCH * round((x - c0) / K.ROOF_PITCH)


def ceiling_laths(G, x0, x1):
    """Latě stropního roštu (podél y): vždy pod dolní vlnou střešního plechu (jinak by visely 20 mm ve vzduchu),
    každá druhá vlna = 460 mm, u stěn doplněné tak, aby deska nepřečnívala víc než ~170 mm."""
    v = [roof_valley(x0) + K.ROOF_PITCH * i for i in range(-1, 60)]
    v = [x for x in v if x0 + 27 <= x <= x1 - 27]
    out = v[::2]
    if v[-1] not in out:
        out.append(v[-1])
    return out


# ====================================================================== trasy

def routes(G, R, spec, add, duct):
    W, L = G.W, G.L
    yi1 = G.YI["K1"]
    yf = 2 * W + G.FAC                       # líc fasády
    # ---- split TČ: 4 vedení společným prostupem za vnitřní jednotkou, venku v krytu dolů k boku venkovní jednotky
    ac = G.ac_in
    xp, zp = ac.x1 - 55.0, G.ZCEIL - 273.0   # osa prostupu (mezi latěmi fasády)
    gz, lz = G.Z_GROUND + 680.0, G.Z_GROUND + 620.0
    xu = ac.x0 + 650.0                       # ventilový bok venkovní jednotky
    yu = yf + 300.0                          # zadní (výměníková) strana venkovní jednotky
    R["tc"] = dict(xp=xp, zp=zp, r=41.0, xu=xu, yu=yu, x_cab=xp - 2, z_cab=zp + 30,
                   cab_tail=lambda xx: [(xx, yf + 57, zp + 30), (xx, yf + 57, G.Z_GROUND + 712), (xx, yu + 141, G.Z_GROUND + 712),
                                        (xu + 8, yu + 141, G.Z_GROUND + 712)])
    R["pen_extra"].append(cyl2((xp, yi1[1] - 2, zp), (xp, yf + 2, zp), 41))

    def tc(nm, pts, od, col, std, mat, r):
        add(spec(nm, pts, od, 0, SUB_T, col, mat, std, kind="pipe", r=r, pen=False))
    tc("TC_PLYN", [(xp - 14, ac.y, zp + 2), (xp - 14, yf + 43, zp + 2), (xp - 14, yf + 43, gz), (xp - 14, yu + 161, gz),
                   (xu + 8, yu + 161, gz)], 26, "insul_pipe", "Cu 3/8\" v izolaci 8 mm (plyn)", "Cu + kaučuk", 32)
    tc("TC_KAPALINA", [(xp + 13, ac.y, zp + 2), (xp + 13, yf + 43, zp + 2), (xp + 13, yf + 43, lz), (xp + 13, yu + 121, lz),
                       (xu + 8, yu + 121, lz)], 22, "insul_pipe", "Cu 1/4\" v izolaci 8 mm (kapalina)", "Cu + kaučuk", 32)
    yc = yf + 19
    tc("TC_KONDENZAT", [(xp + 16, ac.y, zp - 20), (xp + 16, yc, zp - 20), (xp + 16, yc, G.Z_GROUND + 140),
                        (xp + 16, yf + 100, G.Z_GROUND + 140), (xp + 16, yf + 100, G.Z_GROUND + 40)], 20, "white",
       "hadice kondenzátu 20, volný výtok do kačírku", "PVC", 24)

    # ---- bojler s TČ: vlastní sání a výfuk východním čelem nad koupelnou (nebere teplý vzduch z domu)
    b = G.boiler
    zb = G.ZCEIL_LOW + 199.5
    y1, y2 = yi1[0] + 148.5, yi1[0] + 328.5  # výfuk / sání (mezi profily příčky)
    xb = b.x - 80.0
    ztop = G.ZF + 1730
    yo2 = 3675.0 - 2523.5 + yi1[0]
    xo = L + G.FAC
    x_a, x_b = G.X_TECH + G.PT + 1210, G.X_TECH + G.PT + 950
    duct("VZT_BOJLER_VYFUK", [(xb, y1, ztop), (xb, y1, zb), (x_a, y1, zb), (x_a, y2, zb), (xo, y2, zb)], 125, ins=20,
         std="SPIRO DN125 + izolace 20")
    duct("VZT_BOJLER_SANI", [(xb, y2, ztop), (xb, y2, zb), (x_b, y2, zb), (x_b, yo2, zb), (xo, yo2, zb)], 125, ins=20,
         std="SPIRO DN125 + izolace 20")
    R["bojler"] = dict(y_vyf=y2, y_san=yo2, z=zb)
    R["info"]["bojler_sani_vyfuk"] = yo2 - y2

    # ---- závěsy: polohy předem (kabely a závěsy podhledu se jim vyhnou)
    R["trapeze_x"] = [roof_valley(x) for x in (G.X_ROOMS + G.PT + 125, G.X_ROOMS + G.PT + 1060, G.X_ROOMS + G.PT + 2200,
                                               G.X_ROOMS + G.PT + 3360, G.X_LIVING - 50)]
    R["trapeze_hall_y"] = [yi1[0] + 467, yi1[0] + 1037, G.board.y0 + 135]
    xh0 = G.X_LIVING + G.PT
    R["trapeze_hall_rods"] = [xh0 + 7, xh0 + 250, xh0 + 421]
    for y in R["trapeze_hall_y"]:
        for x in R["trapeze_hall_rods"]:
            R["pen_extra"].append(cyl2((x, y, G.zduct - 90), (x, y, G.ZC + 1), 4.5))
    zd = G.zduct
    vz = R["vzt"]
    R["duct_hang"] = [("VZT_ODVOD_KOUPELNA", G.X_TECH + G.PT + 200, vz["ylsup"], zd, 62.5),
                      ("VZT_BOJLER_VYFUK", G.X_TECH + G.PT + 250, y1, zb, 82.5),
                      ("VZT_BOJLER_SANI", G.X_TECH + G.PT + 480, y2, zb, 82.5),
                      ("VZT_BOJLER_VYFUK", x_a + 330, y2, zb, 82.5), ("VZT_BOJLER_SANI", x_b + 500, yo2, zb, 82.5)]
    R["duct_hang"] = [(n, roof_valley(x), y, z, r) for n, x, y, z, r in R["duct_hang"]]
    for _, x, y, z, r in R["duct_hang"]:
        R["pen_extra"].append(cyl2((x, y, z + r), (x, y, G.ZC + 1), 4.5))


# ====================================================================== závěsy

def _rod(h, G, name, x, y, z0, sub, r=4.0, std="závitová tyč M8 + nýtovací matice v plechu střechy"):
    h.add(name, cyl(r, roof_under(G, x, r) - z0, (x, y, z0)), sub, "galv", "fastener", std, "ocel Zn")


def hangers(h, G, R):
    """Trapézové závěsy (nosník pod VZT + nosník pod kabelovým žlabem na společných tyčích) a objímky ostatního VZT."""
    zd, Z = G.zduct, R["elz"]
    zr0, zr1 = zd - 62.5 - 21.0, zd - 62.5
    zt0, zt1 = zd + 62.5, Z["tz0"]
    ya, yb = G.y_sup - 71.5, G.y_eta + 68.5
    for i, x in enumerate(R["trapeze_x"]):
        n = f"VZT_ZAVES_KASTLIK_{i + 1}"
        rods = [cyl(4.0, 400, (x, y, zr0 - 1)) for y in (ya, yb)]
        lo = box(x - 20.5, x + 20.5, ya - 11, yb + 7, zr0, zr1).cut(box(x - 18.5, x + 18.5, ya - 12, yb + 8, zr0 - 1, zr1 - 2))
        h.add(f"{n}_NOSNIK", lo.cut(*rods), SUB_VZT, "galv", "purchased", "montážní lišta 41x21 pod VZT", "ocel Zn")
        h.add(f"{n}_NOSNIK_ZLABU", box(x - 20, x + 20, ya - 11, yb + 7, zt0, zt1).cut(*rods), SUB_VZT, "galv",
              "purchased", "pásek 40x5 pod kabelovým žlabem", "ocel Zn")
        for j, y in enumerate((ya, yb)):
            _rod(h, G, f"{n}_TYC_{j + 1}", x, y, zr0, SUB_VZT)
    xs = R["trapeze_hall_rods"]
    for i, y in enumerate(R["trapeze_hall_y"]):
        n = f"VZT_ZAVES_ZADVERI_{i + 1}"
        rods = [cyl(4.0, 400, (x, y, zr0 - 1)) for x in xs]
        lo = box(xs[0] - 6, xs[2] + 11, y - 20.5, y + 20.5, zr0, zr1).cut(
            box(xs[0] - 7, xs[2] + 12, y - 18.5, y + 18.5, zr0 - 1, zr1 - 2))
        h.add(f"{n}_NOSNIK", lo.cut(*rods), SUB_VZT, "galv", "purchased", "montážní lišta 41x21 pod VZT", "ocel Zn")
        h.add(f"{n}_NOSNIK_ZLABU", box(xs[0] - 6, xs[1] + 11, y - 20, y + 20, zt0, zt1).cut(*rods), SUB_VZT, "galv",
              "purchased", "pásek 40x5 pod kabelovým žlabem", "ocel Zn")
        for j, x in enumerate(xs):
            _rod(h, G, f"{n}_TYC_{j + 1}", x, y, zr0, SUB_VZT)
    for i, (n, x, y, z, r) in enumerate(R["duct_hang"]):
        band = tube2((x - 12, y, z), (x + 12, y, z), 2 * r + 5, 2.5)
        h.add(f"VZT_OBJIMKA_{i + 1}", band, SUB_VZT, "galv", "purchased", "objímka VZT s pryží", "ocel Zn")
        _rod(h, G, f"VZT_OBJIMKA_{i + 1}_TYC", x, y, z + r + 2.5, SUB_VZT)
    # voda nad podhledem: objímky s tyčí M6 ke stropu, jen kde je nad trubkou volno
    _water_hangers(h, G, R)


def _seg_near(p, q, a, b, lim):
    """Je úsečka pq blíž k ab než lim? Nejdřív obálky: většina tras je daleko a nemusí se vzorkovat."""
    for i in range(3):
        if min(p[i], q[i]) - max(a[i], b[i]) >= lim or min(a[i], b[i]) - max(p[i], q[i]) >= lim:
            return False
    return _seg_dist(p, q, a, b) < lim


def _seg_dist(p, q, a, b):
    """Vzdálenost úsečky pq a ab (vzorkováním pq, stačí na mm)."""
    best = 1e9
    ab = [b[i] - a[i] for i in range(3)]
    L2 = sum(c * c for c in ab) or 1.0
    n = 40
    for k in range(n + 1):
        s = [p[i] + (q[i] - p[i]) * k / n for i in range(3)]
        t = max(0.0, min(1.0, sum((s[i] - a[i]) * ab[i] for i in range(3)) / L2))
        best = min(best, math.dist(s, [a[i] + t * ab[i] for i in range(3)]))
    return best


def _water_hangers(h, G, R):
    zup = R["info"]["zup"]
    n = 0
    blocks = []
    for s in R["pipes"]:
        rr = s["od"] / 2 + s["insul"]
        for a, b in zip(s["pts"], s["pts"][1:]):
            blocks.append((s["name"], a, b, rr))
    xs, rk = R["trapeze_hall_rods"], G.rek
    rails = [((xs[0], y, G.zduct - 73), (xs[2], y, G.zduct - 73), 24) for y in R["trapeze_hall_y"]]
    Z = R["elz"]
    for s in R["pipes"]:
        if s["sub"] != SUB_V or s["od"] != 16 or s["insul"] <= 0:
            continue
        for a, b in zip(s["pts"], s["pts"][1:]):
            L = math.dist(a, b)
            if abs(a[2] - zup) > 1 or abs(b[2] - zup) > 1 or L < 420:
                continue
            k = max(1, int(round(L / 900)))
            for i in range(k):
                t0 = (i + 0.5) / k
                ok = None
                for dt in [0] + [sg * d / L for d in range(20, 360, 20) for sg in (1, -1)]:
                    t = t0 + dt
                    if not 0.08 < t < 0.92:
                        continue
                    p = tuple(a[j] + t * (b[j] - a[j]) for j in range(3))
                    ztop = roof_under(G, p[0], 3)
                    q0, q1 = (p[0], p[1], zup + 17), (p[0], p[1], ztop)
                    if any(nm != s["name"] and _seg_near(q0, q1, c, d, r + 5) for nm, c, d, r in blocks):
                        continue
                    if any(_seg_near(q0, q1, c, d, r + 4) for c, d, r in rails):
                        continue
                    if any(nm != s["name"] and _seg_near((p[0] - 17, p[1], zup), (p[0] + 17, p[1], zup), c, d, r + 17)
                           for nm, c, d, r in blocks if abs(c[2] - zup) < 1 and abs(d[2] - zup) < 1):
                        pass
                    if rk.x0 - 10 < p[0] < rk.x1 + 10 and rk.y0 - 10 < p[1] < rk.y1 + 10:
                        continue
                    if Z["hall_x"][0] - 16 < p[0] < Z["hall_x"][-1] + 16 and p[1] < Z["yb"][-1] + 20:
                        continue
                    if any(abs(p[0] - hx) < 14 + 12 and abs(p[1] - hy) < 110 for _, hx, hy, _, _ in R["duct_hang"]):
                        continue
                    # ne pod svislými částmi stěn (dutina příčky)
                    if any(G_x <= p[0] <= G_x + G.PT for G_x in (G.X_LIVING, G.X_TECH)):
                        continue
                    ok = (p, ztop)
                    break
                if not ok:
                    continue
                p, ztop = ok
                n += 1
                u = [(b[j] - a[j]) / L for j in range(3)]
                band = tube2(tuple(p[j] - u[j] * 8 for j in range(3)), tuple(p[j] + u[j] * 8 for j in range(3)), 28.4, 1.2)
                rod = cyl(3, ztop - (zup + 13.4), (p[0], p[1], zup + 13.4))
                h.add(f"VODA_OBJIMKA_{n:02d}", band.fuse(rod.cut(cyl2(tuple(p[j] - u[j] * 20 for j in range(3)),
                                                                     tuple(p[j] + u[j] * 20 for j in range(3)), 13))).clean(),
                      SUB_V, "galv", "purchased", "objímka s pryží + tyč M6 + nýtovací matice", "ocel Zn")
    R["info"]["water_hangers"] = n


# ====================================================================== stavba

def _grille(x0, x1, y0, y1, z0, z1, axis, n, depth_sign=1, wall=12.0, blade=2.0):
    """Žaluzie: rám + šikmé lamely (axis = směr ven: 'x' nebo 'y')."""
    parts = [box(x0, x1, y0, y1, z0, z1)]
    if axis == "y":
        inner = box(x0 + wall, x1 - wall, y0 - 1, y1 + 1, z0 + wall, z1 - wall)
    else:
        inner = box(x0 - 1, x1 + 1, y0 + wall, y1 - wall, z0 + wall, z1 - wall)
    fr = parts[0].cut(inner)
    bl = []
    h_ = (z1 - z0 - 2 * wall)
    for i in range(n):
        z = z0 + wall + h_ * (i + 0.5) / n
        d = h_ / n * 0.45
        if axis == "y":
            pts = [(y0, z + d), (y1, z - d), (y1, z - d + blade), (y0, z + d + blade)]
            f = cq.Face.makeFromWires(cq.Wire.makePolygon([V(x0 + wall - 1, y, zz) for y, zz in pts], close=True))
            bl.append(cq.Solid.extrudeLinear(f, V(x1 - x0 - 2 * wall + 2, 0, 0)))
        else:
            pts = [(x0, z + d), (x1, z - d), (x1, z - d + blade), (x0, z + d + blade)]
            f = cq.Face.makeFromWires(cq.Wire.makePolygon([V(x, y0 + wall - 1, zz) for x, zz in pts], close=True))
            bl.append(cq.Solid.extrudeLinear(f, V(0, y1 - y0 - 2 * wall + 2, 0)))
    return fr.fuse(*bl).clean()


def facade_louvre(h, nm, axis, c, yo, size, d_pipe, sub, std):
    """Fasádní žaluzie s límcem na potrubí (límec sedí v potrubí, rám na líci fasády, lamely odvádějí déšť ven)."""
    s = size / 2
    if axis == "y":
        x, z = c
        g = _grille(x - s, x + s, yo, yo + 35, z - s, z + s, "y", 7)
        col = tube2((x, yo - 60, z), (x, yo + 4, z), d_pipe - 1.4, 1.0)
        back = box(x - s, x + s, yo, yo + 2, z - s, z + s).cut(cyl2((x, yo - 5, z), (x, yo + 5, z), d_pipe / 2 - 1.7))
    else:
        y, z = c
        g = _grille(yo, yo + 35, y - s, y + s, z - s, z + s, "x", 7)
        col = tube2((yo - 60, y, z), (yo + 4, y, z), d_pipe - 1.4, 1.0)
        back = box(yo, yo + 2, y - s, y + s, z - s, z + s).cut(cyl2((yo - 5, y, z), (yo + 5, y, z), d_pipe / 2 - 1.7))
    h.add(nm, g.fuse(back, col).clean(), sub, "zinc", "purchased", std, "Al lak")


def build(h, G, R):
    tc, ac = R["tc"], G.ac_in
    zg = G.Z_GROUND
    yf = 2 * G.W + G.FAC
    zt = G.ZCEIL - 40
    # ---- vnitřní jednotka: montážní plech, tělo se sáním shora a výdechovou štěrbinou s lamelou dole vpředu
    x0, x1, y1, y0 = ac.x0, ac.x1, ac.y, ac.y - 210.0
    z0 = zt - 290
    h.add("TC_MONTAZNI_PLECH", box(x0 + 40, x1 - 110, y1 - 4, y1, z0 + 60, zt - 30), SUB_T, "galv", "purchased",
          "montážní plech vnitřní jednotky, 6 vrutů do latí roštu", "ocel Zn")
    prof = [(y1, z0), (y1, zt), (y0 + 25, zt), (y0, zt - 25), (y0, z0 + 70), (y0 + 70, z0)]
    f = cq.Face.makeFromWires(cq.Wire.makePolygon([V(x0, y, z) for y, z in prof], close=True))
    body = cq.Solid.extrudeLinear(f, V(x1 - x0, 0, 0))
    body = body.cut(box(x0 + 39, x1 - 109, y1 - 4, y1 + 1, z0 + 59, zt - 29))
    slots = [box(x0 + 30, x1 - 30, y0 + 45 + i * 18, y0 + 55 + i * 18, zt - 8, zt + 1) for i in range(8)]       # sání shora
    u = [(y0 + 62, z0 + 4), (y0 + 8, z0 + 58), (y0 + 45, z0 + 95), (y0 + 99, z0 + 41)]                            # výdech
    fo = cq.Face.makeFromWires(cq.Wire.makePolygon([V(x0 + 40, y - 8, z - 8) for y, z in u], close=True))
    outlet = cq.Solid.extrudeLinear(fo, V(x1 - x0 - 150, 0, 0))
    body = body.cut(outlet, *slots)
    h.add("TC_VNITRNI_JEDNOTKA", body, SUB_T, "white", "purchased", "split TČ vnitřní nástěnná 3,5 kW", "plast")
    lam = [(y0 + 50, z0 + 18), (y0 + 26, z0 + 42), (y0 + 28, z0 + 44), (y0 + 52, z0 + 20)]
    fl = cq.Face.makeFromWires(cq.Wire.makePolygon([V(x0 + 40, y + 10, z + 10) for y, z in lam], close=True))
    h.add("TC_LAMELA_VYDECHU", cq.Solid.extrudeLinear(fl, V(x1 - x0 - 150, 0, 0)), SUB_T, "furn_white", "purchased",
          "naklápěcí lamela výdechu (fouká dolů a do místnosti)", "plast")
    # ---- prostup stěnou: chránička se spádem ven, vnější růžice = horní díl krytu
    yi = G.YI["K1"][1]
    xp, zp = tc["xp"], tc["zp"]
    h.add("TC_PROSTUP_CHRANICKA", tube2((xp, yi + 52, zp), (xp, yf, zp), 82, 4), SUB_T, "white", "purchased",
          "chránička prostupu Ø80, po montáži vypěněná a utěsněná páskou", "PP")
    # ---- kryt vedení na fasádě
    cx0, cx1 = xp - 45, xp + 45
    cz0, cz1 = zg + 830, zp + 62
    cov = box(cx0, cx1, yf, yf + 65, cz0, cz1).cut(box(cx0 + 2, cx1 - 2, yf - 1, yf + 63, cz0 - 1, cz1 - 2))
    h.add("TC_KRYT_VEDENI", cov, SUB_T, "white", "purchased", "kryt vedení 90x65 s víkem, šrouby do latí fasády", "PVC")
    # ---- venkovní jednotka: výměník (sání) u domu 300 mm od fasády, ventilátor fouká od domu na sever
    xu, yu = tc["xu"], tc["yu"]
    ux0, ux1, uy0, uy1 = xu - 800, xu, yu, yu + 300
    uz0, uz1 = zg + 300, zg + 850
    xf, zf = ux0 + 300, (uz0 + uz1) / 2
    cas = box(ux0, ux1, uy0, uy1, uz0, uz1)
    cas = cas.cut(cyl2((xf, uy1 - 120, zf), (xf, uy1 + 1, zf), 225))                                  # tunel ventilátoru
    cas = cas.cut(box(ux0 + 25, ux0 + 575, uy0 - 1, uy0 + 12, uz0 + 25, uz1 - 25))                   # výměník
    h.add("TC_VENKOVNI_JEDNOTKA", cas, SUB_T, "white", "purchased", "split TČ venkovní 3,5 kW (R32)", "plech")
    fins = [box(ux0 + 25 + i * 22, ux0 + 27 + i * 22, uy0 + 2, uy0 + 12, uz0 + 25, uz1 - 25) for i in range(25)]
    h.add("TC_VENKOVNI_VYMENIK", fuse_all(fins[:1]) if not fins else cq.Compound.makeCompound(fins), SUB_T, "alu",
          "purchased", "výměník (sání vzduchu, volný odstup 300 mm od fasády)", "Al + Cu", pieces=True)
    hub = cyl2((xf, uy1 - 105, zf), (xf, uy1 - 45, zf), 45)
    stub = cyl2((xf, uy1 - 120, zf), (xf, uy1 - 105, zf), 20)
    blades = []
    for k in range(3):
        bl = box(xf + 30, xf + 205, uy1 - 80, uy1 - 74, zf - 60, zf + 60)
        bl = bl.rotate(V(xf, uy1 - 77, zf), V(xf + 1, uy1 - 77, zf), 18)
        blades.append(bl.rotate(V(xf, 0, zf), V(xf, 1, zf), 120 * k))
    h.add("TC_VENTILATOR", hub.fuse(stub, *blades).clean(), SUB_T, "furn_dark", "purchased", "axiální ventilátor Ø420",
          "plast")
    rings = [tube2((xf, uy1, zf), (xf, uy1 + 5, zf), 2 * r, 4) for r in (228, 180, 135, 90, 48)]
    sp = [box(xf - 227, xf + 227, uy1, uy1 + 5, zf - 2.5, zf + 2.5).rotate(V(xf, 0, zf), V(xf, 1, zf), a)
          for a in (0, 45, 90, 135)]
    h.add("TC_MRIZKA_VYDECHU", rings[0].fuse(*rings[1:], *sp).clean(), SUB_T, "black", "purchased",
          "ochranná mřížka výdechu venkovní jednotky", "ocel lak")
    h.add("TC_SERVISNI_VENTILY", box(xu, xu + 8, yu + 95, yu + 190, zg + 530, zg + 720), SUB_T, "brass", "purchased",
          "servisní ventily + svorkovnice", "mosaz")
    for j, xs in enumerate((ux0 + 90, ux1 - 130)):
        leg = box(xs, xs + 40, uy0 - 20, uy1 + 20, uz0 - 40, uz0)
        l1 = box(xs, xs + 40, uy0 - 20, uy0 + 20, zg + 50, uz0 - 40)
        l2 = box(xs, xs + 40, uy1 - 20, uy1 + 20, zg + 50, uz0 - 40)
        h.add(f"TC_STOJAN_{j + 1}", leg.fuse(l1, l2).clean(), SUB_T, "galv", "purchased",
              "stojan 250 mm nad terén (sníh, odmrazování) s pryžovými silentbloky", "ocel Zn")
        h.add(f"TC_STOJAN_DLAZDICE_{j + 1}", box(xs - 130, xs + 170, uy0 - 60, uy1 + 60, zg - 60, zg + 50), SUB_T, "concrete",
              "custom", "základový pás 300x420x110 na štěrku", "C20/25")
    # ---- bojler: žaluzie na východním čele
    bo = R["bojler"]
    xo = G.L + G.FAC
    for nm, y in (("VYFUK", bo["y_vyf"]), ("SANI", bo["y_san"])):
        facade_louvre(h, f"VZT_BOJLER_ZALUZIE_{nm}", "x", (y, bo["z"]), xo, 200.0, 123.8, SUB_VZT,
                      f"fasádní žaluzie 200x200 se sítí ({'výfuk' if nm == 'VYFUK' else 'sání'} bojleru s TČ)")
    # ---- otopný žebřík (elektrický) v koupelně
    xf_ = G.X_TECH + G.PT
    y0_ = G.YI["K1"][0] + 480
    z_f = G.ZF
    lad = [box(xf_ + 30, xf_ + 55, y0_, y0_ + 25, z_f + 300, z_f + 1500),
           box(xf_ + 30, xf_ + 55, y0_ + 475, y0_ + 500, z_f + 300, z_f + 1500)]
    for i in range(14):
        z = z_f + 340 + i * 80
        lad.append(box(xf_ + 35, xf_ + 50, y0_ + 25, y0_ + 475, z, z + 22))
    h.add("ZEBRIK_KOUPELNA", fuse_all(lad), SUB_T, "white", "purchased", "elektrický otopný žebřík 500x1200, 400 W",
          "ocel lak")
    for j, (yy, z) in enumerate(((y0_ + 5, z_f + 400), (y0_ + 5, z_f + 1400), (y0_ + 480, z_f + 400), (y0_ + 480, z_f + 1400))):
        h.add(f"ZEBRIK_DRZAK_{j + 1}", box(xf_, xf_ + 30, yy, yy + 15, z, z + 30), SUB_T, "white", "purchased",
              "držák žebříku, vrut do výztuhy v příčce", "ocel")
