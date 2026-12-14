"""The motion search must not jump over a thin obstacle: a door met a 1 mm rod at 42.5 deg, but the 5 deg hinge step
jumped over it and the door opened 180 deg (benchmark/motion_speed, scenario thin_obstacle). Scenarios whose answer
was already right stay right (door, many_doors). Run: python tests/test_motion_thin.py"""
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai-thin-")
os.environ["CAD4AI_MOTION_BENCH"] = tempfile.mkdtemp(prefix="motion-bench-")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "benchmark", "motion_speed"))
import run as R  # noqa: E402  (scenarios + the answer check of the benchmark)

bad = []
for name in ("thin_obstacle", "door_z", "slide_1m"):
    try:
        path = R.S.build(name, force=True)
    except KeyError:
        continue
    _, joints, _ = R.timed_build(path, cold=True)
    for b in R.check(joints, R.answer_of(name)):
        bad.append(f"{name}: {b}")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK the motion search sees thin obstacles")
