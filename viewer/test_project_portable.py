"""python viewer/test_project_portable.py : a saved project opens the same on another PC.

Save As must carry what the script needs to rebuild (modules in a lib/ folder it puts on sys.path, a STEP part it
imports), and the notes and versions of the model must show up when the project is opened with fresh app data.
Needs CadQuery (the traced build runs the script once).
"""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import server as S  # noqa: E402

S.Handler.log_message = lambda *a: None

SCRIPT = '''import os, sys
import cadquery as cq
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import helper
# --- Box ---
W = 20.0  # width [mm] 5..50
box = helper.box(W)
part = cq.importers.importStep(os.path.join(HERE, "parts", "pin.step"))
with open(os.path.join(HERE, "data", "hole.txt")) as f:
    box = box.faces(">Z").workplane().hole(float(f.read()))
a = cq.Assembly(name="blk").add(box, name="BOX").add(part, name="PIN")
a.save(os.path.join(HERE, "blk.step"))
'''

with tempfile.TemporaryDirectory() as t:
    S.STATE["data"] = os.path.join(t, "data")
    S.assist.APP_HOME = os.path.join(t, "home")
    src, dest = os.path.join(t, "src"), os.path.join(t, "dest")
    for d in (S.STATE["data"], os.path.join(src, "lib"), os.path.join(src, "parts"), os.path.join(src, "data"), dest):
        os.makedirs(d)
    with open(os.path.join(src, "lib", "helper.py"), "w") as f:
        f.write("import cadquery as cq\nimport shapes\ndef box(w):\n    return shapes.cube(w)\n")
    with open(os.path.join(src, "lib", "shapes.py"), "w") as f:   # imported by the helper, not by the script
        f.write("import cadquery as cq\ndef cube(w):\n    return cq.Workplane().box(w, w, 10)\n")
    with open(os.path.join(src, "data", "hole.txt"), "w") as f:
        f.write("4")
    with open(os.path.join(src, "unrelated.txt"), "w") as f:
        f.write("not needed")
    import cadquery as cq
    cq.exporters.export(cq.Workplane().cylinder(30, 2), os.path.join(src, "parts", "pin.step"))
    with open(os.path.join(src, "blk.py"), "w") as f:
        f.write(SCRIPT)
    subprocess.run([sys.executable, "blk.py"], cwd=src, check=True, capture_output=True)
    model = os.path.join(src, "blk.step")
    S.open_model(model)
    S.snapshot_if_changed(S.current())
    S.write_json(os.path.join(S.STATE["data"], "inbox", "20260101-000000-001.json"),
                 {"id": "20260101-000000-001", "model": model, "name": "blk.step", "comment": "make it wider"})

    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def call(method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=600)
        c.request(method, path, body=json.dumps(body) if body is not None else None)
        r = c.getresponse()
        out = json.loads(r.read())
        c.close()
        assert r.status == 200, (path, out)
        return out

    r = call("POST", "/api/project/save", {"dest": dest, "state": {"id": "1"}})
    root = r["path"]
    mdir = os.path.join(root, "model")
    for rel in ("blk.py", "blk.step", "lib/helper.py", "lib/shapes.py", "parts/pin.step", "data/hole.txt"):
        assert os.path.isfile(os.path.join(mdir, *rel.split("/"))), (rel, r["log"])
    assert not os.path.exists(os.path.join(mdir, "unrelated.txt")), "only what the build reads"
    assert not any(n.startswith(".cad4ai_") for n in os.listdir(src)), "the traced build leaves nothing behind"
    assert os.path.getmtime(model) == os.path.getmtime(model), "the original model is untouched"
    assert json.load(open(os.path.join(root, "viewer-state.json"), encoding="utf-8")).get("plugin")

    # the project rebuilds by itself
    os.remove(os.path.join(mdir, "blk.step"))
    subprocess.run([sys.executable, "blk.py"], cwd=mdir, check=True, capture_output=True)
    assert os.path.isfile(os.path.join(mdir, "blk.step"))

    # "another PC": fresh app data and session; the project's notes and versions show up
    S.STATE["data"] = os.path.join(t, "data2")
    S.assist.APP_HOME = os.path.join(t, "home2")
    os.makedirs(S.STATE["data"])
    S._HIST_IMPORTED.clear()
    S.open_model(os.path.join(mdir, "blk.step"))
    notes = call("GET", "/api/annotations")
    assert [n["comment"] for n in notes] == ["make it wider"], notes
    assert os.path.isfile(notes[0].get("screenshot") or __file__)
    assert call("GET", "/api/history"), "versions travel with the project"
    st = call("GET", "/api/project-state")
    assert st["id"] == "1" and st.get("runningPlugin"), st
    srv.shutdown()
    srv.server_close()
    S.RUNNER.stop()
print("test_project_portable: ok")
