"""python viewer/tests/test_views.py : the labelled 2x2 picture (cadtools/views.py).

Names sit on what is seen of a part; a part behind another one gets no name, and a highlighted one is reported."""
import os
import sys
import tempfile

import numpy as np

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
        # without numba and without a graphics driver: the same names on the same places, drawn by matplotlib
        from cadtools.insight import render
        first, render._can, render._own = render.can_vtk(), False, False
        r = views.render(p, size=600, out=os.path.join(tmp, "plain.png"))
        assert r["labels"] == 6, r
        assert views.render(p, size=600, highlight=["INSIDE"], out=os.path.join(tmp, "plain2.png"))["not_visible"] == ["INSIDE"]
        render._can, render._own = first, None
        # detail views: --focus frames the named parts (others grey, cut to the frame), --clip cuts the model by a plane
        f = views.render(p, size=600, focus=["INSIDE"], highlight=["INSIDE"])
        assert "not_visible" not in f, f          # the box around it is cut away by the frame
        assert all(abs(abs(v) - 15) < 1e-6 for v in f["frame"][0] + f["frame"][1]), f["frame"]   # +-5 and a 10 mm margin
        c = views.render(p, size=600, clip="x<=0", highlight=["INSIDE"])
        assert "not_visible" not in c and c["clip"] == "x<=0", c
        tri = views.clip_triangles(np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0]], float), np.array([[0, 1, 2]]), 0, "<=", 5.0)
        assert abs(tri[0][:, 0].max() - 5) < 1e-9 and len(tri[1]) == 2, tri   # a triangle cut into a quad (2 triangles)
        try:
            views.render(p, size=600, clip="w<3")
            raise AssertionError("a bad clip must be refused")
        except ValueError:
            pass
        # several pictures in a row: the first is still there when it is looked at (self-enhance 98), the folder does not grow for ever
        first = views.render(p, size=200)["image"]
        more = [views.render(p, size=200 + 2 * k)["image"] for k in range(1, 5)]
        assert os.path.isfile(first) and all(map(os.path.isfile, more))
        for k in range(5, 6 + views.KEEP):
            views.render(p, size=200 + 2 * k)
        assert not os.path.isfile(first) and len(os.listdir(os.path.dirname(first))) == views.KEEP
        # the driver broke after it had worked: the process that went down while drawing left its file, the next one draws without it
        from cadtools.insight import render
        mark = render._mark()
        os.makedirs(os.path.dirname(mark), exist_ok=True)
        for age, want in ((60, False), (0, True)):               # an old file: it died; a fresh one: somebody is drawing right now
            with open(mark, "w", encoding="utf-8") as f:
                f.write("yes")
            t = mark + ".4711.trying"
            open(t, "w").close()
            os.utime(t, (os.path.getmtime(t) - age,) * 2)
            render._can = None
            assert render.can_vtk() is want, (age, want)
        render._can = None
        with open(mark, "w", encoding="utf-8") as f:             # a yes is good for a day, then it is tried again
            f.write("yes")
        os.utime(mark, (os.path.getmtime(mark) - 90000,) * 2)
        os.remove(t)
        real, render._PROBE = render._PROBE, "import os; os._exit(3)"
        assert render.can_vtk() is False
        render._PROBE, render._can = real, None
        os.remove(mark)
        from cadtools import speed
        speed.STORE.close()   # Windows: an open database keeps the folder
    print("OK")


if __name__ == "__main__":
    main()
