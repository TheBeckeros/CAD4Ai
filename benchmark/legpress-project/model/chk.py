"""Summary of cad4ai collide: real collisions grouped by (part prefixes)."""
import json, subprocess, sys, re
from collections import Counter
CLI = r"C:\Users\alber\Documents\CAD4Ai\viewer\cad4ai.py"
model = sys.argv[1] if len(sys.argv) > 1 else "legpress.cad4ai"
r = subprocess.run([sys.executable, CLI, "collide", model, "--limit", "0.5"], capture_output=True, text=True).stdout
d = json.loads(r)
rows = [x for x in d["collisions"] if x["kind"] == "COLLISION" and not x.get("thread")]
print("pairs", d["pairs_checked"], "parts", d["parts"], "real collisions", len(rows), "short", d.get("short_engagement_n"))
c = Counter()
ex = {}
for x in rows:
    k = (re.sub(r"_?\d+$", "", x["a"]), re.sub(r"_?\d+$", "", x["b"]))
    c[k] += 1
    ex.setdefault(k, x)
for k, n in c.most_common(40):
    x = ex[k]
    print(n, k, x["a"], x["b"], x["overlap_mm3"], x["at"])
others = Counter(x["kind"] for x in d["collisions"])
print(others)
for s in d.get("short_engagement", [])[:10]:
    print("SHORT", s)
