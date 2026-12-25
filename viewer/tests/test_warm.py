"""A script that was built before runs in the warm process (cadtools/warm.py, buildd.py) and nobody can tell: the same output, arguments,
folder, exit code and model; its first build, a script with workers and a busy process run on their own. And `where` finds the place
to change. Born from 15 s per change of a window in a house, 3 of them the import of CadQuery, 1 the reading of the store."""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
home, work = tempfile.mkdtemp(), tempfile.mkdtemp()
ENV = {**os.environ, "CAD4AI_HOME": home, "CAD4AI_WARM": "1", "CAD4AI_SC_SERVE": "0", "PYTHONIOENCODING": "utf-8"}
SRC = f'''import os, sys
sys.path.insert(0, {HERE!r})
import cadtools
import cadquery as cq
from lib_room import WINDOWS

# --- Room ---
WALL_T = 300  # tloušťka zdi [mm] 200..500

print("args", sys.argv[1:], "cwd", os.path.basename(os.getcwd()), "x", os.environ.get("X"), "pid", os.getpid())
print("to stderr", file=sys.stderr)
a = cq.Assembly(name="room")
for name, w in WINDOWS:
    a.add(cq.Workplane("XY").box(w, WALL_T, 50).edges("|Z").fillet(5), name=name)
if len(sys.argv) > 1 and sys.argv[1] == "fail":
    raise ValueError("Žluťoučký")
if len(sys.argv) > 1 and sys.argv[1] == "exit":
    sys.exit(7)
a.export(os.path.join(os.path.dirname(os.path.abspath(__file__)), "room.cad4ai"))
'''
LIB = 'WINDOWS = [\n    ("OKNO_POKOJ_B_JIH", 1200),\n    ("OKNO_KOUPELNA", 600),\n]\n'
script = os.path.join(work, "room.py")


def write(name, text):
    with open(os.path.join(work, name), "w", encoding="utf-8") as f:
        f.write(text)


