"""Utěsnění prostupů: podlaha (PUR + manžeta zespodu), stěna a střecha (izolační výplň kolem vzduchovodů a stoupačky),
vstupy do země (betonové límce, chráničky). Otvor v konstrukci = průměr vedení + montážní vůle; tady se vůle zaplní."""
from lib_common import box, tube2, cyl2

SUB = "TZB/Prostupy"


def _hole_r(s):
    return s["od"] / 2 + s["insul"] + s["gap"]


def build(h, G, R):
    I = R["info"]
    P = {s["name"]: s for s in R["pipes"]}
    zb, zt = float(G.Z_FLOOR_BOT), G.Z_OSB1
    # ------------------------------------------------ podlaha
    sx, sy = I["sx"], I["sy"]
    xr, y_ri = I["meter"][0], I["meter"][1]
    xs, ys = G.shower_drain
    bx = I["basin"]
    kk = next(p for p, q in zip(P["KAN_VETEV_KUCHYNE"]["pts"], P["KAN_VETEV_KUCHYNE"]["pts"][1:]) if q[2] < 0 < p[2])
    ww = P["KAN_VETEV_KOUPELNA"]["pts"][1]
    sf = I["safety"]
    sup, hb = I["supply"], I["heat_box"]
    rows = [("WC", ww[0], ww[1], "KAN_VETEV_KOUPELNA", zt), ("SPRCHA", xs, ys, "KAN_SPRCHA", G.Z_OSB0 + 9),
            ("UMYVADLO", bx[2], bx[3], "KAN_UMYVADLO", zt), ("DREZ", kk[0], kk[1], "KAN_VETEV_KUCHYNE", zt),
            ("POJISTNY_VENTIL", sf[0], sf[1], "KAN_POJISTNY_VENTIL", zt), ("STOUPACKA", sx, sy, "KAN_STOUPACKA", zt),
            ("VODA", xr, y_ri, "VODA_PRIPOJKA_PE32", zt), ("ELEKTRO", sup[0], sup[1], "KABEL_PRIVOD_CYKY4x16", zt)]
    for nm, x, y, pn, z1 in rows:
        s = P[pn]
        r, ro = s["od"] / 2, _hole_r(s)
        lip = 70.0 if s["od"] > 35 else 40.0
        low = zb + (12 if s["od"] > 100 else 0)          # u DN110 začíná koleno těsně pod CETRIS
        h.add(f"PROSTUP_PODLAHA_{nm}_PENA", tube2((x, y, low), (x, y, z1), 2 * ro, ro - r), SUB, "pur", "other",
              "nízkoexpanzní PUR pěna v mezikruží", "PUR")
        h.add(f"PROSTUP_PODLAHA_{nm}_MANZETA", tube2((x, y, zb - 3), (x, y, zb), 2 * ro + lip, ro + lip / 2 - r - 1.5), SUB,
              "black", "purchased", "EPDM manžeta s butylovým lemem, zespodu na CETRIS", "EPDM")
    # ------------------------------------------------ stěna: vzduchovody
    yi = G.YI["K1"][1]
    yf = 2 * G.W + G.FAC
    xi, xf = G.XI[1], G.L + G.FAC
    bo = R["bojler"]
    for nm, pn in (("SANI_ODA", "VZT_SANI_ODA"), ("VYFUK_EHA", "VZT_VYFUK_EHA")):
        s = P[pn]
        x, _, z = s["pts"][-1]
        ro, r = _hole_r(s), s["od"] / 2 + s["insul"]
        h.add(f"PROSTUP_STENA_{nm}", tube2((x, yi, z), (x, yf, z), 2 * ro, ro - r), SUB, "pur", "other",
              "PUR pěna + parotěsná páska uvnitř", "PUR")
    for nm, pn, y in (("BOJLER_VYFUK", "VZT_BOJLER_VYFUK", bo["y_vyf"]), ("BOJLER_SANI", "VZT_BOJLER_SANI", bo["y_san"])):
        s = P[pn]
        ro, r = _hole_r(s), s["od"] / 2 + s["insul"]
        h.add(f"PROSTUP_STENA_{nm}", tube2((xi, y, bo["z"]), (xf, y, bo["z"]), 2 * ro, ro - r), SUB, "pur", "other",
              "PUR pěna + parotěsná páska uvnitř", "PUR")
    # ------------------------------------------------ střecha: stoupačka
    s = P["KAN_STOUPACKA"]
    z0, z1 = G.ZC - 5, G.z_roof_top(sy) - 5 * G.slope - 4
    h.add("PROSTUP_STRECHA_STOUPACKA", tube2((sx, sy, z0), (sx, sy, z1), 2 * _hole_r(s), s["gap"]), SUB, "pur", "other",
          "PUR pěna, v rovině plechu tmel + manžeta parozábrany", "PUR")
    # ------------------------------------------------ země: chránička přívodu a betonové límce kolem vstupů
    zg = G.Z_GROUND
    h.add("ELEKTRO_CHRANICKA", tube2((sup[0], sup[1], zg - 220), (sup[0], sup[1], zb - 4), 50, 4), SUB, "black",
          "purchased", "ohebná dvouplášťová chránička 50/41, konec utěsněn", "PE")
    for nm, x, y, d in (("KANALIZACE", sx, I["yc"], 125.0), ("VODA", xr, y_ri, 110.0), ("ELEKTRO", sup[0], sup[1], 50.0)):
        s_ = 190.0 if d > 60 else 130.0
        c = box(x - s_, x + s_, y - s_, y + s_, zg - 100, zg + 30).cut(cyl2((x, y, zg - 120), (x, y, zg + 50), d / 2 + 6))
        h.add(f"ZEMNI_LIMEC_{nm}", c, SUB, "concrete", "custom", "betonový límec vstupu do země", "C20/25")
        h.add(f"ZEMNI_LIMEC_{nm}_TESNENI", tube2((x, y, zg - 60), (x, y, zg + 30), d + 12, 6), SUB, "rubber", "purchased",
              "segmentové pryžové těsnění prostupu", "EPDM")
