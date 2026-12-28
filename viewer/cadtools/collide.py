"""All-pairs collision and clearance check of an assembly, on all CPU cores, incremental between versions.

Pairs are pre-filtered by bounding boxes (grown by the clearance limit), then BRepExtrema gives the exact
minimum distance; touching / overlapping pairs get a boolean common to measure the interference volume.

What is NOT reported as a collision (listed apart, so nothing is hidden):
- self_overlaps: solids of one STEP part overlapping each other (a cable built from overlapping segments);
  a modelling note, not two parts fighting;
- expected contacts: cables, wires, straps, hoses (modelled crossing / clamped);
- thread engagements by the CAD4Ai convention (screw = nominal diameter, tapped hole / nut = tap drill):
  the overlap is at most the ring between the two diameters over the engaged length. A screw through
  material with no hole, or in a hole smaller than the tap drill, is a real COLLISION.
A pair that gives no result (the kernel fails or crashes, no end within 90 s, no memory left) is "unverified" and the check goes
on (guarded.py); `complete` is False then, and no caller may say "no collisions".
Incremental: every part gets a fingerprint (shape hash + placement; volume, area, box, centre for a part built
in memory). Pairs whose two
fingerprints are unchanged since the previous check of this model reuse the previous result, so after a
local edit only the pairs of the changed parts are computed.
"""
import json
import math
import os
import re

from . import core

M_SIZE = re.compile(r"(?:^|[^A-Za-z])M(\d+(?:\.\d+)?)", re.I)


def _overlap(a, b, m):
    return not (a[3] + m < b[0] or b[3] + m < a[0] or a[4] + m < b[1] or b[4] + m < a[1] or
                a[5] + m < b[2] or b[5] + m < a[2])


def _pair(a, b):
    """Exact minimum distance of two parts (and the interference of touching ones). The result does not depend
    on any clearance limit, so the pair cache serves the hook (limit 0) and the CLI (0.5) alike."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from . import free
    quick = None
    if free.heavy(a.shape) or free.heavy(b.shape):
        quick = free.distance(a.shape, b.shape)
    if quick:
        dist, mid = float(quick[0]), [float(v) for v in quick[1]]
        deep = 0.0
        if dist < 0.2:     # the search for the nearest place creeps where the parts cross at a flat angle: the depth decides
            deep = free.depth(a.shape, b.shape)
            if deep >= 0.004 or dist < 1e-3:
                dist = 0.0
    else:
        d = BRepExtrema_DistShapeShape(a.shape, b.shape)
        if not d.IsDone():
            return None
        dist = d.Value()
        p1, p2 = d.PointOnShape1(1), d.PointOnShape2(1)
        mid = [(p1.X() + p2.X()) / 2, (p1.Y() + p2.Y()) / 2, (p1.Z() + p2.Z()) / 2]
    res = {"a": a.name, "b": b.name, "dist": core.r(dist, 3), "d": dist, "at": core.r(mid)}
    if quick and dist < 1e-6 and deep < 0.004:
        # seated freeform parts: the boolean of coinciding splines takes minutes, their depth is measured in a second
        return dict(res, overlap_mm3=0.0, kind="touch", depth_max=core.r(deep, 4))
    if dist < 1e-6:
        com = BRepAlgoAPI_Common(a.shape, b.shape)
        vol = 0.0
        if not com.IsDone():
            # an unfinished boolean is not "no overlap": the pair is unverified (never stored as a result)
            res["error"] = "boolean common not done"
        if com.IsDone():
            v, _, c = core.props(com.Shape())
            vol = v
            if v > 1e-6:
                res["at"] = core.r(c)
                bb = core.bbox(com.Shape())
                if bb:
                    dims = sorted([bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]])
                    res["depth"] = core.r(dims[0], 3)
                    res["len"] = core.r(dims[2], 3)
                    res["dims"] = core.r(dims, 3)
        res["overlap_mm3"] = core.r(vol, 3)
        res["kind"] = "COLLISION" if vol > 1e-3 else "touch"
    else:
        res["kind"] = "clearance"
    return res


def _thread_like(f, name):
    """Is the overlap a thread engagement by the CAD4Ai convention (external thread = nominal diameter,
    internal thread = tap-drill hole)? Then it is at most the ring between the two diameters over the
    engaged length. The length is the overlap's box dimension that is not the screw diameter."""
    from .std import THREAD
    m = M_SIZE.search(name)
    size = f"M{float(m.group(1)):g}" if m else None
    if not size or size not in THREAD or not f.get("dims"):
        # size unknown (circlip, lock washer, pin...): no thread can explain the overlap; a preloaded ring may
        # overlap a hair, anything more is a real collision (it used to hide e.g. a lock washer cut into a shaft)
        return f["overlap_mm3"] <= 0.1
    d, tap = float(size[1:]), THREAD[size][1]
    dims = f["dims"]
    L = max(dims, key=lambda x: abs(x - d))  # the axial extent of the ring
    if abs(L - d) < 0.05 * d:
        L = d  # engagement about one diameter long: all box sides are ~d
    ring = math.pi / 4 * (d * d - tap * tap) * L
    f["thread"] = {"size": size, "engaged_mm": core.r(L, 2), "ring_mm3": core.r(ring, 2)}
    return f["overlap_mm3"] <= 1.15 * ring + 0.05


