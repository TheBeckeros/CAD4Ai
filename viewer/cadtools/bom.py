"""What it takes to build the model: what to buy, what to cut from bars, what to make, and what is still undecided.

    cad4ai bom M.cad4ai [--stock 6000] [--kerf 3] [--set 2] [--csv FILE] [--html FILE] [--lang cs|en]

Everything comes from the model: pieces and shapes from its manifest (equal parts have the same shape, so they are counted, not guessed
from names), designations and materials from <model>.parts.json, bar sections from the library codes (SHS, IPE, FL, ALU ...). Nothing is
filled in from memory: a bought part without a designation, a made part without a material or a doubtful length comes back as an open question.
parts.json may say "item": "text" for several solids that are bought as one thing (a motor with its flange and shaft)."""
import csv
import html
import io
import json
import math
import os
import re

from . import alike, core, scaffold, std

BOUGHT = ("fastener", "bearing", "seal", "spring", "purchased", "electrical")
BAR = 6000.0      # [mm] usual length of a bar
KERF = 3.0        # [mm] one saw cut

T = {   # headings of the files
    "en": {"buy": "Buy", "cut": "Cut from bars", "make": "Make", "open": "Still to decide", "n": "Pieces", "code": "Designation", "parts": "Parts",
           "mat": "Material", "len": "Length [mm]", "size": "Size [mm]", "kg": "Mass [kg]", "sec": "Section", "bar": "Bar", "rest": "Rest [mm]",
           "where": "Used in", "how": "How", "total": "Total", "bars": "bars", "sets": "sets", "kind": "Kind", "steps": "Order of assembly", "mirror": "mirrored", "boards": "Saw from boards", "used": "used", "wide": "Width [mm]"},
    "cs": {"buy": "Nakoupit", "cut": "Nařezat z tyčí", "make": "Vyrobit", "open": "Zbývá rozhodnout", "n": "Kusů", "code": "Označení", "parts": "Díly",
           "mat": "Materiál", "len": "Délka [mm]", "size": "Rozměr [mm]", "kg": "Hmotnost [kg]", "sec": "Profil", "bar": "Tyč", "rest": "Zbytek [mm]",
           "where": "Kde", "how": "Jak", "total": "Celkem", "bars": "tyčí", "sets": "sad", "kind": "Druh", "steps": "Postup montáže", "mirror": "zrcadlově", "boards": "Nařezat z desek", "used": "využito", "wide": "Šířka [mm]"},
}


ASK = {
    "longer": ("{}: the model is {:.0f} mm long, its designation says {}", "{}: v modelu má {:.0f} mm, označení říká {}"),
    "nocode": ("{}: bought, {}x, no designation (parts.json \"standard\": maker and type)", "{}: kupuje se, {}×, chybí označení (výrobce a typ)"),
    "chain": ("{}: energy chain without maker and type", "{}: energetický řetěz bez výrobce a typu"),
    "bar": ("{}: a piece of {:.0f} mm is longer than the bar ({:.0f} mm)", "{}: kus {:.0f} mm je delší než tyč ({:.0f} mm)"),
    "read": ("{} parts: the designation was read from their names or their shape, there is no parts.json", "{} dílů: označení je přečtené z názvu nebo tvaru, parts.json k nim není"),
    "grade": ("screws and nuts without a property class (8.8, 10.9, A2-70 ...) and coating, {} sizes: {} (add it to \"standard\" or as \"grade\" in parts.json)",
              "šrouby a matice bez třídy pevnosti (8.8, 10.9, A2-70 …) a povrchu, {} velikostí: {} (doplnit do \"standard\" nebo jako \"grade\" v parts.json)"),
    "nomat": ("{}: no material", "{}: chybí materiál"),
    "rho": ("{}: density of \"{}\" unknown, its mass is counted as steel", "{}: hustota materiálu „{}“ není známá, hmotnost je počítaná jako ocel"),
}


GRADE = re.compile(r"\bA[1-8]L?\b|(?<![a-z\d.])(?:4\.[68]|5\.[68]|6\.8|8\.8|9\.8|10\.9|12\.9)(?![x\d.])|\b\d\dH\b|\b(?:class|tř\.?|třída)\s*\d+", re.I)


