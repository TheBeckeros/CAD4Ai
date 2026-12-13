"""What rolling energy chains cost in SolidCraft, headless: A = chains ride on their carrier (as in 3.7.1), B = every
link rolls (3.8.0). Same model, fresh copies, fresh design files.

    python benchmark/sc_chains/bench.py [MODEL.cad4ai] [--out DIR]

MODEL defaults to the milling machine of benchmark/frezka-project; its .motion.json and .parts.json are copied with it.
Prints one table and writes DIR/bench.json (DIR defaults to <temp>/cad4ai-sc-chains). Needs SolidCraft installed."""
import argparse
import json
import os
import shutil
import statistics as st
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "viewer"))
from cadtools.sc import bridge, client, motion, writer  # noqa: E402

ROLL = motion._chain_rows
DRIVE = "G_SIDE_L"   # a prismatic joint that drives a chain; --drive for another model
EDITS = ["BEAM_R", "CHX_LINK05_R", "G_BEAM"]   # parts moved 1 mm one at a time; --edit for another model


def setup(src, out, tag):
    d = os.path.join(out, tag)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    base = os.path.splitext(src)[0]
    for f in (src, base + ".motion.json", base + ".parts.json"):
        if os.path.exists(f):
            (shutil.copytree if os.path.isdir(f) else shutil.copy)(f, os.path.join(d, os.path.basename(f)))
    return os.path.join(d, os.path.basename(src))


def timed(f, *a):
    t = time.time()
    r = f(*a)
    return r, time.time() - t


def nudge(m, name, d):
    """Move one part by d mm in Z in the stored model: an edit of that part, as the next export would bring it."""
    p = os.path.join(m, "manifest.json")
    with open(p, encoding="utf8") as f:
        M = json.load(f)
    next(i for i in M["instances"] if i["name"] == name)["m"][2][3] += d
    with open(p, "w", encoding="utf8") as f:
        json.dump(M, f, ensure_ascii=False)


def run(src, out, tag, roll, drive, edits):
    motion._chain_rows = ROLL if roll else (lambda *a: [])
    try:
        m = setup(src, out, tag)
        res = {}
        r, res["write_parts, first [s]"] = timed(writer.write_parts, m)
        res["files (chunks)"] = len(r["chunks"])
        res["joints, helpers too"] = sum(j["kind"] != "pin" for j in r["joints"])
        res["motion links"] = sum(len(j.get("links") or []) + bool(j.get("link")) for j in r["joints"])
        path = bridge.design_path(m)
        _, res["first conversion [s]"] = timed(bridge._create, r, path)
        res["design file [MB]"] = os.path.getsize(path) / 1e6
        opens = []
        for _ in range(2):
            with client.Client(headless=True, allow=[r["folder"]]) as c:
                opens.append(timed(c.tool, "open", {"path": path})[1])
        res["open the design [s]"] = min(opens)
        with client.Client(headless=True, allow=[r["folder"]]) as c:
            c.tool("open", {"path": path})
            t = time.time()
            bridge._reconcile(c, writer.write_parts(m))
            res["sync, nothing changed [s]"] = time.time() - t
            for part in edits:
                nudge(m, part, 1.0)
                t = time.time()
                done = bridge._reconcile(c, writer.write_parts(m))
                res[f"sync, {part} edited [s]"] = time.time() - t
                assert "joints" not in done, f"an edit of {part} remade the joints"
                nudge(m, part, -1.0)
                bridge._reconcile(c, writer.write_parts(m))
            f = os.path.splitext(m)[0] + ".motion.json"
            with open(f) as fh:
                d = json.load(fh)
            j = next(j for j in d["joints"] if j["name"] == drive)
            j["max"] = float(j.get("max", 0)) - 1   # the motion changed: every joint is made again
            with open(f, "w") as fh:
                json.dump(d, fh)
            t = time.time()
            done = bridge._reconcile(c, writer.write_parts(m))
            res["sync, motion changed [s]"] = time.time() - t
            assert not done.get("problems"), done
            lo, hi = float(j.get("min", -100)), float(j.get("max", 100))
            steps = [timed(c.call, "joint.drive", {"joint": drive, "value": lo + (hi - lo) * k / 20, "quiet": True})[1] * 1000
                     for k in range(21)]
            res["joint.drive step, headless [ms]"] = st.median(steps)
            c.call("joint.drive", {"joint": drive, "value": 0, "quiet": True})
            _, res["save [s]"] = timed(c.call, "file.save", {"path": path})
        return {k: round(v, 1) if isinstance(v, float) else v for k, v in res.items()}
    finally:
        motion._chain_rows = ROLL


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model", nargs="?", default=os.path.join(ROOT, "benchmark", "frezka-project", "model", "frezka.cad4ai"))
    ap.add_argument("--out", default=os.path.join(tempfile.gettempdir(), "cad4ai-sc-chains"))
    ap.add_argument("--drive", default=DRIVE)
    ap.add_argument("--edit", nargs="*", default=EDITS)
    a = ap.parse_args()
    src = os.path.abspath(a.model)
    if not os.path.isfile(os.path.join(src, "manifest.json")):
        sys.exit(f"no model at {src}: the milling machine is not in git, build it first "
                 "(python benchmark/frezka-project/model/frezka.py) or give a .cad4ai folder")
    res = {"A rigid": run(src, a.out, "A", False, a.drive, a.edit), "B rolling": run(src, a.out, "B", True, a.drive, a.edit)}
    print(f"{'':40s}{'A rigid':>11s}{'B rolling':>11s}")
    for k in res["A rigid"]:
        print(f"{k:40s}{res['A rigid'][k]:>11}{res['B rolling'][k]:>11}")
    with open(os.path.join(a.out, "bench.json"), "w") as f:
        json.dump(res, f, indent=1)
    print(f"designs for drag.py: {os.path.join(a.out, 'A')} and {os.path.join(a.out, 'B')}")


if __name__ == "__main__":
    main()
