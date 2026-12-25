"""Functional checks the collision check cannot see (design rules 11-13): does every part on a shaft stay where
it is, can it be put there, are bearing pairs opposed, do set screws reach the shaft.

A model can have 0 collisions and still not work: the benchmark router passed collide / attach / access with a
circlip on a step (it slides off), a bearing in a recess it can never enter, two angular contact bearings in
tandem and coupling set screws that never reached the shaft. These checks catch exactly those.

stack(step, part): every part on PART's axis (the axis of its largest cylindrical face), sorted along the axis:
    t0..t1 along the axis, inner and outer radius. One look shows what sits on what.
retain(step):
    loose    - a bearing, circlip, spacer / sleeve, hub, shaft nut / lock washer that moves NUDGE mm along its axis
               one way without running into anything (a circlip on a step, a bearing free on one side)
    groove   - a circlip not blocked BOTH ways by the shaft / bore it sits on: on a step, not in a groove
    mount    - a bearing / spacer / hub boxed in both ways by its own housing (or its own shaft): no way in
               (each host is checked on its own: the shaft goes in with its bearings, the bearing onto the shaft)
    tandem   - angular contact / tapered bearings side by side with the same orientation (load one way only)
    floats   - the shaft with its bearings slides out of the housing (axial.py)
    seal     - a shaft seal with its lip turned away from the bearings (axial.py)
    setscrew - a set screw whose tip touches nothing but the part it is screwed into (the hub turns on the shaft)
CLI: `cad4ai stack M.step PART`, `cad4ai retain M.step`; `retain` also runs in the hook after every export.
"""
import json
import math
import os
import re

from . import alike, core

NUDGE = 0.3
CIRCLIP = re.compile(r"DIN ?47[12]|DIN ?6799|ISO ?464|circlip|seeger|segr|pojistn\S* krou|ČSN 02 29[23]\d", re.I)
SETSCREW = re.compile(r"ISO ?402[6-9]|DIN ?91[3-6]|set.?screw|stavěc", re.I)
ANGULAR = re.compile(r"(?:^|\D)(7[0-3]\d{2}|3[0-3]\d{3})(?:\D|$)|angular|kuželík|tapered", re.I)
ON_SHAFT = re.compile(r"SLEEVE|SPACER|COLLAR|DIST|HUB|KM\d|MB\d|DIN ?981|DIN ?5406|lock.?nut|pouzdr|rozpěr|nába", re.I)


def _label(inst, info):
    i = info.get(inst.owner) or {}
    return f"{inst.owner} {i.get('standard', '')} {i.get('type', '')}"


def _kind(inst, info):
    lab = _label(inst, info)
    typ = (info.get(inst.owner) or {}).get("type") or inst.type
    if CIRCLIP.search(lab):
        return "circlip"
    if SETSCREW.search(lab):
        return "setscrew"
    if typ == "bearing":
        return "bearing"
    if ON_SHAFT.search(lab):
        return "onshaft"
    return None


def _axis(shape):
    from .attach import _axis as ax
    return ax(shape)


