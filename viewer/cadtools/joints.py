"""Joint checks: what valid geometry hides about screws, pins and bolts.

    cad4ai joints M.cad4ai   -> {"ok", "issues": [{"check", "part", "why", "level"}], "checked": {...}}

  reach  A headed screw whose tip engages nothing: no tapped hole, no nut within the last 1.2 d. A tip that ends inside a
         clearance hole of a plate is a fail (the screw is too short, rule 3); a tip in free air with no nut is a warning
         (nut not modelled, or a screw that is longer than needed).
  shear  A pin or bolt that carries a hinging part (a revolute joint of <model>.motion.json) through ONE shear plane:
         the moving part sits on one side of the pin's holders only. A hinge needs two planes (clevis: a fixed part on
         both sides of the moving one, or a fork around a fixed one) - rule 17, found on the leg press by the user.
  crush  A bolt across a hollow section (tube, box) with air between the two walls and nothing there (no sleeve ring, no
         nut, no insert): tightening crushes the walls - rule 17.
text(res) condenses the result for the hook and `verify`."""
import math
import re

from . import core

NOT_SCREW = re.compile(r"nut|matice|washer|podlo|circlip|e.?clip|ring|kroužek|krouzek|pin(?![a-z])|kol[ií]k|key|pero|set.?screw|"
                       r"grub|ISO ?(4026|4027|4028|4029|4032|4033|4034)|DIN ?(913|914|915|916|934|125|127|471|472)|sensor|snut", re.I)
SLEEVE_PROBE = 1.18      # a sleeve ring is tested at this multiple of the bolt radius
HOLLOW_FILL = 0.6        # a part fuller than this (volume / box volume) is no hollow section
MIN_GAP = 4.0            # air between two walls shorter than this is no hollow section for the bolt (mm)


def _i(name, part, why, level="warn"):
    return {"check": name, "part": part, "why": why, "level": level}


def _cq():
    import cadquery as cq
    return cq


def _axis_dir(inst):
    """(origin, unit direction) of a fastener or pin: the axis of its largest cylindrical face."""
    from .attach import _axis
    ax = _axis(inst.shape)
    if not ax:
        return None
    o, d = ax
    n = math.sqrt(sum(c * c for c in d)) or 1.0
    return tuple(o), tuple(c / n for c in d)


def _extent(shape, o, d):
    """(lo, hi, r_lo, r_hi): span of the shape along the axis and its radial reach near each end (head end is bigger)."""
    pts = [v.toTuple() for v in _cq().Shape.cast(shape).Vertices()]
    if not pts:
        return None
    ts = [sum((p[k] - o[k]) * d[k] for k in range(3)) for p in pts]
    lo, hi = min(ts), max(ts)
    span = max(hi - lo, 1e-6)

    def rad(p, t):
        q = [p[k] - o[k] - t * d[k] for k in range(3)]
        return math.sqrt(sum(c * c for c in q))
    rl = max([rad(p, t) for p, t in zip(pts, ts) if t <= lo + 0.2 * span] or [0])
    rh = max([rad(p, t) for p, t in zip(pts, ts) if t >= hi - 0.2 * span] or [0])
    return lo, hi, rl, rh


def _bb(inst):
    return core.bbox(inst.shape, False)


def _overlap(a, b, g=0.0):
    return not (a[3] < b[0] - g or b[3] < a[0] - g or a[4] < b[1] - g or b[4] < a[1] - g or a[5] < b[2] - g or b[5] < a[2] - g)


def _vol(a, inst):
    try:
        return a.intersect(_cq().Shape.cast(inst.shape)).Volume()
    except Exception as e:  # noqa: BLE001
        core.fail("overlap boolean", e)
        return 0.0


