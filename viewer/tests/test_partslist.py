"""python viewer/tests/test_partslist.py : the parts of a model without its mesh (/api/partslist, the dashboard), and a
save that does not know the viewer's state leaves the saved one alone."""
import http.client
import json
import os
import sys
import tempfile
import threading
from urllib.parse import quote

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
import cadquery as cq  # noqa: E402
import project as PROJ  # noqa: E402
import server as S  # noqa: E402
from cadtools import core, native  # noqa: E402

S.Handler.log_message = lambda *a: None
T = tempfile.mkdtemp()


def near(a, b, tol=1e-3):
    return all(abs(x - y) < tol for x, y in zip(a, b, strict=True))


def test_names_and_sizes():
    sub = cq.Assembly(name="RAM")
    sub.add(cq.Workplane("XY").box(10, 20, 30), name="DESKA", color=cq.Color(1, 0, 0),
            loc=cq.Location(cq.Vector(100, 0, 0), cq.Vector(0, 0, 1), 90))
    a = cq.Assembly(name="TOP")
    a.add(sub)
    two = cq.Workplane("XY").pushPoints([(0, 0), (50, 0)]).box(4, 4, 4, combine=False)
    a.add(cq.Compound.makeCompound(two.vals()), name="PAR")
    m = native.save(a, os.path.join(T, "díly.cad4ai"))
    rows = native.parts_list(m)
    assert [r["name"] for r in rows] == [i.name for i in core.load(m)] == ["DESKA", "PAR#1", "PAR#2"], rows
    d = rows[0]
    assert near(d["bbox"], [90, -5, -15, 110, 5, 15]) and abs(d["vol"] - 6000) < 1e-3 and d["faces"] == 6, d
    assert near(d["com"], [100, 0, 0]) and near(d["color"], [1, 0, 0]) and d["path"][-1] == "RAM" and d["n"] == 1, d
    # the manifest knows the two solids of one part only together: the sum must stay right
    assert [r["n"] for r in rows] == [1, 2, 2] and abs(sum(r["vol"] for r in rows) - 6000 - 128) < 1e-3, rows
    return m


def test_server():
    m = test_names_and_sizes()
    S.STATE["data"] = tempfile.mkdtemp()
    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def get(path):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=120)
        c.request("GET", "/api/partslist?path=" + quote(path))
        r = c.getresponse()
        return r.status, json.loads(r.read())
    try:
        status, d = get(m)
        assert status == 200 and len(d["parts"]) == 3 and d["parts"][0]["name"] == "DESKA", d
        step = os.path.join(T, "kostka.step")
        cq.exporters.export(cq.Workplane("XY").box(3, 4, 5), step)
        status, d = get(step)      # converted once, as for the 3D view
        assert status == 200 and near(d["parts"][0]["bbox"], [-1.5, -2, -2.5, 1.5, 2, 2.5], 1e-2), d
        stl = os.path.join(T, "kostka.stl")
        open(stl, "w").close()
        assert get(stl)[0] == 415 and get(os.path.join(T, "neni.cad4ai"))[0] == 404
    finally:
        srv.shutdown()


def test_saved_state_is_kept():
    """Save in the SolidCraft panel or the dashboard knows no camera, dimensions or paint: those on disk stay."""
    root = os.path.join(T, "p")
    os.makedirs(root)
    cur, f = {"path": os.path.join(root, "model", "x.cad4ai")}, os.path.join(root, "viewer-state.json")

    def save(state):
        PROJ.write_data(root, cur, "model/x.cad4ai", "", [], state, [])
        with open(f, encoding="utf-8") as h:
            return json.load(h)
    save({"id": "1", "storage": {"meas": [1]}, "scene": {"explode": 0.5}, "camera": {"zoom": 2}})
    d = save({})
    assert d["storage"] == {"meas": [1]} and d["scene"] == {"explode": 0.5} and d["camera"] == {"zoom": 2} and d["id"] == "1", d
    d = save({"id": "2", "storage": {}, "params": {"pins": ["A"]}})
    assert d["storage"] == {} and d["scene"] == {"explode": 0.5} and d["params"] == {"pins": ["A"]} and d["id"] == "2", d


if __name__ == "__main__":
    for n, t in list(globals().items()):
        if n.startswith("test_"):
            t()
            print(n[5:] + ": ok")
    print("OK")
