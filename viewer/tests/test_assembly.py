"""assembly: the order in which a model goes together, found from the shapes. Run: python tests/test_assembly.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
from cadtools import assemble as A  # noqa: E402
from cadtools import native  # noqa: E402
from cadtools.parts import part  # noqa: E402

D = tempfile.mkdtemp()
box = lambda x, y, z, at=(0, 0, 0): cq.Workplane("XY").box(x, y, z).translate(at)  # noqa: E731
cyl = lambda d, h, z=0.0: cq.Workplane("XY", origin=(0, 0, z)).circle(d / 2).extrude(h)  # noqa: E731


def model(name, parts, info=()):
    a = cq.Assembly(name=name)
    for n, s in parts:
        a.add(s, name=n)
    p = native.save(a, os.path.join(D, name + ".cad4ai"))
    with open(os.path.join(D, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": dict(info)}, f)
    return p


def main():
    # a case with a block inside, a lid and four screws: block, lid, screws
    case = box(80, 60, 40).cut(box(68, 48, 34, (0, 0, 6)))
    lid = box(80, 60, 5, (0, 0, 22.5))
    parts, info = [("BLOCK", box(30, 30, 20, (0, 0, -0.95)))], {}
    for i, (x, y) in enumerate(((-37, -27), (37, -27), (-37, 27), (37, 27))):
        lid = lid.cut(cyl(3.4, 10, 18).translate((x, y, 0)))
        case = case.cut(cyl(3, 12, 8).translate((x, y, 0)))
        s = part("ISO 4762 M3x12")
        parts.append((f"SCREW_{i}", cq.Workplane(obj=getattr(s, "val", lambda: s)()).translate((x, y, 25))))  # noqa: B023
        info[f"SCREW_{i}"] = {"type": "fastener", "standard": "ISO 4762 M3x12"}
    m = model("case", [("CASE", case), ("LID", lid), *parts], info)
    r = A.order(m)
    what = [s["what"] for s in r["steps"]]
    assert r["base"] == "CASE" and what == ["BLOCK", "LID", "ISO 4762 M3x12"] and r["steps"][2]["n"] == 4 and not r["locked"], r["steps"]
    assert A._dir(r["steps"][2]["dir"]) == "-Z"

    # a ball shut in a hollow block has room to move and still cannot leave: a fault of the design
    shut = box(60, 60, 60).cut(box(40, 40, 40))
    r = A.order(model("shut", [("HOLLOW", shut), ("INSIDE", box(10, 10, 10))]))
    assert r["locked"] == ["INSIDE"] and not r["steps"], r

    # the same as a rubber plug is pressed in, no fault; and only a fault is worth a line after an export
    from cadtools import report
    r = A.order(model("plug", [("HOLLOW", shut), ("INSIDE", box(40, 40, 40))], {"INSIDE": {"material": "TPE"}}))
    assert not r["locked"], r
    from cadtools import _block
    kernels = lambda: [len(f.signatures) for f in (_block._scan, _block.row, _block.block)]      # noqa: E731
    used = kernels()
    if not _block.ready():      # an export never waits 11 s for the compiler: it says so, a session's start prepares it
        assert "not judged yet" in report.assembled(m)[0]
    A.warm()
    assert _block.ready() and kernels() == used, "warm() compiles exactly what a real model needs"
    assert report.assembled(m) == [] and "INSIDE" in report.assembled(os.path.join(D, "shut.cad4ai"))[0]

    # no single part can go first: a T rail held between two halves that a screw joins from the side forms a group
    rail = box(200, 20, 10).cut(box(200, 6, 6, (0, -7, 4))).cut(box(200, 6, 6, (0, 7, 4)))      # a T
    left = box(30, 20, 20, (0, -10, 0)).cut(box(30, 10.05, 10.1, (0, -5, 0)))
    r = A.order(model("slide", [("RAIL", rail), ("HALF", left)]))
    assert [A._dir(s["dir"]) for s in r["steps"]] and not r["locked"], r

    # a pin behind a clip: the clip goes on last, along the axis; the ring round it leaves no room before
    shaft = cyl(12, 40).cut(cyl(20, 1.1, 34).cut(cyl(10.6, 1.1, 34)))
    wheel = cyl(40, 14, 20).cut(cyl(12, 14, 20))
    flange = cyl(20, 20).cut(cyl(12, 20))
    clip = cyl(17, 1, 34.05).cut(cyl(10.7, 1, 34.05)).cut(box(6, 20, 3, (0, 10, 34.5)))
    r = A.order(model("clip", [("SHAFT", shaft.union(cyl(16, 4, -4))), ("WHEEL", wheel), ("FLANGE", flange), ("CLIP", clip)],
                      {"CLIP": {"type": "fastener", "standard": "DIN 471 12"}}), base="SHAFT")
    assert [s["what"] for s in r["steps"]] == ["FLANGE", "WHEEL", "DIN 471 12"] and not r["locked"], r["steps"]

    # a screw whose head sits under a wall cannot be driven in: said aloud
    tray = box(60, 40, 20).cut(box(50, 40, 12, (0, 0, 0)))                                       # a floor and a roof
    tray = tray.cut(cyl(5.5, 10, -10))
    s = part("ISO 4762 M5x20")
    s = cq.Workplane(obj=getattr(s, "val", lambda: s)()).translate((0, 0, -6))
    plate = box(60, 40, 10, (0, 0, -15)).cut(cyl(5, 20, -30))
    r = A.order(model("roof", [("TRAY", tray), ("PLATE", plate), ("SCREW", s)], {"SCREW": {"type": "fastener", "standard": "ISO 4762 M5x20"}}))
    assert "SCREW" in r["locked"], r

    # the file for the viewer: disassembly order, distances that clear, never over a plan made by hand
    out = A.assembly(m, write=True)
    with open(out["written"], encoding="utf-8") as f:
        e = json.load(f)
    assert [s["parts"][0][:3] for s in e["steps"]] == ["SCR", "LID", "BLO"] and e["steps"][0]["direction"] == [0, 0, 1]
    assert e["steps"][0]["distance"] > e["steps"][1]["distance"] > 20 and e["steps"][1]["assemblyName"] == "Put on LID", e["steps"]
    with open(out["written"], "w", encoding="utf-8") as f:
        json.dump({"steps": []}, f)
    try:
        A.assembly(m, write=True)
        raise SystemExit("a plan made by hand was overwritten")
    except ValueError:
        pass
    print("test_assembly: ok")



if __name__ == "__main__":
    main()
