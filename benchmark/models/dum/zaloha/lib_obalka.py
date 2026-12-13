"""Obálka domu: podlaha zespodu (všechny varianty), stěny V1 / V2 / V3, pultová střecha, okna, dveře, HS portál.

Stěny se popisují v rovinách fasád: S (y = 0, ven -y), N (y = 2W, ven +y), W (x = 0, ven -x), E (x = L, ven +x).
d = vzdálenost od roviny fasády směrem ven, u = souřadnice podél stěny (x u S/N, y u W/E).
Rohy: podélné stěny (S/N) vrstvy [d0, d1] přesahují přes roh na u ∈ [-d1, L + d1], čela (W/E) mají u ∈ [-d0, 2W + d0].
"""
import math

import cadquery as cq

from lib_common import (box, cut_many, corrugation, prism_yz, prism_xz, cyl, tube2, fuse_all, compound, route, V)
import lib_kontejner as K

FACES = ("S", "N", "W", "E")


# ---------------------------------------------------------------- geometrie rovin fasád

def face_box(G, f, u0, u1, d0, d1, z0, z1):
    L, W2 = G.L, 2 * G.W
    if f == "S":
        return box(u0, u1, -d1, -d0, z0, z1)
    if f == "N":
        return box(u0, u1, W2 + d0, W2 + d1, z0, z1)
    if f == "W":
        return box(-d1, -d0, u0, u1, z0, z1)
    return box(L + d0, L + d1, u0, u1, z0, z1)


def face_slab(G, f, u0, u1, d0, d1, zb, top_off=0.0):
    """Vrstva od zb nahoru po spodní líc krokví (minus top_off), u0..u1, d0..d1."""
    zr = G.z_raft
    L, W2 = G.L, 2 * G.W
    if f in ("S", "N"):
        if f == "S":
            ya, yb = -d1, -d0
        else:
            ya, yb = W2 + d0, W2 + d1
        pts = [(ya, zb), (yb, zb), (yb, zr(yb) - top_off), (ya, zr(ya) - top_off)]
        return prism_yz(pts, u0, u1)
    pts = [(u0, zb), (u1, zb), (u1, zr(u1) - top_off), (u0, zr(u0) - top_off)]
    xa, xb = (-d1, -d0) if f == "W" else (L + d0, L + d1)
    return prism_yz(pts, xa, xb)


def face_span(G, f, d0, d1):
    if f in ("S", "N"):
        return -d1, G.L + d1
    return -d0, 2 * G.W + d0


def face_point(G, f, u, d, z):
    L, W2 = G.L, 2 * G.W
    if f == "S":
        return (u, -d, z)
    if f == "N":
        return (u, W2 + d, z)
    if f == "W":
        return (-d, u, z)
    return (L + d, u, z)


def openings_on(G, f):
    return [op for op in G.openings if op[1] == f]


def open_cutters(G, f, d0=-60.0, d1=600.0, grow=0.0):
    return [face_box(G, f, op[2] - grow, op[3] + grow, d0, d1, op[4] - grow, op[5] + grow) for op in openings_on(G, f)]


def steel_d(G, f):
    """Poloha vnějšího líce nosné stěny (vlna / OSB) vůči rovině fasády (záporné = uvnitř)."""
    return {"S": -K.SIDE_OUT, "N": -K.SIDE_OUT, "E": -32.0, "W": 0.0}[f]


# ---------------------------------------------------------------- podlaha (všechny varianty)

