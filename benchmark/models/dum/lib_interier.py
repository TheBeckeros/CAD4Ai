"""Interiér: vnitřní obklad obvodových stěn (V1/V3 rošt + SVD, V2 PUR + předstěna CW50 + SDK), podhledy,
SDK příčky CW75 s dveřmi, nášlapné vrstvy, ostění a vnitřní parapety, obklad stoupačky, podhled kolem průvlaku.
"""
import cadquery as cq

from lib_common import box, cut_many, corrugation, cyl, V, fuse_all
import lib_kontejner as K
from lib_obalka import window_depth, face_box, steel_d
from lib_klima import roof_under, ceiling_laths

BAT_W = 50.0          # šířka latě roštu (svisle)
BAT_STEP = 600.0      # rozteč vodorovných latí


def _wall_spans(G):
    """Vnitřní plochy obvodových a společných stěn: (jméno, osa, poloha líce oceli, směr do místnosti, u0, u1, k)."""
    W, L = G.W, G.L
    XR, XL, T = G.X_ROOMS, G.X_LIVING, G.PT
    xi0, xi1 = G.XI
    out = []
    out.append(("K2_JIH", "y", G.SIDE_IN, +1, xi0, xi1))
    out.append(("K1_SEVER", "y", 2 * W - G.SIDE_IN, -1, xi0, xi1))
    # společné stěny (mimo obytnou kuchyni)
    out.append(("K2_STRED_ZAPAD", "y", W - G.SIDE_IN, -1, xi0, XR))
    out.append(("K2_STRED_VYCHOD", "y", W - G.SIDE_IN, -1, XL, xi1))
    out.append(("K1_STRED_ZAPAD", "y", W + G.SIDE_IN, +1, xi0, XR))
    out.append(("K1_STRED_VYCHOD", "y", W + G.SIDE_IN, +1, XL, xi1))
    for k in ("K2", "K1"):
        yi = G.YI[k]
        out.append((f"{k}_ZAPAD", "x", G.END_IN, +1, yi[0], yi[1]))
        out.append((f"{k}_VYCHOD", "x", L - G.END_IN, -1, yi[0], yi[1]))
    return out


def _layer(axis, c0, s, d0, d1, u0, u1, z0, z1):
    """Vrstva rovnoběžná se stěnou: líc oceli c0, směr do místnosti s, hloubka d0..d1 od líce oceli."""
    a, b = c0 + s * d0, c0 + s * d1
    if axis == "y":
        return box(u0, u1, a, b, z0, z1)
    return box(a, b, u0, u1, z0, z1)


def _open_cuts(G, axis, c0, s, u0, u1):
    """Výřezy otvorů obálky, které leží v této stěně (podle roviny)."""
    out = []
    for op in G.openings:
        nm, f, a0, a1, z0, z1, kind = op
        if axis == "y" and f in ("S", "N"):
            yo = 0.0 if f == "S" else 2 * G.W
            if abs((c0 - s * G.SIDE_IN) - yo) < 1 and a1 > u0 and a0 < u1:
                out.append(box(a0, a1, c0 - 300, c0 + 300, z0, z1))
        if axis == "x" and f in ("W", "E"):
            xo = 0.0 if f == "W" else G.L
            if abs((c0 - s * G.END_IN) - xo) < 1 and a1 > u0 and a0 < u1:
                out.append(box(c0 - 300, c0 + 300, a0, a1, z0, z1))
    return out


