"""Společné pomocníky modelu domu: stavitel sestavy (vnořené podsestavy + parts.json), geometrie, trasy potrubí.

Osy domu: X = délka kontejneru (0 = západní čelo), Y = šířka (0 = jižní líc K2), Z = nahoru (0 = spodek odlitků).
Všechny rozměry v mm.
"""
import math

import cadquery as cq

V = cq.Vector

# ---------------------------------------------------------------- barvy
COL = {
    "corten_k1": (0.24, 0.26, 0.28),      # K1 lakovaný antracit
    "corten_k2": (0.45, 0.22, 0.13),      # K2 rezavě červený
    "cast": (0.20, 0.20, 0.21),
    "steel": (0.55, 0.56, 0.58), "steel_dark": (0.30, 0.31, 0.33), "galv": (0.72, 0.74, 0.76),
    "mw": (0.93, 0.80, 0.35), "mw_roof": (0.90, 0.76, 0.30), "pir": (0.86, 0.85, 0.70), "pur": (0.95, 0.90, 0.62),
    "celuloza": (0.62, 0.62, 0.60), "dvd": (0.55, 0.42, 0.28), "eps": (0.95, 0.95, 0.95),
    "osb": (0.80, 0.66, 0.42), "wood": (0.78, 0.62, 0.42), "larch": (0.66, 0.45, 0.28), "kvh": (0.85, 0.72, 0.50),
    "cetris": (0.62, 0.62, 0.60), "svd": (0.88, 0.86, 0.80), "sdk": (0.92, 0.92, 0.90), "sdk_h": (0.70, 0.85, 0.75),
    "foil": (0.25, 0.35, 0.55), "foil_grey": (0.45, 0.47, 0.50), "pvc_roof": (0.55, 0.57, 0.60),
    "render": (0.90, 0.89, 0.85), "vinyl": (0.72, 0.60, 0.45), "tile": (0.82, 0.83, 0.82), "tile_wall": (0.93, 0.94, 0.94),
    "glass": (0.55, 0.75, 0.92, 0.35), "frame": (0.22, 0.23, 0.25), "frame_in": (0.95, 0.95, 0.95),
    "white": (0.96, 0.96, 0.96), "ceramic": (0.98, 0.98, 0.98), "chrome": (0.80, 0.82, 0.85),
    "furn": (0.80, 0.72, 0.60), "furn_white": (0.93, 0.93, 0.92), "furn_dark": (0.30, 0.30, 0.32),
    "fabric": (0.40, 0.45, 0.52), "mattress": (0.92, 0.92, 0.95), "worktop": (0.35, 0.33, 0.30),
    "ht": (0.60, 0.62, 0.65), "kg": (0.85, 0.45, 0.20), "pex_cold": (0.15, 0.40, 0.80), "pex_hot": (0.80, 0.15, 0.12),
    "pe_water": (0.10, 0.10, 0.12), "insul_pipe": (0.35, 0.35, 0.38), "duct": (0.78, 0.80, 0.82),
    "duct_insul": (0.20, 0.20, 0.22), "cu": (0.75, 0.45, 0.25), "cable": (0.12, 0.12, 0.13),
    "cable_y": (0.85, 0.75, 0.20), "electro": (0.90, 0.90, 0.88), "pv": (0.08, 0.10, 0.20),
    "concrete": (0.65, 0.65, 0.62), "ground": (0.45, 0.55, 0.32), "gravel": (0.60, 0.58, 0.55),
    "zinc": (0.50, 0.52, 0.55), "alu": (0.78, 0.80, 0.83), "brass": (0.80, 0.63, 0.25), "black": (0.08, 0.08, 0.09), "rubber": (0.05, 0.05, 0.05),
}


def color(c):
    if c is None:
        return None
    if isinstance(c, str):
        c = COL[c]
    return cq.Color(*c)


# ---------------------------------------------------------------- stavitel sestavy

