"""Assembly checks that the collision check cannot see: what holds every part, does it move with what holds it,
and can every screw / nut actually be taken out.

attach(step):  contact graph (touching faces + thread engagements from the collision check) against the motion
               groups of <model>.motion.json.
    floating  - parts touching nothing (not held at all), except motion "free" parts and flexible parts
    misgroup  - parts whose every contact is in ONE other motion group: they ride on it but would not move with it
    cross     - contacts between two motion groups that are no moving interface (rail / carriage, screw / nut,
                bearing seats, rotor / housing, chain links); a part of one group bolted to another
access(step):  every fastener (screw, nut, stud) must come out along its own axis far enough to leave its
               thread and the parts it passes through, without cutting into any other part. A head under a lip,
               a screw pointing into a rail, a counterbore in a wall: reported with the part it hits.
Both run after every export (hook `after`) and from the CLI: `cad4ai attach M.step`, `cad4ai access M.step`.
"""
import json
import math
import os
import re

from . import alike, collide, core, fsutil

FLEX = re.compile(r"cable|kabel|hose|hadic|strap|wire|CABLE_", re.I)
SLIDE_NUT = re.compile(r"slot.?nut|_SN_|T-?nut|TNUT|DIN 508|nutenstein", re.I)
# moving interfaces between two motion groups: (pattern a, pattern b) on name + standard
MOVING = [(r"RAIL|HGR|MGN.?R", r"BLK|BLOCK|CARRIAGE|HG[HWL]\d|VOZ"), (r"SCREW|BALLSCREW|SPINDLE|THREADED", r"NUT|SFU|SFS|BK|BF|KM\d"),
          (r"ROTOR|COLLET|TOOL|ER\d+", r"SPINDLE|ROTOR|NUT|COLLET"), (r"CPL|COUPLING|JAW|SHAFT", r"MOTOR|CPL|COUPLING|JAW"),
          (r"SLEEVE|KM\d|SPACER", r"\b7\d{3}|6\d{3}|BEARING|LOZISK")]


def _key(n, info):
    i = info.get(n) or {}
    return f"{n} {i.get('standard', '')}"


def contacts(step, limit=0.0):
    """[(owner a, owner b, dist, overlap_mm3)] of every touching / overlapping pair (cached collision pairs)."""
    collide.check(step, limit)
    out = {}
    for ia, ib, r in collide.known_pairs(step, max(limit, 0.1)):
        if not r or r.get("dist", 1) > max(limit, 0.1) or ia.owner == ib.owner:
            continue
        a, b = sorted((ia.owner, ib.owner))
        o = out.get((a, b))
        if not o or r.get("overlap_mm3", 0) > o[1]:
            out[(a, b)] = (r.get("dist", 0.0), r.get("overlap_mm3", 0.0))
    return [(a, b, d, v) for (a, b), (d, v) in out.items()]


def _groups(step):
    f = core.side_base(step) + ".motion.json"
    try:
        with open(f, encoding="utf-8") as fh:
            mj = json.load(fh)
    except (OSError, ValueError):
        return {}, set(), set()
    group, free, chain = {}, set(), set()
    for j in mj.get("joints", []):
        for p in j.get("parts", []):
            group[p.split("#")[0]] = j["name"]
        if j.get("type") == "free":
            free |= {p.split("#")[0] for p in j.get("parts", [])}
    for c in mj.get("chains", []):
        for link in c.get("links", []):
            chain |= set(link)
        chain |= set(c.get("cables", []))
    chain |= {n for s in mj.get("springs", []) + mj.get("belts", []) for n in (s.get("part"), s.get("rod")) if n}
    return group, free, chain


def _guides(step):
    """{joint name: unit slide axis} of the prismatic joints."""
    try:
        with open(core.side_base(step) + ".motion.json", encoding="utf-8") as fh:
            js = json.load(fh).get("joints", [])
    except (OSError, ValueError):
        return {}
    out = {}
    for j in js:
        n = math.sqrt(sum(float(x) ** 2 for x in j.get("axis") or [])) if j.get("type") == "prismatic" else 0
        if n:
            out[j["name"]] = [float(x) / n for x in j["axis"]]
    return out


