"""Claude Code hooks of CAD4Ai (token savers). Reads the hook JSON on stdin, prints the hook answer.

  start  SessionStart: one line telling Claude where the cad4ai tools are.
  pre    PreToolUse(Read): refuse reading .step/.stp/.stl/.iges/.brep and anything inside a .cad4ai model folder
         as text (huge, useless tokens);
         point to `cad4ai summary` instead.
         PreToolUse(Bash|PowerShell): note when the command started (only STEPs it writes are checked).
  post   PostToolUse / PostToolUseFailure (Bash|PowerShell):
         - a CadQuery script the command ran ended with a traceback -> `cad4ai doctor` runs at once and
           Claude gets the failing line, the cause and a working value (no trial-and-error rounds);
         - .cad4ai models (or .step files) the command wrote -> `cad4ai after` (diff, validity, collisions, expect() results,
           unrelated changes, parts.json filled in). It runs as a background job: the hook waits up to
           CAD4AI_HOOK_WAIT seconds (25); a slower check (big assembly) goes on and its report comes with
           a later command, only if the model was not changed meanwhile.
  edit   PostToolUse(Write|Edit): a CadQuery script was written -> `cad4ai lint`; only warnings are reported.
  job    (internal) the background runner of one `after` check.
Set CAD4AI_HOOKS=0 to switch them off.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True  # no __pycache__ inside the app folder
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, "cad4ai.py")
APP_HOME = os.environ.get("CAD4AI_HOME") or os.path.join(os.path.expanduser("~"), ".CAD4Ai")
NATIVE = ".cad4ai"   # a native model is a folder <name>.cad4ai/ (manifest.json written last)
CAD_EXT = (".cad4ai", ".step", ".stp", ".stl", ".iges", ".igs", ".brep", ".3mf", ".obj")
SKIP = {".git", "node_modules", "__pycache__", "venv", ".venv", ".CAD4Ai", "history"}
PY_IN_CMD = re.compile(r"\"([^\"]+\.py)\"|'([^']+\.py)'|(\S+\.py)\b")


CTX = {"mode": "", "cwd": ""}
LOG = os.path.join(APP_HOME, "cache", "hook", "log.jsonl")


def log(kind, text):
    """What the hooks hand to Claude, for the viewer's Checks window (Hook log). Rotated at 2 MB."""
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.isfile(LOG) and os.path.getsize(LOG) > 2_000_000:
            os.replace(LOG, LOG + ".1")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "mode": CTX["mode"], "kind": kind, "cwd": CTX["cwd"],
                                "chars": len(text), "text": text[:3000]}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def out(obj):
    hs = obj.get("hookSpecificOutput", {})
    txt = hs.get("additionalContext") or hs.get("permissionDecisionReason") or ""
    kind = "deny" if hs.get("permissionDecision") == "deny" else CTX["mode"]
    if "[CAD4Ai doctor]" in txt:
        kind = "doctor"
    elif "[lint]" in txt:
        kind = "lint"
    elif "[CAD4Ai]" in txt:
        kind = "checks"
    log(kind, txt)
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))


def _is_cad_folder(cwd, limit=3000):
    """A folder with .cad4ai models, STEP files or CadQuery scripts (top two levels); elsewhere the hooks stay silent."""
    seen = 0
    base = cwd.rstrip("\\/").count(os.sep)
    for root, dirs, files in os.walk(cwd):
        if any(d.lower().endswith(NATIVE) for d in dirs):
            return True
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
        if root.count(os.sep) - base >= 2:
            dirs[:] = []
        for f in files:
            seen += 1
            fl = f.lower()
            if fl.endswith((".step", ".stp")):
                return True
            if fl.endswith(".py") and _is_cq(os.path.join(root, f)):
                return True
        if seen > limit:
            break
    return False


