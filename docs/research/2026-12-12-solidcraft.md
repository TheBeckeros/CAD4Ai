# CAD4Ai + SolidCraft: průzkum (2026-12-12)

Otázka: může SolidCraft (dál SC) nahradit náš viewer, když modelování zůstane ve skriptech a formátu `.cad4ai`?

**Odpověď: ano, pro většinu práce.** Základ ale není plugin, nýbrž **most**: převodník `.cad4ai` → `.sc` a řízení
běžícího SC zvenčí. Plugin (panel uvnitř SC) je tenká vrstva navrch.

Zkoušeno na SC 0.62.0 (MIT / Apache-2.0) bez okna, na kopii domu `dum@V1-vnejsi` (4607 dílů). Zdrojové texty SC:
commit `7303a6e`. Co nebylo vyzkoušeno, je v oddílu „Neověřeno“.

> **Stav po stavbě (2026-12-13):** postaveno, viz `docs/design/2026-12-12-solidcraft-most.md`. Vyřešilo se od té doby:
> aktualizace v otevřeném okně (0,4–0,6 s, kamera a výběr zůstanou), smyčka parametr → skript → SC (1,4–1,6 s),
> panel v okně a pomalé tvary (převod rychlou čtečkou do `.records`; dům: založení 24 s, změna TZB a Interiéru do 3,5 s).

## Proč viewer seká

| | náš viewer | 
|---|---|
| snímek při orbitu | 110–150 ms (5–7 sn./s), 9214 vykreslovacích příkazů |
| totéž sloučené do 2 objektů | asi 3 ms (celá smyčka vieweru 40 sn./s, zbytek nedohledán) |
| hledání pod kurzorem | asi 65 ms na pohyb myši |
| seznam dílů | 1,6 s, 99 000 prvků DOM |
| načtení | 15 s, z toho asi 10 s blokovaná stránka |

Integrovaná i RTX grafika stejně, poloviční rozlišení nepomohlo: brzdí procesor. SC kreslí po blocích a mění jen kameru.

## Architektura

```
skript (CadQuery) -> X.cad4ai -> most -> části X/*.sc  <- odkazy -  X.sc (otevřený v SC)
                                  ^                                     |
                                  +---- parametry, poznámky, výběr -----+
```

- **Hlavní soubor `X.sc`** patří uživateli: skryté díly, barvy, poznámky, řezy, pohledy, rozpad. Odkazuje na části.
- **Části** zapisuje most přímo: `.sc` je ZIP s `container.json`, `document.json` a `blobs/<sha256>.step`.
- Po exportu pošle most do běžícího SC jediný příkaz `component.update_links` (přes `solidcraft-cli mcp`).

### Pravidla zápisu částí (zjištěná pokusem)
1. **Stálá čísla.** Komponenta, výskyt i prvek mají id podle jména a cesty, uložené vedle modelu. Při nových číslech se
   poznámky a rozpad po přidání dílu ztratí (zbylo 166 z 202 id); se stálými vydrželo vše.
2. **Jeden STEP na tvar**, v mezipaměti podle hashe tvaru. 173 dílů: poprvé 17 s, pak 0,2 s. Dům: poprvé 110 s, pak 3,3 s.
3. **Odkaz `component.insert_design` se `structure: true`.** Odkaz přímo na STEP nový díl zařadí mimo podsestavu
   a po smazaném nechá prázdnou komponentu.
4. **Klouby patří do části** (`assembly.joints`) a odkaz musí být `flexible`. Mezi díly tuhého odkazu kloub vytvořit nejde.
5. **Pomalé tvary zvlášť.** SC každý importovaný tvar jednou zkontroluje a odkaz na to čeká. Z 354 skupin TZB a Interiéru
   je pomalých asi osm: `PRICKA_ZADVERI_MW`, `PRICKA_KOUPELNA_MW`, `SVD_K*` (každá přes 100 s) a pět `VODA_*_VENTIL` (17–23 s).
   Vypnutí `diagnostics.validation` nepomohlo.

## Co vydrží aktualizaci (zkoušeno na nábytku: posun, jiný tvar, smazaný a nový díl)

