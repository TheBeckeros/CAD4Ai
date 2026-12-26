"""Self-enhance miners: what the work leaves behind, turned into ranked, evidence-backed improvement ideas.

The log (selfenhance.py) holds what Claude chose to report. The miners find what nobody reported:
  transcripts  ~/.claude/projects/*/*.jsonl  throwaway Python (what Claude computes by hand), cad4ai usage and errors,
                                             tool errors, user corrections, model-script rebuild churn
  scripts      CadQuery scripts in Documents/Desktop: helpers repeated across projects, reimplementations of
                                             cadtools functions, standard parts without the library
  hooklog      lint rules and doctor categories that keep firing
Everything stays on this PC; evidence keeps only short snippets. Each transcript file is parsed once
(cache keyed by size + mtime), so a daily run costs seconds.

An idea: {key, kind, title, proposal, target, existing, evidence{count, sessions, projects, examples, last}, score}.
Kinds: compute (hand it to the PC), tool (new command), library (cadtools function), knowhow (skill / design rule /
the tool exists but is not used), automation (repeated chore), workflow, code. selfenhance.analyze() merges them into
insights.json with a status and a trend.
"""
import ast
import glob
import hashlib
import json
import os
import re
import time
from collections import Counter, defaultdict

from . import core

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the repo / plugin root
VIEWER = os.path.join(PLUGIN, "viewer")
CLAUDE_PROJECTS = os.environ.get("CAD4AI_TRANSCRIPTS") or os.path.join(os.path.expanduser("~"), ".claude", "projects")
CACHE = os.path.join(core.APP_HOME, "self-enhance", "mine-cache")
FEAT_VERSION = 9      # bump when the per-session features change: the cache is rebuilt
SCRATCH = re.compile(r"scratchpad|[\\/]te?mp[\\/]|AppData[\\/]Local[\\/]Temp", re.I)   # where probe scripts are lost
# where a lesson is kept: a reference file of a skill (not a line in SKILL.md), a benchmark with its README
KEPT = re.compile(r"[\\/](skills[\\/][^\\/]+[\\/](?!SKILL\.md)[^\\/]+\.md|benchmark[\\/][^\\/]+[\\/]README\.md)$", re.I)
SNIP = 160

# ---------------------------------------------------------------- topics of throwaway scripts
# (key, title, regex on the code, existing tool or None, kind, target, proposal when no tool exists)
CQ = r"importStep|cq\.|Workplane|cadquery|\.cad4ai"
# (key, title, regex, min distinct hits, needs CadQuery in the script, existing tool or None, kind, target, proposal)
TOPICS = [
    ("stress", "strength / stress / deflection by hand", r"\bMPa\b|sigma|stress|napětí|napeti|bending moment|ohybov|deflection|"
     r"průhyb|pruhyb|section modulus|modul průřezu|moment of inertia|safety factor|bezpečnost|\bWo\b|\bWk\b|\bJp\b", 2, False,
     "cad4ai fem / cadtools.strojtab", "compute", "cadtools",
     "cadtools.strojtab: beam / shaft / plate formulas with units and the safety factor (one call instead of a script)"),
    ("bolt", "bolt / thread / preload calculation", r"preload|předpětí|predpeti|tightening torque|utahovací|utahovaci|"
     r"thread stripping|stress area|\bAs\s*=|zašroubov|engagement length", 1, False, "cadtools.strojtab", "compute", "cadtools",
     "strojtab bolt check: preload, torque, engagement length, shear / tension in one function"),
    ("fit", "tolerance / fit / stack-up by hand", r"\bH7\b|\bh6\b|\bg6\b|\bp6\b|\bk6\b|tolerance|toleranc|lícov|licov|uložení|"
     r"ulozeni|stack.?up|clearance fit|interference fit", 2, False, "cad4ai stack / strojtab", "compute", "cadtools",
     "fit / tolerance tables + stack-up as one call (cad4ai stack covers 1-D)"),
    ("kinematics", "kinematics / ratios / speeds by hand", r"atan2|\brpm\b|ot/min|otáčk|otack|gear ratio|převodov|prevodov|"
     r"\bstroke\b|zdvih|linkage|angular velocity|úhlov\w+ rychlost|crank|klikov", 2, False, "cad4ai motion", "compute", "cli",
     "cad4ai kin: ratio / speed / stroke / linkage angles from the model's joints"),
    ("mass", "mass / centre of gravity / inertia", r"density|hustot|centre of gravity|center of mass|těžiš|tezis|"
     r"moment of inertia", 1, True, "cad4ai mass", "knowhow", "skill", None),
    ("measure", "geometry measured with an ad-hoc CadQuery script", r"BoundingBox\(|\.Volume\(|\.Center\(|\.Area\(|BoundBox|"
     r"\.findSolid|distance\(", 1, True, "cad4ai summary / dist / holes / section", "knowhow", "skill", None),
    ("interference", "interference / clearance by hand", r"\.intersect\(|\.common\(|interfer|kolize|collid", 1, True,
     "cad4ai collide / dist", "knowhow", "skill", None),
    ("standards", "standard part sizes looked up or typed by hand", r"\bISO\s?\d{3,5}|\bDIN\s?\d{2,5}|\b6[0-3]0\d\b|bearing|"
     r"ložisk|lozisk|washer|podložk|circlip", 2, False, "cad4ai std / cadtools.lib_*", "knowhow", "skill", None),
    ("sheet", "sheet metal unfolding / bend allowance by hand", r"k.?factor|unfold|rozvin|flat pattern|bend allowance|"
     r"bend deduction", 1, False, "cadtools.sheet", "knowhow", "skill", None),
    ("model-json", "model side files edited by script (parts / motion / explode json)",
     r"parts\.json|motion\.json|explode\.json|json\.loads?\(|json\.dumps?\(", 2, False, None, "automation", "cli",
     "cad4ai commands that set one field of parts/motion/explode json (no load-edit-dump script each time)"),
    ("viewer-probe", "viewer / server probed by a script", r"127\.0\.0\.1|localhost:\d|urlopen|requests\.(?:get|post)", 2, False, None,
     "automation", "cli", "a cad4ai command for the server call that keeps being scripted"),
    ("text-edit", "files patched by a Python script", r"\.replace\(|re\.sub\(|write_text\(|open\([^)]*['\"]w['\"]", 2, False,
     None, "workflow", "skill", "the Edit tool, or one CRLF-safe patch helper (exactly one hit), instead of scripted edits"),
    ("step-io", "STEP / mesh conversion by script", r"importStep|exportStep|exportStl|trimesh|STEPControl", 1, True,
     "cad4ai summary / convert / export", "knowhow", "skill", None),
    ("sweep", "parameter sweep / trial values in a loop", r"for\s+\w+\s+in\s+(?:range|np\.linspace|\[)[^\n]*:\s*\n?[^\n]*"
     r"(?:cq\.|Workplane|build|solve)", 1, False, "cad4ai optimize", "compute", "cli",
     "cad4ai optimize over the model's UPPER_CASE parameters"),
]
_TOPIC_RE = [(t[0], re.compile(t[2], re.I | re.M), t[3], t[4]) for t in TOPICS]
TOPIC = {t[0]: t for t in TOPICS}
_CQ = re.compile(CQ)
MAX_LINES = 120          # longer code is a program, not a throwaway check

