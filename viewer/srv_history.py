"""Server: version history of a model (snapshots, compression, inheritance, housekeeping, project history import).

Split out of server.py; server.py re-exports every name, so `server.X` still works."""
import hashlib
import os
import re
import shutil
import sys
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cadtools import fsutil  # noqa: E402,F401
import assist  # noqa: E402,F401
import canvas as CV  # noqa: E402,F401
import project as PROJ  # noqa: E402,F401
from cadtools.params import PARAM_NAME, SECTION, RANGE, parse_params, fmt_value, write_params  # noqa: E402,F401
from srv_base import LOCK, MODEL_EXT, STATE, is_model, model_stat, read_json, sibling_step, stamp, write_json  # noqa: E402,F401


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


PROTECT_VERSIONS = set()  # {(history dir, version id)}: versions that a running restore needs (never pruned)


def prune_history(hdir, keep=None):
    """Keep the newest `keep` versions of a model (setting history.keep); older ones are deleted."""
    keep = keep or assist.load_settings()["history.keep"]
    try:
        entries = history_versions(hdir)
    except OSError:
        return 0
    old = entries[:-keep] if keep > 0 and len(entries) > keep else []
    old = [e for e in old if (hdir, e) not in PROTECT_VERSIONS]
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


def _latest_same(cur):
    """The newest version when it already is this state of the model (the common case: every poll asks), else None."""
    with LOCK:
        hdir = history_dir(cur["path"])
        os.makedirs(hdir, exist_ok=True)
        entries = history_versions(hdir)
        if entries:
            last = read_json(os.path.join(hdir, entries[-1], "meta.json"), {})
            if (abs(last.get("mtimeMs", 0) - cur["mtimeMs"]) < 1 and last.get("size") == cur["size"]
                    and (cur.get("format") != "cad4ai" or last.get("hasNative"))):
                return entries[-1]
    return None


def snapshot_if_changed(cur):
    """Every new state of the model is stored as a version. A new one is copied under the model's write lock (taken
    before LOCK everywhere, as a restore does), so a save cannot prune the shapes while they are being copied."""
    if not cur:
        return None
    same = _latest_same(cur)
    if same:
        return same
    with fsutil.locked(cur["path"]):
        return _snapshot_locked(cur)


def _snapshot_locked(cur):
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
        while os.path.exists(os.path.join(hdir, vid)):   # the id is a millisecond clock: two snapshots in one tick must not share it
            time.sleep(0.002)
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
