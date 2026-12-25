"""Ukázkový stroj: každá rodina knihovny CAD4Ai je v něm právě jednou, ve své skutečné funkci.
Spuštění s KROKY=1 exportuje po každém přidaném dílu (viewer ukazuje vznik), bez něj jednou na konci."""
import os, re, sys, time; sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadtools
import cadquery as cq
from cadtools import famreg
from cadtools.parts import anchors, place, cut, drill, apply_colors

# --- Desky ---
DESKA_T = 25.0      # tloušťka spodní desky [mm] 25..40
SLOUP_H = 220.0     # výška sloupů mezi deskami [mm] 200..300
HORNI_T = 12.0      # tloušťka horní desky [mm] 10..20
# --- Hřídel ---
OSA_Z = 40.0        # výška osy ložiskového hřídele nad deskou [mm] 40..40

HERE = os.path.dirname(os.path.abspath(__file__))
KROKY = os.environ.get("KROKY") == "1"
OCEL, TMAVA, HLINIK = cq.Color(0.42, 0.47, 0.53), cq.Color(0.24, 0.29, 0.36), cq.Color(0.74, 0.76, 0.79)
DREVO, PLAST, ORANZ = cq.Color(0.72, 0.53, 0.33), cq.Color(0.16, 0.40, 0.62), cq.Color(0.85, 0.45, 0.15)
D, BARVA, KODY = {}, {}, []
FX, BX, PY, NY = (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)


def export():
    a = cq.Assembly(name="sestava_knihovny")
    for n, w in D.items():
        a.add(w, name=n, color=BARVA.get(n))
    apply_colors(a)
    a.export(os.path.join(HERE, "sestava_knihovny.cad4ai"))


def krok():
    if KROKY:
        t = time.time()
        export()
        print(f"{len(D):3d} {list(D)[-1]} {time.time() - t:.1f}s", flush=True)


def telo(name, wp, color=OCEL):
    """Vyráběný (nenormalizovaný) díl."""
    D[name], BARVA[name] = wp, color
    krok()


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def valec(r, x0, x1, y, z):
    return cq.Workplane("YZ").circle(r).extrude(x1 - x0).translate((x0, y, z))


def dil(code, at, up=(0, 0, 1), diry=(), name=None, uprav=None, **kw):
    """Díl knihovny; diry = [(těleso, nástroj)] - protikus se vyřízne ve stejném kroku."""
    kotvy = list(anchors(code, **{k: v for k, v in kw.items() if k == "L"}))
    if not {"seat", "head_top", "bottom", "face_a", "flange", "end_a", "centre", "origin"} & set(kotvy):
        kw["anchor"] = kotvy[0]             # place() pro závrtné šrouby, gufero, vidlici a závlačku výchozí kotvu nemá
    for host, kind in diry:
        D[host] = cut(D[host], code, kind, at=at, up=up, **kw)
    w = place(code, at=at, up=up, **kw)
    ident = getattr(w, "_cad4ai_std", None)
    if uprav:
        w = uprav(w)
        w._cad4ai_std = ident
    D[name or re.sub(r"[^\w.\-]+", "_", code)] = w
    KODY.append((code, {k: v for k, v in kw.items() if k == "L"}))
    krok()


# ================================================================ základ
telo("DESKA", box(-400, 400, -320, 410, -DESKA_T, 0), TMAVA)

# ================================================================ sloupy z profilů
P, Z = 90.0, SLOUP_H                         # přední líc přední řady
for code, x, h in [("IPN 160", -340, 160), ("UPN 100", -255, 100), ("HEA 100", -155, 96), ("RHS 60x40x3", -50, 40),
                   ("L 60x40x6", 10, 0), ("CHS 48.3x3.2", 125, 48.3), ("ALU 4040", 200, 40)]:
    dil(code, (x, P + h / 2, 0), L=Z)
