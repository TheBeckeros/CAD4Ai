"""Server: running a model script (cold and in the warm runner), previews with changed parameters, mesh packing.

Split out of server.py; server.py re-exports every name, so `server.X` still works."""
import contextlib
import gc
import json
from collections import OrderedDict
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assist  # noqa: E402,F401
import canvas as CV  # noqa: E402,F401
import project as PROJ  # noqa: E402,F401
from cadtools import fsutil  # noqa: E402,F401
from cadtools.params import PARAM_NAME, SECTION, RANGE, parse_params, fmt_value, write_params  # noqa: E402,F401
from srv_base import HERE, RUNNER_IDLE, RUN_LOCK, STATE, current, model_stat, open_model  # noqa: E402,F401
from srv_history import copy_native_version, inherit_history, snapshot_if_changed  # noqa: E402,F401


def native_mesh_pack(path, *, convert=False, shapes_dir=None, have=None):
    """Assemble cached local meshes here and leave OCC conversion and tessellation to another process.
    `have`: the tag of the pack the page holds already (native._pack)."""
    from cadtools import native
    if native.MESH_MEMO is None:
        native.MESH_MEMO = OrderedDict()
    if not convert and not shapes_dir and PROJ.project_root(native.folder_of(path)):
        try:
            with open(native.prebuilt_pack_path(path), "rb") as f:
                return f.read()
        except FileNotFoundError:
            pass
    folder = native.from_step(path, cached_only=True) if convert else path
    if folder:
        looks = gc.isenabled()
        gc.disable()     # a pack makes thousands of small lists and no rubbish: Python looked for some a quarter of its time
        try:
            cached = native.pack(folder, cached_only=True, shapes_dir=shapes_dir, have=have)
            if cached is not None:
                return cached
        except FileNotFoundError:
            if not convert:
                raise
            # A conversion of a newer STEP may have pruned this cached folder.
        finally:
            if looks:
                gc.enable()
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


PREVIEW_LOCK = threading.RLock()


def _revision(path):
    from cadtools import native

    p = os.path.join(path, native.MANIFEST) if path.lower().endswith(native.EXT) else path
    try:
        stat = os.stat(p)
    except FileNotFoundError:
        return None
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def _same_revision(pv):
    return all(_revision(path) == old for path, old in pv["revisions"].items())


def drop_preview():
    with PREVIEW_LOCK:
        pv = STATE.pop("preview", None)
        if pv:
            shutil.rmtree(pv["out"], ignore_errors=True)


def active_preview(cur):
    """The preview of the model shown now, or None."""
    with PREVIEW_LOCK:
        pv = STATE.get("preview")
        if not pv or not cur or not cur.get("script") or _norm(pv["script"]) != _norm(cur["script"]) \
                or _norm(pv["target"]) != _norm(cur.get("step") or cur["path"]):
            return None
        try:
            if _same_revision(pv):
                return pv
        except OSError:
            pass
        drop_preview()
        return None


def show_live(cur):
    """While the model's script runs (or a new script beside it), /api/latest shows the parts it has added so far
    (cadtools.live). The saved model and its version history stay as they are."""
    from cadtools import live
    try:
        lv = live.active(cur.get("script"), os.path.dirname(cur["path"]))
        if not lv:
            return
        t = model_stat(lv["model"]).st_mtime * 1000
    except (OSError, KeyError):   # the run has just ended
        return
    for k in ("motion", "motionMtimeMs", "explode", "explodeMtimeMs") if lv["over"] is None else ():   # they name parts that are not there yet
        cur.pop(k, None)
    cur.update(step=lv["model"], stepMtimeMs=t, format="cad4ai", live={"part": lv["part"], "n": lv["n"], "over": lv["over"]})
    if lv["new"]:   # a model that has not been saved yet
        for k in ("parts", "partsMtimeMs", "version"):
            cur.pop(k, None)
        cur.update(path=lv["model"], mtimeMs=t, script=lv["script"],
                   name=os.path.splitext(os.path.basename(lv["script"]))[0] + ".cad4ai")


def copy_preview_file(source, target):
    from cadtools import native

    with fsutil.locked(target) as held:
        if not held:
            raise OSError(f"could not lock {target}")
        if native.is_native(source):
            copy_native_version(os.path.join(source, native.MANIFEST), os.path.join(source, "shapes"),
                                os.path.join(target, native.MANIFEST), os.path.join(target, "shapes"))
        else:
            fsutil.atomic_copy(source, target)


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


