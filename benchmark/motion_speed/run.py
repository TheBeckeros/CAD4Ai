"""Speed and correctness of cadtools.motion.build on the scenario models (scenarios.py).

    python benchmark/motion_speed/run.py --label R0 [names...] [--no-profile] [--no-changes]

Per scenario:
  cold    build with this model's joint cache removed (the real path: worker processes for many joints)
  warm    the same model again (a new process would read the model again: the loaded model is dropped)
  far     one part far from every mover moved by 10 mm (models re-exported, not timed), then built
  near    a part inside a sweep moved (the first door's stop), built, its new answer checked
  1p      cold again in this process only (CAD4AI_MOTION_WORKER=1) with timers around the slow functions: cProfile
          does not see the time spent in OCP calls; the timers are inclusive (a _free holds its _common calls)
  ok      every joint against the known answer (axis, origin line, min / max within tol, carried parts, parent,
          drive, wrap); failures are listed under the table

Results: results/<label>.csv, results/<label>.md (the cache of the scenario models only is cleared; the person's
own models keep theirs).
"""
import csv
import hashlib
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scenarios as S  # noqa: E402  (puts viewer/ on the path)
from cadtools import core, motion as M  # noqa: E402

RESULTS = os.path.join(HERE, "results")


def cache_file(path):
    return os.path.join(core.CACHE, "motion",
                        hashlib.sha1(os.path.abspath(core.side_base(path)).lower().encode()).hexdigest()[:20] + ".json")


def timed_build(path, cold=False):
    if cold:
        try:
            os.remove(cache_file(path))
        except OSError:
            pass
    core._LOADED.clear()
    t = time.perf_counter()
    joints, notes = M.build(path)
    return time.perf_counter() - t, joints, notes


# ---------------------------------------------------------------- correctness
def check(joints, answer):
    js = {j["name"]: j for j in joints}
    bad = []
    for name, a in answer["joints"].items():
        j = js.get(name)
        if j is None:
            bad.append(f"{name}: no joint (got {sorted(js)})")
            continue
        if j["type"] != a["type"]:
            bad.append(f"{name}: type {j['type']} != {a['type']}")
            continue
        lo, hi = j.get("min"), j.get("max")
        if "axis" in j:
            ja, aa = np.array(j["axis"], float), np.array(a["axis"], float)
            d = float(np.dot(ja / np.linalg.norm(ja), aa / np.linalg.norm(aa)))
            if not a.get("signed", True) and d < 0:
                d, lo, hi = -d, -hi, -lo
            if d < 1 - 1e-3:
                bad.append(f"{name}: axis {np.round(ja, 4).tolist()} != {np.round(aa, 4).tolist()}")
                continue
            if a["type"] == "revolute" and "origin" in a:
                off = np.cross(np.array(j["origin"], float) - a["origin"], aa / np.linalg.norm(aa))
                if np.linalg.norm(off) > 0.1:
                    bad.append(f"{name}: origin {j['origin']} is {np.linalg.norm(off):.3f} mm off the axis line")
        if "stroke" in a:
            if abs((hi - lo) - a["stroke"]) > a["tol"]:
                bad.append(f"{name}: stroke {hi - lo:.3f} != {a['stroke']}")
        elif lo is not None:
            if abs(lo - a["min"]) > a["tol"] or abs(hi - a["max"]) > a["tol"]:
                bad.append(f"{name}: range {lo:g}..{hi:g} != {a['min']:g}..{a['max']:g} (tol {a['tol']:g}; {a['why']})")
        if "parts" in a and sorted(j["parts"]) != sorted(a["parts"]):
            bad.append(f"{name}: parts {sorted(j['parts'])} != {sorted(a['parts'])}")
        if "parent" in a and j.get("parent") != a["parent"]:
            bad.append(f"{name}: parent {j.get('parent')} != {a['parent']}")
        if "drive" in a:
            dr = j.get("drive") or {}
            if dr.get("joint") != a["drive"]["joint"] or abs(dr.get("ratio", 0) - a["drive"]["ratio"]) > 1e-9:
                bad.append(f"{name}: drive {dr} != {a['drive']}")
        if "wrap" in a and bool(j.get("wrap")) != a["wrap"]:
            bad.append(f"{name}: wrap {bool(j.get('wrap'))} != {a['wrap']}")
    return bad


