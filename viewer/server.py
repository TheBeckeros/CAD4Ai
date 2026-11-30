"""Local server for the interactive 3D viewer (CAD4Ai mod).

Static files:  /  /app.js  /geom.js  /analysis.js
API:
  GET  /api/ping
  GET  /api/latest                  current model (+ STEP, script, parameters if available)
  GET  /api/file?path=              raw bytes of .stl/.step/.stp
  GET  /api/params                  parameters from the script header
  GET  /api/motion                  joints and animations from <model>.motion.json
  GET  /api/explode                 disassembly steps from <model>.explode.json
  GET  /api/parts                   part attributes (type, group, subassembly) from <model>.parts.json
  POST /api/params {values}         writes values, runs the script, returns its output
  POST /api/params/preview {values} runs a copy with these values; the files stay, the viewer shows the result
  POST /api/params/save             writes the previewed values and files (no rebuild)
  POST /api/params/discard          drops the preview
  GET  /api/history                 versions of the current model
  GET  /api/history/file?id=&kind=  stl|step of a version
  POST /api/history/restore {id}    restores a version (model + script)
  GET  /api/annotations             notes for the current model with their status
  POST /api/annotations/status      {id, status: open|done|hidden, note?}
  POST /api/annotate                stores a note (JSON + PNG) in <data>/inbox
  POST /api/annotate-batch          {model, name, step, markers:[{label, type, points, faceNormal, part, note}], camera, parts}
                                    all viewer markers as one inbox note (kind batch)
  POST /api/screenshot {image}      saves a PNG screenshot to <data>/shots
  POST /api/data {data}             switches the data folder
  POST /api/open {path}             shows an existing .cad4ai folder (or its manifest.json) / .stl / .step
  GET  /api/variants                design variants <base>@<label>.step next to the model
  POST /api/variants/choose {path}  marks the chosen variant, adds a message for Claude
  GET  /api/export/formats          formats the Export menu offers
  POST /api/export {format, quality} converts the model, asks where to save (native dialog)
  POST /api/project/save {state, as?, dest?} saves a parameter preview in place and updates the open project; with
                                      "as" (or dest) saves model, script, exports, history, notes and a viewer
                                      copy into a new folder and opens it
  GET  /api/project-state           viewer-state.json of a saved project (dimensions, views, paint, markers)
  GET  /vendor/...                  viewer libraries saved with a project (offline)
  GET  /canvas                      AI construction canvas (canvas.html, canvas.js, geo.js); API /api/canvas* is in canvas.py
  GET  /sketch                      infinite-canvas sketch pad (sketch.html, sketch.js, ink.js)
  GET  /api/sketch?since=&wait=     items and snaps changed since rev since (wait: long-poll up to 25 s)
  POST /api/sketch/ops {put, del, snaps, by}  one atomic batch of item changes, returns the new rev
  POST /api/sketch/image {image}    stores a pasted image in <data>/sketch-images, returns its src
  GET  /api/sketch/image?f=         serves it
  POST /api/sketch/snap {rect, text, ids, image, scale, outside, direct?}  region redraw request for Claude (inbox)
  POST /api/sketch/proposal {snap, items, space?, note?}  Claude's redraw of that region, shown in the pad for Accept / Reject
  POST /api/sketch/send {image, text}  the whole canvas as a brief for Claude via <data>/inbox

Run:  python server.py --port 8766 --data <folder> [--detach]
Listens on 127.0.0.1 only (set CAD4AI_LAN=1 or create ~/.CAD4Ai-lan to listen on the network; other machines then
need the token in <data>/lan-token, GET /api/lan gives the full addresses for a tablet).
"""
import argparse
import ast
import base64
import contextlib
import hashlib
import importlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tokenize
import urllib.request
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.dont_write_bytecode = True   # no __pycache__ inside the app folder
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assist  # noqa: E402

import canvas as CV
import project as PROJ

HERE = os.path.dirname(os.path.abspath(__file__))
IDLE_LIMIT = 30 * 60   # no request for this long (no viewer open, no chat prompt): the server exits; the next prompt restarts it
RUNNER_IDLE = 15 * 60  # the warm runner (several hundred MB with CadQuery) stops after this long without a rebuild
STATIC = {"/": "viewer.html", "/index.html": "viewer.html", "/app.js": "app.js", "/geom.js": "geom.js", "/analysis.js": "analysis.js",
          "/sketch": "sketch.html", "/sketch.js": "sketch.js", "/ink.js": "ink.js",
          "/canvas": "canvas.html", "/canvas.js": "canvas.js", "/geo.js": "geo.js", "/lib.js": "lib.js",
          "/stepworker.js": "stepworker.js", "/stepparse.js": "stepparse.js"}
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


def start_job(body):
    """Long local computations of the Checks / Compute windows, run by cad4ai.py in the background."""
    tool = body.get("tool")
    step, script = _cur_step()
    cli = [sys.executable, "-B", os.path.join(HERE, "cad4ai.py")]
    if tool in ("report", "variants"):
        if not step:
            return {"ok": False, "error": "no STEP model open"}
        args = [tool, step]
    elif tool == "fem":
        if not step:
            return {"ok": False, "error": "no STEP model open"}
        args = ["fem", step, str(body["part"])] + sum((["--fix", f] for f in body.get("fix") or []), []) + \
            sum((["--load", f] for f in body.get("load") or []), []) + ["--elements", str(int(body.get("elements") or 40000))]
        if body.get("material"):
            args += ["--material", str(body["material"])]
    elif tool == "dfm":
        if not step:
            return {"ok": False, "error": "no STEP model open"}
        args = ["dfm", step, str(body["part"]), "--process", str(body.get("process") or "print")]
    elif tool == "optimize":
        if not script:
            return {"ok": False, "error": "the model has no parametric script"}
        args = ["optimize", script] + sum((["--vary", v] for v in body.get("vary") or []), []) + \
            [("--maximize" if body.get("maximize") else "--minimize"), str(body.get("objective") or "mass")] + \
            sum((["--subject", c] for c in body.get("subject") or []), []) + ["--budget", str(int(body.get("budget") or 20))]
        if body.get("fem"):
            args += ["--fem", str(body["fem"])]
    else:
        return {"ok": False, "error": f"unknown tool {tool}"}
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


