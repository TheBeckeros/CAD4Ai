"""python viewer/tests/test_meshcache_server.py : native mesh packs; a STEP is converted by the server."""
import http.client
import json
import os
import sys
import tempfile
import threading
import time
from unittest.mock import patch
from urllib.parse import quote

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/ (the tests live in viewer/tests/)
sys.path.insert(0, HERE)
import server as S  # noqa: E402

S.Handler.log_message = lambda *a: None

with tempfile.TemporaryDirectory() as t, patch.dict(os.environ):
    S.STATE["data"] = t
    S.assist.APP_HOME = os.path.join(t, "home")
    os.environ["CAD4AI_HOME"] = S.assist.APP_HOME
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
    assert header["v"] == 2 and [p["name"] for p in header["parts"]] == [name]
    assert req("POST", native_q, pack)[0] != 200   # the browser no longer stores meshes

    # a STEP is converted by the server once (with or without native=1); the browser no longer reads STEP
    step = native.write_step(folder, os.path.join(t, "skutecny.step"))
    # the server keeps meshes in memory: the same bytes without the files, and not more than its limit
    folder_meshes = os.path.join(native.folder_of(folder), "mesh")
    assert native.MESH_MEMO and native._MEMO_SIZE[0] == sum(map(native._mesh_bytes, native.MESH_MEMO.values()))
    keep = native.pack(folder)
    away = [os.path.join(folder_meshes, n) for n in os.listdir(folder_meshes) if "-q" in n]
    for n in away:
        os.rename(n, n + "x")
    assert native.pack(folder, cached_only=True) == keep
    for n in away:
        os.rename(n + "x", n)
    limit, native.MESH_MEMO_MAX = native.MESH_MEMO_MAX, 1
    native.MESH_MEMO.clear()
    native._MEMO_SIZE[0] = 0
    assert native.pack(folder) == keep and len(native.MESH_MEMO) == 1
    native.MESH_MEMO_MAX = limit

    # /api/wait: silent while nothing changes, answers at once when a side file or the model does
    S.open_model(folder)
    sig = json.loads(req("GET", "/api/wait?sig=")[1])["sig"]
    t0 = time.time()
    assert json.loads(req("GET", f"/api/wait?ms=400&sig={sig}")[1])["sig"] == sig and time.time() - t0 >= 0.35
    threading.Timer(0.3, lambda: open(os.path.splitext(folder)[0] + ".parts.json", "w").write("{}")).start()
    t0 = time.time()
    assert json.loads(req("GET", f"/api/wait?ms=9000&sig={sig}")[1])["sig"] != sig and 0.2 < time.time() - t0 < 3
    os.remove(os.path.splitext(folder)[0] + ".parts.json")

    step_q = "/api/meshcache?path=" + quote(step)
    status, converted = req("GET", step_q + "&native=1")
    assert status == 200, converted
    assert req("GET", step_q + "&native=1") == (200, converted)
    end = 4 + int.from_bytes(converted[:4], "little")
    assert [p["name"] for p in json.loads(converted[4:end])["parts"]] == [p.name for p in core.load(step)]
    assert req("GET", step_q) == (200, converted)
    srv.shutdown()
    srv.server_close()
print("test_meshcache_server: ok")
