"""CAD4Ai helpers. Importing the package stays cheap (no CadQuery import): the STEP -> native export redirect
(native.install_redirect) is installed now when cadquery is already imported, else right after it finishes importing."""
import sys


def _safe_streams():
    """A model script prints through the console's code page (cp1250 on a Czech Windows): one character it cannot encode
    (a diameter sign in a check message) used to end the whole script with UnicodeEncodeError. Unencodable characters
    become '?' instead."""
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(errors="replace")
        except Exception:  # noqa: BLE001 - not a text stream (a test capture, a pipe object): leave it
            pass


_safe_streams()


def _ordered_selectors():
    """CadQuery's `or` / `and` / subtract selectors build their result through set(), whose order follows object
    addresses and changes between runs: a chamfer or fillet of `edges("|X or |Y")` then came out with other surface
    parameters every run (a new shape hash, so caches and the saved model saw a change that was not there). The
    same selection, in the order of the input list, makes a build repeatable."""
    try:
        import cadquery.selectors as S
        if getattr(S, "_cad4ai_ordered", False):
            return
        S.SumSelector.filterResults = lambda self, a, b: list(dict.fromkeys(a + b))
        S.SubtractSelector.filterResults = lambda self, a, b: [x for x in dict.fromkeys(a) if x not in set(b)]
        S.AndSelector.filterResults = lambda self, a, b: [x for x in dict.fromkeys(a) if x in set(b)]
        S._cad4ai_ordered = True
    except Exception:  # noqa: BLE001 - never break an import of the tools
        pass


def _install():
    import atexit
    from . import timeline
    if timeline._CUR is None and getattr(sys.modules.get("__main__"), "__file__", None):
        timeline.begin()   # a script in its own process; the warm ones begin with each script (runner.run)
        atexit.register(timeline.end)   # registered first, so it runs after the checks of expect()
    _ordered_selectors()
    from . import speed
    speed.install()
    try:
        from .insight import record
        record.install()   # notes the script line that adds each part (findings point at the place to fix)
    except Exception as e:  # noqa: BLE001 - never break an import of the tools
        print(f"CAD4Ai: part origin not recorded: {type(e).__name__}: {e}", file=sys.stderr)
    try:
        from . import native
        native.install_redirect()
    except Exception as e:  # noqa: BLE001 - never break an import of the tools
        print(f"CAD4Ai: export redirect not installed: {type(e).__name__}: {e}", file=sys.stderr)
    try:
        from . import live
        live.install_watch()
    except Exception as e:  # noqa: BLE001 - never break an import of the tools
        print(f"CAD4Ai: live view not installed: {type(e).__name__}: {e}", file=sys.stderr)


def _hook():
    import importlib.util

    class _Finder:   # sys.meta_path needs only find_spec; importlib.abc would cost ~190 ms on every import of cadtools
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


def _warm():
    """A model script built before runs in the warm process instead (warm.py); then this one ends here."""
    if "cadquery" in sys.modules or not getattr(sys.modules.get("__main__"), "__file__", None):
        return
    try:
        from . import warm
        warm.hand_over()
    except Exception:  # noqa: BLE001 - never break an import of the tools
        pass


_warm()


if "cadquery" in sys.modules:
    _install()
elif not any(type(f).__name__ == "_Finder" and getattr(f, "__module__", "") == __name__ for f in sys.meta_path):
    _hook()
