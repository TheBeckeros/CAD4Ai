"""python viewer/tests/test_views.py : the labelled 2x2 picture (cadtools/views.py).

Names sit on what is seen of a part; a part behind another one gets no name, and a highlighted one is reported."""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")
        import cadquery as cq
        from cadtools import native, views
        a = cq.Assembly(name="V")
        a.add(cq.Workplane("XY").box(60, 60, 60), name="BOX")
        a.add(cq.Workplane("XY").box(10, 10, 10), name="INSIDE")
        a.add(cq.Workplane("XY").box(20, 20, 20), name="TOP", loc=cq.Location((0, 0, 40)))
        p = native.save(a, os.path.join(tmp, "views.cad4ai"))
        assert [n for n, _, _ in views.meshes(p)] == ["BOX", "INSIDE", "TOP"]
        top = views.meshes(p)[2][1]
        assert abs(top[:, 2].max() - 50) < 1e-4, "points are in model coordinates"
        r = views.render(p, size=600)
        assert r["labels"] == 6, r   # BOX and TOP, from the front, the top and the right
        assert views.render(p, size=600) == {**{k: r[k] for k in ("ok", "image", "px")}, "cached": True}
        assert views.render(p, size=600, highlight=["INSIDE"])["not_visible"] == ["INSIDE"]
        assert "not_visible" not in views.render(p, size=600, highlight=["TOP"])
        from PIL import Image
        red = [c for c in Image.open(views.render(p, size=600, highlight=["TOP"])["image"]).convert("RGB").getcolors(10 ** 6)
               if c[1][0] > 120 and c[1][0] > 2 * c[1][1]]
        assert red, "the highlighted part is red"
        # a computer without a graphics driver: the same names on the same places, drawn by matplotlib
        from cadtools.insight import render
        first, render._can = render.can_vtk(), False
        r = views.render(p, size=600, out=os.path.join(tmp, "plain.png"))
        assert r["labels"] == 6, r
        assert views.render(p, size=600, highlight=["INSIDE"], out=os.path.join(tmp, "plain2.png"))["not_visible"] == ["INSIDE"]
        render._can = first
        from cadtools import speed
        speed.STORE.close()   # Windows: an open database keeps the folder
    print("OK")


if __name__ == "__main__":
    main()