def _guided(mov, fix, d, imov, ifix):
    """A piston / plunger / ring in its bore: both parts have cylinders on one line along the slide axis, one a shaft and
    one a bore, with the same radius (0.1 mm). Fasteners never count as a guide."""
    if "fastener" in ((imov or {}).get("type"), (ifix or {}).get("type")):
        return False
    from .digest import _cyl_features

    def feats(sols):
        return [f for s in sols for f in _cyl_features(s.shape) if abs(abs(sum(f["dir"][k] * d[k] for k in range(3))) - 1) < 1e-4]
    fb = feats(fix)
    for p in feats(mov):
        for q in fb:
            v = [q["foot"][k] - p["foot"][k] for k in range(3)]
            t = sum(v[k] * d[k] for k in range(3))
            if (p["concave"] != q["concave"] and abs(p["r"] - q["r"]) < 0.1 and
                    math.sqrt(max(0.0, sum(c * c for c in v) - t * t)) < 0.1):
                return True
    return False


def attach(step):
    def go():
        info = core.parts_info(step)
        owners = sorted({i.owner for i in core.load(step)})
        unknown = collide.check(step, 0.0).get("unverified_parts") or []    # a pair of these has no result: maybe that is what holds it
        cons = contacts(step)
        edges = {o: set() for o in owners}
        for a, b, _, _ in cons:
            edges[a].add(b)
            edges[b].add(a)
        group, free, chain = _groups(step)
        g = {o: group.get(o, "FIXED") for o in owners}
        flex = {o for o in owners if FLEX.search(o) or (info.get(o) or {}).get("type") in ("cable", "hose")} | chain

        guides, pivots = _guides(step), _pivots(step)
        sol = {}
        for i in core.load(step):
            sol.setdefault(i.owner, []).append(i)
        lines = _pivot_lines(sol, info, pivots)               # the pins links turn on, and the gears that mesh: they are the joints
        try:
            from .geartrain import meshes
            mesh = {frozenset(p) for p in meshes(step)[0]} if any(str((v or {}).get("standard") or "").upper().startswith("GEAR") for v in info.values()) else set()
        except Exception:  # noqa: BLE001 - then a mesh is reported as before
            mesh = set()

        def on_line(o):
            return len(sol[o]) == 1 and any(_on_pivot(sol[o][0], ln) for ln in lines)

        def moving_if(a, b):
            if frozenset((a, b)) in mesh or (lines and (on_line(a) or on_line(b))):
                return True
            for x, y in ((a, b), (b, a)):
                if g[x] in guides and g[x] != g[y] and _guided(sol[x], sol[y], guides[g[x]], info.get(x), info.get(y)):
                    return True
            ka, kb = _key(a, info), _key(b, info)
            if (info.get(a) or {}).get("type") in ("bearing", "seal") or (info.get(b) or {}).get("type") in ("bearing", "seal"):
                return True
            return any((re.search(x, ka, re.I) and re.search(y, kb, re.I)) or (re.search(x, kb, re.I) and re.search(y, ka, re.I))
                       for x, y in MOVING)

        def joint_held(a, b):
            """A joint that really moves (its range was measured free of collisions) is held by the fixed parts it
            touches: hinge leaves, frame stops, rails. Generic, no names; a fastener across the groups still counts.
            Only this direction: a FIXED part riding on a moving one stays a fault (misgroup)."""
            if "fastener" in ((info.get(a) or {}).get("type"), (info.get(b) or {}).get("type")):
                x, y = (a, b) if g[a] in moving else (b, a)     # but the pin a joint turns on lies on its axis: that is the interface
                pin = x if (info.get(x) or {}).get("type") == "fastener" else y
                return {g[a], g[b]} & set(pivots) != set() and any(_on_pivot(sol[pin][0], pivots[n]) for n in (g[a], g[b]) if n in pivots)
            return any(g[x] in moving and g[y] == "FIXED" for x, y in ((a, b), (b, a)))

        moving = _ranged(step)
        floating = [o for o in owners if not edges[o] and o not in free and o not in flex]
        if _layout(step) == "catalog":   # parts laid out side by side on purpose (a library / catalogue sheet)
            floating = []
        unclear = [o for o in floating if o in unknown]
        floating = [o for o in floating if o not in unknown]
        misgroup, cross = [], {}
        for o in owners:
            if o in free or o in flex or not edges[o]:
                continue
            nb = [n for n in edges[o] if n not in flex and n not in free]
            gs = {g[n] for n in nb}
            if (nb and g[o] not in gs and len(gs) == 1 and not all(moving_if(o, n) for n in nb)
                    and not (g[o] in moving and gs == {"FIXED"})):
                misgroup.append({"part": o, "moves_with": g[o], "held_by": sorted(gs)[0], "contacts": sorted(nb)[:4]})
            for n in nb:
                if o < n and g[o] != g[n] and not moving_if(o, n) and not joint_held(o, n):
                    k = f"{g[o]} x {g[n]}"
                    cross.setdefault(k, []).append(f"{o} | {n}")
        return {"ok": True, "parts": len(owners), "motion": bool(group), "floating": floating, "misgroup": misgroup,
                "cross": {k: {"n": len(v), "pairs": v[:6]} for k, v in cross.items()}, "gaps": _gaps(step, floating),
                **({"unclear": unclear, "again": True} if unknown else {})}
    return core.cached(step, "attach", "v6", go)


