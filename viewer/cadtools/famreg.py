"""Registry of standard-part families: one code -> dimensions, geometry, anchors, counterpart tools, colours.

    from cadtools.std import part, tool, apply_colors       # (part / place also in cadtools.parts)
    s = part("DIN 933 M8x30")          # any registered code, ISO / DIN / EN synonyms, '_' or no spaces work too
    p = part("IPE 200", L=1500)        # keyword arguments go to the family (length, teeth, ...)
    k = tool("DIN 6885 A 8x7x40", "shaft")   # counterpart: keyseat volume in the part's own frame
    apply_colors(assy)                 # body / thread / seal colours, right before assy.export()

A family = id, tree path (Czech, as in CAD libraries), standard numbers that select it, a regex for the
size part of the code, parse() -> dims dict, build(dims) -> cq.Workplane, anchors(dims), tools{kind: fn(dims)},
a table (columns + rows) for the viewer, an example, aliases for search, value source and status.

Colours travel with the geometry: build functions call paint(shape, rgb) on solids or faces; apply_colors finds
them again in any placed / rotated copy by a transform-invariant signature (surface type + area, solid volume),
and every library part without its own colour gets its family colour. Thread rings are found by geometry
(screws.thread_faces).
"""
import contextlib
import hashlib
import io
import json
import math
import os
import re
import unicodedata

FAMILIES = {}          # id -> Family
_ORDER = []            # registration order (tree order)
_LOADED = False
STEEL = (0.70, 0.69, 0.67)
THREAD_FACTOR = 0.78   # thread zones: the part colour times this
DARK_STEEL = (0.42, 0.43, 0.45)
STRUCT = (0.52, 0.53, 0.55)
BRASS = (0.80, 0.65, 0.30)
COPPER = (0.78, 0.47, 0.30)
RUBBER = (0.12, 0.12, 0.13)
NYLON = (0.30, 0.45, 0.85)
ALU = (0.80, 0.81, 0.83)
BLACK_OX = (0.22, 0.22, 0.24)

PREFIX = r"(?:ISO|DIN|EN|CSN|ČSN|SN)?[\s\-]*"


class Family:
    def __init__(self, fid, title, path, nums=(), regex=None, parse=None, build=None, rows=None, columns=None,
                 example="", aliases="", ptype="fastener", source="", status="unverified", anchors=None,
                 tools=None, color=STEEL, note="", words=(), mass_ref=None):
        self.id, self.title, self.path = fid, title, path
        self.nums = list(nums)            # standard numbers / leading words that select the family
        self.words = list(words)          # keywords that select it without a standard prefix (IPE, KM, GEAR)
        self.regex = re.compile(regex, re.I) if regex else None
        self.parse, self.build = parse, build
        self.rows, self.columns = rows or [], columns or []
        self.example, self.aliases, self.ptype = example, aliases, ptype
        self.source, self.status, self.note = source, status, note
        self.anchor_fn, self.tools, self.color = anchors, tools or {}, color
        self.mass_ref = mass_ref          # fn(dims) -> reference mass [kg] or kg/m for the self check
        head = []
        for n in sorted(self.nums, key=len, reverse=True):  # longest first; "DIN 933": prefix required, any spacing ("DIN933", "DIN_933", "DIN-933")
            head.append(re.escape(n).replace(r"\ ", r"[\s\-]*").replace(r"\-", r"[\s\-]*") + r"(?![0-9])")
        for w in self.words:  # "IPE", "KM": not followed by a letter ("IPE200", "KM4" fine; "IPEA" is another word)
            head.append(re.escape(w).replace(r"\ ", r"[\s\-]*") + r"(?![A-Z])")
        self.head = re.compile(r"(?<![A-Z0-9.])(?:" + "|".join(head) + r")", re.I) if head else None

    def match(self, code, kw):
        m = self.head.search(code) if self.head else None
        if not m:
            return None
        rest = code[m.end():].strip(" _-/")
        token = code[m.start():m.end()]
        sm = self.regex.match(rest) if self.regex else None
        if self.regex and not sm:
            return None
        g = sm.groupdict() if sm else {}
        d = self.parse(g, token, kw) if self.parse else dict(g)
        if d is None:
            return None
        d.setdefault("std", self.id)
        d.setdefault("type", self.ptype)
        d["family"] = self.id
        d.setdefault("std_code", std_code(self.id, d))
        return d

    def anchors(self, d):
        return self.anchor_fn(d) if self.anchor_fn else {"origin": (0, 0, 0), "axis": "+Z"}