_UPRIGHT = {}


def upright(shape):
    """The rotation that stands the axis of a tilted round part along Z, else None. Between tilted surfaces of revolution (the
    races of a bearing, the lip of a seal) OCCT looks for the nearest place for seconds; along a world axis it takes
    milliseconds, and the answer is the same (a tilted unit of 8 parts: 88 s -> 5 s)."""
    hit = _UPRIGHT.get(id(shape))
    if hit is not None and hit[0] is shape:
        return hit[1]
    from .attach import _axis
    from OCP.gp import gp_Quaternion, gp_Trsf, gp_Vec
    from OCP.TopLoc import TopLoc_Location
    loc = None
    try:
        ax = _axis(shape)
        if ax and max(abs(c) for c in ax[1]) < 1 - 1e-9:
            t = gp_Trsf()
            t.SetRotation(gp_Quaternion(gp_Vec(*ax[1]), gp_Vec(0, 0, 1)))
            loc = TopLoc_Location(t)
    except Exception:  # noqa: BLE001 - measured as it stands
        loc = None
    if len(_UPRIGHT) > 20000:
        _UPRIGHT.clear()
    _UPRIGHT[id(shape)] = (shape, loc)
    return loc


def _measure(a, b):
    """_pair() with a tilted pair stood upright first; the place comes back in the model's frame."""
    loc = upright(a.shape) or upright(b.shape)
    if loc is None:
        return _pair(a, b)
    from OCP.gp import gp_Pnt
    A, B = (core.Inst(i.name, i.shape.Moved(loc), i.key, i.info, i.path, i.owner, i.fp) for i in (a, b))
    r = _pair(A, B)
    if r and r.get("at") is not None:
        p = gp_Pnt(*(float(x) for x in r["at"])).Transformed(loc.Transformation().Inverted())
        r["at"] = core.r([p.X(), p.Y(), p.Z()])
    return r


def _own_threads(inst, shapes):
    """[(nominal, tap drill)] of the threads a part is known to have: from the library by its code (a KM nut, a shoulder screw,
    a sensor, a sheet metal screw, the knurl of an insert), from the marks on its own faces (native.py "threads")."""
    out = []
    code = (inst.info or {}).get("standard")
    if code:
        from . import std
        try:
            d = std.dims(str(code))
            if d.get("P") and d.get("d"):
                out.append((float(d["d"]), float(d.get("tap") or d["d"] - d["P"])))
            if d.get("outer_d") and d.get("hole_d"):
                out.append((float(d["outer_d"]), float(d["hole_d"])))
        except Exception:  # noqa: BLE001 - not a code of the library
            pass
    from .std import FINE, THREAD
    rows = [(float(m[1:]), r[1], r[0]) for m, r in THREAD.items()] + [(float(k[1:].split("x")[0]), t, float(k.split("x")[1])) for k, t in FINE.items()]
    for P, r, *_ in (shapes.get(str(getattr(inst, "fp", None) or "").split("|")[0], {}).get("threads") or {}).values():
        hit = [(d, t) for d, t, p in rows if abs(p - P) < 1e-6 and (abs(2 * r - d) < 0.02 or abs(2 * r - t) < 0.02)]
        out += hit or [(2 * r, 2 * r - P), (2 * r + P, 2 * r)]       # no table row: it is the screw or the hole
    return sorted(set(out))


