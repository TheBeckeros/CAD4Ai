"""Ocelová konstrukce: 2× ISO kontejner 40' HC (rohové odlitky, sloupky, podélníky, příčníky, tunel, vlnité stěny,
střecha), výřezy otvorů s rámy z jeklů, průvlak a sloupky v obytné kuchyni, spojení K1–K2, založení na zemních vrutech.

Souřadnice: kontejner K2 leží v y 0..W, K1 v y W..2W. Rozměry podle docs/01_reserse.md kap. 1.2.
"""
from lib_common import (box, cut_many, corr_sheet_pts, prism_xz, prism_yz, prism_xy, rect_tube_x, rect_tube_z,
                        cyl, tube2, fuse_all)
import cadquery as cq

# --- rozměry dílů (mm) ---
CAST = (178.0, 162.0, 118.0)      # rohový odlitek ISO 1161 (x, y, z)
CAST_WALL = 22.0                  # stěna odlitku
REAR_POST_X, REAR_POST_Y = 178.0, 43.0
FRONT_POST_X, FRONT_POST_Y = 178.0, 43.0
POST_T = 6.0
TOP_RAIL = 60.0                   # jekl 60x60x3
Z_TOP_RAIL0 = 2830.0
BOT_RAIL_H, BOT_RAIL_B, BOT_RAIL_T = 158.0, 48.0, 4.5
CM_H, CM_B, CM_T = 122.0, 45.0, 4.0
CM_Z0 = 10.0
REAR_HDR_X = 100.0
Z_REAR_HDR0 = 2745.0
FRONT_X0 = None  # nastaví se z G (L - END_IN)
SIDE_T = 1.6
SIDE_PITCH, SIDE_FO, SIDE_FI, SIDE_D = 278.0, 70.0, 70.0, 36.0
SIDE_OUT = 5.4                    # vnější vlna 5 mm za lícem podélníků
END_PITCH, END_FO, END_FI, END_D, END_T = 204.0, 50.0, 50.0, 46.4, 1.6
ROOF_PITCH, ROOF_FO, ROOF_FI, ROOF_D, ROOF_T = 230.0, 60.0, 60.0, 20.0, 2.0
ROOF_TOP = 2880.0
FR_W = 80.0                       # šířka rámu otvoru (jekl 80x40x3)
FR_T = 3.0


def _casting(x0, y0, z0, out_x, out_y, top):
    """Rohový odlitek: dutý kvádr s otvory v horní/spodní, boční a čelní stěně (oválné ~ obdélník se zaoblením)."""
    cx, cy, cz = CAST
    b = box(x0, x0 + cx, y0, y0 + cy, z0, z0 + cz)
    inner = box(x0 + CAST_WALL, x0 + cx - CAST_WALL, y0 + CAST_WALL, y0 + cy - CAST_WALL, z0 + CAST_WALL,
                z0 + cz - CAST_WALL)
    b = b.cut(inner)
    xc, yc, zc = x0 + cx / 2, y0 + cy / 2, z0 + cz / 2
    tools = []
    # horní / spodní otvor 124 x 63 (podél x)
    zt = z0 + cz - CAST_WALL - 1 if top else z0 - 1
    tools.append(_slot_z(xc, yc, zt, CAST_WALL + 2, 124, 63))
    # boční otvor (vnější y stěna) 78 x 51
    yb = y0 - 1 if out_y < 0 else y0 + cy - CAST_WALL - 1
    tools.append(box(xc - 39, xc + 39, yb, yb + CAST_WALL + 2, zc - 25.5, zc + 25.5))
    # čelní otvor (vnější x stěna) 63 x 51
    xb = x0 - 1 if out_x < 0 else x0 + cx - CAST_WALL - 1
    tools.append(box(xb, xb + CAST_WALL + 2, yc - 31.5, yc + 31.5, zc - 25.5, zc + 25.5))
    return b.cut(*tools)


def _slot_z(xc, yc, z0, h, L, w):
    r = w / 2
    s = box(xc - L / 2 + r, xc + L / 2 - r, yc - r, yc + r, z0, z0 + h)
    c1 = cyl(r, h, (xc - L / 2 + r, yc, z0))
    c2 = cyl(r, h, (xc + L / 2 - r, yc, z0))
    return s.fuse(c1, c2)


