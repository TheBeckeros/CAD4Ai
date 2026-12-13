"""Nábytek, kuchyňská linka, spotřebiče a zařizovací předměty (zjednodušené výrobky ve správných rozměrech).

Skříně se staví v lokálních souřadnicích (a = podél čela, b = hloubka od líce čela ke zdi, z) a mapují se na zeď,
ke které jsou přistavené. Dvířka mají v parts.json kloub (hinge s osou a počátkem), zásuvky slide.
"""
import math

import cadquery as cq

from lib_common import box, cyl, cut_many, fuse_all, tube2, V

T18 = 18.0


class Frame:
    """Mapování lokálních (a, b, z) na globální souřadnice pro skříň u zdi. front: '-y', '+y', '-x', '+x' =
    směr, kam hledí čelo; (a0, b0) = levý přední roh v globálu."""

    def __init__(self, front, x0, x1, y0, y1):
        self.front = front
        self.x0, self.x1, self.y0, self.y1 = x0, x1, y0, y1

    def box(self, a0, a1, b0, b1, z0, z1):
        f = self.front
        if f == "-y":     # zeď na +y, čelo na y0
            return box(self.x0 + a0, self.x0 + a1, self.y0 + b0, self.y0 + b1, z0, z1)
        if f == "+y":     # zeď na -y, čelo na y1
            return box(self.x0 + a0, self.x0 + a1, self.y1 - b1, self.y1 - b0, z0, z1)
        if f == "-x":
            return box(self.x0 + b0, self.x0 + b1, self.y0 + a0, self.y0 + a1, z0, z1)
        return box(self.x1 - b1, self.x1 - b0, self.y0 + a0, self.y0 + a1, z0, z1)

    def pt(self, a, b, z):
        f = self.front
        if f == "-y":
            return (self.x0 + a, self.y0 + b, z)
        if f == "+y":
            return (self.x0 + a, self.y1 - b, z)
        if f == "-x":
            return (self.x0 + b, self.y0 + a, z)
        return (self.x1 - b, self.y0 + a, z)

    @property
    def width(self):
        return (self.x1 - self.x0) if self.front in ("-y", "+y") else (self.y1 - self.y0)

    @property
    def depth(self):
        return (self.y1 - self.y0) if self.front in ("-y", "+y") else (self.x1 - self.x0)

    @property
    def out_axis(self):
        return {"-y": "-Y", "+y": "Y", "-x": "-X", "+x": "X"}[self.front]


def cabinet(h, name, sub, fr, z0, z1, fronts, col="furn_white", front_col="furn", plinth=0.0, back=True,
            handles=True, std="korpus DTD 18", top=True, drawer_back=20.0,
            drawer_top=None):
    """Korpus (boky, dno, strop, záda) + čela. fronts = [(druh, a0, a1, z0, z1)], druh door_l | door_r | drawer |
    fixed | none (otevřená police)."""
    Wd, D = fr.width, fr.depth
    zc0 = z0 + plinth
    gap = 20.0
    parts = [fr.box(0, T18, gap, D, zc0, z1), fr.box(Wd - T18, Wd, gap, D, zc0, z1),
             fr.box(T18, Wd - T18, gap, D, zc0, zc0 + T18)]
    if top:
        parts.append(fr.box(T18, Wd - T18, gap, D, z1 - T18, z1))
    else:   # místo stropu dvě spojovací lišty (vpředu a vzadu)
        parts += [fr.box(T18, Wd - T18, gap, gap + 28, z1 - T18, z1), fr.box(T18, Wd - T18, D - 58, D - 8, z1 - T18, z1)]
    if back:
        parts.append(fr.box(T18, Wd - T18, D - 8, D, zc0 + T18, z1 - T18))
    h.add(f"{name}_KORPUS", fuse_all(parts), sub, col, "custom", std, "DTD lamino")
    if plinth > 0:
        h.add(f"{name}_SOKL", fr.box(0, Wd, gap + 40, gap + 58, z0, zc0), sub, "furn_dark", "custom", "sokl 18",
              "DTD")
    for i, (kind, a0, a1, fz0, fz1) in enumerate(fronts):
        if kind == "none":
            continue
        fn = f"{name}_{'DVIRKA' if kind.startswith('door') else ('ZASUVKA' if kind == 'drawer' else 'CELO')}_{i + 1}"
        h.add(fn, fr.box(a0 + 1.5, a1 - 1.5, 0, T18, fz0 + 1.5, fz1 - 1.5), sub, front_col, "custom", "čelo MDF 18",
              "MDF lak")
        with_ = []
        if handles and kind != "fixed":
            hn = f"{fn}_UCHYTKA"
            if kind == "drawer":
                am = (a0 + a1) / 2
                zh = fz1 - 40
                hb = fr.box(am - 80, am + 80, -25, 0, zh - 6, zh + 6)
            else:
                ah = a1 - 40 if kind == "door_l" else a0 + 40
                zh = fz0 + 120 if fz0 > 1200 else min(fz1 - 120, fz0 + 1000)
                hb = fr.box(ah - 6, ah + 6, -25, 0, zh - 80, zh + 80)
            h.add(hn, hb, sub, "chrome", "purchased", "úchytka 160", "Al")
            with_.append(hn)
        if kind.startswith("door"):
            # miskové panty: rameno na vnitřní straně boku, mezi zadní plochou dvířek a čelem boku
            for k_, zz in enumerate((fz0 + 90, fz1 - 90) if fz1 - fz0 > 300 else ((fz0 + fz1) / 2,)):
                if kind == "door_l":
                    pa = max(a0, T18)
                    hb = fr.box(pa, pa + 10, T18, gap + 1.5, zz - 25, zz + 25)
                else:
                    pa = min(a1, Wd - T18)
                    hb = fr.box(pa - 10, pa, T18, gap + 1.5, zz - 25, zz + 25)
                h.add(f"{fn}_PANT_{k_ + 1}", hb, sub, "steel", "purchased", "miskový pant 35 mm", "ocel Ni")
            ah = a0 + 1.5 if kind == "door_l" else a1 - 1.5
            org = fr.pt(ah, 0, (fz0 + fz1) / 2)
            h.motion[fn] = {"motion": {"type": "hinge", "axis": "Z", "origin": [round(c, 1) for c in org],
                                       "with": with_, "range": [-90, 0] if _hinge_neg(fr, kind) else [0, 90]}}
        elif kind == "drawer":
            # korpus zásuvky (jede s čelem) na výsuvech přišroubovaných k bokům
            ra, rb = T18, Wd - T18
            zr0 = fz0 + 30
            for k_, (u0, u1) in enumerate(((ra, ra + 12), (rb - 12, rb))):
                h.add(f"{fn}_VYSUV_{k_ + 1}", fr.box(u0, u1, gap, D - 20, zr0, zr0 + 15), sub, "steel", "purchased",
                      "kuličkový výsuv", "ocel Zn")
            zb0 = fz0 + 25
            zb1 = min(max(fz0 + 60, fz1 - 35), (z1 - T18 - 2) if top else (z1 - 2))
            if drawer_top:
                zb1 = min(zb1, drawer_top)
            db = D - drawer_back      # zásuvka pod umyvadlem: kratší kvůli sifonu a ventilům
            bx = fr.box(ra + 12, rb - 12, T18, db, zb0, zb1).cut(
                fr.box(ra + 24, rb - 24, T18 + 12, db - 12, zb0 + 12, zb1 + 1))
            bn = f"{fn}_KORPUS"
            h.add(bn, bx, sub, "furn_white", "custom", "korpus zásuvky", "DTD 12", pieces=True)
            with_.append(bn)
            h.motion[fn] = {"motion": {"type": "slide", "axis": fr.out_axis, "travel": round(0.8 * fr.depth),
                                       "with": with_}}
    return name