def _radii(shape, o, d):
    """Inner / outer radius of the coaxial cylindrical faces (None when the part has none on this axis)."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    import cadquery as cq
    rs = []
    for f in cq.Shape.cast(shape).Faces():
        a = BRepAdaptor_Surface(f.wrapped)
        if a.GetType() != GeomAbs_Cylinder:
            continue
        c = a.Cylinder()
        cd = c.Axis().Direction()
        if abs(abs(cd.X() * d[0] + cd.Y() * d[1] + cd.Z() * d[2]) - 1) > 1e-4:
            continue
        lp = c.Axis().Location()
        v = (lp.X() - o[0], lp.Y() - o[1], lp.Z() - o[2])
        t = sum(v[i] * d[i] for i in range(3))
        if math.dist((0, 0, 0), tuple(v[i] - t * d[i] for i in range(3))) > 0.05:
            continue
        rs.append(c.Radius())
    return (min(rs), max(rs)) if rs else None


def _span(shape, o, d):
    """Extent of a shape along the axis (o, d) from its bounding box corners (fast, slightly generous)."""
    b = core.bbox(shape, False)
    ts = [sum((p[i] - o[i]) * d[i] for i in range(3))
          for p in [(x, y, z) for x in (b[0], b[3]) for y in (b[1], b[4]) for z in (b[2], b[5])]]
    return min(ts), max(ts)


def _sh(x):
    import cadquery as cq
    return x if isinstance(x, cq.Shape) else cq.Shape.cast(x)


def _fastbox(sh):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    BRepBndLib.Add_s(sh.wrapped, b, False)      # loose box from the shape's own bounds: fast, a little generous
    return None if b.IsVoid() else b.Get()


def _common(a, b):
    """Overlap volume; a loose bounding-box test first (most pairs do not overlap at all)."""
    a, b = _sh(a), _sh(b)
    ba, bb = _fastbox(a), _fastbox(b)
    if ba is None or bb is None:                 # an empty probe (e.g. a zero-width test tube): nothing in common
        return 0.0
    if (ba[3] < bb[0] or bb[3] < ba[0] or ba[4] < bb[1] or bb[4] < ba[1] or ba[5] < bb[2] or bb[5] < ba[2]):
        return 0.0
    try:
        return a.intersect(b).Volume()
    except Exception as e:  # noqa: BLE001
        core.fail("overlap boolean", e)
        return 0.0


_VOL = {}


def _memo(cache, x, fn):
    """Per-object cache: the object is kept with its value, so a reused id() never returns a stale entry."""
    hit = cache.get(id(x))
    if hit is None or hit[0] is not x:
        hit = cache[id(x)] = (x, fn(x))
    return hit[1]


def _volume(x):
    return _memo(_VOL, x, lambda y: _sh(y).Volume())


_BOX = {}
_DIST = {}


def _box(inst):
    return _memo(_BOX, inst.shape, lambda y: core.bbox(y, False))


def _near(model, inst, grow=1.0, touch=NUDGE + 0.01):
    """Parts that touch `inst` (distance <= touch): bounding boxes first, then the exact distance."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from .collide import upright
    b = _box(inst)
    out = []
    loc = upright(inst.shape)      # a tilted bearing is measured standing upright: the same distances, 50 times faster
    me = inst.shape.Moved(loc) if loc else inst.shape
    for j in model:
        if j.owner == inst.owner:
            continue
        c = _box(j)
        if (b[3] + grow < c[0] or c[3] + grow < b[0] or b[4] + grow < c[1] or c[4] + grow < b[1] or
                b[5] + grow < c[2] or c[5] + grow < b[2]):
            continue
        dd = BRepExtrema_DistShapeShape(me, j.shape.Moved(loc) if loc else j.shape)
        if dd.IsDone() and dd.Value() <= touch:
            _DIST[(inst.owner, j.owner)] = dd.Value()
            out.append(j)
    return out


def _tube(o, d, r0, r1, t0, t1):
    """Annulus r0..r1 around the axis from t0 to t1."""
    import cadquery as cq
    p = cq.Vector(*(o[i] + d[i] * t0 for i in range(3)))
    dv = cq.Vector(*d)
    h = t1 - t0
    outer = cq.Solid.makeCylinder(r1, h, p, dv)
    return outer.cut(cq.Solid.makeCylinder(r0, h, p, dv)) if r0 > 1e-3 else outer


def stack(step, part):
    """Parts on the axis of PART, sorted along it."""
    def go():
        model = core.load(step)
        hit = core.find(model, [part])
        if not hit:
            return {"ok": False, "error": f"no part {part}"}
        ax = _axis(hit[0].shape)
        if not ax:
            return {"ok": False, "error": f"{part} has no cylindrical face"}
        o, d = ax
        rows = []
        for inst in model:
            r = _radii(inst.shape, o, d)
            if not r:
                continue
            t0, t1 = _span(inst.shape, o, d)
            rows.append({"part": inst.name, "t0": core.r(t0, 2), "t1": core.r(t1, 2), "r_in": core.r(r[0], 3),
                         "r_out": core.r(r[1], 3)})
        rows.sort(key=lambda x: (x["t0"], x["r_in"]))
        return {"ok": True, "axis": {"origin": core.r(o, 3), "dir": core.r(d, 4)}, "parts": rows}
    return core.cached(step, "stack", part, go)


