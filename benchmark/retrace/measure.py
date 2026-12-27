"""How many parts does `cad4ai retrace` give back as the same solid, and how many of the sizes it found can be changed?
Run: python benchmark/retrace/measure.py [MODEL.cad4ai | X.step | folder ...] [--limit 60] [--all]
Without a name: the models in examples/. Each different single solid once, about a minute; `--all` lists the good ones too."""
import argparse
import glob
import multiprocessing as mp
import os
import sys
import time

os.environ.update(CAD4AI_NOCACHE="1", CAD4AI_LIVE="0", CAD4AI_ASIDE="0")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "viewer"))


def one(job):
    import warnings
    warnings.filterwarnings("ignore")
    from cadtools import retrace
    retrace.BUDGET = 14
    folder, h, name = job
    t = time.time()
    try:
        r = retrace._job((folder, h, "", None))
    except Exception as e:  # noqa: BLE001
        r = {"why": f"{type(e).__name__}: {e}"}
    return name, r, time.time() - t


def jobs(paths):
    from cadtools import native
    seen = set()
    for p in paths:
        folder = native.folder_of(p) if native.is_native(p) else native.from_step(p)
        man = native.read_manifest(folder)
        for i in man["instances"]:
            if i["shape"] not in seen and man["shapes"][i["shape"]]["solids"] == 1:
                seen.add(i["shape"])
                yield folder, i["shape"], f"{os.path.basename(p)[:18]}: {i['name']}"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("models", nargs="*")
    a.add_argument("--limit", type=float, default=60)
    a.add_argument("--all", action="store_true")
    a = a.parse_args()
    paths = []
    for m in a.models or [os.path.join(ROOT, "examples", "*", "*.cad4ai")]:
        for p in glob.glob(m):
            paths += [p] if p.lower().endswith((".cad4ai", ".step", ".stp")) else [f for f in glob.glob(os.path.join(glob.escape(p), "*")) if f.lower().endswith((".cad4ai", ".step", ".stp"))]
    todo, end, rows = list(jobs(paths)), time.time() + a.limit, []
    with mp.Pool(max(1, min(6, (os.cpu_count() or 4) - 2))) as pool:
        for j, r in [(j, pool.apply_async(one, (j,))) for j in todo]:
            try:
                rows.append(r.get(max(.05, end - time.time())))
            except mp.TimeoutError:
                pass
        pool.terminate()
    same = [r for _, r, _ in rows if r.get("off", 1) < 1e-3]
    n = sum(len(r["params"]) for r in same)
    print(f"{len(todo)} different parts, {len(rows)} read in {a.limit:.0f} s: {len(same)} the same solid, {sum(r.get('off', 1) < 1e-2 for _, r, _ in rows)} within 1 %; "
          f"{n - sum(len(r['stiff']) for r in same)} of {n} sizes can be changed by 5 %")
    for name, r, t in rows:
        if a.all or r.get("off", 1) >= 1e-3:
            print(f"  {name}: " + (f"off {r['off']:.2%}" if "off" in r else r.get("why", "")[:120]) + f", {t:.1f} s" + (f", {r['left'][0][:110]}" if r.get("left") else ""))


if __name__ == "__main__":
    main()