def _threaded(code):
    """A screw or a nut one orders by its strength: its standard says none (EN 14399 does: 10.9), a self-tapping one has none."""
    from . import famreg
    try:
        f, d = famreg.lookup(code)
    except (ValueError, KeyError):
        return False
    return bool(f) and f.path.startswith(("Šrouby/", "Matice/")) and "14399" not in f.id and f.id != "DIN 580" and not d.get("km") and not str(d.get("size")).startswith("ST")


def _stem(names):
    """What equal parts are called together: FOOT_FL, FOOT_FR -> FOOT."""
    if len(names) == 1:
        return names[0]
    s = re.sub(r"[\s_\-.#(]+$", "", re.sub(r"(?<=[_\- .])\d*$", "", os.path.commonprefix(names)))
    return s if len(s) >= 3 else re.sub(r"[_\-. ]\d+$", "", names[0]) + " …"


def _pieces(step):
    """[{name, where, shape, info, vol, box}] one per placed part, from the manifest."""
    from . import native
    folder = native.folder_of(step) if native.is_native(step) else native.from_step(step)
    man, info = native._model_manifest(folder), core.parts_info(step) or {}
    out, shaped = [], {}
    if not all(alike.said(scaffold.known(i["name"], core._info_for(info, i["name"]))) for i in man["instances"]):
        try:
            shaped = alike.recognised(step)
        except Exception:  # noqa: BLE001 - a list without them is still a list
            pass
    for ins in man["instances"]:
        s = man["shapes"][ins["shape"]]
        i = scaffold.known(ins["name"], core._info_for(info, ins["name"]))
        if ins["name"] in shaped and not (i.get("standard") or i.get("type")):
            i = {**i, **shaped[ins["name"]]}
        b = s.get("bbox") or [0] * 6
        thin = 2 * (s.get("vol") or 0) / s["area"] if s.get("area") else 0      # a sheet: about its thickness
        out.append({"name": ins["name"], "bent": .3 < thin < 9 and min(b[k + 3] - b[k] for k in range(3)) > 2.5 * thin, "where": i.get("subassembly") or "/".join((ins.get("path") or [])[1:]), "shape": ins["shape"], "info": i,
                    "mid": [sum(r[k] * (b[k] + b[k + 3]) / 2 for k in range(3)) + r[3] for r in ins["m"]], "vol": s.get("vol") or 0.0, "box": sorted((b[k + 3] - b[k] for k in range(3)), reverse=True)})
    return out


def _owners(pieces):
    """{undesignated bought part: the bought part it belongs to}: a seal of a carriage (G_XBLK_LB_SEAL of G_XBLK_LB) or the shaft of a motor
    (G_Y_MOTOR_SHAFT beside G_Y_MOTOR_FRONT) comes with it. Only by the name and in the same sub-assembly or below."""
    full, stems = {}, {}
    for p in pieces:
        i = p["info"]
        if i.get("standard") and i.get("type") in ("purchased", "electrical", "bearing"):
            full[p["name"]] = p
            stem = re.sub(r"_[A-Za-z0-9]$", "", p["name"]).rsplit("_", 1)[0]
            if stem.count("_") >= 1:
                stems.setdefault(stem, []).append(p)
    stems = {k: v[0] for k, v in stems.items() if k.count("_") >= 2 or len({str(p["info"]["standard"]) for p in v}) == 1}   # G_Y_BF and G_Y_BK say nothing about G_Y
    out, rings = {}, {}
    for p in pieces:      # a bearing drawn as rings, cage and balls: one bearing
        code = p["info"].get("standard")
        if code and (p["info"].get("type") == "bearing" or re.fullmatch(r"(6|7|N|NU|NJ|3|2|1|5)\d{2,4}\b.*", str(code))):
            first = next((q for q in rings.setdefault(code, []) if math.dist(q["mid"], p["mid"]) < 1.5 and q["shape"] != p["shape"]), None)
            if first:
                out[p["name"]] = first["name"]
            else:
                rings[code].append(p)
    for p in pieces:
        i, n = p["info"], p["name"]
        if i.get("standard") or i.get("item") or i.get("type") not in BOUGHT or i.get("type") == "fastener":
            continue
        for k in [n[:j] for j in range(len(n) - 1, 2, -1) if n[j] == "_"]:
            o = full.get(k) or stems.get(k)
            if o and (p["where"] or "").startswith((o["where"] or "").rsplit("/", 1)[0]):
                out[n] = o["name"]
                break
    return out


