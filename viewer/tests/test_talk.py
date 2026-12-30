"""The person and Claude meaning the same place (cadtools/talk.py, srv_notes.py): what is selected in the viewer reaches the
next message, a note keeps its number and its talk, notes of the folder's other chats still show, Claude can point and ask."""
import json
import os
import sys
import tempfile
import time

HOME = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = HOME
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import cadquery as cq  # noqa: E402
import server as S  # noqa: E402
from cadtools import native, talk  # noqa: E402

tmp = tempfile.mkdtemp()
root = os.path.join(tmp, ".CAD4Ai")
one, two = os.path.join(root, "s-one"), os.path.join(root, "s-two")
for d in (one, two):
    os.makedirs(os.path.join(d, "inbox"))
a = cq.Assembly(name="m")
a.add(cq.Workplane("XY").box(40, 30, 5).faces(">Z").workplane().rarray(20, 10, 2, 2).hole(6.6), name="PLATE")
for i in range(3):
    a.add(cq.Workplane("XY").cylinder(10, 2).translate((6 * i, 0, 8)), name=f"PIN_{i + 1}")
model = native.save(a, os.path.join(tmp, "m.cad4ai"))
with open(os.path.join(tmp, "m.py"), "w", encoding="utf-8") as f:
    f.write("HOLE_D = 6.6  # hole [mm] 3..12\nPLATE_T = 5.0  # plate [mm]\nplate = make(HOLE_D, PLATE_T)\nassy.add(plate, name=\"PLATE\")\n")
with open(os.path.join(tmp, "m.build.json"), "w", encoding="utf-8") as f:
    json.dump({"origin": {"PLATE": "m.py:4"}}, f)
S.STATE["data"] = one
script = os.path.join(tmp, "m.py")

# ---- what is selected goes to the chat in words, with the line, the parameter and the open question "one or all"
cam = {"viewDir": [0, 1, 0], "up": [0, 0, 1]}
hole = {"type": "face", "part": "PLATE", "words": "hole Ø6.6, 5 long", "point": [10, 5, 2.5], "same": 4, "scope": "", "values": [6.6, 3.3, 5]}
t = S.keep_pointing({"page": "p1", "seq": 1, "model": model, "features": [hole], "camera": cam, "hidden": ["PIN_1"], "hiddenCount": 1}, script)
for want in ("hole Ø6.6, 5 long of PLATE at (10, 5, 2.5)", "one of 4 equal", "did not say", "m.py:4", "HOLE_D=6.6", "right is +X, up is +Z, away is +Y", "hidden: PIN_1"):
    assert want in t, (want, t)
assert "ALL 4" in talk.pointed({"model": model, "features": [{**hole, "scope": "all"}]}) and "ONLY this one of 4" in talk.pointed({"model": model, "features": [{**hole, "scope": "one"}]})
R = lambda n, why: {"name": n, "why": why, "score": 1}  # noqa: E731
chance, fed, both = R("DOOR_RO_H", "value 2100 DOOR_RO_H"), R("PORTAL_W", "feeds the part (1 step back)"), R("HOLE_D", "value 9 HOLE_D · feeds the part (1 step back)")
assert talk.fitting([chance, fed]) == [fed] and talk.fitting([chance, fed, both]) == [both] and talk.fitting([chance]) == [], "an equal number alone is chance"
back = talk.screen({"viewDir": [0, -1, 0], "up": [0, 0, 1]})   # seen from behind: their right is the model's left
assert "right is -X" in back, back
stored = lambda: S.read_json(os.path.join(one, "pointing.json"), {})  # noqa: E731
assert stored()["text"] == t
S.keep_pointing({"page": "p1", "seq": 0, "model": model, "features": []}, script)      # an older report that came late
assert stored()["text"] == t
S.keep_pointing({"page": "p2", "gone": True}, script)                                  # another page closed
assert stored()["text"] == t
S.keep_pointing({"page": "p1", "gone": True}, script)
assert stored()["text"] == "" and talk.pointed({"model": model, "features": [], "camera": cam}) == ""
loop = {"closed": True, "center": [0, 0, 2.5], "inside": [{"part": "PLATE", "share": 80, "point": [1, 2, 2.5]}, {"part": "PIN_1", "share": 20, "point": [0, 0, 13]}]}
t = talk.pointed({"model": model, "strokes": [loop], "camera": cam})   # circled, not sent as a comment yet
assert "circled by hand, seen in the loop: PLATE 80 % at (1, 2, 2.5), PIN_1 20 %" in t, t
assert "beside the model near (0, 0, 2.5)" in talk.pointed({"model": model, "strokes": [{**loop, "inside": []}]})
import assist  # noqa: E402
assert assist._note_parts({"strokes": [{"part": "PLATE", **loop}]}) == ["PLATE", "PIN_1"], "all that was circled finds its parameters"


# ---- notes: a number that stays, the other chats' notes, a talk under each
def note(data, sid, comment, **k):
    talk._write(os.path.join(data, "inbox", sid + ".json"), {"id": sid, "model": model, "comment": comment, "features": [hole], "created": time.time(), **k})


