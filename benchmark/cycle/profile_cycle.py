"""Profile one edit cycle on the frezka benchmark: change the strap clamp, rebuild, run the post-export checks.

    python benchmark/cycle/profile_cycle.py  # outputs to CAD4AI_PROF_OUT or %TEMP%/cad4ai_prof
    python benchmark/frezka-project/model/bench.py --cycle --out <dir>

Phases: script (import / build / apply_colors / export), then `cad4ai after` (what the hook runs), `collide` alone.
Three builds: base, base again (nothing changed: every cache must hit), clamp 70 -> 80 mm (one part changed).
Tokens: size / 4 of the files Claude would read to edit the clamp. Outputs and the default cache go to
the run directory. Set CAD4AI_STEP=1 to measure a STEP baseline with the selected CAD4Ai code."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

try:
    sys.stdout.reconfigure(encoding="utf-8")   # the first run died on cp1250 printing an arrow
except Exception:  # noqa: BLE001
    pass
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MODEL = os.path.join(REPO, "benchmark", "frezka-project", "model")
CLI = os.path.join(REPO, "viewer", "cad4ai.py")
OUT = os.environ.get("CAD4AI_PROF_OUT") or os.path.join(tempfile.gettempdir(), "cad4ai_prof")
READ = ["frezka.py", "fz_parts.py", "fz_common.py", "fz_chain.py", "frezka.parts.json", "frezka.motion.json",
        "frezka.context.md"]


def _source():
    src = open(os.path.join(MODEL, "frezka.py"), encoding="utf-8").read()
    src = src.replace("HERE = os.path.dirname(os.path.abspath(__file__))", f"HERE = {MODEL!r}")
    # timing markers around the last phases
    src = src.replace("apply_colors(B.assy)\nB.assy.export(OUT)",
                      "import time as _t; _a=_t.perf_counter(); print('[T] build_done', _a-_T0, flush=True)\n"
                      "apply_colors(B.assy); _b=_t.perf_counter(); print('[T] colors', _b-_a, flush=True)\n"
                      "B.assy.export(OUT); print('[T] export', _t.perf_counter()-_b, flush=True)")
    src = "import time as _tt; _T0=_tt.perf_counter()\n" + src
    return src.replace("import fz_parts as P", "print('[T] imports', _tt.perf_counter()-_T0, flush=True)\n"
                       "import fz_parts as P", 1)


def _variant(src, out, tag, strap_len):
    s = src.replace("s = box(-35, 35, -11, 11, 0, 12)", f"s = box(-{strap_len}, {strap_len}, -11, 11, 0, 12)")
    p = os.path.join(out, f"frezka_{tag}.py")
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)
    return p


def run(cmd, env, cwd, log_name, timeout=3600):
    t = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=env, cwd=cwd, timeout=timeout)
    elapsed = time.perf_counter() - t
    log = os.path.join(cwd, log_name + ".log")
    with open(log, "w", encoding="utf-8") as f:
        f.write(r.stdout)
        if r.stderr:
            f.write("\n--- stderr ---\n" + r.stderr)
    if r.returncode:
        raise RuntimeError(f"{log_name} failed ({r.returncode}), see {log}\n{(r.stderr or r.stdout)[-1500:]}")
    return elapsed, r.stdout


# `cad4ai after` through the warm check process, as the hook runs it (waits for the process on the first call)
WARM_AFTER = """
import sys, os, time
sys.path.insert(0, sys.argv[1])
import checkd
r, t = checkd.call(["after", sys.argv[2]]), time.time()
while r is None and time.time() - t < 120:
    time.sleep(0.5)
    r = checkd.call(["after", sys.argv[2]]) if os.path.isfile(checkd.INFO) else None
