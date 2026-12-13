"""The other side of the CAD4Ai panel in SolidCraft (solidcraft-plugin/).

A SolidCraft plugin has no network and starts no programs, so the two talk through files in ~/.CAD4Ai/sc-bridge (the one
folder the person grants the plugin):

    alive.json                  {"t": seconds} rewritten while this process runs
    <key>/state.json            what the panel shows: parameters, variants, checks, status
    <key>/request-<n>.json      one request of the panel: {"do": "set|undo|variant|ask|checks", ...}

<key> is written into the design's metadata by bridge.show. Which model a key means is kept outside that folder
(~/.CAD4Ai/sc-models.json): a request can only name a parameter of its own model, never a file or a command.

One process for all models (`cad4ai sc serve`), started by show / sync, ends when nothing asked for IDLE seconds."""
import glob
import json
import os
import shutil
import subprocess
import sys
import threading
import time

from .. import core, fsutil, native, params

ROOT = os.path.join(core.APP_HOME, "sc-bridge")
MODELS = os.path.join(core.APP_HOME, "sc-models.json")
IDLE = 24 * 3600   # it waits for files only; the panel is dead without it
BEAT = 5.0
ANY = "any"   # requests of the panel over a design that is no CAD4Ai model: Open only


def _viewer():
    """The plugin's viewer/ (cad4ai.py, srv_*.py). A model script runs the copy of cadtools in ~/.CAD4Ai/lib, which has
    only cadtools; lib/SOURCE names the plugin it came from."""
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if not os.path.isfile(os.path.join(here, "cad4ai.py")):
        try:
            with open(os.path.join(here, "SOURCE"), encoding="utf-8") as f:
                return os.path.dirname(f.read().strip())
        except OSError:
            pass
    return here


VIEWER = _viewer()


