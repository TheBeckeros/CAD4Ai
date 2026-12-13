"""Exteriér: terén, terasa a vstupní podesta (zemní vruty s U patkami, sloupky, trámy, rošt, prkna, zábradlí, schody).

Jak drží zábradlí (předběžně, q = 1,0 kN/m ve výšce madla, sloupky po ~1 m, M = 1,2 kNm na sloupek):
- sloupek 60x60x3 má přivařenou desku P8 přišroubovanou 4x M12 skrz obvodový trám 45x240,
- jižní / severní strana: horní šrouby jdou do dvou úhelníků na bocích nosníku roštu (tah podél vlákna, 2x M10 dvojstřižně),
  dolní konec tlačí přes dřevěnou rozpěru do trámu; rameno 165 mm -> tah 7,3 kN na dvojici,
- východ / západ: sloupek stojí proti čelu trámu 100x160, úhelníky P6 na obou bocích trámu, 2x M12 skrz trám.
Zábradlí je tedy kotvené do nosné konstrukce, ne do krajního prkna.
"""
import cadquery as cq

from lib_common import box, cyl, cyl2, cut_many, tube2, fuse_all, prism_yz, prism_xz, V

T_B, H_J, H_T = 28.0, 95.0, 160.0      # prkno, výška roštu, výška trámu
RT, RH = 45.0, 240.0                   # obvodový trám 45 x 240
BW, BG = 140.0, 7.0                    # prkno 140, mezera 7
PL = 8.0                               # patní deska sloupku zábradlí
PS = 60.0                              # sloupek zábradlí 60x60x3
H_R = 1000.0                           # spodek madla nad podlahou (horní hrana 1045 mm)
Z_HEAD = 150.0                         # hlava vrutu nad terénem


def deck_depth(d):
    """Hloubka plošiny v celých prknech (prkna kryjí i obvodový trám na volné straně)."""
    n = int(round((d + RT + BG) / (BW + BG)))
    return n * (BW + BG) - BG - RT


def _screw(h, name, x, y, ztop, sub):
    """Zemní vrut Ø76 s přírubou a U patkou pro sloupek 100x100."""
    u = box(x - 75, x + 75, y - 75, y + 75, ztop - 10, ztop).fuse(
        box(x - 40, x + 40, y - 55, y - 50, ztop - 1, ztop + 110), box(x - 40, x + 40, y + 50, y + 55, ztop - 1, ztop + 110))
    bolts = [cyl2((x, y - 62, ztop + zz), (x, y + 62, ztop + zz), 5) for zz in (40, 85)]
    h.add(f"{name}_HLAVA", u.clean().cut(*bolts), sub, "galv", "purchased", "hlava vrutu 150x150x10 s U patkou 100",
          "S235 Zn")
    h.add(f"{name}_PATKA_SROUBY", cq.Compound.makeCompound(bolts), sub, "galv", "fastener", "2x svorník M10x130 + matice",
          "8.8 Zn", pieces=True)
    body = tube2((x, y, ztop - 1400), (x, y, ztop - 10), 76, 4)
    tip = cq.Solid.makeCone(38, 2, 250, V(x, y, ztop - 1400), V(0, 0, -1))
    h.add(name, body.fuse(tip).clean(), sub, "galv", "purchased", "zemní vrut 76x1400", "S235 Zn")
    return bolts


def _spread(a, b, step):
    n = max(1, int(round((b - a) / step)))
    return [a + i * (b - a) / n for i in range(n + 1)]


