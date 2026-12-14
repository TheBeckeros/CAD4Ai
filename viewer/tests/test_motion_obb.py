"""A part turned in the model gets its own axes, not the world's: the slide of a tilted carriage and the hinge edge of a
lid without a knuckle came from the world-aligned box (benchmark/motion_speed: lid_nopin_tilt, slide_2m_tilt). The
same parts aligned with the world keep their answers. Run: python tests/test_motion_obb.py"""
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai-obb-")
os.environ["CAD4AI_MOTION_BENCH"] = tempfile.mkdtemp(prefix="motion-bench-")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "benchmark", "motion_speed"))
import run as R  # noqa: E402

bad = []
for name in ("slide_2m_tilt", "lid_nopin_tilt", "slide_2m", "lid_nopin", "press_tilt", "nested", "knob_drive", "drawer_wide"):
    path = R.S.build(name, force=True)
    _, joints, _ = R.timed_build(path, cold=True)
    bad += [f"{name}: {b}" for b in R.check(joints, R.answer_of(name))]

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK turned parts get their own axes")