# Families whose sizes a second source gives too: {family: the sizes it does not have, or gives differently}. Kept true by
# tests/test_second_source.py (public tables) and the engineering tables (bearings); a new or changed size must agree or be listed.
TWO_SOURCES = {
    **{k: () for k in ("ISO 4017", "ISO 4014", "ISO 4762", "ISO 10642", "ISO 7380", "DIN 7984", "ISO 1207", "ISO 1580", "ISO 2009",
                       "ISO 14580", "ISO 14583", "ISO 4026", "ISO 4027", "ISO 4028", "ISO 4029", "DIN 478", "DIN 479", "DIN 580", "ISO 4032",
                       "ISO 4035", "ISO 7040", "DIN 985", "ISO 10511", "DIN 1587", "DIN 917", "DIN 6923", "DIN 508", "ISO 7089", "ISO 7090",
                       "ISO 7089 HV300", "ISO 7092", "ISO 7093", "DIN 6916", "DIN 6797 A", "DIN 6797 J", "DIN 6798 A", "DIN 6798 J", "DIN 93",
                       "DIN 463", "DIN 432", "DIN 434", "DIN 435", "DIN 436", "DIN 440", "ISO 8752", "ISO 15977", "DIN 6885", "DIN 472",
                       "ISO 15 self-aligning")},
    "ISO 7379": ("6", "12"), "ISO 7045": ("M2.5", "M3", "M5"), "ISO 7049": ("ST3.9",), "ISO 7050": ("ST3.9",), "ISO 1479": ("ST4.2",),
    "ISO 7042": ("M4",), "DIN 557": ("M3", "M4"), "DIN 562": ("M12", "M16"), "DIN 6334": ("M5",), "DIN 315": ("M12",),
    "DIN 127": ("M30",), "ISO 13337": ("1", "1.5"), "DIN 6799": ("1.9",), "DIN 471": ("90",),
    "DIN 981": ("KM7", "KM8", "KM9", "KM10", "KM11", "KM12"),
    "ISO 15 deep groove": ("623", "624", "625", "626", "627", "628", "629", "608", "609", "607", "606", "605", "604", "688", "689", "686",
                           "685", "684", "695", "696", "697", "698", "699"),
    "ISO 15 angular contact": ("7300", "7301", "7302", "7309", "7310", "7311", "7312"),
    "ISO 15 cylindrical roller": ("NU319",), "ISO 355 tapered roller": ("30310", "32204", "32205"),
}


def status(f, d=None):
    """How far the sizes can be trusted: the family's own status, "two sources" when a second table gives the same (for one size when
    `d`, its dimensions, are given). Equal is not proven: both may copy one mistake, so it is not called verified."""
    if f.status != "unverified" or f.id not in TWO_SOURCES:
        return f.status
    d = d or {}
    size = str(d.get("size") or "")
    v = next((x for x in (d.get("km"), d.get("ds"), d.get("bearing"), size if size.startswith(("M", "ST")) else None, d.get("d")) if x), "")
    key = f"{v:g}" if isinstance(v, (int, float)) else str(v).split("-")[0].split(" ")[0]
    return "unverified" if key in TWO_SOURCES[f.id] else "two sources"


def std_code(fid, d):
    """Canonical code of a part for parts.json 'standard' (ISO 4017 M8x30, IPE 200x1500, 6204-2RS, KM4 ...)."""
    sz = str(d.get("pitch_code") or d.get("size") or "")
    L = d.get("L")
    if d.get("profile"):
        return f"{d['profile']}x{L:g}" if L else str(d["profile"])
    if d.get("bearing") or sz.startswith(("KM", "MB", "HK")) or fid in sz:
        return sz
    code = f"{fid} {sz}".strip()
    if L and re.fullmatch(r"(M|ST)[\d.]+(x[\d.]+)?", sz):   # screws / studs: size (+ fine pitch) x length
        code += f"x{L:g}"
    return code


def register(fam):
    FAMILIES[fam.id] = fam
    _ORDER.append(fam.id)
    return fam


def load():
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    from . import lib_screws, lib_nuts, lib_washers, lib_pins, lib_shaft, lib_profiles, lib_bearings, lib_gears, lib_motion, lib_wood  # noqa: F401


def norm(code):
    c = str(code).replace("_", " ").replace("×", "x").replace(",", ".")
    c = re.sub(r"\s+", " ", c).strip()
    return c


