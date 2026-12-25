# strojtab — strojnické tabulky pro modelování (součást pluginu CAD4Ai: cadtools.strojtab)

Zdroj: Leinveber, Vávra: Strojnické tabulky (Albra 2003), sken `Documents\CAD4Ai-zdroje\STROJNICKÉ TABULKY.pdf` (mimo repo, ať se nekopíruje do instalace pluginu)
(881 stran, jen obrázky; strana PDF = strana knihy + 12). Účel: model, ve kterém sedí rozměry a spoje
(rozlišení ~0,1 mm, tolerance se nemodelují, vůle z tabulek jsou v geometrii).

## Dvě vrstvy
| vrstva | soubor | k čemu |
|---|---|---|
| **light** | `light.py` | běžné modelování: jedno volání = správný prvek, výchozí volby, CadQuery řezy |
| **full** | `full/*.py` | všechny sloupce z knihy, zdroj (norma, strana), `FIXES` / `UNCERTAIN`, žádná interpolace |
| kontrola | `validate.py` | fyzikální konzistence + rostoucí řady; spustit po každé změně dat (`0 chyb`) |

```python
import os, sys; sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
from cadtools.strojtab import light as st
```

## Rozcestník
| potřebuju | light | full | kniha |
|---|---|---|---|
| sražení / zaoblení (řada) | `st.edge(x)` | `full.edges.EDGE_R1/R2` | 155 |
| zápich u osazení / mezi průměry | `st.undercut(d, "F"/"G"/"D")`, `st.undercut_cutter(...)` | `full.edges` (+ tvar E) | 156-157 |
| pojistný kroužek hřídel / díra | `st.circlip(d, bore=False)`, `st.cut_circlip_groove(...)` | `full.circlips.shaft/bore` | 455-459 |
| pero těsné | `st.key(d, length)`, `st.keyseat_cutter`, `st.hub_keyway_cutter` | `full.keys.parallel` | 467 |
| pero Woodruff | `st.woodruff(d, h)` | `full.keys.woodruff` | 469 |
| ložisko radiální, osazení pro ložisko na hřídeli a v domku (shoulder diameter) | `st.bearing("6204"/"1206"/"2206K"/"7206"/"NU208"/"22210"/"30208"/"760208", undercut="F")` | `full.bearings`, `full.bearings2` | 475-492 |
| životnost ložiska v hodinách (life of a bearing) | `st.bearing_life("6205", 1000, 1500)` (jen kuličková 60-64) | `full.bearings` | 475 |
| jaké ložisko zvolit podle zatížení, otáček a životnosti | `st.bearing_for(25, 1000, 1500, 20000)` | `full.bearings` | 475 |
| tlak na pero, unese pero moment | `st.key_pressure(30, 100, 40)` | `full.keys` | — |
| ložisko axiální válečkové 811/812 | `st.thrust_bearing("81106")` | `full.bearings2.thrust` | 494-496 |
| závit: výběh, drážka za závitem | `st.thread("M10")`, `st.thread_groove_cutter` | `full.threads` | 388-391 |
| závitová díra: předvrtání a hloubka slepého závitu (tap drill depth) | `st.tapped_hole("M8", 12)` | `full.threads` | 391 |
| konec hřídele (délka, sražení, R) | `st.shaft_end(d)` | `full.shafts.shaft_end` | 176-177 |
| středicí důlek | `st.center_hole(d_hridele)` | `full.shafts.center_hole` | 152-153 |
| průchozí díra pro šroub + zahloubení (clearance hole, counterbore) | `st.screw_hole("M8", "socket"/"socket_washer"/"hex"/"nut"/"csk"/"csk_slot")`, `st.screw_hole_cutter` | `full.bolting` | 392-395 |
| díra pro závrtný šroub (ocel/litina/hliník) | `st.stud_hole("M10", "aluminium")` | `full.bolting.stud_hole` | 419 |
| prostor pro klíč | `st.wrench_space(13, "open"/"box")` | `full.bolting.wrench_*` | 399 |
| šroub / matice / podložka | `st.screw("M6", "socket"/"hex"/"csk"/"cheese"/"small"/"pan", length)`, `st.nut(.., "normal"/"thin"/"castle"/"lock")`, `st.washer`, `st.tab_washer` | `full.fasteners`, `full.fasteners2` | 406-442 |
| délka šroubu z řady, délka závitu | `st.screw_length(23)` → 20, `screw(..., length).b_general` | `full.fasteners2` | 420 |
| závrtný šroub | `st.stud("M10", "aluminium")` | `full.fasteners2.stud` | 418 |
| metrický závit (průměry) | `st.metric_thread(12, 1.5)` | `full.threads2` | 357-384 |
| trubkový závit G | `st.pipe_thread("1/2")` | `full.threads2` | 357-384 |
| lichoběžníkový (trapézový) závit | `st.tr_thread(24)` | `full.threads2` | 357-384 |
| gufero: rozměr hřídelového těsnicího kroužku na hřídel | `st.shaft_seal(d)` | `full.seals` | 514-521 |
| O-kroužek a drážka pro o-kroužek | `st.o_ring(d1, d2)` (drážka mimo knihu) | `full.seals` | 514-521 |
| plochý těsnicí kroužek pod zátku | `st.flat_ring(d)` | `full.seals` | 514-521 |
| kolík, pružný kolík, čep | `st.pin(d, l, "cyl"/"spring"/"clevis")` | `full.pins` | 445-452 |
| závlačka pro čep nebo šroub | `st.cotter(for_d=12)` | `full.pins` | 445-452 |
| pružná podložka | `st.spring_washer("M8")` | `full.pins.spring_washer` | 441 |
| kolík kalený / kuželový / rýhovaný | `st.pin2(6, "hardened"/"taper"/"grooved")` | `full.pins2` | 451-453 |
| třmenový kroužek (E-clip) | `st.e_clip(shaft_d)` | `full.pins2.e_clip` | 455 |
| nýt půlkulový / zápustný / trubkový | `st.rivet(5, "round"/"csk"/"tube")` (hole_d) | `full.pins2.rivet` | 462-464 |
| pero výměnné (se šrouby) | `st.feather_key(d, screws=2)` | `full.pins2.feather_key` | 468 |
| drážkování ISO 14 | `st.spline(d, "light"/"medium")` | `full.drives.spline` | 174 |
| řemenice klínová | `st.vbelt_pulley("A", 125, grooves=3)` | `full.drives.vbelt_groove` | 529-530 |
| řetěz | `st.chain("08B")` | `full.drives` | 555-559 |
| řetězové kolo | `st.sprocket("08B", 17)` | `full.drives` | 555-559 |
| úzký klínový řemen SPZ-SPC | `st.narrow_vbelt("SPA")` | `full.drives2` | 527 |
| synchronní řemenice | `st.timing_pulley("H", 20)`, `st.timing_center_distance(...)` | `full.drives2` | 546-548 |
| kladka / buben pro lano | `st.rope_sheave(10)`, `st.rope_drum(10)` | `full.drives2` | 566-567 |
| ozubené kolo čelní / šikmé | `st.gear(m, z)` | `full.gears` | 159, 568-594 |
| osová vzdálenost dvou ozubených kol | `st.gear_pair(m, z1, z2)` | `full.gears` | 568-594 |
| ozubení kuželové / šnek | `st.bevel_pair`, `st.worm_pair(m, u=20)` | `full.gears` | 568-594 |
| pružina talířová / šroubovitá | `st.disc_spring(40, 20.4, 2)`, `st.helical_spring(d, D_out, n, L0)` | `full.springs` | 605-620 |
| profil L / I / IPE / U / UE / T, jekl, trubka, DN, tyč | `st.profile("IPE 200")`, `st.profile_bar("JEKL 40x20x2", 1000)`, `st.profile_section(...)` | `full.profiles` | 280-315 |
| plech (normalizovaná tloušťka) | `st.sheet(7.3)` → 8 | `full.profiles` | 276-288 |
| ohýbaný plech: poloměry, rozvin, díry u ohybu | `from cadtools import sheet` (mimo knihu: DIN 6935, dílna SZ) | `cadtools/sheet_rules.py` | — |
| vůle tam, kde tabulka mlčí | `st.gap(kind, process)` | `full.defaults` (**NÁVRH, neschváleno**) | — |