def answer_of(name):
    with open(os.path.join(S.MODELS, name + ".answer.json"), encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- timers
class Timers:
    WRAP = [(M, "_common"), (M, "_free"), (M, "_moved"), (M, "_vol"), (M, "_carry_inferred"), (M, "_closed_score"),
            (M, "_pin_axis"), (M, "_on_axis"), (M, "_own_axis"), (M, "specs"), (core, "bbox"), (core, "load"),
            (M._Scene, "__init__"), (M._Scene, "hits"), (M._Scene, "hits_at"), (M._Geo, "cyl"), (M._JointCache, "key"),
            (M, "_parallel")]
    LABEL = {"__init__": "_Scene", "hits": "Scene.hits", "hits_at": "Scene.hits_at", "cyl": "Geo.cyl",
             "key": "cache.key", "bbox": "core.bbox", "load": "core.load"}

    def __init__(self):
        self.t, self.saved = {}, []

    def __enter__(self):
        for obj, attr in self.WRAP:
            f = getattr(obj, attr, None)
            if f is None:   # a function an older or newer motion.py does not have
                continue
            lab = self.LABEL.get(attr, attr)
            self.saved.append((obj, attr, f))
            setattr(obj, attr, self._wrap(f, lab))
        return self

    def _wrap(self, f, lab):
        rec = self.t.setdefault(lab, [0, 0.0])

        def w(*a, **k):
            t0 = time.perf_counter()
            try:
                return f(*a, **k)
            finally:
                rec[0] += 1
                rec[1] += time.perf_counter() - t0
        return w

    def __exit__(self, *exc):
        for obj, attr, f in reversed(self.saved):
            setattr(obj, attr, f)


COLS = ["_common", "_free", "Scene.hits", "Scene.hits_at", "_parallel", "_Scene", "_moved", "core.bbox", "_carry_inferred", "core.load", "Geo.cyl",
        "_closed_score", "cache.key"]


def run_one(name, profile=True, changes=True):
    row = {"scenario": name}
    path = S.build(name)
    t, joints, notes = timed_build(path, cold=True)
    row["solids"] = len(core.load(path))
    row["joints"] = len(joints)
    row["cold"] = t
    bad = check(joints, answer_of(name))
    row["warm"], j2, _ = timed_build(path)
    if json.dumps(j2, sort_keys=True, default=float) != json.dumps(joints, sort_keys=True, default=float):
        bad.append("warm build differs from cold")
    if changes and name in S.CHANGES:
        S.build(name, "far")
        row["far"], jf, _ = timed_build(path)
        if json.dumps(jf, sort_keys=True, default=float) != json.dumps(joints, sort_keys=True, default=float):
            bad.append("far change altered the joints")
        S.build(name, "near")
        row["near"], jn, _ = timed_build(path)
        bad += ["near: " + b for b in check(jn, answer_of(name))]
        S.build(name)
    if profile:
        os.environ["CAD4AI_MOTION_WORKER"] = "1"
        try:
            with Timers() as tm:
                row["1p"], j1, _ = timed_build(path, cold=True)
        finally:
            os.environ.pop("CAD4AI_MOTION_WORKER", None)
        if json.dumps(j1, sort_keys=True, default=float) != json.dumps(joints, sort_keys=True, default=float):
            bad.append("one-process build differs from the parallel one")
        for k, (n, s) in tm.t.items():
            row[k] = s
            row[k + "#"] = n
    row["ok"] = "ok" if not bad else f"FAIL {len(bad)}"
    row["fails"] = bad
    return row


def write(rows, label):
    os.makedirs(RESULTS, exist_ok=True)
    keys = ["scenario", "solids", "joints", "cold", "warm", "far", "near", "1p"] + \
        [c for col in COLS for c in (col, col + "#")] + ["ok"]
    with open(os.path.join(RESULTS, label + ".csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})

    def f(v):
        return "" if v is None else f"{v:.2f}" if isinstance(v, float) else str(v)
    head = ["scenario", "solids", "joints", "cold s", "warm s", "far s", "near s", "1p s", "_common s (n)", "_free s",
            "_moved s", "core.bbox s", "_Scene s", "_carry s", "ok"]
    lines = [f"# motion speed: {label}", "", f"commit {os.popen('git rev-parse --short HEAD').read().strip()}, "
             f"{time.strftime('%Y-%m-%d %H:%M')}, workers {M.WORKERS}", "",
             "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    tot = {k: 0.0 for k in ("cold", "warm", "far", "near", "1p")}
    for r in rows:
        for k in tot:
            tot[k] += r.get(k) or 0.0
        lines.append("| " + " | ".join([r["scenario"], f(r.get("solids")), f(r.get("joints")), f(r.get("cold")),
                                         f(r.get("warm")), f(r.get("far")), f(r.get("near")), f(r.get("1p")),
                                         f"{f(r.get('_common'))} ({r.get('_common#', '')})", f(r.get("_free")),
                                         f(r.get("_moved")), f(r.get("core.bbox")), f(r.get("_Scene")),
                                         f(r.get("_carry_inferred")), r["ok"]]) + " |")
    lines.append("| **total** | | | " + " | ".join(f"**{tot[k]:.2f}**" for k in tot) + " | | | | | | | |")
    fails = [(r["scenario"], b) for r in rows for b in r["fails"]]
    if fails:
        lines += ["", "## failures", ""] + [f"- {s}: {b}" for s, b in fails]
    with open(os.path.join(RESULTS, label + ".md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    args = sys.argv[1:]
    label = args[args.index("--label") + 1] if "--label" in args else time.strftime("run-%Y%m%d-%H%M")
    names = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--label")] \
        or list(S.SCENARIOS)
    rows = []
    for n in names:
        t = time.perf_counter()
        try:
            rows.append(run_one(n, profile="--no-profile" not in args, changes="--no-changes" not in args))
        except Exception as e:  # noqa: BLE001 - one broken scenario must not hide the others
            import traceback
            traceback.print_exc()
            rows.append({"scenario": n, "ok": "ERROR", "fails": [f"{type(e).__name__}: {e}"]})
        print(f"[{n}] {rows[-1]['ok']} ({time.perf_counter() - t:.0f} s)", flush=True)
    write(rows, label)
