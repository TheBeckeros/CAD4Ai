# dum.py – kontejnerový dům 2× 40' HC (podrobný model, fáze 3)

> 2026-12-12: V1 prošla velkou opravou, tento soubor ještě popisuje starší stav. Stav projektu a kde navázat: v pracovní
> složce `Desktop/KONTEJNER DUM/docs/` (tady je jen model).

Spuštění: `python dum.py` (VARIANTA v parametrech) nebo `DUM_VARIANTA=1|2|3`, ladění po fázích `DUM_STAGE=1..6`.
Výstup: `dum@V1-vnejsi.cad4ai`, `dum@V2-vnitrni.cad4ai`, `dum@V3-hybrid.cad4ai` + společný `dum.parts.json`.
Rychlost (2026-12-13): opakovaná stavba ~25 s místo ~170 s, plugin si pamatuje booleany, kolena a obálky. `import cadtools`
proto musí zůstat nahoře v `dum.py`. `KRYCHLE_A` je zkušební krychle na terase (0 = pryč). Záloha před úpravou:
`zaloha/`.
Osy: X délka (0 = západní čelo), Y šířka (0 = jižní líc K2, K1 je na severu), Z nahoru (0 = spodek odlitků). mm.

## Units (jednotky)
| Jednotka | Prefix | Nese ji | Rozhraní | Montáž |
|---|---|---|---|---|
| Založení | ZEMNI_VRUT_ | zemina | deska 250x200 pod odlitky / podélníky, svařeno | zespodu |
| Kontejner K1/K2 | K1_, K2_ | vruty | odlitky na deskách, společná pásovina FL 200x8 nahoře | jeřáb |
| Výztuhy | PRUVLAK_, SLOUPEK_PRUVLAKU_, K*_RAM_ | podélníky | svařeno | uvnitř |
| Podlaha zespodu | K*_PODLAHA_ | příčníky | OSB šrouby, PIR + CETRIS šrouby do příčníků | shora OSB, zespodu PIR |
| Fasáda V1 | KONZOLA_, MW_STENA_, LAT_FASADA_, OBKLAD_ | ocel (vlny) | konzola samovrtnými šrouby, lať na konzolu, obklad vruty | zvenku |
| Fasáda V3 | V3_*, CELULOZA_, DVD_, OMITKA_ | ocel přes úhelníky | rám šrouby | zvenku |
| Pultová střecha | POZEDNICE_, KROKEV_, *_STRECHA_ | pásoviny na podélnících | pozednice svorníky, krokve úhelníky | shora |
| Okna, dveře | OKNO_*, DVERE_VSTUP_, HS_PORTAL_ | rám otvoru (V1 kotvy, V3 rám) | kotvy, závěsy | zvenku |
| Interiér | ROST_, SVD_, PRICKA_, DV_, PODLAHA_ | ocel / OSB | latě šrouby, CW/UW | zevnitř |
| Nábytek a sanita | SKRIN_, KUCH_, POSTEL_, SAN_, WC_ | podlaha / zeď | volně / kotvy | zevnitř |
| TZB | KAN_, VODA_, VZT_, TC_, KABEL_, ZAS_, SPINAC_ | konstrukce | trasy s prostupy | zevnitř, KAN/VODA pod domem zespodu |

## Script map
- `dum.py`: parametry (UPPER_CASE), pořadí fází, expect(), parts.json (motion), export.
- `lib_layout.py`: VŠECHNY souřadnice (místnosti, příčky, dveře, otvory, předměty, technika, kastlík, `bay()` = pole mezi příčníky pro prostupy).
- `lib_common.py`: `House` (vnořené podsestavy, parts.json, přesun pohyblivých dílů do POHYB_*), geometrie, vlna `corrugation`, `route` (trubky + kolena + izolace), `cut_many`.
- `lib_kontejner.py`: odlitky, sloupky, podélníky, příčníky, tunel, bočnice/čelo/střecha s výřezy a rámy otvorů, výplň dveřního čela, průvlak, vruty.
- `lib_obalka.py`: podlaha zespodu, stěny V1/V2/V3 (rovina fasády f, d ven, u podél), střecha (I-nosníky, izolace, klín, fólie/DVD, kontralatě, bednění, mPVC, okraje, žlab, svody, FVE), okna/dveře/HS, sokl.
- `lib_interier.py`: obklady (V1/V3 rošt+SVD, V2 PUR+CW50+SDK), příčky CW75 + dveře, podhledy (snížené v zádveří/koupelně, kastlík), podlahy, ostění, šachta stoupačky.
- `lib_nabytek.py`: `Frame`+`cabinet()` (korpus + čela + klouby), pokoje A/B (sklápěcí postel naležato), kuchyň, obývák, ložnice, zádveří, koupelna.
- `lib_tzb.py`: `routes()` (jen z G) -> `penetrations()` (nástroje prostupů, souběžné úseky sloučené) -> `build()`.
- `lib_exterier.py`: terasa a podesta (vruty, trámy, rošt, prkna, zábradlí, schody), terén, kačírek.

