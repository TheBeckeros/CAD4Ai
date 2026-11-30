"""All library families of cadtools, each built from its example code, laid out in a grid."""
import os, sys, re
sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
import cadquery as cq
from cadtools import std, famreg

# --- Layout ---
GAP = 40.0   # gap between parts [mm] 10..200
COLS = 7     # parts per row [-] 3..15
STUB = 10.0  # length of profiles, bars and rails [mm] 5..100

famreg.load()
built, failed = [], []
for fid in famreg._ORDER:
    f = famreg.FAMILIES[fid]
    if not f.example:
        failed.append((fid, "no example")); continue
    try:
        code, kw = f.example, {}
        if f.path.startswith("Konstruk") or fid == "HGR":     # long stock: a short stub of it
            short = re.sub(r"(\d+(?:\.\d+)?)(?!.*\d)", f"{STUB:g}", code)
            try:
                part = std.part(short)
                code = short
            except Exception:
                kw = {"L": STUB}
                part = std.part(code, **kw)
            bb = (part.val() if hasattr(part, "val") else part).BoundingBox()
            if max(bb.xlen, bb.ylen, bb.zlen) > 300:          # the length was elsewhere in the code
                part = std.part(f.example, L=STUB)
                code = f.example
        else:
            part = std.part(code)
        built.append((fid, code, part))
    except Exception as e:
        failed.append((fid, f"{type(e).__name__}: {e}"))

assy = cq.Assembly(name="KNIHOVNA")
x = y = 0.0
row_h = 0.0
for i, (fid, ex, s) in enumerate(built):
    shp = s.val() if hasattr(s, "val") else s
    bb = shp.BoundingBox()
    if i and i % COLS == 0:
        x, y, row_h = 0.0, y + row_h + GAP, 0.0
    loc = cq.Location(cq.Vector(x - bb.xmin, y - bb.ymin, -bb.zmin))
    name = (fid + "_" + "".join(c if c.isalnum() else "_" for c in ex))[:60]
    assy.add(s, name=name, loc=loc)
    x += bb.xlen + GAP
    row_h = max(row_h, bb.ylen)

std.apply_colors(assy)   # library body colours, painted faces, thread zones
for fid, err in failed:
    print("SKIP", fid, err)
print(len(built), "families built")
assy.export(os.path.join(os.path.dirname(os.path.abspath(__file__)), "knihovna.cad4ai"))