def _hinge_neg(fr, kind):
    """Směr otevření dvířek (aby šla od korpusu ven)."""
    left = kind == "door_l"
    return {"-y": left, "+y": not left, "-x": not left, "+x": left}[fr.front]


# ---------------------------------------------------------------- pokoje A / B

def folding_bed(h, G, nm, x0, x1, y_wall, s, sub):
    """Sklápěcí postel 90 x 200 naležato (osa sklápění podél x). y_wall = líc zdi, s = +1 když místnost je na +y."""
    D = 450.0
    zf = G.ZF
    H = 1160.0
    y_front = y_wall + s * D
    fr = Frame("-y" if s < 0 else "+y", x0, x1, min(y_wall, y_front), max(y_wall, y_front))
    cabinet(h, f"POSTEL_SKLAP_{nm}", sub, fr, zf, zf + H, [], col="furn_white", plinth=0.0, std="korpus sklápěcí postele")
    # lože: rám + spodní deska (v zavřené poloze svisle, spodní deska čelem do místnosti)
    ax_y = y_front - s * 40.0
    ax_z = zf + 200.0
    a0, a1 = x0 + T18 + 6, x1 - T18 - 6
    def yy(b):
        return y_front - s * b
    th = 280.0                       # tloušťka lože (rám 60 + matrace 200 + rezerva)
    bed_h = 960.0                    # = šířka matrace 900 + rám
    plate = box(a0, a1, min(yy(2), yy(20)), max(yy(2), yy(20)), ax_z - 20, ax_z - 20 + bed_h)
    frame_ = box(a0, a1, min(yy(20), yy(80)), max(yy(20), yy(80)), ax_z - 20, ax_z - 20 + bed_h)
    frame_ = frame_.cut(box(a0 + 40, a1 - 40, min(yy(19), yy(81)), max(yy(19), yy(81)), ax_z + 20, ax_z - 60 + bed_h))
    h.add(f"POSTEL_SKLAP_{nm}_LOZE", plate.fuse(frame_).clean(), sub, "furn", "custom", "rám lože + spodní deska",
          "DTD / smrk")
    mat = box(a0 + 40, a1 - 40, min(yy(20), yy(20 + 200)), max(yy(20), yy(20 + 200)), ax_z + 20, ax_z + 900)
    h.add(f"POSTEL_SKLAP_{nm}_MATRACE", mat, sub, "mattress", "purchased", "matrace 90x200x20", "PUR pěna")
    pins = []
    for j, xp in enumerate((x0 + T18, a1)):
        p = cq.Solid.makeCylinder(10, 6, V(xp, ax_y, ax_z), V(1, 0, 0))
        pins.append(f"POSTEL_SKLAP_{nm}_CEP_{j + 1}")
        h.add(pins[-1], p, sub, "steel", "purchased", "čep kování sklápěcí postele", "ocel")
    h.motion[f"POSTEL_SKLAP_{nm}_LOZE"] = {"motion": {"type": "hinge", "axis": "X", "origin": [x0, ax_y, ax_z],
                                                      "with": [f"POSTEL_SKLAP_{nm}_MATRACE"], "pin": pins[0],
                                                      "range": [-90, 0] if s > 0 else [0, 90]}}


