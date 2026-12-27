"""Save or pack a whole CAD4Ai project into one folder.

    <dest>/<model>-project/
      model/              the .cad4ai model (+ variants and reference meshes), the parametric script and its local modules, <model>.context.md,
                          parts.json / motion.json / explode.json: everything the viewer reads side by side
      exports/            optional STEP for other CAD software
      history/            version manifests and scripts, with one shared copy of each B-rep shape
      notes/              notes sent to Claude (JSON + screenshots)
      viewer/             a copy of the CAD4Ai viewer with its libraries, runs without Claude and offline
      viewer-state.json   dimensions, saved views, paint, markers, pinned parameters, hidden and
                          transparent parts, explode, joint positions, display and camera
      Open model.bat      starts the viewer on this model
      README.md           what is where and how to continue

Run alone:  python project.py --ask   (prints the folder picked in a native dialog, or nothing)
"""
import ast
import contextlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True  # no __pycache__ inside the app folder
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CDN = "https://cdn.jsdelivr.net/npm/"
VENDOR = os.path.join(HERE, "vendor")
VIEWER_FILES = ["viewer.html", "app.js", "geom.js", "analysis.js", "lib.js", "ink.js", "skin.js",
                "canvas.html", "canvas.js", "geo.js", "server.py", "canvas.py", "export.py", "runner.py", "project.py",
                "assist.py", "stepcolors.py", "cad4ai.py", "related.py"] + sorted(  # server modules (srv_*.py): picked up by name, a new one needs no entry here
    f for f in os.listdir(HERE) if f.startswith("srv_") and f.endswith(".py"))
ROOTS = ["three@0.160.0/build/three.module.js", "three-mesh-bvh@0.7.6/build/index.module.js"]
PORT = 8780
NOWIN = 0x08000000 if os.name == "nt" else 0


def ask_folder():
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)  # otherwise the dialog opens behind the Claude window
    path = filedialog.askdirectory(parent=root, title="Pack the CAD4Ai project into…", mustexist=True)
    root.destroy()
    return path


def ask_model(start):
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askopenfilename(parent=root, title="Open a model in CAD4Ai", initialdir=start or None,
                                      filetypes=[("3D models (.cad4ai: open the folder, pick any file)", "*.json *.step *.stp *.stl *.brep *.bin"), ("All files", "*.*")])
    root.destroy()
    # a native model is a folder, which the file dialog cannot pick: any file chosen inside it opens the model
    p = os.path.abspath(path) if path else ""
    while p and os.path.dirname(p) != p:
        if p.lower().endswith(".cad4ai") and os.path.isdir(p):
            return p
        p = os.path.dirname(p)
    return path


def vendor(log, *, offline=False):
    """Resolve the exact three.js dependency graph locally first, then optionally from the CDN."""
    modules = os.environ.get("CAD4AI_NODE_MODULES") or os.path.join(HERE, "deps", "node_modules")
    local = {}
    for spec in ROOTS:
        package, version = spec.split("/", 1)[0].split("@")
        base = os.path.join(modules, package)
        try:
            with open(os.path.join(base, "package.json"), encoding="utf-8") as f:
                if json.load(f)["version"] == version:
                    local[package + "@" + version] = base
        except (OSError, ValueError, KeyError, TypeError):
            continue
    with open(os.path.join(HERE, "app.js"), encoding="utf-8") as f:
        addons = re.findall(r"from 'three/addons/([^']+)'", f.read())
    todo = ROOTS + [f"three@0.160.0/examples/jsm/{a}" for a in addons]
    seen = set()
    while todo:
        rel = todo.pop()
        if rel in seen:
            continue
        seen.add(rel)
        dst = os.path.join(VENDOR, *rel.split("/"))
        if not os.path.isfile(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            package, *path = rel.split("/")
            src = os.path.join(local[package], *path) if package in local else None
            from cadtools import fsutil
            if src and os.path.isfile(src):
                fsutil.atomic_copy(src, dst)
            elif offline:
                raise FileNotFoundError(f"Missing {rel}. Run npm ci --prefix viewer/deps or set CAD4AI_NODE_MODULES.")
            else:
                with urllib.request.urlopen(CDN + rel, timeout=120) as r:
                    fsutil.atomic_write(dst, r.read())
        if rel.endswith(".js") and "/examples/jsm/" in rel:
            with open(dst, encoding="utf-8") as f:
                text = f.read()
            for spec in re.findall(r"""(?:from|import)\s*['"](\.{1,2}/[^'"]+)['"]""", text):
                todo.append(posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec)))
    log.append(f"viewer libraries: {len(seen)} files")
    return True


