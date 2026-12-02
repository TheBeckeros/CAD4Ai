"""Every library family builds valid B-rep: its example and its first and last code (self-enhance method:check:invalid).

Invalid solids from the library (a thrust bearing 51105 among them) reached models and failed the export check
there; this catches a broken family at the source. A full sweep of all codes (1500+, ~6 min) passed on 2026-12-02.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cadtools import famreg, parts  # noqa: E402

t0 = time.time()
todo = {"51105": None}
for f in famreg.tree():
    codes = [c for c in f.get("codes") or [] if c]
    todo.update(dict.fromkeys(x for x in [f.get("example")] + codes[:1] + codes[-1:] if x))
bad, n = [], 0
for c in todo:
    try:
        w = parts.part(c)
    except Exception as e:  # noqa: BLE001
        bad.append(f"{c}: does not build ({type(e).__name__}: {str(e)[:80]})")
        continue
    for o in (w.vals() if hasattr(w, "vals") else [w]):
        n += 1
        if hasattr(o, "isValid") and not o.isValid():
            bad.append(f"{c}: invalid B-rep")
assert not bad, "\n".join(bad)
print(f"library valid: {n} solids from {len(todo)} codes ({time.time() - t0:.0f} s)")
print("OK")