def _daily():
    """Once a day, in the background: refresh the script index, trim the cache, sync ~/.CAD4Ai/lib."""
    stamp = os.path.join(APP_HOME, "cache", "hook", "daily.stamp")
    try:
        if time.time() - os.path.getmtime(stamp) < 86400:
            return
    except OSError:
        pass
    os.makedirs(os.path.dirname(stamp), exist_ok=True)
    with open(stamp, "w") as f:
        f.write(str(time.time()))
    flags = (0x00000008 | 0x08000000) if os.name == "nt" else 0  # DETACHED_PROCESS | CREATE_NO_WINDOW
    code = ("import sys; sys.path.insert(0, r'%s'); from cadtools import index, core, install, selfenhance, cases; "
            "install.sync(); core.prune_cache(); cases.prune(); index.build(); selfenhance.analyze(); from cadtools import trace, assemble; trace.warm(); assemble.warm()") % HERE
    try:
        subprocess.Popen([sys.executable, "-B", "-c", code], creationflags=flags, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    except OSError:
        pass


def _self_enhance_hint():
    """Self-enhance log (skill cad-self-enhance): one line, only when proposals wait."""
    try:
        sys.path.insert(0, HERE)
        from cadtools import selfenhance
        n = sum(1 for r in selfenhance._read(selfenhance.LOG) if r.get("status") == "open")
        ideas = selfenhance._load_insights()["ideas"].values()
        k = sum(1 for i in ideas if i.get("status") == "new" and not i.get("stale") and i.get("score", 0) >= 20)
        lost = len(selfenhance.lessons(missing_only=True))
    except Exception:  # noqa: BLE001
        return ""
    s = (' Self-enhance (skill cad-self-enhance): log every friction with `cad4ai self-enhance add` (cause + proposal),'
         ' every lesson learned (a technique, a limit, a measurement) with `self-enhance learn` into the plugin')
    if lost:
        s += f'; {lost} lesson(s) not yet kept where a session finds them (`self-enhance lessons --open`, finish them first)'
    try:
        from cadtools import cases
        mem = cases.review_items()
        if mem["plugin_without_test"]:
            s += (f'; {len(mem["plugin_without_test"])} fixed plugin bug(s) without a regression test '
                  f'(`self-enhance review`, then `self-enhance solved ID --test <path>`)')
        if mem["recipes_to_skill"]:
            s += f'; {len(mem["recipes_to_skill"])} proven recipe(s) to write into their skill (`self-enhance review`)'
    except Exception:  # noqa: BLE001
        pass
    s += ('. Solution memory: the hooks recall solved failures and recipes; record a fix with `self-enhance solved ID`, '
          'a worked-out procedure with `self-enhance recipe`')
    if n:
        s += f'; {n} open proposal(s)'
    if k:
        s += f'; {k} mined improvement idea(s) wait (`cad4ai self-enhance analyze`, offer the best at a natural pause)'
    return s + '.'


def _working_style():
    """How to work with the person (the short block of docs/working-style.md); '' when switched off (setting work.style)."""
    try:
        sys.path.insert(0, HERE)
        import assist
        if not assist.load_settings()["work.style"]:
            return ""
        doc = os.path.join(os.path.dirname(HERE), "docs", "working-style.md")
        with open(doc, encoding="utf-8") as f:
            m = re.search(r"<!-- short: start -->\s*(.*?)\s*<!-- short: end -->", f.read(), re.S)
        return "\n" + m.group(1).replace("docs/working-style.md", doc) if m else ""
    except Exception:  # noqa: BLE001
        return ""


def _orientation():
    """What CAD4Ai is and everything it has (cadtools/orient.py, block "brief" of docs/CAPABILITIES.md + live counts)."""
    try:
        sys.path.insert(0, HERE)
        from cadtools import orient
        return orient.brief() + "\n\n"
    except Exception:  # noqa: BLE001
        return ""


def _setup_hint():
    """A PC where CAD4Ai is not set up yet (no CadQuery or no helpers' copy): the first thing to say."""
    try:
        sys.path.insert(0, HERE)
        from cadtools import setupcheck
        if setupcheck.needed():
            return ("CAD4Ai IS NOT SET UP ON THIS PC YET (CadQuery or ~/.CAD4Ai/lib missing). Before any CAD work, offer "
                    f"to run `{setupcheck.SETUP}` (tools, Python packages, plugin, and the person's private data from "
                    "their backup) and then `cad4ai setup` to check every piece.\n\n")
    except Exception:  # noqa: BLE001
        pass
    return ""


ORIENTED = os.path.join(APP_HOME, "cache", "hook", "oriented")
CAD_WORDS = re.compile(
    r"cad4ai|cadquery|solidcraft|\.step\b|\.stp\b|\.stl\b|\bcad\b|namodel|modelova|model\w* (dílu|dil|sestav|stroj|držák|krytu)|"
    r"sestav[auyě]|součást|dílec|\bdíl[uůy]?\b|šroub|matic|ložisk|hřídel|plech|ozubení|převod|výkres|konstrukc|stroj[eů]?\b|"
    r"mechanism|držák|kryt\b|pouzdr|příru|3d tisk|frézk|soustruh|\bassembly\b|\bpart\b|bracket|housing|enclosure|gear|"
    r"bearing|shaft|sheet metal|fixture|jig", re.I)


def _oriented_flag(ev):
    sid = str(ev.get("session_id") or "")
    return os.path.join(ORIENTED, hashlib.sha1(sid.encode()).hexdigest()[:16]) if sid else None


def _mark_oriented(ev):
    p = _oriented_flag(ev)
    if p:
        try:
            os.makedirs(ORIENTED, exist_ok=True)
            with open(p, "w") as f:
                f.write(str(time.time()))
            old = time.time() - 14 * 86400
            for e in os.scandir(ORIENTED):   # flags of sessions long gone
                if e.stat().st_mtime < old:
                    os.remove(e.path)
        except OSError:
            pass


def _session_state(ev, kind):
    sid = str(ev.get("session_id") or "")
    p = os.path.join(APP_HOME, "cache", "hook", kind, hashlib.sha1(sid.encode()).hexdigest()[:16] + ".json")
    try:
        with open(p, encoding="utf-8") as f:
            return p, json.load(f)
    except (OSError, ValueError):
        return p, {}


def _save_state(p, st):
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        st["t"] = time.time()
        with open(p, "w", encoding="utf-8") as f:
            json.dump(st, f)
    except OSError:
        pass


def _recipes(ev, text="", tool=""):
    """Recipes (cadtools/cases.py) for a prompt or the first call of a tool family, each once per session."""
    try:
        sys.path.insert(0, HERE)
        from cadtools import cases
        p, st = _session_state(ev, "recipes")   # its own file: _memory rewrites the "memory" one
        given = set(st.get("recipes", []))
        fams = set(st.get("families", []))
        if tool:
            if tool in fams:
                return ""
            fams.add(tool)
        rs = [r for r in cases.recipes_for(text, tool) if r["id"] not in given]
        st["recipes"] = sorted(given | {r["id"] for r in rs})
        st["families"] = sorted(fams)
        _save_state(p, st)
        return "\n".join(cases.recipe_text(r) for r in rs)
    except Exception:  # noqa: BLE001
        return ""


def prompt(ev):
    """UserPromptSubmit: recipes that match the prompt come back (once per session). A session that started outside a
    CAD folder (a new, empty one) and now asks for CAD work also gets the orientation once, with the first such prompt."""
    txt = str(ev.get("prompt") or "")
    try:   # a model of this folder may be built next: its warm process gets ready while Claude thinks
        sys.path.insert(0, HERE)
        from cadtools import warm
        warm.prepare(ev.get("cwd") or os.getcwd(), HERE)
    except Exception:  # noqa: BLE001
        pass
    parts = []
    p = _oriented_flag(ev)
    if p and not os.path.exists(p) and CAD_WORDS.search(txt):
        text = _orientation()
        if text:
            _mark_oriented(ev)
            parts.append((text + _working_style()).strip())
    rec = _recipes(ev, text=txt)
    if rec:
        parts.append(rec)
    if parts:
        out({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "\n\n".join(parts)}})