print(r[1] if r else "no warm process")
"""


def build_command(cli, script):
    # The model and its helpers prepend the installed library path. Pin this benchmark to the selected CLI.
    bootstrap = ("import runpy, sys; sys.path.insert(0, sys.argv[1]); import cadtools; "
                 "runpy.run_path(sys.argv[2], run_name='__main__')")
    return [sys.executable, "-B", "-c", bootstrap, os.path.dirname(cli), script]


def benchmark_env(out, stem):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", CAD4AI_HOOKS="0", PYTHONIOENCODING="utf-8")
    env["CAD4AI_HOME"] = os.path.abspath(env.get("CAD4AI_HOME") or os.path.join(out, "home"))
    env.pop("CAD4AI_OUT", None)
    env.pop("CAD4AI_NOCACHE", None)
    ext = ".step" if env.get("CAD4AI_STEP") == "1" else ".cad4ai"
    model = os.path.join(out, stem + ext)
    env["FREZKA_OUT"] = model
    return env, model


def version_file(model):
    return os.path.join(model, "manifest.json") if model.endswith(".cad4ai") else model


def write_stamp(model):
    try:
        return os.stat(version_file(model)).st_mtime_ns
    except FileNotFoundError:
        return None


def model_metrics(model):
    manifest_path = version_file(model)
    size = os.path.getsize(manifest_path)
    fmt = os.path.splitext(model)[1][1:]
    shapes = {}
    if fmt == "cad4ai":
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
        if manifest.get("format") != "cad4ai" or not manifest.get("instances"):
            raise ValueError(f"Invalid or empty native model: {model}")
        for part in manifest["shapes"]:
            st = os.stat(os.path.join(model, "shapes", part + ".brep"))
            size += st.st_size
            shapes[part] = st.st_mtime_ns
    return {"model_format": fmt, "model_MB": round(size / 1e6, 2)}, shapes


def json_result(stdout, tool):
    try:
        result = json.loads(stdout)
    except ValueError as e:
        raise ValueError(f"{tool} did not return JSON: {stdout[-300:]}") from e
    if result.get("ok") is False:
        raise RuntimeError(f"{tool} reported failure: {result.get('error') or result}")
    return result


def tokens():
    out = {}
    for n in READ:
        try:
            out[n] = round(os.path.getsize(os.path.join(MODEL, n)) / 4 / 1000, 1)   # k tokens
        except OSError:
            pass
    return out


def cycle(out=OUT, cli=CLI, say=print):
    out, cli = os.path.abspath(out), os.path.abspath(cli)
    os.makedirs(out, exist_ok=True)
    src = _source()
    env, model = benchmark_env(out, "frezka_prof")
    runs = []
    previous_shapes = model_metrics(model)[1] if write_stamp(model) is not None else {}
    for tag, L in (("base", 35), ("base2", 35), ("clamp", 40)):
        row = {"run": tag}
        before = write_stamp(model)
        dt, stdout = run(build_command(cli, _variant(src, out, tag, L)), env, out, tag + "-build")
        after = write_stamp(model)
        if after is None or before == after:
            raise RuntimeError(f"{tag}: build did not write {model}")
        metrics, shapes = model_metrics(model)
        row["build_s"] = round(dt, 1)
        row.update({k: round(float(v), 1) for k, v in re.findall(r"\[T\] (\w+) ([\d.eE+-]+)", stdout)})
        if shapes:
            row.update(shapes=len(shapes), shapes_written=sum(previous_shapes.get(h) != stamp for h, stamp in shapes.items()),
                       shapes_removed=len(previous_shapes.keys() - shapes.keys()))
        previous_shapes = shapes
        if os.environ.get("CAD4AI_BENCH_WARM") == "1":   # as the hook runs it: the warm check process (checkd.py)
            dt, stdout = run([sys.executable, "-B", "-c", WARM_AFTER, os.path.dirname(cli), model], env, out, tag + "-after")
        else:
            dt, stdout = run([sys.executable, cli, "after", model], env, out, tag + "-after")
        row["after_s"] = round(dt, 1)
        m = re.search(r"collisions: none \((\d+) pairs, (\d+) reused", stdout)
        if m:
            row["after_pairs"], row["after_reused"] = int(m.group(1)), int(m.group(2))
        dt, stdout = run([sys.executable, cli, "collide", model], env, out, tag + "-collide")
        row["collide_s"] = round(dt, 1)
        result = json_result(stdout, "collide")
        row["collide_pairs"], row["collide_reused"] = result["pairs_checked"], result["pairs_reused"]
        row["collisions"] = len(result["collisions"])
        row["cycle_s"] = round(row["build_s"] + row["after_s"], 1)
        say(json.dumps({**row, **metrics}, ensure_ascii=False))
        runs.append(row)
    return {"runs": runs, "tokens_k": tokens(), **metrics}


if __name__ == "__main__":
    res = cycle(say=lambda row: print(row, flush=True))
    print(json.dumps({k: v for k, v in res.items() if k != "runs"}, ensure_ascii=False))