def pull_cage(cur, name, moves):
    """The points a person pulled go into <script>.cage.json, then the script builds the model with them. When it fails (the shape
    folds, a wall does not fit), the file is as before and the reason comes back."""
    import math

    from srv_base import read_json
    path = cur.get("cages")
    data = read_json(path, {}) if path else {}
    rec = data.get(name)
    if not rec:
        return {"ok": False, "error": f"the script has no cage {name}"}
    out = []
    for m in moves:
        i, d = int(m["i"]), [round(float(x), 4) for x in m["d"]]
        if not 0 <= i < len(rec["points"]) or len(d) != 3 or not all(map(math.isfinite, d)):
            return {"ok": False, "error": f"bad move of point {i}"}
        if any(d):
            out.append({"i": i, "at": rec["points"][i], "d": d})
    if out == rec.get("moves"):
        return {"ok": True, "skipped": True}
    with open(path, "rb") as f:
        before = f.read()
    snapshot_if_changed(cur)
    fsutil.atomic_write(path, json.dumps({**data, name: {**rec, "moves": out}}, ensure_ascii=False))
    STATE["pending_label"] = f"shape of {name}: {len(out)} points pulled"
    res = rebuild_model(cur)
    if not res["ok"]:
        STATE["pending_label"] = None
        fsutil.atomic_write(path, before)
        lines = [x for x in (res.get("stderr") or "").strip().splitlines() if x.strip()]
        res["error"] = lines[-1] if lines else "the script failed"
    else:
        snapshot_if_changed(current())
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


def prepare_preview(cur, values):
    """Build outputs and record their inputs' revisions without changing the saved model or viewer."""
    from cadtools import native

    script, target = cur["script"], cur.get("step") or cur["path"]
    alternate = os.path.splitext(target)[0] + native.EXT
    revisions = {p: _revision(p) for p in (script, cur["path"], target, alternate)}
    known = {p["name"]: p for p in parse_params(script)}

    def text(k, v):
        return fmt_value(v, known[k]["type"])

    values = {k: v for k, v in values.items() if k in known and text(k, v) != text(k, known[k]["value"])}
    if not values:
        return {"ok": True, "changes": [], "skipped": True}, None
    out = tempfile.mkdtemp(prefix="cad4ai_pv_")
    pv = None
    try:
        res = RUNNER.run(script, preview={"values": values, "out": out})
        files = res.pop("files", {})
        base = _norm(os.path.splitext(target)[0])
        write_target = next((p for p in files if _norm(p) == _norm(target)), None)
        if write_target is None:
            for p, output in files.items():
                if _norm(os.path.splitext(p)[0]) == base and (native.is_native(output) or (
                        native.is_native(target) and p.lower().endswith((".step", ".stp")))):
                    write_target = p
                    break
        if res["ok"] and not write_target:
            res.update(ok=False, missing_output=True,
                       stderr=res["stderr"] + f"\nThe script did not export {os.path.basename(target)}.")
        if not res["ok"]:
            return res, None
        step = files[write_target]
        if native.is_native(target) and not native.is_native(step):
            # A packaged STEP can still be rebuilt by its original, pure-CadQuery script.
            try:
                step = native.from_step(step, cache=os.path.join(out, "native"))
            except Exception as e:  # noqa: BLE001
                res.update(ok=False, stderr=f"{res['stderr']}\nCannot convert the STEP preview: {e}")
                return res, None
            del files[write_target]
            write_target = target
            files[write_target] = step
        # Match the path spelling in the runner's output to the revision captured before the build.
        used = {_norm(p) for p in (script, cur["path"], target, write_target)}
        revisions = {p: rev for p, rev in revisions.items() if _norm(p) in used}
        res["changes"] = [f"{k} {text(k, known[k]['value'])}\u2192{text(k, v)}" for k, v in values.items()]
        pv = {"script": script, "target": target, "values": values, "out": out, "files": files,
              "step": step, "revisions": revisions, "write_target": write_target}
        return res, pv
    finally:
        if pv is None:
            shutil.rmtree(out, ignore_errors=True)


def make_preview(cur, values):
    res, pv = prepare_preview(cur, values)
    if pv:
        pv["motion"] = preview_motion(cur, pv["step"])
    if res["ok"]:
        with PREVIEW_LOCK:
            drop_preview()
            if pv:
                STATE["preview"] = pv
    return res


