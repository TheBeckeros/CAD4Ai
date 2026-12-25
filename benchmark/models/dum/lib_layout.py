"""Dispozice podrobného modelu: všechny souřadnice místností, otvorů, zařizovacích předmětů a tras na jednom místě.

layout(P) vrací jmenný prostor G. P = parametry z dum.py (UPPER_CASE). Moduly čtou jen G, takže změna parametru
(posun příčky, tloušťka izolace) se promítne do konstrukce, nábytku i rozvodů zároveň.
"""
import math
from types import SimpleNamespace as NS

VARIANTS = {1: ("V1", "vnejsi", "vnější MW 200 + provětrávaná dřevěná fasáda"),
            2: ("V2", "vnitrni", "vnitřní stříkaná PUR + předstěna"),
            3: ("V3", "hybrid", "vnější dřevěný rám + celulóza + DVD")}


def layout(P):
    G = NS()
    G.P = P
    vnum = int(round(P.VARIANTA))
    G.V, G.vlabel, G.vname = VARIANTS[vnum]
    G.ext = G.V in ("V1", "V3")          # vnější zateplení

    # ------------------------------------------------ kontejner (lokální rozměry)
    G.L, G.W, G.H = P.C_L, P.C_W, P.C_H
    G.Y0 = {"K2": 0.0, "K1": P.C_W}       # K2 jih, K1 sever
    G.SIDE_IN = 43.0                      # vnější líc -> vnitřní líc prolisu bočnice
    G.END_IN = 80.0                       # čelo: vnější líc -> vnitřní líc
    G.ZC = 2858.0                         # spodní líc střešního plechu (vnitřní)
    G.Z_RAIL_TOP = 2890.0                 # horní líc horních podélníků
    G.Z_OSB0 = 132.0                      # horní líc příčníků = spodek nové OSB
    G.Z_OSB1 = G.Z_OSB0 + P.FLOOR_OSB     # horní líc OSB
    G.ZF = G.Z_OSB1 + P.FLOOR_FIN         # hotová podlaha
    G.Z_FLOOR_BOT = -P.FLOOR_PIR - P.FLOOR_CETRIS  # spodní líc CETRIS
    G.Z_GROUND = -P.FOUND_H

    # ------------------------------------------------ vnitřní obklad podle varianty
    if G.ext:
        G.LIN = P.LIN_BATTEN + P.LIN_BOARD            # rošt + SVD
        G.CEIL = P.LIN_BATTEN + P.LIN_BOARD
    else:
        G.LIN = P.V2_PUR + P.V2_CW + P.LIN_BOARD      # PUR + předstěna CW + SDK
        G.CEIL = P.V2_PUR_ROOF + P.LIN_BOARD
    G.ZCEIL = G.ZC - G.CEIL                           # podhled (spodní líc)
    G.ZCEIL_LOW = G.ZCEIL - P.LOW_CEIL                # snížený podhled zádveří a koupelny

    W = P.C_W
    G.YI = {"K2": (G.SIDE_IN + G.LIN, W - G.SIDE_IN - G.LIN),
            "K1": (W + G.SIDE_IN + G.LIN, 2 * W - G.SIDE_IN - G.LIN)}
    G.XI = (G.END_IN + G.LIN, P.C_L - G.END_IN - G.LIN)
    yi2, yi1 = G.YI["K2"], G.YI["K1"]

    # ------------------------------------------------ příčky
    G.X_ROOMS = P.X_ROOMS if G.ext else P.X_ROOMS_V2
    G.X_LIVING = P.X_LIVING if G.ext else P.X_LIVING_V2
    G.X_TECH = P.X_TECH
    T = P.PART_T
    G.PT = T
    XR, XL, XT = G.X_ROOMS, G.X_LIVING, G.X_TECH
    # příčky: (název, x0, y0, y1, dveře)
    G.doors_int = {
        "POKOJ_A": (XR, yi1[1] - 80 - P.DOOR_RO_W, yi1[1] - 80, "K1", -1),      # do pokoje (směr -x)
        "POKOJ_B": (XR, yi2[0] + 80, yi2[0] + 80 + P.DOOR_RO_W, "K2", -1),
        "LOZNICE": (XL, yi2[1] - 100 - P.DOOR_RO_W, yi2[1] - 100, "K2", +1),
        "ZADVERI": (XL, yi1[0] + 500, yi1[0] + 500 + P.DOOR_RO_W, "K1", -1),   # otevírá se do obytné kuchyně
        "KOUPELNA": (XT, yi1[1] - 275 - P.DOOR_RO_W, yi1[1] - 275, "K1", +1),
    }
    G.partitions = [
        ("POKOJ_A", XR, yi1[0], yi1[1], "POKOJ_A"),
        ("POKOJ_B", XR, yi2[0], yi2[1], "POKOJ_B"),
        ("LOZNICE", XL, yi2[0], yi2[1], "LOZNICE"),
        ("ZADVERI", XL, yi1[0], yi1[1], "ZADVERI"),
        ("KOUPELNA", XT, yi1[0], yi1[1], "KOUPELNA"),
    ]
    G.rooms = {
        "POKOJ_A": (G.XI[0], XR, *yi1),
        "POKOJ_B": (G.XI[0], XR, *yi2),
        "OBYTNA_KUCHYNE": (XR + T, XL, yi2[0], yi1[1]),
        "LOZNICE": (XL + T, G.XI[1], *yi2),
        "ZADVERI_TECHNIKA": (XL + T, XT, *yi1),
        "KOUPELNA_WC": (XT + T, G.XI[1], *yi1),
    }
    G.areas = {k: (r[1] - r[0]) * (r[3] - r[2]) / 1e6 for k, r in G.rooms.items()}
    # obytná kuchyně: plocha bez sloupků průvlaku a příček mezi kontejnery (ty tam nejsou)
    G.clear_h = G.ZCEIL - G.ZF

    # ------------------------------------------------ otvory v obálce
    ZF = G.ZF
    px0 = XR + T + 400
    o = []  # (název, stěna, u0, u1, z0, z1, druh)
    o.append(("OKNO_POKOJ_B_ZAPAD", "W", 600, 1900, ZF + 300, ZF + 2300, "ok"))
    o.append(("OKNO_POKOJ_B_JIH", "S", 1200, 2800, ZF + 900, ZF + 2200, "ok"))
    o.append(("OKNO_POKOJ_A_ZAPAD", "W", W + 540, W + 1840, ZF + 300, ZF + 2300, "ok"))
    o.append(("OKNO_POKOJ_A_SEVER", "N", 1400, 2600, ZF + 900, ZF + 2200, "ok"))
    zth = ZF - 6 if G.ext else ZF - 1.5          # V2: práh nad spodním podélníkem (rám v rovině oceli)
    o.append(("HS_PORTAL", "S", px0, px0 + P.PORTAL_W, zth, ZF + P.PORTAL_H, "hs"))
    lw0, lw1 = px0 + P.PORTAL_W + 300, XL - 300
    if lw1 - lw0 >= 450:
        o.append(("OKNO_OBYVAK_JIH", "S", lw0, lw1, ZF + 500, ZF + 2200, "fix"))
    o.append(("OKNO_KUCHYN_SEVER", "N", XL - 2400, XL - 600, ZF + 1050, ZF + 2050, "tilt"))
    o.append(("OKNO_LOZNICE_JIH", "S", XL + 900, XL + 2400, ZF + 900, ZF + 2200, "ok"))
    o.append(("OKNO_LOZNICE_VYCHOD", "E", 700, 1700, ZF + 900, ZF + 2200, "ok"))
    o.append(("OKNO_KOUPELNA", "E", W + 1010, W + 1610, ZF + 1500, ZF + 2100, "ok"))   # mimo sprchu, nad předstěnou WC
    o.append(("DVERE_VSTUP", "N", XL + T + 50, XL + T + 50 + P.ENTRY_W, zth, ZF + P.ENTRY_H, "door"))
    G.openings = o

    # ------------------------------------------------ příčníky podlahy (polohy x) a pole mezi nimi
    G.CM_W = 45.0     # šířka pásnice příčníku C122x45
    G.cross_main = [P.CM_X0 + i * P.CM_PITCH for i in range(200) if P.CM_X0 + i * P.CM_PITCH + G.CM_W <= P.TUN_X0 - 60]
    G.cross_tun = [P.TUN_X0 + 50 + i * P.CM_PITCH for i in range(200)
                   if P.TUN_X0 + 50 + i * P.CM_PITCH + G.CM_W <= P.C_L - 178 - 20]
    G.TUN_Y = (W / 2 - P.TUN_W / 2, W / 2 + P.TUN_W / 2)   # lokálně v kontejneru

    def bay(x):
        """Střed nejbližšího pole mezi příčníky (pro svislé prostupy podlahou), včetně polí u prahů a tunelu."""
        iv = []
        xm = sorted(G.cross_main)
        iv.append((100.0, xm[0]))
        iv += [(a + G.CM_W, b) for a, b in zip(xm, xm[1:])]
        iv.append((xm[-1] + G.CM_W, P.TUN_X0 - 4))
        xt = sorted(G.cross_tun)
        iv.append((P.TUN_X0, xt[0]))
        iv += [(a + G.CM_W, b) for a, b in zip(xt, xt[1:])]
        iv.append((xt[-1] + G.CM_W, P.C_L - 80.0))
        best = None
        for a, b in iv:
            if b - a < 150:
                continue
            c = (a + b) / 2
            if best is None or abs(c - x) < abs(best - x):
                best = c
        return best
    G.bay = bay

    # ------------------------------------------------ zařizovací předměty
    YK = yi1[1]                           # líc severní stěny K1 (kuchyňská linka)
    G.kitchen = NS(x0=XL - 3000, x1=XL, y0=YK - 600, y1=YK, sink_x=XL - 1500, hob_x=XL - 2700,
                   z_top=ZF + 900)
    xe = G.XI[1]
    G.bath = NS(x0=XT + T, x1=xe, y0=yi1[0], y1=yi1[1])
    G.shower = NS(x0=xe - 900, x1=xe, y0=yi1[0], y1=yi1[0] + 900)
    G.shower_drain = (bay(xe - 450), yi1[0] + 458)
    G.wc_wall = NS(x0=xe - P.WC_WALL_D, x1=xe, y0=yi1[0] + 900, y1=yi1[1])
    G.wc = NS(x=xe - P.WC_WALL_D, y=(yi1[0] + 900 + yi1[1]) / 2)
    G.basin = NS(x=XT + T + 400, y=yi1[0])
    G.stack = NS(x=bay(XT - 100), y=yi1[1] - 120)
    G.washer = NS(x0=G.stack.x - 108 - 600, x1=G.stack.x - 108, y0=yi1[1] - 600, y1=yi1[1])
    G.boiler = NS(x=XT - (320 if G.ext else 850), y=yi1[0] + 320, r=280, h=1700)
    G.coat = NS(x0=XL + T + 15, x1=XL + T + 1015, y0=yi1[0], y1=yi1[0] + 600)
    G.rek = NS(x0=G.stack.x - 55 - 95 - 1000, x1=G.stack.x - 55 - 95, y0=yi1[1] - 640, y1=yi1[1] - 40,
               z0=G.ZCEIL - 290, z1=G.ZCEIL - 10)
    if G.ext:
        # rozvaděč na příčce k obytné kuchyni (zádveří): kabely jdou rovnou do kastlíku a nepotkají vodu, která stoupá
        # příčkou koupelny; pod ním vypínač a střídač FVE
        G.board = NS(x=XL + T, y0=yi1[0] + 1496.5, y1=yi1[0] + 1866.5, z0=ZF + 1300, z1=ZF + 2100)
        G.inverter = NS(x=XL + T, y0=yi1[0] + 1476.5, y1=yi1[0] + 1926.5, z0=ZF + 480, z1=ZF + 930)
        G.meter = NS(x=XT, y0=yi1[0] + 656, y1=yi1[0] + 1026, z0=ZF + 250, z1=ZF + 650)
    else:   # V2: užší zádveří – bojler dál od příčky, rozvaděč a vodoměr blíž společné stěně
        G.board = NS(x=XT, y0=yi1[0] + 380, y1=yi1[0] + 750, z0=ZF + 1300, z1=ZF + 2100)
        G.meter = NS(x=XT, y0=yi1[0] + 380, y1=yi1[0] + 750, z0=ZF + 250, z1=ZF + 650)
    G.water_in = NS(x=bay(XT - 100), y=yi1[0] + 900)
    G.power_in = NS(x=bay(XT - 100), y=yi1[0] + 627)
    G.ac_in = NS(x0=XR + T + 200, x1=XR + T + 1000, y=YK)   # vnitřní jednotka TČ na severní stěně

    # ------------------------------------------------ střecha
    G.slope = math.tan(math.radians(P.ROOF_SLOPE))
    G.Z_PLATE0 = G.Z_RAIL_TOP + 8.0                  # spodek pozednic (na pásovinách)
    G.Z_PLATE_N = G.Z_PLATE0 + P.PLATE_H_N        # horní líc severní pozednice (u y = 2W)

    def z_raft(y):
        """Spodní líc krokví (svisle) v místě y."""
        return G.Z_PLATE_N + (2 * W - y) * G.slope
    G.z_raft = z_raft
    # vnější líc fasády (y jižní, y severní, x západní, x východní)
    if G.V == "V1":
        G.FAC = P.V1_MW + P.V1_GAP + P.V1_CLAD + 1.0
    elif G.V == "V3":
        G.FAC = P.V3_FRAME + P.V3_DVD + P.V3_RENDER
    else:
        G.FAC = 0.0
    G.ROOF_Y0 = -G.FAC - P.ROOF_OVER
    G.ROOF_Y1 = 2 * W + G.FAC + P.ROOF_OVER
    G.ROOF_X0 = -G.FAC - P.ROOF_OVER
    G.ROOF_X1 = P.C_L + G.FAC + P.ROOF_OVER
    # kastlík kolem průvlaku a rozvodů VZT v obytné kuchyni (x0, x1, y0, y1, spodní líc)
    G.soffit_zb = G.ZCEIL - 265.0
    G.y_sup = yi1[0] + 80.0                      # osa přívodu VZT v kastlíku
    G.y_eta = G.y_sup + 160.0                    # osa odvodu
    G.y_br = yi2[1] - 70.0                       # osa plochých kanálů pod průvlakem
    G.soffit = (XR + T, XL, G.y_br - 100.0, G.y_eta + 90.0, G.soffit_zb)
    G.sink_out_pt = (G.kitchen.sink_x, YK - 330, G.kitchen.z_top - 180)

    def z_roof_top_est(y):
        add = {"V1": 1.0, "V3": 22.0}.get(G.V, 0.0)
        return z_raft(y) + P.RAFTER_H + add + P.CNT_BATTEN + P.ROOF_DECK + 2.0
    G.z_roof_top_est = z_roof_top_est
    return G
