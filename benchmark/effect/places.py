"""Do the person and Claude use the ways to mean the same place (3.54)? Counts per week from the transcripts on this PC:
messages that carried a selection, notes, replies on pins, answers to a question on the model, and how often Claude pointed.
Run: python benchmark/effect/places.py [weeks]"""
import collections
import glob
import json
import os
import re
import sys
import time

WEEKS = int(sys.argv[1]) if len(sys.argv) > 1 else 8
SAID = {"selection with a message": "In the CAD4Ai viewer the user is pointing at this in ", "note": "— 3D annotation from CAD4Ai, model ",
        "reply on a pin": "Reply on pin ", "answer on the model": "Answer on the model "}
CLAUDE = {"Claude points": r"cad4ai\.py\\*\"? point ", "Claude answers on a pin": r"cad4ai\.py\\*\"? note "}


def main():
    seen, n = set(), collections.defaultdict(collections.Counter)
    for f in glob.glob(os.path.join(os.path.expanduser("~"), ".claude", "projects", "*", "*.jsonl")):
        if os.path.getmtime(f) < time.time() - WEEKS * 7 * 86400 or "CAD4Ai" in os.path.basename(os.path.dirname(f)):
            continue   # sessions that develop the plugin talk about these words, they do not use them
        with open(f, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not any(w in line for w in ("CAD4Ai", "cad4ai", "Reply on pin", "Answer on the model")):
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("uuid") in seen or d.get("isSidechain"):
                    continue
                seen.add(d.get("uuid"))
                week = str(d.get("timestamp", ""))[:10]
                try:
                    week = time.strftime("%G-W%V", time.strptime(week, "%Y-%m-%d"))
                except ValueError:
                    continue
                if d.get("type") == "assistant":
                    calls = " ".join(json.dumps(c.get("input")) for c in (d.get("message") or {}).get("content") or [] if isinstance(c, dict) and c.get("type") == "tool_use")
                    for k, w in CLAUDE.items():
                        n[week][k] += len(re.findall(w, calls))
                else:
                    text = json.dumps({k: d.get(k) for k in ("message", "attachment", "content")}, ensure_ascii=False)
                    if '"tool_result"' in text:
                        continue
                    for k, w in SAID.items():
                        n[week][k] += w in text
    for week in sorted(n):
        print(week, ", ".join(f"{k} {v}" for k, v in n[week].items() if v) or "nothing")
    if not n:
        print("no session used any of them")


if __name__ == "__main__":
    main()
