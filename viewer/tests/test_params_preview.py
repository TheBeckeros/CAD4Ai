"""Parameter previews leave native and STEP models alone until they are saved."""
import http.client
import json
import os
import sys
import tempfile
import threading
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # viewer/
import server as S  # noqa: E402
from cadtools import native  # noqa: E402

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


def volume(path):
    return round(native.core.props(native.load(path)[0].shape)[0])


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

    # A legacy STEP export in a script that imports cadtools is staged as a native model.
    with tempfile.TemporaryDirectory(prefix="Moje modely ") as nd:
        nscript = os.path.join(nd, "model.py")
        nmodel = os.path.join(nd, "model.cad4ai")
        manifest = os.path.join(nmodel, native.MANIFEST)
        direct = os.path.join(nd, "direct.cad4ai")
        with open(nscript, "w", encoding="utf-8") as f:
            f.write(SRC.replace("import cadquery as cq", "import cadquery as cq\nfrom cadtools import native")
                    + '\nif SIZE > 10:\n    native.save(asm, p("direct.cad4ai"))\n')
        assert S.run_script(nscript)["ok"]
        old_manifest = open(manifest, "rb").read()
        assert not os.path.exists(os.path.join(nd, "model.step")) and not os.path.exists(direct)
        assert call("/api/open", {"path": nmodel})[0] == 200
        status, r = call("/api/params/preview", {"values": {"SIZE": 15}})
        assert status == 200 and r["ok"], r
        shown = call("/api/latest")[1]
        assert shown["format"] == "cad4ai" and shown["path"] == nmodel and shown["step"] != nmodel, shown
        preview_manifest = native.read_manifest(shown["step"])
        assert preview_manifest["source"]["script"] == "model.py"
        assert open(manifest, "rb").read() == old_manifest and not os.path.exists(direct)
        status, r = call("/api/params/save", {})
        assert status == 200 and r["ok"], r
        assert native.read_manifest(nmodel) == preview_manifest and native.is_native(direct)
        assert b"SIZE = 15.0" in open(nscript, "rb").read()
        assert not os.path.exists(shown["step"])

        # Running a pure script afterwards must still write real STEP in the same warm process.
        assert S.run_script(script)["ok"]
        assert os.path.isfile(step) and not os.path.exists(os.path.join(d, "model.cad4ai"))

        # A legacy STEP opened beside a script that now writes native variants must never be copied as a variant.
        legacy = os.path.join(nd, "model.step")
        native.write_step(nmodel, legacy)
        unchanged = {p: open(p, "rb").read() for p in (nscript, manifest, legacy)}
        assert call("/api/open", {"path": legacy})[0] == 200
        status, r = call("/api/sweep", {"name": "SIZE", "values": [16, 25]})
        assert status == 200 and r["ok"] and not r["errors"], r
        assert [os.path.basename(p) for p in r["made"]] == ["model@SIZE=16.cad4ai", "model@SIZE=25.cad4ai"], r
        assert [volume(p) for p in r["made"]] == [16 ** 3, 25 ** 3]
        assert all(open(p, "rb").read() == data for p, data in unchanged.items())

        before = call("/api/latest")[1]["version"]
        assert call("/api/params/preview", {"values": {"SIZE": 18}})[1]["ok"]
        assert call("/api/params/save", {})[1]["ok"]
        assert call("/api/latest")[1]["path"] == nmodel
        assert any(v["id"] == before and v["hasStep"] for v in call("/api/history")[1])

        # A native model converted from pure CadQuery still receives fresh native variants.
        converted = os.path.join(d, "model.cad4ai")
        with tempfile.TemporaryDirectory() as cache:
            S.copy_preview_file(native.from_step(step, cache=cache), converted)
        assert call("/api/open", {"path": converted})[0] == 200
        status, r = call("/api/sweep", {"name": "SIZE", "values": [22, 24]})
        assert status == 200 and r["ok"] and not r["errors"], r
        assert all(native.is_native(p) for p in r["made"])
        assert [volume(p) for p in r["made"]] == [22 ** 3, 24 ** 3]
        assert volume(converted) == 60 ** 3
        old_step = open(step, "rb").read()
        status, r = call("/api/params", {"values": {"SIZE": 28}})
        assert status == 200 and r["ok"] and volume(converted) == 28 ** 3, r
        assert open(step, "rb").read() == old_step

    S.drop_preview()
    S.RUNNER.stop()
    srv.shutdown()

print("ok")
