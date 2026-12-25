"""Server: system info, hook log, retro rows, plugin update / actions, app folder cleanup.

Split out of server.py; server.py re-exports every name, so `server.X` still works."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assist  # noqa: E402,F401
import canvas as CV  # noqa: E402,F401
import project as PROJ  # noqa: E402,F401
from srv_base import APP_ROOT, HERE, is_model, model_stat, open_model  # noqa: E402,F401


def system_info():
    import platform
    info = {"python": sys.version.split()[0], "platform": platform.platform(), "cpus": os.cpu_count(),
            "app_folder": APP_ROOT, "app_home": assist.APP_HOME}
    from importlib import metadata   # not by importing them: every page asks at its start, and the import held the server for 4 s
    for key, package in (("cadquery", "cadquery"), ("ocp", "cadquery-ocp")):
        try:
            info[key] = metadata.version(package)
        except metadata.PackageNotFoundError:   # installed another way (conda): looked for without importing
            from importlib.util import find_spec
            info[key] = "?" if find_spec({"ocp": "OCP"}.get(key, key)) else None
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
