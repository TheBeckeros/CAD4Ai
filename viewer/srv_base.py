"""Server base: shared state and locks, data folder, reading / writing json, model paths, opening a model, `current()`.

Split out of server.py; server.py re-exports every name, so `server.X` still works."""
from collections import OrderedDict
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import secrets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assist  # noqa: E402,F401
import canvas as CV  # noqa: E402,F401
import project as PROJ  # noqa: E402,F401


HERE = os.path.dirname(os.path.abspath(__file__))


IDLE_LIMIT = 30 * 60   # no request for this long (no viewer open, no chat prompt): the server exits; the next prompt restarts it


RUNNER_IDLE = 15 * 60  # the warm runner (several hundred MB with CadQuery) stops after this long without a rebuild


MODEL_EXT = (".stl", ".step", ".stp")


STATE = {"data": None, "last": time.time(), "pending_label": None}


LOCK = threading.RLock()


RUN_LOCK = threading.Lock()


EXPORT_LOCK = threading.Lock()


# ------------------------------------------------------------------ helpers

APP_ROOT = os.path.dirname(HERE)  # the plugin / app folder (repo or installed copy): never holds project data


def _app_root_of(path):
    """The app folder that contains `path`, if any: this plugin, any Claude plugin cache, or a CAD4Ai source
    checkout (a folder with .claude-plugin/plugin.json named CAD4Ai)."""
    p = os.path.abspath(path)
    low = p.lower().replace("\\", "/")
    if low.startswith(APP_ROOT.lower().replace("\\", "/") + "/") or low == APP_ROOT.lower().replace("\\", "/"):
        return APP_ROOT
    if "/.claude/plugins/" in low:
        i = low.index("/.claude/plugins/")
        return p[:i + len("/.claude/plugins")]
    d = p
    for _ in range(8):
        manifest = os.path.join(d, ".claude-plugin", "plugin.json")
        if os.path.isfile(manifest):
            try:
                with open(manifest, encoding="utf-8") as f:
                    if json.load(f).get("name") == "CAD4Ai":
                        return d
            except (OSError, ValueError):
                pass
        nd = os.path.dirname(d)
        if nd == d:
            break
        d = nd
    return None


def safe_data_dir(path):
    """Session data (notes, screenshots, tokens) of a chat whose folder is the app itself goes to
    ~/.CAD4Ai/sessions/<app folder name>/ instead, so the app folder stays clean."""
    root = _app_root_of(path)
    if not root:
        return path
    name = re.sub(r"[^\w.-]+", "_", os.path.basename(root.rstrip("\\/")) or "app")
    return os.path.join(assist.APP_HOME, "sessions", name, os.path.basename(os.path.abspath(path).rstrip("\\/")))


JOBS = {}


def _cur_step():
    cur = current() or {}
    step = cur.get("step") or (cur.get("path") if (cur.get("path") or "").lower().endswith((".step", ".stp")) else None)
    return step, cur.get("script")


def job_args(tool, body, step, script):
    """The cad4ai.py arguments of one computation; ValueError with a text for the person."""
    if tool == "assembly":   # the order of assembly, kept as <model>.explode.json for the view
        if not step:
            raise ValueError("no model with parts open")
        return ["assembly", step, "--write", "--limit", "400"]
    if tool in ("report", "variants"):
        if not step:
            raise ValueError("no STEP model open")
        args = [tool, step]
    elif tool == "fem":
        if not step:
            raise ValueError("no STEP model open")
        args = ["fem", step, str(body["part"])] + sum((["--fix", f] for f in body.get("fix") or []), []) + \
            sum((["--load", f] for f in body.get("load") or []), []) + ["--elements", str(int(body.get("elements") or 40000))]
        if body.get("material"):
            args += ["--material", str(body["material"])]
    elif tool == "dfm":
        if not step:
            raise ValueError("no STEP model open")
        args = ["dfm", step, str(body["part"]), "--process", str(body.get("process") or "print")]
    elif tool == "optimize":
        if not script:
            raise ValueError("the model has no parametric script")
        args = ["optimize", script] + sum((["--vary", v] for v in body.get("vary") or []), []) + \
            [("--maximize" if body.get("maximize") else "--minimize"), str(body.get("objective") or "mass")] + \
            sum((["--subject", c] for c in body.get("subject") or []), []) + ["--budget", str(int(body.get("budget") or 20))]
        if body.get("fem"):
            args += ["--fem", str(body["fem"])]
    else:
        raise ValueError(f"unknown tool {tool}")
    return args