def build_linings(h, G):
    P = G.P
    pen = G.pen
    z0, z1 = G.ZF, G.ZCEIL
    for nm, axis, c0, s, u0, u1 in _wall_spans(G):
        sub = f"Interier/Obklad_sten/{nm}"
        ocut = _open_cuts(G, axis, c0, s, u0, u1)
        if G.ext:
            # vodorovné latě 30x50 á 600 (na vnitřních vlnách), SVD 12,5
            z = z0 + 40
            i = 0
            while z + BAT_W < z1 - 10:
                i += 1
                b = _layer(axis, c0, s, 0, P.LIN_BATTEN, u0, u1, z, z + BAT_W)
                b = cut_many(b, ocut + pen)
                if b.Volume() > 100:
                    h.add(f"ROST_{nm}_{i:02d}", b, sub, "kvh", "custom", "lať 30x50", "SM C24", pieces=True)
                z += BAT_STEP
            b = _layer(axis, c0, s, 0, P.LIN_BATTEN, u0, u1, z1 - BAT_W, z1)
            h.add(f"ROST_{nm}_HORNI", cut_many(b, ocut + pen), sub, "kvh", "custom", "lať 30x50", "SM C24", pieces=True)
            sv = _layer(axis, c0, s, P.LIN_BATTEN, P.LIN_BATTEN + P.LIN_BOARD, u0, u1, z0, z1)
            sv = cut_many(sv, ocut + pen)
            h.add(f"SVD_{nm}", sv, sub, "svd", "custom", "sádrovláknitá deska 12,5", "SVD (Fermacell)")
        else:
            # V2: PUR (v prolisu je zvlášť) 80 + předstěna CW50 s MW + SDK
            pur = _layer(axis, c0, s, 0, P.V2_PUR, u0, u1, K.BOT_RAIL_H + 2, K.Z_TOP_RAIL0 - 2)
            pur = cut_many(pur, ocut + pen)
            h.add(f"PUR_{nm}", pur, sub, "pur", "other", f"stříkaná PUR uzavřené buňky {P.V2_PUR:.0f}",
                  "PUR λ 0,024")
            d0 = P.V2_PUR
            studs = []
            u = u0 + 25
            while u < u1 - 25:
                studs.append(u)
                u += 625
            studs.append(u1 - 25)
            prof = []
            for j, uu in enumerate(studs):
                st = _layer(axis, c0, s, d0, d0 + P.V2_CW, uu - 25, uu + 25, z0, z1)
                st = cut_many(st, ocut + pen)
                prof.append(st)
                h.add(f"CW50_{nm}_{j + 1:02d}", st, sub, "galv", "purchased", "CW 50", "ocel Zn", pieces=True)
            mw = _layer(axis, c0, s, d0, d0 + P.V2_CW, u0, u1, z0, z1)
            mw = cut_many(mw, ocut + pen + prof)
            h.add(f"MW_PREDSTENA_{nm}", mw, sub, "mw", "other", "MW 50 (po polích mezi CW)", "minerální vata",
                  pieces=True)
            sd = _layer(axis, c0, s, d0 + P.V2_CW, d0 + P.V2_CW + P.LIN_BOARD, u0, u1, z0, z1)
            h.add(f"SDK_{nm}", cut_many(sd, ocut + pen), sub, "sdk", "custom", "SDK 12,5", "sádrokarton")