def _ring_like(f, threads):
    """Is the overlap at most the ring between nominal and tap drill of one of the parts' own threads?"""
    for d, tap in threads:
        if not f.get("dims"):
            return False
        L = max(f["dims"], key=lambda x: abs(x - d))
        L = d if abs(L - d) < 0.05 * d else L
        ring = math.pi / 4 * (d * d - tap * tap) * L
        if f["overlap_mm3"] <= 1.15 * ring + 0.05:
            f["thread"] = {"size": f"M{d:g}", "engaged_mm": core.r(L, 2), "ring_mm3": core.r(ring, 2)}
            return True
    return False


SCREW_STD = re.compile(r"\b(?:ISO|DIN|EN)\s*(?:4762|4017|4014|4018|7380|7379|10642|7045|7046|7049|7050|1207|1580|2009|2010|"
                       r"14580|14581|14583|7984|7991|965|963|84|912|933|931|6912|938|939|940|835)\b")


def _is_screw(inst):
    """A screw or stud by its standard (parts.json "standard", else its name): what must reach 1 d into a thread."""
    return inst.type == "fastener" and bool(SCREW_STD.search((inst.info or {}).get("standard", "") or inst.name.replace("_", " ")))


_W = {}


def _init(step):
    import cadquery  # noqa: F401 - loading the kernel is not the time of the first pair
    from . import attach, free, native  # noqa: F401
    _W["m"] = native.Some(step) if native.is_native(step) else {i.name: i for i in core.load(step)}


def _job(pair):
    m = _W["m"]
    return _measure(m[pair[0]], m[pair[1]])


RISKY_FACES = 40000      # faces of one part times faces of the other: 200 x 200


def _faces(shape):
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    m = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape, TopAbs_FACE, m)
    return m.Extent()


def _risky(a, b):
    """May this pair take minutes? Then a worker measures it, which can be stopped; this process cannot stop itself."""
    from . import free
    return free.heavy(a.shape) or free.heavy(b.shape) or _faces(a.shape) * _faces(b.shape) > RISKY_FACES


_FP = {}


def fingerprint(inst):
    """Fingerprint of a placed part (digest, collide, retain and attach all key their caches on it): a part read from
    a model knows it without measuring (shape hash + placement, Inst.fp); otherwise volume, area, centre and box,
    computed once per part per process."""
    if getattr(inst, "fp", None):
        return inst.fp
    hit = _FP.get(id(inst))
    if hit is not None and hit[0] is inst:
        return hit[1]
    vol, area, com = core.props(inst.shape)
    bb = core.bbox(inst.shape, False) or [0] * 6
    fp = "|".join(f"{x:.4f}" for x in [vol, area] + list(com) + list(bb))
    if len(_FP) > 20000:
        _FP.clear()
    _FP[id(inst)] = (inst, fp)
    return fp


def _pose(fp):
    """(shape id, rotation, translation) of a native part's fingerprint "<hash>|<12 matrix numbers>[#solid]", else None."""
    try:
        h, m = fp.split("|", 1)
        m, _, suf = m.partition("#")
        v = [float(x) for x in m.split(",")]
        if len(v) != 12:
            return None
        rot = tuple(round(v[i], 4) + 0.0 for i in (0, 1, 2, 4, 5, 6, 8, 9, 10))
        return f"{h}#{suf}", rot, (v[3], v[7], v[11])
    except ValueError:
        return None


def _who(fp):
    """What identifies a part apart from where it stands: shape + orientation (the fingerprint itself for others)."""
    p = _pose(fp)
    return fp if p is None else f"{p[0]}|{p[1]}"