def _c_profile_yz(web_y0, inward, h, b, t, z0):
    """C profil (podélník) v rovině YZ: stojina u y=web_y0, pásnice směrem inward (+1/-1)."""
    s = inward
    y0 = web_y0
    pts = [(y0, z0), (y0 + s * b, z0), (y0 + s * b, z0 + t), (y0 + s * t, z0 + t), (y0 + s * t, z0 + h - t),
           (y0 + s * b, z0 + h - t), (y0 + s * b, z0 + h), (y0, z0 + h)]
    if s < 0:
        pts = list(reversed(pts))
    return pts


def _crossmember(x0, y0, y1):
    """Příčník C122x45x4 podél Y, stojina u x0, pásnice k +x."""
    h, b, t, z0 = CM_H, CM_B, CM_T, CM_Z0
    pts = [(x0, z0), (x0 + b, z0), (x0 + b, z0 + t), (x0 + t, z0 + t), (x0 + t, z0 + h - t), (x0 + b, z0 + h - t),
           (x0 + b, z0 + h), (x0, z0 + h)]
    f = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(x, y0, z) for x, z in pts], close=True))
    return cq.Solid.extrudeLinear(f, cq.Vector(0, y1 - y0, 0))


def opening_cut_and_frame(G, op, y0k):
    """Pro otvor op v podélné nebo čelní stěně vrací (výřez plechu, rám z jeklů nebo None)."""
    nm, wall, u0, u1, z0, z1, kind = op
    z_bot_rail = BOT_RAIL_H
    w_l = w_r = FR_W
    w_t = 160.0 if (u1 - u0) > 2000 else (100.0 if (u1 - u0) > 1200 else FR_W)
    w_b = 0.0 if z0 <= z_bot_rail + 10 else FR_W
    zb = max(z0, z_bot_rail) if w_b == 0 else z0
    if wall in ("S", "N"):
        yo = 0.0 if wall == "S" else 2 * G.W   # vnější líc
        s = 1 if wall == "S" else -1
        ya, yb = (yo - s * 2, yo + s * (G.SIDE_IN + 2))
        cutter = box(u0 - w_l, u1 + w_r, ya, yb, zb - w_b, z1 + w_t)
        # rám: jekl 80 (v rovině stěny) x 40 (hloubka), od líce +3 do +43
        d0, d1 = yo + s * 3.0, yo + s * G.SIDE_IN
        outer = box(u0 - w_l, u1 + w_r, d0, d1, zb - w_b, z1 + w_t)
        inner = box(u0, u1, d0 - s, d1 + s, zb - (1 if w_b == 0 else 0), z1)
        frame = outer.cut(inner)
        # dutiny jeklů
        hol = []
        dy0, dy1 = sorted((d0 + s * FR_T, d1 - s * FR_T))
        hol.append(box(u0 - w_l + FR_T, u0 - FR_T, dy0, dy1, zb - w_b + FR_T, z1 + w_t - FR_T))
        hol.append(box(u1 + FR_T, u1 + w_r - FR_T, dy0, dy1, zb - w_b + FR_T, z1 + w_t - FR_T))
        hol.append(box(u0 + FR_T, u1 - FR_T, dy0, dy1, z1 + FR_T, z1 + w_t - FR_T))
        if w_b:
            hol.append(box(u0 + FR_T, u1 - FR_T, dy0, dy1, zb - w_b + FR_T, zb - FR_T))
        frame = frame.cut(*hol)
        return cutter, frame
    # čelo východ (E)
    xo = G.L
    cutter = box(xo + 2, xo - G.END_IN - 2, u0 - w_l, u1 + w_r, z0 - w_b, z1 + w_t)
    d0, d1 = xo - 32.0, xo - G.END_IN
    outer = box(d1, d0, u0 - w_l, u1 + w_r, z0 - w_b, z1 + w_t)
    inner = box(d1 - 1, d0 + 1, u0, u1, z0, z1)
    frame = outer.cut(inner)
    hol = [box(d1 + FR_T, d0 - FR_T, u0 - w_l + FR_T, u0 - FR_T, z0 - w_b + FR_T, z1 + w_t - FR_T),
           box(d1 + FR_T, d0 - FR_T, u1 + FR_T, u1 + w_r - FR_T, z0 - w_b + FR_T, z1 + w_t - FR_T),
           box(d1 + FR_T, d0 - FR_T, u0 + FR_T, u1 - FR_T, z1 + FR_T, z1 + w_t - FR_T),
           box(d1 + FR_T, d0 - FR_T, u0 + FR_T, u1 - FR_T, z0 - w_b + FR_T, z0 - FR_T)]
    return cutter, frame.cut(*hol)