def desk(h, nm, x0, x1, y0, y1, zf, sub):
    h.add(f"{nm}_DESKA", box(x0, x1, y0, y1, zf + 725, zf + 750), sub, "furn", "custom", "deska 25", "dub masiv")
    for j, xa in enumerate((x0 + 20, x1 - 60)):
        h.add(f"{nm}_NOHA_{j + 1}", box(xa, xa + 40, y0 + 40, y1 - 40, zf, zf + 725), sub, "furn_dark", "custom",
              "podnož 40", "ocel lak")
    xc = (x0 + x1) / 2
    yc = y0 - 150 if y0 > 2000 else y1 + 150
    chair(h, f"{nm}_ZIDLE", xc, yc, zf, sub)


def chair(h, nm, xc, yc, zf, sub, back_dir=None):
    h.add(f"{nm}_SEDAK", box(xc - 220, xc + 220, yc - 220, yc + 220, zf + 440, zf + 470), sub, "fabric", "purchased",
          "židle", "plast")
    legs = [box(xc + sx * 190 - 15, xc + sx * 190 + 15, yc + sy * 190 - 15, yc + sy * 190 + 15, zf, zf + 440)
            for sx in (-1, 1) for sy in (-1, 1)]
    h.add(f"{nm}_NOHY", fuse_all(legs), sub, "furn_dark", "purchased", "židle - nohy", "ocel", pieces=True)


def build_rooms_ab(h, G):
    zf = G.ZF
    XR = G.X_ROOMS
    for nm, k, s in (("A", "K1", +1), ("B", "K2", -1)):
        yi = G.YI[k]
        sub = f"Nabytek/Pokoj_{nm}"
        y_wall = yi[0] if s > 0 else yi[1]          # společná stěna (u ní sklápěcí postel)
        y_out = yi[1] if s > 0 else yi[0]           # obvodová stěna s oknem (stůl)
        folding_bed(h, G, nm, G.XI[0] + 850, G.XI[0] + 850 + 2100, y_wall, s, sub)
        # šatní skříň u příčky
        if s > 0:
            fr = Frame("-x", XR - 600, XR, yi[0], yi[0] + 1000)
        else:
            fr = Frame("-x", XR - 600, XR, yi[1] - 1000, yi[1])
        cabinet(h, f"SKRIN_{nm}", sub, fr, zf, zf + 2200,
                [("door_l", 0, 500, zf + 80, zf + 2200), ("door_r", 500, 1000, zf + 80, zf + 2200)], plinth=80,
                front_col="furn_white")
        # pracovní stůl pod oknem
        if s > 0:
            desk(h, f"STUL_{nm}", G.XI[0] + 1170, G.XI[0] + 2670, y_out - 600, y_out, zf, sub)
        else:
            desk(h, f"STUL_{nm}", G.XI[0] + 1170, G.XI[0] + 2670, y_out, y_out + 600, zf, sub)


# ---------------------------------------------------------------- obytná kuchyně