def pair_key(fa, fb):
    """Key of a pair's stored result. Native parts: both shapes, both orientations and the offset between them -
    NOT where the pair stands, so a pair that moved as one (a gantry along its rail) or came back to an earlier
    place is not measured again. Other fingerprints: the two of them, sorted."""
    pa, pb = _pose(fa), _pose(fb)
    if pa is None or pb is None:
        return "§".join(sorted((fa, fb)))
    first, second = sorted((pa, pb), key=lambda p: (p[0], p[1], p[2]))
    d = tuple(round(y - x, 4) + 0.0 for x, y in zip(first[2], second[2]))
    return f"R|{first[0]}|{first[1]}|{second[0]}|{second[1]}|{d}"


def _first_t(fa, fb):
    """Translation of the pair's canonical first part (the reference its stored points are shifted from)."""
    pa, pb = _pose(fa), _pose(fb)
    return min((pa, pb), key=lambda p: (p[0], p[1], p[2]))[2] if pa and pb else None


def known_pairs(step, margin=0.1):
    """[(Inst a, Inst b, stored result)] for the pairs of the current model whose boxes come within `margin` and
    whose result is stored (shifted to where the pair stands now)."""
    model = core.load(step)
    prev = pair_results(step)
    bbs = [core.bbox(i.shape, False) for i in model]
    fps = [fingerprint(i) for i in model]
    out = []
    for x in range(len(model)):
        for y in range(x + 1, len(model)):
            if _overlap(bbs[x], bbs[y], margin):
                r = prev.get(pair_key(fps[x], fps[y]))
                if isinstance(r, dict):
                    out.append((model[x], model[y], r))
    return out


def _pairs_file(step):
    return os.path.join(core.CACHE, "collide_pairs", core.model_key(core.variant_base(step)) + ".json")


# the stored pair results are computed by these functions only: a library update keeps them
PAIRS_VERSION = core.code_version(_pair, fingerprint, _pose, pair_key, core.props, core.bbox, core.r)


def pair_results(step):
    """{fingerprint a § fingerprint b: result} of every pair measured for this model so far (any limit)."""
    try:
        with open(_pairs_file(step), encoding="utf-8") as fh:
            prev = json.load(fh)
        return prev["pairs"] if prev.get("v") == PAIRS_VERSION else {}
    except (OSError, ValueError, KeyError):
        return {}


def _gave_up(step):
    """{pair key: [time limit, why]} of the pairs a worker was stopped at: not waited for again after every export, only when
    more time is allowed (CAD4AI_PAIR_SECONDS) or a part of the pair changed (then the key is another one)."""
    try:
        with open(_pairs_file(step), encoding="utf-8") as fh:
            prev = json.load(fh)
        return dict(prev.get("gave_up") or {}) if prev.get("v") == PAIRS_VERSION else {}
    except (OSError, ValueError, AttributeError):
        return {}


def rule_verdict(c, ignore=True):
    """(ok, [what is wrong]) of a "no collisions" rule on a check() result: a pair without a result is not a pass."""
    bad = [f"{x['a']} x {x['b']} {x['overlap_mm3']} mm3" for x in c["collisions"] + ([] if ignore else c["fastener_overlaps"])]
    if not bad:
        bad = [f"not verified: {x['a']} x {x['b']} ({x['error']})" for x in c.get("unverified", [])]
    return not bad, bad[:6]


