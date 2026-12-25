"""Orientation: what CAD4Ai is and everything it offers, built live from the plugin itself, so Claude knows it at once.

    brief()          the short orientation the SessionStart hook puts into every CAD session (hand-written block of
                     docs/CAPABILITIES.md + live counts)
    inventory()      everything, as data: CLI commands with their help line, skills, agents, cadtools modules, part
                     families, engineering-table functions, hooks
    full_text()      the inventory as one markdown page (`cad4ai can --full`)
    search(words)    rows of the signpost + inventory entries + part families that mention any word (`cad4ai can WORDS`,
                     and the PreToolUse hook before a web search)
Nothing here imports CadQuery; reading the sources is ~0.2 s."""
import ast
import glob
import json
import os
import re
import unicodedata

VIEWER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(VIEWER)
PAGE = os.path.join(ROOT, "docs", "CAPABILITIES.md")
CLI = os.path.join(VIEWER, "cad4ai.py")


def fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", str(s).lower()) if unicodedata.category(c) != "Mn")


def _read(p):
    try:
        with open(p, encoding="utf-8") as f:
            return f.read().replace("\r\n", "\n")
    except OSError:
        return ""


def _first(doc):
    return (doc or "").strip().split("\n")[0].strip()


def _front(text, key):
    m = re.search(r"^%s:\s*(.+)$" % key, text, re.M)
    return m.group(1).strip() if m else ""


# ---------------------------------------------------------------- the parts of the inventory

def commands():
    """[{name, usage, help}] from cad4ai.py: the subcommands it registers, the help text of its docstring."""
    src = _read(CLI)
    names = list(dict.fromkeys(re.findall(r'\badd\("([a-z][a-z0-9\-]*)"', src)))
    doc = ast.get_docstring(ast.parse(src)) or ""
    helps = {}
    last = None
    for line in doc.split("\n"):
        m = re.match(r"\s+cad4ai\s+([a-z][a-z0-9\-]*)\s+(.*?)\s{2,}(\S.*)$", line)
        if m:
            last = m.group(1)
            helps.setdefault(last, (m.group(2).strip(), m.group(3).strip()))
        elif last and line.startswith(" " * 18) and line.strip():
            u, h = helps[last]
            helps[last] = (u, (h + " " + line.strip()).strip())
        else:
            last = None
    out = []
    for n in names:
        u, h = helps.get(n, ("", ""))
        out.append({"name": n, "usage": u, "help": h})
    return out


def skills():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md"))):
        t = _read(p)
        extra = sorted(os.path.basename(x) for x in glob.glob(os.path.join(os.path.dirname(p), "*.md"))
                       if not x.endswith("SKILL.md"))
        out.append({"name": _front(t, "name") or os.path.basename(os.path.dirname(p)),
                    "description": _front(t, "description"), "files": extra})
    return out


def agents():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "agents", "*.md"))):
        t = _read(p)
        out.append({"name": _front(t, "name") or os.path.basename(p)[:-3], "description": _front(t, "description")})
    return out


def modules():
    """[{name, doc}] for every cadtools module and subpackage (first docstring line)."""
    base = os.path.join(VIEWER, "cadtools")
    out = []
    for p in sorted(glob.glob(os.path.join(base, "*.py")) + glob.glob(os.path.join(base, "*", "__init__.py"))):
        n = os.path.basename(p)[:-3] if not p.endswith("__init__.py") else os.path.basename(os.path.dirname(p))
        if n == "__init__" and os.path.dirname(p) == base:
            continue
        try:
            doc = ast.get_docstring(ast.parse(_read(p))) or ""
        except SyntaxError:
            doc = ""
        if not doc and n == "strojtab":
            doc = "Czech engineering tables (Leinveber, Vavra) as one call per feature: light (modelling), full (all columns)"
        out.append({"name": n, "doc": _first(doc)})
    return out


def strojtab():
    """Public functions of cadtools.strojtab.light with their first docstring line and the Czech words of the "need" column
    of strojtab/README.md (the one table that says in Czech what each function is for)."""
    p = os.path.join(VIEWER, "cadtools", "strojtab", "light.py")
    try:
        tree = ast.parse(_read(p))
    except SyntaxError:
        return []
    words = {}
    for line in _read(os.path.join(os.path.dirname(p), "README.md")).split("\n"):
        cells = line.split("|")
        if line.startswith("|") and len(cells) > 3:
            for n in re.findall(r"st\.(\w+)", cells[2]):
                words[n] = (words.get(n, "") + " " + cells[1].strip()).strip()
    return [{"name": f.name, "doc": _first(ast.get_docstring(f)), "words": words.get(f.name, "")} for f in tree.body
            if isinstance(f, ast.FunctionDef) and not f.name.startswith("_")]