def build_v2_corr(h, G):
    """V2: PUR ve vnitřních vlnách bočnic a pod střechou (vč. 120 mm vrstvy pod střechou)."""
    P = G.P
    pen = G.pen
    W, L = G.W, G.L
    for k in ("K2", "K1"):
        y0 = G.Y0[k]
        for sy, yo, s in (("J", y0, 1), ("S", y0 + W, -1)):
            xa, xb = K.CAST[0], L - K.CAST[0]
            if k == "K2" and sy == "S" or k == "K1" and sy == "J":
                # společné stěny: v obytné kuchyni vyříznuto
                pass
            outer = corrugation(xa, xb, K.SIDE_PITCH, K.SIDE_FO, K.SIDE_FI, K.SIDE_D)
            inner = [(u, w + K.SIDE_T) for u, w in outer]
            dd = G.SIDE_IN - K.SIDE_OUT + 0.0      # po vnitřní rovinu roštu
            pts = [(xa, dd)] + inner + [(xb, dd)]
            face = cq.Face.makeFromWires(cq.Wire.makePolygon(
                [V(u, yo + s * (K.SIDE_OUT + w), K.BOT_RAIL_H) for u, w in pts], close=True))
            sol = cq.Solid.extrudeLinear(face, V(0, 0, K.Z_TOP_RAIL0 - K.BOT_RAIL_H))
            cuts = []
            for op in G.openings:
                if (k == "K2" and sy == "J" and op[1] == "S") or (k == "K1" and sy == "S" and op[1] == "N"):
                    c, _ = K.opening_cut_and_frame(G, op, 0)
                    cuts.append(c)
            if (k == "K2" and sy == "S") or (k == "K1" and sy == "J"):
                cuts.append(box(G.X_ROOMS + G.PT, G.X_LIVING, yo - 60, yo + 60, 0, 3000))
            sol = cut_many(sol, cuts + pen)
            h.add(f"{k}_PUR_PROLIS_{sy}", sol, f"Interier/PUR/{k}", "pur", "other", "PUR v prolisu", "PUR",
                  pieces=True)   # přerušená otvorem
        # strop: PUR ve vlnách + 120
        pts = corrugation(K.REAR_HDR_X, L - G.END_IN, K.ROOF_PITCH, K.ROOF_FO, K.ROOF_FI, K.ROOF_D)
        inner = [(u, w + K.ROOF_T) for u, w in pts]
        dd = K.ROOF_D + K.ROOF_T
        pp = [(K.REAR_HDR_X, dd + 0.2)] + inner + [(L - G.END_IN, dd + 0.2)]
        f = cq.Face.makeFromWires(cq.Wire.makePolygon([V(u, y0 + K.TOP_RAIL, K.ROOF_TOP - w) for u, w in pp],
                                                      close=True))
        sol = cq.Solid.extrudeLinear(f, V(0, W - 2 * K.TOP_RAIL, 0))
        cx, cy = K.CAST[0], K.CAST[1]
        corner = [box(xx - 1, xx + cx + 1, yy - 1, yy + cy + 1, 2700, 3000) for xx in (0.0, L - cx)
                  for yy in (y0, y0 + W - cy)]
        sol = cut_many(sol, corner + pen)
        h.add(f"{k}_PUR_PROLIS_STROP", sol, f"Interier/PUR/{k}", "pur", "other", "PUR ve vlnách střechy", "PUR")


def _rooms_ceiling(G):
    """Plochy podhledu (x0, x1, y0, y1, z_spodní, název): běžný podhled + snížené + mimo kastlík průvlaku."""
    r = G.rooms
    out = []
    for nm in ("POKOJ_A", "POKOJ_B", "LOZNICE"):
        x0, x1, y0, y1 = r[nm]
        out.append((nm, x0, x1, y0, y1, G.ZCEIL, False))
    x0, x1, y0, y1 = r["OBYTNA_KUCHYNE"]
    out.append(("OBYTNA_KUCHYNE_JIH", x0, x1, y0, G.soffit[2], G.ZCEIL, False))
    out.append(("OBYTNA_KUCHYNE_SEVER", x0, x1, G.soffit[3], y1, G.ZCEIL, False))
    for nm in ("ZADVERI_TECHNIKA", "KOUPELNA_WC"):
        x0, x1, y0, y1 = r[nm]
        out.append((nm, x0, x1, y0, y1, G.ZCEIL_LOW, True))
    return out