def lookup(code, kw=None):
    """(family, dims) for a code, or (None, None). A code an own family claims (its anchored pattern, ~/.CAD4Ai/library)
    is the user's: (None, None), so std / parts take it there - "OKNO 1250x1450" was read as a 12xx bearing."""
    from . import userlib
    if userlib.match(str(code)):
        return None, None
    load()
    c = norm(code)
    kw = kw or {}
    best = None
    for fid in _ORDER:
        f = FAMILIES[fid]
        try:
            d = f.match(c, kw)
        except (KeyError, ValueError) as e:
            if best is None:
                best = (f, e)
            continue
        if d is not None:
            return f, d
    if best is not None:
        raise ValueError(f"{best[0].id}: {best[1]}")
    return None, None


# ---------------------------------------------------------------- size parsing helpers

def num(x, default=None):
    return float(x) if x not in (None, "") else default


METRIC = r"M(?P<d>\d+(?:\.\d+)?)(?:\s*x\s*(?P<a>\d+(?:\.\d+)?))?(?:\s*x\s*(?P<b>\d+(?:\.\d+)?))?"


def metric(g, length=True):
    """'M10x1.25x40' -> size, fine pitch, L. length=False: a single x value is the pitch (nuts)."""
    size = f"M{float(g['d']):g}"
    a, b = num(g.get("a")), num(g.get("b"))
    P, L = None, None
    if b is not None:
        P, L = a, b
    elif a is not None:
        if length:
            L = a
        else:
            P = a
    return size, P, L


def pitch(size, P=None):
    from .std import THREAD, FINE
    if P:
        if f"{size}x{P:g}" not in FINE and size in THREAD and abs(THREAD[size][0] - P) > 1e-9:
            raise ValueError(f"unknown fine thread {size}x{P:g} (have {', '.join(k for k in FINE if k.startswith(size + 'x')) or 'none'})")
        return P
    if size not in THREAD:
        raise ValueError(f"unknown thread {size}")
    return THREAD[size][0]


def tap(size, P=None):
    from .std import tap_drill
    return tap_drill(f"{size}x{P:g}" if P else size)


def table(t, key, what):
    if key not in t:
        raise ValueError(f"{what}: no size {key} (have {', '.join(str(k) for k in t)})")
    return t[key]


def sizes_sorted(keys):
    def k(s):
        m = re.search(r"\d+(?:\.\d+)?", str(s))
        return (float(m.group(0)) if m else 0, str(s))
    return sorted(keys, key=k)


# ---------------------------------------------------------------- colours that follow the geometry

_PAINT = {}   # signature -> rgb


def _sig(shape):
    import cadquery as cq
    if isinstance(shape, cq.Solid):
        return ("S", round(shape.Volume(), 3), round(shape.Area(), 3))
    if isinstance(shape, cq.Face):
        return ("F", shape.geomType(), round(shape.Area(), 4), len(shape.Edges()))
    return None


def paint(shapes, rgb):
    """Remember a colour for solids / faces of a library part (found again after place / rotate)."""
    import cadquery as cq
    if isinstance(shapes, cq.Workplane):
        shapes = shapes.vals()
    if not isinstance(shapes, (list, tuple)):
        shapes = [shapes]
    for s in shapes:
        for x in ([s] if isinstance(s, (cq.Solid, cq.Face)) else s.Solids() or s.Faces()):
            k = _sig(x)
            if k:
                _PAINT[k] = tuple(rgb)


_BODY = {}    # solid signature -> family colour (default body colour of a library part)


def body_color(wp, rgb):
    import cadquery as cq
    for s in (wp.vals() if isinstance(wp, cq.Workplane) else [wp]):
        for so in (s.Solids() if hasattr(s, "Solids") else []):
            _BODY[_sig(so)] = tuple(rgb)
    return wp


