"""The rest of the viewer's tools for the CAD4Ai panel in SolidCraft: Open, Save, Pack and Go, Export, versions,
exploded views, Checks, Compute and the Self-enhance log. Each action does what the viewer does for the same button,
with the same code; serve.py calls `ACTIONS[do](key, model, request)` and publishes what it returns:

    a status line (str), or a dict with "status" and any of the panel's tables "checks", "results"."""
import json
import os
import subprocess
import sys
import time

from .. import core, fsutil, native, params, selfenhance
from . import client, motion, serve

FORMS = os.path.join(core.APP_HOME, "sc-versions")   # old versions, made into models to open them
RADIAL, STEPS = "CAD4Ai radial", "CAD4Ai steps"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _viewer():
    """The plugin's viewer modules (project.py, export.py, srv_*.py)."""
    if serve.VIEWER not in sys.path:
        sys.path.insert(0, serve.VIEWER)


def _run(script, *args, timeout=900):
    return subprocess.run([sys.executable, "-B", os.path.join(serve.VIEWER, script), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, creationflags=NOWIN)


def _last_json(r):
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise ValueError((r.stderr or r.stdout or "no output").strip()[-200:]) from None


def cur(model):
    """The model as the viewer's server describes it (what project.py and the version history expect)."""
    _viewer()
    import srv_base
    folder = native.folder_of(model)
    st = srv_base.model_stat(folder)
    out = {"path": folder, "step": folder, "name": os.path.basename(folder), "format": "cad4ai",
           "mtimeMs": st.st_mtime * 1000, "size": st.st_size}
    script = serve._script(model)
    if script:
        out["script"] = script
    return out


def _open_tab(model, what):
    from . import bridge
    res = bridge.show(model, start=False)
    if not res.get("shown"):
        raise ValueError(res.get("note") or "SolidCraft did not open it")
    return f"{what} is open in its own tab"


# ---------------------------------------------------------------- versions

def _history(model):
    _viewer()
    import srv_history
    return srv_history, srv_history.history_dir(native.folder_of(model))


def snapshot(model):
    """Keep the model as it is now among its versions (the same store as the viewer's Versions tab)."""
    srv_history, _ = _history(model)
    srv_history.snapshot_if_changed(cur(model))


def versions(model):
    """[{id, when, label, params}], newest first."""
    srv_history, hdir = _history(model)
    if not os.path.isdir(hdir):
        return []
    out, before = [], {}
    for vid in srv_history.history_versions(hdir):
        meta = srv_history.read_json(os.path.join(hdir, vid, "meta.json"), None)
        if not meta:
            continue
        now = {p["name"]: p["value"] for p in meta.get("params") or []}
        changed = ", ".join(f"{n} {before[n]}→{v}" for n, v in now.items() if n in before and before[n] != v)
        before = now
        out.append({"id": vid, "when": time.strftime("%d.%m. %H:%M:%S", time.localtime(meta.get("time", 0))),
                    "label": meta.get("label") or "", "params": changed[:120]})
    return out[::-1][:100]


def version(key, model, req):
    """Open an old version in its own tab, or give its parameter values back to the script."""
    srv_history, hdir = _history(model)
    import project

    vid = str(req.get("id"))
    restore_params = req.get("action") == "restore parameters"
    vdir = os.path.join(hdir, vid)
    with project.locked_history(hdir):
        if vid not in (srv_history.history_versions(hdir) if os.path.isdir(hdir) else []):
            raise ValueError(f"no version {vid}")
        if restore_params:
            meta = srv_history.read_json(os.path.join(vdir, "meta.json"), {})
        else:
            manifest = os.path.join(vdir, "manifest.json")
            if not os.path.isfile(manifest):
                raise ValueError("this version has no CAD4Ai geometry")
            stem = os.path.splitext(os.path.basename(native.folder_of(model)))[0].split("@", 1)[0]
            target = os.path.join(FORMS, key, f"{stem}@{vid}.cad4ai")
            if not native.is_native(target):
                srv_history.copy_native_version(manifest, os.path.join(hdir, "shapes"),
                                                os.path.join(target, "manifest.json"), os.path.join(target, "shapes"))
    if restore_params:
        script = serve._script(model)
        known = {p["name"]: p["value"] for p in params.parse_params(script)} if script else {}
        old = {p["name"]: p["value"] for p in meta.get("params") or [] if p["name"] in known and known[p["name"]] != p["value"]}
        if not old:
            return "the parameters are already as in that version"
        return serve.set_params(key, model, old)
    return _open_tab(target, "the old version")


# ---------------------------------------------------------------- open, save, pack, export

def open_model(key, model, req):
    r = _run("project.py", "--ask-model", os.path.dirname(native.folder_of(model)) if model else "")
    path = (r.stdout or "").strip()
    if not path:
        if r.returncode:
            raise ValueError((r.stderr or "the file dialog failed").strip()[-200:])
        return "cancelled"
    if not native.is_native(path):
        raise ValueError(f"not a CAD4Ai model: {os.path.basename(path)} (.cad4ai folder or a file inside it)")
    if model:   # the dialog is gone and a first conversion takes minutes: say what runs
        serve.publish(key, model, status=f"opening {os.path.basename(path)} ... the first time can take minutes")
        serve.refresh(key, model)
    return _open_tab(native.folder_of(os.path.abspath(path)), os.path.basename(path))


def save(key, model, req):
    """The SolidCraft design (hidden parts, notes, views), the project the model is in, and a version."""
    from . import bridge
    done, missed = [], ""
    path = bridge.design_path(model)
    try:
        with bridge._connect(os.path.dirname(path)) as c:
            tab = bridge._tab(c, path)
            if tab:
                c.call("file.save", {"path": path}, tab["document_id"])
                done.append("design")
    except client.Busy as e:
        missed = f"; the design is not saved: {e}"
    except client.Unavailable:
        pass
    _viewer()
    import project
    c = cur(model)
    if project.project_root(c["path"]):
        project.update(c, _history(model)[1], [], {}, [])
        done.append("project")
    snapshot(model)
    done.append("version")
    return "saved: " + ", ".join(done) + missed


def pack(key, model, req):
    r = _run("project.py", "--ask")
    dest = ((r.stdout or "").strip().splitlines() or [""])[-1]
    if not dest:
        if r.returncode:
            raise ValueError((r.stderr or "the folder dialog failed").strip()[-200:])
        return "cancelled"
    if not os.path.isdir(dest):
        raise ValueError(f"folder does not exist: {dest}")
    _viewer()
    import project
    import srv_runner
    c, log = cur(model), []
    snapshot(model)
    root = project.save(c, dest, _history(model)[1], [], {}, log, trace=srv_runner.trace_build(c))
    warn = [x for x in log if x.startswith("WARNING")]
    return {"status": f"packed to {root}" + (f" ({len(warn)} warnings, see Compute)" if warn else ""),
            "results": [{"line": x} for x in log]}


def export(key, model, req):
    """export.py asks for the file name itself."""
    _viewer()
    from export import FORMATS
    fmt, quality = str(req.get("format")), str(req.get("quality") or "normal")
    if fmt not in FORMATS or quality not in ("coarse", "normal", "fine"):
        raise ValueError(f"unknown format {fmt!r} / quality {quality!r}")
    res = _last_json(_run("export.py", native.folder_of(model), fmt, "--quality", quality))
    if res.get("cancelled"):
        return "cancelled"
    if not res.get("ok"):
        raise ValueError(res.get("error", "export failed"))
    return f"exported {res['path']} ({res['size'] / 1e6:.1f} MB)"


# ---------------------------------------------------------------- exploded views

def steps(model):
    """[{n, text}] of <model>.explode.json."""
    out = []
    for i, s in enumerate(motion._read(model, "explode").get("steps") or [], 1):
        parts = [p for p in s.get("parts") or [] if isinstance(p, str)]
        what = s.get("title") or s.get("text") or ", ".join(parts[:4]) + (f" +{len(parts) - 4}" if len(parts) > 4 else "")
        out.append({"n": i, "text": str(what)[:160]})
    return out


def _show_view(c, doc, name, args):
    """Make our view `name` again from `args` and show it."""
    for v in c.call("explode.list", {}, doc)["views"]:
        if v["name"] == name:
            c.call("explode.delete", {"view": v["id"]}, doc)
    if args is None:
        c.call("explode.show", {}, doc)
        return
    c.call("explode.create", {"name": name, **args}, doc)
    c.call("explode.show", {"view": name}, doc)


def explode(key, model, req):
    """mode: radial (with `percent`), dis / asm (start the plan from the assembled / taken apart end), next, prev,
    step (with `n`), off."""
    from . import bridge
    mode = str(req.get("mode"))
    plan = motion._read(model, "explode").get("steps") or []
    pos_file = os.path.join(serve.ROOT, key, "explode.json")
    pos = serve._read(pos_file, {}) or {}
    total, k, way = len(plan), int(pos.get("k", 0)), pos.get("way", "dis")
    if mode not in ("radial", "off") and not total:   # the viewer's "Plan disassembly"
        return "no disassembly plan yet: " + _to_chat(model, f"Plan disassembly of {native.folder_of(model)} (skill cad-explode).")
    if mode == "off" or (mode == "radial" and not float(req.get("percent", 50))):
        mode = "off"
    if mode == "dis":
        way, k = "dis", 0
    elif mode == "asm":
        way, k = "asm", total
    elif mode in ("next", "prev"):
        d = (1 if way == "dis" else -1) * (1 if mode == "next" else -1)
        k = min(total, max(0, k + d))
    elif mode == "step":
        k = min(total, max(0, int(req.get("n"))))
    elif mode not in ("radial", "off"):
        raise ValueError(f"unknown explode mode {mode!r}")
    path = bridge.design_path(model)
    with bridge._connect(os.path.dirname(path)) as c:
        tab = bridge._tab(c, path)
        if not tab:
            raise ValueError("open the design of this model first")
        doc = tab["document_id"]
        if mode == "off":
            _show_view(c, doc, RADIAL, None)
            return "assembled"
        if mode == "radial":
            percent = min(150.0, max(0.0, float(req.get("percent", 50))))
            _show_view(c, doc, RADIAL, {"scale": percent / 100})
            return f"radial {percent:.0f} %"
        moves = motion.explode(model, upto=k)
        found = bridge.occurrence_moves(c, moves, doc)
        _show_view(c, doc, STEPS, {"moves": found} if found else None)
    fsutil.atomic_write(pos_file, json.dumps({"k": k, "way": way}))
    name = "disassembly" if way == "dis" else "assembly"
    shown = k if way == "dis" else total - k
    return f"{name}: step {shown} of {total}" + ("" if found or not k else " (no part of the plan found in the design)")


# ---------------------------------------------------------------- checks

def _rows(lines):
    return [{"line": str(x)[:220]} for x in lines][:200]


def checks(key, model, req):
    r = _last_json(_run("cad4ai.py", "report", native.folder_of(model), "--full", timeout=3600))
    if r.get("ok") is False:
        raise ValueError(r.get("error", "the report failed"))
    from . import transfer
    col, out = r.get("collisions") or {}, []
    hits = col.get("collisions") or []
    size = " × ".join(f"{v:.0f}" for v in r.get("size") or [])
    out.append(f"{r.get('parts_n')} parts · {size} mm · {r.get('mass_g', 0) / 1000:.2f} kg")
    out.append(f"Collisions: {len(hits) or 'none'} ({col.get('pairs_checked', 0)} pairs checked)")
    out += [f"  {x['a']} × {x['b']}: {x['overlap_mm3']} mm³ {x.get('note') or ''}" for x in hits]
    out.append(f"Invalid solids: {len(r.get('invalid') or []) or 'none'}")
    out += [f"  {x}" for x in r.get("invalid") or []]
    arrived = transfer.line(model)
    if arrived:
        out.append(arrived)
    ex = r.get("expect")
    out.append(f"expect(): {ex['ok']}/{ex['n']}" if ex else "expect(): the script has none")
    out += [f"  {x}" for x in (ex or {}).get("text", "").splitlines()]
    for title, items in (("Assembly: held, removable, retained, function", r.get("assembly")),
                         ("Change since the previous version", r.get("diff")), ("Unexpected changes", r.get("guard")),
                         ("Script lint", [f"{x['line']}: {x['level']} {x.get('msg') or x.get('text') or ''}"
                                          for x in r.get("lint") or [] if x.get("level") != "info"])):
        if items:
            out.append(title)
            out += [f"  {x}" for x in items]
    return {"status": "checks done", "checks": _rows(out)}


# ---------------------------------------------------------------- compute

def _selected_part(model, name):
    """The part a computation is for: the name given, else what is selected in SolidCraft."""
    if name:
        return name
    from . import bridge
    try:
        part = next((s["part"] for s in bridge.selection(model) if s.get("part")), None)
    except client.ScError:
        part = None
    if not part:
        raise ValueError("write a part name, or select the part in SolidCraft first")
    return part


def _flat(prefix, v):
    """A result as `name: value` lines."""
    if isinstance(v, dict):
        return [x for k, w in v.items() for x in _flat(f"{prefix}.{k}" if prefix else k, w)]
    if isinstance(v, list) and v and isinstance(v[0], (dict, list)):
        return [x for i, w in enumerate(v[:8], 1) for x in _flat(f"{prefix} {i}", w)]
    return [f"{prefix}: {v}"]


def _split(text):
    return [s.strip() for s in str(text or "").split(";") if s.strip()]


def compute(key, model, req):
    """tool: fem / dfm / optimize / variants; the same arguments as the viewer's Compute window."""
    _viewer()
    import srv_base
    tool = str(req.get("tool"))
    body = dict(req, tool=tool)
    if tool in ("fem", "dfm"):
        body["part"] = _selected_part(model, str(req.get("part") or "").strip())
    if tool == "fem":
        body.update(fix=_split(req.get("fix") or "zmin"), load=_split(req.get("load") or "zmax=0,0,-100"))
    if tool == "optimize":
        body.update(vary=_split(req.get("vary")), subject=_split(req.get("conditions")))
        if not body["vary"]:
            raise ValueError("write what to vary, e.g. WALL=2..5; RIB_N=0..4")
    args = srv_base.job_args(tool, body, native.folder_of(model), serve._script(model))
    r = _last_json(_run("cad4ai.py", *args, timeout=3600))
    if r.get("ok") is False:
        raise ValueError(r.get("error", f"{tool} failed"))
    head = f"{tool} {body.get('part', '')}".strip()
    image, status = r.get("image"), f"{head}: done"
    if image and os.path.isfile(image):
        _open_picture(image)
    best = (r.get("best") or {}).get("params")
    if best and req.get("apply"):
        status = f"optimised; {serve.set_params(key, model, best)}"
    rows = [{"line": head}] + _rows(_flat("", {k: v for k, v in r.items() if k not in ("ok", "image", "points")}))
    return {"status": status, "results": rows}


def _open_picture(path):
    """The picture a computation wrote (the stress of a FEM run), in the computer's own viewer."""
    p = os.path.abspath(path)
    if p.lower().endswith((".png", ".svg")) and p.startswith(os.path.abspath(core.APP_HOME)):
        os.startfile(p) if os.name == "nt" else subprocess.Popen(["xdg-open", p])


# ---------------------------------------------------------------- self-enhance

def log_rows():
    """Open entries of the self-enhance log, the most severe first."""
    entries = [e for e in selfenhance.ui_data()["entries"] if e.get("status") in ("open", "noted")]
    entries.sort(key=lambda e: (selfenhance.SEVS.index(e["sev"]), -e["recurrence"]))
    return [{"id": e["id"], "sev": e["sev"], "times": e["recurrence"], "what": str(e.get("what") or "")[:120],
             "proposal": str(e.get("proposal") or "")[:200]} for e in entries[:100]]


def _to_chat(model, text):
    box = serve.inbox(model)
    if not box:
        raise ValueError("no Claude chat with CAD4Ai found for this project")
    sid = time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}"
    serve._write(os.path.join(box, sid + ".json"), {"id": sid, "kind": "ask", "model": "", "name": "ask",
                                                    "comment": text[:8000], "created": time.time()})
    return "sent to the chat as a draft"


