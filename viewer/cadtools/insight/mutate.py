"""Mutation test (plan part contracts, P8): the PC seeds a fault of a known class into a CLEAN model and checks that
the checks catch it. "0 collisions" stops being proof; the catch rate per class is.

    cad4ai mutate M [--classes T1,T5,T6,E,T7,T8] [--max 3]

Mutations (each on its own copy of the model, side files copied):
    T6  gap        a part in face contact with another is moved 2 mm away from it       -> accidental_gap / island
    T1  unfasten   the fasteners of a fastened part are removed                         -> unfastened / island
    E   empty      a line passing through a hole is removed                              -> empty_hole / hole_no_carrier
    T5  sliver     a member of a row gets a sliver neighbour (10 % of the module)        -> sliver
    T7  unplug     the line that brings a device its medium is removed                    -> missing_connection
    T8  obstacle   a block is put in the travel of a sliding part (motion regenerated)   -> motion_blocked
A mutation is CAUGHT when a finding of the expected kinds names the mutated part and the clean model had no such
finding on it. Result: per class caught / tried, the misses (= proposals for new checks).
"""
import json
import os
import shutil
import tempfile

from .. import core

EXPECT = {"T6": ("accidental_gap", "island", "split_island"), "T1": ("unfastened", "island", "held_by_side"),
          "E": ("empty_hole", "hole_no_carrier"), "T5": ("sliver",), "T7": ("missing_connection",),
          "T8": ("motion_blocked", "path_across_motion")}


def _assy(groups):
    import cadquery as cq
    a = cq.Assembly(name="m")
    for owner, shapes in groups.items():
        sh = [cq.Shape.cast(s) for s in shapes]
        a.add(sh[0] if len(sh) == 1 else cq.Compound.makeCompound(sh), name=owner)
    return a


def _groups(step):
    g = {}
    for i in core.load(step):
        g.setdefault(i.owner, []).append(i.shape)
    return g


def _copy_side(step, dst_base):
    base = core.side_base(step)
    for ext in (".parts.json", ".intent.md", ".motion.json"):
        src = base + ext
        if not os.path.exists(src):
            src = core.variant_base(base) + ext
        if os.path.exists(src):
            shutil.copyfile(src, dst_base + ext)


def _translate(shape, v):
    import cadquery as cq
    return cq.Shape.cast(shape).translate(cq.Vector(*v)).wrapped


def _box(lo, hi):
    import cadquery as cq
    return cq.Solid.makeBox(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2], cq.Vector(*lo)).wrapped