def system_info():
    import platform
    info = {"python": sys.version.split()[0], "platform": platform.platform(), "cpus": os.cpu_count(),
            "app_folder": APP_ROOT, "app_home": assist.APP_HOME}
    try:
        import cadquery
        info["cadquery"] = cadquery.__version__
    except Exception:  # noqa: BLE001
        info["cadquery"] = None
    try:
        import OCP
        info["ocp"] = getattr(OCP, "__version__", "?")
    except Exception:  # noqa: BLE001
        info["ocp"] = None
    try:
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                        ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                        ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
        m = MS()
        m.l = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        info["ram_gb"], info["ram_free_gb"] = round(m.total / 2 ** 30, 1), round(m.avail / 2 ** 30, 1)
    except Exception:  # noqa: BLE001
        pass
    try:
        info["disk_free_gb"] = round(shutil.disk_usage(assist.APP_HOME).free / 2 ** 30, 1)
    except OSError:
        pass

    def ver(folder):
        try:
            with open(os.path.join(folder, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
                return json.load(f).get("version")
        except (OSError, ValueError):
            return None
    info["running_version"] = ver(APP_ROOT)
    try:
        with open(os.path.join(os.path.expanduser("~"), ".claude", "plugins", "installed_plugins.json"), encoding="utf-8") as f:
            inst = json.load(f).get("plugins", {}).get("CAD4Ai@CAD4Ai", [{}])[0]
        info["installed_version"], info["installed_path"] = inst.get("version"), inst.get("installPath")
    except (OSError, ValueError, IndexError):
        pass
    lib = os.path.join(assist.APP_HOME, "lib", "cadtools")
    src = os.path.join(HERE, "cadtools")
    try:
        stale = [f for f in os.listdir(src) if f.endswith(".py") and (not os.path.isfile(os.path.join(lib, f)) or
                 int(os.path.getmtime(os.path.join(lib, f))) != int(os.path.getmtime(os.path.join(src, f))))]
        info["lib_in_sync"], info["lib_stale"] = not stale, stale[:10]
    except OSError:
        info["lib_in_sync"] = False
    log = os.path.join(assist.APP_HOME, "cache", "hook", "log.jsonl")
    info["hooks_last_run"] = os.path.getmtime(log) if os.path.isfile(log) else None
    return info


def hook_log(n=200):
    p = os.path.join(assist.APP_HOME, "cache", "hook", "log.jsonl")
    try:
        with open(p, encoding="utf-8") as f:
            lines = f.readlines()[-n:]
    except OSError:
        return []
    out = []
    for ln in reversed(lines):
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out


CLAUDE_MD = os.path.join(os.path.expanduser("~"), ".claude", "CLAUDE.md")
RETRO_MD = os.path.join(os.path.expanduser("~"), ".claude", "model-retro-log.md")


def retro_rows():
    try:
        with open(RETRO_MD, encoding="utf-8") as f:
            lines = [ln.strip() for ln in f if ln.strip().startswith("|")]
    except OSError:
        return {"head": [], "rows": []}
    rows = [[c.strip() for c in ln.strip("|").split("|")] for ln in lines]
    rows = [r for r in rows if not all(set(c) <= set("-: ") for c in r)]
    return {"head": rows[0] if rows else [], "rows": rows[1:][::-1]}


def _script_path(raw):
    """'C:\\x\\a.py:12-40' -> 'C:\\x\\a.py' (drive letter kept)."""
    raw = str(raw or "")
    m = re.match(r"^(.*?\.py)(:\d.*)?$", raw)
    return os.path.abspath(m.group(1) if m else raw)


def plugin_update():
    """Refresh the marketplace, then update the plugin, with the claude CLI of this computer (fixed commands)."""
    exe = shutil.which("claude")
    if not exe:
        exe = os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe" if os.name == "nt" else "claude")
        if not os.path.isfile(exe):
            return {"ok": False, "error": "claude command not found on this computer"}
    output = []
    for args in (["plugin", "marketplace", "update", "CAD4Ai"], ["plugin", "update", "CAD4Ai@CAD4Ai"]):
        r = subprocess.run([exe, *args], capture_output=True, encoding="utf-8", errors="replace", timeout=120,
                           stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        output.append((r.stdout + r.stderr).strip())
        if r.returncode:
            return {"ok": False, "error": "\n".join(output)}
    return {"ok": True, "output": "\n".join(output)}


def plugin_action(body, local):
    """Actions of the Settings tabs (libraries, candidates, data)."""
    act = body.get("action")
    try:
        if act == "update":
            return plugin_update() if local else {"ok": False, "error": "only on this computer"}
        if act == "open-part":  # a library part as a model tab (STEP cached in ~/.CAD4Ai/cache/std)
            from cadtools import std
            p = std.step_file(str(body.get("code") or ""))
            open_model(p)
            return {"ok": True, "path": p}
        if act == "part-info":
            from cadtools import parts
            return {"ok": True, "info": parts.info(str(body.get("code") or ""))}
        if act == "find":
            from cadtools import parts
            return {"ok": True, "hits": parts.find(str(body.get("q") or ""))}
        if act == "candidate":
            from cadtools import libscan
            return libscan.decide(str(body.get("id")), str(body.get("decision")))
        if act == "new-family":
            from cadtools import userlib
            return {"ok": True, "file": userlib.new_family(str(body.get("id") or "family"), body.get("title"))}
        if act == "trim-cache":
            from cadtools import core
            return {"ok": True, "removed": core.prune_cache(max_mb=int(body.get("max_mb") or 2000))}
        if act == "rebuild-index":
            def go():
                from cadtools import index
                index.build()
            threading.Thread(target=go, daemon=True).start()
            return {"ok": True, "started": True}
        if act == "find-scripts":
            from cadtools import index
            return {"ok": True, **index.find(str(body.get("q") or ""), 10)}
        if act == "open-model":
            p = os.path.abspath(str(body.get("path") or ""))
            if not is_model(p):
                return {"ok": False, "error": "not a model file"}
            open_model(p)
            return {"ok": True}
        if act == "model-of-script":  # the model a script exports (same folder, named in the script)
            sp = _script_path(body.get("path"))
            folder = os.path.dirname(sp)
            src = open(sp, encoding="utf-8", errors="replace").read() if os.path.isfile(sp) else ""
            models = []
            for f in os.listdir(folder) if src else []:
                stem, ext = os.path.splitext(f)
                p = os.path.join(folder, f)
                if ext.lower() in (".cad4ai", ".step", ".stp") and "@" not in stem and stem in src and is_model(p):
                    models.append((model_stat(p).st_mtime_ns, ext.lower() == ".cad4ai", p))
            if not models:
                return {"ok": False, "error": "no exported model found next to the script"}
            open_model(max(models)[2])
            return {"ok": True}
        if act == "open-script":
            if not local:
                return {"ok": False, "error": "only on this computer"}
            p = _script_path(body.get("path"))
            if not p.lower().endswith(".py") or not os.path.isfile(p):
                return {"ok": False, "error": "not a script"}
            if os.name == "nt":
                os.startfile(p)  # noqa: S606 - the user's own script, opened in their editor
            return {"ok": True}
        if act == "reveal":
            if not local:
                return {"ok": False, "error": "only on this computer"}
            p = os.path.abspath(str(body.get("path") or ""))
            home = os.path.abspath(assist.APP_HOME)
            if not (p.lower().startswith(home.lower()) or p.lower().startswith(APP_ROOT.lower())) or not os.path.exists(p):
                return {"ok": False, "error": "not a CAD4Ai folder"}
            if os.name == "nt":
                os.startfile(p)  # noqa: S606 - opens Explorer on a CAD4Ai folder only
            return {"ok": True}
        return {"ok": False, "error": f"unknown action {act}"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def clean_app_folder():
    """Move session folders left inside the app folder (older versions wrote <cwd>/.CAD4Ai there) to
    ~/.CAD4Ai/sessions and drop bytecode caches. Runs at server start."""
    try:
        old = os.path.join(APP_ROOT, ".CAD4Ai")
        if os.path.isdir(old):
            dest = os.path.join(assist.APP_HOME, "sessions", re.sub(r"[^\w.-]+", "_", os.path.basename(APP_ROOT)))
            os.makedirs(dest, exist_ok=True)
            for n in os.listdir(old):
                src, dst = os.path.join(old, n), os.path.join(dest, n)
                if os.path.exists(dst):
                    shutil.rmtree(src, ignore_errors=True) if os.path.isdir(src) else os.remove(src)
                else:
                    shutil.move(src, dst)
            shutil.rmtree(old, ignore_errors=True)
        for root, dirs, _files in os.walk(APP_ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "vendor")]
            for d in list(dirs):
                if d == "__pycache__":
                    shutil.rmtree(os.path.join(root, d), ignore_errors=True)
                    dirs.remove(d)
    except OSError:
        pass


def data_dir():
    return STATE["data"] or ""


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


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


def find_script(stl):
    """Script that builds the model: a .py in the same folder that mentions the file name.
    Several scripts may mention it (a motion or report script that reads panel.step next to the panel.py
    that writes it), so the builder wins: same name as the model, an export call, not a reader of another
    candidate script; the newest file only breaks ties."""
    folder = os.path.dirname(stl)
    stem = os.path.splitext(os.path.basename(stl))[0]
    base = stem.split("@", 1)[0]  # variants bracket@A-light.step come from bracket.py
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    found = {}
    for n in names:
        if not n.endswith(".py") or n.startswith(".cad4ai_"):  # sandbox copies of doctor/optimize runs
            continue
        p = os.path.join(folder, n)
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                src = f.read()
        except OSError:
            continue
        if any(s + ".stl" in src or s + ".step" in src or s + ".cad4ai" in src or f'"{s}' in src or f"'{s}" in src for s in {stem, base}):
            found[n] = (p, src)
    if not found:
        return None

    def rank(n):
        p, src = found[n]
        reads_other = any(o != n and o in src for o in found)  # panel_motion.py opens panel.py for its values
        return (os.path.splitext(n)[0] in (stem, base), not reads_other, bool(_EXPORT_CALL.search(src)),
                os.path.getmtime(p))
    return found[max(found, key=rank)][0]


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
    inherit_step_history(path)
    write_json(os.path.join(STATE["data"], "latest.json"),
               {"path": path, "name": os.path.basename(path), "mtimeMs": st.st_mtime * 1000, "size": st.st_size})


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
    for cand in (os.path.splitext(path)[0], os.path.splitext(path)[0].split("@", 1)[0]):
        parts = cand + ".parts.json"
        if os.path.isfile(parts):
            out["parts"] = parts
            out["partsMtimeMs"] = os.path.getmtime(parts) * 1000
            break
    return out


def history_key(model_path):
    return hashlib.sha1(os.path.normcase(os.path.abspath(model_path)).encode()).hexdigest()[:12]


def history_dir(model_path):
    """Versions of a model, one place for the whole app (~/.CAD4Ai/history/<key>), whatever session shows it.
    Earlier they were kept per Claude session (<cwd>/.CAD4Ai/s-xxx/history) and copied again in every session."""
    return os.path.join(assist.APP_HOME, "history", history_key(model_path))


def history_versions(hdir):
    return sorted(e for e in os.listdir(hdir) if re.fullmatch(r"[0-9-]+", e)
                  and os.path.isfile(os.path.join(hdir, e, "meta.json")))


def merge_history(source, target):
    if not os.path.isdir(source) or os.path.normcase(source) == os.path.normcase(target):
        return
    with LOCK:
        shapes = os.path.join(source, "shapes")
        if os.path.isdir(shapes):
            shutil.copytree(shapes, os.path.join(target, "shapes"), dirs_exist_ok=True)
        for vid in history_versions(source):
            dest = os.path.join(target, vid)
            if not os.path.isfile(os.path.join(dest, "meta.json")):
                shutil.copytree(os.path.join(source, vid), dest, dirs_exist_ok=True)


def inherit_history(from_path, to_path):
    """Keep the saved versions when a rebuild switches a STEP model to its native folder."""
    import_project_history(from_path)
    merge_history(history_dir(from_path), history_dir(to_path))


_STEP_HISTORY_IMPORTED = set()


def inherit_step_history(path):
    """An external native save can be opened without going through the parameter runner."""
    if not path.lower().endswith(".cad4ai"):
        return
    step = sibling_step(path)
    if step and model_stat(step).st_mtime_ns <= model_stat(path).st_mtime_ns:
        key = history_dir(path)
        with LOCK:
            if key in _STEP_HISTORY_IMPORTED:
                return
            inherit_history(step, path)
            prune_history(key)
            _STEP_HISTORY_IMPORTED.add(key)


def prune_history(hdir, keep=None):
    """Keep the newest `keep` versions of a model (setting history.keep); older ones are deleted."""
    keep = keep or assist.load_settings()["history.keep"]
    try:
        entries = history_versions(hdir)
    except OSError:
        return 0
    old = entries[:-keep] if keep > 0 and len(entries) > keep else []
    for e in old:
        shutil.rmtree(os.path.join(hdir, e), ignore_errors=True)
    return len(old)


def housekeep(data):
    """Move version histories left in session folders (<cwd>/.CAD4Ai/s-*/history) to the app history,
    trim every model's history and drop session folders older than 30 days that hold nothing but a token
    and an old pointer. Runs in the background."""
    def run():
        try:
            parent = os.path.dirname(os.path.abspath(data))
            dest_root = os.path.join(assist.APP_HOME, "history")
            for sd in os.listdir(parent) if os.path.isdir(parent) else []:
                old = os.path.join(parent, sd, "history")
                if not (sd.startswith("s-") and os.path.isdir(old)):
                    continue
                for key in os.listdir(old):
                    src = os.path.join(old, key)
                    for vid in os.listdir(src) if os.path.isdir(src) else []:
                        dst = os.path.join(dest_root, key, vid)
                        if not os.path.exists(dst):
                            os.makedirs(os.path.dirname(dst), exist_ok=True)
                            shutil.move(os.path.join(src, vid), dst)
                    shutil.rmtree(src, ignore_errors=True)
                shutil.rmtree(old, ignore_errors=True)
            if os.path.isdir(dest_root):
                for key in os.listdir(dest_root):
                    prune_history(os.path.join(dest_root, key))
                    compress_history(os.path.join(dest_root, key))
            try:
                from cadtools import core as _core, install as _install
                _install.sync()
                _core.prune_cache()
            except Exception:  # noqa: BLE001
                pass
            cutoff = time.time() - 30 * 86400
            for sd in os.listdir(parent) if os.path.isdir(parent) else []:
                d = os.path.join(parent, sd)
                if not sd.startswith("s-") or os.path.abspath(d) == os.path.abspath(data) or os.path.getmtime(d) > cutoff:
                    continue
                left = [n for n in os.listdir(d) if n not in ("lan-token", "latest.json")]
                if all(os.path.isdir(os.path.join(d, n)) and not os.listdir(os.path.join(d, n)) for n in left):
                    shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass
    threading.Thread(target=run, daemon=True).start()


def hist_file(vdir, name):
    """A file of a history version: stored plain (newest) or gzip-compressed (older, see housekeep)."""
    p = os.path.join(vdir, name)
    if os.path.isfile(p):
        return p
    return p + ".gz" if os.path.isfile(p + ".gz") else None


def hist_bytes(p):
    import gzip
    if p.endswith(".gz"):
        with gzip.open(p, "rb") as f:
            return f.read()
    with open(p, "rb") as f:
        return f.read()


def hist_restore(p, dst):
    if p.endswith(".gz"):
        tmp = dst + ".cad4ai-restore"
        with open(tmp, "wb") as f:
            f.write(hist_bytes(p))
        os.replace(tmp, dst)
    else:
        shutil.copy2(p, dst)


def copy_native_version(source_manifest, source_shapes, target_manifest, target_shapes):
    return PROJ.copy_native_version(source_manifest, source_shapes, target_manifest, target_shapes)


def compress_history(hdir):
    """gzip the model files of every version but the newest (STEP text shrinks several times)."""
    import gzip
    try:
        entries = history_versions(hdir)
    except OSError:
        return
    for e in entries[:-1]:
        for name in ("model.step", "model.stl"):
            p = os.path.join(hdir, e, name)
            if not os.path.isfile(p):
                continue
            try:
                tmp = p + ".gz.tmp"
                with open(p, "rb") as fi, gzip.open(tmp, "wb", compresslevel=6) as fo:
                    shutil.copyfileobj(fi, fo, 1 << 20)
                os.replace(tmp, p + ".gz")
                os.remove(p)
            except OSError:
                pass


def snapshot_if_changed(cur):
    """Every new state of the model is stored as a version."""
    if not cur:
        return None
    with LOCK:
        hdir = history_dir(cur["path"])
        os.makedirs(hdir, exist_ok=True)
        entries = history_versions(hdir)
        is_native = cur.get("format") == "cad4ai"
        if entries:
            last = read_json(os.path.join(hdir, entries[-1], "meta.json"), {})
            if (abs(last.get("mtimeMs", 0) - cur["mtimeMs"]) < 1 and last.get("size") == cur["size"]
                    and (not is_native or last.get("hasNative"))):
                return entries[-1]
        vid = stamp()
        vdir = os.path.join(hdir, vid)
        os.makedirs(vdir)
        is_stl = cur["path"].lower().endswith(".stl")
        if is_stl:  # a STEP-only model is stored once, as model.step
            shutil.copy2(cur["path"], os.path.join(vdir, "model.stl"))
        if is_native:
            model = cur["path"]
            try:
                copy_native_version(os.path.join(model, "manifest.json"), os.path.join(model, "shapes"),
                                    os.path.join(vdir, "manifest.json"), os.path.join(hdir, "shapes"))
            except FileNotFoundError:
                # A save can prune the shapes listed by the previous manifest.
                shutil.rmtree(vdir, ignore_errors=True)
                return None
        elif cur.get("step") and os.path.isfile(cur["step"]):
            shutil.copy2(cur["step"], os.path.join(vdir, "model.step"))
        params = []
        if cur.get("script"):
            shutil.copy2(cur["script"], os.path.join(vdir, "script.py"))
            try:
                params = [{"name": p["name"], "value": p["value"]} for p in parse_params(cur["script"])]
            except Exception:  # noqa: BLE001
                params = []
        label = STATE.pop("pending_label", None) if STATE.get("pending_label") else None
        STATE["pending_label"] = None
        write_json(os.path.join(vdir, "meta.json"), {
            "id": vid, "time": time.time(), "label": label or "export",
            "mtimeMs": cur["mtimeMs"], "size": cur["size"], "params": params,
            "model": cur["path"], "hasNative": is_native, "hasStep": bool(cur.get("step") and os.path.isfile(cur["step"])),
            "hasStl": is_stl, "hasScript": bool(cur.get("script")),
        })
        prune_history(hdir)
        return vid


# -------------------------------------------------------------- variants

def variants_of(path):
    """Design variants: <base>@<label>.step|.stl in the model's folder, plus <base>.step itself."""
    folder = os.path.dirname(path)
    base = os.path.splitext(os.path.basename(path))[0].split("@", 1)[0]
    found = {}
    try:
        names = os.listdir(folder)
    except OSError:
        names = []
    for n in names:
        stem, ext = os.path.splitext(n)
        if ext.lower() not in MODEL_EXT + (".cad4ai",) or stem.endswith(".ref") or \
                (stem != base and not stem.startswith(base + "@")) or not is_model(os.path.join(folder, n)):
            continue
        prev, p = found.get(stem), os.path.join(folder, n)
        if prev is None or (ext.lower() != ".stl" and prev.lower().endswith(".stl")):  # STEP / native win over STL
            found[stem] = p
        elif ".stl" not in (ext.lower(), os.path.splitext(prev)[1].lower()) and \
                model_stat(p).st_mtime > model_stat(prev).st_mtime:  # native vs STEP of one stem: the newer one
            found[stem] = p
    items = []
    for stem, p in sorted(found.items(), key=lambda kv: (kv[0] != base, kv[0].lower())):
        items.append({"path": p, "name": os.path.basename(p), "label": stem.split("@", 1)[1] if "@" in stem else "base",
                      "mtimeMs": model_stat(p).st_mtime * 1000})
    choice = read_json(os.path.join(folder, base + ".variants.json"), {})
    return {"base": base, "chosen": choice.get("path"), "items": items if len(items) > 1 else []}


# ---------------------------------------------------------------- params

from cadtools.params import PARAM_NAME, SECTION, RANGE, parse_params, fmt_value, write_params  # noqa: E402,F401


COLOR_CACHE = {}


MESH_VER = "occt-import-js@0.0.23|bbr0.0015|a0.3|v1"   # reader + settings of stepparse.js: change together
MESH_MAX = 512 * 1024 * 1024
MESH_KEEP_MB = 1500


def mesh_dir():
    return os.path.join(assist.APP_HOME, "cache", "mesh")


def mesh_key(path):
    st = os.stat(path)
    return hashlib.sha1(f"{os.path.normcase(os.path.abspath(path))}|{st.st_mtime_ns}|{st.st_size}|{MESH_VER}".encode()).hexdigest()[:24]


def prune_mesh_cache():
    """Keep the mesh cache under MESH_KEEP_MB, the least recently used files go first."""
    try:
        fs = [os.path.join(mesh_dir(), n) for n in os.listdir(mesh_dir()) if n.endswith((".bin", ".tmp"))]
        fs = sorted(((os.path.getmtime(f), os.path.getsize(f), f) for f in fs), reverse=True)
    except OSError:
        return
    total = 0
    for t, size, f in fs:
        total += size
        if total > MESH_KEEP_MB * 1024 * 1024 or (f.endswith(".tmp") and time.time() - t > 3600):
            with contextlib.suppress(OSError):
                os.remove(f)


def step_colors(path):
    """Part colours read with OCCT XCAF (instance and per-solid colours the browser loader misses)."""
    key = (os.path.abspath(path), os.path.getmtime(path))
    if key not in COLOR_CACHE and len(COLOR_CACHE) >= 16:
        COLOR_CACHE.pop(next(iter(COLOR_CACHE)))
    if key not in COLOR_CACHE:
        try:
            r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "stepcolors.py"), path],
                               capture_output=True, text=True, timeout=300, encoding="utf-8",
                               creationflags=0x08000000 if os.name == "nt" else 0)
            COLOR_CACHE[key] = json.loads(r.stdout or "{}")
        except (subprocess.SubprocessError, ValueError) as e:
            return {"colors": {}, "error": str(e)}
    return COLOR_CACHE[key]