def build_container(h, G, k, pen):
    """Jeden kontejner k ('K1'/'K2')."""
    L, W = G.L, G.W
    y0 = G.Y0[k]
    sub = f"Kontejner_{k}"
    col = "corten_k1" if k == "K1" else "corten_k2"
    mat = "Corten A (SPA-H)"
    S = f"{sub}/Ram"

    # ---------- rohové odlitky
    cx, cy, cz = CAST
    for ex, xx, ox in (("Z", 0.0, -1), ("V", L - cx, +1)):
        for sy, yy, oy in (("J", y0, -1), ("S", y0 + W - cy, +1)):
            for vz, zz, top in (("D", 0.0, False), ("H", G.H - cz, True)):
                h.add(f"{k}_ODLITEK_{ex}{sy}_{vz}", _casting(xx, yy, zz, ox, oy, top), S, "cast", "purchased",
                      "ISO 1161", "lité ocel SCW49")
    # ---------- rohové sloupky
    for sy, ya, yb in (("J", y0, y0 + REAR_POST_Y), ("S", y0 + W - REAR_POST_Y, y0 + W)):
        p = box(0, REAR_POST_X, ya, yb, cz, G.H - cz).cut(
            box(POST_T, REAR_POST_X - POST_T, ya + POST_T, yb - POST_T, cz - 1, G.H - cz + 1))
        h.add(f"{k}_SLOUPEK_Z{sy}", p, S, col, "custom", "lis 6 mm + U 12", "SM50")
    for sy, ya, yb in (("J", y0, y0 + FRONT_POST_Y), ("S", y0 + W - FRONT_POST_Y, y0 + W)):
        p = box(L - FRONT_POST_X, L, ya, yb, cz, G.H - cz).cut(
            box(L - FRONT_POST_X + POST_T, L - POST_T, ya + POST_T, yb - POST_T, cz - 1, G.H - cz + 1))
        h.add(f"{k}_SLOUPEK_V{sy}", p, S, col, "custom", "lis 6 mm", "SM50")
    # ---------- horní podélníky (jekl 60x60x3)
    for sy, yc in (("J", y0 + TOP_RAIL / 2), ("S", y0 + W - TOP_RAIL / 2)):
        r = rect_tube_x(cx, L - cx, yc, Z_TOP_RAIL0 + TOP_RAIL / 2, TOP_RAIL, TOP_RAIL, 3.0)
        h.add(f"{k}_PODELNIK_HORNI_{sy}", r, S, col, "custom", "jekl 60x60x3", "Corten A")
    # ---------- spodní podélníky (C 158x48x4,5)
    for sy, web, inward in (("J", y0, +1), ("S", y0 + W, -1)):
        pts = _c_profile_yz(web, inward, BOT_RAIL_H, BOT_RAIL_B, BOT_RAIL_T, 0.0)
        h.add(f"{k}_PODELNIK_DOLNI_{sy}", prism_yz(pts, cx, L - cx), S, col, "custom", "C 158x48x4,5", "SM50")
    # ---------- čelní prahy a nadpraží
    def hollow(x0, x1, ya, yb, za, zb, t=6.0):
        return box(x0, x1, ya, yb, za, zb).cut(box(x0 + t, x1 - t, ya - 1, yb + 1, za + t, zb - t))
    h.add(f"{k}_PRAH_ZAPAD", hollow(0, REAR_HDR_X, y0 + cy, y0 + W - cy, 0, BOT_RAIL_H), S, col, "custom",
          "dveřní práh, uzavřený profil 4,5", "SM50")
    h.add(f"{k}_NADPRAZI_ZAPAD", hollow(0, REAR_HDR_X, y0 + cy, y0 + W - cy, Z_REAR_HDR0, G.Z_RAIL_TOP), S, col,
          "custom", "dveřní nadpraží 4,5", "SM50")
    h.add(f"{k}_PRAH_VYCHOD", hollow(L - G.END_IN, L, y0 + cy, y0 + W - cy, 0, BOT_RAIL_H, 4.5), S, col, "custom",
          "čelní práh 4,5", "SM50")
    h.add(f"{k}_NADPRAZI_VYCHOD", hollow(L - G.END_IN, L, y0 + cy, y0 + W - cy, G.H - cz, G.Z_RAIL_TOP, 4.0),
          S, col, "custom", "čelní nadpraží 4", "SM50")

    # ---------- příčníky podlahy (instance jednoho dílu)
    P = G.P
    SF = f"{sub}/Podlahovy_rost"
    cm = _crossmember(0.0, y0 + BOT_RAIL_T, y0 + W - BOT_RAIL_T)
    for i, x in enumerate(G.cross_main):
        h.add(f"{k}_PRICNIK_{i + 1:02d}", cm, SF, col, "custom", "C 122x45x4", "Corten A",
              loc=cq.Location(cq.Vector(x, 0, 0)))
    ty0, ty1 = y0 + G.TUN_Y[0], y0 + G.TUN_Y[1]
    cm_a = _crossmember(0.0, y0 + BOT_RAIL_T, ty0)
    cm_b = _crossmember(0.0, ty1, y0 + W - BOT_RAIL_T)
    for i, x in enumerate(G.cross_tun):
        h.add(f"{k}_PRICNIK_TUNEL_J_{i + 1:02d}", cm_a, SF, col, "custom", "C 122x45x4", "Corten A",
              loc=cq.Location(cq.Vector(x, 0, 0)))
        h.add(f"{k}_PRICNIK_TUNEL_S_{i + 1:02d}", cm_b, SF, col, "custom", "C 122x45x4", "Corten A",
              loc=cq.Location(cq.Vector(x, 0, 0)))
    # tunel (husí krk): horní plech + boční plechy, otevřený zespodu
    tz1 = CM_Z0 + CM_H
    tun = box(P.TUN_X0, L - G.END_IN, ty0, ty1, tz1 - 4, tz1)
    tun = tun.fuse(box(P.TUN_X0, L - G.END_IN, ty0, ty0 + 4, 0, tz1 - 4),
                   box(P.TUN_X0, L - G.END_IN, ty1 - 4, ty1, 0, tz1 - 4),
                   box(P.TUN_X0 - 4, P.TUN_X0, ty0, ty1, 0, tz1)).clean()
    h.add(f"{k}_TUNEL", cut_many(tun, pen), SF, col, "custom", "plech 4 mm", "Corten A")

    # ---------- bočnice (vlnitý plech) s výřezy
    SW = f"{sub}/Stene"
    xa, xb = cx, L - cx
    for sy in ("J", "S"):
        if sy == "J":
            yo, s = y0, 1
        else:
            yo, s = y0 + W, -1
        pts = corr_sheet_pts(xa, xb, SIDE_PITCH, SIDE_FO, SIDE_FI, SIDE_D, SIDE_T)
        # (u, w) -> (x, y): y = yo + s*(SIDE_OUT + w)
        f = cq.Face.makeFromWires(cq.Wire.makePolygon(
            [cq.Vector(u, yo + s * (SIDE_OUT + w), BOT_RAIL_H) for u, w in pts], close=True))
        wall = cq.Solid.extrudeLinear(f, cq.Vector(0, 0, Z_TOP_RAIL0 - BOT_RAIL_H))
        cuts, frames = [], []
        outer_wall = ("S" if (k == "K2" and sy == "J") else "N" if (k == "K1" and sy == "S") else None)
        if outer_wall:
            for op in G.openings:
                if op[1] == outer_wall:
                    c, fr = opening_cut_and_frame(G, op, y0)
                    cuts.append(c)
                    frames.append((op[0], fr))
        else:
            # společná stěna: vyříznutá v obytné kuchyni
            cuts.append(box(G.X_ROOMS + G.PT, G.X_LIVING, yo - 10 * s, yo + s * (G.SIDE_IN + 10), BOT_RAIL_H - 1,
                            Z_TOP_RAIL0 + 1))
        wall = cut_many(wall, cuts + pen)
        h.add(f"{k}_BOCNICE_{sy}", wall, SW, col, "custom", "trapéz 36 mm, plech 1,6", mat,
              pieces=True)   # společná stěna: zbytky mezi velkými otvory propojení kontejnerů
        for nm, fr in frames:
            h.add(f"{k}_RAM_{nm}", fr, f"{sub}/Vyztuzeni_otvoru", "steel_dark", "custom", "jekl 80x40x3", "S355")
    # ---------- čelo východ (vlnitý plech)
    ya, yb = y0 + FRONT_POST_Y, y0 + W - FRONT_POST_Y
    pts = corr_sheet_pts(ya, yb, END_PITCH, END_FO, END_FI, END_D, END_T)
    xo = L - 32.0
    f = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(xo - w, u, BOT_RAIL_H) for u, w in pts], close=True))
    endw = cq.Solid.extrudeLinear(f, cq.Vector(0, 0, (G.H - cz) - BOT_RAIL_H))
    cuts, frames = [], []
    for op in G.openings:
        if op[1] == "E" and y0 <= op[2] < y0 + W:
            c, fr = opening_cut_and_frame(G, op, y0)
            cuts.append(c)
            frames.append((op[0], fr))
    endw = cut_many(endw, cuts + pen)
    h.add(f"{k}_CELO_VYCHOD", endw, SW, col, "custom", "trapéz 45,6 mm, plech 1,6", mat)
    for nm, fr in frames:
        h.add(f"{k}_RAM_{nm}", fr, f"{sub}/Vyztuzeni_otvoru", "steel_dark", "custom", "jekl 80x40x3", "S355")
    # ---------- střecha (vlnitý plech 2 mm), rohy vyříznuté u odlitků
    pts = corr_sheet_pts(REAR_HDR_X, L - G.END_IN, ROOF_PITCH, ROOF_FO, ROOF_FI, ROOF_D, ROOF_T)
    f = cq.Face.makeFromWires(cq.Wire.makePolygon(
        [cq.Vector(u, y0 + TOP_RAIL, ROOF_TOP - w) for u, w in pts], close=True))
    roof = cq.Solid.extrudeLinear(f, cq.Vector(0, W - 2 * TOP_RAIL, 0))
    corner = [box(-1, cx + 1, y0 - 1, y0 + cy + 1, 2700, 3000), box(L - cx - 1, L + 1, y0 - 1, y0 + cy + 1, 2700, 3000),
              box(-1, cx + 1, y0 + W - cy - 1, y0 + W + 1, 2700, 3000),
              box(L - cx - 1, L + 1, y0 + W - cy - 1, y0 + W + 1, 2700, 3000)]
    roof = cut_many(roof, corner + pen)
    h.add(f"{k}_STRECHA", roof, f"{sub}/Strecha", col, "custom", "trapéz 20 mm, plech 2,0", mat)