def build_kitchen(h, G):
    kt = G.kitchen
    zf = G.ZF
    sub = "Nabytek/Kuchyne"
    YK = kt.y1
    D = 600.0
    ztop = kt.z_top
    zw = ztop - 38
    pl = 150.0
    # spodní skříňky (zeď na +y => čelo hledí na -y)
    units = [("TROUBA", kt.x0, kt.x0 + 600), ("ZASUVKY", kt.x0 + 600, kt.x0 + 1200),
             ("DREZ", kt.x0 + 1200, kt.x0 + 1800), ("MYCKA", kt.x0 + 1800, kt.x0 + 2400)]
    for nm, xa, xb in units:
        fr = Frame("-y", xa, xb, YK - D + 20, YK)
        zc = zf + pl
        if nm == "TROUBA":
            zo1 = ztop - 56
            zo0 = zo1 - 595
            fronts = [("drawer", 0, 600, zc, zo0)]
            cabinet(h, f"KUCH_{nm}", sub, fr, zf, zo0 - 2, fronts, plinth=pl, top=True)
            for sd_, a_ in (("L", 0), ("P", 600 - T18)):
                h.add(f"KUCH_{nm}_BOK_{sd_}", fr.box(a_, a_ + T18, 20, D - 20, zo0 - 2, zw), sub, "furn_white", "custom",
                      "bok vysoký DTD 18", "DTD")
            h.add("SPOTR_TROUBA", fr.box(T18, 600 - T18, 0, 560, zo0, zo1), sub, "black",
                  "purchased", "vestavná trouba 60", "nerez + sklo")
        elif nm == "ZASUVKY":
            hs = (zw - zc) / 3
            fronts = [("drawer", 0, 600, zc + i * hs, zc + (i + 1) * hs) for i in range(3)]
            cabinet(h, f"KUCH_{nm}", sub, fr, zf, zw, fronts, plinth=pl)
        elif nm == "DREZ":
            fronts = [("door_l", 0, 300, zc, zw), ("door_r", 300, 600, zc, zw)]
            cabinet(h, f"KUCH_{nm}", sub, fr, zf, zw, fronts, plinth=pl, top=False)
        else:
            h.add("SPOTR_MYCKA", fr.box(2, 598, T18, 578, zf, zw - 2).cut(fr.box(0, 600, 55, 83, zf - 1, zc + 1)), sub,
                  "white", "purchased",
                  "vestavná myčka 60", "nerez")
            h.add("SPOTR_MYCKA_CELO", fr.box(1.5, 598.5, 0, T18, zc + 1.5, zw - 1.5), sub, "furn", "custom",
                  "čelo myčky", "MDF lak")
            h.add("SPOTR_MYCKA_SOKL", fr.box(0, 600, 60, 78, zf, zc), sub, "furn_dark", "custom", "sokl", "DTD")
            org = fr.pt(300, 0, zc)
            for j, a_ in enumerate((40, 540)):
                h.add(f"SPOTR_MYCKA_ZAVES_{j + 1}", fr.box(a_, a_ + 20, 0, T18, zc - 8, zc + 1.5), sub, "steel",
                      "purchased", "závěs čela myčky", "ocel")
            h.motion["SPOTR_MYCKA_CELO"] = {"motion": {"type": "hinge", "range": [0, 90], "pin": "SPOTR_MYCKA_ZAVES_1"}}
    # pracovní deska s výřezy pro dřez a desku
    xa, xb = kt.x0, kt.x0 + 2400
    wt = box(xa, xb, YK - D - 20, YK, zw, ztop)
    sink_c = (kt.x0 + 1500, YK - 330)
    hob_c = (kt.x0 + 300, YK - 320)
    cut_s = box(sink_c[0] - 240, sink_c[0] + 240, sink_c[1] - 200, sink_c[1] + 200, zw - 1, ztop + 1)
    cut_h = box(hob_c[0] - 280, hob_c[0] + 280, hob_c[1] - 245, hob_c[1] + 245, zw - 1, ztop + 1)
    h.add("KUCH_PRACOVNI_DESKA", cut_many(wt, [cut_s, cut_h]), sub, "worktop", "custom", "pracovní deska 38", "HPL")
    # dřez (nerez, hloubka 180) a baterie
    sk = box(sink_c[0] - 250, sink_c[0] + 250, sink_c[1] - 210, sink_c[1] + 210, ztop, ztop + 2)
    sk = sk.cut(box(sink_c[0] - 238, sink_c[0] + 238, sink_c[1] - 198, sink_c[1] + 198, ztop - 1, ztop + 3))
    bowl = box(sink_c[0] - 240, sink_c[0] + 240, sink_c[1] - 200, sink_c[1] + 200, ztop - 180, ztop)
    bowl = bowl.cut(box(sink_c[0] - 238, sink_c[0] + 238, sink_c[1] - 198, sink_c[1] + 198, ztop - 178, ztop + 1))
    h.add("SAN_DREZ", sk.fuse(bowl).clean(), sub, "chrome", "purchased", "dřez nerez 480x400", "nerez")
    G.sink_out = (sink_c[0], sink_c[1], ztop - 180)
    bx, by = sink_c[0], YK - 60
    bat = cyl(22, 300, (bx, by, ztop)).fuse(tube2((bx, by, ztop + 280), (bx, by - 220, ztop + 280), 24, 0))
    h.add("SAN_BATERIE_DREZ", bat, sub, "chrome", "purchased", "páková dřezová baterie", "mosaz Cr")
    G.sink_tap = (bx, by)
    h.add("SPOTR_VARNA_DESKA", box(hob_c[0] - 290, hob_c[0] + 290, hob_c[1] - 255, hob_c[1] + 255, ztop, ztop + 6),
          sub, "black", "purchased", "indukční deska 60 (400 V)", "sklokeramika")
    h.add("SPOTR_VARNA_DESKA_TELO", box(hob_c[0] - 270, hob_c[0] + 270, hob_c[1] - 235, hob_c[1] + 235, ztop - 50,
                                         ztop), sub, "black", "purchased", "indukční deska - spodek", "plast")
    # horní skříňka + vestavná digestoř nad varnou deskou
    # spodek digestoře min. 650 mm nad indukční deskou -> skříňka nad deskou kratší
    zu1 = zf + 2170
    zh0 = ztop + 6 + 660
    zu0 = zh0 + 180
    fr = Frame("-y", kt.x0, kt.x0 + 600, YK - 350, YK)
    cabinet(h, "KUCH_HORNI", sub, fr, zu0, zu1, [("door_l", 0, 600, zu0, zu1)], plinth=0)
    h.add("SPOTR_DIGESTOR", box(kt.x0 + 2, kt.x0 + 598, YK - 330, YK - 10, zh0, zu0), sub, "chrome", "purchased",
          "výsuvná digestoř (recirkulace)", "nerez")
    # vysoká skříň s lednicí
    fr = Frame("-y", kt.x1 - 600, kt.x1, YK - D + 20, YK)
    ztall = zf + 2200
    cabinet(h, "KUCH_VYSOKA", sub, fr, zf, ztall,
            [("door_r", 0, 600, zf + pl, zf + pl + 1300), ("door_r", 0, 600, zf + pl + 1300, ztall)], plinth=pl)
    h.add("SPOTR_LEDNICE", fr.box(T18 + 2, 600 - T18 - 2, 22, 560, zf + pl + T18, zf + pl + 1770), sub, "white",
          "purchased", "vestavná kombinovaná lednice 177", "plast + ocel")
    # zástěna za linkou (pod oknem jen do parapetu)
    zs1 = zf + 1450
    win = [op for op in G.openings if op[0] == "OKNO_KUCHYN_SEVER"]
    parts = [box(kt.x0, kt.x0 + 600, YK - 10, YK, ztop, zs1)]
    if win:
        _, _, wu0, wu1, wz0, wz1, _ = win[0]
        parts.append(box(kt.x0 + 600, kt.x0 + 2400, YK - 10, YK, ztop, wz0))
    h.add("KUCH_ZASTENA", fuse_all(parts), sub, "white", "custom", "zástěna kompakt 10", "HPL kompakt")