def native_mesh_pack(path, *, convert=False, shapes_dir=None):
    """Assemble cached local meshes here and leave OCC conversion and tessellation to another process."""
    from cadtools import native
    if not convert and not shapes_dir and PROJ.project_root(native.folder_of(path)):
        try:
            with open(native.prebuilt_pack_path(path), "rb") as f:
                return f.read()
        except FileNotFoundError:
            pass
    folder = native.from_step(path, cached_only=True) if convert else path
    if folder:
        try:
            cached = native.pack(folder, cached_only=True, shapes_dir=shapes_dir)
            if cached is not None:
                return cached
        except FileNotFoundError:
            if not convert:
                raise
            # A conversion of a newer STEP may have pruned this cached folder.
    code = (
        "import sys; from cadtools import native; "
        "path = native.from_step(sys.argv[1]) if sys.argv[2] == 'step' else sys.argv[1]; "
        "sys.stdout.buffer.write(native.pack(path, shapes_dir=sys.argv[3] or None))"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", code, os.path.abspath(path), "step" if convert else "native",
         os.path.abspath(shapes_dir) if shapes_dir else ""],
        cwd=HERE, capture_output=True, timeout=300,
        creationflags=0x08000000 if os.name == "nt" else 0,
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise ValueError(detail[-1] if detail else "could not build native mesh")
    return result.stdout


def run_script_cold(script):
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.basename(script)], cwd=os.path.dirname(script),
                       capture_output=True, text=True, timeout=600,
                       creationflags=0x08000000 if os.name == "nt" else 0)
    return {"ok": r.returncode == 0, "code": r.returncode, "stdout": r.stdout[-4000:],
            "stderr": r.stderr[-4000:], "ms": int((time.time() - t0) * 1000), "warm": False}


class Runner:
    """One warm Python process (runner.py) with CadQuery imported, reused for every parameter rebuild.

    It is restarted after a timeout, a crash, or every MAX_RUNS runs (memory); if it cannot start, scripts
    run the old way in a fresh process."""
    RESULT = "\x1eCAD4AI-RESULT "   # same marker as runner.py
    MAX_RUNS = 40

    def __init__(self):
        self.proc, self.lines, self.runs, self.lock = None, None, 0, threading.Lock()
        self.used = time.time()

    def stop_if_idle(self):
        """Free the memory of a runner nobody has used for RUNNER_IDLE seconds (it restarts on the next run)."""
        if self.proc and time.time() - self.used > RUNNER_IDLE and self.lock.acquire(blocking=False):
            try:
                if time.time() - self.used > RUNNER_IDLE:
                    self.stop()
            finally:
                self.lock.release()

    def _start(self):
        import queue
        self.proc = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "runner.py")], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                     errors="replace", creationflags=0x08000000 if os.name == "nt" else 0)
        self.lines, self.runs = queue.Queue(), 0
        proc, q = self.proc, self.lines

        def pump():
            for line in proc.stdout:
                if line.startswith(self.RESULT):
                    q.put(line[len(self.RESULT):])
            q.put(None)
        threading.Thread(target=pump, daemon=True).start()

    def _read(self, timeout):
        import queue
        try:
            line = self.lines.get(timeout=timeout)
        except queue.Empty:
            return None
        return None if line is None else json.loads(line)

    def stop(self):
        if self.proc:
            with contextlib.suppress(Exception):
                self.proc.kill()
        self.proc = None

    def warm(self):
        """Start the runner in the background so the first rebuild is already fast."""
        self.used = time.time()

        def go():
            with self.lock:
                if not self.proc or self.proc.poll() is not None:
                    try:
                        self._start()
                        self._read(120)  # the ready line, after the CadQuery import
                    except Exception:  # noqa: BLE001
                        self.stop()
        threading.Thread(target=go, daemon=True).start()

    def run(self, script, timeout=600, preview=None, trace=None):
        req = {"script": script, **({"preview": preview} if preview else {}), **({"trace": trace} if trace else {})}
        self.used = time.time()
        with self.lock:
            try:
                if not self.proc or self.proc.poll() is not None or self.runs >= self.MAX_RUNS:
                    self.stop()
                    self._start()
                    if not (self._read(120) or {}).get("ready"):
                        raise RuntimeError("runner did not start")
                self.proc.stdin.write(json.dumps(req) + "\n")
                self.proc.stdin.flush()
                res = self._read(timeout)
                if res is None:
                    raise RuntimeError("runner timed out or crashed")
                self.runs += 1
                return res
            except Exception:  # noqa: BLE001 - fall back to a fresh process
                self.stop()
        return run_preview_cold(req) if preview or trace else run_script_cold(script)


RUNNER = Runner()


def run_script(script):
    return RUNNER.run(script)


def run_preview_cold(req):
    try:
        r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "runner.py"), "--once", json.dumps(req)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        line = next(x for x in r.stdout.split("\n") if x.startswith(Runner.RESULT))
        return dict(json.loads(line[len(Runner.RESULT):]), warm=False)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "code": 1, "stdout": "", "stderr": f"preview: {e}", "ms": 0, "warm": False, "files": {}}


# ---------------------------------------------------------------- parameter preview
# STATE["preview"]: the model as it would be with other parameter values. Nothing is written to the model's
# folder until it is saved; a change of the script or the model by anyone else drops it.

def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def drop_preview():
    pv = STATE.pop("preview", None)
    if pv:
        shutil.rmtree(pv["out"], ignore_errors=True)


def active_preview(cur):
    """The preview of the model shown now, or None."""
    pv = STATE.get("preview")
    if not pv or not cur or not cur.get("script") or _norm(pv["script"]) != _norm(cur["script"]) \
            or _norm(pv["target"]) != _norm(cur.get("step") or cur["path"]):
        return None
    try:
        if (os.path.getmtime(pv["script"]), model_stat(pv["target"]).st_mtime) == pv["stamp"]:
            return pv
    except OSError:
        pass
    drop_preview()
    return None