# a pin with a head goes through and is kept by a split pin or a ring: it clamps nothing and has no thread
CLEVIS = re.compile(r"ISO 234[01]|DIN 144[34]|clevis|čep s hlavou", re.I)
PIN_KEEPER = re.compile(r"ISO 1234|DIN 94\b|DIN 11024|DIN 471|DIN 6799|DIN 11023|split|cotter|závla|zavla|circlip|pojist|clip|e-?ring|nut|matice", re.I)


def _clevis(i):
    return bool(CLEVIS.search((i.info or {}).get("standard") or "") or CLEVIS.search(i.name or ""))


NUTISH = re.compile(r"nut|matice|snut", re.I)


def _perp(d):
    u = (1, 0, 0) if abs(d[0]) < 0.9 else (0, 1, 0)
    e1 = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
    ne = math.sqrt(sum(x * x for x in e1))
    e1 = [x / ne for x in e1]
    e2 = [d[1] * e1[2] - d[2] * e1[1], d[2] * e1[0] - d[0] * e1[2], d[0] * e1[1] - d[1] * e1[0]]
    return e1, e2


def _screws(insts):
    return [i for i in insts if i.type == "fastener" and not NOT_SCREW.search(i.name or "")
            and not NOT_SCREW.search((i.info or {}).get("standard", "") or "")]


def _inside(shape, p):
    try:
        return bool(shape.isInside(_cq().Vector(*p), 1e-4))
    except Exception as e:  # noqa: BLE001
        core.fail("point-in-solid test", e)
        return False


# ------------------------------------------------------------------------------------------------ reach
def reach(insts, deadline=None):
    import time
    cq = _cq()
    out, n = [], 0
    others = [i for i in insts if not i.flexible]
    boxes = {i.name: _bb(i) for i in others}
    for s in _screws(insts) + [i for i in insts if i.type == "fastener" and _clevis(i) and NOT_SCREW.search(i.name or "")]:
        if deadline and time.time() > deadline:
            break
        ad = _axis_dir(s)
        ex = _extent(s.shape, *ad) if ad else None
        if not ex:
            continue
        o, d = ad
        lo, hi, rl, rh = ex
        if max(rl, rh) < 1.15 * min(rl, rh):    # no head: a pin or a stud, not judged here
            continue
        sb = boxes[s.name]
        if not any(i.owner != s.owner and _overlap(sb, boxes[i.name], 0.5) for i in others):
            continue                            # touches nothing: a catalogue item, attach reports it
        sgn = 1.0 if rl > rh else -1.0           # direction head -> tip
        tipt = hi if sgn > 0 else lo
        dia = 2.0 * min(rl, rh)
        r = 0.475 * dia
        L = 1.2 * dia
        dd = tuple(sgn * c for c in d)
        base = tuple(o[k] + (tipt - sgn * L) * d[k] for k in range(3))
        probe = cq.Solid.makeCylinder(r, L, cq.Vector(*base), cq.Vector(*dd))
        pb = core.bbox(probe.wrapped, False)
        pv = probe.Volume()
        engaged, tip_in, tip_cands = 0.0, None, []
        tip = tuple(o[k] + tipt * d[k] for k in range(3))
        nut_hold = False
        long_probe = cq.Solid.makeCylinder(r, 2.5 * dia, cq.Vector(*tuple(o[k] + (tipt - sgn * 2.5 * dia) * d[k] for k in range(3))),
                                           cq.Vector(*dd))
        lb = core.bbox(long_probe.wrapped, False)
        e1, e2 = _perp(d)
        for i in others:
            if i.name == s.name or i.owner == s.owner or not _overlap(lb, boxes[i.name]):
                continue
            if _overlap(pb, boxes[i.name]):
                engaged += _vol(probe, i)
            if not nut_hold and NUTISH.search(i.name or "") and _vol(long_probe, i) > 0:
                nut_hold = True                  # a nut within the last 2.5 d holds the screw
            b = boxes[i.name]
            if all(b[k] - 0.2 <= tip[k] <= b[k + 3] + 0.2 for k in range(3)):
                tip_cands.append(i)
        n += 1
        if engaged > 0.06 * pv or nut_hold:
            continue
        if _clevis(s):
            if not any(i.owner != s.owner and i.type == "fastener" and _overlap(lb, boxes[i.name], .3)
                       and PIN_KEEPER.search(f"{i.name} {(i.info or {}).get('standard') or ''}") for i in others):
                out.append(_i("reach", s.name, "a pin with a head and nothing on its other end: the split pin, ring or clip that keeps it in is missing", "warn"))
            continue
        for i in tip_cands:
            q = tuple(tip[k] - sgn * 1.5 * d[k] for k in range(3))
            ring = sum(_inside(cq.Shape.cast(i.shape), tuple(q[m] + rr * dia / 2 * (math.cos(a) * e1[m] + math.sin(a) * e2[m])
                                                             for m in range(3)))
                       for rr in (1.12, 1.4) for a in (0, 1.5708, 3.1416, 4.7124))
            if ring >= 4:                        # the tip is in a clearance hole of this part's material
                tip_in = tip_in or i.name
        if tip_in:
            out.append(_i("reach", s.name, f"tip ends inside {tip_in} in a clearance hole: no thread or nut takes it "
                          f"(screw too short, or the tapped part is further away)", "fail"))
        else:
            out.append(_i("reach", s.name, "tip engages no thread and no nut (free end): nut missing in the model, or the screw is "
                          "not holding anything", "warn"))
    return out, n