def families():
    """Part families grouped by their catalogue path: {path: [{id, title, example}]} (no CadQuery needed)."""
    try:
        import sys
        if VIEWER not in sys.path:
            sys.path.insert(0, VIEWER)
        from cadtools import famreg
        famreg.load()
        groups = {}
        for fid in famreg._ORDER:
            f = famreg.FAMILIES[fid]
            groups.setdefault(f.path.split("/")[0] or "other", []).append(
                {"id": f.id, "title": f.title, "example": f.example, "path": f.path,
                 "words": " ".join([f.aliases] + list(f.nums) + list(f.words))})
        from cadtools import userlib
        for f in userlib.families():      # the user's own (~/.CAD4Ai/library/families), filled in
            if not f.get("broken") and not userlib.unfilled(f):
                groups.setdefault("Vlastní", []).append({"id": f["id"], "title": f.get("title", f["id"]), "path": "Vlastní",
                                                         "example": f.get("example", ""), "words": str(f.get("aliases", ""))})
        return groups
    except Exception as e:  # noqa: BLE001
        return {"(error)": [{"id": "", "title": str(e)[:120], "example": "", "path": "", "words": ""}]}


def hooks():
    try:
        d = json.loads(_read(os.path.join(ROOT, "hooks", "hooks.json")))
    except ValueError:
        return []
    what = {"start": "orientation (this brief) and working style, in the plugin's repository also the self-enhance state; "
                     "again after /clear and compaction",
            "stop": "in the plugin's repository only: asks once to keep a worked-out procedure as a recipe",
            "prompt": "a session started outside a CAD folder gets the orientation with its first CAD prompt",
            "pre": "blocks reading CAD files as text; python -c quote trap; before a web search: what the plugin has",
            "post": "after a script run: doctor on failure; after an export: diff, validity, expect(), collisions, "
                    "attach, access, motion, library candidates",
            "edit": "after writing a CadQuery script: lint"}
    out = []
    for ev, items in (d.get("hooks") or {}).items():
        for it in items:
            for h in it.get("hooks", []):
                mode = h.get("command", "").rsplit(" ", 1)[-1]
                out.append({"event": ev, "matcher": it.get("matcher", "*"), "what": what.get(mode, mode)})
    return out


def inventory():
    return {"commands": commands(), "skills": skills(), "agents": agents(), "modules": modules(),
            "strojtab": strojtab(), "families": families(), "hooks": hooks()}


# ---------------------------------------------------------------- texts

def _block(name):
    m = re.search(r"<!-- %s: start -->\s*(.*?)\s*<!-- %s: end -->" % (name, name), _read(PAGE), re.S)
    return m.group(1) if m else ""


def brief(inv=None):
    """The orientation for the start of a session: what CAD4Ai is, how to work, where everything is (+ live counts)."""
    inv = inv or {"commands": commands(), "strojtab": strojtab(), "families": families()}
    nfam = sum(len(v) for v in inv["families"].values())
    counts = (f"Live inventory: {len(inv['commands'])} commands, {nfam} part families, "   # the session lists skills itself
              f"{len(inv['strojtab'])} table functions.")
    text = _block("brief").replace("docs/CAPABILITIES.md", PAGE).replace("<CLI>", CLI)
    return (text + "\n" + counts).strip()


def full_text(inv=None):
    inv = inv or inventory()
    L = ["# CAD4Ai: everything the plugin has (built live from its sources)", "", brief(inv), "",
         "## CLI commands (`python \"%s\" <command>`)" % CLI]
    for c in inv["commands"]:
        L.append(f"- `{c['name']}` {c['usage']}  {c['help']}".rstrip())
    L += ["", "## Skills (invoke with the Skill tool, name CAD4Ai:<skill>)"]
    for s in inv["skills"]:
        L.append(f"- **{s['name']}**: {s['description']}" + (f" (also {', '.join(s['files'])})" if s["files"] else ""))
    L += ["", "## Agents (skill cad-review starts them)"]
    for a in inv["agents"]:
        L.append(f"- **{a['name']}**: {a['description'][:260]}")
    L += ["", "## Part library (`from cadtools.parts import place, cut, bolt_joint`; codes: `cad4ai std find WORDS`)"]
    for g, fams in inv["families"].items():
        L.append(f"- **{g}** ({len(fams)}): " + "; ".join(f"{f['title']} `{f['example']}`" for f in fams))
    L += ["", "## Engineering tables (`from cadtools.strojtab import light as st`)"]
    L.append(", ".join(f"`st.{f['name']}`" for f in inv["strojtab"]))
    L += ["", "## cadtools modules (import in a model script after sys.path.insert(0, ~/.CAD4Ai/lib))"]
    for m in inv["modules"]:
        L.append(f"- `{m['name']}`: {m['doc']}")
    L += ["", "## Hooks (automatic, nothing to call)"]
    for h in inv["hooks"]:
        L.append(f"- {h['event']} [{h['matcher']}]: {h['what']}")
    L += ["", "Signpost by need, researched notes, SolidCraft and the viewer: " + PAGE]
    return "\n".join(L)


