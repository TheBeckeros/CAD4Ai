"""One time line of a change, from `python model.py` to the picture: who took how long.

Every process on the way notes when it passed a point (epoch seconds of this PC): the starting Python, the warm process, each file
of the script that adds parts, the save, expect(), the server, the page, the hook. A build has an id (it goes to the warm process in the
environment, CAD4AI_TL); the page and the hook know only the saved model, so they are joined by the time of its manifest.

One JSON line per process and build in <home>/cache/timeline/<model>.jsonl, written when that process is done with it, so
noting a point costs microseconds. Off: CAD4AI_TIMELINE=0. Read it: python -B timeline.py MODEL [n]  (the last n builds)."""
import hashlib
import json
import os
import re
import sys
import time

MAX_KB = 400
_CUR = None     # the build of this process: {"id", "script", "ev": [[name, t]], "files": {file: s}, "model", "ms"}
_LAST = 0.0     # when the last part was added


def _on():
    return os.environ.get("CAD4AI_TIMELINE") != "0"


def _home():
    return os.environ.get("CAD4AI_HOME") or os.path.join(os.path.expanduser("~"), ".CAD4Ai")


def path_of(model):
    k = hashlib.sha1(os.path.normcase(os.path.abspath(model)).encode()).hexdigest()[:16]
    return os.path.join(_home(), "cache", "timeline", k + ".jsonl")


def write(model, row):
    """Add one line; never an error for the caller."""
    if not _on():
        return
    p = path_of(model)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if os.path.isfile(p) and os.path.getsize(p) > MAX_KB * 1000:
            with open(p, encoding="utf-8") as f:
                rows = f.readlines()
            with open(p, "w", encoding="utf-8") as f:
                f.writelines(rows[len(rows) // 2:])
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
    except OSError:
        pass


def process_start():
    """When this process was created (the start of Python itself, 50 to 150 ms, belongs to the wait)."""
    if os.name == "nt":
        try:
            import ctypes
            k, t = ctypes.windll.kernel32, [ctypes.c_uint64() for _ in range(4)]
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.GetProcessTimes.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_uint64)] * 4
            if k.GetProcessTimes(k.GetCurrentProcess(), *(ctypes.byref(x) for x in t)):
                return t[0].value / 1e7 - 11644473600
        except Exception:  # noqa: BLE001 - only a measurement
            pass
    return time.time()


def ticket():
    """What the starting process gives the warm one along: the id and the times so far."""
    return json.dumps({"id": os.urandom(5).hex(), "ev": [["python", process_start()], ["ask", time.time()]]})


def asks(script):
    """Names of the environment variables a script asks for itself (`change` builds it with those of the last time). Not the plugin's own,
    and never one that looks like a secret."""
    try:
        with open(script, encoding="utf-8") as f:
            names = re.findall(r"(?:environ(?:\.get\(|\[)|getenv\()\s*[\"'](\w+)[\"']", f.read())
    except (OSError, ValueError, TypeError):
        return []
    return [n for n in dict.fromkeys(names) if not n.startswith("CAD4AI_") and not re.search("KEY|TOKEN|SECRET|PASS|CREDENTIAL", n, re.I)
            and n not in ("HOME", "USERPROFILE", "TEMP", "TMP", "PATH", "APPDATA", "LOCALAPPDATA")]


def begin(script=None):
    """A build starts in this process."""
    global _CUR, _LAST
    if not _on():
        _CUR = None
        return
    try:
        t = json.loads(os.environ.get("CAD4AI_TL") or "")
        _CUR = {"id": t["id"], "ev": list(t["ev"]), "warm": True}
    except (ValueError, KeyError, TypeError):
        _CUR = {"id": os.urandom(5).hex(), "ev": [] if script else [["python", process_start()]], "warm": bool(script)}
    script = script or getattr(sys.modules.get("__main__"), "__file__", None)
    _CUR.update(files={}, model=None, aside=0, env={k: os.environ[k] for k in asks(script) if k in os.environ})
    _LAST = time.time()
    _CUR["ev"].append(["go", _LAST])


def mark(name):
    if _CUR is not None:
        _CUR["ev"].append([name, time.time()])


def helped():
    """A shape came from a helper process (aside.py)."""
    if _CUR is not None:
        _CUR["aside"] += 1


def part(chain):
    """A part was added (`chain`: the lines that called, innermost first): the time since the one before is booked on the script's file,
    not on the helper that adds for all of them."""
    global _LAST
    if _CUR is None or not chain:
        return
    t = time.time()
    names = [c.rsplit(":", 1)[0] for c in chain]
    f = next((n for n in names if n != names[0]), names[0])
    _CUR["files"][f] = _CUR["files"].get(f, 0.0) + t - _LAST
    _LAST = t


def saved(model):
    """The manifest is written: from now on the page can show it."""
    if _CUR is not None:
        try:
            _CUR.update(model=model, ms=os.stat(os.path.join(model, "manifest.json")).st_mtime * 1000)
        except OSError:
            return
        mark("saved")


def end():
    """The script has ended (its checks too): write the line."""
    global _CUR
    cur, _CUR = _CUR, None
    if cur and cur["model"]:
        cur["ev"].append(["end", time.time()])
        write(cur["model"], {"src": "build", "run": {"argv": sys.argv[1:], "env": cur["env"]}, "id": cur["id"], "ms": cur["ms"], "warm": cur["warm"], "aside": cur["aside"], "ev": cur["ev"],
                             "files": {k: round(v, 3) for k, v in cur["files"].items()}})


def read(model, n=5):
    """The last n builds: [{"id", "ms", "warm", "files", "ev": {point: seconds since the start}}]."""
    try:
        with open(path_of(model), encoding="utf-8") as f:
            rows = [json.loads(x) for x in f if x.strip()]
    except (OSError, ValueError):
        return []
    out = []
    for b in [r for r in rows if r["src"] == "build"][-n:]:
        ev = list(b["ev"])
        for r in rows:
            if r["src"] != "build" and abs(r["ms"] - b["ms"]) < 1:
                ev += [[f"{r['src']}.{k}", t] for k, t in r["ev"]]
        ev.sort(key=lambda e: e[1])
        t0, first = b["ev"][0][1], {}
        for k, t in ev:
            first.setdefault(k, round(t - t0, 3))
        out.append({"id": b["id"], "run": b.get("run"), "ms": b["ms"], "warm": b["warm"], "aside": b.get("aside", 0), "t0": t0, "files": b["files"], "ev": first})
    return out


def main(argv):
    for b in read(os.path.abspath(argv[0]), int(argv[1]) if len(argv) > 1 else 1):
        print(f"{time.strftime('%H:%M:%S', time.localtime(b['t0']))}  {'warm' if b['warm'] else 'own process'}")
        last = 0.0
        for k, t in b["ev"].items():
            print(f"  {t:8.3f} s  +{t - last:7.3f}  {k}")
            last = t
        print("  parts, by file: " + ", ".join(f"{k} {v:.2f}" for k, v in sorted(b["files"].items(), key=lambda x: -x[1])))


if __name__ == "__main__":
    main(sys.argv[1:])