| | výsledek |
|---|---|
| zápis + aktualizace v SC | 0,17 s + 0,42 s |
| nový díl ve správné podsestavě, smazaný zmizí | ano |
| skryté díly, vlastní barva, ruční rozpad | vydrží |
| poznámka na ploše | drží se plochy, SC hlásí posun; u smazaného dílu hlásí `gone` a proč |
| kloub, omezení 0–90°, pohybová studie | funguje (v `.sc` od mostu; spolu s následnou změnou modelu nezkoušeno) |

Celý dům (12 odkazů): znovuotevření asi 7 s, soubor 23 MB. Změna: Nábytek 1–4 s, Kontejner K1 3–5 s, Obálka 12 s,
TZB 171 s (ventily, viz pravidlo 5). Řešení pravidlem 5 zatím není postavené ani změřené.

## Plugin v SC

Zkušební plugin (Rust → WebAssembly) prošel `plugin check` a v testovacím hostiteli přečetl `state.json` z povolené
složky a zapsal `request.json`. V okně zatím spuštěn nebyl.

- Umí: ukotvené panely, vlastní pracovní prostředí, tabulky, formuláře, tlačítka, data v návrhu, reakci na změnu návrhu.
- Neumí: síť, spouštění programů, kreslení do 3D pohledu. Python proto běží dál v CAD4Ai a předává se přes soubory.
- **Posuvník zatím nejde.** Je jen v „UI version 2“, kterou plugin s vlastním kódem nemůže potvrdit (odmítnuto:
  `describe differs from the manifest`). Číselné pole ve formuláři jde.
- Rozvržení panelu je pevné v manifestu; proměnný počet parametrů jde ukázat tabulkou.

**Parametry** jdou i bez pluginu: most je zapíše jako uživatelské parametry návrhu, SC má vlastní okno parametrů a změna
je vidět přes `document.revision`. Meze `min..max` samo okno při obyčejné změně nehlídá (50 mm prošlo), hlídat je musí most.

## Funkce našeho vieweru

| funkce | v SC |
|---|---|
| orbit, výběr, měření, řezy, pohledy, skrývání, izolace, průhlednost | má |
| analýzy (tloušťka, úkosy, převisy, zebra, křivost), kolize, těžiště | má vlastní; naše počítá dál CLI |
| poznámky na model | má (Review), soubor `<návrh>.sc.markups.json` čitelný zvenčí, příkazy i pro agenta |
| rozpad, pohyb | má; most převede `motion.json` a `explode.json` |
| export formátů | zůstává v `cad4ai export` |
| parametry | okno parametrů SC + most; bez posuvníku |
| varianty, verze, Checks, Insight | panel pluginu nebo přepnutí odkazu; postavit |
| malování ploch | má (`appearance.paint`); co přežije aktualizaci, nezkoušeno |
| kreslení perem přes pohled | nenalezeno; náhrada: poznámka s obrázkem pohledu |
| značky závitů | jen u vlastních prvků SC, u importu zmizí |
| konstrukční plátno, tablet, uložený projekt s offline viewerem | zůstává u nás |

## Rizika
- SC vychází několikrát týdně, formát dokumentu je `solidcraft/89`. Most musí verzi kontrolovat a mít test, který
  soubor skutečně otevře. Při neshodě se vrátit k importu STEP.
- Paměť: běžící SC s domem měl asi 7,4 GB.
- Ruční úprava geometrie v SC se do skriptu nevrací.

## Neověřeno
- Aktualizace v **otevřeném okně**: zůstane kamera a výběr, nezasekne se okno během kontroly tvarů?
- Celá smyčka parametr v SC → skript → nový tvar v SC.
- Panel pluginu v okně, barvy jednotlivých ploch, plynulost SC na tomto PC (známá jen od uživatele).

## Doporučené pořadí stavby
1. **Most, jen zobrazení.** Po exportu se model objeví a aktualizuje v SC. Zde ověřit první bod z „Neověřeno“.
   Když neprojde, zastavit a opravit výkon vlastního vieweru.
2. **Poznámky a výběr z SC do chatu.**
3. **Parametry** přes okno parametrů SC.
4. **Pohyb a rozpad** z `motion.json` / `explode.json`.
5. **Plugin s panelem**: varianty, verze, Checks, Insight, tlačítko „Poslat Claudovi“.

Náš viewer zůstává, dokud body 1–3 neprojdou skutečným používáním.

Výsledný kód: `viewer/cadtools/sc/` a `solidcraft-plugin/`.
