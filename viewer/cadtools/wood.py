"""Joints of boards and timber in one call, each with its holes in both parts, and the plan by which boards are sawn from whole sheets.

    from cadtools import wood
    j = wood.screw("CONFIRMAT 7x50", at=(9, 40, 600), up=(0, 0, 1), through=18)     # head on the face at `at`, `up` out of it; the board it goes through
    side = j.cut(side); shelf = j.cut(shelf, "pilot"); j.add_to(assy, "J1")         # countersunk clearance in the first, the pilot in the second
    d = wood.dowel("DOWEL 8x35", at=(18, 40, 300), up=(1, 0, 0), first=12)          # `at` = where the two faces meet; 12 mm in the part behind `up`
    a = d.cut(a); b = d.cut(b)
    wood.screw("WOODSCREW", at, up, through=18, into=30)                            # the screw is chosen: at least twice as deep as the board is thick

Rules it keeps or says aloud: a screw into the end of a chipboard (within 3 d of a face) splits it unless it is a confirmat with its pilot; the thread
reaches at least 6 d into the second part and does not come out of it; a dowel sits a third of the board from its faces."""
import math

from . import lib_wood as W

SHEET = {"plywood": (2500.0, 1250.0), "mdf": (2800.0, 2070.0), "chipboard": (2800.0, 2070.0), "osb": (2500.0, 1250.0), "board": (2500.0, 1250.0)}      # [mm] whole boards
KERF, TRIM = 4.0, 10.0           # [mm] the saw cut; what is cut off round a sheet first


class Joint:
    def __init__(self, code, at, up, **info):
        self.code, self.at, self.up, self.info, self.warn = code, tuple(at), up, info, []

    def part(self):
        from .parts import place
        return place(self.code, at=self.info.get("from", self.at), up=self.up)

    def cut(self, body, kind=None):
        """The hole in a part: "clearance" (the board under the head), "pilot" (what the thread holds in), "hole" (dowel, either part)."""
        from .parts import cut
        dowel = "from" in self.info
        kind = "hole" if dowel else {None: "clearance", "pilot": "tap"}.get(kind, kind)
        if dowel:                                              # half a millimetre of room for glue at either end
            from .parts import drill
            a, u, L = self.info["from"], self.up, self.info["L"]
            return drill(body, tuple(p + (L + .5) * q for p, q in zip(a, u)), self.info["d"], L + 1.0, u)
        return cut(body, self.code, kind, at=self.at, up=self.up)

    def add_to(self, assy, name):
        assy.add(self.part(), name=f"{name}_{self.code.replace(' ', '_')}")
        return assy


def screw(code, at, up, through, into=None):
    """A screw with its head flush at `at`. through: thickness of the part under the head; into: how deep the next part is there [mm]."""
    from .parts import _unit
    up, code = _unit(up), code.strip()
    if " " not in code:                                        # chosen: the thread at least as deep again as the board, d by its thickness
        d = next((x for x in sorted(W.WOODSCREW) if x >= through / 5), 8) if code != "CONFIRMAT" else 7
        lens = W.LENGTHS[d] if code != "CONFIRMAT" else W.CONFIRMAT[7][4]
        want = through + max(6 * d, 1.2 * through)
        top = through + into - 3 if into else math.inf
        L = next((x for x in lens if want <= x <= top), None) or max((x for x in lens if x <= top), default=None)
        if L is None:
            raise ValueError(f"no {code} fits into {into:g} mm behind a board of {through:g}")
        code = f"{code} {d:g}x{L:g}"
    d, L = (float(x) for x in code.split()[1].split("x"))
    j = Joint(code, at, up, d=d, L=L, holds=L - through)
    want = 25 if code.startswith("CONFIRMAT") else 6 * d       # a confirmat has a thicker core and a coarser thread
    if L - through < want:
        j.warn.append(f"{code} holds only {L - through:g} mm in the second part, {want:g} wanted")
    if into and L > through + into - 2:
        j.warn.append(f"{code} comes out of the second part ({into:g} mm deep)")
    for w in j.warn:
        print(f"[CAD4Ai] wood: {w}")
    return j


def dowel(code, at, up, first=None):
    """A dowel across the faces that meet at `at`: `first` mm of it in the part behind `up` (half by itself), the rest in the part `up` points into."""
    from .parts import _unit
    up = _unit(up)
    d, L = (float(x) for x in code.split()[1].split("x"))
    first = L / 2 if first is None else float(first)
    j = Joint(code, at, up, d=d, L=L)
    j.info["from"] = tuple(a - first * u for a, u in zip(at, up))
    return j


# ---------------------------------------------------------------- sawing boards

def kind_of(material):
    """Which whole board a part is sawn from, None for what is no board of wood."""
    import re
    m = (material or "").lower()
    return next((k for k, rx in (("plywood", r"plywood|překližk|preklizk|multiplex"), ("mdf", r"\bmdf|\bhdf"), ("chipboard", r"\bdtd|\bltd\b|lamino|dřevotřísk|chipboard|particle"), ("osb", r"\bosb"),
                                 ("board", r"spárovk|sparovk|biodesk|board of|deska dřev")) if re.search(rx, m)), None)