def build_living(h, G):
    zf = G.ZF
    sub = "Nabytek/Obyvak"
    yi2, yi1 = G.YI["K2"], G.YI["K1"]
    x0 = G.X_ROOMS + G.PT
    # sedačka čelem k jihu (výhled na terasu)
    # sedačka 2000 + jídelní stůl 1400 vedle sebe: ve V2 je obývák kratší -> sedačka blíž k příčce pokojů
    sx0 = max(x0 + 100, min(x0 + 500, G.X_LIVING - 4250))
    sx1 = sx0 + 2000
    G.sofa_x1 = sx1
    sy1 = yi2[1] - 50
    sy0 = sy1 - 900
    h.add("SEDACKA_ZAKLAD", box(sx0, sx1, sy0, sy1, zf + 60, zf + 250), sub, "fabric", "purchased", "sedačka 3místná",
          "dřevo + pěna")
    for i in range(3):
        a = sx0 + 150 + i * (sx1 - sx0 - 300) / 3
        b = a + (sx1 - sx0 - 300) / 3
        h.add(f"SEDACKA_SEDAK_{i + 1}", box(a + 2, b - 2, sy0 + 20, sy1 - 220, zf + 250, zf + 430), sub, "fabric",
              "purchased", "sedák", "PUR pěna")
        h.add(f"SEDACKA_OPERAK_{i + 1}", box(a + 2, b - 2, sy1 - 220, sy1, zf + 250, zf + 800), sub, "fabric",
              "purchased", "opěrák", "PUR pěna")
    h.add("SEDACKA_PODRUCKA_L", box(sx0, sx0 + 150, sy0, sy1, zf + 250, zf + 600), sub, "fabric", "purchased",
          "područka", "pěna")
    h.add("SEDACKA_PODRUCKA_P", box(sx1 - 150, sx1, sy0, sy1, zf + 250, zf + 600), sub, "fabric", "purchased",
          "područka", "pěna")
    for j, (xa, ya) in enumerate(((sx0 + 40, sy0 + 40), (sx1 - 80, sy0 + 40), (sx0 + 40, sy1 - 80),
                                  (sx1 - 80, sy1 - 80))):
        h.add(f"SEDACKA_NOHA_{j + 1}", box(xa, xa + 40, ya, ya + 40, zf, zf + 60), sub, "furn_dark", "purchased",
              "noha", "dřevo")
    # konferenční stolek
    cx = (sx0 + sx1) / 2
    h.add("STOLEK_DESKA", box(cx - 500, cx + 500, sy0 - 700, sy0 - 200, zf + 400, zf + 425), sub, "furn", "custom",
          "stolek 1000x500", "dub")
    for j, (xa, ya) in enumerate(((cx - 480, sy0 - 680), (cx + 450, sy0 - 680), (cx - 480, sy0 - 230),
                                  (cx + 450, sy0 - 230))):
        h.add(f"STOLEK_NOHA_{j + 1}", box(xa, xa + 30, ya, ya + 30, zf, zf + 400), sub, "furn_dark", "custom", "noha",
              "ocel")
    # jídelní stůl 1400 x 800 + 4 židle
    # průchod mezi linkou a opěradly severních židlí >= 900 mm (dřív 176 mm: zásuvky linky nešly vysunout)
    y_kitchen = G.kitchen.y1 - 600 - 20          # líc pracovní desky
    ty1 = y_kitchen - 900 - 340                  # 340 = přesah židle (odsazení 120 + polovina 220)
    ty0 = ty1 - 800
    tx0 = max(G.X_LIVING - 2150, G.sofa_x1 + 100)     # východně od sedačky
    tx1 = tx0 + 1400
    h.add("JIDELNI_STUL_DESKA", box(tx0, tx1, ty0, ty1, zf + 725, zf + 755), sub, "furn", "custom", "stůl 1400x800",
          "dub masiv")
    for j, (xa, ya) in enumerate(((tx0 + 50, ty0 + 50), (tx1 - 110, ty0 + 50), (tx0 + 50, ty1 - 110),
                                  (tx1 - 110, ty1 - 110))):
        h.add(f"JIDELNI_STUL_NOHA_{j + 1}", box(xa, xa + 60, ya, ya + 60, zf, zf + 725), sub, "furn", "custom",
              "noha 60x60", "dub")
    for j, (xc, yc) in enumerate((((tx0 + tx1) / 2 - 350, ty0 - 120), ((tx0 + tx1) / 2 + 350, ty0 - 120),
                                  ((tx0 + tx1) / 2 - 350, ty1 + 120), ((tx0 + tx1) / 2 + 350, ty1 + 120))):
        chair(h, f"JIDELNI_ZIDLE_{j + 1}", xc, yc, zf, sub)


