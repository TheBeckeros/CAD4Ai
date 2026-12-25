"""Every counterpart tool of the library fits its part: cut the tool from a realistic body, put the part in with the same
`at`, and measure. One property over all families instead of an example per bug (audit 2026-12-25): the hole of rivets and
clevis pins was cut above the part, a counterbore ended 0.3 .. 1.1 mm under the head, square nuts got a hexagon pocket and a
bearing's shaft seat removed the core of the shaft. Also: place() works without `anchor` for every family.
Run: python tests/test_library_pairs.py [--full] (--full: first, middle and last size, about 2 minutes)"""
import os
import sys
import tempfile

os.environ.setdefault("CAD4AI_HOME", tempfile.mkdtemp(prefix="cad4ai-pairs-"))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
sys.path.insert(0, HERE)

SEATED = {"cbore", "csk"}      # the head must rest on the cut, not hang above it


def slab(w, z0, z1):
    import cadquery as cq
    return cq.Workplane("XY").box(w, w, z1 - z0, centered=(True, True, False)).translate((0, 0, z0))


def rod(d, z0, z1):
    import cadquery as cq
    return cq.Workplane("XY").circle(d / 2).extrude(z1 - z0).translate((0, 0, z0))


def host(fid, kind, d, bb):
    """The body the tool is meant for, in the part's own frame (None: not judged here)."""
    from cadtools.lib_screws import recess
    w = max(bb.xlen, bb.ylen) * 2 + 20
    if kind in ("clearance", "tap", "csk") and fid not in ("HGR", "HG"):
        return slab(w, -0.6 * float(d.get("L") or d.get("bm")), 0)
    if kind == "cbore":
        return slab(w, -0.6 * d["L"], recess(d)[1])
    if kind == "hole":
        return slab(w, -0.6 * d["L"], 0) if bb.zmin < -1 else slab(w, 0, d["L"])
    if fid in ("DIN 6885", "DIN 6888"):
        return slab(w, -20, d["t1"]) if kind == "shaft" else slab(w, d["t1"], d["t1"] + 20)
    if fid == "DIN 471":
        return rod(d["d"], -20, 20)
    if fid == "DIN 472":
        return rod(d["d"] + 30, -20, 20).cut(rod(d["d"], -21, 21))
    if fid == "DIN 6799":
        return rod(float(d["shaft"].split("..")[1]), -20, 20)
    if kind == "groove_shaft":
        return rod(d["d1"] + 1.56 * d["d2"], -20, 20)
    if kind == "groove_face":
        return None                  # an O-ring is squeezed there: the overlap is meant
    if kind == "housing":
        return slab(w, 0, d.get("b") or d["b1"])
    if kind == "shaft_seat":
        return rod((d["d"] + d["D"]) / 2, 0, d["B"])
    if kind == "housing_seat":
        return slab(w, 0, d["B"])
    if kind.startswith("pocket"):
        return slab(w, -3, d["m"] + 3)
    return None


def job(a):
    code, kind = a
    import cadquery as cq
    from cadtools import famreg, std
    fam, d = famreg.lookup(code)
    part = std.part(code)
    d = famreg.lookup(code)[1]
    p = cq.Compound.makeCompound([s for v in part.vals() for s in v.Solids()])
    h = host(fam.id, kind, d, p.BoundingBox())
    if h is None:
        return None
    t = std.tool(code, kind)
    v0 = h.val().Volume()
    h = h.cut(t).val()
    if v0 - h.Volume() < 1e-3:
        return f"{code} {kind}: the tool removes nothing from the body the part goes into"
    if kind == "shaft_seat" and not h.isInside(cq.Vector(0, 0, d["B"] / 2)):
        return f"{code} {kind}: the core of the shaft is cut away"

    def over(dz=0.0):
        return p.moved(cq.Location(cq.Vector(0, 0, dz))).intersect(h).Volume()
    ov = over()
    if kind == "clearance" and d.get("csk"):
        return None                  # the head needs the csk tool
    if kind == "tap":
        import math
        ring = math.pi / 4 * (d["d"] ** 2 - d["tap"] ** 2) * d["L"] * 1.1 if d.get("tap") else None
        head = d.get("csk")
        return f"{code} tap: overlap {ov:.1f}, more than a thread" if ring and not head and ov > ring else None
    if ov > max(0.05, 1e-4 * p.Volume()):
        return f"{code} {kind}: the part overlaps its own counterpart by {ov:.2f} mm3"
    if kind in SEATED and over(-0.3) < 1e-3:
        return f"{code} {kind}: nothing under the head within 0.3 mm"
    return None


def main():
    from cadtools import famreg, parts
    full = "--full" in sys.argv
    bad, jobs = [], []
    for f in famreg.tree():
        codes = [c for c in f["codes"] if c]
        pick = [f["example"]] + ([codes[0], codes[len(codes) // 2], codes[-1]] if full and codes and not f["path"].startswith("Lo") else [])
        try:
            an = {k: v for k, v in parts.anchors(f["example"]).items() if k != "axis"}
            parts.place(dummy(), code=f["example"])       # the anchor alone: no part is built here
        except Exception as e:  # noqa: BLE001
            bad.append(f"{f['example']}: place() without an anchor fails ({e}); anchors {list(an)}")
        jobs += [(c, k) for c in dict.fromkeys(pick) for k in f["tools"]]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(min(8, max(1, (os.cpu_count() or 2) - 2))) as ex:
        bad += [r for r in ex.map(job, jobs, chunksize=3) if r]
    # the sunk head of a joint and of place / cut with anchor="flush"
    import cadquery as cq
    for size in ("M4", "M8", "M16"):
        plate = slab(80, 0, 40)
        j = parts.bolt_joint(size, grip=40, at=(0, 0, 40), recess=True)
        body, screw = j.cut(plate, "cbore").val(), j.parts["SCREW"][1].val()
        s2 = parts.place(f"ISO 4762 {size}x50", at=(0, 0, 40), anchor="flush").val()
        b2 = parts.cut(plate, f"ISO 4762 {size}x50", "cbore", at=(0, 0, 40), anchor="flush").val()
        for what, s, b in (("bolt_joint(recess=True)", screw, body), ("anchor='flush'", s2, b2)):
            if s.BoundingBox().zmax > 40 + 1e-6:
                bad.append(f"{size} {what}: the head stands {s.BoundingBox().zmax - 40:.2f} mm above the face")
            if s.intersect(b).Volume() > 0.05 or s.moved(cq.Location(cq.Vector(0, 0, -0.3))).intersect(b).Volume() < 1e-3:
                bad.append(f"{size} {what}: the head does not rest on the counterbore's floor")
    if bad:
        print("FAIL\n  " + "\n  ".join(bad))
        sys.exit(1)
    print(f"OK {len(jobs)} counterpart cuts fit their part")


def dummy():
    import cadquery as cq
    return cq.Workplane().box(1, 1, 1)


if __name__ == "__main__":
    main()