def build_floor(h, G):
    P = G.P
    W, L = G.W, G.L
    pen = G.pen + G.sup_cut
    for k in ("K2", "K1"):
        y0 = G.Y0[k]
        sub = f"Obalka/Podlaha_{k}"
        # nová OSB nosná podlaha (desky 2500 x ~1170, původní překližka odstraněna)
        xa, xb = K.REAR_HDR_X, L - G.END_IN
        ya, yb = y0 + K.BOT_RAIL_B, y0 + W - K.BOT_RAIL_B
        ym = (ya + yb) / 2
        n = 0
        x = xa
        while x < xb - 1:
            x2 = min(x + 2500, xb)
            for yy0, yy1 in ((ya, ym), (ym, yb)):
                n += 1
                s = cut_many(box(x, x2, yy0, yy1, G.Z_OSB0, G.Z_OSB1), pen + _column_plates(G) + _posts(G, k))
                h.add(f"{k}_PODLAHA_OSB_{n:02d}", s, sub, "osb", "custom", f"OSB/3 {P.FLOOR_OSB} P+D", "OSB/3")
            x = x2
        # MW mezi příčníky (jeden díl na kontejner: obrys mínus příčníky, tunel, odlitky)
        # MW až na PIR: pod příčníky (10 mm) jen mezi spodními pásnicemi podélníků
        mw = box(xa, xb, y0 + K.BOT_RAIL_T, y0 + W - K.BOT_RAIL_T, K.CM_Z0, K.CM_Z0 + K.CM_H).fuse(
            box(xa, xb, y0 + K.BOT_RAIL_B, y0 + W - K.BOT_RAIL_B, 0.0, K.CM_Z0 + 1)).clean()
        tools = [box(x0 - 0.01, x0 + G.CM_W, y0, y0 + W, 0, 200) for x0 in G.cross_main + G.cross_tun]
        ty0, ty1 = y0 + G.TUN_Y[0], y0 + G.TUN_Y[1]
        tools.append(box(P.TUN_X0 - 4, L, ty0, ty1, -1, 200))
        cx, cy, cz = K.CAST
        for xx in (0.0, L - cx):
            for yy in (y0, y0 + W - cy):
                tools.append(box(xx - 1, xx + cx + 1, yy - 1, yy + cy + 1, -1, cz + 1))
        mw = cut_many(mw.cut(*tools), pen + _posts(G, k))
        h.add(f"{k}_PODLAHA_MW", mw, sub, "mw", "other", "MW 120 mezi příčníky (po polích)", "minerální vata λ 0,035",
              pieces=True)
        tun = cut_many(box(P.TUN_X0, L - G.END_IN, ty0 + 4, ty1 - 4, 0, K.CM_Z0 + K.CM_H - 4), pen)
        h.add(f"{k}_PODLAHA_MW_TUNEL", tun, sub, "mw", "other", "MW 120 v tunelu", "minerální vata")
        # PIR pod příčníky (desky 1200 x šířka kontejneru)
        z0, z1 = -P.FLOOR_PIR, 0.0
        nf = int((L - 800) // 1200)            # celé desky uprostřed, dvě stejné krajní (žádný úzký proužek)
        ends = (L - nf * 1200) / 2
        xs_ = [0.0] + [ends + i * 1200 for i in range(nf + 1)] + [L]
        for n, (x, x2) in enumerate(zip(xs_, xs_[1:]), 1):
            s = cut_many(box(x, x2, y0, y0 + W, z0, z1), pen)
            h.add(f"{k}_PODLAHA_PIR_{n:02d}", s, sub, "pir", "other", f"PIR Al {P.FLOOR_PIR}", "PIR λ 0,022")
        # CETRIS zespodu
        x, n = 0.0, 0
        while x < L - 1:
            x2 = min(x + 1250, L)
            n += 1
            s = cut_many(box(x, x2, y0, y0 + W, z0 - P.FLOOR_CETRIS, z0), pen)
            h.add(f"{k}_PODLAHA_CETRIS_{n:02d}", s, sub, "cetris", "custom", f"CETRIS {P.FLOOR_CETRIS}",
                  "cementotřísková deska")
            x = x2


def build_screw_pockets(h, G):
    """Kapsy v podlahové izolaci kolem hlav zemních vrutů: po rektifikaci vyplněné PIR a zakryté víčkem z CETRIS."""
    for i, b in enumerate(G.sup_cut):
        bb = b.BoundingBox()
        xa, xb, ya, yb = bb.xmin, bb.xmax, max(bb.ymin, 0.0), min(bb.ymax, 2 * G.W)
        xc, yc = (xa + xb) / 2, G.screw_xy[i][1]
        z0, z1 = G.Z_FLOOR_BOT, -G.P.FLOOR_PIR
        n = f"{i // 3 + 1}{i % 3 + 1}"
        clip = box(0, G.L, 0, 2 * G.W, -400, 100)
        head = cyl(30.0, 400, (xc, yc, -300))
        h.add(f"ZEMNI_VRUT_{n}_UCPAVKA_PIR", box(xa, xb, ya, yb, z1, -20).cut(head).intersect(clip), "Zaklady", "pir", "other",
              "PIR výřez + PUR pěna kolem hlavy vrutu", "PIR")
        h.add(f"ZEMNI_VRUT_{n}_VICKO", box(xa, xb, ya, yb, z0, z1).cut(head).intersect(clip), "Zaklady", "cetris", "other",
              "víčko CETRIS 12 dělené, tmelené", "cementotřísková deska")


def _posts(G, k):
    y0, W, L = G.Y0[k], G.W, G.L
    out = []
    for ya, yb in ((y0, y0 + K.FRONT_POST_Y), (y0 + W - K.FRONT_POST_Y, y0 + W)):
        out.append(box(L - K.FRONT_POST_X - 0.5, L, ya - 0.5, yb + 0.5, K.CAST[2], 2800))
    for ya, yb in ((y0, y0 + K.REAR_POST_Y), (y0 + W - K.REAR_POST_Y, y0 + W)):
        out.append(box(0, K.REAR_POST_X + 0.5, ya - 0.5, yb + 0.5, K.CAST[2], 2800))
    return out


def _column_plates(G):
    W = G.W
    x0, x1 = G.X_ROOMS + G.PT, G.X_LIVING
    return [box(xs, xs + 100, W - 100, W + 100, K.BOT_RAIL_H - 1, K.BOT_RAIL_H + 12) for xs in (x0, x1 - 100)]


# ---------------------------------------------------------------- stěny: výplň prolisu (V1, V3)

def build_corr_fill(h, G, mat_name, col):
    """Izolace ve vnějších vlnách bočnic a východních čel (V1, V3)."""
    W, L = G.W, G.L
    pen = G.pen
    for k, f, yo, s in (("K2", "S", 0.0, 1), ("K1", "N", 2 * W, -1)):
        xa, xb = K.CAST[0], L - K.CAST[0]
        outer = corrugation(xa, xb, K.SIDE_PITCH, K.SIDE_FO, K.SIDE_FI, K.SIDE_D)
        pts = [(xa, -K.SIDE_OUT)] + outer + [(xb, -K.SIDE_OUT)]
        face = cq.Face.makeFromWires(cq.Wire.makePolygon(
            [V(u, yo + s * (K.SIDE_OUT + w), K.BOT_RAIL_H) for u, w in pts], close=True))
        sol = cq.Solid.extrudeLinear(face, V(0, 0, K.Z_TOP_RAIL0 - K.BOT_RAIL_H))
        cuts = []
        for op in openings_on(G, f):
            c, _ = K.opening_cut_and_frame(G, op, 0)
            cuts.append(c)
        sol = cut_many(sol, cuts + pen + G.cons_cut.get(f, []) + G.anchor_cut.get(f, []))
        h.add(f"{k}_PROLIS_{mat_name}_{f}", sol, f"Obalka/Steny_{f}", col, "other", f"{mat_name} v prolisu 36",
              mat_name)
    for k in ("K2", "K1"):
        y0 = G.Y0[k]
        ya, yb = y0 + K.FRONT_POST_Y, y0 + W - K.FRONT_POST_Y
        outer = corrugation(ya, yb, K.END_PITCH, K.END_FO, K.END_FI, K.END_D)
        pts = [(ya, -32.0)] + outer + [(yb, -32.0)]  # w=-32 = rovina x = L
        face = cq.Face.makeFromWires(cq.Wire.makePolygon([V(L - 32.0 - w, u, K.BOT_RAIL_H) for u, w in pts],
                                                         close=True))
        sol = cq.Solid.extrudeLinear(face, V(0, 0, G.H - K.CAST[2] - K.BOT_RAIL_H))
        cuts = []
        for op in openings_on(G, "E"):
            if y0 <= op[2] < y0 + W:
                c, _ = K.opening_cut_and_frame(G, op, y0)
                cuts.append(c)
        sol = cut_many(sol, cuts + pen + G.cons_cut.get("E", []) + G.anchor_cut.get("E", []))
        h.add(f"{k}_PROLIS_{mat_name}_E", sol, "Obalka/Steny_E", col, "other", f"{mat_name} v prolisu 45", mat_name)


# ---------------------------------------------------------------- V1: MW 200 + konzoly + latě + modřínový obklad

def _cons_grid(G, f):
    """Polohy (u, z) konzol fasády: na vnějších vlnách, mimo otvory."""
    P = G.P
    if f in ("S", "N"):
        u0, u1 = K.CAST[0] + 60, G.L - K.CAST[0] - 60
        crest = [K.CAST[0] + K.SIDE_FO / 2 + i * K.SIDE_PITCH for i in range(60)]
    else:
        u0, u1 = 250.0, 2 * G.W - 250.0
        if f == "E":
            crest = []
            for y0 in (0.0, G.W):
                crest += [y0 + K.FRONT_POST_Y + K.END_FO / 2 + i * K.END_PITCH for i in range(15)
                          if y0 + K.FRONT_POST_Y + K.END_FO / 2 + i * K.END_PITCH < y0 + G.W - K.FRONT_POST_Y - 30]
        else:
            crest = None
    G.crest = getattr(G, "crest", {})
    G.crest[f] = sorted(crest) if crest else None
    cols = []
    if crest:
        # konzoly jen na vrcholech vln (rozteč 278): vybrat co nejvzdálenější vrchol, ale nejvýš CONS_PITCH_X
        # (dřív zaokrouhlení střídalo 556 / 834 mm -> rozteč latí 834 mm, pro obklad 22 mm max. ~625)
        cr = sorted(c for c in crest if u0 - 150 <= c <= u1 + 150)
        cols = [min(cr, key=lambda c: abs(c - u0))]
        while True:
            nxt = [c for c in cr if cols[-1] + 200 < c <= cols[-1] + P.CONS_PITCH_X]
            if not nxt:
                break
            cols.append(max(nxt))
    else:
        u = u0
        while u <= u1:
            if not cols or abs(u - cols[-1]) > 200:
                cols.append(u)
            u += P.CONS_PITCH_X
    rows = []
    z = 450.0
    while z + 60 < K.Z_TOP_RAIL0 - 20:
        rows.append(z)
        z += P.CONS_PITCH_Z
    if f in ("W", "E"):
        rows = [r for r in rows if r + 60 < 2740]
    pts = []
    for c in cols:
        for r in rows:
            ok = True
            for op in openings_on(G, f):
                if op[2] - 130 < c < op[3] + 130 and op[4] - 130 < r + 30 < op[5] + 130:
                    ok = False
            if f == "W" and (abs(c - G.W) < 120 or c < 80 or c > 2 * G.W - 80):
                ok = False
            if f == "E" and abs(c - G.W) < 150:
                ok = False
            if ok:
                pts.append((c, r))
    return cols, pts


def _console(G, f, u, z, d_end):
    """Tepelně oddělená konzola: podložka 5 + základna 60x80x4 + stojina 3 mm až k lati."""
    sd = steel_d(G, f)
    pad = face_box(G, f, u - 30, u + 30, sd, sd + 5, z, z + 80)
    base = face_box(G, f, u - 30, u + 33, sd + 5, sd + 9, z, z + 80)
    web = face_box(G, f, u + 30, u + 33, sd + 9, d_end, z + 10, z + 70)
    return pad, base.fuse(web).clean()


def lath_pieces(G, f, u):
    """Kusy svislé latě v místě u: [(z0, z1)] mezi otvory, od spodku obálky po krokve."""
    zb = G.Z_FLOOR_BOT
    if f in ("S", "N"):
        zt = G.z_raft(-201.0 if f == "S" else 2 * G.W + 201.0) - 20
    else:
        zt = G.z_raft(u) - 20
    out = [(zb, zt)]
    for op in openings_on(G, f):
        if op[2] - 30 < u < op[3] + 30:
            nx = []
            for a, b in out:
                if op[4] > a:
                    nx.append((a, min(b, op[4])))
                if op[5] < b:
                    nx.append((max(a, op[5]), b))
            out = nx
    return [(a, b) for a, b in out if b - a > 60]


def _extra_consoles(G, f, bats, held, d_foil, d_bat):
    """Doplňkové konzoly: podklad je to, co je v daném místě opravdu pod nimi – vrchol vlny, rám otvoru, spodní nebo
    horní podélník, rohový sloupek. Vrací (popis, konzola, podložka, u latě, z)."""
    W2, L = 2 * G.W, G.L
    cr = G.crest.get(f)
    sd = steel_d(G, f)
    taken = {u: list(v) for u, v in held.items()}
    used = [(u, z) for u, v in held.items() for z in v]
    if f in ("S", "N"):
        used += [(x, 2880.0) for x in anchor_xs(G)]           # příložky pozednic na horním podélníku
    ops = openings_on(G, f)
    u_lo, u_hi = (K.CAST[0], L - K.CAST[0]) if f in ("S", "N") else (K.CAST[1], W2 - K.CAST[1])
    out = []

    def clash(c, z, hz):
        return any(abs(c - a) < 72 and abs(z - b) < hz / 2 + 42 for a, b in used) or any(
            a - 1 < c - 30 and c - 30 < b + 1 or a - 1 < c + 30 < b + 1 for a, b in
            [(op[2] - 41, op[2] - 9) for op in ops if min(abs(z - op[4] - 230), abs(z - op[5] + 230)) < hz / 2 + 32]
            + [(op[3] + 9, op[3] + 41) for op in ops if min(abs(z - op[4] - 230), abs(z - op[5] + 230)) < hz / 2 + 32])

    def supports(u):
        """Kandidáti (c = poloha základny, z střed, d0 podkladu, výška)."""
        c_ = []
        rail_lo, rail_hi = (79.0, 2860.0)
        uu = min(max(u, u_lo + 40), u_hi - 40)
        if abs(uu - u) < 250 and u_lo <= u <= u_hi:
            c_.append((uu, rail_lo, 0.0, 80.0))
            c_.append((uu, rail_hi if f in ("S", "N") else 2815.0, 0.0, 50.0 if f in ("S", "N") else 70.0))
        for op in ops:                                   # nadpraží a parapet: rám otvoru z jeklu (líc 3 mm pod podélníkem)
            if op[2] - 30 < u < op[3] + 30 and f in ("S", "N", "E"):
                d_fr = -3.0 if f in ("S", "N") else -32.0
                cc = min(max(u, op[2] + 40), op[3] - 40)
                c_.append((cc, op[5] + 42.0, d_fr, 70.0))
                if op[4] > 300:
                    c_.append((cc, op[4] - 41.0, d_fr, 70.0))
            if op[2] - 30 < u < op[3] + 30 and f == "W":
                cc = min(max(u, op[2] + 40), op[3] - 40)
                c_.append((cc, op[5] + 42.0, 0.0, 70.0))
                c_.append((cc, op[4] - 42.0, 0.0, 70.0))
        for z in (490.0, 940.0, 1390.0, 1840.0, 2290.0, 2640.0):
            if u < u_lo or u > u_hi:                     # roh: rohový sloupek (plech 6 mm, líc v rovině fasády)
                lim = 43.0 if f in ("W", "E") else 178.0
                cc = (lim / 2 if f in ("W", "E") else 45.0)
                zz = z + (110.0 if f in ("W", "E") else 0.0)   # ramena obou fasád v rohu nad sebou, ne skrz sebe
                if zz < 2700:
                    c_.append((cc if u < u_lo else (W2 if f in ("W", "E") else L) - cc, zz, 0.0, 80.0))
            elif f == "W":
                c_.append((u, z, 0.0, 80.0))
            else:
                near = [c for c in cr if abs(c - u) < 300]
                for c in sorted(near, key=lambda c: abs(c - u))[:2]:
                    if all(not (op[2] - 112 < c < op[3] + 112 and op[4] - 112 < z < op[5] + (192 if op[3] - op[2] > 2000
                                                                                              else 132)) for op in ops):
                        c_.append((c, z, sd, 80.0))
        return c_

    for u in bats:
        for a, b in lath_pieces(G, f, u):
            have = [z for z in taken.get(u, []) if a < z < b]
            need = 1 if b - a < 400 and a < G.Z_FLOOR_BOT + 1 else (2 if b - a < 1900 else 3)   # spodek drží i zakládací L
            cand = [c for c in supports(u) if a + 25 < c[1] < b - 25]
            while len(have) < need and cand:
                def score(c):
                    sp = min([abs(c[1] - z) for z in have] + [abs(c[1] - (a + 150)) if not have else 9e9])
                    return (-min(sp, 900) if have else sp) + 1.2 * abs(c[0] - u)
                c = min(cand, key=score)
                cand.remove(c)
                cu, z, d0, hz = c
                if any(abs(z - q) < 100 for q in have) or clash(cu, z, hz):
                    continue
                z0, z1 = z - hz / 2, z + hz / 2
                w = 20.0 if (f in ("W", "E") and (u < u_lo or u > u_hi)) else 30.0
                pad = face_box(G, f, cu - w, cu + w, d0, d0 + 5, z0, z1)
                base = face_box(G, f, cu - w, cu + w, d0 + 5, d0 + 9, z0, z1)
                zi0, zi1 = z0 + 10, z1 - 10
                if abs(cu - u) < 1:                      # přímá konzola: stojina vedle latě
                    r_ = any(u < op[2] < u + 60 and op[4] < z < op[5] for op in ops)      # otvor vpravo -> stojina vlevo
                    ww = (cu - w - 3, cu - w) if r_ else (cu + w, cu + w + 3)
                    web = face_box(G, f, *ww, d0 + 5, d_bat - 10, zi0, zi1)
                    st = base.fuse(web).clean()
                    nm_ = "konzola fasády s tepelnou zarážkou"
                else:                                    # rameno: úhelník za latí, stojina u základny
                    s_ = 1 if u > cu else -1
                    wu = (cu + s_ * (w - 4), cu + s_ * w)
                    t = 4.0
                    web = face_box(G, f, min(wu), max(wu), d0 + 8, d_foil - t, zi0, zi1)
                    ue = u + s_ * 25
                    if u < u_lo or u > u_hi:             # v rohu jen po hranu latě druhé fasády
                        hi_ = L if f in ("S", "N") else W2
                        ue = max(ue, -(d_foil - 1)) if s_ < 0 else min(ue, hi_ + d_foil - 1)
                    arm = face_box(G, f, min(wu[0], ue), max(wu[0], ue), d_foil - t, d_foil, zi0, zi1)
                    rib = face_box(G, f, min(wu[0], ue), max(wu[0], ue), d_foil - 40, d_foil - t + 0.5,
                                   zi0, zi0 + t)
                    st = base.fuse(web, arm, rib).clean()
                    nm_ = "konzola s úhelníkovým ramenem 40x50x4 (lať u otvoru / v rohu)"
                have.append(z)
                used.append((cu, z))
                out.append((nm_, st, pad, u, z))
            if len(have) < min(need, 2):
                print(f"!!! LAT_FASADA_{f} u = {u:.0f}, kus z {a:.0f}..{b:.0f}: jen {len(have)} konzol")
    return out


def _board_joints(G, f, bats, row):
    """Spoje prken na latích: délky max. ~4,4 m, sousední řady vystřídané."""
    ok = [u for u in bats if not any(op[2] - 60 < u < op[3] + 60 for op in openings_on(G, f))]
    ok = [u for u in ok if 1200 < u < (G.L if f in ("S", "N") else 2 * G.W) - 1200]
    if f in ("W", "E") or not ok:
        return []
    tg = ((3500.0, 7900.0), (4600.0, 8900.0), (2300.0, 5700.0, 9700.0))[row % 3]
    return sorted({min(ok, key=lambda u: abs(u - t)) for t in tg})


def build_wall_v1(h, G):
    P = G.P
    pen = G.pen
    zb = G.Z_FLOOR_BOT
    d_mw = P.V1_MW
    d_foil = d_mw + 1.0
    d_bat = d_foil + P.V1_GAP
    d_cl = d_bat + P.V1_CLAD
    plates = G.plate_solids
    G.cons_cut = {}
    for f in FACES:
        sub = f"Obalka/Steny_{f}"
        cols, grid = _cons_grid(G, f)
        # polohy latí (u sloupců konzol, na krajích, po stranách otvorů) – předem, ať mají krajní latě konzoly
        bat_u = sorted(set([c for c in cols]))
        ua, ub = face_span(G, f, d_foil, d_bat)
        bat_u = [ua + 30] + [c for c in bat_u if ua + 100 < c < ub - 100] + [ub - 30]
        op_laths = []
        for op in openings_on(G, f):   # latě po stranách otvorů
            op_laths += [op[2] - 30 - 2, op[3] + 30 + 2]
        # lať u otvoru, která by ležela hned vedle latě ve sloupci konzol, ji nahradí (drží ji stojiny těch konzol)
        near = {ul: c for ul in op_laths for c in cols if abs((ul - 30) - (c + 33)) < 1.5}
        bat_u = [c for c in bat_u if c not in near.values()] + op_laths
        bats = []
        for u in sorted(bat_u):
            if any(abs(u - b) < 62 for b in bats):
                continue
            bats.append(u)
        cons = []
        n_c = 0
        for i, (u, z) in enumerate(grid):
            pad, st = _console(G, f, u, z, d_foil + P.V1_GAP - 10)
            cons.append(pad.fuse(st))
            n_c += 1
            h.add(f"KONZOLA_{f}_{n_c:03d}", st, f"{sub}/Konzoly", "galv", "purchased",
                  "konzola fasády s tepelnou zarážkou", "Al / nerez")
            h.add(f"KONZOLA_{f}_{n_c:03d}_PODLOZKA", pad, f"{sub}/Konzoly", "black", "purchased",
                  "termoizolační podložka 5", "PA/EPDM")
        # každý kus latě (i krátký nad / pod otvorem, u otvoru a v rohu) musí mít aspoň 2 konzoly
        G.lath_u = getattr(G, "lath_u", {})
        G.lath_u[f] = bats
        held = {u: [z + 40 for (c, z) in grid if abs(c - u) < 1] for u in bats}
        for ul, c in near.items():
            held[ul] = [z + 40 for (cc, z) in grid if cc == c]
        for nm_, st, pad, ul, zz in _extra_consoles(G, f, bats, held, d_foil, d_bat):
            cons.append(pad.fuse(st) if pad is not None else st)
            n_c += 1
            h.add(f"KONZOLA_{f}_{n_c:03d}", st, f"{sub}/Konzoly", "galv", "purchased", nm_, "Al / nerez")
            if pad is not None:
                h.add(f"KONZOLA_{f}_{n_c:03d}_PODLOZKA", pad, f"{sub}/Konzoly", "black", "purchased",
                      "termoizolační podložka 5", "PA/EPDM")
        G.cons_cut[f] = cons
    all_cons = [c for v in G.cons_cut.values() for c in v]       # rohové konzoly procházejí vatou obou fasád
    for f in FACES:
        sub = f"Obalka/Steny_{f}"
        bats = G.lath_u[f]
        cons = all_cons
        ocut = open_cutters(G, f)
        # MW ve 2 vrstvách
        for j, (d0, d1) in enumerate(((0.0, d_mw / 2), (d_mw / 2, d_mw))):
            u0, u1 = face_span(G, f, d0, d1)
            s = face_slab(G, f, u0, u1, d0, d1, zb)
            s = cut_many(s, ocut + pen + cons + plates + G.anchor_cut.get(f, []))
            h.add(f"MW_STENA_{f}_{j + 1}", s, sub, "mw", "other", f"fasádní MW {d_mw / 2:.0f}",
                  "minerální vata λ 0,035, A1")
        # difúzní fólie
        u0, u1 = face_span(G, f, d_mw, d_foil)
        s = cut_many(face_slab(G, f, u0, u1, d_mw, d_foil, zb), ocut + pen + cons + plates)
        h.add(f"FOLIE_STENA_{f}", s, sub, "foil", "other", "difúzní fólie UV stabilní", "PP")
        # svislé latě v provětrávané mezeře (polohy spočítané výše)
        for i, u in enumerate(bats):
            s = face_slab(G, f, u - 30, u + 30, d_foil, d_bat, zb, top_off=20.0)
            s = cut_many(s, ocut + pen + plates)
            h.add(f"LAT_FASADA_{f}_{i + 1:02d}", s, f"{sub}/Late", "kvh", "custom", "lať 60x40 SM", "C24",
                  pieces=True)   # přerušená otvorem: každý kus na svých konzolách
        # modřínový obklad: vodorovné desky 22 x 140, mezera 8
        u0, u1 = face_span(G, f, d_bat, d_cl)
        z = zb + 25            # nasávací štěrbina provětrávané mezery 25 mm nad soklem (perforovaný profil)
        n = 0
        boards = []
        zr_min = min(G.z_raft(-d_cl), G.z_raft(2 * G.W + d_cl)) if f in ("W", "E") else None
        while True:
            z2 = z + 140
            if f in ("S", "N"):
                top = G.z_raft(-d_bat if f == "S" else 2 * G.W + d_bat) - 20
            else:
                top = max(G.z_raft(u0), G.z_raft(u1)) - 20
            if z >= top - 10:
                break
            s = face_box(G, f, u0, u1, d_bat, d_cl, z, min(z2, top))
            if f in ("W", "E"):
                s = s.cut(_above_roof_cut(G, f, u0, u1, d_bat - 1, d_cl + 1, 20.0))
            js = [face_box(G, f, u - 1.5, u + 1.5, d_bat - 1, d_cl + 1, z - 1, z2 + 1) for u in _board_joints(G, f, bats, n)]
            s = cut_many(s, ocut + pen + plates + js)
            if s.Volume() > 1000:
                n += 1
                boards.append(s)
            z = z2 + 8
        # C2: prkna jedné stěny = jeden díl (nikdo je nevybírá po kusech), počet řad do výkazu
        h.add(f"OBKLAD_{f}", cq.Compound.makeCompound(boards), f"{sub}/Obklad", "larch", "custom",
              f"modřín 22x140 rhombus, {n} řad, spoje na latích (prkna do 4,4 m)", "modřín sibiřský", pieces=True)
        _reveals(h, G, f, d_mw, d_cl, "larch")
    # rohové lišty (2 desky na každém rohu)
    for nm, (x, y, sx, sy) in {"JZ": (0, 0, -1, -1), "JV": (G.L, 0, 1, -1), "SZ": (0, 2 * G.W, -1, 1),
                               "SV": (G.L, 2 * G.W, 1, 1)}.items():
        d0, d1 = d_bat, d_cl
        top = min(G.z_raft(y + sy * d0), G.z_raft(y + sy * (d1 + 22))) - 21.5
        a = box(x + sx * d0, x + sx * (d1 + 22), y + sy * d1, y + sy * (d1 + 22), zb + 2, top)
        b = box(x + sx * d1, x + sx * (d1 + 22), y + sy * d0, y + sy * d1, zb + 2, top)
        h.add(f"ROHOVA_LISTA_{nm}", a.fuse(b).clean(), "Obalka/Rohy", "larch", "custom", "modřín 22x62", "modřín")


def _above_roof_cut(G, f, u0, u1, d0, d1, off):
    zr = G.z_raft
    pts = [(u0, zr(u0) - off), (u1, zr(u1) - off), (u1, 6000), (u0, 6000)]
    L = G.L
    xa, xb = (-d1, -d0) if f == "W" else (L + d0, L + d1)
    return prism_yz(pts, xa, xb)


def _reveals(h, G, f, d_in, d_out, col):
    """Vnější ostění kolem okna (od rámu okna po líc fasády) a venkovní hliníkový parapet."""
    for op in openings_on(G, f):
        nm, _, u0, u1, z0, z1, kind = op
        di, do = window_depth(G, f)
        fd = di + (160.0 if kind == "hs" else (do - di))
        t = 20.0
        sub = f"Okna/{nm}"
        parts = [("OSTENI_L", face_box(G, f, u0, u0 + t, fd, d_out, z0, z1)),
                 ("OSTENI_P", face_box(G, f, u1 - t, u1, fd, d_out, z0, z1)),
                 ("OSTENI_NADPRAZI", face_box(G, f, u0 + t, u1 - t, fd, d_out, z1 - t, z1))]
        for pn, s in parts:
            h.add(f"{nm}_{pn}", s, sub, col, "custom", "ostění 20", "modřín / fasádní deska")
        if kind in ("ok", "fix", "tilt"):
            s = face_box(G, f, u0 + t, u1 - t, fd, d_out + 40, z0, z0 + 2)
            h.add(f"{nm}_PARAPET_VENKOVNI", s, sub, "zinc", "purchased", "parapet Al 2 mm", "Al lakovaný")


# ---------------------------------------------------------------- V3: dřevěný rám + celulóza + DVD + omítka

def build_wall_v3(h, G):
    P = G.P
    pen = G.pen
    zb = G.Z_FLOOR_BOT
    d_fr = P.V3_FRAME
    d_dvd = d_fr + P.V3_DVD
    d_r = d_dvd + P.V3_RENDER
    plates = G.plate_solids
    G.cons_cut = {}
    for f in FACES:
        sub = f"Obalka/Steny_{f}"
        ocut = open_cutters(G, f)
        u0, u1 = face_span(G, f, 0.0, d_fr)
        # sloupky 60 x 160 á 625 + kolem otvorů + práh a věnec
        studs = []
        u = u0 + 30
        while u < u1 - 30:
            studs.append(u)
            u += 625
        studs.append(u1 - 30)
        for op in openings_on(G, f):
            studs += [op[2] - 30, op[3] + 30]
        studs = sorted(studs)
        clean = []
        for s_ in studs:
            if clean and abs(s_ - clean[-1]) < 61:
                continue
            clean.append(s_)
        frame_parts = []
        ocut_fr = [face_box(G, f, op[2], op[3], -60, 600, op[4] - 60, op[5] + 60) for op in openings_on(G, f)]
        for i, u in enumerate(clean):
            s = face_slab(G, f, u - 30, u + 30, 0.0, d_fr, zb + 60, top_off=60.0)
            s = cut_many(s, ocut_fr + pen + plates)
            frame_parts.append(s)
            h.add(f"V3_SLOUPEK_{f}_{i + 1:02d}", s, f"{sub}/Ram", "kvh", "custom", "KVH 60x160", "C24",
                  pieces=True)   # nad / pod otvorem: krátké sloupky na překladu a parapetním trámku
        sb = face_box(G, f, u0, u1, 0.0, d_fr, zb, zb + 60)
        sb = cut_many(sb, pen)
        h.add(f"V3_PRAH_{f}", sb, f"{sub}/Ram", "kvh", "custom", "KVH 60x160", "C24")
        top = face_slab(G, f, u0, u1, 0.0, d_fr, zb, 0.0).cut(face_slab(G, f, u0 - 1, u1 + 1, -1, d_fr + 1, zb - 1,
                                                                        top_off=60.0))
        top = cut_many(top, pen + plates)
        h.add(f"V3_VENEC_{f}", top, f"{sub}/Ram", "kvh", "custom", "KVH 60x160 (šikmý řez)", "C24",
              pieces=True)   # štít: věnec každého kontejneru zvlášť (přerušený spojovací pásovinou)
        frame_parts += [sb, top]
        for op in openings_on(G, f):   # překlad a parapetní práh v rámu
            frame_parts.append(face_box(G, f, op[2], op[3], 0.0, d_fr, op[5], op[5] + 60))
            if op[4] > zb + 200:
                frame_parts.append(face_box(G, f, op[2], op[3], 0.0, d_fr, op[4] - 60, op[4]))
            h.add(f"V3_PREKLAD_{op[0]}", face_box(G, f, op[2], op[3], 0.0, d_fr, op[5], op[5] + 60), f"{sub}/Ram",
                  "kvh", "custom", "KVH 60x160", "C24")
            if op[4] > zb + 200:
                h.add(f"V3_PARAPET_RAM_{op[0]}", face_box(G, f, op[2], op[3], 0.0, d_fr, op[4] - 60, op[4]),
                      f"{sub}/Ram", "kvh", "custom", "KVH 60x160", "C24")
        # celulóza = obrys mínus rám
        cel = face_slab(G, f, u0, u1, 0.0, d_fr, zb)
        cel = cut_many(cel, ocut + pen + plates + frame_parts + G.anchor_cut.get(f, []))
        h.add(f"CELULOZA_STENA_{f}", cel, sub, "celuloza", "other", "foukaná celulóza 160 (po polích)",
              "celulóza λ 0,039", pieces=True)
        # DVD 60 a omítka
        for nm, (d0, d1), col, m in (("DVD", (d_fr, d_dvd), "dvd", "dřevovláknitá deska λ 0,042"),
                                     ("OMITKA", (d_dvd, d_r), "render", "silikonová omítka na DVD")):
            ua, ub = face_span(G, f, d0, d1)
            s = face_slab(G, f, ua, ub, d0, d1, zb, top_off=20.0)
            s = cut_many(s, ocut + pen + plates)
            h.add(f"{nm}_STENA_{f}", s, sub, col, "other", f"{nm} {d1 - d0:.0f}", m)
        _reveals(h, G, f, d_fr, d_r, "render")


# ---------------------------------------------------------------- V2: kontejner zvenku natřený, jen sokl + parapety

def build_wall_v2(h, G):
    G.cons_cut = {}
    for f in FACES:
        for op in openings_on(G, f):
            nm, _, u0, u1, z0, z1, kind = op
            if kind in ("ok", "fix", "tilt"):
                s = face_box(G, f, u0, u1, 52, 52 + 60, z0, z0 + 2)
                h.add(f"{nm}_PARAPET_VENKOVNI", s, f"Okna/{nm}", "zinc", "purchased", "parapet Al 2 mm", "Al")


# ---------------------------------------------------------------- střecha

def plates(G):
    """Pozednice (KVH 100 široké) na kotevních pásovinách, horní líc ve sklonu střechy."""
    W2 = 2 * G.W
    out = {}
    for nm, ya, yb in (("JIH", 0.0, 100.0), ("STRED", G.W - 50, G.W + 50), ("SEVER", W2 - 100, W2)):
        pts = [(ya, G.Z_PLATE0), (yb, G.Z_PLATE0), (yb, G.z_raft(yb)), (ya, G.z_raft(ya))]
        out[nm] = prism_yz(pts, G.ROOF_X0 + 50, G.ROOF_X1 - 50)
    return out


def _ijoist(x, y0, y1, z0_at_y0, hgt, slope):
    """I-nosník krokve (pásnice 45x45, stojina 10): svislý řez konstantní, osa podél +y se sklonem -slope."""
    fl, web = 45.0, 10.0
    pts = [(x - fl / 2, 0), (x + fl / 2, 0), (x + fl / 2, fl), (x + web / 2, fl), (x + web / 2, hgt - fl),
           (x + fl / 2, hgt - fl), (x + fl / 2, hgt), (x - fl / 2, hgt), (x - fl / 2, hgt - fl), (x - web / 2, hgt - fl),
           (x - web / 2, fl), (x - fl / 2, fl)]
    f = cq.Face.makeFromWires(cq.Wire.makePolygon([V(px, y0, z0_at_y0 + pz) for px, pz in pts], close=True))
    Ly = y1 - y0
    return cq.Solid.extrudeLinear(f, V(0, Ly, -Ly * slope))


def _sheared(x0, x1, y0, y1, za0, thick, slope):
    """Deska rovnoběžná se střechou: v y0 spodek za0, tloušťka thick (svisle)."""
    f = cq.Face.makeFromWires(cq.Wire.makePolygon(
        [V(x0, y0, za0), V(x1, y0, za0), V(x1, y0, za0 + thick), V(x0, y0, za0 + thick)], close=True))
    Ly = y1 - y0
    return cq.Solid.extrudeLinear(f, V(0, Ly, -Ly * slope))


def rafter_xs(G):
    xs = []
    x = G.ROOF_X0 + 22.5
    while x < G.ROOF_X1 - 22.5 - 1:
        xs.append(x)
        x += G.P.RAFTER_PITCH
    xs.append(G.ROOF_X1 - 22.5)
    if xs[-1] - xs[-2] < 200:
        xs.pop(-2)
    return xs


ANCHOR_N = 11        # kotev pozednice na délku domu (á ~1,16 m)


def anchor_xs(G):
    return [300.0 + i * (G.L - 600.0) / (ANCHOR_N - 1) for i in range(ANCHOR_N)]


def roof_fixings(G):
    """Kotvení krovu proti sání větru: [(jméno, tvar, popis)].
    - krajní pozednice: příložka P6 80x.. přivařená na vnější líc horního podélníku, vruty do pozednice, á ~1,25 m,
    - střední pozednice: dvojice L 50x50x5 přivařená na pásovinu K1–K2,
    - krokve: úhelník 60x40 na obou krajních pozednicích a na střední (horní plocha pozednice + pásnice krokve)."""
    W2, L = 2 * G.W, G.L
    xs = anchor_xs(G)
    jih, sev, stred = [], [], []
    for x in xs:
        jih.append(box(x - 40, x + 40, -6, 0, 2840, min(G.z_raft(0.0) - 30, 3040)))
        sev.append(box(x - 40, x + 40, W2, W2 + 6, 2840, G.z_raft(W2) - 4))
        for s_, y in ((-1, G.W - 50), (1, G.W + 50)):
            z0 = G.Z_RAIL_TOP + 8
            stred.append(box(x - 40, x + 40, min(y, y + s_ * 5), max(y, y + s_ * 5), z0, z0 + 70).fuse(
                box(x - 40, x + 40, min(y, y + s_ * 45), max(y, y + s_ * 45), z0, z0 + 5)).clean())
    out = [("KOTVENI_POZEDNICE_JIH", cq.Compound.makeCompound(jih), "11x příložka P6 80x200, svar na podélník, 4 vruty 8x80"),
           ("KOTVENI_POZEDNICE_SEVER", cq.Compound.makeCompound(sev), "11x příložka P6 80x114, svar na podélník, 2 vruty 8x80"),
           ("KOTVENI_POZEDNICE_STRED", cq.Compound.makeCompound(stred), "22x L 50x50x5, svar na pásovinu, 2 vruty 8x80")]
    for nm, y in (("JIH", 50.0), ("STRED", G.W), ("SEVER", W2 - 50.0)):
        br = []
        for x in G.rafter_x:
            xa = x + 22.5
            if xa + 45 > G.ROOF_X1 - 50:
                continue
            br.append(_sheared(xa, xa + 2, y - 20, y + 20, G.z_raft(y - 20), 40, G.slope).fuse(
                _sheared(xa, xa + 40, y - 20, y + 20, G.z_raft(y - 20), 2, G.slope)).clean())
        out.append((f"KOTVENI_KROKVI_{nm}", cq.Compound.makeCompound(br), "úhelník 40x40x40x2 + 8 vrutů 5x40 u každé krokve"))
    return out


def build_roof(h, G):
    P = G.P
    pen = G.pen
    sl = G.slope
    W2 = 2 * G.W
    sub = "Pultova_strecha"
    # pozednice
    for nm, s in plates(G).items():
        h.add(f"POZEDNICE_{nm}", cut_many(s, pen), f"{sub}/Nosna", "kvh", "custom", "KVH 100 x var., šikmý řez",
              "C24")
    # krokve
    y0, y1 = G.ROOF_Y0, G.ROOF_Y1
    xs = G.rafter_x
    for i, x in enumerate(xs):
        r = _ijoist(x, y0, y1, G.z_raft(y0), P.RAFTER_H, sl)
        h.add(f"KROKEV_{i + 1:02d}", cut_many(r, pen), f"{sub}/Nosna", "kvh", "custom",
              f"dřevěný I-nosník {P.RAFTER_H:.0f} (pásnice 45x45, stojina HDF 10)", "C24 + HDF")
    # izolace mezi krokvemi (jen nad vytápěným půdorysem včetně tloušťky stěn)
    if G.V == "V1":
        mname, col, mmat = "MW", "mw_roof", "minerální vata λ 0,035"
    elif G.V == "V3":
        mname, col, mmat = "CELULOZA", "celuloza", "foukaná celulóza λ 0,039"
    else:
        mname = None
    ins_d = P.V1_MW if G.V == "V1" else (P.V3_FRAME if G.V == "V3" else 0.0)
    xa, xb = -ins_d, G.L + ins_d
    ya, yb = -ins_d, W2 + ins_d
    pen = pen + [t_ for nm_, s_, _ in G.roof_fix for t_ in s_.Solids()]
    if mname:
        for i in range(len(xs) - 1):
            bx0, bx1 = max(xs[i] + 22.5, xa), min(xs[i + 1] - 22.5, xb)
            if bx1 - bx0 < 20:
                continue
            s = _sheared(bx0, bx1, ya, yb, G.z_raft(ya), P.RAFTER_H, sl)
            s = cut_many(s, pen)
            h.add(f"{mname}_STRECHA_{i + 1:02d}", s, f"{sub}/Izolace", col, "other", f"{mname} {P.RAFTER_H:.0f}", mmat)
        # klín mezi střechou kontejneru a krokvemi (+ výplň vln střechy)
        pts = [(0.0, K.ROOF_TOP), (W2, K.ROOF_TOP), (W2, G.z_raft(W2)), (0.0, G.z_raft(0.0))]
        wedge = prism_yz(pts, 0.0, G.L)
        tools = list(plates(G).values())
        for k in ("K2", "K1"):
            yk = G.Y0[k]
            for yy in (yk, yk + G.W - K.TOP_RAIL):
                tools.append(box(-1, G.L + 1, yy, yy + K.TOP_RAIL, K.Z_TOP_RAIL0, G.Z_RAIL_TOP + 8.01))
            cx, cy, cz = K.CAST
            for xx in (0.0, G.L - cx):
                for yy in (yk, yk + G.W - cy):
                    tools.append(box(xx - 1, xx + cx + 1, yy - 1, yy + cy + 1, 2700, G.H + 0.01))
        tools.append(box(K.CAST[0], G.L - K.CAST[0], G.W - 100, G.W + 100, G.Z_RAIL_TOP, G.Z_RAIL_TOP + 8.01))
        tools.append(box(-1, K.REAR_HDR_X, -1, W2 + 1, 2700, G.Z_RAIL_TOP + 0.01))
        tools.append(box(G.L - G.END_IN, G.L + 1, -1, W2 + 1, 2700, G.Z_RAIL_TOP + 0.01))
        wedge = cut_many(wedge.cut(*tools), pen)
        h.add(f"{mname}_KLIN_NAD_KONTEJNERY", wedge, f"{sub}/Izolace", col, "other", "spádový klín", mmat, pieces=True)
        for k in ("K2", "K1"):
            yk = G.Y0[k]
            outer = corrugation(K.REAR_HDR_X, G.L - G.END_IN, K.ROOF_PITCH, K.ROOF_FO, K.ROOF_FI, K.ROOF_D)
            # každá vlna zvlášť (jeden polygon přes všechny vlny se dotýkal sám sebe -> neplatná geometrie)
            waves, cur = [], []
            for a_, b_ in zip(outer, outer[1:]):
                if a_[1] <= 1e-6 and b_[1] <= 1e-6:
                    continue
                cur = cur or [a_]
                cur.append(b_)
                if b_[1] <= 1e-6:
                    waves.append(cur)
                    cur = []
            if cur:
                waves.append(cur + [(cur[-1][0], 0.0)])
            sol_ = []
            for wv in waves:
                f = cq.Face.makeFromWires(cq.Wire.makePolygon([V(u, yk + K.TOP_RAIL, K.ROOF_TOP - w) for u, w in wv],
                                                              close=True))
                sol_.append(cq.Solid.extrudeLinear(f, V(0, G.W - 2 * K.TOP_RAIL, 0)))
            s = cq.Compound.makeCompound(sol_)
            cx, cy = K.CAST[0], K.CAST[1]
            corner = [box(xx - 1, xx + cx + 1, yy - 1, yy + cy + 1, 2700, 3000) for xx in (0.0, G.L - cx)
                      for yy in (yk, yk + G.W - cy)]
            s = cut_many(s, corner + pen)
            h.add(f"{mname}_PROLIS_STRECHA_{k}", s, f"{sub}/Izolace", col, "other", "výplň vln střechy", mmat,
                  pieces=True)
    # vrstva nad krokvemi: V1 difúzní fólie, V3 DVD 22, V2 nic
    z_top = lambda y: G.z_raft(y) + P.RAFTER_H  # noqa: E731
    zz = 0.0
    if G.V == "V1":
        s = _sheared(G.ROOF_X0, G.ROOF_X1, y0, y1, z_top(y0), 1.0, sl)
        h.add("STRECHA_DIFUZNI_FOLIE", cut_many(s, pen), f"{sub}/Skladba", "foil", "other", "difúzní fólie", "PP")
        zz = 1.0
    elif G.V == "V3":
        s = _sheared(G.ROOF_X0, G.ROOF_X1, y0, y1, z_top(y0), 22.0, sl)
        h.add("STRECHA_DVD_22", cut_many(s, pen), f"{sub}/Skladba", "dvd", "other", "DVD 22 P+D", "dřevovlákno")
        zz = 22.0
    # kontralatě na každé krokvi
    for i, x in enumerate(xs):
        s = _sheared(x - 22.5, x + 22.5, y0, y1, z_top(y0) + zz, P.CNT_BATTEN, sl)
        h.add(f"KONTRALAT_{i + 1:02d}", cut_many(s, pen), f"{sub}/Skladba", "kvh", "custom",
              f"kontralať 45x{P.CNT_BATTEN:.0f}", "C24")
    # bednění OSB po pásech 1250
    zd = zz + P.CNT_BATTEN
    x, n = G.ROOF_X0, 0
    while x < G.ROOF_X1 - 1:
        x2 = min(x + 1250, G.ROOF_X1)
        n += 1
        s = _sheared(x, x2, y0, y1, z_top(y0) + zd, P.ROOF_DECK, sl)
        h.add(f"STRECHA_BEDNENI_{n:02d}", cut_many(s, pen), f"{sub}/Skladba", "osb", "custom",
              f"OSB/3 {P.ROOF_DECK:.0f}", "OSB/3")
        x = x2
    zm = zd + P.ROOF_DECK
    s = _sheared(G.ROOF_X0, G.ROOF_X1, y0, y1, z_top(y0) + zm, 2.0, sl)
    h.add("STRECHA_HYDROIZOLACE_PVC", cut_many(s, pen), f"{sub}/Skladba", "pvc_roof", "other",
          "mPVC fólie 1,5 mechanicky kotvená", "mPVC")
    G.z_roof_top = lambda y: z_top(y) + zm + 2.0  # noqa: E731
    for nm, shp, std in G.roof_fix:
        h.add(nm, shp, f"{sub}/Kotveni", "galv", "fastener", std, "S235 Zn", pieces=True)
    _roof_edges(h, G, zd + P.ROOF_DECK)
    _pv(h, G)


def _roof_edges(h, G, z_deck_top_off):
    """Čelní prkna, podbití, okapnice, žlab a svody."""
    P = G.P
    sl = G.slope
    W2 = 2 * G.W
    sub = "Pultova_strecha/Okraje"
    y0, y1 = G.ROOF_Y0, G.ROOF_Y1
    x0, x1 = G.ROOF_X0, G.ROOF_X1
    zr = G.z_raft
    H = P.RAFTER_H + z_deck_top_off
    # čelní prkna jih / sever (svislá, 25 mm)
    h.add("CELNI_PRKNO_JIH", box(x0, x1, y0 - 25, y0, zr(y0) - 20, zr(y0) + H), sub, "larch", "custom", "modřín 25",
          "modřín")
    h.add("CELNI_PRKNO_SEVER", box(x0, x1, y1, y1 + 25, zr(y1) - 20, zr(y1) + H), sub, "larch", "custom",
          "modřín 25", "modřín")
    # štítová prkna západ / východ (šikmá)
    for nm, xa in (("ZAPAD", x0 - 25), ("VYCHOD", x1)):
        pts = [(y0 - 25, zr(y0) - 20), (y1 + 25, zr(y1) - 20), (y1 + 25, zr(y1) + H), (y0 - 25, zr(y0) + H)]
        h.add(f"CELNI_PRKNO_{nm}", prism_yz(pts, xa, xa + 25), sub, "larch", "custom", "modřín 25", "modřín")
    # podbití pod přesahy (prkna 20 pod krokvemi): jih, sever, západ, východ
    fac = G.FAC
    sb = []
    sb.append(("PODBITI_JIH", _sheared(x0, x1, y0, -fac, zr(y0) - 20, 20, sl)))
    sb.append(("PODBITI_SEVER", _sheared(x0, x1, W2 + fac, y1, zr(W2 + fac) - 20, 20, sl)))
    sb.append(("PODBITI_ZAPAD", _sheared(x0, -fac, -fac, W2 + fac, zr(-fac) - 20, 20, sl)))
    sb.append(("PODBITI_VYCHOD", _sheared(G.L + fac, x1, -fac, W2 + fac, zr(-fac) - 20, 20, sl)))
    for nm, s in sb:
        s = cut_many(s, G.plate_solids)
        h.add(nm, s, sub, "larch", "custom", "palubky 20 s větrací mřížkou", "modřín")
    # okapnice a žlab na severu (půlkruh Ø150 + háky), svody Ø100 na rozích
    zt = zr(y1) + H
    ok = _sheared(x0, x1, y1 - 60, y1 + 25, zt + 2.0 + 60 * sl, 1.0, sl)
    ok = ok.fuse(box(x0, x1, y1 + 25, y1 + 26, zt - 40, zt + 2.5 - 25 * sl)).clean()
    h.add("OKAPNICE_SEVER", ok, sub, "zinc", "purchased", "okapnice Ti-Zn", "TiZn")
    zg = zr(y1) + 60
    r = 75.0
    gut = cq.Solid.makeCylinder(r, x1 - x0, V(x0, y1 + 25 + r + 5, zg + 10), V(1, 0, 0))
    gut = gut.cut(cq.Solid.makeCylinder(r - 1.0, x1 - x0 + 2, V(x0 - 1, y1 + 25 + r + 5, zg + 10), V(1, 0, 0)))
    gut = gut.cut(box(x0 - 2, x1 + 2, y1, y1 + 300, zg + 10, zg + 200))
    h.add("ZLAB_SEVER", gut, sub, "zinc", "purchased", "žlab půlkruhový R 150", "TiZn")
    for i in range(int((x1 - x0) / 900) + 1):
        xh = x0 + 150 + i * 900
        if xh > x1 - 100:
            break
        if min(abs(xh - (x0 + 250)), abs(xh - (x1 - 250))) < 120:
            continue
        hook = box(xh - 12, xh + 12, y1 + 25, y1 + 25 + 2 * r + 12, zg + 10 - r - 5, zg + 10 - r)
        h.add(f"ZLAB_HAK_{i + 1:02d}", hook, sub, "zinc", "purchased", "hák žlabu", "Zn")
    for nm, xd in (("ZAPAD", x0 + 250), ("VYCHOD", x1 - 250)):
        yd = y1 + 25 + r + 5
        zt_ = zg + 10 - r
        gcyl = cq.Solid.makeCylinder(r, x1 - x0, V(x0, y1 + 25 + r + 5, zg + 10), V(1, 0, 0))
        h.add(f"ZLAB_KOTLIK_{nm}", tube2((xd, yd, zt_ - 120), (xd, yd, zt_ + 30), 120, 10.0).cut(gcyl), sub, "zinc",
              "purchased",
              "kotlík", "TiZn")
        # svod: z kotlíku koleny („labutí krk“) ke stěně, po fasádě v objímkách á ~1,5 m, dole lapač splavenin
        yf_ = 2 * G.W + G.FAC
        yw_ = yf_ + 70
        route(h, f"SVOD_{nm}", [(xd, yd, zt_ - 60), (xd, yd, zt_ - 260), (xd, yw_, zt_ - 260 - (yd - yw_)),
                                (xd, yw_, G.Z_GROUND + 150)], 100, 1.0, sub, "zinc", "TiZn", "svod Ø100 + kolena 45°",
              r_bend=120)
        zz = G.Z_GROUND + 600
        k = 0
        while zz < zt_ - 600:
            k += 1
            ring = tube2((xd, yw_, zz), (xd, yw_, zz + 30), 112, 6)
            arm = box(xd - 8, xd + 8, yf_, yw_ - 50, zz, zz + 30)
            h.add(f"SVOD_{nm}_OBJIMKA_{k}", ring.fuse(arm).clean(), sub, "zinc", "purchased",
                  "objímka svodu s trnem do fasády", "Zn")
            zz += 1500
        h.add(f"SVOD_LAPAC_{nm}", tube2((xd, yw_, G.Z_GROUND - 300), (xd, yw_, G.Z_GROUND + 150), 125, 12.5), sub, "kg",
              "purchased", "lapač střešních splavenin DN125", "PP")


def _pv(h, G):
    """FV panely na jižní části střechy: 2 hliníkové lišty na řadu, panely naležato 1722 x 1134 x 30."""
    P = G.P
    sl = G.slope
    ztop = G.z_roof_top
    sub = "TZB/FVE"
    pw, ph = 1722.0, 1134.0
    gap = 20.0
    cols, rows = int(P.PV_COLS), int(P.PV_ROWS)
    tot_x = cols * pw + (cols - 1) * gap
    xs0 = (G.L - tot_x) / 2
    ys0 = G.ROOF_Y0 + 450
    G.pv_panels = []
    for r in range(rows):
        ya = ys0 + r * (ph + 300)
        yb = ya + ph
        for i, (yr, nm) in enumerate(((ya + 250, "A"), (yb - 250, "B"))):
            rail = _sheared(xs0 - 100, xs0 + tot_x + 100, yr - 20, yr + 20, ztop(yr - 20) + 60, 40, sl)
            h.add(f"FVE_LISTA_R{r + 1}{nm}", rail, sub, "alu", "purchased", "montážní lišta Al 40x40", "Al")
            # patky vždy nad krokví (á 625 -> každá druhá = 1250 mm), vruty jdou skrz bednění do kontralatě a krokve
            kr = [x_ for x_ in G.rafter_x if xs0 - 40 < x_ < xs0 + tot_x + 40]
            for j, xf in enumerate(kr[::2] + ([kr[-1]] if len(kr) % 2 == 0 else [])):
                foot = _sheared(xf - 40, xf + 40, yr - 50, yr + 50, ztop(yr - 50), 60, sl)
                h.add(f"FVE_PATKA_R{r + 1}{nm}_{j + 1}", foot, sub, "galv", "purchased",
                      "střešní patka s manžetou na mPVC, 4 vruty 8x160 do krokve", "Al + EPDM")
        # svorky panelů na každé liště: krajní na koncích řady, středové v mezerách mezi panely
        for yr, rn in ((ya + 250, "A"), (yb - 250, "B")):
            zr_ = ztop(yr - 20) + 100
            for j in range(cols + 1):
                if j == 0:
                    g0, g1 = xs0 - 15, xs0
                elif j == cols:
                    g0, g1 = xs0 + tot_x, xs0 + tot_x + 15
                else:
                    g0 = xs0 + j * (pw + gap) - gap
                    g1 = g0 + gap
                stem = _sheared(g0, g1, yr - 20, yr + 20, zr_, 30, sl)
                cap = _sheared(max(g0 - 10, xs0 - 15), min(g1 + 10, xs0 + tot_x + 15), yr - 20, yr + 20, zr_ + 30, 5, sl)
                h.add(f"FVE_SVORKA_R{r + 1}{rn}_{j + 1}", stem.fuse(cap).clean(), sub, "alu", "purchased",
                      "krajní svorka" if j in (0, cols) else "středová svorka", "Al")
        for c in range(cols):
            xa = xs0 + c * (pw + gap)
            s = _sheared(xa, xa + pw, ya, yb, ztop(ya) + 100, 30, sl)
            nm = f"FVE_PANEL_R{r + 1}_{c + 1}"
            h.add(nm, s, sub, "pv", "purchased", "FV panel 410 Wp 1722x1134x30", "Si + sklo + Al")
            G.pv_panels.append(nm)


# ---------------------------------------------------------------- okna, dveře, HS portál

def window_depth(G, f):
    """(d_vnitřní, d_vnější) rámu okna vůči rovině fasády."""
    fd = G.P.WIN_FRAME_D
    if G.ext:
        return 0.0, fd
    sd = steel_d(G, f)
    return -40.0, -40.0 + fd


def _fbox(G, f, u0, u1, d0, d1, z0, z1):
    return face_box(G, f, u0, u1, d0, d1, z0, z1)


def build_windows(h, G):
    for op in G.openings:
        nm, f, u0, u1, z0, z1, kind = op
        sub = f"Okna/{nm}"
        di, do = window_depth(G, f)
        if kind == "hs":
            _hs_portal(h, G, op, di, do, sub)
            continue
        if kind == "door":
            _entry_door(h, G, op, di, do, sub)
            continue
        fw = 70.0
        ring = _fbox(G, f, u0, u1, di, do, z0, z1).cut(_fbox(G, f, u0 + fw, u1 - fw, di - 1, do + 1, z0 + fw, z1 - fw))
        if kind == "fix":
            ring = ring.cut(_fbox(G, f, u0 + fw - 10, u1 - fw + 10, di + 20, di + 68, z0 + fw - 10, z1 - fw + 10))
        h.add(f"{nm}_RAM", ring, sub, "frame", "purchased", "plastový rám 6-komorový, Uf 0,9", "PVC + ocel")
        _mount_brackets(h, G, f, op, di, sub)
        if kind == "fix":
            g = _fbox(G, f, u0 + fw - 10, u1 - fw + 10, di + 20, di + 68, z0 + fw - 10, z1 - fw + 10)
            h.add(f"{nm}_SKLO", g, sub, "glass", "purchased", "trojsklo 4-16-4-16-4 Ug 0,5", "sklo")
            continue
        # křídlo v polodrážce na vnitřní straně rámu (přesah 20 mm), otvíravě-sklopné; "tilt" = jen sklopné
        sw = 75.0
        a0, a1, b0, b1 = u0 + fw - 20, u1 - fw + 20, z0 + fw - 20, z1 - fw + 20
        ds0, ds1 = di - 70, di
        sash = _fbox(G, f, a0, a1, ds0, ds1, b0, b1).cut(_fbox(G, f, a0 + sw, a1 - sw, ds0 - 1, ds1 + 1, b0 + sw,
                                                               b1 - sw))
        g = _fbox(G, f, a0 + sw - 15, a1 - sw + 15, ds0 + 10, ds0 + 58, b0 + sw - 15, b1 - sw + 15)
        sash = sash.cut(g)
        h.add(f"{nm}_KRIDLO", sash, sub, "frame", "purchased", "křídlo OS v polodrážce" if kind != "tilt"
              else "křídlo sklopné", "PVC + ocel")
        h.add(f"{nm}_SKLO", g, sub, "glass", "purchased", "trojsklo 4-16-4-16-4 Ug 0,5", "sklo")
        pins = []
        if kind == "tilt":
            hu = (a0 + a1) / 2
            kl = _fbox(G, f, hu - 60, hu + 60, ds0 - 28, ds0, b1 - 45, b1 - 25)
            h.add(f"{nm}_KLIKA", kl, sub, "white", "purchased", "okenní klika", "Al")
            for j, (ua, ub) in enumerate(((a0 + 20, a0 + 80), (a1 - 80, a1 - 20))):
                c = face_point(G, f, ua, di - 7, b0 - 7)
                c2 = face_point(G, f, ub, di - 7, b0 - 7)
                p = cq.Solid.makeCylinder(7, ub - ua, V(*c), V(*[(c2[i] - c[i]) / (ub - ua) for i in range(3)]))
                pins.append(f"{nm}_ZAVES_{j + 1}")
                h.add(pins[-1], p, sub, "chrome", "purchased", "závěs sklopného křídla", "ocel Zn")
            ax = {"N": [1, 0, 0], "S": [-1, 0, 0], "W": [0, 1, 0], "E": [0, -1, 0]}[f]
            h.motion[f"{nm}_KRIDLO"] = {"motion": {"type": "hinge", "with": [f"{nm}_SKLO", f"{nm}_KLIKA"],
                                                   "pin": pins[0], "axis": ax, "range": [0, 12]}}
            continue
        hz = (b0 + b1) / 2
        right = nm == "OKNO_KOUPELNA"          # závěsy dál od sprchové zástěny, křídlo se otevře naplno
        ka, kb = (a0 + 25, a0 + 45) if right else (a1 - 45, a1 - 25)
        kl = _fbox(G, f, ka, kb, ds0 - 28, ds0, hz - 60, hz + 60)
        h.add(f"{nm}_KLIKA", kl, sub, "white", "purchased", "okenní klika", "Al")
        for j, zp in enumerate((b0 + 60, b1 - 120)):
            ph, pa, pb = (a1 + 7, a1, a1 + 14) if right else (a0 - 7, a0 - 14, a0)
            p = cq.Solid.makeCylinder(7, 60, V(*face_point(G, f, ph, ds0 - 7, zp)), V(0, 0, 1))
            p = p.fuse(_fbox(G, f, pa, pb, ds0 - 7, di, zp, zp + 60)).clean()   # závěs: čep + pásek na rám
            pins.append(f"{nm}_ZAVES_{j + 1}")
            h.add(pins[-1], p, sub, "chrome", "purchased", "okenní závěs", "ocel Zn")
        h.motion[f"{nm}_KRIDLO"] = {"motion": {"type": "hinge", "with": [f"{nm}_SKLO", f"{nm}_KLIKA"],
                                               "pin": pins[0]}}


def _mount_brackets(h, G, f, op, di, sub):
    """Montážní kotvy okna (4 ks): ocelové úhelníky z rámu okna na rám otvoru v oceli."""
    nm, _, u0, u1, z0, z1, kind = op
    sd = steel_d(G, f)
    if G.V != "V1":          # V3: okno kotvené přímo do dřevěného rámu, V2: do ocelového rámu otvoru
        return
    for j, (uu, zz) in enumerate(((u0 - 40, z0 + 200), (u1 + 10, z0 + 200), (u0 - 40, z1 - 260),
                                  (u1 + 10, z1 - 260))):
        s = _fbox(G, f, uu, uu + 30, -3.0 if f in "SN" else (sd if f == "E" else 0.0), 60, zz, zz + 60)
        h.add(f"{nm}_KOTVA_{j + 1}", s, sub, "galv", "purchased", "montážní kotva okna", "ocel Zn")


def _hs_portal(h, G, op, di, do, sub):
    nm, f, u0, u1, z0, z1, kind = op
    fd = 160.0
    do = di + fd
    fw = 80.0
    ring = _fbox(G, f, u0, u1, di, do, z0, z1).cut(_fbox(G, f, u0 + fw, u1 - fw, di - 1, do + 1, z0 - 1, z1 - fw))
    h.add(f"{nm}_RAM", ring, sub, "frame", "purchased", "HS portál, rám 160", "PVC + Al")
    h.add(f"{nm}_PRAH", _fbox(G, f, u0 + fw, u1 - fw, di, do, z0, z0 + 40), sub, "frame", "purchased",
          "bezbariérový práh Al", "Al")
    um = (u0 + u1) / 2
    # pevné křídlo (u1 strana) ve vnější dráze, posuvné (u0 strana) ve vnitřní dráze
    zf0, zf1 = z0 + 40, z1 - fw
    fix = _fbox(G, f, um - 40, u1 - fw, di + 90, di + 150, zf0, zf1)
    fix = fix.cut(_fbox(G, f, um + 40, u1 - fw - 80, di + 89, di + 151, zf0 + 90, zf1 - 90))
    gf = _fbox(G, f, um + 40 - 15, u1 - fw - 80 + 15, di + 100, di + 140, zf0 + 75, zf1 - 75)
    h.add(f"{nm}_KRIDLO_PEVNE", fix.cut(gf), sub, "frame", "purchased", "pevné křídlo", "PVC")
    h.add(f"{nm}_SKLO_PEVNE", gf, sub, "glass", "purchased", "trojsklo", "sklo")
    sl = _fbox(G, f, u0 + fw, um + 40, di + 15, di + 85, zf0 + 5, zf1 - 5)
    sl = sl.cut(_fbox(G, f, u0 + fw + 80, um - 40, di + 14, di + 86, zf0 + 95, zf1 - 95))
    gs = _fbox(G, f, u0 + fw + 80 - 15, um - 40 + 15, di + 30, di + 70, zf0 + 80, zf1 - 80)
    h.add(f"{nm}_KRIDLO_POSUVNE", sl.cut(gs), sub, "frame", "purchased", "zdvižně-posuvné křídlo", "PVC")
    h.add(f"{nm}_SKLO_POSUVNE", gs, sub, "glass", "purchased", "trojsklo", "sklo")
    hz = (zf0 + zf1) / 2
    h.add(f"{nm}_MADLO", _fbox(G, f, um - 30, um - 10, di - 25, di + 15, hz - 150, hz + 150), sub, "chrome",
          "purchased", "madlo HS", "Al")
    h.motion[f"{nm}_KRIDLO_POSUVNE"] = {"motion": {"type": "slide", "with": [f"{nm}_SKLO_POSUVNE", f"{nm}_MADLO"],
                                                   "axis": "X"}}
    _mount_brackets(h, G, f, op, di, sub)


def _entry_door(h, G, op, di, do, sub):
    nm, f, u0, u1, z0, z1, kind = op
    fw = 80.0
    fd = do - di
    ring = _fbox(G, f, u0, u1, di, do, z0, z1).cut(_fbox(G, f, u0 + fw, u1 - fw, di - 1, do + 1, z0 - 1, z1 - fw))
    h.add(f"{nm}_ZARUBEN", ring, sub, "frame", "purchased", "rám vchodových dveří Ud 0,8", "Al s přerušeným mostem")
    h.add(f"{nm}_PRAH", _fbox(G, f, u0 + fw, u1 - fw, di, do, z0, z0 + 20), sub, "frame", "purchased", "práh Al",
          "Al")
    a0, a1, b0, b1 = u0 + fw - 15, u1 - fw + 15, z0 + 23, z1 - fw + 15
    leaf = _fbox(G, f, a0, a1, di - 68, di, b0, b1)
    h.add(f"{nm}_KRIDLO", leaf, sub, "frame", "purchased", "dveřní křídlo 68 mm v polodrážce, výplň PUR",
          "Al + PUR")
    hz = z0 + 1050
    # závěsy vpravo (u1) – křídlo se otevírá ke stěně s pračkou, ne do střídače na příčce
    h.add(f"{nm}_KLIKA", _fbox(G, f, a0 + 60, a0 + 140, di - 68 - 50, di - 68, hz - 10, hz + 10), sub, "chrome",
          "purchased", "klika + štítek", "nerez")
    h.add(f"{nm}_MADLO_VENKU", _fbox(G, f, u0 + fw + 75, u0 + fw + 105, di, do + 60, hz - 400, hz + 400), sub,
          "chrome", "purchased", "madlo vnější 800", "nerez")
    pins = []
    for j, zp in enumerate((b0 + 200, (b0 + b1) / 2, b1 - 300)):
        p = cq.Solid.makeCylinder(8, 100, V(*face_point(G, f, a1 + 8, di - 68 - 8, zp)), V(0, 0, 1))
        p = p.fuse(_fbox(G, f, a1, a1 + 16, di - 68 - 8, di, zp, zp + 100)).clean()
        pins.append(f"{nm}_ZAVES_{j + 1}")
        h.add(pins[-1], p, sub, "chrome", "purchased", "závěs 3D", "ocel")
    h.motion[f"{nm}_KRIDLO"] = {"motion": {"type": "hinge", "with": [f"{nm}_KLIKA", f"{nm}_MADLO_VENKU"],
                                           "pin": pins[0]}}
    _mount_brackets(h, G, f, op, di, sub)


# ---------------------------------------------------------------- sokl (uzavření prostoru pod domem)

def build_plinth(h, G):
    sub = "Obalka/Sokl"
    d = G.FAC - 22 if G.ext else 0.0
    t = 12.0
    zb, zt = G.Z_GROUND + 60, G.Z_FLOOR_BOT      # rošt soklu přišroubovaný zespodu k latím / spodní hraně obálky
    for f in FACES:
        u0, u1 = face_span(G, f, d, d + t)
        s = face_box(G, f, u0, u1, d, d + t, zb, zt)
        # větrací mřížky 300 x 100 á ~2 m
        n = max(2, int((u1 - u0) / 2000))
        grills = []
        for i in range(n):
            uc = u0 + (i + 0.5) * (u1 - u0) / n
            grills.append(face_box(G, f, uc - 150, uc + 150, d - 1, d + t + 1, zb + 120, zb + 220))
        s = cut_many(s, grills + G.pen)
        h.add(f"SOKL_DESKA_{f}", s, sub, "cetris", "custom", "CETRIS 12 na roštu", "cementotřísková deska")
        for i in range(n):
            uc = u0 + (i + 0.5) * (u1 - u0) / n
            gr = face_box(G, f, uc - 150, uc + 150, d, d + t, zb + 120, zb + 220).cut(
                face_box(G, f, uc - 140, uc + 140, d + 3, d + t - 3, zb + 130, zb + 210))
            h.add(f"SOKL_MRIZKA_{f}_{i + 1}", gr, sub, "black", "purchased", "větrací mřížka se sítí", "PP")
        # zakládací L profil: vodorovné rameno přišroubované zespodu do latí (nese spodek fasády, perforace = nasávání),
        # na svislém rameni visí deska soklu
        dl0, dl1 = (d - 40.0, d) if G.ext else (d + t, d + t + 30)
        if G.ext:
            ua, ub = face_span(G, f, dl0, dl1)
            s2 = face_box(G, f, ua, ub, dl0, dl1, zt - 2, zt).fuse(face_box(G, f, ua, ub, dl1 - 2, dl1, zt - 40, zt)).clean()
        else:
            s2 = face_box(G, f, u0, u1, dl0, dl1, zt - 30, zt)
        stojky = []
        if G.V == "V1":         # svislé výztuhy desky soklu na bocích latí (L profil má pro ně zářez)
            for i, u in enumerate(G.lath_u[f]):
                if i % 2 and 0 < i < len(G.lath_u[f]) - 1:
                    continue
                us = u - 34 if i == len(G.lath_u[f]) - 1 else u + 30
                ls = cut_many(face_box(G, f, us, us + 4, d - 38, d - 2.0, zb + 10, zt + 180), G.pen + open_cutters(G, f))
                stojky.append(ls)
                h.add(f"SOKL_STOJKA_{f}_{i + 1:02d}", ls, sub, "galv", "purchased",
                      "svislá výztuha soklu 36x4 (2 vruty do boku latě, 2 šrouby do desky)", "S235 Zn")
        s2 = cut_many(s2, G.pen + G.sup_cut + stojky)
        h.add(f"SOKL_ROST_{f}", s2, sub, "galv", "custom", "perforovaný L 40x40x2 se sítí proti hmyzu (nasávání mezery)",
              "S235 Zn")


# ---------------------------------------------------------------- vstup

def anchor_cutters(G):
    out = {}
    if G.V != "V1":
        return out
    for op in G.openings:
        nm, f, u0, u1, z0, z1, kind = op
        sd = steel_d(G, f)
        for uu, zz in ((u0 - 40, z0 + 200), (u1 + 10, z0 + 200), (u0 - 40, z1 - 260), (u1 + 10, z1 - 260)):
            out.setdefault(f, []).append(face_box(G, f, uu - 0.5, uu + 30.5, -50, 60.5, zz - 0.5, zz + 60.5))
    return out


def build(h, G):
    G.rafter_x = rafter_xs(G)
    G.roof_fix = roof_fixings(G)
    G.plate_solids = list(plates(G).values()) + [t for nm, s_, _ in G.roof_fix[:2] for t in s_.Solids()]
    G.anchor_cut = anchor_cutters(G)
    build_floor(h, G)
    build_screw_pockets(h, G)
    if G.V == "V1":
        build_wall_v1(h, G)
        build_corr_fill(h, G, "MW", "mw")
    elif G.V == "V3":
        build_wall_v3(h, G)
        build_corr_fill(h, G, "MW", "mw")
    else:
        build_wall_v2(h, G)
    build_roof(h, G)
    build_windows(h, G)
    build_plinth(h, G)