def _fit(free, w, h, turn):
    """(waste, index of the free rectangle, turned) for the tightest place."""
    best = None
    for i, (_, _, W_, H_) in enumerate(free):
        for t, (a, b) in enumerate(((w, h), (h, w)) if turn else ((w, h),)):
            if a <= W_ + 1e-6 and b <= H_ + 1e-6:
                s = (min(W_ - a, H_ - b), max(W_ - a, H_ - b), i, bool(t))
                best = min(best, s) if best else s
    return best


def _pack(pieces, sheet, kerf, trim, order, split):
    """[[(name, x, y, w, h, turned)]] sheets of guillotine cuts (every cut goes right across, as a panel saw does)."""
    A, B = sheet[0] - 2 * trim, sheet[1] - 2 * trim
    out, frees = [], []
    for n, w, h, turn in sorted(pieces, key=order, reverse=True):
        spot = None
        for k, free in enumerate(frees):
            f = _fit(free, w, h, turn)
            if f and (spot is None or f[:2] < spot[1][:2]):
                spot = (k, f)
        if spot is None:
            frees.append([(trim, trim, A, B)])
            out.append([])
            f = _fit(frees[-1], w, h, turn)
            if f is None:
                raise ValueError(f"{n}: {w:g} x {h:g} mm is larger than a board of {sheet[0]:g} x {sheet[1]:g}" + ("" if turn else " with its grain along it"))
            spot = (len(out) - 1, f)
        k, (_, _, i, t) = spot
        x, y, W_, H_ = frees[k].pop(i)
        a, b = (h, w) if t else (w, h)
        out[k].append((n, round(x, 1), round(y, 1), round(a, 1), round(b, 1), t))
        right, up = W_ - a - kerf, H_ - b - kerf
        across = split(W_ - a, H_ - b)
        rest = [(x + a + kerf, y, right, H_ if across else b), (x, y + b + kerf, a if across else W_, up)]
        frees[k] += [r for r in rest if r[2] > 20 and r[3] > 20]
    return out


def saw_plan(pieces, sheet, kerf=KERF, trim=TRIM):
    """pieces = [(name, length along the grain, width, may it be turned)] -> the best of several ways to saw them:
    {"sheets": [[(name, x, y, w, h, turned)]], "used_pct"}"""
    fits = lambda p, a, b: p[1] <= a and p[2] <= b or p[3] and p[2] <= a and p[1] <= b  # noqa: E731
    if trim and any(not fits(p, sheet[0] - 2 * trim, sheet[1] - 2 * trim) and fits(p, *sheet) for p in pieces):
        trim = 0.0                                             # a piece as long as the board itself (a floor, a sheathing): its factory edges are used
    best = None
    for order in (lambda p: (p[1] * p[2], p[1]), lambda p: (max(p[1], p[2]), p[1] * p[2]), lambda p: (min(p[1], p[2]), max(p[1], p[2])), lambda p: (p[1] + p[2],), lambda p: (p[2], p[1]), lambda p: (p[1], p[2])):
        for split in (lambda r, u: r > u, lambda r, u: r <= u, lambda r, u: True, lambda r, u: False):
            s = _pack(pieces, sheet, kerf, trim, order, split)
            last = sum(p[3] * p[4] for p in s[-1])                 # as few sheets as it takes, and little on the last one
            if best is None or (len(s), last) < best[0]:
                best = ((len(s), last), s)
    s = best[1]
    return {"sheets": s, "used_pct": round(100 * sum(p[3] * p[4] for x in s for p in x) / (len(s) * sheet[0] * sheet[1]), 1)}


def svg(plan, sheet, px=620):
    """One picture per sheet with the pieces and their sizes."""
    import html
    k, out = px / sheet[0], []
    for s in plan["sheets"]:
        L = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{px}' height='{sheet[1] * k:.0f}' viewBox='0 0 {sheet[0]:g} {sheet[1]:g}' font-family='Segoe UI,Arial,sans-serif'>"
             f"<rect width='{sheet[0]:g}' height='{sheet[1]:g}' fill='#f1e6d2' stroke='#8a6d3b' stroke-width='4'/>"]
        for n, x, y, w, h, t in s:
            y = sheet[1] - y - h
            size = f"{w:g} × {h:g}"
            tall = h > 1.4 * w
            room, thick = (h, w) if tall else (w, h)
            f = max(14, min(44, thick / 3.2, 1.7 * room / max(len(n), len(size))))
            mid = f"translate({x + w / 2:.1f} {y + h / 2:.1f})" + (" rotate(-90)" if tall else "")
            L.append(f"<rect x='{x:g}' y='{y:g}' width='{w:g}' height='{h:g}' fill='#fff' stroke='#1b1e24' stroke-width='3'/><g transform='{mid}' text-anchor='middle' font-size='{f:.0f}'>"
                     f"<text y='-{.15 * f:.0f}'>{html.escape(n)}</text><text y='{f:.0f}' fill='#5a6170'>{size}</text></g>")
        out.append("".join(L) + "</svg>")
    return out