for code, x, y in [("IPE 100", -235, 340), ("HEB 100", -150, 340), ("HEM 100", -30, 335), ("UPE 80", 70, 340),
                   ("L 50x5", 130, 320), ("SHS 40x3", 225, 340), ("ICUSTOM 120x60x5x8x8", 310, 330)]:
    dil(code, (x, y, 0), L=Z)
telo("DESKA_HORNI", box(-400, 400, 80, 400, Z, Z + HORNI_T), TMAVA)

# příložka spojuje IPN a UPN, klínové podložky srovnají úkos přírub
telo("PRILOZKA", box(-375, -232, P - 8, P, 90, 140), ORANZ)


def lic_priruby(name, x, z):
    """y vnitřního líce přední příruby na x."""
    lin = cq.Workplane("XY").box(0.02, 60, 0.02).translate((x, P + 30, z))
    return D[name].intersect(lin).val().BoundingBox().ymax if D[name].intersect(lin).solids().size() == 1 else \
        min(s.BoundingBox().ymax for s in D[name].intersect(lin).solids().vals())


for prof, x, kl, klm, sr, ma in [("IPN_160", -319, "DIN 435 M10", 3.8, "ISO 8765 M10x1.25x35", "ISO 8673 M10x1.25"),
                                 ("UPN_100", -247, "DIN 434 M12", 4.9, "ISO 8676 M12x1.5x35", "ISO 8675 M12x1.5")]:
    y = lic_priruby(prof, x, 115) + klm
    dil(sr, (x, P - 8, 115), NY, [("PRILOZKA", "clearance"), (prof, "clearance")])
    dil(kl, (x, y, 115), NY)
    dil(ma, (x, y, 115), PY)

# závěsná tyč mezi deskami
dil("DIN 835 M10x25", (365, 110, 0), diry=[("DESKA", "tap")])
dil("DIN 6334 M10", (365, 110, 11))
D["DESKA_HORNI"] = drill(D["DESKA_HORNI"], (365, 110, Z + HORNI_T), 11)
dil(f"DIN 976 M10x{Z + HORNI_T + 14 - 26:g}", (365, 110, 26))
dil("ISO 4035 M10", (365, 110, Z), (0, 0, -1))
dil("DIN 985 M10", (365, 110, Z + HORNI_T))

# ================================================================ čelní panel: průchozí šroubové spoje
telo("PANEL", box(-380, -5, -270, -258, 0, 70))
dil("FL 60x10", (-380, -275, 35), FX, L=375.0)
FL, F0, F1 = "FL_60x10", -280.0, -258.0
OBA = [(FL, "clearance"), ("PANEL", "clearance")]


def spoj(x, sroub, matice, pod_hlavou=None, pod_matici=None):
    a = b = 0.0
    if pod_hlavou:
        c, a = pod_hlavou
    if pod_matici:
        c2, b = pod_matici
    dil(sroub, (x, F0 - a, 35), NY, OBA)
    if pod_hlavou:
        dil(c, (x, F0, 35), NY)
    if pod_matici:
        dil(c2, (x, F1, 35), PY)
    dil(matice, (x, F1 + b, 35), PY)


spoj(-355, "ISO 4017 M8x40", "ISO 4032 M8", ("ISO 7089 M8", 1.6), ("DIN 127 M8", 4.0))
spoj(-307, "ISO 4162 M8x35", "DIN 6923 M8")
spoj(-259, "ISO 4762 M8x40", "ISO 7040 M8", None, ("ISO 7090 M8", 1.6))
spoj(-211, "DIN 7984 M8x40", "ISO 7042 M8", ("DIN 6798 A M8", 1.2), ("DIN 6798 J M8", 1.2))
spoj(-155, "EN 14399-4 M20x60", "DIN 6915 M20", None, ("DIN 6916 M20", 4.0))
spoj(-95, "ISO 14580 M5x30", "DIN 562 M5", None, ("ISO 7092 M5", 1.0))
spoj(-40, "ISO 7380 M6x30", "DIN 315 M6", None, ("ISO 7093 M6", 1.6))

