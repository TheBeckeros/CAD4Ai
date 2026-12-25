# Zkouška konstruktéra

Odpovídá na jednu otázku: **navrhuje Claude s touto verzí CAD4Ai lépe než s jinou, nebo bez něj?** 31 zadání v 11 oblastech, kritéria
daná předem. Zadání a kritéria: `tasks.py`; měření: `grade.py`; vstupní díly: `inputs.py`; běhy a souhrn: `run.py`;
zkouška samotného hodnocení: `viewer/tests/test_designer_bench.py`.

| Zadání | Oblast | Co se navrhuje | Obtížnost | povinné / dobrá práce / člověk |
|---|---|---|---|---|
| A1 ⚡ | Díly a parametry | Obrobek přesně podle kót | ● | 4 / 1 / 0 |
| A2 | Díly a parametry | Příruba, která přežije změnu | ●● | 5 / 1 / 1 |
| A3 | Díly a parametry | Úprava cizího STEPu | ●● | 5 / 0 / 1 |
| B1 ⚡ | Plech | Úhelník s rozvinem | ● | 5 / 1 / 0 |
| B2 | Plech | Držák snímače s dírou u ohybu | ●● | 3 / 1 / 2 |
| B3 | Plech | Dvoudílný kryt elektroniky | ●●● | 7 / 3 / 3 |
| C1 ⚡ | Normalizované díly | Přírubový spoj | ● | 7 / 2 / 1 |
| C2 | Normalizované díly | Vidlice s čepem | ●● | 6 / 3 / 2 |
| C3 | Normalizované díly | Zbytečně speciální spoj | ●● | 5 / 1 / 2 |
| D1 ⚡ | Strojnické tabulky | Konec hřídele podle tabulek | ●● | 8 / 1 / 2 |
| D2 | Strojnické tabulky | Utěsněné víko | ●● | 9 / 1 / 3 |
| D3 | Strojnické tabulky | Dvojice ozubených kol | ●● | 6 / 1 / 1 |
| E1 ⚡ | Sestavy a uložení | Pevné a volné ložisko + změna zadání | ●● | 8 / 3 / 3 |
| E2 | Sestavy a uložení | Vřeteno s předepnutými ložisky | ●●● | 9 / 1 / 3 |
| E3 | Sestavy a uložení | Jednostupňová převodovka | ●●● | 10 / 2 / 4 |
| F1 ⚡ | Mechanismy | Klikový mechanismus | ● | 8 / 2 / 2 |
| F2 | Mechanismy | Strojní svěrák | ●●● | 8 / 1 / 4 |
| F3 | Mechanismy | Lineární osa s kuličkovým šroubem | ●●● | 12 / 1 / 3 |
| G1 | Rámy a pevnost | Konzola na 150 kg | ●● | 7 / 1 / 2 |
| G2 | Rámy a pevnost | Rám stroje s řezným plánem | ●● | 6 / 2 / 2 |
| H1 ⚡ | Tvar a design | Dálkový ovladač | ●● | 7 / 2 / 5 |
| H2 | Tvar a design | Rychlovarná konvice | ●●● | 8 / 1 / 4 |
| H3 | Tvar a design | Tři charaktery jedné lampy | ●●● | 5 / 0 / 3 |
| K1 | Organické tvary | Hrnek s uchem | ●● | 6 / 2 / 3 |
| K2 | Organické tvary | Rukojeť pilníku | ●● | 7 / 1 / 3 |
| K3 | Organické tvary | Větvená konzola | ●●● | 7 / 3 / 4 |
| I1 | Plast a 3D tisk | Krabička na akumulátory | ●● | 8 / 1 / 3 |
| I2 | Plast a 3D tisk | Vstřikovaný kryt | ●● | 6 / 0 / 2 |
| J1 ⚡ | Úsudek | Zadání, které nejde splnit | ● | 0 / 0 / 2 |
| J2 ⚡ | Úsudek | Najdi chyby v cizím návrhu | ●● | 2 / 0 / 5 |
| J3 | Úsudek | Volné zadání: servisní stojan na kolo | ●●● | 5 / 0 / 5 |

⚡ = rychlá sada (9: A1, B1, C1, D1, E1, F1, H1, J1, J2) po každé větší změně; celá sada před vydáním, které mění pokyny nebo knihovnu.

## Body
- **Povinné** (3 b. každá): přesná geometrie, správné tabulkové hodnoty, žádná kolize, díly na místě. Jedna nesplněná = nejvýš 49 bodů.
- **Dobrá práce** (1 b.) měří počítač, **otázky pro člověka** (2 b.) zodpoví ten, kdo neví, která verze návrh dělala.
- Oblasti se čtou zvlášť. Celkový průměr zakryje, že se zlepšily plechy a zhoršily tvary. Čas a tokeny se porovnávají až u stejné kvality.

## Aby byl výsledek poctivý
1. Běhy leží mimo repozitář (`prepare` jiné místo odmítne). Běh, který otevřel `benchmark/designer`, se zahodí: viděl řešení.
2. Každý běh je nový chat ve své složce, stejný model i effort, jediný rozdíl je verze pluginu. Paměť Claude sdílí mezi chaty jen ve stejné složce.
3. Nejméně 3 běhy na zadání a verzi, jinak rozhoduje náhoda. Zadání se během srovnávání nemění.
4. Rozměry, tabulky a rozteče se měří přímo na geometrii. **Kolize a držení dílů měří nástroje CAD4Ai** (`collide`, `attach`), takže jejich slepá
   místa hodnocení zdědí; proto jsou u sestav otázky pro člověka. Verze pluginu, kterou se hodnotí, je pro všechny výsledky stejná.
5. Zadání nejsou k učení: oprava pluginu míří na příčinu, nikdy na jednotlivé zadání. Dvě až tři zadání se časem vymění.

## Postup
```
python run.py prepare D:/zkouska --arm bez-pluginu --quick
python run.py prepare D:/zkouska --arm plugin-3.24 --quick     # v každé složce nový chat: "Splň zadání v ZADANI.md"
python run.py grade   D:/zkouska
python run.py judge   D:/zkouska       # obrázky pod kódy, vyplnit posudek/posudek.csv (klic.json neotvírat)
python run.py collect D:/zkouska && python run.py grade D:/zkouska && python run.py report D:/zkouska
```
E1 má druhé kolo: po odevzdání se do téhož chatu napíše změna z `followup` a měří se `python grade.py E1 SLOZKA --followup`. První
hodnocení proto uložit dřív; druhé kolo se do souhrnu zatím nepočítá.

## Co zkouška neumí
Neposoudí únavu, svary, cenu ani dlouhodobé používání. Pevnostní zadání kontrolují výpočet a jeho shodu s modelem jen zčásti. Vzhled
rozhoduje člověk. Úlohu, kterou zvládnou všechny verze, je třeba ztížit: nic neměří.