def check(step, limit=0.5, names=None, parallel=True):
    """limit: report clearances below this [mm]; names: only pairs involving these parts."""
    def go():
        model = core.load(step)
        sel = set(i.name for i in core.find(model, names)) if names else None
        bbs = {i.name: core.bbox(i.shape, False) for i in model}
        fps = {i.name: fingerprint(i) for i in model}
        pairs = []
        for x in range(len(model)):
            for y in range(x + 1, len(model)):
                a, b = model[x], model[y]
                if sel and a.name not in sel and b.name not in sel:
                    continue
                if _overlap(bbs[a.name], bbs[b.name], limit):
                    pairs.append((a.name, b.name))
        # previous results by fingerprint pair: distances are stored whatever the limit, the limit filters here
        pf = _pairs_file(step)
        prev = pair_results(step)
        pk = lambda a, b: pair_key(fps[a], fps[b])  # noqa: E731
        found, todo, reused = [], [], 0

        def take(a, b, r):
            # the exact distance, not the rounded one; 1e-6 mm of slack: parts that touch measure 0 or float noise
            # (4e-31, 1e-15 ...) depending on where they stand, and that must not decide what is reported
            if r and r.get("d", r.get("dist", 0.0)) <= limit + 1e-6:
                r = dict(r)
                # names may differ (renamed / reordered) - map by what identifies the part (shape + orientation)
                if _who(fps[a]) == r.get("fa"):
                    r["a"], r["b"] = a, b
                else:
                    r["a"], r["b"] = b, a
                t_now, t_then = _first_t(fps[a], fps[b]), r.get("ta")
                if t_now is not None and t_then is not None and r.get("at") is not None:   # the pair moved as one
                    r["at"] = core.r([c + n - o for c, n, o in zip(r["at"], t_now, t_then)])
                found.append(r)
        from . import free, guarded
        gave_up, limit_s, known_bad = _gave_up(step), guarded.seconds(), []
        for a, b in pairs:
            k = pk(a, b)
            if k in prev and isinstance(prev[k], dict):
                reused += 1
                take(a, b, prev[k])
            elif k in gave_up and gave_up[k][0] >= limit_s:
                known_bad.append({"a": a, "b": b, "error": gave_up[k][1]})
            else:
                todo.append((a, b))
        m = {i.name: i for i in model}
        slow = len(todo) > 2 and sum(free.heavy(i.shape) for i in model) > 1      # freeform pairs take seconds each
        risky = len(todo) <= 8 and any(_risky(m[a], m[b]) for a, b in todo)
        got = None
        if parallel and (len(todo) > 8 or slow or risky) and core.spawn_safe():
            single = slow or risky
            # a worker costs some seconds to start (the kernel, the model) and they slow each other down: 262 pairs took 11.6 s with 5 of them,
            # 14.7 with 3 and 17.9 with 15; a pair is about 0.08 s
            n = max(1, min(len(todo) if single else min(len(todo) // 4, 3 + len(todo) // 120), (os.cpu_count() or 2) - 1, 6 if len(todo) <= 24 else 99))
            # pairs of one part stay together (a worker reads fewer shapes), in pieces small enough to share the slow ones out
            size = 1 if single else max(4, len(todo) // (4 * n) + 1)
            chunks = [todo[i:i + size] for i in range(0, len(todo), size)]
            try:
                got = guarded.run(_job, chunks, n, _init, (step,), limit_s)
            except (RuntimeError, OSError):       # no worker starts here: measured in this process
                got = None
        if got is None:
            got = [guarded.attempt(lambda p: _measure(m[p[0]], m[p[1]]), p) for p in todo]
        results = [(a, b, r) for (a, b), r in zip(todo, got)]
        # every pair measured before stays (another limit asks for it next time; a part that moved away and comes
        # back finds its pairs again); the oldest go when there are far more than the model has pairs
        store = {k: v for k, v in prev.items() if isinstance(v, dict)}
        if len(store) > max(20000, 6 * len(pairs)):
            store = dict(list(store.items())[-max(20000, 6 * len(pairs)):])
        unverified, had = known_bad, dict(gave_up)
        for a, b, r in results:
            gave_up.pop(pk(a, b), None)
            if r is None or r.get("error"):
                # not computable: reported as unverified, never stored as a result or counted as clear; tried again next time,
                # except a pair a worker had to be stopped at
                if r and r.get("gave_up"):
                    gave_up[pk(a, b)] = [limit_s, r["error"]]
                unverified.append({"a": a, "b": b, "error": (r or {}).get("error", "distance not computed")})
                continue
            r["fa"] = _who(fps[a])
            t0 = _first_t(fps[a], fps[b])
            if t0 is not None:
                r["ta"] = list(t0)
            store[pk(a, b)] = r
            take(a, b, r)
        if not names or store.keys() - prev.keys() or gave_up != had:
            os.makedirs(os.path.dirname(pf), exist_ok=True)
            tmp = pf + f".{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"v": PAIRS_VERSION, "pairs": store, "gave_up": dict(list(gave_up.items())[-500:])}, fh)
            os.replace(tmp, pf)
        byname = m
        from . import native
        man = native._model_manifest(native.folder_of(step))["shapes"] if native.is_native(step) else {}
        known = {}

        def threads_of(i):
            if i.name not in known:
                known[i.name] = _own_threads(i, man)
            return known[i.name]
        coll, fast, flex, selfov, touch, clear = [], [], [], {}, [], []
        for f in sorted(found, key=lambda f: (-f.get("overlap_mm3", 0), f["dist"], f["a"], f["b"])):
            f.pop("fa", None)
            f.pop("ta", None)
            f.pop("d", None)
            A, B = byname[f["a"]], byname[f["b"]]
            if f["kind"] == "COLLISION":
                if A.owner == B.owner:
                    selfov[A.owner] = selfov.get(A.owner, 0) + 1
                elif A.flexible or B.flexible:
                    flex.append(f)
                elif _ring_like(f, threads_of(A) + threads_of(B)):
                    fast.append(f)
                elif "fastener" in (A.type, B.type):
                    fn = A if A.type == "fastener" else B
                    fn = fn.info["standard"] if (fn.info or {}).get("read") == "shape" else fn.name      # "Part17" does not say its thread
                    other = B.name if fn == A.name else A.name
                    size_from = fn if M_SIZE.search(fn) else other
                    if _thread_like(f, size_from):
                        fast.append(f)
                    else:
                        t = f.get("thread") or {}
                        f["note"] = (f"more than a thread ring ({f['overlap_mm3']} > {t.get('ring_mm3')} mm3 for "
                                     f"{t.get('size')}): hole missing or smaller than the tap drill?")
                        coll.append(f)
                else:
                    coll.append(f)
            elif f["kind"] == "touch":
                touch.append(f"{f['a']} | {f['b']}")
            else:
                clear.append(f)
        # a screw must reach at least 1 d into the part it is screwed into: the thread overlap of a screw with a
        # part that is not itself a fastener (a nut is the screw's own mate) gives the engaged length
        eng = {}
        for f in fast:
            A, B = byname[f["a"]], byname[f["b"]]
            screw, other = (A, B) if _is_screw(A) else (B, A)
            if not _is_screw(screw) or other.type == "fastener":   # nuts, nipples, sensors: not a screw into a thread
                continue
            t = f.get("thread") or {}
            if not t.get("size"):
                continue
            e = eng.setdefault(screw.name, [0.0, other.name, float(t["size"][1:])])
            if t["engaged_mm"] > e[0]:
                e[0], e[1] = t["engaged_mm"], other.name
        short = sorted(({"screw": n, "part": v[1], "engaged_mm": core.r(v[0], 2), "need_mm": v[2]}
                        for n, v in eng.items() if v[0] < v[2] - 1e-6), key=lambda x: (x["engaged_mm"], x["screw"]))
        return {"ok": True, "pairs_checked": len(pairs), "pairs_reused": reused, "parts": len(model),
                "short_engagement_n": len(short), "short_engagement": short[:80],
                "collisions": coll,
                "expected_fastener_overlaps": len(fast), "fastener_overlaps": fast[:20],
                "expected_flexible_contacts": len(flex), "flexible_contacts": flex[:10],
                "self_overlaps": selfov,
                "touching_n": len(touch), "touching": touch[:30], "clearance_below_limit": clear[:30],
                "clearance_n": len(clear), "limit": limit,
                "complete": not unverified, "unverified_n": len(unverified), "unverified": unverified[:20],
                "unverified_parts": sorted({byname[u[k]].owner for u in unverified for k in "ab"})}
    return core.cached(step, "collide", f"{limit}|{names}", go)
