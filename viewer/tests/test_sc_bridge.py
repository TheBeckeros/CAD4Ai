"""python viewer/tests/test_sc_bridge.py : a model in SolidCraft (cadtools.sc.bridge, .serve), without the app's window.

panel     a panel request changes the script's parameter, rebuilds and writes the parts; a value outside the range, an
          unknown name and a script that fails are refused with the old value back; undo; a key nobody registered does
          nothing
state     state.json: parameters with group, unit and range, variants, status
ask       the message lands in the inbox of the chat that works on the model, with the open notes
connection  one kept connection serves many uses; a new folder or a restarted SolidCraft opens it again
busy      SolidCraft has no free connection: said so, and the panel's process catches up later
hook      only a model once shown is synced after an export
settle    (with SolidCraft) a change is shown at once and saved later, never together with the person's unsaved work
save      the save of a shown model starts the update
keep      (with SolidCraft) colours, hidden parts, notes and an exploded view outlive a part moved, removed and added,
          and a model that splits into several parts files
"""
import json
import math
import os
import shutil
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["CAD4AI_SC_SERVE"] = "0"      # no background process from a test
os.environ["CAD4AI_SC_SYNC"] = "0"

import cadquery as cq  # noqa: E402
from cadtools import native  # noqa: E402
from cadtools.sc import bridge, carry, client, motion, panel, serve, writer  # noqa: E402

RUN = panel._run

TMP = tempfile.mkdtemp()
SCRIPT = '''import os, sys
import cadquery as cq
sys.path.insert(0, {here!r})
import cadtools
# --- Lid ---
LID_T = 3.0  # lid thickness [mm] 2..10
HOLES = 2  # holes in the lid 0..6
KNOB = True  # a knob
if LID_T == 9:
    raise RuntimeError("too thick for this box")
a = cq.Assembly(name="BOX")
a.add(cq.Workplane("XY").box(40, 30, LID_T), name="LID")
if KNOB:
    a.add(cq.Workplane("XY").box(5, 5, 5), name="KNOB", loc=cq.Location(cq.Vector(0, 0, 20)))
a.export(os.path.join(os.path.dirname(os.path.abspath(__file__)), "krabice.cad4ai"))
'''


def _no_window(_folder):
    raise client.Unavailable("no window in a test")


def _box():
    d = tempfile.mkdtemp(dir=TMP)
    s = os.path.join(d, "krabice.py")
    with open(s, "w", encoding="utf-8") as f:
        f.write(SCRIPT.format(here=HERE))
    import srv_runner
    r = srv_runner.run_script(s)
    assert r["ok"], r
    m = os.path.join(d, "krabice.cad4ai")
    bridge._connect = _no_window
    r = writer.write_parts(m)
    key = bridge.key_of(r["folder"])
    serve.register(key, m)
    serve.publish(key, m, status="")
    return s, m, key


def _state(key):
    with open(os.path.join(serve.ROOT, key, "state.json"), encoding="utf-8") as f:
        return json.load(f)


def _ask(key, **req):
    with open(os.path.join(serve.ROOT, key, "request-1.json"), "w", encoding="utf-8") as f:
        json.dump(req, f)
    assert serve.step() == 1 and not serve.pending()
    return _state(key)["status"]


def test_panel():
    s, m, key = _box()
    src = lambda: open(s, encoding="utf-8").read()  # noqa: E731
    mark = lambda: writer.read_state(writer.sc_folder(m))["chunks"]["krabice"]["mark"]  # noqa: E731
    a = mark()
    assert _ask(key, do="set", name="LID_T", value=5).startswith("LID_T 3.0→5.0"), _state(key)["status"]
    assert "LID_T = 5.0  # lid" in src() and mark() != a
    assert _ask(key, do="set", name="LID_T", value=50).startswith("refused: LID_T = 50 is outside 2 .. 10")
    assert _ask(key, do="set", name="os", value=5).startswith("refused: the script has no parameter os")
    assert _ask(key, do="set", name="LID_T", value="1; import os").startswith("refused"), _state(key)
    st = _ask(key, do="set", name="LID_T", value=9)
    assert "too thick for this box" in st and "LID_T = 5.0" in src(), st
    assert _ask(key, do="undo").startswith("LID_T 5.0→3.0") and mark() == a
    assert _ask(key, do="undo") == "nothing to undo"
    assert _ask(key, do="set", name="KNOB", value=False).startswith("KNOB True→False")
    assert len(native.read_manifest(m)["instances"]) == 1
    assert _ask(key, do="format c:").startswith("unknown request")
    os.makedirs(os.path.join(serve.ROOT, "nobody"), exist_ok=True)
    with open(os.path.join(serve.ROOT, "nobody", "request-1.json"), "w") as f:
        f.write('{"do": "set", "name": "LID_T", "value": 4}')
    assert serve.step() == 1 and not os.path.exists(os.path.join(serve.ROOT, "nobody", "state.json"))


def test_tools():
    s, m, key = _box()
    assert _ask(key, do="set", name="LID_T", value=4).startswith("LID_T 3")
    st = _state(key)
    assert st["versions"] and st["steps"] == [] and isinstance(st["log"], list)
    assert _ask(key, do="save").startswith("saved: version")
    assert _ask(key, do="set", name="LID_T", value=5).startswith("LID_T 4")
    assert len(_state(key)["versions"]) >= 2 and "LID_T" in _state(key)["versions"][0]["params"]
    old = _state(key)["versions"][-1]     # the oldest: LID_T = 4
    assert _ask(key, do="version", id=old["id"], action="restore parameters").startswith("LID_T 5")
    assert "LID_T = 4" in open(s, encoding="utf-8").read()
    assert _ask(key, do="version", id="nope", action="open").startswith("refused")
    assert _ask(key, do="export", format="exe", quality="normal").startswith("refused")
    assert _ask(key, do="checks") == "checks done"
    lines = [r["line"] for r in _state(key)["checks"]]
    assert lines[0].startswith("2 parts") and "Collisions: none (" in " ".join(lines), lines
    for what in ("attach:", "access:", "inspect L0:", "retain:", "function:"):   # the same checks as after an export
        assert any(x.strip().startswith(what) for x in lines), (what, lines)
    assert _ask(key, do="compute", tool="dfm", part="LID", process="print") == "dfm LID: done", _state(key)["status"]
    assert any("wall" in r["line"] for r in _state(key)["results"])
    assert _ask(key, do="compute", tool="dfm", part="", process="print").startswith("refused: write a part name")
    assert _ask(key, do="compute", tool="optimize", vary="", objective="mass").startswith("refused: write what to vary")
    status = _ask(key, do="explode", mode="dis")          # no plan: the request for one goes to the chat
    assert "chat" in status, status