def _read(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(p, obj):
    fsutil.atomic_write(p, json.dumps(obj, ensure_ascii=False))


def model_of(key):
    return (_read(MODELS, {}) or {}).get(key)


def register(key, model):
    with fsutil.locked(MODELS):
        m = _read(MODELS, {}) or {}
        if m.get(key) != model:
            m[key] = model
            _write(MODELS, m)


def _script(model):
    sys.path.insert(0, VIEWER) if VIEWER not in sys.path else None
    import srv_base
    return srv_base.find_script(model)


def _num(x):
    return int(x) if isinstance(x, bool) or float(x) == int(x) else round(float(x), 6)


def publish(key, model, status=None, checks=None, results=None):
    """Write <key>/state.json. `status` / `checks` / `results`: None keeps what the panel shows now."""
    from . import panel
    path = os.path.join(ROOT, key, "state.json")
    with fsutil.locked(path):
        old = _read(path, {}) or {}
        script = _script(model)
        rows = []
        for p in (params.parse_params(script) if script else [])[:500]:
            lo, hi = p.get("min"), p.get("max")
            comment = p["comment"].split("[")[0].strip()
            rows.append({"name": p["name"], "value": _num(p["value"]), "type": p["type"], "unit": p["unit"],
                         "group": p["group"], "comment": comment,
                         "range": "" if lo is None else f"{_num(lo)} .. {_num(hi)}"})
        import srv_history
        v = srv_history.variants_of(native.folder_of(model))
        state = {"v": 1, "model": os.path.basename(native.folder_of(model)),
                 "script": os.path.basename(script) if script else "", "params": rows,
                 "variants": [{"name": i["label"], "active": os.path.normcase(i["path"]) == os.path.normcase(
                     native.folder_of(model))} for i in v["items"]],
                 "status": old.get("status", "") if status is None else status,
                 "checks": old.get("checks", []) if checks is None else checks, "undo": old.get("undo"),
                 "results": old.get("results", []) if results is None else results,
                 "t": time.time()}
        for name, make in (("versions", lambda: panel.versions(model)), ("steps", lambda: panel.steps(model)),
                           ("log", panel.log_rows)):
            try:
                state[name] = make()
            except Exception:  # noqa: BLE001 - one broken table must not take the panel with it
                state[name] = old.get(name, [])
        _write(path, state)
    return state


def _set_undo(key, values):
    path = os.path.join(ROOT, key, "state.json")
    with fsutil.locked(path):
        s = _read(path, {}) or {}
        s["undo"] = values
        _write(path, s)


# ---------------------------------------------------------------- requests

def _clean(p, value):
    """The value for parameter `p`, or ValueError with a text for the person."""
    if p["type"] == "bool":
        return bool(value)
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{p['name']}: {value!r} is not a number") from None
    if v != v or abs(v) == float("inf"):
        raise ValueError(f"{p['name']}: not a number")
    if "min" in p and not p["min"] <= v <= p["max"]:
        raise ValueError(f"{p['name']} = {_num(v)} is outside {_num(p['min'])} .. {_num(p['max'])}")
    return int(round(v)) if p["type"] == "int" else v


# ---------------------------------------------------------------- a SolidCraft without a free connection

waiting = {}                  # key -> "sync" | "show": not in SolidCraft yet, it had no free connection
retry_at = 0.0                # when to try them again
PAUSE, PAUSE_MAX = 5, 60      # [s]
_pause = PAUSE


def request(key, do):
    """Leave work to the panel's process: `sync` or `show` of the key's own model."""
    _write(os.path.join(ROOT, key, f"request-{do}.json"), {"do": do})


def update(key, model, do="sync"):
    """Bring the design up to date; when SolidCraft is full, `retry` does it later. Returns the bridge's result."""
    global retry_at, _pause
    from . import bridge
    res = bridge.show(model, start=False) if do == "show" else bridge.sync(model, serve=False)
    if not res.get("busy"):
        waiting.pop(key, None)
        threading.Thread(target=bridge.settle, args=(model,), daemon=True).start()
    elif key not in waiting:
        if not waiting:
            retry_at, _pause = time.time() + PAUSE, PAUSE
        waiting[key] = do
    elif do == "show":
        waiting[key] = do         # it updates the design as well
    return res


def _missing(res):
    return "; not all of the model arrived: " + "; ".join(res["problems"]) if res.get("problems") else ""


def _said(res):
    return ("waiting: SolidCraft has no free connection, close chats you do not use" if res.get("busy") else
            _missing(res)[2:] if res.get("problems") else
            "updated in SolidCraft" if res.get("open") or res.get("shown") else "the design is not open in SolidCraft")


def retry(now=None):
    """Try again what waits for a connection, less and less often."""
    global retry_at, _pause
    now = time.time() if now is None else now
    if not waiting or now < retry_at:
        return
    for key, do in list(waiting.items()):
        model = model_of(key)
        if not model or not native.is_native(model):
            waiting.pop(key, None)
            continue
        try:
            res = update(key, model, do)
        except Exception as e:  # noqa: BLE001 - one broken model must not stop the others
            waiting.pop(key, None)
            publish(key, model, status=f"failed: {type(e).__name__}: {str(e)[:200]}")
            continue
        if res.get("busy"):
            _pause = min(PAUSE_MAX, _pause * 2)
            retry_at = now + _pause
            return
        publish(key, model, status=_said(res))
        refresh(key, model)


def catch_up():
    """Bring the design of every model once shown up to what this version links, open or not. Once, when the process
    starts: a new version of the plugin starts a new process. Returns the keys of the designs changed."""
    from . import bridge
    done = []
    for key in list((_read(MODELS, {}) or {})):
        model = model_of(key)
        try:
            if model and native.is_native(model) and bridge.stale(model):
                publish(key, model, status=_said(update(key, model)))
                done.append(key)
        except Exception:  # noqa: BLE001 - one broken model must not stop the others
            pass
    return done


def set_params(key, model, values, undo=False):
    """Build the parameter edit privately, commit it, then update the open SolidCraft design."""
    from .. import motion
    from . import bridge, panel

    script = _script(model)
    if not script:
        raise ValueError("no script found for this model")
    import srv_runner

    known = {p["name"]: p for p in params.parse_params(script)}
    unknown = [n for n in values if n not in known]
    if unknown:
        raise ValueError(f"the script has no parameter {', '.join(map(str, unknown))}")
    new = {n: _clean(known[n], v) for n, v in values.items()}
    new = {n: v for n, v in new.items() if params.fmt_value(v, known[n]["type"]) !=
           params.fmt_value(known[n]["value"], known[n]["type"])}
    before = {n: known[n]["value"] for n in new}
    if not new:
        return "nothing to change"
    t = time.time()
    publish(key, model, status=f"building: {', '.join(new)} ...")
    refresh(key, model)
    model = os.path.abspath(native.folder_of(model))
    r, staged = srv_runner.prepare_preview({"path": model, "script": script}, new)
    if r.get("missing_output"):
        raise ValueError(f"the script saves another variant than {os.path.basename(model)}: "
                         "switch the variant in the script first, or ask Claude")
    if not r.get("ok"):
        last = [x for x in (r.get("stderr") or "").strip().splitlines() if x.strip()][-1:] or ["no message"]
        raise ValueError(f"the script failed; changes were not applied: {last[0].strip()[:200]}")
    if not staged:
        return "nothing to change"

    try:
        applied = srv_runner.commit_preview(staged)
    finally:
        shutil.rmtree(staged["out"], ignore_errors=True)
    if applied is None:
        raise ValueError("the model or script changed during the rebuild; try again")
    if not applied["ok"]:
        raise ValueError(applied["error"])
    try:
        panel.snapshot(model)
    except Exception:  # noqa: BLE001  version history is optional for the parameter edit
        pass
    _set_undo(key, None if undo else before)
    res = update(key, model)
    if motion.needed(model):   # no hook follows this build: the joints come after the shape
        bridge.start_sync(model, motion=True)
    tail = (" (not shown yet: SolidCraft has no free connection, close chats you do not use)" if res.get("busy") else
            "" if res["open"] else " (open the design to see it)")
    failed = f" (could not write: {', '.join(applied['failed'])})" if applied["failed"] else ""
    return f"{', '.join(applied['changes'])} in {time.time() - t:.1f} s{tail}{failed}{_missing(res)}"


def inbox(model):
    """Inbox of the chat that works on this model: the newest <folder>/.CAD4Ai/s-* from the model's folder upwards
    (the CAD4Ai mod appends its files to the message draft), or None."""
    d = os.path.dirname(native.folder_of(model))
    for _ in range(6):
        found = glob.glob(os.path.join(d, ".CAD4Ai", "s-*"))
        if found:
            stamp = lambda p: max([os.path.getmtime(p)] + [os.path.getmtime(x) for x in  # noqa: E731
                                                           glob.glob(os.path.join(p, "*.json"))])
            return os.path.join(max(found, key=stamp), "inbox")
        d, up = os.path.dirname(d), d
        if d == up:
            return None
    return None


def ask(model, text):
    """The person's words with what is selected and noted in SolidCraft, as a draft in Claude's chat."""
    from . import bridge, client
    L = [f"From SolidCraft, model {native.folder_of(model)}:", text.strip()]
    try:
        sel = bridge.selection(model)
    except client.ScError:
        sel = []
    for s in sel[:20]:
        at = " at " + ", ".join(f"{x:.2f}" for x in s["point"]) if s.get("point") else ""
        L.append(f"- selected {s['type']} of {s.get('part', '?')}{at}")
    for n in bridge.notes(model)[:20]:
        at = " at " + ", ".join(f"{x:.2f}" for x in n["at"]) if n.get("at") else ""
        L.append(f"- note {n['id']} on {n.get('part') or n.get('on')}{at}: {n['text']}")
    box = inbox(model)
    if not box:
        raise ValueError("no Claude chat with CAD4Ai found for this project")
    sid = time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}"
    _write(os.path.join(box, sid + ".json"), {"id": sid, "kind": "ask", "model": "", "name": "ask",
                                              "comment": "\n".join(L)[:8000], "created": time.time()})
    return "sent to the chat as a draft"


