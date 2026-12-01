"""Self-debugging log: what went wrong or cost extra rounds while working, and what to change so it never
happens again. Lives in ~/.CAD4Ai/selflog/log.jsonl (user level, shared by all projects).

    cad4ai selflog add --cat method|code|check|tool|knowledge|workflow --what "symptom" [--cause ..] [--fix ..]
                       [--proposal "systemic change"] [--target design-rules|lint|check|cadtools|skill|hook|viewer|other]
                       [--cost N]     # extra rounds / attempts it cost
    cad4ai selflog list [--open] [--last N]
    cad4ai selflog review [--days 90]  # recurrences + open proposals, ranked; hook-log doctor failures included
    cad4ai selflog done ID [--note ..] # proposal implemented (or --rejected)
"""
import json
import os
import time
from collections import defaultdict

from . import core

DIR = os.path.join(core.APP_HOME, "selflog")
LOG = os.path.join(DIR, "log.jsonl")
HOOKLOG = os.path.join(core.APP_HOME, "cache", "hook", "log.jsonl")
CATS = ("method", "code", "check", "tool", "knowledge", "workflow")


def _read(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    pass
    except OSError:
        pass
    return out


def _write_all(rows):
    os.makedirs(DIR, exist_ok=True)
    tmp = LOG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, LOG)


def add(cat, what, cause="", fix="", proposal="", target="other", cost=1, project=None):
    rows = _read(LOG)
    nid = max([r.get("id", 0) for r in rows] + [0]) + 1
    row = {"id": nid, "t": time.time(), "project": project or os.path.basename(os.getcwd()), "cat": cat,
           "what": what, "cause": cause, "fix": fix, "proposal": proposal, "target": target,
           "cost": cost, "status": "open" if proposal else "noted"}
    os.makedirs(DIR, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    # a recurrence is the signal that a one-off fix is not enough
    same = [r for r in rows if r.get("cat") == cat and r.get("target") == target and target != "other"
            and r.get("status") != "done"]
    out = {"ok": True, "id": nid}
    if same:
        out["recurrence"] = f"{len(same) + 1}x {cat}/{target}: propose a systemic fix now (ids {[r['id'] for r in same]})"
    return out


def listing(open_only=False, last=15):
    rows = _read(LOG)
    if open_only:
        rows = [r for r in rows if r.get("status") == "open"]
    return [{k: r.get(k) for k in ("id", "project", "cat", "what", "proposal", "target", "cost", "status")}
            for r in rows[-last:]]


def done(nid, note="", rejected=False):
    rows = _read(LOG)
    for r in rows:
        if r.get("id") == nid:
            r["status"] = "rejected" if rejected else "done"
            r["note"] = note
            _write_all(rows)
            return {"ok": True, "id": nid, "status": r["status"]}
    return {"ok": False, "error": f"no entry {nid}"}


def review(days=90):
    since = time.time() - days * 86400
    rows = [r for r in _read(LOG) if r.get("t", 0) >= since]
    live = [r for r in rows if r.get("status") in ("open", "noted")]
    groups = defaultdict(list)
    for r in live:
        groups[(r.get("cat"), r.get("target"))].append(r)
    ranked = []
    for (cat, tgt), rs in groups.items():
        score = sum(max(1, int(r.get("cost") or 1)) for r in rs) * (2 if len(rs) > 1 else 1)
        props = [r["proposal"] for r in rs if r.get("proposal")]
        ranked.append({"cat": cat, "target": tgt, "count": len(rs), "score": score,
                       "ids": [r["id"] for r in rs], "what": [r["what"][:90] for r in rs][:4],
                       "proposals": props[:3]})
    ranked.sort(key=lambda g: -g["score"])
    # objective signal from the hooks: scripts that failed and went to the doctor, per project
    hook = defaultdict(int)
    for e in _read(HOOKLOG):
        if e.get("kind") == "doctor" and e.get("t", 0) >= since:
            hook[os.path.basename(e.get("cwd") or "?")] += 1
    return {"entries": len(rows), "open_proposals": sum(1 for r in live if r.get("status") == "open"),
            "ranked": ranked[:8], "doctor_failures_by_project": dict(sorted(hook.items(), key=lambda x: -x[1])[:6])}
