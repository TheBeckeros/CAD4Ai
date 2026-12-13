# Rychlost změn: přepočet skriptem a aktualizace v SolidCraftu

Zadání (2026-12-13, noc): mnohonásobně zkrátit přepočet domu i zobrazení změny; SolidCraft (SC) aspoň tak rychlý jako
viewer, raději rychlejší. Viewer smí být pomalejší. Vydáno ve verzi 3.0.0.

## Výsledek (dům V1, 3646 dílů, krychle na terase)

| | večer | teď |
|---|---|---|
| skript od spuštění po uložení modelu | 168 s | 18–28 s (procesor v noci běžel asi o třetinu pomaleji) |
| od uložení po změnu v SC | 46 s | 3–4 s (první změna po založení návrhu 10,7 s) |
| od uložení po změnu ve vieweru | 13,5 s | 8–17 s |
| parametr v panelu → nový tvar v SC | (168 + 46 s) | 17–26 s |
| hlubší terasa, asi 300 nových tvarů: od uložení po SC | 55 s (už s novými soubory) | 6 s |
| posun příčky X_LIVING, 1716 nových tvarů | neměřeno | stavba 139 s, SC dalších 142 s |

Geometrie: tři stavby po sobě 0 rozdílů; proti původním skriptům stejný počet dílů a ploch, objemy do 1e-9. Kontrola tras
`lib_tzb.crossings` dává v obou verzích shodný seznam i pro meze 20, 80 a 200 mm.

## Proč to trvalo

**Skript (168 s).** Nic z toho krychle nemění, počítalo se to při každém běhu celé:
- `cut` / `fuse` 59 s, `sweep` kolen trubek 39 s, 874 000 obálek 29 s, kontroly tras v Pythonu 10 s,
- `Solids()` / `Faces()` v CadQuery trvají 1,3–3 ms kvůli pomalému iterátoru (stejný výsledek jde za 15–140 µs),
- uložení znovu vypisovalo BREP všech dílů (6 s), `expect` pak celý model četl zpátky (4 s), živý náhled 8 s.

**SC (46 s).**
- dva díly příček měly po každém běhu jiný hash (paralelní boolean čísluje plochy pokaždé jinak) a převáděly se znovu: 18 s,
- nový proces kvůli jedné krychli načítal CadQuery: 5–7 s; četly se všechny převedené tvary: 2 s,
- SC čte změněný soubor celý: asi 1,2 s + 5–60 ms na díl (terasa 381 dílů 7 s, elektro 765 dílů 23 s),
- uložení návrhu 6 s blokovalo další krok; čekalo se i na konec skriptu a hook.

## Co se změnilo
- `cadtools/speed.py`: výsledky booleanů, `sweep`, `clean`, `fillet`, `chamfer`, `hollow` a obálek se pamatují v
  `~/.CAD4Ai/cache/ops/ops.sqlite` pod klíčem z celé geometrie vstupů. Skript nic nepíše, jen musí mít `import cadtools`
  nahoře (lint na to upozorní; `dum.py` ho měl až na konci, proto první pokus nic nezrychlil). Vypnout: `CAD4AI_NOCACHE=1`.
  Nová operace se po výpočtu načte ze svých bajtů, takže první běh dá totéž co druhý.
- `native.save`: nezměněný díl se nevypisuje; `expect` kontroluje tvary z paměti; model jednou ukázaný v SC se tam
  posílá hned po uložení (`_to_solidcraft`), převod tvarů dělá proces, který má jádro už načtené (`writer.prepare`).
- `sc/writer.py`: soubory po nejvýš 40 dílech; díl svůj soubor nikdy nemění (`bridge.json` → `place`), nový jde tam, kde je
  místo. Model do 200 dílů zůstává v jednom souboru, protože klouby nesmí přes hranici souboru.
- `sc/bridge.py`: změna se ukáže hned, návrh se uloží po 15 s klidu (`settle`) a jen když na něj člověk mezitím nesáhl.
- `sc/records.py`: převod po 40 tvarech v 8 skrytých relacích (400 tvarů 2,6 s místo 8,5 s).
- `live.py`: u přestavby hotového modelu se živý náhled ukáže až po 60 s a smí zabrat nejvýš 8 % běhu.
- `sc/serve.py`: proces panelu se po změně kódu sám vymění a čeká 24 h místo 4 h.
- Dům: `import cadtools` nahoře, `cut_many` s obálkami v paměti, kontroly tras nejdřív porovnají obálky.

## Zkoušeno a zamítnuto
- Uložit návrh bez těles z odkazů: uložení 0,6 s místo 6 s, ale otevření domu 41 s místo 5 s.
- Přestavět rozdělení souborů v otevřeném návrhu: 130 s. Rychlejší je založit návrh znovu (80 s).

## Kde navázat
1. Importy (`cadquery` + `vtk` + `ezdxf`) jsou 5–8 s z každého běhu z příkazové řádky. Panel je nemá (teplý proces).
2. Velké změny: převod STEP → records 1716 tvarů ~65 s a obnova ~100 souborů ~1 s za každý.
3. Modely do 200 dílů v jednom souboru: při ~200 složitých dílech čekejte v SC jednotky sekund.
4. Ruční úprava v SC se do skriptu nepřenáší a uložená do `parts/*.sc` se při dalším exportu přepíše.

## Pozor při měření
- Rychlost procesoru v noci kolísala (`import cadquery` 5,3 s vs 7,7 s); časy porovnávat jen ze stejné chvíle.
- Vlastní okno SC: viz konec `2026-12-12-solidcraft-most.md`; klient navíc potřebuje stejné `LOCALAPPDATA` (token).
- Skripty měření: `%TEMP%\claude\s\301261976569\scratchpad` (`e2er.py`, `meas.py`, `lines.py`, `cmp.py`), dočasné.