def _pivots(step):
    """{joint name: (point, unit axis)} of the joints that turn."""
    try:
        with open(core.side_base(step) + ".motion.json", encoding="utf-8") as fh:
            js = json.load(fh).get("joints", [])
    except (OSError, ValueError):
        return {}
    out = {}
    for j in js:
        if j.get("type") == "revolute" and j.get("axis") and j.get("origin"):
            n = math.sqrt(sum(x * x for x in j["axis"])) or 1.0
            out[j["name"]] = (j["origin"], [x / n for x in j["axis"]], *(["linkage"] if {"table", "crank"} & set(j.get("drive") or {}) else []))
    return out


def _pivot_lines(sol, info, pivots):
    """[(point, unit axis)] of the pins (clevis pins, dowels, shoulder screws) that stand along the axis of a joint that turns: a linkage turns on them."""
    out = []
    if any(len(p) > 2 for p in pivots.values()):              # only a linkage has pivots that are no joint's own axis
        for o, s in sol.items():
            if len(s) != 1 or not PIVOT_PIN.search(str({**(s[0].info or {}), **(info.get(o) or {})}.get("standard") or "")):
                continue
            ax = _axis(s[0].shape)
            if ax and any(abs(abs(sum(a * b for a, b in zip(ax[1], z))) - 1) < 1e-3 for _, z, *_ in pivots.values()):
                out.append((list(ax[0]), list(ax[1])))
    return out


def _on_pivot(inst, pivot):
    """Does the part lie on the axis (a hinge pin, a shoulder screw)?"""
    ax = _axis(inst.shape)
    if not ax:
        return False
    (p, d), (o, z) = ax, pivot[:2]
    if abs(abs(sum(a * b for a, b in zip(d, z))) - 1) > 1e-3:
        return False
    w = [a - b for a, b in zip(p, o)]
    t = sum(a * b for a, b in zip(w, z))
    return math.dist(w, [t * c for c in z]) < 0.3


def _ranged(step):
    """Names of the joints (revolute / prismatic) of motion.json whose measured range is not zero."""
    try:
        with open(core.side_base(step) + ".motion.json", encoding="utf-8") as fh:
            js = json.load(fh).get("joints", [])
    except (OSError, ValueError):
        return set()
    return {j["name"] for j in js if j.get("type") in ("revolute", "prismatic")
            and float(j.get("max", 0) or 0) - float(j.get("min", 0) or 0) > 1e-6}


def _layout(step):
    """parts.json top-level "layout": "catalog" marks a model whose parts are shown side by side, not assembled."""
    try:
        with open(core.side_base(step) + ".parts.json", encoding="utf-8") as fh:
            return (json.load(fh) or {}).get("layout")
    except (OSError, ValueError, AttributeError):
        return None


