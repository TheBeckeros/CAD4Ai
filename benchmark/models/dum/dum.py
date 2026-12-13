"""Kontejnerový dům 2× 40' HC – PODROBNÝ MODEL (fáze 3).

Jedna varianta zateplení na jeden běh (VARIANTA 1/2/3, nebo proměnná prostředí DUM_VARIANTA) ->
model/dum@V1-vnejsi.cad4ai, dum@V2-vnitrni.cad4ai, dum@V3-hybrid.cad4ai. DUM_STAGE omezí stavbu na první fáze
(1 konstrukce, 2 obálka, 3 interiér, 4 nábytek a sanita, 5 TZB, 6 exteriér) – pro rychlé ladění.

Osy: X = délka kontejneru (0 = západní čelo), Y = šířka (0 = jižní líc K2), Z = nahoru (0 = spodek rohových odlitků).
Stav a rozhodnutí: dum.context.md a docs/*.md.
"""
import json
import os
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.environ.get("DUM_OUT", HERE)      # jiná výstupní složka pro ladění (hlavní model zůstane celý)
import cadtools  # noqa: E402,F401  (hned: pamatuje si pomalé operace z minulého běhu)
import cadquery as cq  # noqa: E402,F401

# --- Varianta ---
VARIANTA = 1  # varianta zateplení: 1 = V1 vnější MW, 2 = V2 vnitřní PUR, 3 = V3 dřevo + celulóza [-] 1..3

# --- Kontejner 40' HC ---
C_L = 12192  # vnější délka kontejneru [mm] 12192..12192
C_W = 2438  # vnější šířka kontejneru [mm] 2438..2438
C_H = 2896  # vnější výška kontejneru HC [mm] 2896..2896
CM_X0 = 250  # poloha prvního příčníku podlahy od západního čela [mm] 200..400
CM_PITCH = 300  # rozteč příčníků podlahy [mm] 250..350
TUN_X0 = 9050  # začátek tunelu (husího krku) u východního čela [mm] 8800..9300
TUN_W = 1029  # šířka tunelu [mm] 1000..1100

# --- Dispozice ---
X_ROOMS = 3700  # příčka pokojů A/B (V1, V3) [mm] 3500..4200
X_ROOMS_V2 = 4110  # příčka pokojů A/B ve V2 (užší kontejner, plocha >= 8 m2) [mm] 3900..4400
X_LIVING = 8350  # příčka obytná kuchyně / ložnice a zádveří [mm] 7800..8800
X_LIVING_V2 = 7990  # příčka ložnice ve V2 (užší kontejner, ložnice >= 8 m2) [mm] 7700..8400
X_TECH = 10250  # příčka zádveří / koupelna [mm] 9900..10600
PART_T = 100  # tloušťka příčky SDK CW75 [mm] 100..150
DOOR_RO_W = 900  # stavební otvor vnitřních dveří (křídlo 800) [mm] 800..1000
DOOR_RO_H = 2100  # stavební otvor vnitřních dveří výška [mm] 2050..2200
LOW_CEIL = 335  # snížení podhledu v zádveří a koupelně (rekuperace, rozvody) [mm] 250..450

# --- Otvory obálky ---
PORTAL_W = 3000  # šířka HS portálu [mm] 2400..4000
PORTAL_H = 2400  # výška HS portálu [mm] 2200..2500
ENTRY_W = 950  # stavební šířka vstupních dveří (křídlo 800, mimo sloupec pračky) [mm] 900..1100
ENTRY_H = 2150  # stavební výška vstupních dveří [mm] 2100..2250
WIN_FRAME_D = 92  # hloubka rámu okna (trojsklo) [mm] 82..120

# --- Podlaha (všechny varianty) ---
FLOOR_OSB = 22  # nová nosná OSB/3 na příčníky [mm] 18..25
FLOOR_FIN = 6  # nášlapná vrstva vinyl / dlažba [mm] 4..15
FLOOR_PIR = 140  # PIR deska pod příčníky [mm] 100..200
FLOOR_CETRIS = 12  # cementotřísková deska (ochrana PIR zespodu) [mm] 10..16

# --- Vnitřní obklad (V1, V3) ---
LIN_BATTEN = 30  # instalační rošt (latě 30x50) [mm] 25..60
LIN_BOARD = 12.5  # sádrovláknitá deska SVD / SDK [mm] 10..15