def test_open_anywhere():
    """Open works from a design that is no CAD4Ai model."""
    seen, real = [], panel._open_tab
    panel._run = lambda *a, **k: type("R", (), {"stdout": _box()[1] + "\n", "stderr": "", "returncode": 0})()
    panel._open_tab = lambda model, what: seen.append(model) or f"{what} is open in its own tab"
    try:
        assert serve.handle(serve.ANY, {"do": "open"}) == "krabice.cad4ai is open in its own tab" and seen
        assert serve.handle(serve.ANY, {"do": "set", "name": "LID_T", "value": 5}) is None
    finally:
        panel._open_tab, panel._run = real, RUN


def test_state():
    s, m, key = _box()
    shutil.copytree(m, m.replace("krabice", "krabice@B-light"))
    d = serve.publish(key, m)
    b = m.replace("krabice", "krabice@B-light")   # the script saves krabice.cad4ai only: B must not seem changed
    kb = bridge.key_of(writer.write_parts(b)["folder"])
    serve.register(kb, b)
    serve.publish(kb, b)
    st = _ask(kb, do="set", name="LID_T", value=7)
    assert st.startswith("refused: the script saves another variant") and "LID_T = 3.0" in open(s, encoding="utf-8").read(), st
    assert d["params"][0] == {"name": "LID_T", "value": 3, "type": "float", "unit": "mm", "group": "Lid",
                              "comment": "lid thickness", "range": "2 .. 10"}, d["params"][0]
    assert [(v["name"], v["active"]) for v in d["variants"]] == [("base", True), ("B-light", False)]


def test_relative():
    """`cad4ai sc show krabice.cad4ai`: SolidCraft and the panel's process run in other folders."""
    s, m, key = _box()
    here = os.getcwd()
    os.chdir(os.path.dirname(m))
    try:
        assert os.path.isabs(bridge.design_path("krabice.cad4ai")) and bridge.enabled("krabice.cad4ai")
        assert writer.write_parts("krabice.cad4ai")["folder"] == writer.sc_folder(m)
        bridge._publish("krabice.cad4ai", writer.sc_folder(m))
        assert serve.model_of(key) == m, serve.model_of(key)
        assert writer.read_state(writer.sc_folder(m))["model"] == m
    finally:
        os.chdir(here)


def test_ask():
    s, m, key = _box()
    assert "no Claude chat" in _ask(key, do="ask", text="kulatější"), _state(key)
    box = os.path.join(os.path.dirname(m), ".CAD4Ai", "s-abc123")
    os.makedirs(box)
    with open(bridge.design_path(m) + ".markups.json", "w", encoding="utf-8") as f:
        json.dump({"format": 1, "next_id": 3, "markups": [
            {"id": 1, "status": "open", "anchor": {"kind": "face", "body": "LID", "at": [1, 2, 3]},
             "thread": [{"text": "tady díru"}]},
            {"id": 2, "status": "resolved", "anchor": {"kind": "body", "body": "KNOB"}, "thread": [{"text": "x"}]}]}, f)
    assert _ask(key, do="ask", text="kulatější") == "sent to the chat as a draft"
    files = os.listdir(os.path.join(box, "inbox"))
    with open(os.path.join(box, "inbox", files[0]), encoding="utf-8") as f:
        d = json.load(f)
    assert len(files) == 1 and d["kind"] == "ask" and "kulatější" in d["comment"]
    assert "note 1 on LID at 1.00, 2.00, 3.00: tady díru" in d["comment"] and "KNOB" not in d["comment"]
    assert [n["id"] for n in bridge.notes(m)] == [1] and len(bridge.notes(m, None)) == 2


def test_connection():
    """One kept connection: opened once, opened again for a new folder or after SolidCraft went away."""
    made = []

    class Fake:
        def __init__(self, allow=()):
            self.allow, self.up, self.closed = list(allow), True, False
            made.append(self)

        def alive(self):
            return self.up

        def close(self):
            self.closed = True
    a, b = os.path.join(TMP, "a"), os.path.join(TMP, "b")
    s = client.Shared(Fake)
    with s.use([a]) as c:
        with s.use([a]) as again:
            assert again is c
        with s.use([b]) as other:      # the outer one is in use: not closed under its user's hands
            assert other is not c and not c.closed
        assert other.closed
    with s.use([a]) as c2:
        assert c2 is c and not c.closed
    with s.use([b]) as c3:
        assert c.closed and c3.allow == [a, b], c3.allow
    c3.up = False                      # SolidCraft was closed and started again
    with s.use([a]) as c4:
        assert c4 is not c3 and c3.closed and c4.allow == [a, b]
    s.close()
    assert c4.closed

    real = client.Client.__new__(client.Client)      # what SolidCraft 0.62 answers when all its connections are taken
    real.call = lambda *_: (_ for _ in ()).throw(client.ScError(
        "the SolidCraft app at 127.0.0.1:27878 refused this call without running it: it is serving as many connections "
        "as it takes (each MCP server, CLI run or script connected to it holds one)."))
    why = real._no_window()
    assert isinstance(why, client.Busy) and "close" in str(why), why
    real.call = lambda *_: {"documents": []}         # its own hidden session
    assert type(real._no_window()) is client.Unavailable