def _gaps(step, floating, limit=0.5):
    """Floating parts with a neighbour closer than `limit`: a seat meant to touch (a ring 0.05 off its groove,
    a bearing 0.1 off its shoulder) is a fault to fix, not numeric noise."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    if not floating:
        return []
    model = core.load(step)
    box = {}
    for i in model:
        box.setdefault(i.owner, []).append((i, core.bbox(i.shape, False)))
    out = []
    for o in floating[:40]:
        best = None
        for i, b in box.get(o, []):
            for n, lst in box.items():
                if n == o:
                    continue
                for j, c in lst:
                    if (b[3] + limit < c[0] or c[3] + limit < b[0] or b[4] + limit < c[1] or c[4] + limit < b[1] or
                            b[5] + limit < c[2] or c[5] + limit < b[2]):
                        continue
                    d = BRepExtrema_DistShapeShape(i.shape, j.shape)
                    if d.IsDone() and d.Value() <= limit and (best is None or d.Value() < best[1]):
                        best = (n, d.Value())
        if best:
            out.append({"part": o, "nearest": best[0], "gap": core.r(best[1], 3)})
    return out


# ---------------------------------------------------------------- fastener access

FAST_NAME = re.compile(r"(?:^|[^A-Za-z])M\d+(?:\.\d+)?(?:x[\d.]+)?|ISO \d|DIN \d|screw|bolt|nut|šroub|matic", re.I)


def _axis(shape):
    """Axis of the largest cylindrical face: (origin, direction)."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    import cadquery as cq
    best = None
    for f in cq.Shape.cast(shape).Faces():
        a = BRepAdaptor_Surface(f.wrapped)
        if a.GetType() == GeomAbs_Cylinder:
            ar = f.Area()
            if best is None or ar > best[0]:
                ax = a.Cylinder().Axis()
                best = (ar, (ax.Location().X(), ax.Location().Y(), ax.Location().Z()), (ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z()))
    return (best[1], best[2]) if best else None


WASHERS = re.compile(r"washer|podlo[zž]k|(?:ISO|DIN)[ _]?(?:7089|7090|7091|7092|7093|125|127|433|440|9021|6796|6902)(?!\d)", re.I)
COTTER = re.compile(r"ISO ?1234|DIN ?94(?!\d)|cotter|split.?pin|z[áa]vla[čc]k", re.I)
PIVOT_PIN = re.compile(r"ISO ?234[01]|DIN ?144[34]|ISO ?2338|DIN ?7\b|ISO ?873[45]|ISO ?7379|ISO ?8733|ISO ?874\d", re.I)
LOCKWASHER = re.compile(r"DIN ?5406|(?:^|_)MB\d|tab.?washer|DIN ?93(?!\d)|DIN ?463|DIN ?432", re.I)
LOCKNUT = re.compile(r"DIN ?981|(?:^|_)KM\d", re.I)
STUD = re.compile(r"DIN 9(?:38|39|40|76)|DIN 835|stud|THREADED.?ROD|závitov", re.I)
_A = {}


def _acc_init(step):
    import cadquery as cq
    model = core.load(step)
    by = {}
    for i in model:
        by.setdefault(i.owner, []).append(i)
    _A.update(step=None, by=by, box={o: core.bbox(v[0].shape, False) if len(v) == 1 else
                          [min(core.bbox(x.shape, False)[k] for x in v) for k in range(3)] +
                          [max(core.bbox(x.shape, False)[k + 3] for x in v) for k in range(3)] for o, v in by.items()},
              shape={o: cq.Shape.cast(v[0].shape) for o, v in by.items()})


def _ovl(a, b, g=0.0):
    return not (a[3] < b[0] - g or b[3] < a[0] - g or a[4] < b[1] - g or b[4] < a[1] - g or a[5] < b[2] - g or b[5] < a[2] - g)


