"""cadtools.insight stage 6: the renderer - ID picture maps pixels to solids exactly, colour and ID pictures share the
camera, crops of findings, the full scan with coverage. Skipped when VTK is missing. Run: python tests/test_insight_s6.py"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
# a machine without an offscreen context (a bare CI runner) cannot render: skip, not fail. The probe runs in its own
# process, because there VTK does not raise but crashes the interpreter (segmentation fault)
_PROBE = "import vtk; w = vtk.vtkRenderWindow(); w.SetOffScreenRendering(1); w.Render(); w.Finalize()"
try:
    _ok = subprocess.run([sys.executable, "-c", _PROBE], capture_output=True, timeout=120).returncode == 0
except Exception:  # noqa: BLE001
    _ok = False
if not _ok:
    print("SKIP: no offscreen VTK")
    sys.exit(0)
import numpy as np  # noqa: E402
from cadtools.insight import inspector, render  # noqa: E402
from test_insight_s1 import mk, zbox  # noqa: E402


def main(tmp):
    os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")
    m = mk(tmp, "r", [("BASE", zbox(400, 200, 0, 20)), ("LEFT", zbox(60, 60, 20, 200, -100)),
                      ("RIGHT", zbox(60, 60, 20, 120, 100)), ("NUT", zbox(6, 6, 20, 26, 0))])
    sc = render.Scene(m)
    lo, hi = sc.bbox(sc.names)
    cam = render.camera_for(lo, hi, (0, -1, 0))
    ids = sc.render(sc.names, cam, (400, 300), mode="id")
    k = sc.decode(ids)
    names = {sc.names[i - 1] for i in np.unique(k[k > 0])}
    assert {"BASE", "LEFT", "RIGHT"} <= names, names
    # pixel to solid: the projection of the centre of LEFT is LEFT
    c = np.asarray(cam["center"])
    r = np.cross(cam["up"], cam["dir"])
    p = np.array([-100, 0, 110]) - c
    x = int(300 / 2 / cam["half_h"] * np.dot(p, r) + 200)
    y = int(150 - 300 / 2 / cam["half_h"] * np.dot(p, cam["up"]))
    assert sc.names[k[y, x] - 1] == "LEFT", (x, y, k[y, x])
    col = sc.render(sc.names, cam, (400, 300))
    fg_col = (col.sum(axis=2) < 3 * 250).sum()
    fg_id = (k > 0).sum()
    assert abs(fg_col - fg_id) / fg_id < 0.08, (fg_col, fg_id)
    print("id / colour ok")

    out = render.crop(m, ["NUT"], os.path.join(tmp, "nut.png"), scene=sc)
    assert out and os.path.getsize(out) > 2000
    res = inspector.run(m, level=1)
    res["findings"].append({"id": "FX", "severity": 2, "parts": ["RIGHT"]})
    assert render.finding_crops(m, res, os.path.join(tmp, "crops"), scene=sc) >= 1
    print("crops ok")

    s = render.scan(m, os.path.join(tmp, "scan"), max_images=40)
    assert s["coverage"] == 1.0 and s["images"], (s["coverage"], s["unseen"])
    js = json.load(open(os.path.join(tmp, "scan", "scan.json"), encoding="utf-8"))
    assert any("NUT" in v for im in js["images"] for v in im["cells"].values()), "the small nut must be seen"
    print(f"scan ok: {len(s['images'])} images")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        main(t)
    print("OK")
