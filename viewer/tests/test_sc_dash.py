"""python viewer/tests/test_sc_dash.py : the dashboard beside SolidCraft (cadtools.sc.dash), without a window.

pace      SolidCraft is asked only while a page is open, every second, and less often while it is closed or full
server    the routes: state, select, follow; a saved preview and a restored version reach SolidCraft
look      (with SolidCraft) the design in front and the selected parts by name, both ways; a foreign design
"""
import http.client
import json
import os
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_SC_SERVE"] = "0"
os.environ["CAD4AI_SC_SYNC"] = "0"

import cadquery as cq  # noqa: E402
import server as S  # noqa: E402
from cadtools import native  # noqa: E402
from cadtools.sc import bridge, client, dash, serve, writer  # noqa: E402

S.Handler.log_message = lambda *a: None
TMP = tempfile.mkdtemp()


def _model(name="skrin", extra=()):
    a = cq.Assembly(name="TOP")
    a.add(cq.Workplane("XY").box(10, 10, 2), name="DESKA")
    for i in range(2):      # the same name twice: the model calls the second one SROUB~2
        s = cq.Assembly(name=f"STRANA_{i}")
        s.add(cq.Workplane("XY").cylinder(5, 1), name="SROUB")
        a.add(s, loc=cq.Location(cq.Vector(i * 5, 0, 3)))
    two = cq.Workplane("XY").pushPoints([(0, 0), (30, 0)]).box(2, 2, 2, combine=False)
    a.add(cq.Compound.makeCompound(two.vals()), name="PAR", loc=cq.Location(cq.Vector(0, 20, 0)))
    return native.save(a, os.path.join(TMP, name + native.EXT))


def test_pace():
    looks, keep = [], dash.look
    fail = [None]

    def look():
        looks.append(1)
        if fail[0]:
            raise fail[0]
        return {"ok": True, "design": "x", "model": None, "selected": []}
    dash.look = look
    try:
        assert not dash.step() and not looks, "nobody asked"
        assert dash.ask() == {"ok": False, "reason": "connecting to SolidCraft ...", "selected": []}
        t = time.time()
        assert dash.step(t) and dash.step(t + 0.5) and len(looks) == 1
        assert dash.ask()["ok"] and dash.ask()["design"] == "x"
        dash.select(["DESKA"])
        assert dash.step(t + 0.6) and len(looks) == 2, "a click here does not wait for the next second"
        os.remove(dash._file("select.json"))
        fail[0] = client.Busy(client.BUSY)
        pauses, now = [], t + 2
        for _ in range(5):
            dash.step(now)
            pauses.append(round(dash._next - now))
            now = dash._next + 0.01
        assert pauses == [3, 6, 12, 15, 15], pauses
        s = dash.ask()
        assert not s["ok"] and s["reason"] == client.BUSY
        fail[0] = None
        dash.step(now)
        assert dash.ask()["ok"] and dash._pause == dash.EVERY
        serve._write(dash._file("want.json"), {"t": time.time() - 60})
        n = len(looks)
        assert not dash.step(now + 100) and len(looks) == n, "the page is closed"
    finally:
        dash.look = keep


def test_server():
    m = _model("sledovany")
    S.STATE["data"] = tempfile.mkdtemp()
    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def call(path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=60)
        c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body),
                  {"Content-Type": "application/json"})
        r = c.getresponse()
        return r.status, json.loads(r.read())
    try:
        dash._asked = 0.0
        assert call("/api/sc/state")[0] == 200 and dash.wanted()
        assert call("/api/sc/select", {"parts": ["DESKA"]})[0] == 200
        assert serve._read(dash._file("select.json")) == {"parts": ["DESKA"]}
        os.remove(dash._file("select.json"))
        assert call("/api/sc/follow", {"path": os.path.join(TMP, "neni.cad4ai")})[0] == 404
        keep = S.STATE["data"]
        assert call("/api/sc/follow", {"path": m})[0] == 200 and call("/api/latest")[1]["path"] == m
        assert S.STATE["data"] == keep, "only the dashboard's own server changes its folder"
        told, keep = [], native._to_solidcraft
        native._to_solidcraft = told.append
        try:
            S.show_in_solidcraft(S.current())
            time.sleep(0.2)
            assert told == [m], told
            first = call("/api/history")[1][0]["id"]
            assert call("/api/history/restore", {"id": first})[0] == 200
            time.sleep(0.2)
            assert told == [m, m], told
        finally:
            native._to_solidcraft = keep
    finally:
        srv.shutdown()


def test_data_dir():
    """Notes of the dashboard go to the chat that works on the model."""
    d = os.path.join(TMP, "projekt")
    os.makedirs(os.path.join(d, ".CAD4Ai", "s-1"))
    assert dash.data_dir(os.path.join(d, "x.cad4ai")) == os.path.join(d, ".CAD4Ai", "s-1")
    assert dash.data_dir(None).endswith("dashboard")


def test_look():
    if not client.find_cli():
        print("  look: skipped (SolidCraft is not installed)")
        return
    m = _model()
    r = writer.write_parts(m)
    path = bridge.design_path(m)
    bridge._create(r, path)
    assert dash.model_of(path) == m and dash.model_of(os.path.join(TMP, "x.sc")) is None and dash.model_of(None) is None
    keep = bridge.connect
    serve.register(bridge.key_of(r["folder"]), m)
    serve.register("gone", os.path.join(TMP, "smazany.cad4ai"))
    assert dash.folders() == [serve.ROOT, r["folder"]], dash.folders()   # else SolidCraft hides the design's path
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        class Same:
            def __enter__(self):
                return c

            def __exit__(self, *_):
                pass
        bridge.connect = lambda _f: Same()
        try:
            s = dash.look()
            assert s["ok"] and s["model"] is None and s["selected"] == [], s      # an empty design of SolidCraft's
            c.tool("open", {"path": path})
            s = dash.look()
            assert s["model"] == m and s["selected"] == [], s
            names = [p["name"] for p in native.parts_list(m)]
            assert names == ["DESKA", "SROUB", "SROUB~2", "PAR#1", "PAR#2"], names
            for n in names:
                dash.select([n])
                assert dash.look()["selected"] == [n], (n, dash.look())
            dash.select(names)
            assert dash.look()["selected"] == names
            dash.select([])
            assert dash.look()["selected"] == []
            # picked in SolidCraft: a face, and a component in its Browser
            c.call("select.set", {"items": [{"type": "face", "body": "SROUB~2", "index": 0}]})
            assert dash.look()["selected"] == ["SROUB~2"]
            comp = next(k for k in c.call("component.list", {"compact": True})["components"] if k["name"] == "SROUB~2")
            c.call("select.set", {"items": [{"type": "body", "name": "SROUB~2"}]})
            p = c.call("selection.get", {})["items"][0]["occurrence_path"]
            c.call("select.set", {"items": [{"type": "occurrence", "path": p}]})
            assert dash.look()["selected"] == ["SROUB~2"], (comp, c.call("selection.get", {}))
            # a part that is gone from the design: said, not fatal for the next look
            dash.select(["NENI"])
            try:
                dash.look()
                raise AssertionError("SolidCraft selected a part it does not have")
            except client.ScError:
                pass
            assert dash.look()["ok"]
        finally:
            bridge.connect = keep


if __name__ == "__main__":
    want = sys.argv[1:]
    for n, f in list(globals().items()):
        if n.startswith("test_") and (not want or n[5:] in want):
            f()
            print(n[5:] + ": ok", flush=True)
    print("OK")