def _chains(step):
    """{link part: chain}: the links of an energy chain are one bought length (parts.json "chains")."""
    base = core.side_base(step)
    for p in (base + ".parts.json", core.variant_base(base) + ".parts.json"):
        try:
            with open(p, encoding="utf-8") as f:
                ch = json.load(f).get("chains") or []
        except (OSError, ValueError):
            continue
        return {n: (c["name"], len(c["links"]), c.get("pitch")) for c in ch for link in c.get("links", []) for n in (link if isinstance(link, list) else [link])}
    return {}


def _section(code):
    """(section, coded length, kg/m) when the designation is a bar of the library, else None."""
    try:
        d = std.dims(code)
    except (ValueError, KeyError, TypeError):
        return None
    return (d["profile"], float(d.get("L") or 0), d.get("kgm")) if d.get("profile") else None


def _sawn(step, pieces):
    """{shape: section} of made parts that are a plain length of a bought section (stock.py): cut from bars, nothing else is done to them."""
    def hollow(p):
        a, b, c = p["box"]
        return a > 1.2 * b and c > 0 and p["vol"] < .62 * a * b * c
    first = {}
    for p in pieces:
        i = p["info"]
        if not (i.get("standard") or i.get("item") or i.get("process") or i.get("type") in BOUGHT) and hollow(p):
            first.setdefault(p["shape"], p["name"])
    if not first:
        return {}

    def go():
        from . import stock
        by, out = {n: h for h, n in first.items()}, {}
        for i in core.load(step):
            if i.owner in by:
                try:
                    r = stock.section(i.shape)
                except Exception:  # noqa: BLE001 - then it is a made part like any other
                    r = None
                if r and r["plain"]:
                    out[by[i.owner]] = r
        return {"sections": out}
    return core.cached(step, "stock", ",".join(sorted(first.values())), go)["sections"]


def cut_plan(lengths, bar=BAR, kerf=KERF):
    """Bars and what is cut from each: longest first into the fullest bar that still takes it. -> [{cuts, rest}]"""
    bars = []
    for x in sorted(lengths, reverse=True):
        fit = [b for b in bars if b["rest"] >= x - 1e-6]
        if fit:
            b = min(fit, key=lambda b: b["rest"])
        else:
            b = {"cuts": [], "rest": max(bar, x)}
            bars.append(b)
        b["cuts"].append(round(x, 1))
        b["rest"] = round(max(0.0, b["rest"] - x - kerf), 1)
    return bars


def _places(ps):
    n = {}
    for p in ps:
        n[p["where"] or "-"] = n.get(p["where"] or "-", 0) + 1
    return n


