"""Server: running a model script (cold and in the warm runner), previews with changed parameters, mesh packing.

Split out of server.py; server.py re-exports every name, so `server.X` still works."""
import contextlib
import json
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
    for k in ("motion", "motionMtimeMs", "explode", "explodeMtimeMs"):   # they name parts that are not there yet
        cur.pop(k, None)
    cur.update(step=lv["model"], stepMtimeMs=t, format="cad4ai", live={"part": lv["part"], "n": lv["n"]})
    if lv["new"]:   # a model that has not been saved yet
        for k in ("parts", "partsMtimeMs", "version"):
            cur.pop(k, None)
        cur.update(path=lv["model"], mtimeMs=t, script=lv["script"],
                   name=os.path.splitext(os.path.basename(lv["script"]))[0] + ".cad4ai")


def copy_preview_file(source, target):
    from cadtools import native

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
                        "step": step, "stamp": stamps, "write_target": write_target,
                        "motion": preview_motion(cur, step)}
    res["changes"] = [f"{k} {text(k, known[k]['value'])}\u2192{text(k, v)}" for k, v in values.items()]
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


def save_preview(cur):
    """Copy the previewed files over the real ones (model first) and write the values into the script."""
    pv = active_preview(cur)
    if not pv:
        return None
    # the script is the second write: find out now that it cannot be written, while nothing has changed yet
    try:
        with open(pv["script"], "ab"):
            pass
    except OSError as e:
        return {"ok": False, "error": f"cannot write the script {os.path.basename(pv['script'])}: {e}; nothing was saved"}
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
    try:
        changes = write_params(pv["script"], pv["values"])
    except OSError as e:
        # the model is saved, the script is not: keep the preview valid (new stamps) so Save can be repeated safely
        try:
            pv["stamp"] = (os.path.getmtime(pv["script"]), model_stat(pv["target"]).st_mtime)
        except OSError:
            pass
        return {"ok": False, "error": f"model saved, but the script could not be written: {e}; press Save again"}
    STATE["pending_label"] = "parameters: " + ", ".join(changes)
    if _norm(write_target) != _norm(pv["target"]):
        inherit_history(cur["path"], write_target)
        open_model(write_target)
    drop_preview()
    snapshot_if_changed(current())
    show_in_solidcraft(current())
    return {"ok": True, "changes": changes, "failed": failed}


def show_in_solidcraft(cur):
    """The viewer copied files over the model (a saved preview, a restored version): no script ran, so nothing told
    SolidCraft yet. Only a model once shown there; nothing is waited for."""
    if cur and cur.get("format") == "cad4ai":
        from cadtools import native
        threading.Thread(target=native._to_solidcraft, args=(cur["path"],), daemon=True).start()
