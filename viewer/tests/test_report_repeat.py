"""python viewer/tests/test_report_repeat.py : the hook does not repeat check findings this session already got in full;
collisions, failures, new findings, other sessions and old reports are always given in full."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp(prefix="cad4ai_rep_")
import cc_hook as H  # noqa: E402

HEAD = "[CAD4Ai] m.cad4ai: 3 parts"
COLL = "  COLLISIONS (1): A x B 3 mm3"
RET = "  retain: 2 functional fault(s):\n    loose: X: slides\n    mount: Y: boxed in"
ACC = "  access: 1 fastener(s) can NEVER come out\n    S1: hits P"
FULL = "\n".join([HEAD, COLL, RET, ACC])
A, B = os.path.abspath("a/m.cad4ai"), os.path.abspath("b/m.cad4ai")


def say(text, sid="s1", model=A, now=1000.0, limit=3500):
    return H.deliver_text([(model, text)], sid, now, limit)


assert say(FULL) == FULL, "first time in full"
t = say(FULL)
assert COLL in t and "slides" not in t and "S1" not in t and "retain" in t and "access" in t, t
assert len(t) < len(FULL), (len(t), len(FULL))
new = FULL.replace("Y: boxed in", "Z: boxed in")
t = say(new)
assert "Z: boxed in" in t and "slides" in t and "S1" not in t, "a changed finding is given in full"
assert say(FULL.replace(RET, "  retain: OK")).count("retain: OK") == 1
assert "slides" in say(FULL), "a fault that comes back is new again"
assert say(FULL, sid="s2") == FULL and say(FULL, model=B) == FULL, "other session / other model: in full"
assert say(FULL, now=1000.0 + 4000) == FULL, "an old report is given again"
inc = HEAD + "\n  retain: INCOMPLETE, 1 computation(s) failed"
assert say(inc, "s3") == inc and say(inc, "s3") == inc, "an incomplete check is never shortened"
cut = say(FULL, "s4", limit=len(HEAD + COLL) + 30)
assert "S1" in say(FULL, "s4"), "a finding cut off at the length limit was not delivered"
assert say(FULL, "") == FULL and say(FULL, "") == FULL, "no session id: never shortened"
# two models in one answer; plain text passes through
assert H.deliver_text([(A, FULL), (None, "note")], "s5", 1.0, 3500).endswith("note")
print("OK")