def build_ceilings(h, G):
    P = G.P
    pen = G.pen
    for nm, x0, x1, y0, y1, zc, low in _rooms_ceiling(G):
        sub = f"Interier/Podhledy/{nm}"
        if not low and G.ext:
            # latě 30x50 podél y á 400 pod střešním plechem, SVD
            for i, x in enumerate(ceiling_laths(G, x0, x1), 1):
                b = box(x - 25, x + 25, y0, y1, G.ZC - P.LIN_BATTEN, G.ZC)
                b = cut_many(b, pen)
                h.add(f"ROST_STROP_{nm}_{i:02d}", b, sub, "kvh", "custom", "lať 30x50", "SM C24")
            s = box(x0, x1, y0, y1, zc, zc + P.LIN_BOARD)
            h.add(f"SVD_STROP_{nm}", cut_many(s, pen), sub, "svd", "custom", "SDK 12,5 kladený příčně, latě á 460 (max. 500)",
                  "sádrokarton", pieces=True)   # desky mezi prostupy kanálů z kastlíku
        elif not low:
            s = box(x0, x1, y0, y1, zc, zc + P.LIN_BOARD)
            h.add(f"SDK_STROP_{nm}", cut_many(s, pen), sub, "sdk", "custom", "SDK 12,5 na PUR", "sádrokarton")
        else:
            # snížený podhled: CD profily á 400 na závěsech + SDK (koupelna impregnovaný)
            x = x0 + 30
            i = 0
            while x < x1 - 30:
                i += 1
                b = box(x - 30, x + 30, y0, y1, zc + P.LIN_BOARD, zc + P.LIN_BOARD + 27)
                h.add(f"CD_PODHLED_{nm}_{i:02d}", cut_many(b, pen), sub, "galv", "purchased", "CD 60/27", "ocel Zn",
                      pieces=True)   # přerušený prostupem: každý kus visí na svých závěsech
                done = []
                for j, yy in enumerate((y0 + 300, (y0 + y1) / 2, y1 - 300)):
                    rk = G.rek
                    if rk.x0 - 20 < x < rk.x1 + 20 and rk.y0 - 20 < yy < rk.y1 + 20:
                        continue
                    if abs(x - G.stack.x) < 90 and abs(yy - G.stack.y) < 90:
                        continue
                    # B1: závěs se rozvody neřeže – posune se podél CD profilu mimo trasu
                    hz = None
                    for dx, dy in [(dx_, dy_) for dy_ in [0] + [s_ * k * 60 for k in range(1, 30) for s_ in (1, -1)]
                                   for dx_ in (0, 15, -15)]:   # ±15: závěs pořád na profilu CD 60
                        y2 = yy + dy
                        if not (y0 + 100 < y2 < y1 - 100) or any(abs(y2 - q) < 250 for q in done):
                            continue
                        ztop_h = roof_under(G, x + dx, 15) if G.ext else G.ZCEIL
                        if rk.x0 - 20 < x < rk.x1 + 20 and rk.y0 - 20 < y2 < rk.y1 + 20:
                            continue
                        c = box(x + dx - 15, x + dx + 15, y2 - 15, y2 + 15, zc + P.LIN_BOARD + 27, ztop_h)
                        t_ = box(x + dx - 15, x + dx + 15, y2 - 15, y2 + 15, zc + P.LIN_BOARD, ztop_h)   # i CD pod ním celý
                        if abs(cut_many(t_, pen).Volume() - t_.Volume()) < 0.01:
                            hz = c
                            break
                    if hz is not None:
                        done.append(y2)
                        h.add(f"ZAVES_PODHLED_{nm}_{i:02d}_{j + 1}", hz, sub, "galv", "purchased",
                              "noniový závěs", "ocel Zn")
                    elif len(done) < 2:
                        print(f"!!! ZAVES_PODHLED_{nm}_{i:02d}_{j + 1}: žádná poloha mimo rozvody")
                x += 400
            col = "sdk_h" if "KOUPELNA" in nm else "sdk"
            s = box(x0, x1, y0, y1, zc, zc + P.LIN_BOARD)
            h.add(f"SDK_PODHLED_{nm}", cut_many(s, pen + G.hatch_cut), sub, col, "custom",
                  "SDK 12,5 (H2 v koupelně)", "sádrokarton")
    # kastlík kolem průvlaku a rozvodů VZT v obytné kuchyni
    x0, x1, ya, yb, zb = G.soffit
    sub = "Interier/Podhledy/KASTLIK_PRUVLAK"
    s = box(x0, x1, ya, yb, zb - P.LIN_BOARD, zb)
    W = G.W
    cols = [box(xs - 0.5, xs + 100.5, W - 50.5, W + 50.5, 0, 3000) for xs in (G.X_ROOMS + G.PT, G.X_LIVING - 100)]
    h.add("SDK_KASTLIK_DNO", cut_many(s, pen + cols), sub, "sdk", "custom", "SDK 12,5", "sádrokarton")
    for nm, y_a, y_b in (("JIH", ya, ya + P.LIN_BOARD), ("SEVER", yb - P.LIN_BOARD, yb)):
        s = box(x0, x1, y_a, y_b, zb, G.ZCEIL + P.LIN_BOARD)
        h.add(f"SDK_KASTLIK_{nm}", cut_many(s, pen), sub, "sdk", "custom", "SDK 12,5", "sádrokarton")
    # nosné UD/CD kastlíku
    for nm, y_a in (("JIH", ya + P.LIN_BOARD), ("SEVER", yb - P.LIN_BOARD - 27)):
        s = box(x0, x1, y_a, y_a + 27, zb, zb + 60)
        h.add(f"CD_KASTLIK_{nm}", cut_many(s, pen), sub, "galv", "purchased", "UD 28/27", "ocel Zn", pieces=True)