class House:
    """Díly do vnořených podsestav podle cesty 'Kontejner_K1/Ram'; parts.json záznamy v self.info.

    Podsestavy se připojí k rootu až v finish() (cq.Assembly.add kopíruje), díly se přidávají hned (živý náhled).
    """

    def __init__(self, name):
        self.name = name
        self.root = cq.Assembly(name=name)
        self.subs = {"": self.root}
        self.info = {}
        self.count = {}
        self.motion = {}
        self.shapes = {}
        self.resolved = {"": ""}

    def _sub(self, path):
        """Podsestava pro cestu 'A/B/C'. Jméno sestavy = poslední část cesty; když už je použité jinde, připojí se
        jméno rodiče (Ram -> Ram_Kontejner_K1). self.resolved[path] = cesta z těchto jmen (pro parts.json)."""
        if path in self.subs:
            return self.subs[path]
        parent = path.rsplit("/", 1)[0] if "/" in path else ""
        self._sub(parent)
        last = path.rsplit("/", 1)[-1]
        name = last
        used = {a.name for a in self.subs.values()} | set(self.info)
        if name in used:
            name = f"{last}_{parent.rsplit('/', 1)[-1]}" if parent else f"{last}_SA"
            i = 2
            while name in used:
                name = f"{last}_{i}"
                i += 1
        a = cq.Assembly(name=name)
        self.subs[path] = a
        self.resolved[path] = (self.resolved.get(parent, "") + "/" + name).lstrip("/")
        return a

    def uname(self, base):
        n = self.count.get(base, 0) + 1
        self.count[base] = n
        return f"{base}_{n:02d}"

    def add(self, name, shape, sub="", color_=None, typ="custom", std=None, mat=None, loc=None, pieces=False):
        """pieces=True: díl je záměrně z více kusů (prkna přerušená oknem, profil přerušený prostupem, MW po
        polích) – počet kusů se zapíše do parts.json ("pieces"), inspektor ho pak nehlásí jako rozpadlý."""
        if name in self.info:
            raise ValueError(f"duplicitní název dílu {name}")
        if isinstance(shape, cq.Workplane):
            shape = shape.val() if len(shape.vals()) == 1 else cq.Compound.makeCompound(shape.vals())
        a = self._sub(sub)
        kw = {"name": name, "color": color(color_)}
        if loc is not None:
            kw["loc"] = loc
        a.add(shape, **kw)
        self.shapes[name] = (shape, loc)
        rec = {"type": typ}
        if sub:
            rec["subassembly"] = self.resolved[sub]
        if std:
            rec["standard"] = std
        if mat:
            rec["material"] = mat
        n = len(shape.Solids()) if hasattr(shape, "Solids") else 1
        if pieces:
            if n > 1:
                rec["pieces"] = n
        elif n > 1:
            # B4: díl se nečekaně rozpadl (typicky řezem prostupu) – vypsat, ať se najde příčina
            print(f"!!! B4 {name}: {n} samostatných těles (záměr -> pieces=True, jinak opravit řez)")
        self.info[name] = rec
        return name

    def _relocate(self, name, new_path):
        """Přesune díl (už přidaný) do jiné podsestavy – pohyblivé díly mají vlastní podsestavu, aby se s nimi
        nehýbaly pevné díly stejné skupiny."""
        old = None
        for path, a in self.subs.items():
            for ch in a.children:
                if ch.name == name:
                    old = (path, a, ch)
                    break
            if old:
                break
        if not old:
            return
        path, a, ch = old
        a.children.remove(ch)
        a.objects.pop(name, None)
        t = self._sub(new_path)
        t.add(ch)
        self.info[name]["subassembly"] = self.resolved[new_path]

    def separate_moving(self):
        for nm, rec in self.motion.items():
            if nm not in self.info:
                continue
            m = rec.get("motion")
            with_ = m.get("with", []) if isinstance(m, dict) else []
            sub = self.info[nm].get("subassembly", "")
            # cesta podle původního klíče (resolved -> path)
            path = next((p for p, r in self.resolved.items() if r == sub), "")
            newp = (path + "/" if path else "") + f"POHYB_{nm}"
            for part in [nm] + [w for w in with_ if w in self.info]:
                self._relocate(part, newp)

    def finish(self):
        """Připojí podsestavy zdola nahoru a vrátí root."""
        self.separate_moving()
        paths = sorted((p for p in self.subs if p), key=lambda p: -p.count("/"))
        done = set()
        for p in paths:
            parent = p.rsplit("/", 1)[0] if "/" in p else ""
            # děti tohoto p jsou už připojené (hlubší cesty šly dřív)
            self.subs[parent].add(self.subs[p])
            done.add(p)
        return self.root


# ---------------------------------------------------------------- geometrie

def box(x0, x1, y0, y1, z0, z1):
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    z0, z1 = sorted((z0, z1))
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl(r, h, p=(0, 0, 0), d=(0, 0, 1)):
    return cq.Solid.makeCylinder(r, h, V(*p), V(*d))


def cyl2(p0, p1, r):
    """Válec z bodu p0 do p1."""
    d = V(*p1) - V(*p0)
    return cq.Solid.makeCylinder(r, d.Length, V(*p0), d.normalized())


