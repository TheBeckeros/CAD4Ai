"""Solution memory: what was solved once is known the next time (docs/design/2026-12-13-solution-memory-design.md).

A case is a failure of a script, a test or a cad4ai command, with the cause, the fix that worked, what was tried and did
not help, and the regression test. A measure keeps the outcome of an optimisation or a test run. A recipe keeps a
procedure a session worked out (when it applies, the steps, the pitfalls). The hooks capture failures and passes and
bring known cases and recipes back by themselves; `cad4ai self-enhance solved | cases | recipe` write and search.
The store is private: ~/.CAD4Ai/self-enhance/cases.jsonl (never the plugin repository)."""
import json
import os
import re
import time

from . import fsutil

APP_HOME = os.environ.get("CAD4AI_HOME") or os.path.join(os.path.expanduser("~"), ".CAD4Ai")
STORE = os.path.join(APP_HOME, "self-enhance", "cases.jsonl")
PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SIMILAR = 0.6
SYMPTOM = 300
TEST_TODO = "add a regression test (viewer/tests or benchmark/faults) and pass --test"

ERR = re.compile(r"^\s*((?:[\w.]+\.)?[A-Za-z_]\w*(?:Error|Exception|Failure|Interrupt|NotDone|Fail)\b.*)$")
RUNNER = re.compile(r"^(ok|FAIL)\s+(\S+\.(?:py|mjs|js))\b")
CAD4AI = re.compile(r"cad4ai(?:\.py)?[\"']?\s+([a-z][a-z-]+)")
PYFILE = re.compile(r"python[0-9.]*(?:\.exe)?[\"']?\s+(?:-\w+\s+)*[\"']?([^\s\"']+\.py)\b", re.I)


# ---------------------------------------------------------------- signatures

def normalize(line):
    """A failure line without what differs between runs: paths, numbers, hex ids, long quoted text."""
    s = str(line).strip()
    s = re.sub(r"[A-Za-z]:[\\/][^\s\"',;)]*", "<p>", s)
    s = re.sub(r"(?<![\w<])(?:\.{0,2}/)?(?:[\w.\-]+/)+[\w.\-]+", "<p>", s)
    s = re.sub(r"0x[0-9a-fA-F]+", "<h>", s)
    # quoted text left to right, pair by pair: short keys like 'axis' stay, long or spaced text becomes <s>
    s = re.sub(r"([\"'])(.*?)\1", lambda m: m.group(0) if len(m.group(2)) <= 30 and not re.search(r"\s", m.group(2))
               else "<s>", s)
    s = re.sub(r"(?<![\w<])[-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?", "<n>", s)
    return re.sub(r"\s+", " ", s).lower()


def tokens(text):
    return set(re.findall(r"[a-z_][a-z0-9_]+", normalize(text)))


NEAR_MIN_TOKENS = 4   # a message shorter than this identifies nothing by itself: exact matches only


def _jaccard(a, b):
    a, b = tokens(a), tokens(b)
    if len(a) < NEAR_MIN_TOKENS or len(b) < NEAR_MIN_TOKENS:
        return 0.0
    return len(a & b) / len(a | b)


def _sig(line, subject):
    """A message of two words or less ("AssertionError", "KeyError: 'id'") belongs to its script / test / command."""
    n = normalize(line)
    return (subject + "|" + n) if len(tokens(line)) <= 2 else n


# ---------------------------------------------------------------- parsing a command's output

def _subject(command, cwd=""):
    m = CAD4AI.search(command or "")
    if m:
        return "cad4ai:" + m.group(1)
    for m in PYFILE.finditer(command or ""):
        p = m.group(1)
        if os.path.basename(p) in ("run_all.py",):
            continue
        if cwd and os.path.isabs(p):   # the same script by any spelling: its path below cwd
            try:
                rel = os.path.relpath(p, cwd)
                p = rel if not rel.startswith("..") else p
            except ValueError:
                pass
        return "script:" + p.replace("\\", "/").lstrip("./")
    return None


def _symptom(lines, i):
    return "\n".join(x.rstrip() for x in lines[max(0, i - 2):i + 1])[-SYMPTOM:]