def test_busy():
    """SolidCraft has no free connection: the change is not lost, the panel's process catches up."""
    s, m, key = _box()
    path = bridge.design_path(m)
    open(path, "w").close()

    def full(_folder):
        raise client.Busy(client.BUSY)
    bridge._connect = full
    res = bridge.sync(m)
    assert res["busy"] and not res["open"] and client.BUSY in res["note"], res
    assert [(k, os.path.basename(p)) for k, p in serve.pending()] == [(key, "request-sync.json")]
    res = bridge.show(m)               # must not start a second SolidCraft
    assert not res["shown"] and not res.get("started") and len(serve.pending()) == 2, res
    assert "design" in panel.save(key, m, {}) and client.BUSY in panel.save(key, m, {})
    try:
        bridge.resolve(m, 1, "done")
        raise AssertionError("the notes of an open design were written behind its back")
    except client.Busy:
        pass

    bridge.pool = object()             # from here on as the panel's process
    sync, show, done = bridge.sync, bridge.show, []
    try:
        assert serve.step() == 2 and serve.waiting == {key: "show"}, serve.waiting
        assert "no free connection" in _state(key)["status"] and not serve.pending()
        pauses = []
        for _ in range(6):
            now = serve.retry_at + 0.01
            serve.retry(now)
            pauses.append(round(serve.retry_at - now))
        assert pauses == [10, 20, 40, 60, 60, 60], pauses
        bridge.show = lambda model, start=True: done.append(model) or {"shown": True}
        serve.retry(serve.retry_at - 1)
        assert not done, "not before its time"
        serve.retry(serve.retry_at + 1)
        assert done == [m] and not serve.waiting and _state(key)["status"] == "updated in SolidCraft"
        assert "not shown yet" in _ask(key, do="set", name="LID_T", value=6) and serve.waiting == {key: "sync"}
    finally:
        bridge.sync, bridge.show, bridge.pool = sync, show, None
        serve.waiting.clear()


def test_hook():
    import cc_hook
    s, m, key = _box()
    other = os.path.join(TMP, "jiny.cad4ai")
    started = []
    keep, cc_hook.subprocess.Popen = cc_hook.subprocess.Popen, lambda a, **k: started.append(a)
    try:
        cc_hook._sc_sync([m, other, os.path.join(TMP, "x.step")])
    finally:
        cc_hook.subprocess.Popen = keep
    assert [a[-3:] for a in started] == [["sc", "sync", m]], started
    assert bridge.enabled(m) and not bridge.enabled(other)


def test_keep():
    if not client.find_cli():
        print("  keep: skipped (SolidCraft is not installed)")
        return
    m = os.path.join(TMP, "drz.cad4ai")

    def save(dx=0, new=False, gone=False):
        a = cq.Assembly(name="TOP")
        for g in ("A", "B"):
            s = cq.Assembly(name=g)
            for k in range(3):
                if gone and (g, k) == ("B", 2):
                    continue
                s.add(cq.Workplane("XY").box(8, 8, 8 + k), name=f"{g}{k}",
                      loc=cq.Location(cq.Vector(20 * k + (dx if (g, k) == ("A", 1) else 0), 30 * (g == "B"), 0)))
            if new and g == "A":
                s.add(cq.Workplane("XY").cylinder(9, 4), name="NOVY", loc=cq.Location(cq.Vector(0, 0, 30)))
            a.add(s)
        return native.save(a, m)
    r = writer.write_parts(save())
    path = bridge.design_path(m)
    assert bridge._create(r, path)["inserted"] == ["drz"]
    keep = writer.CHUNK_PARTS
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": path})
        assert c.call("document.metadata")["metadata"][bridge.META]["key"] == bridge.key_of(r["folder"])
        occ = lambda: {o["name"].split(":")[0]: o["id"] for k in c.call("component.list", {"compact": True})  # noqa: E731
                       ["components"] for o in k["occurrences"]}
        c.call("browser.visibility", {"visible": False, "items": ["A0"]})
        c.call("appearance.assign", {"bodies": ["A1"], "color": "#ff0000"})
        c.call("markup.add", {"text": "tady", "body": "A1", "face": c.call("model.faces", {"body": "A1"})["faces"][0]["name"]})
        c.call("explode.create", {"name": "E", "moves": [{"occurrence": occ()["A1"], "translate": [0, 0, 50]}]})
        before = occ()
        r = writer.write_parts(save(dx=5, new=True, gone=True))
        assert bridge._reconcile(c, r)["updated"] == ["drz"]
        after = occ()
        assert "NOVY" in after and "B2" not in after
        assert all(after[k] == v for k, v in before.items() if k != "B2"), (before, after)
        look = lambda: (c.call("browser.visibility", {"visible": True, "items": ["XY"]})["visibility"]  # noqa: E731
                        ["hidden_bodies"], c.call("appearance.list")["bodies"]["A1"]["color"])
        assert look() == (["A0"], "#ff0000"), look()
        n = c.call("markup.list")["markups"][0]
        assert n["found"]["state"] in ("moved", "anchored") and n["found"]["at"][0] > 17, n["found"]
        assert c.call("explode.list")["views"][0]["moves"], "the exploded view lost its part"
        try:   # the model grows over the limit: one parts file becomes two
            writer.CHUNK_PARTS = 4
            r = writer.write_parts(m)
            done = bridge._reconcile(c, r)
            assert done["inserted"] == ["A"] and done["updated"] == ["drz"], done   # the small B stays in the model's own file
        finally:
            writer.CHUNK_PARTS = keep
        names = {b["name"] for b in c.call("inspect.measure")["bodies"]}
        assert names == {"A0", "A1", "A2", "NOVY", "B0", "B1"}, names


