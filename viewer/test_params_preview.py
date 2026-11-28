"""python viewer/test_params_preview.py : parameter preview leaves the files alone until it is saved."""
import http.client
import json
import os
import sys
import tempfile
import threading
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server as S  # noqa: E402

# every way a model script writes: CadQuery export, open(), pathlib, a zip library, rename of a temp file
SRC = '''import os, zipfile, pathlib
import cadquery as cq
SIZE = 10.0  # cube [mm]
HERE = os.path.dirname(os.path.abspath(__file__))
def p(n): return os.path.join(HERE, n)
asm = cq.Assembly(name="A")
asm.add(cq.Workplane().box(SIZE, SIZE, SIZE), name="cube")
asm.save(p("model.step"), "STEP")
with open(p("report.txt"), "w") as f:
    f.write(f"size {SIZE}")
with open(p("report.txt")) as f:
    assert f.read() == f"size {SIZE}", "a script reads back what it just wrote"
with zipfile.ZipFile(p("table.xlsx"), "w") as z:
    z.writestr("a", str(SIZE))
os.makedirs(p("out"), exist_ok=True)
pathlib.Path(p("out/cut.dxf")).write_text(str(SIZE))
pathlib.Path(p("side.tmp")).write_text(str(SIZE))
os.replace(p("side.tmp"), p("side.txt"))
if SIZE > 100:
    raise SystemExit("too big")
'''
OUTPUTS = ("model.step", "report.txt", "table.xlsx", "out/cut.dxf", "side.txt")

S.Handler.log_message = lambda *a: None

with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as d:
    S.STATE["data"] = t
    S.assist.APP_HOME = os.path.join(t, "home")
    script, step = os.path.join(d, "model.py"), os.path.join(d, "model.step")
    with open(script, "w", encoding="utf-8") as f:
        f.write(SRC)
    r = S.run_script(script)
    assert r["ok"], r

    def snap():
        return {n: open(os.path.join(d, n), "rb").read() for n in OUTPUTS + ("model.py",)}

    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def call(path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        c.request("GET" if body is None else "POST", path, body=None if body is None else json.dumps(body))
        res = c.getresponse()
        data = res.read()
        c.close()
        return res.status, json.loads(data)

    assert call("/api/open", {"path": step})[0] == 200
    saved = snap()

    # preview: nothing on disk changes, the viewer is pointed at the preview STEP
    status, r = call("/api/params/preview", {"values": {"SIZE": 20}})
    assert status == 200 and r["ok"], r
    assert snap() == saved, "preview must not touch the files"
    assert sorted(os.listdir(d)) == ["model.py", "model.step", "out", "report.txt", "side.txt", "table.xlsx"], os.listdir(d)
    latest = call("/api/latest")[1]
    assert latest["preview"] and os.path.normcase(latest["step"]) != os.path.normcase(step), latest
    shown = open(latest["step"], "rb").read()
    assert shown != saved["model.step"]
    params = call("/api/params")[1]
    assert params["preview"] == {"SIZE": 20} and params["params"][0]["value"] == 10.0, params

    # a failing preview keeps the previous one and touches nothing
    status, r = call("/api/params/preview", {"values": {"SIZE": 200}})
    assert status == 200 and not r["ok"] and "too big" in r["stderr"], r
    assert snap() == saved and call("/api/params")[1]["preview"] == {"SIZE": 20}

    # discard: back to the saved model
    assert call("/api/params/discard", {})[0] == 200
    latest = call("/api/latest")[1]
    assert not latest.get("preview") and os.path.normcase(latest["step"]) == os.path.normcase(step), latest
    assert call("/api/params/save", {})[0] == 409, "nothing to save"

    # save: exactly the previewed files, no rebuild
    assert call("/api/params/preview", {"values": {"SIZE": 30}})[1]["ok"]
    shown = open(call("/api/latest")[1]["step"], "rb").read()
    status, r = call("/api/params/save", {})
    assert status == 200 and r["ok"], r
    assert open(step, "rb").read() == shown, "the geometry on screen is what gets saved"
    now = snap()
    assert b"SIZE = 30.0" in now["model.py"], now["model.py"][:80]
    assert now["report.txt"] == b"size 30.0" and now["out/cut.dxf"] == b"30.0" and now["side.txt"] == b"30.0"
    assert now["table.xlsx"] != saved["table.xlsx"]
    assert not call("/api/latest")[1].get("preview")

    # the script changed by someone else: the old preview is dropped, not saved over it
    assert call("/api/params/preview", {"values": {"SIZE": 40}})[1]["ok"]
    S.write_params(script, {"SIZE": 50})
    os.utime(script, (os.path.getmtime(script) + 5,) * 2)
    assert not call("/api/latest")[1].get("preview")
    assert call("/api/params/save", {})[0] == 409
    assert b"SIZE = 50.0" in open(script, "rb").read()

    # a normal run in the same warm runner writes the real files again (redirect fully undone)
    assert S.run_script(script)["ok"] and open(os.path.join(d, "report.txt")).read() == "size 50.0"
    # the toolbar Save with a preview on screen saves what is shown, in place (no folder dialog)
    assert call("/api/params/preview", {"values": {"SIZE": 60}})[1]["ok"]
    shown = open(call("/api/latest")[1]["step"], "rb").read()
    status, r = call("/api/project/save", {"state": {}})
    assert status == 200 and r["ok"] and r["mode"] == "applied", r
    assert open(step, "rb").read() == shown and b"SIZE = 60.0" in open(script, "rb").read()

    # Save As with a preview: the new project holds what is shown, the original stays
    assert call("/api/params/preview", {"values": {"SIZE": 70}})[1]["ok"]
    shown = open(call("/api/latest")[1]["step"], "rb").read()
    saved = snap()
    with tempfile.TemporaryDirectory() as dest:
        status, r = call("/api/project/save", {"as": True, "dest": dest, "state": {}})
        assert status == 200 and r["mode"] == "created", r
        copy = os.path.join(r["path"], "model")
        assert snap() == saved, "Save As leaves the original alone"
        assert open(os.path.join(copy, "model.step"), "rb").read() == shown
        assert b"SIZE = 70.0" in open(os.path.join(copy, "model.py"), "rb").read()
        assert open(os.path.join(copy, "report.txt")).read() == "size 70.0"
        assert not call("/api/latest")[1].get("preview")

        # Save inside a project: the preview goes into the project files and the project is updated
        assert call("/api/params/preview", {"values": {"SIZE": 80}})[1]["ok"]
        status, r2 = call("/api/project/save", {"state": {"mark": 8}})
        assert status == 200 and r2["mode"] == "updated" and r2["path"] == r["path"], r2
        assert b"SIZE = 80.0" in open(os.path.join(copy, "model.py"), "rb").read()
        with open(os.path.join(r["path"], "viewer-state.json"), encoding="utf-8") as f:
            assert json.load(f)["mark"] == 8
        S.open_model(step)

    S.drop_preview()
    S.RUNNER.stop()
    srv.shutdown()

print("ok")
