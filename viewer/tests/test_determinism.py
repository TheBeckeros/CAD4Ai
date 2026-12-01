"""python viewer/tests/test_determinism.py : the same part built in two processes has the same shape hash.
CadQuery's `or` / `and` / subtract selectors worked through set(), so `edges("|X or |Y").chamfer()` came out with other
surface parameters in every process (cadtools/__init__.py _ordered_selectors keeps the order of the input list)."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/ (the tests live in viewer/tests/)
CODE = """
import hashlib, io, sys
sys.path.insert(0, sys.argv[1])
import cadquery as cq
from cadtools import std
from OCP.BRepTools import BRepTools
from OCP.TopTools import TopTools_FormatVersion
b = io.BytesIO()
for code in ("DIN 6885 A 8x7x40", "DIN 6885 A 10x8x56"):
    s = std.part(code)
    v = s.val() if hasattr(s, "val") else s
    BRepTools.Write_s(v.wrapped, b, False, False, TopTools_FormatVersion.TopTools_FormatVersion_VERSION_1)
w = cq.Workplane("XY").box(20, 20, 10).edges("|X or |Y").chamfer(1.0)
BRepTools.Write_s(w.val().wrapped, b, False, False, TopTools_FormatVersion.TopTools_FormatVersion_VERSION_1)
print(hashlib.sha1(b.getvalue()).hexdigest())
"""
hashes = {subprocess.run([sys.executable, "-B", "-c", CODE, HERE], capture_output=True, text=True, encoding="utf-8").stdout.strip()
          for _ in range(3)}
assert len(hashes) == 1 and "" not in hashes, hashes
print("test_determinism ok")
