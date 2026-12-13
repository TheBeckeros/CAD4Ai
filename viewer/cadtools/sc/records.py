"""Exact bodies in SolidCraft's own records, made once per shape.

SolidCraft's default STEP reader checks and heals every imported body each time a parts file is read: a freeform shell
took 219 s, and a linked design waits for it. Its second reader ("cadmpeg") turns a STEP into B-rep records, the
records are stored in the design, and a parts file that holds them loads without that check (2026-12-12, 0.62.0;
volumes of 306 house parts agreed to 1e-4). So every new shape goes through a hidden session once and its records are
kept by shape hash and SolidCraft version.

The reader leaves out faces of kinds it does not know (offset surfaces: the writer converts them first) and then only
says so in a warning, so a body is taken only when it is closed and has our volume; any other shape keeps its STEP."""
import json
import os
import zipfile

from .. import core, fsutil
from . import client

BATCH, SESSIONS = 40, 8   # 400 shapes: 2.6 s (4 sessions of 250: 8.5 s; an import gets slower as the design grows)


def _dir(version):
    return os.path.join(core.CACHE, "sc_rec", version or "0")


def version():
    """Version of the installed SolidCraft from its own file (no session started), or None."""
    cli = client.find_cli()
    if not cli:
        return None
    st = os.stat(cli)
    return f"{st.st_size:x}-{int(st.st_mtime):x}"


def forget(keys):
    """The STEP of these shapes was written anew: convert them again."""
    for k in keys:
        try:
            os.remove(os.path.join(_dir(version()), k + ".rec"))
        except OSError:
            pass


def _batch(jobs, out):
    """One hidden session: import `jobs` [(key, step file, volume)], save once, take the records out of the design."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp, client.Client(headless=True, allow=[tmp, os.path.dirname(jobs[0][1])]) as c:
        for key, step, _ in jobs:
            try:
                c.call("file.insert_step", {"path": step, "reader": "cadmpeg", "link": False, "name": key})
            except client.ScError:
                pass   # no feature for it: its STEP is used
        path = os.path.join(tmp, "r.sc")
        c.call("file.save", {"path": path, "cache": False})
        body = {b["name"]: b.get("volume_mm3") if b.get("closed") else None for b in c.call("inspect.measure")["bodies"]}
        with zipfile.ZipFile(path) as z:
            doc = json.loads(z.read("document.json"))
            feats = {f["name"]: f for f in doc["features"] if f["type"] == "import"}
            for key, _, vol in jobs:
                f = feats.get(key)
                got = [body.get(b) for b in f["body_names"]] if f else []
                good = bool(f and f.get("records_blob") and got and None not in got
                            and abs(sum(got) - vol) <= 1e-3 * max(1.0, abs(vol)))
                fsutil.atomic_write(os.path.join(out, key + ".rec"), z.read(f["records_blob"]) if good else b"")


def ensure(jobs):
    """{key: records bytes or None} for `jobs` [(key, step file, volume)]; None: use the STEP."""
    v = version()
    if not v:
        return {j[0]: None for j in jobs}
    out = _dir(v)
    os.makedirs(out, exist_ok=True)
    todo = [j for j in jobs if not os.path.isfile(os.path.join(out, j[0] + ".rec"))]
    parts = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    if parts:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(min(SESSIONS, len(parts))) as ex:
            for part, fut in [(p, ex.submit(_batch, p, out)) for p in parts]:
                try:
                    fut.result()
                except (client.ScError, OSError, ValueError, KeyError):
                    pass   # this batch keeps its STEP files now and is tried again at the next export
    res = {}
    for key, _, _ in jobs:
        try:
            with open(os.path.join(out, key + ".rec"), "rb") as f:
                res[key] = f.read() or None
        except OSError:
            res[key] = None
    return res
