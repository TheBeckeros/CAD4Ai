"""python viewer/test_meshcache_server.py : native mesh packs and the legacy versioned STEP mesh cache."""
import http.client
import json
import os
import sys
import tempfile
import threading
import time
from unittest.mock import patch
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import server as S  # noqa: E402

S.Handler.log_message = lambda *a: None

with tempfile.TemporaryDirectory() as t, patch.dict(os.environ):
    S.STATE["data"] = t
    S.assist.APP_HOME = os.path.join(t, "home")
    os.environ["CAD4AI_HOME"] = S.assist.APP_HOME
    step = os.path.join(t, "part.step")
    with open(step, "w") as f:
        f.write("ISO-10303-21; version 1")
    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, body=None, ctype="application/octet-stream"):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        c.request(method, path, body=body, headers={"Content-Type": ctype} if body is not None else {})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data

    q = "/api/meshcache?path=" + quote(step)
    st, data = req("GET", q)
    assert st == 404, st
    key = json.loads(data)["key"]
    mesh = b"\x05\x00\x00\x00{}   " + bytes(range(256)) * 10
    assert req("POST", f"{q}&key={key}", mesh)[0] == 200
    st, data = req("GET", q)
    assert st == 200 and data == mesh, st

    # the file changes: the old mesh is not served, and a mesh for the old version is refused
    time.sleep(0.05)
    with open(step, "w") as f:
        f.write("ISO-10303-21; version 2")
    st, data = req("GET", q)
    assert st == 404 and json.loads(data)["key"] != key
    assert req("POST", f"{q}&key={key}", mesh)[0] == 409
    assert req("GET", "/api/meshcache?path=" + quote(os.path.join(t, "x.txt")))[0] == 404

    # The server builds native meshes itself, on a cold request and from the saved cache on the next one.
    import cadquery as cq
    from cadtools import core, native
    name = "ŠROUB M5 č.1"
    model = cq.Assembly(name="sestava")
    model.add(cq.Workplane().box(6, 5, 4), name=name, color=cq.Color(0.5, 0.5, 0.5))
    folder = native.save(model, os.path.join(t, "Moje modely", "držák.cad4ai"))
    native_q = "/api/meshcache?path=" + quote(folder)
    status, pack = req("GET", native_q)
    assert status == 200, pack
    assert req("GET", "/api/meshcache?path=" + quote(os.path.join(folder, "manifest.json"))) == (200, pack)
    end = 4 + int.from_bytes(pack[:4], "little")
    header = json.loads(pack[4:end])
    assert header["v"] == 1 and [p["name"] for p in header["parts"]] == [name]
    assert req("POST", native_q, pack)[0] == 409
    status, result = req("GET", "/api/stepcolors?path=" + quote(folder))
    assert status == 200
    assert json.loads(result) == {"names": [name], "colors": {name: header["parts"][0]["color"]}}

    # STEP can opt into server tessellation; its older client-side cache remains independent.
    step = native.write_step(folder, os.path.join(t, "skutecny.step"))
    step_q = "/api/meshcache?path=" + quote(step)
    status, converted = req("GET", step_q + "&native=1")
    assert status == 200, converted
    assert req("GET", step_q + "&native=1") == (200, converted)
    end = 4 + int.from_bytes(converted[:4], "little")
    assert [p["name"] for p in json.loads(converted[4:end])["parts"]] == [p.name for p in core.load(step)]
    assert req("GET", step_q)[0] == 404
    srv.shutdown()
    srv.server_close()
print("test_meshcache_server: ok")
