"""Vstupy k zadáním A3 a J2: python inputs.py CIL [vstup|vstup_oprava ...]. J2 = uložení hřídele se čtyřmi nasazenými závadami
(good=True dá stejnou sestavu bez nich: zkouška, že hodnotitel i kontroly mlčí na dobrém návrhu)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "viewer"))


def plate(bore=20.0, hole=8.5):
    import cadquery as cq
    p = cq.Workplane("XY").box(120, 80, 10, centered=(True, True, False)).union(cq.Workplane("XY").circle(20).extrude(40))
    p = p.cut(cq.Workplane("XY").circle(bore / 2).extrude(40))
    return p.cut(cq.Workplane("XY").rect(96, 56, forConstruction=True).vertices().circle(hole / 2).extrude(10))


def unit(good=False):
    import cadquery as cq
    from cadtools.parts import cut, place
    cyl = lambda d, z0, z1: cq.Workplane("XY", origin=(0, 0, z0)).circle(d / 2).extrude(z1 - z0)  # noqa: E731
    za, zs, zb, zt, zp = 7.0, 21.0, 92.0, 112.0, 118.0
    play = 1.5 if good else 0.0                         # závada: volné ložisko bez vůle
    h = cyl(70, 0, zt).union(cyl(120, 0, 12)).cut(cyl(40, -1, zt + 1)).cut(cyl(47, -1, zs)).cut(cyl(47, zb - play, zt + 1))
    h = cut(h, "DIN 472 47", "groove", at=(0, 0, za - 1.85))
    d = 9 if good else 7                                # závada: díry Ø7 pro M8
    h = h.cut(cq.Workplane("XY").polarArray(47.5, 45, 360, 4).circle(d / 2).extrude(12))
    s = cyl(20, 2, zp).union(cyl(26, zs, zb)).union(cyl(18, zp, zp + 29))
    s = cut(s, "DIN 471 20", "groove", at=(0, 0, za - 1.3))
    s = cut(s, "DIN 471 20", "groove", at=(0, 0, zb + 14))
    key = dict(at=(5.5, 0, zp + 15), up=(1, 0, 0))
    s = cut(s, "DIN 6885 A 6x6x28", "shaft", **key)
    s = cut(s, "ISO 4017 M6x16", "tap", at=(0, 0, zp + 29))
    p = cyl(80, zp, zp + 30).cut(cyl(18 if good else 20, zp - 1, zp + 31))    # závada: vůle 2 mm na hřídeli
    p = cut(p, "DIN 6885 A 6x6x28", "hub", **key)
    a = cq.Assembly(name="vstup")
    for o, n in ((h, "DOMEK"), (s, "HRIDEL"), (p, "REMENICE")):
        a.add(o, name=n)
    lib = [("6204-2RS", "6204-2RS_DOLE", (0, 0, za), None), ("6204-2RS", "6204-2RS_NAHORE", (0, 0, zb), None),
           ("DIN 472 47", "DIN472_47", (0, 0, za - 1.75), None), ("DIN 471 20", "DIN471_20_NAHORE", (0, 0, zb + 14), None),
           ("ISO 7093 M6", "ISO7093_M6", (0, 0, zp + 30), None), ("ISO 4017 M6x16", "ISO4017_M6x16", (0, 0, zp + 31.6), None)]
    if good:                                            # závada: kroužek na hřídeli dole chybí
        lib.append(("DIN 471 20", "DIN471_20_DOLE", (0, 0, za - 1.2), None))
    for code, n, at, _ in lib:
        a.add(place(code, at=at), name=n)
    a.add(place("DIN 6885 A 6x6x28", **key), name="DIN6885_6x6x28")
    return a


def make(name, dest, good=False):
    from cadtools import native
    os.makedirs(dest, exist_ok=True)
    if name == "vstup":
        native.write_step(plate(), os.path.join(dest, "vstup.step"))
        return
    a = unit(good)
    native.save(a, os.path.join(dest, "vstup.cad4ai"))
    native.write_step(a, os.path.join(dest, "vstup.step"))
    if os.path.exists(os.path.join(dest, "vstup.build.json")):   # vede k tomuto souboru, tedy k řešení
        os.remove(os.path.join(dest, "vstup.build.json"))


if __name__ == "__main__":
    for n in sys.argv[2:] or ["vstup", "vstup_oprava"]:
        make(n, sys.argv[1])
