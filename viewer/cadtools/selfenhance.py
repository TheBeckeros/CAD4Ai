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

Lessons: what a session learned (a technique that works, a limit, a measured number, what failed and why), kept in
the plugin where the next session reads it when it needs it.
    cad4ai self-enhance learn --what "lesson" --area slug --into skills/<area>/<topic>.md --when "situation"
                       [--tool benchmark/<topic>/] [--evidence "numbers, how measured"]
    cad4ai self-enhance lessons [--area slug] [--open]   # each with kept / todo, checked against the plugin now

Ideas (self-enhance 2): the miners in selfmine.py read what the work leaves behind (Claude Code transcripts, the
CadQuery script corpus, the hook log) and propose library / know-how improvements, new tools, automation and
computations to hand over to the PC. Stored in ~/.CAD4Ai/self-enhance/insights.json.
    cad4ai self-enhance analyze [--days 90] [--limit 12] [--no-scripts]   # mine, merge, brief for Claude
    cad4ai self-enhance ideas [--status new|accepted|done|rejected] [--kind K]
    cad4ai self-enhance refine KEY --proposal ".." [--title ..] [--effort S|M|L]   # Claude's concrete design
    cad4ai self-enhance accept KEY [--note ..]   # opens a log entry (theme = KEY); its `done` closes the idea
    cad4ai self-enhance reject KEY [--note ..]   # comes back only when the evidence doubles
    cad4ai self-enhance roadmap                  # what to build next, value per effort