def test_transfer():
    """What did not arrive in SolidCraft is named: a part, a file, a joint; a whole model says so in one line."""
    if not client.find_cli():
        print("  transfer: skipped (SolidCraft is not installed)")
        return
    from cadtools.sc import transfer
    m = os.path.join(TMP, "prenos.cad4ai")
    a = cq.Assembly(name="T")
    a.add(cq.Workplane("XY").box(100, 100, 10), name="BASE")
    a.add(cq.Workplane("XY").box(40, 4, 4), name="ARM", loc=cq.Location((20, 0, 20)))
    two = cq.Workplane("XY").box(3, 3, 3).union(cq.Workplane("XY").box(3, 3, 3).translate((9, 0, 0)))
    a.add(two, name="PAIR", loc=cq.Location((-30, 0, 20)))
    native.save(a, m)
    with open(m.replace(".cad4ai", ".motion.json"), "w") as f:
        json.dump({"joints": [{"name": "arm", "type": "revolute", "parts": ["ARM"], "origin": [0, 0, 20], "axis": [0, 0, 1],
                               "min": 0, "max": 120},
                              {"name": "ghost", "type": "revolute", "parts": ["NOBODY"], "origin": [0, 0, 0], "axis": [0, 0, 1]}]}, f)
    r = writer.write_parts(m)
    assert sorted(r["names"]) == ["ARM", "BASE", "PAIR#1", "PAIR#2"], r["names"]
    bridge._create(r, bridge.design_path(m))
    assert "ghost" in transfer.line(m), transfer.line(m)
    with open(m.replace(".cad4ai", ".motion.json")) as f:
        d = json.load(f)
    with open(m.replace(".cad4ai", ".motion.json"), "w") as f:
        json.dump({"joints": d["joints"][:1]}, f)
    r = writer.write_parts(m)
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": bridge.design_path(m)})
        assert bridge._reconcile(c, r)["problems"] == []
        assert transfer.line(m) == "SolidCraft: all 4 parts and 1 joints arrived", transfer.line(m)
        assert transfer.quick(c, {**r, "names": r["names"] + ["LOST"]}) == ["1 of 5 parts are missing: LOST"]
        c.call("joint.delete", {"joint": "arm"})
        assert transfer.quick(c, r) == ["1 of 1 joints are missing: arm"]
    full = transfer.full(m)
    assert not any("volume" in x or "elsewhere" in x for x in full["problems"]) and full["parts"] == 4, full
    native.save(a.add(cq.Workplane("XY").box(1, 1, 1), name="NEW"), m)
    assert transfer.line(m) is None, "the line speaks of the model as it is now only"


def test_settle():
    """The change is shown first and saved later; work the person did in between is left for them to save."""
    if not client.find_cli():
        print("  settle: skipped (SolidCraft is not installed)")
        return
    m = os.path.join(TMP, "klid.cad4ai")

    def save(h):
        a = cq.Assembly(name="TOP")
        a.add(cq.Workplane("XY").box(8, 8, h), name="K")
        return native.save(a, m)
    r = writer.write_parts(save(1))
    path = bridge.design_path(m)
    bridge._create(r, path)
    keep = bridge._connect
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": path})

        class Same:   # the one headless session stands for the window
            def __enter__(self):
                return c

            def __exit__(self, *_):
                pass
        bridge._connect = lambda _folder: Same()
        state = lambda: writer.read_state(r["folder"]).get("unsaved")  # noqa: E731
        try:
            tab = lambda: bridge._tab(c, path)  # noqa: E731
            assert not bridge.settle(m, 0), "nothing to save"
            for h in (2, 3):      # the second change finds the first one unsaved: still only ours
                save(h)
                assert bridge.sync(m, serve=False)["updated"] == ["klid"] and state() is not None and tab()["dirty"]
            assert bridge.settle(m, 0) and not tab()["dirty"] and state() is None
            save(4)
            bridge.sync(m, serve=False)
            c.call("appearance.assign", {"bodies": ["K"], "color": "#ff0000"})      # the person works on
            assert not bridge.settle(m, 0) and tab()["dirty"], "their unsaved work is theirs to save"
            save(5)
            bridge.sync(m, serve=False)
            assert state() is None and not bridge.settle(m, 0) and tab()["dirty"]
        finally:
            bridge._connect = keep


def test_save_starts_it():
    """The save of a shown model starts the update itself, also from the copy of cadtools model scripts use."""
    s, m, key = _box()
    started = []
    keep, bridge.start_sync = bridge.start_sync, started.append
    env = os.environ.pop("CAD4AI_SC_SYNC", None)
    try:
        a = cq.Assembly(name="BOX")
        a.add(cq.Workplane("XY").box(3, 3, 3), name="LID")
        native.save(a, m)
        native.save(a, os.path.join(TMP, "nikdy.cad4ai"))     # never shown
        os.environ["CAD4AI_SC_SYNC"] = "0"                    # the panel's process does it itself
        native.save(a, m)
    finally:
        bridge.start_sync = keep
        os.environ["CAD4AI_SC_SYNC"] = env or "0"
    assert started == [m], started
    lib = tempfile.mkdtemp(dir=TMP)
    shutil.copytree(os.path.join(HERE, "cadtools"), os.path.join(lib, "cadtools"), ignore=shutil.ignore_patterns("__pycache__"))
    with open(os.path.join(lib, "SOURCE"), "w", encoding="utf-8") as f:
        f.write(os.path.join(HERE, "cadtools"))
    import subprocess
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); from cadtools.sc import serve; "
                        "print(serve.VIEWER)", lib], capture_output=True, text=True)
    assert os.path.normcase(r.stdout.strip()) == os.path.normcase(HERE), r