CORRECTION = re.compile(
    r"^(ne[,!. ]|nene\b)|\b(špatně|spatne|to není|neni to|není to|nesedí|nesedi|nefunguj\w*|nedrží|nedrzi|chybí|chybi|"
    r"blbě|blbe|nesmysl|nedává smysl|nedava smysl|to nemá|to nema|já jsem chtěl|ja jsem chtel|jsem chtěl|jsem chtel|"
    r"ale já|ale ja\b|zapomněl|zapomnel|ignoroval|pořád|porad|wrong|that's not|not what i|why did you)\b|^proč\b|^proc\b", re.I)
CALL = re.compile(r"\.?([A-Za-z_][A-Za-z0-9_]*)\(")
BORING = {"print", "len", "open", "range", "round", "float", "int", "str", "list", "dict", "set", "sorted", "sum", "max", "min",
          "abs", "enumerate", "zip", "isinstance", "format", "join", "split", "strip", "get", "items", "keys", "values",
          "append", "loads", "load", "dumps", "dump", "read", "write", "lower", "upper", "replace", "startswith", "endswith",
          "exists", "isfile", "isdir", "basename", "dirname", "insert", "expanduser", "getenv", "exit", "map", "filter",
          "any", "all", "tuple", "type", "hasattr", "getattr", "setdefault", "update", "pop", "decode", "encode", "search",
          "match", "findall", "sub", "compile", "group", "path", "reconfigure", "listdir", "walk", "time", "sleep"}
CAD_HINT = re.compile(r"cad4ai|cadquery|cadtools|Workplane|\.cad4ai\b|\.step\b", re.I)