def tube2(p0, p1, od, t):
    d = V(*p1) - V(*p0)
    L = d.Length
    o = cq.Solid.makeCylinder(od / 2, L, V(*p0), d.normalized())
    if t <= 0 or t >= od / 2:
        return o
    i = cq.Solid.makeCylinder(od / 2 - t, L + 2, V(*p0) - d.normalized(), d.normalized())
    return o.cut(i)


def _face(pts3):
    w = cq.Wire.makePolygon([V(*p) for p in pts3], close=True)
    return cq.Face.makeFromWires(w)


def prism_xy(pts, z0, z1):
    """Polygon v rovině XY (body (x, y)) vytažený od z0 do z1."""
    f = _face([(x, y, z0) for x, y in pts])
    return cq.Solid.extrudeLinear(f, V(0, 0, z1 - z0))


def prism_xz(pts, y0, y1):
    """Polygon v rovině XZ (body (x, z)) vytažený od y0 do y1."""
    f = _face([(x, y0, z) for x, z in pts])
    return cq.Solid.extrudeLinear(f, V(0, y1 - y0, 0))


def prism_yz(pts, x0, x1):
    """Polygon v rovině YZ (body (y, z)) vytažený od x0 do x1."""
    f = _face([(x0, y, z) for y, z in pts])
    return cq.Solid.extrudeLinear(f, V(x1 - x0, 0, 0))


def rect_tube_x(x0, x1, yc, zc, w, h, t):
    """Jekl podél X: šířka w (Y), výška h (Z), stěna t, osa (yc, zc)."""
    o = box(x0, x1, yc - w / 2, yc + w / 2, zc - h / 2, zc + h / 2)
    i = box(x0 - 1, x1 + 1, yc - w / 2 + t, yc + w / 2 - t, zc - h / 2 + t, zc + h / 2 - t)
    return o.cut(i)


def rect_tube_y(y0, y1, xc, zc, w, h, t):
    o = box(xc - w / 2, xc + w / 2, y0, y1, zc - h / 2, zc + h / 2)
    i = box(xc - w / 2 + t, xc + w / 2 - t, y0 - 1, y1 + 1, zc - h / 2 + t, zc + h / 2 - t)
    return o.cut(i)


def rect_tube_z(z0, z1, xc, yc, wx, wy, t):
    o = box(xc - wx / 2, xc + wx / 2, yc - wy / 2, yc + wy / 2, z0, z1)
    i = box(xc - wx / 2 + t, xc + wx / 2 - t, yc - wy / 2 + t, yc + wy / 2 - t, z0 - 1, z1 + 1)
    return o.cut(i)


def frame_ring(u0, u1, v0, v1, w, plane, d0, d1):
    """Obdélníkový rám (prstenec) šířky w kolem otvoru u0..u1 × v0..v1 (vnější hrana = otvor + w),
    plane 'xz' (u = x, v = z, hloubka y d0..d1) nebo 'yz' (u = y, v = z, hloubka x d0..d1)."""
    if plane == "xz":
        o = box(u0 - w, u1 + w, d0, d1, v0 - w, v1 + w)
        i = box(u0, u1, d0 - 1, d1 + 1, v0, v1)
    else:
        o = box(d0, d1, u0 - w, u1 + w, v0 - w, v1 + w)
        i = box(d0 - 1, d1 + 1, u0, u1, v0, v1)
    return o.cut(i)


def fuse_all(shapes):
    shapes = [s for s in shapes if s is not None]
    if not shapes:
        return None
    if len(shapes) == 1:
        return shapes[0]
    r = shapes[0].fuse(*shapes[1:])
    return r.clean()


FUZZY = None   # fuzzy boolean vypnutý (při tol > 0 vznikaly vadné tělesa)


def box6(s):
    """Obálka dílu (x0, y0, z0, x1, y1, z1), zapamatovaná u dílu: stejnými nástroji se řežou stovky dílů."""
    b = getattr(s, "_box6", None)
    if b is None:
        bb = s.BoundingBox()
        b = s._box6 = (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)
    return b


def cut_many(shape, tools, eps=0.0):
    """Jedna boolean operace s nástroji, které se aspoň obálkou dotýkají dílu."""
    if not tools:
        return shape
    ax, ay, az, bx, by, bz = box6(shape)
    ax, ay, az, bx, by, bz = ax + eps, ay + eps, az + eps, bx - eps, by - eps, bz - eps
    hit = []
    for t in tools:
        b = getattr(t, "_box6", None) or box6(t)
        if b[0] < bx and b[3] > ax and b[1] < by and b[4] > ay and b[2] < bz and b[5] > az:
            hit.append(t)
    if not hit:
        return shape
    try:
        r = shape.cut(*hit, tol=FUZZY)
    except TypeError:
        r = shape.cut(*hit)
    return r


