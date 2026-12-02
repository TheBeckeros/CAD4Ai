"""Single-cylinder crank mechanism: X = crank axis, Z = cylinder axis, saved at top dead centre."""
import os, sys, math, json
sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadquery as cq
import cadtools
from cadtools.parts import place, cut, drill, apply_colors
from cadtools.expect import expect

# --- Mechanism ---
BORE = 56.0      # cylinder bore [mm]
STROKE = 50.0    # piston stroke [mm]
ROD_L = 100.0    # rod length between centres [mm]
# --- Crankshaft ---
PIN_D = 36.0     # crank pin diameter [mm]
PIN_HALF = 11.15 # half length of crank pin [mm]
WEB_T = 16.0     # web thickness [mm]
CW_R = 56.0      # counterweight radius [mm]
COLLAR_D = 38.0  # bearing shoulder diameter [mm]
COLLAR_T = 2.0   # bearing shoulder length [mm]
# --- Rod ---
ROD_W = 22.0     # big end width [mm]
SMALL_W = 20.0   # small end width [mm]
BOLT_Y = 26.0    # rod bolt offset [mm]
CAP_H = 16.0     # cap bolt seat depth [mm]
# --- Piston ---
WRIST_D = 16.0   # piston pin diameter [mm]
COMP_H = 28.0    # pin to crown [mm]
SKIRT = 20.0     # pin to skirt bottom [mm]
# --- Crankcase ---
CAV_R = 70.0     # cavity radius [mm]
CAV_X = 28.6     # cavity half width [mm]
CASE_R = 78.0    # case outer radius [mm]
DECK = 84.0      # cylinder deck height [mm]
CYL_TOP = 154.0  # cylinder top [mm]

R = STROKE / 2
BEAR_IN = PIN_HALF + WEB_T + COLLAR_T
BEAR_OUT = BEAR_IN + 16
X, MX, DZ = (1, 0, 0), (-1, 0, 0), (0, 0, -1)


def cx(r, x0, x1, y=0, z=0):
    return cq.Workplane("YZ", origin=(x0, y, z)).circle(r).extrude(x1 - x0)


def cz(r, z0, z1, x=0, y=0):
    return cq.Workplane("XY", origin=(x, y, z0)).circle(r).extrude(z1 - z0)


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


# ---------- crankshaft (one forging)
def crank():
    p, f, r = PIN_HALF, 1.5, PIN_D / 2
    prof = (cq.Workplane("XY").moveTo(-p, 0).lineTo(-p, r + f)
            .threePointArc((-p + f * (1 - math.sqrt(0.5)), r + f * (1 - math.sqrt(0.5))), (-p + f, r))
            .lineTo(p - f, r)
            .threePointArc((p - f * (1 - math.sqrt(0.5)), r + f * (1 - math.sqrt(0.5))), (p, r + f))
            .lineTo(p, 0).close())
    s = prof.revolve(360, (0, 0, 0), (1, 0, 0)).translate((0, 0, R))
    for k in (-1, 1):
        a, b = sorted((k * p, k * (p + WEB_T)))
        web = cx(24, a, b, 0, R).union(box(a, b, -24, 24, 0, R))
        web = web.union(cx(CW_R, a, b).intersect(box(a, b, -60, 60, -60, 6)))
        s = s.union(web)

        def seg(rad, x0, x1, ch=0.0):
            c = cx(rad, *sorted((k * x0, k * x1)))
            return c.faces(">X" if k > 0 else "<X").chamfer(ch) if ch else c
        s = s.union(seg(COLLAR_D / 2, p + WEB_T - 1, BEAR_IN)).union(seg(15, BEAR_IN - 1, BEAR_OUT + .5, .4))
        s = s.union(seg(14, BEAR_OUT, 60))
        s = s.union(seg(12.5, 59, 91 if k > 0 else 95, .8))
        if k > 0:
            s = s.union(seg(10, 90, 120, 1))
        s = cut(s, "DIN 6885 A 8x7x25", "shaft", at=(k * 75.5, 0, 12.5), anchor="shaft_surface")
        e = 120 if k > 0 else 95                          # lathe centre hole
        cone = (cq.Workplane("XY").polyline([(k * e, 0), (k * e, 4), (k * (e - 7), 0)]).close()
                .revolve(360, (0, 0, 0), (1, 0, 0)))
        s = s.cut(cone)
    return s


