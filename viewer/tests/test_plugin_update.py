"""python viewer/tests/test_plugin_update.py : self-check of the Settings "update plugin" action."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # viewer/
import server as S  # noqa: E402

calls = []
code = {"v": 0}


def fake_run(cmd, **kw):
    calls.append(cmd[1:])
    return SimpleNamespace(returncode=code["v"], stdout=f"out {cmd[2]}\n", stderr="")


S.subprocess.run = fake_run
S.shutil.which = lambda name: "claude"
BOTH = [["plugin", "marketplace", "update", "CAD4Ai"], ["plugin", "update", "CAD4Ai@CAD4Ai"]]

r = S.plugin_action({"action": "update"}, True)
assert r["ok"] and calls == BOTH and "out marketplace" in r["output"] and "out update" in r["output"], r

calls.clear()  # a tablet on the LAN (or a foreign page) must not run anything
r = S.plugin_action({"action": "update"}, False)
assert not r["ok"] and not calls, r

calls.clear()  # a failing first command stops the second
code["v"] = 1
r = S.plugin_action({"action": "update"}, True)
assert not r["ok"] and len(calls) == 1 and "out marketplace" in r["error"], r

calls.clear()  # no claude CLI on this computer
S.shutil.which = lambda name: None
S.os.path.isfile = lambda p: False
r = S.plugin_action({"action": "update"}, True)
assert not r["ok"] and not calls and "claude" in r["error"], r
print("test_plugin_update: ok")
