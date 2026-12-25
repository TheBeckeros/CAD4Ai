"""Server: version history of a model (snapshots, compression, inheritance, housekeeping, project history import).

Split out of server.py; server.py re-exports every name, so `server.X` still works."""
import contextlib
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
    if os.path.isdir(source):
        PROJ.copy_history(source, target, include_legacy_geometry=True)


def inherit_history(from_path, to_path):
    """Keep the saved versions when a rebuild switches a STEP model to its native folder."""
    import_project_history(from_path)
    merge_history(history_dir(from_path), history_dir(to_path))


_STEP_HISTORY_IMPORTED = set()
_IMPORT_LOCK = threading.RLock()


def inherit_step_history(path):
    """An external native save can be opened without going through the parameter runner."""
    if not path.lower().endswith(".cad4ai"):
        return
    step = sibling_step(path)
    if step and model_stat(step).st_mtime_ns <= model_stat(path).st_mtime_ns:
        key = history_dir(path)
        with _IMPORT_LOCK:
            if key in _STEP_HISTORY_IMPORTED:
                return
            inherit_history(step, path)
            prune_history(key)
            _STEP_HISTORY_IMPORTED.add(key)


PROTECT_VERSIONS = set()  # {(history dir, version id)}: versions that a running restore needs (never pruned)


def prune_history(hdir, keep=None, *, collect_shapes=True):
    """Keep the newest versions and discard shared shapes no retained version can reach."""
    keep = assist.load_settings()["history.keep"] if keep is None else keep
    if not os.path.isdir(hdir):
        return 0
    try:
        with PROJ.locked_history(hdir):
            entries = [e for e in history_versions(hdir)   # named or pinned versions stay and do not count
                       if not (read_json(os.path.join(hdir, e, "meta.json"), None) or {}).get("keep")]
            old = entries[:-keep] if keep > 0 else []
            old = [e for e in old if (hdir, e) not in PROTECT_VERSIONS]
            for entry in old:
                shutil.rmtree(os.path.join(hdir, entry), ignore_errors=True)
            if old or collect_shapes:
                _collect_history_shapes(hdir)
            return sum(not os.path.exists(os.path.join(hdir, entry)) for entry in old)
    except OSError:
        return 0


def _collect_history_shapes(hdir):
    shapes = os.path.join(hdir, "shapes")
    if not os.path.isdir(shapes) or os.path.realpath(shapes) != os.path.join(os.path.realpath(hdir), "shapes"):
        return
    # Inspect any version directory left after pruning, even an interrupted or partly removed version.
    versions = [name for name in os.listdir(hdir) if re.fullmatch(r"[0-9-]+", name)
                and os.path.isdir(os.path.join(hdir, name))]
    needed = PROJ.history_shape_files(hdir, versions)
    if needed is None:
        return
    for name in os.listdir(shapes):
        if re.fullmatch(r"[0-9a-f]{16}\.brep", name) and name not in needed:
            with contextlib.suppress(OSError):
                os.remove(os.path.join(shapes, name))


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
                    if os.path.isdir(src):
                        dst = os.path.join(dest_root, key)
                        with PROJ.locked_history(src, dst):
                            merge_history(src, dst)
                            # Leave interrupted migrations and unknown items available in the old store.
                            if os.path.isdir(src) and set(os.listdir(src)) <= {*history_versions(src), "shapes"}:
                                shutil.rmtree(src, ignore_errors=True)
                with contextlib.suppress(OSError):
                    os.rmdir(old)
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
        fsutil.atomic_write(dst, hist_bytes(p))
    else:
        fsutil.atomic_copy(p, dst)


def restore_legacy_geometry(cur, meta, stl, step):
    """Restore a legacy STEP or STL and the paired STEP revision, if recorded."""
    path = cur["path"]
    if (meta.get("hasStep") and not step) or (meta.get("hasStl") and not stl):
        raise FileNotFoundError("version is missing its saved geometry")
    if cur["format"] != "stl":
        if step:
            hist_restore(step, path)
        return
    companion = sibling_step(path)
    if step:
        if not companion:
            paired = (meta.get("revision") or {}).get("step") or {}
            name = paired.get("name", "")
            stem = os.path.splitext(os.path.basename(path))[0]
            if name not in {stem + ext for ext in (".step", ".stp", ".STEP", ".STP")}:
                name = stem + ".step"
            companion = os.path.join(os.path.dirname(path), name)
        hist_restore(step, companion)
    elif companion and meta.get("revision") and meta["revision"].get("step") is None:
        with contextlib.suppress(FileNotFoundError):
            os.remove(companion)  # A snapshot of the current pair was kept before restoring the STL-only version.
    if stl:
        hist_restore(stl, path)


def copy_native_version(source_manifest, source_shapes, target_manifest, target_shapes):
    return PROJ.copy_native_version(source_manifest, source_shapes, target_manifest, target_shapes)


def compress_history(hdir):
    """gzip the model files of every version but the newest (STEP text shrinks several times)."""
    if not os.path.isdir(hdir):
        return
    with PROJ.locked_history(hdir):
        _compress_history(hdir)


def _compress_history(hdir):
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


def _step_path(cur):
    path = cur["path"]
    ext = os.path.splitext(path)[1].lower()
    if ext in (".step", ".stp"):
        return path
    if ext == ".stl":
        return sibling_step(path) or cur.get("step")
    return None