def test_motion():
    """motion.json -> joints that move the right way round, to the limits, also from a home pose that is not 0, carried
    by another joint, several parts together; explode.json -> an exploded view. The design keeps them over a change."""
    if not client.find_cli():
        print("  motion: skipped (SolidCraft is not installed)")
        return
    m = os.path.join(TMP, "pohyb.cad4ai")

    def save(h=10):
        a = cq.Assembly(name="T")
        a.add(cq.Workplane("XY").box(100, 100, h), name="BASE")
        a.add(cq.Workplane("XY").box(40, 4, 4), name="ARM", loc=cq.Location(cq.Vector(20, 0, 20), cq.Vector(0, 0, 1), 0))
        a.add(cq.Workplane("XY").box(4, 4, 4), name="TIP", loc=cq.Location(cq.Vector(40, 0, 24), cq.Vector(1, 0, 0), 90))
        a.add(cq.Workplane("XY").box(6, 6, 6), name="BTN", loc=cq.Location(cq.Vector(-30, 0, 20), cq.Vector(0, 1, 0), 90))
        a.add(cq.Workplane("XY").box(2, 2, 2), name="BTN_CAP", loc=cq.Location(cq.Vector(-30, 0, 24)))
        a.add(cq.Workplane("XY").box(3, 3, 3), name="GEAR", loc=cq.Location(cq.Vector(0, 40, 20)))
        return native.save(a, m)
    save()
    with open(m.replace(".cad4ai", ".motion.json"), "w") as f:
        json.dump({"joints": [
            {"name": "arm", "type": "revolute", "parts": ["ARM"], "origin": [0, 0, 20], "axis": [0, 0, 1], "min": 0, "max": 120, "home": 30},
            {"name": "tip", "type": "prismatic", "parent": "arm", "parts": ["TIP"], "origin": [40, 0, 24], "axis": [0, 0, 1], "min": 0, "max": 9},
            {"name": "btn", "type": "prismatic", "parts": ["BTN", "BTN_CAP"], "origin": [-30, 0, 20], "axis": [0, 0, -1], "min": 0, "max": 5},
            {"name": "gear", "type": "revolute", "parts": ["GEAR"], "origin": [0, 40, 20], "axis": [0, 0, 1], "drive": {"joint": "arm", "ratio": 2}}]}, f)
    with open(m.replace(".cad4ai", ".explode.json"), "w") as f:
        json.dump({"steps": [{"name": "cap", "parts": ["BTN_CAP"], "direction": [0, 0, 2], "distance": 30},
                             {"name": "both", "parts": ["BTN", "BTN_CAP"], "direction": [0, 0, 1], "distance": 10}]}, f)
    keep, writer.ROOM = writer.ROOM, 1   # BTN and BTN_CAP in two files: a rigid joint holds them together
    try:
        r = writer.write_parts(m)
    finally:
        writer.ROOM = keep
    assert {n: v["group"] for n, v in r["chunks"].items()} == {"pohyb": None, "arm": "arm", "tip": "tip", "btn": "btn",
                                                               "btn (2)": "btn", "gear": "gear"}, r["chunks"]
    assert bridge._create(r, bridge.design_path(m))["joints"] == 4
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": bridge.design_path(m)})

        def mid(b):
            x = next(x for x in c.call("inspect.measure")["bodies"] if x["name"] == b)["bbox"]
            return [round((p + q) / 2, 3) for p, q in zip(x["min"], x["max"])]

        def drive(j, v):
            c.call("joint.drive", {"joint": j, "value": v, "quiet": True})

        def check():
            home = {b: mid(b) for b in ("ARM", "TIP", "BTN", "BTN_CAP")}
            assert home == {"ARM": [20, 0, 20], "TIP": [40, 0, 24], "BTN": [-30, 0, 20], "BTN_CAP": [-30, 0, 24]}, home
            drive("arm", 90)   # = 120 of ours, the saved pose being 30
            assert mid("ARM") == [0, 20, 20] and mid("TIP") == [0, 40, 24], (mid("ARM"), mid("TIP"))
            drive("arm", 500)
            assert mid("ARM") == [0, 20, 20], "past the limit"
            drive("arm", 0)
            drive("tip", 5)
            assert mid("TIP") == [40, 0, 29], mid("TIP")
            drive("tip", 0)
            drive("btn", 3)
            assert mid("BTN") == [-30, 0, 17] and mid("BTN_CAP") == [-30, 0, 21], (mid("BTN"), mid("BTN_CAP"))
            drive("btn", 0)
        check()
        v = c.call("explode.list")["views"]
        occ = {o["id"]: k["name"] for k in c.call("component.list", {"compact": True})["components"] for o in k["occurrences"]}
        assert v[0]["name"] == "CAD4Ai disassembly"
        assert {occ[o]: t for o, t in v[0]["moves"]} == {"BTN_CAP": [0, 0, 40], "BTN": [0, 0, 10]}, v
        drive("btn", 2)
        save(h=12)
        done = bridge._reconcile(c, writer.write_parts(m))
        assert done["updated"] == ["pohyb"] and "joints" not in done, "a new shape leaves the joints alone"
        joints = lambda: c.call("joint.list", {"quiet": True})  # noqa: E731
        assert len(joints()["joints"]) == 5 and len(c.call("explode.list")["views"]) == 1
        assert mid("BTN") == [-30, 0, 18], "the pose the person left it in"
        drive("btn", 0)
        check()
        drive("arm", 20)
        g = next(j for j in joints()["joints"] if j["name"] == "gear")
        assert abs(g["values"][0]["value"] - 100) < 1e-6, g   # 2 * (home 30 + 20)

        # the motion changes: the person's pose and their own joint stay, what is gone goes
        occ = {k: v["occurrence"] for k, v in bridge._placed(c, r).items()}
        c.call("joint.as_built", {"type": "ball", "a": occ["arm"], "b": occ["tip"], "name": "theirs"})
        c.call("joint.edit", {"joint": "theirs", "suppressed": True})
        f = m.replace(".cad4ai", ".motion.json")
        with open(f) as fh:
            d = json.load(fh)
        d["joints"][0]["max"] = 60
        d["joints"][3] = {"name": "gear", "type": "free", "parts": ["GEAR"], "origin": [0, 40, 20]}
        with open(f, "w") as fh:
            json.dump(d, fh)
        done = bridge._reconcile(c, writer.write_parts(m))
        assert done["joints"] == 4 and not done["problems"], done
        now = {j["name"]: j for j in joints()["joints"]}
        assert set(now) == {"arm", "tip", "btn", "btn: 2", "theirs"} and not joints()["links"], set(now)
        assert now["arm"]["values"][0]["limits"] == [-30, 30] and abs(now["arm"]["values"][0]["value"] - 20) < 1e-6, now["arm"]
        assert mid("GEAR") == [0, 40, 20]
        c.call("occurrence.move", {"occurrence": occ["gear"], "translate": [7, 0, 0]})   # loose: the person moves it
        d["joints"][0]["max"] = 70
        with open(f, "w") as fh:
            json.dump(d, fh)
        assert not bridge._reconcile(c, writer.write_parts(m))["problems"]
        assert mid("GEAR") == [7, 40, 20] and abs({j["name"]: j for j in joints()["joints"]}["arm"]["values"][0]["value"] - 20) < 1e-6

        os.remove(f)   # nothing moves any more
        done = bridge._reconcile(c, writer.write_parts(m))
        assert not done["problems"] and [j["name"] for j in joints()["joints"]] in ([], ["theirs"]), (done, joints())
        names = sorted(b["name"] for b in c.call("inspect.measure")["bodies"])
        assert names == ["ARM", "BASE", "BTN", "BTN_CAP", "GEAR", "TIP"], names
        assert mid("ARM") == [20, 0, 20], "back where the model has it"