def plan(step, f, contracts, holes, classes, per=3):
    """[(class, part, groups -> groups)] the mutations that make sense in this model."""
    S = f["solids"]
    from .checks import _slender
    from . import honest, use
    fast = {o for o, c in contracts.items() if c.get("role") == "fastener"}
    out = []
    by_owner = {}
    for n, s in S.items():
        by_owner.setdefault(s["owner"], []).append(n)
    low = min(s["bbox"][0][2] for s in S.values()) if S else 0
    if "T6" in classes:
        k = 0
        from . import contract
        joined = {frozenset(p) for p in honest.fastened_pairs(f) | contract.held_pairs(contracts)}
        for e in f["edges"]:
            if e["kind"] != "touch" or k >= per:
                continue
            a, b = S[e["a"]], S[e["b"]]
            if frozenset((a["owner"], b["owner"])) not in joined:
                continue     # a gap is a fault only between parts meant to sit on each other
            if a["bbox"][0][2] <= low + 1.0:
                a, b = b, a      # never move what stands on the ground: move the other one
            if a["bbox"][0][2] <= low + 1.0 or a["owner"] == b["owner"] or {a["owner"], b["owner"]} & fast \
                    or contracts.get(a["owner"], {}).get("motion") or contracts.get(b["owner"], {}).get("motion"):
                continue     # a gap to a moving part is its running clearance, not a fault
            A, B = a["bbox"], b["bbox"]
            for ax in range(3):
                for sgn, ok in ((1, abs(A[0][ax] - B[1][ax]) < 0.05), (-1, abs(A[1][ax] - B[0][ax]) < 0.05)):
                    if ok:
                        o = [i for i in range(3) if i != ax]
                        if all(min(A[1][i], B[1][i]) - max(A[0][i], B[0][i]) > 5 for i in o):
                            v = [0, 0, 0]
                            v[ax] = 2.0 * sgn
                            out.append(("T6", a["owner"], lambda g, p=a["owner"], v=v:
                                        {**g, p: [_translate(s, v) for s in g[p]]}))
                            k += 1
                            break
                else:
                    continue
                break
    if "T1" in classes and fast:
        done = 0
        grounded = {o for o, sols in by_owner.items() if min(S[n]["bbox"][0][2] for n in sols) <= low + 1.0}
        for o in sorted(contracts):
            if o in fast or o in grounded or done >= per or contracts[o].get("motion"):
                continue
            fs = [x for x in fast if any((S[e["a"]]["owner"], S[e["b"]]["owner"]) in ((o, x), (x, o))
                                         for e in f["edges"] if e["kind"] in ("touch", "overlap"))]
            if fs and set(fs) != fast:   # removing the last fasteners makes a simplified model, not a fault
                out.append(("T1", o, lambda g, fs=tuple(fs): {k: v for k, v in g.items() if k not in fs}))
                done += 1
    if "E" in classes and holes:
        done = 0
        for h in holes:
            car = {S[c]["owner"] for c in h["carriers"] if c in S and _slender(S[c])} - fast
            if len(car) == 1 and done < per:
                c = car.pop()
                out.append(("E", h["owner"], lambda g, c=c: {k: v for k, v in g.items() if k != c}))
                done += 1
    if "T5" in classes:
        import re
        from .craft import _standard
        fam = {}
        for o in by_owner:
            if not _standard(S[by_owner[o][0]]):     # bought parts are never cut: no sliver to seed
                fam.setdefault(re.sub(r"\d+", "#", o), []).append(o)
        done = 0
        for stem, mem in fam.items():
            if len(mem) < 3 or "#" not in stem or done >= per:
                continue
            last = max(mem, key=lambda o: S[by_owner[o][0]]["com"])
            b = S[by_owner[last][0]]["bbox"]
            size = [b[1][i] - b[0][i] for i in range(3)]
            cs = [S[by_owner[o][0]]["com"] for o in mem]
            ax = max(range(3), key=lambda i: max(c[i] for c in cs) - min(c[i] for c in cs))
            lo, hi = list(b[0]), list(b[1])
            lo[ax], hi[ax] = b[1][ax], b[1][ax] + 0.1 * size[ax]
            name = stem.replace("#", "99")     # stays in the family: BOARD_# -> BOARD_99, A_#_# -> A_99_99
            out.append(("T5", name, lambda g, n=name, lo=lo, hi=hi: {**g, n: [_box(lo, hi)]}))
            done += 1
    if "T7" in classes:
        done = 0
        for o, c in contracts.items():
            if not c.get("needs") or done >= per:
                continue
            nb = {S[x]["owner"] for n in by_owner.get(o, []) for e in f["edges"] if e["kind"] in ("touch", "overlap")
                  and n in (e["a"], e["b"]) for x in (e["a"], e["b"]) if S[x]["owner"] != o}
            lines = [x for x in nb if str(contracts.get(x, {}).get("medium", "")).lower() in
                     {str(m).lower() for m in c["needs"]} or honest.system_of(S[by_owner[x][0]]).lower() in
                     {str(m).lower() for m in c["needs"]}]
            if lines:
                out.append(("T7", o, lambda g, ls=tuple(lines): {k: v for k, v in g.items() if k not in ls}))
                done += 1
    if "T8" in classes:
        done = 0
        for j in use.joints(step):
            if j.get("type") != "prismatic" or done >= per or (j.get("max", 0) - j.get("min", 0)) < 20:
                continue
            bbs = [S[p]["bbox"] for p in j["parts"] if p in S]
            if not bbs:
                continue
            lo = [min(b[0][i] for b in bbs) for i in range(3)]
            hi = [max(b[1][i] for b in bbs) for i in range(3)]
            ax = [abs(x) for x in j["axis"]]
            k = max(range(3), key=lambda i: ax[i])
            # obstacles on both sides at a quarter of the required travel: what is left is half of it
            c = contracts.get(j["name"], {})
            st = float(c.get("stroke", use.SLIDE_SHARE))
            need = st * (hi[k] - lo[k]) if st <= 1 else st
            gap = max(1.0, need / 4)
            b1, b2 = (list(lo), list(hi)), (list(lo), list(hi))
            b1[0][k], b1[1][k] = hi[k] + gap, hi[k] + gap + 20
            b2[0][k], b2[1][k] = lo[k] - gap - 20, lo[k] - gap
            out.append(("T8", j["name"], lambda g, b1=b1, b2=b2: {**g, "MUTANT_STOP_A": [_box(*b1)],
                                                                   "MUTANT_STOP_B": [_box(*b2)]}))
            done += 1
    return out