# ---------------------------------------------------------------- ložnice

def build_bedroom(h, G):
    zf = G.ZF
    sub = "Nabytek/Loznice"
    yi = G.YI["K2"]
    xe = G.XI[1]
    bx0, bx1 = xe - 2100, xe
    by0, by1 = yi[0] + 50, yi[0] + 1750
    rails = [box(bx0, bx1 - 60, by0, by0 + 30, zf + 150, zf + 400), box(bx0, bx1 - 60, by1 - 30, by1, zf + 150, zf + 400),
             box(bx0, bx0 + 30, by0 + 30, by1 - 30, zf + 150, zf + 400)]
    h.add("POSTEL_160_RAM", fuse_all(rails), sub, "furn", "custom", "rám postele 160x200", "dub")
    h.add("POSTEL_160_CELO", box(bx1 - 60, bx1, by0, by1, zf, zf + 850), sub, "furn", "custom", "čelo 850", "dub")
    for j, (xa, ya) in enumerate(((bx0, by0), (bx0, by1 - 60), (bx1 - 120, by0), (bx1 - 120, by1 - 60))):
        h.add(f"POSTEL_160_NOHA_{j + 1}", box(xa, xa + 60, ya, ya + 60, zf, zf + 150), sub, "furn", "custom", "noha",
              "dub")
    h.add("POSTEL_160_ROST", box(bx0 + 30, bx1 - 60, by0 + 30, by1 - 30, zf + 300, zf + 340), sub, "wood",
          "purchased", "lamelový rošt 2x 80x200", "buk")
    h.add("POSTEL_160_MATRACE", box(bx0 + 35, bx1 - 65, by0 + 35, by1 - 35, zf + 340, zf + 560), sub, "mattress",
          "purchased", "matrace 160x200x22", "pěna")
    if yi[1] - by1 >= 480:
        h.add("NOCNI_STOLEK", box(xe - 450, xe, by1 + 80, by1 + 480, zf, zf + 500), sub, "furn", "custom",
              "noční stolek", "dub")
    wd = min(1100.0, G.doors_int["LOZNICE"][1] - 150 - yi[0])
    fr = Frame("+x", G.X_LIVING + G.PT, G.X_LIVING + G.PT + 600, yi[0], yi[0] + wd)
    cabinet(h, "SATNI_SKRIN", sub, fr, zf, zf + 2300,
            [("door_l", 0, wd / 2, zf + 80, zf + 2300), ("door_r", wd / 2, wd, zf + 80, zf + 2300)], plinth=80,
            front_col="furn_white")


# ---------------------------------------------------------------- zádveří / technika

def build_hall(h, G):
    zf = G.ZF
    sub = "Nabytek/Zadveri"
    c = G.coat
    fr = Frame("+y", c.x0, c.x1, c.y0, c.y1)
    cabinet(h, "SATNA", sub, fr, zf, zf + 2200,
            [("door_l", 0, 550, zf + 450, zf + 2200), ("door_r", 550, 1100, zf + 450, zf + 2200),
             ("door_l", 0, 550, zf + 80, zf + 450), ("door_r", 550, 1100, zf + 80, zf + 450)], plinth=80,
            front_col="furn_white")
    w = G.washer
    s2 = "Sanita/Technika"
    h.add("SPOTR_PRACKA", box(w.x0, w.x1, w.y0, w.y1 - 30, zf + 10, zf + 860), s2, "white", "purchased",
          "pračka 6 kg 600x600x850", "plech")
    h.add("SPOTR_PRACKA_DVIRKA", cyl(160, 30, ((w.x0 + w.x1) / 2, w.y0 - 30, zf + 450), (0, 1, 0)), s2, "chrome",
          "purchased", "dvířka pračky", "sklo + plast")
    h.add("SPOTR_SPOJOVACI_SADA", box(w.x0, w.x1, w.y0, w.y1 - 30, zf + 860, zf + 880), s2, "white", "purchased",
          "spojovací sada pračka-sušička", "plech")
    h.add("SPOTR_SUSICKA", box(w.x0, w.x1, w.y0, w.y1 - 30, zf + 880, zf + 1730), s2, "white", "purchased",
          "sušička s TČ 600x600x850", "plech")
    for j, xx in enumerate((w.x0 + 40, w.x1 - 80)):
        for k_, yy in enumerate((w.y0 + 40, w.y1 - 110)):
            h.add(f"SPOTR_PRACKA_NOZKA_{j + 1}{k_ + 1}", box(xx, xx + 40, yy, yy + 40, zf, zf + 10), s2, "rubber",
                  "purchased", "nožka", "pryž")
    b = G.boiler
    h.add("TECH_BOJLER_TC_150L", cyl(b.r, 1450, (b.x, b.y, zf + 30)), s2, "white", "purchased",
          "zásobník TV s TČ 150 l Ø560", "smaltovaná ocel + PUR")
    h.add("TECH_BOJLER_TC_JEDNOTKA", cyl(b.r, 250, (b.x, b.y, zf + 1480)), s2, "furn_dark", "purchased",
          "tepelné čerpadlo bojleru (horní díl)", "plast")
    for j, ang in enumerate((0, 120, 240)):
        xa = b.x + (b.r - 40) * math.cos(math.radians(ang + 45))
        ya = b.y + (b.r - 40) * math.sin(math.radians(ang + 45))
        h.add(f"TECH_BOJLER_NOZKA_{j + 1}", cyl(20, 30, (xa, ya, zf)), s2, "rubber", "purchased", "nožka", "ocel")


