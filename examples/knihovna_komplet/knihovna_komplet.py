"""Every part family of the CAD4Ai library (built-in, motors / inserts, own families) plus its shape variants.
Families come from the registry, so a new family appears by itself. Each category is one sub-assembly."""
import json
import os
import re
import sys

import cadquery as cq

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
from cadtools import famreg, std, parts, userlib  # noqa: E402
from cadtools.strojtab import light as st  # noqa: E402

# --- Layout ---
GAP = 25.0        # gap between parts [mm] 10..200
ROW_W = 1200.0    # longest row of one category [mm] 400..4000
BLOCK_GAP = 120.0 # gap between categories [mm] 40..500
# --- Stock ---
STOCK_L = 150.0   # length of profiles and bars [mm] 20..1000

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "knihovna_komplet"

# shape variants beyond the one example of each family
VARIANTS = {
    "DIN 6885": ["DIN 6885 B 8x7x40", "DIN 6885 C 8x7x40"],
    "DIN 3760": ["DIN 3760 AS 20x35x7"],
    "ISO 15 deep groove": ["6204", "6204-2Z", "6004", "6304", "61804", "61904", "608"],
    "ISO 15 angular contact": ["7305 B"],
    "ISO 15 self-aligning": ["2205"],
    "ISO 104 thrust ball": ["51205"],
    "ISO 15 cylindrical roller": ["NJ 206", "N 206"],
    "ISO 355 tapered roller": ["30305", "32205"],
    "GEAR": ["GEAR m2 z30 b20 d12 beta15"],
    "HGR": ["HGR20T"],
    "HG": ["HGH20HA", "HGL25CA", "HGW25CC", "HGW25CA", "HGW25CB", "HGW25HC"],
    "ECHAIN": ["ECHAIN 40x28 P33 END F", "ECHAIN 40x28 P33 END M"],
}
NO_FAMILY = ["insert M3"] + [f"{n} x48" for n in std.NEMA] + [f"{p} x{STOCK_L:g}" for p in std.PROFILE]
TABLE_PROFILES = ["IPE 100", "UPN 100", "L 50x5", "JEKL 40x20x2", "TR 38x2"]

items, failed = [], []   # (category path, label, code, part)


def add(path, label, code, build=None, **kw):
    try:
        p = build() if build else std.part(code, **kw)
        s = p.val() if hasattr(p, "val") else p
        if hasattr(p, "vals") and len(p.vals()) > 1:
            s = cq.Compound.makeCompound(p.vals())
        if not s.isValid():
            raise ValueError("invalid solid")
        items.append((path, label, code, s))
    except Exception as e:
        failed.append((label, code, f"{type(e).__name__}: {e}"))


famreg.load()
for fid in famreg._ORDER:
    f = famreg.FAMILIES[fid]
    for code in [f.example] + VARIANTS.get(fid, []):
        kw = {"L": STOCK_L} if f.path.startswith("Konstruk") or fid == "HGR" else {}
        if kw:
            code = re.sub(r"x(1000|1500|2000|500)$", "", code)
        hit, _ = famreg.lookup(code, kw)
        if hit is not f:
            failed.append((fid, code, f"code selects {hit.id if hit else None}"))
            continue
        add(f.path, fid, code, **kw)
for code in NO_FAMILY:
    add("Ostatní/Bez rodiny", "", code)
for code in TABLE_PROFILES:
    add("Ostatní/Profily ze strojních tabulek", "ST", code, lambda c=code: st.profile_bar(c, STOCK_L))
for fam in userlib.families():
    add("Vlastní rodiny", "OWN", fam["example"])

# --- shelves: one block per category, tallest parts last ---
assy = cq.Assembly(name=NAME)
meta, used, y = {}, set(), 0.0
for top in dict.fromkeys(i[0].split("/")[0] for i in items):
    sub, x, row_h = cq.Assembly(name=re.sub(r"\s+", "_", top)), 0.0, 0.0
    group = sorted((i for i in items if i[0].split("/")[0] == top), key=lambda i: i[3].BoundingBox().ylen)
    for path, label, code, s in group:
        bb = s.BoundingBox()
        if x and x + bb.xlen > ROW_W:
            x, y, row_h = 0.0, y + row_h + GAP, 0.0
        name = re.sub(r"[^\w.\-]+", "_", code if code.startswith(label) else f"{label}_{code}")
        while name in used:
            name += "_b"
        used.add(name)
        sub.add(s, name=name, loc=cq.Location(cq.Vector(x - bb.xmin, y - bb.ymin, -bb.zmin)))
        fam, _ = famreg.lookup(code)
        kind = fam.ptype if fam else "electrical" if code.startswith("NEMA") else "purchased"
        meta[name] = {"subassembly": path, "standard": code, "type": kind}
        x, row_h = x + bb.xlen + GAP, max(row_h, bb.ylen)
    assy.add(sub)
    y += row_h + BLOCK_GAP

std.apply_colors(assy)
pj = os.path.join(HERE, NAME + ".parts.json")
with open(pj, "w", encoding="utf-8") as fh:
    json.dump({"layout": "catalog", "parts": meta}, fh, ensure_ascii=False, indent=1)
for f in failed:
    print("FAILED", *f)
have = {i[1] for i in items}
missing = [f for f in famreg._ORDER if f not in have]
print(f"{len(items)} parts, {len(famreg._ORDER) - len(missing)}/{len(famreg._ORDER)} families, missing: {missing}")
assy.export(os.path.join(HERE, NAME + ".cad4ai"))
