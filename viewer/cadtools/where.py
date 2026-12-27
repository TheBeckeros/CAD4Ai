"""Where is it made? The lines to change for a wish said in everyday words, in one question and without CadQuery.

    cad4ai where MODEL|SCRIPT "okno pokoj b"      parts, the source lines that make them, the parameters that fit

A small change of a big model spent its time on finding the place: several searches through ten files of a house, each a
turn of the conversation. The parts are taken from the model's manifest, their lines from <model>.build.json (which line added a
part, insight/record.py), the source lines and parameters from the script and its own modules. Words match by their beginning, without
accents and endings ("okna" finds OKNO_...), in names, sub-assemblies, materials and comments."""
import json
import os
import re
import sys

from . import core
from .orient import fold

MAX_LINES, MAX_GROUPS, MAX_PARAMS = 14, 8, 8


def _stems(words):
    """okna -> okn, pokoje -> poko, b -> b (a short word has to be a whole one)."""
    out = []
    for w in re.findall(r"[a-z0-9]+", fold(" ".join(words))):
        out.append(w if len(w) <= 3 or w.isdigit() else w[:max(3, len(w) - (2 if len(w) > 6 else 1))])
    return list(dict.fromkeys(out))


def _hits(stems, text):
    """How many of the words the text has."""
    toks = re.findall(r"[a-z]+|[0-9]+", fold(text))
    return sum(any(t == s if len(s) < 3 or s.isdigit() else t.startswith(s) for t in toks) for s in stems)


def _script(path):
    if path.lower().endswith(".py"):
        return os.path.abspath(path), None
    from . import native
    folder = native.folder_of(os.path.abspath(path))
    man = native.read_manifest(folder)
    s = (man.get("source") or {}).get("script")
    s = os.path.normpath(os.path.join(os.path.dirname(folder), s)) if s else None
    if not s or not os.path.isfile(s):
        from .guard import _script_for
        s = _script_for(folder)
    return s, man


def where(path, words):
    script, man = _script(path)
    stems = _stems(words)
    out = {"ok": bool(script and stems), "script": script, "model": os.path.abspath(path), "words": stems, "parts": [], "lines": [], "params": []}
    if not out["ok"]:
        out["error"] = "no words to look for" if script else "no script of this model is known: give the .py, or read a foreign model back into one with `cad4ai retrace M`"
        return out
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.dirname(here))
    from related import local_modules
    files = local_modules(script)
    prefixes = []
    if man:
        info = core.parts_info(path) or {}
        origin = {}
        try:
            with open(core.side_base(path) + ".build.json", encoding="utf-8") as f:
                origin = json.load(f).get("origin", {})
        except (OSError, ValueError):
            pass
        found = {}
        for i in man["instances"]:
            m = info.get(i["name"]) if isinstance(info.get(i["name"]), dict) else {}
            own = _hits(stems, i["name"])
            n = _hits(stems, " ".join([i["name"], *(i.get("path") or []), str(m.get("group", "")), str(m.get("material", "")), str(m.get("standard", ""))]))
            if n:
                found.setdefault((n, own), {}).setdefault(origin.get(i["name"], "?"), []).append(i["name"])
        if found:
            best = max(found)
            groups = sorted(found[best].items(), key=lambda g: -len(g[1]))
            names = [n for _, g in groups for n in g]
            out["parts_n"] = len(names)
            out["parts"] = [{"at": at, "n": len(g), "names": g[:3]} for at, g in groups[:MAX_GROUPS]]
            # the name all of them begin with is often written in the source just once: where the thing is laid out
            by = {}
            for n in names if best[1] else ():
                t = n.split("_")
                for k in range(1, len(t) + 1):
                    if _hits(stems, "_".join(t[:k])) == best[1]:
                        by["_".join(t[:k])] = by.get("_".join(t[:k]), 0) + 1
                        break
            prefixes = sorted(by, key=lambda p: -by[p])[:12]
    rows = []
    from .params import parse_params
    for f in files:
        try:
            with open(f, encoding="utf-8") as fh:
                src = fh.read().splitlines()
        except (OSError, ValueError):
            continue
        for no, line in enumerate(src, 1):
            if len(line.strip()) < 4 or line.lstrip().startswith(("#", "import ", "from ")):
                continue
            n = _hits(stems, line)
            named = any(re.search(r"[\"']%s" % re.escape(p), line) for p in prefixes)
            if named or n:
                rows.append((-(n + (3 if named else 0) + (0.5 if re.search(r"\d", line) else 0)), files.index(f), no, f, line))
        try:
            for p in parse_params(f):
                n = _hits(stems, " ".join((p["name"], p["comment"], p["group"])))
                if n:
                    out["params"].append((-n, f"{os.path.basename(f)}:{p['line']}", p["name"], p["value"], p["unit"], p["comment"]))
        except (OSError, ValueError, SyntaxError):
            pass
    rows.sort()
    top = rows[0][0] if rows else 0
    out["lines_n"] = len([r for r in rows if r[0] <= top + 0.5])
    out["lines"] = [{"at": f"{os.path.basename(f)}:{no}", "text": line.strip()[:200]} for s, _, no, f, line in rows[:MAX_LINES] if s <= top + 0.5]
    fit = min((r[0] for r in out["params"]), default=0)
    out["params"] = [{"at": at, "name": n, "value": v, "unit": u, "what": w[:90]} for s, at, n, v, u, w in sorted(out["params"], key=lambda r: r[0])[:MAX_PARAMS] if s == fit]
    return out


def text(r):
    if not r["ok"]:
        return ["where: " + r["error"]]
    out = [f"{os.path.basename(r['script'])} in {os.path.dirname(r['script'])}"]
    if r["lines"]:
        out.append("source lines that name it:")
        out += [f"  {x['at']}: {x['text']}" for x in r["lines"]]
        if r["lines_n"] > len(r["lines"]):
            out.append(f"  (+{r['lines_n'] - len(r['lines'])} more: add a word)")
    if r["params"]:
        out.append("parameters:")
        out += [f"  {p['at']} {p['name']} = {p['value']} {p['unit']}  {p['what']}".rstrip() for p in r["params"]]
    if r["parts"]:
        out.append(f"{r['parts_n']} parts, by the line that adds them:")
        out += [f"  {g['at']}: {g['n']}x {', '.join(g['names'])}{' ...' if g['n'] > 3 else ''}" for g in r["parts"]]
    if r["lines"] or r["params"]:
        cli = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cad4ai.py")
        what = [f'{r["lines"][0]["at"]} "old text" "new text"'] if r["lines"] else []
        what += [f"{r['params'][0]['name']}=VALUE"] if r["params"] else []
        out.append(f'change it, check it and build in ONE command (several changes at once too): python "{cli}" change "{r["model"]}" ' + "   or   ".join(what))
    if len(out) == 1:
        out.append("nothing fits these words; fewer or other words (names in the model: cad4ai summary M)")
    return out