def _traceback_error(lines):
    """The exception line that ends the last traceback (the first not indented error line after it), not a handled
    message the program printed later."""
    start = max((i for i, ln in enumerate(lines) if ln.startswith("Traceback")), default=-1)
    for i in range(start + 1, len(lines)):
        if lines[i][:1] not in (" ", "\t") and ERR.match(lines[i]):
            return lines[i].strip(), i
    return _last_error(lines)


def _last_error(lines):
    for i in range(len(lines) - 1, -1, -1):
        m = ERR.match(lines[i])
        if m:
            return m.group(1).strip(), i
    return None, -1


def parse(output, command="", cwd="", failed=False):
    """Failures and passes in the output of one command -> {"failures": [{sig, subject, kind, symptom}], "passes": [..]}.
    Only a test runner's FAIL lines, a Python traceback or a cad4ai {"ok": false} count as failures. failed=True (the
    command exited with an error): nothing in it counts as a pass."""
    r = _parse(output, command, cwd)
    if failed:
        r["passes"] = []
    return r


def _parse(output, command, cwd):
    text = str(output or "")
    lines = text.splitlines()
    fails, passes = [], []
    marks = [(i, m.group(1), m.group(2)) for i, ln in enumerate(lines) for m in [RUNNER.match(ln)] if m]
    if marks:
        for k, (i, state, name) in enumerate(marks):
            subject = "test:" + os.path.basename(name)
            if state == "ok":
                passes.append(subject)
                continue
            end = marks[k + 1][0] if k + 1 < len(marks) else len(lines)
            err, j = _last_error(lines[i + 1:end])
            line = err or "failed"
            fails.append({"sig": subject + "|" + normalize(line), "subject": subject, "kind": "test",   # per test file
                          "symptom": _symptom(lines[i + 1:end], j) if err else lines[i][:SYMPTOM]})
        return {"failures": fails, "passes": passes}
    subject = _subject(command, cwd)
    if subject and subject.startswith("cad4ai:"):
        m = re.search(r'"ok"\s*:\s*false.*?"error"\s*:\s*"((?:[^"\\]|\\.)*)"', text, re.S)
        if m:
            line = m.group(1)
            fails.append({"sig": subject + "|" + normalize(line), "subject": subject, "kind": "error",
                          "symptom": line[:SYMPTOM]})
            return {"failures": fails, "passes": passes}
    if "Traceback" not in text:   # its head cut off (| tail -3): the end of a traceback still shows it
        tail = [ln for ln in lines if ln.strip()][-6:]
        for k in range(len(tail) - 1, 0, -1):
            if ERR.match(tail[k]) and tail[k][:1] not in (" ", "\t") and any(
                    re.match(r"^\s*(\^[\^~]*|File \".*\", line \d+)", x) for x in tail[:k]):
                text, lines = "Traceback (cut)\n" + "\n".join(tail[:k + 1]), ["Traceback (cut)"] + tail[:k + 1]
                break
    if "Traceback" in text:
        err, i = _traceback_error(lines)
        start = max((k for k, ln in enumerate(lines) if ln.startswith("Traceback")), default=-1)
        first = next((re.match(r'\s*File "([^"]+)"', ln) for ln in lines[start + 1:] if ln.lstrip().startswith('File "')),
                     None)
        if first and first.group(1) in ("<string>", "<stdin>"):
            subject = "inline python"   # a `python -c` / heredoc of the pipeline failed, not the command before it
        if err:
            fails.append({"sig": _sig(err, subject or "command"), "subject": subject or "command", "kind": "error",
                          "symptom": _symptom(lines, i)})
            return {"failures": fails, "passes": passes}
    # a traceback whose exception line was cut off is no pass; an inline python is never a subject that "passes"
    if subject and subject != "inline python" and "Traceback" not in text:
        passes.append(subject)
    return {"failures": fails, "passes": passes}


# ---------------------------------------------------------------- the store

def _read():
    out = []
    try:
        with open(STORE, encoding="utf-8") as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(r, dict) and "id" in r:
                    out.append(r)
    except OSError:
        pass
    return out


