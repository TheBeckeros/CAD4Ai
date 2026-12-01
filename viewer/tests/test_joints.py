"""cadtools.joints on the seeded faults of benchmark/faults: the faulty model is flagged, the correct control is clean.
Run: python tests/test_joints.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "benchmark", "faults"))
import cases as C  # noqa: E402
import run_faults as RF  # noqa: E402
from cadtools import joints  # noqa: E402

WANT = {"screw_too_short": "reach", "single_shear_lever": "shear", "bolt_across_tube_no_sleeve": "crush"}
with tempfile.TemporaryDirectory() as tmp:
    for case in C.CASES:
        if case["id"] not in WANT:
            continue
        for good in (False, True):
            folder, _ = RF.build(case, good, tmp)
            res = joints.check(folder)
            kinds = [i["check"] for i in res["issues"]]
            if good:
                assert WANT[case["id"]] not in kinds, (case["id"], "control flagged", res["issues"])
            else:
                assert WANT[case["id"]] in kinds, (case["id"], "fault missed", res)
            assert not any("skipped" in str(v) for v in res["checked"].values()), res["checked"]
        print(case["id"], "ok")
assert joints.text({"issues": [], "checked": {"reach": "1 checked"}})[0].startswith("joints: OK")
print("OK")