def _blocked(inst, others, d, sgn):
    """Names of parts that stop `inst` when it moves NUDGE along sgn * d."""
    import cadquery as cq
    sh = cq.Shape.cast(inst.shape)
    mv = sh.moved(cq.Location(cq.Vector(*(sgn * NUDGE * c for c in d))))
    tol = max(1e-3, 1e-5 * _volume(inst.shape))
    out = []
    for j in others:
        base = _common(sh, j.shape)
        if base > tol:          # interference at rest (thread, press fit, preloaded ring): held both ways
            out.append(j.owner)
            continue
        if _common(mv, j.shape) > tol:
            out.append(j.owner)
    return out


def _orientation(inst, o, d):
    """Sign of the centre-of-mass offset along the axis (angular contact bearings are not symmetric)."""
    import cadquery as cq
    sh = cq.Shape.cast(inst.shape)
    com = sh.Center().toTuple()
    t0, t1 = _span(inst.shape, o, d)
    tc = sum((com[i] - o[i]) * d[i] for i in range(3))
    off = tc - (t0 + t1) / 2
    return 0 if abs(off) < 1e-3 else (1 if off > 0 else -1)


def _half(inst, o, d, r):
    """A split half (bearing shell): it lies on one side of its axis and goes on radially. The centre of mass of a half
    ring is 0.64 r off the axis, of a ring with a slot almost 0."""
    c = _sh(inst.shape).Center().toTuple()
    v = [c[i] - o[i] for i in range(3)]
    t = sum(v[i] * d[i] for i in range(3))
    return math.dist((0, 0, 0), tuple(v[i] - t * d[i] for i in range(3))) > 0.5 * (r[0] + r[1]) / 2


BUSH = re.compile(r"pouzdr|bush", re.I)


def _pressed(inst, near, o, d):
    """A plain bush with exactly the diameter of the bore it sits in: a press fit (drawn at nominal size, like every
    press fit). Any play drawn in the model means it is not pressed."""
    r = _radii(inst.shape, o, d)
    if not r:
        return False
    for j in near:
        rj = _radii(j.shape, o, d)
        if rj and abs(rj[0] - r[1]) < 1e-3 and _volume(j.shape) > _volume(inst.shape):
            return True
    return False


def _body(own, sols):
    """A multi-solid part (bearing rings, balls) as one body."""
    if len(sols) == 1:
        return sols[0]
    import cadquery as cq
    return type(sols[0])(own, cq.Compound.makeCompound([cq.Shape.cast(s.shape) for s in sols]).wrapped,
                         sols[0].key, sols[0].info, sols[0].path, own)


def _one(model, info, own, k, sols, cand_owners, touch):
    """Issues of one shaft part, and its (owner, origin, dir, body) when it is an angular contact bearing."""
    issues = []
    body = _body(own, sols)
    ax = _axis(sols[0].shape) if k != "bearing" else _axis(body.shape)
    if not ax:
        return issues, None
    o, d = ax
    if k == "setscrew":
        t = touch()
        if len(t.get(own, set())) < 2:
            issues.append({"part": own, "kind": "setscrew",
                           "note": "tip touches nothing but its own hole part: the hub can turn on the shaft "
                                   f"(touches: {', '.join(sorted(t.get(own, set()))) or 'nothing'})"})
        return issues, None
    near = [j for j in _near(model, body) if j.owner != own]
    plus, minus = _blocked(body, near, d, 1), _blocked(body, near, d, -1)
    if (not plus or not minus) and not (k != "circlip" and BUSH.search(_label(sols[0], info)) and _pressed(body, near, o, d)):
        issues.append({"part": own, "kind": "loose", "axis": [round(float(x), 6) for x in d],
                       "note": f"slides {NUDGE} mm {'+' if not plus else '-'}axis without hitting anything "
                               f"(held only by: {', '.join(sorted(set(plus + minus))) or 'nothing'})"})
    if k == "circlip":
        both = set(plus) & set(minus)
        big = [j for j in near if j.owner in both and _volume(j.shape) > 3 * _volume(body.shape)]
        if not big:
            issues.append({"part": own, "kind": "groove",
                           "note": "not blocked both ways by the shaft / bore it sits on: it rests on a step, "
                                   "not in a groove (strojtab circlip(): groove_d, groove_w, edge_min beyond it)"})
        return issues, None
    brg = (own, o, d, body) if k == "bearing" and ANGULAR.search(_label(sols[0], info)) else None
    # mount: each larger touching part on its own must leave a way in along the axis
    r = _radii(body.shape, o, d)
    if r and k in ("bearing", "onshaft") and not _half(body, o, d, r):
        vol = _volume(body.shape)
        t0, t1 = _span(body.shape, o, d)
        for j in near:
            if j.owner in cand_owners:
                continue
            if _volume(j.shape) < 2 * vol or _DIST.get((own, j.owner), 1.0) > 0.05:
                continue                                     # hosts: larger parts it really sits in / on
            if _common(body.shape, j.shape) > 1e-3:     # threaded / pressed onto it: not a slide-in host
                continue
            jt0, jt1 = _span(j.shape, o, d)
            ways = []
            for a0, a1 in ((t1, max(jt1, t1) + 1.0), (min(jt0, t0) - 1.0, t0)):
                if a1 - a0 < 1e-3:
                    ways.append(True)
                    continue
                tube = _tube(o, d, r[0] + 0.05, r[1] - 0.05, a0, a1)
                ways.append(_common(tube, j.shape) < 1e-3)
            if not any(ways):
                issues.append({"part": own, "kind": "mount",
                               "note": f"boxed in both ways by {j.owner}: it cannot be fitted (open one side, "
                                       "retain it with a snap ring / cover instead)"})
    return issues, brg


