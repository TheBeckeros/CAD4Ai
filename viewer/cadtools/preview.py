"""Stage in-process Python project file operations and CadQuery exports for a preview.

Used by the Parameters tab (preview, then save). Unlike sandbox.py (a header in a temporary copy, fresh
process) this patches the running process and undoes it afterwards, so it works in the warm runner, and it
also catches writes made inside libraries (xlsxwriter, ezdxf, matplotlib, pathlib).

CadQuery exports are always redirected; other writes only below the script's folder (temp files and caches
elsewhere stay where they are). `files` maps the real target to the preview file. Deletions hide files
inside the preview. Only generated outputs can be published by Save. This is not a process sandbox.
"""
import builtins
import contextlib
import errno
import io
import os
import shutil
import stat

PATH_KW = ("path", "fileName", "fname", "out")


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
    from . import fsutil, native

    root, out = os.path.abspath(root), os.path.abspath(out)
    files = {}  # real target -> preview file
    keys = {}   # normcased real target -> real target
    destinations = {}  # normcased preview path -> real target
    hidden = set()
    dirs = {}
    io_open, real_os_open, real_lstat = io.open, os.open, os.lstat
    real_remove, real_mkdir, real_rmdir = os.remove, os.mkdir, os.rmdir
    real_rmtree, real_listdir = shutil.rmtree, os.listdir

    def below(p, folder):
        return os.path.normcase(p).startswith(os.path.normcase(folder) + os.sep)

    def project_path(p):
        key = os.path.normcase(p)
        return (key == os.path.normcase(root) or below(p, root)) and (
            key != os.path.normcase(out) and not below(p, out)
        )

    def hidden_path(key):
        return any(key == p or key.startswith(p + os.sep) for p in hidden)

    def exists(p):
        try:
            real_lstat(p)
        except (FileNotFoundError, NotADirectoryError):
            return False
        return True

    def shadow(p):
        return os.path.join(out, os.path.relpath(p, root))

    def reading(p):
        key = os.path.normcase(p)
        q = files.get(keys.get(key)) or dirs.get(key)
        if q and exists(q):
            return q
        return shadow(p) if project_path(p) and hidden_path(key) else p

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

    def forget(p):
        key = os.path.normcase(p)
        known = keys.pop(key, None)
        if known is not None:
            destinations.pop(os.path.normcase(files.pop(known)), None)
        if project_path(p):
            hidden.add(key)

    def writing(p, preserve=False, exclusive=False):
        src = reading(p)
        if exclusive and exists(src):
            raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), p)
        if os.path.isdir(src):
            raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), p)
        q = target(p)
        if preserve and src != q and exists(src):
            fsutil.atomic_copy(src, q)
        return q

    def redirected(p):
        return project_path(p) or os.path.normcase(p) in keys

    def native_target(path):
        p = os.path.abspath(path)
        folder = native.folder_of(destinations.get(os.path.normcase(p), p))
        return target(folder), native._source(folder, script)

    def open_(file, mode="r", *a, **k):
        if isinstance(file, (str, bytes, os.PathLike)):
            p = os.path.abspath(os.fsdecode(file))
            if any(c in mode for c in "wax+"):
                if redirected(p):
                    file = writing(p, preserve="a" in mode or "r" in mode, exclusive="x" in mode)
            else:  # a script reading back what it wrote gets the new content
                file = reading(p)
        return io_open(file, mode, *a, **k)

    def normalized(path, dir_fd=None):
        if dir_fd is not None and not os.path.isabs(path):
            try:
                parent = os.readlink(f"/proc/self/fd/{dir_fd}")
            except OSError as exc:
                raise ValueError("cannot resolve a relative directory descriptor in a parameter preview") from exc
            return os.path.abspath(os.path.join(parent, os.fsdecode(path)))
        return os.path.abspath(os.fsdecode(path))

    def os_open(path, flags, mode=0o777, *, dir_fd=None):
        p = normalized(path, dir_fd)
        if redirected(p) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            p = writing(p, preserve=not flags & os.O_TRUNC, exclusive=bool(flags & os.O_EXCL and flags & os.O_CREAT))
        else:
            p = reading(p)
        return real_os_open(p, flags, mode)

    def stating(f):
        def g(path, *a, **k):
            if path and isinstance(path, (str, bytes, os.PathLike)) and k.get("dir_fd") is None:
                path = reading(os.path.abspath(os.fsdecode(path)))
            return f(path, *a, **k)
        return g

    def marking(f):
        """chmod / utime: on the staged file; a file of the project itself keeps its mode and times."""
        def g(path, *a, **k):
            if isinstance(path, (str, bytes, os.PathLike)):
                p = normalized(path, k.pop("dir_fd", None))
                path = reading(p)
                if path == p and project_path(p) and exists(p):
                    return None
            return f(path, *a, **k)
        return g

    def copying(f):
        """_winapi.CopyFile2, which shutil.copy2 and copytree use on Windows: it opens no Python file."""
        def g(src, dst, *a, **k):
            s, d = normalized(src), normalized(dst)
            source = reading(s)
            return f(source, writing(d) if redirected(d) else d, *a, **k)
        return g

    def moving(f):
        def g(src, dst, *, src_dir_fd=None, dst_dir_fd=None):
            s, d = normalized(src, src_dir_fd), normalized(dst, dst_dir_fd)
            source = reading(s)
            managed = redirected(s) or redirected(d)
            if not managed:
                return f(source, d)
            if os.path.normcase(s) == os.path.normcase(d):
                real_lstat(source)
                return
            if f is os_rename and os.name == "nt" and exists(reading(d)):
                raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), d)
            if os.path.isdir(source):
                raise IsADirectoryError(errno.EISDIR, "directory moves are unavailable in a parameter preview", s)
            q = target(d)
            if source == s and not below(s, out):
                # The pristine source may be outside the project. Never give it to the real rename.
                fsutil.atomic_copy(source, q)
            else:
                f(source, q)
            forget(s)
        return g

    def remove(path, *, dir_fd=None):
        p = normalized(path, dir_fd)
        source = reading(p)
        if not project_path(p) or source != p:
            real_remove(source)
        elif stat.S_ISDIR(real_lstat(source).st_mode):
            raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), p)
        forget(p)

    def mkdir(path, mode=0o777, *, dir_fd=None):
        p = normalized(path, dir_fd)
        if not project_path(p):
            return real_mkdir(p, mode)
        if exists(reading(p)):
            raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), p)
        q = shadow(p)
        os.makedirs(os.path.dirname(q), exist_ok=True)
        real_mkdir(q, mode)
        dirs[os.path.normcase(p)] = q

    def rmdir(path, *, dir_fd=None):
        p = normalized(path, dir_fd)
        if not project_path(p):
            return real_rmdir(p)
        src = reading(p)
        names = {n for base in {src, shadow(p)} if exists(base) for n in real_listdir(base)}
        if any(exists(reading(os.path.join(p, n))) for n in names):
            raise OSError(errno.ENOTEMPTY, os.strerror(errno.ENOTEMPTY), p)
        if exists(shadow(p)):
            real_rmdir(shadow(p))
        elif not exists(src):
            real_lstat(src)
        hidden.add(os.path.normcase(p))

    def rmtree(path, *a, **k):
        p = normalized(path, k.pop("dir_fd", None))
        if not project_path(p):
            return real_rmtree(p, *a, **k)
        if os.path.normcase(p) == os.path.normcase(root):
            raise OSError("the preview cannot remove its project directory")
        src, q = reading(p), shadow(p)
        if not exists(src) or not os.path.isdir(src) or os.path.islink(src):
            # Call the library on a missing staged path to preserve its error handling.
            return real_rmtree(q, *a, **k)
        if exists(q):
            real_rmtree(q, *a, **k)
        for known in list(keys.values()):
            if below(known, p):
                forget(known)
        hidden.add(os.path.normcase(p))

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

    os_replace, os_rename = os.replace, os.rename
    try:
        patch(native, "_PREVIEW_DEST", native_target)
        patch(native, "write_step", exporting(native.write_step, 1))
        patch(builtins, "open", open_)
        patch(io, "open", open_)
        patch(os, "open", os_open)
        patch(os, "stat", stating(os.stat))
        patch(os, "lstat", stating(os.lstat))
        for name in ("exists", "lexists", "isfile", "isdir"):   # on Windows these ask the system, not os.stat
            patch(os.path, name, stating(getattr(os.path, name)))
        for name in ("listxattr", "getxattr"):   # Linux: shutil.copy2 and copystat read them
            if hasattr(os, name):
                patch(os, name, stating(getattr(os, name)))
        for name in ("chmod", "utime", "setxattr"):
            if hasattr(os, name):
                patch(os, name, marking(getattr(os, name)))
        if hasattr(shutil, "_winapi") and hasattr(shutil._winapi, "CopyFile2"):
            patch(shutil._winapi, "CopyFile2", copying(shutil._winapi.CopyFile2))
        patch(os, "replace", moving(os_replace))
        patch(os, "rename", moving(os_rename))
        patch(os, "remove", remove)
        patch(os, "unlink", remove)
        patch(os, "mkdir", mkdir)
        patch(os, "rmdir", rmdir)
        patch(shutil, "rmtree", rmtree)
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