def build_partitions(h, G):
    P = G.P
    pen = G.pen
    T = G.PT
    zb, zt = G.Z_OSB1, G.ZC if G.ext else G.ZCEIL + P.LIN_BOARD
    for nm, x0, y0, y1, dkey in G.partitions:
        sub = f"Interier/Pricky/{nm}"
        dx, dy0, dy1, k, odir = G.doors_int[dkey]
        dz1 = G.ZF + P.DOOR_RO_H
        door = box(x0 - 1, x0 + T + 1, dy0, dy1, zb - 1, dz1)
        # UW dole a nahoře
        for pn, za, zz in (("UW_DOLE", zb, zb + 40), ("UW_HORE", zt - 40, zt)):
            s = box(x0 + 12.5, x0 + T - 12.5, y0, y1, za, zz)
            if pn == "UW_DOLE":
                s = s.cut(door)
            h.add(f"PRICKA_{nm}_{pn}", cut_many(s, pen), sub, "galv", "purchased", "UW 75", "ocel Zn",
                  pieces=True)   # UW dole přerušený dveřmi
        # CW sloupky á 625, UA u dveří, překlad
        ys = []
        y = y0 + 25
        while y < y1 - 25:
            ys.append(y)
            y += 625
        ys.append(y1 - 25)
        ys = [yy for yy in ys if not (dy0 - 60 < yy < dy1 + 60)]
        ys += [dy0 - 25, dy1 + 25]
        studs = []
        for j, yy in enumerate(sorted(ys)):
            s = box(x0 + 12.5, x0 + T - 12.5, yy - 25, yy + 25, zb + 40, zt - 40)
            s = cut_many(s, pen)
            studs.append(s)
            ua = abs(yy - dy0 + 25) < 1 or abs(yy - dy1 - 25) < 1
            h.add(f"PRICKA_{nm}_{'UA' if ua else 'CW'}_{j + 1:02d}", s, sub, "galv", "purchased",
                  "UA 75" if ua else "CW 75", "ocel Zn", pieces=True)   # přerušený plochým kanálem: kusy drží UW
        lin = box(x0 + 12.5, x0 + T - 12.5, dy0, dy1, dz1, dz1 + 40)
        studs.append(lin)
        h.add(f"PRICKA_{nm}_PREKLAD", cut_many(lin, pen), sub, "galv", "purchased", "UW 75 překlad", "ocel Zn")
        # MW po polích mezi profily (menší booleany, rychlé i s prostupy)
        edges = sorted([y0] + [yy - 25 for yy in ys] + [yy + 25 for yy in ys] + [y1])
        bays = []
        for i in range(0, len(edges) - 1, 2):
            a, b_ = edges[i], edges[i + 1]
            if b_ - a > 5:
                bays.append((a, b_))
        pieces = []
        for a, b_ in bays:
            if a >= dy0 - 1 and b_ <= dy1 + 1:
                pieces.append(box(x0 + 12.5, x0 + T - 12.5, a, b_, dz1 + 40, zt - 40))
            else:
                pieces.append(box(x0 + 12.5, x0 + T - 12.5, a, b_, zb + 40, zt - 40))
        # po řezu prostupy zahodit třísky (< 20 cm3), MW se do nich nedává
        pieces = [so for pc in pieces for so in cut_many(pc, pen).Solids() if so.Volume() > 20000]
        h.add(f"PRICKA_{nm}_MW", cq.Compound.makeCompound(pieces), sub, "mw", "other", "MW 60 akustická",
              "minerální vata", pieces=True)
        for side, a, b in (("Z", x0, x0 + 12.5), ("V", x0 + T - 12.5, x0 + T)):
            wet = (nm == "KOUPELNA" and side == "V")
            s = box(a, b, y0, y1, zb, zt).cut(door)
            s = cut_many(s, pen + G.box_cut)
            h.add(f"PRICKA_{nm}_SDK_{side}", s, sub, "sdk_h" if wet else "sdk", "custom",
                  "SDK H2 12,5" if wet else "SDK 12,5", "sádrokarton")
        _int_door(h, G, nm, x0, dy0, dy1, odir)