def bom(step, bar=BAR, kerf=KERF, sets=1, lang="en"):
    from . import wood
    pieces, chain, ask = _pieces(step), _chains(step), []
    owner, inside = _owners(pieces), {}

    def doubt(key, *a):
        ask.append(ASK[key][lang == "cs"].format(*a))
    buy, bars, boards, make, chains, sawn = {}, {}, {}, {}, {}, _sawn(step, pieces)
    try:
        from . import same
        alike_ = same.twins(step)                              # parts drawn apart that are the same part, and mirror images
    except Exception:  # noqa: BLE001 - without it every shape is a line of its own
        alike_ = {}
    for p in pieces:
        i, code = p["info"], str(p["info"].get("standard") or "").strip()
        kind = i.get("type") or ("purchased" if code else "custom")
        if code and i.get("grade") and str(i["grade"]) not in code:
            code += f" {i['grade']}"
        if p["name"] in chain:
            chains.setdefault(chain[p["name"]], []).append(p)
            continue
        if p["name"] in owner:
            inside.setdefault(owner[p["name"]], []).append(p["name"])
            continue
        if i.get("item"):
            buy.setdefault(("item", str(i["item"]), None), []).append(p)
            continue
        sec = _section(code) if code else None
        if sec:
            geo, coded = p["box"][0], 0 if i.get("read") else sec[1]      # a name without a length: the shape has it
            length = geo if 0 < geo <= coded + 1 or not coded else coded
            if coded and geo > coded + 1:
                doubt("longer", p["name"], geo, code)
            bars.setdefault(sec[0], []).append((round(length, 1), p, sec[2]))
        elif kind in BOUGHT or (code and kind != "custom"):
            # one designation in several sizes (rails, screws cut to length): each size is a line of its own
            size = tuple(round(x) for x in p["box"]) if code and kind != "fastener" else None
            buy.setdefault(("code", code, size) if code else ("shape", p["shape"], None), []).append(p)
        elif kind == "custom" and (whole := wood.kind_of(i.get("material"))) and p["vol"] > .4 * math.prod(p["box"]) and p["box"][2] <= 60 and p["box"][1] > 1.4 * p["box"][2]:
            boards.setdefault((whole, str(i.get("material")), round(p["box"][2], 1)), []).append(p)
        elif p["shape"] in sawn and not i.get("process"):
            q = sawn[p["shape"]]
            bars.setdefault(q["name"], []).append((round(q["length"], 1), p, p["vol"] / q["length"] * core.density_info(i.get("material"))[0] / 1000))
        else:
            p["mirror"] = alike_.get(p["name"], ["", ""])[1] == "mirror"
            make.setdefault((alike_.get(p["name"], [p["shape"]])[0], i.get("material") or "", str(i.get("process") or "")), []).append(p)

    out = {"ok": True, "model": os.path.basename(os.path.normpath(step)), "sets": sets, "buy": [], "cut": [], "make": [], "open": ask}
    sizes = {}
    for k, key, size in buy:
        sizes.setdefault(key, set()).add(size)
    read = sum(1 for p in pieces if p["info"].get("read"))
    if read:
        doubt("read", read)
    for (k, key, size), ps in buy.items():
        items = 1 if k == "item" else 0   # pieces of an item: the solids of one name count once per item
        n = items and max(1, min(_count(ps))) or len(ps)
        name = key if k != "shape" else _stem(sorted({p["name"] for p in ps}))
        row = {"code": name if k != "shape" else None, "name": _stem(sorted(p["name"] for p in ps)), "n": n * sets,
               "kind": ps[0]["info"].get("type") or "purchased", "where": _places(ps), "all": [p["name"] for p in ps] + [x for p in ps for x in inside.get(p["name"], [])]}
        if len(sizes[key]) > 1:
            row["size"] = list(size)
        incl = sorted({re.sub(r"_?\d+$", "", x[len(os.path.commonprefix([x, p["name"]])):].strip("_")) for p in ps for x in inside.get(p["name"], [])} - {""})
        if incl:
            row["with"] = incl
        out["buy"].append(row)
        if k == "shape":
            doubt("nocode", name, len(ps))
    for (name, links, pitch), ps in chains.items():
        out["buy"].append({"code": f"energy chain, {links} links" + (f" of {pitch:g} mm" if pitch else ""), "name": name, "n": sets, "kind": "purchased", "where": _places(ps[:1]), "all": [p["name"] for p in ps]})
        if not any(p["info"].get("standard") not in (None, "", "energy chain") for p in ps):
            doubt("chain", name)
    weak = sorted({key for k, key, _ in buy if k == "code" and not GRADE.search(key) and _threaded(key)}, key=_natural)
    if weak:
        doubt("grade", len(weak), ", ".join(weak[:4]) + (" …" if len(weak) > 4 else ""))
    order = {t: i for i, t in enumerate(("fastener", "bearing", "seal", "spring", "purchased", "electrical"))}
    out["buy"].sort(key=lambda r: (order.get(r["kind"], 9), r["code"] is None, _natural(r["code"] or r["name"]), [-x for x in r.get("size") or []]))

    for sec, ps in sorted(bars.items()):
        lengths = [x[0] for x in ps for _ in range(sets)]
        plan = cut_plan(lengths, bar, kerf)
        rows = {}
        for x, p, _ in ps:
            rows.setdefault(x, []).append(p["name"])
        kgm, mats = ps[0][2], sorted({x[1]["info"].get("material") for x in ps if x[1]["info"].get("material")})
        used = sum(lengths)
        out["cut"].append({"section": sec, "material": ", ".join(mats) or None, "bar": bar, "bars": len(plan), "m": round(used / 1000, 2),
                           "kg": round(used / 1000 * kgm, 1) if kgm else None, "waste_pct": round(100 * (1 - used / sum(max(bar, max(b["cuts"])) for b in plan)), 1),
                           "pieces": [{"len": x, "n": len(v) * sets, "name": _stem(sorted(v)), "all": sorted(v)} for x, v in sorted(rows.items(), reverse=True)], "plan": plan})
        if max(lengths) > bar:
            doubt("bar", sec, max(lengths), bar)
        if not mats:
            doubt("nomat", sec)

    out["boards"] = []
    for (whole, mat, thick), ps in sorted(boards.items()):
        sheet, cuts = wood.SHEET[whole], []
        for p in ps:                                           # plywood and glued boards keep their grain along the piece; "grain": false lets it turn
            turn = whole not in ("plywood", "board") if p["info"].get("grain") is None else not p["info"]["grain"]
            cuts += [(p["name"], round(p["box"][0], 1), round(p["box"][1], 1), turn)] * sets
        row = {"material": mat, "t": thick, "sheet": list(sheet), "kg": round(sum(p["vol"] for p in ps) * sets * core.density_info(mat)[0] / 1e6, 1)}
        sizes = {}
        for n, a, b, _ in cuts:
            sizes.setdefault((a, b), []).append(n)
        row["pieces"] = [{"len": a, "w": b, "n": len(v), "name": _stem(sorted(set(v))), "all": sorted(set(v))} for (a, b), v in sorted(sizes.items(), reverse=True)]
        try:
            plan = wood.saw_plan(cuts, sheet)
            row.update(sheets=len(plan["sheets"]), used_pct=plan["used_pct"], plan=plan["sheets"])
        except ValueError as e:
            row.update(sheets=None, plan=[])
            ask.append(f"{mat} {thick:g} mm: {e}")
        out["boards"].append(row)
    for (_, mat, _), ps in make.items():
        rho, known = core.density_info(mat)
        i, name = ps[0]["info"], _stem(sorted(p["name"] for p in ps))
        sheet = i.get("sheet") or {}
        r = {"name": name, "all": [p["name"] for p in ps], "n": len(ps) * sets, "material": mat or None, "size": [round(x, 1) for x in ps[0]["box"]],
             "kg_each": round(ps[0]["vol"] * rho / 1e6, 3), "how": i.get("process"), "where": _places(ps)}
        other = [p["name"] for p in ps if p["mirror"] != ps[0]["mirror"]]
        if other:
            r["mirror"] = other                        # a left and a right one: as many of them are the mirror image of the rest
        if ps[0]["bent"]:
            r["bent"] = True                           # perhaps a bent sheet: `unfold` knows
        if sheet.get("flat"):
            r["blank"] = {"t": sheet["t"], "flat": sheet["flat"], "bends": len(sheet.get("bends") or [])}
        out["make"].append(r)
        if not mat:
            doubt("nomat", name)
        elif not known:
            doubt("rho", name, mat)
    out["make"].sort(key=lambda r: -r["kg_each"] * r["n"])
    out["totals"] = {"pieces": len(pieces) * sets, "bought": sum(r["n"] for r in out["buy"]), "bars": sum(r["bars"] for r in out["cut"]),
                     "made": sum(r["n"] for r in out["make"]), "made_kg": round(sum(r["kg_each"] * r["n"] for r in out["make"]), 2)}
    steps = _steps(step)
    if steps:
        out["steps"] = steps
    return out


