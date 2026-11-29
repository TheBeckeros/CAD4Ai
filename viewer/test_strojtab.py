"""strojtab (engineering tables): data validation + light API smoke test. Runs as a script (CI has no pytest)."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def main():
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-m", "cadtools.strojtab.validate"], cwd=HERE, env=env,
                       capture_output=True, text=True, encoding="utf-8")
    last = (r.stdout.strip().splitlines() or [""])[-1]
    assert r.returncode == 0, r.stdout + r.stderr
    assert last.startswith("0 chyb"), last

    from cadtools.strojtab import light as st
    from cadtools.strojtab.full import NotInTable
    g = st.circlip(20)
    assert (g.groove_d, g.groove_w, g.ring_s) == (19.0, 1.3, 1.2), g
    k = st.key(30, length=42)
    assert (k.b, k.h, k.t, k.t1, k.L) == (8, 7, 4.1, 2.9, 40), k
    b = st.bearing("6204", undercut="F")
    assert (b.d, b.D, b.B, b.shaft_shoulder_d) == (20, 47, 14, 28.0), b
    assert st.bearing("30208").B == 19.75 and st.bearing("NU208").D == 80
    h = st.screw_hole("M8", "socket")
    assert (h.hole_d, h.cb_d, h.cb_depth) == (9.0, 15, 9), h
    assert st.screw_hole("M8", "csk").csk_d >= st.screw("M8", "csk").dk
    assert st.tapped_hole("M8", 12).drill_depth == 20.0
    assert abs(st.sprocket("08B", 17).d - 69.116) < 0.01
    assert st.cotter(for_d=12).d0 == 3.2
    try:
        st.circlip(23)
        raise AssertionError("23 is not a standard circlip size")
    except NotInTable:
        pass
    print("test_strojtab: ok")


if __name__ == "__main__":
    main()