def copy_preview_file(source, target):
    from cadtools import native

    if native.is_native(source):
        copy_native_version(os.path.join(source, native.MANIFEST), os.path.join(source, "shapes"),
                            os.path.join(target, native.MANIFEST), os.path.join(target, "shapes"))
    else:
        folder = os.path.dirname(target)
        os.makedirs(folder, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
            staged = tmp.name
        try:
            shutil.copyfile(source, staged)
            os.replace(staged, target)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(staged)


def rebuild_model(cur):
    """Rebuild the source and follow a legacy script's first native save."""
    from cadtools import native

    target = cur.get("step") or cur["path"]
    candidate = os.path.splitext(target)[0] + native.EXT
    before = model_stat(candidate).st_mtime_ns if native.is_native(candidate) else None
    res = run_script(cur["script"])
    if res["ok"] and _norm(candidate) != _norm(target) and native.is_native(candidate):
        if model_stat(candidate).st_mtime_ns != before:
            inherit_history(cur["path"], candidate)
            open_model(candidate)
    return res


def overlay_preview(pv, model_dir, model=None):
    """Put previewed outputs and parameter values into the packed copy and return its model path."""
    from cadtools import native

    src = os.path.dirname(os.path.abspath(pv["script"]))
    for target, q in pv["files"].items():
        if model and _norm(target) == _norm(pv["write_target"]):
            if native.is_native(q):
                model = native.folder_of(model)
                if not model.lower().endswith(native.EXT):
                    model = os.path.splitext(model)[0] + native.EXT
            elif native.is_native(model):
                q = native.from_step(q, cache=os.path.join(pv["out"], "native"))
            copy_preview_file(q, model)
            continue
        rel = os.path.relpath(target, src) if os.path.splitdrive(target)[0] == os.path.splitdrive(src)[0] else ".."
        if rel == ".." or rel.startswith(".." + os.sep):
            continue  # written outside the model's folder: not part of the project
        dst = os.path.join(model_dir, rel)
        copy_preview_file(q, dst)
    write_params(os.path.join(model_dir, os.path.basename(pv["script"])), pv["values"])
    return model


def make_preview(cur, values):
    from cadtools import native

    script, target = cur["script"], cur.get("step") or cur["path"]
    known = {p["name"]: p for p in parse_params(script)}

    def text(k, v):
        return fmt_value(v, known[k]["type"])

    values = {k: v for k, v in values.items() if k in known and text(k, v) != text(k, known[k]["value"])}
    if not values:
        drop_preview()
        return {"ok": True, "changes": [], "skipped": True}
    stamps = (os.path.getmtime(script), model_stat(target).st_mtime)
    out = tempfile.mkdtemp(prefix="cad4ai_pv_")
    res = RUNNER.run(script, preview={"values": values, "out": out})
    files = res.pop("files", {})
    base = _norm(os.path.splitext(target)[0])
    write_target = next((p for p in files if _norm(p) == _norm(target)), None)
    if write_target is None:
        for p, output in files.items():
            if _norm(os.path.splitext(p)[0]) != base:
                continue
            if native.is_native(output) or (native.is_native(target) and p.lower().endswith((".step", ".stp"))):
                write_target = p
                break
    if res["ok"] and not write_target:
        res.update(ok=False, stderr=res["stderr"] + f"\nThe script did not export {os.path.basename(target)}.")
    if not res["ok"]:
        shutil.rmtree(out, ignore_errors=True)
        return res
    step = files[write_target]
    if native.is_native(target) and not native.is_native(step):
        # A packaged STEP can still be rebuilt by its original, pure-CadQuery script.
        try:
            step = native.from_step(step, cache=os.path.join(out, "native"))
        except Exception as e:  # noqa: BLE001
            shutil.rmtree(out, ignore_errors=True)
            res.update(ok=False, stderr=f"{res['stderr']}\nCannot convert the STEP preview: {e}")
            return res
        del files[write_target]
        write_target = target
        files[write_target] = step
    drop_preview()
    STATE["preview"] = {"script": script, "target": target, "values": values, "out": out, "files": files,
                        "step": step, "stamp": stamps, "write_target": write_target}
    res["changes"] = [f"{k} {text(k, known[k]['value'])}\u2192{text(k, v)}" for k, v in values.items()]
    return res


def trace_build(cur, values=None):
    """One build of the model's script that writes nothing into its folder, to learn what it reads (Save As copies
    that into the project). None without a script or while another run holds the runner."""
    if not cur.get("script") or not RUN_LOCK.acquire(blocking=False):
        return None
    out = tempfile.mkdtemp(prefix="cad4ai_tr_")
    try:
        return RUNNER.run(cur["script"], timeout=900, trace={"out": out, "values": values or {}})
    finally:
        RUN_LOCK.release()
        shutil.rmtree(out, ignore_errors=True)


def save_preview(cur):
    """Copy the previewed files over the real ones (model first) and write the values into the script."""
    pv = active_preview(cur)
    if not pv:
        return None
    snapshot_if_changed(cur)  # keep the original state as a version
    failed = []
    write_target = pv["write_target"]
    for target, q in sorted(pv["files"].items(), key=lambda kv: _norm(kv[0]) != _norm(write_target)):
        try:
            copy_preview_file(q, target)
        except OSError as e:
            if _norm(target) == _norm(write_target):
                return {"ok": False, "error": f"cannot write {os.path.basename(target)}: {e}"}
            failed.append(os.path.basename(target))  # e.g. a table open in Excel
    changes = write_params(pv["script"], pv["values"])
    STATE["pending_label"] = "parameters: " + ", ".join(changes)
    if _norm(write_target) != _norm(pv["target"]):
        inherit_history(cur["path"], write_target)
        open_model(write_target)
    drop_preview()
    snapshot_if_changed(current())
    return {"ok": True, "changes": changes, "failed": failed}


# ---------------------------------------------------------------- notes

def project_notes(model):
    """Notes a saved project carries (<root>/notes/*.json): the notes of this model from wherever it was saved,
    also on another PC. Their screenshots are inside the project."""
    root = PROJ.project_root(model) if model else None
    ndir = os.path.join(root, "notes") if root else ""
    out = []
    for n in sorted(os.listdir(ndir)) if ndir and os.path.isdir(ndir) else []:
        a = read_json(os.path.join(ndir, n), None) if n.endswith(".json") else None
        if not isinstance(a, dict):
            continue
        a["id"] = a.get("id") or n[:-5]
        shot = a.get("screenshot")
        if shot and not os.path.isabs(shot):
            a["screenshot"] = os.path.join(root, *shot.split("/"))
        a["model"] = model
        out.append(a)
    return out


def annotations_for(model):
    inbox = os.path.join(data_dir(), "inbox")
    status = read_json(os.path.join(data_dir(), "status.json"), {})
    out = []
    try:
        names = sorted(n for n in os.listdir(inbox) if n.endswith(".json"))
    except OSError:
        names = []
    norm = os.path.normcase(os.path.abspath(model)) if model else None
    for n in names:
        a = read_json(os.path.join(inbox, n), None)
        if not a:
            continue
        a["id"] = a.get("id") or n[:-5]
        if norm and os.path.normcase(os.path.abspath(a.get("model") or "")) != norm:
            continue
        out.append(a)
    for a in out:
        s = status.get(a["id"], {})
        a["status"] = s.get("status", "open")
        a["statusNote"] = s.get("note", "")
    have = {a["id"] for a in out}
    for a in project_notes(model):
        if a["id"] in have:
            continue
        s = status.get(a["id"])   # a note from the project keeps the status it was saved with until changed here
        if s or "status" not in a:
            a["status"] = (s or {}).get("status", "open")
            a["statusNote"] = (s or {}).get("note", "")
        out.append(a)
    out.sort(key=lambda a: str(a["id"]))
    for i, a in enumerate(out, 1):
        a["number"] = i
    return out


def import_project_history(model):
    """Versions a saved project carries (<root>/history) join the app's history of this model, so the Versions tab
    shows them on another PC too. Only versions not there yet; runs once per model and server."""
    key = os.path.normcase(os.path.abspath(model))
    if key in _HIST_IMPORTED:
        return
    root = PROJ.project_root(model)
    src = os.path.join(root, "history") if root else ""
    if not src or not os.path.isdir(src):
        return
    dst = history_dir(model)
    with LOCK:
        if key in _HIST_IMPORTED:
            return
        merge_history(src, dst)
        _HIST_IMPORTED.add(key)


_HIST_IMPORTED = set()


MARK_POINTS = {"point": (1, 1), "line": (2, 2), "area": (3, 200)}


def _vec3(v):
    v = [float(c) for c in v]
    if len(v) != 3 or not all(math.isfinite(c) for c in v):
        raise ValueError("a point needs 3 finite coordinates")
    return v


def annotate_batch(body):
    """All viewer markers (point / line / area, a note each) as one inbox note with kind batch. A bad marker rejects all."""
    markers = body.get("markers")
    if not isinstance(markers, list) or not 0 < len(markers) <= 200:
        raise ValueError("markers: 1 to 200 expected")
    out = []
    for m in markers:
        typ = m.get("type") if isinstance(m, dict) else None
        if typ not in MARK_POINTS:
            raise ValueError("marker type must be point, line or area")
        pts = [_vec3(p) for p in m.get("points") or []]
        lo, hi = MARK_POINTS[typ]
        if not lo <= len(pts) <= hi:
            raise ValueError(f"a {typ} marker needs {lo}{'' if lo == hi else f' to {hi}'} points")
        out.append({"label": str(m.get("label") or "")[:8], "type": typ, "points": pts,
                    "faceNormal": _vec3(m.get("faceNormal") or [0, 0, 0]),
                    "part": None if m.get("part") is None else str(m["part"])[:200], "note": str(m.get("note") or "")[:4000]})
    sid = stamp()
    write_json(os.path.join(data_dir(), "inbox", f"{sid}.json"), {
        "id": sid, "kind": "batch", "model": str(body.get("model") or ""), "name": str(body.get("name") or ""),
        "step": body.get("step") or None,
        "comment": ("; ".join(f"{m['label']}: {m['note'] or '(no note)'}" for m in out))[:4000],
        "markers": out, "camera": body.get("camera") if isinstance(body.get("camera"), dict) else None,
        "parts": [str(p) for p in body.get("parts") or []][:500],
        "anchor": out[0]["points"][0], "anchorPart": out[0]["part"], "created": time.time()})
    return sid


# ---------------------------------------------------------------- sketch (infinite canvas)
# <data>/sketch.json = {"v": 2, "rev": n, "items": {id: item}, "snaps": {id: snap}}. Every change bumps rev and stamps the
# changed items / snaps with it, so a tab asks only for what changed since its last rev; deletions stay as tombstones.

SKETCH_V = 2
SNAP_MODEL = "claude-opus-5-5"
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
COLOR_RE = re.compile(r"^(ink|#[0-9a-fA-F]{6})$")
IMG_RE = re.compile(r"^[0-9a-f]{40}\.(png|jpg|webp)$")
IMG_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
SNAP_STATUS = ("pending", "proposed", "accepted", "rejected", "error")
SKETCH_COND = threading.Condition(LOCK)


def sketch_path():
    return os.path.join(data_dir(), "sketch.json")


def load_sketch():
    p = sketch_path()
    c = STATE.get("sk")
    if c and c[0] == p:
        return c[1]
    sk = read_json(p, None)
    if not isinstance(sk, dict) or sk.get("v") != SKETCH_V:
        if os.path.isfile(p):  # a sketch from the old pad: keep it aside instead of overwriting it
            os.replace(p, os.path.join(data_dir(), "sketch.v1.json"))
        sk = {"v": SKETCH_V, "rev": 0, "items": {}, "snaps": {}}
    STATE["sk"] = (p, sk)
    return sk


def _num(v, lim=1e7):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or abs(v) > lim:
        raise ValueError(f"bad number {v!r}")
    return round(float(v), 2)


def _color(v):
    v = v or "ink"
    if not isinstance(v, str) or not COLOR_RE.match(v):
        raise ValueError(f"bad color {v!r}")
    return v


def clean_item(it):
    """One canvas item as the pad stores it; raises ValueError on anything malformed."""
    if not isinstance(it, dict) or not ID_RE.match(str(it.get("id", ""))):
        raise ValueError("bad item id")
    t = it.get("t")
    out = {"id": it["id"], "t": t, "z": _num(it.get("z", 0), 1e15)}
    if t == "stroke":
        pts = it.get("pts")
        if not isinstance(pts, list) or not 1 <= len(pts) <= 20000 or not all(isinstance(p, list) and len(p) >= 2 for p in pts):
            raise ValueError("bad stroke points")
        out["pts"] = [[_num(p[0]), _num(p[1]), min(1.0, max(0.0, _num(p[2] if len(p) > 2 else 0.5)))] for p in pts]
        out["w"] = min(400.0, max(0.1, _num(it.get("w", 2))))
        out["tool"] = "hl" if it.get("tool") == "hl" else "pen"
        out["color"] = _color(it.get("color"))
    elif t == "text":
        if not isinstance(it.get("s"), str):
            raise ValueError("text needs s")
        out.update(x=_num(it.get("x")), y=_num(it.get("y")), s=it["s"][:5000], size=min(2000.0, max(2.0, _num(it.get("size", 18)))),
                   color=_color(it.get("color")))
    elif t == "image":
        src = str(it.get("src", ""))
        if not src.startswith("/api/sketch/image?f=") or not IMG_RE.match(src[20:]):
            raise ValueError("bad image src")
        out.update(src=src, x=_num(it.get("x")), y=_num(it.get("y")), w=max(1.0, _num(it.get("w"))), h=max(1.0, _num(it.get("h"))))
    else:
        raise ValueError(f"bad item type {t!r}")
    return out


def save_sketch_doc(sk):
    write_json(sketch_path(), sk)
    SKETCH_COND.notify_all()


def sketch_ops(put=(), dels=(), snaps=(), by=""):
    """Apply one batch atomically (all validated first): deletions, then puts, then snap status changes."""
    items = [clean_item(i) for i in put or []]
    ids = [str(i) for i in dels or []]
    if not all(ID_RE.match(i) for i in ids):
        raise ValueError("bad id to delete")
    sn = [s for s in snaps or [] if isinstance(s, dict) and s.get("status") in SNAP_STATUS]
    by = str(by)[:40]
    with SKETCH_COND:
        sk = load_sketch()
        sk["rev"] += 1
        r = sk["rev"]
        for i in ids:
            sk["items"][i] = {"id": i, "deleted": True, "rev": r, "by": by}
        for it in items:
            sk["items"][it["id"]] = {**it, "rev": r, "by": by}
        for s in sn:
            if s.get("id") in sk["snaps"]:
                sk["snaps"][s["id"]].update(status=s["status"], rev=r)
        save_sketch_doc(sk)
        return r


def sketch_changes(since, wait=0):
    with SKETCH_COND:
        if wait and load_sketch()["rev"] <= since:
            SKETCH_COND.wait_for(lambda: load_sketch()["rev"] != since, timeout=min(wait, 25))
        sk = load_sketch()
        items = [i for i in sk["items"].values() if i["rev"] > since and not (since == 0 and i.get("deleted"))]
        return {"v": SKETCH_V, "rev": sk["rev"], "items": items, "snaps": [s for s in sk["snaps"].values() if s["rev"] > since],
                "api": api_available()}


def api_available():
    import importlib.util  # noqa: PLC0415
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and importlib.util.find_spec("anthropic") is not None


def save_data_url(url, folder, name=None):
    """data:image/...;base64 -> file in <data>/<folder>; returns the file name (content hash) or raises ValueError."""
    m = re.match(r"^data:image/(png|jpeg|webp);base64,", url or "")
    if not m:
        raise ValueError("image must be a PNG, JPEG or WebP data URL")
    raw = base64.b64decode(url[m.end():])
    if len(raw) > 20 * 1024 * 1024:
        raise ValueError("image too large")
    ext = "jpg" if m.group(1) == "jpeg" else m.group(1)
    name = (name or hashlib.sha1(raw).hexdigest()) + "." + ext
    os.makedirs(os.path.join(data_dir(), folder), exist_ok=True)
    with open(os.path.join(data_dir(), folder, name), "wb") as f:
        f.write(raw)
    return name


def _shape_pts(raw):
    """Proposal shorthands (line / rect / ellipse) become stroke points."""
    t = raw.get("t")
    if t == "line":
        return [raw["a"], raw["b"]]
    x, y, w, h = (raw[k] for k in ("x", "y", "w", "h"))
    if t == "rect":
        return [[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]]
    if t == "ellipse":
        return [[x + w / 2 + w / 2 * math.cos(k * math.pi / 32), y + h / 2 + h / 2 * math.sin(k * math.pi / 32)] for k in range(65)]
    raise ValueError(f"bad proposal item type {t!r}")


def clean_proposal(raws, snap, space="world"):
    """Proposal items -> pad items in world units. Items with nothing inside the region are dropped; the pad clips the rest
    exactly to the region when it shows and accepts them."""
    rx, ry, rw, rh = snap["rect"]
    sc = snap.get("scale") or 1
    if space not in ("world", "rect", "image"):
        raise ValueError("space must be world, rect or image")
    k = 1 / sc if space == "image" else 1
    ox, oy = (0, 0) if space == "world" else (rx, ry)
    to_w = lambda p: [ox + _num(p[0]) * k, oy + _num(p[1]) * k] + ([_num(p[2])] if len(p) > 2 else [])  # noqa: E731
    inside = lambda p: rx - 1 <= p[0] <= rx + rw + 1 and ry - 1 <= p[1] <= ry + rh + 1  # noqa: E731
    out = []
    for n, raw in enumerate(raws if isinstance(raws, list) else []):
        if not isinstance(raw, dict):
            raise ValueError("proposal items must be objects")
        it = {"id": f"{snap['id']}-{snap.get('round', 1)}-{n}", "z": time.time() + n * 1e-4, "color": raw.get("color", "ink")}
        if raw.get("t") == "text":
            x, y = to_w([raw.get("x"), raw.get("y")])
            it.update(t="text", x=x, y=y, s=raw.get("s"), size=_num(raw.get("size", 18)) * k)
            if not inside([x, y]):
                continue
        else:
            try:
                pts = [to_w(p) for p in (raw["pts"] if raw.get("t", "stroke") == "stroke" else _shape_pts(raw))]
            except (KeyError, TypeError, IndexError) as e:
                raise ValueError(f"proposal item {n}: missing or malformed {e}") from None
            if not any(inside(p) for p in pts):
                continue
            lw = raw.get("lw", 2) if raw.get("t") in ("rect", "ellipse") else raw.get("lw", raw.get("w", 2))  # rect / ellipse use w for the box
            it.update(t="stroke", pts=pts, w=_num(lw) * k, tool="hl" if raw.get("tool") == "hl" else "pen")
        out.append(clean_item(it))
    return out


def sketch_snap(body):
    """A snap request: the region image, the instruction and the region's items go to Claude; returns the snap id."""
    rect = [_num(v) for v in body.get("rect") or []]
    text = str(body.get("text", "")).strip()[:4000]
    if len(rect) != 4 or rect[2] <= 0 or rect[3] <= 0 or not text:
        raise ValueError("snap needs rect [x, y, w, h] and text")
    sid = "snap-" + stamp()
    png = os.path.join(data_dir(), "shots", save_data_url(body.get("image"), "shots", sid))
    with SKETCH_COND:
        sk = load_sketch()
        ids = [i for i in body.get("ids") or [] if i in sk["items"] and not sk["items"][i].get("deleted")]
        region = [sk["items"][i] for i in ids]
        sk["rev"] += 1
        snap = {"id": sid, "rect": rect, "text": text, "ids": ids, "scale": _num(body.get("scale", 1)), "status": "pending",
                "round": 1, "rev": sk["rev"], "created": time.time()}
        sk["snaps"][sid] = snap
        outside = [i for i in sk["items"].values() if not i.get("deleted") and i["id"] not in ids]
        save_sketch_doc(sk)
    req = {"id": sid, "instruction": text, "rect": rect, "scale": snap["scale"], "image": png,
           "items": [{k: v for k, v in i.items() if k not in ("rev", "by")} for i in region],
           "outsideBounds": [b for b in body.get("outside") or []][:500], "outsideCount": len(outside),
           "answer": f"POST /api/sketch/proposal {{\"snap\": \"{sid}\", \"space\": \"world|rect|image\", \"items\": [...]}}"}
    req_file = os.path.join(data_dir(), "snaps", f"{sid}.json")
    write_json(req_file, req)
    if body.get("direct") and api_available():
        threading.Thread(target=snap_direct, args=(sid, req), daemon=True).start()
    else:
        write_json(os.path.join(data_dir(), "inbox", f"{sid}.json"), {
            "id": sid, "kind": "snap", "model": current().get("path", ""), "name": current().get("name", ""), "comment": text,
            "rect": rect, "scale": snap["scale"], "screenshot": png, "sketch": req_file, "created": time.time()})
    return sid


def sketch_proposal(sid, raws, space="world", note=""):
    with SKETCH_COND:
        sk = load_sketch()
        snap = sk["snaps"].get(sid)
        if not snap:
            raise KeyError("no such snap")
        if snap["status"] not in ("pending", "proposed", "error"):
            raise ValueError(f"snap is already {snap['status']}")
        items = clean_proposal(raws, snap, space)
        sk["rev"] += 1
        snap.update(status="proposed", proposal=items, note=str(note)[:1000], rev=sk["rev"])
        save_sketch_doc(sk)
        return len(items)


SNAP_SYSTEM = """You redraw one rectangular region of an engineer's hand-drawn sketch on an infinite canvas.
You get the region as an image, the instruction, and the region's items. Return the complete new content of the
region (it replaces everything drawn there): pen strokes as point lists in IMAGE PIXELS of the given image (0,0 = top-left),
straight parts as few points, curves as enough points to look smooth; text as {t: text, x, y, s, size}.
Keep what the instruction does not ask to change, stay inside the image, use color "ink" unless asked otherwise."""

SNAP_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["items", "note"],
    "properties": {
        "note": {"type": "string"},
        "items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["t"],
            "properties": {
                "t": {"type": "string", "enum": ["stroke", "text"]},
                "pts": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
                "w": {"type": "number"}, "color": {"type": "string"},
                "x": {"type": "number"}, "y": {"type": "number"}, "s": {"type": "string"}, "size": {"type": "number"},
            }}},
    },
}


