"""Is a fast rebuild the same model as a full build?  python same.py SCRIPT FILE OLD NEW [--exact] [--env NAME=VALUE ...]

The folder of SCRIPT is copied twice (nothing of the original is written). Copy "fast": built as it is, then OLD is replaced by NEW
in FILE and it is built again, the way a person's change is. Copy "full": the changed script, built with nothing remembered
(CAD4AI_NOCACHE=1; with --exact as before 3.38: operations remembered, no waiting shapes, CAD4AI_LATER=0: quick, and the very
same shape files are expected). Compared: the parts in their order, names, assemblies, placement, colours, coloured faces, threads,
solids, faces, volumes, areas, centres, boxes; origin and library records (.build.json), .parts.json, what the script printed; and that
every shape file is what its name says. Exit code 1 with any difference. Several can run at the same time: each has its own copies."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
VIEWER = os.path.join(os.path.dirname(os.path.dirname(HERE)), "viewer")
BASE = os.path.join(tempfile.gettempdir(), "cad4ai-speed")
TOL = 1e-5     # relative


def build(folder, script, env):
    t = time.time()
    r = subprocess.run([sys.executable, "-B", os.path.join(folder, script)], cwd=folder, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(f"{folder}: {r.stderr[-1500:]}")
    print(f"  {os.path.basename(folder)}: {time.time() - t:.1f} s", flush=True)
    out = re.sub(r"\[ *[\d.]+ s\]", "[t]", r.stdout + r.stderr)
    return out.replace(folder, "").splitlines()


def models(folder):
    return sorted(f for f in os.listdir(folder) if f.endswith(".cad4ai"))


def close(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= TOL * max(1.0, abs(a), abs(b))
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
    return a == b


def side(folder, model, ext):
    for base in (model[:-7], model[:-7].split("@")[0]):
        p = os.path.join(folder, base + ext)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
    return None


def compare(fast, full, exact):
    bad = []
    if models(fast) != models(full):
        return [f"models {models(fast)} x {models(full)}"]
    for m in models(fast):
        a, b = (json.load(open(os.path.join(d, m, "manifest.json"), encoding="utf-8")) for d in (fast, full))
        A, B = a["instances"], b["instances"]
        print(f"  {m}: {len(A)} x {len(B)} parts, {len(a['shapes'])} x {len(b['shapes'])} shapes, "
              f"{len(set(a['shapes']) & set(b['shapes']))} shape files the same")
        if [i["name"] for i in A] != [i["name"] for i in B]:
            bad.append(f"{m}: other parts or another order: {sorted({i['name'] for i in A} ^ {i['name'] for i in B})[:10]}")
            continue
        for x, y in zip(A, B):
            sx, sy = a["shapes"][x["shape"]], b["shapes"][y["shape"]]
            keys = ["path", "m", "color"] + (["shape", "face_colors"] if exact else [])
            bad += [f"{x['name']}.{k}: {x.get(k)} x {y.get(k)}" for k in keys if not close(x.get(k), y.get(k))]
            # face numbers follow the kernel's threads: compared one by one only when the shapes are the same files
            same = x["shape"] == y["shape"]
            bad += [f"{x['name']}.{k}: {sx.get(k)} x {sy.get(k)}" for k in ("solids", "faces", "vol", "area", "com", "bbox") if not close(sx.get(k), sy.get(k))]
            for k in ("face_colors", "threads"):
                u, v = sx.get(k) or {}, sy.get(k) or {}
                if not (close(u, v) if same else sorted(map(str, u.values())) == sorted(map(str, v.values()))):
                    bad.append(f"{x['name']}.{k}: {u} x {v}")
        for ext in (".build.json", ".parts.json"):
            if side(fast, m, ext) != side(full, m, ext) and not close(side(fast, m, ext), side(full, m, ext)):
                bad.append(f"{m}: {ext} differs")
        odd = {}     # the text of a shape depends on which faces it shares: the name is the digest of its first writing
        for d, man in ((fast, a), (full, b)):
            for h in man["shapes"]:
                with open(os.path.join(d, m, "shapes", h + ".brep"), "rb") as f:
                    if hashlib.sha1(f.read()).hexdigest()[:16] != h:
                        odd.setdefault(d, set()).add(h)
        print(f"  shape files whose text is not the one they are named after: fast {len(odd.get(fast, ()))}, full {len(odd.get(full, ()))}")
        bad += measured(os.path.join(fast, m), a, sorted(odd.get(fast, ())))
    return bad


def measured(folder, man, hashes):
    """Those files read and measured anew: the manifest must say the same."""
    code = """import json, sys
from cadtools import core, native
out = {}
for h in json.load(sys.stdin):
    s = native._read_shape(sys.argv[1], h)
    out[h] = native._shape_entry(s, native._face_map(s))