# ---------- rod (own origin = crank pin centre, moved up by R)
def rod_blank():
    b = box(-ROD_W / 2, ROD_W / 2, -34, 34, -CAP_H, 22).edges("|X").fillet(3)
    b = b.union(cx(26, -ROD_W / 2, ROD_W / 2))
    sh = (cq.Workplane("YZ", origin=(-7, 0, 0))
          .polyline([(-15, 20), (15, 20), (9.5, ROD_L), (-9.5, ROD_L)]).close().extrude(14))
    poc = (cq.Workplane("YZ").polyline([(-8.5, 34), (8.5, 34), (5.5, 80), (-5.5, 80)]).close().extrude(5)
           .edges("|X").fillet(2))
    sh = sh.cut(poc.translate((4, 0, 0))).cut(poc.translate((-9, 0, 0)))
    b = b.union(sh).union(cx(13, -SMALL_W / 2, SMALL_W / 2, 0, ROD_L))
    b = b.cut(cx(20, -20, 20)).cut(cx(9.5, -20, 20, 0, ROD_L))
    return b.cut(cz(1.5, ROD_L + 5, ROD_L + 20))


def lug(sign, g=0.0):   # shell locating lug at the parting face
    z = (0, 5 + g) if sign > 0 else (-5 - g, 0)
    y = (18.8, 21.0 + g) if sign > 0 else (-21.0 - g, -18.8)
    return box(3 - g, 7 + g, *y, *z)


def rod():
    s = rod_blank().intersect(box(-30, 30, -60, 60, 0, 200)).cut(lug(1, .15))
    for y in (-BOLT_Y, BOLT_Y):
        s = s.cut(cz(3.4, -1, 23, 0, y))
    return s


def cap():
    s = rod_blank().intersect(box(-30, 30, -60, 60, -60, 0)).cut(lug(-1, .15))
    for y in (-BOLT_Y, BOLT_Y):
        s = s.cut(cz(4.2, -40, 1, 0, y)).cut(cz(6.75, -40, -CAP_H, 0, y))
    return s.cut(cz(2, -40, 0))                           # oil scoop hole


def shell(sign):
    s = cx(20, -9, 9).cut(cx(PIN_D / 2 + .03, -9, 9))
    s = s.intersect(box(-30, 30, -60, 60, *((0, 60) if sign > 0 else (-60, 0))))
    s = s.union(lug(sign).cut(cx(19, -30, 30)))
    return s.cut(cz(2, -40, 0)) if sign < 0 else s


# ---------- piston (origin = pin centre)
GROOVES = [(COMP_H - 6.5, 1.5), (COMP_H - 11, 1.5), (COMP_H - 16, 2.5)]  # bottom z, height


def piston():
    s = cz(BORE / 2 - .05, -SKIRT, COMP_H).faces(">Z").chamfer(.5)
    cav = cz(25.2, -SKIRT, 8).union(cz(21.5, 7, COMP_H - 7))
    boss = cx(13, -27, 27).union(box(-27, 27, -13, 13, 0, COMP_H - 4)).cut(box(-10.5, 10.5, -30, 30, -30, 40))
    s = s.cut(cav.cut(boss)).cut(cx(WRIST_D / 2 + .01, -40, 40))
    for z, h in GROOVES:
        s = s.cut(cz(30, z - .02, z + h + .02).cut(cz(25.1, z - .02, z + h + .02)))
    for k in (-1, 1):                                     # slipper skirt: room for the counterweights
        s = s.cut(box(*sorted((k * 10.5, k * 40)), -40, 40, -SKIRT - 1, -14))
    z, h = GROOVES[2]
    for i in range(8):
        s = s.cut(cx(1, 19, 27, 0, z + h / 2).rotate((0, 0, 0), (0, 0, 1), 22.5 + 45 * i))
    for k in (-1, 1):
        s = cut(s, "DIN 472 16", "groove", at=(k * 23.05, 0, 0), up=(k, 0, 0))
    return s


