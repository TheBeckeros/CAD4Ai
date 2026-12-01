"""Stable copy of the CAD4Ai helpers for model scripts: ~/.CAD4Ai/lib (cadtools package + related.py).

The plugin itself lives in a versioned folder (…/plugins/cache/CAD4Ai/CAD4Ai/<version>/) that changes with
every update, so a model script must never point there. Scripts use
    sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
and this module keeps that copy in sync with the running plugin (called by the CLI, the hooks and the
viewer server; a cheap size/mtime comparison when nothing changed).
"""
import os
import shutil

SRC = os.path.dirname(os.path.abspath(__file__))
VIEWER = os.path.dirname(SRC)
APP_HOME = os.environ.get("CAD4AI_HOME") or os.path.join(os.path.expanduser("~"), ".CAD4Ai")
LIB = os.path.join(APP_HOME, "lib")


def _files():
    """All .py files of the cadtools package, sub-packages included (e.g. cadtools/strojtab/full)."""
    out = []
    for root, dirs, files in os.walk(SRC):
        dirs[:] = [d for d in dirs if not d.startswith((".", "__"))]
        rel = os.path.relpath(root, SRC)
        for f in files:
            if f.endswith((".py", ".md")):
                out.append((os.path.join(root, f), os.path.normpath(os.path.join(LIB, "cadtools", rel, f))))
    out.append((os.path.join(VIEWER, "related.py"), os.path.join(LIB, "related.py")))
    return out


def sync():
    """Copy changed files; returns the number copied. Never raises."""
    if os.path.abspath(SRC).lower().startswith(os.path.abspath(LIB).lower()):
        return 0  # running from the copy itself
    n = 0
    try:
        os.makedirs(os.path.join(LIB, "cadtools"), exist_ok=True)
        for src, dst in _files():
            try:
                a = os.stat(src)
                b = os.stat(dst) if os.path.exists(dst) else None
                if b is None or a.st_size != b.st_size or a.st_mtime_ns != b.st_mtime_ns:   # copy2 keeps the exact mtime
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    tmp = dst + ".tmp"
                    shutil.copy2(src, tmp)
                    os.replace(tmp, dst)
                    n += 1
            except OSError:
                continue
        n += _prune(LIB, {os.path.normcase(os.path.abspath(dst)) for _, dst in _files()})
        src_file = os.path.join(LIB, "SOURCE")   # the copy refreshes itself from here (cadtools/__init__.py)
        try:
            with open(src_file, encoding="utf-8") as f:
                same = f.read().strip() == SRC
        except OSError:
            same = False
        if not same:
            with open(src_file, "w", encoding="utf-8") as f:
                f.write(SRC)
        readme = os.path.join(LIB, "README.txt")
        if not os.path.exists(readme):
            with open(readme, "w", encoding="utf-8") as f:
                f.write("Copy of the CAD4Ai helpers (cadtools) for model scripts; kept in sync by the plugin.\n"
                        "Do not edit here - changes are overwritten.\n")
    except OSError:
        pass
    return n


def _prune(lib, managed):
    """Delete .py / .md files of the copy that the plugin no longer has (a removed module must not stay importable)."""
    n = 0
    root = os.path.join(lib, "cadtools")
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if not x.startswith((".", "__"))]
        for f in files:
            p = os.path.join(d, f)
            if f.endswith((".py", ".md")) and os.path.normcase(os.path.abspath(p)) not in managed:
                try:
                    os.remove(p)
                    n += 1
                except OSError:
                    pass
    return n


def import_lines():
    return 'import os, sys; sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))'