def _rel(fp, t0):
    """A native fingerprint with its position taken relative to t0 (shape, orientation, offset): the same
    neighbourhood stands elsewhere or came back, and the key stays. Other fingerprints are kept as they are."""
    from . import collide
    p = collide._pose(fp)
    if p is None or t0 is None:
        return fp
    return f"{p[0]}|{p[1]}|{tuple(round(a - b, 4) + 0.0 for a, b in zip(p[2], t0))}"


def _cand_key(model, info, own, k, sols, cand_owners):
    """What the result of one shaft part depends on: its kind and label, its solids, and every part within the
    reach of its checks (bounding box grown by 1.1 mm) with name, role and fingerprint."""
    import hashlib
    from . import collide
    bs = [_box(s) for s in sols]
    b = [min(x[i] for x in bs) - 1.1 for i in range(3)] + [max(x[i] for x in bs) + 1.1 for i in range(3, 6)]
    from .collide import _pose
    p0 = _pose(collide.fingerprint(sols[0]))
    t0 = p0[2] if p0 else None   # the neighbourhood is described relative to the part itself
    near = []
    for j in model:
        if j.owner == own:
            continue
        c = _box(j)
        if b[3] < c[0] or c[3] < b[0] or b[4] < c[1] or c[4] < b[1] or b[5] < c[2] or c[5] < b[2]:
            continue
        near.append(f"{j.owner}:{j.owner in cand_owners}:{_rel(collide.fingerprint(j), t0)}")
    s = "\n".join([k, _label(sols[0], info), str(NUDGE)] + sorted(_rel(collide.fingerprint(x), t0) for x in sols) +
                  sorted(near))
    return hashlib.sha1(s.encode()).hexdigest()


def _store_file(step):
    return os.path.join(core.CACHE, "retain_parts", core.model_key(core.variant_base(step)) + ".json")