def stop(ev):
    """Stop: a session that worked out how something is done (many calls of one tool family with failures or look-ups,
    or several probe scripts) and kept no recipe for it is asked once to record the procedure (cadtools/cases.py).
    Only in the plugin's own repository: a design session is never held up by the plugin's book-keeping."""
    if ev.get("stop_hook_active") or not ev.get("transcript_path") or not _is_plugin_repo(ev.get("cwd") or os.getcwd()):
        return
    try:
        sys.path.insert(0, HERE)
        from cadtools import cases
        p, st = _session_state(ev, "explore")
        counts, offset, recorded = cases.exploration(ev["transcript_path"], st.get("offset", 0), st.get("counts"))
        st.update(offset=offset, counts=counts)
        st["recorded"] = sorted(set(st.get("recorded", [])) | recorded)
        done = set(st.get("asked", [])) | set(st["recorded"])
        cwd = ev.get("cwd") or os.getcwd()
        cad = lambda f: f.startswith(("solidcraft", "mitcad", "cad4ai:", "probe scripts"))  # noqa: E731
        todo = [f for f in cases.explored(counts) if f not in done]
        if todo and not all(cad(f) for f in todo):
            # another tool family (a browser, desktop control) is CAD know-how only in a CAD project folder,
            # not in the plugin repository and not elsewhere
            if "cad_project" not in st:
                st["cad_project"] = bool(_is_cad_folder(cwd)) and not _is_plugin_repo(cwd)
            if not st["cad_project"]:
                todo = [f for f in todo if cad(f)]
        if todo:
            st["asked"] = sorted(set(st.get("asked", [])) | set(todo))
            _save_state(p, st)
            desc = "; ".join(f"{f}: {counts[f]['calls']} calls, {counts[f]['failed']} failed, "
                             f"{counts[f]['lookups']} look-ups" for f in todo)
            out({"decision": "block", "reason":
                 f"[CAD4Ai memory] This session worked out how something is done ({desc}). Before you finish, keep "
                 "the procedure so the next session knows it at once: python \"" + CLI + "\" self-enhance recipe "
                 "--title \"what it does\" --when \"the situation, Czech and English words\" --tool <family> "
                 "--step \"..\" --step \"..\" [--pitfall \"..\"] [--evidence \"..\"]. If nothing general was learned, "
                 "say so in one line and finish."})
            return
        _save_state(p, st)
    except Exception:  # noqa: BLE001 - never block a stop by a fault of this hook
        return


