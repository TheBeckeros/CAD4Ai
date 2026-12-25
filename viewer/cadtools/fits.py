"""Which fits a made part needs, proposed from what sits on it: `cad4ai fits M.cad4ai [PART]`.

Bearings, dowel pins, shaft seals, keys and retaining rings of the model are known by their designation; the cylinder of a made part on the same
axis, of the same diameter and at the same place is their seat. The usual fit for that seat comes with its reason and its assumption (the inner
ring turns, normal load ...). Two made parts on one diameter are a question, not a guess: only their function says whether they slide or hold.
The drawing (drawing.py) writes proposals in brackets until parts.json "drawing": {"fits": {"30": "k6"}} settles them."""
import math

import numpy as np

from . import core, digest, scaffold, std

NEAR = 0.03      # [mm] same axis, same diameter


def _bearing(d):
    """(shaft, housing, assumption) for a rolling bearing with a turning inner ring under normal load."""
    roller = any(w in str(d.get("std", "")).lower() for w in ("roller", "needle", "tapered"))
    b = float(d["d"])
    shaft = "j6" if b < 18 else "k6" if b <= (40 if roller else 100) else "m6"
    return shaft, "H7", "inner ring turns, outer ring stands, normal load; for a turning outer ring (a wheel hub) shaft g6 and hub N7"


def _seats(code):
    """[(diameter, "shaft" | "bore", fit, why)] of a designation."""
    try:
        d = std.dims(code)
    except (ValueError, KeyError, TypeError):
        return [], None
    fam = str(d.get("family") or d.get("std") or "")
    if d.get("bearing") and d.get("d") and d.get("D"):
        s, h, why = _bearing(d)
        return [(float(d["d"]), "shaft", s, f"seat of bearing {code}: {why}"), (float(d["D"]), "bore", h, f"seat of bearing {code}: {why}")], d
    if fam.startswith(("DIN 3760", "ISO 6194")):
        return [(float(d["d"]), "shaft", "h11", f"shaft seal {code} runs here: ground without spiral marks, Ra 0.2 to 0.8"), (float(d["D"]), "bore", "H8", f"shaft seal {code} is pressed in")], d
    if fam.startswith("ISO 4379"):
        return [(float(d["d2"]), "bore", "H7", f"bush {code} is pressed in (outside s6 / r6)")], d
    if fam.startswith(("ISO 8734", "ISO 2338", "DIN 6325", "ISO 8735")):
        return [(float(d["d"]), "bore", "H7", f"dowel pin {code}: reamed together with the other part")], d
    return [], d


def _axis(shape, d):
    """(point, direction, from, to) of the round part with a cylinder of diameter d."""
    best = None
    for c in digest._cyl_features(shape):
        if best is None or abs(2 * c["r"] - d) < abs(2 * best["r"] - d):
            best = c
    if best is None:
        return None
    a, o = np.array(best["dir"]), np.array(best["foot"])
    V, _ = core.mesh(shape)
    t = V @ a
    return o, a, float(t.min()), float(t.max())


def _made(i):
    info = scaffold.known(i.owner, i.info)
    return (info.get("type") or "custom") == "custom" and not info.get("standard")


def seats(step):
    """{made part: [{d, kind, fit, why, by, dir, foot, t0, t1}]} and [open question]."""
    model = core.load(step)
    by = {}
    for i in model:
        by.setdefault(i.owner, []).append(i)
    made = {o: [(c, i) for i in v for c in digest._cyl_features(i.shape)] for o, v in by.items() if _made(v[0])}
    out, ask, on = {}, [], {}

    def put(o, c, **k):
        row = {"d": round(2 * c["r"], 3), "kind": "bore" if c["concave"] else "shaft", "dir": np.array(c["dir"]).tolist(), "foot": np.array(c["foot"]).tolist(), "t0": c["t0"], "t1": c["t1"], **k}
        if not any(abs(r["d"] - row["d"]) < 1e-6 and r["kind"] == row["kind"] and abs(r["t0"] - row["t0"]) < 1e-6 and r["fit"] == row["fit"] and np.allclose(r["foot"], row["foot"], atol=.01) for r in out.setdefault(o, [])):
            out[o].append(row)

    for o, v in by.items():
        code = str(scaffold.known(o, v[0].info).get("standard") or "")
        if not code or o in made:
            continue
        want, _ = _seats(code)
        for d, kind, fit, why in want:
            ends = [_axis(i.shape, d) for i in v]
            ends = [e for e in ends if e]
            if not ends:
                continue
            p, a = ends[0][:2]
            lo, hi = min(e[2] * np.sign(e[1] @ a) if e[1] @ a > 0 else -e[3] for e in ends), max(e[3] if e[1] @ a > 0 else -e[2] for e in ends)
            for m, cs in made.items():
                for c, _ in cs:
                    u = np.array(c["dir"])
                    if c["concave"] != (kind == "bore") or abs(2 * c["r"] - d) > NEAR or abs(u @ a) < .99999 or c["ang"] < math.pi:
                        continue
                    if np.linalg.norm(np.cross(np.array(c["foot"]) - p, a)) > NEAR:
                        continue
                    s = 1 if u @ a > 0 else -1
                    t = sorted((s * c["t0"], s * c["t1"]))
                    over = min(hi, t[1]) - max(lo, t[0])
                    if over > .3 * min(hi - lo, t[1] - t[0]):
                        put(m, c, fit=fit, why=why, by=o)
                        on.setdefault(m, set()).add(id(c))
    names = sorted(made)
    for i, m in enumerate(names):          # two made parts on one diameter
        for q in names[i + 1:]:
            hit = _pair(made[m], made[q])
            if hit:
                d, c1, c2 = hit
                key = _keyed(by, made, m, q)
                if key:
                    for o, c in ((m, c1), (q, c2)):
                        put(o, c, fit="H7" if c["concave"] else "k6", why=f"hub on a shaft with the key {key}: comes off for service", by=q if o == m else m)
                else:
                    ask.append(f"{m} and {q} on ⌀{d:g}: slides H7/g6, turns H7/f7, is held H7/k6, pressed H7/s6? Only its function says")
    return out, ask


