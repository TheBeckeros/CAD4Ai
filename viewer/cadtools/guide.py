"""Everything somebody needs to build a design, in one HTML file: what to buy and cut, the work on every made part with its set-ups, the assembly
step by step with pictures and tightening torques, what is still open.

    cad4ai guide M [--lang cs] [--out F.html]
It is put together from bom, make / work, assemble and loads; what those do not know is asked in it, not made up."""
import base64
import html
import io
import os
import re

import numpy as np

from . import core

T = {"en": {"title": "Building guide", "parts": "Making the parts", "asm": "Putting it together", "open": "Decide before you start", "start": "Start with {}", "bench": "on the bench, before it goes in",
            "add": "Add {}", "way": "moves {}", "nm": "tighten to {:g} Nm (class {})", "key": "hex key {:g}", "wrench": "spanner {:g}", "before": "Welded together first: {}", "seams": "Welds and glue", "seamhead": ("Parts", "How", "Throat", "Length [mm]"), "weld": "fillet weld all round", "glue": "glue", "n": "{}x like this", "mirror": "{}x MIRRORED: {}", "locked": "Cannot be put in as modelled: {}",
            "noplan": "{}: by the drawing (`cad4ai drawing`)", "legend": "orange goes on in this step, grey is there already", "note": "Worked out from the model, tried by nobody. Check the first piece of everything."},
     "cs": {"title": "Návod na výrobu", "parts": "Výroba dílů", "asm": "Složení", "open": "Rozhodnout před začátkem", "start": "Začít dílem {}", "bench": "na stole, než přijde do celku",
            "add": "Přidat {}", "way": "směr {}", "nm": "utáhnout na {:g} Nm (třída {})", "key": "imbus {:g}", "wrench": "klíč {:g}", "before": "Nejdřív svařit dohromady: {}", "seams": "Svary a lepení", "seamhead": ("Díly", "Jak", "Účinná výška", "Délka [mm]"), "weld": "koutový svar dokola", "glue": "lepit", "n": "{}x takhle", "mirror": "{}x ZRCADLOVĚ: {}", "locked": "Podle modelu nejde složit: {}",
            "noplan": "{}: podle výkresu (`cad4ai drawing`)", "legend": "oranžová přijde v tomto kroku, šedá už tam je", "note": "Vypočteno z modelu, nikdo to ještě nevyrobil. První kus od všeho zkontrolujte."}}
HOW = {"en": {}, "cs": {"saw": "řezání profilu", "turn": "soustružení", "mill": "frézování", "laser": "řezání z plechu", "bend": "ohýbaný plech", "print": "3D tisk"}}
NEW, OLD = (240, 140, 40), (165, 171, 181)
CSS = ("body{font:14px/1.5 'Segoe UI',system-ui,sans-serif;margin:24px auto;max-width:980px;padding:0 16px;color:#1b1e24;background:#fff}h1{font-size:23px;margin:0}"
       "h2{font-size:18px;margin:30px 0 6px;border-bottom:2px solid #1b1e24}h3{font-size:15px;margin:16px 0 4px}p{margin:2px 0;color:#5a6170}table{border-collapse:collapse;width:100%;margin:4px 0 10px}"
       "th{text-align:left;font-weight:600;border-bottom:1.5px solid #1b1e24;padding:3px 8px 3px 0}td{border-bottom:1px solid #dfe2e8;padding:3px 8px 3px 0;vertical-align:top;overflow-wrap:anywhere}"
       ".g{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:14px}.g>div{border:1px solid #dfe2e8;padding:10px;break-inside:avoid}img{width:100%}b.i{display:inline-block;min-width:22px}"
       ".m{color:#b3261e}ul{margin:4px 0;padding-left:18px}@media print{body{margin:0}h2{break-after:avoid}}")


def _img(png):
    return f"<img alt='' src='data:image/png;base64,{base64.b64encode(png).decode()}'>"


