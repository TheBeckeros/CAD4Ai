"""A bearing unit as a whole (cadtools/axial.py, reported by retain): a shaft that slides out of its housing with everything on it,
and a shaft seal with its lip turned away from the bearings. Every part passes alone (audit 2026-12-25). Right units, in any
direction, with a ring, with a screwed cover or with a clamped hub, are left alone. Run: python tests/test_axial.py"""
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai-axial-")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)


def unit(case):
    """{name: part} of a shaft in two 6205 along Z: left shoulder at z 25, bearings 25..40 and 80..95."""
    import cadquery as cq
    from cadtools.parts import cut, drill, place

    def rod(d, a, b):
        return cq.Workplane().circle(d / 2).extrude(b - a).translate((0, 0, a))
    shaft = rod(25, 0, 120).union(rod(31, 40, 80))
    shaft = cut(cut(shaft, "DIN 471 25", "groove", at=(0, 0, 23.7)), "DIN 471 25", "groove", at=(0, 0, 95))
    house = rod(80, 25, 110).cut(rod(52, 25, 110)).union(rod(80, 18, 25).cut(rod(46, 18, 25)))
    p = {"BRG_A": place("6205-2RS", at=(0, 0, 25)), "BRG_B": place("6205-2RS", at=(0, 0, 80)),
         "RING_A": place("DIN 471 25", at=(0, 0, 23.8)), "RING_B": place("DIN 471 25", at=(0, 0, 95))}
    if case in ("right", "seal_out", "seal_in", "two_seals"):
        house = cut(house, "DIN 472 52", "groove", at=(0, 0, 95))
        p["RING_H"] = place("DIN 472 52", at=(0, 0, 95))
    if case in ("seal_out", "two_seals"):          # the lip (Z = 0 of the seal) away from the bearings
        p["SEAL"] = place("DIN 3760 A 25x52x7", at=(0, 0, 109), up=(0, 0, -1))
    if case in ("seal_in", "two_seals"):
        p["SEAL_2"] = place("DIN 3760 A 25x52x7", at=(0, 0, 98 if case == "two_seals" else 102))
    if case == "seal_only":
        p["SEAL"] = place("DIN 3760 A 25x52x7", at=(0, 0, 98))
    if case == "cover":                            # a cover holds the outer ring, screws hold the cover
        house = house.cut(rod(90, 95, 111))
        cover = rod(80, 95, 101).cut(rod(42, 94, 102))
        for x in (-33, 33):
            cover = drill(cover, (x, 0, 101), 6.6)
            house = drill(house, (x, 0, 95), 5.0, 15, P=1.0)
            p[f"SCR_M6x16_{x}"] = place("ISO 4762 M6x16", at=(x, 0, 101))
        p["COVER"] = cover
    p.update(SHAFT=shaft, HOUSING=house)
    return p


WANT = {"right": [], "free": [("SHAFT", "floats")], "seal_only": [("SHAFT", "floats")], "cover": [], "seal_out": [("SEAL", "seal")],
        "seal_in": [], "two_seals": []}


def run(a):
    case, up = a
    import cadquery as cq
    import cadtools  # noqa: F401
    from cadtools import core, retain, scaffold
    core.spawn_safe = lambda: False      # this is a worker already: no pool inside the pool
    retain._catalog = lambda step: False      # (is it a catalogue sheet? asks for all distances, 5 s a unit)
    asm = cq.Assembly()
    for n, w in unit(case).items():
        std = getattr(w, "_cad4ai_std", None)
        if up:
            w = w.rotate((0, 0, 0), (1, 1, 0), 90).translate((10, 20, 30))
            w._cad4ai_std = std
        asm.add(w, name=n)
    m = os.path.join(tempfile.mkdtemp(prefix="axial-"), "unit.cad4ai")
    asm.export(m)
    scaffold.fill_parts_json(m, False)
    r = retain.retain(m)
    if case == "free" and not up:            # a second look after a change elsewhere pushes no shaft again and says the same
        from cadtools import axial
        asm.add(cq.Workplane().box(5, 5, 5).translate((500, 0, 0)), name="ELSEWHERE")
        asm.export(m)
        real, calls = axial._free_way, []
        axial._free_way = lambda *a: calls.append(a[0]["shaft"]) or real(*a)
        again = retain.retain(m)
        if calls or [x for x in again["issues"] if x["kind"] == "floats"] != [x for x in r["issues"] if x["kind"] == "floats"]:
            return f"a change elsewhere: pushed again {calls}, issues {again['issues']}"
        asm.add(cq.Workplane().circle(38).extrude(10).translate((0, 0, 122)), name="STOP")      # now something stands in the way
        asm.export(m)
        retain.retain(m)
        if not calls:
            return "a part put in the shaft's way did not make the check look again"
        # no time for one of two shafts: the next look at the same model judges it instead of repeating "not judged"
        for n, w in unit("free").items():
            asm.add(w.translate((200, 0, 0)), name=n + "_2")
        asm.export(m)
        scaffold.fill_parts_json(m, False)

        def slow(u, *a):
            if u["shaft"] == "SHAFT_2":
                raise TimeoutError
            return real(u, *a)
        asm.add(cq.Workplane().circle(5).extrude(2).translate((0, 0, 121)), name="NEAR")      # so that the first shaft is judged anew
        asm.export(m)
        axial._free_way = slow
        first = retain.retain(m)
        axial._free_way = real
        second = retain.retain(m)
        if first.get("not_judged") != ["SHAFT_2"] or second.get("not_judged") or ("SHAFT_2", "floats") not in [(x["part"], x["kind"]) for x in second["issues"]]:
            return f"a late shaft is not judged at the next look: {first.get('not_judged')}, then {second.get('not_judged')} {second['issues']}"
    got = sorted((x["part"], x["kind"]) for x in r["issues"])
    if got != sorted(WANT[case]) or r.get("complete") is False:
        return f"{case}{' turned' if up else ''}: expected {WANT[case]}, got {[(x['part'], x['kind'], x['note']) for x in r['issues']]} {r.get('unverified', '')}"
    return None


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    jobs = [(c, False) for c in WANT] + [("free", True), ("seal_out", True)]
    with ProcessPoolExecutor(min(4, os.cpu_count() or 2)) as ex:
        bad = [r for r in ex.map(run, jobs) if r]
    if bad:
        print("FAIL\n  " + "\n  ".join(bad))
        sys.exit(1)
    print(f"OK {len(jobs)} bearing units")