def _write(rows):
    fsutil.atomic_write(STORE, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


class Busy(RuntimeError):
    """The store is locked by another process for longer than a hook may wait."""


LOCK_WAIT = 2.0     # seconds a writer waits for the store
LOCK_STALE = 30.0   # a lock this old belongs to a dead process (a write takes milliseconds)


def _store_lock(fn):
    """Short exclusive access to the store: wait LOCK_WAIT s at most (a hook must not stall a tool call), take over a
    lock older than LOCK_STALE s, otherwise raise Busy."""
    import functools
    from . import core

    @functools.wraps(fn)
    def inner(*a, **k):
        lf = fsutil.lock_file(STORE)
        os.makedirs(os.path.dirname(lf), exist_ok=True)
        end = time.time() + LOCK_WAIT
        fd, res = core.lock(lf, lambda: "busy" if time.time() > end else None, stale=LOCK_STALE)
        if fd is None and res == "busy":
            raise Busy(f"the solution memory is locked by another process ({lf})")
        try:
            return fn(*a, **k)
        finally:
            core.unlock(fd, lf)
    return inner


def _scope(cwd):
    try:
        return "plugin" if os.path.normcase(os.path.abspath(cwd or "")).startswith(os.path.normcase(PLUGIN)) else "model"
    except (TypeError, ValueError):
        return "model"


def _next_id(rows):
    return max((r["id"] for r in rows), default=0) + 1


@_store_lock
def observe(fail, cwd):
    """Open the case of this failure, or count it again (same signature = same case)."""
    rows, now = _read(), time.time()
    c = next((r for r in rows if r.get("kind") in ("error", "test") and r.get("sig") == fail["sig"]), None)
    if c is None:
        c = {"id": _next_id(rows), "sig": fail["sig"], "kind": fail.get("kind", "error"), "subjects": [],
             "scope": _scope(cwd), "project": os.path.basename(os.path.normpath(cwd or "")) or "?", "first": now,
             "seen": 0, "status": "open", "symptom": fail.get("symptom", "")[:SYMPTOM], "cause": "", "fix": "",
             "tried": [], "test": "", "solved_n": 0}
        rows.append(c)
    c["seen"] = c.get("seen", 0) + 1
    c["last"] = now
    if fail.get("subject") and fail["subject"] not in c["subjects"]:
        c["subjects"] = (c["subjects"] + [fail["subject"]])[-8:]
    _write(rows)
    return c


def get(cid):
    return next((r for r in _read() if r["id"] == int(cid)), None)


def recall(sig, limit=2):
    """Solved cases for a failure: the same signature first, then similar ones (word overlap >= SIMILAR)."""
    rows = [r for r in _read() if r.get("status") == "solved" and r.get("kind") in ("error", "test")]
    exact = [r for r in rows if r.get("sig") == sig]
    near = sorted(((r, _jaccard(sig, r.get("sig", ""))) for r in rows if r.get("sig") != sig), key=lambda x: -x[1])
    return (exact + [r for r, s in near if s > SIMILAR])[:limit]


def open_for(subject, cwd, days=7, rows=None):
    """Open cases of this subject seen within `days` in this folder (or anywhere in the plugin)."""
    since, scope, proj = time.time() - days * 86400, _scope(cwd), os.path.basename(os.path.normpath(cwd or ""))
    return [r for r in (rows if rows is not None else _read()) if r.get("status") == "open"
            and subject in r.get("subjects", []) and r.get("last", 0) >= since
            and (r.get("project") == proj or (scope == "plugin" == r.get("scope")))]


def open_for_many(subjects, cwd, days=7):
    """open_for for many subjects with one read of the store (a test runner reports 100+ passes)."""
    rows = [r for r in _read() if r.get("status") == "open"]
    out, seen = [], set()
    for s in subjects:
        for r in open_for(s, cwd, days, rows):
            if r["id"] not in seen:
                seen.add(r["id"])
                out.append((s, r))
    return out[:50]


@_store_lock
def prune(open_days=90, dismissed_days=30, state_days=14):
    """Drop open cases unseen for `open_days`, dismissed ones after `dismissed_days` (solved cases, measures and
    recipes stay), and per-session hook state files older than `state_days`. -> number of cases removed."""
    now, rows = time.time(), _read()
    keep = [r for r in rows if not (
        (r.get("status") == "open" and r.get("last", now) < now - open_days * 86400)
        or (r.get("status") == "dismissed" and r.get("last", now) < now - dismissed_days * 86400))]
    if len(keep) != len(rows):
        _write(keep)
    for kind in ("memory", "explore", "recipes", "oriented"):
        d = os.path.join(APP_HOME, "cache", "hook", kind)
        try:
            for e in os.scandir(d):
                if e.stat().st_mtime < now - state_days * 86400:
                    os.remove(e.path)
        except OSError:
            pass
    return len(rows) - len(keep)


@_store_lock
def solve(cid, cause="", fix="", tried=None, test="", failed=False, dismiss=False):
    """Record how a case was solved; failed=True: the fix did not hold, the case opens again with the fix in `tried`;
    dismiss=True: not a real problem (a planned failing step, a typo), never recalled or asked about again."""
    rows = _read()
    c = next((r for r in rows if r["id"] == int(cid)), None)
    if c is None:
        return {"ok": False, "error": f"no case {cid} (cad4ai self-enhance cases)"}
    if dismiss:
        c["status"], c["cause"] = "dismissed", cause or c.get("cause", "")
    elif failed:
        if c.get("fix"):
            c["tried"] = c.get("tried", []) + [c["fix"]]
        c["fix"], c["status"] = "", "open"
    else:
        c["cause"] = cause or c.get("cause", "")
        c["fix"] = fix or c.get("fix", "")
        c["status"], c["solved_t"] = "solved", time.time()
        c["solved_n"] = c.get("solved_n", 0) + 1
    c["tried"] = list(dict.fromkeys(c.get("tried", []) + [t for t in (tried or []) if t]))
    if test:
        c["test"] = test
    _write(rows)
    todo = [TEST_TODO] if (c["status"] == "solved" and c.get("scope") == "plugin" and c.get("kind") != "measure"
                           and not c.get("test")) else []
    return {"ok": True, "case": c, "todo": todo}


@_store_lock
def measure(subject, summary, evidence=None):
    """The outcome of an optimisation or a test run, one record per subject (the newest), with a run count."""
    rows, now = _read(), time.time()
    c = next((r for r in rows if r.get("kind") == "measure" and r.get("subjects") == [subject]), None)
    if c is None:
        c = {"id": _next_id(rows), "kind": "measure", "subjects": [subject], "first": now, "seen": 0,
             "status": "solved", "sig": "measure|" + subject}
        rows.append(c)
    c.update(last=now, seen=c.get("seen", 0) + 1, symptom=str(summary)[:SYMPTOM], evidence=evidence or {})
    _write(rows)
    return c


def _text(r):
    return " ".join(str(r.get(k, "")) for k in ("sig", "symptom", "cause", "fix", "title", "when", "tool")) + " " + \
        " ".join(r.get("tried", []) + r.get("steps", []) + r.get("pitfalls", []) + r.get("subjects", []))


def _stems(words):
    from . import orient
    return orient._stems(words)


def search(words, limit=8, kinds=None, status=None):
    """Cases, measures and recipes that mention the words (accents folded, stems), best first; `status` filters before
    the limit (open cases must not crowd the solved ones out)."""
    from . import orient
    ws = _stems(words)
    if not ws:
        return []
    scored = []
    for r in _read():
        if (kinds and r.get("kind") not in kinds) or (status and r.get("status") != status):
            continue
        hay = orient.fold(_text(r))
        n = sum(1 for w in ws if w in hay)
        if n:
            scored.append((n + (0.5 if r.get("status") == "solved" else 0), r))
    scored.sort(key=lambda x: (-x[0], -x[1].get("last", 0)))
    return [r for _, r in scored[:limit]]


def _date(t):
    return time.strftime("%Y-%m-%d", time.localtime(t)) if t else "?"


def hint(c):
    """One line for Claude: how often, when, the cause, what worked, what did not, the test."""
    parts = [f"case {c['id']} seen {c.get('seen', 1)}x (last {_date(c.get('last'))})"]
    if c.get("cause"):
        parts.append("cause: " + c["cause"])
    if c.get("fix"):
        parts.append("worked: " + c["fix"])
    if c.get("tried"):
        parts.append("did not help: " + "; ".join(c["tried"]))
    if c.get("test"):
        parts.append("test: " + c["test"])
    return " | ".join(parts)


# ---------------------------------------------------------------- recipes: procedures a session worked out

EXPLORE_MIN_CALLS = 8      # calls of one tool family in a session ...
EXPLORE_MIN_SIGNALS = 2    # ... with this many failures or look-ups = the session worked out how it is done
EXPLORE_MIN_PROBES = 3     # probe scripts in a scratch folder
LOOKUP = re.compile(r"find_commands|skill_reference|describe|list_tools|_guide|reference$|help$", re.I)
SCRATCH = re.compile(r"scratchpad|[\\/]te?mp[\\/]|AppData[\\/]Local[\\/]Temp", re.I)
SKIP_FAMILIES = ("ccd_", "claude-artifacts", "1a59c906")   # the app's own tools, not something to learn


def family(tool_name, command=""):
    """The tool family a call belongs to: mcp__solidcraft__x -> solidcraft, a `cad4ai motion ..` command -> cad4ai:motion."""
    m = re.match(r"mcp__([^_].*?)__", tool_name or "")
    if m:
        fam = m.group(1)
        return None if fam.startswith(SKIP_FAMILIES) else fam
    if tool_name in ("Bash", "PowerShell"):
        m = CAD4AI.search(command or "")
        if m and m.group(1) not in ("self-enhance", "can"):
            return "cad4ai:" + m.group(1)
    return None


@_store_lock
def recipe(title, when, tool, steps, pitfalls=None, evidence="", rid=None):
    """Keep a procedure: when it applies, the steps, the pitfalls. Same title and tool (or rid) = update."""
    rows, now = _read(), time.time()
    sig = "recipe|" + (tool or "").lower() + "|" + normalize(title)
    r = next((x for x in rows if x.get("kind") == "recipe" and (x["id"] == rid or x.get("sig") == sig)), None)
    if r is None:
        r = {"id": _next_id(rows), "kind": "recipe", "first": now, "used": 0, "worked": 0, "failed": 0, "seen": 1}
        rows.append(r)
    r.update(sig=sig, title=title, when=when, tool=(tool or "").lower(), steps=list(steps or []),
             pitfalls=list(pitfalls or r.get("pitfalls") or []), evidence=evidence or r.get("evidence", ""),
             status="solved", last=now, subjects=[(tool or "").lower()])
    _write(rows)
    return r


@_store_lock
def recipe_feedback(rid, worked, note=""):
    """A recalled recipe was followed: it worked (counts toward promotion into the skill) or a step was wrong."""
    rows = _read()
    r = next((x for x in rows if x["id"] == int(rid) and x.get("kind") == "recipe"), None)
    if r is None:
        return {"ok": False, "error": f"no recipe {rid}"}
    r["worked" if worked else "failed"] = r.get("worked" if worked else "failed", 0) + 1
    if note:
        r["pitfalls"] = r.get("pitfalls", []) + [note]
    r["last"] = time.time()
    _write(rows)
    return r


def recipes_for(text="", tool="", limit=2):
    """Recipes for a prompt (2+ shared stems, or the tool's name in it) or for a tool family."""
    from . import orient
    out = []
    ws = set(_stems([text])) if text else set()
    hay_text = orient.fold(text or "")
    for r in _read():
        if r.get("kind") != "recipe":
            continue
        if tool and r.get("tool") == tool.lower():
            out.append((10, r))
            continue
        if ws:
            fields = orient.fold(" ".join([r.get("title", ""), r.get("when", ""), r.get("tool", "")]))
            n = sum(1 for w in ws if w in fields)
            if n >= 2 or (r.get("tool") and len(r["tool"]) > 3 and r["tool"].split(":")[-1] in hay_text and n >= 1):
                out.append((n, r))
    out.sort(key=lambda x: (-x[0], -x[1].get("worked", 0)))
    return [r for _, r in out[:limit]]


def recipe_text(r):
    steps = " ".join(f"{i}. {s}" for i, s in enumerate(r.get("steps", []), 1))
    pit = "; ".join(r.get("pitfalls", []))
    return (f"[CAD4Ai recipe #{r['id']}] {r.get('title')} ({r.get('tool')}; worked {r.get('worked', 0)}x) - when: "
            f"{r.get('when')}. Steps: {steps}" + (f". Pitfalls: {pit}" if pit else "") +
            f". After following it: cad4ai self-enhance recipe {r['id']} --worked (or --failed --evidence 'which step')")


TOOL_ARG = re.compile(r"--tool[ =][\"']?([\w:.\-]+)")


def exploration(path, offset=0, counts=None):
    """Per tool family from byte `offset` of a transcript: calls, failed, lookups; plus probe scripts. Only complete
    lines are read (the last one may still be written). -> (counts, offset after the last complete line, families
    recorded with `self-enhance recipe|learn --tool <family>`)"""
    counts = counts or {}
    ids, recorded, end = {}, set(), offset
    try:
        with open(path, "rb") as fh:
            fh.seek(offset)
            for raw in fh:
                if not raw.endswith(b"\n"):
                    break
                end += len(raw)
                if b'"tool_use"' not in raw and b'"tool_result"' not in raw:
                    continue
                try:
                    e = json.loads(raw.decode("utf-8", "replace"))
                except ValueError:
                    continue
                for b in ((e.get("message") or {}).get("content") or []):
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use":
                        name, inp = b.get("name") or "", b.get("input") or {}
                        cmd = str(inp.get("command", ""))
                        if "self-enhance recipe" in cmd or "self-enhance learn" in cmd:
                            recorded |= {m.group(1).lower() for m in TOOL_ARG.finditer(cmd)}
                            continue
                        if any(SCRATCH.search(m.group(1)) for m in PYFILE.finditer(cmd)):
                            c = counts.setdefault("probe scripts", {"calls": 0, "failed": 0, "lookups": 0})
                            c["calls"] += 1
                        fam = family(name, cmd)
                        if not fam:
                            continue
                        c = counts.setdefault(fam, {"calls": 0, "failed": 0, "lookups": 0})
                        c["calls"] += 1
                        if LOOKUP.search(name) or "--help" in cmd:
                            c["lookups"] += 1
                        ids[b.get("id")] = fam
                    elif b.get("type") == "tool_result" and b.get("is_error") and b.get("tool_use_id") in ids:
                        counts[ids[b["tool_use_id"]]]["failed"] += 1
    except OSError:
        pass
    return counts, end, recorded


def explored(counts):
    """Families whose use in this session looks like working something out."""
    out = []
    for fam, c in counts.items():
        if fam == "probe scripts":
            if c["calls"] >= EXPLORE_MIN_PROBES:
                out.append(fam)
        elif c["calls"] >= EXPLORE_MIN_CALLS and c["failed"] + c["lookups"] >= EXPLORE_MIN_SIGNALS:
            out.append(fam)
    return out


def review_items():
    rows = _read()
    return {"plugin_without_test": [{"id": r["id"], "sig": r.get("sig", "")[:100]} for r in rows
                                    if r.get("status") == "solved" and r.get("scope") == "plugin"
                                    and r.get("kind") in ("error", "test") and not r.get("test")],
            "make_permanent": [{"id": r["id"], "seen": r.get("seen"), "sig": r.get("sig", "")[:100]} for r in rows
                               if r.get("status") == "solved" and r.get("kind") in ("error", "test")
                               and (r.get("seen", 0) >= 3 or r.get("solved_n", 0) >= 2)],
            "recipes_to_skill": [{"id": r["id"], "title": r.get("title"), "tool": r.get("tool"), "worked": r.get("worked")}
                                 for r in rows if r.get("kind") == "recipe" and r.get("worked", 0) >= 2
                                 and not r.get("promoted")]}