## Decisions
- Trasy TZB se počítají PŘED stavbou konstrukcí; každá vrstva se jimi vyřízne (`G.pen`). Nová trasa = nový prostup všude.
- Kanalizace pod domem (izolace 20 + samoregulační kabel), uzel pod technikou, svodné KG DN125 do -1,5 m, spády 2,1–5 %.
- Voda: vodoměrná sestava + rozdělovače na příčce zádveří, PE-Xa 16 do každého výtoku (bez odboček), teplá s izolací 6.
- VZT: podstropní jednotka nad pračkou, SUP/ETA DN125 v kastlíku kolem průvlaku, pod průvlakem ploché kanály 132x52.
- Kuchyňské okno jen sklopné (otvíravé křídlo narazí na baterii dřezu). Vstupní dveře se závěsy vpravo (střídač).
- Okna v polodrážce na vnitřní straně rámu, závěsy na vnitřní hraně křídla (jinak křídlo naráží do ostění).
- V2: příčky posunuté (X_ROOMS_V2, X_LIVING_V2), aby pokoje i ložnice měly ≥ 8 m²; bojler dál od příčky.

## Assembly order
vruty -> kontejnery -> pásoviny, průvlak -> podlaha zespodu (PIR, CETRIS) -> výřezy + rámy otvorů -> fasáda (konzoly, MW, fólie, latě, obklad) -> pozednice, krokve, izolace, střešní skladba -> okna/dveře -> TZB pod domem -> interiér (rošt, rozvody v dutinách, SVD, příčky, podhledy) -> podlahy -> nábytek, sanita -> exteriér.

## Decisions (2026-12-11)
- Sifon pračky na čele SDK šachty stoupačky v +0,70 m (výtlak čerpadla max ~1 m), odbočka DN110/50 na stoupačce.
- Pojistný ventil bojleru na vodorovném úseku studené vody za bojlerem, nálevka HL21, DN40 pod podlahu do kuchyňské větve.
- Kondenzát rekuperace: hrdlo z východního čela jednotky do suché uzávěrky nad CD profilem, PP 20 do stoupačky
  (pod jednotkou je nad podhledem jen ~30 mm).
- Myčka: hadice 22 do odbočky na svislém odpadu dřezu.
- `h.add(..., pieces=True)` = díl záměrně z více kusů (přerušený otvorem nebo prostupem, MW po polích); jinak build
  vypíše `!!! B4`. Nosné prvky (závěsy) se mimo trasy posouvají, profily a latě se přerušují (kusy drží své závěsy / šrouby).
- Fasádní prkna = 1 díl na stěnu (OBKLAD_S/N/E/W). Společné úseky kabelů = svazek KABEL_SVAZEK_nn (`_cable_runs`).
- Kabely ve stropě podél y jdou mezerou mezi latěmi roštu (`_ceiling_gap_x`), konec kabelu shora na krabici.

- Revizní otvor 300x600 v podhledu zádveří pod filtry rekuperace (`_rek_hatch`, mezi CD profily).
- Výfuk VZT z východního čela jednotky nad koupelnou a ven severní stěnou (~1,8 m od sání); ve V2 se nevejde → u sání.
- Jídelní stůl: průchod linka–židle 900 mm, východně od sedačky (ve V2 sedačka blíž k příčce).
- Nábytek: miskové panty na bocích, zásuvky = čelo + korpus (jede s čelem) + výsuvy na bocích (`cabinet`).
- Konzoly fasády na vrcholech vln s roztečí ≤ CONS_PITCH_X (latě á 556); patky FVE á ≤ 1,4 m.
- Odpady pod domem na závitových tyčích M8 do CETRIS á ~1 m (`_drain_hangers`).
- `dum.parts.json` je společný pro V1–V3: "pieces" = maximum přes varianty; stavět V1 naposled.

## Checks and known issues (2026-12-10)
- Kolize: V1 0, V2 0, V3 0 (`cad4ai collide`). expect 8/8 ve všech variantách.
- Klouby (motion.json): okna 88–177°, vstupní dveře 93°, vnitřní dveře 82–119°, HS 1,38 m, sklápěcí postele 90°.
- Zjednodušeno: spojovací prostředky obálky (šrouby fasády, CETRIS) nejsou modelované; kabely svazkem v jedné ose.
- Koupelnové okno se otevře jen 57° (stabilizační tyč sprchové zástěny).

## Lessons
- Nástroj prostupu v koleni: koule vykousne díry do desek vedle trasy (inspektor: empty_hole); přesná obálka kolena
  (sweep) zpomalila stavbu 10×. Správně: plochý válec v rovině ohybu, posunutý dovnitř kolena (`penetrations`).
- Duté vruty v terénu nechají jádra jako samostatná tělesa – při řezu terénu nechat největší těleso.
- Prvek, který se přimkne „k hraně“ (sloupek zábradlí, sokl, rošt), musí plochou dosednout; 5–10 mm mezera = levituje.
- Mnoho shodných / tečných válců v jednom booleanu (svazek kabelů) = minuty výpočtu: sloučit souběžné úseky do jednoho nástroje.
- Fuzzy boolean (tol > 0) dával vadná tělesa (lať přes celou stěnu) – nepoužívat.
- Viewer bere do kloubu celou podsestavu dílu -> pohyblivé díly a jejich `with` do vlastní podsestavy POHYB_*.
- Rozsahy kloubů ověřit `cad4ai motion`: odhalí reálné střety (okno vs. baterie, dveře vs. střídač).
