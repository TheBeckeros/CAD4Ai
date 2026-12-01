"""python viewer/tests/test_origin_server.py : self-check that a foreign web page cannot POST to the viewer."""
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
    S.STATE["data"] = t
    S.CLAUDE_MD = os.path.join(t, "CLAUDE.md")  # never the real one
    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    host = f"127.0.0.1:{port}"

    def post(path, body, **headers):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("POST", path, body=json.dumps(body), headers=headers)
        status = c.getresponse().status
        c.close()
        return status

    def md():
        return open(S.CLAUDE_MD, encoding="utf-8").read() if os.path.isfile(S.CLAUDE_MD) else None

    # foreign pages: another site, a sandboxed iframe / file page ("null"), another port of this PC
    for origin in ("https://evil.example", "null", f"http://127.0.0.1:{port + 1}"):
        for path in ("/api/claudemd", "/api/plugin/action", "/api/data", "/api/canvas/ops", "/api/nothing"):
            status = post(path, {"text": "OWNED"}, **{"Origin": origin, "Content-Type": "text/plain"})
            assert status == 403, (origin, path, status)
    assert md() is None

    # no Origin (curl, hooks, scripts)
    assert post("/api/claudemd", {"text": "curl"}) == 200 and md() == "curl"
    # DNS rebinding: a foreign name pointed at 127.0.0.1 is "same origin" but still names itself in Host
    for h in (f"evil.example:{port}", f"rebind.attacker.test:{port}"):
        assert post("/api/claudemd", {"text": "OWNED"}, Host=h, Origin=f"http://{h}") == 403, h
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("GET", "/api/claudemd", headers={"Host": h})
        assert c.getresponse().status == 403, h
        c.close()
    assert md() == "curl"
    for h in ("127.0.0.1", "[::1]:80", "localhost", "10.0.0.5:8080"):
        assert S.host_ok(h), h
    # the viewer's own pages: Origin matches Host, on this PC, under "localhost", or a tablet's LAN address
    for h in (host, f"localhost:{port}", f"192.168.1.20:{port}"):
        assert post("/api/claudemd", {"text": h}, Host=h, Origin=f"http://{h}") == 200 and md() == h, h
    srv.shutdown()
    srv.server_close()
print("test_origin_server: ok")