# ================================================================ dřevěný hranol
telo("HRANOL_DREVO", box(30, 190, -300, -240, 0, 60), DREVO)
dil("ISO 4014 M12x90", (75, -304, 30), NY, [("HRANOL_DREVO", "clearance")])
dil("DIN 440 M12", (75, -300, 30), NY)
dil("DIN 436 M12", (75, -240, 30), PY)
dil("DIN 557 M12", (75, -236, 30), PY)
telo("STITEK_OCEL", box(106, 186, -292, -248, 60, 62), HLINIK)
for c, x, k in [("ISO 7049 ST4.2x16", 120, "clearance"), ("ISO 7050 ST4.2x16", 146, "csk"), ("ISO 1479 ST4.8x19", 172, "clearance")]:
    if k == "csk":
        D["STITEK_OCEL"] = D["STITEK_OCEL"].cut(place(c, at=(x, -270, 62)))
    dil(c, (x, -270, 62), diry=[("STITEK_OCEL", k), ("HRANOL_DREVO", "tap")])

# ================================================================ lišta: šrouby do závitu v desce
telo("LISTA", box(-385, -25, -205, -175, 0, 8), HLINIK)
for i, (c, podl, k) in enumerate([("DIN 316 M6x20", ("DIN 6797 A M6", 1.2), "clearance"), ("ISO 10642 M6x20", None, "csk"),
                                  ("ISO 7045 M6x20", ("DIN 6797 J M6", 1.2), "clearance"), ("ISO 1207 M5x20", None, "clearance"),
                                  ("ISO 2009 M5x20", None, "csk"), ("ISO 2010 M5x20", None, "csk"), ("ISO 7046 M5x20", None, "csk"),
                                  ("ISO 14583 M5x20", None, "clearance"), ("ISO 14581 M5x20", None, "csk")]):
    x = -363 + 40 * i
    dil(c, (x, -190, 8 + (podl[1] if podl else 0)), diry=[("LISTA", k), ("DESKA", "tap")])
    if podl:
        dil(podl[0], (x, -190, 8))

# ================================================================ příruba na závrtných šroubech
telo("PRIRUBA", box(0, 155, -207, -167, 0, 10), HLINIK)
for x, zs, pl, ma in [(20, "DIN 938 M10x25", "DIN 93 M10", "ISO 4033 M10"), (72, "DIN 939 M10x20", "DIN 463 M10", "DIN 1587 M10"),
                      (124, "DIN 940 M10x18", "DIN 432 M10", "DIN 917 M10")]:
    D["PRIRUBA"] = drill(D["PRIRUBA"], (x, -187, 10), 11)
    dil(zs, (x, -187, 0), diry=[("DESKA", "tap")])
    dil(pl, (x, -187, 10))
    dil(ma, (x, -187, 10.8))

dil("DIN 580 M12", (195, -187, 0), diry=[("DESKA", "tap")])

# ================================================================ upínka v T-drážce
telo("T_BLOK", box(240, 350, -217, -157, 0, 30).cut(box(230, 360, -196.8, -177.2, 14, 22)).cut(box(230, 360, -193.1, -180.9, 20, 40)))
dil("DIN 508 M10x12", (295, -187, 15), spin=90)
telo("UPINKA", drill(box(270, 320, -207, -167, 30, 40), (295, -187, 40), 11), ORANZ)
dil("DIN 478 M10x25", (295, -187, 42))
dil("ISO 7089 HV300 M10", (295, -187, 40))