def build_west_infill(h, G, k, pen):
    """Výplň dveřního otvoru (dveře kontejneru odstraněny): dřevěný rám KVH, OSB z obou stran, MW, rám okna."""
    y0 = G.Y0[k]
    sub = f"Kontejner_{k}/Vyplne_cela_zapad"
    ya, yb = y0 + REAR_POST_Y, y0 + G.W - REAR_POST_Y
    za, zb = BOT_RAIL_H, Z_REAR_HDR0
    ops = [op for op in G.openings if op[1] == "W" and y0 <= op[2] < y0 + G.W]
    holes = [box(-5, G.END_IN + 5, op[2], op[3], op[4], op[5]) for op in ops]
    OSB = 15.0
    # OSB vnější a vnitřní
    o1 = cut_many(box(0, OSB, ya, yb, za, zb), holes + pen)
    o2 = cut_many(box(G.END_IN - OSB, G.END_IN, ya, yb, za, zb), holes + pen)
    h.add(f"{k}_VYPLN_OSB_VNEJSI", o1, sub, "osb", "custom", "OSB/3 15", "OSB/3")
    h.add(f"{k}_VYPLN_OSB_VNITRNI", o2, sub, "osb", "custom", "OSB/3 15", "OSB/3")
    # rám: práh, věnec, sloupky á 600 + kolem otvoru
    d0, d1 = OSB, G.END_IN - OSB
    S = 60.0
    studs = [box(d0, d1, ya, yb, za, za + S), box(d0, d1, ya, yb, zb - S, zb),
             box(d0, d1, ya, ya + S, za + S, zb - S), box(d0, d1, yb - S, yb, za + S, zb - S)]
    for op in ops:
        u0, u1, z0, z1 = op[2], op[3], op[4], op[5]
        studs += [box(d0, d1, u0 - S, u0, za + S, zb - S), box(d0, d1, u1, u1 + S, za + S, zb - S),
                  box(d0, d1, u0, u1, z1, z1 + S), box(d0, d1, u0, u1, z0 - S, z0)]
    frame = fuse_all(studs)
    h.add(f"{k}_VYPLN_RAM", frame, sub, "kvh", "custom", "KVH 60x50", "C24")
    # MW výplň = obrys mínus rám a otvory
    mw = box(d0, d1, ya, yb, za, zb).cut(frame)
    mw = cut_many(mw, holes + pen)
    h.add(f"{k}_VYPLN_MW", mw, sub, "mw", "other", "MW 50", "minerální vata", pieces=True)