def retain(step):
    def go():
        mark = len(core.FAILS)
        _BOX.clear()
        _VOL.clear()
        _DIST.clear()
        info = alike.info(step)
        model = core.load(step)
        # one entry per owner: the first solid gives the axis, all solids of the owner move together
        owners = {}
        for i in model:
            owners.setdefault(i.owner, []).append(i)
        cands = []
        for own, sols in owners.items():
            k = _kind(sols[0], info)
            if k:
                cands.append((own, k, sols))
        cand_owners = {x for x, _, _ in cands}
        from .attach import contacts
        tc = []

        def touch():
            if not tc:
                t = {}
                for a, b, _, _ in contacts(step):
                    t.setdefault(a, set()).add(b)
                    t.setdefault(b, set()).add(a)
                tc.append(t)
            return tc[0]
        # results of earlier versions of this model, per part and everything near it (B11): an edit re-checks only
        # the shaft parts around what moved
        sf, ver = _store_file(step), core.module_version(__name__)
        try:
            with open(sf, encoding="utf-8") as f:
                prev = json.load(f)
            prev = prev["parts"] if prev.get("v") == ver else {}
        except (OSError, ValueError, KeyError):
            prev = {}
        store, issues, bearings, reused = {}, [], [], 0
        for own, k, sols in cands:
            key = _cand_key(model, info, own, k, sols, cand_owners)
            hit = prev.get(key)
            if hit is not None:
                reused += 1
                iss = hit["issues"]
                if hit.get("angular"):
                    body = _body(own, sols)
                    ax = _axis(body.shape)
                    brg = (own, ax[0], ax[1], body) if ax else None
                else:
                    brg = None
            else:
                iss, brg = _one(model, info, own, k, sols, cand_owners, touch)
            store[key] = {"issues": iss, "angular": brg is not None}
            issues += iss
            if brg:
                bearings.append(brg)
        for kk, vv in prev.items():   # what was known before stays: a part that comes back finds its result again
            if kk not in store and len(store) < 4 * len(cands) + 200:
                store[kk] = vv
        if store.keys() != prev.keys():
            os.makedirs(os.path.dirname(sf), exist_ok=True)
            tmp = sf + f".{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"v": ver, "parts": store}, f, ensure_ascii=False)
            os.replace(tmp, sf)
        # tandem: angular contact bearings touching each other with the same orientation
        for x in range(len(bearings)):
            for y in range(x + 1, len(bearings)):
                a, b = bearings[x], bearings[y]
                if abs(abs(sum(a[2][i] * b[2][i] for i in range(3))) - 1) > 1e-4:
                    continue
                v = [b[1][i] - a[1][i] for i in range(3)]
                t = sum(v[i] * a[2][i] for i in range(3))
                if math.dist((0, 0, 0), tuple(v[i] - t * a[2][i] for i in range(3))) > 0.05:
                    continue                                    # parallel but not on the same shaft
                ta, tb = _span(a[3].shape, a[1], a[2]), _span(b[3].shape, a[1], a[2])
                if min(abs(ta[1] - tb[0]), abs(tb[1] - ta[0])) > 0.5:
                    continue
                sa, sb = _orientation(a[3], a[1], a[2]), _orientation(b[3], a[1], a[2])
                if sa and sa == sb:
                    issues.append({"part": f"{a[0]} + {b[0]}", "kind": "tandem",
                                   "note": "angular contact pair with the same orientation: carries axial load one "
                                           "way only - mount face to face (DF) or back to back (DB)"})
        from . import axial      # the unit as a whole: the shaft in its housing, the seals towards the bearings
        kinds, axes = {o: k for o, k, _ in cands}, {}

        def axis_of(own):
            if own not in axes:
                axes[own] = _axis(_body(own, owners[own]).shape)
            return axes[own]
        n, unjudged, further = 0, [], False
        if "bearing" in kinds.values():
            from .collide import fingerprint
            uf = sf[:-5] + ".units.json"
            try:
                with open(uf, encoding="utf-8") as f:
                    known = json.load(f)
                known = known["units"] if known.get("v") == ver else {}
            except (OSError, ValueError, KeyError):
                known = {}
            before = json.dumps(known, sort_keys=True)
            lab = lambda s: _label(s, info)      # noqa: E731
            for run in (lambda: axial.floats(owners, kinds, axis_of, _span, _common, _volume, lambda x: core.bbox(x, False), lab, fingerprint, known),
                        lambda: axial.seals(owners, kinds, axis_of, _span, lab)):
                try:
                    more, k, late = run()
                    issues, n, unjudged = issues + more, n + k, unjudged + late
                except Exception as e:  # noqa: BLE001 - said below as incomplete, the other checks stay
                    core.fail("shaft in its housing / seal side", e)
            if len(core.FAILS) == mark and json.dumps(known, sort_keys=True) != before:
                os.makedirs(os.path.dirname(uf), exist_ok=True)
                tmp = uf + f".{os.getpid()}.tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"v": ver, "units": known}, f, ensure_ascii=False)
                os.replace(tmp, uf)
                further = True       # shafts judged now are known next time, which leaves the time to those that were late
        return core.finish({"ok": True, "checked": len(cands), "units": n, "reused": reused, "issues": issues,
                            **({"not_judged": unjudged} if unjudged else {}), **({"again": True} if unjudged and further else {})}, mark)
    if _catalog(step):   # parts shown side by side (library sheet): a set screw has no hub to hold, nothing to check
        return {"ok": True, "checked": 0, "issues": [], "catalog": True}
    res = core.cached(step, "retain", "v6", go)
    return _drop_designed_motion(step, res)