"""
import json
import os
import re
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
def add(cat, what, cause="", fix="", proposal="", target="other", cost=1, project=None, sev="", theme="", benefit=""):
    rows = _read(LOG)
    nid = max([r.get("id", 0) for r in rows] + [0]) + 1
    row = {"id": nid, "t": time.time(), "project": project or os.path.basename(os.getcwd()), "cat": cat,
           "what": what, "cause": cause, "fix": fix, "proposal": proposal, "target": target,
           "cost": cost, "status": "open" if proposal else "noted"}
    if sev in SEVS:
        row["sev"] = sev
    if theme:
        row["theme"] = theme
    if benefit:
        row["benefit"] = benefit
    os.makedirs(DIR, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    # a recurrence is the signal that a one-off fix is not enough
    th = theme_of(row)
    same = [r for r in rows if theme_of(r) == th and not th.endswith("/other")]
    out = {"ok": True, "id": nid}
    if same:
        out["recurrence"] = f"{len(same) + 1}x {th}: propose a systemic fix now (ids {[r['id'] for r in same]})"
    specific = _model_specific(what, proposal)
    if specific:
        out["too_specific"] = (f"--what/--proposal name model parts ({', '.join(specific)}): log the general class of "
                               "failure, its systemic cause and a fix for the whole area (skill: 'Log the general cause')")
    return out


_PART_NAME = re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b|\b[A-Z]{3,}[0-9]*\b")
_NOT_PARTS = {"STEP", "STL", "JSON", "CLI", "API", "DFM", "FEM", "ISO", "DIN", "CSN", "EN", "PNG", "PDF", "UI", "TODO",
              "PC", "LAN", "HTML", "CSS", "BREP", "OCC", "OCCT", "CAD", "NOT", "AND", "THE"}


def _model_specific(*texts):
    """UPPER_CASE part names (PISTON, WRIST_PIN) in a log entry: a sign it describes this model, not the class."""
    hits = []
    for t in texts:
        for m in _PART_NAME.findall(t or ""):
            if m not in _NOT_PARTS and m not in hits:
                hits.append(m)
    return hits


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
            _idea_follows_log(r)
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
            _idea_follows_log(r)
            return {"ok": True, "id": nid, "status": r["status"]}
    return {"ok": False, "error": f"no entry {nid}"}


# ---------------------------------------------------------------- lessons: what we learned, kept where it is found
# A friction says what went wrong; a lesson says what we now know (a technique that works, a limit of a tool, a number
# measured, what did not work and why). It counts as kept only when it is written into the plugin where the next
# session reads it at the moment it needs it: a file of a skill that its SKILL.md points to (with when to read it), or a
# doc that a SKILL.md or CLAUDE.md points to; the scripts that measured it in the plugin too, never in a scratch folder.

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_SCRATCH = re.compile(r"scratchpad|[\\/]te?mp[\\/]|AppData[\\/]Local[\\/]Temp", re.I)


def _pointers():
    """{pointing file: its text}: what a session reads by itself (every SKILL.md, CLAUDE.md, the working style)."""
    out = {}
    for p in [os.path.join(PLUGIN, "CLAUDE.md"), os.path.join(PLUGIN, "docs", "working-style.md")] + [
            os.path.join(PLUGIN, "skills", d, "SKILL.md") for d in sorted(os.listdir(os.path.join(PLUGIN, "skills")))
            if os.path.isdir(os.path.join(PLUGIN, "skills", d))]:
        try:
            with open(p, encoding="utf-8") as f:
                out[os.path.relpath(p, PLUGIN).replace("\\", "/")] = f.read()
        except OSError:
            pass
    return out


def lesson_state(row, pointers=None):
    """{"kept": bool, "todo": [what is still missing]} of a lesson, checked against the plugin as it is now."""
    todo = []
    into = (row.get("into") or "").replace("\\", "/").strip("/")
    path = os.path.join(PLUGIN, into) if into else ""
    if not into or _SCRATCH.search(into) or os.path.isabs(into):
        todo.append("write it into a file of the plugin (--into skills/<area>/<topic>.md or docs/...)")
    elif not os.path.isfile(path):
        todo.append(f"{into} does not exist")
    else:
        pointers = _pointers() if pointers is None else pointers
        name = os.path.basename(into)
        if os.path.basename(into) != "SKILL.md" and into not in pointers:
            own = f"skills/{into.split('/')[1]}/SKILL.md" if into.startswith("skills/") else None
            pointed = [p for p, t in pointers.items() if name in t or into in t]
            if own and own not in pointed:
                todo.append(f"{own} does not point to {name}: name it there with when to read it")
            elif not own and not pointed:
                todo.append(f"nothing a session reads points to {into}: name it in the SKILL.md of that area or CLAUDE.md")
    tool = (row.get("tool") or "").replace("\\", "/").strip("/")
    if tool and (_SCRATCH.search(tool) or os.path.isabs(tool) or not os.path.exists(os.path.join(PLUGIN, tool))):
        todo.append(f"the tool {tool} is not in the plugin: move it to benchmark/<topic>/ or cadtools with a README")
    if not row.get("when"):
        todo.append("--when: the situation in which a session must know it")
    return {"kept": not todo, "todo": todo}


@fsutil.locking(lambda *a, **k: LOG)
def learn(what, area, into="", tool="", evidence="", when="", project=None):
    """Log a lesson; the answer says what is missing until the next session finds it by itself."""
    rows = _read(LOG)
    nid = max([r.get("id", 0) for r in rows] + [0]) + 1
    row = {"id": nid, "t": time.time(), "project": project or os.path.basename(os.getcwd()), "cat": "knowledge",
           "kind": "lesson", "what": what, "theme": area, "target": "skill", "into": into, "tool": tool,
           "evidence": evidence, "when": when, "status": "lesson", "cost": 1}
    os.makedirs(DIR, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    st = lesson_state(row)
    out = {"ok": True, "id": nid, **st}
    if not st["kept"]:
        out["hint"] = "the lesson is lost for the next session until every todo is done; `self-enhance lessons` checks again"
    return out


def lessons(area="", missing_only=False):
    """Every lesson with whether it is kept in the plugin now (checked live: write the file, the todo goes)."""
    ptr = _pointers()
    out = []
    for r in _read(LOG):
        if r.get("kind") != "lesson" or (area and r.get("theme") != area):
            continue
        st = lesson_state(r, ptr)
        if missing_only and st["kept"]:
            continue
        out.append({k: r.get(k) for k in ("id", "project", "theme", "what", "into", "tool", "when")} | st)
    return out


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
    ins = _load_insights()
    new = sorted((i for i in ins["ideas"].values() if i.get("status") == "new" and not i.get("stale")),
                 key=lambda i: -i.get("score", 0))
    last = (ins["runs"] or [{}])[-1].get("t")
    lost = lessons(missing_only=True)
    try:   # solution memory: plugin fixes without a regression test, cases and recipes to make permanent
        from . import cases
        mem = cases.review_items()
    except Exception:  # noqa: BLE001
        mem = {}
    return {"cases": mem, "lessons_not_kept": [{"id": x["id"], "what": x["what"][:120], "todo": x["todo"]} for x in lost[:6]],
            "entries": len(rows), "open_proposals": sum(1 for r in live if r.get("status") == "open"),
            "ranked": ranked[:8], "doctor_failures_by_project": dict(sorted(hook.items(), key=lambda x: -x[1])[:6]),
            "ideas": {"new": len(new), "top": [f"{i['key']}: {i['title']}" for i in new[:5]],
                      "last_analyze_days": round((time.time() - last) / 86400, 1) if last else None,
                      "hint": "self-enhance analyze for the evidence; refine / accept / reject with the user"}}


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
    ins = _load_insights()
    ideas = sorted(ins["ideas"].values(), key=lambda i: -_rank(i))
    return {"entries": entries, "groups": ranked, "doctor_failures_by_project": dict(hook), "log": LOG,
            "ideas": [_public(i) for i in ideas[:120]], "ideas_run": (ins["runs"] or [{}])[-1],
            "roadmap": roadmap()}


# ================================================================= ideas: what the work leaves behind (selfmine)
# The log above holds what Claude reported. The ideas below are found by the miners in cadtools/selfmine.py
# (transcripts, script corpus, hook log): improvements of the library and the know-how, new tools, automation,
# computations to hand over to the PC. Lifecycle: new -> accepted (a log entry is opened, theme = idea key) ->
# done (via the log entry) | rejected. A rejected idea comes back only when its evidence has doubled.
INSIGHTS = os.path.join(DIR, "insights.json")
KIND_CAT = {"compute": "tool", "tool": "tool", "library": "code", "knowhow": "knowledge", "automation": "workflow",
            "workflow": "workflow", "code": "code"}
KIND_LABEL = {"compute": "Hand to the PC", "tool": "New tool", "library": "Library", "knowhow": "Know-how",
              "automation": "Automation", "workflow": "Workflow", "code": "Code fix"}
EFFORT_W = {"S": 1.0, "M": 2.0, "L": 4.0}


def _load_insights():
    try:
        with open(INSIGHTS, encoding="utf-8") as f:
            d = json.load(f)
        d.setdefault("ideas", {})
        d.setdefault("runs", [])
        return d
    except (OSError, ValueError):
        return {"ideas": {}, "runs": []}


def _save_insights(d):
    os.makedirs(DIR, exist_ok=True)
    fsutil.atomic_write(INSIGHTS, json.dumps(d, ensure_ascii=False, indent=1))


def _rank(i):
    """Order on the screen: what waits for a decision first, by score; then accepted by value per effort."""
    st = i.get("status", "new")
    base = {"new": 3, "accepted": 2, "done": 0, "rejected": -1}.get(st, 0) * 10000
    return base + i.get("score", 0) / EFFORT_W.get(i.get("effort") or "M", 2.0) * (2.0 if i.get("refined") else 1.0)


def _public(i):
    out = {k: i.get(k) for k in ("key", "kind", "title", "proposal", "refined", "target", "existing", "score", "status",
                                 "effort", "note", "log_id", "first_seen", "last_seen", "returned", "stale", "effect")}
    out["evidence"] = i.get("evidence", {})
    out["trend"] = i.get("trend", [])[-20:]
    out["label"] = KIND_LABEL.get(i.get("kind"), i.get("kind"))
    return out


@fsutil.locking(lambda *a, **k: INSIGHTS)
def analyze(days=90, folders=None, transcripts=True, scripts=True, limit=12):
    """Run the miners, merge the ideas (status, trend, effect), return a short brief for Claude."""
    from . import selfmine
    found, stats = selfmine.mine(days, folders, transcripts, scripts)
    d = _load_insights()
    now = time.time()
    seen = set()
    for i in found:
        k = i["key"]
        seen.add(k)
        old = d["ideas"].get(k)
        n = i["evidence"].get("count", 0)
        if old is None:
            i.update(status="new", first_seen=now, last_seen=now, trend=[[now, n]])
            d["ideas"][k] = i
            continue
        keep = {x: old.get(x) for x in ("status", "first_seen", "note", "log_id", "refined", "effort", "decided_t",
                                         "count_at_decision", "done_t", "count_at_done") if old.get(x) is not None}
        trend = old.get("trend", [])
        if trend and now - trend[-1][0] < 20 * 3600:
            trend[-1] = [now, n]           # one point a day
        else:
            trend.append([now, n])
        i.update(keep, last_seen=now, trend=trend[-60:])
        i.pop("stale", None)
        if i.get("status") == "rejected" and n >= 2 * max(1, i.get("count_at_decision") or 1):
            i["status"], i["returned"] = "new", True     # the evidence doubled since the rejection: ask again
        d["ideas"][k] = i
    ss = selfmine.sessions(days) if transcripts else []
    log0 = selfmine.hooklog_start()
    for k, i in d["ideas"].items():
        src = i.get("src", "transcripts")
        if src not in stats.get("sources", ()):
            continue                        # a skipped source proves nothing
        if k not in seen:
            i["stale"] = True               # the pattern is gone from the window: for a done idea, that is the goal
        if i.get("status") == "done":
            i["effect"] = _effect(i, k in seen, ss, log0)
    d["runs"] = (d["runs"] + [{"t": now, "days": days, "stats": stats, "found": len(found)}])[-50:]
    _save_insights(d)
    return brief(limit, d)


def _effect(i, seen, ss, log0):
    """Did a built idea help? Transcripts: cases per piece of work before and after (selfmine.effect). The hook log is
    cut at 2 MB, so a fault missing from it is gone only when the log still reaches back to the change. The rest is a
    stock (copied helpers, unused commands): its count is the answer."""
    from . import selfmine
    n0, n1 = i.get("count_at_done"), (i.get("trend") or [[0, 0]])[-1][1] if seen else 0
    src, since = i.get("src", "transcripts"), i.get("done_t") or 0
    if src == "transcripts":
        e = selfmine.effect(i["key"], since, ss)
        if e:
            return e
    if src == "hooklog" and (not log0 or log0 > since):
        return {"at_done": n0, "now": n1, "verdict": "not measurable"}
    if not seen:
        return {"at_done": n0, "now": 0, "verdict": "gone"}
    if n0 is None:
        return None
    later = [c for t, c in i.get("trend", []) if t > (i.get("done_t") or 0)]
    v = "better" if n1 < n0 * 0.7 else "no change yet" if len(later) < 7 else "not working" if n1 >= n0 else "slightly better"
    return {"at_done": n0, "now": n1, "verdict": v}


def brief(limit=12, d=None):
    """Short JSON for Claude: what waits for a decision, with the evidence it needs to judge and sharpen it."""
    d = d or _load_insights()
    ideas = list(d["ideas"].values())
    by = defaultdict(int)
    for i in ideas:
        by[i.get("status", "new")] += 1
    new = sorted((i for i in ideas if i.get("status") == "new" and not i.get("stale")), key=lambda i: -i.get("score", 0))
    run = (d["runs"] or [{}])[-1]
    out = {"ok": True, "stats": run.get("stats"), "status": dict(by),
           "new": [{"key": i["key"], "kind": i["kind"], "title": i["title"], "score": i["score"],
                    "evidence": {k: v for k, v in i["evidence"].items() if k in ("count", "sessions", "projects", "examples",
                                                                                "helpers", "tool_uses")},
                    "proposal": i.get("refined") or i["proposal"], "existing": i.get("existing"),
                    "returned": i.get("returned")} for i in new[:limit]],
           "accepted_open": [{"key": i["key"], "title": i["title"], "log_id": i.get("log_id")}
                             for i in ideas if i.get("status") == "accepted"][:10],
           "effects": [{"key": i["key"], "title": i["title"], **(i.get("effect") or {})}
                       for i in ideas if i.get("status") == "done" and i.get("effect")][:10],
           "next": "Judge each new idea with the evidence; sharpen a generic one: self-enhance refine KEY --proposal "
                   "'..' --effort S|M|L; then show the user the best 3-5 (what, evidence, value) and accept / reject on "
                   "their word: self-enhance accept|reject KEY"}
    return out


def ideas_list(status="", kind="", limit=30):
    d = _load_insights()
    xs = [i for i in d["ideas"].values() if (not status or i.get("status") == status) and (not kind or i.get("kind") == kind)]
    xs.sort(key=lambda i: -_rank(i))
    return [{k: i.get(k) for k in ("key", "kind", "status", "score", "effort", "title")} |
            {"n": i.get("evidence", {}).get("count"), "proposal": (i.get("refined") or i.get("proposal") or "")[:200]}
            for i in xs[:limit]]


@fsutil.locking(lambda *a, **k: INSIGHTS)
def refine(key, proposal="", title="", effort=""):
    """Claude's sharper version of a mined idea (the miners only see the pattern, not the design)."""
    d = _load_insights()
    i = d["ideas"].get(key)
    if not i:
        return {"ok": False, "error": f"no idea {key}"}
    if proposal:
        i["refined"] = proposal
    if title:
        i["title"] = title
    if effort:
        if effort not in EFFORT_W:
            return {"ok": False, "error": "effort is S, M or L"}
        i["effort"] = effort
    _save_insights(d)
    return {"ok": True, "key": key}


