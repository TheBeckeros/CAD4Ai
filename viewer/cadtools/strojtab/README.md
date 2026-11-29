# strojtab — strojnické tabulky pro modelování (součást pluginu CAD4Ai: cadtools.strojtab)

Zdroj: Leinveber, Vávra: Strojnické tabulky (Albra 2003), sken `Documents\CAD4Ai\STROJNICKÉ TABULKY.pdf`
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
| ložisko radiální + osazení | `st.bearing("6204"/"7206"/"NU208"/"30208", undercut="F")` | `full.bearings`, `full.bearings2` | 475-491 |
| ložisko axiální válečkové 811/812 | `st.thrust_bearing("81106")` | `full.bearings2.thrust` | 494-496 |
| závit: výběh, drážka, slepá díra | `st.thread("M10")`, `st.tapped_hole("M8", 12)`, `st.thread_groove_cutter` | `full.threads` | 388-391 |
| konec hřídele (délka, sražení, R) | `st.shaft_end(d)` | `full.shafts.shaft_end` | 176-177 |
| středicí důlek | `st.center_hole(d_hridele)` | `full.shafts.center_hole` | 152-153 |
| díra pro šroub + zahloubení | `st.screw_hole("M8", "socket"/"socket_washer"/"hex"/"nut"/"csk")`, `st.screw_hole_cutter` | `full.bolting` | 392-395 |
| díra pro závrtný šroub (ocel/litina/hliník) | `st.stud_hole("M10", "aluminium")` | `full.bolting.stud_hole` | 419 |
| prostor pro klíč | `st.wrench_space(13, "open"/"box")` | `full.bolting.wrench_*` | 399 |
| šroub / matice / podložka | `st.screw("M6", "socket"/"hex"/"csk")`, `st.nut`, `st.washer` | `full.fasteners` | 406-438 |
| hřídelový těsnicí kroužek, O-kroužek | `st.shaft_seal(d)`, `st.o_ring(d1, d2)` (drážka mimo knihu) | `full.seals` | 514-521 |
| kolík, pružný kolík, čep, závlačka | `st.pin(d, l, "cyl"/"spring"/"clevis")`, `st.cotter(for_d=12)` | `full.pins` | 445-452 |
| pružná podložka | `st.spring_washer("M8")` | `full.pins.spring_washer` | 441 |
| drážkování ISO 14 | `st.spline(d, "light"/"medium")` | `full.drives.spline` | 174 |
| řemenice klínová | `st.vbelt_pulley("A", 125, grooves=3)` | `full.drives.vbelt_groove` | 529-530 |
| řetěz, řetězové kolo | `st.chain("08B")`, `st.sprocket("08B", 17)` | `full.drives` | 555-559 |
| vůle tam, kde tabulka mlčí | `st.gap(kind, process)` | `full.defaults` (**NÁVRH, neschváleno**) | — |

Pravidla používání:
- Hodnota z tabulky má přednost; `st.gap()` jen pro spoje, které tabulky nepokrývají.
- Rozměr mimo tabulku → `NotInTable` s nejbližšími velikostmi. Zvol normalizovanou velikost a hodnotu nevymýšlej.
- Ložisko + zápich F: `bearing(code, undercut="F")` zvedne osazení na h2_min zápichu, pokud to ložisko dovolí.
  Jinak hlásí chybu, a pak místo zápichu použij zaoblení ≤ `fillet_max`.
- Pero: t + t1 = h (jmenovitě dotyk); pero 22x14 má opravené t1 (viz `full.keys.FIXES`).
- Řezy (`*_cutter`) mají zjednodušený obdélníkový průřez: rádiusy a úhly pod 0,1 mm vynechávají, rozměry B/h/Ø drží.

## Opravy a nejistoty (čti před použitím mimo běžné velikosti)
`FIXES` / `UNCERTAIN` v každém modulu: kroužek hřídel 200 (d3), pero 22x14 (t1), řada délek per (56),
drážka vnitřního závitu P4,5 (g2 úzká), úhel zápichu F/G 15° (z DIN 509, mimo knihu), volba středicího
důlku podle hřídele (mimo knihu), 6209 únosnost (tisková chyba v knize, geometrie OK),
axiální 81276 (D1s), těsnicí kroužek 26x37, ČSN 02 1020 se starší řadou klíčů, kuželové zahloubení M8
(menší než hlava ISO 2009, light bere větší), drážky O-kroužků (mimo knihu).
Kuželíková ložiska: osazení podle obecného pravidla ČSN 02 4625, výrobce může dávat jiné da/Db.
Rozdíly vůči `cadtools.lib_shaft` (DIN, psáno z paměti) vypíše `validate.py` jako INFO.
U per jde o rozdíl norem ČSN 02 2562 a DIN 6885, nejde o chybu.

## Stav oblastí
Hotovo: hřídel, šroubové spoje, ložiska + těsnění, kolíky / čepy / podložky, drážkování / řemenice / řetězy.
Zbývá: ozubení (568-596, moduly 159), synchronní řemenice (546), kuželové kolíky (451), nýty (460-464),
profily a polotovary (274-352, jen rozměry), soudečková a dvouřadá ložiska (481-488).
