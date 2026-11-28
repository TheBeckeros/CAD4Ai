"""python viewer/test_meshcache_server.py : the viewer's mesh cache keeps only meshes of the file version they came from."""
import http.client
import json
import os
import sys
import tempfile
import threading
import time
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import server as S  # noqa: E402

S.Handler.log_message = lambda *a: None

with tempfile.TemporaryDirectory() as t:
    S.STATE["data"] = t
    S.assist.APP_HOME = os.path.join(t, "home")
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
    # only STEP files
    assert req("GET", "/api/meshcache?path=" + quote(os.path.join(t, "x.txt")))[0] == 404
    srv.shutdown()
    srv.server_close()
print("test_meshcache_server: ok")
