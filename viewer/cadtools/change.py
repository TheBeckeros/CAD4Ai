"""Change a value in a model's source and build it, in one command.

    cad4ai change MODEL|SCRIPT WALL_T=350                                 a parameter (upper-case name with a number)
    cad4ai change MODEL|SCRIPT lib_layout.py:89 "1400, 2600" "1200, 2800"   a piece of a line (`where` names file and line)

Several changes go into one call and one build. Reading the line, editing it and starting the script were three calls; an edit that had
not happened (a refused approval, a text that did not fit) let the script build the old value for nothing (20 s of a turn of 102 s,
2026-12-25). Here nothing is written unless every change fits, and nothing is built unless the files read back hold the new values.

Only the model's own script and the modules it imports from its folder are changed. The script runs as `python script.py` would, with the
arguments and the environment variables its last build had (timeline.py notes those the script asks for); what is set now goes first,
--env NAME=VALUE changes one, --env none leaves all of them out."""
import ast
import json
import os
import re
import subprocess
import sys
import time

from . import timeline

LOUD = re.compile(r"error|warning|failed|!!!|traceback", re.I)
AT = re.compile(r"^(.+\.py):(\d+)$")
PARAM = re.compile(r"^([A-Z][A-Z0-9_]*)=(.+)$")
TAIL = 12


class Refused(Exception):
    """Nothing was written."""