def log_entry(key, model, req):
    nid, action = int(req.get("id")), str(req.get("action"))
    row = next((r for r in log_rows() if r["id"] == nid), None)
    if not row:
        raise ValueError(f"no open entry {nid}")
    if action == "ask Claude to fix":
        return _to_chat(model, f"Self-enhance entry {nid}: {row['what']}\nProposal: {row['proposal']}\nPlease fix it.")
    if action not in ("done", "reject"):
        raise ValueError(f"unknown action {action!r}")
    res = selfenhance.done(nid, note="from SolidCraft", rejected=action == "reject")
    if not res.get("ok"):
        raise ValueError(res.get("error", "failed"))
    return f"entry {nid}: {res['status']}"


def dashboard(key, model, req):
    """The viewer's panels in a narrow window beside SolidCraft."""
    from . import dash
    return "the dashboard is open" if dash.show(model)["opened"] else "the dashboard shows this model"


ACTIONS = {"dashboard": dashboard, "open": open_model, "save": save, "pack": pack, "export": export, "version": version, "explode": explode,
           "checks": checks, "compute": compute, "log": log_entry}
BUSY = {"open": "choose the model in the file dialog ...", "pack": "choose the folder in the dialog ...",
        "export": "choose the file in the dialog ...", "checks": "checking ...", "compute": "computing ...",
        "version": "opening the version ...", "explode": "exploding ..."}
