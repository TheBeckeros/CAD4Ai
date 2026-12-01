"""Self-enhance log: what went wrong or cost extra rounds while working, and what to change so it never
happens again. Lives in ~/.CAD4Ai/self-enhance/log.jsonl (user level, shared by all projects).

    cad4ai self-enhance add --cat method|code|check|tool|knowledge|workflow --what "symptom" [--cause ..] [--fix ..]
                       [--proposal "systemic change"] [--target design-rules|lint|check|cadtools|skill|hook|viewer|other]
                       [--cost N]     # extra rounds / attempts it cost
                       [--sev critical|high|medium|low] [--theme short-slug]   # theme: same kind of problem
    cad4ai self-enhance set ID [--sev ..] [--theme ..]
    cad4ai self-enhance list [--open] [--last N]
    cad4ai self-enhance review [--days 90]  # recurrences + open proposals, ranked; hook-log doctor failures included
    cad4ai self-enhance done ID [--note ..] # proposal implemented (or --rejected)
"""
import json
import os
import time
from collections import defaultdict

from . import core, fsutil

DIR = os.path.join(core.APP_HOME, "self-enhance")
OLD_DIR = os.path.join(core.APP_HOME, "selflog")   # before the rename (1.4)
LOG = os.path.join(DIR, "log.jsonl")
HOOKLOG = os.path.join(core.APP_HOME, "cache", "hook", "log.jsonl")
CATS = ("method", "code", "check", "tool", "knowledge", "workflow")
SEVS = ("critical", "high", "medium", "low")
SEV_W = {"critical": 8, "high": 4, "medium": 2, "low": 1}


def sev_of(r):
    """Explicit severity, else from the cost: 3+ rounds high, 2 medium, else low."""
    s = r.get("sev")
    if s in SEVS:
        return s
    c = int(r.get("cost") or 1)
    return "high" if c >= 3 else "medium" if c == 2 else "low"


def theme_of(r):
    return r.get("theme") or f"{r.get('cat')}/{r.get('target')}"


def _migrate():
    """The log lived in ~/.CAD4Ai/selflog before the rename: move it once."""
    try:
        if os.path.isfile(os.path.join(OLD_DIR, "log.jsonl")) and not os.path.isfile(LOG):
            os.makedirs(DIR, exist_ok=True)
            os.replace(os.path.join(OLD_DIR, "log.jsonl"), LOG)
            try:
                os.rmdir(OLD_DIR)
            except OSError:
                pass
    except OSError:
        pass


def _read(path):
    if path == LOG:
        _migrate()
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
    fsutil.atomic_write(LOG, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


@fsutil.locking(lambda *a, **k: LOG)
def add(cat, what, cause="", fix="", proposal="", target="other", cost=1, project=None, sev="", theme=""):
    rows = _read(LOG)
    nid = max([r.get("id", 0) for r in rows] + [0]) + 1
    row = {"id": nid, "t": time.time(), "project": project or os.path.basename(os.getcwd()), "cat": cat,
           "what": what, "cause": cause, "fix": fix, "proposal": proposal, "target": target,
           "cost": cost, "status": "open" if proposal else "noted"}
    if sev in SEVS:
        row["sev"] = sev
    if theme:
        row["theme"] = theme
    os.makedirs(DIR, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    # a recurrence is the signal that a one-off fix is not enough
    th = theme_of(row)
    same = [r for r in rows if theme_of(r) == th and not th.endswith("/other")]
    out = {"ok": True, "id": nid}
    if same:
        out["recurrence"] = f"{len(same) + 1}x {th}: propose a systemic fix now (ids {[r['id'] for r in same]})"
    return out


@fsutil.locking(lambda *a, **k: LOG)
def set_fields(nid, sev="", theme=""):
    rows = _read(LOG)
    for r in rows:
        if r.get("id") == nid:
            if sev:
                if sev not in SEVS:
                    return {"ok": False, "error": f"sev is one of {SEVS}"}
                r["sev"] = sev
            if theme:
                r["theme"] = theme
            _write_all(rows)
            return {"ok": True, "id": nid, "sev": sev_of(r), "theme": theme_of(r)}
    return {"ok": False, "error": f"no entry {nid}"}


@fsutil.locking(lambda *a, **k: LOG)
def reopen(nid):
    rows = _read(LOG)
    for r in rows:
        if r.get("id") == nid:
            r["status"] = "open" if r.get("proposal") else "noted"
            r.pop("note", None)
            _write_all(rows)
            return {"ok": True, "id": nid, "status": r["status"]}
    return {"ok": False, "error": f"no entry {nid}"}


def listing(open_only=False, last=15):
    rows = _read(LOG)
    if open_only:
        rows = [r for r in rows if r.get("status") == "open"]
    return [{k: r.get(k) for k in ("id", "project", "cat", "what", "proposal", "target", "cost", "status")}
            for r in rows[-last:]]


@fsutil.locking(lambda *a, **k: LOG)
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
        groups[theme_of(r)].append(r)
    ranked = []
    for th, rs in groups.items():
        score = sum(max(1, int(r.get("cost") or 1)) * SEV_W[sev_of(r)] for r in rs) * (2 if len(rs) > 1 else 1)
        props = [r["proposal"] for r in rs if r.get("proposal")]
        ranked.append({"theme": th, "count": len(rs), "score": score, "sev": min((sev_of(r) for r in rs), key=SEVS.index),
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


def ui_data(days=365):
    """Everything the viewer's Self-enhance window shows: entries newest first with severity, theme and how often the
    theme occurred, groups ranked by score, and the doctor failures the hooks counted."""
    since = time.time() - days * 86400
    rows = [r for r in _read(LOG) if r.get("t", 0) >= since]
    count = defaultdict(int)
    for r in rows:
        count[theme_of(r)] += 1
    entries = []
    for r in reversed(rows):
        e = dict(r)
        e["sev"], e["theme"], e["recurrence"] = sev_of(r), theme_of(r), count[theme_of(r)]
        entries.append(e)
    groups = defaultdict(list)
    for e in entries:
        groups[e["theme"]].append(e)
    ranked = []
    for th, es in groups.items():
        live = [e for e in es if e.get("status") in ("open", "noted")]
        score = sum(max(1, int(e.get("cost") or 1)) * SEV_W[e["sev"]] for e in live) * (2 if len(es) > 1 else 1)
        ranked.append({"theme": th, "count": len(es), "open": len(live), "score": score,
                       "sev": min((e["sev"] for e in es), key=SEVS.index), "ids": [e["id"] for e in es]})
    ranked.sort(key=lambda g: (-g["score"], -g["count"]))
    hook = defaultdict(int)
    for e in _read(HOOKLOG):
        if e.get("kind") == "doctor" and e.get("t", 0) >= since:
            hook[os.path.basename(e.get("cwd") or "?")] += 1
    return {"entries": entries, "groups": ranked, "doctor_failures_by_project": dict(hook), "log": LOG}