# ------------------------------------------------------------------------------------------------ shear
def _hinges(step):
    """[(origin, unit axis, set of moving part names)] of the hinges (not the rotating knobs) in <model>.motion.json."""
    import json
    from . import motion
    out = []
    try:
        with open(motion.motion_file(step), encoding="utf-8") as fh:
            for j in json.load(fh).get("joints", []):
                if j.get("type") == "revolute" and "(rotate)" not in str(j.get("note")) and j.get("axis") and j.get("origin"):
                    a = [float(x) for x in j["axis"]]
                    n = math.sqrt(sum(x * x for x in a)) or 1.0
                    out.append((tuple(float(x) for x in j["origin"]), tuple(x / n for x in a), set(j.get("parts") or [])))
    except (OSError, ValueError):
        pass
    return out


def _on_axis(o, d, ho, ha, tol):
    """The pin line (o, d) is the hinge line (ho, ha): parallel and closer than tol."""
    if abs(sum(d[k] * ha[k] for k in range(3))) < 0.995:
        return False
    q = [o[k] - ho[k] for k in range(3)]
    t = sum(q[k] * ha[k] for k in range(3))
    return math.sqrt(max(0.0, sum(c * c for c in q) - t * t)) <= tol


def _holders(pin, insts, o, d, r):
    """Parts with a hole coaxial with the pin: [(inst, lo, hi)] along the pin axis."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    cq = _cq()
    pbb = _bb(pin)
    res = []
    for i in insts:
        if i.name == pin.name or i.owner == pin.owner or i.flexible or not _overlap(pbb, _bb(i)):
            continue
        sh = cq.Shape.cast(i.shape)
        lo = hi = None
        spans = []
        for f in sh.Faces():
            a = BRepAdaptor_Surface(f.wrapped)
            if a.GetType() != GeomAbs_Cylinder:
                continue
            cyl = a.Cylinder()
            fr = cyl.Radius()
            if fr < r * 0.98 or fr > r * 1.7:
                continue
            ax = cyl.Axis()
            p0, dv = ax.Location(), ax.Direction()
            dirv = (dv.X(), dv.Y(), dv.Z())
            if abs(sum(dirv[k] * d[k] for k in range(3))) < 0.999:
                continue
            q = [p0.X() - o[0], p0.Y() - o[1], p0.Z() - o[2]]
            t = sum(q[k] * d[k] for k in range(3))
            if math.sqrt(max(0.0, sum(c * c for c in q) - t * t)) > 0.4 + 0.15 * r:
                continue
            c = f.Center().toTuple()
            toward = [o[k] + sum((c[m] - o[m]) * d[m] for m in range(3)) * d[k] - c[k] for k in range(3)]
            nrm = math.sqrt(sum(x * x for x in toward)) or 1.0
            probe = tuple(c[k] + 0.2 * toward[k] / nrm for k in range(3))
            if _inside(sh, probe):               # material just inside the cylinder: a boss, not a hole
                continue
            bb = f.BoundingBox()
            ts = []
            for cx in (bb.xmin, bb.xmax):
                for cy in (bb.ymin, bb.ymax):
                    for cz in (bb.zmin, bb.zmax):
                        ts.append(sum((v - o[k]) * d[k] for k, v in enumerate((cx, cy, cz))))
            lo = min(ts) if lo is None else min(lo, min(ts))
            hi = max(ts) if hi is None else max(hi, max(ts))
            spans.append((min(ts), max(ts)))
        if lo is None:      # no coaxial hole (pin modelled through solid): the part's overlap with the pin
            try:
                com = cq.Shape.cast(pin.shape).intersect(sh)
                if com.Volume() > 0.05 * cq.Shape.cast(pin.shape).Volume():
                    bb = com.BoundingBox()
                    ts = [sum((v - o[k]) * d[k] for k, v in enumerate((cx, cy, cz)))
                          for cx in (bb.xmin, bb.xmax) for cy in (bb.ymin, bb.ymax) for cz in (bb.zmin, bb.zmax)]
                    lo, hi = min(ts), max(ts)
            except Exception as e:  # noqa: BLE001
                core.fail("pin overlap boolean", e)
        if lo is not None and spans:    # a fork / two bosses of one part hold the pin in two places: one entry each
            joined = []
            for a, b in sorted(spans):
                if joined and a < joined[-1][1] + 1.5:
                    joined[-1][1] = max(joined[-1][1], b)
                else:
                    joined.append([a, b])
            res += [(i, a, b) for a, b in joined]
        elif lo is not None:
            res.append((i, lo, hi))
    return res


def shear(step, insts, deadline=None):
    import time
    hinges = _hinges(step)
    out, n = [], 0
    if not hinges:
        return out, 0
    mov_boxes = [_bb(i) for i in insts if any(i.name in h[2] for h in hinges)]
    for p in insts:
        if deadline and time.time() > deadline:
            break
        if p.type != "fastener" and not re.search(r"pin|bolt|ƒep|cep|kol[ií]k|axle|hřídel|hridel", p.name or "", re.I):
            continue
        if re.search(r"nut|matice|washer|podlo|circlip|e.?clip", p.name or "", re.I):
            continue
        pb = _bb(p)
        if not any(_overlap(pb, mb) for mb in mov_boxes):
            continue
        ad = _axis_dir(p)
        ex = _extent(p.shape, *ad) if ad else None
        if not ex:
            continue
        o, d = ad
        r = max(ex[2], ex[3]) if min(ex[2], ex[3]) > 0.85 * max(ex[2], ex[3]) else min(ex[2], ex[3])
        if r < 2.4:        # M5 and up carry a hinge; small screws are covers and clips
            continue
        hinge = next((h for h in hinges if _on_axis(o, d, h[0], h[1], 3.0 + 0.5 * r)), None)
        if hinge is None:   # not on a hinge axis: a clamping bolt, not a hinge pin
            continue
        moving = hinge[2]
        hs = _holders(p, insts, o, d, r)
        if not any(h[0].name in moving for h in hs) or all(h[0].name in moving for h in hs):
            continue        # the pin sits in the moving group only (or in the fixed part only): nothing to judge
        n += 1
        hs.sort(key=lambda h: (h[1] + h[2]) / 2)
        planes = sum(1 for a, b in zip(hs, hs[1:]) if (a[0].name in moving) != (b[0].name in moving))
        if planes < 2:
            mv = [h[0].name for h in hs if h[0].name in moving][0]
            out.append(_i("shear", p.name, f"{mv} hangs on this pin through one shear plane (the fixed parts "
                          f"{[h[0].name for h in hs if h[0].name not in moving]} are on one side only): use a clevis, "
                          f"a fixed part on both sides, or a fork around a lug (double shear)", "fail"))
    return out, n


# ------------------------------------------------------------------------------------------------ crush
def crush(insts, deadline=None):
    import time
    cq = _cq()
    out, n = [], 0
    boxes = {i.name: _bb(i) for i in insts}
    hollow = {}    # part -> solid enough to be no hollow section (volume / box volume)

    def is_hollow(t):
        if t.name not in hollow:
            bx = boxes[t.name]
            bv = max((bx[3] - bx[0]) * (bx[4] - bx[1]) * (bx[5] - bx[2]), 1e-9)
            try:
                hollow[t.name] = cq.Shape.cast(t.shape).Volume() / bv < HOLLOW_FILL
            except Exception as e:  # noqa: BLE001
                core.fail("volume", e)
                hollow[t.name] = False
        return hollow[t.name]
    for b in insts:
        if deadline and time.time() > deadline:
            break
        if b.type != "fastener" or _clevis(b) or re.search(r"nut|matice|washer|podlo|ring|clip|sensor|snut", b.name or "", re.I):
            continue
        ad = _axis_dir(b)
        ex = _extent(b.shape, *ad) if ad else None
        if not ex:
            continue
        o, d = ad
        lo, hi, rl, rh = ex
        r = min(rl, rh) if min(rl, rh) > 0 else max(rl, rh)
        if r < 2.4 or hi - lo < 6 * r:
            continue
        bbb = boxes[b.name]
        for t in insts:
            if t.name == b.name or t.owner == b.owner or t.type in ("fastener", "bearing", "seal", "electrical") or t.flexible:
                continue
            if not _overlap(bbb, boxes[t.name]) or not is_hollow(t):
                continue
            sh = cq.Shape.cast(t.shape)
            samples = 10
            seq = []
            u0 = (1, 0, 0) if abs(d[0]) < 0.9 else (0, 1, 0)
            f1 = [d[1] * u0[2] - d[2] * u0[1], d[2] * u0[0] - d[0] * u0[2], d[0] * u0[1] - d[1] * u0[0]]
            nf = math.sqrt(sum(x * x for x in f1))
            f1 = [x / nf for x in f1]
            f2 = [d[1] * f1[2] - d[2] * f1[1], d[2] * f1[0] - d[0] * f1[2], d[0] * f1[1] - d[1] * f1[0]]
            tb = boxes[t.name]
            seg = []      # the part of the bolt line that lies inside the part's box
            for m in range(3):
                if abs(d[m]) > 1e-6:
                    a0, a1 = (tb[m] - o[m]) / d[m], (tb[m + 3] - o[m]) / d[m]
                    seg.append((min(a0, a1), max(a0, a1)))
            s0 = max([lo] + [x[0] for x in seg])
            s1 = min([hi] + [x[1] for x in seg])
            if s1 - s0 < 2 * MIN_GAP:
                continue
            for k in range(samples + 1):
                s = s0 + (s1 - s0) * k / samples
                hits = 0
                for rr in (1.25,):     # the wall is round the bolt (clearance hole), not on its axis
                    for ang in (0, 90, 180, 270):
                        a = math.radians(ang)
                        q = tuple(o[m] + s * d[m] + rr * r * (math.cos(a) * f1[m] + math.sin(a) * f2[m]) for m in range(3))
                        hits += _inside(sh, q)
                seq.append((s, hits >= 2))
            # find a gap (air) with material on both sides along the bolt
            mats = [k for k, (_, m) in enumerate(seq) if m]
            if len(mats) < 2:
                continue
            k0 = mats[0]
            gap = None
            k = k0
            while k < len(seq):
                if not seq[k][1]:
                    k1 = k
                    while k < len(seq) and not seq[k][1]:
                        k += 1
                    if k < len(seq) and seq[k][1]:
                        gap = (seq[k1][0], seq[k - 1][0])
                        break
                k += 1
            if not gap or gap[1] - gap[0] < MIN_GAP:
                continue
            n += 1
            mid = (gap[0] + gap[1]) / 2
            c = tuple(o[m] + mid * d[m] for m in range(3))
            filled = False
            u = (1, 0, 0) if abs(d[0]) < 0.9 else (0, 1, 0)
            e1 = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
            ne = math.sqrt(sum(x * x for x in e1))
            e1 = [x / ne for x in e1]
            e2 = [d[1] * e1[2] - d[2] * e1[1], d[2] * e1[0] - d[0] * e1[2], d[0] * e1[1] - d[1] * e1[0]]
            for o2 in insts:
                if o2.name in (b.name, t.name) or o2.owner in (b.owner, t.owner) or o2.flexible:
                    continue
                bo = boxes[o2.name]
                if not all(bo[m] - 0.5 <= c[m] <= bo[m + 3] + 0.5 for m in range(3)) and                         not _overlap([c[0] - 2 * r, c[1] - 2 * r, c[2] - 2 * r, c[0] + 2 * r, c[1] + 2 * r, c[2] + 2 * r], bo):
                    continue
                s2 = cq.Shape.cast(o2.shape)
                if _inside(s2, c):                      # a nut, an insert or a plug takes the load
                    filled = True
                    break
                hit = 0
                for ang in (0, 90, 180, 270):
                    a = math.radians(ang)
                    q = tuple(c[m] + SLEEVE_PROBE * r * (math.cos(a) * e1[m] + math.sin(a) * e2[m]) for m in range(3))
                    hit += _inside(s2, q)
                if hit >= 3:                            # a sleeve ring around the bolt
                    filled = True
                    break
            if not filled:
                out.append(_i("crush", b.name, f"crosses the hollow {t.name} (air {gap[1] - gap[0]:.0f} mm between the walls) "
                              f"with no sleeve, insert or nut inside: tightening crushes the walls", "fail"))
    return out, n


# ------------------------------------------------------------------------------------------------ all
def check(step, budget=None):
    import time
    deadline = time.time() + budget if budget else None

    def go():
        mark = len(core.FAILS)
        insts = core.load(step)
        res = {"ok": True, "issues": [], "checked": {}}
        for name, fn in (("reach", lambda: reach(insts, deadline)), ("shear", lambda: shear(step, insts, deadline)),
                         ("crush", lambda: crush(insts, deadline))):
            try:
                iss, n = fn()
            except Exception as e:  # noqa: BLE001
                res["checked"][name] = f"error: {type(e).__name__}: {e}"
                core.fail(f"{name} crashed", e)
                continue
            res["issues"] += iss
            res["checked"][name] = f"{n} checked"
        res["ok"] = not any(i["level"] == "fail" for i in res["issues"])
        return core.finish(res, mark)
    return core.cached(step, "joints", f"v1:b{budget}:" + core.module_version(__name__), go)


def text(res):
    if not res:
        return []
    if res.get("complete") is False:
        head = [f"joints: INCOMPLETE, {res['unverified_n']} computation(s) failed ({'; '.join(res['unverified'][:3])}): not a pass"]
        return head + [f"  [{i['check']}/{i['level']}] {i['part']}: {i['why']}" for i in res["issues"][:4]]
    if not res["issues"]:
        return ["joints: OK (" + ", ".join(f"{k} {v}" for k, v in res["checked"].items()) + ")"]
    L = [f"joints: {len(res['issues'])} issue(s)"]
    for i in sorted(res["issues"], key=lambda i: i["level"] != "fail")[:6]:
        L.append(f"  [{i['check']}/{i['level']}] {i['part']}: {i['why']}")
    return L