def decide(key, decision, note=""):
    """accept: a log entry with the proposal is opened (theme = key) and the idea follows it; reject; new (undo)."""
    if decision not in ("accept", "reject", "new"):
        return {"ok": False, "error": "decision is accept, reject or new"}
    with fsutil.locked(INSIGHTS):
        d = _load_insights()
        i = d["ideas"].get(key)
        if not i:
            return {"ok": False, "error": f"no idea {key}"}
        n = i.get("evidence", {}).get("count", 0)
        log_id = i.get("log_id")
        if decision == "reject":
            i.update(status="rejected", decided_t=time.time(), count_at_decision=n, note=note or i.get("note"))
        elif decision == "new":
            i["status"] = "new"
        else:
            i.update(status="accepted", decided_t=time.time(), count_at_decision=n)
            if note:
                i["note"] = note
        _save_insights(d)
    if decision == "accept" and not log_id:
        ev = i.get("evidence", {})
        cause = f"found by self-enhance analyze: {ev.get('count')}x in {ev.get('sessions')} session(s)/project(s)" + (
            f"; e.g. {'; '.join(str(x) for x in ev.get('examples', [])[:2])[:300]}" if ev.get("examples") else "")
        r = add(KIND_CAT.get(i["kind"], "workflow"), i["title"], cause=cause, proposal=i.get("refined") or i["proposal"],
                target=i.get("target") or "other", cost=1, project="self-enhance", theme=key,
                sev="high" if i.get("score", 0) >= 80 else "medium" if i.get("score", 0) >= 20 else "low")
        with fsutil.locked(INSIGHTS):
            d = _load_insights()
            d["ideas"][key]["log_id"] = r["id"]
            _save_insights(d)
        return {"ok": True, "key": key, "status": "accepted", "log_id": r["id"]}
    if decision == "reject" and log_id:
        done(log_id, note or "idea rejected", rejected=True)
    return {"ok": True, "key": key, "status": i["status"]}


