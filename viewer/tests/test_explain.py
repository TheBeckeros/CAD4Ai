"""python viewer/tests/test_explain.py : the cause lines of the after report (cadtools/explain.py)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # viewer/
from cadtools import explain  # noqa: E402


def part(name, x, size=(10.0, 10.0, 10.0)):
    return {"name": name, "size": list(size), "min": [x, 0.0, 0.0], "max": [x + size[0], size[1], size[2]]}


prev = {"parts": [part("A", 0.0), part("B", 50.0), part("C", 80.0)], "params": {"X_POS": 500.0, "L": 20.0}}
new = {"parts": [part("A", 40.0), part("B", 50.0), part("C", 80.0, (10.0, 10.0, 12.0)), part("D", 5.0)],
       "params": {"X_POS": 640.0, "L": 20.0}}
ch = explain.changed_parts(prev, new)
assert ch == {"A": "moved [40.0, 0.0, 0.0]", "C": "resized [10.0, 10.0, 10.0] -> [10.0, 10.0, 12.0]", "D": "new"}, ch

coll = {"collisions": [{"a": "A", "b": "B"}, {"a": "B", "b": "C"}, {"a": "B", "b": "B2"}],
        "short_engagement": [{"screw": "D", "part": "B", "engaged_mm": 1.0, "need_mm": 5.0}]}
out = "\n".join(explain.lines(prev, new, "x.cad4ai", coll))
assert "cause: parameters X_POS 500 -> 640;" in out and "3 parts changed" in out, out
assert "COLLISION A x B: A moved [40.0, 0.0, 0.0], B did not change -> look at the change of A" in out, out
assert "COLLISION B x C: C resized" in out and "look at the change of C" in out, out
assert "COLLISION B x B2: neither part changed: the problem was there before this change" in out, out
assert "SHORT SCREW D in B: D new, B did not change -> look at the change of D" in out, out
assert explain.lines(prev, new, "x.cad4ai", {"collisions": [], "short_engagement": []}) == []   # nothing reported
assert explain.lines(None, new, "x.cad4ai", coll) == []                                         # no previous version
print("test_explain ok")