def run(*args, script=script, cwd=work, **env):
    t = time.time()
    r = subprocess.run([sys.executable, "-B", script, *args], cwd=cwd, env={**ENV, **env}, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    pid = next((x.split()[-1] for x in r.stdout.splitlines() if " pid " in x), None)
    return r, pid, time.time() - t


def manifest():
    with open(os.path.join(work, "room.cad4ai", "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


info = os.path.join(home, "cache", "buildd.json")


def daemon():
    end = time.time() + 60
    while not os.path.exists(info):
        assert time.time() < end, "the warm process did not start"
        time.sleep(0.1)
    with open(info, encoding="utf-8") as f:
        return str(json.load(f)["pid"])


write("room.py", SRC)
write("lib_room.py", LIB)
try:
    r, pid, cold = run("a", "b c", X="1")
    assert r.returncode == 0, r.stderr
    first, out = manifest(), r.stdout.replace(pid, "PID")
    warm_pid = daemon()
    assert pid != warm_pid
    r, pid, t = run("a", "b c", X="1")
    assert pid == warm_pid, ("ran on its own", r.stdout, r.stderr)
    assert r.returncode == 0 and r.stdout.replace(pid, "PID") == out and "to stderr" in r.stderr, (r.stdout, out, r.stderr)
    again = manifest()
    assert again["shapes"].keys() == first["shapes"].keys() and again["source"] == first["source"]
    print(f"cold {cold:.1f} s, warm {t:.1f} s")

    write("lib_room.py", LIB.replace("1200", "1300"))      # a change in the script's own module is seen
    r, pid, _ = run()
    assert pid == warm_pid and manifest()["shapes"].keys() != first["shapes"].keys()
    r, pid, _ = run("exit")
    assert pid == warm_pid and r.returncode == 7
    r, pid, _ = run("fail")
    assert pid == warm_pid and r.returncode == 1 and "ValueError: Žluťoučký" in r.stderr and "room.py" in r.stderr, r.stderr
    r, pid, _ = run(X="2")
    assert "x 2" in r.stdout and pid == warm_pid
    r, pid, _ = run(CAD4AI_WARM="0")
    assert r.returncode == 0 and pid != warm_pid

    write("own.py", SRC.replace("import cadtools\n", "import cadtools\nimport multiprocessing\n"))   # brings workers: its own process
    for _ in range(2):
        r, pid, _ = run(script=os.path.join(work, "own.py"))
        assert r.returncode == 0 and pid != warm_pid, r.stderr

    # a caller that goes away takes its build along; the next one runs on its own and a new warm process comes
    write("long.py", "import sys\nsys.path.insert(0, %r)\nimport cadtools\nimport cadquery, time\nprint('go', flush=True)\ntime.sleep(60 if len(sys.argv) > 1 else 0)\n" % HERE)
    r, _, _ = run(script=os.path.join(work, "long.py"))
    assert r.returncode == 0, r.stderr
    p = subprocess.Popen([sys.executable, "-B", os.path.join(work, "long.py"), "x"], cwd=work, env=ENV, stdout=subprocess.PIPE)
    assert p.stdout.readline().strip() == b"go"
    r, pid, _ = run()                                       # busy
    assert r.returncode == 0 and pid not in (None, warm_pid)
    p.kill()
    p.wait()
    end = time.time() + 20
    while os.path.exists(info):
        with open(info, encoding="utf-8") as f:
            if str(json.load(f)["pid"]) != warm_pid:
                break
        assert time.time() < end, "the build of a caller that is gone goes on"
        time.sleep(0.1)
    r, pid, _ = run()
    assert r.returncode == 0
    print("warm: ok")

    # after a pause: none is there. The script starts one, waits for it and is built there (3.40)
    def kill(leave):
        pid = daemon()
        subprocess.run(["taskkill", "/F", "/PID", pid] if os.name == "nt" else ["kill", "-9", pid], capture_output=True)
        time.sleep(0.5)
        if not leave:
            os.remove(info)
        return pid
    kill(leave=False)
    r, pid, t = run()
    assert r.returncode == 0 and pid == daemon(), ("built on its own after a pause", r.stdout, r.stderr)
    print(f"after a pause {t:.1f} s")
    # the PC was switched off: the file still names the old process, which kept a new one from ever starting
    dead = kill(leave=True)
    r, pid, _ = run()
    assert r.returncode == 0 and pid == daemon() != dead, "a process that is gone still counts as the warm one"
    # one that does not come is not waited for longer than READY_S, and the script is built all the same
    kill(leave=False)
    with open(info + ".starting", "w", encoding="utf-8") as f:
        f.write(str(time.time() - 7))
    sys.path.insert(0, HERE)
    from cadtools import warm
    os.environ["CAD4AI_HOME"] = home
    noted = warm._run_file(script)
    with open(noted, encoding="utf-8") as f:
        before = f.read()
    r, pid, t = run()
    assert r.returncode == 0 and pid is not None and t < 20
    with open(noted, encoding="utf-8") as f:
        # (it noted 50 s on a loaded PC and the next build, too slow for the warm process by that, ran on its own as well)
        assert f.read() == before, "a build that waited in vain says how long builds take"

    # a prompt in the folder of a model that was built gets the process ready; elsewhere nothing starts
    def prompt(cwd):
        subprocess.run([sys.executable, "-B", os.path.join(HERE, "cc_hook.py"), "prompt"], env=ENV, capture_output=True, timeout=30,
                       input=json.dumps({"prompt": "zvětši okno", "session_id": "w", "cwd": cwd}).encode())
    daemon()
    time.sleep(1)
    old = kill(leave=False)
    if os.path.exists(info + ".starting"):
        os.remove(info + ".starting")
    prompt(tempfile.mkdtemp())
    time.sleep(1)
    assert not os.path.exists(info + ".starting"), "a warm process for a folder without a model"
    prompt(work)
    assert daemon() != old
    r, pid, _ = run()
    assert r.returncode == 0 and pid == daemon()
    print("after a pause: ok")

    # where: everyday words, without accents and endings
    os.environ["CAD4AI_HOME"] = home
    from cadtools import where
    m = os.path.join(work, "room.cad4ai")
    w = where.where(m, ["okna v pokoji b"])
    assert w["lines"][0]["at"] == "lib_room.py:2" and w["parts"][0]["names"] == ["OKNO_POKOJ_B_JIH"], w
    assert w["parts"][0]["at"].startswith("room.py:"), w
    w = where.where(m, ["tloušťka zeď"])
    assert [p["name"] for p in w["params"]] == ["WALL_T"], w
    assert where.where(m, ["xyzq"])["lines"] == [] and "nothing fits" in "\n".join(where.text(where.where(m, ["xyzq"])))
    print("where: ok")
finally:
    if os.path.exists(info):
        with open(info, encoding="utf-8") as f:
            d = json.load(f)["pid"]
        subprocess.run(["taskkill", "/F", "/PID", str(d)] if os.name == "nt" else ["kill", "-9", str(d)], capture_output=True)
print("OK")