def snap_direct(sid, req):
    """ANTHROPIC_API_KEY set: ask the model directly; the proposal (or the error) lands on the snap like one from the chat."""
    try:
        import anthropic  # noqa: PLC0415
        with open(req["image"], "rb") as f:
            img = base64.b64encode(f.read()).decode()
        items = json.dumps(req["items"], separators=(",", ":"))[:60000]
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": img}},
                   {"type": "text", "text": f"Instruction: {req['instruction']}\nImage scale: {req['scale']} px per world unit, "
                                            f"region {req['rect']} (world x, y, w, h).\nRegion items (world units): {items}"}]
        client = anthropic.Anthropic(max_retries=1, timeout=180)
        r = client.beta.messages.create(
            model=SNAP_MODEL, max_tokens=16000, system=SNAP_SYSTEM, messages=[{"role": "user", "content": content}],
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SNAP_SCHEMA}},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        if r.stop_reason in ("refusal", "max_tokens"):
            raise RuntimeError(f"no usable reply ({r.stop_reason})")
        data = json.loads(next(b.text for b in r.content if b.type == "text"))
        sketch_proposal(sid, data.get("items", []), "image", data.get("note", ""))
    except Exception as e:  # noqa: BLE001  (shown on the snap in the pad)
        with SKETCH_COND:
            sk = load_sketch()
            snap = sk["snaps"].get(sid)
            if snap and snap["status"] == "pending":
                sk["rev"] += 1
                snap.update(status="error", note=f"AI call failed: {str(e)[:300]}", rev=sk["rev"])
                save_sketch_doc(sk)


def sketch_send(body):
    """The whole canvas as a brief for Claude: a PNG plus a text list of what is on it."""
    sid = stamp()
    png = os.path.join(data_dir(), "shots", save_data_url(body.get("image"), "shots", "sketch-" + sid))
    with SKETCH_COND:
        live = [i for i in load_sketch()["items"].values() if not i.get("deleted")]
    count = {t: sum(1 for i in live if i["t"] == t) for t in ("stroke", "text", "image")}
    lines = [f"{count['stroke']} strokes, {count['text']} texts, {count['image']} images"]
    lines += [f'text at ({i["x"]:.0f}, {i["y"]:.0f}): {i["s"][:300]}' for i in sorted(live, key=lambda i: i.get("z", 0)) if i["t"] == "text"][:80]
    write_json(os.path.join(data_dir(), "inbox", f"{sid}.json"), {
        "id": sid, "kind": "sketch", "model": current().get("path", ""), "name": current().get("name", ""),
        "comment": str(body.get("text", ""))[:4000], "summary": "\n".join(lines), "screenshot": png, "sketch": sketch_path(),
        "created": time.time()})
    return sid