def ring(i):
    z, h = GROOVES[i]
    s = cz(BORE / 2 - .01, z, z + h).cut(cz(25.5, z, z + h))
    if i == 2:                                            # oil ring: groove between two lands
        s = s.cut(cz(30, z + .8, z + 1.7).cut(cz(27, z + .8, z + 1.7)))
    s = s.cut(box(20, 30, -.15, .15, z - 1, z + h + 1))
    return s.rotate((0, 0, 0), (0, 0, 1), 60 + 120 * i)   # gaps 120 deg apart


# ---------- cylinder, case, flywheel
def cylinder():
    s = box(-45, 45, -45, 45, DECK, DECK + 10).edges("|Z").fillet(5)
    s = s.union(cz(32, 58, DECK)).union(cz(34, DECK + 9, CYL_TOP))
    for i in range(6):
        s = s.union(cz(43, 103 + 8 * i, 106 + 8 * i))
    s = s.union(cz(43, CYL_TOP - 6, CYL_TOP)).cut(cz(BORE / 2, 0, 200))
    s = s.cut(cq.Workplane("XY").add(cq.Solid.makeCone(BORE / 2 + 1.5, BORE / 2, 3, pnt=cq.Vector(0, 0, 58))))
    for x in (-37, 37):
        for y in (-37, 37):
            s = drill(s, (x, y, DECK + 10), 9, 11)
    return s


BOLT_A = [45, 10, -25, -60, -120, -155, 170, 135]
DOWEL_A = [-90, 28]


def on(a, r=84):
    return r * math.cos(math.radians(a)), r * math.sin(math.radians(a))


def case(k):
    s = cx(CASE_R, 0, 38).union(cx(39, 30, BEAR_OUT + 11)).union(cx(90, 0, 10))
    s = s.union(box(0, 45, -45, 45, 30, DECK)).union(box(0, 45, -100, 100, -96, -84)).union(box(0, 38, -30, 30, -90, -60))
    s = s.intersect(box(-1, 80, -120, 120, -96, DECK))
    s = s.cut(cx(CAV_R, -1, CAV_X)).cut(cz(32.1, 40, 100))
    s = s.cut(cx(31, 20, BEAR_OUT + .1)).cut(cx(27, 40, BEAR_OUT + 2.1)).cut(cx(20, 40, 80))
    for a in BOLT_A:
        y, z = on(a)
        s = s.cut(cx(2.5 if k > 0 else 3.3, -1, 11, y, z)).cut(cx(5.5, 10, 37, y, z))
    for a in DOWEL_A:
        s = s.cut(cx(3, -1, 8.5, *on(a)))
    for y in (-37, 37):
        s = drill(s, (37, y, DECK), 6.8, 18)
    for y in (-90, 90):
        s = drill(s, (30, y, -84), 9, 13)
    return s if k > 0 else s.mirror("YZ")


def flywheel():
    s = cx(70, 64, 92).cut(cx(56, 60, 70)).cut(cx(56, 80, 100)).union(cx(24, 60, 92)).cut(cx(12.5, 50, 100))
    for i in range(6):
        a = math.radians(60 * i + 30)
        s = s.cut(cx(9, 60, 100, 40 * math.cos(a), 40 * math.sin(a)))
    s = s.cut(box(50, 100, -4, 4, 8, 13))                 # keyway sides down to the bore
    return cut(s, "DIN 6885 A 8x7x25", "hub", at=(75.5, 0, 12.5), anchor="shaft_surface")


C = {"steel": (.55, .57, .6), "rod": (.42, .45, .5), "alu": (.8, .82, .84), "case": (.62, .68, .74),
     "iron": (.35, .36, .38), "bronze": (.75, .55, .25), "dark": (.22, .23, .25)}
groups = {n: cq.Assembly(name=n) for n in ("Klika", "Ojnice", "Pist", "Skrin")}
meta, owned = {}, {g: [] for g in groups}