def handle(key, req):
    """Do one request; every outcome ends as a status line of the panel."""
    if key == ANY:
        return _open_from_anywhere(req)
    model = model_of(key)
    if not model or not native.is_native(model):
        return None
    from . import panel
    do = req.get("do")
    extra = {}
    try:
        if do in panel.BUSY or do == "variant":
            busy = panel.BUSY.get(do) or f"opening {str(req.get('name'))[:60]} ... a big model takes minutes the first time"
            publish(key, model, status=busy)
            refresh(key, model)
        if do == "set":
            status = set_params(key, model, {str(req.get("name")): req.get("value")})
        elif do == "undo":
            old = (_read(os.path.join(ROOT, key, "state.json"), {}) or {}).get("undo")
            status = set_params(key, model, old, undo=True) if old else "nothing to undo"
        elif do == "ask":
            status = ask(model, str(req.get("text") or "")[:4000])
        elif do in ("sync", "show"):   # from another process of ours that found SolidCraft full
            status = _said(update(key, model, do))
        elif do == "variant":
            status = _variant(model, str(req.get("name")))
        elif do in panel.ACTIONS:
            res = panel.ACTIONS[do](key, model, req)
            if isinstance(res, dict):
                status, extra = res.pop("status"), res
            else:
                status = res
        else:
            status = f"unknown request {do!r}"
    except ValueError as e:
        status, extra = f"refused: {e}", {}
    except Exception as e:  # noqa: BLE001 - the panel must hear about it, and the next request must still be served
        status, extra = f"failed: {type(e).__name__}: {str(e)[:200]}", {}
    publish(key, model, status=status, **extra)
    refresh(key, model)
    return status


