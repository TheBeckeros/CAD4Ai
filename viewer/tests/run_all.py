"""Run every tests/test_*.py (script style: each file runs itself) and tests/*.test.js|mjs; one line per file.
    python tests/run_all.py [-j N] [name-filter ...]
Exit code 1 when any file fails. Output of failing files is shown."""
import glob
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(path):
    if path.endswith(".py"):
        cmd = [sys.executable, "-B", path]
    else:
        node = shutil.which("node")
        if not node:
            return path, None, 0.0, "node not installed"
        cmd = [node, path]
    t = time.time()
    env = dict(os.environ, CAD4AI_NO_RESPAWN="1")   # a server a test starts never leaves a successor behind
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                       env=env)
    return path, p.returncode, time.time() - t, (p.stdout + p.stderr)[-1500:]


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    jobs = 3
    if "-j" in args:
        i = args.index("-j")
        jobs = int(args[i + 1])
        del args[i:i + 2]
    files = sorted(glob.glob(os.path.join(HERE, "test_*.py")) + glob.glob(os.path.join(HERE, "*.test.*js")))
    if args:
        files = [f for f in files if any(a in os.path.basename(f) for a in args)]
    bad, failed, t0 = 0, [], time.time()
    with ThreadPoolExecutor(jobs) as ex:
        for path, rc, dt, out in ex.map(run, files):
            name = os.path.basename(path)
            if rc is None:
                print(f"SKIP {name}: {out}")
            elif rc == 0:
                print(f"ok   {name} ({dt:.0f} s)")
            else:
                bad += 1
                failed.append(name)
                print(f"FAIL {name} ({dt:.0f} s)\n{out}")
    print("ALL OK" if not bad else f"{bad} file(s) failed")
    try:   # the run is kept in the solution memory (cadtools/cases.py): which files failed, how long it took
        sys.path.insert(0, ROOT)
        from cadtools import cases
        cases.measure("run_all" + (":" + ",".join(args) if args else ""),
                      f"{len(files) - bad} ok, {bad} failed" + (": " + ", ".join(failed) if failed else ""),
                      {"failed": failed, "seconds": round(time.time() - t0), "files": len(files)})
    except Exception:  # noqa: BLE001
        pass
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