def run(step, classes=("T1", "T5", "T6", "E", "T7", "T8"), per=3):
    from . import contract, graph, honest, inspector, intent as intent_mod
    it = intent_mod.read(step)
    f = graph.facts(step, near=graph.NEAR, up=it.get("up"))
    C = contract.effective(step, f)
    try:
        holes = honest.registry(step, f)
    except Exception:   # noqa: BLE001
        holes = []
    base = inspector.run(step, level=1)
    before = {(k, p) for x in base["findings"] for k in [x["kind"]] for p in x["parts"]}
    muts = plan(step, f, C, holes, set(classes), per)
    groups = _groups(step)
    res = []
    home0 = os.environ.get("CAD4AI_HOME")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")
        try:
            for i, (cls, part, fn) in enumerate(muts):
                from .. import native
                b = os.path.join(tmp, f"mut{i}")
                try:
                    folder = native.save(_assy(fn(groups)), b + ".cad4ai")
                    _copy_side(step, b)
                    if cls == "T8" or os.path.exists(b + ".motion.json"):
                        from .. import motion
                        motion.generate(folder, force=True)
                    r = inspector.run(folder, level=1)
                    hit = [x for x in r["findings"] if x["kind"] in EXPECT[cls] and part in x["parts"]
                           and (x["kind"], part) not in before]
                    res.append({"class": cls, "part": part, "caught": bool(hit),
                                "by": hit[0]["kind"] if hit else "", "cause": hit[0]["cause"][:120] if hit else ""})
                except Exception as e:  # noqa: BLE001
                    res.append({"class": cls, "part": part, "caught": False, "error": f"{type(e).__name__}: {e}"})
        finally:
            if home0 is None:
                os.environ.pop("CAD4AI_HOME", None)
            else:
                os.environ["CAD4AI_HOME"] = home0
    by = {}
    for r in res:
        by.setdefault(r["class"], [0, 0])
        by[r["class"]][1] += 1
        by[r["class"]][0] += r["caught"]
    n = len(res)
    return {"ok": True, "mutations": n, "caught": sum(r["caught"] for r in res),
            "catch_rate": round(sum(r["caught"] for r in res) / n, 2) if n else None,
            "by_class": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by.items())},
            "missed": [r for r in res if not r["caught"]], "results": res,
            "not_applicable": sorted(set(classes) - {r["class"] for r in res})}


def text(r):
    return json.dumps({k: r[k] for k in ("mutations", "caught", "catch_rate", "by_class", "not_applicable")})
