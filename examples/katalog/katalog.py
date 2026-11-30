"""Katalog knihovny CAD4Ai: jeden kus z každé rodiny standardních dílů (cadtools.std, 136 rodin)
+ profily ČSN ze strojtab. Rozměry řídí parametry nahoře; rodina, která danou velikost nemá, použije
svůj vzorový kód (v parts.json je to vidět jako "fallback").
Řady = kategorie (šrouby, matice, podložky, ...), díly vedle sebe podél X.
"""
import json
import os
import re
import sys

import cadquery as cq

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
from cadtools import famreg  # noqa: E402
from cadtools.std import part, apply_colors  # noqa: E402
from cadtools.strojtab import light as st  # noqa: E402

# --- Spojovací součásti ---
THREAD_M = 8          # závit šroubů, matic, podložek [mm] 3..24
SCREW_L = 30          # délka šroubů [mm] 8..120
PIN_D = 6             # průměr kolíků a nýtů [mm] 2..16
PIN_L = 30            # délka kolíků [mm] 8..80
# --- Hřídel ---
SHAFT_D = 25          # průměr hřídele: kroužky, pera, ložiska, těsnění [mm] 10..60
KEY_L = 40            # délka pera [mm] 10..100
# --- Profily ---
PROFILE_L = 300       # délka profilů a tyčí [mm] 100..1000
PROFILE_H = 100       # výška I/U profilů [mm] 80..300
# --- Převody ---
GEAR_M = 2            # modul ozubení [mm] 1..5
GEAR_Z = 30           # počet zubů [-] 12..80
# --- Rozložení ---
GAP = 40              # mezera mezi díly [mm] 10..100

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "katalog.step")

brg = st.bearing(f"62{SHAFT_D // 5:02d}") if SHAFT_D % 5 == 0 and 20 <= SHAFT_D <= 100 else st.bearing("6205")
key = st.key(SHAFT_D, KEY_L)
try:
    seal = st.shaft_seal(SHAFT_D)
except st.NotInTable:
    seal = None
M = f"M{THREAD_M}"


def code_for(fam):
    """Family example with the sizes swapped for the parameters (None = keep the example)."""
    ex, top, fid = fam["example"], fam["path"].split("/")[0], fam["id"]
    c = ex
    if top in ("Šrouby", "Matice", "Podložky") and not re.search(r"M\d+(?:\.\d+)?x\d+(?:\.\d+)?x", ex) \
            and not re.search(r"x1\.\d+", ex) and "ST" not in ex:
        c = re.sub(r"M\d+(?:\.\d+)?", M, c)
        if top == "Šrouby":
            c = re.sub(rf"({M})x\d+(?:\.\d+)?", rf"\1x{SCREW_L}", c)
    elif top == "Čepy" and re.search(r"\d+(?:m6)?x\d+$", ex):
        c = re.sub(r"(\d+(?:\.\d+)?)((?:m6)?)x\d+$", rf"{PIN_D}\2x{PIN_L}", ex)
    elif fid == "DIN 471":
        c = f"DIN 471 {SHAFT_D}"
    elif fid == "DIN 472":
        c = f"DIN 472 {brg.D}"
    elif fid == "DIN 6885":
        c = f"DIN 6885 A {key.b}x{key.h}x{key.L}"
    elif fid == "DIN 3760" and seal:
        c = f"DIN 3760 A {seal.d}x{seal.D}x{seal.b}"
    elif top == "Ložiska" and fid.startswith("ISO 15 deep"):
        c = f"{brg.code}-2RS"
    elif fid == "I custom":
        return ex  # last number is the root radius, not a length
    elif top == "Konstrukční prvky":
        c = re.sub(r"x\d+$", f"x{PROFILE_L}", ex)
        if fid in ("IPE", "IPN", "UPN", "UPE", "HEA", "HEB", "HEM"):
            c = re.sub(r"^(\w+) \d+", rf"\1 {PROFILE_H}", c)
    elif fid == "GEAR":
        c = re.sub(r"m\d+(?:\.\d+)? z\d+", f"m{GEAR_M} z{GEAR_Z}", ex)
    elif fid == "RACK":
        c = re.sub(r"m\d+(?:\.\d+)?", f"m{GEAR_M}", ex)
    return c