def _bars(along, a, b, p0, p1, z0, z1, w=16.0, gap=100.0):
    """Výplň zábradlí: svislé pruty w x w s mezerou <= gap (ČSN 74 3305: otvor max. 120 mm), přivařené na pásnice."""
    n = max(1, int(-(-(b - a - w) // (w + gap))))
    pitch = (b - a - w) / n
    out = []
    for i in range(n + 1):
        u = a + i * pitch
        out.append(box(u, u + w, p0, p1, z0, z1) if along == "x" else box(p0, p1, u, u + w, z0, z1))
    return out


class Deck:
    """Plošina na zemních vrutech: free = volné strany s obvodovým trámem, rails = strany se zábradlím."""

    def __init__(self, h, G, nm, x0, x1, y0, y1, ztop, sub, rows_y, cols_x, free, rails, steps=None):
        self.h, self.G, self.nm, self.sub = h, G, nm, sub
        self.x0, self.x1, self.y0, self.y1, self.ztop = x0, x1, y0, y1, ztop
        self.rows, self.cols, self.free, self.rails, self.steps = rows_y, cols_x, free, rails, steps
        self.zj1 = ztop - T_B
        self.zj0 = self.zj1 - H_J
        self.zb0 = self.zj0 - H_T
        self.zr1, self.zr0 = self.zj1, self.zj1 - RH
        self.holes = []          # šrouby: díry do trámů, roštu, obvodových trámů a sloupků
        self.posts = []
        self.build()

    def add(self, nm, *a, **k):
        self.h.add(f"{self.nm}_{nm}", *a, **k)

    def bolt(self, nm, segs, std):
        sh = [cyl2(a, b, r) for a, b, r in segs]
        self.holes += sh
        self.add(nm, cq.Compound.makeCompound(sh), self.sub, "galv", "fastener", std, "8.8 Zn", pieces=len(sh) > 1)

    def build(self):
        h, sub, zg = self.h, self.sub, self.G.Z_GROUND
        x0, x1, y0, y1 = self.x0, self.x1, self.y0, self.y1
        bx0 = x0 - (RT if "W" in self.free else 0)
        bx1 = x1 + (RT if "E" in self.free else 0)
        by0 = y0 - (RT if "S" in self.free else 0)
        by1 = y1 + (RT if "N" in self.free else 0)
        # nosníky roštu podél y á 500
        self.jx = []
        x = x0 + 22.5
        while x < x1 - 22.5 - 150:
            self.jx.append(x)
            x += 500.0
        self.jx.append(x1 - 22.5)
        # ---- vruty, sloupky, příložky sloupek–trám
        zh = zg + Z_HEAD
        post_cut = []
        for i, x in enumerate(self.cols):
            for j, y in enumerate(self.rows):
                sn = f"VRUT_{i + 1}{j + 1}"
                bs = _screw(h, f"{self.nm}_{sn}", x, y, zh, sub)
                zc = self.zb0
                segs = [((x, y - 64, zc - 22), (x, y + 64, zc - 22), 5), ((x - 25, y - 64, zc + 60), (x - 25, y + 64, zc + 60), 5),
                        ((x + 25, y - 64, zc + 60), (x + 25, y + 64, zc + 60), 5)]
                self.bolt(f"{sn}_PRILOZKY_SROUBY", segs, "3x svorník M10x130 + matice")
                pr = [box(x - 45, x + 45, ya, ya + 5, zc - 40, zc + 90).cut(*self.holes[-3:]) for ya in (y - 55, y + 50)]
                self.add(f"{sn}_PRILOZKY", cq.Compound.makeCompound(pr), sub, "galv", "purchased",
                         "2x příložka P5 90x130 sloupek–trám", "S235 Zn", pieces=True)
                self.add(f"{sn}_SLOUPEK", box(x - 50, x + 50, y - 50, y + 50, zh, zc).cut(*bs, *self.holes[-3:]), sub,
                         "kvh", "custom", "sloupek KVH 100x100", "C24 impregnovaný")
        # ---- zábradlí: sloupky a jejich kotvení (nejdřív, ať mají trámy díry)
        rims = []
        for side in self.free:
            rim = {"S": (bx0, bx1, y0 - RT, y0), "N": (bx0, bx1, y1, y1 + RT), "W": (x0 - RT, x0, y0, y1),
                   "E": (x1, x1 + RT, y0, y1)}[side]
            rims.append((side, box(*rim, self.zr0, self.zr1)))
        joist_l = {}
        for side in self.rails:
            if side in "SN":
                self._rail_y(side, joist_l)
            else:
                self._rail_x(side)
        # ---- trámy, rošt, úhelníky roštu na trámech
        for j, y in enumerate(self.rows):
            self.add(f"TRAM_{j + 1}", cut_many(box(x0, x1, y - 50, y + 50, self.zb0, self.zj0), self.holes), sub, "kvh",
                     "custom", "trám KVH 100x160", "C24 impregnovaný")
        for k, x in enumerate(self.jx):
            self.add(f"ROST_{k + 1:02d}", cut_many(box(x - 22.5, x + 22.5, y0, y1, self.zj0, self.zj1), self.holes), sub,
                     "kvh", "custom", "rošt 45x95 á 500", "C24 impregnovaný")
            br = []
            for j, y in enumerate(self.rows):
                if (k, j) in joist_l:
                    continue
                s = 1 if k < len(self.jx) - 1 else -1
                xa = x + s * 22.5
                br.append(box(min(xa, xa + s * 2), max(xa, xa + s * 2), y - 20, y + 20, self.zj0, self.zj0 + 60).fuse(
                    box(min(xa, xa + s * 60), max(xa, xa + s * 60), y - 20, y + 20, self.zj0, self.zj0 + 2)).clean())
            self.add(f"ROST_{k + 1:02d}_UHELNIKY", cq.Compound.makeCompound(br), sub, "galv", "fastener",
                     "úhelník 60x60x40x2 + 8 vrutů 5x40 na každém trámu", "S250 Zn", pieces=True)
        for side, rim in rims:
            self.add(f"OBVODOVY_TRAM_{side}", cut_many(rim, self.holes), sub, "kvh", "custom", "obvodový trám KVH 45x240",
                     "C24 impregnovaný")
        # vruty obvodového trámu do čel roštu (jih / sever) a do krajního nosníku
        # ---- prkna podél x v celých šířkách, 2 vruty A4 5x60 do každého nosníku
        n = int(round((by1 - by0 + BG) / (BW + BG)))
        g = (by1 - by0 - n * BW) / (n - 1)
        for k in range(n):
            y = by0 + k * (BW + g)
            self.add(f"PRKNO_{k + 1:02d}", box(bx0, bx1, y, y + BW, self.zj1, self.ztop), sub, "larch", "custom",
                     f"terasové prkno 28x140, mezera {g:.1f}, 2x vrut A4 5x60 na nosník", "modřín sibiřský")

    # ------------------------------------------------ zábradlí podél x (jih / sever)
    def _rail_y(self, side, joist_l):
        s = -1 if side == "S" else 1
        ye = self.y0 if side == "S" else self.y1            # líc roštu
        yr = ye + s * RT                                    # vnější líc obvodového trámu
        yp = yr + s * PL                                    # vnitřní líc sloupku
        z0, z1 = self.zr0 + 20, self.zj1 - 5
        zu, zl = self.zj1 - 30, self.zr0 + 45
        inner = [x for x in self.jx[1:-1]]
        if self.steps and self.steps[0] == side:
            a, b = self.steps[1], self.steps[2]
            left = [x for x in inner if x < a]
            right = [x for x in inner if x > b]
            groups = [(left, self.x0 - RT - PL - PS, left[-1] + PS / 2), (right, right[0] - PS / 2, self.x1 + RT + PL + PS)]
        else:
            groups = [(inner, self.x0 - RT - PL - PS, self.x1 + RT + PL + PS)]
        jn = 0 if side == "S" else len(self.rows) - 1
        yb = self.rows[jn] + s * 50                         # líc krajního trámu
        for gi, (xs, a, b) in enumerate(groups):
            xs = _pick(xs, 1050.0)
            for x in xs:
                k = self.jx.index(x)
                joist_l[(k, jn)] = True
                pn = f"ZABRADLI_{side}_SL_{int(x)}"
                # úhelníky na bocích nosníku: rameno na trám + rameno podél nosníku
                ang = []
                yi = ye - s * 215
                for sx in (-1, 1):
                    xa, xb_ = x + sx * 22.5, x + sx * 28.5
                    ang.append(box(min(xa, xb_), max(xa, xb_), min(ye, yi), max(ye, yi), self.zj0 + 3, self.zj1 - 5).fuse(
                        box(min(xa, x + sx * 75), max(xa, x + sx * 75), min(ye, ye - s * 6), max(ye, ye - s * 6),
                            self.zj0 + 3, self.zj1 - 5)).clean())
                segs = [((x + sx * 48, yp, z), (x + sx * 48, ye - s * (6 if z == zu else 0) - s * 10, z), 6)
                        for sx in (-1, 1) for z in (zu, zl)]
                self.bolt(f"{pn}_SROUBY_M12", segs, "4x šroub M12x90 + velkoplošná podložka + matice")
                self.bolt(f"{pn}_SROUBY_M10", [((x - 36, ye - s * d, self.zj0 + 48), (x + 36, ye - s * d, self.zj0 + 48), 5)
                                               for d in (60, 180)], "2x svorník M10x80 skrz nosník a oba úhelníky")
                cut_ = self.holes[-6:]
                self.add(f"{pn}_UHELNIKY", cq.Compound.makeCompound([a_.cut(*cut_) for a_ in ang]), self.sub, "galv",
                         "custom", "2x úhelník P6 215x75x87", "S235 Zn", pieces=True)
                # rozpěra: tlak dolního konce sloupku do trámu
                self.add(f"{pn}_ROZPERA", box(x - 35, x + 35, min(ye, yb), max(ye, yb), self.zr0 + 12, self.zj0 - 25).cut(*cut_),
                         self.sub, "kvh", "custom", "rozpěra KVH 70x100", "C24 impregnovaný")
                self._post(pn, x, (yr + yp) / 2, "y", s, z0, z1, cut_)
            self._panel(side, gi, "x", xs, a, b, yp, s)

    # ------------------------------------------------ zábradlí podél y (západ / východ): sloupky proti čelům trámů
    def _rail_x(self, side):
        s = -1 if side == "W" else 1
        xe = self.x0 if side == "W" else self.x1
        xr = xe + s * RT
        xp = xr + s * PL
        z0, z1 = self.zr0 + 3, self.zj1 - 5
        zu, zl = self.zj0 - 25, self.zr0 + 30
        for y in self.rows:
            pn = f"ZABRADLI_{side}_SL_{int(y)}"
            ang = []
            xi = xe - s * 190
            for sy in (-1, 1):
                ya, yb_ = y + sy * 50, y + sy * 56
                ang.append(box(min(xe, xi), max(xe, xi), min(ya, yb_), max(ya, yb_), self.zr0 + 5, self.zj0 - 4).fuse(
                    box(min(xe, xe - s * 6), max(xe, xe - s * 6), min(ya, y + sy * 105), max(ya, y + sy * 105),
                        self.zr0 + 5, self.zj0 - 4)).clean())
            segs = [((xp, y + sy * 78, z), (xe - s * 16, y + sy * 78, z), 6) for sy in (-1, 1) for z in (zu, zl)]
            self.bolt(f"{pn}_SROUBY_M12", segs, "4x šroub M12x90 + podložka + matice")
            self.bolt(f"{pn}_SROUBY_TRAM", [((xe - s * d, y - 64, (zu + zl) / 2), (xe - s * d, y + 64, (zu + zl) / 2), 6)
                                            for d in (45, 160)], "2x svorník M12x130 skrz trám a oba úhelníky")
            cut_ = self.holes[-6:]
            self.add(f"{pn}_UHELNIKY", cq.Compound.makeCompound([a_.cut(*cut_) for a_ in ang]), self.sub, "galv", "custom",
                     "2x úhelník P6 190x55x110", "S235 Zn", pieces=True)
            self._post(pn, (xr + xp) / 2, y, "x", s, z0, z1, cut_)
        a = self.y0 - (RT + PL + PS if "S" in self.rails else 0)
        b = self.y1 + (RT + PL + PS if "N" in self.rails else 0)
        self._panel(side, 0, "y", list(self.rows), a, b, xp, s)

    def _post(self, pn, x, y, axis, s, z0, z1, cut_):
        """Sloupek 60x60x3 s přivařenou deskou P8; (x, y) = střed desky."""
        hw = 95.0 if axis == "x" else 68.0
        zt = self.ztop + H_R
        if axis == "y":
            pl = box(x - hw, x + hw, y - PL / 2, y + PL / 2, z0, z1)
            ya = y + s * PL / 2
            p = box(x - PS / 2, x + PS / 2, min(ya, ya + s * PS), max(ya, ya + s * PS), z0, zt)
            q = box(x - PS / 2 + 3, x + PS / 2 - 3, min(ya + s * 3, ya + s * (PS - 3)), max(ya + s * 3, ya + s * (PS - 3)),
                    z0 - 1, zt + 1)
        else:
            pl = box(x - PL / 2, x + PL / 2, y - hw, y + hw, z0, z1)
            xa = x + s * PL / 2
            p = box(min(xa, xa + s * PS), max(xa, xa + s * PS), y - PS / 2, y + PS / 2, z0, zt)
            q = box(min(xa + s * 3, xa + s * (PS - 3)), max(xa + s * 3, xa + s * (PS - 3)), y - PS / 2 + 3, y + PS / 2 - 3,
                    z0 - 1, zt + 1)
        self.posts.append((pn, pl.fuse(p.cut(q)).clean().cut(*cut_)))

    def _panel(self, side, gi, along, ps, a, b, pin, s):
        """Výplň (2 pásnice + svislé pruty, jeden svařenec) na vnitřním líci sloupků, pásovina a madlo na sloupcích."""
        zt = self.ztop
        q0, q1 = pin - s * 10, pin                 # pásnice 40x10 na vnitřním líci sloupku
        r0, r1 = q0 - s * 16, q0
        lo, hi = min(q0, q1), max(q0, q1)
        bl, bh = min(r0, r1), max(r0, r1)
        mk = (lambda u0, u1, v0, v1, z0, z1: box(u0, u1, v0, v1, z0, z1)) if along == "x" else (
            lambda u0, u1, v0, v1, z0, z1: box(v0, v1, u0, u1, z0, z1))
        # konce: v rohu dvou zábradlí končí výplň u kolmé výplně
        a_, b_ = a, b
        if along == "x":
            if a < self.x0:
                a_ = self.x0 - RT - PL + 10 + 16
            if b > self.x1:
                b_ = self.x1 + RT + PL - 10 - 16
        else:
            if a < self.y0:
                a_ = self.y0 - RT - PL
            if b > self.y1:
                b_ = self.y1 + RT + PL
        rails = [mk(a_, b_, lo, hi, z, z + 40) for z in (zt + 80, zt + 900)]
        bars = _bars(along, a_, b_, bl, bh, zt + 80, zt + 940)
        bolts = []
        for p in ps:
            for z in (zt + 100, zt + 920):
                v0, v1 = q0 - s * 6, pin + s * (PS + 8)
                c0, c1 = ((p, v0, z), (p, v1, z)) if along == "x" else ((v0, p, z), (v1, p, z))
                bolts.append(cyl2(c0, c1, 4))
        tag = f"ZABRADLI_{side}" + (f"_{gi + 1}" if side in "SN" and self.steps and self.steps[0] == side else "")
        frame = rails[0].fuse(rails[1], *bars).clean().cut(*bolts)
        self.add(f"{tag}_VYPLN", frame, self.sub, "steel_dark", "custom",
                 "svařenec: 2 pásnice 40x10 + pruty 16x16 (mezera max. 100 mm)", "S235 Zn + lak")
        self.add(f"{tag}_VYPLN_SROUBY", cq.Compound.makeCompound(bolts), self.sub, "galv", "fastener",
                 "šrouby M8x80 výplň–sloupek", "A2", pieces=True)
        for pn, shp in self.posts:
            if f"{self.nm}_{pn}" not in self.h.info:
                self.add(pn, cut_many(shp, bolts), self.sub, "steel_dark", "custom", "sloupek jekl 60x60x3 + deska P8",
                         "S235 Zn + lak")
        c = pin + s * PS / 2
        e0, e1 = a, b
        if along == "y":                  # madla v rohu na sraz: podélné (jih / sever) probíhá
            if a < self.y0:
                e0 = self.y0 - RT - PL - PS / 2 + 40
            if b > self.y1:
                e1 = self.y1 + RT + PL + PS / 2 - 40
        else:
            e0 = a - 10 if a < self.x0 else a
            e1 = b + 10 if b > self.x1 else b
        self.add(f"{tag}_PASOVINA", mk(e0, e1, c - 20, c + 20, zt + H_R, zt + H_R + 5), self.sub, "steel_dark", "custom",
                 "pásovina 40x5 přivařená na sloupky", "S235 Zn + lak")
        self.add(f"{tag}_MADLO", mk(e0, e1, c - 40, c + 40, zt + H_R + 5, zt + H_R + 45), self.sub, "larch", "custom",
                 "madlo modřín 80x40, vruty zespodu skrz pásovinu á 300", "modřín")


def _clear(cols, joists, _, d=130.0):
    """Sloupky pod trámy mimo svislici nosníků roštu se zábradlím (příložky by narazily do rozpěr)."""
    out = []
    for c in cols:
        for k in range(0, 60):
            x = next((c + sg * k * 10.0 for sg in (1, -1) if all(abs(c + sg * k * 10.0 - q) > d for q in joists)), None)
            if x is not None:
                out.append(x)
                break
    return out


def _pick(xs, step):
    """Nosníky pod sloupky: krajní vždy, mezi nimi co nejdál, ale nejvýš `step` od sebe."""
    out = [xs[0]]
    while out[-1] < xs[-1] - 1:
        nxt = [x for x in xs if out[-1] < x <= out[-1] + step]
        out.append(max(nxt) if nxt else min(x for x in xs if x > out[-1]))
    return out


def _stairs(h, G, nm, side, xa, xb, y_edge, zr0, ztop, sub, n=4):
    """Schody: vyřezávané schodnice KVH 60 (rozteč <= 550), stupně ze 2 prken, nahoře úhelníky na obvodový trám,
    dole stojky na betonovém prahu; po obou stranách madlo na ocelových sloupcích."""
    zg = G.Z_GROUND
    rise, run, t = (ztop - zg) / n, 300.0, T_B
    s = -1 if side == "S" else 1
    ns = max(3, int(-(-(xb - xa - 60) // 550)) + 1)
    xs = [xa + i * (xb - xa - 60) / (ns - 1) for i in range(ns)]
    Y = lambda d: y_edge + s * d       # noqa: E731
    top = [ztop - i * rise - t for i in range(1, n)]
    zf = zg + 30.0
    L = (n - 1) * run
    prof = [(0, top[0])]
    for i in range(n - 1):
        prof.append(((i + 1) * run, top[i]))
        if i + 1 < n - 1:
            prof.append(((i + 1) * run, top[i + 1]))
    prof += [(L, zf), (L - 340, zf), (0, zr0 - 75)]      # nejmenší průřez pod zářezem ~100 mm
    for i in range(1, n):
        bs = [box(xa, xb, min(Y((i - 1) * run + a), Y((i - 1) * run + b)), max(Y((i - 1) * run + a), Y((i - 1) * run + b)),
                  top[i - 1], top[i - 1] + t) for a, b in ((4, 147), (153, 296))]
        h.add(f"{nm}_STUPEN_{i}", cq.Compound.makeCompound(bs), sub, "larch", "custom",
              "stupeň 2x prkno 28x143, vruty A4 5x60 do každé schodnice", "modřín", pieces=True)
    posts, psb = [], []
    for e, sx in ((xs[0], -1), (xs[-1] + 60, 1)):
        for d in (150.0, 520.0):
            i = int(d // run)
            zt = top[i] - 25
            segs = [cyl2((e + sx * 14, Y(d), zt - zz), (e - sx * 74, Y(d), zt - zz), 6) for zz in (20, 110)]
            posts.append((e, sx, d, zt, segs))
            psb += segs
    anch, hang = [], []
    for j, x in enumerate(xs):
        pts = [(Y(d), z) for d, z in prof]
        hang_b = []
        ang = []
        for sx in (-1, 1):
            xf = x if sx < 0 else x + 60
            ang.append(box(min(xf, xf + sx * 5), max(xf, xf + sx * 5), min(Y(0), Y(70)), max(Y(0), Y(70)), zr0 + 12,
                           min(top[0] - 6, zr0 + 92)).fuse(
                box(min(xf, xf + sx * 45), max(xf, xf + sx * 45), min(Y(0), Y(5)), max(Y(0), Y(5)), zr0 + 12,
                    min(top[0] - 6, zr0 + 92))).clean())
        hang_b = [cyl2((x - 12, Y(45), zr0 + 45), (x + 72, Y(45), zr0 + 45), 5)]
        st = prism_yz(pts if s > 0 else list(reversed(pts)), x, x + 60)
        foot = cyl2((x - 12, Y(L - 100), zf + 45), (x + 72, Y(L - 100), zf + 45), 5)
        shoe = box(x - 5, x + 65, min(Y(L - 150), Y(L - 50)), max(Y(L - 150), Y(L - 50)), zg + 24, zf).fuse(
            box(x - 5, x, min(Y(L - 150), Y(L - 50)), max(Y(L - 150), Y(L - 50)), zf - 1, zf + 75),
            box(x + 60, x + 65, min(Y(L - 150), Y(L - 50)), max(Y(L - 150), Y(L - 50)), zf - 1, zf + 75),
            cyl(8, 124, (x + 30, Y(L - 100), zg - 100)))
        h.add(f"{nm}_SCHODNICE_{j + 1}", cut_many(st, psb + hang_b + [foot]), sub, "kvh", "custom",
              "vyřezávaná schodnice KVH 60x240", "C24 impregnovaný")
        h.add(f"{nm}_SCHODNICE_{j + 1}_ZAVES", cq.Compound.makeCompound([a.cut(*hang_b) for a in ang]), sub, "galv",
              "purchased", "2x úhelník P5 na obvodový trám (vruty 8x80)", "S250 Zn", pieces=True)
        h.add(f"{nm}_SCHODNICE_{j + 1}_PATKA", shoe.clean().cut(foot), sub, "galv", "purchased",
              "kotevní patka U 60 s trnem Ø16 do betonu (schodnice 30 mm nad terénem)", "S235 Zn")
        h.add(f"{nm}_SCHODNICE_{j + 1}_SROUBY", cq.Compound.makeCompound(hang_b + [foot]), sub, "galv", "fastener",
              "svorníky M10x90", "8.8 Zn", pieces=True)
    trn = [cyl(8, 125, (x + 30, Y(L - 100), zg - 101)) for x in xs]
    h.add(f"{nm}_PRAH", box(xa - 60, xb + 60, min(Y(L - 250), Y(L + 80)), max(Y(L - 250), Y(L + 80)), zg - 400,
                            zg + 24).cut(*trn), sub, "concrete", "custom", "betonový práh 330x424, do -400 mm", "C20/25")
    # madla schodů: sloupky na vnějších schodnicích, madlo rovnoběžně se sklonem
    k = rise / run
    for e, sx, d, zt, segs in posts:
        z_top = ztop - d * k - rise / 2 + 900
        a0, a1 = sorted((e, e + sx * 8))
        b0, b1 = sorted((e + sx * 8, e + sx * 48))
        pl = box(a0, a1, Y(d) - 40, Y(d) + 40, zt - 140, zt + 10)
        pf = [(Y(d) - 20, zt - 140), (Y(d) + 20, zt - 140), (Y(d) + 20, z_top - s * 20 * k), (Y(d) - 20, z_top + s * 20 * k)]
        p = prism_yz(pf, b0, b1)
        p = p.cut(box(b0 + 3, b1 - 3, Y(d) - 17, Y(d) + 17, zt - 141, z_top - 30))
        nm_ = f"{nm}_MADLO_SLOUPEK_{'L' if sx < 0 else 'P'}{1 if d < 400 else 2}"
        cb = [g.cut(box(e + sx * 8, e + sx * 60, Y(d) - 60, Y(d) + 60, zt - 200, zt + 50)) for g in segs]
        # hlavy šroubů na desce vedle sloupku by překážely -> šrouby zapuštěné pod sloupkem (přístup ze schodnice)
        h.add(nm_, pl.fuse(p).clean().cut(*cb), sub, "steel_dark", "custom", "sloupek madla 40x40x3 + deska P8",
              "S235 Zn + lak")
        h.add(f"{nm_}_SROUBY", cq.Compound.makeCompound(cb), sub, "galv", "fastener",
              "2x šroub M12x90 do navařené matice v desce", "8.8 Zn", pieces=True)
    for sx, e in ((-1, xs[0]), (1, xs[-1] + 60)):
        c = e + sx * 28
        d0, d1 = 30.0, L + 60.0
        z = lambda d: ztop - d * k - rise / 2 + 900   # noqa: E731
        pts = [(Y(d0), z(d0)), (Y(d1), z(d1)), (Y(d1), z(d1) + 45), (Y(d0), z(d0) + 45)]
        h.add(f"{nm}_MADLO_{'L' if sx < 0 else 'P'}", prism_yz(pts, c - 25, c + 25), sub, "larch", "custom",
              "madlo schodiště modřín 50x45, vruty skrz plech sloupku", "modřín")


def build(h, G):
    P = G.P
    W, L = G.W, G.L
    zg = G.Z_GROUND
    sub = "Exterier"
    ztop = G.ZF - 30.0
    # terasa na jihu před obytnou kuchyní
    x0, x1 = G.X_ROOMS - 400.0, G.X_LIVING + 400.0
    y1 = -G.FAC - 40.0
    y0 = y1 - deck_depth(P.TERRACE_D)
    mid = (x0 + x1) / 2
    j = [x0 + 22.5 + 500 * i for i in range(20)]
    a = max(x for x in j if x < mid - 600)                # schody mezi dvěma sloupky zábradlí na nosnících roštu
    b = min(x for x in j if x > mid + 600)
    D = Deck(h, G, "TERASA", x0, x1, y0, y1, ztop, f"{sub}/Terasa", [y0 + 150, (y0 + y1) / 2, y1 - 150],
             _clear(_spread(x0 + 320, x1 - 320, 1600), j, 0), free=("S", "W", "E"), rails=("W", "E", "S"),
             steps=("S", a + 1, b - 1))
    _stairs(h, G, "TERASA_SCHODY", "S", a + 140, b - 140, y0 - RT, D.zr0, ztop, f"{sub}/Terasa")
    if P.KRYCHLE_A > 0:                                   # zkušební krychle, volně stojí na prknech
        ka = P.KRYCHLE_A
        h.add("TERASA_KRYCHLE", cq.Workplane("XY").box(ka, ka, ka, centered=False)
              .translate((x1 - 300 - ka, y0 + 400, ztop)), f"{sub}/Terasa")
    # vstupní podesta na severu
    ent = [op for op in G.openings if op[0] == "DVERE_VSTUP"][0]
    ex0, ex1 = ent[2] - 200, ent[3] + 200
    ey0 = 2 * W + G.FAC + 40
    ey1 = ey0 + deck_depth(1250.0)
    D2 = Deck(h, G, "PODESTA", ex0, ex1, ey0, ey1, ztop, f"{sub}/Vstup", [ey0 + 150, ey1 - 150],
              _spread(ex0 + 320, ex1 - 320, 1000), free=("N", "W", "E"), rails=("W", "E"))
    _stairs(h, G, "PODESTA_SCHODY", "N", ex0 + 70, ex1 - 70, ey1 + RT, D2.zr0, ztop, f"{sub}/Vstup")
    yfl = 2 * W + G.FAC - (0.0 if G.ext else 5.0)
    h.add("SVETLO_VENKU_VSTUP", box(ent[3] + 120, ent[3] + 220, yfl, yfl + 90, G.ZF + 1900, G.ZF + 2100), "TZB/Elektro",
          "furn_dark", "electrical", "nástěnné svítidlo IP54", "Al")
    # terén: otvory PŘESNĚ podle dílů, které jím procházejí (vruty, límce, lapače, prahy) – žádné díry s vůlí navíc
    tx0, tx1 = -3500.0, L + 3500.0
    ty0, ty1 = -4500.0, 2 * W + 5200.0
    tools = []
    for nm_, (shp, loc) in h.shapes.items():
        if loc is not None:
            continue
        bb = shp.BoundingBox()
        if bb.zmin < zg + 40 and bb.zmax > zg - 100:
            tools.append(shp)
    terr = cut_many(box(tx0, tx1, ty0, ty1, zg - 100, zg), tools)
    terr = max(terr.Solids(), key=lambda s_: s_.Volume())     # jádra dutých vrutů a trubek zahodit
    h.add("TEREN", terr, sub, "ground", "other", "terén (zatravněná plocha)", "zemina")
    d = G.FAC + 20
    ring = box(-d - 400, L + d + 400, -d - 400, 2 * W + d + 400, zg, zg + 40).cut(
        box(-d, L + d, -d, 2 * W + d, zg - 1, zg + 41))
    ring = cut_many(ring, tools)
    big = [s_ for s_ in ring.Solids() if s_.Volume() > 1e6]
    h.add("OKAPOVY_CHODNIK", cq.Compound.makeCompound(big) if len(big) > 1 else big[0], sub, "gravel", "other",
          "kačírek 16/32 na geotextilii, šířka 400", "kačírek", pieces=True)
