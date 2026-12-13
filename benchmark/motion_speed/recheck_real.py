"""Joints of real models with the current motion.py, compared number for number with an earlier dump.

    python benchmark/motion_speed/recheck_real.py dump  out.json [--plugin DIR]   # cold build of each model
    python benchmark/motion_speed/recheck_real.py cmp   before.json after.json

build() only: nothing is written beside the models (generate() would rewrite their motion.json). The joint cache goes
to a scratch folder, so the person's own cache stays as it was. Missing models are skipped.
"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.join(os.path.expanduser("~"), "Documents", "CAD4Ai")
# more models of your own (a big building, a machine): CAD4AI_MOTION_RECHECK=<a.cad4ai>;<b.cad4ai>
MODELS = [p for p in os.environ.get("CAD4AI_MOTION_RECHECK", "").split(";") if p] + [
          os.path.join(ROOT, "benchmark", "frezka-project", "model", "frezka.cad4ai"),
          os.path.join(ROOT, "examples", "klikovka", "klikovka.cad4ai"),
          os.path.join(ROOT, "examples", "form_ovladac", "ovladac.cad4ai")]


def dump(out, plugin):
    sys.path.insert(0, os.path.join(plugin, "viewer"))
    from cadtools import core, motion as M
    core.CACHE = tempfile.mkdtemp(prefix="motion_recheck_")   # cold, and the person's cache is not touched
    res = {}
    for m in MODELS:
        if not os.path.isdir(m):
            print("skip (missing):", m)
            continue
        core._LOADED.clear()
        t = time.perf_counter()
        joints, notes = M.build(m)
        dt = time.perf_counter() - t
        res[os.path.basename(m)] = {"joints": joints, "notes": notes, "s": round(dt, 2)}
        print(f"{os.path.basename(m)}: {len(joints)} joints, {dt:.1f} s", flush=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, default=float)


def _num_diff(a, b, path, out, tol=1e-6):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k == "note":
                if a.get(k) != b.get(k):
                    out.append(f"{path}.note: {a.get(k)!r} -> {b.get(k)!r}")
                continue
            _num_diff(a.get(k), b.get(k), f"{path}.{k}", out, tol)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            _num_diff(x, y, f"{path}[{i}]", out, tol)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if abs(a - b) > tol:
            out.append(f"{path}: {a} -> {b}")
    elif a != b:
        out.append(f"{path}: {a!r} -> {b!r}")


def cmp(before, after):
    A, B = (json.load(open(p, encoding="utf-8")) for p in (before, after))
    bad = 0
    for m in sorted(set(A) | set(B)):
        if m not in A or m not in B:
            print(f"{m}: only in one dump")
            continue
        ja = {j["name"]: j for j in A[m]["joints"]}
        jb = {j["name"]: j for j in B[m]["joints"]}
        out = []
        _num_diff(ja, jb, "", out)
        if sorted(A[m]["notes"]) != sorted(B[m]["notes"]):
            na, nb = set(A[m]["notes"]), set(B[m]["notes"])
            out += [f"note - {n}" for n in sorted(na - nb)] + [f"note + {n}" for n in sorted(nb - na)]
        print(f"{m}: {len(ja)} joints, {A[m]['s']} s -> {B[m]['s']} s, " + ("IDENTICAL" if not out else f"{len(out)} differences"))
        for line in out[:60]:
            print("   ", line)
        bad += bool(out)
    return bad


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        plugin = sys.argv[sys.argv.index("--plugin") + 1] if "--plugin" in sys.argv else \
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        dump(sys.argv[2], plugin)
    else:
        sys.exit(1 if cmp(sys.argv[2], sys.argv[3]) else 0)
