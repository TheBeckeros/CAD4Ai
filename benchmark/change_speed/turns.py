"""python turns.py TRANSCRIPT.jsonl [words of the prompt]: where the time of a turn went, from the time stamps of a Claude Code
transcript (~/.claude/projects/<project>/<session>.jsonl). A turn: a prompt of the person up to the last answer before the next one.
tools = at least one tool call is open (approval by the person and hooks included, the transcript does not tell them apart);
model = the rest (thinking, writing the call, the network)."""
import json
import sys
from datetime import datetime


def when(r):
    return datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")).timestamp()


def turns(path):
    cur = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("type") not in ("user", "assistant") or "timestamp" not in r or r.get("isSidechain"):
                continue
            c = (r.get("message") or {}).get("content")
            blocks = c if isinstance(c, list) else [{"type": "text", "text": c or ""}]
            kinds = {b.get("type") for b in blocks}
            if r["type"] == "user" and "tool_result" not in kinds and not r.get("isMeta"):
                if cur:
                    yield cur
                cur = {"prompt": " ".join(b.get("text", "") for b in blocks if b.get("type") == "text"), "t0": when(r), "t1": when(r),
                       "calls": {}, "ids": set()}
            if not cur:
                continue
            cur["t1"] = when(r)
            for b in blocks:
                if b.get("type") == "tool_use":
                    cur["calls"][b["id"]] = [b["name"], when(r), None, json.dumps(b.get("input"), ensure_ascii=False), (r.get("message") or {}).get("id")]
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in cur["calls"]:
                    cur["calls"][b["tool_use_id"]][2] = when(r)
    if cur:
        yield cur


def main(path, *words):
    for t in turns(path):
        if not all(w.lower() in (t["prompt"] + str(t["calls"])).lower() for w in words):
            continue
        calls = [c for c in t["calls"].values() if c[2]]
        busy, end = 0.0, 0.0
        for _, a, b, *_ in sorted(calls, key=lambda c: c[1]):
            busy += max(0.0, b - max(a, end))
            end = max(end, b)
        total = t["t1"] - t["t0"]
        print(f"\n{t['prompt'][:90]!r}\n  turn {total:.1f} s: tools {busy:.1f} s, model {total - busy:.1f} s, {len({c[4] for c in calls})} rounds, {len(calls)} calls")
        for name, a, b, what, _ in calls[:40]:
            print(f"    {a - t['t0']:7.1f} .. {b - t['t0']:7.1f}  {b - a:6.1f} s  {name}  {what[:110]}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(*sys.argv[1:])