def _count(ps):
    n = {}
    for p in ps:
        n[p["shape"]] = n.get(p["shape"], 0) + 1
    return n.values()


def _natural(s):
    """M8x20 before M8x100, M6 before M10."""
    return [(0, float(x)) if re.fullmatch(r"\d+(\.\d+)?", x) else (1, x) for x in re.split(r"(\d+(?:\.\d+)?)", s) if x]


def _steps(step):
    """The order of assembly from <model>.explode.json (skill cad-explode): the disassembly read backwards."""
    base = core.side_base(step)
    for p in (base + ".explode.json", core.variant_base(base) + ".explode.json"):
        try:
            with open(p, encoding="utf-8") as f:
                st = json.load(f).get("steps") or []
        except (OSError, ValueError, AttributeError):
            continue
        return [{"parts": s.get("parts") or [], "note": s.get("assemblyName") or s.get("note") or s.get("name") or ""} for s in reversed(st)]
    return []


# ---------------------------------------------------------------- files

def _num(x):
    return "" if x is None else f"{x:g}"


def rows(r, lang="en"):
    """The lists as tables: [(title, note, header, rows)]"""
    t, where = T[lang], lambda w: ", ".join(f"{k} {n}×" if len(w) > 1 else k for k, n in w.items() if k != "-")
    out = [(t["buy"], "", [t["n"], t["code"], t["parts"], t["where"]], [[x["n"], (x["code"] or "?") + (" (" + " × ".join(_num(v) for v in x["size"]) + ")" if x.get("size") else ""),
             x["name"] + (" + " + ", ".join(x["with"]) if x.get("with") else ""), where(x["where"])] for x in r["buy"]])]
    for c in r["cut"]:
        note = f"{c['bars']} {t['bars']} {c['bar']:g} mm, {c['m']:g} m" + (f", {c['kg']:g} kg" if c["kg"] else "") + (f", {c['material']}" if c["material"] else "")
        out.append((f"{t['cut']}: {c['section']}", note, [t["n"], t["len"], t["parts"]], [[p["n"], _num(p["len"]), p["name"]] for p in c["pieces"]]))
        out.append(("", "", [t["bar"], t["len"], t["rest"]], [[i + 1, " + ".join(_num(x) for x in b["cuts"]), _num(b["rest"])] for i, b in enumerate(c["plan"])]))
    pair = lambda x: x["name"] + (f" ({len(x['all']) - len(x['mirror'])}× {x['all'][0]}, {len(x['mirror'])}× {t['mirror']}: {', '.join(x['mirror'][:4])}{' …' if len(x['mirror']) > 4 else ''})" if x.get("mirror") else "")  # noqa: E731
    for b in r.get("boards") or []:
        out.append((f"{t['boards']}: {b['material']} {b['t']:g} mm", (f"{b['sheets']}× {b['sheet'][0]:g} × {b['sheet'][1]:g} mm, {b['used_pct']:g} % {t['used']}, " if b["sheets"] else "") + f"{b['kg']:g} kg",
                    [t["n"], t["len"], t["wide"], t["parts"]], [[p["n"], _num(p["len"]), _num(p["w"]), p["name"]] for p in b["pieces"]]))
    out.append((t["make"], "", [t["n"], t["parts"], t["mat"], t["size"], t["kg"], t["how"], t["where"]],
                [[x["n"], pair(x), x["material"] or "?", " × ".join(_num(v) for v in x["size"]), _num(x["kg_each"]),
                  (x["how"] or "") + (f" t{x['blank']['t']:g}, {x['blank']['flat'][0]:g} × {x['blank']['flat'][1]:g}, {x['blank']['bends']}×" if x.get("blank") else ""),
                  where(x["where"])] for x in r["make"]]))
    if r.get("steps"):
        out.append((t["steps"], "", ["", t["parts"], ""], [[i + 1, ", ".join(s["parts"]), s["note"]] for i, s in enumerate(r["steps"])]))
    if r["open"]:
        out.append((t["open"], "", ["", ""], [[i + 1, x] for i, x in enumerate(r["open"])]))
    return [x for x in out if x[3]]