# ---------------------------------------------------------------- transcripts -> per-session features
def _ts(s):
    try:
        return time.mktime(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")) if s else 0.0
    except (ValueError, TypeError):
        return 0.0


def _project(path, cwd):
    if cwd:
        return os.path.basename(cwd.rstrip("\\/")) or cwd
    d = os.path.basename(os.path.dirname(path))
    return d.split("-")[-1] or d


def _code_of(name, inp):
    """Python source a tool call ran or wrote as a throwaway: `python -c "..."`, `python - <<EOF`, or a .py written to a
    scratch / temp folder."""
    if name in ("Bash", "PowerShell"):
        cmd = str(inp.get("command", ""))
        if not re.search(r"\bpython[0-9.]*(\.exe)?\b", cmd, re.I):
            return None
        m = re.search(r"<<-?\s*'?\"?(\w+)'?\"?\s*\n(.*?)\n\1\b", cmd, re.S)
        if m:
            return m.group(2)
        m = re.search(r"python[0-9.]*(?:\.exe)?\"?\s+(?:-\w\s+)*-c\s+(\"(?:[^\"\\]|\\.)*\"|'[^']*')", cmd, re.S | re.I)
        if m:
            return m.group(1)[1:-1]
        m = re.search(r"@'\s*\n(.*?)\n'@\s*\|\s*python", cmd, re.S)      # PowerShell here-string piped to python
        return m.group(1) if m else None
    if name == "Write":
        fp = str(inp.get("file_path", "")).lower()
        if fp.endswith(".py") and re.search(r"scratch|[\\/]te?mp[\\/]|probe|check_|tmp_|_tmp", fp):
            return str(inp.get("content", ""))
    return None


def _sig(code):
    calls = Counter(c for c in CALL.findall(code) if c not in BORING and len(c) > 2)
    return [c for c, _ in calls.most_common(6)]


def topics_of(code):
    """{topic: the line that matched} for the topics with enough distinct hits."""
    out, cq = {}, bool(_CQ.search(code))
    for k, rx, need, needs_cq, in _TOPIC_RE:
        if needs_cq and not cq:
            continue
        hits = list(rx.finditer(code))
        if len({h.group(0).lower() for h in hits}) >= need:
            h = hits[0]
            a, b = code.rfind("\n", 0, h.start()) + 1, code.find("\n", h.end())
            out[k] = " ".join(code[a:b if b >= 0 else None].split())[:SNIP]
    if "text-edit" in out:   # a script that patches files carries docs/code as strings: its words are not computations
        out = {k: v for k, v in out.items() if TOPIC[k][6] not in ("compute", "knowhow")}
    return out


def _norm_err(text):
    t = (text or "").strip()
    tb = re.findall(r"^\s*([A-Za-z_.]*(?:Error|Exception)[^\n]{0,90})", t, re.M)
    line = tb[-1] if tb else (t.splitlines()[0] if t else "?")
    line = re.sub(r"[A-Za-z]:\\[^\s'\"]+|/[\w./-]{6,}", "<path>", line)
    line = re.sub(r"\b\d+(\.\d+)?\b", "N", line)
    return line[:90]


def _user_text(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return ""


_UUID = re.compile(r'"uuid":"([0-9a-f-]{8,})"')
_TALK = ('"type":"assistant"', '"type":"user"', '"type": "assistant"', '"type": "user"')


def _uuids(path, first=False):
    """uuids of the messages in a transcript, in order (first: only the first one). A forked or resumed session starts
    with a copy of the old one, each message under its old uuid."""
    out = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            if any(k in ln for k in _TALK):
                m = _UUID.findall(ln)
                if m:
                    out.append(m[-1])      # the entry's own uuid stands behind the message
                    if first:
                        break
    return out


def _copies(paths):
    """{path: uuids already counted in another file} for the sessions that share their beginning."""
    groups = defaultdict(list)
    for p in paths:
        try:
            u = _uuids(p, first=True)
        except OSError:
            continue
        if u:
            groups[u[0]].append(p)
    skip = {}
    for ps in groups.values():
        if len(ps) < 2:
            continue
        seen = set()
        for p in sorted(ps, key=lambda p: (os.path.getctime(p), p)):
            own = set(_uuids(p))
            skip[p] = own & seen
            seen |= own
    return skip


def session_features(path, skip=()):
    """One transcript file -> compact features (cached by size + mtime). skip: uuids of messages that are a copy."""
    st = os.stat(path)
    key = hashlib.sha1(os.path.abspath(path).lower().encode()).hexdigest()[:20]
    sk = hashlib.sha1("".join(sorted(skip)).encode()).hexdigest()[:12] if skip else ""
    cp = os.path.join(CACHE, key + ".json")
    try:
        with open(cp, encoding="utf-8") as f:
            c = json.load(f)
        if c.get("v") == FEAT_VERSION and c.get("size") == st.st_size and c.get("mtime") == st.st_mtime \
                and c.get("skip", "") == sk:
            return c["f"]
    except (OSError, ValueError, KeyError):
        pass
    f = _parse(path, skip)
    os.makedirs(CACHE, exist_ok=True)
    tmp = cp + f".{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"v": FEAT_VERSION, "size": st.st_size, "mtime": st.st_mtime, "skip": sk, "f": f}, fh, ensure_ascii=False)
    os.replace(tmp, cp)
    return f


def _parse(path, skip=()):
    calls = {}           # tool_use id -> (name, cad subcommand, script)
    f = {"t0": 0.0, "t1": 0.0, "project": "", "cad": False, "dev": False, "tools": 0, "users": 0,
         "cad_cmds": Counter(), "cad_errs": Counter(), "inline": [], "errors": Counter(), "runs": Counter(),
         "corrections": [], "edit_fail": 0, "edits_plugin": 0, "edits_model": 0, "slow": [],
         "scratch": set(), "learned": 0, "kept": 0, "ask": "", "web": 0, "n_inline": 0}
    last_files, cwd = [], ""
    # the user's request being worked on: start, prompt, last event, tool calls, busy seconds, seconds per kind of
    # step, the step running now. Gaps over IDLE_S are waiting (for the user, a permission), not work.
    turn = None

    def end_turn():
        # a short, focused request that kept Claude busy for long: where the time went is the path to make cheap
        if turn and turn["busy"] >= SLOW_S and len(turn["text"]) < 400 and not BIG_ASK.search(turn["text"]):
            top = sorted(turn["by"].items(), key=lambda kv: -kv[1])[:3]
            f["slow"].append({"t": turn["t0"], "min": round(turn["busy"] / 60, 1), "calls": turn["calls"],
                              "text": turn["text"][:SNIP], "files": last_files[-3:],
                              "spent": ", ".join(f"{k} {round(v / 60, 1)} min" for k, v in top)})
    with open(path, encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            if '"type":"assistant"' not in ln and '"type":"user"' not in ln and '"type": "assistant"' not in ln \
                    and '"type": "user"' not in ln:
                continue
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if e.get("type") not in ("assistant", "user") or e.get("uuid") in skip:
                continue
            t = _ts(e.get("timestamp"))
            if t:
                f["t0"] = f["t0"] or t
                f["t1"] = t
            cwd = e.get("cwd") or cwd
            c = (e.get("message") or {}).get("content")
            if turn and t:
                gap = t - turn["last"]
                if 0 < gap <= IDLE_S:
                    turn["busy"] += gap
                    turn["by"][turn["step"]] = turn["by"].get(turn["step"], 0) + gap
                turn["last"] = t
            if e["type"] == "assistant" and turn and isinstance(c, list):
                uses = [b for b in c if isinstance(b, dict) and b.get("type") == "tool_use"]
                turn["calls"] += len(uses)
                turn["step"] = _step_kind(uses[-1]) if uses else "thinking / writing"
            elif e["type"] == "user" and turn:
                turn["step"] = "thinking / writing"   # a tool result came back: the model works on it
            if e["type"] == "user" and not e.get("isMeta") and not (
                    isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c)):
                txt = _user_text(c).strip()
                if txt and not txt.startswith("<"):
                    end_turn()
                    turn = {"t0": t, "text": " ".join(txt.split()), "last": t, "calls": 0, "busy": 0.0, "by": {},
                            "step": "thinking / writing"} if t else None
                    f["users"] += 1
                    f["ask"] = f["ask"] or " ".join(txt.split())[:SNIP]
                    if len(txt) < 700 and CORRECTION.search(txt):
                        f["corrections"].append({"t": t, "text": " ".join(txt.split())[:SNIP], "after": last_files[-3:]})
            if not isinstance(c, list):
                continue
            for b in c:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use":
                    f["tools"] += 1
                    name, inp = b.get("name") or "", b.get("input") or {}
                    f["web"] += name in ("WebSearch", "WebFetch")
                    cmd = str(inp.get("command", ""))
                    sub = None
                    m = re.search(r"(?:cad4ai\.py[\"']?|(?:^|[;&|(]\s*)cad4ai)\s+([a-z][a-z-]+)", cmd)
                    if m:
                        sub = m.group(1)
                        f["cad_cmds"][sub] += 1
                        f["cad"] = True
                    script = None
                    if "self-enhance learn" in cmd:
                        f["learned"] += 1
                    for mm in re.finditer(r"python[0-9.]*(?:\.exe)?\"?\s+(?:-\w+\s+)*\"?([^\s\"']+\.py)\b", cmd, re.I):
                        if SCRATCH.search(mm.group(1)) or (SCRATCH.search(cmd) and "/" not in mm.group(1)
                                                           and "\\" not in mm.group(1)):
                            f["scratch"].add(os.path.basename(mm.group(1)))
                        s = os.path.basename(mm.group(1))
                        if not s.startswith(("cad4ai", "cc_hook", "test_", "run_")):
                            script = s
                            f["runs"][s] += 1
                    code = _code_of(name, inp)
                    if code and len(code) > 40 and code.count("\n") < MAX_LINES:
                        tps = topics_of(code)
                        cad = bool(CAD_HINT.search(code))
                        f["cad"] = f["cad"] or cad
                        f["n_inline"] += 1
                        if len(f["inline"]) < 400:
                            first = next((l.strip() for l in code.splitlines()
                                          if l.strip() and not l.strip().startswith(("import", "from", "#", "sys.path"))), "")
                            f["inline"].append({"t": t, "topics": tps, "sig": _sig(code), "cad": cad,
                                                "lines": code.count("\n") + 1, "first": first[:SNIP]})
                    fp = str(inp.get("file_path", ""))
                    if fp and name == "Write" and fp.lower().endswith(".py") and SCRATCH.search(fp):
                        f["scratch"].add(os.path.basename(fp))
                    if fp and name in ("Edit", "Write") and KEPT.search(fp) and not SCRATCH.search(fp):
                        f["kept"] += 1
                    if fp and name in ("Edit", "Write"):
                        if re.search(r"[\\/](viewer|skills|hooks|agents)[\\/]|claude-plugins", fp, re.I):
                            f["edits_plugin"] += 1
                        elif fp.lower().endswith(".py"):
                            f["edits_model"] += 1
                    if fp:
                        last_files = (last_files + [os.path.basename(fp)])[-6:]
                        if fp.lower().endswith(".cad4ai") or ".cad4ai" in fp.lower():
                            f["cad"] = True
                    calls[b.get("id")] = (name, sub, script)
                elif b.get("type") == "tool_result":
                    name, sub, script = calls.get(b.get("tool_use_id"), ("", None, None))
                    if not b.get("is_error"):
                        continue
                    body = b.get("content")
                    body = body if isinstance(body, str) else " ".join(
                        x.get("text", "") for x in body or [] if isinstance(x, dict))
                    if "doesn't want to proceed" in body or "refused permission" in body or "denied" in body[:200]:
                        continue    # the user's choice, not a fault
                    if sub:
                        f["cad_errs"][sub] += 1
                    if name == "Edit" and "not found" in body:
                        f["edit_fail"] += 1
                    f["errors"][f"{name}: {_norm_err(body)}"] += 1
    end_turn()
    f["project"] = _project(path, cwd)
    # a cwd that is not absolute here (a Windows path read on Linux) is not this plugin: abspath would glue it onto
    # the current directory, which may be inside the plugin
    in_plugin = bool(cwd) and ((os.path.isabs(cwd) and os.path.normcase(os.path.normpath(cwd)).startswith(os.path.normcase(PLUGIN)))
                               or bool(re.search(r"claude-plugins|[\\/]plugins?[\\/]", cwd, re.I)))
    # plugin development = working in the plugin AND editing its code more than model scripts (the benchmark models
    # are built inside the plugin repo: those sessions are CAD work)
    f["dev"] = in_plugin and f["edits_plugin"] >= max(1, f["edits_model"])
    f["cad"] = f["cad"] or in_plugin
    for k in ("cad_cmds", "cad_errs", "errors", "runs"):
        f[k] = dict(f[k])
    f["scratch"] = sorted(f["scratch"])[:20]
    f["file"] = os.path.basename(path)
    return f


def sessions(days=90, root=None):
    root = root or CLAUDE_PROJECTS
    since = time.time() - days * 86400
    out, paths = [], []
    for p in glob.glob(os.path.join(root, "*", "*.jsonl")):
        try:
            if os.path.getmtime(p) >= since:
                paths.append(p)
        except OSError:
            continue
    copies = _copies(paths)
    for p in paths:
        try:
            f = session_features(p, copies.get(p, ()))
        except OSError:
            continue
        if f.get("t1", 0) >= since:
            out.append(f)
    return out


# ---------------------------------------------------------------- did a built idea help?
MIN_SESSIONS, MIN_EXPECTED = 5, 5     # less work than this since the change, or fewer cases expected in it, proves nothing


def _exposed(key, ss):
    """The sessions in which the pattern of an idea could show up (the same choice its miner makes)."""
    kind, _, tp = key.partition(":")
    if key.startswith("workflow:err:") or key == "workflow:edit-miss":
        return ss
    if tp in TOPIC:
        own_tests = TOPIC[tp][6] in ("compute", "knowhow")
        return [f for f in ss if f["cad"] and not (f["dev"] and own_tests)]
    if key in ("workflow:rebuild-churn", "workflow:slow-turns"):
        return [f for f in ss if f["cad"] and not f["dev"]]
    return [f for f in ss if f["cad"]]


def rate(key, ss):
    """(cases, tool calls, sessions) of one transcript idea in these sessions, however few the cases are."""
    if key.startswith("workflow:err:") or key == "workflow:edit-miss":
        found = mine_errors(ss, 1)
    elif key == "workflow:rebuild-churn":
        found = mine_churn(ss, 1)
    elif key == "workflow:slow-turns":
        found = mine_slow(ss, 1)
    elif key.startswith("knowhow:corrections"):
        found = mine_corrections(ss, 1)
    elif key == "knowhow:lessons-not-kept":
        found = mine_lessons(ss)
    elif key.partition(":")[2] in TOPIC:
        found = mine_inline(ss, 1)
    else:
        return None                     # a stock (unused commands), not something that happens per piece of work
    ex = _exposed(key, ss)
    n = next((i["evidence"]["count"] for i in found if i["key"] == key), 0)
    return n, sum(f["tools"] for f in ex), len(ex)


def effect(key, since, ss):
    """Cases per 1000 tool calls before and after a change. A count alone says nothing: it grows with the work done.
    A session that was running at the change belongs to neither side."""
    b, a = rate(key, [f for f in ss if f["t1"] <= since]), rate(key, [f for f in ss if f["t0"] > since])
    if not b or not a:
        return None
    r0, r1 = (round(1000 * n / t, 2) if t else 0.0 for n, t, _s in (b, a))
    expected = b[0] * a[1] / b[1] if b[1] else 0
    if not b[0]:
        v = "not measurable"            # no case left from before the change
    elif a[2] < MIN_SESSIONS or expected < MIN_EXPECTED:
        v = "too early"
    else:
        v = "gone" if not a[0] else "better" if r1 < 0.7 * r0 else "slightly better" if r1 < 0.9 * r0 else "not working"
    return {"at_done": r0, "now": r1, "per": "per 1000 tool calls", "cases": [b[0], a[0]], "sessions": [b[2], a[2]], "verdict": v}


# ---------------------------------------------------------------- the CLI's own commands
def cli_commands():
    try:
        with open(os.path.join(VIEWER, "cad4ai.py"), encoding="utf-8") as f:
            return sorted(set(re.findall(r'add\("([a-z-]+)", cmd_', f.read())))
    except OSError:
        return []


def library_functions():
    """Public top-level functions of cadtools (name -> module)."""
    out = {}
    base = os.path.join(VIEWER, "cadtools")
    for p in glob.glob(os.path.join(base, "*.py")) + glob.glob(os.path.join(base, "*", "*.py")):
        mod = os.path.relpath(p, base)[:-3].replace(os.sep, ".")
        if mod.startswith(("self", "__")):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                tree = ast.parse(f.read())
        except (OSError, SyntaxError):
            continue
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and not n.name.startswith("_"):
                out.setdefault(n.name, mod)
    return out


# ---------------------------------------------------------------- miners
def _idea(key, kind, title, proposal, target, evidence, existing=None, weight=1.0):
    ev = dict(evidence)
    n, s = ev.get("count", 0), ev.get("sessions", 1)
    age_d = max(0.0, (time.time() - (ev.get("last") or time.time())) / 86400)
    score = round(weight * (n ** 0.7) * (1 + 0.5 * min(s, 10)) * (1.0 if age_d < 14 else 0.6 if age_d < 45 else 0.3), 1)
    return {"key": key, "kind": kind, "title": title, "proposal": proposal, "target": target, "existing": existing,
            "evidence": ev, "score": score}


def _ev(items, examples, n_ex=4):
    sess = {i[0] for i in items}
    projs = Counter(i[1] for i in items)
    return {"count": len(items), "sessions": len(sess), "projects": [p for p, _ in projs.most_common(5)],
            "examples": list(dict.fromkeys(e for e in examples if e))[:n_ex], "last": max((i[2] for i in items), default=0)}


def mine_inline(ss, least=3):
    """Throwaway scripts by topic: compute -> hand to the PC; knowhow -> the tool exists but Claude scripts it anyway."""
    by, sigs = defaultdict(list), defaultdict(list)
    cad_use = Counter()
    for f in ss:
        for k, v in f["cad_cmds"].items():
            cad_use[k] += v
    for f in ss:
        if not f["cad"]:
            continue
        for x in f["inline"]:
            for tp, line in x["topics"].items():
                if f["dev"] and TOPIC[tp][6] in ("compute", "knowhow"):
                    continue   # plugin development: its scripts test the tools, they do not stand in for them
                by[tp].append((f["file"], f["project"], x["t"], line))
            if x["sig"] and len(x["sig"]) >= 3 and not f["dev"]:
                sigs[tuple(sorted(x["sig"][:4]))].append((f["file"], f["project"], x["t"], x["first"]))
    ideas = []
    for tp, items in by.items():
        if len(items) < least:
            continue
        _k, title, _rx, _need, _cq, existing, kind, target, prop = TOPIC[tp]
        ev = _ev(items, [i[3] for i in items])
        if existing and kind == "knowhow":
            used = sum(cad_use.get(w, 0) for w in re.findall(r"cad4ai (\w+)", existing))
            ev["tool_uses"] = used
            prop = (f"{len(items)} throwaway scripts did '{title}' although {existing} exists (used {used}x): "
                    f"name it in the skill/SessionStart hint for this situation, or extend it with what the scripts needed")
            ideas.append(_idea(f"knowhow:{tp}", "knowhow", f"Use {existing} instead of scripts: {title}", prop, target, ev,
                               existing, 1.2))
        else:
            ideas.append(_idea(f"{kind}:{tp}", kind, title.capitalize(), prop + (f" (today: {existing})" if existing else ""),
                               target, ev, existing, 1.5 if kind == "compute" else 1.0))
    for sig, items in sigs.items():
        if len({i[0] for i in items}) < 3:
            continue   # one session repeating itself is iteration, not a pattern
        ev = _ev(items, [i[3] for i in items], 3)
        ideas.append(_idea("automation:sig:" + "+".join(sig), "automation", "Recurring script: " + ", ".join(sig),
                           f"The same kind of script ({', '.join(sig)}) was written in {ev['sessions']} sessions: "
                           "make it a cad4ai command or a cadtools function", "cli", ev, None, 0.8))
    return ideas


def auto_commands():
    """cad4ai commands the hooks and the viewer server start themselves ("cad4ai.py", "doctor" / cad4ai.py lint)."""
    found = set()
    roots = [os.path.join(PLUGIN, "hooks"), VIEWER]
    rx = re.compile(r"cad4ai(?:\.py)?['\"]?\s*,?\s*['\"]?([a-z][a-z-]+)")
    for r in roots:
        try:
            names = [os.path.join(r, n) for n in os.listdir(r) if n.endswith((".py", ".tsx", ".ts", ".js", ".mjs", ".json"))]
        except OSError:
            continue
        for p in names:
            if os.path.basename(p) == "cad4ai.py":
                continue
            try:
                with open(p, encoding="utf-8", errors="replace") as fh:
                    found |= set(rx.findall(fh.read()))
            except OSError:
                pass
    return found & set(cli_commands())


def mine_cli(ss):
    """cad4ai commands: never used (discoverability or prune) and error-prone ones (fix the command)."""
    use, err, last = Counter(), Counter(), {}
    for f in ss:
        for k, v in f["cad_cmds"].items():
            use[k] += v
            last[k] = max(last.get(k, 0), f["t1"])
        for k, v in f["cad_errs"].items():
            err[k] += v
    cmds = cli_commands()
    ideas = []
    cad_sessions = sum(1 for f in ss if f["cad"] and not f["dev"])
    auto = auto_commands()   # run by a hook or the viewer on every export: used, just not typed by Claude
    unused = [c for c in cmds if not use.get(c) and c not in auto]
    if unused and cad_sessions >= 3:
        ideas.append(_idea("knowhow:unused-cli", "knowhow", f"{len(unused)} cad4ai commands never used",
                           f"Never called in {cad_sessions} CAD sessions: {', '.join(unused)}. For each: either the skill "
                           "names the situation it is for (discoverability), or a hook runs it, or it goes away.",
                           "skill", {"count": len(unused), "sessions": cad_sessions, "projects": [], "examples": unused[:8],
                                     "last": time.time()}, None, 0.6))
    for c, n in err.items():
        if n >= 3 and c in cmds:
            rate = n / max(1, use[c])
            if rate >= 0.15:
                ideas.append(_idea(f"code:cli-errors:{c}", "code", f"cad4ai {c} fails often ({n} of {use[c]})",
                                   f"cad4ai {c} ended with an error in {round(100 * rate)} % of calls: read the errors, "
                                   "make the arguments forgiving or the message say what to pass",
                                   "cli", {"count": n, "sessions": n, "projects": [], "examples": [], "last": last.get(c, 0)}))
    unknown = [c for c in use if c not in cmds and use[c] >= 3 and c not in ("selflog",)]
    if unknown:
        ideas.append(_idea("knowhow:guessed-cli", "knowhow", "Commands Claude tried that do not exist",
                           "Called but not a cad4ai command: " + ", ".join(f"{c} ({use[c]}x)" for c in unknown[:8])
                           + ". Add them as aliases or a real command, or fix the skill that suggests them.",
                           "cli", {"count": sum(use[c] for c in unknown), "sessions": 1, "projects": [],
                                   "examples": unknown[:6], "last": time.time()}))
    return ideas


def mine_errors(ss, least=3):
    by = defaultdict(list)
    for f in ss:
        for k, v in f["errors"].items():
            if k.startswith(("mcp__ccd", "AskUser")) or "Exit code N" == k.split(": ", 1)[-1]:
                continue
            for _ in range(v):
                by[k].append((f["file"], f["project"], f["t1"], k))
    ideas = []
    for k, items in by.items():
        ev = _ev(items, [k], 1)
        if ev["sessions"] < least:
            continue
        tool = k.split(":")[0]
        kind = "workflow" if tool in ("Edit", "Write", "Read", "Bash", "PowerShell") else "code"
        ideas.append(_idea("workflow:err:" + hashlib.sha1(k.encode()).hexdigest()[:10], kind, f"Recurring error: {k[:70]}",
                           f"{ev['count']}x in {ev['sessions']} sessions. Find the step that leads to it and add a rule, "
                           "a check before the call, or a tool that cannot fail this way.", "skill", ev, None, 0.7))
    fails = sum(f["edit_fail"] for f in ss)
    if fails >= (5 if least > 1 else 1):
        ideas.append(_idea("workflow:edit-miss", "workflow", f"Edit could not find its text {fails}x",
                           "Edits fail on stale or CRLF text: re-read before editing long-lived files, or use the CRLF-safe "
                           "patch helper", "skill", {"count": fails, "sessions": sum(1 for f in ss if f["edit_fail"]),
                                                     "projects": [], "examples": [], "last": time.time()}, None, 0.5))
    return ideas


def mine_churn(ss, least=2):
    """A model script run many times in one session: the design iterates by trial and error."""
    items = []
    for f in ss:
        if f["dev"]:
            continue
        for s, n in f["runs"].items():
            if n >= 12:
                items.append((f["file"], f["project"], f["t1"], f"{s} {n}x"))
    if len(items) < least:
        return []
    ev = _ev(items, sorted((i[3] for i in items), key=lambda x: -int(x.split()[-1][:-1]))[:5], 5)
    return [_idea("workflow:rebuild-churn", "workflow", "Models rebuilt by trial and error",
                  "Scripts run 12+ times in one session. Look at what changed between runs: a value searched by hand "
                  "(-> cad4ai optimize / a strojtab formula), a fillet or boolean retried (-> doctor rule or a safe helper), "
                  "or a placement fixed by eye (-> a mate / place() helper).", "method", ev, None, 1.0)]


def mine_corrections(ss, least=3):
    """What the user had to correct: the strongest signal. Grouped by the files Claude had just touched."""
    items = []
    for f in ss:
        if not f["cad"]:
            continue
        for c in f["corrections"]:
            ctx = f" [after {', '.join(c['after'])}]" if c.get("after") else ""
            items.append((f["file"], f["project"], c["t"], c["text"] + ctx))
    if len(items) < least:
        return []
    # one idea per kind of correction, so each gets its own fix; the rest keeps the old key (and its decision)
    by = {}
    for it in items:
        by.setdefault(next((k for k, rx, *_ in CORR_THEMES if rx.search(it[3])), ""), []).append(it)
    ideas = []
    for k, rx, title, proposal, target in CORR_THEMES:
        its = by.get(k, [])
        if len(its) >= least:
            ideas.append(_idea(f"knowhow:corrections-{k}", "knowhow", f"{title} ({len(its)})", proposal, target,
                               _ev(its, [i[3] for i in sorted(its, key=lambda i: -i[2])], 12), None, 1.6))
    rest = by.get("", []) + [i for k, *_ in CORR_THEMES if len(by.get(k, [])) < least for i in by.get(k, [])]
    if len(rest) >= least:
        ideas.append(_idea("knowhow:corrections", "knowhow", f"User corrections, design ({len(rest)})",
                           "Read the examples and turn each repeated kind into a design rule (docs/design-rules.md), "
                           "a lint, or a check, so the user does not have to say it again.", "design-rules",
                           _ev(rest, [i[3] for i in sorted(rest, key=lambda i: -i[2])], 12), None, 1.6))
    return ideas


SLOW_S = 600   # a short request that keeps Claude busy 10+ minutes
IDLE_S = 300   # a longer gap between two events is waiting, not work
# requests that are big by their nature (do everything, go through the whole plugin): long is expected there
BIG_ASK = re.compile(r"\b(cel[ýéáou]|v[šs]echno|v[šs]e\b|implementuj|projdi|uklid|ukli[ďd]|uhla[ďd]|cleanup|"
                     r"whole|everything|all of|kompletn|nejvy[šs]š[ií] [úu]rovn)", re.I)


def _step_kind(use):
    """What a tool call spends time on, in words the user knows."""
    name, inp = use.get("name", ""), use.get("input") or {}
    if name in ("Bash", "PowerShell"):
        cmd = str(inp.get("command", ""))
        m = re.search(r"cad4ai(?:\.py)?\s+([a-z-]+)", cmd)
        if m:
            return f"cad4ai {m.group(1)}"
        if re.search(r"run_all|pytest|tests?[\\/]test_", cmd):
            return "tests"
        if re.search(r"python\s+[^|;&]*\.py", cmd):
            return "model / script run"
        return "shell"
    if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return "editing"
    if name in ("Read", "Grep", "Glob"):
        return "reading / searching"
    if name in ("Agent", "Task"):
        return "subagent"
    return "browser" if "Browser" in name or "chrome" in name else name.split("__")[-1] or "other"


def mine_slow(ss, least=3):
    """Short requests that took long: the measured side of "why did that take so long"."""
    items = []
    for f in ss:
        if not f["cad"] or f["dev"]:
            continue
        for s in f.get("slow", []):
            ctx = f" [after {', '.join(s['files'])}]" if s.get("files") else ""
            spent = f" (time: {s['spent']})" if s.get("spent") else ""
            items.append((f["file"], f["project"], s["t"],
                          f"{s['min']} min busy, {s['calls']} tool calls{spent}: {s['text']}{ctx}"))
    if len(items) < least:
        return []
    return [_idea("workflow:slow-turns", "workflow", f"Short requests that took 10+ minutes ({len(items)})",
                  "Look at what each of these turns spent its time on (rebuilds, retries, searching, checks on everything) "
                  "and make that path cheap: incremental rebuild of the changed part, a targeted tool, a cached result; "
                  "when it cannot be fast, say so before starting.", "workflow",
                  _ev(items, [i[3] for i in sorted(items, key=lambda i: -i[2])], 12), None, 1.3)]


CORR_THEMES = [
    ("speed", re.compile(r"dlouho|pomal|trv[aá]|slow|so long|takes? long|zdlouhav", re.I), "The user found it slow",
     "Find the step that took the time (the hook's edit-duration entries say which): a rebuild that was not needed, "
     "a check run on everything, a search by trial. Make that path cheap (incremental rebuild, a targeted tool, a cached "
     "result) and say up front when a step will take long.", "workflow"),
    ("tell", re.compile(r"ne[řr]ekl|d[řr][ií]v|vysv[ěe]tl|why didn.?t you|tell me|neupozorn", re.I),
     "The user learned something too late",
     "Say limits, side effects and costs before acting (what will be rebuilt, deleted, how long it takes), not after; "
     "add the line to the skill whose step it was.", "skill"),
    ("scope", re.compile(r"mazat|sma[žz]|nechci|proč bych|don.?t (delete|remove)|nem[aá]š", re.I),
     "Claude did more than asked",
     "Change only what was asked; deleting or replacing anything the user built needs their yes first. Add a guard "
     "where the step happens (hook or skill line).", "skill"),
]


# ---------------------------------------------------------------- the script corpus
SCRIPT_SKIP = re.compile(r"(^|[\\/])(\.|node_modules|__pycache__|venv|\.venv|site-packages|AppData|\$Recycle|vendor|tests?)([\\/]|$)", re.I)
STD_PARTS = re.compile(r"\b(?:ISO\s?\d{3,5}|DIN\s?\d{2,5}|6[0-3]0\d(?:[-_ ]?2?RS|ZZ)?)\b|\bM\d{1,2}\s?[x×]\s?\d{1,3}\b")


MODEL_SCRIPT = re.compile(r"^(?:import cadquery|from cadquery|import cadtools|from cadtools)", re.M)
MODEL_OUT = re.compile(r"\.export\(|Assembly\(|exporters\.|show_object\(")
CONTAINERS = {"benchmark", "examples", "projects", "projekty", "models", "modely"}


def _project_of(rel):
    """Project of a script path relative to Documents/Desktop: its top folder; inside a plugin repo (or a copy of
    one) the folder below benchmark/examples, so that repo copies count as the same project."""
    parts = rel.split(os.sep)[:-1]
    for i, seg in enumerate(parts):
        if seg.lower() in CONTAINERS and i + 1 < len(parts):
            return f"{seg}/{parts[i + 1]}"
    return parts[0] if parts else "."


def _cq_scripts(folders):
    """Model scripts (CadQuery or cadtools imported at module level, and something exported or assembled); the
    plugin's own code and copies of it are skipped."""
    for root_dir in folders:
        for root, dirs, files in os.walk(root_dir):
            if os.path.normcase(root).startswith(os.path.normcase(VIEWER)) or "cadtools" in dirs or \
                    os.path.basename(root).lower() in ("cadtools", "viewer", "tools", "hooks", "skills"):
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if not SCRIPT_SKIP.search(os.sep + d + os.sep) and not d.lower().endswith(".cad4ai")]
            for fn in files:
                if fn.endswith(".py") and not fn.startswith((".cad4ai_", "test_")):
                    p = os.path.join(root, fn)
                    try:
                        if os.path.getsize(p) > 1_500_000:
                            continue
                        with open(p, encoding="utf-8", errors="replace") as fh:
                            src = fh.read()
                    except OSError:
                        continue
                    if MODEL_SCRIPT.search(src) and (MODEL_OUT.search(src) or "def " in src):
                        # v2/, zaloha/, lib_old/ copies inside one project are not "another project"
                        yield p, src, _project_of(os.path.relpath(p, root_dir))


def _body_tokens(src, node):
    seg = ast.get_source_segment(src, node) or ""
    return set(re.findall(r"[A-Za-z_]\w{2,}", seg)) - {node.name, "self", "return", "def", "for", "else"}


def mine_scripts(folders=None):
    home = os.path.expanduser("~")
    folders = folders or [os.path.join(home, "Documents"), os.path.join(home, "Desktop")]
    lib = library_functions()
    funcs = []            # (project, file, name, tokens)
    std_scripts, proj_lib = [], set()
    lib_used = Counter()
    n_scripts = 0
    for p, src, proj in _cq_scripts(folders):
        n_scripts += 1
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        for m in re.finditer(r"\b(?:cadtools\.)?(\w+)\.(\w+)\(|\bfrom cadtools[\w.]* import ([\w, ]+)", src):
            if m.group(3):
                for n in m.group(3).split(","):
                    if n.strip() in lib:
                        lib_used[n.strip()] += 1
            elif m.group(2) in lib:
                lib_used[m.group(2)] += 1
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and (node.end_lineno or 0) - node.lineno >= 4:
                funcs.append((proj, p, node.name, _body_tokens(src, node)))
        if "cadtools" in src:
            proj_lib.add(proj)
        if STD_PARTS.search(src):
            std_scripts.append((p, proj, os.path.getmtime(p), f"{proj}/{os.path.basename(p)}"))
    ideas = []
    # A copy of a file (same name in another folder: v2/, a backup, a second checkout) is not a second use.
    lineages = lambda items: len({os.path.basename(i[1]).lower() for i in items})  # noqa: E731
    # 1. reimplementations of an existing cadtools function
    reimpl = defaultdict(list)
    for proj, p, name, _ in funcs:
        if name in lib and name not in ("main", "build", "make", "part", "run", "info", "add", "load"):
            reimpl[name].append((proj, p))
    for name, items in reimpl.items():
        if lineages(items) >= 2 and len({i[0] for i in items}) >= 2:
            ev = _ev([(i[1], i[0], os.path.getmtime(i[1])) for i in items], [f"{i[0]}/{os.path.basename(i[1])}" for i in items])
            ideas.append(_idea(f"knowhow:reimpl:{name}", "knowhow", f"{name}() rewritten in scripts although cadtools.{lib[name]} has it",
                               f"{len(items)} scripts define their own {name}(): import cadtools.{lib[name]}.{name}, or "
                               "extend the library one if the local copies add something", "skill", ev,
                               f"cadtools.{lib[name]}.{name}", 1.1))
    # 2. helpers repeated in 2+ different files -> library candidates, one idea per set of files that share them
    groups = defaultdict(list)
    for proj, p, name, toks in funcs:
        if name in lib or name.startswith("_") or name in ("main", "build", "make", "assembly", "export", "run", "do_GET",
                                                           "do_POST", "log_message"):
            continue
        groups[re.sub(r"\d+$", "", name)].append((proj, p, name, toks))
    shared = defaultdict(list)       # frozenset of files -> helper names they share
    for name, items in groups.items():
        if lineages(items) >= 2 and len({i[0] for i in items}) >= 2:   # backups inside one project do not count
            files = frozenset(f"{i[0]}/{os.path.basename(i[1])}" for i in items)
            shared[files].append((name, items))
    for files, helpers in shared.items():
        names = sorted(h[0] for h in helpers)
        items = [it for _, its in helpers for it in its]
        ev = _ev([(i[1], i[0], os.path.getmtime(i[1])) for i in items], sorted(files), 6)
        ev["count"], ev["sessions"] = len(names), lineages(items)
        ev["helpers"] = names[:30]
        key = "library:helpers:" + hashlib.sha1("|".join(sorted(files)).encode()).hexdigest()[:10]
        ideas.append(_idea(key, "library", f"{len(names)} helper(s) copied between {', '.join(sorted(files))[:90]}",
                           f"{', '.join(names[:12])}{' ...' if len(names) > 12 else ''}: one tested version in cadtools "
                           "(with parameters for what differs), imported by every model", "cadtools", ev, None, 1.0))
    # 3. standard parts typed by hand in projects that never import the library
    no_lib = [s for s in std_scripts if s[1] not in proj_lib]
    if len(no_lib) >= 2:
        ideas.append(_idea("knowhow:std-by-hand", "knowhow", f"Standard parts drawn by hand in {len(no_lib)} scripts",
                           "Scripts name bearings / screws / nuts (ISO, DIN, 62xx) in projects that never import cadtools: "
                           "hand-drawn standard parts lose the real sizes, and retain / attach / access do not know them",
                           "skill", _ev(no_lib, [i[3] for i in no_lib], 5), "cad4ai std / cadtools.std", 1.0))
    # 4. library functions nobody uses (low priority: discoverability)
    unused = sorted(n for n, m in lib.items() if not lib_used.get(n) and not m.startswith(("core", "fsutil", "cache", "install",
                    "sandbox", "native", "index", "digest", "report", "guard", "preview", "explain", "echain", "params",
                    "doctor", "lint", "famreg", "libscan", "userlib", "function", "measure", "collide", "attach", "retain",
                    "access", "joints", "motion", "views", "dfm", "fem", "optimize", "expect", "vendor", "catalog", "scaffold")))
    if len(unused) >= 5 and n_scripts >= 5:
        ideas.append(_idea("knowhow:unused-lib", "knowhow", f"{len(unused)} library functions never used in {n_scripts} scripts",
                           "Either the skill does not name them where they help, or they are not needed: " + ", ".join(unused[:12]),
                           "skill", {"count": len(unused), "sessions": 1, "projects": [], "examples": unused[:10],
                                     "last": time.time()}, None, 0.4))
    return ideas, {"scripts": n_scripts, "functions": len(funcs), "lib_used": dict(lib_used.most_common(10))}


# ---------------------------------------------------------------- hook log
HOOKLOG = os.path.join(core.APP_HOME, "cache", "hook", "log.jsonl")


def _hook_entries():
    """Entries of the hook log, oldest first. cc_hook moves a full log to log.jsonl.1 (one older file is kept)."""
    for p in (HOOKLOG + ".1", HOOKLOG):
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                for ln in fh:
                    try:
                        yield json.loads(ln)
                    except ValueError:
                        continue
        except OSError:
            continue


def hooklog_start():
    """Time of the oldest entry the hook log still has (0: no log). What happened before it cannot be counted."""
    return next((e.get("t", 0) for e in _hook_entries()), 0)


def mine_hooklog(days=90):
    since = time.time() - days * 86400
    lint, doctor, checks = defaultdict(list), defaultdict(list), defaultdict(list)
    for e in _hook_entries():
        if e.get("t", 0) < since:
            continue
        txt, proj = e.get("text") or "", os.path.basename(e.get("cwd") or "?")
        if e.get("kind") == "lint":
            for r in re.findall(r"\[([a-z][a-z0-9_-]{2,})\]", txt):
                if r != "lint":
                    lint[r].append((proj + str(int(e["t"] // 3600)), proj, e["t"], txt.splitlines()[-1][:SNIP]))
        elif e.get("kind") == "doctor":
            m = re.search(r"category: ([\w-]+)", txt)
            doctor[m.group(1) if m else "?"].append((proj + str(int(e["t"] // 3600)), proj, e["t"], txt.splitlines()[0][:SNIP]))
        elif e.get("kind") == "checks":
            for w, rx in CHECK_FAULTS:
                m = rx.search(txt)
                if m:
                    checks[w].append((proj + str(int(e["t"] // 3600)), proj, e["t"], m.group(0).strip()[:SNIP]))
    ideas = []
    for r, items in lint.items():
        if len(items) >= 3:
            ideas.append(_idea(f"knowhow:lint:{r}", "knowhow", f"Lint '{r}' keeps firing ({len(items)}x)",
                               "Prevent instead of detect: a design rule or a library helper that makes the right shape the "
                               "easy one; or, if Claude ignored it every time, the rule is noisy and needs tuning",
                               "design-rules", _ev(items, [i[3] for i in items], 3)))
    for cat, items in doctor.items():
        items = [i for i in items if not re.search(r"\] (test_\w+|server|cad4ai\w*)\.py", i[3])]   # not model scripts
        if len(items) >= 3 and cat not in ("other", "?"):
            ideas.append(_idea(f"knowhow:doctor:{cat}", "knowhow", f"Scripts fail on '{cat}' again and again ({len(items)}x)",
                               "A safe helper in cadtools (one that never raises this) or a lint that catches it before the run",
                               "cadtools", _ev(items, [i[3] for i in items], 3), None, 1.2))
    for w, items in checks.items():
        if len(items) < 4:
            continue
        ev = _ev(items, [i[3] for i in items], 3)
        if w == "checks-skipped":
            ideas.append(_idea("automation:checks-skipped", "automation", f"attach / access skipped after exports ({len(items)}x)",
                               "The hook reports that attach/access did not run, and Claude rarely runs them by hand: run them in "
                               "the background check (cached per part, only changed parts), or say when they are worth running",
                               "hook", ev, "cad4ai attach / access", 1.3))
        else:
            ideas.append(_idea(f"method:check:{w}", "workflow", f"Exports keep failing the '{w}' check ({len(items)}x)",
                               CHECK_ADVICE.get(w, "The fault is made and found later: a helper or a design step that avoids it"),
                               "method", ev, None, 1.0))
    return ideas


# lines of the `after` report that are a real finding (not the all-clear lines around them)
CHECK_FAULTS = [
    ("invalid", re.compile(r"INVALID B-rep[^\n]*")),
    ("collision", re.compile(r"collisions: (?!none)[^\n]*")),
    ("expect", re.compile(r"\[expect\] (?:FAIL[^\n]*|(\d+)/(?!\1\b)\d+ OK[^\n]*)")),
    ("floating", re.compile(r"attach: \d+ part\(s\) touch nothing[^\n]*")),
    ("retain", re.compile(r"retain: \d+ functional fault[^\n]*")),
    ("setscrew", re.compile(r"setscrew: [^\n]*tip touches nothing[^\n]*")),
    ("loose", re.compile(r"loose: [^\n]*")),
    ("checks-skipped", re.compile(r"attach / access not run after export[^\n]*")),
]
CHECK_ADVICE = {
    "invalid": "Invalid B-rep after a boolean/fillet: a safe-boolean helper that validates and repairs (fix(), clean()) or "
               "a doctor rule for the operation that produced it",
    "collision": "Parts placed by coordinates collide: place parts by mates (face to face, axis to axis) instead of numbers",
    "expect": "Design intent written as expect() fails after edits: check it before export (lint) or derive the value "
              "from the same parameter",
    "floating": "Parts touch nothing: a mate/place() helper that puts a part ON its holder, and the holder written first",
    "retain": "Shaft parts not held axially: a bearing-seat helper that adds the shoulder + circlip/nut with the bearing",
    "setscrew": "Set screws reach nothing: a setscrew helper that sizes the length from the hub wall to the shaft",
    "loose": "Parts slide free: the holder (screw, pin, fit) belongs in the same helper as the part",
}


# ---------------------------------------------------------------- all together
LESSON_SCRIPTS = 3   # probe / measuring scripts in a scratch folder that make a session one that learned something


def mine_lessons(ss):
    """Sessions that probed, tried or measured with scripts in a scratch folder and wrote no lesson into the plugin
    (no `self-enhance learn`, no skill / doc / benchmark file): what they learned is lost for the next session. Plugin
    development counts too: that is where most of the know-how about the tools is found."""
    items = [(f["file"], f["project"], f["t1"], f"{f['ask'][:90]} ({len(f['scratch'])} scratch scripts: "
              f"{', '.join(f['scratch'][:4])})") for f in ss
             if f["cad"] and len(f.get("scratch") or []) >= LESSON_SCRIPTS and not f.get("learned") and not f.get("kept")]
    if not items:
        return []
    ev = _ev(items, [i[3] for i in items])
    return [_idea("knowhow:lessons-not-kept", "knowhow", "Lessons of probing / measuring sessions were not kept",
                  f"{ev['sessions']} session(s) ran {LESSON_SCRIPTS}+ probe or measuring scripts in a scratch folder and "
                  "kept nothing in the plugin: for each, write what it learned into the skill of that area "
                  "(`self-enhance learn --into ... --when ...`) and move the scripts that measured it to benchmark/",
                  "skill", ev, "cad4ai self-enhance learn", 2.0)]


def mine(days=90, folders=None, transcripts=True, scripts=True):
    t0 = time.time()
    ss = sessions(days) if transcripts else []
    ideas = []
    stats = {"sessions": len(ss), "cad_sessions": sum(1 for f in ss if f["cad"] and not f["dev"]),
             "dev_sessions": sum(1 for f in ss if f["dev"]), "throwaway_scripts": sum(len(f["inline"]) for f in ss),
             "corrections": sum(len(f["corrections"]) for f in ss if f["cad"]), "tool_calls": sum(f["tools"] for f in ss)}
    sources = []
    if transcripts:
        sources.append("transcripts")
        for fn in (mine_inline, mine_cli, mine_errors, mine_churn, mine_corrections, mine_slow, mine_lessons):
            try:
                ideas += [dict(i, src="transcripts") for i in fn(ss)] if ss else []
            except Exception as ex:  # noqa: BLE001 - one broken miner must not stop the others
                stats.setdefault("errors", []).append(f"{fn.__name__}: {ex}")
    if scripts:
        sources.append("scripts")
        try:
            si, sst = mine_scripts(folders)
            ideas += [dict(i, src="scripts") for i in si]
            stats.update(sst)
        except Exception as ex:  # noqa: BLE001
            stats.setdefault("errors", []).append(f"mine_scripts: {ex}")
    sources.append("hooklog")
    ideas += [dict(i, src="hooklog") for i in mine_hooklog(days)]
    stats["sources"] = sources
    stats["seconds"] = round(time.time() - t0, 1)
    return ideas, stats