# --- V1 vnější MW + provětrávaná fasáda ---
V1_MW = 200  # fasádní minerální vata [mm] 120..300
V1_GAP = 40  # provětrávaná mezera (svislé latě) [mm] 25..60
V1_CLAD = 22  # dřevěný obklad modřín [mm] 18..28
CONS_PITCH_X = 625  # rozteč konzol fasády vodorovně [mm] 500..900
CONS_PITCH_Z = 900  # rozteč konzol fasády svisle [mm] 600..1200

# --- V2 vnitřní PUR ---
V2_PUR = 80  # stříkaná PUR uzavřené buňky na vnitřním líci prolisu [mm] 50..120
V2_CW = 50  # předstěna CW50 + MW [mm] 50..75
V2_PUR_ROOF = 120  # PUR pod střechou [mm] 80..150

# --- V3 dřevěný rám + celulóza + DVD ---
V3_FRAME = 160  # dřevěný rám / foukaná celulóza [mm] 120..240
V3_DVD = 60  # dřevovláknitá deska [mm] 40..100
V3_RENDER = 8  # tenkovrstvá omítka na DVD [mm] 6..12

# --- Střecha ---
ROOF_SLOPE = 3.0  # sklon pultové střechy (vysoko na jihu) [deg] 2..10
ROOF_OVER = 400  # přesah střechy přes fasádu [mm] 200..800
RAFTER_H = 300  # výška dřevěného I-nosníku (krokve) = izolace [mm] 240..400
RAFTER_PITCH = 625  # rozteč krokví [mm] 400..900
PLATE_H_N = 60  # výška severní pozednice nad horním podélníkem [mm] 40..120
CNT_BATTEN = 60  # kontralatě = větraná mezera nad izolací [mm] 40..100
ROOF_DECK = 22  # bednění OSB pod hydroizolaci [mm] 18..25
PV_ROWS = 2  # řady FV panelů [-] 1..3
PV_COLS = 4  # sloupce FV panelů [-] 2..6

# --- Založení a exteriér ---
FOUND_H = 500  # spodek kontejneru nad terénem [mm] 300..800
TERRACE_D = 2500  # hloubka terasy na jihu [mm] 1500..3500
KRYCHLE_A = 200  # zkušební krychle na terase, hrana; 0 = žádná [mm] 0..1200

# --- Koupelna a technika ---
WC_WALL_D = 200  # hloubka instalační předstěny WC [mm] 150..250


def params():
    g = globals()
    return SimpleNamespace(**{k: v for k, v in g.items() if k.isupper() and isinstance(v, (int, float))})


