"""CAD4Ai helpers. Importing the package stays cheap (no CadQuery import): the STEP -> native export redirect
(native.install_redirect) is installed now when cadquery is already imported, else right after it finishes importing."""
import sys


def _install():
    try:
        from . import native
        native.install_redirect()
    except Exception as e:  # noqa: BLE001 - never break an import of the tools
        print(f"CAD4Ai: export redirect not installed: {type(e).__name__}: {e}", file=sys.stderr)


def _hook():
    import importlib.abc
    import importlib.util

    class _Finder(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path=None, target=None):
            if name != "cadquery":
                return None
            sys.meta_path.remove(self)
            spec = importlib.util.find_spec(name)
            ld = getattr(spec, "loader", None)
            if ld is None or not hasattr(ld, "exec_module"):
                return spec
            run = ld.exec_module

            def exec_module(module):
                run(module)
                _install()
            ld.exec_module = exec_module
            return spec
    sys.meta_path.insert(0, _Finder())


def _follow_source():
    """The copy in ~/.CAD4Ai/lib refreshes itself from the plugin that wrote it (lib/SOURCE) before any of its modules
    is imported, so an edit of the plugin reaches model scripts on their next run (no stale copy)."""
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(os.path.dirname(here), "SOURCE"), encoding="utf-8") as f:
            src = f.read().strip()
    except OSError:
        return
    if not src or os.path.normcase(os.path.abspath(src)) == os.path.normcase(here)             or not os.path.isfile(os.path.join(src, "install.py")):
        return
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_cad4ai_source_install", os.path.join(src, "install.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m.sync()
    except Exception:  # noqa: BLE001 - never break an import of the tools
        pass


_follow_source()


if "cadquery" in sys.modules:
    _install()
elif not any(type(f).__name__ == "_Finder" and getattr(f, "__module__", "") == __name__ for f in sys.meta_path):
    _hook()