def start_job(body):
    """Long local computations of the Checks / Compute windows, run by cad4ai.py in the background."""
    tool = body.get("tool")
    step, script = _cur_step()
    cli = [sys.executable, "-B", os.path.join(HERE, "cad4ai.py")]
    try:
        args = job_args(tool, body, step, script)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    jid = secrets.token_hex(4)
    JOBS[jid] = {"id": jid, "tool": tool, "state": "running", "t0": time.time(), "result": None}

    def run():
        try:
            r = subprocess.run(cli + args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=3600, creationflags=0x08000000 if os.name == "nt" else 0)
            try:
                JOBS[jid]["result"] = json.loads(r.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                JOBS[jid]["result"] = {"ok": False, "error": (r.stderr or r.stdout or "no output")[-600:]}
        except subprocess.TimeoutExpired:
            JOBS[jid]["result"] = {"ok": False, "error": "timeout"}
        JOBS[jid]["state"] = "done"
        JOBS[jid]["seconds"] = round(time.time() - JOBS[jid]["t0"], 1)
    threading.Thread(target=run, daemon=True).start()
    for k in sorted(JOBS, key=lambda k: JOBS[k]["t0"])[:-30]:  # keep the last 30
        JOBS.pop(k, None)
    return {"ok": True, "id": jid}


def data_dir():
    return STATE["data"] or ""


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def core_variant_base(p):
    from cadtools import core
    return core.variant_base(p)


def write_json(path, obj):
    from cadtools import fsutil
    fsutil.atomic_write(path, json.dumps(obj, ensure_ascii=False, indent=1))   # a tmp name of its own: no clash


def stamp():
    return time.strftime("%Y%m%d-%H%M%S") + "-%03d" % (int(time.time() * 1000) % 1000)


def is_model(path):
    """A model the viewer shows: a .stl / .step / .stp file, or a native .cad4ai folder (or its manifest.json)."""
    from cadtools import native
    return bool(path) and ((path.lower().endswith(MODEL_EXT) and os.path.isfile(path)) or native.is_native(path))


def model_path(path):
    """The path a model is known by: a native model's folder (no trailing separator, never its manifest)."""
    from cadtools import native
    return native.folder_of(path) if native.is_native(path) else path


def model_stat(path):
    """os.stat of the model's version: a native folder's manifest (written last by every save), else the file."""
    from cadtools import native
    return os.stat(os.path.join(native.folder_of(path), native.MANIFEST)) if native.is_native(path) else os.stat(path)


def sibling_step(stl):
    base = os.path.splitext(stl)[0]
    for ext in (".step", ".stp", ".STEP", ".STP"):
        if os.path.isfile(base + ext):
            return base + ext
    return None


_EXPORT_CALL = re.compile(r"exporters\.export|export_?step|exportStep|\.save\(|\.export\(", re.I)
_SCRIPT_INDEX = OrderedDict()
_SCRIPT_GUARD = threading.Lock()


def find_script(stl):
    """Script that builds the model: a .py in the same folder that mentions the file name.
    Several scripts may mention it (a motion or report script that reads panel.step next to the panel.py
    that writes it), so the builder wins: same name as the model, an export call, not a reader of another
    candidate script; the newest file only breaks ties."""
    folder = os.path.dirname(stl)
    stem = os.path.splitext(os.path.basename(stl))[0]
    base = stem.split("@", 1)[0]  # variants bracket@A-light.step come from bracket.py
    # Polling revisits the same folder many times. Cache misses as well as hits,
    # retaining source only for candidates (needed for the reader/builder tie-break).
    key = (os.path.abspath(folder), stem)
    with _SCRIPT_GUARD:
        old, winner = _SCRIPT_INDEX.get(key, ({}, None))
    index = {}
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                n = entry.name
                if not n.endswith(".py") or n.startswith(".cad4ai_"):
                    continue
                try:
                    st = entry.stat()
                    stamp = (st.st_mtime_ns, st.st_size, st.st_ctime_ns, st.st_ino)
                    if n in old and old[n][0] == stamp:
                        index[n] = old[n]
                        continue
                    if not entry.is_file():
                        continue
                    with open(entry.path, encoding="utf-8", errors="replace") as f:
                        src = f.read()
                except OSError:
                    continue   # retry a transient sharing violation at the next poll
                matches = any(s + ext in src for s in {stem, base} for ext in (".stl", ".step", ".stp", ".cad4ai"))
                matches |= any(q + s in src for s in {stem, base} for q in ('"', "'"))
                # Path(__file__).with_suffix(".step") does not contain the literal model name.
                if not matches and os.path.splitext(n)[0] in (stem, base):
                    matches = "__file__" in src and bool(_EXPORT_CALL.search(src))
                index[n] = (stamp, src if matches else None)
    except OSError:
        return None
    if index == old:
        return os.path.join(folder, winner) if winner else None
    found = {n: src for n, (_, src) in index.items() if src is not None}

    def rank(n):
        src = found[n]
        reads_other = any(o != n and o in src for o in found)  # panel_motion.py opens panel.py for its values
        return (os.path.splitext(n)[0] in (stem, base), not reads_other, bool(_EXPORT_CALL.search(src)),
                index[n][0][0], n)
    winner = max(found, key=rank, default=None)
    with _SCRIPT_GUARD:
        _SCRIPT_INDEX[key] = (index, winner)
        _SCRIPT_INDEX.move_to_end(key)
        if len(_SCRIPT_INDEX) > 16:
            _SCRIPT_INDEX.popitem(last=False)
    return os.path.join(folder, winner) if winner else None


_LONE_BACKSLASH = re.compile(r'\\\\|\\(?!["/])')


def lenient_json(text, path_keys=("path",)):
    """JSON of a request body. A Windows path sent with single backslashes ({"path":"C:\\Users\\x\\a.step"} typed in
    a shell) is not valid JSON, or turns \\n, \\t in "D:\\new\\top" into control characters; then the lone
    backslashes are read as path separators - for the path keys only, other text keeps its line breaks."""
    if not (text or "").strip():
        return {}
    as_path = lambda: json.loads(_LONE_BACKSLASH.sub(  # noqa: E731
        lambda m: m.group(0) if m.group(0) == "\\\\" else "\\\\", text))
    try:
        val = json.loads(text)
    except ValueError:
        return as_path()
    if isinstance(val, dict) and any(isinstance(val.get(k), str) and any(ord(c) < 32 for c in val[k])
                                     for k in path_keys):
        try:
            fixed = as_path()
            val.update({k: fixed[k] for k in path_keys if k in fixed})
        except ValueError:
            pass
    return val


def open_model(path):
    path = model_path(path)
    st = model_stat(path)
    from srv_history import inherit_step_history  # late: srv_history imports this module
    inherit_step_history(path)
    write_json(os.path.join(STATE["data"], "latest.json"),
               {"path": path, "name": os.path.basename(path), "mtimeMs": st.st_mtime * 1000, "size": st.st_size})


def change_sig():
    """A cheap fingerprint (a few os.stat) of all that /api/latest depends on: the pointer to the model, its files and
    the live views of running scripts."""
    from cadtools import live, talk
    latest = os.path.join(data_dir(), "latest.json")
    paths = [latest]
    path = read_json(latest, {}).get("path")
    if path:
        stem = os.path.splitext(path)[0]
        paths += [path, os.path.join(path, "manifest.json"), stem + ".step", talk._said_file(path)]
        paths += [s + e for s in dict.fromkeys((stem, core_variant_base(stem))) for e in (".motion.json", ".explode.json", ".parts.json")]
    try:
        runs = os.listdir(live.root())
    except OSError:
        runs = []
    paths += [os.path.join(live.root(), pid, *n) for pid in runs for n in (("state.json",), ("live.cad4ai", "manifest.json"))]
    out = []
    for p in paths:
        try:
            st = os.stat(p)
            out.append((p, st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((p, 0, 0))
    return hashlib.sha1(repr(out).encode()).hexdigest()[:16]


def wait_change(sig, ms):
    """Returns the new fingerprint as soon as it differs from `sig`, at the latest after `ms` milliseconds."""
    end = time.time() + min(max(float(ms), 0), 20000) / 1000
    while True:
        now = change_sig()
        if now != sig or time.time() >= end:
            return now
        time.sleep(0.05)


def note_opened(path):
    """A model a person opened (not Claude): the mod tells Claude about it with the next message."""
    info = {"id": stamp(), "path": path}
    script = find_script(path)
    if script:
        info["script"] = script
    write_json(os.path.join(STATE["data"], "opened.json"), info)


def library():
    """Models (.step/.stp/.stl, variants grouped) and canvas files (.platno.json) next to the data dir: newest first."""
    root = os.path.abspath(STATE["data"] or ".")
    while os.path.dirname(root) != root and not os.path.basename(root).startswith(".CAD4Ai"):
        root = os.path.dirname(root)  # data dir is <project>/.CAD4Ai[/<session>]
    root = os.path.dirname(root) if os.path.basename(root).startswith(".CAD4Ai") else os.path.dirname(os.path.abspath(STATE["data"] or "."))
    skip = {"node_modules", "__pycache__", "venv", "graphify-out"}
    models, canvases = {}, []
    for dp, dns, fns in os.walk(root):
        # a .cad4ai folder is one model (its shapes/ and mesh/ are not models): listed, never walked into
        fns = fns + [d for d in dns if d.lower().endswith(".cad4ai") and is_model(os.path.join(dp, d))]
        dns[:] = [d for d in dns if not d.startswith(".") and d not in skip and dp[len(root):].count(os.sep) < 3
                  and not d.lower().endswith(".cad4ai")]
        for fn in fns:
            full = os.path.join(dp, fn)
            low = fn.lower()
            try:
                st = model_stat(full)
            except OSError:
                continue
            if low.endswith(".platno.json"):
                canvases.append({"name": fn[:-12], "path": full, "mtime": st.st_mtime})
            elif low.endswith(MODEL_EXT + (".cad4ai",)) and ".ref." not in low:
                stem = os.path.splitext(fn)[0]
                base, _, label = stem.partition("@")
                m = models.setdefault(os.path.join(dp, base), {"name": base, "path": full, "mtime": st.st_mtime, "size": st.st_size, "variants": []})
                if label:
                    m["variants"].append(label)
                if st.st_mtime >= m["mtime"]:
                    m.update(path=full, mtime=st.st_mtime, size=st.st_size)
    by_time = lambda x: -x["mtime"]  # noqa: E731
    cur = current()
    return {"root": root, "current": cur and cur.get("path"), "models": sorted(models.values(), key=by_time)[:80], "canvases": sorted(canvases, key=by_time)[:40]}


_MOTION_BUSY = set()


_MOTION_TRIED = {}   # step -> (model key, motion file written) after the last run


def auto_motion(step):
    """parts.json "motion" keys -> motion.json, regenerated in the background after every rebuild."""
    try:
        from cadtools import motion as mo
        if step in _MOTION_BUSY or not mo.needed(step):
            return
        # One run per model state. Tools edited or updated under a running server give the child another
        # key than ours, so needed() stays true forever and every poll would start a run.
        key, out = mo._key(step), mo.motion_file(step)
        if _MOTION_TRIED.get(step) == (key, os.path.isfile(out)):
            return
    except Exception:  # noqa: BLE001
        return
    _MOTION_BUSY.add(step)

    def go():
        try:
            subprocess.run([sys.executable, "-B", os.path.join(HERE, "cad4ai.py"), "motion", step],
                           capture_output=True, timeout=600, creationflags=0x08000000 if os.name == "nt" else 0)
        finally:
            _MOTION_TRIED[step] = (key, os.path.isfile(out))
            _MOTION_BUSY.discard(step)
    threading.Thread(target=go, daemon=True).start()


def current():
    """Current model from latest.json, completed with the actual file state."""
    info = read_json(os.path.join(data_dir(), "latest.json"), {})
    path = info.get("path")
    if not is_model(path):
        return {}
    path = model_path(path)
    st = model_stat(path)
    native = path.lower().endswith(".cad4ai")
    # format: "cad4ai" (native folder: path and step = the folder, times and size = its manifest's), "step" or "stl"
    out = {"path": path, "name": os.path.basename(path), "mtimeMs": st.st_mtime * 1000, "size": st.st_size,
           "format": "cad4ai" if native else os.path.splitext(path)[1].lower().lstrip(".").replace("stp", "step")}
    step = path if native else sibling_step(path)
    if step:
        out["step"] = step
        out["stepMtimeMs"] = model_stat(step).st_mtime * 1000
    script = find_script(path)
    if script:
        out["script"] = script
        cages = os.path.splitext(script)[0] + ".cage.json"   # organic shapes a person may pull (subd.Cage.tune)
        if os.path.isfile(cages):
            out["cages"], out["cagesMtimeMs"] = cages, os.path.getmtime(cages) * 1000
    motion = os.path.splitext(path)[0] + ".motion.json"
    if step:
        auto_motion(step)
    if os.path.isfile(motion):
        out["motion"] = motion
        out["motionMtimeMs"] = os.path.getmtime(motion) * 1000
    explode = os.path.splitext(path)[0] + ".explode.json"
    if os.path.isfile(explode):
        out["explode"] = explode
        out["explodeMtimeMs"] = os.path.getmtime(explode) * 1000
    # part attributes (type, group, subassembly…) written by Claude next to the model; variants share the base file
    for cand in (os.path.splitext(path)[0], core_variant_base(os.path.splitext(path)[0])):
        parts = cand + ".parts.json"
        if os.path.isfile(parts):
            out["parts"] = parts
            out["partsMtimeMs"] = os.path.getmtime(parts) * 1000
            break
    return out
