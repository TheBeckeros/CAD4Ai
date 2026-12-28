"""Local server for the interactive 3D viewer (CAD4Ai mod).

Static files:  /  /app.js  /appjs.js (viewer/appjs/NN-*.js joined)  /geom.js  /analysis.js
API:
  GET  /api/ping
  GET  /api/latest                  current model (+ STEP, script, parameters if available)
  GET  /api/file?path=              raw bytes of .stl/.step/.stp
  GET  /api/params                  parameters from the script header
  GET  /api/motion                  joints and animations from <model>.motion.json
  GET  /api/explode                 disassembly steps from <model>.explode.json
  GET  /api/looks                   colour, roughness, metal, wood of every part by its material and finish (cadtools/photo.py)
  GET  /api/parts                   part attributes (type, group, subassembly) from <model>.parts.json
  POST /api/params {values}         writes values, runs the script, returns its output
  POST /api/params/preview {values} runs a copy with these values; the files stay, the viewer shows the result
  POST /api/params/save             writes the previewed values and files (no rebuild)
  POST /api/params/discard          drops the preview
  GET  /api/history                 versions of the current model
  GET  /api/history/file?id=&kind=  stl|step of a version
  POST /api/history/restore {id}    restores a version (model + script)
  POST /api/history/name {id, name?, keep?}  names a version, keeps it when the history is trimmed
  GET  /api/history/thumb?id=       picture of a version
  GET  /api/cages, /api/cage/surface?name=   organic cages to pull in the view; POST /api/cage {name, moves} rebuilds
  GET  /api/bom?stock=&kerf=&sets=   what to buy, cut and make; /api/bom/file?as=csv|html&lang=cs the same as a file
  GET  /api/reach                   can keys get at the screws and fingers at the controls; with the shape of the tool to draw
  GET  /api/page?what=guide|work|loads&part=&lang=   building guide, steps of one part, loads with pictures (HTML)
  GET  /api/drawing?part=&as=html|dxf|blank&lang=   workshop drawing of a made part (no part: all of them)
  GET  /api/recent                  start page: models opened lately (POST /api/recent/change {path, pinned | forget})
  GET  /api/recent/thumb?path=      picture of a recent model (POST /api/thumb {image, parts, version} from the page)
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
  POST /api/pointing {features, camera, ...}  what the person points at now (<data>/pointing.json, for the next message)
  POST /api/annotations/reply {id, text}      the person's answer on a pin; /api/said/answer {label}: on a place Claude asked about
  POST /api/ask {text}              a ready request for Claude, appended to the chat draft (Ask Claude buttons)
  GET  /api/export/formats          formats the Export menu offers
  POST /api/export {format, quality} converts the model, asks where to save (native dialog)
  POST /api/project/save {state, as?, dest?} saves a parameter preview in place and updates the open project; with
                                      "as" (or dest) saves model, script, exports, history, notes and a viewer
                                      copy into a new folder and opens it
  GET  /api/project-state           viewer-state.json of a saved project (dimensions, views, paint, markers)
  GET  /vendor/...                  viewer libraries saved with a project (offline)
  GET  /canvas                      AI construction canvas (canvas.html, canvas.js, geo.js); API /api/canvas* is in canvas.py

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

import html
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

STATIC = {"/": "viewer.html", "/index.html": "viewer.html", "/app.js": "app.js", "/geom.js": "geom.js", "/analysis.js": "analysis.js",
          "/ink.js": "ink.js",
          "/canvas": "canvas.html", "/canvas.js": "canvas.js", "/geo.js": "geo.js", "/lib.js": "lib.js", "/skin.js": "skin.js"}


# ---------------------------------------------------------------- params

from cadtools import fsutil  # noqa: E402,F401
from cadtools.params import PARAM_NAME, SECTION, RANGE, parse_params, fmt_value, write_params  # noqa: E402,F401


# ---- split-out modules: every name stays reachable as server.X
from srv_base import (  # noqa: E402,F401
    APP_ROOT,
    EXPORT_LOCK,
    HERE,
    IDLE_LIMIT,
    JOBS,
    LOCK,
    MODEL_EXT,
    RUNNER_IDLE,
    RUN_LOCK,
    STATE,
    _EXPORT_CALL,
    _LONE_BACKSLASH,
    _MOTION_BUSY,
    _MOTION_TRIED,
    _app_root_of,
    _cur_step,
    auto_motion,
    current,
    data_dir,
    find_script,
    is_model,
    lenient_json,
    library,
    model_path,
    model_stat,
    note_opened,
    wait_change,
    open_model,
    read_json,
    safe_data_dir,
    sibling_step,
    stamp,
    start_job,
    write_json,
)
from srv_system import (  # noqa: E402,F401
    CLAUDE_MD,
    RETRO_MD,
    _script_path,
    clean_app_folder,
    hook_log,
    plugin_action,
    plugin_update,
    retro_rows,
    system_info,
)
from srv_recent import (  # noqa: E402,F401
    history_list,
    name_version,
    recent_change,
    recent_list,
    recent_touch,
    save_thumb,
    thumb_file,
)
from srv_history import (  # noqa: E402,F401
    PROTECT_VERSIONS,
    _HIST_IMPORTED,
    _STEP_HISTORY_IMPORTED,
    compress_history,
    copy_native_version,
    hist_bytes,
    hist_file,
    hist_restore,
    history_dir,
    history_key,
    history_versions,
    housekeep,
    import_project_history,
    inherit_history,
    inherit_step_history,
    merge_history,
    prune_history,
    restore_legacy_geometry,
    snapshot_if_changed,
    snapshot_soon,
    variants_of,
)
from srv_notes import (  # noqa: E402,F401
    MARK_POINTS,
    _vec3,
    annotate_batch,
    annotations_for,
    answer_said,
    keep_pointing,
    note_dir,
    note_dirs,
    note_reply,
    note_status,
    project_notes,
    talk,
)
from srv_runner import (  # noqa: E402,F401
    RUNNER,
    Runner,
    _norm,
    active_preview,
    show_live,
    copy_preview_file,
    drop_preview,
    make_preview,
    native_mesh_pack,
    pull_cage,
    overlay_preview,
    rebuild_model,
    run_preview_cold,
    run_script,
    run_script_cold,
    save_preview,
    show_in_solidcraft,
    trace_build,
)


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

    def do_GET(self):  # noqa: C901
        STATE["last"] = time.time()
        url = urlparse(self.path)
        if self._lan_denied(url):
            return
        q = parse_qs(url.query)
        try:
            if url.path == "/appjs.js":  # the viewer script: parts viewer/appjs/NN-*.js joined in name order (one scope, as one file)
                d = os.path.join(HERE, "appjs")
                names = sorted(n for n in os.listdir(d) if re.fullmatch(r"\d\d-[a-z0-9-]+\.js", n))
                text = "\n".join(f"// ======== appjs/{n}\n" + open(os.path.join(d, n), encoding="utf-8").read() for n in names)
                return self._send(200, text, "text/javascript; charset=utf-8")
            if url.path in STATIC:
                name = STATIC[url.path]
                ctype = "text/html; charset=utf-8" if name.endswith(".html") else "text/javascript; charset=utf-8"
                if STATE.get("vendor_ok") and name in ("viewer.html", "app.js"):  # libraries from this PC: works offline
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
            if url.path == "/api/wait":  # answers when the model or its side files change (or after a while): no polling
                return self._send(200, {"sig": wait_change((q.get("sig") or [""])[0], (q.get("ms") or ["3000"])[0])})
            if url.path == "/api/latest":
                cur = current()
                if cur:
                    cur["version"] = snapshot_soon(cur)
                    recent_touch(cur["path"])
                    pv = active_preview(cur)
                    if pv:  # path and side files stay those of the model
                        preview_path = pv["step"]
                        cur.update(step=preview_path, stepMtimeMs=model_stat(preview_path).st_mtime * 1000, preview=True)
                        if pv.get("motion"):  # joints of the previewed geometry, not the saved model's
                            cur.update(motion=pv["motion"], motionMtimeMs=os.path.getmtime(pv["motion"]) * 1000)
                        if preview_path.lower().endswith(".cad4ai"):
                            cur["format"] = "cad4ai"
                    said = talk.said(cur["path"])
                    if said:
                        cur["said"] = said
                    show_live(cur)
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
            if url.path == "/api/self-enhance":   # Claude's own debugging log (cad4ai self-enhance), for the Self-enhance window
                from cadtools import selfenhance
                return self._send(200, selfenhance.ui_data())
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
                    return self._send(200, native_mesh_pack(path, have=(q.get("have") or [None])[0]), "application/octet-stream")
                if not path.lower().endswith((".step", ".stp")) or not os.path.isfile(path):
                    return self._send(404, {"error": "not found"})
                return self._send(200, native_mesh_pack(path, convert=True), "application/octet-stream")  # STEP: once
            if url.path == "/api/sc/state":  # the dashboard, every second: SolidCraft's design in front and its selection
                from cadtools.sc import dash
                return self._send(200, dash.ask())
            if url.path == "/api/partslist":  # the same parts without their mesh (the dashboard, ?dash=1)
                from cadtools import native
                path = (q.get("path") or [""])[0]
                if native.is_native(path):
                    return self._send(200, {"parts": native.parts_list(path)})
                if not os.path.isfile(path):
                    return self._send(404, {"error": "not found"})
                if not path.lower().endswith((".step", ".stp")):
                    return self._send(415, {"error": "this format has no list of parts"})
                folder = native.from_step(path, cached_only=True)
                if not folder:
                    native_mesh_pack(path, convert=True)   # converts in a process of its own
                    folder = native.from_step(path, cached_only=True)
                return self._send(200, {"parts": native.parts_list(folder)})
            if url.path == "/api/insight":   # the inspector's report, the understanding and the intent of the model
                from cadtools import core as _core
                cur = current()
                if not cur.get("step"):
                    return self._send(404, {"error": "no model"})
                base = _core.side_base(cur["step"])
                out = {}
                for key, ext in (("inspect", ".inspect.json"), ("understanding", ".understanding.md"),
                                 ("intent", ".intent.md")):
                    for cand in (base, _core.variant_base(base)):
                        if os.path.isfile(cand + ext):
                            with open(cand + ext, encoding="utf-8") as f:
                                txt = f.read()
                            try:
                                out[key] = json.loads(txt) if ext.endswith(".json") else txt
                            except ValueError:
                                out[key] = None
                            break
                return self._send(200, out)
            if url.path == "/api/looks":  # the colour and gloss of every part's material (the look "Real")
                from cadtools import photo
                cur = current()
                return self._send(200, {"looks": photo.looks(cur["step"]) if cur.get("step") else {}})
            if url.path in ("/api/motion", "/api/explode", "/api/parts"):
                key = url.path.rsplit("/", 1)[1]
                cur = current()
                pv = key == "motion" and active_preview(cur)
                if pv and pv.get("motion"):
                    cur["motion"] = pv["motion"]
                if not cur.get(key):
                    return self._send(404, {"error": f"no {key} file"})
                try:
                    with open(cur[key], encoding="utf-8") as f:
                        data = json.load(f)
                except ValueError as e:
                    return self._send(400, {"error": f"invalid {os.path.basename(cur[key])}: {e}"})
                if key == "motion" and not pv and isinstance(data, dict) and data.get("generated") and cur.get("step"):
                    # joints computed for another geometry would move parts about the wrong points: not applied
                    try:
                        from cadtools import motion as mo
                        if data.get("source_key") != mo._key(cur["step"]):
                            data = {"stale": True, "joints": []}
                    except Exception:  # noqa: BLE001
                        pass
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
                return self._send(200, history_list(cur["path"]))
            if url.path in ("/api/history/thumb", "/api/recent/thumb"):   # pictures of a version, of a recent model
                cur, vid = current(), (q.get("id") or [""])[0]
                if url.path == "/api/recent/thumb":
                    pic = thumb_file((q.get("path") or [""])[0])
                else:
                    pic = os.path.join(history_dir(cur["path"]), vid, "thumb.jpg") if cur and re.fullmatch(r"[0-9-]+", vid) else ""
                return self._file(pic, "image/jpeg") if os.path.isfile(pic) else self._send(404, {"error": "no picture"})
            if url.path == "/api/drawing":   # ?part=&as=html|dxf|blank&lang=: a workshop drawing (cadtools/drawing.py, in its own process); no part = all made ones
                step, _ = _cur_step()
                ext = (q.get("as") or ["html"])[0]
                if not step or ext not in ("html", "dxf", "blank"):
                    return self._send(404, {"error": "no model with parts"})
                tool, ext = ("unfold", "dxf") if ext == "blank" else ("drawing", ext)      # the flat blank of a bent sheet, or the drawing
                with tempfile.TemporaryDirectory(prefix="cad4ai_dr_") as tmp:
                    out = os.path.join(tmp, "v." + ext)
                    whole = {"1": ["--assembly"], "exploded": ["--exploded"]}.get((q.get("assembly") or [""])[0], [])
                    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cad4ai.py"), tool, step, *(q.get("part") or []), *whole, "--out", out,
                                        *(["--lang", "cs" if (q.get("lang") or [""])[0] == "cs" else "en"] if tool == "drawing" else [])], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                       timeout=600, creationflags=0x08000000 if os.name == "nt" else 0)
                    if not os.path.isfile(out):
                        return self._send(500, {"error": (r.stdout or r.stderr or "no drawing").strip()[-400:]})
                    return self._file(out, "text/html; charset=utf-8" if ext == "html" else "application/dxf")
            if url.path == "/api/page":   # ?what=guide|work|loads&part=&lang=: the building guide, the work on one part, the loads with pictures
                step, _ = _cur_step()
                what, part, lang = ((q.get(k) or [""])[0] for k in ("what", "part", "lang"))
                if not step or what not in ("guide", "work", "loads") or part.startswith("-") or (what == "work") != bool(part):
                    return self._send(404, {"error": "no model with parts"})
                with tempfile.TemporaryDirectory(prefix="cad4ai_pg_") as tmp:
                    out = os.path.join(tmp, "v.html")
                    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cad4ai.py"), what, step, *([part] if part else []), "--out", out,
                                        "--lang", "cs" if lang == "cs" else "en"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                       timeout=900, creationflags=0x08000000 if os.name == "nt" else 0)
                    if os.path.isfile(out):
                        return self._file(out, "text/html; charset=utf-8")
                    try:
                        said = json.loads(r.stdout.strip().splitlines()[-1]).get("error") or ""
                    except (ValueError, IndexError):
                        said = (r.stdout or r.stderr or "").strip()[-400:]
                    if what == "loads" and "no loads listed" in said:
                        said = "This model has no loads listed yet. Ask Claude: \"list the loads of this design and check them\"."
                    page = "<!doctype html><meta charset=utf-8><body style=\"font:15px/1.5 'Segoe UI',system-ui,sans-serif;margin:40px auto;max-width:640px\">" + html.escape(said or "nothing came of it")
                    return self._send(200, page, "text/html; charset=utf-8")
            if url.path == "/api/reach":   # can keys get at the screws and fingers at the controls (cadtools/reach.py), in its own process
                step, _ = _cur_step()
                if not step:
                    return self._send(404, {"error": "no model with parts"})
                r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cad4ai.py"), "reach", step], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=900, creationflags=0x08000000 if os.name == "nt" else 0)
                try:
                    return self._send(200, json.loads(r.stdout.strip().splitlines()[-1]))
                except (ValueError, IndexError):
                    return self._send(500, {"error": (r.stdout or r.stderr or "no answer").strip()[-400:]})
            if url.path in ("/api/bom", "/api/bom/file"):   # what to buy, cut and make (cadtools/bom.py)
                from cadtools import bom
                cur, lang = current(), (q.get("lang") or ["en"])[0]
                if not cur or not cur.get("step"):
                    return self._send(404, {"error": "no model with parts"})
                r = bom.bom(cur["step"], float((q.get("stock") or [bom.BAR])[0]), float((q.get("kerf") or [bom.KERF])[0]), max(1, int((q.get("sets") or [1])[0])),
                            lang if url.path.endswith("/file") else "en")
                if url.path == "/api/bom":
                    return self._send(200, r)
                lang = lang if lang in bom.T else "en"
                if (q.get("as") or [""])[0] == "csv":
                    return self._send(200, bom.to_csv(r, lang), "text/csv; charset=utf-8")
                return self._send(200, bom.to_html(r, lang), "text/html; charset=utf-8")
            if url.path == "/api/cages":   # organic cages of the model's script, to pull in the view (subd.Cage.tune)
                cur = current()
                return self._send(200, read_json(cur.get("cages") or "", {}))
            if url.path == "/api/cage/surface":
                from cadtools import subd
                rec = read_json(current().get("cages") or "", {}).get((q.get("name") or [""])[0])
                return self._send(200, subd.preview_matrix(rec)) if rec else self._send(404, {"error": "no such cage"})
            if url.path == "/api/recent":
                return self._send(200, {"items": recent_list()})
            if url.path == "/api/history/file":
                cur = current()
                vid = (q.get("id") or [""])[0]
                kind = (q.get("kind") or ["stl"])[0]
                if not cur or not re.fullmatch(r"[0-9-]+", vid) or kind not in ("stl", "step", "cad4ai"):
                    return self._send(404, {"error": "not found"})
                hdir = history_dir(cur["path"])
                vdir = os.path.join(hdir, vid)
                with PROJ.locked_history(hdir):
                    if not os.path.isfile(os.path.join(vdir, "meta.json")):
                        return self._send(404, {"error": "version does not exist"})
                    if kind == "cad4ai":
                        manifest = os.path.join(vdir, "manifest.json")
                        if not os.path.isfile(manifest):
                            return self._send(404, {"error": "version has no native geometry"})
                        data = native_mesh_pack(vdir, shapes_dir=os.path.join(hdir, "shapes"))
                    else:
                        p = hist_file(vdir, f"model.{kind}")
                        if not p:
                            return self._send(404, {"error": "not found"})
                        if kind == "step":   # serve an older STEP as a mesh pack like a native version
                            if p.endswith(".gz"):
                                unpacked = os.path.join(vdir, "mesh", "model.step")
                                if not os.path.isfile(unpacked):
                                    fsutil.atomic_write(unpacked, hist_bytes(p))
                                p = unpacked
                            data = native_mesh_pack(p, convert=True)
                        else:
                            data = hist_bytes(p)
                return self._send(200, data, "application/octet-stream")
            if url.path == "/api/variants":
                cur = current()
                return self._send(200, variants_of(cur["path"]) if cur else {"items": []})
            if url.path == "/api/export/formats":
                sys.path.insert(0, HERE)
                import export  # noqa: PLC0415
                cq = export.have_cadquery()
                return self._send(200, [{"id": k, "ext": v[0], "label": v[1], "available": cq or not v[2]}
                                        for k, v in export.FORMATS.items()])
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

            if url.path == "/api/timeline":   # when the page had the change on the screen (cadtools/timeline.py)
                cur, ev = current(), body.get("ev")
                if cur and isinstance(ev, list) and len(ev) < 20:
                    from cadtools import timeline
                    timeline.write(cur["path"], {"src": "page", "ms": float(body["ms"]),
                                                 "ev": [[str(k)[:30], float(t) / 1000] for k, t in ev]})
                return self._send(200, {"ok": True})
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

            if url.path == "/api/sc/select":  # the dashboard: select these parts in SolidCraft
                from cadtools.sc import dash
                dash.select(body.get("parts") or [])
                return self._send(200, {"ok": True})

            if url.path == "/api/sc/follow":  # the dashboard shows the model whose design is in front in SolidCraft
                from cadtools.sc import dash
                path = os.path.abspath(body.get("path") or "")
                if not is_model(path) or not path.lower().endswith(".cad4ai"):
                    return self._send(404, {"error": "not a CAD4Ai model"})
                if self.server.server_address[1] == dash.PORT:   # its notes go to the chat that works on this model
                    STATE["data"] = safe_data_dir(dash.data_dir(path))
                    os.makedirs(STATE["data"], exist_ok=True)
                open_model(path)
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

            if url.path == "/api/ask":  # "Ask Claude" buttons: a ready request appended to the chat draft (inbox)
                text = str(body.get("text") or "").strip()[:8000]
                if not text or not STATE["data"]:
                    return self._send(400, {"error": "no text" if not text else "no data dir"})
                inbox = os.path.join(data_dir(), "inbox")
                os.makedirs(inbox, exist_ok=True)
                sid = stamp()
                write_json(os.path.join(inbox, f"{sid}.json"), {"id": sid, "kind": "ask", "model": "", "name": "ask",
                                                                 "comment": text, "created": time.time()})
                return self._send(200, {"ok": True})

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
                if body.get("quiet"):     # the gallery sends one message with the choice and what was said about the others
                    return self._send(200, {"ok": True})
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
                    import_project_history(model)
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
                body["pin"] = talk.next_pin(body.get("model"), note_dirs())
                body["created"] = time.time()
                tmp = os.path.join(inbox, f"{sid}.tmp")
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(body, f, ensure_ascii=False)
                os.replace(tmp, os.path.join(inbox, f"{sid}.json"))
                return self._send(200, {"ok": True, "id": sid, "pin": body["pin"]})

            if url.path == "/api/pointing":   # what is selected on the page: goes along with the next chat message
                if not STATE["data"]:
                    return self._send(200, {"ok": False})
                return self._send(200, {"ok": True, "text": keep_pointing(body, current().get("script"))})
            if url.path in ("/api/annotations/reply", "/api/said/answer", "/api/said/clear"):
                cur = current()
                try:
                    if url.path.endswith("clear"):
                        talk.unsay(cur.get("path") or "")
                        return self._send(200, {"ok": True})
                    text = str(body.get("text") or "").strip()[:2000]
                    if url.path.endswith("answer"):
                        return self._send(200, {"ok": True, "id": answer_said(cur.get("path") or "", str(body.get("label") or ""), text)})
                    if not text:
                        return self._send(400, {"error": "no text"})
                    return self._send(200, {"ok": True, "id": note_reply(str(body.get("id") or ""), text, cur.get("path"))})
                except ValueError as exc:
                    return self._send(400, {"error": str(exc)})

            if url.path == "/api/annotations/clear":
                # move (not delete) the model's note files into inbox/_trash, so they can be restored by hand
                moved = 0
                for a in annotations_for(body.get("model")):   # what the page lists, from the folder's other chats too
                    p = os.path.join(a["dir"], "inbox", a["id"] + ".json")
                    if os.path.isfile(p):
                        os.makedirs(os.path.join(a["dir"], "inbox", "_trash"), exist_ok=True)
                        os.replace(p, os.path.join(a["dir"], "inbox", "_trash", a["id"] + ".json"))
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
                if not re.match(r"^[0-9-]+$", sid) or st not in talk.STATUS:
                    return self._send(400, {"error": "bad id or status"})
                note_status(sid, st, body.get("note", ""), current().get("path"))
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
            if url.path == "/api/self-enhance":   # {id, status: done|rejected|open, note?} from the Self-enhance window
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._send(403, {"error": "only on this computer"})
                from cadtools import selfenhance
                if body.get("analyze"):   # {analyze: true}: run the miners now (seconds; transcripts are cached)
                    return self._send(200, selfenhance.analyze(int(body.get("days") or 90)))
                if body.get("key"):       # {key, decision: accept|reject|new, note?} on a mined idea
                    return self._send(200, selfenhance.decide(str(body["key"]), str(body.get("decision") or ""),
                                                              str(body.get("note") or "")))
                st = body.get("status")
                if st == "open":
                    return self._send(200, selfenhance.reopen(int(body["id"])))
                if st not in ("done", "rejected"):
                    return self._send(400, {"error": "status is done, rejected or open"})
                return self._send(200, selfenhance.done(int(body["id"]), str(body.get("note") or ""), st == "rejected"))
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
                    return self._send(200, {"params": rel, "fitting": [r["name"] for r in talk.fitting(rel)], "lines": lines, "script": script})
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

            if url.path == "/api/cage":   # {name, moves: [{i, d}]}: keep the pulled points and rebuild the model
                if not RUN_LOCK.acquire(blocking=False):
                    return self._send(409, {"error": "script is already running"})
                try:
                    return self._send(200, pull_cage(current(), str(body.get("name")), body.get("moves") or []))
                finally:
                    RUN_LOCK.release()
            if url.path == "/api/thumb":
                cur = current()
                if body.get("path"):   # a model of the start page that is not on screen
                    cur = next(({"path": e["path"]} for e in recent_list() if e["path"] == body["path"]), None)
                if not cur:
                    return self._send(404, {"error": "no model"})
                save_thumb(cur, body.get("image"), body.get("parts"), body.get("version"))
                return self._send(200, {"ok": True})
            if url.path == "/api/recent/change":   # pin or forget an entry; no file of the model is touched
                if not body.get("path"):
                    return self._send(400, {"error": "no path"})
                recent_change(body["path"], **({"gone": True} if body.get("forget") else {"pinned": bool(body.get("pinned"))}))
                return self._send(200, {"ok": True})
            if url.path == "/api/history/name":
                cur, vid = current(), str(body.get("id", ""))
                meta = name_version(cur["path"], vid, body.get("name"), body.get("keep")) if cur and re.fullmatch(r"[0-9-]+", vid) else None
                return self._send(200, meta) if meta else self._send(404, {"error": "version does not exist"})
            if url.path == "/api/history/restore":
                cur = current()
                vid = str(body.get("id", ""))
                if not cur or not re.match(r"^[0-9-]+$", vid):
                    return self._send(400, {"error": "bad id"})
                hdir = history_dir(cur["path"])
                vdir = os.path.join(hdir, vid)
                with fsutil.locked(cur["path"]) as locked, PROJ.locked_history(hdir):
                    if not locked:
                        return self._send(409, {"error": "could not lock the model"})
                    meta = read_json(os.path.join(vdir, "meta.json"), None)
                    if meta is None:
                        return self._send(404, {"error": "version does not exist"})
                    PROTECT_VERSIONS.add((hdir, vid))  # the version being restored survives the backup's pruning
                    backup = None
                    try:
                        backup = snapshot_if_changed(cur)
                        if not backup or not os.path.isfile(os.path.join(hdir, backup, "meta.json")):
                            return self._send(409, {"error": "could not snapshot the current model before restoring"})
                        PROTECT_VERSIONS.add((hdir, backup))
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
                            restore_legacy_geometry(cur, meta, stl, step)
                        if os.path.isfile(os.path.join(vdir, "script.py")) and cur.get("script"):
                            shutil.copy2(os.path.join(vdir, "script.py"), cur["script"])
                        now = time.time()
                        if cur["format"] != "cad4ai":
                            os.utime(cur["path"], (now, now))
                        STATE["pending_label"] = "restored from version " + time.strftime(
                            "%H:%M:%S", time.localtime(meta.get("time", now)))
                        snapshot_if_changed(cur)
                        show_in_solidcraft(cur)
                        return self._send(200, {"ok": True})
                    finally:
                        PROTECT_VERSIONS.discard((hdir, vid))
                        if backup:
                            PROTECT_VERSIONS.discard((hdir, backup))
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
    return {"lan": True, "token": t, "urls": [{"ip": ip, "viewer": f"http://{ip}:{port}/?t={t}", "canvas": f"http://{ip}:{port}/canvas?t={t}"}
                                              for ip in lan_ips()]}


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


class ViewerServer(ThreadingHTTPServer):
    """One server per port. Python's default (SO_REUSEADDR) lets a second process listen on the same port on Windows:
    two servers answered the page in turns, the old one with old code. A taken port must fail, then hand_over() helps."""
    allow_reuse_address = os.name != "nt"
    request_queue_size = 128   # a page asks for some thirty files at once; with Python's 5 a busy PC refused some and the page stayed empty

    def server_bind(self):
        if os.name == "nt":
            import socket
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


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
    # A packed project or npm install must work offline on the very first request.
    # Only network access belongs in a background thread.
    try:
        PROJ.vendor([], offline=True)
        STATE["vendor_ok"] = True
    except OSError:
        threading.Thread(target=fetch_vendor, daemon=True).start()
    until, srv = time.time() + 15, None
    while srv is None:
        try:
            srv = ViewerServer(("0.0.0.0" if lan_on() else "127.0.0.1", a.port), Handler)
        except OSError:   # another viewer has it, or the one before is still closing its last answers (restart after an update)
            if hand_over(a.port, a.data) or time.time() > until:
                return
            time.sleep(0.3)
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
                restart_after_code_change(a.port, STATE["data"])
                return
    RUNNER.stop()


def restart_after_code_change(port, data):
    """Start a successor with the new code on the same port (detached). Not in a test or a demo
    (CAD4AI_NO_RESPAWN=1): the successor of a test's server once outlived the test. -> True when one was started."""
    if os.environ.get("CAD4AI_NO_RESPAWN") == "1":
        return False
    flags = 0x00000008 | 0x00000200 | 0x08000000 if os.name == "nt" else 0
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "--port", str(port), "--data", data],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=flags, close_fds=True, start_new_session=(os.name != "nt"))
    return True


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
