"""python viewer/tests/test_project_save.py : Save updates what is open and never asks for a folder, Save As makes a new project."""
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
    S.assist.APP_HOME = os.path.join(t, "home")  # history of the test models, never the real one
    work, first, second = (os.path.join(t, n) for n in ("work", "first", "second"))
    for d in (S.STATE["data"], work, first, second):
        os.makedirs(d)
    model = os.path.join(work, "part.stl")  # STL only: no CadQuery export, no motion run
    with open(model, "w") as f:
        f.write("solid a\nendsolid a\n")
    S.open_model(model)
    S.snapshot_if_changed(S.current())

    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def save(**body):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=300)
        c.request("POST", "/api/project/save", body=json.dumps(body))
        r = c.getresponse()
        out = json.loads(r.read())
        c.close()
        assert r.status == 200, out
        return out

    def state(root):
        with open(os.path.join(root, "viewer-state.json"), encoding="utf-8") as f:
            return json.load(f)

    def projects(folder):
        return sorted(os.listdir(folder))

    # Save of a loose model: no folder dialog, nothing is copied or moved
    real_run = S.subprocess.run

    def no_dialog(cmd, *a, **k):
        assert "--ask" not in cmd, "Save must not ask for a folder"
        return real_run(cmd, *a, **k)
    S.subprocess.run = no_dialog
    r = save(state={"mark": 0})
    assert r["mode"] == "current" and r["path"] == model, r
    assert S.current()["path"] == model and os.listdir(work) == ["part.stl"]
    S.subprocess.run = real_run

    # Save As (here with the folder given): a project is created and work moves to it
    r = save(dest=first, state={"mark": 1})
    root = os.path.join(first, "part-project")
    assert r["mode"] == "created" and r["path"] == root, r
    assert S.current()["path"] == os.path.join(root, "model", "part.stl"), S.current()
    assert os.path.isfile(model)  # the original stays
    assert os.listdir(S.history_dir(S.current()["path"]))  # versions travel with the project

    # Save: same folder, new data, no new project; versions saved earlier stay
    old = os.path.join(root, "history", "older-version")
    os.makedirs(old)
    r = save(state={"mark": 2})
    assert r["mode"] == "updated" and r["path"] == root, r
    assert state(root)["mark"] == 2 and state(root)["model"] == "model/part.stl"
    assert projects(first) == ["part-project"] and os.path.isdir(old)

    # Save As: a second project, the first one untouched, the viewer follows
    r = save(**{"as": True, "dest": second, "state": {"mark": 3}})
    new = os.path.join(second, "part-project")
    assert r["mode"] == "created" and r["path"] == new, r
    assert state(new)["mark"] == 3 and state(root)["mark"] == 2
    assert S.current()["path"] == os.path.join(new, "model", "part.stl")
    assert os.path.isdir(os.path.join(new, "history", "older-version"))  # earlier history comes along

    # the whole viewer state comes back when the project opens (another PC): pins, scene, camera
    full = {"id": "42", "storage": {"views": [{"name": "A"}]}, "params": {"pins": ["LID_T"], "orig": {"LID_T": 4}},
            "scene": {"parts": {"lid": {"v": False, "t": True, "m": ""}}, "explode": 0.5, "joints": {"lid": 30}},
            "camera": {"position": [1, 2, 3], "target": [0, 0, 0], "up": [0, 0, 1], "ortho": False}}
    save(state=full)
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    c.request("GET", "/api/project-state")
    back = json.loads(c.getresponse().read())
    c.close()
    for k, v in full.items():
        assert back[k] == v, (k, back.get(k))
    srv.shutdown()
    srv.server_close()
print("test_project_save: ok")