def apply_colors(assy):
    """Body colour of library parts, painted faces / solids (seals, inserts...) and dark thread rings for every
    part of a cq.Assembly. Call right before assy.export(). Returns the number of coloured sub-shapes."""
    import cadquery as cq
    from . import screws
    n = 0
    memo = {}   # id(node.obj) -> (body colour, [(face, rgb)], has thread rings): a part placed 40 times is measured once

    # painted faces are looked up by area; the area is computed only for faces whose surface type and edge count
    # match a painted face (most faces of a big assembly match none)
    face_pre = {(k[1], k[3]) for k in _PAINT if k and k[0] == "F"}
    solid_paint = any(k and k[0] == "S" for k in _PAINT)

    def look(obj):
        shapes = obj.vals() if isinstance(obj, cq.Workplane) else [obj]
        shapes = [s for s in shapes if isinstance(s, cq.Shape)]
        solids = [so for s in shapes for so in s.Solids()]
        sigs = [_sig(so) for so in solids] if (_BODY or solid_paint) else [None] * len(solids)
        body = None
        for sg in sigs:
            body = _BODY.get(sg)
            if body:
                break
        subs = []
        if _PAINT:
            for so, sg in zip(solids, sigs):
                c = _PAINT.get(sg) if sg else None
                if c:
                    subs += [(f, c) for f in so.Faces()]
                    continue
                for f in so.Faces():
                    if (f.geomType(), len(f.Edges())) not in face_pre:
                        continue
                    c = _PAINT.get(_sig(f))
                    if c:
                        subs.append((f, c))
        done = {f for f, _ in subs}      # compared as OCC faces: thread_faces makes its own Python objects
        rings = [f for s in shapes for f in screws.thread_faces(s)]
        subs += [(f, screws.THREAD_DARK) for f in rings if f not in done]
        return body, subs, bool(rings)
    def cached_look(obj):
        """look() remembered on disk by the shapes' BREP hash: an unchanged part is not measured again next build."""
        shapes = [s for s in (obj.vals() if isinstance(obj, cq.Workplane) else [obj]) if isinstance(s, cq.Shape)]
        try:
            key, maps = _color_key(obj, shapes)
        except Exception:  # noqa: BLE001 - no cache, just measure
            return look(obj)
        f = os.path.join(_color_dir(), key + ".json")
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
            subs = [(cq.Shape.cast(maps[si].FindKey(fi + 1)), tuple(c)) for si, fi, c in d["subs"]]
            return (tuple(d["body"]) if d["body"] else None), subs, d["rings"]
        except (OSError, ValueError, KeyError, IndexError):
            pass
        body, subs, rings = look(obj)
        out = []
        for face, c in subs:
            for si, m in enumerate(maps):
                i = m.FindIndex(face.wrapped)
                if i:
                    out.append([si, i - 1, list(c)])
                    break
        if len(out) == len(subs):
            with contextlib.suppress(OSError):
                os.makedirs(os.path.dirname(f), exist_ok=True)
                tmp = f"{f}.{os.getpid()}.tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump({"body": list(body) if body else None, "subs": out, "rings": rings}, fh)
                os.replace(tmp, f)
        return body, subs, rings
    for _, node in assy.traverse():
        if node.obj is None:
            continue
        k = id(node.obj)
        if k not in memo:
            memo[k] = (node.obj, cached_look(node.obj))   # the object is kept so its id is not reused meanwhile
        body, subs, rings = memo[k][1]
        if node.color is None and body:
            node.color = cq.Color(*body)
        if rings and node.color is None:
            node.color = cq.Color(*STEEL)
        base = node.color.toTuple()[:3] if node.color is not None else STEEL
        for f, c in subs:
            if tuple(c) in (screws.THREAD_SHADE, screws.THREAD_DARK):     # thread: a shade darker than the part
                c = tuple(round(v * THREAD_FACTOR, 4) for v in base)
            node._subshape_colors[f] = cq.Color(*c)   # = addSubshape without its per-face isSubshape search (f is a face of node.obj)
        n += len(subs)
    return n


def _color_dir():
    from .core import CACHE
    return os.path.join(CACHE, "colors")


_COLOR_VERSION = None


def _color_version():
    """Changes when the colouring rules change (this module, screws, the library families)."""
    global _COLOR_VERSION
    if _COLOR_VERSION is None:
        here = os.path.dirname(os.path.abspath(__file__))
        names = sorted(f for f in os.listdir(here) if f in ("famreg.py", "screws.py") or f.startswith("lib_"))
        stamp = "|".join(f"{f}:{os.path.getsize(os.path.join(here, f))}:{int(os.path.getmtime(os.path.join(here, f)))}"
                         for f in names)
        _COLOR_VERSION = hashlib.sha1(stamp.encode()).hexdigest()[:8]
    return _COLOR_VERSION


def _color_key(obj, shapes):
    """(cache key, face maps) of a part's shapes, by the digest of their compound's BREP text (the one the save uses)."""
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from .core import part_brep
    h = hashlib.sha1(_color_version().encode())
    h.update(part_brep(obj, shapes).sha1.encode())
    maps = []
    for s in shapes:
        m = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(s.wrapped, TopAbs_FACE, m)
        maps.append(m)
    return h.hexdigest()[:20], maps


# ---------------------------------------------------------------- search and tree