def _is_plugin_repo(cwd):
    """A session in the plugin's own repository (or a checkout of it) also gets the orientation."""
    try:
        with open(os.path.join(cwd, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return json.load(f).get("name") == "CAD4Ai"
    except (OSError, ValueError):
        return False


def _web_hint(ev):
    """Before WebSearch / WebFetch in a CAD folder: what the plugin already has for the query (no block, a hint)."""
    ti = ev.get("tool_input") or {}
    q = " ".join(str(ti.get(k, "")) for k in ("query", "prompt"))
    cwd = ev.get("cwd") or os.getcwd()
    if not q.strip() or not (_is_cad_folder(cwd) or _is_plugin_repo(cwd)):
        return None
    try:
        sys.path.insert(0, HERE)
        from cadtools import orient
        return orient.web_hint(q) or None
    except Exception:  # noqa: BLE001
        return None


def start(ev):
    try:
        sys.path.insert(0, HERE)
        from cadtools import install
        install.sync()
    except Exception:  # noqa: BLE001
        pass
    _daily()
    setup = _setup_hint()
    cwd = ev.get("cwd") or os.getcwd()
    if not (_is_cad_folder(cwd) or _is_plugin_repo(cwd)):
        if setup:   # a new PC: say it wherever the first session starts
            out({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": setup}})
        return  # no CAD work here: no tokens spent on the hint (a CAD prompt later gets it: prompt())
    _mark_oriented(ev)   # SessionStart runs again after /clear and compaction, so the brief comes back with them
    out({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext":
         setup + _orientation() + _working_style()
         + (_self_enhance_hint() if _is_plugin_repo(cwd) else "")   # book-keeping belongs to plugin work, not to a design
}})


CMDS = os.path.join(APP_HOME, "cache", "hook", "cmd")
JOBS = os.path.join(APP_HOME, "cache", "hook", "jobs")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _cmd_file(tid):
    return os.path.join(CMDS, hashlib.sha1(str(tid).encode()).hexdigest()[:16] + ".json")


def _cmd_started(ev):
    """PreToolUse of a shell command: remember when it started, so PostToolUse checks only what it wrote."""
    tid = ev.get("tool_use_id")
    if not tid:
        return
    os.makedirs(CMDS, exist_ok=True)
    with open(_cmd_file(tid), "w", encoding="utf-8") as f:
        json.dump({"t": time.time()}, f)
    old = time.time() - 86400
    for e in os.scandir(CMDS):  # commands whose PostToolUse never came
        try:
            if e.stat().st_mtime < old:
                os.remove(e.path)
        except OSError:
            pass


def _cmd_start_time(ev):
    tid = ev.get("tool_use_id")
    if not tid:
        return None
    p = _cmd_file(tid)
    try:
        with open(p, encoding="utf-8") as f:
            t = json.load(f)["t"]
    except (OSError, ValueError, KeyError):
        return None
    try:
        os.remove(p)
    except OSError:
        pass
    return t


def _model_of(p):
    """The .cad4ai folder a path is or lies in (manifest, shapes/..), else None."""
    parts = os.path.normpath(p).split(os.sep)
    for i, seg in enumerate(parts):
        if seg.lower().endswith(NATIVE) and len(seg) > len(NATIVE):
            return os.sep.join(parts[:i + 1])
    return None


def pre(ev):
    tool = str(ev.get("tool_name") or "")
    if tool.startswith("mcp__"):
        try:
            sys.path.insert(0, HERE)
            from cadtools import cases
            rec = _recipes(ev, tool=cases.family(tool) or "")
        except Exception:  # noqa: BLE001
            rec = ""
        if rec:
            out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": rec}})
        return
    if ev.get("tool_name") in ("WebSearch", "WebFetch"):
        hint = _web_hint(ev)
        if hint:
            out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": hint}})
        return
    if ev.get("tool_name") in ("Bash", "PowerShell") or "command" in (ev.get("tool_input") or {}):
        _cmd_started(ev)
        cmd = str((ev.get("tool_input") or {}).get("command", ""))
        hint = _quote_trap(cmd)
        rec = ""
        if "cad4ai" in cmd:   # the first use of a cad4ai subcommand in a session brings its recipes
            try:
                sys.path.insert(0, HERE)
                from cadtools import cases
                fam = cases.family("Bash", cmd)
                rec = _recipes(ev, tool=fam) if fam else ""
            except Exception:  # noqa: BLE001
                rec = ""
        text = "\n".join(x for x in (hint, rec) if x)
        if text:
            out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}})
        return
    p = (ev.get("tool_input") or {}).get("file_path", "")
    if p.lower().endswith(".pdf") and not shutil.which("pdftoppm"):
        # the Read tool renders PDF pages with poppler, which this PC lacks: the call would only fail
        out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
             "permissionDecisionReason": f'pdftoppm (poppler) is not installed, so Read cannot show PDF pages. Use: '
                                         f'python "{CLI}" pdf "{p}" [--pages 1-3] (PNG pages + text, then Read the '
                                         'PNGs); to make Read work, the user can install poppler (winget install '
                                         'oschwartz10612.Poppler).'}})
        return
    m = _model_of(p)
    if m or p.lower().endswith(CAD_EXT):
        out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
             "permissionDecisionReason": f'CAD files are not read as text (tokens). Use: python "{CLI}" summary "{m or p}" '
                                         '(or holes/dist/section/views).'}})


def _quote_trap(cmd):
    """A python -c program that the shell is likely to cut (SyntaxError: unterminated string literal): several
    lines, or both quote kinds inside its quotes. One hint, the command still runs."""
    m = re.search(r"python[0-9.]*(?:\.exe)?\s+(?:-\w+\s+)*-c\s+([\"'])", cmd)
    if not m:
        return None
    q = m.group(1)
    body = cmd[m.end():]
    other = "'" if q == '"' else '"'
    # an f-string in the other quotes that uses the outer quote inside ({x["a"]}) ends the shell string there;
    # escaped outer quotes are the same trap one step removed
    if re.search(rf"\bf{other}[^{other}\n]*{q}", body) or ("\\" + q) in body:
        return ("python -c with mixed quotes breaks in the shell (unterminated string literal): "
                "put the program in a heredoc (python - <<'EOF' ... EOF) or a file in the scratchpad instead")
    return None


def _state_file(cwd):
    return os.path.join(APP_HOME, "cache", "hook", hashlib.sha1(cwd.lower().encode()).hexdigest()[:16] + ".json")


def _recent_models(cwd, since, limit=4000):
    """Models written since `since`: .cad4ai folders (their manifest's mtime, it is written last) and .step/.stp
    files, newest first. A STEP loses to a .cad4ai of the same stem unless the STEP is newer than its manifest (the
    same rule as hooks/register.tsx); variants (@) are skipped; a model folder is never descended into."""
    native, steps, seen = {}, {}, 0
    base_depth = cwd.rstrip("\\/").count(os.sep)
    for root, dirs, files in os.walk(cwd):
        for d in dirs:
            if d.lower().endswith(NATIVE) and "@" not in d:
                p = os.path.join(root, d)
                try:
                    native[os.path.splitext(p)[0].lower()] = (p, os.path.getmtime(os.path.join(p, "manifest.json")))
                except OSError:
                    pass
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".") and not d.lower().endswith(NATIVE)]
        if root.count(os.sep) - base_depth >= 4:
            dirs[:] = []
        for f in files:
            seen += 1
            if f.lower().endswith((".step", ".stp")) and "@" not in f:
                p = os.path.join(root, f)
                try:
                    steps[p] = os.path.getmtime(p)
                except OSError:
                    pass
        if seen > limit:
            break
    found = {}
    for key, (p, t) in native.items():
        st = next((v for q, v in steps.items() if os.path.splitext(q)[0].lower() == key), None)
        if t > since and not (st is not None and st > t):   # a newer STEP replaces the native model
            found[p] = t
    for p, t in steps.items():
        n = native.get(os.path.splitext(p)[0].lower())
        if t > since and (n is None or t > n[1]):
            found[p] = t
    return sorted(found, key=found.get, reverse=True)


