"""subd.Cage.tune: the points a person pulls in the viewer are kept beside the script and come back in every build; a pull that cannot be
built changes nothing. Run: python tests/test_cage_pull.py"""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading

HOME = tempfile.mkdtemp()
os.environ.update(CAD4AI_HOME=HOME, CAD4AI_LIVE="0")
VIEWER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, VIEWER)

SCRIPT = """import sys
sys.path.insert(0, %r)
import cadquery as cq
from cadtools import subd as S
R = 30.0  # radius [mm]
DIV = 2  # cage cells [-]
c = S.box((R, R, R), div=(DIV, 2, 2))
c.tune("BODY", loc=cq.Location((0, 0, 10)))
b = c.solid()
if c.size()[0][2] > 60:
    raise ValueError("too tall for the machine")
a = cq.Assembly(name="m")
a.add(b.solid, name="BODY", loc=cq.Location((0, 0, 10)))
a.export("m.cad4ai")
""" % VIEWER


def main():
    import numpy as np
    from cadtools import native, subd
    import server as S
    d = tempfile.mkdtemp()
    script, side = os.path.join(d, "m.py"), os.path.join(d, "m.cage.json")
    with open(script, "w", encoding="utf-8") as f:
        f.write(SCRIPT)

    def build(old=None, new=None):
        if old:
            with open(script, encoding="utf-8") as f:
                src = f.read()
            assert old in src
            with open(script, "w", encoding="utf-8") as f:
                f.write(src.replace(old, new))
        r = subprocess.run([sys.executable, "-B", script], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert not r.returncode, r.stderr[-600:]
        return r.stdout

    def rec():
        with open(side, encoding="utf-8") as f:
            return json.load(f)["BODY"]

    def height():
        b = next(p for p in native.parts_list(os.path.join(d, "m.cad4ai")) if p["name"] == "BODY")["bbox"]
        return b[5] - b[2]
    build()
    r0, h0 = rec(), height()
    assert r0["moves"] == [] and r0["loc"][11] == 10 and len(r0["points"]) == 26

    # the matrix for the page gives the points of the real surface
    M = subd.preview_matrix(r0)
    c = subd.Cage(r0["points"], r0["faces"])
    c.P[3] += (1, 2, 3)
    L = c.sample(3)[0]
    got = np.array([sum(M["val"][k] * c.P[M["col"][k]] for k in range(M["start"][i], M["start"][i + 1])) for i in range(0, len(L), 37)])
    assert np.abs(got - L[::37]).max() < 1e-3 and max(map(max, M["quads"])) < len(L)

    S.STATE["data"] = tempfile.mkdtemp()
    S.open_model(os.path.join(d, "m.cad4ai"))
    srv = S.ViewerServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def req(path, body=None):
        k = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=120)
        k.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {"Content-Type": "application/json"})
        x = k.getresponse()
        return x.status, json.loads(x.read())
    assert "BODY" in req("/api/cages")[1] and req("/api/cage/surface?name=NOBODY")[0] == 404
    assert req("/api/latest")[1]["cagesMtimeMs"]
    top = int(np.argmax([p[2] - .01 * (abs(p[0]) + abs(p[1])) for p in r0["points"]]))   # the middle of the upper side
    ok = req("/api/cage", {"name": "BODY", "moves": [{"i": top, "d": [0, 0, 12]}]})[1]
    assert ok["ok"], ok
    h1 = height()
    assert h1 > h0 + 3 and rec()["moves"][0]["i"] == top, (h0, h1)
    assert req("/api/history")[1][-1]["label"].startswith("shape of BODY")

    # a pull the script refuses: the reason, and everything as before
    with open(side, "rb") as f:
        before = f.read()
    no = req("/api/cage", {"name": "BODY", "moves": [{"i": top, "d": [0, 0, 200]}]})[1]
    assert not no["ok"] and "too tall" in no["error"], no
    with open(side, "rb") as f:
        assert f.read() == before
    assert height() == h1
    assert not req("/api/cage", {"name": "BODY", "moves": [{"i": 999, "d": [0, 0, 1]}]})[1]["ok"]

    # a preview of a parameter shows the pulled shape and writes nothing
    pv = req("/api/params/preview", {"values": {"R": 32}})[1]
    assert pv["ok"], pv
    with open(side, "rb") as f:
        assert f.read() == before
    req("/api/params/discard", {})

    # another size: the same point; another cage: the nearest point; none near: said aloud
    build("R = 30.0", "R = 33.0")
    assert rec()["moves"][0]["i"] == top and rec()["moves"][0]["at"][2] == 16.5 and height() > h1
    out = build("DIV = 2", "DIV = 4")
    m = rec()["moves"]
    assert len(m) == 1 and rec()["points"][m[0]["i"]] == [0.0, 0.0, 16.5] and "left out" not in out, m
    out = build('S.box((R, R, R), div=(DIV, 2, 2))', 'S.box((R, R, R), div=(3, 3, 3), at=(0, 0, 40))')
    assert "1 of 1 hand-pulled points" in out and rec()["moves"] == [], out
    print("test_cage_pull: ok")


if __name__ == "__main__":
    main()