print(json.dumps(out))"""
    r = subprocess.run([sys.executable, "-B", "-c", code, folder], cwd=VIEWER, input=json.dumps(hashes), capture_output=True, text=True, check=True)
    got = json.loads(r.stdout.splitlines()[-1])
    return [f"shapes/{h}.brep: {k} {got[h][k]} x {man['shapes'][h][k]}" for h in hashes for k in got[h]
            if not (close(got[h][k], man["shapes"][h][k]) if k in ("solids", "faces", "vol", "area") else
                    all(abs(x - y) < 0.01 for x, y in zip(got[h][k], man["shapes"][h][k])))]


def same_mesh(p, q):
    """The same faces, points, normals and number of triangles. (The mesh of a build is made from its own shape, the server's from the
    text: 44 of 3546 meshes of the house then divide some faces along other diagonals, in 3.40 too.)"""
    a, b = open(p, "rb").read(), open(q, "rb").read()
    if a == b:
        return True
    import numpy as np
    sys.path.insert(0, VIEWER)
    from cadtools import native
    A, B = native._read_local_mesh(a), native._read_local_mesh(b)
    return len(A) == len(B) and all(x[0] == y[0] and np.allclose(x[1], y[1], atol=1e-4)
                                    and np.allclose(x[2], y[2], atol=1e-4) for x, y in zip(A, B))


def main():
    args = sys.argv[1:]
    exact = "--exact" in args
    extra = dict(a.split("=", 1) for a in args[args.index("--env") + 1:]) if "--env" in args else {}
    script, file, old, new = [a for a in (args[:args.index("--env")] if "--env" in args else args) if a != "--exact"]
    src, name = os.path.split(os.path.abspath(script))
    env = {**os.environ, "USERPROFILE": BASE, "HOME": BASE, "CAD4AI_HOME": os.path.join(BASE, ".CAD4Ai"), "CAD4AI_WARM": "0", "CAD4AI_LIVE": "0",
           "CAD4AI_SC_SERVE": "0", "CAD4AI_SC_SYNC": "0", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", **extra}
    os.makedirs(env["CAD4AI_HOME"], exist_ok=True)
    subprocess.run([sys.executable, "-B", "-c", "from cadtools import install; install.sync()"], cwd=VIEWER, env=env, check=True)
    tmp = tempfile.mkdtemp(prefix="same-")
    fast, full = os.path.join(tmp, "fast", "model"), os.path.join(tmp, "full", "model")
    skip = shutil.ignore_patterns("*.cad4ai", "*_sc", "zaloha", "__pycache__", "*.build.json")
    for d in (fast, full):
        shutil.copytree(src, d, ignore=skip)

    def change(d):
        p = os.path.join(d, file)
        with open(p, encoding="utf-8", newline="") as f:
            s = f.read()
        if s.count(old) != 1:
            sys.exit(f"{file}: {s.count(old)} times {old!r}")
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(s.replace(old, new))

    warm = {**env, "CAD4AI_WARM": "1"}

    def meshes(d):
        """The model as somebody looks at it: with the meshes the page asks for."""
        code = "import sys; from cadtools import native; [native.pack(p) for p in sys.argv[1:]]"
        subprocess.run([sys.executable, "-B", "-c", code, *[os.path.join(d, m) for m in models(d)]], cwd=VIEWER, env=env, check=True)

    def run_fast():     # the way of a real change: on screen, in the warm process, with its helpers
        for _ in range(3):      # (one that took more than warm.MAX_S does not go to the warm process the next time)
            t = time.time()
            build(fast, name, warm)
            if time.time() - t < 30:
                break
        meshes(fast)
        time.sleep(8)   # the warm process and its helpers get ready
        change(fast)
        out = build(fast, name, warm)
        code = "import json, sys; from cadtools import timeline; print(json.dumps([(r['warm'], r.get('aside')) for r in (timeline.read(p, 1)[-1] for p in sys.argv[1:])]))"
        r = subprocess.run([sys.executable, "-B", "-c", code, *[os.path.join(fast, m) for m in models(fast)]], cwd=VIEWER, env=env, capture_output=True, text=True)
        print("  fast: [in the warm process, shapes from its helpers]:", r.stdout.strip() or r.stderr[-300:], flush=True)
        return out

    def run_full():
        change(full)
        return build(full, name, {**env, **({"CAD4AI_LATER": "0"} if exact else {"CAD4AI_NOCACHE": "1"})})
    try:
        with ThreadPoolExecutor(1 if exact else 2) as ex:    # exact: both share the store, and two computing the same new cut at once number it differently
            a, b = ex.submit(run_fast), ex.submit(run_full)
            a, b = a.result(), b.result()
        bad = compare(fast, full, exact)
        meshes(full)
        for m in models(full):
            u, v = (os.path.join(d, m, "mesh") for d in (fast, full))
            both = [f for f in os.listdir(v) if os.path.isfile(os.path.join(u, f))]
            print(f"  {m}: {len(both)} meshes of {len(os.listdir(v))} made on both sides")
            bad += [f"mesh {f} differs" for f in both if not same_mesh(os.path.join(u, f), os.path.join(v, f))]
        bad += [f"printed: {x!r} x {y!r}" for x, y in zip(a, b) if x != y] + ([f"printed {len(a)} x {len(b)} lines"] if len(a) != len(b) else [])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"{name} {file}: {old!r} -> {new!r}: " + (f"{len(bad)} DIFFERENCES" if bad else "the same model"))
    for x in bad[:25]:
        print("   ", x[:300])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