def _idea_follows_log(row):
    """A log entry opened from an idea carries the idea along: done -> done (effect measured from here)."""
    key = row.get("theme")
    if not key or ":" not in key:
        return
    try:
        with fsutil.locked(INSIGHTS):
            d = _load_insights()
            i = d["ideas"].get(key)
            if not i or i.get("log_id") != row.get("id"):
                return
            st = row.get("status")
            if st == "done":
                i.update(status="done", done_t=time.time(), count_at_done=i.get("evidence", {}).get("count", 0))
            elif st == "rejected":
                i["status"] = "rejected"
            elif st in ("open", "noted"):
                i["status"] = "accepted"
                i.pop("effect", None)
            _save_insights(d)
    except OSError:
        pass


PILLARS = (   # docs/DIRECTION.md section 2; the first match wins
    ("P6", r"slow|speed|fast|faster|seconds|time budget|minutes|latency"),
    ("P4", r"motion|joint|hinge|slide|drag|chain|kinemat|animat"),
    ("P2", r"librar|standard|strojtab|table|\bstd\b|family|washer|screw|bearing|sheet"),
    ("P3", r"check|collision|collide|attach|access|retain|review|insight|inspect|float|fault|verify"),
    ("P5", r"lesson|learn|memory|recipe|orient|self-enhance|know-?how|correction"),
    ("P1", r"view|picture|measure|query|section|viewer|solidcraft|tool|compute"),
)
KIND_PILLAR = {"compute": "P1", "tool": "P1", "library": "P2", "knowhow": "P5", "automation": "P6", "workflow": "P5",
               "code": "P3"}


