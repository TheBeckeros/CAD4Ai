"""Run a model script without touching its files: every write goes to a preview folder.

Used by the Parameters tab (preview, then save). Unlike sandbox.py (a header in a temporary copy, fresh
process) this patches the running process and undoes it afterwards, so it works in the warm runner, and it
also catches writes made inside libraries (xlsxwriter, ezdxf, matplotlib, pathlib).

CadQuery exports are always redirected; other writes only below the script's folder (temp files and caches
elsewhere stay where they are). `files` maps the real target to the preview file. Not caught: subprocesses.
"""
import builtins
import contextlib
import io
import os
import shutil

PATH_KW = ("path", "fileName", "fname")


_TRACE = []   # the open trace() lists; the audit hook (installed once, it cannot be removed) appends to them
_HOOKED = []


def _audit(event, args):
    if not _TRACE:
        return
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        mode = args[1] if len(args) > 1 and isinstance(args[1], str) else "r"
        if not any(c in mode for c in "wax+"):
            for t in _TRACE:
                t.add(os.path.abspath(os.fsdecode(args[0])))


@contextlib.contextmanager
def trace():
    """Every file the code inside reads: Python opens (audit hook) and CadQuery imports of STEP / BREP / DXF / SVG
    (read in C++, so patched). Modules are not in it (the caller takes them from sys.modules)."""
    import sys
    if not _HOOKED:
        sys.addaudithook(_audit)
        _HOOKED.append(True)
    seen = set()
    _TRACE.append(seen)
    undo = []
    with contextlib.suppress(ImportError):
        from cadquery import importers
        mods = [importers] + [m for m in (getattr(importers, n, None) for n in ("importers",)) if m]
        for mod in mods:
            for n in ("importStep", "importBrep", "importDXF", "importSvg", "importStepAssembly", "importBin"):
                f = mod.__dict__.get(n)
                if callable(f):
                    def g(*a, _f=f, **k):
                        p = a[0] if a else k.get("fileName") or k.get("path")
                        if isinstance(p, (str, bytes, os.PathLike)):
                            seen.add(os.path.abspath(os.fsdecode(p)))
                        return _f(*a, **k)
                    undo.append((mod, n, f))
                    setattr(mod, n, g)
    try:
        yield seen
    finally:
        for mod, n, f in undo:
            setattr(mod, n, f)
        _TRACE.remove(seen)


@contextlib.contextmanager
def redirect(root, out, script=None):
    from . import native

    root, out = os.path.abspath(root), os.path.abspath(out)
    files = {}  # real target -> preview file
    keys = {}   # normcased real target -> real target
    destinations = {}  # normcased preview path -> real target
    real_open, io_open, real_replace, real_rename = builtins.open, io.open, os.replace, os.rename

    def below(p, folder):
        return os.path.normcase(p).startswith(os.path.normcase(folder) + os.sep)

    def target(p):
        """Preview file for the real path p (registered); paths already in the preview stay."""
        p = os.path.abspath(p)
        if below(p, out):
            return p
        known = keys.get(os.path.normcase(p))
        if known:
            return files[known]
        rel = os.path.relpath(p, root) if below(p, root) else os.path.join("_outside", str(len(files)), os.path.basename(p))
        q = os.path.join(out, rel)
        os.makedirs(os.path.dirname(q), exist_ok=True)
        keys[os.path.normcase(p)], files[p] = p, q
        destinations[os.path.normcase(q)] = p
        return q

    def native_target(path):
        p = os.path.abspath(path)
        folder = native.folder_of(destinations.get(os.path.normcase(p), p))
        return target(folder), native._source(folder, script)

    def open_(file, mode="r", *a, **k):
        if isinstance(file, (str, bytes, os.PathLike)):
            p = os.path.abspath(os.fsdecode(file))
            if any(c in mode for c in "wax+"):
                if below(p, root) and "__pycache__" not in p:
                    q = target(p)
                    if ("a" in mode or "r" in mode) and not os.path.exists(q) and os.path.isfile(p):
                        shutil.copyfile(p, q)
                    file = q
            else:  # a script reading back what it wrote gets the new content
                known = keys.get(os.path.normcase(p))
                if known and os.path.exists(files[known]):
                    file = files[known]
        return io_open(file, mode, *a, **k)

    def moving(f):
        def g(src, dst, *a, **k):
            s, d = os.path.abspath(os.fsdecode(src)), os.path.abspath(os.fsdecode(dst))
            known = keys.get(os.path.normcase(s))
            if known:
                src = files.pop(known)
                del keys[os.path.normcase(known)]
            if below(d, root):
                dst = target(d)
                return real_replace(src, dst)
            return f(src, dst, *a, **k)
        return g

    undo = []

    def patch(obj, name, new):
        undo.append((obj, name, obj.__dict__[name]))
        setattr(obj, name, new)

    def exporting(f, at):
        """f writes to its argument number `at` (or a path keyword)."""
        def g(*a, **k):
            a = list(a)
            if len(a) > at:
                a[at] = target(os.fsdecode(a[at]))
            for kw in PATH_KW:
                if kw in k:
                    k[kw] = target(os.fsdecode(k[kw]))
            return f(*a, **k)
        return g

    try:
        patch(native, "_PREVIEW_DEST", native_target)
        patch(builtins, "open", open_)
        patch(io, "open", open_)
        patch(os, "replace", moving(real_replace))
        patch(os, "rename", moving(real_rename))
        with contextlib.suppress(ImportError):
            import cadquery as cq
            from cadquery import exporters
            import cadquery.occ_impl.exporters as occ_exporters
            export = exporting(occ_exporters.export, 1)
            patch(exporters, "export", export)
            patch(occ_exporters, "export", export)
            for cls, names in ((cq.Assembly, ("save", "export")), (cq.Shape, ("exportStep", "exportStl", "exportBrep")),
                               (cq.Workplane, ("export",))):
                for n in names:
                    if n in cls.__dict__:
                        patch(cls, n, exporting(cls.__dict__[n], 1))
        yield files
    finally:
        for obj, name, old in reversed(undo):
            setattr(obj, name, old)
        # redirected targets that were never written are not part of the preview
        for p in [p for p, q in files.items() if not os.path.isfile(q) and not native.is_native(q)]:
            del files[p]