def _int_door(h, G, nm, x0, dy0, dy1, odir):
    """Obložková zárubeň, křídlo 800/1970 (40 mm), klika, 2 závěsy. odir -1 = otvírá se k -x."""
    P = G.P
    T = G.PT
    sub = f"Interier/Dvere/{nm}"
    zf = G.ZF
    dz1 = zf + P.DOOR_RO_H
    fw = 18.0                     # tloušťka obložky
    ob = 60.0                     # šířka obložky (líc) přes příčku
    # obložka: vlys (rovnoběžný s ostěním) + lemy přes SDK na obou stranách
    a0, a1 = dy0, dy1
    parts = [box(x0, x0 + T, a0, a0 + fw, zf, dz1), box(x0, x0 + T, a1 - fw, a1, zf, dz1),
             box(x0, x0 + T, a0, a1, dz1 - fw, dz1)]
    for xs in (x0 - 10, x0 + T):
        parts += [box(xs, xs + 10, a0 - ob, a0 + fw, zf, dz1 + ob), box(xs, xs + 10, a1 - fw, a1 + ob, zf, dz1 + ob),
                  box(xs, xs + 10, a0 - ob, a1 + ob, dz1 - fw, dz1 + ob)]
    z = fuse_all(parts)
    h.add(f"DV_{nm}_ZARUBEN", z, sub, "furn_white", "purchased", "obložková zárubeň 900/2100", "MDF fólie")
    # křídlo v otvoru, lícuje se stranou, kam se otvírá
    lt = 40.0
    lx = (x0, x0 + lt) if odir < 0 else (x0 + T - lt, x0 + T)
    la0, la1 = a0 + fw + 2, a1 - fw - 2
    kz = zf + 1050
    spindle = box(lx[0], lx[1], la1 - 91.5, la1 - 83.5, kz - 4, kz + 4)     # čtyřhran 8 mm kliky skrz křídlo
    leaf = box(*lx, la0, la1, zf + 8, dz1 - fw - 2).cut(spindle)
    h.add(f"DV_{nm}_KRIDLO", leaf, sub, "furn_white", "purchased", "dveřní křídlo 80P plné", "DTD + fólie")
    k1 = box(lx[0] - 60, lx[0], la1 - 100, la1 - 75, kz - 10, kz + 10)
    k2 = box(lx[1], lx[1] + 60, la1 - 100, la1 - 75, kz - 10, kz + 10)
    h.add(f"DV_{nm}_KLIKA", k1.fuse(spindle, k2).clean(), sub, "chrome", "purchased", "klika s rozetou", "nerez")
    pins = []
    for j, zp in enumerate((zf + 250, dz1 - 300)):
        px = lx[0] - 6 if odir < 0 else lx[1] + 6
        p = cyl(6, 100, (px, la0 + 8, zp)).fuse(box(px - 6, px + 6, a0 + fw, la0 + 8, zp, zp + 100)).clean()
        pins.append(f"DV_{nm}_ZAVES_{j + 1}")
        h.add(pins[-1], p, sub, "chrome", "purchased", "závěs dveří", "ocel Ni")
    h.motion[f"DV_{nm}_KRIDLO"] = {"motion": {"type": "hinge", "with": [f"DV_{nm}_KLIKA"], "pin": pins[0]}}