def pillar_of(idea):
    """The pillar of docs/DIRECTION.md an idea serves: from its key and title, else from its kind."""
    text = f"{idea.get('key', '')} {idea.get('title', '')}".lower()
    for p, rx in PILLARS:
        if re.search(rx, text):
            return p
    return KIND_PILLAR.get(idea.get("kind"), "P5")


def roadmap(limit=15):
    """What to build next, in order: accepted ideas first (value per effort), then the strongest new ones; grouped
    by where the change goes (cadtools, cli, skill, design-rules, hook, viewer)."""
    d = _load_insights()
    xs = [i for i in d["ideas"].values() if i.get("status") in ("accepted", "new") and not i.get("stale")]
    xs.sort(key=lambda i: (i.get("status") != "accepted", -i.get("score", 0) / EFFORT_W.get(i.get("effort") or "M", 2.0)))
    steps = []
    for n, i in enumerate(xs[:limit], 1):
        steps.append({"step": n, "key": i["key"], "status": i["status"], "pillar": pillar_of(i),
                      "kind": KIND_LABEL.get(i["kind"], i["kind"]),
                      "target": i.get("target"), "effort": i.get("effort") or "?", "title": i["title"],
                      "value": round(i.get("score", 0) / EFFORT_W.get(i.get("effort") or "M", 2.0), 1),
                      "proposal": (i.get("refined") or i.get("proposal") or "")[:240]})
    done_ = [{"key": i["key"], "title": i["title"], "effect": i.get("effect")} for i in d["ideas"].values()
             if i.get("status") == "done"]
    return {"steps": steps, "done": done_[:20]}