def unique_dir(path):
    out, n = path, 2
    while os.path.exists(out):
        out, n = f"{path}-{n}", n + 1
    return out


def _const_path(node, folder):
    """os.path.join(HERE, "lib", "x.step") / "parts/x.step" with only string constants after the first argument:
    the path below the script's folder, or None."""
    parts = None
    if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "join" and node.args:
        parts = node.args[1:] if not isinstance(node.args[0], ast.Constant) else node.args
    elif isinstance(node, ast.Constant):
        parts = [node]
    if not parts or not all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in parts):
        return None
    p = os.path.normpath(os.path.join(folder, *[a.value for a in parts]))
    return p if os.path.normcase(p).startswith(os.path.normcase(folder) + os.sep) and os.path.exists(p) else None


def local_modules(script):
    """What the script needs from its own folder, read from its source (the fallback when it cannot be traced):
    modules it imports, also from folders it puts on sys.path (sys.path.insert(0, os.path.join(HERE, "lib"))) and
    those modules' imports, plus files named by constant paths below the folder (os.path.join(HERE, "parts", "x.step"))."""
    folder = os.path.dirname(os.path.abspath(script))
    dirs, out, todo, seen = [folder], [], [os.path.abspath(script)], set()
    while todo:
        src = todo.pop()
        if src in seen:
            continue
        seen.add(src)
        try:
            with open(src, encoding="utf-8") as f:
                tree = ast.parse(f.read())
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):  # sys.path.insert(0, <dir>) / sys.path.append(<dir>)
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("insert", "append") and node.args:
                d = _const_path(node.args[-1], folder)
                if d and os.path.isdir(d) and d not in dirs:
                    dirs.append(d)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Call, ast.Constant)):
                p = _const_path(node, folder)
                if p and os.path.isfile(p) and p not in out and p != os.path.abspath(script):
                    out.append(p)
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.module and not node.level else []
            for n in names:
                for d in dirs:
                    top = os.path.join(d, n.split(".")[0])
                    for p in (top + ".py", os.path.join(top, "__init__.py")):
                        if os.path.isfile(p):
                            if p not in out:
                                out.append(p)
                            todo.append(p)
    return out


def copy_deps(deps, folder, mdir, log):
    """The script's own files (modules, data it reads) into the model folder, at the same relative paths."""
    n = 0
    for p in deps:
        rel = os.path.relpath(p, folder)
        if rel.startswith(".."):
            continue
        dst = os.path.join(mdir, rel)
        if os.path.exists(dst):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(p, dst)
        n += 1
    return n


def copy_families(deps, root, log):
    """Copy selected library families with the relative paths of inputs used to build them."""
    folder = os.path.join(root, "library", "families")
    for src, rel in deps:
        dst = os.path.normpath(os.path.join(folder, rel))
        if not os.path.normcase(dst).startswith(os.path.normcase(folder) + os.sep):
            raise ValueError(f"invalid family dependency path: {rel}")
        copy(src, os.path.dirname(dst), os.path.basename(dst))
    if deps:
        log.append(f"library: {len(deps)} family and dependency files")


