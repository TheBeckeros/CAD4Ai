"""CAD4Ai benchmark on the frezka model: build DETAIL 1 / 2 / 3, time the build and the local tools.

    python bench.py                 # all three levels, cold build (no part cache) + the tools
    python bench.py --levels 3 --warm

Writes bench_out/frezka_d<N>.step (never touches frezka.step) and appends one row per level to
bench_results.csv, so runs on different plugin versions can be compared.
"""
import argparse
import csv
import datetime
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "bench_out")
# the plugin this benchmark ships in: <plugin>/benchmark/frezka-project/model/bench.py
CLI = os.path.normpath(os.path.join(HERE, "..", "..", "..", "viewer", "cad4ai.py"))
if not os.path.isfile(CLI):
    CLI = os.path.expanduser(os.path.join("~", "Documents", "CAD4Ai", "viewer", "cad4ai.py"))
TOOLS = [("summary", []), ("collide", []), ("verify", ["--level", "2"]), ("motion", ["--force"]),
         ("section", ["X=0"]), ("mass", [])]


def run(cmd, env=None, timeout=3600):
    t = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                       timeout=timeout, cwd=OUT)
    return time.perf_counter() - t, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", default="1,2,3")
    ap.add_argument("--warm", action="store_true", help="keep the @cached_part cache (default: cold build)")
    ap.add_argument("--cli", default=CLI)
    ap.add_argument("--cycle", action="store_true",
                    help="edit cycle instead: build, change the clamp, rebuild, hook checks (time per phase, tokens)")
    a = ap.parse_args()
    if a.cycle:
        return cycle(a.cli)
    os.makedirs(OUT, exist_ok=True)
    src = open(os.path.join(HERE, "frezka.py"), encoding="utf-8").read()
    rows = []
    for lvl in [int(x) for x in a.levels.split(",")]:
        script = os.path.join(OUT, f"frezka_d{lvl}.py")
        step = os.path.join(OUT, f"frezka_d{lvl}.step")
        with open(script, "w", encoding="utf-8") as f:
            f.write(re.sub(r"^DETAIL = \d+", f"DETAIL = {lvl}", src, count=1, flags=re.M)
                    .replace("HERE = os.path.dirname(os.path.abspath(__file__))", f"HERE = {HERE!r}"))
        env = dict(os.environ, FREZKA_OUT=step, PYTHONDONTWRITEBYTECODE="1")
        if not a.warm:
            env["CAD4AI_NOCACHE"] = "1"
        dt, r = run([sys.executable, script], env)
        if r.returncode:
            print(r.stdout[-2000:], r.stderr[-2000:])
            sys.exit(f"build DETAIL {lvl} failed")
        m = re.search(r"\[frezka\] (\d+) parts", r.stdout)
        row = {"date": datetime.datetime.now().isoformat(timespec="seconds"), "detail": lvl,
               "parts": int(m.group(1)) if m else "", "build_s": round(dt, 1),
               "step_MB": round(os.path.getsize(step) / 1e6, 2), "cache": "warm" if a.warm else "cold"}
        print(f"DETAIL {lvl}: {row['parts']} parts, build {row['build_s']} s, STEP {row['step_MB']} MB")
        for tool, extra in TOOLS:
            dt, r = run([sys.executable, a.cli, tool, step, *extra])
            ok = r.returncode == 0
            try:
                j = json.loads(r.stdout[r.stdout.find("{"):])
                ok = ok and j.get("ok", True)
                if tool == "collide":
                    row["collisions"] = len(j.get("collisions", []))
                    row["thread_overlaps"] = j.get("expected_fastener_overlaps", "")
                if tool == "motion":
                    row["joints"] = j.get("joints", "")
            except ValueError:
                pass
            row[f"{tool}_s"] = round(dt, 1) if ok else f"FAIL {round(dt, 1)}"
            print(f"  {tool:8s} {row[f'{tool}_s']} s")
        rows.append(row)
    res = os.path.join(HERE, "bench_results.csv")
    keys = list(dict.fromkeys(k for r in rows for k in r))
    new = not os.path.isfile(res)
    with open(res, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(rows)
    print("->", res)


def cycle(cli):
    """The edit cycle of benchmark/cycle/profile_cycle.py, one JSON line per run in benchmark/cycle/cycle_results.jsonl
    (plugin version and commit with it), so phases F0..F5 can be compared."""
    here = os.path.normpath(os.path.join(HERE, "..", "..", "cycle"))
    sys.path.insert(0, here)
    import profile_cycle
    res = profile_cycle.cycle(cli=cli)
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                cwd=HERE).stdout.strip()
    except OSError:
        commit = ""
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(cli)), ".claude-plugin", "plugin.json"),
                  encoding="utf-8") as f:
            version = json.load(f).get("version", "")
    except (OSError, ValueError):
        version = ""
    rec = {"date": datetime.datetime.now().isoformat(timespec="seconds"), "version": version, "commit": commit, **res}
    with open(os.path.join(here, "cycle_results.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("->", os.path.join(here, "cycle_results.jsonl"))


if __name__ == "__main__":
    main()