def test_plan():
    """Groups and joints from motion.json alone (no SolidCraft)."""
    m = os.path.join(TMP, "plan.cad4ai")

    def plan(joints, parts, **more):
        with open(m.replace(".cad4ai", ".motion.json"), "w") as f:
            json.dump({"joints": joints, **more}, f)
        return motion.plan(m, [(p, [p]) if isinstance(p, str) else p for p in parts])
    J = lambda n, *parts, **k: {"name": n, "type": "revolute", "parts": list(parts), "origin": [0, 0, 0],  # noqa: E731
                                "axis": [0, 0, 2], "min": 0, "max": 90, **k}
    assert motion.plan(m, [("A", ["A"])]) == ({}, [], [])
    g, js, no = plan([J("b", "B", parent="a"), J("a", "A", "SHARED"), J("c", "SHARED", "M#2")], ["F", "A", "B", "SHARED", ("M", ["M#1", "M#2"])])
    assert g == {"B": "b", "A": "a", "SHARED": "c", "M": "c"} and not no, "the last joint takes a shared part"
    assert [(j["name"], j["parent"]) for j in js] == [("a", None), ("c", None), ("b", "a")] and js[0]["at"]["z"] == [0, 0, 1]
    g, js, no = plan([J("a", "A", parent="b"), J("b", "B", parent="a"), J("c", "C", parent="nobody"), J("d", "D", axis=[0, 0, 0]),
                      J("e", "E")], "FABCDE")
    assert list(g) == ["E"] and set(no) == {"a", "b", "c", "d"}, (g, no)
    g, js, no = plan([J("x", "GONE"), J("y", "Y", parent="x")], ["F", "Y"])   # a carrier without parts is passed over
    assert js[0]["parent"] is None and no == ["x"]
    g, js, no = plan([J("a", "A", min=10, max=20), J("b", "B", drive={"joint": "c"}), J("c", "C", drive={"joint": "b"}),
                      J("d", "D", drive={"joint": "a", "ratio": -2, "offset": 5}, home=1)], "FABCD")
    by = {j["name"]: j for j in js}
    assert by["a"]["limits"] == [0, 20], "the saved pose is inside the limits"
    assert "link" not in by["b"] and "link" not in by["c"] and by["d"]["link"] == ["a", -2.0, 4.0] and by["d"]["limits"] is None
    g, js, no = plan([J("a", "A")], ["F", "A", "L1", "K"], chains=[{"drive": "a", "carrier": "a", "links": [["L1"]], "cables": ["K"]}])
    assert g == {"A": "a", "L1": "a", "K": "a"}, "a chain the PC cannot lay out rides on its carrier"
    P = lambda n, *parts, **k: J(n, *parts, type="prismatic", axis=[-1, 0, 0], min=-50, max=50, **k)  # noqa: E731
    ch = dict(CHAIN, drive="car", carrier="a")
    g, js, no = plan([J("a", "A"), P("car", "CAR", parent="a")], ["F", "A", "CAR", "K"] + [p for x in ch["links"] for p in x],
                     chains=[ch])
    assert g["L01a"] == g["L01b"] == "C 01" and g["L10a"] == "C 10" and g["K"] == "a", "every link on its own joints"
    by = {j["name"]: j for j in js}
    assert [j["name"] for j in js][:2] == ["a", "car"] and by["C 01 roll"]["parent"] == "a" and by["C 01"]["parent"] == "C 01 roll"
    assert by["C 01 roll"]["virtual"] and by["C 01"]["kind"] == "planar" and "C 01 roll" not in g.values()
    # drive axis -X against U +X: k = -1/2; link 1 lies in the fixed run, link 10 in the moving one
    first, last = by["C 01"], by["C 10"]
    assert first["limits"][0] == [0.0, math.pi * 30] and first["limits"][2] == [0.0, 180.0] and first["limits"][1] == [0, 0]
    assert last["limits"][2] == [-180.0, 0.0] and by["C 10 roll"]["limits"][0] < 0 < by["C 10 roll"]["limits"][1]
    assert [x[1] for x in first["links"]] == [-0.5, -0.5 * 180 / (math.pi * 30)] and [x[3] for x in first["links"]] == [0, 2]
    assert plan([J("a", "A")], ["A"])[:2] == ({}, []), "nothing stands still"


def _chain(n=10):
    """An energy chain of n links of pitch 20 round a bend of R 30, fixed end and moving end at u 60."""
    links = [[f"L{i + 1:02d}a", f"L{i + 1:02d}b"] for i in range(n)]
    return {"name": "C", "O": [0, 0, 0], "U": [1, 0, 0], "W": [0, 0, 1], "R": 30.0, "pitch": 20.0, "n": n, "u_f": 60.0,
            "u_m": 60.0, "links": links, "cables": ["K"]}


CHAIN = _chain()


