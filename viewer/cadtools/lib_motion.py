"""Motion components (Pohony): linear guides HIWIN HG (rails HGR, blocks HGH / HGL / HGW), ball screw nuts SFU,
ball screw shafts with machined ends, support units BK / BF, jaw couplings, energy chain links and end brackets,
inductive proximity sensors.

Frames (library convention: bottom / mounting face at Z = 0):
- HGR rail: bottom at Z = 0, length along +X from 0 to L, centred on Y = 0; holes every P, symmetric ends.
- HGH / HGL / HGW block: in the RAIL's frame (rail bottom at Z = 0, rail centre Y = 0), centred on X = 0, so a block
  placed at the rail's own anchor point sits on the rail. Mounting holes on top (Z = H).
- SFU nut: axis +Z, flange Z 0..B (anchor "flange" = the face that sits on the housing, Z = B), body to Z = L.
- BALLSCREW: axis +Z, floating end at Z = 0, drive end at Z = L.
- BK / BF: axis +Z, front face Z = 0, back Z = L, base face at Y = -h (anchor "base").
- JAW coupling: axis +Z, Z 0..L (hub A bore at Z = 0).
- ECHAIN link: chain direction +X, pivot at X = 0 (hole, outer side plates) and X = P (pin, inner side plates),
  width along Y, bend plane XZ. END brackets: pivot at X = 0, bracket along +X, flange under Z = -h/2.
- SENSOR: sensing face at Z = 0, body along +Z.

Sources: HIWIN HG series catalogue G99TE17-1306 (HGH / HGL / HGW / HGR tables); aluflex ball screw catalogue
(SFS / SFU nut tables, DIN 69051 form B); SYK support unit catalogue (BK / BF tables). Couplings, energy chains and
sensors: typical maker values, not one catalogue (status "typical").
"""
import math
import re

from . import famreg as F
from .famreg import Family, register

HIWIN = "HIWIN Linear Guideway HG series catalogue G99TE17-1306 (dimension tables, 2017)"
ALUFLEX = "aluflex ball screws catalogue (SFS / SFU flanged nut, DIN 69051 form B)"
SYK = "SYK support unit catalogue BK / BF (fixed / supported side, rectangular)"
TYPICAL = "typical maker values (several catalogues), not one standard"
RED = (0.75, 0.12, 0.10)
BLACK = (0.10, 0.10, 0.11)
BLUE = (0.10, 0.30, 0.70)
TAPS = {"M2": 1.6, "M2.5": 2.05, "M3": 2.5, "M4": 3.3, "M5": 4.2, "M6": 5.0, "M8": 6.8, "M10": 8.5, "M12": 10.2, "M14": 12.0, "M16": 14.0}


def _box(x0, x1, y0, y1, z0, z1):
    import cadquery as cq
    return cq.Workplane("XY").add(cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, cq.Vector(x0, y0, z0)))


def _prism(pts, o, ux, uy, ext, length):
    import cadquery as cq
    p3 = [cq.Vector(*(o[i] + a * ux[i] + b * uy[i] for i in range(3))) for a, b in pts]
    face = cq.Face.makeFromWires(cq.Wire.makePolygon(p3, close=True))
    return cq.Workplane("XY").add(cq.Solid.extrudeLinear(face, cq.Vector(*(e * length for e in ext))))


def _cyl(r, h, p, d=(0, 0, 1)):
    import cadquery as cq
    return cq.Solid.makeCylinder(r, h, cq.Vector(*p), cq.Vector(*d))


def _tapped(size, h, p, d=(0, 0, 1)):
    """Tool of a tapped hole (tap drill, carries its pitch)."""
    from .screws import thread_tool
    from .std import THREAD
    return thread_tool(TAPS[size] / 2, h, THREAD[size][0], p, d)


def _cut(body, tools, clean=True):
    """clean=False keeps the edges at the ends of threaded faces."""
    tools = [t.val() if hasattr(t, "val") else t for t in tools]
    if not tools:
        return body
    import cadquery as cq
    res = body.val().cut(*tools)
    from .threads import mark_like
    return mark_like(cq.Workplane("XY").add(res.clean() if clean else res), tools)


# ================================================================ HIWIN HG rails
# size: WR, HR, D (cbore), h (cbore depth), d (through), P, E, rail bolt, HGR-T bottom thread S, thread depth
HGR = {15: (15, 15, 7.5, 5.3, 4.5, 60, 20, "M4x16", "M5", 8), 20: (20, 17.5, 9.5, 8.5, 6, 60, 20, "M5x16", "M6", 10),
       25: (23, 22, 11, 9, 7, 60, 20, "M6x20", "M6", 12), 30: (28, 26, 14, 12, 9, 80, 20, "M8x25", "M8", 15),
       35: (34, 29, 14, 12, 9, 80, 20, "M8x25", "M8", 17), 45: (45, 38, 20, 17, 14, 105, 22.5, "M12x35", "M12", 24),
       55: (53, 44, 23, 20, 16, 120, 30, "M14x45", "M14", 24), 65: (63, 53, 26, 22, 18, 150, 35, "M16x50", "M20", 30)}


