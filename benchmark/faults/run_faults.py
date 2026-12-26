"""Fault-catch benchmark (R8): python benchmark/faults/run_faults.py [--only ID ..] [--no-log] [--self-enhance]

Builds every seeded fault (cases.py) and its correct control, runs the cad4ai checks, prints a table and
"caught X of N", lists the misses (= proposals for new checks) and appends one line to results.jsonl
(trend over time). Caught = the faulty model is flagged AND the control stays clean (otherwise "noisy").
--self-enhance writes every miss to the self-enhance as a check proposal (once per case id).
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cases as C  # noqa: E402
import cadquery as cq  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
RESULTS = os.path.join(HERE, "results.jsonl")


def build(case, good, tmp):
    from cadtools import native
    from cadtools.parts import apply_colors
    r = case["build"](good)
    items, parts = r[0], r[1]
    a = cq.Assembly(name="m")
    for n, w in items:
        a.add(w, name=n)
    apply_colors(a)
    name = f"{case['group']}_{'good' if good else 'bad'}"
    folder = native.save(a, os.path.join(tmp, name + ".cad4ai"))
    top = dict(r[3]) if len(r) > 3 and r[3] else {}   # top-level parts.json keys (rules, rulesets, zones)
    with open(os.path.join(tmp, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump({**top, "parts": parts}, f)
    if any("motion" in v for v in parts.values()):
        from cadtools import motion
        motion.generate(folder, force=True)
    return folder, (r[2] if len(r) > 2 else [])


def run_tools(case, model, expects):
    from cadtools import collide, attach, retain, dfm, expect
    R = {}
    for t in case["tools"]:
        try:
            if t == "joints":
                from cadtools import joints
                R[t] = joints.check(model)
            elif t == "collide":
                R[t] = collide.check(model, 0.5)
            elif t == "attach":
                R[t] = attach.attach(model)
            elif t == "access":
                R[t] = attach.access(model)
            elif t == "retain":
                R[t] = retain.retain(model)
            elif t == "standard":
                from cadtools import standard
                R[t] = standard.check(model)
            elif t == "dfm":
                R[t] = dfm.analyse(model, case["dfm_part"] if "dfm_part" in case else "CASE", "print")
            elif t == "inspect":
                from cadtools.insight import inspector
                R[t] = inspector.run(model, level=1)
            elif t == "expect":
                rules = []
                for fn in expects:
                    fn(lambda *n, **k: _rule(rules, *n, **k))
                R[t], _ = expect.evaluate(model, rules)
        except Exception as e:  # noqa: BLE001
            R[t] = {"_error": f"{type(e).__name__}: {e}"}
    return R


def _rule(rules, *names, **kw):
    from cadtools import expect
    r = expect._Rule(names, kw.get("match"))
    rules.append(r)
    return r


def judge(case, tmp, cache):
    out = {"id": case["id"], "tool": case["tool"], "source": case["source"]}
    ev = {}
    for good in (False, True):
        key = (case["group"], good)
        if key not in cache:
            model, expects = build(case, good, tmp)
            cache[key] = (model, expects)
        model, expects = cache[key]
        # one tool run per (case, model): cases of a group differ only in the detector
        R = run_tools(case, model, expects)
        errs = {t: r["_error"] for t, r in R.items() if isinstance(r, dict) and "_error" in r}
        if errs:
            ev[good] = ("ERR", str(errs))
            continue
        try:
            ev[good] = ("", case["detect"](R, good))
        except Exception as e:  # noqa: BLE001
            ev[good] = ("ERR", f"detector {type(e).__name__}: {e}")
    bad, good = ev[False], ev[True]
    if bad[0] == "ERR" or good[0] == "ERR":
        out["status"], out["evidence"] = "error", bad[1] if bad[0] == "ERR" else good[1]
    elif bad[1] and not good[1]:
        out["status"], out["evidence"] = "caught", bad[1][:160]
    elif bad[1] and good[1]:
        out["status"], out["evidence"] = "noisy", "control also flagged: " + good[1][:120]
    else:
        out["status"], out["evidence"] = "missed", ""
    return out


def plugin_version():
    try:
        with open(os.path.join(REPO, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            v = json.load(f).get("version", "?")
    except OSError:
        v = "?"
    try:
        h = subprocess.run(["git", "-C", REPO, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    except OSError:
        h = ""
    return v, h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--no-log", action="store_true")
    ap.add_argument("--self-enhance", action="store_true")
    ap.add_argument("--check", action="store_true",
                    help="regression mode: exit code 1 when a case is not caught and is not listed in baseline.json (known_missed)")
    a = ap.parse_args()
    sel = [c for c in C.CASES if not a.only or c["id"] in a.only]
    t0 = time.time()
    res, cache = [], {}
    home0 = os.environ.get("CAD4AI_HOME")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")   # own caches: no stale results from earlier runs
        for c in sel:
            res.append(judge(c, tmp, cache))
    if home0 is None:
        os.environ.pop("CAD4AI_HOME", None)   # the self-enhance below belongs in the real home, not the run's scratch one
    else:
        os.environ["CAD4AI_HOME"] = home0
    n = len(res)
    caught = [r for r in res if r["status"] == "caught"]
    print(f"{'case':<28}{'expected tool':<14}{'result':<8} evidence")
    for r in res:
        print(f"{r['id']:<28}{r['tool']:<14}{r['status']:<8} {r['evidence'][:90]}")
    print(f"\nCAUGHT {len(caught)} of {n}  ({time.time() - t0:.0f} s)")
    by_cls = {}
    for c, r in zip(sel, res):
        if c.get("cls"):
            by_cls.setdefault(c["cls"], []).append(r["status"])
    if by_cls:
        print("per fault class (plan part contracts): " + ", ".join(
            f"{k} {v.count('caught')}/{len(v)}" for k, v in sorted(by_cls.items())))
        allc = [s for v in by_cls.values() for s in v]
        noisy = allc.count("noisy")
        print(f"  classes T1-T9: catch rate {allc.count('caught') / len(allc):.0%}, "
              f"false alarms on controls {noisy}/{len(allc)}")
    missed = [r for r in res if r["status"] != "caught"]
    if missed:
        print("\nNot caught (proposals for new checks):")
        for r in missed:
            print(f"  [{r['status']}] {r['id']}: {r['source']}")
    v, h = plugin_version()
    if not a.no_log and not a.only:
        with open(RESULTS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"date": datetime.datetime.now().isoformat(timespec="seconds"), "plugin": v, "commit": h,
                                "caught": len(caught), "total": n, "missed": [r["id"] for r in missed],
                                "classes": {k: f"{v.count('caught')}/{len(v)}" for k, v in sorted(by_cls.items())},
                                "status": {r["id"]: r["status"] for r in res}}) + "\n")
    if a.check:
        try:
            with open(os.path.join(HERE, "baseline.json"), encoding="utf-8") as f:
                known = set(json.load(f).get("known_missed", []))
        except (OSError, ValueError):
            known = set()
        regress = [r["id"] for r in missed if r["id"] not in known]
        fixed = sorted(known & {r["id"] for r in caught})
        if fixed:
            print(f"\nNow caught, remove from baseline.json known_missed: {', '.join(fixed)}")
        if regress:
            print(f"\nREGRESSION: not caught and not a known miss: {', '.join(regress)}")
            sys.exit(1)
        print("\nno regression against baseline.json")
    if a.self_enhance:
        cli = os.path.join(REPO, "viewer", "cad4ai.py")
        for r in missed:
            subprocess.run([sys.executable, cli, "self-enhance", "add", "--cat", "check", "--target", "check",
                            "--what", f"benchmark/faults: fault '{r['id']}' not caught ({r['status']}): {r['source']}",
                            "--proposal", f"new check or rule so that '{r['id']}' is reported ({r['source']})"],
                           capture_output=True, text=True)


if __name__ == "__main__":
    main()