def build_floors(h, G):
    P = G.P
    pen = G.pen
    sub = "Interier/Podlahy"
    for nm, (x0, x1, y0, y1) in G.rooms.items():
        cuts = list(pen)
        col, std, mat = "vinyl", "vinyl click 6 (s podložkou)", "vinyl"
        if nm == "KOUPELNA_WC":
            col, std, mat = "tile", "dlažba 6 + hydroizolační stěrka", "keramika"
        if nm == "OBYTNA_KUCHYNE":
            W = G.W
            cuts.append(box(x0 - 1, x1 + 1, W - 49, W + 49, 0, 300))   # spoj kontejnerů (přechodová lišta)
            cuts += [box(xs, xs + 100, W - 100, W + 100, 0, 300) for xs in (G.X_ROOMS + G.PT, G.X_LIVING - 100)]
        s = cut_many(box(x0, x1, y0, y1, G.Z_OSB1, G.ZF), cuts + G.floor_cut)
        h.add(f"PODLAHA_{nm}", s, sub, col, "custom", std, mat, pieces=True)   # obytná kuchyně: 2 pole (spoj kontejnerů)
    # podlahy pod dveřmi (v tloušťce příčky)
    for nm, x0, y0, y1, dkey in G.partitions:
        dx, dy0, dy1, k, odir = G.doors_int[dkey]
        h.add(f"PODLAHA_PRAH_{nm}", box(x0, x0 + G.PT, dy0 + 18, dy1 - 18, G.Z_OSB1, G.ZF), sub, "vinyl", "custom",
              "vinyl v dveřích", "vinyl")
    W = G.W
    x0, x1 = G.X_ROOMS + G.PT + 100, G.X_LIVING - 100
    h.add("PRECHODOVA_LISTA_K1K2", box(x0, x1, W - 49, W + 49, 158, 161), sub, "alu", "purchased",
          "přechodový profil Al 100 nad spojem kontejnerů", "Al")


def build_reveals(h, G):
    """Vnitřní ostění (SVD 12,5) a vnitřní parapety (25 mm) oken a dveří."""
    P = G.P
    for op in G.openings:
        nm, f, u0, u1, z0, z1, kind = op
        sub = f"Okna/{nm}"
        di, do = window_depth(G, f)
        inner = (G.SIDE_IN if f in ("S", "N") else G.END_IN) + G.LIN    # líc místnosti od roviny fasády (dovnitř)
        da, db = -inner, di
        t = P.LIN_BOARD
        zr = z0 + 25 if kind in ("ok", "fix", "tilt") else max(z0, K.BOT_RAIL_H + 0.5)
        parts = [("OSTENI_VNITRNI_L", face_box(G, f, u0, u0 + t, da, db, zr, z1)),
                 ("OSTENI_VNITRNI_P", face_box(G, f, u1 - t, u1, da, db, zr, z1)),
                 ("OSTENI_VNITRNI_HORNI", face_box(G, f, u0 + t, u1 - t, da, db, z1 - t, z1))]
        for pn, s in parts:
            h.add(f"{nm}_{pn}", s, sub, "svd", "custom", "SVD 12,5", "SVD")
        if kind in ("ok", "fix", "tilt"):
            s = face_box(G, f, u0, u1, da - 30, db, z0, z0 + 25)
            h.add(f"{nm}_PARAPET_VNITRNI", s, sub, "white", "purchased", "vnitřní parapet 25", "kompaktní deska")


def casting_cutters(G):
    cx, cy, cz = K.CAST
    out = []
    for k in ("K2", "K1"):
        y0 = G.Y0[k]
        for xx in (0.0, G.L - cx):
            for yy in (y0, y0 + G.W - cy):
                out.append(box(xx - 1, xx + cx + 1, yy - 1, yy + cy + 1, G.H - cz - 1, G.H + 1))
    out.append(box(-1, K.REAR_HDR_X + 1, -1, 2 * G.W + 1, K.Z_REAR_HDR0 - 1, G.H))
    return out