def plugin_version():
    try:
        with open(os.path.join(os.path.dirname(HERE), ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return json.load(f).get("version")
    except (OSError, ValueError):
        return None


def copy(src, dst_dir, name=None):
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, name or os.path.basename(src))
    if os.path.normcase(os.path.abspath(src)) != os.path.normcase(os.path.abspath(dst)):  # a project's own note
        shutil.copy2(src, dst)
    return dst


def project_root(path):
    """The saved project a model belongs to (<root>/model/<file> next to <root>/viewer-state.json), or None."""
    mdir = os.path.dirname(os.path.abspath(path))
    root = os.path.dirname(mdir)
    if os.path.basename(mdir).lower() == "model" and os.path.isfile(os.path.join(root, "viewer-state.json")):
        return root
    return None


def copy_native_version(source_manifest, source_shapes, target_manifest, target_shapes):
    """Publish a manifest only after all its immutable shapes are available at the destination."""
    from cadtools import fsutil
    with open(source_manifest, "rb") as f:
        data = f.read()
    shapes = json.loads(data)["shapes"]
    os.makedirs(target_shapes, exist_ok=True)
    for h in shapes:
        if not re.fullmatch(r"[0-9a-f]{16}", h):
            raise ValueError(f"invalid shape hash: {h}")
    have = set(os.listdir(target_shapes))   # one listing instead of a question per file (a house has 3500)
    todo = [h + ".brep" for h in shapes if h + ".brep" not in have]
    put = lambda name: fsutil.atomic_copy(os.path.join(source_shapes, name), os.path.join(target_shapes, name))  # noqa: E731
    if len(todo) > 16:   # a small file is mostly waiting (the virus scanner opens each one)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(put, todo))
    else:
        for name in todo:
            put(name)
    fsutil.atomic_write(target_manifest, data)


def copy_native_model(src, dst):
    """Copy the shapes reachable from a committed manifest. A concurrent save can prune the older shapes."""
    for retry in (False, True):
        try:
            copy_native_version(os.path.join(src, "manifest.json"), os.path.join(src, "shapes"),
                                os.path.join(dst, "manifest.json"), os.path.join(dst, "shapes"))
            return
        except FileNotFoundError:
            if retry:
                raise


def export_step(root, model, log):
    if not model or os.path.splitext(model)[1].lower() not in (".cad4ai", ".step", ".stp"):
        raise ValueError("STEP export requires a CAD4Ai or STEP model")
    stem = os.path.splitext(os.path.basename(model))[0]
    out = os.path.join(root, "exports", stem + ".step")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "export.py"), model, "step", "--out", out],
                       capture_output=True, encoding="utf-8", errors="replace", timeout=600, creationflags=NOWIN)
    if r.returncode or not os.path.isfile(out) or not os.path.getsize(out):
        raise RuntimeError(f"STEP export failed: {(r.stderr or r.stdout).strip()[-300:]}")
    log.append(f"exports: {stem}.step")


@contextlib.contextmanager
def locked_history(*folders):
    """Keep manifests and shared shapes stable across the viewer, panel and packer."""
    from cadtools import fsutil

    folders = sorted({os.path.normcase(os.path.realpath(folder)) for folder in folders})
    with contextlib.ExitStack() as stack:
        for folder in folders:
            if not stack.enter_context(fsutil.locked(folder)):
                raise TimeoutError(f"could not lock version history: {folder}")
        yield


def history_shape_files(history, versions):
    """Referenced B-reps, or None when a version cannot be accounted for safely."""
    needed = set()
    for version in versions:
        folder = os.path.join(history, version)
        try:
            with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
                shapes = json.load(f)["shapes"]
            if not isinstance(shapes, dict) or not all(re.fullmatch(r"[0-9a-f]{16}", h) for h in shapes):
                return None
        except FileNotFoundError:
            # A legacy STEP/STL version has metadata and no manifest. An incomplete native version blocks cleanup.
            try:
                with open(os.path.join(folder, "meta.json"), encoding="utf-8") as f:
                    if json.load(f).get("hasNative"):
                        return None
            except (OSError, ValueError, AttributeError):
                return None
        except (OSError, KeyError, TypeError, ValueError):
            return None
        else:
            needed.update(h + ".brep" for h in shapes)
    return needed