def _n(t):
    t = unicodedata.normalize("NFKD", str(t).lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def find(query, k=8):
    """Families matching Czech / English words, a standard number or a size -> [{family, title, path, example}]."""
    load()
    q = [w for w in re.split(r"[\s,;/]+", _n(query)) if w]
    size = next((w.upper() for w in q if re.fullmatch(r"m\d+(\.\d+)?", w)), None)
    out = []
    for fid in _ORDER:
        f = FAMILIES[fid]
        hay = _n(" ".join([f.id, f.title, f.path, f.aliases, " ".join(f.nums), " ".join(f.words)]))
        score = sum(2 if re.search(r"(^|\W)" + re.escape(w) + r"($|\W)", hay) else 1 for w in q if w in hay)
        if not score or (size and q and len(q) == 1):
            continue
        ex = f.example
        if size and re.search(r"M\d", ex):
            ex = re.sub(r"M\d+(\.\d+)?", size, ex, count=1)
        out.append({"family": f.id, "title": f.title, "path": f.path, "example": ex, "score": score,
                    "status": status(f)})
    out.sort(key=lambda x: -x["score"])
    return out[:k]


def row_code(f, row):
    """A code that opens this table row in 3D (checked by parsing), or None."""
    k = row[0] if row else None
    cands = []
    ex = f.example
    if isinstance(k, str) and re.fullmatch(r"M[\d.]+x[\d.]+", k):     # fine thread row
        cands.append(re.sub(r"M[\d.]+x[\d.]+", k, ex, count=1))
    if isinstance(k, str) and re.fullmatch(r"M\d+(\.\d+)?", k):
        cands.append(re.sub(r"M\d+(\.\d+)?", k, ex, count=1))
    elif isinstance(k, str) and k.startswith("ST"):
        cands.append(re.sub(r"ST[\d.]+", k, ex, count=1))
    elif isinstance(k, (int, float)) and f.words:
        cands += [f"{f.words[0]} {k:g}x1000", f"{f.id} {k:g}"]
    elif isinstance(k, (int, float)):
        cands += [re.sub(r"(?<=\s)[\d.]+(?=x|$)", f"{k:g}", ex, count=1), f"{f.nums[0] if f.nums else f.id} {k:g}"]
    elif isinstance(k, str):
        cands += [k, f"{f.words[0]} {k}" if f.words else k, f"{f.nums[0]} {k}" if f.nums else k,
                  re.sub(r"\d+(\.\d+)?x\d+(\.\d+)?(x\d+(\.\d+)?)?", k, ex, count=1),
                  re.sub(r"\d+(\.\d+)?x\d+(\.\d+)?", k, ex, count=1)]
    for c in cands:
        try:
            fam, _ = lookup(c)
        except (ValueError, KeyError):
            continue
        if fam is f:
            return c
    return None


def tree():
    """Families grouped by path for the viewer: [{id, title, path, example, columns, rows, ...}]."""
    load()
    out = []
    for fid in _ORDER:
        f = FAMILIES[fid]
        out.append({"id": f.id, "title": f.title, "path": f.path, "columns": f.columns, "rows": f.rows,
                    "codes": [row_code(f, r) for r in f.rows], "example": f.example, "source": f.source, "status": status(f),
                    "note": f.note, "aliases": " ".join([f.aliases] + f.nums + f.words), "tools": sorted(f.tools),
                    "origin": "built-in"})
    return out


# ---------------------------------------------------------------- common geometry helpers

def revolve(segs, clean=True):
    """Solid of revolution about Z from an XZ half-plane profile: [(x, z) | ("arc", mid, end)]."""
    import cadquery as cq
    wp = cq.Workplane("XZ").moveTo(*segs[0])
    for s in segs[1:]:
        wp = wp.threePointArc(s[1], s[2]) if s[0] == "arc" else wp.lineTo(*s)
    return wp.close().revolve(360, (0, 0, 0), (0, 1, 0), clean=clean)


def ring(r_out, r_in, h, z0=0.0):
    import cadquery as cq
    w = cq.Workplane("XY").workplane(offset=z0).circle(r_out)
    if r_in > 0:
        w = w.circle(r_in)
    return w.extrude(h)


def hexagon(s, h, z0=0.0):
    import cadquery as cq
    return cq.Workplane("XY").workplane(offset=z0).polygon(6, s / math.cos(math.pi / 6)).extrude(h)


def square(a, h, z0=0.0):
    import cadquery as cq
    return cq.Workplane("XY").workplane(offset=z0).rect(a, a).extrude(h)