def _catalog(step):
    """A catalogue / showcase sheet: parts.json says "layout": "catalog", or 80 % of 10+ parts touch nothing."""
    try:
        from . import attach
        if attach._layout(step) == "catalog":
            return True
        a = attach.attach(step)
        n, nf = a.get("parts") or 0, len(a.get("floating") or [])
        return nf >= 10 and nf > 0.8 * n
    except Exception:  # noqa: BLE001
        return False


def _drop_designed_motion(step, res):
    """A part whose joint moves it along the axis it 'slides' on (piston, button, carriage) or a free part is meant
    to move: no 'loose' fault for that. Read after the cache, so a motion change needs no re-check."""
    if not res or not res.get("issues"):
        return res
    try:
        from . import motion as mo
        with open(mo.motion_file(step), encoding="utf-8") as f:
            joints = json.load(f).get("joints") or []
    except (OSError, ValueError):
        return res
    def designed(x):
        if x["kind"] not in ("loose", "floats") or not x.get("axis"):
            return False
        for j in joints:
            if not any(p == x["part"] or p.split("#")[0] == x["part"] for p in j.get("parts", [])):
                continue
            if j.get("type") == "free":
                return True
            if j.get("type") == "prismatic" and j.get("axis") and \
                    abs(abs(sum(a * b for a, b in zip(j["axis"], x["axis"]))) - 1) < 1e-3:
                return True
        return False
    kept = [x for x in res["issues"] if not designed(x)]
    if len(kept) == len(res["issues"]):
        return res
    return dict(res, issues=kept, moving=len(res["issues"]) - len(kept))


def text(res):
    if not res:
        return []
    if res.get("complete") is False:
        head = [f"retain: INCOMPLETE, {res['unverified_n']} computation(s) failed ({'; '.join(res['unverified'][:3])}): "
                "not a pass, the overlaps behind it were read as 0"]
        return head + [f"  {x['kind']}: {x['part']}: {x['note']}" for x in res["issues"][:6]]
    if res.get("catalog"):
        return ["retain: skipped (catalogue layout: the parts stand apart, nothing holds them)"]
    if not res["issues"] and not res.get("checked"):   # "OK (0 parts)" read as a pass
        return ["retain: nothing checked (no bearing, circlip or set screw recognised; a part made by hand needs its "
                "\"standard\" in parts.json)"]
    late = ([f"  not judged in the time: whether {', '.join(res['not_judged'][:4])} can slide out of the housing"]
            if res.get("not_judged") else [])
    if not res["issues"]:
        return [f"retain: OK ({res['checked']} shaft parts held both ways, fittable, pairs opposed, set screws on the shaft)"] + late
    L = [f"retain: {len(res['issues'])} functional fault(s) - 0 collisions does not mean it works:"]
    for x in res["issues"][:10]:
        L.append(f"  {x['kind']}: {x['part']}: {x['note']}")
    kinds = []
    for x in res["issues"]:
        if x["kind"] not in kinds:
            kinds.append(x["kind"])
    L += [f"  fix {k}: {FIX[k]}" for k in kinds if k in FIX]
    return L + late


# the remedy per fault, so the next edit is right the first time (retain stack PART shows a shaft's whole stack)
FIX = {
    "loose": "hold it both ways: a shaft shoulder or spacer on one side, a circlip (strojtab circlip()), nut or "
             "end cap on the other; a press fit counts only for a bush. A part meant to slide needs a motion key",
    "groove": "cut the groove into the shaft / bore (strojtab circlip(): groove_d, groove_w, edge_min beyond it)",
    "mount": "leave one side open to slide it in and close that side with a snap ring, nut or cover",
    "setscrew": "the set screw must reach the shaft: hole length = hub wall, tip on the shaft surface (or a flat)",
    "tandem": "flip one bearing: face to face (DF) or back to back (DB)",
    "floats": "hold one bearing in the housing both ways (shoulder + DIN 472 ring or cover), or each bearing one way from "
              "opposite sides; a shaft meant to slide needs a motion key",
    "seal": "turn it round: place(.., up=) so that the seal's Z = 0 face looks at the oil; right as it is when it only keeps dirt "
            "out of a greased bearing (say so: \"custom_reason\" in parts.json)",
}
