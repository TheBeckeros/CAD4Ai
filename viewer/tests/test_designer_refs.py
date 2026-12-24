"""Reference solutions of the assembly briefs D1, E1 (with its change to 6206) and F1 pass the designer benchmark: its conditions can
be met by a sound design. Run: python tests/test_designer_refs.py"""
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
TMP = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = os.path.join(TMP, "home")
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "benchmark", "designer")]


def main():
    import cadquery as cq
    from cadtools import native
    from cadtools.parts import cut, place
    from cadtools.strojtab import light as st
    import grade as G
    bad = []
    cyl = lambda d, z0, z1: cq.Workplane("XY", origin=(0, 0, z0)).circle(d / 2).extrude(z1 - z0)  # noqa: E731

    def put(name, parts, model, ans=None, extra=None):
        d = os.path.join(TMP, name)
        os.makedirs(d)
        a = cq.Assembly(name=model)
        for n, s in parts:
            a.add(s, name=n)
        native.save(a, os.path.join(d, model + ".cad4ai"))
        for f, o in (("vysledky.json", ans), (model + ".parts.json", extra)):
            if o is not None:
                with open(os.path.join(d, f), "w", encoding="utf-8") as fh:
                    json.dump(o, fh)
        return d

    def expect(tid, d, followup=False):
        r = G.grade(tid, d, followup)
        for x in r["must"]:
            if not x["ok"]:
                bad.append(f"{tid} {os.path.basename(d)}: {x['cond']} -> {x['got']}")

    # D1: shoulder 36, seat 30 x 16, groove 28.6 x 1.6, end 25 x 45 with key 8x7x32
    c, k = st.circlip(30), st.key(25, 32)
    s = cyl(36, 0, 20).union(cyl(30, 20, 41)).union(cyl(25, 41, 86))
    s = s.cut(cyl(31, 36, 36 + c.groove_w).cut(cyl(c.groove_d, 36, 36 + c.groove_w)))
    s = cut(s, "DIN 6885 A 8x7x32", "shaft", at=(12.5 - 4, 0, 63), up=(1, 0, 0))
    expect("D1", put("D1", [("HRIDEL", s)], "hridel", {"osazeni_mm": 36, "drazka_d_mm": c.groove_d, "drazka_b_mm": c.groove_w,
                                                       "pero_b_mm": k.b, "pero_t_mm": 4.0}))

    # E1: fixed bearing below, floating above, pulley on a key; E1 after the change to 6206
    def unit(code, end, key, od):
        b = st.bearing(code)
        ci, ce = st.circlip(b.d), st.circlip(b.D, bore=True)
        za = 8.0
        zs, zb = za + b.B, za + 120
        zt, zp = zb + b.B + 6, zb + b.B + 12
        h = cyl(od, 0, zt).union(cyl(od + 50, 0, 14)).cut(cyl(b.housing_shoulder_D - 1, -1, zt + 1)).cut(cyl(b.D, -1, zs))
        h = cut(h.cut(cyl(b.D, zb - 1.5, zt + 1)), f"DIN 472 {b.D:g}", "groove", at=(0, 0, za - ce.groove_w))
        h = h.cut(cq.Workplane("XY").polarArray((od + 24) / 2, 45, 360, 4).circle(5.5).extrude(14))
        q = cyl(b.d, 2, zp).union(cyl(b.shaft_shoulder_d, zs, zb)).union(cyl(end, zp, zp + 34))
        q = cut(cut(q, f"DIN 471 {b.d:g}", "groove", at=(0, 0, za - ci.groove_w)), f"DIN 471 {b.d:g}", "groove", at=(0, 0, zb + b.B))
        kw, kd = f"DIN 6885 A {key[0]}x{key[1]}x{key[2]}", dict(at=(end / 2 - key[3], 0, zp + 17), up=(1, 0, 0))
        q = cut(cut(q, kw, "shaft", **kd), "ISO 4017 M6x16", "tap", at=(0, 0, zp + 34))
        r = cut(cyl(100, zp, zp + 35).cut(cyl(end, zp - 1, zp + 36)), kw, "hub", **kd)
        w = cyl(end + 10, zp + 35, zp + 38).cut(cyl(6.6, zp + 34, zp + 39))
        return [("DOMEK", h), ("HRIDEL", q), ("REMENICE", r), (f"{code}_A", place(code, at=(0, 0, za))), (f"{code}_B", place(code, at=(0, 0, zb))),
                (f"DIN472_{b.D:g}", place(f"DIN 472 {b.D:g}", at=(0, 0, za - ce.ring_s))),
                (f"DIN471_{b.d:g}_A", place(f"DIN 471 {b.d:g}", at=(0, 0, za - ci.ring_s))),
                (f"DIN471_{b.d:g}_B", place(f"DIN 471 {b.d:g}", at=(0, 0, zb + b.B))), ("DIN6885_PERO", place(kw, **kd)),
                ("PODLOZKA_KONCOVA", w), ("ISO4017_M6x16", place("ISO 4017 M6x16", at=(0, 0, zp + 38)))]
    J = {"parts": {"DOMEK": {"role": "anchor"}}}
    expect("E1", put("E1", unit("6205", 20, (6, 6, 28, 3.5), 76), "ulozeni", extra=J))
    expect("E1", put("E1b", unit("6206", 25, (8, 7, 28, 4.0), 90), "ulozeni", extra=J), followup=True)

    # F1: crank 30, rod 110, drawn at 90 degrees of the crank; axes along Y
    yc = lambda d, x, z, y0, y1: cq.Workplane("XZ", origin=(x, y0, z)).circle(d / 2).extrude(-(y1 - y0))  # noqa: E731
    th = math.radians(90)
    px, pz = 30 * math.sin(th), 30 * math.cos(th)
    wz = pz + math.sqrt(110 ** 2 - px ** 2)
    crank = yc(24, 0, 0, 0, 10).union(yc(24, px, pz, 0, 10)).union(cq.Workplane("XY").box(px, 10, 20).translate((px / 2, 5, pz / 2)))
    crank = crank.union(yc(16, 0, 0, 10, 40)).union(yc(12, px, pz, -12, 0))
    rod = yc(24, px, pz, -12, 0).union(yc(20, 0, wz, -12, 0)).union(
        cq.Workplane("XY").box(12, 12, 96).rotate((0, 0, 0), (0, 1, 0), -math.degrees(math.atan2(px, wz - pz))).translate((px / 2, -6, (wz + pz) / 2)))
    rod = rod.cut(yc(12, px, pz, -13, 1)).cut(yc(10, 0, wz, -13, 1))
    piston = cq.Workplane("XY", origin=(0, -6, wz - 14)).circle(20).extrude(34)
    piston = piston.cut(cq.Workplane("XY").box(30, 13, 30).translate((0, -6, wz - 1))).cut(yc(10, 0, wz, -30, 20))
    frame = cq.Workplane("XY", origin=(0, -6, 95)).rect(60, 60).circle(20).extrude(65)
    frame = frame.union(cq.Workplane("XY").box(60, 12, 190).translate((0, 18 + 0, 65))).cut(cq.Workplane("XY", origin=(0, -6, 60)).circle(20).extrude(110))
    frame = frame.cut(yc(16, 0, 0, 0, 40))
    d = put("F1", [("KLIKA", crank), ("OJNICE", rod), ("PIST", piston), ("RAM", frame), ("CEP_PISTU", yc(10, 0, wz, -24, 12))], "klika",
            {"zdvih_mm": 60, "max_uhel_ojnice_deg": round(math.degrees(math.asin(30 / 110)), 2)})
    expect("F1", d)

    if bad:
        print("FAIL\n  " + "\n  ".join(bad))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
