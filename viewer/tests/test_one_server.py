"""One viewer server per port: a second one on a taken port must fail to bind (on Windows both listened and answered in
turns). Run: python tests/test_one_server.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server as S  # noqa: E402

for first in ("127.0.0.1", "0.0.0.0"):
    a = S.ViewerServer((first, 0), S.Handler)
    port = a.server_address[1]
    try:
        S.ViewerServer((first, port), S.Handler).server_close()
        raise SystemExit(f"two servers listen on {first}:{port}")
    except OSError:
        pass
    a.server_close()
    S.ViewerServer((first, port), S.Handler).server_close()   # and the port is free again at once (restart after an update)
print("test_one_server: ok")