def build_reinforcement(h, G, pen):
    """Průvlak nad otevřenými společnými stěnami + sloupky, nadpraží HS portálu je v rámu otvoru."""
    W = G.W
    sub = "Vyztuzeni"
    x0, x1 = G.X_ROOMS + G.PT, G.X_LIVING
    zb = Z_TOP_RAIL0 - 200
    pr = rect_tube_x(x0, x1, W, zb + 100, 100, 200, 6.0)
    h.add("PRUVLAK_RHS200x100", pr, sub, "steel_dark", "custom", "RHS 200x100x6", "S355")
    for i, xs in enumerate((x0, x1 - 100)):
        c = rect_tube_z(BOT_RAIL_H + 12, zb, xs + 50, W, 100, 100, 5.0)
        h.add(f"SLOUPEK_PRUVLAKU_{i + 1}", c, sub, "steel_dark", "custom", "SHS 100x100x5", "S355")
        h.add(f"PATNI_PLECH_SLOUPKU_{i + 1}", box(xs, xs + 100, W - 100, W + 100, BOT_RAIL_H, BOT_RAIL_H + 12),
              sub, "steel_dark", "custom", "P12 100x200", "S355")
    # spojení K1–K2 nahoře: průběžná pásovina přivařená přes oba horní podélníky (nese i střední pozednici),
    # na vnějších podélnících kotevní pásoviny pro pozednice
    L = G.L
    c = CAST[0]
    h.add("SPOJKA_K1K2_PASOVINA", box(c, L - c, W - 100, W + 100, G.Z_RAIL_TOP, G.Z_RAIL_TOP + 8), sub,
          "steel_dark", "custom", "FL 200x8", "S355")
    h.add("KOTEVNI_PASOVINA_JIH", box(c, L - c, 0, 60, G.Z_RAIL_TOP, G.Z_RAIL_TOP + 8), sub, "steel_dark", "custom",
          "FL 60x8", "S355")
    h.add("KOTEVNI_PASOVINA_SEVER", box(c, L - c, 2 * W - 60, 2 * W, G.Z_RAIL_TOP, G.Z_RAIL_TOP + 8), sub,
          "steel_dark", "custom", "FL 60x8", "S355")