def test_chain():
    """The links of an energy chain roll round its bend as the moving end travels, within the ~2 mm a rigid link
    leaves; the helpers stay out of the bill of materials and go when the motion goes."""
    if not client.find_cli():
        print("  chain: skipped (SolidCraft is not installed)")
        return
    m = os.path.join(TMP, "retez.cad4ai")
    ch = dict(CHAIN, drive="car", carrier=None)
    _, pv = motion.chain_home(ch)
    a = cq.Assembly(name="T")
    a.add(cq.Workplane("XY").box(20, 20, 20), name="FRAME", loc=cq.Location(cq.Vector(0, 80, 0)))
    a.add(cq.Workplane("XY").box(10, 10, 10), name="CAR", loc=cq.Location(cq.Vector(60, 0, 60)))
    for i, (p, q) in enumerate(zip(pv, pv[1:])):
        mid, ang = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), math.degrees(math.atan2(-(q[1] - p[1]), q[0] - p[0]))
        for k, y in enumerate((-4, 4)):
            a.add(cq.Workplane("XY").box(18, 2, 6), name=ch["links"][i][k],
                  loc=cq.Location(cq.Vector(mid[0], y, mid[1])) * cq.Location(cq.Vector(), cq.Vector(0, 1, 0), ang))
    native.save(a, m)
    with open(m.replace(".cad4ai", ".motion.json"), "w") as f:
        json.dump({"joints": [{"name": "car", "type": "prismatic", "parts": ["CAR"], "origin": [60, 0, 60], "axis": [1, 0, 0],
                               "min": -40, "max": 40}], "chains": [ch]}, f)
    r = writer.write_parts(m)
    assert bridge._create(r, bridge.design_path(m))["joints"] == 11
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": bridge.design_path(m)})

        def mids():   # the middle of every link: of its two plates' boxes
            b = {x["name"]: x["bbox"] for x in c.call("inspect.measure")["bodies"]}
            return [[sum(b[n]["min"][j] + b[n]["max"][j] for n in link) / 4 for j in range(3)] for link in ch["links"]]
        home = mids()
        for v in (35, -35, 0):
            c.call("joint.drive", {"joint": "car", "value": v, "quiet": True})
            _, now = motion.chain_home(dict(ch, u_m=60 + v))
            _, was = motion.chain_home(ch)
            got = mids()
            for i in range(ch["n"]):
                want = [(now[i][0] + now[i + 1][0] - was[i][0] - was[i + 1][0]) / 2, 0,
                        (now[i][1] + now[i + 1][1] - was[i][1] - was[i + 1][1]) / 2]
                off = max(abs(got[i][j] - home[i][j] - want[j]) for j in range(3))
                assert off < 2.5, (v, i, off)
        assert abs(got[-1][0] - home[-1][0]) < 1e-6, "back home"
        bom = json.dumps(c.call("assembly.bom", {}))
        assert "roll" not in bom and bridge.HELPERS not in bom
        os.remove(m.replace(".cad4ai", ".motion.json"))
        done = bridge._reconcile(c, writer.write_parts(m))
        assert not done["problems"], done
        left = [k["name"] for k in c.call("component.list", {"compact": True})["components"]]
        assert not any("roll" in n or n == bridge.HELPERS for n in left), left


def test_crank():
    """A crank linkage closes as a loop: piston and rod go where the crank puts them, over the dead centres too."""
    if not client.find_cli():
        print("  crank: skipped (SolidCraft is not installed)")
        return
    m = os.path.join(TMP, "klika.cad4ai")
    a = cq.Assembly(name="K")
    for n, z in (("BLOCK", -60), ("CRANK", 0), ("ROD", 60), ("PISTON", 125)):
        a.add(cq.Workplane("XY").box(8, 8, 8), name=n, loc=cq.Location(cq.Vector(0, 0, z)))
    native.save(a, m)
    link = {"center": [0, 0, 0], "axis": [1, 0, 0], "pin": [0, 0, 25], "wrist": [0, 0, 125], "slide": [0, 0, 1]}
    with open(m.replace(".cad4ai", ".motion.json"), "w") as f:
        json.dump({"joints": [
            {"name": "C", "type": "revolute", "parts": ["CRANK"], "origin": [0, 0, 0], "axis": [1, 0, 0], "min": 0, "max": 360, "wrap": True},
            {"name": "P", "type": "prismatic", "parts": ["PISTON"], "origin": [0, 0, 125], "axis": [0, 0, 1], "min": -50, "max": 0,
             "drive": {"joint": "C", "crank": link, "out": "slider"}},
            {"name": "R", "type": "revolute", "parts": ["ROD"], "origin": [0, 0, 125], "axis": [1, 0, 0], "min": -29, "max": 29, "parent": "P",
             "drive": {"joint": "C", "crank": link, "out": "rod"}}]}, f)
    r = writer.write_parts(m)
    bridge._create(r, bridge.design_path(m))
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": bridge.design_path(m)})
        for deg in (30, 90, 179, 181, 300, 360, 400):
            c.call("joint.drive", {"joint": "C", "value": deg, "quiet": True})
            v = {j["name"]: j["values"][0]["value"] for j in c.call("joint.list", {"quiet": True})["joints"]}
            t = math.radians(deg)
            z = 25 * math.cos(t) + math.sqrt(100 ** 2 - (25 * math.sin(t)) ** 2) - 125
            assert abs(v["P"] - z) < 1e-4 and abs(v["C"] - deg) < 1e-6, (deg, z, v)