def _snapshot_revision(cur):
    model = model_stat(cur["path"])
    step = _step_path(cur)
    paired = None
    if step and cur["path"].lower().endswith(".stl"):
        try:
            stat = os.stat(step)
            paired = {"name": os.path.basename(step), "mtimeNs": stat.st_mtime_ns, "size": stat.st_size}
        except FileNotFoundError:
            step = None
    return {"mtimeNs": model.st_mtime_ns, "size": model.st_size, "step": paired}, step


def _latest_same(cur, hdir, revision):
    """The newest version when it already is this state of the model (the common case: every poll asks), else None."""
    try:
        entries = history_versions(hdir)
    except FileNotFoundError:
        return None
    if not entries:
        return None
    last = read_json(os.path.join(hdir, entries[-1], "meta.json"), None)
    if not isinstance(last, dict) or (cur.get("format") == "cad4ai" and not last.get("hasNative")):
        return None
    if "revision" in last:
        return entries[-1] if last["revision"] == revision else None
    # Old snapshots did not record the companion file's revision. Take a new snapshot when a pair is involved.
    if revision["step"] or (cur["path"].lower().endswith(".stl") and last.get("hasStep")):
        return None
    mtime = last.get("mtimeMs")
    same_mtime = isinstance(mtime, (int, float)) and abs(mtime - revision["mtimeNs"] / 1e6) < 1
    if same_mtime and last.get("size") == revision["size"]:
        return entries[-1]
    return None


_SOON = {}     # model -> the thread that stores its version
_SOON_LOCK = threading.Lock()
_SLOW = set()
PICTURE_FIRST = 0.5   # [s] the copy of a big model starts after the page has its meshes: both at once slow each other down


def snapshot_soon(cur, wait=0.2):
    """The version of the model as it is now, stored in the background when that takes longer than `wait` seconds (then None: a later
    question gets it). The page waited for the copies of a house's shapes before it could draw: 8 s to open it, 4 s for every change."""
    key = os.path.normcase(os.path.abspath(cur["path"]))
    box = {}

    def go(cur=dict(cur)):
        if key in _SLOW:
            time.sleep(PICTURE_FIRST)
        try:
            box["v"] = snapshot_if_changed(cur)
        except Exception as e:  # noqa: BLE001 - told to the one who asked, or tried again with the next question
            box["e"] = e
    try:   # the common case: every question of the page
        same = _latest_same(cur, history_dir(cur["path"]), _snapshot_revision(cur)[0])
    except OSError:
        same = None
    if same:
        return same
    with _SOON_LOCK:
        th = _SOON.get(key)
        if th is not None and th.is_alive():
            return None
        th = _SOON[key] = threading.Thread(target=go, daemon=True)
        th.start()
    th.join(0 if key in _SLOW else wait)
    (_SLOW.add if th.is_alive() else _SLOW.discard)(key)   # a big model does not wait again
    if "e" in box:
        raise box["e"]
    return box.get("v")


def snapshot_if_changed(cur):
    """Store new geometry versions while holding the model lock and then the history lock."""
    if not cur:
        return None
    try:
        hdir = history_dir(cur["path"])
        revision, _ = _snapshot_revision(cur)
        same = _latest_same(cur, hdir, revision)
        if same:
            return same
        with fsutil.locked(cur["path"]) as locked:
            if locked:
                return _snapshot_locked(cur, hdir)
    except FileNotFoundError:
        return None


def _snapshot_locked(cur, hdir):
    with PROJ.locked_history(hdir):
        revision, step = _snapshot_revision(cur)
        same = _latest_same(cur, hdir, revision)
        if same:
            return same
        os.makedirs(hdir, exist_ok=True)
        is_native = cur.get("format") == "cad4ai"
        vid = stamp()
        while os.path.exists(os.path.join(hdir, vid)):   # the id is a millisecond clock: two snapshots in one tick must not share it
            time.sleep(0.002)
            vid = stamp()
        vdir = os.path.join(hdir, vid)
        os.makedirs(vdir)
        try:
            is_stl = cur["path"].lower().endswith(".stl")
            if is_stl:
                shutil.copy2(cur["path"], os.path.join(vdir, "model.stl"))
            if is_native:
                model = cur["path"]
                copy_native_version(os.path.join(model, "manifest.json"), os.path.join(model, "shapes"),
                                    os.path.join(vdir, "manifest.json"), os.path.join(hdir, "shapes"))
            elif step:
                shutil.copy2(step, os.path.join(vdir, "model.step"))
            params = []
            if cur.get("script"):
                shutil.copy2(cur["script"], os.path.join(vdir, "script.py"))
                try:
                    params = [{"name": p["name"], "value": p["value"]} for p in parse_params(cur["script"])]
                except (OSError, SyntaxError, UnicodeError):
                    pass
            # External exporters can change a STEP/STL without participating in our lock.
            if _snapshot_revision(cur)[0] != revision:
                return None
            meta = os.path.join(vdir, "meta.json")
            label = STATE.get("pending_label")
            write_json(meta, {
                "id": vid, "time": time.time(), "label": label or "export",
                "mtimeMs": revision["mtimeNs"] / 1e6, "size": revision["size"], "revision": revision, "params": params,
                "model": cur["path"], "hasNative": is_native, "hasStep": bool(step),
                "hasStl": is_stl, "hasScript": bool(cur.get("script")),
            })
            STATE["pending_label"] = None
        finally:
            if not os.path.isfile(os.path.join(vdir, "meta.json")):
                shutil.rmtree(vdir, ignore_errors=True)
        prune_history(hdir, collect_shapes=False)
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
    with _IMPORT_LOCK:
        if key in _HIST_IMPORTED:
            return
        merge_history(src, dst)
        _HIST_IMPORTED.add(key)


_HIST_IMPORTED = set()
