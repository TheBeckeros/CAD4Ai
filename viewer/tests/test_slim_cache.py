"""setup/slim_cache.py takes only copies of generated data out of an installed version, and nothing without --do."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "setup"))
import slim_cache as S  # noqa: E402

S.CACHE = tempfile.mkdtemp()
KEEP = ("viewer/cadtools/core.py", "viewer/vendor/three.js", "benchmark/models/dum/dum.py", "benchmark/models/dum/history.md", "examples/plech/plech.py", ".claude-plugin/plugin.json", "viewer/tests/x.cad4ai/manifest.json")
GO = ("benchmark/models/dum/dum@V1.cad4ai/manifest.json", "benchmark/models/dum/dum@V1_sc/a.bin", "benchmark/models/dum/history/1/a.brep", "examples/plech/plech.cad4ai/manifest.json", ".claude/worktrees/lean/viewer/server.py")
for v in ("1.0.0", "1.1.0"):
    for f in KEEP + GO:
        p = os.path.join(S.CACHE, v, *f.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as h:
            h.write("x" * 100)
there = lambda v, f: os.path.isfile(os.path.join(S.CACHE, v, *f.split("/")))  # noqa: E731
assert S.main([]) == 0 and all(there(v, f) for v in ("1.0.0", "1.1.0") for f in KEEP + GO), "looking takes nothing away"
assert S.main(["--do", "9.9.9"]) == 1
assert S.main(["--do", "1.1.0"]) == 0
assert all(there("1.1.0", f) for f in KEEP) and not any(there("1.1.0", f) for f in GO) and all(there("1.0.0", f) for f in GO), "only the version that was named"
print("test_slim_cache: OK")