def add(g, name, wp, col="steel", mat=None, std=None, typ="custom"):
    groups[g].add(wp, name=name, color=cq.Color(*C[col]))
    owned[g].append(name)
    meta[name] = {"type": typ, "subassembly": g, **({"material": mat} if mat else {}), **({"standard": std} if std else {})}


def stdp(g, name, code, at, up, typ="fastener", **kw):
    add(g, name, place(code, at=at, up=up, **kw), "dark", None, code, typ)


crank_s = crank()
add("Klika", "KLIKOVY_HRIDEL", crank_s, "steel", "42CrMo4")
add("Klika", "SETRVACNIK", flywheel(), "iron", "EN-GJL-250")
for k, n in ((1, "SETRVACNIK"), (-1, "VYSTUP")):
    stdp("Klika", f"PERO_{n}", "DIN 6885 A 8x7x25", (k * 75.5, 0, 12.5), (0, 0, 1), "other", anchor="shaft_surface")
stdp("Klika", "PODLOZKA_M20", "ISO 7089 M20", (92, 0, 0), X)
stdp("Klika", "MATICE_M20", "ISO 7040 M20", (95, 0, 0), X)


def lift(w, z):
    return w.translate((0, 0, z))


W = R + ROD_L
add("Ojnice", "OJNICE", lift(rod(), R), "rod", "42CrMo4")
add("Ojnice", "VICKO_OJNICE", lift(cap(), R), "rod", "42CrMo4")
add("Ojnice", "PANEV_HORNI", lift(shell(1), R), "bronze", "ocel + AlSn20", typ="bearing")
add("Ojnice", "PANEV_DOLNI", lift(shell(-1), R), "bronze", "ocel + AlSn20", typ="bearing")
bush = cx(9.5, -10, 10).cut(cx(WRIST_D / 2 + .015, -10, 10)).cut(cz(1.5, 0, 20))
add("Ojnice", "POUZDRO_OKA", lift(bush, W), "bronze", "CuSn8", typ="bearing")
for i, y in enumerate((-BOLT_Y, BOLT_Y), 1):
    stdp("Ojnice", f"SROUB_OJNICE_M8x35_{i}", "ISO 4762 M8x35", (0, y, R - CAP_H), DZ)

add("Pist", "PIST", lift(piston(), W), "alu", "AlSi12CuNiMg")
add("Pist", "PISTNI_CEP", lift(cx(WRIST_D / 2, -23, 23).cut(cx(5, -30, 30)), W), "steel", "16MnCr5")
for i, n in enumerate(("KROUZEK_TESNICI_1", "KROUZEK_TESNICI_2", "KROUZEK_STIRACI")):
    add("Pist", n, lift(ring(i), W), "dark", "EN-GJL-250", typ="other")
for k, n in ((-1, "L"), (1, "P")):
    stdp("Pist", f"POJISTKA_CEPU_{n}", "DIN 472 16", (k * 23.05, 0, W), (k, 0, 0))

for k, n in ((-1, "L"), (1, "P")):
    add("Skrin", f"SKRIN_{n}", case(k), "case", "AlSi9Cu3")
    stdp("Skrin", f"LOZISKO_6206_{n}", "6206", (k * BEAR_IN, 0, 0), (k, 0, 0), "bearing")
    stdp("Skrin", f"GUFERO_{n}", "DIN 3760 28x40x7", (k * (BEAR_OUT + 4), 0, 0), (k, 0, 0), "seal", anchor="face")
add("Skrin", "VALEC", cylinder(), "iron", "EN-GJL-250")
for i, (x, y) in enumerate([(a, b) for a in (-37, 37) for b in (-37, 37)], 1):
    stdp("Skrin", f"SROUB_VALCE_M8x25_{i}", "ISO 4762 M8x25", (x, y, DECK + 10), (0, 0, 1))
for i, a in enumerate(BOLT_A, 1):
    stdp("Skrin", f"SROUB_SKRINE_M6x20_{i}", "ISO 4762 M6x20", (-10, *on(a)), MX)