def preview_motion(cur, step):
    """Joints derived from the previewed geometry, so links (crank pin, wrist, hinge axes) follow the new sizes
    instead of the saved model's positions. The model's parts.json goes beside the preview; None without motion."""
    from cadtools import core
    try:
        base = core.side_base(cur["path"])
        src = next((c for c in (base + ".parts.json", core.variant_base(base) + ".parts.json") if os.path.isfile(c)),
                   None)
        if not src:
            return None
        with open(src, encoding="utf-8") as f:
            if not any("motion" in (v or {}) for v in (json.load(f).get("parts") or {}).values()):
                return None
        dst = core.side_base(step) + ".parts.json"
        shutil.copyfile(src, dst)
        subprocess.run([sys.executable, "-B", os.path.join(HERE, "cad4ai.py"), "motion", step], capture_output=True,
                       timeout=600, creationflags=0x08000000 if os.name == "nt" else 0)
        out = core.side_base(step) + ".motion.json"
        return out if os.path.isfile(out) else None
    except Exception:  # noqa: BLE001  a preview without motion is still a preview
        return None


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


def commit_preview(pv, before_commit=None):
    """Publish prepared geometry and parameters together, or keep the preceding pair on failure."""
    from cadtools import native

    script = pv["script"]
    write_target = pv["write_target"]
    out = pv["files"][write_target]
    saved_file = os.path.join(write_target, native.MANIFEST) if native.is_native(out) else write_target
    lock_paths = {_norm(p): p for p in (*pv["revisions"], *pv["files"])}
    with contextlib.ExitStack() as locks:
        for path in sorted(lock_paths):
            if not locks.enter_context(fsutil.locked(lock_paths[path])):
                return {"ok": False, "error": f"could not lock {lock_paths[path]}"}
        if not _same_revision(pv):
            return None
        if before_commit is not None:
            before_commit()
        backup_dir = locks.enter_context(tempfile.TemporaryDirectory(prefix="rollback_", dir=pv["out"]))
        backup = os.path.join(backup_dir, "prior-model")
        had_original = os.path.isfile(saved_file)
        try:
            if had_original:
                # The native writer's model lock keeps the old BREP files available.
                shutil.copyfile(saved_file, backup)
            copy_preview_file(out, write_target)
        except OSError as e:
            return {"ok": False, "error": f"cannot write {os.path.basename(write_target)}: {e}"}
        try:
            if _revision(script) != pv["revisions"][script]:
                raise OSError("the script changed during the save")
            changes = write_params(script, pv["values"])
        except (OSError, ValueError, SyntaxError) as e:
            try:
                if had_original:
                    fsutil.atomic_copy(backup, saved_file)
                else:
                    os.remove(saved_file)
                # Preserve retry if the script still has its original revision.
                for path in pv["revisions"]:
                    if _norm(path) == _norm(write_target):
                        pv["revisions"][path] = _revision(path)
            except OSError as rollback_error:
                return {"ok": False, "error": f"cannot write {script}: {e}; model rollback failed: {rollback_error}"}
            return {"ok": False, "error": f"cannot write {script}: {e}; the prior model was restored"}
        failed = []
        for target, source in pv["files"].items():
            if _norm(target) in (_norm(write_target), _norm(script)):
                continue
            try:
                copy_preview_file(source, target)
            except OSError:
                failed.append(os.path.basename(target))  # e.g. a table open in Excel
        return {"ok": True, "changes": changes, "failed": failed}


def save_preview(cur):
    """Publish the active viewer preview and record its versions."""
    with PREVIEW_LOCK:
        pv = active_preview(cur)
        if not pv:
            return None
        result = commit_preview(pv, before_commit=lambda: snapshot_if_changed(cur))
        if result is None:
            drop_preview()
        elif result["ok"]:
            STATE["pending_label"] = "parameters: " + ", ".join(result["changes"])
            if _norm(pv["write_target"]) != _norm(pv["target"]):
                inherit_history(cur["path"], pv["write_target"])
                open_model(pv["write_target"])
            drop_preview()
            snapshot_if_changed(current())
            show_in_solidcraft(current())
        return result


def show_in_solidcraft(cur):
    """The viewer copied files over the model (a saved preview, a restored version): no script ran, so nothing told
    SolidCraft yet. Only a model once shown there; nothing is waited for."""
    if cur and cur.get("format") == "cad4ai":
        from cadtools import native
        threading.Thread(target=native._to_solidcraft, args=(cur["path"],), daemon=True).start()