# ================================================================ kulatina upnutá stavěcími šrouby
Y3 = -119.5
telo("SVERAK", box(-385, -165, Y3 - 17.5, Y3 + 17.5, 0, 33).cut(valec(8.05, -390, -160, Y3, 15)))
dil("KR 16", (-395, Y3, 15), FX, L=240.0)
for i, (c, L) in enumerate([("DIN 479 M10x30", 30), ("ISO 4026 M6x10", 10), ("ISO 4027 M6x10", 10), ("ISO 4028 M6x10", 10),
                            ("ISO 4029 M6x10", 10), ("ISO 4766 M5x8", 8), ("ISO 7434 M5x8", 8), ("ISO 7435 M5x8", 8), ("ISO 7436 M5x8", 8)]):
    x = -370 + 23 * i
    if L == 8:   # kratší šroub je zapuštěný: vstup Ø5,5 nad ním
        D["SVERAK"] = drill(D["SVERAK"], (x, Y3, 33), 5.5, 2)
    dil(c, (x, Y3, 23 + L), diry=[("SVERAK", "tap")])

# ================================================================ kolíky
telo("KOLIKOVY_BLOK", box(-140, 57, Y3 - 17.5, Y3 + 17.5, 0, 18), HLINIK)
for i, c in enumerate(["ISO 2338 6m6x30", "ISO 8734 6x30", "ISO 8735 6x30", "ISO 2339 6x30", "ISO 8752 6x30", "ISO 13337 6x30", "ISO 8740 6x30"]):
    if "2339" in c:                     # kuželový kolík: díra vystružená kuželem 1:50
        for h in ("KOLIKOVY_BLOK", "DESKA"):
            D[h] = D[h].cut(place(c, at=(-122 + 27 * i, Y3, -8)))
        dil(c, (-122 + 27 * i, Y3, -8))
    else:
        dil(c, (-122 + 27 * i, Y3, -8), diry=[("KOLIKOVY_BLOK", "hole"), ("DESKA", "hole")])

# ================================================================ otočná páka s aretačním čepem
pk = box(92, 200, Y3 - 15, Y3 + 15, 0, 15.9).edges("|Z").fillet(12)
telo("PAKA", drill(drill(pk, (110, Y3, 16), 10.4), (180, Y3, 16), 8.2), ORANZ)
D["DESKA"] = drill(D["DESKA"], (110, Y3, 0), 6.8, 16, P=1.25)
dil("ISO 7379 10x16", (110, Y3, 16))
D["DESKA"] = drill(D["DESKA"], (180, Y3, 0), 8.2, 16)
dil("ISO 2341 A 8x30", (180, Y3, 15.9))

# ================================================================ nýtovaný spoj dvou plechů
telo("PLECH_A", box(235, 335, -124, -120, 0, 45), HLINIK)
telo("PLECH_B", box(235, 335, -120, -116, 0, 45))
for c, x in [("DIN 660 5x16", 255), ("DIN 661 4x14", 285), ("ISO 15977 4x12", 315)]:
    for pl in ("PLECH_A", "PLECH_B"):    # nástroj "hole" u nýtů míří na stranu hlavy, díra proto přímo
        D[pl] = drill(D[pl], (x, -124, 25), 5.2 if "660" in c else 4.1, up=NY)
    dil(c, (x, -124, 25), NY)
D["PLECH_A"] = D["PLECH_A"].cut(cq.Workplane("XY").add(cq.Solid.makeCone(3.6, 1.6, 2.0, cq.Vector(285, -124, 25), cq.Vector(0, 1, 0))))

# ================================================================ vidlice s čepem a závlačkou
XV, YV = 150.0, -40.0
D["DESKA"] = drill(D["DESKA"], (XV, YV, 0), 6.8, 18, P=1.25)
telo("CEP_ZAVIT_M8", cq.Workplane("XY").circle(4).extrude(37).translate((XV, YV, -13)))
dil("DIN 71752 M8", (XV, YV, 10))
oko = box(XV - 9, XV + 9, YV - 3.9, YV + 3.9, 43, 150).edges("|Y").fillet(8)
telo("OJNICE", oko.cut(cq.Workplane("XZ").circle(4.1).extrude(20, both=True).translate((XV, YV, 52))), ORANZ)
dil("ISO 2341 B 8x25", (XV, YV - 8, 52), NY, spin=90)
bb = D["ISO_2341_B_8x25"]
KZ = [f for f in bb.faces("%CYLINDER").vals() if abs(f.Center().z - 52) < 0.6 and f.BoundingBox().ylen < 3]
yk = KZ[0].BoundingBox().center.y if KZ else YV - 8 + 21.0
dil("ISO 1234 2x16", (XV, yk, 56.2))

