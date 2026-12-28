"""Studio photographs (cadtools/photo.py, trace.py): energy is kept, light falls where it should, a part shows in its colour, no other
program is started. Run: python tests/test_photo.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ["NUMBA_CACHE_DIR"] = os.path.expanduser("~/.CAD4Ai/cache/numba")   # compiled once, not per test run
sys.path.insert(0, HERE)


def main():
    import subprocess
    import cadquery as cq
    import numpy as np
    from cadtools import native, photo, trace
    from PIL import Image
    bad = []

    # a white closed room lit evenly returns the light it gets: a grey ball in a uniform sky shows albedo x sky
    n = 24
    th, ph = np.meshgrid(np.linspace(0, np.pi, n), np.linspace(0, 2 * np.pi, 2 * n), indexing="ij")
    P = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], -1).reshape(-1, 3)
    q = np.arange(n * 2 * n).reshape(n, -1)
    F = np.concatenate([np.stack([q[:-1, :-1], q[1:, :-1], q[1:, 1:]], -1).reshape(-1, 3), np.stack([q[:-1, :-1], q[1:, 1:], q[:-1, 1:]], -1).reshape(-1, 3)])
    lo, hi = P[F].min(1), P[F].max(1)
    order, box, ref = trace._build(lo, hi, (lo + hi) / 2, 4)
    T = P[F][order]
    V = np.concatenate([T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]], 1)
    cam = photo._camera(0.3, 0.2, np.zeros(3), P, 48, 36)
    dark = np.array([photo._light(0, np.zeros(3), 0, 50, 5, [1, 1], 0.0)])
    for name, row, want in (("matte", [.5, .5, .5, 1.0, 0, 0, 0, 0], .5), ("chrome", [1, 1, 1, .05, 1, 0, 0, 0], 1.0)):
        img, _, _ = trace._render(48, 36, 200, cam, box, ref, V, P[F][order].reshape(-1, 9), np.zeros(len(F), np.int64), np.zeros(len(F), np.int64),
                                  np.array([row], float), np.array([False]), dark, np.ones(3), -1, 0.0, 0)
        got = float(img[16:20, 22:26].mean() / 200)
        if abs(got - want) > .06:
            bad.append(f"{name} ball in a uniform sky: {got:.3f}, expected about {want}")

    before = len(trace._render.signatures), len(trace._build.signatures), len(trace._atrous.signatures)
    trace.warm()
    warm = len(trace._render.signatures), len(trace._build.signatures), len(trace._atrous.signatures)
    calls = []
    real = subprocess.run
    subprocess.run = lambda *a, **k: calls.append(a) or real(*a, **k)
    a = cq.Assembly(name="m")
    a.add(cq.Workplane("XY").box(40, 40, 20), name="RED", color=cq.Color(.8, .02, .02))
    a.add(cq.Workplane("XY").circle(8).extrude(30).translate((0, 0, 10)), name="PIN")
    p = os.path.join(tempfile.mkdtemp(), "m.cad4ai")
    native.save(a, p)
    r = photo.photo(p, size=160, samples=48, finish=["PIN=matte #1030c0"], noise=.2)
    subprocess.run = real
    im = np.asarray(Image.open(r["image"]).convert("RGB")).astype(int)
    if im.shape != (120, 160, 3):
        bad.append(f"picture size {im.shape}")
    red, blue = (im[..., 0] > im[..., 1] + 60), (im[..., 2] > im[..., 0] + 40)
    if red.sum() < 800 or blue.sum() < 100:
        bad.append(f"colours: {red.sum()} red, {blue.sum()} blue pixels")
    if im[:20].mean() < 90 or abs(im[:20, :20].mean() - im[:20, -20:].mean()) > 25:
        bad.append(f"backdrop is dark or uneven: {im[:20].mean():.0f}")
    if calls:
        bad.append(f"another program was started: {calls[0]}")
    if not photo.photo(p, size=160, samples=48, finish=["PIN=matte #1030c0"], noise=.2).get("cached"):
        bad.append("the same picture was made twice")
    for w, m, want in (("gloss #ff0000", "", "gloss"), (None, "S235", "metal"), (None, "ABS", "satin"), (None, "NBR 70", "rubber"), ("rubber", "S235", "rubber")):
        k = photo._finish(w, m, (.5, .5, .5), False)[0]
        if k != want:
            bad.append(f"finish of {w} / {m}: {k}")
    now = len(trace._render.signatures), len(trace._build.signatures), len(trace._atrous.signatures)
    if now != warm:
        bad.append(f"a photograph compiled again after warm(): {before} -> {warm} -> {now} variants")
    if bad:
        print("FAIL\n  " + "\n  ".join(bad))
        return 1
    print("OK", {k: r[k] for k in ("samples", "noise", "seconds")})
    return 0


def test_looks():
    """The same materials for the viewer's look Real: kinds of wood told apart, a finish wins over the material, bought parts are metal."""
    import json
    import cadquery as cq
    from cadtools import native, photo
    a = cq.Assembly()
    for k, n in enumerate(("BOARD", "PLY", "SHADE", "FOOT", "SCREW")):
        a.add(cq.Workplane().box(10, 10, 10).translate((20 * k, 0, 0)), name=n)
    d = tempfile.mkdtemp()
    m = native.save(a, os.path.join(d, "l.cad4ai"))
    with open(os.path.join(d, "l.parts.json"), "w", encoding="utf-8") as f:
        json.dump({"parts": {"BOARD": {"material": "dub"}, "PLY": {"material": "překližka"}, "SHADE": {"material": "S235", "finish": "gloss #c8442b"}, "FOOT": {"material": "sklo"},
                             "SCREW": {"type": "fastener", "standard": "ISO 4762 M5x10"}}}, f)
    r = photo.looks(m)
    assert [r[n]["wood"] for n in ("BOARD", "PLY", "SHADE")] == [1, 2, 0] and r["SHADE"]["metal"] == 0 and r["SHADE"]["rgb"][0] > 5 * r["SHADE"]["rgb"][2], r
    assert r["FOOT"]["glass"] and r["SCREW"]["metal"] == 1, r


if __name__ == "__main__":
    test_looks()
    sys.exit(main())