def _acc_one(o):
    """None when the fastener comes out one way or the other along its axis, else [(part hit, mm), ...]."""
    import cadquery as cq
    by, box, shape = _A["by"], _A["box"], _A["shape"]
    sh = shape[o]
    ax = _axis(by[o][0].shape)
    if not ax:
        return None
    _, d = ax
    b = box[o]
    length = abs(d[0]) * (b[3] - b[0]) + abs(d[1]) * (b[4] - b[1]) + abs(d[2]) * (b[5] - b[2])
    travel = length + 1.0
    # head first: the centre of mass of a screw sits towards its head
    com = sh.Center()
    mid = [(b[i] + b[i + 3]) / 2 for i in range(3)]
    lean = sum((com.toTuple()[i] - mid[i]) * d[i] for i in range(3))
    hits = []
    for sgn in ((1, -1) if lean >= 0 else (-1, 1)):
        dv = tuple(sgn * c for c in d)
        sw = [min(b[i], b[i] + dv[i] * travel) for i in range(3)] + [max(b[i + 3], b[i + 3] + dv[i] * travel) for i in range(3)]
        cand = [n for n in by if n != o and not FLEX.search(n) and _ovl(sw, box[n])]
        base = {}
        n_steps = max(3, min(30, math.ceil(travel / 2.0)))
        hit = None
        for k in range(1, n_steps + 1):
            t = travel * k / n_steps
            mb = [b[i] + dv[i % 3] * t for i in range(6)]
            mv = None
            for n in cand:
                if not _ovl(mb, box[n]):
                    continue
                if n not in base:
                    base[n] = sum(_vol(sh, x) for x in by[n]) if _ovl(b, box[n]) else 0.0
                mv = mv or sh.moved(cq.Location(cq.Vector(*(c * t for c in dv))))
                if sum(_vol(mv, x) for x in by[n]) > base[n] + max(0.05, 1e-3 * sh.Volume()):
                    hit = (n, round(t, 1))
                    break
            if hit:
                break
        if not hit:
            return None
        hits.append(hit)
    return hits


PLAIN_PIN = re.compile(r"ISO ?(?:8734|8735|2338|2339)|DIN ?(?:6325|7|1)(?!\d)|dowel|kol[ií]k", re.I)


def _across_parting(o, hits):
    """A dowel pin whose two ways out are blocked by two different parts, each of which alone lets it out the other way:
    it is free as soon as the two parts come apart."""
    import cadquery as cq
    if len(hits) != 2 or hits[0][0] == hits[1][0]:
        return False
    by, box = _A["by"], _A["box"]
    sh, (_, d), b = _A["shape"][o], _axis(by[o][0].shape), box[o]
    travel = abs(d[0]) * (b[3] - b[0]) + abs(d[1]) * (b[4] - b[1]) + abs(d[2]) * (b[5] - b[2]) + 1.0
    for n, _mm in hits:
        base = sum(_vol(sh, x) for x in by[n])

        def free(sgn):
            for k in range(1, 9):
                t = sgn * travel * k / 8
                mv = sh.moved(cq.Location(cq.Vector(*(c * t for c in d))))
                if sum(_vol(mv, x) for x in by[n]) > base + max(0.05, 1e-3 * sh.Volume()):
                    return False
            return True
        if not (free(1) or free(-1)):
            return False
    return True


def _vol(a, inst):
    import cadquery as cq
    try:
        return a.intersect(cq.Shape.cast(inst.shape)).Volume()
    except Exception as e:  # noqa: BLE001
        core.fail("overlap boolean", e)
        return 0.0


def _acc_job(names):
    """(results, failures of this worker): a failure in a worker process has to travel back with its results."""
    return [(o, _acc_one(o)) for o in names], list(core.FAILS)


