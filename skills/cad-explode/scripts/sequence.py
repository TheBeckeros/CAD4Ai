"""Check a technician's disassembly sequence and write <model>.explode.json (large assemblies).

  sequence.py <model.cad4ai | model.step> <sequence.json> [--out <model>.explode.json]

`plan` (explode.py) removes single parts until it is stuck; on a big machine that takes days and is too strict
(a part must leave the whole assembly). Here the model writes the sequence a technician would follow, by units,
and every move is checked:
  - a part / unit is free along d when it can travel until it clears every part it touches now, without cutting
    into a part still in place (B-rep booleans, bounding boxes first); after that it can be carried away freely;
  - a screw / nut only has to leave the parts it overlaps now (its thread); slot nuts / T-nuts slide in their slot;
  - cables and hoses never block;
  - a step that cannot be done is kept as "locked" with the part it hits; its parts count as removed afterwards
    (as if the design were fixed), so one fault does not lock everything behind it.

sequence.json:
{"base": "FRAME",
 "steps": [
  {"name": "Lift off the cover", "assemblyName": "Fit the cover", "parts": "^COVER$|^COVER_M4x8_",
   "dir": "auto" | "+Z" | "-X" | [0, 0, 1] | "along:X" (either way along X) | "along:-X",
   "unit": true (all parts together) | false (each part alone) | "(regex with one group = unit key)",
   "tool": "hex key 3", "note": "...", "assemblyNote": "torque 3 Nm"}]}
"auto" tries the part's own cylinder axes first (screws), then +Z, then the other axes. Parts of one step that
leave in different directions become one step per direction. Names = the part names of the STEP (viewer names).
"""
import argparse
import json
import math
import os
import re
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.normpath(os.path.join(HERE, "..", "..", "..", "viewer")), os.path.expanduser("~/.CAD4Ai/lib")):
    if os.path.isdir(os.path.join(p, "cadtools")):
        sys.path.insert(0, p)
        break
from cadtools import core  # noqa: E402

