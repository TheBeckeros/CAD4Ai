"""The start page's list of recent models, their pictures, and the named / kept versions with what they changed.
Run: python tests/test_recent.py"""
import base64
import http.client
import json
import os
import sys
import tempfile
import threading
import time
from urllib.parse import quote

HOME = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = HOME
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cadquery as cq  # noqa: E402
import server as S  # noqa: E402
from cadtools import native  # noqa: E402

t = tempfile.mkdtemp()
S.STATE["data"] = tempfile.mkdtemp()
srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def req(path, body=None):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=30)
    c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {"Content-Type": "application/json"})
    r = c.getresponse()
    raw = r.read()
    return r.status, (json.loads(raw) if "json" in r.getheader("Content-Type") else raw)


def model(name, x=0.0, h=5, extra=False):
    a = cq.Assembly(name="m")
    a.add(cq.Workplane("XY").box(20, 20, h), name="PLATE")
    a.add(cq.Workplane("XY").box(2, 2, 9), name="PIN", loc=cq.Location((x, 0, 0)))
    if extra:
        a.add(cq.Workplane("XY").box(1, 1, 1), name="CUBE", loc=cq.Location((0, 0, 30)))
    return native.save(a, os.path.join(t, name))


def show(path):
    S.open_model(path)
    return req("/api/latest")[1]


a, b = model("alfa.cad4ai"), model("beta.cad4ai")
va = show(a)["version"]
show(b)
items = req("/api/recent")[1]["items"]
assert [e["name"] for e in items] == ["beta", "alfa"], items

# pictures: only a small JPEG, only of a model on screen or in the list
jpg = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8" + b"0" * 50).decode()
assert req("/api/thumb", {"image": jpg, "parts": 2, "path": a})[0] == 200
assert req("/api/thumb", {"image": jpg, "path": os.path.join(t, "nobody.cad4ai")})[0] == 404
assert req("/api/thumb", {"image": "data:image/png;base64,AAAA"})[0] >= 400
e = next(e for e in req("/api/recent")[1]["items"] if e["name"] == "alfa")
assert e["thumb"] and e["parts"] == 2
assert req("/api/recent/thumb?path=" + quote(a))[1][:2] == b"\xff\xd8"

# a pinned model stays first, a forgotten one leaves the list and keeps its files
req("/api/recent/change", {"path": a, "pinned": True})
assert [e["name"] for e in req("/api/recent")[1]["items"]] == ["alfa", "beta"]
req("/api/recent/change", {"path": b, "forget": True})
assert [e["name"] for e in req("/api/recent")[1]["items"]] == ["alfa"] and os.path.isdir(b)

# versions: what changed, a name, kept when the history is trimmed
show(a)
for k in ({"x": 3.0}, {"x": 3.0, "h": 6}, {"x": 3.0, "h": 6, "extra": True}):
    time.sleep(0.02)
    model("alfa.cad4ai", **k)
    req("/api/latest")
hist = req("/api/history")[1]
assert len(hist) == 4 and hist[0]["id"] == va and hist[0]["changes"] is None
assert [sorted(h["changes"]) for h in hist[1:]] == [["moved"], ["reshaped"], ["added"]], [h["changes"] for h in hist]
assert hist[1]["changes"]["moved"]["names"] == ["PIN"] and hist[3]["parts"] == 3
assert req("/api/history/name", {"id": va, "name": "  first   idea "})[1]["name"] == "first idea"
assert req("/api/history/name", {"id": "123", "name": "x"})[0] == 404
S.prune_history(S.history_dir(a), 1)
left = [h["id"] for h in req("/api/history")[1]]
assert left == [va, hist[3]["id"]], left

# the page opened for the first time knows the models from their kept versions
os.remove(os.path.join(HOME, "recent.json"))
assert "alfa" in [e["name"] for e in req("/api/recent")[1]["items"]]
print("test_recent: ok")