def _run_cli(args, timeout=150):
    try:
        r = subprocess.run([sys.executable, "-B", CLI] + args, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, creationflags=NO_WINDOW)
        return r.stdout.strip() or r.stderr.strip()[-300:]
    except subprocess.TimeoutExpired:
        return None


# ---------------------------------------------------------------- background checks (B3)

def _fkey(p):
    """Version of a file or of a native model folder, by its manifest (the same as cadtools.core.file_key)."""
    try:
        st = os.stat(os.path.join(p, "manifest.json") if os.path.isdir(p) else p)
    except OSError:
        return None
    return f"{os.path.abspath(os.path.join(p, 'manifest.json') if os.path.isdir(p) else p).lower()}|{st.st_mtime_ns}|{st.st_size}"


def _model_mtime(p):
    try:
        return os.path.getmtime(os.path.join(p, "manifest.json") if p.lower().endswith(NATIVE) else p)
    except OSError:
        return 0.0


def _job_dir(cwd):
    return os.path.join(JOBS, hashlib.sha1(os.path.abspath(cwd).lower().encode()).hexdigest()[:16])


def _jobs(d):
    try:
        names = os.listdir(d)
    except OSError:
        return []
    out = []
    for n in sorted(names):
        if n.endswith(".json") and not n.endswith(".out.json"):
            p = os.path.join(d, n)
            try:
                with open(p, encoding="utf-8") as f:
                    out.append((p, json.load(f)))
            except (OSError, ValueError):
                pass
    return out


def _drop(jp, *suffixes):
    for s in ("",) + suffixes:
        try:
            os.remove(jp[:-5] + s if s else jp)
        except OSError:
            pass


def _cancel(jp):
    """Stop a running check: the runner sees the flag and ends its `after` process (and its workers)."""
    try:
        with open(jp[:-5] + ".cancel", "w") as f:
            f.write("1")
    except OSError:
        pass
    _drop(jp, ".out.json")