AX = {"+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0), "-Y": (0, -1, 0), "+Z": (0, 0, 1), "-Z": (0, 0, -1)}
ORDER = [(0, 0, 1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, -1)]
FLEX = re.compile(r"CABLE|HOSE|HADIC|KABEL|WIRE", re.I)
FAST = re.compile(r"(?:^|[^A-Za-z])M\d+(?:\.\d+)?(?:x[\d.]+)?(?:_\d+)?$|_M\d+x\d+_\d+$|_NUT_M\d+_\d+$")
SLIDE = re.compile(r"_SN_|TNUT|SLOT.?NUT", re.I)


def ovl(a, b, g=0.0):
    return not (a[3] < b[0] - g or b[3] < a[0] - g or a[4] < b[1] - g or b[4] < a[1] - g or a[5] < b[2] - g or b[5] < a[2] - g)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("sequence")
    ap.add_argument("--out")
    a = ap.parse_args()
    import cadquery as cq
    seq = json.load(open(a.sequence, encoding="utf-8"))
    model = core.load(a.step)
    shape = {i.name: cq.Shape.cast(i.shape) for i in model}
    owner = {i.name: i.owner for i in model}
    box = {i.name: list(core.bbox(i.shape, False)) for i in model}
    vol = {n: max(s.Volume(), 1e-6) for n, s in shape.items()}
    remaining = set(shape)
    pre = {}

    def preov(x, y):
        k = (x, y) if x < y else (y, x)
        if k not in pre:
            try:
                pre[k] = shape[x].intersect(shape[y]).Volume() if ovl(box[x], box[y]) else 0.0
            except Exception:  # noqa: BLE001
                pre[k] = 0.0
        return pre[k]

    def axes(n):
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.GeomAbs import GeomAbs_Cylinder
        out = []
        for f in shape[n].Faces():
            s = BRepAdaptor_Surface(f.wrapped)
            if s.GetType() == GeomAbs_Cylinder:
                d = s.Cylinder().Axis().Direction()
                v = (round(d.X(), 4), round(d.Y(), 4), round(d.Z(), 4))
                if not any(abs(abs(sum(x * y for x, y in zip(v, w))) - 1) < 1e-3 for w in out):
                    out.append(v)
        return out

    def free(parts, d):
        ub = [min(box[p][i] for p in parts) for i in range(3)] + [max(box[p][i + 3] for p in parts) for i in range(3)]
        others = [o for o in remaining if o not in parts and not FLEX.search(owner[o])]
        if len(parts) == 1 and FAST.search(owner[parts[0]]) and not SLIDE.search(owner[parts[0]]):
            touch = [o for o in others if ovl(box[parts[0]], box[o]) and preov(parts[0], o) > 1e-3]
        else:
            touch = [o for o in others if ovl(ub, box[o], 0.5) and any(ovl(box[p], box[o], 0.5) for p in parts)]
        proj = lambda b: (sum(d[i] * (b[i + 3] if d[i] > 0 else b[i]) for i in range(3)),  # noqa: E731
                          sum(d[i] * (b[i] if d[i] > 0 else b[i + 3]) for i in range(3)))
        far = max([proj(box[o])[0] - proj(ub)[1] for o in touch] + [0.0]) + 1.0
        sw = [min(ub[i], ub[i] + d[i] * far) for i in range(3)] + [max(ub[i + 3], ub[i + 3] + d[i] * far) for i in range(3)]
        cand = [o for o in others if ovl(sw, box[o])]
        size = [ub[i + 3] - ub[i] for i in range(3)]
        n = min(300, max(2, math.ceil(far / max(min(size) / 3, 0.3))))
        for k in range(1, n + 1):
            t = far * k / n
            for p in parts:
                mb = [box[p][i] + d[i % 3] * t for i in range(6)]
                mv = None
                for o in cand:
                    if ovl(mb, box[o]):
                        mv = mv or shape[p].moved(cq.Location(cq.Vector(*(c * t for c in d))))
                        try:
                            v = mv.intersect(shape[o]).Volume()
                        except Exception:  # noqa: BLE001
                            v = 0.0
                        if v > preov(p, o) + max(1e-3, 1e-4 * vol[p]):
                            return None, owner[o]
        return far, None

    def dirs_for(grp, spec):
        if isinstance(spec, list):
            n = math.sqrt(sum(c * c for c in spec)) or 1
            return [tuple(c / n for c in spec)]
        if isinstance(spec, str) and spec.upper() in AX:
            return [AX[spec.upper()]]
        if isinstance(spec, str) and spec.startswith("along:"):
            ax = spec.split(":")[1].upper()
            v = AX["+" + ax[-1]]
            return [tuple(-c for c in v)] if ax.startswith("-") else [v, tuple(-c for c in v)]
        ds = []
        if len({owner[p] for p in grp}) == 1:
            for x in axes(max(grp, key=lambda p: vol[p])):
                ds += [x, tuple(-c for c in x)]
        return ds + [d for d in ORDER if not any(abs(sum(x * y for x, y in zip(d, e)) - 1) < 1e-6 for e in ds)]

    steps, report = [], []
    for spec in seq["steps"]:
        rx = re.compile(spec["parts"])
        parts = sorted(n for n in remaining if rx.search(owner[n]))
        if not parts:
            report.append(f"EMPTY {spec['name']}")
            continue
        unit = spec.get("unit", False)
        if unit is True:
            groups = [parts]
        elif isinstance(unit, str):
            g = {}
            for p in parts:
                m = re.search(unit, owner[p])
                g.setdefault(m.group(1) if m else owner[p], []).append(p)
            groups = list(g.values())
        else:
            g = {}
            for p in parts:
                g.setdefault(owner[p], []).append(p)
            groups = list(g.values())
        dspec = spec.get("dir", "auto")
        if isinstance(dspec, str) and dspec.startswith("along:"):   # the one furthest out first (two carriages on one rail)
            ax = dspec.split(":")[1].upper()
            v = AX["+" + ax[-1]]
            sg = -1 if ax.startswith("-") else 1
            groups.sort(key=lambda gg: -sg * sum(v[i] * (box[gg[0]][i] + box[gg[0]][i + 3]) / 2 for i in range(3)))
        bydir = {}
        for grp in groups:
            got, hit = None, None
            dl = dirs_for(grp, dspec)
            for d in dl:
                far, h = free(grp, d)
                if far is not None:
                    got = (d, far)
                    break
                hit = hit or h
            key = ("ok", got[0]) if got else ("locked", dl[0])
            bydir.setdefault(key, []).append((grp, got[1] if got else 50.0, hit))
            if not got:
                report.append(f"LOCKED {spec['name']}: {owner[grp[0]]} hits {hit}")
            remaining.difference_update(grp)
        for (state, d), gs in bydir.items():
            ps = [p for grp, _, _ in gs for p in grp]
            size = max(max(box[p][i + 3] - box[p][i] for i in range(3)) for p in ps)
            st = {"name": spec["name"] if len(bydir) == 1 else f"{spec['name']} ({'XYZ'[[abs(c) for c in d].index(max(abs(c) for c in d))]})",
                  "parts": ps, "direction": [round(c, 4) for c in d], "distance": round(max(f for _, f, _ in gs) + max(0.3 * size, 8), 1)}
            for k in ("assemblyName", "tool", "note", "assemblyNote"):
                if spec.get(k):
                    st[k] = spec[k]
            if state == "locked":
                st["locked"] = True
                hits = sorted({h for _, _, h in gs if h})
                st["note"] = (st.get("note", "") + f" LOCKED: hits {', '.join(hits[:3])}").strip()
            steps.append(st)
    left = sorted({owner[p] for p in remaining} - {seq.get("base")})
    locked = sorted({owner[p] for s in steps if s.get("locked") for p in s["parts"]})
    out = {"base": seq.get("base"), "steps": steps, "locked": locked,
           "notes": [f"Checked step by step ({len(steps)} steps, {len(locked)} locked parts)."]
           + ([f"Not in any step: {', '.join(left[:20])}"] if left else [])}
    dst = a.out or os.path.splitext(a.step.rstrip("/\\"))[0] + ".explode.json"
    json.dump(out, open(dst, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps({"ok": True, "file": dst, "steps": len(steps), "locked": locked[:30], "report": report[:40],
                      "left": left[:40]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
