"""python viewer/tests/test_opened_server.py : a model opened by a person is recorded for Claude, one opened by curl is not."""
import http.client
import json
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/ (the tests live in viewer/tests/)
sys.path.insert(0, HERE)
import server as S  # noqa: E402

S.Handler.log_message = lambda *a: None

with tempfile.TemporaryDirectory() as t:
    S.STATE["data"] = os.path.join(t, "data")
    step, script, bare = (os.path.join(t, n) for n in ("plate.step", "plate.py", "bought.step"))
    for path, text in ((step, "x"), (script, 'result.export("plate.step")\n'), (bare, "x")):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def open_model(path, **headers):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("POST", "/api/open", body=json.dumps({"path": path}), headers=headers)
        assert c.getresponse().status == 200
        c.close()

    def opened():
        return S.read_json(os.path.join(S.STATE["data"], "opened.json"), None)

    open_model(step)  # no Origin: Claude's curl
    assert opened() is None

    browser = {"Origin": f"http://127.0.0.1:{port}"}
    open_model(step, **browser)
    first = opened()
    assert first["path"] == step and first["script"] == script and first["id"], first

    open_model(bare, **browser)
    second = opened()
    assert second["path"] == bare and "script" not in second and second["id"] != first["id"], second
    srv.shutdown()
    srv.server_close()
print("test_opened_server: ok")