note(two, "20260101-000000-001", "older chat, still open")
note(two, "20260101-000000-002", "older chat, finished")
talk.set_status(two, "20260101-000000-002", "done", "did it")
note(one, "20260102-000000-001", "bigger", pin=7)
note(one, "20260102-000000-002", "a request without a place", kind="ask")
rows = S.annotations_for(model)
assert [(r["comment"], r["number"]) for r in rows] == [("older chat, still open", 1), ("bigger", 7)], [(r["comment"], r["number"]) for r in rows]
assert talk.next_pin(model, talk.siblings(one)) == 8
# the viewer claimed "sent" while no message ever carried the note (2026-12-30): each says how far it got
assert [r.get("reached") for r in rows] == [None, ""], "another chat's note is not promised to this one"
talk._write(os.path.join(one, "delivered.json"), {"20260102-000000-001": "claude"})
assert S.annotations_for(model)[1]["reached"] == "claude"
assert S.annotations_for(None) == []

sid = "20260102-000000-001"
assert S.note_dir("20260101-000000-001") == os.path.abspath(two) or os.path.samefile(S.note_dir("20260101-000000-001"), two)
talk.set_status(one, sid, "question", "M8 loose or close fit?")
S.note_reply(sid, "loose", model)
r = next(x for x in S.annotations_for(model) if x["id"] == sid)
assert r["status"] == "open" and [(x["who"], x["text"]) for x in r["thread"]] == [("claude", "M8 loose or close fit?"), ("user", "loose")] and r["statusNote"] == "M8 loose or close fit?"
sent = [json.load(open(os.path.join(one, "inbox", n), encoding="utf-8")) for n in sorted(os.listdir(os.path.join(one, "inbox")))]
msg = next(x["comment"] for x in sent if x.get("name") == "reply")
for want in ("Reply on pin 7 of m.cad4ai: loose", "The note was: bigger", "You last said: M8 loose", "hole Ø6.6", sid):
    assert want in msg, (want, msg)
assert len(S.annotations_for(model)) == 2, "a reply is no pin of its own"
try:
    S.note_reply("1", "x", model)
    raise SystemExit("a reply to a note that is gone must fail")
except ValueError:
    pass
found = talk.notes(model, talk.data_dirs(model))   # the command line finds them without a server
assert talk.find(found, "#7")["id"] == sid and talk.find(found, "99") is None
shown = "\n".join(talk.text(found))
assert "pin 7 [open] bigger" in shown and "the user: loose" in shown and "finished" not in shown and "(1 done or hidden" in shown, shown
try:
    talk.set_status(one, sid, "nonsense")
    raise SystemExit("unknown status must fail")
except ValueError:
    pass

# ---- a saved project brings its notes with the talk; an answer from the command line stays with them
keep = talk.project_notes
pf = os.path.join(tmp, "carried.json")
talk._write(pf, {"id": "20250101-000000-001", "model": "elsewhere", "comment": "from another PC", "status": "open", "thread": [{"who": "claude", "text": "first", "time": 1}]})
talk.project_notes = lambda m: [{"statusNote": "", **talk._read(pf), "model": m, "file": pf, "dir": None}]
n = talk.find(talk.all_notes(model), "20250101-000000-001")
talk.answer(n, "done", "second")
assert talk._read(pf)["status"] == "done" and [x["text"] for x in talk._read(pf)["thread"]] == ["first", "second"]
talk.project_notes = keep
assert keep(model) == [], "no saved project here"
talk.set_status(one, "20250101-000000-001", "open", "why", who="user", before=[{"who": "claude", "text": "first", "time": 1}])
assert [x["text"] for x in S.read_json(os.path.join(one, "status.json"), {})["20250101-000000-001"]["thread"]] == ["first", "why"]

# ---- Claude points and asks; a click answers; the next save of the model ends it
rec = talk.say(model, ["C=PLATE: this one gets thicker", "PIN_*: or these?", "1,2,-3.5"], "Which?", ask=True)
assert [(m["label"], m["parts"], m["at"], m["text"]) for m in rec["marks"]] == [
    ("C", ["PLATE"], None, "this one gets thicker"), ("A", ["PIN_1", "PIN_2", "PIN_3"], None, "or these?"), ("B", [], [1.0, 2.0, -3.5], "")], rec["marks"]
for bad in (["PLAET"], [], ["A=PLATE", "A=PIN_1"]):
    try:
        talk.say(model, bad)
        raise SystemExit(f"{bad} must fail")
    except ValueError as e:
        assert bad != ["PLAET"] or "PLATE" in str(e), e
assert talk.said(model)["id"] == rec["id"]
assert talk.say(model, [], "Which way?", variants=True)["variants"] and "variants" not in rec
rec = talk.say(model, ["C=PLATE: this one gets thicker", "PIN_*: or these?", "1,2,-3.5"], "Which?", ask=True)
sig = S.change_sig() if hasattr(S, "change_sig") else None
S.answer_said(model, "A", "only the first")
new = max((x for n in os.listdir(os.path.join(one, "inbox")) for x in [json.load(open(os.path.join(one, "inbox", n), encoding="utf-8"))]), key=lambda x: x["created"])
assert new["comment"].startswith("Answer on the model m.cad4ai: A = PIN_1, PIN_2, PIN_3 (or these?)") and "Your question: Which?" in new["comment"] and "only the first" in new["comment"], new
assert talk.said(model) is None
talk.say(model, ["PLATE"])
man = os.path.join(model, "manifest.json")
os.utime(man, (time.time() + 5, time.time() + 5))
assert talk.said(model) is None, "the model was saved again: what was pointed at may be gone"
print("test_talk: OK")