def rail_holes(L, P, E):
    n = max(1, int((L - 2 * E) // P) + 1)
    e = (L - (n - 1) * P) / 2
    return [e + i * P for i in range(n)]


def _rail_profile(W, H):
    h = W / 2
    g = 0.08 * W                       # depth of the ball tracks (sketch, not the real gothic arc)
    z1, z2 = 0.48 * H, 0.70 * H
    half = [(h, 0), (h, z1), (h - g, z1 + g), (h - g, z2), (h, z2 + g), (h, H - 0.06 * W), (h - 0.06 * W, H)]
    return half + [(-x, z) for x, z in reversed(half)]


def _hgr_parse(g, token, kw):
    s = int(g["s"])
    WR, HR, D, h, d, P, E, bolt, S, St = F.table(HGR, s, "HGR")
    L = F.num(g.get("L")) or float(kw.get("L", 1000))
    bottom = bool(g.get("t"))
    return {"size": f"HGR{s}{'T' if bottom else ''}x{L:g}", "series": s, "WR": WR, "HR": HR, "D": D, "h": h, "d": d, "P": P,
            "E": E, "L": L, "bolt": "ISO 4762 " + bolt if not bottom else f"ISO 4762 {S} (from below)", "bottom_mount": bottom,
            "thread": S if bottom else bolt.split("x")[0], "thread_depth": St, "holes_x": rail_holes(L, P, E),
            "type": "purchased", "mat": "S55C"}


def _hgr_build(d):
    body = _prism(_rail_profile(d["WR"], d["HR"]), (0, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), d["L"])
    t = []
    for x in d["holes_x"]:
        if d["bottom_mount"]:
            t.append(_tapped(d["thread"], d["thread_depth"], (x, 0, 0)))
        else:
            t.append(_cyl(d["d"] / 2, d["HR"] + 1, (x, 0, -0.5)))
            t.append(_cyl(d["D"] / 2, d["h"] + 0.5, (x, 0, d["HR"] - d["h"])))
    return F.body_color(_cut(body, t, clean=not d["bottom_mount"]), (0.70, 0.71, 0.74))


def _hgr_anchors(d):
    return {"bottom": (0, 0, 0), "end_b": (d["L"], 0, 0), "centre": (d["L"] / 2, 0, 0), "top": (0, 0, d["HR"]),
            "axis": "+X = length, +Z = up from the mounting face"}


def _hgr_tools():
    def tap(d):   # tapped holes for the rail screws in the base (bottom-mount rails: clearance from below)
        import cadquery as cq
        thr = d["thread"]
        r = TAPS[thr] / 2 if not d["bottom_mount"] else {"M5": 5.5, "M6": 6.6, "M8": 9.0, "M12": 13.5, "M14": 15.5, "M20": 22}[thr] / 2
        depth = 2.0 * float(thr[1:])
        w = cq.Workplane("XY")
        for x in d["holes_x"]:
            w = w.add(_cyl(r, depth + 0.5, (x, 0, -depth)) if d["bottom_mount"] else _tapped(thr, depth, (x, 0, 0), (0, 0, -1)))
        return w
    return {"tap": tap}


register(Family("HGR", "Lineární vedení - kolejnice HIWIN HGR", "Pohony/Lineární vedení", words=["HGR"],
                regex=r"(?P<s>\d{2})(?P<t>T)?(?:\s*x\s*(?P<L>\d+(?:\.\d+)?))?$", parse=_hgr_parse, build=_hgr_build,
                rows=[[f"HGR{k}", *v[:8]] for k, v in HGR.items()],
                columns=["code", "WR", "HR", "D", "h", "d", "P", "E", "bolt"], example="HGR20x1000",
                aliases="kolejnice lineární vedení profilové vedení linear guide rail hiwin hgr", ptype="purchased",
                source=HIWIN, status="catalogue", anchors=_hgr_anchors, tools=_hgr_tools(), color=(0.70, 0.71, 0.74),
                note="HGR20x1000 = size 20, length 1000 (holes symmetric, end distance >= E). HGR20T: bottom mount (tapped "
                     "from below). Ball tracks are sketched. tool 'tap' = tapped holes in the base for the rail screws."))

# ================================================================ HIWIN HG blocks
# HGH (square, top mount): H, H1, N, W, B, B1, C, L1, L, K1, K2, G, M, l, T, H2, H3
HGH = {15: (28, 4.3, 9.5, 34, 26, 4, 26, 39.4, 61.4, 10, 4.85, 5.3, "M4", 5, 6, 7.95, 7.7),
       20: (30, 4.6, 12, 44, 32, 6, 36, 50.5, 77.5, 12.25, 6, 12, "M5", 6, 8, 6, 6),
       25: (40, 5.5, 12.5, 48, 35, 6.5, 35, 58, 84, 15.7, 6, 12, "M6", 8, 8, 10, 9),
       30: (45, 6, 16, 60, 40, 10, 40, 70, 97.4, 20.25, 6, 12, "M8", 10, 8.5, 9.5, 13.8),
       35: (55, 7.5, 18, 70, 50, 10, 50, 80, 112.4, 20.6, 7, 12, "M8", 12, 10.2, 16, 19.6),
       45: (70, 9.5, 20.5, 86, 60, 13, 60, 97, 139.4, 23, 10, 12.9, "M10", 17, 16, 18.5, 30.5),
       55: (80, 13, 23.5, 100, 75, 12.5, 75, 117.7, 166.7, 27.35, 11, 12.9, "M12", 18, 17.5, 22, 29),
       65: (90, 15, 31.5, 126, 76, 25, 70, 144.2, 200.2, 43.1, 14, 12.9, "M16", 20, 25, 15, 15)}
# long blocks (HA / HC / HB): C, L1, L, K1
HGH_LONG = {20: (50, 65.2, 92.2, 12.6), 25: (50, 78.6, 104.6, 18.5), 30: (60, 93, 120.4, 21.75), 35: (72, 105.8, 138.2, 22.5),
            45: (80, 128.8, 171.2, 28.9), 55: (95, 155.8, 204.8, 36.4), 65: (120, 203.6, 259.6, 47.8)}
HGL_H = {15: 24, 25: 36, 30: 42, 35: 48, 45: 60, 55: 70}
# HGW (flange): H, H1, N, W, B, B1, C, L1, L, K1, K2, G, M, T, T1, H2, H3
HGW = {15: (24, 4.3, 16, 47, 38, 4.5, 30, 39.4, 61.4, 8, 4.85, 5.3, "M5", 6, 8.9, 3.95, 3.7),
       20: (30, 4.6, 21.5, 63, 53, 5, 40, 50.5, 77.5, 10.25, 6, 12, "M6", 8, 10, 6, 6),
       25: (36, 5.5, 23.5, 70, 57, 6.5, 45, 58, 84, 10.7, 6, 12, "M8", 8, 14, 6, 5),
       30: (42, 6, 31, 90, 72, 9, 52, 70, 97.4, 14.25, 6, 12, "M10", 8.5, 16, 6.5, 10.8),
       35: (48, 7.5, 33, 100, 82, 9, 62, 80, 112.4, 14.6, 7, 12, "M10", 10.1, 18, 9, 12.6),
       45: (60, 9.5, 37.5, 120, 100, 10, 80, 97, 139.4, 13, 10, 12.9, "M12", 15.1, 22, 8.5, 20.5),
       55: (70, 13, 43.5, 140, 116, 12, 95, 117.7, 166.7, 17.35, 11, 12.9, "M14", 17.5, 26.5, 12, 19),
       65: (90, 15, 53.5, 170, 142, 14, 110, 144.2, 200.2, 23.1, 14, 12.9, "M16", 25, 37.5, 15, 15)}
HGW_LONG_K1 = {20: 17.6, 25: 21, 30: 25.75, 35: 27.5, 45: 28.9, 55: 36.4, 65: 52.8}
CB_HOLE = {"M4": 4.5, "M5": 5.5, "M6": 6.6, "M8": 9.0, "M10": 11.0, "M12": 13.5, "M14": 15.5, "M16": 17.5}


def _blk_parse(g, token, kw):
    kind = token.upper()
    s, load, mnt = int(g["s"]), g["load"].upper(), g["m"].upper()
    if kind in ("HGH", "HGL") and mnt != "A":
        raise ValueError(f"{kind}: mounting type A only (CA / HA), got {load}{mnt}")
    if kind == "HGW" and mnt not in "ACB":
        raise ValueError("HGW: CA, CC, CB, HA, HC, HB")
    if kind == "HGW":
        H, H1, N, W, B, B1, C, L1, L, K1, K2, G, M, T, T1, H2, H3 = F.table(HGW, s, "HGW")
        ml = T1
    else:
        H, H1, N, W, B, B1, C, L1, L, K1, K2, G, M, ml, T, H2, H3 = F.table(HGH, s, "HGH")
        T1 = None
        if kind == "HGL":
            H = F.table(HGL_H, s, "HGL")
    if load == "H":
        if s not in HGH_LONG:
            raise ValueError(f"{kind}{s}: no long block")
        C, L1, L, K1 = HGH_LONG[s]
        if kind == "HGW":
            K1 = HGW_LONG_K1[s]
    WR, HR = HGR[s][:2]
    code = f"{kind}{s}{load}{mnt}"
    return {"size": code, "series": s, "kind": kind, "H": H, "H1": H1, "N": N, "W": W, "B": B, "C": C, "L1": L1, "L": L,
            "M": M, "M_depth": ml, "T1": T1, "WR": WR, "HR": HR, "rail": f"HGR{s}", "mount": mnt,
            "screw": f"ISO 4762 {M}" if mnt != "B" else f"ISO 4762 {M} from below (through holes)", "type": "purchased",
            "mat": "SCM420 / S55C"}


def _blk_build(d):
    import cadquery as cq
    H, H1, W, L1, L, WR, HR = d["H"], d["H1"], d["W"], d["L1"], d["L"], d["WR"], d["HR"]
    chan_w, chan_h = WR / 2 + 0.6, HR + 0.5
    if d["kind"] == "HGW":
        w_low = HGH.get(d["series"], (0, 0, 0, W * 0.7))[3]
        z_fl = H - d["T1"]
        sec = [(-w_low / 2, H1), (-chan_w, H1), (-chan_w, chan_h), (chan_w, chan_h), (chan_w, H1), (w_low / 2, H1),
               (w_low / 2, z_fl), (W / 2, z_fl), (W / 2, H), (-W / 2, H), (-W / 2, z_fl), (-w_low / 2, z_fl)]
    else:
        sec = [(-W / 2, H1), (-chan_w, H1), (-chan_w, chan_h), (chan_w, chan_h), (chan_w, H1), (W / 2, H1),
               (W / 2, H - 0.8), (W / 2 - 0.8, H), (-W / 2 + 0.8, H), (-W / 2, H - 0.8)]
    body = _prism(sec, (-L1 / 2, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), L1)
    depth = d["M_depth"] if d["kind"] != "HGW" else d["T1"] + 0.5
    at = [(sx * d["C"] / 2, sy * d["B"] / 2, H) for sx in (-1, 1) for sy in (-1, 1)]
    if d["mount"] == "B":
        t = [_cyl(CB_HOLE[d["M"]] / 2, depth + 0.5, (x, y, H - depth)) for x, y, _ in at]
    else:
        t = [_tapped(d["M"], depth, p, (0, 0, -1)) for p in at]
    body = F.body_color(_cut(body, t, clean=d["mount"] == "B"), (0.62, 0.63, 0.66))
    # end caps (red) + end seals (black): what is left of L at both ends
    e = (L - L1) / 2
    cap_t, seal_t = e * 0.72, e * 0.28
    w_cap = (W if d["kind"] != "HGW" else HGH.get(d["series"], (0, 0, 0, W))[3]) - 1.6
    cap_sec = [(-w_cap / 2, H1 + 0.8), (-chan_w + 0.3, H1 + 0.8), (-chan_w + 0.3, chan_h - 0.2), (chan_w - 0.3, chan_h - 0.2),
               (chan_w - 0.3, H1 + 0.8), (w_cap / 2, H1 + 0.8), (w_cap / 2, H - 1.5), (-w_cap / 2, H - 1.5)]
    out = [body.val()]
    for s in (1, -1):
        x0 = s * L1 / 2
        cap = _prism(cap_sec, (x0 if s > 0 else x0 - cap_t, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), cap_t)
        seal_sec = [(y if abs(y) < chan_w else y * 0.97, z) for y, z in cap_sec]   # same rail opening, a bit narrower outside
        seal = _prism(seal_sec, (x0 + cap_t if s > 0 else x0 - cap_t - seal_t, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), seal_t)
        F.paint(cap, RED)
        F.paint(seal, BLACK)
        out += [cap.val(), seal.val()]
    return cq.Workplane("XY").newObject(out)


def _blk_anchors(d):
    return {"bottom": (0, 0, 0), "top": (0, 0, d["H"]), "rail_top": (0, 0, d["HR"]),
            "axis": "rail frame: +X along the rail, block centred on X = 0, Z = 0 rail bottom"}


def _blk_tools():
    def clearance(d):   # holes in the plate on top of the block (screws from the plate side into the block)
        import cadquery as cq
        w = cq.Workplane("XY")
        r = CB_HOLE[d["M"]] / 2
        for sx in (-1, 1):
            for sy in (-1, 1):
                w = w.add(_cyl(r, 60, (sx * d["C"] / 2, sy * d["B"] / 2, d["H"] - 0.5)))
        return w
    return {"clearance": clearance}


register(Family("HG", "Lineární vedení - vozík HIWIN HGH / HGL / HGW", "Pohony/Lineární vedení", words=["HGH", "HGL", "HGW"],
                regex=r"(?P<s>\d{2})(?P<load>[CH])(?P<m>[ACB])$", parse=_blk_parse, build=_blk_build,
                rows=[[f"HGH{k}CA", *v[:11]] for k, v in HGH.items()] + [[f"HGW{k}CC", *v[:11]] for k, v in HGW.items()],
                columns=["code", "H", "H1", "N", "W", "B", "B1", "C", "L1", "L", "K1", "K2"], example="HGH20CA",
                aliases="vozík lineárního vedení blok linear guide block carriage hiwin hgh hgw hgl", ptype="purchased",
                source=HIWIN, status="catalogue", anchors=_blk_anchors, tools=_blk_tools(),
                note="HGH square / HGL low / HGW flange; C standard, H long; A tapped from top, C (HGW) tapped through, "
                     "B (HGW) through holes for screws from below. Placed in the rail's frame: same anchor point as the rail "
                     "(+ x along it). Blocks only slide off the rail ends: plan an open rail end or a rail dummy."))

# ================================================================ ball screw nuts SFU (DIN 69051 form B)
# d, lead: Da, D, A, B, L, W, H, X, Q
SFU = {(12, 5): (2.5, 24, 40, 10, 31, 32, 30, 4.5, ""), (16, 5): (2.778, 28, 48, 10, 38, 38, 40, 5.5, "M6"),
       (16, 10): (2.778, 28, 48, 10, 47, 38, 40, 5.5, "M6"), (20, 5): (3.175, 36, 58, 10, 40, 47, 44, 6.6, "M6"),
       (20, 10): (3.175, 36, 58, 10, 60, 47, 44, 6.6, "M6"), (25, 5): (3.175, 40, 62, 10, 40, 51, 48, 6.6, "M6"),
       (25, 10): (3.175, 40, 62, 12, 62, 51, 48, 6.6, "M6"), (32, 5): (3.175, 50, 80, 12, 42, 65, 62, 9, "M6"),
       (32, 10): (3.969, 50, 80, 13, 62, 65, 62, 9, "M6")}


def _sfu_parse(g, token, kw):
    dd, ld = int(g["d"]), int(g["l"])
    Da, D, A, B, L, W, H, X, Q = F.table(SFU, (dd, ld), "SFU")
    return {"size": f"SFU{dd:02d}{ld:02d}", "d": dd, "lead": ld, "ball": Da, "D": D, "A": A, "B": B, "L": L, "W": W, "H": H, "X": X,
            "Q": Q, "screw": {4.5: "M4", 5.5: "M5", 6.6: "M6", 9: "M8"}[X], "type": "purchased", "mat": "SCM415 / SUJ2"}


def _sfu_build(d):
    import cadquery as cq
    fl = cq.Workplane("XY").circle(d["A"] / 2).extrude(d["B"])
    fl = fl.cut(_box(-d["A"], d["A"], d["H"] / 2, d["A"], -1, d["B"] + 1)).cut(_box(-d["A"], d["A"], -d["A"], -d["H"] / 2, -1, d["B"] + 1))
    body = fl.union(cq.Workplane("XY").workplane(offset=d["B"]).circle(d["D"] / 2).extrude(d["L"] - d["B"]))
    from .screws import _bands
    rb = d["d"] / 2 + 0.2                                                          # bore = ball thread (marked with the lead)
    t = [F.revolve([(0, -1), (rb, -1), (rb, 0)] + _bands(rb, 0, d["L"], d["lead"]) + [(rb, d["L"] + 1), (0, d["L"] + 1)],
                   clean=False)]
    for a in (0, 60, 120, 180, 240, 300):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        t.append(_cyl(d["X"] / 2, d["B"] + 2, (c * d["W"] / 2, s * d["W"] / 2, -1)))
    from .screws import mark_thread
    return F.body_color(mark_thread(_cut(body, t, clean=False), (rb, 0, d["L"], d["lead"])), (0.42, 0.43, 0.45))


register(Family("SFU", "Matice kuličkového šroubu SFU (DIN 69051 B)", "Pohony/Kuličkové šrouby", words=["SFU", "SFS"],
                regex=r"(?P<d>\d{2})(?P<l>\d{2})(?:-\d)?$", parse=_sfu_parse, build=_sfu_build,
                rows=[[f"SFU{k[0]:02d}{k[1]:02d}", *v[1:8]] for k, v in SFU.items()],
                columns=["code", "D", "A", "B", "L", "W", "H", "X"], example="SFU1605",
                aliases="matice kuličkového šroubu ball nut ballscrew flange nut sfu sfs", ptype="purchased",
                source=ALUFLEX, status="catalogue",
                anchors=lambda d: {"bottom": (0, 0, 0), "flange": (0, 0, d["B"]), "end": (0, 0, d["L"]),
                                   "axis": "+Z = screw axis; flange Z 0..B"},
                tools={"housing_bore": lambda d: F.ring(d["D"] / 2 + 0.05, 0, d["L"] - d["B"] + 1, d["B"] - 0.5),
                       "flange_tap": lambda d: _taps_pcd(d["W"] / 2, d["screw"], 14, d["B"])},
                note="6 holes on PCD W (flats at H). Nut flange bolts to a housing face; use tool 'flange_tap' for the "
                     "tapped holes in it (in the nut's frame)."))


def _taps_pcd(r, size, depth, z0):
    import cadquery as cq
    w = cq.Workplane("XY")
    for a in (0, 60, 120, 180, 240, 300):
        w = w.add(_tapped(size, depth, (r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), z0)))
    return w


# ================================================================ support units BK (fixed) / BF (supported)
# BK: d1, L, L1, L2, L3, B, H, B1, H1, b, h, P, X, Y, M, T, E, d2, bearing (D, width)
BK = {10: (10, 25, 5, 29.5, 5, 60, 39, 34, 32.5, 30, 22, 46, 6.6, 11, "M3", 16, 15, 5.5, "7000A", 26, 8),
      12: (12, 25, 5, 29.6, 5, 60, 43, 34, 32.5, 30, 25, 46, 6.6, 11, "M4", 19, 18, 5.5, "7001A", 28, 8),
      15: (15, 27, 6, 32, 6, 70, 48, 40, 38, 35, 28, 54, 6.6, 11, "M4", 22, 18, 5.5, "7002A", 32, 9),
      17: (17, 35, 9, 44, 7, 86, 64, 50, 55, 43, 39, 68, 9, 14, "M4", 24, 28, 6.6, "7203A", 40, 12),
      20: (20, 35, 8, 43, 8, 88, 60, 52, 50, 44, 34, 70, 9, 14, "M4", 30, 22, 6.6, "7004A", 42, 12),
      25: (25, 42, 12, 54, 9, 106, 80, 64, 70, 53, 48, 85, 11, 17, "M6", 35, 33, 9, "7205", 52, 15),
      30: (30, 45, 14, 61, 9, 128, 89, 76, 78, 64, 51, 102, 14, 20, "M6", 40, 33, 11, "7206", 62, 16),
      35: (35, 50, 14, 67, 12, 140, 96, 88, 79, 70, 52, 114, 14, 20, "M6", 50, 35, 11, "7207", 72, 17),
      40: (40, 61, 18, 76, 15, 160, 110, 100, 90, 80, 60, 130, 18, 26, "M6", 50, 37, 14, "7208", 80, 18)}
# BF: d1, L, B, H, B1, H1, b, h, P, X, Y, E, d2, bearing (D, width), snap ring
BF = {10: (8, 20, 60, 39, 34, 32.5, 30, 22, 46, 6.6, 10.8, 15, 5.5, "608ZZ", 22, 7, "S 08"),
      12: (10, 20, 60, 43, 34, 32.5, 30, 25, 46, 6.6, 10.8, 18, 5.5, "6000ZZ", 26, 8, "S 10"),
      15: (15, 20, 70, 48, 40, 38, 35, 28, 54, 6.6, 11, 18, 5.5, "6002ZZ", 32, 9, "S 15"),
      17: (17, 23, 86, 64, 50, 55, 43, 39, 68, 9, 14, 28, 6.6, "6203ZZ", 40, 12, "S 17"),
      20: (20, 26, 88, 60, 52, 50, 44, 34, 70, 9, 14, 22, 6.6, "6004ZZ", 42, 12, "S 20"),
      25: (25, 30, 106, 80, 64, 70, 53, 48, 85, 11, 17, 33, 9, "6205ZZ", 52, 15, "S 25"),
      30: (30, 32, 128, 89, 76, 78, 64, 51, 102, 14, 20, 33, 11, "6206ZZ", 62, 16, "S 30"),
      35: (35, 32, 140, 96, 88, 79, 70, 52, 114, 14, 20, 35, 11, "6207ZZ", 72, 17, "S 35"),
      40: (40, 37, 160, 110, 100, 90, 80, 60, 130, 18, 26, 37, 14, "6208ZZ", 80, 18, "S 40")}


def _sup_parse(g, token, kw):
    s, kind = int(g["s"]), token.upper()
    if kind == "BK":
        d1, L, L1, L2, L3, B, H, B1, H1, b, h, P, X, Y, M, T, E, d2, brg, bD, bW = F.table(BK, s, "BK")
        extra = {"L1": L1, "L2": L2, "lock_nut": f"M{d1}x1", "bearings": f"2x {brg} (DF)", "bearing_D": bD, "bearing_B": bW,
                 "cover_screws": M}
    else:
        d1, L, B, H, B1, H1, b, h, P, X, Y, E, d2, brg, bD, bW, ring = F.table(BF, s, "BF")
        extra = {"bearings": brg, "bearing_D": bD, "bearing_B": bW, "snap_ring": ring}
    return {"size": f"{kind}{s}", "kind": kind, "d1": d1, "L": L, "B": B, "H": H, "B1": B1, "H1": H1, "b": b, "h": h, "P": P,
            "X": X, "Y": Y, "E": E, "d2": d2, "screw": {6.6: "M6", 9: "M8", 11: "M10", 14: "M12", 18: "M16"}[X],
            "type": "purchased", "mat": "S45C black oxide", **extra}


def _bk_pitch(d):
    """Pitch of the lock-nut thread of a BK unit (M10x1 .. M20x1, M25x1.5 .. M40x1.5)."""
    return 1.0 if d <= 20 else 1.5


def _sup_build(d):
    """Housing (T-shaped: base B wide, upper part B1 wide), bore with the bearing(s), BK lock nut."""
    import cadquery as cq
    L, B, H, B1, h = d["L"], d["B"], d["H"], d["B1"], d["h"]
    base_t = max(H - d["H1"], 8.0)
    house = _box(-B / 2, B / 2, -h, -h + base_t, 0, L).union(_box(-B1 / 2, B1 / 2, -h, H - h, 0, L))
    house = house.edges("|Z").chamfer(1.0)
    bD, bW = d["bearing_D"], d["bearing_B"]
    n = 2 if d["kind"] == "BK" else 1
    z0 = (L - n * bW) / 2
    t = [_cyl(bD / 2, n * bW, (0, 0, z0)), _cyl(d["d1"] / 2 + 2.5, L + 2, (0, 0, -1))]
    for sx in (-1, 1):   # vertical mounting holes with counterbore from the top of the base
        t.append(_cyl(d["X"] / 2, base_t + 1, (sx * d["P"] / 2, -h - 0.5, L / 2), (0, 1, 0)))
        t.append(_cyl(d["Y"] / 2, base_t * 0.55 + 0.5, (sx * d["P"] / 2, -h + base_t * 0.45, L / 2), (0, 1, 0)))
    house = F.body_color(_cut(house, t), (0.20, 0.20, 0.22))
    brg = F.ring(bD / 2 - 0.05, d["d1"] / 2, n * bW, z0)
    F.paint(brg, (0.70, 0.69, 0.67))
    out = [house.val(), brg.val()]
    if d["kind"] == "BK":   # lock nut on the drive side (Z < 0)
        from .screws import _bands, mark_thread
        rn = d["d1"] / 2                                    # bore = nominal (it only touches)
        nut = mark_thread(F.revolve([(rn, -9)] + _bands(rn, -9, -1, _bk_pitch(d["d1"])) + [(rn + 6, -1), (rn + 6, -9)], clean=False),
                          (rn, -9, -1, _bk_pitch(d["d1"])))
        F.paint(nut, (0.30, 0.31, 0.33))
        out.append(nut.val())
    return cq.Workplane("XY").newObject(out)


def _sup_anchors(d):
    return {"face_a": (0, 0, 0), "back": (0, 0, d["L"]), "base": (0, -d["h"], d["L"] / 2), "centre": (0, 0, d["L"] / 2),
            "axis": "+Z = screw axis, front face Z = 0, base at Y = -h"}


def _sup_tools():
    def base_tap(d):   # tapped holes in the mounting surface under the base (in the unit's frame)
        import cadquery as cq
        w = cq.Workplane("XY")
        for sx in (-1, 1):
            w = w.add(_tapped(d["screw"], 2 * float(d["screw"][1:]), (sx * d["P"] / 2, -d["h"], d["L"] / 2), (0, -1, 0)))
        return w
    return {"base_tap": base_tap}


# ================================================================ ball screw shaft with machined ends


def _bs_parse(g, token, kw):
    dd, ld, L = int(g["d"]), int(g["l"]), float(g["L"])
    fix, flo = (g.get("fix") or "").upper(), (g.get("flo") or "").upper()
    d = {"size": f"BALLSCREW {dd:02d}{ld:02d}x{L:g}" + (f" {fix}-{flo}" if fix else ""), "d": dd, "lead": ld, "L": L,
         "type": "purchased", "mat": "S55C induction hardened"}
    if fix:
        bk = BK[int(fix[2:])]
        bf = BF[int(flo[2:])]
        d.update({"fixed": fix, "floating": flo, "seat_fix": bk[0], "seat_fix_L": bk[1] + 2, "thread_L": 12,
                  "drive_d": bk[0] - 2, "drive_L": 15 + bk[0], "seat_flo": bf[0], "seat_flo_L": bf[1] + 2})
    return d


def _bs_build(d):
    r = d["d"] / 2
    if "fixed" not in d:
        from .screws import _bands, mark_thread
        return F.body_color(mark_thread(F.revolve([(0, 0), (r - 0.5, 0), (r, 0.5)] + _bands(r, 0.5, d["L"] - 0.5, d["lead"])
                                                  + [(r - 0.5, d["L"]), (0, d["L"])], clean=False),
                                        (r, 0.5, d["L"] - 0.5, d["lead"])), (0.70, 0.69, 0.67))
    from .strojtab import light as st
    L = d["L"]
    a = d["seat_flo"] / 2
    # snap ring groove ČSN 02 2930 / DIN 471: full seat diameter for >= edge_min beyond the groove (else it slides off)
    c = st.circlip(d["seat_flo"])
    g, w, e = c.groove_d / 2, c.groove_w, max(1.0, c.edge_min) + 0.5
    pts = [(0, 0), (a - 0.3, 0), (a, 0.3), (a, e), (g, e), (g, e + w), (a, e + w), (a, d["seat_flo_L"]),
           (r - 0.5, d["seat_flo_L"]), (r, d["seat_flo_L"] + 0.5)]
    zf = L - d["drive_L"] - d["thread_L"] - d["seat_fix_L"]
    b = d["seat_fix"] / 2
    from .screws import _bands, mark_thread
    pts += _bands(r, d["seat_flo_L"] + 0.5, zf - 0.5, d["lead"]) + [(r - 0.5, zf), (b, zf), (b, zf + d["seat_fix_L"])]
    pts += _bands(b, zf + d["seat_fix_L"], L - d["drive_L"], _bk_pitch(d["seat_fix"]))
    pts += [(d["drive_d"] / 2, L - d["drive_L"]), (d["drive_d"] / 2, L - 0.5), (d["drive_d"] / 2 - 0.5, L), (0, L)]
    body = mark_thread(F.revolve(pts, clean=False), (r, d["seat_flo_L"] + 0.5, zf - 0.5, d["lead"]),
                       (b, zf + d["seat_fix_L"], L - d["drive_L"], _bk_pitch(d["seat_fix"])))
    return F.body_color(body, (0.70, 0.69, 0.67))   # preserve the edge at the lock-nut thread


register(Family("BALLSCREW", "Kuličkový šroub (hřídel) s obrobenými konci", "Pohony/Kuličkové šrouby", words=["BALLSCREW"],
                regex=r"(?P<d>\d{2})(?P<l>\d{2})\s*x\s*(?P<L>\d+(?:\.\d+)?)(?:\s+(?P<fix>BK\d{2})\s*[-/]\s*(?P<flo>BF\d{2}))?$",
                parse=_bs_parse, build=_bs_build, rows=[[f"BALLSCREW {k[0]:02d}{k[1]:02d}", k[0], k[1]] for k in SFU],
                columns=["code", "d", "lead"], example="BALLSCREW 1605x600 BK12-BF12",
                aliases="kuličkový šroub hřídel ball screw shaft end machining", ptype="purchased",
                source=TYPICAL + " (end machining derived from the BK / BF bores)", status="typical",
                anchors=lambda d: {"end_a": (0, 0, 0), "end_b": (0, 0, d["L"]), "axis": "+Z; floating end at Z = 0"},
                note="Thread zones: plain cylindrical faces. With BKxx-BFxx: floating end = BF bore + snap ring groove, fixed end = BK bore "
                     "+ M x1 lock nut zone + drive journal (d1 - 2)."))

for _k, _tab, _title in (("BK", BK, "Ložisková jednotka pevná BK"), ("BF", BF, "Ložisková jednotka volná BF")):
    register(Family(_k, _title, "Pohony/Kuličkové šrouby", words=[_k], regex=r"(?P<s>\d{2})$", parse=_sup_parse,
                    build=_sup_build, rows=[[f"{_k}{s}", *v[:9]] for s, v in _tab.items()],
                    columns=["code", "d1", "L", "B" if _k == "BF" else "L1", "H" if _k == "BF" else "L2", "B1" if _k == "BF" else "L3",
                             "H1" if _k == "BF" else "B", "b" if _k == "BF" else "H", "h" if _k == "BF" else "B1",
                             "P" if _k == "BF" else "H1"], example=f"{_k}12",
                    aliases="ložisková jednotka uložení kuličkového šroubu support unit fixed side floating side bk bf",
                    ptype="purchased", source=SYK, status="catalogue", anchors=_sup_anchors, tools=_sup_tools(),
                    note=("Fixed side: 2 angular contact bearings DF, lock nut on the drive side. " if _k == "BK" else
                          "Supported side: 1 deep groove bearing, snap ring on the screw end. ")
                    + "Mounting: 2 vertical counterbored screws in the base; the screw end needs the matching machining "
                      "(BALLSCREW 1605x600 BK12-BF12)."))

# ================================================================ jaw coupling


def _jaw_parse(g, token, kw):
    D, L, a, b = float(g["D"]), float(g["L"]), float(g["a"]), float(g["b"])
    return {"size": f"JAW D{D:g}L{L:g} {a:g}x{b:g}", "D": D, "L": L, "bore_a": a, "bore_b": b, "type": "purchased",
            "mat": "aluminium + PU spider", "set_screw": "M3" if D < 20 else ("M4" if D < 30 else "M5")}


def _jaw_build(d):
    import cadquery as cq
    D, L = d["D"], d["L"]
    jaw = L * 0.2
    hub = (L - jaw) / 2
    r = D / 2

    def sector(r0, r1, a0, a1, z0, h):
        n = 8
        pts = [(r1 * math.cos(math.radians(a0 + (a1 - a0) * i / n)), r1 * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
        pts += [(r0 * math.cos(math.radians(a1 - (a1 - a0) * i / n)), r0 * math.sin(math.radians(a1 - (a1 - a0) * i / n))) for i in range(n + 1)]
        return _prism(pts, (0, 0, z0), (1, 0, 0), (0, 1, 0), (0, 0, 1), h)

    out = []
    for k, (z0, bore, angs) in enumerate(((0.0, d["bore_a"], (0, 120, 240)), (hub + jaw, d["bore_b"], (60, 180, 300)))):
        h = F.ring(r, 0, hub, z0)
        jz = hub if k == 0 else hub
        for a in angs:
            h = h.union(sector(r * 0.52, r, a - 20, a + 20, jz, jaw))
        h = _cut(h, [_cyl(bore / 2, L + 2, (0, 0, -1))])
        out.append(h.val())
    spider = F.ring(r * 0.5, r * 0.45, jaw, hub)
    for a in (30, 90, 150, 210, 270, 330):
        spider = spider.union(sector(r * 0.47, r * 0.98, a - 9.2, a + 9.2, hub, jaw))
    F.paint(spider, RED)
    out.append(spider.val())
    return F.body_color(cq.Workplane("XY").newObject(out), (0.80, 0.81, 0.83))


register(Family("JAW", "Pružná čelisťová spojka", "Pohony/Spojky", words=["JAW"],
                regex=r"D(?P<D>\d+(?:\.\d+)?)\s*L(?P<L>\d+(?:\.\d+)?)\s+(?P<a>\d+(?:\.\d+)?)\s*x\s*(?P<b>\d+(?:\.\d+)?)$",
                parse=_jaw_parse, build=_jaw_build,
                rows=[["JAW D20L25", 20, 25], ["JAW D25L30", 25, 30], ["JAW D30L35", 30, 35], ["JAW D40L50", 40, 50]],
                columns=["code", "D", "L"], example="JAW D25L30 8x10",
                aliases="spojka čelisťová pružná jaw coupling spider motor ball screw", ptype="purchased", source=TYPICAL,
                status="typical", anchors=lambda d: {"bottom": (0, 0, 0), "top": (0, 0, d["L"]), "axis": "+Z"},
                note="Two hubs (bores a / b) and the spider; one radial set screw per hub (not drawn). Leave room for the "
                     "set screw key: a window in the motor mount."))

# ================================================================ energy chain


def _ech_parse(g, token, kw):
    w, h, p = float(g["w"]), float(g["h"]), float(g["p"])
    end = (g.get("end") or "").upper().replace(" ", "")
    t = round(min(3.0, max(1.8, h / 10)), 1)
    return {"size": f"ECHAIN {w:g}x{h:g} P{p:g}" + (f" {end}" if end else ""), "inner_w": w, "outer_h": h, "pitch": p,
            "plate_t": t, "end": end, "width": w + 4 * t + 0.4, "type": "other", "mat": "PA6 GF"}


def chain_link(pitch, inner_w, outer_h, plate_t):
    """{"side": +Y side plate (mirror for -Y by turning 180 deg about X), "bar": crossbar}."""
    import cadquery as cq
    r = outer_h / 2
    w0 = inner_w / 2
    yi0, yi1 = w0, w0 + plate_t
    yo0, yo1 = w0 + plate_t + 0.2, w0 + 2 * plate_t + 0.2
    mid = pitch / 2

    def lobe(xa, xb, y0, y1):
        prof = cq.Workplane("XZ").center(xa, 0).circle(r).extrude(-(y1 - y0)).translate((0, y0, 0))
        return prof.union(_box(min(xa, xb), max(xa, xb), y0, y1, -r, r))

    rear = _cut(lobe(0.0, min(mid + 1.0, pitch - r - 1.0), yo0, yo1), [_cyl(r * 0.22 + 0.1, 10, (0, yo0 - 1, 0), (0, 1, 0))])
    fx = max(mid - 1.0, r + 1.0)
    front = lobe(pitch, fx, yi0, yi1).union(_box(fx, min(mid + 1.0, pitch - r - 1.0), yi0, yo1, -r, r))
    pin = cq.Workplane("XY").add(_cyl(r * 0.22, yo1 - yi1 - 0.3, (pitch, yi1, 0), (0, 1, 0)))
    side = rear.union(front).union(pin)
    side = _cut(side, [_box(mid - 3.0, mid + 3.0, yi0 - 1, yo1 + 1, -r + 3.0, r - 3.0).val()])
    bar = _box(mid - pitch * 0.18, mid + pitch * 0.18, -w0, w0, r - 4.0, r - 0.5)
    return {"side": side, "bar": bar}


def chain_end(pitch, inner_w, outer_h, plate_t, L, fixed, holes=(), flange_t=3.0):
    """End bracket: pivot at X = 0, along +X to L, flange on -Z. fixed=True: pin (into the first link's hole),
    False: hole (takes the last link's pin). holes [(x, y, 'tap' | 'clear')] M5 in the flange."""
    import cadquery as cq
    r = outer_h / 2
    w0 = inner_w / 2
    ya, yb = (w0, w0 + plate_t) if fixed else (w0 + plate_t + 0.2, w0 + 2 * plate_t + 0.2)
    body = None
    for s in (1, -1):
        prof = cq.Workplane("XZ").circle(r).extrude(-(yb - ya)).translate((0, ya if s > 0 else -yb, 0))
        side = prof.union(_box(0, L, min(ya * s, yb * s), max(ya * s, yb * s), -r, r))
        if fixed:
            yo1 = w0 + 2 * plate_t + 0.2
            side = side.union(cq.Workplane("XY").add(_cyl(r * 0.22, yo1 - yb - 0.3, (0, s * yb, 0), (0, s, 0))))
        else:
            side = _cut(side, [_cyl(r * 0.22 + 0.1, 10, (0, s * (ya - 1), 0), (0, s, 0))])
        body = side if body is None else body.union(side)
    body = body.union(_box(2.0, L, -yb, yb, -r - flange_t, -r))
    t = [_tapped("M5", flange_t, (x, y, -r - flange_t)) if k == "tap" else _cyl(5.5 / 2, flange_t + 1, (x, y, -r - flange_t - 0.5))
         for x, y, k in holes]
    return _cut(body, t, clean=False)


def _ech_build(d):
    import cadquery as cq
    if d["end"]:
        return F.body_color(chain_end(d["pitch"], d["inner_w"], d["outer_h"], d["plate_t"], max(25.0, d["pitch"]),
                                      d["end"].endswith("F"), [(12.5, s * d["inner_w"] / 4, "tap") for s in (-1, 1)]), BLACK)
    lk = chain_link(d["pitch"], d["inner_w"], d["outer_h"], d["plate_t"])
    other = lk["side"].rotate((0, 0, 0), (1, 0, 0), 180)
    bar2 = lk["bar"].rotate((0, 0, 0), (1, 0, 0), 180)
    F.paint(lk["bar"], (0.40, 0.41, 0.43))
    F.paint(bar2, (0.40, 0.41, 0.43))
    return F.body_color(cq.Workplane("XY").newObject([lk["side"].val(), other.val(), lk["bar"].val(), bar2.val()]), BLACK)


register(Family("ECHAIN", "Energetický řetěz - článek / koncový úchyt", "Pohony/Energetické řetězy", words=["ECHAIN"],
                regex=r"(?P<w>\d+(?:\.\d+)?)\s*x\s*(?P<h>\d+(?:\.\d+)?)\s*P(?P<p>\d+(?:\.\d+)?)(?:\s+(?P<end>END\s*[FM]))?$",
                parse=_ech_parse, build=_ech_build,
                rows=[["ECHAIN 15x15 P20"], ["ECHAIN 25x20 P25"], ["ECHAIN 40x28 P33"], ["ECHAIN 60x35 P50"]],
                columns=["code"], example="ECHAIN 40x28 P33",
                aliases="energetický řetěz kabelový řetěz energy chain cable carrier drag chain igus link end bracket",
                ptype="other", source=TYPICAL, status="typical",
                anchors=lambda d: {"origin": (0, 0, 0), "next": (d["pitch"], 0, 0), "axis": "+X = chain direction"},
                note="inner width x outer height, pitch. One link = 2 side plates + 2 crossbars. 'END F' fixed-end bracket "
                     "(pin into the first link), 'END M' moving-end bracket. Lay a whole chain with cadtools.echain: "
                     "a whole number of links, both brackets bolted, the bend where the link count puts it."))

# ================================================================ inductive proximity sensor
SENSOR = {8: (1.0, 13, 4), 12: (1.0, 17, 4), 18: (1.0, 24, 4), 30: (1.5, 36, 5)}   # thread pitch, nut s, nut m


def _sen_parse(g, token, kw):
    dd, L = int(g["d"]), float(g["L"])
    P, s, m = F.table(SENSOR, dd, "SENSOR")
    return {"size": f"SENSOR M{dd}x{L:g}", "d": dd, "P": P, "L": L, "nut": f"M{dd}x{P:g}", "nut_s": s, "nut_m": m,
            "face_d": round(dd - 1.3 * P, 2), "sensing_mm": {8: 2, 12: 4, 18: 8, 30: 15}[dd], "type": "electrical",
            "mat": "brass nickel plated"}


def _sen_build(d):
    import cadquery as cq
    r = d["d"] / 2
    from .screws import _bands, mark_thread
    body = mark_thread(F.revolve([(0, 1.0), (r, 1.0)] + _bands(r, 1.0, d["L"], d["P"]) + [(0, d["L"])], clean=False), (r, 1.0, d["L"], d["P"]))
    face = F.ring(d["face_d"] / 2, 0, 1.0, 0.0)          # sensing cap: inside the thread, so the nuts run off the end
    tail = F.ring(d["d"] / 2 * 0.8, 0, 10.0, d["L"])
    F.paint(face, BLUE)
    F.paint(tail, BLACK)
    return F.body_color(cq.Workplane("XY").newObject([body.val(), face.val(), tail.val()]), (0.75, 0.73, 0.68))


register(Family("SENSOR", "Indukční snímač válcový", "Elektro/Snímače", words=["SENSOR"], regex=r"M(?P<d>\d+)\s*x\s*(?P<L>\d+)$",
                parse=_sen_parse, build=_sen_build, rows=[[f"SENSOR M{k}", v[1], v[2]] for k, v in SENSOR.items()],
                columns=["code", "nut s", "nut m"], example="SENSOR M12x60",
                aliases="indukční snímač čidlo koncový spínač inductive proximity sensor limit switch",
                ptype="electrical", source=TYPICAL, status="typical",
                anchors=lambda d: {"bottom": (0, 0, 0), "face": (0, 0, 0), "end": (0, 0, d["L"]), "axis": "+Z from the face"},
                note="Fine thread M x P over the whole body; two thin nuts (s / m in the table) hold it in a plate. The "
                     "sensing cap is inside the thread so the nuts can be run off over the face end. Sensing range: "
                     "sensing_mm (flush type)."))


# ================================================================ sensor nut (thin fine-thread hex nut of a cylindrical sensor)
def _snut_parse(g, token, kw):
    dd = int(g["d"])
    P, s, m = F.table(SENSOR, dd, "SNUT")
    if g.get("P") and abs(float(g["P"]) - P) > 1e-9:
        raise ValueError(f"SNUT M{dd}: sensor thread is M{dd}x{P:g}")
    return {"size": f"SNUT M{dd}x{P:g}", "d": dd, "P": P, "s": s, "m": m, "tap": dd - P, "type": "fastener",
            "std_code": f"SNUT M{dd}x{P:g}"}


def _snut_build(d):
    import cadquery as cq
    from .screws import _bands
    s, m, rt = d["s"], d["m"], d["tap"] / 2
    nut = cq.Workplane("XY").polygon(6, s / math.cos(math.pi / 6)).extrude(m)
    nut = nut.intersect(cq.Workplane("XY").add(cq.Solid.makeCone(s / 2 + m, s / 2 - 0.1, m + 0.4,
                                                                 cq.Vector(0, 0, -0.2))))      # 30 deg chamfer
    bore = F.revolve([(0, -0.1), (rt, -0.1)] + _bands(rt, -0.1, m + 0.1, d["P"]) + [(0, m + 0.1)], clean=False)
    from .screws import mark_thread
    return F.body_color(mark_thread(nut.cut(bore, clean=False), (rt, 0, m, d["P"])), (0.70, 0.69, 0.67))


register(Family("SNUT", "Matice snímače (tenká, jemný závit)", "Elektro/Snímače", words=["SNUT"],
                regex=r"M(?P<d>\d+)(?:\s*x\s*(?P<P>[\d.]+))?$", parse=_snut_parse, build=_snut_build,
                rows=[[f"SNUT M{k}x{v[0]:g}", v[1], v[2]] for k, v in SENSOR.items()], columns=["code", "s", "m"],
                example="SNUT M12x1", aliases="matice snímače čidla sensor nut thin fine thread", ptype="fastener",
                source=TYPICAL, status="typical",
                anchors=lambda d: {"bottom": (0, 0, 0), "top": (0, 0, d["m"]), "axis": "+Z"},
                note="Thin hex nut M x P of the SENSOR family (s / m from the sensor table); bore = tap convention d - P."))