# ---------------------------------------------------------------- koupelna

def build_bathroom(h, G):
    zf = G.ZF
    sub = "Sanita/Koupelna"
    sh = G.shower
    t = 8.0
    # obklad (keramika 8 mm vč. lepidla) ve sprše a za umyvadlem
    # obklad sprchy do 2100 nad podlahu (hlavice v ~2,1 m), jen kolem okna koupelny vynechaný otvor
    zt_sh = zf + 2100
    tile_e = box(sh.x1 - t, sh.x1, sh.y0, sh.y1, zf, zt_sh)
    for op in G.openings:
        if op[0] == "OKNO_KOUPELNA" and op[1] == "E":
            tile_e = tile_e.cut(box(sh.x1 - t - 1, sh.x1 + 1, op[2], op[3], op[4], op[5]))
    h.add("OBKLAD_SPRCHA_VYCHOD", tile_e, sub, "tile_wall", "custom", "obklad 8", "keramika")
    h.add("OBKLAD_SPRCHA_JIH", box(sh.x0, sh.x1 - t, sh.y0, sh.y0 + t, zf, zt_sh), sub, "tile_wall", "custom",
          "obklad 8", "keramika")
    bs = G.basin
    h.add("OBKLAD_UMYVADLO", box(max(bs.x - 450, G.X_TECH + G.PT), min(bs.x + 450, sh.x0), bs.y, bs.y + t, zf, zf + 1300), sub, "tile_wall", "custom",
          "obklad 8", "keramika")
    # sprchová vanička 900x900 (výpusť v poli mezi příčníky) + zástěna
    tx0, tx1, ty0, ty1 = sh.x0, sh.x1 - t, sh.y0 + t, sh.y1
    tray = box(tx0, tx1, ty0, ty1, zf, zf + 40)
    dx, dy = G.shower_drain
    tray = tray.cut(cyl(45, 50, (dx, dy, zf - 5)))
    h.add("SAN_SPRCHOVA_VANICKA", tray, sub, "ceramic", "purchased", "vanička 900x900 litý mramor", "litý mramor")
    h.add("SAN_SPRCHA_VYPUST_KRYT", cyl(55, 3, (dx, dy, zf + 40)), sub, "chrome", "purchased", "kryt výpusti", "nerez")
    gl = 8.0
    h.add("SAN_ZASTENA_PEVNA", box(tx0, tx0 + gl, ty0 + 450, ty1 - 2, zf + 40, zf + 2000), sub, "glass", "purchased",
          "pevná stěna ESG 8", "sklo")
    h.add("SAN_ZASTENA_DVERE", box(tx0, tx0 + gl, ty0 + 10, ty0 + 448, zf + 40, zf + 2000), sub, "glass", "purchased",
          "dveře ESG 8", "sklo")
    for j, zp in enumerate((zf + 300, zf + 1400)):
        h.add(f"SAN_ZASTENA_ZAVES_{j + 1}", box(tx0, tx0 + gl, ty0, ty0 + 10, zp, zp + 80), sub, "chrome", "purchased",
              "závěs sklo-zeď", "nerez")
    h.add("SAN_ZASTENA_PROFIL", box(tx0 + gl, tx1, ty1 - 30, ty1, zf + 1980, zf + 2000), sub, "chrome", "purchased",
          "stabilizační tyč", "Al")
    h.motion["SAN_ZASTENA_DVERE"] = {"motion": {"type": "hinge", "range": [0, 90], "pin": "SAN_ZASTENA_ZAVES_1"}}
    # instalační předstěna WC (modul + SDK H2 + obklad)
    ww = G.wc_wall
    wz1 = zf + 1200
    fr_ = fuse_all([box(ww.x1 - 150, ww.x1 - 20, G.wc.y - 250, G.wc.y - 210, zf, zf + 1120),
                    box(ww.x1 - 150, ww.x1 - 20, G.wc.y + 210, G.wc.y + 250, zf, zf + 1120),
                    box(ww.x1 - 60, ww.x1 - 20, G.wc.y - 210, G.wc.y + 210, zf + 1090, zf + 1120),
                    box(ww.x1 - 60, ww.x1 - 20, G.wc.y - 210, G.wc.y + 210, zf + 450, zf + 480)])
    h.add("WC_MODUL_RAM", fr_, sub, "galv",
          "purchased", "podomítkový WC modul 1120", "ocel Zn")
    h.add("WC_MODUL_NADRZ", box(ww.x1 - 145, ww.x1 - 30, G.wc.y - 210, G.wc.y + 210, zf + 700, zf + 1080), sub,
          "white", "purchased", "splachovací nádržka", "PE")
    front = box(ww.x0, ww.x0 + 12.5, ww.y0, ww.y1, zf, wz1)
    for c in (box(ww.x0 - 1, ww.x0 + 14, G.wc.y - 120, G.wc.y + 120, zf + 160, zf + 420),
              box(ww.x0 - 1, ww.x0 + 14, G.wc.y - 120, G.wc.y + 120, zf + 950, zf + 1100)):
        front = front.cut(c)
    h.add("WC_PREDSTENA_SDK_CELO", front, sub, "sdk_h", "custom", "SDK H2 2x12,5", "sádrokarton")
    h.add("WC_PREDSTENA_SDK_HORNI", box(ww.x0, ww.x1, ww.y0, ww.y1, wz1, wz1 + 12.5), sub, "sdk_h", "custom",
          "SDK H2", "sádrokarton")
    h.add("WC_PREDSTENA_OBKLAD", box(ww.x0 - t, ww.x0, ww.y0, ww.y1, zf, wz1).cut(
        box(ww.x0 - t - 1, ww.x0 + 1, G.wc.y - 120, G.wc.y + 120, zf + 950, zf + 1100)).cut(
        box(ww.x0 - t - 1, ww.x0 + 1, G.wc.y - 120, G.wc.y + 120, zf + 160, zf + 420)), sub, "tile_wall", "custom",
        "obklad 8", "keramika")
    h.add("WC_PREDSTENA_OBKLAD_HORNI", box(ww.x0 - t, ww.x1, ww.y0, ww.y1, wz1 + 12.5, wz1 + 12.5 + t), sub,
          "tile_wall", "custom", "obklad 8", "keramika")
    # závěsné WC + sedátko + ovládací tlačítko
    wx = ww.x0 - t
    bowl = box(wx - 540, wx, G.wc.y - 180, G.wc.y + 180, zf + 260, zf + 400)
    bowl = bowl.fuse(box(wx - 300, wx, G.wc.y - 150, G.wc.y + 150, zf + 160, zf + 260)).clean()
    h.add("SAN_WC_ZAVESNE", bowl, sub, "ceramic", "purchased", "závěsné WC rimless 540", "keramika")
    h.add("SAN_WC_SEDATKO", box(wx - 530, wx - 60, G.wc.y - 175, G.wc.y + 175, zf + 400, zf + 420), sub, "white",
          "purchased", "sedátko softclose", "duroplast")
    for j, yp in enumerate((G.wc.y - 160, G.wc.y + 120)):
        h.add(f"SAN_WC_SEDATKO_CEP_{j + 1}", cyl(6, 40, (wx - 54, yp, zf + 406), (0, 1, 0)).fuse(
            box(wx - 60, wx - 48, yp, yp + 40, zf + 400, zf + 412)).clean(), sub, "chrome",
              "purchased", "čep sedátka", "nerez")
    h.motion["SAN_WC_SEDATKO"] = {"motion": {"type": "hinge", "range": [0, 100], "pin": "SAN_WC_SEDATKO_CEP_1"}}
    h.add("SAN_WC_TLACITKO_RAMECEK", box(wx, ww.x1 - 145, G.wc.y - 110, G.wc.y + 110, zf + 960, zf + 1090), sub, "white",
          "purchased", "montážní rámeček a táhla ovládání", "plast")
    h.add("SAN_WC_TLACITKO", box(wx - 10, wx, G.wc.y - 120, G.wc.y + 120, zf + 950, zf + 1100), sub, "chrome",
          "purchased", "ovládací tlačítko 2 množství", "plast Cr")
    # umyvadlo se skříňkou, zrcadlo
    bx, by = bs.x, bs.y + t
    fr = Frame("+y", bx - 250, bx + 250, by, by + 420)
    cabinet(h, "SKRINKA_UMYVADLO", sub, fr, zf + 350, zf + 800, [("drawer", 0, 500, zf + 350, zf + 800)],
            plinth=0, std="skříňka pod umyvadlo 500", drawer_back=150.0, drawer_top=zf + 730)
    basin = box(bx - 255, bx + 255, by, by + 440, zf + 800, zf + 850)
    basin = basin.cut(box(bx - 210, bx + 210, by + 50, by + 400, zf + 815, zf + 851))
    basin = basin.cut(cyl(18, 60, (bx, by + 30, zf + 795)))      # otvor pro baterii a flexi hadice
    h.add("SAN_UMYVADLO", basin, sub, "ceramic", "purchased", "umyvadlo nábytkové 500", "keramika")
    h.add("SAN_BATERIE_UMYVADLO", cyl(20, 180, (bx, by + 30, zf + 850)).fuse(
        tube2((bx, by + 30, zf + 1010), (bx, by + 150, zf + 1010), 20, 0)), sub, "chrome", "purchased",
        "umyvadlová baterie", "mosaz Cr")
    h.add("ZRCADLO_KOUPELNA", box(bx - 300, bx + 300, bs.y, bs.y + 6, zf + 1350, zf + 2050), sub, "glass", "purchased",
          "zrcadlo s LED 600x700", "sklo")


def build(h, G):
    """Díly typu custom (korpusy, obklady, zástěna, předstěna) se vyříznou prostupy rozvodů."""
    orig = h.add

    def add_cut(name, shape, sub="", color_=None, typ="custom", std=None, mat=None, loc=None, pieces=False):
        if typ == "custom" and loc is None and G.pen:
            shape = cut_many(shape, G.pen)
        return orig(name, shape, sub, color_, typ, std, mat, loc, pieces=pieces)
    h.add = add_cut
    try:
        _build(h, G)
    finally:
        h.add = orig


def _build(h, G):
    build_rooms_ab(h, G)
    build_kitchen(h, G)
    build_living(h, G)
    build_bedroom(h, G)
    build_hall(h, G)
    build_bathroom(h, G)