def test_whole():
    """What moves is linked as one component, so a drag is drawn by the graphics card (440 -> 18 ms a frame on a milling
    machine). A design of 3.4.0 is changed over and keeps its looks, notes, joints and pose; what an exploded view takes
    apart keeps its parts."""
    if not client.find_cli():
        print("  whole: skipped (SolidCraft is not installed)")
        return
    m = os.path.join(TMP, "celek.cad4ai")
    a = cq.Assembly(name="T")
    for k, n in enumerate(("BASE", "ARM", "ARM_CAP", "BTN")):
        a.add(cq.Workplane("XY").box(8, 8, 8 + k), name=n, loc=cq.Location(cq.Vector(20 * k, 0, 0)), color=cq.Color(0.2, 0.3, 0.4))
    native.save(a, m)
    with open(m.replace(".cad4ai", ".motion.json"), "w") as f:
        json.dump({"joints": [
            {"name": "arm", "type": "prismatic", "parts": ["ARM", "ARM_CAP"], "origin": [20, 0, 0], "axis": [0, 0, 1], "min": 0, "max": 90},
            {"name": "btn", "type": "prismatic", "parts": ["BTN"], "origin": [60, 0, 0], "axis": [0, 0, 1], "min": 0, "max": 5}]}, f)
    r = writer.write_parts(m)
    bridge._create(r, bridge.design_path(m))
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": bridge.design_path(m)})
        parts = lambda: {n: bool(x["structure"]) for n, x in bridge._links(c, r).items()}  # noqa: E731
        assert parts() == {"celek": True, "arm": False, "btn": False}, parts()
        # as 3.4.0 linked it, with the person's work on it
        c.call("component.link_mode", {"component": bridge._links(c, r)["arm"]["component"], "structure": True})
        c.call("appearance.assign", {"bodies": ["ARM"], "color": "#ff0000"})
        c.call("browser.visibility", {"visible": False, "items": ["ARM_CAP"]})
        c.call("joint.drive", {"joint": "arm", "value": 30, "quiet": True})
        f = next(f for f in c.call("model.faces", {"body": "ARM"})["faces"] if f["plane_normal"][2] > 0.9)
        c.call("markup.add", {"text": "tady", "body": "ARM", "face": f["name"]})
        done = bridge._reconcile(c, writer.write_parts(m))
        assert not done["problems"] and "joints" not in done and not parts()["arm"], (done, parts())
        assert c.call("appearance.list")["bodies"]["ARM"]["color"] == "#ff0000"
        assert c.call("appearance.list")["bodies"]["ARM_CAP"]["color"] == "#334c66"
        assert c.call("browser.visibility", {"visible": True, "items": ["XY"]})["visibility"]["hidden_bodies"] == ["ARM_CAP"]
        n = c.call("markup.list")["markups"][0]["found"]
        assert n["state"] == "anchored" and abs(n["at"][2] - 34.5) < 0.01, n
        j = {j["name"]: j["values"][0]["value"] for j in c.call("joint.list", {"quiet": True})["joints"]}
        assert j == {"arm": 30, "btn": 0}, j
        c.call("joint.drive", {"joint": "arm", "value": 10, "quiet": True})
        box = next(b for b in c.call("inspect.measure")["bodies"] if b["name"] == "ARM_CAP")["bbox"]
        assert abs(box["min"][2] - 5) < 1e-6, box
        # an exploded view needs the parts: only the files it takes apart have them, and only as long as it is there
        e = m.replace(".cad4ai", ".explode.json")
        with open(e, "w") as fh:
            json.dump({"steps": [{"name": "cap", "parts": ["ARM_CAP"], "direction": [0, 0, 1], "distance": 30}]}, fh)
        assert not bridge._reconcile(c, writer.write_parts(m))["problems"]
        assert parts() == {"celek": True, "arm": True, "btn": False}, parts()
        assert len(c.call("explode.list")["views"][0]["moves"]) == 1
        occ = next(o for o, n in carry.parts(c, None).items() if n == "ARM_CAP")
        c.call("explode.create", {"name": "theirs", "moves": [{"occurrence": occ, "translate": [0, 0, 9]}]})
        os.remove(e)
        assert not bridge._reconcile(c, writer.write_parts(m))["problems"] and parts()["arm"], "the person's own view needs it"
        c.call("explode.delete", {"view": "theirs"})
        assert not bridge._reconcile(c, writer.write_parts(m))["problems"]
        assert parts() == {"celek": True, "arm": False, "btn": False}, parts()
        assert len(c.call("joint.list", {"quiet": True})["joints"]) == 2


def test_closed():
    """New files and joints get into a design that is not open; never into one some SolidCraft has open."""
    if not client.find_cli():
        print("  closed: skipped (SolidCraft is not installed)")
        return
    m, home = os.path.join(TMP, "zavreny.cad4ai"), bridge._connect

    def nobody(_folder):
        raise client.Unavailable("no window in a test")
    a = cq.Assembly(name="T")
    for k, n in enumerate(("BASE", "ARM")):
        a.add(cq.Workplane("XY").box(8, 8, 8 + k), name=n, loc=cq.Location(cq.Vector(20 * k, 0, 0)), color=cq.Color(0.2, 0.3, 0.4))
    native.save(a, m)
    r, path = writer.write_parts(m), bridge.design_path(m)
    bridge._create(r, path)
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": path})
        c.call("appearance.assign", {"bodies": ["ARM"], "color": "#ff0000"})
        c.call("markup.add", {"text": "tady", "body": "ARM", "face": c.call("model.faces", {"body": "ARM"})["faces"][0]["name"]})
        c.call("file.save", {"path": path})
    with open(m.replace(".cad4ai", ".motion.json"), "w") as f:
        json.dump({"joints": [{"name": "arm", "type": "revolute", "parts": ["ARM"], "origin": [0, 0, 0], "axis": [0, 0, 1], "min": 0, "max": 90}]}, f)
    lock = os.path.join(r["folder"], ".~zavreny.sc.lock")
    bridge._connect = nobody
    try:
        with open(lock, "w") as f:
            json.dump({"refreshed": time.time()}, f)
        assert not bridge.sync(m, serve=False)["closed_updated"], "open somewhere: hands off"
        os.remove(lock)
        res = bridge.sync(m, serve=False)
        assert res["closed_updated"] and res["joints"] == 1 and not res["problems"], res
        assert not bridge.sync(m, serve=False)["closed_updated"], "nothing new"
        # a design an older version linked is brought up to date when the panel's process starts, without an export
        key = bridge.key_of(r["folder"])
        serve.register(key, m)
        assert not bridge.stale(m) and serve.catch_up() == []
        s = writer.read_state(r["folder"])
        writer.write_state(r["folder"], {**s, "linked": "3.6.0"})
        assert bridge.stale(m) and serve.catch_up() == [key] and not bridge.stale(m)
    finally:
        bridge._connect = home
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": path})
        assert [j["name"] for j in c.call("joint.list")["joints"]] == ["arm"]
        # the part went over into another file with everything the person gave it
        assert c.call("appearance.list")["bodies"]["ARM"]["color"] == "#ff0000"
        assert c.call("markup.list")["markups"][0]["found"]["state"] == "anchored"


if __name__ == "__main__":
    want = sys.argv[1:]
    try:
        for n, f in list(globals().items()):
            if n.startswith("test_") and (not want or n[5:] in want):
                f()
                print(n[5:] + ": ok", flush=True)
        print("OK")
    finally:
        import srv_runner
        srv_runner.RUNNER.stop()