# ---------------------------------------------------------------- server

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if lan_on():
            self.send_header("Set-Cookie", f"cadlan={lan_token()}; Path=/; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path, ctype="application/octet-stream"):
        with open(path, "rb") as f:
            return self._send(200, f.read(), ctype)

    def _json_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 60 * 1024 * 1024:
            raise ValueError("too large")
        return lenient_json(self.rfile.read(n).decode("utf-8"))

    def _host_denied(self):
        """DNS rebinding: a foreign site whose name later points at 127.0.0.1 becomes "same origin" and passes the
        Origin check. Such a request still carries that name in Host, so only IP addresses and localhost are served."""
        if host_ok(self.headers.get("Host")):
            return False
        self._send(403, {"error": "unknown host name"})
        return True

    def _lan_denied(self, url):
        """Other machines (CAD4AI_LAN=1) need the token from <data>/lan-token, sent once as ?t= and kept in a cookie."""
        if self._host_denied():
            return True
        if self.client_address[0] in ("127.0.0.1", "::1"):
            return False
        tok = lan_token()
        if parse_qs(url.query).get("t", [""])[0] == tok:
            return False
        if f"cadlan={tok}" in (self.headers.get("Cookie") or ""):
            return False
        self._send(403, {"error": "token required"})
        return True

    def _mesh_store(self, url):
        """Store the parts the viewer read from a STEP file, if the file is still the version `key` was made for."""
        q = parse_qs(url.query)
        path, key = (q.get("path") or [""])[0], (q.get("key") or [""])[0]
        n = int(self.headers.get("Content-Length") or 0)
        if not 4 < n <= MESH_MAX:
            return self._send(400, {"error": "bad size"})
        data = self.rfile.read(n)
        if not path.lower().endswith((".step", ".stp")) or not os.path.isfile(path) or key != mesh_key(path):
            return self._send(409, {"error": "the file changed"})
        d = mesh_dir()
        os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, f"{key}.{secrets.token_hex(3)}.tmp")
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, os.path.join(d, key + ".bin"))
        prune_mesh_cache()
        return self._send(200, {"ok": True})

    def do_GET(self):  # noqa: C901
        STATE["last"] = time.time()
        url = urlparse(self.path)
        if self._lan_denied(url):
            return
        q = parse_qs(url.query)
        try:
            if url.path in STATIC:
                name = STATIC[url.path]
                ctype = "text/html; charset=utf-8" if name.endswith(".html") else "text/javascript; charset=utf-8"
                if STATE.get("vendor_ok") and name in ("viewer.html", "app.js", "stepworker.js"):  # libraries from this PC: works offline
                    with open(os.path.join(HERE, name), encoding="utf-8") as f:
                        return self._send(200, f.read().replace(PROJ.CDN, "/vendor/"), ctype)
                return self._file(os.path.join(HERE, name), ctype)
            if url.path.startswith("/vendor/"):  # the CDN libraries, copied next to a saved project's viewer
                rel = os.path.normpath(url.path[len("/vendor/"):])
                full = os.path.join(HERE, "vendor", rel)
                if rel.startswith("..") or os.path.isabs(rel) or not os.path.isfile(full):
                    return self._send(404, {"error": "not found"})
                ctype = "application/wasm" if full.endswith(".wasm") else "text/javascript; charset=utf-8"
                return self._file(full, ctype)
            if url.path == "/api/project-state":  # viewer-state.json of a saved project, next to its model folder
                cur = current()
                st = os.path.join(os.path.dirname(os.path.dirname(cur["path"])), "viewer-state.json") if cur else ""
                data = read_json(st, {}) if st and os.path.isfile(st) else {}
                if data:
                    data["runningPlugin"] = PROJ.plugin_version()  # the viewer warns when it differs from the saving one
                return self._send(200, data)
            if url.path.startswith("/api/canvas"):
                res = CV.route("GET", url.path, q, None, STATE["data"])
                if res:
                    return self._send(*res)
            if url.path == "/api/lan" and self.client_address[0] in ("127.0.0.1", "::1"):  # the token only to this PC
                return self._send(200, lan_info(self.server.server_address[1]))
            if url.path == "/api/library":
                return self._send(200, library())
            if url.path == "/api/ping":
                return self._send(200, {"ok": True, "data": STATE["data"]})
            if url.path == "/api/latest":
                cur = current()
                if cur:
                    cur["version"] = snapshot_if_changed(cur)
                    pv = active_preview(cur)
                    if pv:  # path and side files stay those of the model
                        preview_path = pv["step"]
                        cur.update(step=preview_path, stepMtimeMs=model_stat(preview_path).st_mtime * 1000, preview=True)
                        if preview_path.lower().endswith(".cad4ai"):
                            cur["format"] = "cad4ai"
                return self._send(200, cur)
            if url.path == "/api/file":
                path = (q.get("path") or [""])[0]
                if not path.lower().endswith(MODEL_EXT) or not os.path.isfile(path):
                    return self._send(404, {"error": "not found"})
                return self._file(path)
            if url.path == "/api/settings":
                return self._send(200, {"values": assist.load_settings(), "defaults": assist.DEFAULTS})
            if url.path == "/api/job":
                j = JOBS.get((q.get("id") or [""])[0])
                return self._send(200, j or {"state": "gone"})
            if url.path == "/api/hooklog":
                return self._send(200, {"items": hook_log(int((q.get("n") or ["200"])[0]))})
            if url.path == "/api/system":
                return self._send(200, system_info())
            if url.path == "/api/retro":
                return self._send(200, retro_rows())
            if url.path == "/api/claudemd":
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._send(403, {"error": "only on this computer"})
                try:
                    with open(CLAUDE_MD, encoding="utf-8") as f:
                        return self._send(200, {"path": CLAUDE_MD, "text": f.read()})
                except OSError:
                    return self._send(200, {"path": CLAUDE_MD, "text": ""})
            if url.path == "/api/cachefile":  # images / point clouds the tools wrote into ~/.CAD4Ai
                p = os.path.abspath((q.get("p") or [""])[0])
                if not p.lower().startswith(os.path.abspath(assist.APP_HOME).lower()) or not os.path.isfile(p) \
                        or not p.lower().endswith((".png", ".svg", ".json")):
                    return self._send(404, {"error": "not found"})
                ct = {"png": "image/png", "svg": "image/svg+xml", "json": "application/json"}[p.rsplit(".", 1)[1].lower()]
                return self._file(p, ct)
            if url.path == "/api/plugin/catalog":  # Settings tabs: libraries, rules, tools, skills, hooks, data
                from cadtools import catalog
                return self._send(200, catalog.overview())
            if url.path == "/api/collide":  # exact B-rep collisions (cadtools, all cores) for the Checks line
                cur = current()
                step = cur.get("step") or (cur.get("path") if (cur.get("path") or "").lower().endswith((".step", ".stp")) else None)
                if not step:
                    return self._send(404, {"error": "no STEP model"})
                r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cad4ai.py"), "collide", step, "--limit", "0"],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                                   creationflags=0x08000000 if os.name == "nt" else 0)
                try:
                    return self._send(200, json.loads(r.stdout.strip().splitlines()[-1]))
                except (ValueError, IndexError):
                    return self._send(200, {"ok": False, "error": (r.stderr or "collide failed")[-300:]})
            if url.path == "/api/check":
                cur = current()
                step = cur.get("step") or (cur.get("path") if (cur.get("path") or "").lower().endswith((".step", ".stp")) else None)
                if not step:
                    return self._send(404, {"error": "no STEP model"})
                try:
                    return self._send(200, assist.check_model(step))
                except (subprocess.SubprocessError, OSError) as e:
                    return self._send(200, {"ok": False, "error": str(e)})
            if url.path == "/api/meshcache":  # the viewer's parts in the v1 binary format (app.js unpackMesh)
                from cadtools import native
                path = (q.get("path") or [""])[0]
                if native.is_native(path):
                    return self._send(200, native_mesh_pack(path), "application/octet-stream")
                if not path.lower().endswith((".step", ".stp")) or not os.path.isfile(path):
                    return self._send(404, {"error": "not found"})
                if q.get("native") == ["1"]:
                    return self._send(200, native_mesh_pack(path, convert=True), "application/octet-stream")
                key = mesh_key(path)
                f = os.path.join(mesh_dir(), key + ".bin")
                if os.path.isfile(f):
                    with contextlib.suppress(OSError):
                        os.utime(f)  # recently used: pruned last
                    return self._file(f)
                return self._send(404, {"key": key})
            if url.path == "/api/stepcolors":
                from cadtools import native
                path = (q.get("path") or [""])[0]
                if native.is_native(path):
                    return self._send(200, native.colors(path))
                if not path.lower().endswith((".step", ".stp")) or not os.path.isfile(path):
                    return self._send(404, {"error": "not found"})
                return self._send(200, step_colors(path))
            if url.path in ("/api/motion", "/api/explode", "/api/parts"):
                key = url.path.rsplit("/", 1)[1]
                cur = current()
                if not cur.get(key):
                    return self._send(404, {"error": f"no {key} file"})
                try:
                    with open(cur[key], encoding="utf-8") as f:
                        data = json.load(f)
                except ValueError as e:
                    return self._send(400, {"error": f"invalid {os.path.basename(cur[key])}: {e}"})
                return self._send(200, data)
            if url.path == "/api/params":
                cur = current()
                if not cur.get("script"):
                    return self._send(200, {"script": None, "params": []})
                RUNNER.warm()  # the Parameters tab is open: get CadQuery imported before the first change
                try:
                    pv = active_preview(cur)
                    return self._send(200, {"script": cur["script"], "params": parse_params(cur["script"]),
                                            "preview": pv and pv["values"]})
                except SyntaxError as exc:
                    return self._send(200, {"script": cur["script"], "params": [], "error": str(exc)})
            if url.path == "/api/history":
                cur = current()
                if not cur:
                    return self._send(200, [])
                inherit_step_history(cur["path"])
                import_project_history(cur["path"])
                hdir = history_dir(cur["path"])
                items = []
                if os.path.isdir(hdir):
                    for e in history_versions(hdir):
                        meta = read_json(os.path.join(hdir, e, "meta.json"), None)
                        if meta:
                            items.append(meta)
                return self._send(200, items)
            if url.path == "/api/history/file":
                cur = current()
                vid = (q.get("id") or [""])[0]
                kind = (q.get("kind") or ["stl"])[0]
                if not cur or not re.fullmatch(r"[0-9-]+", vid) or kind not in ("stl", "step", "cad4ai"):
                    return self._send(404, {"error": "not found"})
                hdir = history_dir(cur["path"])
                vdir = os.path.join(hdir, vid)
                if kind == "cad4ai":
                    manifest = os.path.join(vdir, "manifest.json")
                    if not os.path.isfile(manifest):
                        return self._send(404, {"error": "version has no native geometry"})
                    pack = native_mesh_pack(vdir, shapes_dir=os.path.join(hdir, "shapes"))
                    return self._send(200, pack, "application/octet-stream")
                p = hist_file(vdir, f"model.{kind}")
                if not p:
                    return self._send(404, {"error": "not found"})
                return self._send(200, hist_bytes(p), "application/octet-stream")
            if url.path == "/api/variants":
                cur = current()
                return self._send(200, variants_of(cur["path"]) if cur else {"items": []})
            if url.path == "/api/export/formats":
                sys.path.insert(0, HERE)
                import export  # noqa: PLC0415
                cq = export.have_cadquery()
                return self._send(200, [{"id": k, "ext": v[0], "label": v[1], "available": cq or not v[2]}
                                        for k, v in export.FORMATS.items()])
            if url.path == "/api/sketch":
                since = int(float((q.get("since") or ["0"])[0]))
                return self._send(200, sketch_changes(since, float((q.get("wait") or ["0"])[0])))
            if url.path == "/api/sketch/image":
                name = (q.get("f") or [""])[0]
                p = os.path.join(data_dir(), "sketch-images", name)
                if not IMG_RE.match(name) or not os.path.isfile(p):
                    return self._send(404, {"error": "not found"})
                return self._file(p, IMG_TYPES[name.rsplit(".", 1)[1]])
            if url.path == "/api/annotations":
                cur = current()
                notes = annotations_for(cur.get("path"))
                for a in notes:
                    a.pop("image", None)
                return self._send(200, notes)
        except Exception as exc:  # noqa: BLE001
            return self._send(500, {"error": str(exc)})
        return self._send(404, {"error": "not found"})

    def do_POST(self):  # noqa: C901
        STATE["last"] = time.time()
        url = urlparse(self.path)
        if self._lan_denied(url):
            return
        # Any web page can send a "simple" POST to 127.0.0.1; browsers always put its Origin on it.
        # Our own pages match Host; curl, hooks and scripts send no Origin.
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc != self.headers.get("Host"):
            return self._send(403, {"error": "foreign origin"})
        if url.path == "/api/meshcache":
            return self._mesh_store(url)
        try:
            body = self._json_body()
        except Exception as exc:  # noqa: BLE001
            return self._send(400, {"error": str(exc)})
        try:
            if url.path == "/api/open/dialog":  # the "Open file" button: a native file picker on this PC
                if self.client_address[0] not in ("127.0.0.1", "::1"):  # the dialog would pop up here, not on the tablet
                    return self._send(403, {"error": "open files from this computer"})
                if not STATE["data"]:
                    return self._send(500, {"error": "no data dir"})
                if not EXPORT_LOCK.acquire(blocking=False):
                    return self._send(409, {"error": "another dialog or export is already running"})
                try:
                    cur = current()
                    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "project.py"), "--ask-model",
                                        os.path.dirname(cur["path"]) if cur else ""], capture_output=True, encoding="utf-8",
                                       timeout=900, creationflags=0x08000000 if os.name == "nt" else 0)
                finally:
                    EXPORT_LOCK.release()
                if r.returncode:
                    return self._send(500, {"error": (r.stderr or "file dialog failed")[-500:]})
                path = (r.stdout or "").strip()
                if not path:
                    return self._send(200, {"cancelled": True})
                path = os.path.abspath(path)
                if not is_model(path):
                    return self._send(400, {"error": "not a model (.cad4ai folder or its manifest.json, .step, .stp, .stl)"})
                path = model_path(path)
                open_model(path)
                note_opened(path)
                return self._send(200, {"ok": True, "path": path})

            if url.path == "/api/open":
                path = os.path.abspath(body.get("path") or (parse_qs(url.query).get("path") or [""])[0])
                if not is_model(path):
                    return self._send(404, {"error": "not a model file"})
                path = model_path(path)
                if not STATE["data"]:
                    return self._send(500, {"error": "no data dir"})
                open_model(path)
                if origin:  # the viewer's own page (tabs, variants, library); curl and scripts send none
                    note_opened(path)
                return self._send(200, {"ok": True})

            if url.path == "/api/new/model":  # the "New model" button: a brief for Claude via the chat inbox
                if not STATE["data"]:
                    return self._send(500, {"error": "no data dir"})
                name = re.sub(r"[^\w.-]+", "_", str(body.get("name") or "novy_model").strip())[:60] or "novy_model"
                inbox = os.path.join(data_dir(), "inbox")
                os.makedirs(inbox, exist_ok=True)
                sid = stamp()
                write_json(os.path.join(inbox, f"{sid}.json"), {"id": sid, "kind": "newmodel", "model": name, "name": name,
                                                                 "comment": str(body.get("text") or "")[:4000], "created": time.time()})
                return self._send(200, {"ok": True, "name": name})

            if url.path == "/api/variants/choose":
                cur = current()
                path = os.path.abspath(body.get("path") or "")
                v = variants_of(cur["path"]) if cur else {"items": []}
                item = next((i for i in v["items"] if os.path.normcase(i["path"]) == os.path.normcase(path)), None)
                if not item:
                    return self._send(400, {"error": "not a variant of the current model"})
                folder = os.path.dirname(path)
                write_json(os.path.join(folder, v["base"] + ".variants.json"),
                           {"chosen": item["label"], "path": path, "time": time.time()})
                inbox = os.path.join(data_dir(), "inbox")
                os.makedirs(inbox, exist_ok=True)
                sid = stamp()
                write_json(os.path.join(inbox, f"{sid}.json"), {
                    "id": sid, "kind": "variant", "model": path, "name": item["name"], "comment": item["label"],
                    "variants": [i["label"] for i in v["items"]], "created": time.time()})
                return self._send(200, {"ok": True})

            if url.path == "/api/export":
                cur = current()
                fmt = str(body.get("format", ""))
                quality = str(body.get("quality", "normal"))
                if not cur:
                    return self._send(400, {"error": "no model"})
                if not re.match(r"^[a-z0-9]+$", fmt) or quality not in ("coarse", "normal", "fine"):
                    return self._send(400, {"error": "bad format"})
                if not EXPORT_LOCK.acquire(blocking=False):
                    return self._send(409, {"error": "an export is already running (is a Save dialog open?)"})
                try:
                    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "export.py"), cur.get("step") or cur["path"],
                                        fmt, "--quality", quality], capture_output=True, text=True, timeout=900,
                                       creationflags=0x08000000 if os.name == "nt" else 0)
                finally:
                    EXPORT_LOCK.release()
                try:
                    res = json.loads(r.stdout.strip().splitlines()[-1])
                except (ValueError, IndexError):
                    res = {"ok": False, "error": (r.stderr or r.stdout or "export failed")[-500:]}
                return self._send(200 if res.get("ok") or res.get("cancelled") else 500, res)

            if url.path == "/api/project/save":
                cur = current()
                if not cur:
                    return self._send(400, {"error": "no model"})
                local = self.client_address[0] in ("127.0.0.1", "::1")
                pv = active_preview(cur)
                applied = None
                # Save with a preview on screen: what is shown goes into the model's files first
                if pv and not body.get("as") and not body.get("dest"):
                    if not RUN_LOCK.acquire(blocking=False):
                        return self._send(409, {"error": "script is already running"})
                    try:
                        applied = save_preview(cur)
                    finally:
                        RUN_LOCK.release()
                    if not applied or not applied["ok"]:
                        return self._send(500, {"error": (applied or {}).get("error", "the preview is gone")})
                    cur, pv = current(), None
                    # a loose model (no project folder) or a tablet: done
                    if not local or not PROJ.project_root(cur["path"]):
                        return self._send(200, {**applied, "mode": "applied", "path": cur["path"], "log": []})
                if not local:  # writes folders: only from this PC, not a tablet
                    return self._send(403, {"error": "save the project from this computer"})
                if not EXPORT_LOCK.acquire(blocking=False):
                    return self._send(409, {"error": "an export or save is already running (is a dialog open?)"})
                try:
                    log = []
                    state = body.get("state") if isinstance(body.get("state"), dict) else {}
                    importlib.reload(PROJ)  # a running viewer picks up project.py changes without a restart
                    dest = body.get("dest")
                    if not body.get("as") and not dest:  # Save never asks for a folder, that is Pack and Go
                        if not PROJ.project_root(cur["path"]):  # a loose model: its files are where they are
                            return self._send(200, {"ok": True, "mode": "current", "path": cur["path"], "log": log})
                        root = PROJ.update(cur, history_dir(cur["path"]), annotations_for(cur["path"]), state, log)
                        return self._send(200, {**(applied or {}), "ok": True, "mode": "updated", "path": root, "log": log})
                    with_step = body.get("with_step") is True
                    if with_step and not cur.get("step"):
                        return self._send(400, {"error": "STEP export requires a CAD4Ai or STEP model"})
                    if not dest:
                        r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "project.py"), "--ask"], capture_output=True,
                                           encoding="utf-8", timeout=900, creationflags=0x08000000 if os.name == "nt" else 0)
                        dest = (r.stdout or "").strip().splitlines()[-1] if (r.stdout or "").strip() else ""
                    if not dest:
                        return self._send(200, {"cancelled": True})
                    if not os.path.isdir(dest):
                        return self._send(400, {"error": f"folder does not exist: {dest}"})
                    packed_name = os.path.basename(cur["path"])

                    def pack_preview(staged_model):
                        nonlocal packed_name
                        prepared = overlay_preview(pv, os.path.dirname(staged_model), staged_model)
                        if prepared != staged_model:  # a legacy model was rebuilt as CAD4Ai
                            packed_name = os.path.basename(prepared)
                        return prepared

                    snapshot_if_changed(cur)
                    root = PROJ.save(cur, dest, history_dir(cur["path"]), annotations_for(cur["path"]), state, log,
                                     trace=trace_build(cur, pv["values"] if pv else None), with_step=with_step,
                                     prepare=pack_preview if pv else None,
                                     mesh_pack=native_mesh_pack)
                    # work goes on in the new project; the original stays where it was
                    model = os.path.join(root, "model", packed_name)
                    if not is_model(model):
                        model = os.path.join(root, "model", os.path.basename(cur["step"]))
                    if cur.get("script"):
                        with open(cur["script"], encoding="utf-8", errors="replace") as f:
                            text = f.read().replace("\\\\", "/").replace("\\", "/").lower()
                        if os.path.dirname(cur["path"]).replace("\\", "/").lower() in text:
                            log.append("WARNING: the script contains the old folder path, it may still export there")
                    open_model(model)
                    if os.path.isdir(history_dir(cur["path"])):
                        shutil.copytree(history_dir(cur["path"]), history_dir(model), dirs_exist_ok=True)
                    if pv:  # Pack and Go with a preview: keep the packed geometry as the latest version
                        drop_preview()
                        snapshot_if_changed(current())
                        PROJ.update(current(), history_dir(model), annotations_for(model), state, log)
                    return self._send(200, {"ok": True, "mode": "created", "path": root, "log": log})
                except Exception as e:  # noqa: BLE001
                    return self._send(500, {"ok": False, "error": str(e)[:500]})
                finally:
                    EXPORT_LOCK.release()

            if url.path == "/api/data":
                STATE["data"] = safe_data_dir(body.get("data")) if body.get("data") else STATE["data"]
                os.makedirs(STATE["data"], exist_ok=True)
                housekeep(STATE["data"])
                return self._send(200, {"ok": True, "data": STATE["data"]})

            if url.path == "/api/annotate":
                if not STATE["data"]:
                    return self._send(500, {"error": "no data dir"})
                inbox = os.path.join(STATE["data"], "inbox")
                shots = os.path.join(STATE["data"], "shots")
                os.makedirs(inbox, exist_ok=True)
                os.makedirs(shots, exist_ok=True)
                sid = stamp()
                image = body.pop("image", "") or ""
                if image.startswith("data:image/png;base64,"):
                    png = os.path.join(shots, f"annotation-{sid}.png")
                    with open(png, "wb") as f:
                        f.write(base64.b64decode(image.split(",", 1)[1]))
                    body["screenshot"] = png
                # where to make the change: the parametric script and its parameters (names and values)
                try:
                    cur = current()
                    script = cur.get("script")
                    ps = []
                    if script:
                        body["script"] = script
                        ps = parse_params(script)
                        body["params"] = [f"{p['name']} = {p['value']}" + (f" [{p['unit']}]" if p["unit"] else "") for p in ps][:60]
                    # settings: fewer parts and parameters, a script map, a model hint (saves tokens)
                    if body.get("kind") in (None, "quick"):
                        assist.shape_note(body, cur, ps, assist.load_settings(), quick=body.get("kind") == "quick")
                except Exception:  # noqa: BLE001 - a script that does not parse must not lose the note
                    pass
                body.pop("nearParts", None)
                body["id"] = sid
                body["created"] = time.time()
                tmp = os.path.join(inbox, f"{sid}.tmp")
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(body, f, ensure_ascii=False)
                os.replace(tmp, os.path.join(inbox, f"{sid}.json"))
                return self._send(200, {"ok": True, "id": sid})

            if url.path == "/api/annotations/clear":
                # move (not delete) the model's note files into inbox/_trash, so they can be restored by hand
                inbox = os.path.join(data_dir(), "inbox")
                trash = os.path.join(inbox, "_trash")
                os.makedirs(trash, exist_ok=True)
                norm = os.path.normcase(os.path.abspath(body.get("model") or "")) if body.get("model") else None
                moved = 0
                for n in os.listdir(inbox):
                    p = os.path.join(inbox, n)
                    if not n.endswith(".json") or not os.path.isfile(p):
                        continue
                    a = read_json(p, None)
                    if a and norm and os.path.normcase(os.path.abspath(a.get("model") or "")) == norm:
                        os.replace(p, os.path.join(trash, n))
                        moved += 1
                return self._send(200, {"ok": True, "moved": moved})

            if url.path == "/api/annotate-batch":
                if not STATE["data"]:
                    return self._send(500, {"error": "no data dir"})
                try:
                    return self._send(200, {"ok": True, "id": annotate_batch(body)})
                except (ValueError, TypeError, AttributeError) as exc:
                    return self._send(400, {"error": str(exc)})

            if url.path.startswith("/api/canvas"):
                res = CV.route("POST", url.path, {}, body, STATE["data"])
                if res:
                    return self._send(*res)

            if url.path.startswith("/api/sketch"):
                if not STATE["data"]:
                    return self._send(500, {"error": "no data dir"})
                try:
                    if url.path == "/api/sketch/ops":
                        return self._send(200, {"ok": True, "rev": sketch_ops(body.get("put"), body.get("del"), body.get("snaps"), body.get("by", ""))})
                    if url.path == "/api/sketch/image":
                        return self._send(200, {"ok": True, "src": "/api/sketch/image?f=" + save_data_url(body.get("image"), "sketch-images")})
                    if url.path == "/api/sketch/snap":
                        return self._send(200, {"ok": True, "id": sketch_snap(body)})
                    if url.path == "/api/sketch/proposal":
                        n = sketch_proposal(str(body.get("snap", "")), body.get("items"), body.get("space", "world"), body.get("note", ""))
                        return self._send(200, {"ok": True, "items": n})
                    if url.path == "/api/sketch/send":
                        return self._send(200, {"ok": True, "id": sketch_send(body)})
                except KeyError as exc:
                    return self._send(404, {"error": str(exc.args[0] if exc.args else exc)})
                except (ValueError, TypeError, IndexError) as exc:
                    return self._send(400, {"error": str(exc)})

            if url.path == "/api/screenshot":
                image = body.get("image", "") or ""
                if not image.startswith("data:image/png;base64,"):
                    return self._send(400, {"error": "missing PNG"})
                shots = os.path.join(data_dir(), "shots")
                os.makedirs(shots, exist_ok=True)
                png = os.path.join(shots, f"screenshot-{stamp()}.png")
                with open(png, "wb") as f:
                    f.write(base64.b64decode(image.split(",", 1)[1]))
                return self._send(200, {"ok": True, "path": png})

            if url.path == "/api/annotations/status":
                sid = str(body.get("id", ""))
                st = body.get("status", "open")
                if not re.match(r"^[0-9-]+$", sid) or st not in ("open", "done", "hidden"):
                    return self._send(400, {"error": "bad id or status"})
                with LOCK:
                    path = os.path.join(data_dir(), "status.json")
                    status = read_json(path, {})
                    status[sid] = {"status": st, "note": str(body.get("note", ""))[:500], "time": time.time()}
                    write_json(path, status)
                return self._send(200, {"ok": True})

            if url.path == "/api/settings":
                return self._send(200, {"values": assist.save_settings(body.get("values") or {})})
            if url.path == "/api/job":
                return self._send(200, start_job(body))
            if url.path == "/api/partsjson":
                step, _ = _cur_step()
                if not step:
                    return self._send(404, {"error": "no STEP model"})
                from cadtools import report
                return self._send(200, report.save_parts_json(step, body.get("parts") or {}))
            if url.path == "/api/claudemd":
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._send(403, {"error": "only on this computer"})
                if os.path.isfile(CLAUDE_MD):
                    shutil.copy2(CLAUDE_MD, CLAUDE_MD + ".bak")  # one step back
                with open(CLAUDE_MD, "w", encoding="utf-8") as f:
                    f.write(str(body.get("text") or ""))
                return self._send(200, {"ok": True, "backup": CLAUDE_MD + ".bak"})
            if url.path == "/api/plugin/action":
                return self._send(200, plugin_action(body, self.client_address[0] in ("127.0.0.1", "::1")))
            if url.path == "/api/related":
                cur = current()
                script = cur.get("script")
                if not script:
                    return self._send(200, {"params": [], "lines": [], "error": "no parametric script for this model"})
                try:
                    ps = parse_params(script)
                    rel, lines = assist.related_for(script, [x for x in (body.get("parts") or []) if isinstance(x, str)],
                                                    body.get("values") or [], ps, assist.load_settings())
                    return self._send(200, {"params": rel, "lines": lines, "script": script})
                except (SyntaxError, OSError, ValueError) as e:
                    return self._send(200, {"params": [], "lines": [], "error": f"{type(e).__name__}: {e}"})
            if url.path == "/api/sweep":
                cur = current()
                if not RUN_LOCK.acquire(blocking=False):
                    return self._send(409, {"error": "script is already running"})
                try:
                    vals = [float(v) for v in body.get("values") or []]
                    return self._send(200, assist.sweep(cur, str(body.get("name", "")), vals, RUNNER.run,
                                                       copy_preview_file, parse_params))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                finally:
                    RUN_LOCK.release()
            if url.path == "/api/params":
                cur = current()
                script = cur.get("script")
                if not script:
                    return self._send(400, {"error": "no script found for the model"})
                values = body.get("values") or {}
                if not RUN_LOCK.acquire(blocking=False):
                    return self._send(409, {"error": "script is already running"})
                try:
                    if cur["format"] == "cad4ai":
                        res = make_preview(cur, values)
                        if res["ok"] and not res.get("skipped"):
                            applied = save_preview(cur)
                            if applied is None:
                                return self._send(409, {"error": "the model changed during the rebuild"})
                            res.update(applied)
                        return self._send(200, res)
                    snapshot_if_changed(cur)  # keep the original state as a version
                    changes = write_params(script, values)
                    if not changes:
                        return self._send(200, {"ok": True, "changes": [], "skipped": True})
                    STATE["pending_label"] = "parameters: " + ", ".join(changes)
                    res = rebuild_model(cur)
                    res["changes"] = changes
                    if res["ok"]:
                        snapshot_if_changed(current())
                    else:
                        STATE["pending_label"] = None
                    return self._send(200, res)
                finally:
                    RUN_LOCK.release()

            if url.path in ("/api/params/preview", "/api/params/save", "/api/params/discard"):
                cur = current()
                if not cur.get("script"):
                    return self._send(400, {"error": "no script found for the model"})
                if not RUN_LOCK.acquire(blocking=False):
                    return self._send(409, {"error": "script is already running"})
                try:
                    if url.path.endswith("/preview"):
                        return self._send(200, make_preview(cur, body.get("values") or {}))
                    if url.path.endswith("/discard"):
                        drop_preview()
                        return self._send(200, {"ok": True})
                    res = save_preview(cur)
                    if res is None:
                        return self._send(409, {"error": "no preview to save (the model or script changed?)"})
                    return self._send(200, res)
                finally:
                    RUN_LOCK.release()

            if url.path == "/api/history/restore":
                cur = current()
                vid = str(body.get("id", ""))
                if not cur or not re.match(r"^[0-9-]+$", vid):
                    return self._send(400, {"error": "bad id"})
                hdir = history_dir(cur["path"])
                vdir = os.path.join(hdir, vid)
                meta = read_json(os.path.join(vdir, "meta.json"), None)
                if meta is None:
                    return self._send(404, {"error": "version does not exist"})
                snapshot_if_changed(cur)
                native_manifest = os.path.join(vdir, "manifest.json")
                step = hist_file(vdir, "model.step")
                stl = hist_file(vdir, "model.stl")
                if cur["format"] == "cad4ai" and (os.path.isfile(native_manifest) or step):
                    model = cur["path"]
                    source_shapes = os.path.join(hdir, "shapes")
                    if not os.path.isfile(native_manifest):
                        from cadtools import native
                        with tempfile.TemporaryDirectory(prefix="cad4ai_restore_") as tmp:
                            restored_step = os.path.join(tmp, os.path.basename(model)[:-len(native.EXT)] + ".step")
                            hist_restore(step, restored_step)
                            converted = native.from_step(restored_step)
                            copy_native_version(os.path.join(converted, native.MANIFEST), os.path.join(converted, "shapes"),
                                                os.path.join(model, native.MANIFEST), os.path.join(model, "shapes"))
                    else:
                        copy_native_version(native_manifest, source_shapes, os.path.join(model, "manifest.json"),
                                            os.path.join(model, "shapes"))
                elif cur["format"] != "cad4ai":
                    if stl and cur["format"] == "stl":
                        hist_restore(stl, cur["path"])
                    if step and cur.get("step"):
                        hist_restore(step, cur["step"])
                if os.path.isfile(os.path.join(vdir, "script.py")) and cur.get("script"):
                    shutil.copy2(os.path.join(vdir, "script.py"), cur["script"])
                now = time.time()
                if cur["format"] != "cad4ai":
                    os.utime(cur["path"], (now, now))
                if cur.get("step") and cur["format"] != "cad4ai":
                    os.utime(cur["step"], (now, now))
                STATE["pending_label"] = "restored from version " + time.strftime(
                    "%H:%M:%S", time.localtime(meta.get("time", now)))
                snapshot_if_changed(current())
                return self._send(200, {"ok": True})
        except Exception as exc:  # noqa: BLE001
            return self._send(500, {"error": str(exc)})
        return self._send(404, {"error": "not found"})


