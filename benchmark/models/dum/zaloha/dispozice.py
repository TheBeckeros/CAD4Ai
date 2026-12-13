"""Kontejnerový dům 2× 40' HC – DISPOZIČNÍ (massing) model, fáze 1.

Hrubé objemy pro schválení dispozice: kontejnery jako skořepiny s výřezy, příčky, zóny místností,
okna, hlavní nábytek a zařizovací předměty. Podrobný model (konstrukce, vrstvy, TZB) bude v dum.py.
Osy: X = délka kontejneru (0 = západní čelo), Y = šířka (0 = jižní líc), Z = nahoru (0 = spodek rohových odlitků).
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadquery as cq  # noqa: E402
from cadtools.prim import Builder, box  # noqa: E402
from cadtools.expect import expect  # noqa: E402

# --- Kontejner 40' HC ---
C_L = 12192  # vnější délka kontejneru [mm]
C_W = 2438  # vnější šířka kontejneru [mm]
C_H = 2896  # vnější výška kontejneru [mm]
C_END = 80  # tloušťka čela (sloupky + stěna) [mm] 60..120
C_SIDE = 43  # boční stěna vč. prolisu, vnější líc -> vnitřní líc [mm] 30..60
C_FLOOR = 160  # horní líc podlahy nad spodkem kontejneru [mm] 140..200
C_ROOF = 38  # střecha vč. prolisu [mm] 20..60

# --- Dispozice (souřadnice X vnitřních hran) ---
X_ROOMS = 3700  # konec pokojů A/B na západě [mm] 3300..4200
X_LIVING = 8350  # konec obytné kuchyně [mm] 7500..9000
X_TECH = 10250  # konec zádveří/technické místnosti (K1) [mm] 9800..10800
PART_T = 100  # tloušťka příčky SDK [mm] 75..150
DOOR_W = 800  # světlá šířka vnitřních dveří [mm] 700..900
DOOR_H = 2000  # světlá výška vnitřních dveří [mm] 1970..2100
LINING = 25  # vnitřní obklad obvodové stěny (V1, instalační mezera + deska) [mm] 15..150

# --- Otvory obálky ---
PORTAL_W = 3000  # šířka posuvné stěny HS portál v obytné části [mm] 2000..4000
PORTAL_H = 2400  # výška HS portálu [mm] 2100..2500
WIN_SILL = 900  # parapet běžných oken [mm] 600..1100

# --- Založení a střecha ---
FOUND_H = 500  # výška spodku kontejneru nad terénem [mm] 300..800
ROOF_SLOPE = 3.0  # sklon pultové střechy [deg] 2..10
ROOF_T = 350  # tloušťka pultové střechy (vazníky + izolace) [mm] 250..450
ROOF_OVER = 400  # přesah střechy [mm] 200..800
TERRACE_D = 2500  # hloubka terasy na jihu [mm] 1500..3500

HERE = os.path.dirname(os.path.abspath(__file__))
b = Builder("DISPOZICE")

Z0 = C_FLOOR  # horní líc nosné podlahy
ZC = C_H - C_ROOF  # podhled = spodní líc střechy kontejneru
Y_MID = C_W  # styk K2 (jih) / K1 (sever)
GLASS = (0.55, 0.75, 0.92, 0.45)
CORTEN = (0.42, 0.22, 0.14)
ANTH = (0.22, 0.23, 0.25)


def wall_cut(shape, x0, x1, y0, y1, z0, z1):
    return shape.cut(box(x0, x1, y0, y1, z0, z1))


# ------------------------------------------------------------------ kontejnery
def container(y0, cuts):
    outer = box(0, C_L, y0, y0 + C_W, 0, C_H)
    inner = box(C_END, C_L - C_END, y0 + C_SIDE, y0 + C_W - C_SIDE, Z0 - 28, ZC)
    s = outer.cut(inner)
    for c in cuts:
        s = wall_cut(s, *c)
    return s


YS = (-5, C_SIDE + 5)  # jižní stěna K2 (pro výřezy)
YN = (2 * C_W - C_SIDE - 5, 2 * C_W + 5)  # severní stěna K1
YM = (C_W - C_SIDE - 5, C_W + C_SIDE + 5)  # společné stěny K2 + K1
XW = (-5, C_END + 5)  # západní čelo (dveřní konec)
XE = (C_L - C_END - 5, C_L + 5)  # východní čelo

win = []  # (název, x0, x1, y0, y1, z0, z1) okna = výřez + sklo
# pokoj B (K2, jih): západní čelo + jižní okno
win += [("OKNO_POKOJ_B_ZAPAD", *XW, 600, 1900, Z0 + 300, Z0 + 2300)]
win += [("OKNO_POKOJ_B_JIH", 1400, 2600, *YS, Z0 + WIN_SILL, Z0 + WIN_SILL + 1300)]
# pokoj A (K1, sever): západní čelo + severní okno
win += [("OKNO_POKOJ_A_ZAPAD", *XW, C_W + 540, C_W + 1840, Z0 + 300, Z0 + 2300)]
win += [("OKNO_POKOJ_A_SEVER", 1400, 2600, *YN, Z0 + WIN_SILL, Z0 + WIN_SILL + 1300)]
# obytná kuchyně: HS portál na jih + kuchyňské okno nad linkou na sever
px0 = X_ROOMS + PART_T + 400
win += [("HS_PORTAL_OBYVAK", px0, px0 + PORTAL_W, *YS, Z0 + 20, Z0 + 20 + PORTAL_H)]
win += [("OKNO_OBYVAK_JIH", px0 + PORTAL_W + 300, X_LIVING - 300, *YS, Z0 + 500, Z0 + 2200)]
win += [("OKNO_KUCHYN_SEVER", X_LIVING - 2400, X_LIVING - 600, *YN, Z0 + 1050, Z0 + 2050)]
# ložnice (K2 východ): jih + východní čelo
win += [("OKNO_LOZNICE_JIH", X_LIVING + 900, X_LIVING + 2400, *YS, Z0 + WIN_SILL, Z0 + WIN_SILL + 1300)]
win += [("OKNO_LOZNICE_VYCHOD", *XE, 700, 1700, Z0 + WIN_SILL, Z0 + WIN_SILL + 1300)]
# koupelna (K1 východ): malé okno ve východním čele
win += [("OKNO_KOUPELNA", *XE, C_W + 900, C_W + 1500, Z0 + 1500, Z0 + 2100)]
# vstupní dveře do zádveří (sever)
ENTRY = ("DVERE_VSTUP", X_LIVING + PART_T + 250, X_LIVING + PART_T + 1250, *YN, Z0 + 20, Z0 + 2120)

common_open = (X_ROOMS + PART_T, X_LIVING, *YM, Z0 - 28, ZC)  # otevřená společná stěna v obytné části

cuts_k2 = [w[1:] for w in win if w[3] < C_W] + [common_open]
cuts_k1 = [w[1:] for w in win if w[4] > C_W] + [ENTRY[1:], common_open]
b.add("KONTEJNER_K2_JIH", container(0, cuts_k2), color=CORTEN, sub="Konstrukce", typ="purchased",
      std="ISO 668 40' HC", mat="Corten A")
b.add("KONTEJNER_K1_SEVER", container(C_W, cuts_k1), color=ANTH, sub="Konstrukce", typ="purchased",
      std="ISO 668 40' HC", mat="Corten A")

# průvlak nad otevřenou společnou stěnou + sloupky na koncích
b.add("PRUVLAK_OBYVAK", box(X_ROOMS + PART_T, X_LIVING, C_W - 50, C_W + 50, ZC - 200, ZC),
      color="steel_dark", sub="Konstrukce/Vyztuzeni", typ="custom", std="RHS 200x100x6", mat="S355")
for i, x in enumerate((X_ROOMS + PART_T, X_LIVING - 100)):
    b.add(f"SLOUPEK_PRUVLAK_{i + 1}", box(x, x + 100, C_W - 50, C_W + 50, Z0 + 15, ZC - 200), color="steel_dark",
          sub="Konstrukce/Vyztuzeni", typ="custom", std="SHS 100x100x5", mat="S355")

# okna (zatím jen sklo v líci stěny)
for nm, x0, x1, y0, y1, z0, z1 in win:
    if y1 - y0 < 100:  # okno v podélné stěně
        yc = (y0 + y1) / 2
        g = box(x0, x1, yc - 12, yc + 12, z0, z1)
    else:  # okno v čele
        xc = (x0 + x1) / 2
        g = box(xc - 12, xc + 12, y0, y1, z0, z1)
    b.add(nm, g, color=GLASS, sub="Obalka/Okna", typ="purchased")
b.add("DVERE_VSTUP", box(ENTRY[1], ENTRY[2], 2 * C_W - 30, 2 * C_W - 10, ENTRY[5], ENTRY[6]),
      color=(0.15, 0.15, 0.16), sub="Obalka/Dvere", typ="purchased")

# ------------------------------------------------------------------ příčky a zóny místností
YI2 = (C_SIDE + LINING, C_W - C_SIDE - LINING)  # světlý rozměr K2
YI1 = (C_W + C_SIDE + LINING, 2 * C_W - C_SIDE - LINING)  # světlý rozměr K1
XI = (C_END + LINING, C_L - C_END - LINING)


def partition_x(name, x, y0, y1, door_y=None):
    p = box(x, x + PART_T, y0, y1, Z0, ZC)
    if door_y is not None:
        p = p.cut(box(x - 5, x + PART_T + 5, door_y, door_y + DOOR_W, Z0 - 5, Z0 + DOOR_H))
    b.add(name, p, color=(0.93, 0.93, 0.91), sub="Interier/Pricky", typ="custom", mat="SDK + MW")


partition_x("PRICKA_POKOJ_A", X_ROOMS, *YI1, door_y=YI1[0] + 150)
partition_x("PRICKA_POKOJ_B", X_ROOMS, *YI2, door_y=YI2[1] - 150 - DOOR_W)
partition_x("PRICKA_LOZNICE", X_LIVING, *YI2, door_y=YI2[1] - 150 - DOOR_W)
partition_x("PRICKA_ZADVERI", X_LIVING, *YI1, door_y=YI1[0] + 150)
partition_x("PRICKA_KOUPELNA", X_TECH, *YI1, door_y=YI1[0] + 150)

rooms = {
    "POKOJ_A": (XI[0], X_ROOMS, *YI1, (0.80, 0.86, 0.95)),
    "POKOJ_B": (XI[0], X_ROOMS, *YI2, (0.95, 0.86, 0.80)),
    "OBYTNA_KUCHYNE": (X_ROOMS + PART_T, X_LIVING, YI2[0], YI1[1], (0.92, 0.90, 0.78)),
    "LOZNICE": (X_LIVING + PART_T, XI[1], *YI2, (0.85, 0.93, 0.84)),
    "ZADVERI_TECHNIKA": (X_LIVING + PART_T, X_TECH, *YI1, (0.85, 0.85, 0.85)),
    "KOUPELNA_WC": (X_TECH + PART_T, XI[1], *YI1, (0.78, 0.90, 0.93)),
}
areas = {}
for nm, (x0, x1, y0, y1, col) in rooms.items():
    areas[nm] = (x1 - x0) * (y1 - y0) / 1e6
    b.add(f"ZONA_{nm}", box(x0, x1, y0, y1, Z0, Z0 + 15), color=col, sub="Interier/Zony", typ="other")

# ------------------------------------------------------------------ nábytek a zařizovací předměty (bloky)
FURN = (0.70, 0.62, 0.52)
WHITE = (0.95, 0.95, 0.95)
F = Z0 + 15


def item(name, x0, x1, y0, y1, h, col=FURN, sub="Nabytek", z=F, typ="other"):
    b.add(name, box(x0, x1, y0, y1, z, z + h), color=col, sub=sub, typ=typ)


# pokoj A: sklápěcí postel 90×200 (složená skříň u příčky) + stůl u okna
item("NAB_SKLAPECI_POSTEL_A", X_ROOMS - 450, X_ROOMS, YI1[1] - 1050, YI1[1] - 20, 2150)
item("NAB_STUL_A", 1300, 2700, YI1[1] - 700, YI1[1], 750)
item("NAB_SKRIN_A", XI[0], XI[0] + 600, YI1[0], YI1[0] + 1000, 2200)
# pokoj B
item("NAB_SKLAPECI_POSTEL_B", X_ROOMS - 450, X_ROOMS, YI2[0] + 20, YI2[0] + 1050, 2150)
item("NAB_STUL_B", 1300, 2700, YI2[0], YI2[0] + 700, 750)
item("NAB_SKRIN_B", XI[0], XI[0] + 600, YI2[1] - 1000, YI2[1], 2200)
# obytná kuchyně: linka podél severní stěny u zádveří (krátké odpady), stůl, sedačka
item("NAB_KUCH_LINKA_SPODNI", X_LIVING - 3000, X_LIVING - 600, YI1[1] - 600, YI1[1], 900)
item("NAB_KUCH_LINKA_HORNI", X_LIVING - 3000, X_LIVING - 2400, YI1[1] - 600, YI1[1], 1300, z=F + 900)
item("NAB_KUCH_VYSOKA_SKRIN", X_LIVING - 600, X_LIVING, YI1[1] - 600, YI1[1], 2200, z=F)
item("NAB_JIDELNI_STUL", X_LIVING - 2600, X_LIVING - 1000, C_W - 450, C_W + 450, 750)
item("NAB_SEDACKA", X_ROOMS + PART_T + 200, X_ROOMS + PART_T + 1100, YI2[0] + 400, YI2[0] + 2600, 800)
# ložnice: postel 160×200 podélně, šatní skříň
item("NAB_POSTEL_160", XI[1] - 2050, XI[1] - 50, YI2[0] + 50, YI2[0] + 1650, 450)
item("NAB_SATNI_SKRIN", X_LIVING + PART_T, X_LIVING + PART_T + 600, YI2[0], YI2[0] + 1300, 2200)
# zádveří / technika
item("TECH_RUKUPERACE", X_TECH - 750, X_TECH, YI1[1] - 600, YI1[1], 700, col=WHITE, sub="TZB/VZT",
     z=ZC - 750, typ="purchased")
item("TECH_BOJLER_TC_150L", X_TECH - 650, X_TECH, YI1[0] + 1000, YI1[0] + 1650, 1700, col=WHITE,
     sub="TZB/Vytapeni", typ="purchased")
item("TECH_PRACKA_SUSICKA", X_TECH - 650, X_TECH, YI1[0] + 350, YI1[0] + 950, 1750, col=WHITE,
     sub="Sanita", typ="purchased")
item("TECH_ROZVADEC", X_LIVING + PART_T, X_LIVING + PART_T + 120, YI1[0] + 1700, YI1[0] + 2200, 900,
     col=(0.8, 0.8, 0.8), sub="TZB/Elektro", z=F + 1000, typ="electrical")
item("NAB_SATNA_ZADVERI", X_LIVING + PART_T, X_LIVING + PART_T + 400, YI1[0] + 1000, YI1[0] + 1600, 2100)
# koupelna
item("SAN_SPRCHA_900", XI[1] - 900, XI[1], YI1[1] - 900, YI1[1], 30, col=WHITE, sub="Sanita", typ="purchased")
item("SAN_WC", XI[1] - 550, XI[1], YI1[0] + 100, YI1[0] + 500, 800, col=WHITE, sub="Sanita", typ="purchased")
item("SAN_UMYVADLO", X_TECH + PART_T, X_TECH + PART_T + 450, YI1[1] - 1500, YI1[1] - 950, 160, col=WHITE,
     sub="Sanita", z=F + 700, typ="purchased")

# ------------------------------------------------------------------ založení, střecha, terasa
for i, x in enumerate((150, C_L / 2 - 1500, C_L / 2 + 1500, C_L - 150)):
    for j, y in enumerate((150, C_W, 2 * C_W - 150)):
        f = cq.Workplane("XY").add(cq.Solid.makeCylinder(150, FOUND_H, cq.Vector(x, y, -FOUND_H)))
        b.add(f"ZAKLAD_PATKA_{i + 1}{j + 1}", f, color=(0.6, 0.6, 0.58), sub="Zaklady", typ="custom",
              mat="beton C25/30 / zemní vrut")
import math  # noqa: E402

rl, rw = C_L + 2 * ROOF_OVER, 2 * C_W + 2 * ROOF_OVER
roof = (cq.Workplane("XY").box(rl, rw, ROOF_T, centered=(False, False, False))
        .translate((-ROOF_OVER, -ROOF_OVER, 0))
        .rotate((0, C_W, 0), (1, C_W, 0), -ROOF_SLOPE))  # vysoko na jihu (FVE), spád k severu
_rb = roof.val().BoundingBox()
_lift = C_H + 60 + math.tan(math.radians(ROOF_SLOPE)) * ROOF_OVER  # spodek u severní stěny ~60 mm nad kontejnerem
roof = roof.translate((0, 0, _lift - _rb.zmin))
b.add("STRECHA_PULTOVA", roof, color=(0.30, 0.31, 0.33), sub="Obalka/Strecha", typ="custom")
b.add("TERASA", box(X_ROOMS - 400, X_LIVING + 400, -TERRACE_D, -20, C_FLOOR - 40, C_FLOOR), color="wood",
      sub="Exterier", typ="custom", mat="modřín / WPC")

# ------------------------------------------------------------------ výstup
print("PLOCHY MISTNOSTI [m2]:")
for k, a in areas.items():
    print(f"  {k:20s} {a:5.2f}")
print(f"  {'CELKEM':20s} {sum(areas.values()):5.2f}")
print(f"  svetla vyska (nosna podlaha -> podhled) {(ZC - Z0) / 1000:.3f} m")
for k in ("POKOJ_A", "POKOJ_B", "LOZNICE"):
    assert areas[k] >= 8.0, f"{k} ma {areas[k]:.2f} m2 < 8 m2 (obytny prostor)"

expect("KONTEJNER_K1_SEVER").size(C_L, C_W, C_H)
expect("KONTEJNER_K2_JIH").size(C_L, C_W, C_H)
b.assy.export(os.path.join(HERE, "dispozice.cad4ai"))
