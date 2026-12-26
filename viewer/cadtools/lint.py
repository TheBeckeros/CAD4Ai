"""Static check of a CadQuery model script before it runs (AST only, milliseconds).

Catches the mistakes that otherwise cost a failed run or a wrong model:
duplicate assembly names, fillet/chamfer after booleans or on all edges, hole(5) meant for an M5 screw,
parameters without comment/unit (the viewer cannot edit them well), unused parameters, export missing or
not STEP, absolute export paths, syntax errors.
"""
import ast
import os
import re

PARAM = re.compile(r"^[A-Z][A-Z0-9_]*$")
from .std import THREAD  # noqa: E402  one thread table for std, lint and the collision check

# hole(5) typed for an M5 screw: size -> (clearance, tap drill)
NOMINAL = {int(k[1:]): (v[3], v[1]) for k, v in THREAD.items() if float(k[1:]).is_integer() and float(k[1:]) >= 3}
BOOL = {"cut", "union", "intersect", "cutBlind", "cutThruAll", "fuse"}


TAPS = {v[1]: k for k, v in THREAD.items()}
HOLE_NAME = re.compile(r"TAP(?!ER)|BORE|HOLE|DRILL|DIRA|VRT|_D$|^D_", re.I)   # a hole diameter, not a length (nor a taper)
THREAD_NAME = re.compile(r"TAP(?!ER)|THREAD|NUT|ZAVIT|MATIC", re.I)            # ... of an internal thread


def _odd_hole(name, v):
    """Warning text when a hole parameter is not a size you can drill (4.134 instead of 4.2)."""
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not HOLE_NAME.search(name) or not 1 <= v <= 40:
        return None
    if THREAD_NAME.search(name) and v not in TAPS:
        near = min(THREAD, key=lambda k: abs(THREAD[k][1] - v))
        return (f"{name} = {v:g} is not a tap drill size; an {near} internal thread is modelled at "
                f"{THREAD[near][1]:g} (tap_drill(\"{near}\"))")
    if abs(v * 10 - round(v * 10)) > 1e-6:
        return f"{name} = {v:g}: drill bits come in 0.1 mm steps ({round(v, 1):g}), or use tap_drill() / hole()"
    return None


def _chain(node):
    """Method names of a call chain a.b().c().d() -> ['b','c','d'] and the root name."""
    names = []
    while isinstance(node, (ast.Call, ast.Attribute)):
        if isinstance(node, ast.Call):
            node = node.func
            continue
        names.append(node.attr)
        node = node.value
    root = node.id if isinstance(node, ast.Name) else None
    return list(reversed(names)), root


_SIZES = {}


def body_sizes(tree, params):
    """Parameters used as a body's own extent: extrude(P), box(P, ..), rect(P, ..), circle(P / 2) outside any cut()."""
    if id(tree) in _SIZES:
        return _SIZES[id(tree)]
    tools = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "cut":
            tools |= {id(x) for a in n.args for x in ast.walk(a)}
    out = set()
    for n in ast.walk(tree):
        if id(n) in tools or not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
            continue
        if n.func.attr in ("extrude", "box", "rect", "circle"):
            for a in n.args:
                if isinstance(a, ast.Name) and a.id in params:
                    out.add(a.id)
                elif isinstance(a, ast.BinOp) and isinstance(a.left, ast.Name) and a.left.id in params \
                        and isinstance(a.op, ast.Div) and isinstance(a.right, ast.Constant) and a.right.value == 2:
                    out.add(a.left.id)
    _SIZES.clear()
    _SIZES[id(tree)] = out
    return out


def _full_span_tool(arg, params, sizes):
    """Two or more of a cut tool's rect()/box() sizes are the body's own full sizes: the tool goes right through."""
    for n in ast.walk(arg):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("rect", "box"):
            full = [a.id for a in n.args if isinstance(a, ast.Name) and a.id in params and a.id in sizes]
            if len(full) >= 2:
                return full
    return None


