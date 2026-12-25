"""python serve.py MODEL PORT : the viewer's server on its own port and its own home (nothing of the person's is touched)."""
import os
import sys
import tempfile

if "cad4ai-speed" not in os.environ.get("CAD4AI_HOME", ""):   # measure.mjs brings a home of its own
    os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()
os.environ.update(CAD4AI_SC_SERVE="0", CAD4AI_NO_RESPAWN="1")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
import server as S  # noqa: E402

S.STATE["data"] = tempfile.mkdtemp()
S.PROJ.vendor([], offline=True)
S.STATE["vendor_ok"] = True
S.open_model(sys.argv[1])
srv = S.ViewerServer(("127.0.0.1", int(sys.argv[2])), S.Handler)
print("ready", flush=True)
srv.serve_forever()
