"""Designs made with the tools as a designer would, run through every check: python benchmark/trials/run.py [name ..]
Each has what it is known to be told (its own faults left in on purpose, or the good news); a line missing or a time that jumped is a step back."""
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "viewer"))
# trial: [what the checks have to say of it]
EXPECT = {
    "conveyor": ["TAIL_ROLLER shut(s) in the others", "C45 cracks", "are pressed together by up to", "draws a finger in", "a weld a3 all round is enough"],
    "cabinet": ["estimated pass"],
    "lamp": ["effort: ARM"],
    "toggle_clamp": ["loads:"],
    "gear_train": ["teeth against"],
    "sensor_case": ["COLLISION LID | USB_C"],
    "enclosure": ["estimated pass"],
    "gearbox": ["teeth against", "h of life"],
    "plunger_and_lever": ["SPRING_C: over PLUNGER -12 .. 0", "effort: PLUNGER"],
}


def main():
    from cadtools import attach, bom, collide, effort, hazard, loads, make, motion, report, stand, standard, tolerance
    bad = 0
    for n in sys.argv[1:] or EXPECT:
        d = tempfile.mkdtemp()
        env = {**os.environ, "TRIAL_OUT": d, "CAD4AI_LIVE": "0", "PYTHONIOENCODING": "utf-8"}
        side = os.path.join(HERE, n + ".loads.json")
        if os.path.isfile(side):
            shutil.copy(side, d)
        t0 = time.time()
        r = subprocess.run([sys.executable, "-B", os.path.join(HERE, n + ".py")], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        built, m = time.time() - t0, os.path.join(d, n + ".cad4ai")
        if not os.path.isdir(m):
            print(f"{n}: NOT BUILT\n{r.stderr[-800:]}")
            bad += 1
            continue
        said, times = [], {}
        for k, f in (("motion", lambda: motion.generate(m, force=True).get("notes") or []), ("collide", lambda: [f"COLLISION {c['a']} | {c['b']} {c['overlap_mm3']}" for c in collide.check(m)["collisions"]]),
                     ("attach", lambda: attach.text(m, attach.attach(m), attach.access(m))), ("standard", lambda: standard.text(standard.check(m))), ("assembly", lambda: report.assembled(m)),
                     ("loads", lambda: loads.text(loads.check(m)) + [loads._one(p) for x in loads.check(m).get("loads", []) for p in x["parts"] if "tooth" in p or "life_h" in p]), ("effort", lambda: effort.text(effort.check(m))),
                     ("tolerance", lambda: tolerance.after(m)), ("hazard", lambda: hazard.text(hazard.check(m))), ("stand", lambda: stand.fault(m)), ("make", lambda: make.text(make.check(m), faults=True)),
                     ("bom", lambda: bom.bom(m)["open"])):
            t = time.time()
            said += [str(x) for x in f()]
            times[k] = time.time() - t
        miss = [w for w in EXPECT.get(n, []) if not any(w in x for x in said)]
        bad += bool(miss)
        print(f"{n}: built in {built:.0f} s, checked in {sum(times.values()):.0f} s ({', '.join(f'{k} {v:.0f}' for k, v in sorted(times.items(), key=lambda x: -x[1])[:3])}), {len(said)} lines" + (f"  MISSING: {miss}" if miss else ""))
        if "-v" in sys.argv[1:] or os.environ.get("TRIAL_SAY"):
            print("\n".join("    " + x[:220] for x in said))
    return bad


if __name__ == "__main__":
    sys.exit(main())