for i, a in enumerate(DOWEL_A, 1):
    stdp("Skrin", f"KOLIK_6x16_{i}", "ISO 8734 6x16", (-8, *on(a)), X)

meta["KLIKOVY_HRIDEL"]["motion"] = {"type": "crank", "rod": "OJNICE", "slider": "PIST"}
assy = cq.Assembly(name="Klikovy_mechanismus")
for g in groups.values():
    assy.add(g, name=g.name)
apply_colors(assy)
HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "klikovka.parts.json"), "w", encoding="utf-8") as fh:
    json.dump({"parts": meta}, fh, indent=1)


# ---------- positions for the full-turn check below (the viewer links the parts itself, see "motion" in parts.json)
def pose(deg):
    t = math.radians(deg)
    a = math.asin(-R * math.sin(t) / ROD_L)
    return {"Klika": deg, "Pist": R * math.cos(t) + ROD_L * math.cos(a) - W, "Ojnice": math.degrees(a)}


expect("PIST").size(y=55.9)
expect("PIST", "VALEC").clearance(min=.04)
expect("PANEV_HORNI", "KLIKOVY_HRIDEL").clearance(min=.02)
expect("SROUB_SKRINE_").count(8)
expect.no_collisions()
assy.export(os.path.join(HERE, "klikovka.cad4ai"))

# ---------- full-turn check: SWEEP=1 python klikovka.py
if os.environ.get("SWEEP"):
    prt = {g: {c.name.split("/")[-1]: cq.Compound.makeCompound(c.obj.vals()) for c in groups[g].children} for g in groups}
    v = crank_s.val()
    print("crank unbalance z [g.mm]:", round(cq.Shape.centerOfMass(v).z * v.Volume() * .00785))
    for d in range(0, 360, 15):
        q = pose(d)

        def mv(g, s):
            if g == "Klika":
                return s.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), d)
            if g == "Ojnice":
                s = s.rotate(cq.Vector(0, 0, W), cq.Vector(1, 0, W), q["Ojnice"])
            return s if g == "Skrin" else s.translate(cq.Vector(0, 0, q["Pist"]))
        m = {g: {n: mv(g, s) for n, s in prt[g].items()} for g in prt}
        out = []
        for A, B in (("Klika", "Ojnice"), ("Klika", "Pist"), ("Klika", "Skrin"), ("Ojnice", "Pist"), ("Ojnice", "Skrin"), ("Pist", "Skrin")):
            for na, a in m[A].items():
                for nb, b in m[B].items():
                    ba, bb = a.BoundingBox(), b.BoundingBox()
                    if any(getattr(ba, e + "max") < getattr(bb, e + "min") or getattr(bb, e + "max") < getattr(ba, e + "min") for e in "xyz"):
                        continue
                    vol = a.intersect(b).Volume()
                    if vol > .05:
                        out.append((na, nb, round(vol, 2)))
        rodc = cq.Compound.makeCompound(list(m["Ojnice"].values()))
        print(d, "hits", out, "rod-case %.2f piston-crank %.2f rod-cyl %.2f" % (
            rodc.distance(prt["Skrin"]["SKRIN_P"]), m["Pist"]["PIST"].distance(m["Klika"]["KLIKOVY_HRIDEL"]),
            rodc.distance(prt["Skrin"]["VALEC"])), flush=True)
    rho = {"PIST": .0027}
    mass = {g: sum(o.Volume() * rho.get(n, .00785) for n, o in prt[g].items()) for g in ("Pist", "Ojnice")}
    zc = sum(o.Volume() * cq.Shape.centerOfMass(o).z for o in prt["Ojnice"].values()) / sum(o.Volume() for o in prt["Ojnice"].values())
    rot = mass["Ojnice"] * (W - zc) / ROD_L
    rec = mass["Pist"] + mass["Ojnice"] - rot
    print("rotating g", round(rot), "reciprocating g", round(rec), "balanced share of reciprocating",
          round((-cq.Shape.centerOfMass(v).z * v.Volume() * .00785 / R - rot) / rec, 2))