def _read(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def _once(line, old, new, at):
    """The line with `old` replaced; a number is only found as a whole one (400 is not in 1400)."""
    a, b = (r"\w." if c.isalnum() else "" for c in (old[0], old[-1]))
    rx = (f"(?<![{a}])" if a else "") + re.escape(old) + (f"(?![{b}])" if b else "")
    n = len(re.findall(rx, line))
    if n != 1:
        raise Refused(f"{at}: {old!r} is there {n} times. The line: {line.strip()}")
    return re.sub(rx, lambda m: new, line)


def edits(script, items):
    """{file: (text before, text after)}, [what changes] of the changes given on the command line."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from related import local_modules
    from .params import fmt_value, parse_params
    files, texts, said, touched = local_modules(script), {}, [], set()
    items = list(items)

    def put(f, no, fn):
        if f not in texts:
            s = _read(f)
            texts[f] = [s, s]
        lines = texts[f][1].split("\n")
        at = f"{os.path.basename(f)}:{no}"
        if not 0 < no <= len(lines):
            raise Refused(f"{os.path.basename(f)} has {len(lines)} lines, not {no}")
        was = lines[no - 1]
        lines[no - 1] = fn(was)
        texts[f][1] = "\n".join(lines)
        touched.add(at)
        said.append(f"{at}: {was.strip()[:160]}  ->  {lines[no - 1].strip()[:160]}")

    while items:
        x = items.pop(0)
        m = AT.match(x)
        if m:
            if len(items) < 2:
                raise Refused(f"{x} needs the text to replace and the new one")
            old, new = items.pop(0), items.pop(0)
            name = os.path.normcase(os.path.normpath(m[1]))
            fit = [f for f in files if os.path.normcase(f) == name or os.path.normcase(f).endswith(os.sep + name)]
            if len(fit) != 1:
                raise Refused(f"{m[1]} is not a file of this model: " + ", ".join(os.path.basename(f) for f in files))
            if not old or "\n" in old + new:
                raise Refused("one line at a time, and not an empty text")
            put(fit[0], int(m[2]), lambda line, old=old, new=new, x=x: _once(line, old, new, x))
            continue
        m = PARAM.match(x)
        if not m:
            raise Refused(f"{x!r} is neither NAME=VALUE nor FILE.py:LINE \"old\" \"new\"")
        found = [(f, p) for f in files for p in parse_params(f) if p["name"] == m[1]]
        if len(found) != 1:
            raise Refused(f"{m[1]} is a parameter " + (f"in {len(found)} places ({', '.join(os.path.basename(f) for f, _ in found)}): give FILE.py:LINE"
                                                      if found else "of no file of this model (upper-case name, one number, top level)"))
        f, p = found[0]
        try:
            v = {"true": True, "false": False}[m[2].lower()] if p["type"] == "bool" else float(m[2])
        except (KeyError, ValueError):
            raise Refused(f"{m[1]} is a {p['type']}, not {m[2]!r}") from None
        if f"{os.path.basename(f)}:{p['line']}" in touched:
            raise Refused(f"line {p['line']} of {os.path.basename(f)} is changed twice")
        # a whole number that becomes 12.5 stays 12.5
        new = fmt_value(v, "float" if p["type"] == "int" and v != int(v) else p["type"])

        def swap(line, col=p["col"], end=p["endCol"], new=new):
            b = line.encode("utf-8")
            return (b[:col] + new.encode() + b[end:]).decode("utf-8")
        put(f, p["line"], swap)
        if "min" in p and not p["min"] <= v <= p["max"]:
            said.append(f"  outside the range its comment gives: {p['min']:g} .. {p['max']:g}")
    out = {f: t for f, t in texts.items() if t[0] != t[1]}
    for f, (_, new) in out.items():
        try:
            ast.parse(new)
        except SyntaxError as e:
            raise Refused(f"{os.path.basename(f)} would not be Python any more (line {e.lineno}: {e.msg})") from None
    return out, said


def _instances(model):
    try:
        with open(os.path.join(model, "manifest.json"), encoding="utf-8") as f:
            return {(tuple(i.get("path") or ()), i["name"]): (i["shape"], str(i["m"]), str(i.get("color"))) for i in json.load(f)["instances"]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _models(script):
    """{model of the script or a variant of it: when it was saved}"""
    stem, d = os.path.splitext(os.path.basename(script))[0], os.path.dirname(script)
    out = {}
    for n in os.listdir(d):
        if n.endswith(".cad4ai") and n[:-7].split("@")[0] == stem:
            try:
                out[os.path.join(d, n)] = os.stat(os.path.join(d, n, "manifest.json")).st_mtime_ns
            except OSError:
                pass
    return out


def way(script, model, given=()):
    """(arguments, environment, names the script asks for) of the build: as the last one of this model was, with what is set now or given."""
    saved = _models(script)
    models = [model] if model else sorted(saved, key=lambda m: -saved[m])
    last = next((r["run"] for m in models for r in timeline.read(m, 1) if r.get("run")), None)
    asks = timeline.asks(script)
    env = {} if last is None else dict(last["env"])
    env.update((k, os.environ[k]) for k in asks if k in os.environ)
    if "none" in given:
        env = {}
    for g in given:
        if "=" in g:
            k, v = g.split("=", 1)
            env[k] = v
        elif g != "none":
            raise Refused(f"--env {g!r}: NAME=VALUE or none")
    if last is None and asks and not env and not given:
        raise Refused(f"the script asks for {', '.join(asks)} and it is not known how it was built last: add --env NAME=VALUE (or --env none)")
    return (last or {}).get("argv") or [], env, asks


def _difference(m, was, now):
    if was is None:
        return f"{os.path.basename(m)}: {len(now)} parts, new model"
    groups = (([k[1] for k in now if k in was and was[k] != now[k]], "parts changed"), ([k[1] for k in now if k not in was], "new"),
              ([k[1] for k in was if k not in now], "gone"))
    return f"{os.path.basename(m)}: " + ("; ".join(f"{len(n)} {w} ({', '.join(n[:6])}{' ...' if len(n) > 6 else ''})" for n, w in groups if n)
                                         or "NO PART CHANGED: does the model use this value?")


def change(path, items, given=()):
    """Exit code and the lines to print."""
    t0 = time.time()
    from .where import _script
    script, man = _script(path)
    if not script or not os.path.isfile(script):
        return 1, ["change: no script of this model is known: give the .py, or read a foreign model back into one with `cad4ai retrace M`"]
    from . import fsutil, native
    model = native.folder_of(os.path.abspath(path)) if man else None
    try:
        files, said = edits(script, items)
        argv, env, asks = way(script, model, given)
    except (Refused, OSError, SyntaxError, UnicodeError) as e:
        return 1, [f"change: NOTHING CHANGED, nothing built. {e}"]
    if not files:
        return 1, ["change: NOTHING CHANGED, nothing built. The values are there already.", *said]
    done = []
    try:
        for f, (old, new) in files.items():
            if _read(f) != old:
                raise OSError(f"{os.path.basename(f)} was changed by somebody else just now")
            fsutil.atomic_write(f, new)
            done.append(f)
            if _read(f) != new:
                raise OSError(f"{os.path.basename(f)} does not hold what was written")
    except OSError as e:
        for f in done:      # all of the changes or none
            fsutil.atomic_write(f, files[f][0])
        return 1, [f"change: NOTHING CHANGED, nothing built. {e}"]

    before = {m: (t, _instances(m)) for m, t in _models(script).items()}
    e = {k: v for k, v in os.environ.items() if k not in asks}
    e.update(env, PYTHONIOENCODING="utf-8")
    t1 = time.time()
    r = subprocess.run([sys.executable, script, *argv], cwd=os.path.dirname(script), env=e, capture_output=True, stdin=subprocess.DEVNULL)
    t2 = time.time()
    text = [x.rstrip() for x in (r.stdout + b"\n" + r.stderr).decode("utf-8", errors="replace").splitlines() if x.strip()]
    how = " ".join([*(f"{k}={v}" for k, v in env.items()), "python", os.path.basename(script), *argv])
    out = [f"script: {script}", *said]
    if r.returncode:
        out += text[-60:] + [f"BUILD FAILED (exit code {r.returncode}): {how}. The change stays in the file; the saved model is the one before."]
    else:
        out += [x[:240] for x in text[:-TAIL] if LOUD.search(x)][:10] + [x[:240] for x in text[-TAIL:]]
    saved = [m for m, t in _models(script).items() if before.get(m, (None,))[0] != t]
    out += [_difference(m, before.get(m, (None, None))[1], _instances(m) or {}) for m in saved]
    if not saved and not r.returncode:
        out.append("the script saved no model of its name in its folder")
    from . import lint
    for f, (_, new) in files.items():     # what the hook does after an Edit
        if re.search(r"^(import|from)\s+cadquery\b", new, re.M):
            try:
                found = lint.text(f)
            except Exception:  # noqa: BLE001 - a hint, never a reason to fail
                continue
            if found and "no issues" not in found:
                out.append(found)
    out.append(f"{t1 - t0:.1f} s to the start of the build, {t2 - t1:.1f} s build ({how})")
    return r.returncode, out
