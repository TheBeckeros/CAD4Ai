"""drawing --assembly: every item number points at the part it means, where that part is seen. Run: python tests/test_asmdraw.py"""
import json
import os
import sys
import tempfile

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
import numpy as np  # noqa: E402
from cadtools import asmdraw as A  # noqa: E402
from cadtools import native  # noqa: E402
from cadtools.parts import part  # noqa: E402


def main():
    a, d = cq.Assembly(name="m"), tempfile.mkdtemp()
    base = cq.Workplane("XY").box(100, 80, 20).cut(cq.Workplane("XY").box(30, 30, 10).translate((0, 0, 5)))
    lid = cq.Workplane("XY").box(100, 80, 6).translate((0, 0, 13.05))
    a.add(base, name="BASE")
    a.add(lid, name="LID")
    a.add(cq.Workplane("XY").box(20, 20, 9).translate((0, 0, 4.6)), name="CORE")        # shut in under the lid
    for i, (x, y) in enumerate(((-40, -30), (40, -30), (-40, 30), (40, 30))):
        a.add(part("ISO 4762 M6x20"), name=f"S{i}", loc=cq.Location((x, y, 16.1)))
    m = native.save(a, os.path.join(d, "m.cad4ai"))
    with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": {f"S{i}": {"type": "fastener", "standard": "ISO 4762 M6x20"} for i in range(4)} | {"BASE": {"material": "S235"}}}, f)

    (sh,), r = A.sheet(m)
    assert r["items"] == 4 and r["numbered"] == 3 and r["hidden"] == ["CORE"], r
    texts = [v for t, _, v in sh.items if t == "text"]
    words = [v[2] for v in texts]
    assert "ISO 4762 M6x20" in words and "BASE" in words and "S235" in words
    balls = {v[2]: v for v in texts if v[4] == "middle"}
    assert set(balls) == {"1", "2", "4"} or len(balls) == 3, balls

    # the ends of the leaders lie on the parts they name: looked up in the picture of who is seen where
    ids = {}
    keep = A._numbers
    A._numbers = lambda sh, at, box: ids.update(at) or keep(sh, at, box)
    seen = {}
    pic = A._anchors
    A._anchors = lambda tris, group, R, n, px=900: seen.update(pic(tris, group, R, n, px)) or seen
    A.sheet(m)
    A._numbers, A._anchors = keep, pic
    rows = A.items(m, A.bom.bom(m))
    top = {g: rows[g][2] for g in seen}
    assert set(top.values()) == {"BASE", "LID", "ISO 4762 M6x20"} and all(rad > .3 for _, rad in seen.values()), (top, seen)
    for _, _, v in sh.items:
        if isinstance(v, np.ndarray):
            assert v.min() >= 9.9 and v[:, 0].max() <= sh.w - 9.9 and v[:, 1].max() <= sh.h - 9.9

    # leaders of one side do not cross
    lines = [v for t, k, v in sh.items if t == "line" and k == "dim" and len(v) == 2 and abs(v[0] - v[1]).min() > .5]
    side = lambda p, q, o: np.sign((q[0] - p[0]) * (o[1] - p[1]) - (q[1] - p[1]) * (o[0] - p[0]))  # noqa: E731
    cross = sum(1 for i, a_ in enumerate(lines) for b in lines[i + 1:] if side(*a_, b[0]) != side(*a_, b[1]) and side(*b, a_[0]) != side(*b, a_[1]))
    assert cross == 0, cross

    # taken apart, what was shut in is seen too
    out = A.write(m, os.path.join(d, "x.html"), exploded=True)
    assert out["numbered"] == 4 and not out["hidden"] and os.path.getsize(out["file"]) > 5000, out
    A.write(m, os.path.join(d, "x.dxf"))
    print("test_asmdraw: ok")


if __name__ == "__main__":
    main()