def _open_from_anywhere(req):
    from . import bridge, client, panel
    if req.get("do") not in ("open", "dashboard"):
        return None
    try:
        status = panel.ACTIONS[req["do"]](ANY, None, req)
    except ValueError as e:
        status = f"refused: {e}"
    except Exception as e:  # noqa: BLE001
        status = f"failed: {type(e).__name__}: {str(e)[:200]}"
    _write(os.path.join(ROOT, ANY, "state.json"), {"status": status})
    try:
        with bridge._connect(ROOT) as c:
            bridge.refresh_panel(c, {"active": True})
    except client.ScError:
        pass
    return status


def _variant(model, label):
    import srv_history
    from . import bridge
    hit = next((i for i in srv_history.variants_of(native.folder_of(model))["items"] if i["label"] == label), None)
    if not hit:
        raise ValueError(f"no variant {label}")
    res = bridge.show(hit["path"], start=False)
    if res.get("busy"):
        raise ValueError(res["note"])
    return f"variant {label} opened in its own tab"


def refresh(key, model):
    """Ask the panel to read state.json again."""
    from . import bridge, client
    path = bridge.design_path(model)
    try:
        with bridge._connect(os.path.dirname(path)) as c:
            bridge.refresh_panel(c, bridge._tab(c, path))
    except client.ScError:
        pass   # the app is closed, or the plugin is not installed


# ---------------------------------------------------------------- the process

def running():
    a = _read(os.path.join(ROOT, "alive.json"), {}) or {}
    return time.time() - a.get("t", 0) < 3 * BEAT


def ensure():
    """Start the process when none runs."""
    if running() or os.environ.get("CAD4AI_SC_SERVE") == "0":
        return
    flags = (0x00000008 | 0x08000000) if os.name == "nt" else 0   # DETACHED_PROCESS | CREATE_NO_WINDOW
    subprocess.Popen([sys.executable, "-B", os.path.join(VIEWER, "cad4ai.py"), "sc", "serve"], creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)


def pending():
    """[(key, path)] of the requests waiting, oldest first."""
    out = glob.glob(os.path.join(ROOT, "*", "request-*.json"))
    return [(os.path.basename(os.path.dirname(p)), p) for p in sorted(out, key=lambda p: (os.path.getmtime(p), p))]


def step():
    """Serve what waits now. Returns the number of requests done."""
    n = 0
    for key, p in pending():
        req = _read(p)
        if req is None and time.time() - os.path.getmtime(p) < 2:
            continue   # being written
        try:
            os.remove(p)
        except OSError:
            continue
        if isinstance(req, dict):
            handle(key, req)
            n += 1
    return n


def _code():
    """Stamp of the code this process runs: after an update of the plugin a new process takes over."""
    out = []
    for p in glob.glob(os.path.join(VIEWER, "cadtools", "sc", "*.py")) + glob.glob(os.path.join(VIEWER, "cadtools", "*.py")) \
            + glob.glob(os.path.join(VIEWER, "srv_*.py")):
        try:
            out.append((p, os.stat(p).st_mtime_ns))
        except OSError:
            pass
    return sorted(out)


def main():
    if running():
        return
    from . import bridge, client, dash
    bridge.pool = client.Shared()
    code, looked, renewed = _code(), time.time(), False
    os.makedirs(os.path.join(ROOT, ANY), exist_ok=True)
    stop = threading.Event()

    def beat():
        while not stop.wait(BEAT):
            _write(os.path.join(ROOT, "alive.json"), {"t": time.time(), "pid": os.getpid()})
    _write(os.path.join(ROOT, "alive.json"), {"t": time.time(), "pid": os.getpid()})
    threading.Thread(target=beat, daemon=True).start()
    catch_up()
    last = time.time()
    try:
        while time.time() - last < IDLE:
            watched = dash.step()
            if step() or waiting or watched:
                last = time.time()
            retry()
            if time.time() - looked > BEAT:
                looked = time.time()
                if _code() != code:
                    renewed = True
                    break
            time.sleep(0.2)
    finally:
        stop.set()
        for key, do in waiting.items():
            request(key, do)      # for the process that comes next
        bridge.pool.close()
        _write(os.path.join(ROOT, "alive.json"), {"t": 0})
        if renewed:
            ensure()