def build_stack_box(h, G):
    """SDK obklad stoupačky v rohu zádveří."""
    sx, sy = G.stack.x, G.stack.y
    x0, x1 = sx - 90, G.X_TECH
    y0, y1 = sy - 90, G.YI["K1"][1]
    zb, zt = G.ZF, G.ZCEIL_LOW
    sub = "Interier/Sachta_stoupacky"
    s1 = box(x0, x0 + 12.5, y0, y1, zb, zt)
    s2 = box(x0 + 12.5, x1, y0, y0 + 12.5, zb, zt)
    h.add("SACHTA_SDK", cut_many(s1.fuse(s2).clean(), G.pen), sub, "sdk", "custom", "SDK 12,5 + MW akustická", "SDK")
    # revizní dvířka na čele šachty do zádveří (bok šachty zakrývá pračka), pod sifonem pračky, k čisticí tvarovce
    h.add("SACHTA_REVIZNI_DVIRKA", box(x0 + 10, x1 - 10, y0 - 2, y0, zb + 300, zb + 500), sub, "white", "purchased",
          "revizní dvířka 150x200 s rámečkem", "Al")


def _rek_hatch(G):
    """Revizní otvor 300 x 600 v podhledu zádveří pod rekuperací (výměna filtrů): mezi CD profily (á 400)."""
    G.rek_hatch = None
    for nm, x0, x1, y0, y1, zc, low in _rooms_ceiling(G):
        if nm != "ZADVERI_TECHNIKA":
            continue
        rk = G.rek
        cds = [x0 + 30 + 400 * i for i in range(20) if x0 + 30 + 400 * i < x1 - 30]
        xf = rk.x1 - 150                      # filtry u východního čela jednotky
        for a, b in zip(cds, cds[1:]):
            if a < xf < b:
                hx0, hx1 = a + 30 + 10, b - 30 - 10
                hx0 = max(hx0, (hx0 + hx1) / 2 - 150)
                hx1 = min(hx1, hx0 + 300)
                hy0, hy1 = max(rk.y0, y0 + 20), min(rk.y1, y1 - 20, G.YI["K1"][1] - 60)   # mimo vodu k pračce
                G.rek_hatch = (hx0, hx1, hy0, hy1, zc)
                G.hatch_cut = G.hatch_cut + [box(hx0, hx1, hy0, hy1, zc - 1, zc + G.P.LIN_BOARD + 1)]


def _rek_hatch_parts(h, G):
    if not G.rek_hatch:
        return
    hx0, hx1, hy0, hy1, zc = G.rek_hatch
    t = G.P.LIN_BOARD
    sub = "Interier/Podhledy/ZADVERI_TECHNIKA"
    ring = box(hx0, hx1, hy0, hy1, zc, zc + t).cut(box(hx0 + 15, hx1 - 15, hy0 + 15, hy1 - 15, zc - 1, zc + t + 1))
    h.add("PODHLED_REVIZNI_RAMECEK", ring, sub, "white", "purchased", "rámeček revizního otvoru 300x600 Al", "Al")
    h.add("PODHLED_REVIZNI_DVIRKA", box(hx0 + 15, hx1 - 15, hy0 + 15, hy1 - 15, zc, zc + t), sub, "sdk", "purchased",
          "revizní dvířka do podhledu s SDK vložkou (filtry rekuperace)", "Al + SDK")
    h.motion["PODHLED_REVIZNI_DVIRKA"] = {"motion": {"type": "hinge", "axis": "Y",
                                                     "origin": [hx0 + 15, (hy0 + hy1) / 2, zc], "range": [0, 90]}}


def build(h, G):
    P = G.P
    W = G.W
    G.pen = G.pen + casting_cutters(G)
    G.box_cut = []
    G.hatch_cut = []
    if not hasattr(G, "floor_cut"):
        G.floor_cut = []
    if not G.ext:
        build_v2_corr(h, G)
    build_linings(h, G)
    build_partitions(h, G)
    _rek_hatch(G)
    build_ceilings(h, G)
    _rek_hatch_parts(h, G)
    build_floors(h, G)
    build_reveals(h, G)
    build_stack_box(h, G)