def _start_job(cwd, step):
    d = _job_dir(cwd)
    os.makedirs(d, exist_ok=True)
    for jp, j in _jobs(d):   # an older check of the same model would only report an outdated version
        if os.path.normcase(j.get("step", "")) == os.path.normcase(step):
            _cancel(jp)
    jid = f"{int(time.time() * 1000)}_{os.getpid()}_{abs(hash(step)) % 10000}"
    jp = os.path.join(d, jid + ".json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump({"step": step, "key": _fkey(step), "t": time.time()}, f)
    args = [sys.executable, "-B", os.path.abspath(__file__), "job", jp]
    kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    if os.name == "nt":
        flags = 0x00000008 | NO_WINDOW | 0x00000200   # DETACHED_PROCESS | CREATE_NO_WINDOW | NEW_PROCESS_GROUP
        try:   # out of Claude Code's job object, so the check survives the hook's exit
            subprocess.Popen(args, creationflags=flags | 0x01000000, **kw)
        except OSError:
            subprocess.Popen(args, creationflags=flags, **kw)
    else:
        subprocess.Popen(args, start_new_session=True, **kw)
    return jp


def _sc_sync(models):
    """A model once shown in SolidCraft (`cad4ai sc show`, <model>_sc/bridge.json) is brought up to date there after
    every export: in the background, nothing is waited for or reported."""
    flags = (0x00000008 | NO_WINDOW) if os.name == "nt" else 0
    for p in models:
        if p.lower().endswith(NATIVE) and os.path.isfile(os.path.join(p[:-len(NATIVE)] + "_sc", "bridge.json")):
            try:
                subprocess.Popen([sys.executable, "-B", CLI, "sc", "sync", p], creationflags=flags, close_fds=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass


def _kill_tree(p):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=30,
                           creationflags=NO_WINDOW)
        else:
            import signal
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        p.kill()
    except OSError:
        pass


def job(_ev):
    """Runner of one background check: `cad4ai after MODEL`, result to <job>.out.json; ends early on <job>.cancel."""
    jp = sys.argv[2]
    try:
        with open(jp, encoding="utf-8") as f:
            j = json.load(f)
    except (OSError, ValueError):
        return
    cancel, t0 = jp[:-5] + ".cancel", time.time()
    below_normal()   # and the workers it starts: the viewer and the next build of the script go first
    warm = _warm_after(j["step"], cancel)   # the warm check process (checkd.py): no imports, unchanged shapes known
    if warm == "cancelled":
        _drop(jp, ".cancel", ".out.json")
        return
    if warm is not None:
        so, se = warm, ""
    else:
        so, se = _cold_after(j["step"], cancel, t0, jp)
        if so is None:
            return
    if os.path.exists(cancel):
        _drop(jp, ".cancel", ".out.json")
        return
    text = so.strip() or (se or "").strip()[-300:] or f"[CAD4Ai] {os.path.basename(j['step'])}: check ended without output"
    tmp = jp[:-5] + f".{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"text": text, "key": j.get("key"), "done": time.time()}, f, ensure_ascii=False)
    os.replace(tmp, jp[:-5] + ".out.json")
    try:
        os.makedirs(os.path.dirname(_took_file(j["step"])), exist_ok=True)
        with open(_took_file(j["step"]), "w", encoding="utf-8") as f:
            json.dump({"step": j["step"], "s": round(time.time() - t0, 1)}, f)
    except OSError:
        pass


def below_normal():
    """Priority of this process (its children inherit it) under that of what the person looks at."""
    try:
        if os.name == "nt":
            import ctypes
            k = ctypes.windll.kernel32
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass


def _took_file(step):
    return os.path.join(APP_HOME, "cache", "hook", "took", hashlib.sha1(os.path.normcase(os.path.abspath(step)).encode()).hexdigest()[:16] + ".json")


def _patience(steps, wait):
    """Seconds to wait for the checks of these exports. A model whose checks took longer than the wait last time will not make it now
    either: a house let every small change stand for the full 25 s, with the report still not there."""
    for p in steps:
        try:
            with open(_took_file(p), encoding="utf-8") as f:
                if json.load(f)["s"] > wait:
                    return min(wait, 1.0)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return wait


def _warm_after(step, cancel):
    """stdout of `cad4ai after` from the warm process, "cancelled", or None (none running: run it here)."""
    import threading
    try:
        import checkd
    except Exception:  # noqa: BLE001
        return None
    box = {}
    th = threading.Thread(target=lambda: box.setdefault("r", checkd.call(["after", step])), daemon=True)
    th.start()
    while th.is_alive():
        th.join(1.0)
        if os.path.exists(cancel):
            return "cancelled"   # the warm process finishes it; its result is not used
    r = box.get("r")
    return r[1] if r else None


def _cold_after(step, cancel, t0, jp):
    kw = {"creationflags": NO_WINDOW | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    p = subprocess.Popen([sys.executable, "-B", CLI, "after", step], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                         errors="replace", **kw)
    while True:
        try:
            return p.communicate(timeout=1.0)
        except subprocess.TimeoutExpired:
            if os.path.exists(cancel) or time.time() - t0 > 3600:
                _kill_tree(p)
                _drop(jp, ".cancel", ".out.json")
                return None, None


def _result(jp):
    try:
        with open(jp[:-5] + ".out.json", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _deliver(cwd, now_checked):
    """Reports of background checks that finished since the last command; outdated ones are not passed off
    as the current state of the model."""
    out = []
    for jp, j in _jobs(_job_dir(cwd)):
        step = j.get("step", "")
        replaced = os.path.normcase(step) in now_checked
        r = _result(jp)
        if r is None:
            if replaced:
                _cancel(jp)
            elif time.time() - j.get("t", 0) > 3700:
                _drop(jp, ".cancel")   # the runner gave up or died
            continue
        _drop(jp, ".out.json")
        if replaced:
            continue   # this command exported it again: checked anew now
        if _fkey(step) == r.get("key"):
            out.append(f"[CAD4Ai] background check of an earlier export of {os.path.basename(step)} finished:\n"
                       + r["text"])
        else:
            out.append(f"[CAD4Ai] {os.path.basename(step)}: the background check result is outdated (the model "
                       "changed after that export) and was dropped")
    return out


CQ_IMPORT = re.compile(r"^(import\s+cadquery\b|from\s+cadquery\b)", re.M)  # top level: tools import it in functions


def _is_cq(path):
    """A CadQuery model script: imports CadQuery (a file that only mentions it, like a test or a tool, is not),
    and is not a test."""
    n = os.path.basename(path).lower()
    if n.startswith("test_") or n.endswith("_test.py"):
        return False
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return bool(CQ_IMPORT.search(f.read()))
    except OSError:
        return False


def _output_text(ev):
    resp = ev.get("tool_response")
    parts = []
    if isinstance(resp, dict):
        parts += [str(v) for k, v in resp.items() if isinstance(v, str)]
    elif resp is not None:
        parts.append(str(resp))
    parts.append(str(ev.get("error") or ""))
    return "\n".join(parts)


def _scripts_in(ev):
    """The .py files a command names, and the one `cad4ai change` built (it prints it)."""
    cmd = str((ev.get("tool_input") or {}).get("command", ""))
    out = [next(g for g in m.groups() if g) for m in PY_IN_CMD.finditer(cmd)]
    if "cad4ai" in cmd and " change " in cmd:
        out = re.findall(r"^script: (.+\.py)\s*$", _output_text(ev), re.M) + out
    return out


def _failed_script(ev, cwd):
    """(script, traceback text) of a CadQuery script the command ran, if its output shows a traceback."""
    text = _output_text(ev)
    if "Traceback" not in text:
        return None
    for p in _scripts_in(ev):
        p = p if os.path.isabs(p) else os.path.join(cwd, p)
        if os.path.isfile(p) and not os.path.basename(p).startswith((".cad4ai_", "cad4ai", "cc_hook")) and _is_cq(p):
            return p, text
    return None


def _script_dirs(ev, cwd):
    """Folders of the CadQuery scripts a shell command ran."""
    out = []
    for p in _scripts_in(ev):
        p = p if os.path.isabs(p) else os.path.join(cwd, p)
        d = os.path.dirname(os.path.abspath(p))
        if d not in out and os.path.isfile(p) and _is_cq(p):
            out.append(d)
    return out


def _doctor_text(script, tb=None):
    args = ["doctor", script]
    tf = None
    if tb and os.path.basename(script) in tb:
        import tempfile
        fd, tf = tempfile.mkstemp(suffix=".txt", prefix="cad4ai_tb_")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(tb)
        args += ["--traceback-file", tf]
    try:
        raw = _run_cli(args, timeout=170)
    finally:
        if tf:
            try:
                os.remove(tf)
            except OSError:
                pass
    if not raw:
        return f"[CAD4Ai doctor] {os.path.basename(script)}: diagnosis took too long"
    try:
        d = json.loads(raw.splitlines()[-1])
    except ValueError:
        return "[CAD4Ai doctor] " + raw[-400:]
    if d.get("ok"):
        return None  # the failure was not in the model script
    L = [f"[CAD4Ai doctor] {os.path.basename(script)} line {d.get('line')}: {d.get('error')}"]
    if d.get("code"):
        L.append(f"  code: {d['code']}")
    L.append(f"  category: {d.get('category')}" + (f" - {d['hint']}" if d.get("hint") else ""))
    if d.get("fix"):
        L.append(f"  FIX: {d['fix']}")
    if d.get("without_this_line"):
        L.append(f"  without this line: {d['without_this_line']}")
    if d.get("file") and os.path.abspath(d["file"]).lower() != os.path.abspath(script).lower():
        L.append(f"  (failing line is in {d['file']})")
    return "\n".join(L)


SECTION = re.compile(r"^  (shapes|attach|access|assembly|reach|hands|stand|loads|make|hazard|retain|function):")
REPEAT_S = 3600      # a report older than this may have left Claude's context: given in full again


def _sections(text):
    """[(check name or None, [lines])] of one report: a check line with the deeper indented lines under it."""
    blocks = []
    for ln in text.split("\n"):
        m = SECTION.match(ln)
        if m:
            blocks.append((m.group(1), [ln]))
        elif ln.startswith("    ") and blocks and blocks[-1][0]:
            blocks[-1][1].append(ln)
        else:
            blocks.append((None, [ln]))
    return blocks


def deliver_text(reports, session, now, limit):
    """The text for Claude from [(model path or None, report)]. Findings of attach / access / retain / function that this
    session already got word for word are replaced by one line. What was really delivered is remembered (not what was
    computed: a report may be dropped or cut), so nothing new is ever left out."""
    f = os.path.join(APP_HOME, "cache", "hook", "said", re.sub(r"\W", "_", session) + ".json") if session else None
    said = {}
    if f:
        try:
            with open(f, encoding="utf-8") as fh:
                said = json.load(fh)
        except (OSError, ValueError):
            pass
    out_, pending = [], []
    for model, text in reports:
        if not model or not f:
            out_.append(text)
            continue
        known = said.get(os.path.normcase(model)) or {}
        lines, same, cur = [], [], {}
        groups = {}
        for name, ls in _sections(text):
            if name:
                groups.setdefault(name, []).extend(ls)
        done = set()
        for name, ls in _sections(text):
            if not name:
                lines += ls
                continue
            if name in done:
                continue
            done.add(name)
            block = "\n".join(groups[name])
            old = known.get(name)
            if old and old["text"] == block and now - old["t"] < REPEAT_S and "INCOMPLETE" not in block and ": OK" not in block:
                same.append(name)
                cur[name] = (block, old["t"], True)
            else:
                lines += groups[name]
                cur[name] = (block, now, False)
        if same:
            lines.append(f"  {', '.join(same)}: findings as before (full: cad4ai {same[0]} M)")
        out_.append("\n".join(lines))
        pending.append((os.path.normcase(model), cur))
    txt = "\n".join(out_)[:limit]
    if f:
        for m, cur in pending:
            said[m] = {n: {"text": b, "t": t} for n, (b, t, was) in cur.items() if was or b in txt}
        try:
            d = os.path.dirname(f)
            os.makedirs(d, exist_ok=True)
            for n in os.listdir(d):      # sessions that ended days ago
                p = os.path.join(d, n)
                if time.time() - os.path.getmtime(p) > 7 * 86400:
                    os.remove(p)
            with open(f, "w", encoding="utf-8") as fh:
                json.dump(said, fh)
        except OSError:
            pass
    return txt


MEMORY = os.path.join(APP_HOME, "cache", "hook", "memory")


def _memory(ev, cwd):
    """Solution memory (cadtools/cases.py): a failure is stored and, when it was solved before, its cause, fix and what
    did not help come back; in the plugin's repository a subject that failed and now passes asks once to record how it was
    solved."""
    try:
        sys.path.insert(0, HERE)
        from cadtools import cases
        cmd = str((ev.get("tool_input") or {}).get("command", ""))
        r = cases.parse(_output_text(ev), cmd, cwd, failed=ev.get("hook_event_name") == "PostToolUseFailure")
        if not r["failures"] and not r["passes"]:
            return None
        sid = str(ev.get("session_id") or "")
        sf = os.path.join(MEMORY, hashlib.sha1(sid.encode()).hexdigest()[:16] + ".json")
        try:
            with open(sf, encoding="utf-8") as f:
                st = json.load(f)
        except (OSError, ValueError):
            st = {}
        hinted, asked = set(st.get("hinted", [])), set(st.get("asked", []))
        lines = []
        for fl in r["failures"][:4]:
            c = cases.observe(fl, cwd)
            for k in cases.recall(fl["sig"]):
                if k["id"] not in hinted:
                    hinted.add(k["id"])
                    lines.append(f"[CAD4Ai memory] {fl['subject']}: solved before ({cases.hint(k)}). A lead to check, "
                                 f"not an order; if it does not hold: cad4ai self-enhance solved {k['id']} --failed")
            if c.get("status") == "solved":
                hinted.add(c["id"])
        for subject, c in (cases.open_for_many(r["passes"], cwd) if _is_plugin_repo(cwd) else []):
            if c["id"] not in asked:
                asked.add(c["id"])
                sig = c["sig"].split("|")[-1][:120]
                test = " --test <path of the regression test>" if c.get("scope") == "plugin" else ""
                lines.append(f'[CAD4Ai memory] {subject} failed with "{sig}" and now passes: record it - '
                             f'cad4ai self-enhance solved {c["id"]} --cause ".." --fix ".." [--tried ".."]{test} '
                             f'(not a real problem, e.g. a planned failing test step: --dismiss)')
        os.makedirs(MEMORY, exist_ok=True)
        with open(sf, "w", encoding="utf-8") as f:
            json.dump({"hinted": sorted(hinted), "asked": sorted(asked), "t": time.time()}, f)
        return "\n".join(lines) or None
    except Exception:  # noqa: BLE001 - the memory never breaks a tool call
        return None


def post(ev):
    cwd = ev.get("cwd") or os.getcwd()
    event = ev.get("hook_event_name") or "PostToolUse"
    home = os.path.expanduser("~")
    if os.path.abspath(cwd).lower() in (home.lower(), os.path.abspath(os.sep).lower()):
        return
    reports = []
    mem = _memory(ev, cwd)
    if mem:
        reports.append(mem)
    bad = _failed_script(ev, cwd)
    if bad:
        t = _doctor_text(*bad)
        if t:
            reports.append(t)
    sf = _state_file(cwd)
    now = time.time()
    started = _cmd_start_time(ev)
    if started is not None:
        since = started - 0.05   # only what this command wrote (B4)
    else:   # no PreToolUse record (older hook config): since the last hook run here, at most 10 min back
        try:
            with open(sf, encoding="utf-8") as f:
                since = max(json.load(f)["t"], now - 600)
        except (OSError, ValueError, KeyError):
            since = now - 120
    steps = _recent_models(cwd, since)
    # a model script run from elsewhere (python "D:\\work\\panel\\panel.py"): its folder counts too
    below = lambda p, d: os.path.normcase(p).startswith(os.path.normcase(d) + os.sep)  # noqa: E731
    for d in _script_dirs(ev, cwd):
        if not below(d, cwd) and os.path.normcase(d) != os.path.normcase(cwd):
            steps += [p for p in _recent_models(d, since, limit=500) if p not in steps]
    steps.sort(key=_model_mtime, reverse=True)
    os.makedirs(os.path.dirname(sf), exist_ok=True)
    with open(sf, "w", encoding="utf-8") as f:
        json.dump({"t": now}, f)
    reports += _deliver(cwd, {os.path.normcase(p) for p in steps})
    _sc_sync(steps)
    jobs = [(p, _start_job(cwd, p)) for p in steps[:2]]
    try:
        wait = float(os.environ.get("CAD4AI_HOOK_WAIT", "25"))
    except ValueError:
        wait = 25.0
    end = time.time() + _patience(steps[:2], wait)
    while time.time() < end and any(_result(jp) is None for _, jp in jobs):
        time.sleep(0.2)
    for p, jp in jobs:
        r = _result(jp)
        if r is not None:
            _drop(jp, ".out.json")
            reports.append((p, r["text"]))
        else:
            reports.append(f"[CAD4Ai] {os.path.basename(p)}: the checks of this export take longer than {wait:g} s "
                           "(big model) and go on in the background; their report comes with a later command. "
                           "No need to wait or to run them yourself.")
    if len(steps) > 2:
        reports.append(f"[CAD4Ai] +{len(steps) - 2} more changed models not checked")
    if steps:
        try:   # the hook's part of the change's time line
            sys.path.insert(0, HERE)
            from cadtools import timeline
            timeline.write(steps[0], {"src": "hook", "ms": _model_mtime(steps[0]) * 1000, "ev": [["start", now], ["end", time.time()]]})
        except Exception:  # noqa: BLE001 - only a measurement
            pass
    if reports:
        txt = deliver_text([x if isinstance(x, tuple) else (None, x) for x in reports], str(ev.get("session_id") or ""), now, 3500)
        out({"hookSpecificOutput": {"hookEventName": event, "additionalContext": txt}})


def edit(ev):
    p = (ev.get("tool_input") or {}).get("file_path", "")
    if not p.lower().endswith(".py") or not os.path.isfile(p) or not _is_cq(p):
        return
    try:   # the script is likely to run next: its warm process gets ready meanwhile
        sys.path.insert(0, HERE)
        from cadtools import warm
        warm.start(HERE)
    except Exception:  # noqa: BLE001
        pass
    txt = _run_cli(["lint", p], timeout=30)
    if txt and "no issues" not in txt:
        out({"hookSpecificOutput": {"hookEventName": ev.get("hook_event_name") or "PostToolUse",
                                    "additionalContext": txt[:2000]}})


def main():
    if os.environ.get("CAD4AI_HOOKS") == "0":
        return
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        ev = json.load(sys.stdin)
    except ValueError:
        ev = {}
    CTX.update(mode=mode, cwd=ev.get("cwd") or os.getcwd())
    {"start": start, "prompt": prompt, "pre": pre, "post": post, "edit": edit, "job": job,
     "stop": stop}.get(mode, lambda e: None)(ev)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")   # Claude Code sends UTF-8; Windows reads cp1250
    except Exception:  # noqa: BLE001
        pass
    try:
        main()
    except Exception:  # noqa: BLE001 - a hook must never break Claude's work
        pass