def host_ok(host):
    """Host header of a request we serve: an IP address (this PC, a tablet on the LAN) or localhost, any port.
    No Host at all (HTTP/1.0 tools) is fine too; a host name is not (DNS rebinding)."""
    if not host:
        return True
    import ipaddress  # noqa: PLC0415
    h = host.strip().lower()
    if h.startswith("["):  # [::1]:port
        h = h[1:h.find("]")] if "]" in h else h[1:]
    elif h.count(":") == 1:
        h = h.rsplit(":", 1)[0]
    if h in ("localhost", "localhost.") or h.endswith(".localhost"):
        return True
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        return False


LAN_FLAG = os.path.join(os.path.expanduser("~"), ".CAD4Ai-lan")


def lan_on():
    """Network mode: the env var, or the flag file so servers the plugin starts (no env) get it too."""
    return bool(os.environ.get("CAD4AI_LAN")) or os.path.isfile(LAN_FLAG)


def lan_ips():
    """This PC's IPv4 addresses on the local network (the default route's first)."""
    import socket  # noqa: PLC0415
    ips = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.connect(("192.0.2.1", 9))  # no packet is sent; only picks the outgoing interface
            ips.append(so.getsockname()[0])
    except OSError:
        pass
    try:
        ips += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    return [ip for i, ip in enumerate(ips) if ip not in ips[:i] and not ip.startswith(("127.", "169.254."))]