def to_csv(r, lang="en"):
    """One list for a spreadsheet; semicolons and decimal commas in Czech, as Excel there expects them."""
    f = io.StringIO()
    w, t = csv.writer(f, delimiter=";" if lang == "cs" else ",", lineterminator="\n"), T[lang]
    c = (lambda v: _num(v).replace(".", ",")) if lang == "cs" else _num
    w.writerow([t["kind"], t["n"], t["code"], t["parts"], t["mat"], t["size"], t["kg"]])
    for x in r["buy"]:
        w.writerow([t["buy"], x["n"], x["code"] or "", x["name"], "", " x ".join(c(v) for v in x.get("size") or []), ""])
    for s in r["cut"]:
        for p in s["pieces"]:
            w.writerow([t["cut"], p["n"], s["section"], p["name"], s["material"] or "", c(p["len"]), ""])
    for x in r["make"]:
        w.writerow([t["make"], x["n"], "", x["name"], x["material"] or "", " x ".join(c(v) for v in x["size"]), c(x["kg_each"])])
    return "\ufeff" + f.getvalue()


def to_html(r, lang="en"):
    e, t = lambda v: html.escape(str(v)), T[lang]
    out = [f"<!doctype html><html lang={lang}><meta charset=utf-8><title>{e(r['model'])}</title><style>body{{font:13px/1.45 'Segoe UI',system-ui,sans-serif;"
           "margin:24px auto;max-width:1000px;color:#1b1e24;background:#fff}h1{font-size:20px;margin:0}h2{font-size:15px;margin:22px 0 2px}p{margin:2px 0 6px;color:#5a6170}"
           "table{border-collapse:collapse;width:100%;margin:4px 0 8px}th{text-align:left;font-weight:600;border-bottom:1.5px solid #1b1e24;padding:3px 8px 3px 0}"
           "td{border-bottom:1px solid #dfe2e8;padding:3px 8px 3px 0;vertical-align:top;overflow-wrap:anywhere}td:first-child,th:first-child{width:52px}tr{break-inside:avoid}"
           "td.c{width:18px}td.c::before{content:'';display:inline-block;width:10px;height:10px;border:1px solid #888}@media print{body{margin:0}}</style>"]
    tot = r["totals"]
    out.append(f"<h1>{e(re.sub(r'[.](cad4ai|step|stp)$', '', r['model']))}</h1><p>{tot['pieces']} {t['n'].lower()}: {t['buy'].lower()} {tot['bought']}, "
               f"{t['make'].lower()} {tot['made']} ({tot['made_kg']:g} kg)" + (f", {tot['bars']} {t['bars']}" if tot["bars"] else "") + (f" · {r['sets']} {t['sets']}" if r["sets"] > 1 else "") + "</p>")
    for title, note, head, body in rows(r, lang):
        out.append((f"<h2>{e(title)}</h2>" if title else "") + (f"<p>{e(note)}</p>" if note else "") + "<table><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "<th></th></tr>"
                   + "".join("<tr>" + "".join(f"<td>{e(v)}</td>" for v in b) + "<td class=c></td></tr>" for b in body) + "</table>")
    out.append(pictures(r))
    return "\n".join(out) + "</html>"


def pictures(r):
    """The sawing plans of the boards as pictures (SVG)."""
    from . import wood
    return "".join(f"<div style='break-inside:avoid;margin:10px 0'><p>{html.escape(str(b['material']))} {b['t']:g} mm, {k + 1}/{len(b['plan'])}</p>{s}</div>"
                   for b in r.get("boards") or [] if b["plan"] for k, s in enumerate(wood.svg({"sheets": b["plan"]}, b["sheet"])))


def write(r, csv_file=None, html_file=None, lang="en"):
    from . import fsutil
    done = {}
    for k, p, fn in (("csv", csv_file, to_csv), ("html", html_file, to_html)):
        if p:
            fsutil.atomic_write(p, fn(r, lang))
            done[k] = os.path.abspath(p)
    return done