def copy_history(source, target, include_legacy_geometry, *, preserve_extra=False):
    """Merge committed versions into a history or archive. Publish each version after its shapes."""
    from cadtools import fsutil

    if os.path.normcase(os.path.realpath(source)) == os.path.normcase(os.path.realpath(target)):
        return 0
    with locked_history(source, target):
        if not os.path.isdir(source):
            return 0
        names = sorted(os.listdir(source))
        entries = [vid for vid in names if re.fullmatch(r"[0-9-]+", vid)
                   and os.path.isfile(os.path.join(source, vid, "meta.json"))]
        extra = []
        if preserve_extra:
            extra = [name for name in names if name not in ("shapes", "mesh") and not re.fullmatch(r"[0-9-]+", name)]
        archive_manifests = [name for name in extra if os.path.isfile(os.path.join(source, name, "manifest.json"))]
        needed = history_shape_files(source, entries + archive_manifests)
        shapes = os.path.join(source, "shapes")
        if needed is None:
            needed = {name for name in os.listdir(shapes) if name.endswith(".brep")} if os.path.isdir(shapes) else set()
        for name in sorted(needed):
            path = os.path.join(shapes, name)
            dst = os.path.join(target, "shapes", name)
            if not os.path.isfile(dst):
                fsutil.atomic_copy(path, dst)

        def ignore(folder, names):
            return [n for n in names if n in ("mesh", "meta.json")
                    or (not include_legacy_geometry and n.lower().startswith("model."))]

        for vid in entries:
            src, dst = os.path.join(source, vid), os.path.join(target, vid)
            if os.path.isfile(os.path.join(dst, "meta.json")):
                continue  # An existing archive version keeps its files.
            shutil.copytree(src, dst, dirs_exist_ok=True, ignore=ignore)
            fsutil.atomic_copy(os.path.join(src, "meta.json"), os.path.join(dst, "meta.json"))
        for name in extra:
            src, dst = os.path.join(source, name), os.path.join(target, name)
            if os.path.isdir(src):
                shutil.copytree(src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("mesh"))
            elif os.path.isfile(src) and not os.path.exists(dst):
                fsutil.atomic_copy(src, dst)
        return len(entries)


def write_data(root, cur, model_rel, history, notes, state, log):
    """Update project history, notes, viewer state and the legacy project's STL export."""
    base = os.path.splitext(os.path.basename(cur["path"]))[0].split("@", 1)[0]
    # exports: an STL next to the exact STEP (CadQuery needed; skipped otherwise, and when the STEP has not changed)
    out = os.path.join(root, "exports", base + ".stl")
    step = cur.get("step")
    if step and os.path.isfile(step) and os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(step):
        log.append("exports: STL up to date")
    elif step and os.path.isfile(step):
        try:
            os.makedirs(os.path.dirname(out), exist_ok=True)
            r = subprocess.run([sys.executable, os.path.join(HERE, "export.py"), step, "stl", "--out", out],
                               capture_output=True, text=True, timeout=600, creationflags=NOWIN)
            log.append("exports: STL" if r.returncode == 0 and os.path.isfile(out)
                       else f"exports: STL skipped ({(r.stderr or r.stdout).strip()[-120:]})")
        except Exception as e:  # noqa: BLE001
            log.append(f"exports: STL skipped ({e})")

    if history and os.path.isdir(history):
        # The versions carry their geometry (model.step / model.stl, native B-reps): a version that arrives with
        # metadata only cannot be restored on the next PC, so the geometry always goes with the history.
        count = copy_history(history, os.path.join(root, "history"), include_legacy_geometry=True)
        log.append(f"history: {count} versions (with their geometry)")

    if notes:
        ndir = os.path.join(root, "notes")
        os.makedirs(ndir, exist_ok=True)
        for a in notes:
            a = {k: v for k, v in a.items() if k != "dir"}   # where the chat keeps it on this PC
            a = dict(a)
            shot = a.get("screenshot")
            if shot and os.path.isfile(shot):
                a["screenshot"] = "notes/" + os.path.basename(copy(shot, ndir))
            with open(os.path.join(ndir, f"{a.get('id', 'note')}.json"), "w", encoding="utf-8") as f:
                json.dump(a, f, ensure_ascii=False, indent=1)
        log.append(f"notes: {len(notes)}")

    tmp = os.path.join(root, "viewer-state.json.tmp")
    try:   # a save from the SolidCraft panel or the dashboard knows only a part of the state: the rest stays
        with open(tmp[:-4], encoding="utf-8") as f:
            old = json.load(f)
        kept = {k: old[k] for k in ("id", "storage", "scene", "params", "camera") if k in old}
    except (OSError, ValueError, TypeError):
        kept = {}
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "model": model_rel, "saved": time.strftime("%Y-%m-%d %H:%M"), "plugin": plugin_version(),
                   **kept, **(state or {})},
                  f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(root, "viewer-state.json"))


def update(cur, history, notes, state, log):
    """Save into the project the model is already in (model and script are there, edited in place)."""
    root = project_root(cur["path"])
    write_data(root, cur, "model/" + os.path.basename(cur.get("step") or cur["path"]), history, notes, state, log)
    return root


