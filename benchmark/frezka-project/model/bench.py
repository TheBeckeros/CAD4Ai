"""CAD4Ai benchmark on the frezka model: build DETAIL 1 / 2 / 3, time the build and the local tools.

    python bench.py                 # all three levels, cold build (no part cache) + the tools
    python bench.py --levels 3 --warm
    python bench.py --cycle --out <dir>

Writes frezka_d<N>.cad4ai and bench_results.csv under --out (default: bench_out).
Set CAD4AI_STEP=1 for a STEP baseline.
"""
import argparse
import csv
import datetime
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "bench_out")
# the plugin this benchmark ships in: <plugin>/benchmark/frezka-project/model/bench.py
CLI = os.path.normpath(os.path.join(HERE, "..", "..", "..", "viewer", "cad4ai.py"))
if not os.path.isfile(CLI):
    CLI = os.path.expanduser(os.path.join("~", "Documents", "CAD4Ai", "viewer", "cad4ai.py"))
TOOLS = [("summary", ["--json"]), ("collide", []), ("verify", ["--level", "2"]), ("motion", ["--force"]),
         ("section", ["X=0"]), ("mass", [])]
FIELDS = ["date", "detail", "model_format", "model_MB", "parts", "shapes", "build_s", "cache",
          "collisions", "thread_overlaps", "joints", *(f"{tool}_s" for tool, _ in TOOLS)]


def profiler(cli):
    here = os.path.abspath(os.path.join(HERE, "..", "..", "cycle"))
    if not os.path.isfile(os.path.join(here, "profile_cycle.py")):
        here = os.path.join(os.path.dirname(os.path.dirname(cli)), "benchmark", "cycle")
    sys.path.insert(0, here)
    import profile_cycle
    return profile_cycle


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", default="1,2,3")
    ap.add_argument("--warm", action="store_true", help="keep the @cached_part cache (default: cold build)")
    ap.add_argument("--cli", default=CLI)
    ap.add_argument("--out", help="output directory for the models, timings and default cache")
    ap.add_argument("--cycle", action="store_true",
                    help="edit cycle instead: build, change the clamp, rebuild, hook checks (time per phase, tokens)")
    a = ap.parse_args()
    cli = os.path.abspath(a.cli)
    profile = profiler(cli)
    out = os.path.abspath(a.out or (profile.OUT if a.cycle else OUT))
    if a.cycle:
        return cycle(profile, cli, out)
    os.makedirs(out, exist_ok=True)
    src = open(os.path.join(HERE, "frezka.py"), encoding="utf-8").read()
    rows = []
    for lvl in [int(x) for x in a.levels.split(",")]:
        stem = f"frezka_d{lvl}"
        script = os.path.join(out, stem + ".py")
        env, model = profile.benchmark_env(out, stem)
        with open(script, "w", encoding="utf-8") as f:
            f.write(re.sub(r"^DETAIL = \d+", f"DETAIL = {lvl}", src, count=1, flags=re.M)
                    .replace("HERE = os.path.dirname(os.path.abspath(__file__))", f"HERE = {HERE!r}"))
        if not a.warm:
            env["CAD4AI_NOCACHE"] = "1"
        before = profile.write_stamp(model)
        dt, stdout = profile.run(profile.build_command(cli, script), env, out, stem + "-build")
        after = profile.write_stamp(model)
        if after is None or before == after:
            raise RuntimeError(f"DETAIL {lvl}: build did not write {model}")
        metrics, shapes = profile.model_metrics(model)
        row = {"date": datetime.datetime.now().isoformat(timespec="seconds"), "detail": lvl,
               **metrics, "shapes": len(shapes) if shapes else "", "build_s": round(dt, 1),
               "cache": "warm" if a.warm else "cold"}
        print(f"DETAIL {lvl}: build {row['build_s']} s, {row['model_format']} {row['model_MB']} MB", flush=True)
        for tool, extra in TOOLS:
            dt, stdout = profile.run([sys.executable, cli, tool, model, *extra], env, out, stem + "-" + tool)
            result = profile.json_result(stdout, tool)
            if tool == "summary":
                row["parts"] = result["parts_n"]
                print(f"  {row['parts']} solids", flush=True)
            if tool == "collide":
                row["collisions"] = len(result["collisions"])
                row["thread_overlaps"] = result.get("expected_fastener_overlaps", "")
            if tool == "motion":
                row["joints"] = result.get("joints", "")
            row[f"{tool}_s"] = round(dt, 1)
            print(f"  {tool:8s} {row[f'{tool}_s']} s", flush=True)
        rows.append(row)
    res = os.path.join(out, "bench_results.csv")
    new = not os.path.isfile(res)
    with open(res, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)
    print("->", res)


def cycle(profile, cli, out):
    """Save the edit-cycle measurement with the selected plugin's version and commit."""
    res = profile.cycle(out=out, cli=cli, say=lambda row: print(row, flush=True))
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                cwd=os.path.dirname(cli)).stdout.strip()
    except OSError:
        commit = ""
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(cli)), ".claude-plugin", "plugin.json"),
                  encoding="utf-8") as f:
            version = json.load(f).get("version", "")
    except (OSError, ValueError):
        version = ""
    rec = {"date": datetime.datetime.now().isoformat(timespec="seconds"), "version": version, "commit": commit, **res}
    with open(os.path.join(out, "cycle_results.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("->", os.path.join(out, "cycle_results.jsonl"))


if __name__ == "__main__":
    main()