def compound(shapes):
    return cq.Compound.makeCompound([s for s in shapes if s is not None])


def corrugation(x0, x1, pitch, flat_out, flat_in, depth, phase=0.0):
    """Body vnějšího povrchu trapézového prolisu v rovině (u, w): u podél stěny x0..x1, w = 0 vnější hrana
    (vlna ven), w = depth vnitřní (vlna dovnitř). Profil: vnější plocha flat_out, šikmina, vnitřní plocha flat_in."""
    s = (pitch - flat_out - flat_in) / 2
    seq = [(flat_out, 0.0, 0.0), (s, 0.0, depth), (flat_in, depth, depth), (s, depth, 0.0)]
    pts = []
    u = x0 - phase
    k = 0
    while u < x1:
        L, w0, w1 = seq[k % 4]
        ua, ub = u, u + L
        if ub > x0:
            a = max(ua, x0)
            b = min(ub, x1)
            fa = (a - ua) / L if L else 0
            fb = (b - ua) / L if L else 1
            pa = (a, w0 + (w1 - w0) * fa)
            pb = (b, w0 + (w1 - w0) * fb)
            if not pts or abs(pts[-1][0] - pa[0]) > 1e-6 or abs(pts[-1][1] - pa[1]) > 1e-6:
                pts.append(pa)
            pts.append(pb)
        u = ub
        k += 1
    return pts


def corr_sheet_pts(x0, x1, pitch, flat_out, flat_in, depth, t, phase=0.0):
    """Uzavřený polygon plechu (tloušťka t na vnitřní stranu) v rovině (u, w)."""
    outer = corrugation(x0, x1, pitch, flat_out, flat_in, depth, phase)
    inner = [(u, w + t) for u, w in reversed(outer)]
    return outer + inner


def corr_fill_pts(x0, x1, pitch, flat_out, flat_in, depth, phase=0.0):
    """Polygon výplně vnějších vln (mezi rovinou w = 0 a vnějším povrchem plechu)."""
    outer = corrugation(x0, x1, pitch, flat_out, flat_in, depth, phase)
    return [(x0, 0.0)] + outer + [(x1, 0.0)]


# ---------------------------------------------------------------- trasy potrubí / kabelů

def _unit(a):
    n = math.sqrt(sum(c * c for c in a))
    return tuple(c / n for c in a)


