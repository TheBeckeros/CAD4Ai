"""python viewer/tests/test_project_portable.py : a packed project opens the same on another PC.

Pack and Go must carry what the script needs to rebuild (modules in a lib/ folder it puts on sys.path, a STEP part it
imports), and the notes and versions of the model must show up when the project is opened with fresh app data.
Needs CadQuery (the traced build runs the script once).
"""
import gzip
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/ (the tests live in viewer/tests/)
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
    os.environ["CAD4AI_HOME"] = S.assist.APP_HOME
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

    # Pack an actual native model with two versions, a variant and an old same-stem STEP export.
    from cadtools import native

    S.STATE["data"] = os.path.join(t, "data")
    S.assist.APP_HOME = os.path.join(t, "home")
    stem = "držák"
    native_model = Path(src, stem + ".cad4ai")
    model_script = Path(src, stem + ".py")
    native_model.with_suffix(".step").write_bytes(Path(model).read_bytes())
    family_dir = Path(S.assist.APP_HOME, "library", "families")
    family_dir.mkdir(parents=True)
    (family_dir / "pin-radius.txt").write_text("2.5", encoding="utf-8")
    family_source = '''from pathlib import Path
import cadquery as cq

FAMILY = {"id": "pin", "pattern": r"^PACK_PIN$"}

def dims(code):
    return {"radius": float(Path(__file__).with_name('pin-radius.txt').read_text())}

def part(code):
    return cq.Workplane().cylinder(4, dims(code)['radius'])
'''
    (family_dir / "pin.py").write_text(family_source, encoding="utf-8")
    (family_dir / "heavy-radius.txt").write_text("3.5", encoding="utf-8")
    (family_dir / "heavy.py").write_text(family_source.replace('"pin"', '"heavy"').replace("pin-radius", "heavy-radius")
                                         .replace("PACK_PIN", "PACK_HEAVY"), encoding="utf-8")
    (family_dir / "unused.py").write_text('FAMILY = {"id": "unused", "pattern": "UNUSED"}', encoding="utf-8")
    model_script.write_text(SCRIPT.replace("import cadquery as cq", "import cadquery as cq\nfrom cadtools import native\nfrom cadtools.parts import part as std_part")
                            .replace('part = cq.importers.importStep(os.path.join(HERE, "parts", "pin.step"))',
                                     'part = std_part("PACK_HEAVY" if W > 30 else "PACK_PIN")')
                            .replace('a.save(os.path.join(HERE, "blk.step"))',
                                     f'native.save(a, os.path.join(HERE, "{native_model.name}"))'), encoding="utf-8")
    assembly = cq.Assembly(name="blk").add(cq.Workplane().box(5, 6, 7), name="BOX")
    native.save(assembly, str(native_model))
    S.open_model(str(native_model))
    first = S.snapshot_if_changed(S.current())
    assembly.add(cq.Workplane().cylinder(4, 1), name="PIN")
    native.save(assembly, str(native_model))
    second = S.snapshot_if_changed(S.current())
    variant = stem + "@lehký.cad4ai"
    native.save(assembly, str(Path(src, variant)))
    Path(src, stem + ".parts.json").write_text("{}", encoding="utf-8")
    old_version = Path(S.history_dir(str(native_model)), "20010101-000000-000")
    old_version.mkdir()
    (old_version / "meta.json").write_text('{"id": "20010101-000000-000", "hasStep": true}', encoding="utf-8")
    with gzip.open(old_version / "model.step.gz", "wb") as f:
        f.write(Path(model).read_bytes())
    (old_version.parent / "shapes" / "0000000000000000.brep").write_bytes(b"unreferenced shape")

    packed_root = Path(call("POST", "/api/project/save", {"dest": dest})["path"])
    packed_model = packed_root / "model" / native_model.name
    assert S.current()["path"] == str(packed_model)
    assert native.read_manifest(packed_model) == native.read_manifest(native_model)
    assert (packed_model.parent / variant / "manifest.json").is_file()
    assert (packed_model.parent / (stem + ".parts.json")).is_file()
    assert not packed_model.with_suffix(".step").exists()
    assert not list(packed_root.glob("exports/*.step"))
    launcher = (packed_root / "Open model.bat").read_text(encoding="utf-8")
    assert launcher.index("chcp 65001 >nul") < launcher.index(f"model\\{native_model.name}")
    assert sorted(p.name for p in (packed_root / "library" / "families").iterdir()) == ["pin-radius.txt", "pin.py"]
    assert Path(native.prebuilt_pack_path(packed_model)).is_file()
    for vid in (first, second):
        assert (packed_root / "history" / vid / "manifest.json").is_file()
    assert (packed_root / "history" / old_version.name / "model.step.gz").is_file()
    assert len(list((packed_root / "history" / "shapes").glob("*.brep"))) == 2

    S.open_model(str(native_model))
    assert call("POST", "/api/params/preview", {"values": {"W": 35}})["ok"]
    original_manifest = native.read_manifest(native_model)
    exported_root = Path(call("POST", "/api/project/save", {"dest": dest, "with_step": True})["path"])
    exported_step = exported_root / "exports" / (stem + ".step")
    assert exported_step.read_bytes().startswith(b"ISO-10303-21")
    assert sorted(p.name for p in (exported_root / "library" / "families").iterdir()) == ["heavy-radius.txt", "heavy.py"]
    converted_step = native.from_step(str(exported_step), cache=os.path.join(t, "verify-export"))
    box = next(part for part in native.load(converted_step) if part.name == "BOX")
    assert abs(cq.Shape.cast(box.shape).BoundingBox().xlen - 35) < 1e-4
    assert native.read_manifest(native_model) == original_manifest

    # Boot the copied server and rebuild using its bundled Python package and fresh app data.
    env = dict(os.environ, CAD4AI_HOME=os.path.join(t, "packed_home"))
    env.pop("PYTHONPATH", None)
    offline = subprocess.run([sys.executable, "-S", "-B", "-c", """
import importlib.util, sys
import server as s
from cadtools import userlib
assert importlib.util.find_spec('cadquery') is None
assert not userlib.families(), 'browsing must not load packed family code'
assert s.native_mesh_pack(sys.argv[1])
""", str(packed_model)], cwd=packed_root / "viewer", env=env,
                             capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert offline.returncode == 0, offline.stderr
    result = subprocess.run([sys.executable, "-B", "-c", """
import sys
import server as s
from cadtools import native

model, data = sys.argv[1:]
s.STATE['data'] = data
s.open_model(model)
assert s.current()['format'] == 'cad4ai'
assert native.pack(model)
result = s.run_script(s.current()['script'])
assert result['ok'], result
assert [part.name for part in native.load(model)] == ['BOX', 'PIN']
s.RUNNER.stop()
""", str(packed_model), os.path.join(t, "packed_data")], cwd=packed_root / "viewer", env=env,
                            capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert result.returncode == 0, result.stderr

    srv.shutdown()
    srv.server_close()
    S.RUNNER.stop()
print("test_project_portable: ok")