def lay_flat(shape):
    """Long parts (profiles, rods, rails) lie along Y instead of standing up."""
    bb = shape.val().BoundingBox()
    if bb.zlen > 60 and bb.zlen > 2 * max(bb.xlen, bb.ylen):
        shape = shape.rotate((0, 0, 0), (1, 0, 0), -90)
    return shape


def safe_name(s):
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").upper()[:40]


assy = cq.Assembly(name="KATALOG")
parts = {}
rows = {}
for fam in famreg.tree():
    rows.setdefault(fam["path"].split("/")[0], []).append(fam)

y = 0.0
used = set()
for top, fams in rows.items():
    sub = cq.Assembly(name=safe_name(top) or "OTHER")
    x, row_h = 0.0, 0.0
    for fam in fams:
        code, fallback = code_for(fam), False
        try:
            shape = part(code)
        except Exception:  # noqa: BLE001
            try:
                code, fallback = fam["example"], True
                shape = part(code)
            except Exception as e:  # noqa: BLE001
                print(f"[katalog] {fam['id']}: nelze postavit ({e})")
                continue
        shape = lay_flat(shape)
        bb = shape.val().BoundingBox()
        shape = shape.translate((x - bb.xmin, -bb.ymin, -bb.zmin))
        name = safe_name(code)
        while name in used:
            name += "_"
        used.add(name)
        sub.add(shape, name=name)
        parts[name] = {"type": "fastener" if top in ("Šrouby", "Matice", "Podložky", "Čepy", "Pera", "Pojistné kroužky")
                       else ("bearing" if top == "Ložiska" else ("seal" if top.startswith("Těsn") else "purchased")),
                       "subassembly": top, "standard": code + (" (fallback)" if fallback else "")}
        x += bb.xlen + GAP
        row_h = max(row_h, bb.ylen)
    assy.add(sub, loc=cq.Location(cq.Vector(0, y, 0)))
    y += row_h + 2 * GAP

# strojtab: ČSN profiles not in the std library
sub = cq.Assembly(name="STROJTAB_PROFILY")
x = 0.0
for code in (f"I {min(max(PROFILE_H, 80), 500) // 20 * 20}", f"U {PROFILE_H if PROFILE_H in (50, 65, 80, 100, 120, 140, 160) else 100}",
             f"UE {PROFILE_H if PROFILE_H in (50, 65, 80, 100, 120, 140, 160) else 100}", "T 40", "L 60x40x5",
             "JEKL 40x20x2", "TR 38x2", "DN 25"):
    try:
        b = st.profile_bar(code, PROFILE_L)
    except Exception as e:  # noqa: BLE001
        print(f"[katalog] {code}: {e}")
        continue
    b = lay_flat(b)
    bb = b.val().BoundingBox()
    name = "CSN_" + safe_name(code)
    sub.add(b.translate((x - bb.xmin, -bb.ymin, -bb.zmin)), name=name)
    parts[name] = {"type": "purchased", "subassembly": "Strojtab profily ČSN", "standard": st.profile(code).get("designation", code),
                   "material": "S235"}
    x += bb.xlen + GAP
assy.add(sub, loc=cq.Location(cq.Vector(0, y, 0)))

apply_colors(assy)
assy.export(OUT)
with open(os.path.splitext(OUT)[0] + ".parts.json", "w", encoding="utf-8") as f:
    json.dump({"parts": parts}, f, ensure_ascii=False, indent=1)
print(f"[katalog] {len(parts)} dílů -> {OUT}")