def _sub3(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _add3(a, b):
    return tuple(x + y for x, y in zip(a, b))


def _mul3(a, k):
    return tuple(x * k for x in a)


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def elbow_solid(p_in, corner, p_out, od, t, r_bend):
    """Koleno (oblouk) v rohu trasy; vrací (solid, start, end) – start/end jsou body napojení rovných trubek."""
    a = _unit(_sub3(corner, p_in))
    b = _unit(_sub3(p_out, corner))
    cosang = max(-1.0, min(1.0, _dot(a, b)))
    ang = math.acos(cosang)
    if ang < 1e-3 or ang > math.pi - 1e-2:
        return None, corner, corner
    # poloměr omezit tak, aby oblouk nezabral víc než polovinu sousedních úseků
    lin = math.dist(p_in, corner)
    lout = math.dist(corner, p_out)
    tmax = (0.49 if min(lin, lout) > 20 else 0.4999) * min(lin, lout)
    if r_bend * math.tan(ang / 2) > tmax:
        r_bend = tmax / math.tan(ang / 2)
    if r_bend < 1.0:
        return None, corner, corner
    T = r_bend * math.tan(ang / 2)
    s = _sub3(corner, _mul3(a, T))
    e = _add3(corner, _mul3(b, T))
    bis = _unit(_sub3(b, a))  # směr do středu oblouku od rohu (osa úhlu)
    # střed oblouku
    dist_c = r_bend / math.cos(ang / 2)
    c = _add3(corner, _mul3(bis, dist_c))
    m = _add3(c, _mul3(_unit(_sub3(corner, c)), r_bend))
    try:
        path = cq.Wire.assembleEdges([cq.Edge.makeThreePointArc(V(*s), V(*m), V(*e))])
    except Exception:
        return None, corner, corner
    pl = cq.Plane(origin=V(*s), xDir=V(*_perp(a)), normal=V(*a))
    ow = cq.Wire.makeCircle(od / 2, pl.origin, pl.zDir)
    inner = []
    if 0 < t < od / 2:
        inner = [cq.Wire.makeCircle(od / 2 - t, pl.origin, pl.zDir)]
    sol = cq.Solid.sweep(ow, inner, path, makeSolid=True, isFrenet=False)
    return sol, s, e


def _perp(z):
    ref = (0, 0, 1) if abs(z[2]) < 0.9 else (1, 0, 0)
    c = (ref[1] * z[2] - ref[2] * z[1], ref[2] * z[0] - ref[0] * z[2], ref[0] * z[1] - ref[1] * z[0])
    return _unit(c)


def route(h, prefix, pts, od, t, sub, col, mat=None, std=None, r_bend=None, typ="purchased", elbows=True,
          insul=0.0, insul_col="insul_pipe", insul_sub=None, seg_names=None, insul_zmax=None, insul_cut=None, insul_elbows=False):
    """Trasa trubky přes body pts: rovné kusy + kolena. Vrací seznam (p0, p1) rovných kusů.
    insul > 0 přidá návlekovou izolaci (tloušťka insul) kolem rovných kusů."""
    r_bend = r_bend or max(od * 0.75, 8.0)
    if insul > 0:
        r_bend = max(r_bend, od / 2 + insul + 1.0)
    n = len(pts)
    starts = [tuple(pts[0])]
    ends = []
    elb = []
    for i in range(1, n - 1):
        if elbows:
            sol, s, e = elbow_solid(pts[i - 1], pts[i], pts[i + 1], od, t, r_bend)
        else:
            sol, s, e = None, tuple(pts[i]), tuple(pts[i])
        ends.append(s)
        starts.append(e)
        elb.append(sol)
    ends.append(tuple(pts[-1]))
    segs = []
    k = 0
    for i, (p0, p1) in enumerate(zip(starts, ends)):
        L = math.dist(p0, p1)
        if L > 0.01:
            k += 1
            nm = seg_names[i] if seg_names else f"{prefix}_TR{k:02d}"
            h.add(nm, tube2(p0, p1, od, t), sub, col, typ, std, mat)
            segs.append((p0, p1))
            if insul > 0 and (insul_zmax is None or max(p0[2], p1[2]) <= insul_zmax):
                iz = tube2(p0, p1, od + 2 * insul, insul)
                if insul_cut:
                    iz = cut_many(iz, insul_cut)
                if iz.Volume() < 1.0:
                    continue
                h.add(f"{nm}_IZ", iz, insul_sub or sub, insul_col, "other", None, "PE pěna / kaučuk",
                      pieces=True)   # izolace přerušená u odbočky
    for j, sol in enumerate(elb):
        if sol is not None:
            h.add(f"{prefix}_KOL{j + 1:02d}", sol, sub, col, typ, std, mat)
            if insul_elbows and insul > 0 and (insul_zmax is None or pts[j + 1][2] <= insul_zmax):
                iz, _, _ = elbow_solid(pts[j], pts[j + 1], pts[j + 2], od + 2 * insul, insul, r_bend)
                if iz is None:
                    continue
                if insul_cut:
                    iz = cut_many(iz, insul_cut)
                if iz.Volume() > 100.0:
                    h.add(f"{prefix}_KOL{j + 1:02d}_IZ", iz, insul_sub or sub, insul_col, "other", None,
                          "PE pěna / kaučuk", pieces=True)
    return segs


def slope_path(start, moves, slope=0.02):
    """Body trasy se spádem: moves = [('x', dx), ('y', dy), ('z', dz)]; vodorovné úseky klesají o |d|*slope."""
    p = list(start)
    out = [tuple(p)]
    for ax, d in moves:
        if ax == "x":
            p[0] += d
            p[2] -= abs(d) * slope
        elif ax == "y":
            p[1] += d
            p[2] -= abs(d) * slope
        elif ax == "z":
            p[2] += d
        elif ax == "to":  # absolutní bod
            p = list(d)
        out.append(tuple(p))
    return out


def tee_solid(main_p0, main_p1, at, od_main, branch_dir, od_branch, wall=3.5, length_branch=None):
    """Odbočka: objímka kolem hlavní trubky + hrdlo odbočky (nekoliduje s trubkami, vnitřní průměry = vnější trubek)."""
    a = _unit(_sub3(main_p1, main_p0))
    lb = (od_branch + 2 * wall) * 1.3
    c0 = _sub3(at, _mul3(a, lb / 2))
    c1 = _add3(at, _mul3(a, lb / 2))
    ring = tube2(c0, c1, od_main + 2 * wall, wall)
    bd = _unit(branch_dir)
    L = length_branch or (od_main / 2 + od_branch * 0.8 + 20)
    sp0 = _add3(at, _mul3(bd, od_main / 2 + 0.01))
    sp1 = _add3(at, _mul3(bd, L))
    spig = tube2(sp0, sp1, od_branch + 2 * wall, wall)
    s = ring.fuse(spig)
    return s.clean()