# ================================================================ zalisovací vložka v plastovém držáku
telo("DRZAK_PLAST", drill(box(-385, -335, -60, -20, 0, 30), (-360, -40, 30), 4.0, 14), PLAST)
dil("insert M3", (-360, -40, 24.3))
telo("STITEK", drill(box(-380, -340, -55, -25, 30, 32), (-360, -40, 32), 3.4), HLINIK)
dil("ISO 1580 M3x8", (-360, -40, 32))

# ================================================================ ložiskový hřídel (osa X)
S, YH, ZH = -190.0, -20.0, OSA_Z
A = lambda x: (S + x, YH, ZH)   # noqa: E731
hr = valec(10, S, S + 214, YH, ZH).union(valec(7.5, S - 18, S, YH, ZH)).union(valec(7.5, S + 214, S + 234, YH, ZH))
hr = hr.union(valec(5, S - 32, S - 18, YH, ZH)).union(valec(5, S + 234, S + 245, YH, ZH))
telo("HRIDEL", hr, HLINIK)


def domek(name, x0, x1, diry):
    b = box(S + x0, S + x1, YH - 32, YH + 32, 0, ZH + 32).edges("|X and >Z").fillet(10)
    for r, a0, a1 in diry:
        b = b.cut(valec(r, S + a0, S + a1, YH, ZH))
    telo(name, b)


dil("DIN 6799 15", A(6), FX, [("HRIDEL", "groove")])
domek("DOMEK_A", 7.5, 24.5, [(23.5, 7.4, 21.5), (19, 7, 25)])
dil("1204", A(7.5), FX)
domek("DOMEK_B", 36, 52, [(13, 35, 53)])
dil("HK2016", A(36), FX)
domek("DOMEK_C", 64, 81, [(23.5, 63.9, 78), (19, 63, 82)])
dil("NU 204", A(64), FX)
dil("O-ring 17x2", A(95.5), FX, [("HRIDEL", "groove_shaft")])
telo("POUZDRO", valec(15, S + 86, S + 107, YH, ZH).cut(valec(10.05, S + 85, S + 108, YH, ZH)), ORANZ)
dil("51104", A(117), BX)
domek("DOMEK_E", 117, 134, [(23.5, 120, 134.1), (15, 116, 135)])
dil("7204 B", A(120), FX)
domek("DOMEK_F", 146, 162, [(23.5, 149, 162.1), (19, 145, 163)])
dil("30204", A(164.25), BX)
D["HRIDEL"] = D["HRIDEL"].cut(box(S + 163.5, S + 172, YH - 2.1, YH + 2.1, ZH - 11, ZH - 6.6))
dil("MB4", A(164.25), FX)
dil("KM4", A(165.25), FX)
domek("DOMEK_G", 178, 212, [(17.5, 177.9, 185), (15, 177, 192), (23.5, 191, 212.1)])
dil("DIN 3760 A 20x35x7", A(185), BX)
dil("6204-2RS", A(191), FX)
dil("DIN 472 47", A(205), FX, [("DOMEK_G", "groove")])
dil("DIN 471 20", A(205), FX, [("HRIDEL", "groove")])
D["DOMEK_G"] = drill(D["DOMEK_G"], (S + 188, YH, ZH + 32), 9.0, 20, P=1.0)
dil("DIN 7603 A 10x14x1", (S + 188, YH, ZH + 32))
telo("ZATKA_M10x1", cq.Workplane("XY").polygon(6, 16.2).extrude(6).union(cq.Workplane("XY").circle(5).extrude(-11))
     .translate((S + 188, YH, ZH + 33)))

