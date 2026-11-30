"""Profile one edit cycle on the frezka benchmark: change the strap clamp, rebuild, run the post-export checks.
Phases: script (import / build / apply_colors / export), then cad4ai after (diff, collide...), collide alone.
Outputs (36 MB STEP per run) go to %TEMP%/cad4ai_prof or CAD4AI_PROF_OUT, never into the repo. ~25 min."""
import os, re, subprocess, sys, tempfile, time, json

sys.stdout.reconfigure(encoding="utf-8")   # the first run died on cp1250 printing an arrow
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MODEL = os.path.join(REPO, "benchmark", "frezka-project", "model")
CLI = os.path.join(REPO, "viewer", "cad4ai.py")
OUT = os.environ.get("CAD4AI_PROF_OUT") or os.path.join(tempfile.gettempdir(), "cad4ai_prof")
os.makedirs(OUT, exist_ok=True)
src = open(os.path.join(MODEL, "frezka.py"), encoding="utf-8").read()
src = src.replace("HERE = os.path.dirname(os.path.abspath(__file__))", f"HERE = {MODEL!r}")
# timing markers around the last phases
src = src.replace("apply_colors(B.assy)\nB.assy.export(OUT)",
                  "import time as _t; _a=_t.perf_counter(); print('[T] build_done', _a-_T0, flush=True)\n"
                  "apply_colors(B.assy); _b=_t.perf_counter(); print('[T] colors', _b-_a, flush=True)\n"
                  "B.assy.export(OUT); print('[T] export', _t.perf_counter()-_b, flush=True)")
src = "import time as _tt; _T0=_tt.perf_counter()\n" + src
src = src.replace("import fz_parts as P", "print('[T] imports', _tt.perf_counter()-_T0, flush=True)\nimport fz_parts as P", 1)


def variant(tag, strap_len):
    s = src.replace("s = box(-35, 35, -11, 11, 0, 12)", f"s = box(-{strap_len}, {strap_len}, -11, 11, 0, 12)")
    p = os.path.join(OUT, f"frezka_{tag}.py")
    open(p, "w", encoding="utf-8").write(s)
    return p


def run(cmd, env=None):
    t = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=OUT)
    return time.perf_counter() - t, r


step = os.path.join(OUT, "frezka_prof.step")
env = dict(os.environ, FREZKA_OUT=step, PYTHONDONTWRITEBYTECODE="1", CAD4AI_HOOKS="0")
for tag, L in (("base", 35), ("base2", 35), ("clamp", 40)):
    dt, r = run([sys.executable, variant(tag, L)], env)
    marks = re.findall(r"\[T\] (\w+) ([\d.]+)", r.stdout)
    print(f"== build {tag}: {dt:.1f} s", {k: round(float(v), 1) for k, v in marks}, "rc", r.returncode,
          r.stderr[-300:] if r.returncode else "")
    for tool, extra in (("after", []), ("collide", [])):
        dt, r = run([sys.executable, CLI, tool, step, *extra], env)
        info = r.stdout.strip().splitlines()[:3] if tool == "after" else ""
        if tool == "collide":
            try:
                j = json.loads(r.stdout[r.stdout.find("{"):])
                info = {k: j.get(k) for k in ("pairs_checked", "pairs_reused", "parts")}
            except ValueError:
                info = r.stdout[-200:]
        print(f"   {tool}: {dt:.1f} s", info)
