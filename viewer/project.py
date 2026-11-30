"""Save a whole CAD4Ai project into one folder (the viewer's Save / Save As buttons).

    <dest>/<model>-project/
      model/              the .step (+ variants, .stl), the parametric script and its local modules, <model>.context.md,
                          parts.json / motion.json / explode.json: everything the viewer reads side by side
      exports/            STL of the model (needs CadQuery)
      history/            the versions kept by the viewer: script.py + meta.json each (no STEP; the script rebuilds it)
      notes/              notes sent to Claude (JSON + screenshots)
      viewer/             a copy of the CAD4Ai viewer with its libraries, runs without Claude and offline
      viewer-state.json   dimensions, saved views, paint, markers, pinned parameters, hidden and
                          transparent parts, explode, joint positions, display and camera
      Open model.bat      starts the viewer on this model
      README.md           what is where and how to continue

Run alone:  python project.py --ask   (prints the folder picked in a native dialog, or nothing)
"""
import ast
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True  # no __pycache__ inside the app folder
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CDN = "https://cdn.jsdelivr.net/npm/"
VENDOR = os.path.join(HERE, "vendor")
VIEWER_FILES = ["viewer.html", "app.js", "geom.js", "analysis.js", "lib.js", "stepworker.js", "stepparse.js", "sketch.html", "sketch.js", "ink.js",
                "canvas.html", "canvas.js", "geo.js", "server.py", "canvas.py", "export.py", "runner.py", "project.py"]
ROOTS = ["three@0.160.0/build/three.module.js", "three-mesh-bvh@0.7.6/build/index.module.js",
         "occt-import-js@0.0.23/dist/occt-import-js.js", "occt-import-js@0.0.23/dist/occt-import-js.wasm"]
PORT = 8780
NOWIN = 0x08000000 if os.name == "nt" else 0


def ask_folder():
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)  # otherwise the dialog opens behind the Claude window
    path = filedialog.askdirectory(parent=root, title="Save the CAD4Ai project into…", mustexist=True)
    root.destroy()
    return path


def ask_model(start):
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askopenfilename(parent=root, title="Open a model in CAD4Ai", initialdir=start or None,
                                      filetypes=[("3D models", "manifest.json *.step *.stp *.stl"), ("All files", "*.*")])
    root.destroy()
    return path


def vendor(log):
    """Download the viewer's CDN libraries once into viewer/vendor (three.js addons import each other: crawled)."""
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
            with urllib.request.urlopen(CDN + rel, timeout=120) as r:
                data = r.read()
            with open(dst + ".tmp", "wb") as f:
                f.write(data)
            os.replace(dst + ".tmp", dst)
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


def write_data(root, cur, model_rel, history, notes, state, log):
    """What changes between saves: the STL export, history, notes and what the browser keeps."""
    base = os.path.splitext(os.path.basename(cur["path"]))[0].split("@", 1)[0]
    # exports: an STL next to the exact STEP (CadQuery needed; skipped otherwise, and when the STEP has not changed)
    out = os.path.join(root, "exports", base + ".stl")
    if cur.get("step") and os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(cur["step"]):
        log.append("exports: STL up to date")
    elif cur.get("step"):
        try:
            os.makedirs(os.path.dirname(out), exist_ok=True)
            r = subprocess.run([sys.executable, os.path.join(HERE, "export.py"), cur["step"], "stl", "--out", out],
                               capture_output=True, text=True, timeout=600, creationflags=NOWIN)
            log.append("exports: STL" if r.returncode == 0 and os.path.isfile(out)
                       else f"exports: STL skipped ({(r.stderr or r.stdout).strip()[-120:]})")
        except Exception as e:  # noqa: BLE001
            log.append(f"exports: STL skipped ({e})")

    if history and os.path.isdir(history):
        # scripts and meta only: a STEP per version is tens of MB, and the script rebuilds it.
        # Merged: versions the project already has (pruned here or from another PC) stay.
        shutil.copytree(history, os.path.join(root, "history"), dirs_exist_ok=True,
                        ignore=lambda d, names: [n for n in names if n.lower().startswith("model.")])
        log.append(f"history: {len([n for n in os.listdir(history) if not n.endswith('.json')])} entries (scripts)")

    if notes:
        ndir = os.path.join(root, "notes")
        os.makedirs(ndir, exist_ok=True)
        for a in notes:
            a = dict(a)
            shot = a.get("screenshot")
            if shot and os.path.isfile(shot):
                a["screenshot"] = "notes/" + os.path.basename(copy(shot, ndir))
            with open(os.path.join(ndir, f"{a.get('id', 'note')}.json"), "w", encoding="utf-8") as f:
                json.dump(a, f, ensure_ascii=False, indent=1)
        log.append(f"notes: {len(notes)}")

    tmp = os.path.join(root, "viewer-state.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "model": model_rel, "saved": time.strftime("%Y-%m-%d %H:%M"), "plugin": plugin_version(),
                   **(state or {})},
                  f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(root, "viewer-state.json"))


def update(cur, history, notes, state, log):
    """Save into the project the model is already in (model and script are there, edited in place)."""
    root = project_root(cur["path"])
    write_data(root, cur, "model/" + os.path.basename(cur.get("step") or cur["path"]), history, notes, state, log)
    return root


