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


@contextlib.contextmanager
def redirect(root, out):
    root, out = os.path.abspath(root), os.path.abspath(out)
    files = {}  # real target -> preview file
    keys = {}   # normcased real target -> real target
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
        return q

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
        for p in [p for p, q in files.items() if not os.path.isfile(q)]:
            del files[p]
