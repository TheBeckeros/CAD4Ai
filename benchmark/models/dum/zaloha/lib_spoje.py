"""Způsob uchycení dílů, jejichž spojovací prostředky nejsou v modelu po kusech (vruty obkladů, lepidla, sváry).

RULES: (vzor jména, čím drží, držák, popis). Zapíše se do dum.parts.json: "fixing" (popis pro montáž a výkaz) a u svárů,
lepených a sevřených spojů i "held_by" (kontrola CAD4Ai pak ověří, že se díly opravdu dotýkají).
Nosné a bezpečnostní spoje (zábradlí, terasa, schody, krov, fasádní konzoly, závěsy) jsou v modelu skutečné.
"""
import re

W, GL, CL = "weld", "glue", "clamp"
RULES = [
    # --- ocel
    (r"K[12]_(SLOUPEK|PRAH|NADPRAZI|PODELNIK)_", W, "{k}_ODLITEK_*", "svařeno z výroby (ISO kontejner)"),
    (r"KOTEVNI_PASOVINA_JIH", W, "K2_PODELNIK_HORNI_J", "koutový svar a4 přerušovaný 50/200"),
    (r"KOTEVNI_PASOVINA_SEVER", W, "K1_PODELNIK_HORNI_S", "koutový svar a4 přerušovaný 50/200"),
    (r".*_ZABRADLI_([SNWE])(_\d)?_PASOVINA", W, "{nm}_ZABRADLI_{1}_SL_*", "svar na sloupky po obvodu"),
    (r".*_ZABRADLI_S_SL_\d+_ROZPERA", CL, "{nm}_TRAM_1", "sevřená mezi obvodový trám a trám, zajištěná 2 vruty 8x160"),
    # --- lepené
    (r"OBKLAD_SPRCHA_VYCHOD", GL, "SVD_K1_VYCHOD", "flexibilní lepidlo C2TE S1 na hydroizolaci"),
    (r"OBKLAD_(SPRCHA_JIH|UMYVADLO)", GL, "SVD_K1_STRED_VYCHOD", "flexibilní lepidlo C2TE S1 na hydroizolaci"),
    (r"WC_PREDSTENA_OBKLAD$", GL, "WC_PREDSTENA_SDK_CELO", "flexibilní lepidlo C2TE S1"),
    (r"WC_PREDSTENA_OBKLAD_HORNI", GL, "WC_PREDSTENA_SDK_HORNI", "flexibilní lepidlo C2TE S1"),
    (r"PODLAHA_KOUPELNA_WC", GL, "K1_PODLAHA_OSB_*", "separační rohož + flexibilní lepidlo na OSB"),
    (r"PODLAHA_(PRAH_)?(POKOJ_[AB]|LOZNICE|ZADVERI.*|OBYTNA_KUCHYNE|KOUPELNA)$", GL, "K[12]_PODLAHA_OSB_*",
     "vinyl celoplošně lepený na přebroušenou OSB"),
    # --- vruty (nemodelované po kusech)
    (r"K[12]_PODLAHA_OSB_", None, None, "samovrtné šrouby 5,5x50 do horních pásnic příčníků á 200, P+D lepit"),
    (r"K[12]_PODLAHA_(PIR|CETRIS)_", None, None, "šrouby 6,3x200 s podložkou skrz CETRIS a PIR do spodních pásnic příčníků, 6 ks/m2"),
    (r"ROST_STROP_", None, None, "samovrtné šrouby 4,8x60 do každé dolní vlny střechy á 400 podél latě, pod latí páska PE"),
    (r"ROST_", None, None, "samovrtné šrouby 4,8x60 do vnitřních vln bočnic á ~556, pod latí páska PE"),
    (r"(SVD|SDK)_STROP_", None, None, "vruty 3,9x35 á 170 do latí"),
    (r"SVD_K", None, None, "vruty 3,9x35 á 250 do latí"),
    (r"SDK_(KASTLIK|PODHLED)_|PRICKA_.*_SDK_|SACHTA_SDK", None, None, "rychlošrouby TN 3,5x25 á 170 do CD/UD/CW profilů"),
    (r"WC_PREDSTENA_SDK_", None, None, "rychlošrouby TN do rámu modulu a UW/CW profilů předstěny"),
    (r"CELNI_PRKNO_", None, None, "2 vruty A2 5x70 do každé krokve / kontralatě"),
    (r"PODBITI_", None, None, "vruty A2 4x50 zespodu do krokví á 625"),
    (r"ROHOVA_LISTA_", None, None, "vruty A2 5x60 do rohových latí á 400"),
    (r"OBKLAD_[SNWE]$", None, None, "2 vruty A2 5x50 do každé latě, předvrtat"),
    (r"LAT_FASADA_", None, None, "2 vruty A2 5x40 skrz stojinu / rameno každé konzoly"),
    (r"SOKL_(DESKA|ROST)_", None, None, "L profil 2 vruty 5x40 do každé latě, deska 3 šrouby na výztuhu"),
    (r".*_PRKNO_\d+", None, None, "2 vruty A4 5x60 do každého nosníku roštu, předvrtat"),
    (r".*_SCHODY_(STUPEN|MADLO_[LP]$)", None, None, "2 vruty A4 5x60 do každé schodnice / do plechu sloupku"),
    (r".*_ZABRADLI_.*_MADLO", None, None, "vruty A2 6x40 zespodu skrz pásovinu á 300"),
    (r".*_OBVODOVY_TRAM_", None, None, "2 konstrukční vruty 8x160 do čela každého nosníku roštu"),
    (r"KUCH_|SKRIN|SATN|SKRINKA_|POSTEL_|STUL_|STOLEK_|JIDELNI_STUL|NOCNI_|SPOTR_MYCKA_SOKL", None, None,
     "nábytkové kování výrobce (excentry, konfirmáty, úhelníky); vysoké skříně a sklápěcí postele kotvit ke stěně"),
]


def apply(h):
    for nm, rec in h.info.items():
        for pat, using, part, text in RULES:
            m = re.match(pat, nm)
            if not m:
                continue
            rec["fixing"] = text
            if using:
                g = {"k": nm[:2], "nm": nm.split("_")[0]}
                p = part.replace("{k}", g["k"]).replace("{nm}", g["nm"])
                if "{1}" in p:
                    p = p.replace("{1}", m.group(1))
                rec["held_by"] = [{"part": p, "using": using}]
            break