def build_foundation(h, G):
    """Zemní vruty Ø76 s hlavou, roznášecí deska pod odlitky / podélníky."""
    sub = "Zaklady"
    W, L = G.W, G.L
    zg = G.Z_GROUND
    xs = [125.0, L * 0.25, L * 0.5, L * 0.75, L - 125.0]
    ys = [CAST[1] / 2, W, 2 * W - CAST[1] / 2]
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            nm = f"ZEMNI_VRUT_{i + 1}{j + 1}"
            if j == 1:
                pw = 360.0 if i in (0, len(xs) - 1) else 200.0
            else:
                pw = 200.0
            # deska pod kontejnerem
            ya, yb = (y - pw / 2, y + pw / 2) if j == 1 else ((0.0, 200.0) if j == 0 else (2 * W - 200.0, 2 * W))
            y = (ya + yb) / 2 if j != 1 else y
            G.screw_xy = getattr(G, "screw_xy", []) + [(x, y)]
            G.sup_cut.append(box(x - 130, x + 130, ya - 5, yb + 5, -300, 1))
            h.add(f"{nm}_DESKA", box(x - 125, x + 125, ya, yb, -20, 0), sub,
                  "galv", "custom", "P20 250x200", "S235 Zn")
            # stavitelná hlava (závitová tyč M30 + U profil)
            h.add(f"{nm}_HLAVA", tube2((x, y, -260), (x, y, -20), 60, 8), sub, "galv", "custom", "trubka 60x8", "S235 Zn")
            h.add(f"{nm}_PRIRUBA", box(x - 100, x + 100, y - 100, y + 100, -280, -260), sub, "galv", "custom",
                  "P20 200x200", "S235 Zn")
            # vrut: trubka Ø76 + kužel
            body = tube2((x, y, -1600), (x, y, -280), 76, 4)
            tip = cq.Solid.makeCone(38, 2, 300, cq.Vector(x, y, -1600), cq.Vector(0, 0, -1))
            h.add(nm, body.fuse(tip), sub, "galv", "purchased", "zemní vrut 76x1600", "S235 Zn")