def lan_info(port):
    """Full addresses another device on the same network can open (token included); lan false when not in network mode."""
    if not lan_on() or not STATE["data"]:
        return {"lan": False, "hint": f"create {LAN_FLAG} (or set CAD4AI_LAN=1) and restart the server"}
    t = lan_token()
    return {"lan": True, "token": t, "urls": [{"ip": ip, "viewer": f"http://{ip}:{port}/?t={t}", "canvas": f"http://{ip}:{port}/canvas?t={t}",
                                               "sketch": f"http://{ip}:{port}/sketch?t={t}"} for ip in lan_ips()]}


def lan_token():
    p = os.path.join(STATE["data"], "lan-token")
    if not os.path.isfile(p):
        with open(p, "w") as f:
            f.write(secrets.token_urlsafe(16))
    return open(p).read().strip()


def fetch_vendor():
    """The viewer's libraries (three.js, the STEP reader) into viewer/vendor once; from then on the viewer loads them
    from this PC and works without internet. Already there: nothing is downloaded. Offline at the first start: the
    viewer keeps loading them from the CDN."""
    try:
        PROJ.vendor([])
        STATE["vendor_ok"] = True
    except Exception:  # noqa: BLE001
        pass


def hand_over(port, data):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/data",
        data=json.dumps({"data": data}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=3).read()
        return True
    except Exception:  # noqa: BLE001
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--data", required=True)
    ap.add_argument("--detach", action="store_true")
    ap.add_argument("--open", help="show this .step/.stl right away (a saved project's Open model.bat)")
    a = ap.parse_args()
    a.data = safe_data_dir(a.data)
    os.makedirs(a.data, exist_ok=True)
    if a.open and is_model(a.open):
        STATE["data"] = a.data
        open_model(os.path.abspath(a.open))

    if a.detach:
        if hand_over(a.port, a.data):
            print("handed-over")
            return
        flags = 0
        if os.name == "nt":
            flags = 0x00000008 | 0x00000200 | 0x08000000
        subprocess.Popen(
            [sys.executable, os.path.abspath(__file__), "--port", str(a.port), "--data", a.data],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=flags, close_fds=True,
            start_new_session=(os.name != "nt"),
        )
        print("started")
        return

    STATE["data"] = a.data
    clean_app_folder()
    housekeep(a.data)
    threading.Thread(target=fetch_vendor, daemon=True).start()
    try:
        srv = ThreadingHTTPServer(("0.0.0.0" if lan_on() else "127.0.0.1", a.port), Handler)
    except OSError:
        hand_over(a.port, a.data)
        return
    srv.timeout = 5
    code0, checked = code_stamp(), time.time()
    while time.time() - STATE["last"] < IDLE_LIMIT:
        srv.handle_request()
        RUNNER.stop_if_idle()
        if time.time() - checked > 2:
            checked = time.time()
            if code_stamp() != code0:   # the plugin was edited or updated: serve the new code, not the old one
                srv.server_close()
                RUNNER.stop()
                flags = 0x00000008 | 0x00000200 | 0x08000000 if os.name == "nt" else 0
                subprocess.Popen([sys.executable, os.path.abspath(__file__), "--port", str(a.port), "--data", STATE["data"]],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 creationflags=flags, close_fds=True, start_new_session=(os.name != "nt"))
                return
    RUNNER.stop()


def code_stamp():
    """Newest mtime of the server's Python code (viewer/*.py, cadtools/**/*.py): a change restarts the server.
    Static files (app.js, html) are read from disk on every request and need no restart."""
    newest = 0.0
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d == "cadtools" or root != HERE and not d.startswith((".", "__"))]
        for f in files:
            if f.endswith(".py") and not f.startswith("test_"):
                with contextlib.suppress(OSError):
                    newest = max(newest, os.path.getmtime(os.path.join(root, f)))
    return newest


if __name__ == "__main__":
    main()