Pravidla používání:
- Hodnota z tabulky má přednost; `st.gap()` jen pro spoje, které tabulky nepokrývají.
- Rozměr mimo tabulku → `NotInTable` s nejbližšími velikostmi. Zvol normalizovanou velikost a hodnotu nevymýšlej.
- Ložisko + zápich F: `bearing(code, undercut="F")` zvedne osazení na h2_min zápichu, pokud to ložisko dovolí.
  Jinak hlásí chybu, a pak místo zápichu použij zaoblení ≤ `fillet_max`.
- Pera a pojistné kroužky: výchozí je DIN (stejná jako díl a nástroje knihovny), `std="CSN"` dá hodnoty knihy. Hřídel, náboj
  a kroužek vždy podle téže normy. V knize t + t1 = h (dotyk); pero 22x14 má opravené t1 (viz `full.keys.FIXES`).
- Zápustná hlava: `"csk"` = imbus ISO 10642 (větší), `"csk_slot"` = drážka / kříž / Torx (ISO 2009, 7046, 14581).
- Řezy (`*_cutter`) mají zjednodušený obdélníkový průřez: rádiusy a úhly pod 0,1 mm vynechávají, rozměry B/h/Ø drží.

## Opravy a nejistoty (čti před použitím mimo běžné velikosti)
`FIXES` / `UNCERTAIN` v každém modulu: kroužek hřídel 200 (d3), pero 22x14 (t1), řada délek per (56),
drážka vnitřního závitu P4,5 (g2 úzká), úhel zápichu F/G 15° (z DIN 509, mimo knihu), volba středicího
důlku podle hřídele (mimo knihu), 6209 únosnost (tisková chyba v knize, geometrie OK),
axiální 81276 (D1s), těsnicí kroužek 26x37, ČSN 02 1020 se starší řadou klíčů, kuželové zahloubení M8
(menší než hlava ISO 2009, light bere větší), drážky O-kroužků (mimo knihu).
Kuželíková ložiska: osazení podle obecného pravidla ČSN 02 4625, výrobce může dávat jiné da/Db.
Profily: jekl 60x40x2 (oprava mého čtení), tenkostěnný čtverec 35x2,5 (v knize 3,5), 80x35x2 hmotnost
(tisková chyba), trubka DN 125 (v knize 124); jekly kreslí vnější R = 2t, vnitřní t (odpovídá plochám knihy);
I/U profily kreslí příruby bez úkosu (obálka a plocha do ~2 %). Nýt 5 díra 5,3. Úzké řemeny: drážka
řemenice z klasické tabulky (mimo knihu). Šroubovité pružiny: délka na doraz z praxe (mimo knihu).
Ozubení: vzorce knihy, x = (14 - z)/17 proti podřezání; ověřeno na příkladech ve validate.py.
Rozdíly vůči `cadtools.lib_shaft` (DIN, psáno z paměti) vypíše `validate.py` jako INFO.
U per jde o rozdíl norem ČSN 02 2562 a DIN 6885, nejde o chybu.