class _Scene:
    """The parts as triangles, drawn as the assembly grows."""

    def __init__(self, step):
        self.at = {}
        for i in core.load(step):
            V, F = core.mesh(i.shape)
            if len(F):
                self.at[i.name] = (np.asarray(V, float), np.asarray(F))
        every = np.concatenate([v for v, _ in self.at.values()])
        self.size = float(np.linalg.norm(np.ptp(every, axis=0)))

    def whole(self, px=900):
        """The finished design, every part in a colour of its own."""
        from PIL import Image
        from .insight.render import camera_for, draw
        from .views import PAL
        P = np.concatenate([v for v, _ in self.at.values()])
        img = draw([(V, F, PAL[k % len(PAL)]) for k, (V, F) in enumerate(self.at.values())], [camera_for(P.min(0), P.max(0), (1, -1.3, 0.8), (0, 0, 1), 4 / 3)], (px, px * 3 // 4))[0]
        f = io.BytesIO()
        Image.fromarray(img).save(f, "PNG")
        return f.getvalue()

    def draw(self, old, new, way=None, px=460):
        """The new parts a little before they arrive, with what is there already round them."""
        from PIL import Image
        from .insight.render import camera_for, draw
        new = [n for n in new if n in self.at]
        if not new:
            return None
        P = np.concatenate([self.at[n][0] for n in new])
        lo, hi = P.min(0), P.max(0)
        off = np.zeros(3) if way is None else -np.asarray(way, float) * max(0.6 * float(np.linalg.norm(hi - lo)), 0.06 * self.size)
        room = max(float(np.linalg.norm(hi - lo)), 0.18 * self.size) if old else 0.0      # enough round a small screw to see where it goes
        a, b = np.minimum(lo, lo + off) - 0.45 * room, np.maximum(hi, hi + off) + 0.45 * room
        items = [(V, F, OLD) for V, F in (self.at[n] for n in old if n in self.at) if (V.max(0) >= a).all() and (V.min(0) <= b).all()]
        if items:                                                                # the frame ends where the design does
            Q = np.concatenate([v for v, _, _ in items] + [P, P + off])
            a, b = np.maximum(a, Q.min(0)), np.minimum(b, Q.max(0))
        items += [(self.at[n][0] + off, self.at[n][1], NEW) for n in new]
        d = np.array([1.0, -1.3, 0.8])
        if way is not None:                                                      # look at the side it comes from
            w = -np.asarray(way, float)
            d = np.where(np.abs(w) > 0.5, np.sign(w) * np.array([1.0, 1.3, 0.9]), d)
        img = draw(items, [camera_for(a, b, d, (0, 0, 1), 4 / 3)], (px, px * 3 // 4))[0]
        f = io.BytesIO()
        Image.fromarray(img).save(f, "PNG")
        return f.getvalue()


def _tight(info, t):
    """What a screw or nut needs: tool and torque, as text."""
    from . import loads, reach
    code = str((info or {}).get("standard") or "")
    out, k = [], None
    try:
        k = reach._drive(re.sub(r"\s+(8\.8|10\.9|12\.9|A[24]-\d+).*$", "", code))
    except Exception:  # noqa: BLE001 - no head of the tables: no tool named
        pass
    if k and k[1]:
        out.append(t["key" if k[0] in ("socket", "set") else "wrench"].format(k[1]))
    s = loads._screw({"standard": code}) if code else None
    if s and k and k[0] in ("socket", "hex"):
        out.append(t["nm"].format(float(f"{0.2 * s['preload'] * s['d'] / 1000:.2g}"), s["class"].replace("assumed", "?")))
    return ", ".join(out)


def build(step, lang="en", pictures=60):
    from . import assemble, bom, make, weld, work
    t, e = T[lang], lambda v: html.escape(str(v))
    name = os.path.basename(core.side_base(step))
    b, scene, info = bom.bom(step, lang=lang), _Scene(step), core.parts_info(step)
    L = [f"<!doctype html><html lang={lang}><meta charset=utf-8><title>{e(name)}: {t['title'].lower()}</title><style>{CSS}</style><h1>{e(name)}: {t['title'].lower()}</h1><p>{t['note']}</p>"]
    L.append(f"<div style='max-width:640px'>{_img(scene.whole())}</div>")
    rest = []
    hows = {n: p["process"] for p in make.check(step)["parts"] if p.get("process") for n in [p["part"], *p.get("mirror", [])]}
    for x in b["make"]:                                        # how it is made: said, else what `make` proposes
        x["how"] = x.get("how") or next((hows[n] for n in x["all"] if n in hows), None)
        x["how"] = HOW[lang].get(x["how"], x["how"])
    for title, note, head, body in bom.rows(b, lang):
        table = (f"<h2>{e(title)}</h2>" if title else "") + (f"<p>{e(note)}</p>" if note else "") + "<table><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>" \
                + "".join("<tr>" + "".join(f"<td>{e(v)}</td>" for v in r) + "</tr>" for r in body) + "</table>"
        (rest if title == bom.T[lang]["open"] else L).append(table)
    L += [x.replace(f"<h2>{e(bom.T[lang]['open'])}</h2>", f"<h2>{t['open']}</h2>") for x in rest]
    if b.get("boards"):
        L.append(bom.pictures(b))
    # every made part
    rows, planned = make.check(step)["parts"], 0
    if rows:
        L.append(f"<h2>{t['parts']}</h2><p>{work.T[lang]['legend']}</p>")
    for p in rows:
        L.append(f"<h3>{e(p['part'])}{' · ' + t['n'].format(p['n']) if p['n'] > 1 or p.get('mirror') else ''}"
                 + (f" · <span class=m>{e(t['mirror'].format(len(p['mirror']), ', '.join(p['mirror'][:6])))}</span>" if p.get("mirror") else "") + "</h3>")
        r = None
        if p["ok"] and planned < pictures:
            try:
                r = work.plan(step, p["part"], lang)
            except Exception:  # noqa: BLE001 - this part by its drawing, the others as planned
                r = None
        if not r or not r["steps"]:
            L.append(f"<p>{e(t['noplan'].format(p['part']))}{': ' + e('; '.join(p['why'])) if p['why'] else ''}</p>")
            continue
        planned += len(r["steps"])
        L.append(f"<p>{e(r['material'] or '?')} · {e(HOW[lang].get(r['process'], r['process']))}{' · ' + e(r['stock']) if r.get('stock') else ''}</p><div class=g>")
        for s in r["steps"]:
            if not s["png"]:                                   # the finish: words, no picture
                continue
            L.append("<div>" + _img(s["png"]) + f"<b>{e(s['title'])}</b><p>{e(s['hold'])}</p><ul>" + "".join(f"<li>{e(x)}</li>" for x in s["do"]) + "</ul></div>")
        L.append("</div>" + "".join(f"<p>{e(s['title'])}: {e('; '.join(s['do']))}</p>" for s in r["steps"] if not s["png"]))
    try:
        joints = weld.table(step)
    except (ValueError, OSError):                              # a loads.json that does not fit this model
        joints = []
    if joints:
        L.append(f"<h2>{t['seams']}</h2><table><tr>" + "".join(f"<th>{h}</th>" for h in t["seamhead"]) + "</tr>" + "".join(
            f"<tr><td>{e(n)}</td><td>{t[how]}</td><td>{f'a{a:g}' if a else '?' if how == 'weld' else ''}</td><td>{mm or ''}</td></tr>" for n, how, a, mm in joints) + "</table>")
    # the assembly
    a = assemble.full(step)
    if a["steps"]:
        L.append(f"<h2>{t['asm']}</h2><p>{t['legend']}</p>" + "".join(f"<p>{e(t['before'].format(', '.join(w)))}</p>" for w in a.get("weldments") or []) + "<div class=g>")
        owner = {}
        for i in core.load(step):
            owner.setdefault(i.owner, []).append(i.name)
        base = owner.get(a["base"], [a["base"]])
        png = scene.draw([], base)
        L.append(f"<div>{_img(png) if png else ''}<b><b class=i>1</b> {e(t['start'].format(a['base']))}</b></div>")
        there, bench = list(base), {}
        for k, s in enumerate(a["steps"], 2):
            new = [n for x in s.get("solids") or s["names"] for n in ([x] if x in scene.at else owner.get(x, []))]
            pile = there if not s["level"] else bench.setdefault(s["level"], [])
            png = scene.draw(pile, new, s["dir"]) if k <= pictures else None
            pile += [n for n in new if n not in pile]
            if s.get("group"):                                 # it came from the bench as one
                bench.pop(s["level"] + 1, None)
            i = core._info_for(info, s["names"][0])
            told = [x for x in (t["way"].format(assemble._dir(s["dir"])) if s["dir"] else "", _tight(i, t), t["bench"] if s["level"] else "") if x]
            what = ", ".join(s["names"]) if s["what"].startswith("bench: ") else f"{s['names'][0]} + {len(s['names']) - 1}" if s.get("group") else \
                f"{s['n']}x {s['what']}" if s["n"] > 1 else s["what"]
            say = t["start" if s["what"].startswith("bench: ") else "add"].format(what)
            L.append(f"<div>{_img(png) if png else ''}<b><b class=i>{k}</b> {e(say)}</b><p>{e(', '.join(told))}</p></div>")
        L.append("</div>")
        if a["locked"]:
            L.append(f"<p><b>{e(t['locked'].format(', '.join((a.get('because') or a['locked'])[:10])))}</b></p>")
    return "\n".join(L) + "</html>", {"buy": len(b["buy"]), "made": len(rows), "steps": len(a["steps"]) + 1, "locked": a["locked"], "open": b["open"]}


def write(step, out=None, lang="en"):
    page, n = build(step, lang)
    p = out or os.path.join(core.out_dir(step, "guide"), os.path.basename(core.side_base(step)) + ".html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(page)
    return {"ok": True, "file": os.path.abspath(p), **n}
