"""Variants share one <name>.parts.json, so "pieces" may differ per variant: an int, a list of allowed counts or
{variant label: count} are all declarations the inspector accepts (self-enhance #69).
Run: python tests/test_pieces_variants.py"""
import os
import sys
import tempfile

os.environ.setdefault("CAD4AI_HOME", tempfile.mkdtemp(prefix="cad4ai-pieces-"))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)
from cadtools.insight import inspector  # noqa: E402


def facts(n):
    sol = {f"P#{k}": {"owner": "P", "bbox": [[k * 10, 0, 0], [k * 10 + 5, 5, 5]], "volume": 125, "com": [k * 10 + 2.5, 2.5, 2.5]}
           for k in range(n)}
    return {"solids": sol, "edges": []}


bad = []
for decl, n, ok in ((3, 3, True), (2, 3, False), ([2, 3], 3, True), ([2, 4], 3, False),
                    ({"V1-vnejsi": 2, "V2-vnitrni": 3}, 3, True), ({"V1-vnejsi": 2}, 3, False), (None, 3, False)):
    info = {"P": {"pieces": decl}} if decl is not None else {}
    found = inspector.fragments(facts(n), info, [])
    if bool(found) == ok:
        bad.append(f"pieces={decl!r} with {n} solids: {'a finding' if found else 'no finding'}")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK pieces per variant")