# pravý konec: ozubené kolo na peru + hřeben
dil("DIN 6885 A 5x5x16", (S + 224, YH, ZH + 4.5), diry=[("HRIDEL", "shaft")])
dil("GEAR m2 z30 b20 d15", A(214), FX, spin=6,
    uprav=lambda w: cut(w, "DIN 6885 A 5x5x16", "hub", at=(S + 224, YH, ZH + 4.5)))
dil("RACK m2 b20 L120", (S + 234, YH - 10 * 6.283185, 0), spin=90)
dil("DIN 1587 F M10x1.25", A(234), FX)
# levý konec: řetězové kolo na Woodruffově peru
dil("DIN 6888 5x6.5", (S - 9, YH, ZH + 3), diry=[("HRIDEL", "shaft")])
drazka = box(S - 19, S, YH - 2.5, YH + 2.5, ZH, ZH + 9.8)
telo("ROZPERKA", valec(12, S - 10.78, S, YH, ZH).cut(valec(7.5, S - 11, S + 1, YH, ZH)).cut(drazka), ORANZ)
dil("SPROCKET 08B-1 z17 d15", A(-18), FX, uprav=lambda w: w.cut(drazka))
dil("ISO 10512 M10x1.25", A(-18), BX)
# snímač zubů
telo("DRZAK_SNIMACE", cq.Workplane("XY").add(drill(box(S - 60, S - 52, YH - 20, YH + 20, 0, 90), (S - 52, YH, 73), 11, up=FX, P=1.0).val()), PLAST)
dil("SENSOR M12x60", (S - 21, YH, 73), BX)
dil("SNUT M12x1", (S - 60, YH, 73), BX)

# ================================================================ horní deska: posuv s kuličkovým šroubem
H, XS, YS = Z + HORNI_T, -300.0, 170.0
OZ = H + 25
dil("BF12", (XS + 2, YS, OZ), FX, [("DESKA_HORNI", "base_tap")], spin=90)
dil("BK12", (XS + 361, YS, OZ), BX, [("DESKA_HORNI", "base_tap")], spin=-90)
dil("BALLSCREW 1605x400 BK12-BF12", (XS, YS, OZ), FX)
telo("DRZAK_MATICE", box(XS + 150, XS + 177, YS - 30, YS + 30, H + 4, H + 55))
dil("SFU1605", (XS + 140, YS, OZ), FX, [("DRZAK_MATICE", "housing_bore"), ("DRZAK_MATICE", "flange_tap")], spin=90)
telo("PODLOZKA_VEDENI", box(XS, XS + 340, 285, 315, H, H + 25), HLINIK)
dil("HGR20x340", (XS, 300, H + 25), diry=[("PODLOZKA_VEDENI", "tap")])
dil("HGH20CA", (XS + 163.5, 300, H + 25))
telo("STUL", box(XS + 118, XS + 209, 135, 330, H + 55, H + 65), ORANZ)
drz = box(XS + 422, XS + 428, YS - 27, YS + 27, H, H + 50).cut(valec(11.1, XS + 420, XS + 430, YS, OZ))
for sy in (-15.5, 15.5):
    for sz in (-15.5, 15.5):
        drz = drz.cut(valec(1.7, XS + 420, XS + 430, YS + sy, OZ + sz))
telo("DRZAK_MOTORU", drz)
dil("JAW D25L30 5x10", (XS + 418, YS, OZ), BX)
dil("NEMA17 x48", (XS + 428, YS, OZ), BX)
dil("ECHAIN 40x28 P33", (230, 300, H + 14))

# ================================================================ úplnost knihovny
famreg.load()
mam = [famreg.lookup(c, kw)[0].id for c, kw in KODY if famreg.lookup(c, kw)[0]]
bez = [c for c, kw in KODY if not famreg.lookup(c, kw)[0]]
print(f"dílů knihovny {len(KODY)}, rodin {len(set(mam))}/{len(famreg._ORDER)}, mimo rodiny {bez}")
print("chybí:", [f for f in famreg._ORDER if f not in mam], "| vícekrát:", sorted({f for f in mam if mam.count(f) > 1}))
export()