def save(cur, dest_parent, history, notes, state, log, trace=None):
    """Write the project; returns its folder. cur: the server's current(); history: its version folder;
    notes: annotations_for(model); state: what the browser keeps for this model; trace: what one build of the
    script read (runner.run_trace: deps below its folder, outside), or None when it could not be traced."""
    path = cur["path"]
    folder, name = os.path.dirname(path), os.path.basename(path)
    stem = os.path.splitext(name)[0]
    base = stem.split("@", 1)[0]
    root = unique_dir(os.path.join(dest_parent, base + "-project"))
    mdir = os.path.join(root, "model")
    os.makedirs(mdir)

    # model folder: the model, its STEP, variants, side files and the script with its local modules
    files = set()
    for n in os.listdir(folder):
        st, ext = os.path.splitext(n)
        if ext.lower() in (".step", ".stp", ".stl") and (st == base or st.startswith(base + "@") or st == base + ".ref"):
            files.add(os.path.join(folder, n))
        if n.startswith(base) and n.endswith((".parts.json", ".motion.json", ".explode.json", ".variant.json", ".context.md", ".sequence.json")):
            files.add(os.path.join(folder, n))
    for k in ("step", "script"):
        if cur.get(k):
            files.add(cur[k])
    for f in sorted(files):
        copy(f, mdir)
    log.append(f"model: {len(files)} files")
    if cur.get("script"):
        # what the script needs to rebuild the same on another PC: its modules (also in lib/ folders) and the files it
        # reads (imported STEP parts...), at the same relative paths. A traced build knows them; the source is the fallback.
        sfolder = os.path.dirname(os.path.abspath(cur["script"]))
        deps = set(local_modules(cur["script"]))
        if trace and trace.get("ok"):
            deps |= set(trace.get("deps") or [])
        else:
            log.append("WARNING: the script did not build for the dependency check"
                       + (f" ({(trace or {}).get('stderr', '').strip().splitlines()[-1][:200]})" if (trace or {}).get("stderr", "").strip() else "")
                       + "; its files were taken from its source only")
        n = copy_deps(sorted(deps), sfolder, mdir, log)
        if n:
            log.append(f"script files: {n} (modules, data it reads)")
        outside = (trace or {}).get("outside") or []
        if outside:
            log.append("WARNING: the script reads files outside its folder, the project does not carry them: "
                       + ", ".join(outside[:5]) + (" …" if len(outside) > 5 else ""))
    model_rel = "model/" + os.path.basename(cur.get("step") or path)

    old = project_root(path)  # Save As of a project: versions and notes only it holds come along
    for sub in ("history", "notes"):
        if old and os.path.isdir(os.path.join(old, sub)):
            shutil.copytree(os.path.join(old, sub), os.path.join(root, sub))
    write_data(root, cur, model_rel, history, notes, state, log)

    # the viewer itself, with its libraries when they can be downloaded (then it also runs offline)
    vdir = os.path.join(root, "viewer")
    for n in VIEWER_FILES:
        if os.path.isfile(os.path.join(HERE, n)):
            copy(os.path.join(HERE, n), vdir)
    offline = False
    try:
        offline = vendor(log)
        shutil.copytree(VENDOR, os.path.join(vdir, "vendor"))
    except Exception as e:  # noqa: BLE001
        log.append(f"viewer libraries not downloaded ({e}); the copy loads them from the internet")
    if offline:
        for n in ("viewer.html", "app.js", "stepworker.js"):
            p = os.path.join(vdir, n)
            with open(p, encoding="utf-8") as f:
                text = f.read()
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(text.replace(CDN, "/vendor/"))

    model_win = model_rel.replace("/", "\\")
    with open(os.path.join(root, "Open model.bat"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(f"""@echo off
rem Opens this CAD4Ai project in the browser (needs Python 3; CadQuery for parameter rebuilds and exports).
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
| `exports/` | the model as STL |
| `history/` | earlier versions kept by the viewer: the script (`script.py`) and `meta.json` of each; to go back to a version, copy its script over the one in `model/` and rebuild |
| `notes/` | notes sent to Claude from the viewer, with screenshots |
| `viewer/` | the CAD4Ai viewer{' with its libraries (works offline)' if offline else ' (loads its libraries from the internet)'} |
| `viewer-state.json` | what the viewer shows: dimensions, saved views, paint, markers, pinned parameters, hidden parts, explode, joint positions, display and camera; applied when the project opens after a save this browser has not seen (another PC) |
| `Open model.bat` | starts the viewer on this model at http://127.0.0.1:{PORT}/ |

## Open it

Double-click `Open model.bat`. It needs Python 3; changing parameters (Params tab) and exports also need CadQuery
(`pip install cadquery`). Without Claude everything works except sending notes, which are kept in `.viewer-data/inbox`.

## Continue with Claude

Open this folder in Claude Code and say what to change. The model is `{model_rel}`{', its source `model/' + os.path.basename(cur['script']) + '`: change parameters there and run it to re-export the STEP' if cur.get('script') else ''}.
Earlier requests and their screenshots are in `notes/`.
""")
    return root


if __name__ == "__main__":
    if "--ask" in sys.argv:
        print(ask_folder() or "")
    elif "--ask-model" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8")  # paths with diacritics
        print(ask_model(sys.argv[2] if len(sys.argv) > 2 else "") or "")