def lint(script):
    with open(script, encoding="utf-8", errors="replace") as f:
        src = f.read()
    lines = src.split("\n")
    issues = []

    def add(ln, level, msg):
        issues.append((ln, level, msg))
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return [(e.lineno or 0, "error", f"syntax: {e.msg}")]

    late = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) and "cadtools" in (
        (getattr(n, "module", None) or "").split(".")[0], *(a.name.split(".")[0] for a in n.names))]
    if late and not any(n in tree.body for n in late):
        add(min(n.lineno for n in late), "warn", "cadtools is imported only inside a function: what is built before that "
            "is not remembered, every run computes it all again - `import cadtools` at the top, beside cadquery")

    # parameters
    params = {}
    first_def = next((n.lineno for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))), 10 ** 9)
    for n in tree.body:
        if n.lineno > first_def:
            break  # only the parameter block at the top counts as parameters
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                and PARAM.match(n.targets[0].id) and isinstance(n.value, (ast.Constant, ast.UnaryOp)):
            v = n.value
            if isinstance(v, ast.Constant) and not isinstance(v.value, (int, float)):
                continue
            params[n.targets[0].id] = n.lineno
            line = lines[n.lineno - 1]
            if "#" not in line:
                add(n.lineno, "warn", f"parameter {n.targets[0].id} has no comment (\"# what [mm] lo..hi\")")
            elif not re.search(r"\[[^\]]+\]", line.split("#", 1)[1]) and not isinstance(getattr(v, "value", None), bool):
                add(n.lineno, "info", f"parameter {n.targets[0].id}: no [unit] in its comment")
            msg = _odd_hole(n.targets[0].id, getattr(v, "value", None))
            if msg:
                add(n.lineno, "warn", msg)
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    used |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    # parameters may be read by local modules (import model as M; M.WALL), by name (globals()) or by a
    # helper module that does `from model import *`
    others = ""
    try:
        import sys
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if here not in sys.path:
            sys.path.insert(0, here)
        from related import local_modules
        mods = set(local_modules(script)[1:])
        folder = os.path.dirname(os.path.abspath(script))
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith((".", "__")) and d not in ("zaloha", "backup", "old")]
            mods |= {os.path.join(root, f) for f in files if f.endswith(".py")}
            if root.count(os.sep) - folder.count(os.sep) >= 2:
                dirs[:] = []
        for m in mods:
            if os.path.abspath(m) != os.path.abspath(script):
                with open(m, encoding="utf-8", errors="replace") as f:
                    others += f.read()
    except Exception:  # noqa: BLE001
        pass
    dynamic = "globals()" in src or "vars()" in src
    for p, ln in params.items():
        if p not in used and not dynamic and not re.search(rf"\b{p}\b", others):
            add(ln, "warn", f"parameter {p} is never used")

    # boolean history per variable (statement order) and chains
    had_bool = set()
    names_seen = {}
    exports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            meths, root = _chain(node)
            m = meths[-1] if meths else None
            # assembly names
            if m == "add":
                for kw in node.keywords:
                    if kw.arg == "name" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        nm = kw.value.value
                        if re.fullmatch(r"NAUO\d*|SOLID|Body|Open CASCADE STEP translator.*", nm, re.I):
                            add(node.lineno, "info", f"part name \"{nm}\" is what STEP writers give unnamed parts: "
                                "a STEP export read elsewhere renames it part<N>; a specific name keeps parts.json keys valid")
                        if nm in names_seen and names_seen[nm] != node.lineno:
                            add(node.lineno, "error", f"assembly name \"{nm}\" used twice (also line {names_seen[nm]})")
                        names_seen.setdefault(nm, node.lineno)
            if m in ("export", "save", "exportStep") or (m == "export" and root == "exporters"):
                exports.append(node)
            if m == "cut" and node.args:
                span = _full_span_tool(node.args[0], params, body_sizes(tree, params))
                if span:
                    add(node.lineno, "warn", f"cut tool spans the full {' x '.join(span)} of the body: it cuts through "
                        f"the part (a crown, a floor, a wall goes too) - intended? Limit it to the pocket's real depth")
            if m == "hole" and node.args and isinstance(node.args[0], ast.Constant) and \
                    isinstance(node.args[0].value, (int, float)) and node.args[0].value in NOMINAL:
                cl, tap = NOMINAL[node.args[0].value]
                add(node.lineno, "warn", f"hole({node.args[0].value}) - an M{node.args[0].value:g} screw needs clearance {cl}; "
                    f"a tapped hole / nut thread is modelled at the tap drill {tap} (tap_drill(\"M{node.args[0].value:g}\"))")
            if m in ("fillet", "chamfer"):
                before = meths[:-1]
                if len(node.args) < 2 and not node.keywords and not any(x in ("edges", "faces", "vertices") for x in before[-3:])                         and root not in ("self",):
                    add(node.lineno, "warn", f"{m}() without an edges()/faces() selector right before it - applies to ALL edges, fails often")
                if any(x in BOOL for x in before) or (root in had_bool and not any(x in ("box", "rect", "circle", "extrude") for x in before)):
                    add(node.lineno, "info", f"{m}() after a boolean on the same body - the most common failure; prefer filleting before cut/union or select few edges")
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            meths, root = _chain(node.value) if isinstance(node.value, (ast.Call, ast.Attribute)) else ([], None)
            if any(x in BOOL for x in meths):
                had_bool.add(node.targets[0].id)

    # loops adding constant names -> duplicates at run time
    for loop in [n for n in ast.walk(tree) if isinstance(n, (ast.For, ast.While))]:
        for node in ast.walk(loop):
            if isinstance(node, ast.Call) and _chain(node)[0][-1:] == ["add"]:
                for kw in node.keywords:
                    if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                        add(node.lineno, "error", f"assembly name \"{kw.value.value}\" is constant inside a loop - names must be unique (use an f-string with the index)")
    if not exports and params and "import" in src and not re.search(r"^def |^class ", src, re.M) or \
            (not exports and params and "__main__" in src):
        add(0, "warn", "no export/save call found - the viewer and checks need a .cad4ai")
    for node in exports:
        for a in list(node.args) + [k.value for k in node.keywords]:
            if isinstance(a, ast.Constant) and isinstance(a.value, str) and "." in a.value[-6:]:
                if not a.value.lower().endswith((".cad4ai", ".step", ".stp", ".json", ".svg", ".png")):
                    add(node.lineno, "warn", f"export to {a.value} - models are exported as STEP")
                if os.path.isabs(a.value):
                    add(node.lineno, "info", f"absolute export path {a.value} - relative to the script is portable")
    # standard parts modelled by hand: the library has them with real geometry, colours and parts.json data
    uses_lib = re.search(r"\b(part|place|bolt_joint)\(\s*[\"']", src) or "cadtools" in src
    is_lib_code = re.search(r"^\s*from \.\w* import|^\s*from \. import", src, re.M) or \
        os.path.basename(os.path.dirname(os.path.abspath(script))) == "cadtools"
    if not uses_lib and not is_lib_code:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _chain(node)[0][-1:] == ["polygon"] and node.args and \
                    isinstance(node.args[0], ast.Constant) and node.args[0].value in (4, 6):
                add(node.lineno, "warn", "hexagon / square modelled by hand - a nut or screw head? The library has it 1:1: "
                    "part(\"ISO 4032 M8\"), part(\"ISO 4017 M8x30\") ... (cad4ai std find <words>)")
                break
        STDWORD = re.compile(r"(SROUB|ŠROUB|SCREW|BOLT|MATIC|NUT\b|PODLO|WASHER|LOZISK|LOŽISK|BEARING|GEAR|KOLO|PERO\b|KEY\b|KOLIK|KOLÍK|"
                             r"PIN\b|SEGER|CIRCLIP|ORING|O-RING|IPE|HEA|HEB|UPN|PROFIL)", re.I)
        for nm, ln in names_seen.items():
            if STDWORD.search(nm):
                add(ln, "warn", f"part \"{nm}\" looks like a standard part built by hand - take it from the library "
                    f"(part / place / bolt_joint from cadtools.parts; cad4ai std find \"{nm}\")")
                break
    # a bracket / hanger / angle drawn as boxes joined at sharp corners is probably bent sheet metal (self-enhance log 9, 10)
    BENT = re.compile(r"bracket|hanger|angle|trough|tray|flag|clip|holder|cover|lever|konzol|drzak|držák|uhelnik|plech|sheet|bend|"
                      r"úhelnik", re.I)
    NOT_BENT = re.compile(r"machined|milled|cast|extrud|forged|printed|not bent|obráb|odlit|vyfuk", re.I)
    if True:
        for fn in ast.walk(tree):
            if not isinstance(fn, ast.FunctionDef) or not BENT.search(fn.name):
                continue
            doc = ast.get_docstring(fn) or ""
            if NOT_BENT.search(doc) or NOT_BENT.search(fn.name):
                continue
            if any(isinstance(c, ast.Name) and c.id == "sheet" for c in ast.walk(fn)):
                continue                    # the function already builds it with cadtools.sheet
            calls = [c for c in ast.walk(fn) if isinstance(c, ast.Call)]
            boxes = [c for c in calls if (isinstance(c.func, ast.Name) and c.func.id == "box")
                     or (isinstance(c.func, ast.Attribute) and c.func.attr == "box")]
            unions = [c for c in calls if isinstance(c.func, ast.Attribute) and c.func.attr == "union"]
            if len(boxes) >= 2 and unions:
                add(fn.lineno, "warn", f"{fn.name}(): boxes joined at sharp corners - if this is bent sheet metal use "
                    f"cadtools.sheet (real radii, flat pattern, hole and flange rules, design-rules 19); if it is machined / "
                    f"cast / extruded say so in the docstring")
    seen, out = set(), []
    for it in sorted(issues, key=lambda x: (x[0], x[1])):
        if it not in seen:
            seen.add(it)
            out.append(it)
    return out


def text(script, show_info=False):
    iss = [i for i in lint(script) if show_info or i[1] != "info"]
    if not iss:
        return "[lint] no issues"
    b = os.path.basename(script)
    return "\n".join(f"[lint] {b}:{ln} {lvl}: {msg}" for ln, lvl, msg in iss[:25])
