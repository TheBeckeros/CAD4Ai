"""A real mouse drag in a test window of SolidCraft of its own (never the person's window): how long a frame takes
while a joint is dragged. Run bench.py first, then

    python benchmark/sc_chains/drag.py <DIR>/A <DIR>/B [--joint G_SIDE_L] [--part G_SIDE_L] [--mm 250]

The window runs with its own settings folder (<temp>/cad4ai-sc-drag; selection mode Parts, as in the person's app)
and frame profiling on; it is closed at the end. Every pose the window shows is counted (control.joint_pose): the
median time between two is the frame time. A headless joint.drive time says nothing about this."""
import argparse
import glob
import json
import os
import re
import socket
import statistics as st
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "viewer"))
PORT = 19555
HOME = os.path.join(tempfile.gettempdir(), "cad4ai-sc-drag")
EXE = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "SolidCraft", "solidcraft.exe")


class Ctl:
    """SolidCraft's control channel (--control PORT): one JSON line per request."""

    def __init__(self):
        tok = open(os.path.join(HOME, "local", "SolidCraft", "control", f"{PORT}.token")).read().strip()
        self.s = socket.create_connection(("127.0.0.1", PORT))
        self.f, self.n, self.tok = self.s.makefile("r", encoding="utf8"), 0, tok
        self.raw("auth", {"token": tok})

    def raw(self, method, params=None):
        self.n += 1
        self.s.sendall((json.dumps({"id": self.n, "method": method, "params": params or {}, "token": self.tok}) + "\n").encode())
        while True:
            r = json.loads(self.f.readline())
            if r.get("id") == self.n:
                return r

    def __call__(self, method, **p):
        r = self.raw(method, p)
        if not r.get("ok"):
            raise RuntimeError(f"{method}: {str(r)[:300]}")
        return r["result"]

    def cmd(self, command, **p):
        return self("engine.execute", command=command, params=p)


def start():
    """The test window, with settings of its own: selection mode Parts like the person's app."""
    roam = os.path.join(HOME, "roam", "SolidCraft", "data")
    os.makedirs(roam, exist_ok=True)
    ron = os.path.join(roam, "app.ron")
    own = os.path.join(os.environ.get("APPDATA", ""), "SolidCraft", "data", "app.ron")
    if not os.path.exists(ron) and os.path.exists(own):
        with open(own, encoding="utf8") as f:
            text = f.read()
        with open(ron, "w", encoding="utf8") as f:
            f.write(re.sub(r'pick_mode\\":\\"\w+\\"', r'pick_mode\\":\\"parts\\"', text))
    for t in glob.glob(os.path.join(HOME, "local", "SolidCraft", "control", "*")):
        os.remove(t)
    env = {**os.environ, "LOCALAPPDATA": os.path.join(HOME, "local"), "APPDATA": os.path.join(HOME, "roam"),
           "SOLIDCRAFT_PROFILE_FRAMES": "1"}
    p = subprocess.Popen([EXE, "--new-instance", "--control", str(PORT)], env=env, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    for _ in range(120):
        if os.path.exists(os.path.join(HOME, "local", "SolidCraft", "control", f"{PORT}.token")):
            time.sleep(3)
            return p
        time.sleep(0.5)
    p.kill()
    raise RuntimeError("the test window did not open its control channel")


def value(c, joint):
    js = c.cmd("joint.list", moving_only=True, quiet=True)["joints"]
    return next(j for j in js if j["name"] == joint)["values"][0]["value"]


def drag(c, joint, a, b, steps=60):
    """Drag from world point a to b; (frames shown, median ms between two, max ms)."""
    (x0, y0), (x1, y1) = [q[:2] for q in c("ui.worldToScreen", points=[a, b])]
    v0 = value(c, joint)
    c("ui.move", x=x0, y=y0)
    time.sleep(0.6)
    t0 = time.time()
    c("ui.drag", x0=x0, y0=y0, x1=x1, y1=y1, steps=steps)
    seen = []
    while time.time() - t0 < 90:
        pose = c("control.joint_pose").get("pose")
        t = time.time() - t0
        if pose and (not seen or seen[-1][1] != pose["generation"]):
            seen.append((t, pose["generation"]))
        elif (not pose and seen) or (not seen and t > 25):
            break
        time.sleep(0.002)
    moved = abs(value(c, joint) - v0) > 1e-6
    if moved:
        c.cmd("edit.undo")
        time.sleep(0.5)
    gaps = [(q[0] - p[0]) / (q[1] - p[1]) * 1000 for p, q in zip(seen, seen[1:]) if q[1] > p[1]]
    return len(seen), (st.median(gaps) if gaps else None), (max(gaps) if gaps else None), moved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folders", nargs="+", help="model folders made by bench.py (A, B)")
    ap.add_argument("--joint", default="G_SIDE_L")
    ap.add_argument("--part", default="G_SIDE_L", help="a body of the dragged part, grabbed on its -Y face")
    ap.add_argument("--mm", type=float, default=250.0)
    a = ap.parse_args()
    from cadtools.sc import bridge, client
    os.environ.update(LOCALAPPDATA=os.path.join(HOME, "local"), APPDATA=os.path.join(HOME, "roam"),
                      CAD4AI_SC_CONNECT=f"127.0.0.1:{PORT}")
    p = start()
    try:
        c = Ctl()
        for d in a.folders:
            m = next(iter(glob.glob(os.path.join(os.path.abspath(d), "*.cad4ai"))))
            with client.Client(allow=[os.path.dirname(m)]) as k:
                k.tool("open", {"path": bridge.design_path(m), "new_tab": True})
            time.sleep(12)
            bb = next(b for b in c.cmd("inspect.measure")["bodies"] if b["name"] == a.part)["bbox"]
            A = [(bb["min"][0] + bb["max"][0]) / 2, bb["min"][1], (bb["min"][2] + bb["max"][2]) / 2]
            B = [A[0] + a.mm, A[1], A[2]]
            c.cmd("view.apply", camera={"target": [A[0] + a.mm / 2, A[1], A[2]], "yaw": -0.785, "pitch": 0.4, "distance": 2200})
            c.cmd("select.clear")
            time.sleep(3)
            drag(c, a.joint, A, B, 20)   # warm
            runs = [drag(c, a.joint, A, B) for _ in range(3)]
            if not all(r[3] for r in runs):
                print(f"{d}: the drag did not move {a.joint} (grabbed beside the part?)")
                continue
            print(f"{d}: frames {runs[0][0]}, median {st.median(r[1] for r in runs):.0f} ms a frame, "
                  f"worst {max(r[2] for r in runs):.0f} ms", flush=True)
    finally:
        p.kill()


if __name__ == "__main__":
    main()
