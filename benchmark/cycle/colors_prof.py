"""Where does apply_colors spend its time on frezka, and how many assembly nodes share one shape object?"""
import os, sys, time
MODEL = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                      "benchmark", "frezka-project", "model"))
sys.path.insert(0, MODEL)
os.chdir(MODEL)
src = open(os.path.join(MODEL, "frezka.py"), encoding="utf-8").read()
src = src.replace("HERE = os.path.dirname(os.path.abspath(__file__))", f"HERE = {MODEL!r}")
src = src.split("apply_colors(B.assy)\n")[0]          # build only, no export
g = {"__name__": "frezka_prof", "__file__": os.path.join(MODEL, "frezka.py")}
t = time.perf_counter(); exec(compile(src, "frezka.py", "exec"), g); print("build", round(time.perf_counter() - t, 1))
assy = g["B"].assy
import cadquery as cq
from cadtools import famreg, screws
nodes = [n for _, n in assy.traverse() if n.obj is not None]
objs = {id(n.obj) for n in nodes}
print("nodes with a shape", len(nodes), "unique shape objects", len(objs))
T = {"sig": 0.0, "thread_faces": 0.0, "addSubshape": 0.0}
orig_tf, orig_sig, orig_add = screws.thread_faces, famreg._sig, cq.Assembly.addSubshape
def timed(name, fn):
    def w(*a, **k):
        t0 = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            T[name] += time.perf_counter() - t0
    return w
screws.thread_faces = timed("thread_faces", orig_tf)
famreg._sig = timed("sig", orig_sig)
cq.Assembly.addSubshape = timed("addSubshape", orig_add)
t = time.perf_counter(); n = famreg.apply_colors(assy); tot = time.perf_counter() - t
print("apply_colors", round(tot, 1), "s, subshapes", n, {k: round(v, 1) for k, v in T.items()})