Knihovna dílů `cadtools.std` (lib_*.py) proti knize (kontrola 2026-11-29, všechny rodiny katalogu):
- převzato z knihy: hlava ISO 1207 M2 / M2,5 (k), pružný kolík ISO 8752 d 8 (s), hlavy nýtů
  (ČSN 02 2301 / 02 2311 přímo z `full.pins2`), sražení kolíků ISO 2338 / 8734 / 2339 / 8752,
  čep ISO 2341 (c, le), závlačka ISO 1234 (drát d, oko c, přesah a).
- shodné: šrouby ISO 4017 / 4762 / 2009, matice ISO 4032 / 4033 / 4035 / 7040, podložky ISO 7089, díry pro šrouby,
  délky závitu b, ložiska 60/62/63, 72/73, 12/13/22, NU, 302/303/322, axiální (obálka), IPE / I / U, řetězy B.
- záměrně ponecháno podle vlastní normy rodiny (kniha má jinou ČSN): DIN 471 / 472 (8, 65, 70 / 28),
  DIN 6799 (ČSN 02 2929), DIN 127 (kniha ČSN 02 1740 ~ DIN 7980), DIN 6885 / 6888 (ČSN 02 2562 / 30 1385),
  úhelníky L 70x7 a 50x30x5 (EN 10056, ČSN 42 5541/5545 má větší R), ISO 4032 M27 (ISO m 23,8, kniha 22,5),
  závrtné šrouby DIN 938/939 (b pro L > 125, kniha ČSN L > 150).
  Pozor při míchání: kroužek `std` DIN 471 65 (s 2,5) do drážky z `st.cut_circlip_groove(65)` (m 2,15) nepasuje.

## Rozšiřování z knihy (postup, který se osvědčil)
- Sken knihy leží mimo repo (autorská práva): `Documents\CAD4Ai-zdroje\STROJNICKÉ TABULKY.pdf`, jen obrázky,
  strana PDF = strana knihy + 12. Na novém PC ho obnoví soukromá záloha (`setup/setup.ps1`), do pluginu nepatří.
- Stránky číst vykreslením přes pymupdf (~130 dpi, sloučené buňky přiblížit na 200+ dpi): sloučené buňky jsou hlavní
  zdroj chyb, `validate.py` chytil 3 špatně přečtené hodnoty. Po každé změně dat `python -m cadtools.strojtab.validate`
  (0 chyb) a `tests/test_library_tables.py` (knihovna a tabulky musí souhlasit).
- Oblasti zpracovávat jednu po druhé bez zastavování; `full/defaults.py` (obecné mezery) je návrh čekající na
  schválení (`APPROVED=False`).

## Stav oblastí
Hotovo vše, co ovlivňuje geometrii a sestavu: hřídel, závity, šroubové spoje, šrouby / matice / podložky,
kolíky / čepy / nýty / pera, ložiska (9 typů) + těsnění, řemeny / řetězy / lana, ozubení, pružiny,
profily a polotovary.
Záměrně vynecháno (zadání: bez materiálů, drsností, tolerancí, výpočtů): matematika, mechanika, materiály,
tolerance a uložení, technické kreslení, únosnosti a výpočty spojek / pružin / ozubení, armatury a potrubí
(kromě rozměrů trubek), tváření, odlévání, svařování, obrábění, nástroje a upínací prvky.
