"""Profile one edit cycle on the frezka benchmark: change the strap clamp, rebuild, run the post-export checks.

    python benchmark/cycle/profile_cycle.py          # prints the table (~10-25 min)
    python benchmark/frezka-project/model/bench.py --cycle   # the same, appended to cycle_results.jsonl

Phases: script (import / build / apply_colors / export), then `cad4ai after` (what the hook runs), `collide` alone.
Three builds: base, base again (nothing changed: every cache must hit), clamp 70 -> 80 mm (one part changed).
Tokens: size / 4 of the files Claude would read to edit the clamp. Outputs (36 MB STEP per run) go to
%TEMP%/cad4ai_prof or CAD4AI_PROF_OUT, never into the repo."""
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


def _run(cmd, env, cwd):
    t = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=cwd)
    return time.perf_counter() - t, r


def tokens():
    out = {}
    for n in READ:
        try:
            out[n] = round(os.path.getsize(os.path.join(MODEL, n)) / 4 / 1000, 1)   # k tokens
        except OSError:
            pass
    return out


def cycle(out=OUT, cli=CLI, say=print):
    os.makedirs(out, exist_ok=True)
    src = _source()
    step = os.path.join(out, "frezka_prof.step")
    env = dict(os.environ, FREZKA_OUT=step, PYTHONDONTWRITEBYTECODE="1", CAD4AI_HOOKS="0", PYTHONIOENCODING="utf-8")
    runs = []
    for tag, L in (("base", 35), ("base2", 35), ("clamp", 40)):
        row = {"run": tag}
        dt, r = _run([sys.executable, _variant(src, out, tag, L)], env, out)
        row["build_s"] = round(dt, 1)
        row.update({k: round(float(v), 1) for k, v in re.findall(r"\[T\] (\w+) ([\d.]+)", r.stdout)})
        if r.returncode:
            row["error"] = r.stderr[-300:]
        dt, r = _run([sys.executable, cli, "after", step], env, out)
        row["after_s"] = round(dt, 1)
        m = re.search(r"collisions: none \((\d+) pairs, (\d+) reused", r.stdout)
        if m:
            row["after_pairs"], row["after_reused"] = int(m.group(1)), int(m.group(2))
        dt, r = _run([sys.executable, cli, "collide", step], env, out)
        row["collide_s"] = round(dt, 1)
        try:
            j = json.loads(r.stdout[r.stdout.find("{"):])
            row["collide_pairs"], row["collide_reused"] = j.get("pairs_checked"), j.get("pairs_reused")
        except ValueError:
            pass
        row["cycle_s"] = round(row["build_s"] + row["after_s"], 1)
        say(json.dumps(row, ensure_ascii=False))
        runs.append(row)
    return {"runs": runs, "tokens_k": tokens(), "step_MB": round(os.path.getsize(step) / 1e6, 1)}


if __name__ == "__main__":
    res = cycle()
    print(json.dumps({"tokens_k": res["tokens_k"], "step_MB": res["step_MB"]}, ensure_ascii=False))
