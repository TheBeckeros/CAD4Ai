"""The hooks run on every tool call: they must stay cheap. `import cadtools` loads no heavy standard modules, and every hook
mode answers within a budget (loose, so a slow CI machine passes; it catches a regression of seconds, not of ms).
Measured 2026-12-13 on Windows: bare hook 270 ms, with `import cadtools` 450 ms before the importlib.abc fix.
Run: python tests/test_hook_speed.py"""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # viewer/
HOOK = os.path.join(HERE, "cc_hook.py")
BUDGET_MS = {"pre": 1500, "post": 2000, "prompt": 2000, "stop": 2000}
bad = []

# 1. import cadtools stays light (importlib.abc pulled importlib.resources + pathlib: ~190 ms per hook call)
code = ("import sys; sys.path.insert(0, r'%s'); import cadtools; "
        "print(','.join(m for m in ('importlib.abc', 'importlib.resources', 'cadquery', 'numpy') if m in sys.modules))") % HERE
heavy = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True).stdout.strip()
if heavy:
    bad.append(f"import cadtools loads heavy modules: {heavy}")

# 2. every hook mode within its budget (best of 3)
home = tempfile.mkdtemp(prefix="cad4ai-speed-")
cwd = tempfile.mkdtemp(prefix="model-")
events = {
    "pre": {"tool_name": "Bash", "tool_input": {"command": "python cad4ai.py query m"}},
    "post": {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "python x.py"},
             "tool_response": {"stdout": "ok"}},
    "prompt": {"prompt": "přidej šroub M6 do držáku"},
    "stop": {"transcript_path": os.path.join(home, "none.jsonl"), "stop_hook_active": False},
}
for mode, ev in events.items():
    ev = dict(ev, session_id="speed", cwd=cwd)
    best = 1e9
    for _ in range(3):
        t0 = time.perf_counter()
        subprocess.run([sys.executable, "-B", HOOK, mode], input=json.dumps(ev).encode(), capture_output=True,
                       env=dict(os.environ, CAD4AI_HOME=home, CAD4AI_HOOK_WAIT="0"))
        best = min(best, (time.perf_counter() - t0) * 1000)
    if best > BUDGET_MS[mode]:
        bad.append(f"hook {mode}: {best:.0f} ms > budget {BUDGET_MS[mode]} ms")

if bad:
    print("FAIL\n  " + "\n  ".join(bad))
    sys.exit(1)
print("OK hooks stay cheap")