def _pair(A, B):
    for c, _ in A:
        for e, _ in B:
            if c["concave"] == e["concave"] or abs(c["r"] - e["r"]) > NEAR / 2 or c["r"] < 1.5 or min(c["ang"], e["ang"]) < math.pi:
                continue
            u, w = np.array(c["dir"]), np.array(e["dir"])
            if abs(u @ w) < .99999 or np.linalg.norm(np.cross(np.array(c["foot"]) - np.array(e["foot"]), u)) > NEAR:
                continue
            s = 1 if u @ w > 0 else -1
            t = sorted((s * e["t0"], s * e["t1"]))
            if min(c["t1"], t[1]) - max(c["t0"], t[0]) > .3 * min(c["t1"] - c["t0"], t[1] - t[0]):
                return round(2 * c["r"], 3), c, e
    return None


def _keyed(by, made, m, q):
    """The key that sits in both parts."""
    box = lambda o: np.array([core.bbox(i.shape, False) for i in by[o]])  # noqa: E731
    for o, v in by.items():
        code = str(scaffold.known(o, v[0].info).get("standard") or "")
        if not code.startswith(("DIN 6885", "DIN 6888", "ISO 2491", "ISO 773")):
            continue
        k = box(o)[0]
        if all((np.maximum(box(x)[:, :3].min(0), k[:3]) - .05 < np.minimum(box(x)[:, 3:].max(0), k[3:]) + .05).all() for x in (m, q)):
            return code
    return None


def rules(step, part, lang="en"):
    """Notes that go with keys and retaining rings of the part: tolerances of a groove, not of a diameter."""
    model, out, cs = core.load(step), [], lang == "cs"
    num = lambda x: f"{x:.2f}".rstrip("0").rstrip(".").replace(".", "," if cs else ".")  # noqa: E731
    cyl = [c for i in model if i.owner == part or i.name == part for c in digest._cyl_features(i.shape)]
    for i in model if cyl else ():
        code = str(scaffold.known(i.owner, i.info).get("standard") or "")
        if not code.startswith(("DIN 6885", "DIN 471", "DIN 472")):
            continue
        k, d = np.array(core.bbox(i.shape, False)), std.dims(code)
        mid = (k[:3] + k[3:]) / 2
        for c in cyl:
            u = np.array(c["dir"])
            t, off = float(mid @ u), float(np.linalg.norm(np.cross(mid - np.array(c["foot"]), u)))
            if not c["t0"] - .1 < t < c["t1"] + .1:
                continue
            if code.startswith("DIN 6885"):          # the surface of the shaft, or of the bore, goes through the key
                if abs(c["r"] - off) < d["h"] / 2 and float(d["b"]) < 2 * c["r"]:
                    out.append(f"{'drážka pro' if cs else 'keyway for'} {code}: {'šířka' if cs else 'width'} {num(d['b'])} {'JS9' if c['concave'] else 'N9'}")
            else:                                    # the bottom of the groove: a short cylinder round the ring
                n, bore = float(d.get("d") or 0), code.startswith("DIN 472")
                if c["concave"] == bore and off < 1.2 + .06 * n and c["t1"] - c["t0"] < 1 + .12 * n and (0 < 2 * c["r"] - n if bore else 0 < n - 2 * c["r"]) and abs(2 * c["r"] - n) < 1 + .1 * n:
                    out.append(f"{'zápich pro' if cs else 'groove for'} {code}: {'šířka H13, průměr' if cs else 'width H13, diameter'} {num(2 * c['r'])} {('H11' if n <= 22 else 'H12') if bore else 'h10' if n <= 9 else 'h11' if n <= 22 else 'h12'}")
    return list(dict.fromkeys(out))


def report(step, part=None):
    s, ask = seats(step)
    rows = {m: [{"d": r["d"], "on": r["kind"], "fit": r["fit"], "by": r["by"], "why": r["why"]} for r in v] for m, v in sorted(s.items()) if part in (None, m)}
    if part:
        ask = [a for a in ask if part in a.split(" on ")[0].split(" and ")]
    groove = {m: r for m in ([part] if part else sorted({i.owner for i in core.load(step) if _made(i)})) if (r := rules(step, m))}
    return {"ok": True, "proposed": rows, "grooves": groove, "ask": ask}
