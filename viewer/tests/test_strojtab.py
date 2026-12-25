"""strojtab (engineering tables): data validation + light API smoke test. Runs as a script (CI has no pytest)."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/ (the tests live in viewer/tests/)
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
    k = st.key(30, length=42, std="CSN")
    assert (k.b, k.h, k.t, k.t1, k.L) == (8, 7, 4.1, 2.9, 40), k
    k = st.key(30, length=42)        # default: DIN 6885, the standard of the library part and its tools
    assert (k.t, k.t1, k.L) == (4.0, 3.3, 40), k
    assert st.circlip(65).groove_w == 2.65 and st.circlip(65, std="CSN").groove_w == 2.15
    assert st.bearing("6204-2RS").B == 14 and st.bearing("7305 B").D == 62 and st.bearing("NU 208").D == 80
    assert st.screw_hole("M6", "csk").csk_d >= 13.44 and st.screw_hole("M6", "csk_slot").csk_d == 11.4
    b = st.bearing("6204", undercut="F")
    assert (b.d, b.D, b.B, b.shaft_shoulder_d) == (20, 47, 14, 28.0), b
    assert st.bearing("30208").B == 19.75 and st.bearing("NU208").D == 80
    h = st.screw_hole("M8", "socket")
    assert (h.hole_d, h.cb_d, h.cb_depth) == (9.0, 15, 9), h
    assert st.screw_hole("M8", "csk").csk_d >= st.screw("M8", "csk").dk
    assert st.tapped_hole("M8", 12).drill_depth == 20.0
    assert abs(st.sprocket("08B", 17).d - 69.116) < 0.01
    assert st.cotter(for_d=12).d0 == 3.2
    # rating life against worked examples of a maker (JTEKT / Koyo, bearing knowledge 5-7): 6308 with C 50.9 kN, P 3780 N,
    # 800 rpm: 50 900 h; a load of 2000 N at 1600 rpm for 10 000 h needs C 19 730 N
    def with_C(code, C, P, n):
        r = st.bearing_life(code, P, n)
        return r.L10h * (C / r.C) ** 3
    assert abs(with_C("6308", 50900, 3780, 800) - 50900) < 100
    assert abs(with_C("6205", 19730, 2000, 1600) - 10000) < 20
    got = st.bearing_for(25, 1000, 1500, 10000)
    assert got and got[0].D <= got[-1].D and all(r.L10h >= 10000 for r in got), got
    assert st.bearing_for(25, 50000, 1500, 10000) == []
    k = st.key_pressure(30, 100, 40)            # key 8x7: 6667 N on 3 mm x 32 mm in the hub, 4 mm x 32 mm in the shaft
    assert (k.p_hub, k.p_shaft) == (69.4, 52.1), k
    p = st.profile("IPE 200")
    assert (p.h, p.b, p.t_web, p.t_flange) == (200, 100, 5.6, 8.5), p
    v = st.profile_bar("IPE 200", 100).val().Volume() / 100
    assert abs(v - p.A) / p.A < 0.02, (v, p.A)
    assert st.profile("JEKL 40x20x2").kg_m == 1.76
    assert st.gear_pair(2, 20, 40).aw == 60.0
    assert st.screw_length(23) == 20 and st.sheet(7.3) == 8.0
    assert st.bearing("22210").B == 23 and st.bearing("2206K").B == 20
    assert st.nut("M12", "castle").cotter == (3.2, 25)
    assert st.rivet(5).hole_d == 5.3
    assert st.tr_thread(24).d3 == 20.5
    try:
        st.gear(2.2, 20)
        raise AssertionError("2.2 is not a standard module")
    except NotInTable:
        pass
    try:
        st.circlip(23)
        raise AssertionError("23 is not a standard circlip size")
    except NotInTable:
        pass
    print("test_strojtab: ok")


if __name__ == "__main__":
    main()
