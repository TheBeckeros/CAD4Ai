"""Start or reuse this project's local CAD4Ai viewer."""
import json, socket, subprocess, sys, time, urllib.request
from pathlib import Path

data = Path.cwd() / ".CAD4Ai-Codex"
server = Path(__file__).resolve().parent / "viewer" / "server.py"
args = []
if sys.argv[1:]:
    model = Path(sys.argv[1]).resolve(strict=True)
    args = ["--open", str(model)]

def matches(url):
    try:
        with urllib.request.urlopen(url + "api/ping", timeout=1) as r:
            return Path(json.load(r)["data"]) == data
    except (OSError, ValueError, KeyError):
        return False

for port in range(18766, 18866):
    url = f"http://127.0.0.1:{port}/"
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            if not matches(url):
                continue
    subprocess.run([sys.executable, "-B", str(server), "--port", str(port),
                    "--data", str(data), "--detach", *args], check=True)
    for _ in range(50):
        if matches(url):
            print(url)
            sys.exit(0)
        time.sleep(.2)
    raise SystemExit("Viewer did not respond")
raise SystemExit("No available CAD4Ai port")