STOP = set("the and for with from this that how what which does can into about best make design model cad mm cm "
           "jak pro ktery ktera ktere nebo jako navrhnout navrh udelat model".split())


def _stems(words):
    """Search words: accents folded, short words and numbers dropped, Czech / English endings cut to a stem of at
    most 5 letters (kroužek, kroužky, kroužku -> krouz; ložisko, ložiska -> loz... ), so one word finds its forms."""
    out = []
    for x in re.split(r"[\s,;/()\"'?!.:\-]+", fold(" ".join(words))):
        if len(x) < 3 or x in STOP or re.fullmatch(r"[\d.x]+", x):
            continue
        out.append(x[:5] if len(x) > 5 else x)
    return list(dict.fromkeys(out))


def search(words, limit=12, min_hits=1):
    """Everything that mentions the words (accents and case ignored, stems): signpost rows, commands, skills, agents,
    modules, table functions, part families, best first. min_hits: how many different words an entry must contain.
    -> {rows, commands, skills, agents, modules, strojtab, parts}"""
    ws = _stems(words)
    if not ws:
        return {}
    need = min(min_hits, len(ws))

    def hit(*fields):
        hay = fold(" ".join(str(f) for f in fields))
        return sum(1 for w in ws if w in hay)

    blocks = []
    page = re.sub(r"<!-- brief: start -->.*?<!-- brief: end -->", "", _read(PAGE), flags=re.S)  # the brief matches all
    for line in page.split("\n"):
        if line.startswith("  ") and blocks:
            blocks[-1] += " " + line.strip()
        elif (line.startswith("|") and not line.startswith("|---") and not line.startswith("| Need")) \
                or line.startswith("- "):
            blocks.append(line)

    def top(items, key):
        scored = [(hit(*key(i)), i) for i in items]
        scored = [x for x in scored if x[0] >= need]
        scored.sort(key=lambda x: -x[0])
        return [i for _, i in scored[:limit]]
    inv = inventory()
    fams = [f for g in inv["families"].values() for f in g]
    out = {"rows": top(blocks, lambda b: [b]),
           "commands": [f"{c['name']} {c['usage']}  {c['help']}".strip() for c in
                        top(inv["commands"], lambda c: [c["name"], c["help"]])],
           "skills": [s["name"] for s in top(inv["skills"], lambda s: [s["name"], s["description"]])],
           "agents": [a["name"] for a in top(inv["agents"], lambda a: [a["name"], a["description"]])],
           "modules": [f"{m['name']}: {m['doc']}" for m in top(inv["modules"], lambda m: [m["name"], m["doc"]])],
           "strojtab": [f"st.{f['name']}: {f['doc']}" for f in top(inv["strojtab"], lambda f: [f["name"].replace("_", " "), f["doc"], f.get("words", "")])],
           "parts": [f"{f['title']} `{f['example']}` ({f['path']})" for f in
                     top(fams, lambda f: [f["id"], f["title"], f["path"], f["words"]])]}
    try:   # the solution memory: solved cases, measures and recipes this PC has kept (cadtools/cases.py)
        from . import cases
        mem = cases.search(words, limit=limit, status="solved")
        out["recipes"] = [cases.recipe_text(r) for r in mem if r.get("kind") == "recipe"][:4]
        out["cases"] = [f"{r.get('sig', '')[:90]} -> {cases.hint(r)}" if r.get("kind") != "measure"
                        else f"{r['subjects'][0]}: {r.get('symptom', '')}" for r in mem if r.get("kind") != "recipe"][:4]
    except Exception:  # noqa: BLE001
        pass
    return {k: v for k, v in out.items() if v}


def web_hint(query):
    """Text for the PreToolUse hook before WebSearch / WebFetch: what the plugin already has for this query ('' = nothing)."""
    n = len(_stems([query]))
    r = search([query], limit=4, min_hits=2 if n >= 3 else 1)   # a long query: an entry must share two words
    if not r:
        return ""
    parts = []
    for k in ("recipes", "cases", "rows", "commands", "strojtab", "parts", "skills", "modules"):
        if r.get(k):
            n = 600 if k in ("recipes", "cases") else 160
            parts.append(f"{k}: " + " | ".join(x[:n] for x in r[k][:4]))
    return ("[CAD4Ai] The plugin may already have this - " + "; ".join(parts)
            + f". More: `python \"{CLI}\" can <words>`. The search goes on; use whichever answers better.")