def main():
    t0 = time.time()
    P = params()
    if os.environ.get("DUM_VARIANTA"):
        P.VARIANTA = int(os.environ["DUM_VARIANTA"])
    stage = int(os.environ.get("DUM_STAGE", "9"))
    from lib_layout import layout
    from lib_common import House
    import lib_kontejner as K
    G = layout(P)
    h = House(f"DUM_{G.V}")
    pen = []
    if stage >= 5:
        if P.VARIANTA == 2:
            import lib_tzb_v2 as lib_tzb      # V2 (užší vnitřek): původní trasy
        else:
            import lib_tzb
        R = lib_tzb.routes(G)
        pen = lib_tzb.penetrations(G, R)
    G.pen = pen
    G.sup_cut = []

    def lap(msg):
        print(f"[{time.time() - t0:6.1f} s] {msg}", flush=True)

    # 1 konstrukce
    for k in ("K2", "K1"):
        K.build_container(h, G, k, pen)
        K.build_west_infill(h, G, k, pen)
    K.build_reinforcement(h, G, pen)
    K.build_foundation(h, G)
    lap("konstrukce")
    if stage >= 2:
        import lib_obalka
        lib_obalka.build(h, G)
        lap("obálka")
    if stage >= 3:
        import lib_interier
        lib_interier.build(h, G)
        lap("interiér")
    if stage >= 4:
        import lib_nabytek
        lib_nabytek.build(h, G)
        lap("nábytek a sanita")
    if stage >= 5:
        lib_tzb.build(h, G, R)
        lap("TZB")
    if stage >= 6:
        import lib_exterier
        lib_exterier.build(h, G)
        lap("exteriér")

    print("PLOCHY MISTNOSTI [m2]:")
    for k, a in G.areas.items():
        print(f"  {k:20s} {a:5.2f}")
    print(f"  {'CELKEM':20s} {sum(G.areas.values()):5.2f}")
    print(f"  svetla vyska {G.clear_h:.0f} mm, podhled {G.ZCEIL:.1f}, podlaha {G.ZF:.1f}")
    for k in ("POKOJ_A", "POKOJ_B", "LOZNICE"):
        if G.areas[k] < 8.0:
            print(f"  !!! {k} ma {G.areas[k]:.2f} m2 < 8 m2 (obytny prostor)")
    if G.clear_h < 2500:
        print(f"  !!! svetla vyska {G.clear_h:.0f} < 2500 mm")
    if stage >= 5:
        bad = lib_tzb.check_routes(G, R)
        print(f"KONTROLA TRAS: {len(bad)} tras vede vzduchem místnosti nebo otvorem")
        for nm_, what_, p_ in bad:
            print(f"  !!! TRASA {nm_}: {what_} u {p_}")
        if hasattr(lib_tzb, "crossings"):
            cr = lib_tzb.crossings(G, R)
            print(f"KRIZENI TRAS: {len(cr)} dvojic vedení bez mezery")
            for a_, b_, g_, p_ in cr:
                print(f"  !!! KRIZENI {a_} x {b_}: {g_} mm u {p_}")
        print("SPADY KANALIZACE (min. 2 %):")
        for k_, v_ in R["info"].items():
            if k_.startswith("s_"):
                print(f"  {k_[2:]:12s} {v_ * 100:5.2f} %" + ("" if v_ >= 0.0199 else "   !!! < 2 %"))

    import lib_spoje
    lib_spoje.apply(h)
    root = h.finish()
    name = f"dum@{G.V}-{G.vlabel}"
    write_parts_json(h)
    from cadtools.expect import expect
    expect("K1_ODLITEK_").count(8)
    expect("K2_ODLITEK_").count(8)
    expect("PRUVLAK_RHS200x100").size(G.X_LIVING - G.X_ROOMS - G.PT, 100, 200)
    expect(r"^ZEMNI_VRUT_\d\d$", match="regex").count(15)
    expect(r"^K[12]_PRICNIK_", match="regex").count(2 * (len(G.cross_main) + 2 * len(G.cross_tun)))
    if stage >= 2:
        expect("FVE_PANEL_").count(int(P.PV_ROWS * P.PV_COLS))
        expect("KROKEV_").count(len(G.rafter_x))
    if stage >= 5 and G.ext:
        expect("KABELOVY_ZLAB", "VZT_ODVOD_HLAVNI_TR03").clearance(min=0)
        expect(r"^PROSTUP_PODLAHA_.*_PENA$", match="regex").count(8)
        expect(r"^ZEMNI_LIMEC_(KANALIZACE|VODA|ELEKTRO)$", match="regex").count(3)
    if stage >= 5:
        expect("KAN_ODVETRAVACI_HLAVICE").inside(zmin=G.z_roof_top_est(G.stack.y) + 300)   # odvětrání nad střechou
    root.export(os.path.join(OUT, f"{name}.cad4ai"))
    lap(f"export {name}: {len(h.info)} dílů")


def write_parts_json(h):
    """dum.parts.json: typy, podsestavy, normy, materiály + pohyblivé díly. Ruční úpravy klíčů mimo info zůstanou."""
    path = os.path.join(OUT, "dum.parts.json")
    old = {}
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            old = {}
    parts = old.get("parts", {})
    for k, v in h.info.items():
        cur = parts.get(k, {})
        # parts.json je společný pro V1–V3: počet kusů = maximum přes varianty (díl může být přerušený jen v jedné)
        pc = max(cur.get("pieces", 0), v.get("pieces", 0))
        cur.update(v)
        if pc > 1:
            cur["pieces"] = pc
        parts[k] = cur
    for k, v in h.motion.items():
        cur = parts.get(k, {})
        cur.update(v)
        parts[k] = cur
    old["parts"] = parts
    with open(path, "w", encoding="utf-8") as f:
        json.dump(old, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
