"""A slip of the finger in a table is found, whatever number it hits: the tables of the book (full/*) and of the part library
(lib_*) have a fingerprint each in lock_data.py. validate.py names a table whose numbers changed.

The physical checks of validate.py caught 54 % of random typos (audit 2026-12-25, 390 of them); a wrong 21 for 12 in a list of
flats breaks no series. The fingerprint says only "this changed since somebody looked", not "this is right".
After a wanted change, with the values read again from their source: python -m cadtools.strojtab.lock --accept"""
import hashlib
import importlib
import os

FULL = ("bearings bearings2 bolting circlips drives drives2 edges fasteners fasteners2 gears keys pins pins2 profiles seals shafts "
        "springs threads threads2").split()
LIBS = "lib_bearings lib_nuts lib_pins lib_profiles lib_screws lib_shaft lib_washers std".split()
SKIP = {"FIXES", "UNCERTAIN", "NOTES", "SERIES"}


def _numbers(o):
    return any(_numbers(x) for x in (list(o) + list(o.values()) if isinstance(o, dict) else o)) if isinstance(o, (dict, list, tuple)) \
        else isinstance(o, (int, float)) and not isinstance(o, bool)


def _text(o):
    if isinstance(o, dict):
        return "{" + ",".join(sorted(f"{_text(k)}:{_text(v)}" for k, v in o.items())) + "}"
    if isinstance(o, (list, tuple)):
        return "(" + ",".join(_text(x) for x in o) + ")"
    return f"{o:.10g}" if isinstance(o, (int, float)) and not isinstance(o, bool) else str(o)


def now():
    """{"module.TABLE": fingerprint} of every table of numbers."""
    out = {}
    for pkg, names in (("cadtools.strojtab.full.", FULL), ("cadtools.", LIBS)):
        for n in names:
            for k, v in vars(importlib.import_module(pkg + n)).items():
                if k[0] != "_" and k.isupper() and k not in SKIP and isinstance(v, (dict, list, tuple)) and _numbers(v):
                    out[f"{n}.{k}"] = hashlib.sha1(_text(v).encode()).hexdigest()[:10]
    return out


def changed():
    """Tables whose numbers are not the accepted ones (new and lost tables too)."""
    try:
        from .lock_data import LOCK
    except ImportError:
        return ["lock_data.py is missing"]
    is_ = now()
    return sorted(k for k in is_.keys() | LOCK.keys() if is_.get(k) != LOCK.get(k))


def accept():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lock_data.py")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write('"""Fingerprints of the accepted tables, written by lock.py --accept."""\nLOCK = {\n')
        f.writelines(f'    "{k}": "{v}",\n' for k, v in sorted(now().items()))
        f.write("}\n")
    return p


if __name__ == "__main__":
    import sys
    if "--accept" in sys.argv:
        print("changed tables:", ", ".join(changed()) or "none")
        print(accept())
    else:
        print("\n".join(changed()) or "tables unchanged")