def save(cur, dest_parent, history, notes, state, log, trace=None, with_step=False, prepare=None, mesh_pack=None):
    """Write the project; returns its folder. cur: the server's current(); history: its version folder;
    notes: annotations_for(model); state: what the browser keeps for this model; trace: what one build of the
    script read (runner.run_trace: deps below its folder, outside), or None when it could not be traced.
    `prepare` applies a parameter preview to the staged model and returns its final model path."""
    base = os.path.splitext(os.path.basename(cur["path"]))[0].split("@", 1)[0]
    target = os.path.join(dest_parent, base + "-project")
    with tempfile.TemporaryDirectory(dir=dest_parent, prefix=".cad4ai-pack-") as staging:
        _pack(staging, base, cur, history, notes, state, log, trace, with_step, prepare, mesh_pack)
        while True:
            root = unique_dir(target)
            try:
                os.rename(staging, root)
                return root
            except OSError:
                if not os.path.exists(root):
                    raise


def _pack(root, base, cur, history, notes, state, log, trace, with_step, prepare, mesh_pack):
    from cadtools import native

    path = os.path.abspath(cur["path"])
    folder = os.path.dirname(path)
    is_native = native.is_native(path)
    mdir = os.path.join(root, "model")
    os.makedirs(mdir)

    # Model, variants, side files and script. A same-stem STEP beside a native model may be an old export.
    files, models = set(), {path} if is_native else set()
    for n in os.listdir(folder):
        st, ext = os.path.splitext(n)
        item = os.path.join(folder, n)
        if st == base or st.startswith(base + "@") or st == base + ".ref":
            if ext.lower() == ".cad4ai" and native.is_native(item):
                models.add(item)
            elif (ext.lower() == ".stl" or (not is_native and ext.lower() in (".step", ".stp"))) and os.path.isfile(item):
                files.add(item)
        if n.startswith(base) and n.endswith((".parts.json", ".cage.json", ".motion.json", ".explode.json", ".variant.json", ".context.md", ".sequence.json")) and os.path.isfile(item):
            files.add(item)
    for k in ("step", "script"):
        if cur.get(k) and os.path.isfile(cur[k]):
            files.add(cur[k])
    for src in sorted(models):
        copy_native_model(src, os.path.join(mdir, os.path.basename(src)))
    for f in sorted(files):
        copy(f, mdir)
    log.append(f"model: {len(models)} CAD4Ai folders and {len(files)} files")
    if cur.get("script"):
        # what the script needs to rebuild the same on another PC: its modules (also in lib/ folders) and the files it
        # reads (imported STEP parts...), at the same relative paths. A traced build knows them; the source is the fallback.
        sfolder = os.path.dirname(os.path.abspath(cur["script"]))
        deps = set(local_modules(cur["script"]))
        traced = set()
        if trace and trace.get("ok"):
            traced.update(trace.get("deps") or [])
        else:
            log.append("WARNING: the script did not build for the dependency check"
                       + (f" ({(trace or {}).get('stderr', '').strip().splitlines()[-1][:200]})" if (trace or {}).get("stderr", "").strip() else "")
                       + "; its files were taken from its source only")
        if is_native:
            # A legacy `export("x.step")` string in the script names the native output, not an input.
            for dep in deps - traced:
                st, ext = os.path.splitext(os.path.basename(dep))
                if os.path.dirname(dep) == folder and ext.lower() in (".step", ".stp") and (st == base or st.startswith(base + "@")):
                    deps.remove(dep)
        n = copy_deps(sorted(deps | traced), sfolder, mdir, log)
        if n:
            log.append(f"script files: {n} (modules, data it reads)")
        if trace and trace.get("ok"):
            copy_families(trace.get("families") or [], root, log)
        outside = (trace or {}).get("outside") or []
        if outside:
            log.append("WARNING: the script reads files outside its folder, the project does not carry them: "
                       + ", ".join(outside[:5]) + (" …" if len(outside) > 5 else ""))
    packed_model = os.path.join(mdir, os.path.basename(cur.get("step") or path))
    if prepare:
        packed_model = prepare(packed_model)
    model_rel = os.path.relpath(packed_model, root).replace(os.sep, "/")
    if native.is_native(packed_model):
        try:
            data = (mesh_pack or native.pack)(packed_model)
            cache = native.prebuilt_pack_path(packed_model)
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            with open(cache, "wb") as f:
                f.write(data)
            log.append("viewer: offline model geometry included")
        except (OSError, ImportError, RuntimeError, ValueError, subprocess.SubprocessError) as e:
            log.append(f"WARNING: offline model geometry skipped ({e})")

    old = project_root(path)  # Pack versions and notes the previous project still holds.
    if old:
        old_history, old_notes = os.path.join(old, "history"), os.path.join(old, "notes")
        if os.path.isdir(old_history):
            copy_history(old_history, os.path.join(root, "history"), include_legacy_geometry=True, preserve_extra=True)
        if os.path.isdir(old_notes):
            shutil.copytree(old_notes, os.path.join(root, "notes"))
    packed_cur = dict(cur, step=packed_model) if cur.get("step") else cur
    write_data(root, packed_cur, model_rel, history, notes, state, log)
    if with_step:
        export_step(root, packed_model, log)

    # the viewer itself, with its libraries when they can be downloaded (then it also runs offline)
    vdir = os.path.join(root, "viewer")
    for n in VIEWER_FILES:
        if os.path.isfile(os.path.join(HERE, n)):
            copy(os.path.join(HERE, n), vdir)
    shutil.copytree(os.path.join(HERE, "appjs"), os.path.join(vdir, "appjs"))  # the viewer script parts
    shutil.copytree(os.path.join(HERE, "cadtools"), os.path.join(vdir, "cadtools"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    offline = False
    try:
        offline = vendor(log)
        shutil.copytree(VENDOR, os.path.join(vdir, "vendor"))
    except Exception as e:  # noqa: BLE001
        log.append(f"viewer libraries not downloaded ({e}); the copy loads them from the internet")
    if offline:
        for n in ("viewer.html", "app.js"):
            p = os.path.join(vdir, n)
            with open(p, encoding="utf-8") as f:
                text = f.read()
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(text.replace(CDN, "/vendor/"))

    model_win = model_rel.replace("/", "\\").replace("%", "%%")
    with open(os.path.join(root, "Open model.bat"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(f"""@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
rem Opens this CAD4Ai project in the browser.
cd /d "%~dp0"
start "CAD4Ai viewer" /min python viewer\\server.py --port {PORT} --data .viewer-data --open "%~dp0{model_win}"
timeout /t 2 /nobreak >nul
start "" http://127.0.0.1:{PORT}/
""")
    with open(os.path.join(root, "README.md"), "w", encoding="utf-8") as f:
        f.write(f"""# {base}

CAD4Ai project saved {time.strftime('%Y-%m-%d %H:%M')}.

| Folder / file | What it is |
|---|---|
| `model/` | `{os.path.basename(model_rel)}` (exact B-rep){', the parametric script `' + os.path.basename(cur['script']) + '`' if cur.get('script') else ''}, variants and side files (`*.parts.json` part types, `*.motion.json` joints, `*.explode.json` disassembly) |
| `exports/` | optional STEP for other CAD software, or an STL for a legacy STEP project |
| `history/` | earlier versions with their scripts and metadata. CAD4Ai versions also include a manifest and share B-rep shapes |
| `library/` | custom part families and their inputs used by the model, if any |
| `notes/` | notes sent to Claude from the viewer, with screenshots |
| `viewer/` | the CAD4Ai viewer{' with its libraries (works offline)' if offline else ' (loads its libraries from the internet)'} |
| `viewer-state.json` | what the viewer shows: dimensions, saved views, paint, markers, pinned parameters, hidden parts, explode, joint positions, display and camera; applied when the project opens after a save this browser has not seen (another PC) |
| `Open model.bat` | starts the viewer on this model at http://127.0.0.1:{PORT}/ |

## Open it

Double-click `Open model.bat`. The packed model can be viewed with Python 3 when offline geometry is included.
Install CadQuery (`python -m pip install cadquery`) to rebuild, generate geometry caches and export.
Notes are kept in `.viewer-data/inbox`.

## Continue with Claude

Open this folder in Claude Code and say what to change. The model is `{model_rel}`{', with source in `model/' + os.path.basename(cur['script']) + '`. Use the viewer to rebuild it after changing parameters' if cur.get('script') else ''}.
Earlier requests and their screenshots are in `notes/`.
""")


if __name__ == "__main__":
    if "--ask" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8")
        print(ask_folder() or "")
    elif "--ask-model" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8")  # paths with diacritics
        print(ask_model(sys.argv[2] if len(sys.argv) > 2 else "") or "")
