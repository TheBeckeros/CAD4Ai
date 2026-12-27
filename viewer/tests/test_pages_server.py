"""The Build window's pages: the building guide, the steps of one part, the loads - and a plain word when there are none. Run: python tests/test_pages_server.py"""
import http.client
import json
import os
import sys
import tempfile
import threading
import urllib.parse

os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import cadquery as cq  # noqa: E402
import server as S  # noqa: E402
from cadtools import native  # noqa: E402

S.Handler.log_message = lambda *a: None
S.STATE["data"] = tempfile.mkdtemp()
d, a = tempfile.mkdtemp(), cq.Assembly(name="m")
a.add(cq.Workplane().box(60, 40, 20), name="LOW")
a.add(cq.Workplane().box(60, 40, 10).translate((0, 0, 15)), name="TOP")
m = native.save(a, os.path.join(d, "m.cad4ai"))
with open(os.path.join(d, "m.parts.json"), "w", encoding="utf-8") as f:
    json.dump({"parts": {n: {"material": "S235"} for n in ("LOW", "TOP")}}, f)
srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def ask(method, path, body=None):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=120)
    c.request(method, path, body=body)
    r = c.getresponse()
    out = r.status, r.read().decode("utf-8")
    c.close()
    return out


page = lambda **q: ask("GET", "/api/page?" + urllib.parse.urlencode(q))  # noqa: E731
assert ask("POST", "/api/open", json.dumps({"path": m}))[0] == 200
code, text = page(what="guide", lang="cs")
assert code == 200 and "Návod na výrobu".lower() in text.lower() and "data:image/png" in text, text[:300]
code, text = page(what="work", part="LOW", lang="en")
assert code == 200 and "Sheet 20 mm" in text, text[:300]
code, text = page(what="loads")
assert code == 200 and "Ask Claude" in text and "Traceback" not in text, text[:300]
with open(os.path.join(d, "m.loads.json"), "w", encoding="utf-8") as f:
    json.dump({"joined": ["LOW + TOP"], "loads": [{"name": "press", "on": "TOP", "at": "zmax", "kg": 50}]}, f)
code, text = page(what="loads")
assert code == 200 and "estimated pass" in text and "data:image/png" in text, text[:300]
code, text = page(what="work", part="<b>NOBODY</b>")
assert code == 200 and "<b>NOBODY" not in text, text[:300]                 # an error is shown as text, never as markup
for q in (dict(what="work"), dict(what="setup"), dict(what="work", part="--out"), dict(what="guide", part="LOW")):
    assert page(**q)[0] == 404, q
srv.shutdown()
srv.server_close()
print("OK")