def access(step):
    """Every fastener must leave its thread and its holes along its axis (one way or the other). Studs (two
    threads) and slot / T-nuts (they slide in their slot) are left out."""
    def go():
        mark = len(core.FAILS)
        info = alike.info(step)
        model = core.load(step)
        by = {}
        for i in model:
            by.setdefault(i.owner, []).append(i)

        def label(o):
            return o + " " + str((info.get(o) or {}).get("standard", ""))
        from .retain import CIRCLIP, SETSCREW
        # circlips and lock washers come off another way (pliers, bent tab): `cad4ai retain` checks them
        fasteners = [o for o in by if len(by[o]) == 1 and not SLIDE_NUT.search(label(o)) and not STUD.search(label(o))
                     and not CIRCLIP.search(label(o)) and not LOCKWASHER.search(label(o))
                     and ((info.get(o) or {}).get("type") == "fastener" or by[o][0].type == "fastener")
                     and FAST_NAME.search(label(o))]
        # Incremental: a fastener whose own placed shape and every part near it are unchanged since an earlier
        # version keeps its result; after a small edit of a big machine only the fasteners around it are pulled again.
        keys = _acc_keys(step, by, fasteners)
        pf = os.path.join(core.CACHE, "access_parts", core.model_key(core.variant_base(step)) + ".json")
        try:
            with open(pf, encoding="utf-8") as fh:
                old = json.load(fh)
            old = old["r"] if old.get("v") == ACC_PARTS_V else {}
        except (OSError, ValueError, KeyError):
            old = {}
        res = [(o, [tuple(h) for h in old[keys[o]]] if old[keys[o]] else None) for o in fasteners if keys[o] in old]
        todo = [o for o in fasteners if keys[o] not in old]
        fails_before = len(core.FAILS)
        if len(todo) > 16 and core.spawn_safe():
            from concurrent.futures import ProcessPoolExecutor
            n = max(1, min(len(todo) // 8, (os.cpu_count() or 2) - 1))
            chunks = [todo[i::n] for i in range(n)]
            with ProcessPoolExecutor(max_workers=n, initializer=_acc_init, initargs=(step,)) as ex:
                for r, fl in ex.map(_acc_job, chunks):
                    res += r
                    core.FAILS.extend(fl)
        elif todo:
            _acc_init(step)
            r, _ = _acc_job(todo)
            res += r
        if len(core.FAILS) == fails_before:   # a run with failed booleans is not stored: it may have missed a hit
            new = {keys[o]: [list(h) for h in hits] if hits else None for o, hits in res}
            fsutil.atomic_write(pf, json.dumps({"v": ACC_PARTS_V, "r": new}))
        touch = {}
        for x, y, _, _ in contacts(step):
            touch.setdefault(x, set()).add(y)
            touch.setdefault(y, set()).add(x)
        stuck, pulled = [], {o for o in by if ((info.get(o) or {}).get("type") or by[o][0].type) == "fastener" and not WASHERS.search(label(o))}
        _A["step"] = None    # the warm process keeps _A between models and versions
        for o, hits in sorted(res):
            if not hits:
                continue
            # blocked both ways only by parts it holds or passes through: it can never come out (design fault);
            # blocked by some other part: that part has to come off first (assembly / service order)
            design = all(h[0] in touch.get(o, set()) for h in hits)
            kind = "design" if design else "order"
            if design and PLAIN_PIN.search(label(o)):
                if _A.get("step") != step:
                    _acc_init(step)
                    _A["step"] = step
                if _across_parting(o, hits):
                    continue
            if SETSCREW.search(label(o)):
                kind = "special"   # a set screw on a shaft flat: the axial pull test cannot judge it (retain does)
            elif WASHERS.search(label(o)) and any(h[0] in pulled for h in hits):
                kind = "special"   # it comes off after its nut or its screw, as every washer does
            elif any(COTTER.search(label(h[0])) for h in hits):
                kind = "special"   # its split pin is bent straight and pulled out first
            elif any(LOCKWASHER.search(label(h[0])) for h in hits) or LOCKNUT.search(label(o)):
                kind = "special"   # lock nut behind a tab washer / in a keyway: bend the tab, then unscrew
            stuck.append({"part": o, "kind": kind, "hits": [{"part": h[0], "after_mm": h[1]} for h in hits]})
        return core.finish({"ok": True, "fasteners": len(fasteners), "design": sum(s["kind"] == "design" for s in stuck),
                            "order": sum(s["kind"] == "order" for s in stuck),
                            "special": sum(s["kind"] == "special" for s in stuck), "stuck": stuck,
                            "recomputed": len(todo)}, mark)
    return core.cached(step, "access", "v8", go)


ACC_PARTS_V = 1


def _acc_keys(step, by, fasteners):
    """Per fastener: a hash of its placed shape and of every part whose box meets the region it can be pulled
    through (its box grown by its own length plus 1 mm in every direction: both pull directions, any axis)."""
    import hashlib
    fp = {o: "+".join(collide.fingerprint(i) for i in v) for o, v in by.items()}
    box = {o: [min(core.bbox(x.shape, False)[k] for x in v) for k in range(3)] +
              [max(core.bbox(x.shape, False)[k + 3] for x in v) for k in range(3)] for o, v in by.items()}
    out = {}
    for o in fasteners:
        b = box[o]
        g = max(b[3] - b[0], b[4] - b[1], b[5] - b[2]) + 1.0
        near = sorted(f"{n}:{fp[n]}" for n in by if n != o and _ovl(b, box[n], g))   # names: the result names them
        out[o] = hashlib.sha1((o + ":" + fp[o] + "|" + "|".join(near)).encode()).hexdigest()[:24]
    return out


def text(step, att=None, acc=None):
    """A few lines for the hook report."""
    L = []
    if att:
        nf, n = len(att["floating"]), att.get("parts") or 1
        if nf >= 10 and nf > 0.8 * n:
            # nearly nothing touches anything: a catalogue / showcase sheet laid out on purpose, not a fault list
            L.append(f"attach: catalogue layout ({nf} of {n} parts stand apart) - floating not reported; put "
                     "\"layout\": \"catalog\" into parts.json to say so, or assemble the parts if it is a product")
        elif nf >= 10 and nf > 0.5 * n:
            # most parts touch nothing: a catalogue / layout sheet, or a model that was never assembled
            L.append(f"attach: {nf} of {n} parts touch nothing - if this is a catalogue / layout, put \"layout\": "
                     "\"catalog\" into its parts.json (no more floating reports); otherwise the parts are not assembled yet")
        elif nf:
            L.append(f"attach: {nf} part(s) touch nothing (not held): " + ", ".join(att["floating"][:8]))
        for g in (att.get("gaps") or [])[:6]:
            L.append(f"attach: {g['part']} is {g['gap']} mm off {g['nearest']}: a seat meant to touch - fix it, "
                     "it is not numeric noise")
        for m in att["misgroup"][:6]:
            L.append(f"attach: {m['part']} moves with {m['moves_with']} but is held only by {m['held_by']} ({', '.join(m['contacts'][:2])})")
        for k, v in list(att["cross"].items())[:4]:
            L.append(f"attach: {v['n']} contact(s) between moving groups {k} that are no moving interface: {'; '.join(v['pairs'][:3])}")
        if att.get("unclear"):
            L.append("attach: not known whether held (a pair of it could not be measured, see collisions): " + ", ".join(att["unclear"][:8]))
        if not (att["floating"] or att["misgroup"] or att["cross"] or att.get("unclear")):
            L.append(f"attach: OK ({att['parts']} parts held{', motion groups consistent' if att['motion'] else ''})")
    if acc:
        des = [s for s in acc["stuck"] if s["kind"] == "design"]
        if des:
            L.append(f"access: {len(des)} fastener(s) can NEVER come out (blocked by the parts they hold): fix the design")
            for s in des[:8]:
                L.append("  " + s["part"] + ": hits " + " / ".join(f"{h['part']} after {h['after_mm']} mm" for h in s["hits"]))
        n_ord = sum(s["kind"] == "order" for s in acc["stuck"])
        if n_ord:
            ex = [s for s in acc["stuck"] if s["kind"] == "order"][:3]
            L.append(f"access: {n_ord} fastener(s) need another part off first (assembly order), e.g. "
                     + "; ".join(f"{s['part']} behind {s['hits'][0]['part']}" for s in ex))
        if acc.get("complete") is False:
            L.append(f"access: INCOMPLETE, {acc['unverified_n']} computation(s) failed ({'; '.join(acc['unverified'][:3])}): "
                     "a blocked fastener may be missing above")
        elif not acc["fasteners"]:   # "OK (all 0 fasteners)" read as a pass
            L.append("access: nothing checked (no screw or nut known by its type, name or shape; a screw made by hand needs its \"standard\" in parts.json)")
        elif not acc["stuck"]:
            L.append(f"access: OK (all {acc['fasteners']} fasteners come out along their axis)")
    return L
