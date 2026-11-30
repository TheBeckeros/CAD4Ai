# CAD4Ai: plán vylepšení (hlavní dokument)

Stav k 2026-11-30, plugin 0.40.0. **F0 hotová** na větvi `experiment/plan-vylepseni`. Implementace F1 je ověřená
na malých modelech a změřená na frézce. Cíl 15 s pro celý cyklus zůstává otevřený (viz Deník).
Tento soubor je **jediný plán a jediné místo s poznámkami** (původní poznámky, analýza i první návrhy jsou sem sloučené
a smazané). Měřicí skripty jsou v `benchmark/cycle/`.
Nové nápady, rozhodnutí a výsledky měření se připisují sem (sekce 11, Deník).

Značení: **B** chyby, **U** drobné úpravy, **N** nové nástroje, **R** architektura, **Q** kvalita konstrukce,
**V** viewer a UI, **C** cyklus úprav a revizí (sekce 13), **F** fáze. Každá položka má ID, ať se na ni dá odkázat v commitu.

---

## 0. Pravidla práce na pluginu

1. **Nejdřív měřit, pak navrhovat.** Každá fáze má měřítko (sekce 9) a před i po ní se pustí měřicí cyklus
   (`benchmark/cycle/profile_cycle.py`, později `bench.py --cycle`).
2. **Těžkou práci dělá PC, ne Claude.** Claude dostává krátké výsledky a rozdíly, ne celé soubory a výpisy.
3. **Před návrhem si přečíst kód.** V této session jsem navrhl cache dílů, a `@cached_part` už existoval.
4. **Mysli sám.** Návrhy uživatele i vlastní prověřit, oponovat, přinést vlastní řešení podložené měřením
   (paměť `think-independently`).
5. **Funkce, ne jen geometrie.** Kolize 0 neznamená, že to funguje (frézka: 4 funkční chyby prošly všemi kontrolami).
6. Každá chyba nalezená uživatelem = pravidlo + zanesený případ v benchmarku (R8).

---

## 1. Výchozí měření (baseline)

Benchmark frézka (`benchmark/frezka-project`), DETAIL 3: **1129 dílů, 1091 uzlů sestavy, jen 137 unikátních tvarů**,
STEP 36 MB. Úprava: upínka (`strap_clamp`) delší o 10 mm. Měřeno 3× (základ / totéž znovu / změna).

| Fáze | Čas | Poznámka |
|---|---|---|
| import CadQuery | 2,5 s | teplý proces pro build se nevyplatí |
| stavba geometrie | 7 s | `@cached_part` funguje |
| `apply_colors` | **56–58 s** | 72 % buildu (`_sig` 50 s, `thread_faces` 11 s) |
| export STEP | 3,7 s | |
| `cad4ai after` (hook) | **250–310 s** | i bez změny geometrie; 0 párů kolizí přepoužito (B1) |
| `after` s funkční cache párů | ~50 s | hlavně čtení STEP a vlastnosti 1129 instancí |
| `collide` samostatně | 120 s | se stejným limitem jako hook 18 s (3372/3372 přepoužito) |

- **Cyklus úpravy dnes ~6 min** (bez času Clauda). Po F0 odhad ~75 s, cíl po F1–F2 pod 10–15 s.
- **Tokeny** (velikost / 4): `frezka.py` 13,8k, `fz_parts.py` 5,8k, `fz_common.py` 2,5k, `fz_chain.py` 1,1k,
  **`frezka.parts.json` 34,7k** (1091 záznamů, skoro vše vygenerované), `motion.json` 6,6k, `context.md` 1,7k.
- **Co dnes Claude o sestavě dostane:** `cad4ai summary frezka.step` = 5 kB (~1,3k tokenů, 0,4 s), ale ukáže jen
  **prvních 40 dílů v pořadí souboru z 1129** („... 1089 more parts“), 16 z nich jsou šrouby M8x35; žádná struktura,
  vazby ani jednotky. `summary --full` = 45 kB (~11k tokenů, 402 řádků), plochý seznam bez vztahů. Měřeno 2026-11-30.
  Přehled sestavy tedy Claude buď nemá, nebo ho platí 11k tokeny a pořád bez vztahů (viz N8, N9).
- Starší řada `bench_results.csv` (0.36.0, cold): DETAIL 3 build 52 s, summary 43 s, collide 53 s, verify 55 s.

Reprodukce: `python benchmark/cycle/profile_cycle.py` (~25 min) a `benchmark/cycle/colors_prof.py` (~1,5 min).
Surové naměřené řádky jsou v příloze A na konci.
Výstupy (36 MB STEP na běh) jdou do `%TEMP%/cad4ai_prof`, ne do repa. První běh spadl na konci na kódování konzole
(cp1250, znak →); skript teď přepíná stdout na UTF-8 (CLI samotné ne, viz U9).

---

## 2. Kořenové příčiny

1. **STEP je vnitřní sběrnice.** 36 MB se po každém buildu čte znovu: `after` (digest, kolize, motion, retain),
   každý worker `collide` zvlášť (`collide._init`), `attach`, server (`stepcolors`), prohlížeč (WASM `occt-import-js`,
   celý soubor; cache sítí jen po celé verzi STEPu). Instancování (137 tvarů na 1129 dílů) nikdo nevyužívá.
2. **Význam dílu se při exportu zahodí a pak se hádá.** Knihovna při `place()`/`cut()`/`bolt_joint()` přesně ví,
   co a kam dává. Kontroly to zpětně odhadují z regexů jmen (`retain.CIRCLIP`, `attach.MOVING`, `core.FASTENER`)
   a z dotyků. Odtud plynou chyby z frézky i 35k tokenů `parts.json`.
3. **Kontroly běží synchronně v hooku a vždy celé**, bez ohledu na cenu a rozsah změny, takže narazí na timeout (B3).
4. **Claude čte celé soubory**, protože neexistuje mapa díl → kód. Úprava upínky = čtení ~23k tokenů skriptů.
5. (Kvalita) **Kontroly měří geometrii, ne funkci**: „dotýká se“ se bere jako „je držený“ a nikdo se neptá, kudy se díl
   dostal na místo (retro frézky P1–P3).

---

## 3. Chyby (ověřené v této session)

### B1. Cache párů kolizí se přepisuje podle limitu (největší ztráta času)
- **Kde:** `viewer/cadtools/collide.py` `check()`, řádky ~126–176; `_pairs_file()` řádek 106.
- **Co:** jeden soubor párů na model. Při čtení se zahodí, když `limit` nesouhlasí (`prev.get("limit") == limit`), a při
  zápisu se přepíše novým limitem. Hook volá `limit=0.0` (`cad4ai.py` 129, 134; `report.py`; server 1608), CLI
  `collide` má výchozí 0,5, `optimize` 1,0, `attach.contacts` čte soubor párů přímo.
- **Důkaz:** `pairs_reused: 0` ve všech šesti bězích; se shodným limitem 3372/3372 a 18 s místo 120 s.
- **Oprava:** pro každý kandidátní pár (bbox + nejvyšší používaný limit, např. 2 mm) ukládat **vzdálenost vždy**
  (dnes `False`, když `dist > limit`) a limit použít až při čtení. Soubor bez `limit` v klíči. `attach.contacts`
  přepnout na API místo čtení souboru.
- **Ověření:** dvakrát `after` a mezi tím `collide --limit 0.5` → druhý `after` musí hlásit všechny páry jako reused.

### B2. `apply_colors` počítá po uzlech sestavy, ne po tvarech
- **Kde:** `viewer/cadtools/famreg.py` `apply_colors()` řádek 229 (volá `_sig` na každém tělese a ploše a
  `screws.thread_faces` na každém uzlu).
- **Důkaz:** `colors_prof.py`: 1091 uzlů, 137 unikátních objektů, 63,9 s (`_sig` 49,7 s, `thread_faces` 11,0 s,
  `addSubshape` 1,4 s).
- **Oprava:** memo podle `id(node.obj)` (seznam `(face, barva)` spočítat jednou na tvar), `_sig` cachovat podle hashe
  tvaru. Lepší je, aby `place()` zapsal barvu a plochy závitů rovnou při vytvoření dílu (R2).
- **Ověření:** `colors_prof.py` pod 8 s; STEP má stejné barvy (porovnat `stepcolors` výstup před a po).

### B3. Hook utne kontrolu velké sestavy
- **Kde:** `viewer/cc_hook.py` `_run_cli(timeout=150)` řádek 155, `post()` řádek 285; `hooks/hooks.json` timeout 180.
- **Co:** `after` na frézce trvá 250–310 s → `TimeoutExpired` → Claude dostane „check took too long“ a výsledek
  se neuloží (proces se zabije, workeři ProcessPool můžou zůstat viset).
- **Oprava:** viz R4. Hned v F0: spustit `after` odděleně na pozadí (detached, výsledek do souboru), hook počká
  max. ~20 s. Když se nestihne, napíše „kontrola běží, výsledek přijde s dalším příkazem“. Při dalším PostToolUse
  hook přiloží hotový report.
- **Ověření:** export frézky → hook do 25 s; další příkaz → plný report.

### B4. Hook spouští kontroly i po příkazu, který nic neexportoval
- **Kde:** `cc_hook.py` `post()` řádky 268–284: `since` = poslední běh hooku v této složce (nebo teď −120 s).
- **Důkaz:** `ls` v nové session spustil plný `after` na `frezka.step` z předchozího dne.
- **Oprava:** PreToolUse(Bash|PowerShell) uloží čas startu příkazu (podle `tool_use_id`). PostToolUse bere jen STEPy
  s mtime > start. STEPy změněné mimo Clauda (viewer, uživatel) řeší viewer sám.
- **Ověření:** `ls` → žádný report; build → report.

### B5. Jakákoli změna kódu pluginu zahodí všechny cache
- **Kde:** `viewer/cadtools/core.py` `_tools_version()` řádek 21 = nejnovější mtime ze všech `cadtools/*.py`;
  použito v `cache_path()` a v souboru párů kolizí.
- **Oprava:** verze po nástroji: hash zdroje modulu nástroje a jeho přímých importů z `cadtools`
  (např. kolize = `collide.py` + `core.py` + `std.THREAD`). Aktualizace knihovny dílů nesmí zahodit kolize.

### B6. Fingerprint dílu je v absolutních souřadnicích
- **Kde:** `collide.fingerprint()` řádek 100 (objem, plocha, těžiště, bbox).
- **Co:** změna `X_POS` posune 211 dílů portálu a všechny jejich páry se přepočítají, i když se vzájemně nehnuly.
- **Oprava:** R6 (klíč páru = tvar A, tvar B, relativní poloha).

### B7. `libscan` počítá kopie jednoho modelu jako různé modely
- **Kde:** `viewer/cadtools/libscan.py` `scan()`. Model = cesta k souboru.
- **Důkaz:** „same shape in 3 models“ pro `y_chz_hanger`, `g_beam`, `g_sens_x_flag` (frezka, bench_out/d2, d3, profilové kopie).
- **Oprava:** model = projekt (složka se skriptem / `model_key` bez `bench_out`, varianty `@` a sandbox kopie ignorovat).

### B8. Workery `collide` čtou každý celý STEP
- **Kde:** `collide._init()` řádek 90 → `core.load(step)` v každém procesu.
- **Oprava:** v F0 posílat workerům jen potřebné tvary (BREP bajty unikátních tvarů + transformace); v F1 je čtou
  z balíčku (R1).

### B9. `views` píše vždy do stejného souboru (podezření na „starý obrázek“)
- **Kde:** `viewer/cadtools/views.py` řádek ~88: `views/<model_key>/views.png` bez ohledu na verzi STEPu a `--highlight`.
- **Hypotéza:** stejná cesta PNG → Claude Code Read vrátí starý / deduplikovaný obsah (forma: „dvakrát vrátil starý
  obrázek“). Neověřeno.
- **Oprava:** název souboru s hashem (verze STEPu + argumenty), staré mazat. Ověřit reprodukcí.

### B10. `@cached_part` nepozná, že se změnil importovaný STEP (ověřeno)
- **Kde:** `viewer/cadtools/cache.py` `_key()`: klíč = zdroj funkce + argumenty + globální hodnoty; cesta k souboru je jen
  řetězec, obsah souboru v klíči není.
- **Důkaz (2026-11-30):** funkce s `@cached_part`, která dělá `cq.importers.importStep("zastavba.step")`; soubor přepsán
  z kostky 10 mm na 20 mm → druhý běh vrátil **starý objem 1000 mm³ místo 8000** (`hit: 1`). Firma pošle novou revizi
  zástavby a model tiše pracuje se starou.
- **Oprava:** během běhu cachované funkce zaznamenat soubory, které čte (obal `importStep` / `importBrep` / `open`), a do
  metadat cache uložit jejich mtime, velikost a hash; při zásahu cache je porovnat a při změně přestavět.
- **Ověření:** stejný test → druhý běh 8000 mm³ a `miss: 1`.

### B11. `retain` přepočítává všechny booleany při každé verzi STEPu (nalezeno měřením při F0)
- **Kde:** `viewer/cadtools/retain.py` `retain()`: u každého ložiska, kroužku a dílu na hřídeli `_near` (vzdálenosti)
  a `_blocked` (průniky posunutého dílu se sousedy); výsledek jen v `core.cached` podle verze souboru.
- **Důkaz (2026-11-30):** po B1 a B2 trvalo `after` na nezměněné frézce pořád 156–163 s; fáze změřené stopkami:
  načtení 7,7 s, digest 10,1, collide 10,1, motion 9,9, **retain 121,5 s**, libscan 3,7. Hypotéza z přílohy A
  („kontroly dohromady jednotky sekund“) byla mylná.
- **Oprava (hotovo):** výsledek každého dílu uložený podle klíče (druh, popisek, otisky vlastních těles, jména, role a
  otisky dílů do 1,1 mm od jeho obálky); přepočítá se jen díl, jehož okolí se změnilo. Otisky dílů se počítají jednou
  za proces (sdílí digest, collide, retain, attach).
- **Ověření:** `test_cycle_f0.py b11`; frézka beze změny `after` 156 → 35 s.

---

## 4. Drobné úpravy (ze session forma a z kódu)

| ID | Co | Kde | Návrh |
|---|---|---|---|
| U1 | `views`: falešné trojúhelníky při průhledné referenci; u 50+ dílů nečitelné popisky; chybí výběr dílů, legenda, řez | `cadtools/views.py` | volby `--only`, `--legend` (čísla místo jmen), `--section "Z=…"`; řazení hloubky po trojúhelnících pro průhledné díly. Nahradí to N5 `shots` |
| U2 | `parts.json`: `axis`, `range`, `with` mimo `"motion": {}` se tiše ignorují | `cadtools/motion.py` `specs()` ř. 80–96, `lint.py` | přijmout obě varianty (sloučit klíče vedle `motion` do specu) **a** varovat v lint / hooku |
| U3 | `expect("SVORKA_")` chytil i `SROUB_SVORKA_` | `core.find()` ř. 342 (přesně, jinak podřetězec) | `expect(..., match="prefix"\|"exact"\|"regex")`, výchozí pro jména končící `_` = prefix; v hlášení vypsat, co se chytilo |
| U4 | `/api/open` s Windows cestou (`\`) skončí chybou JSON | `server.py` ř. 1480 (`json.loads`), ř. 1756 | tolerantní čtení: při chybě zdvojit samostatná `\` a zkusit znovu; přijmout i `?path=`; v instrukci systému používat dopředná lomítka |
| U5 | `holes` vypisuje roviny, ale skill o tom mlčí; chybí rovnice roviny a rovinnost B-spline ploch | `cadtools/measure.py`, `skills/cad-tools/SKILL.md` | výstup `n`, `d`, odchylka od roviny; řádek do tabulky ve skillu |
| U6 | Velké návrhy: nejdřív koncepce, souhlas, pak detail | skill `cad-tools`, `design-rules.md` | pravidlo + Q1 (etapy s branami) |
| U7 | Těžké kontroly po exportu u velkých modelů | hook | řeší R4 (vrstvy), do té doby B3 |
| U8 | Kandidáti knihovny se hlásí opakovaně při každém exportu kopie | `libscan` | B7 |
| U9 | `prof.log` / výstupy CLI na Windows konzoli padají na Unicode | CLI výstupy | `sys.stdout.reconfigure(encoding="utf-8")` v `cad4ai.py` (hook to už dělá) |

---

## 5. Nové nástroje (session forma)

Všechny „průchodové“ nástroje (N1, N2, N3 a `access`) stojí na **jednom sweep/ray jádru** (BVH nad sítěmi tvarů
z R1, posun / rotace dílu, první zásah, vzdálenost). Postavit jednou (F4), ne čtyřikrát.

| ID | Nástroj | Co dělá | Poznámka |
|---|---|---|---|
| N1 | `cad4ai demold M.step` | každý díl posune po jeho ose pohybu z `parts.json` (1 / 5 / 20 / 80 mm), vypíše první náraz a pořadí rozebrání | zobecnění `access` ze šroubů na celé díly; v R5 se z něj stane „montáž jako postup“ |
| N2 | `cad4ai pull M.step PART` | paprsky z povrchu do kandidátních směrů → nejlepší směry vyjímání, zakryté plochy, úkos po oblastech, návrh dělicí roviny | nahradí ruční `vis.py`, `part_check*.py` |
| N3 | `cad4ai thick M.step PART [--ref DUTINA]` | tloušťka stěny: histogram, nejhorší místa, barevná mapa ve vieweru | ve formě by odhalila hlavní chybu (68 % v 9,5–10,5 mm) |
| N4 | knihovna `cadtools.mould` | poloprostory, konvexní kusy, `slab`; odsazená skořepina s náhradou, když OCC offset selže; dělení tělesa rovinami s automatickým posunem rovin ležících na plochách dílu (~0,5 mm, jinak tenká vrstva = falešný podkos) | psáno v session forma od nuly, hodiny práce |
| N5 | `cad4ai shots` | řezy + pohledy v jednom PNG, barvy podle dílů, obrys reference, rozpad podle os pohybu | nahradí U1 a ručně psané matplotlib renderery; základ pro R7 |
| N6 | `cad4ai iterate S.py --checks demold,collide,thick` | spustí skript v sandboxu, vrátí jen změny proti minulému běhu (lepší / horší) | po R4 = výchozí smyčka |
| N7 | knihovna dílů: zámkové C-svorky (Elesa MCR), kolíky ISO 8734 jako díl | `lib_*`, `strojtab` | z katalogu, status „unverified“ až do kontroly |
| N8 | `cad4ai map M` — **mapa sestavy**: hierarchický přehled na ~1–2k tokenů (jednotky / podsestavy s počty dílů, hmotností, rozměry, rozhraními mezi jednotkami, osami pohybu, počtem kupovaných dílů); `map JEDNOTKA` rozbalí jednu úroveň níž | z `subassembly`, prefixů, `motion.json` a kontaktního grafu (`attach.contacts`); nahradí dnešní plochý `summary`, který ukáže 40 prvních dílů z 1129 (16 z nich šrouby M8x35) |
| N9 | **dotazy na sestavu** (`cad4ai q M ...`): sousedé dílu do X mm, čím je držený a co drží, co leží v oblasti (kvádr / koule), co sdílí tvar (kolik instancí), díly s otvorem Ø…, cesta mezi dvěma díly přes kontakty, **dopad změny** („co všechno ovlivní díl X“: čtené parametry, sousedé na rozhraní, kontroly, které se musí přepočítat) | index nad kontaktním grafem a prostorovým stromem (BVH / R-tree) + obrácený index jmen, norem a otvorů; počítá PC po každém buildu jednou, odpověď v milisekundách; základ pro `where` (R3) a `impact` |

---

## 6. Architektura

### R1. Vlastní pracovní formát 3D souboru místo STEPu (F1)

**ROZHODNUTÍ uživatele (2026-11-30):** CAD4Ai bude mít **vlastní nativní formát** (jako .sldprt u SolidWorksu nebo .ipt
u Inventoru). STEP je jen výměnný formát:
- **Save a Save As pracují výhradně s nativním formátem** (rychlým souborem). Nezapisují STEP.
- **STEP vznikne jen tlačítkem Export** ve vieweru (menu Export už existuje, STEP tam přibude jako jedna z voleb vedle ostatních).
- Nástroje (`cad4ai ...`), hooky i viewer čtou nativní formát. STEP z jiných CAD programů se při otevření jednou převede
  na nativní formát (výsledek v cache) a dál se pracuje s ním.

**Co to mění (souvislosti, které je třeba projít):**
1. **Skripty:** `assy.export("x.step")` v modelových skriptech zapíše nativní soubor (patch v `~/.CAD4Ai/lib` při importu
   `cadtools`; zachytí `cq.Assembly.export` / `save`). Skript bez `cadtools` (čisté CadQuery) dál vyrobí STEP → hook ho
   po exportu jednou převede na nativní formát, aby fungovaly nástroje.
2. **Pokyny pro Clauda:** všude, kde dnes stojí „exportuj STEP“ (`skills/cad-tools/SKILL.md`, `cc_hook.py` `start`/`pre`,
   pokyny viewer / plugin, `/api/open` s cestou k `.step`), musí být nativní formát. Přesný výčet míst zjistit grepem
   na začátku F1.
3. **Hooky:** hledají změněné `.step` (`cc_hook.py` `_recent_steps`, B4), přepnout na nativní soubor (a STEP jen pro
   skripty bez knihovny).
4. **Viewer:** Open čte nativní formát (a STEP s převodem), Save / Save As zapisují nativní, Export nabízí STEP;
   `project.py` (uložení projektu, `viewer-state.json`) a historie verzí (`history/`) navázat na nový formát.
5. **Vedlejší soubory** (`parts.json`, `motion.json`, `explode.json`, `context.md`): nechat vedle souboru jako dnes,
   nebo je zabalit dovnitř? **Rozhodnuto: zůstanou vedle** (otázka 8).
6. **Varianty** `<name>@<label>.step` (přepínač ve vieweru): stejné pojmenování s příponou nativního formátu.
7. **Kupované díly z cizích STEPů** (`vendor`, McMaster V5): převod při importu, jeden převod, pak rychlé.

**Forma souboru (návrh, otevřeno):**
- **ROZHODNUTO (2026-11-30): formát je složka** `<model>.cad4ai/` (zápis změněného tvaru = jeden nový soubor, ostatní
  zůstanou; rychlé Save, Save As = kopie složky). Jednosouborový zip jako .sldprt se nedělá.
- **Pack and Go:** zvláštní funkce (tlačítko ve vieweru), když chcete model předat na **jiný PC jako upravitelnou verzi**.
  Zabalí vše, co k úpravě potřeba (viz „Pack and Go“ níže). Save a Save As zůstávají rychlé a nic z toho neobalují.
- Verze formátu v `manifest.json` od začátku; čtečka musí číst starší verze.

**Pack and Go (upravitelná verze pro jiný PC):**
- **Nezačíná se od nuly:** dnešní Save / Save As ve vieweru (`viewer/project.py`) už zapisuje celou složku
  `<model>-project/`: `model/` (STEP, parametrický skript a jeho lokální moduly, `parts.json` / `motion.json` /
  `explode.json`, `context.md`), `history/` (verze: skript + meta, bez STEPu), `notes/` (poznámky Claudovi se snímky),
  `viewer/` (kopie vieweru s knihovnami, běží offline a bez Clauda), `viewer-state.json` (kóty, pohledy, barvy, značky,
  skryté díly, řez, pozice kloubů, kamera), `Open model.bat`, `README.md`, test `test_project_portable.py`.
  **To je v podstatě Pack and Go.** Úprava: tahle funkce se přejmenuje na Pack and Go a přestane být „Save As“.
- **Co se změní s novým formátem:** do balíku patří nativní složka modelu (místo STEPu), STEP jen volitelně (zaškrtávátko
  „přidat STEP pro jiné CAD“); převod ze složky na kopii bez závislosti na této instalaci.
- **Ověřit, co jiný PC potřebuje, aby šlo model upravit** (skript se musí dát znovu spustit): Python + CadQuery
  (README to už říká), vlastní knihovní rodiny z `~/.CAD4Ai/library/families/` (zda je `project.py` balí, nezjištěno),
  uživatelské knihovny a `~/.CAD4Ai/lib` (cesta `sys.path`), případně verze pluginu (`plugin_version()` už existuje).
  Kdo nemá CadQuery, model prohlíží, měří a vyváží, ale nepřestaví.
- **Hotovo, když:** Pack and Go z modelu → zkopírovat na čistý PC → otevřít a změnit parametr → přestavba funguje
  (test podle `test_project_portable.py`).

**Obsah:**

- **Návrh obsahu** (původní popis, platí): při uložení se zapíše:
  - `shapes/<hash>.brep`: jen unikátní tvary (frézka 137); hash = obsah BREP (nebo klíč `@cached_part`);
  - `manifest.json`: instance (jméno, hash tvaru, transformace 4×4, barva, podsestava, typ, norma), deník (R2),
    původ (R3), verze;
  - `mesh/<hash>.bin`: síť pro viewer, jednou na tvar (stejný formát jako dnešní `packMesh`).
- **Kde se napojit:** `cq.Assembly.export` / `save` (monkeypatch v `~/.CAD4Ai/lib` při importu `cadtools`),
  `Builder` ve frézce, `parts.apply_colors`. Skripty bez cadtools → fallback na čtení STEP jako dnes.
- **Spotřebitelé:** `core.load()` čte manifest a tvary (cache tvarů v paměti podle hashe), `collide` workery dostanou
  hashe, viewer `/api/meshcache` po tvarech a `THREE.InstancedMesh` pro opakované tvary.
- **Diff mezi verzemi** = porovnání hashů a transformací (přesné; dnes fingerprint z objemu a těžiště).
- **STEP** se zapisuje **jen z tlačítka Export** (a při převodu skriptu bez knihovny). Žádný STEP po každém buildu:
  ušetří i 3,7 s exportu a 36 MB zápisu na build.
- **Rizika:** stabilita hashe BREP (zaokrouhlení, pořadí ploch): hash brát z klíče `@cached_part` nebo z kanonického
  zápisu. Velikost složky (137 tvarů, jednotky až desítky MB) a úklid starých hashů (`prune_cache`).
- **Hotovo, když:** načtení frézky pro nástroje < 5 s, změna upínky stáhne do vieweru 1 tvar.

**Nativní formát vs. STEP: srovnání (zapsáno 2026-11-30, ať se k tomu dá vrátit):**

Geometrie je stejně přesná. Nativní formát ukládá stejný přesný B-rep jako STEP (OCC BREP), jen jinak uspořádaný.
Nezískáme ani neztratíme přesnost, jde o rychlost a o to, co všechno soubor ví.

**Pracovní postup (potvrzeno uživatelem 2026-11-30):** nativní formát slouží k práci, úpravám a revizím, hlavně ve velkých
sestavách, kde musí být všechno rychlé. STEP se vyrobí **až ze hotové verze** tlačítkem Export (jednou, ne po každé
úpravě). Nevýhoda „STEP se musí exportovat zvlášť“ tedy nevadí; naopak z ní plyne požadavek: **Export STEP musí být
spolehlivý a stejně věrný jako dnešní STEP** (počet dílů, jména instancí, barvy, podsestavy, objemy). Test v F1: model
exportovaný ze starého zápisu a z nativní složky porovnat (díly, objemy, jména, barvy) na frézce a na formě.

*Lepší:*
1. **Rychlé čtení:** nic se nepřeparsovává (36 MB STEP se dnes čte po každém buildu v `after`, v každém workeru `collide`,
   na serveru i v prohlížeči). Tvary jsou uložené jednou (137 místo 1129 dílů).
2. **Rychlé ukládání:** změna jednoho dílu zapíše jeden tvar, ne celých 36 MB; odpadne 3,7 s exportu po každém buildu.
3. **Hotová síť pro viewer** uvnitř; viewer stáhne jen změněné tvary a opakované kreslí instancemi.
4. **Přesný diff a cache:** tvary mají otisk obsahu, takže se hned pozná, co se změnilo (dnes fingerprint z objemu a těžiště);
   cache párů kolizí podle tvaru a relativní polohy (R6).
5. **Nese význam:** deník návrhu (R2: co je kroužek, co drží co), původ dílu v kódu (R3), typy a normy. STEP nese jen tvar,
   jména a barvy, zbytek se hádá z regexů.
6. **Pod kontrolou plánu:** můžeme formát rozšiřovat (verze v manifestu), STEP nikdy.

*Horší (a čím to zmírnit):*
1. **Nikdo jiný ho nečte** (SolidWorks, Fusion, FreeCAD, výroba, zákazník). → tlačítko Export vyrobí STEP; Pack and Go
   volitelně přibalí STEP.
2. **Údržba je naše:** STEP je standard (ISO 10303) se spoustou nástrojů, náš formát udržujeme sami (migrace verzí,
   chyby čtečky). → verze formátu od prvního dne; uvnitř jen otevřené věci (BREP z OCC, `manifest.json`), takže se dá
   vždy vytáhnout.
3. **Riziko ztráty dat při chybě v zápisu** a horší dlouhodobá archivace než u STEPu. → STEP export při důležitých verzích,
   test načtení po zápisu, historie verzí (`history/`) zůstává.
4. **Dvě cesty kódu** (nativní + STEP pro skripty bez knihovny, cizí STEPy) po dobu přechodu = víc míst pro chybu.
   → jedna převodní funkce STEP → nativní; po přechodu zůstane STEP jen na vstupu a výstupu.
5. **Složka = víc souborů:** ruční kopírování snadno nechá část pozadu, cloudové synchronizace (OneDrive) zpomalují
   u mnoha malých souborů. → Pack and Go pro přenos; kontrola úplnosti při otevření.
6. **Nic mimo CAD4Ai ho nezobrazí** (náhled v Průzkumníku, prohlížeče 3D souborů). → případně přibalit náhledový obrázek
   do složky (`preview.png`).
7. **Stabilita otisků tvarů:** když zápis BREP není deterministický, tvar se tváří jako nový a cache nepomůže (otázka 2).

### R2. Deník návrhu: význam zachycený při stavbě (F3)
- **Návrh:** knihovní volání zapisují fakta do manifestu:
  ```
  place("DIN 471 20", …)   → {kind: circlip, std, axis, host: <díl pod ním>, needs: groove(strojtab.circlip(20))}
  bolt_joint("M6", grip=12) → {kind: joint, screw, clamps: [A, B], tapped_in: B, insert_dir: -Z, tool: hex 5}
  place("6204-2RS", …)     → {kind: bearing, inner_on: SHAFT, outer_in: HOUSING, type: deep groove, locate: ?}
  cut(shaft, "DIN 471 20", "groove") → {kind: feature, groove, on: SHAFT, at, for: circlip}
  ```
- **Kontroly ověřují tvrzení:** má kroužek drážku v hostiteli s `edge_min`? Sedí ložisko na průměru z tabulek? Je
  šroub v díře v každém dílu, který svírá? Odpadnou regexy `retain.CIRCLIP`, `attach.MOVING` a `core.FASTENER`
  (zůstanou jen jako fallback pro skripty bez knihovny).
- **Odvodí se samo:** `parts.json` typy a normy (Claude píše jen záměr: materiál, pohyb); `with` pohybových skupin
  (šroub patří k dílu, který svírá hlavou); držitel každého dílu pro `attach`.
- Tím se splní dřívější „funkční graf + účet DOF“ **bez ruční práce Clauda** (ruční tvrzení by Claude napsal
  i tam, kde drážka chybí).
- **Rozšíření (Q4):** funkční prvky `bearing_seat()`, `thread_end()`, `clamp_joint()` = geometrie z `strojtab` + zápis do deníku.
- **Hotovo, když:** frézka vygeneruje `parts.json` bez ruční práce (kromě motion / materiálů) a `retain` a `attach` jedou z deníku.

### R3. Původ dílu: díl → řádek kódu (F2)
- **Už existuje základ:** `viewer/related.py` hledá jméno dílu ve skriptu a jeho modulech a zpětným řezem (backward slice)
  najde parametry a řádky, které ho staví; používá ho viewer („Show related parameters“) a mapa skriptu v poznámkách pro
  Clauda. R3 na něm staví, nezačíná od nuly (zjištěno při rešerši 2026-11-30).
- **Návrh:** zpřesnit to zápisem při stavbě: `Builder.add`, `place`, `bolt_joint` a obal `cq.Assembly.add` zapíší soubor,
  řádek a funkci volajícího (`inspect.stack`, jen soubory modelu) a parametry, které díl četl (klíč `@cached_part` je už
  sbírá). `related.py` zůstane jako záloha pro skripty bez knihovny.
- `cad4ai where PART` → `frezka.py:254–271 strap_clamp()`, čtené parametry, sousedé, rozhraní.
- Viewer: klik na díl → „upravit“ pošle Claudovi přesné místo v kódu (navázat na `cad-annotate`).
- `context.md` mapa skriptu se generuje, nepíše ručně.
- **Hotovo, když:** úprava upínky stojí Clauda < 3k tokenů čtení.

### R4. Kontroly jako fronta podle ceny a rozsahu změny (F2; B3 předem v F0)
- **Rychlá vrstva (≤ 5–20 s, v hooku):** diff hashů, validita změněných tvarů, `expect()` na změněných dílech,
  kolize párů se změněným tvarem nebo polohou.
- **Pomalá vrstva (na pozadí, všechna jádra):** plné `attach`, `access`, `retain`, `motion`, `thick`, `demold`, FEM,
  DFM, `shots`, BOM. Výsledek se uloží (`~/.CAD4Ai/cache/jobs/<model>/<verze>.json`).
- **Doručení:** PostToolUse při dalším příkazu přiloží hotové výsledky („[CAD4Ai] na pozadí dokončeno: …“), viewer je
  ukáže v Checks. Claude nečeká a nic se neztratí.
- **Kde:** `cc_hook.py`, `cad4ai.py cmd_after`, server (fronta už existuje pro `JOBS`, ř. ~183).
- `iterate` (N6) = výstup rychlé vrstvy jako rozdíl proti minulému běhu.

### R5. Montáž jako spustitelný postup (F4)
- **Návrh:** skript deklaruje pořadí a směr nasazení:
  ```python
  with assemble("Z slide", from_="+Y"):    # díly v bloku se nasazují v tomto kroku tímto směrem
      …
  ```
  PC protáhne díly každého kroku po směru nasazení proti tomu, co už je smontované (sweep jádro).
- Jeden mechanismus místo `access` (šrouby), `retain` / `mount` (ložiska), N1 `demold` (formy).
- **Zadarmo:** rozložený pohled (`explode.json`), montážní návod, pořadí demontáže pro servis.
- Nesmontovatelné BF z frézky by spadlo už při stavbě.

### R6. Cache párů podle (tvar A, tvar B, relativní poloha) (F1)
- Klíč nezávislý na limitu (B1) i na absolutní poloze (B6).
- Posun osy přepočítá jen páry přes pohyblivé rozhraní. Krajní polohy os a pohyb ve vieweru jsou levné.
- 530 závitových záběrů = pár desítek typů (šroub × díra), počítají se jednou.

### R7. List kritických detailů (F4)
- Z deníku (R2) se vyrenderuje jeden PNG (N5 `shots`): řez osou každého kroužku, uložení ložiska, stavěcího šroubu,
  spojky a matice KM s popisky.
- Pravidlo „podívej se na to“ (design-rules 15) se vynutí: konec jednotky = prohlédnout list.
- Chyba z frézky „přečetl jsem čísla, ne tvar“ (drážka Ø11,5 na konci Ø11) by byla vidět na první pohled.

### R8. Benchmark, který měří chytrost, ne jen rychlost (F0 základ, roste s každou fází)
- `bench.py --cycle`: měřicí cyklus z `profile_cycle.py` (čas po fázích + tokeny souborů, které by Claude četl).
- **Zanesené chyby:** skript vloží do frézky známé chyby (kroužek na osazení, ložiska v tandemu, krátký stavěcí
  šroub, nesmontovatelné BF, šroub bez díry, chybné `with`, matice KM bez drážky pro MB) a měří záchyt.
  Dnes 0 ze 4 funkčních chyb původní frézky.
- Přidat druhý benchmark: forma (session KAREL AI TEST) pro N1–N4.

### R9. Cizí STEP jako zástavba / okolí, kolem kterého se konstruuje (F1 základ, F2–F3 zbytek)
**Situace:** firma pošle STEP (stroj, rám, zástavbový prostor) a kolem něj se navrhuje vlastní konstrukce.
**Jde to a nativní formát to usnadní:** cizí STEP se převede jednou a pak se s ním pracuje stejně rychle jako s vlastními
díly; protože se nemění, kontroly proti němu se počítají jen jednou.

*Co je dnes (zjištěno 2026-11-30):*
- skript může cizí STEP vložit přes `cq.importers.importStep` a přidat do sestavy; v exportu je jako těleso bez historie;
  Save As projektu (`project.py`) importovaný STEP přibalí (test `test_project_portable.py`);
- viewer umí jen jednu referenční síť `<model>.ref.stl` vedle modelu (STL, ne přesná geometrie, `app.js` ř. ~360);
- `cad4ai vendor V.step` vytáhne z cizího STEPu rozhraní (obálka, montážní plochy, vzory děr, hřídele);
- chybí: role „cizí / jen pro čtení“, převzetí nové revize, pojmenované reference na cizí geometrii; a **B10** (cache
  nepozná novou revizi souboru).

*Návrh:*
1. **Import zástavby:** `zastavba.step` se jednou převede do nativní podoby (tvary, jména, barvy, instance) s rolí
   `context` (jen pro čtení). Původní STEP zůstane a jeho hash se pamatuje. Velké soubory: převod na pozadí, ShapeFix
   (oprava geometrie z cizích CAD), volitelné zjednodušení (vynechat spojovací materiál, obálka) pro rychlé kontroly.
2. **Umístění:** `context("zastavba.step", at=..., name="ENV")` ve skriptu (nebo zápis v projektu); zástavba má vlastní
   rámec, ke kterému se vztahuje kostra (C4).
3. **Pojmenované reference na cizí geometrii (nejdůležitější):** `cad4ai iface ENV` (rozšířené `vendor`) najde montážní
   roviny, vzory děr, osy a uloží je jako pojmenované datumy (`ENV.MOUNT_PLANE_1`, `ENV.HOLES_A`). Skript se odkazuje na
   tyto datumy, ne na plochy podle čísla (C3). Kliknutí na plochu zástavby ve vieweru pošle Claudovi přesnou referenci
   (`cad-annotate` to umí už dnes pro načtený model).
4. **Nová revize od firmy:** opětovný import → diff mezi revizemi zástavby (co se posunulo, co přibylo, co zmizelo) →
   datumy se znovu najdou podle geometrie, posunuté nebo ztracené se nahlásí → `impact`: které naše díly to zasáhne
   (kolize, rozhraní). To je u zástavby nejčastější a nejdražší situace, dnes se neřeší vůbec.
5. **Kontroly:** naše díly proti zástavbě (kolize, minimální vůle, montážní prostor) ano; **páry uvnitř zástavby ne**
   (cizí STEPy mívají vlastní překryvy, nejsou náš problém). Díky R6 se páry s nezměněnou zástavbou počítají jednou.
6. **Viewer:** zástavba odlišeně (šedá / průhledná, zamčená), měřit a vybírat jde, upravovat ne. Mapa (N8) ji ukáže jako
   jednu jednotku „Zástavba (cizí)“ s rozhraními.
7. **Úprava zástavby:** když je potřeba díra nebo výřez v cizím dílu, Claude ji nemodeluje do cizí geometrie, ale vytvoří
   **seznam požadavků na změnu pro firmu** (ECR, C1) s místem a rozměrem; volitelně náhled úpravy jako záznam operace (C8).
8. **Export a Pack and Go:** volba „s zástavbou / bez ní“. Cizí data mohou být důvěrná: Pack and Go je ve výchozím stavu
   přibalí jen se souhlasem a označí v README, odkud jsou.

*Rizika:* převod velkých cizích STEPů (stovky MB) může trvat minuty a potřebovat hodně paměti, ověřit na skutečném
souboru; cizí geometrie bývá vadná (díry v plochách, překryvy), ShapeFix nemusí vše opravit; re-match datumů po nové
revizi je heuristika (posun i přejmenování dílu), proto vždy hlásit, co se nenašlo, nehádat.
*Hotovo, když:* zástavba (např. frézka jako cizí STEP) se načte jako kontext, naše díly se k ní odkazují přes datumy,
po náhradě STEPu posunutou revizí plugin vypíše posunuté datumy a dotčené naše díly.

---

## 7. Kvalita konstrukce a práce Clauda

| ID | Co | Návrh |
|---|---|---|
| Q1 | Etapy návrhu s branami | Zadání → Koncepce (schéma na plátně: dělicí roviny, svorky, silový tok; souhlas uživatele) → Layout (kostra) → Detail → Ověření → Dokumentace. Viewer ukazuje etapu a co chybí k postupu |
| Q2 | Kostra a rozhraní | díly se váží na body / osy kostry, ne na souřadnice jiného dílu; změna dílu se nešíří řetězově. Šablona `cad4ai new --assembly` (funkce na díl / jednotku) + kontrola v `lint` |
| Q3 | Recenzent | po etapě Detail nezávislý subagent (silný model, high effort) s checklistem z deníku R2 a `design-rules.md`; musí se podívat na R7 |
| Q4 | Funkční prvky | `bearing_seat`, `thread_end`, `clamp_joint`, `circlip_seat`… nad `strojtab` (geometrie + deník); chyby typu „drážka na osazení“ pak nejdou postavit |
| Q5 | Pravidla z chyb | každá chyba nalezená uživatelem → řádek v `design-rules.md` + zanesený případ v R8 |
| Q6 | Neověřená tvrzení | v `context.md` oddělovat „změřeno“ a „předpoklad“ (design-rules 14), hook varuje na „OK“ bez měření v poznámce |

---

## 8. Viewer a UI (původní UI poznámky uživatele + nálezy)

| ID | Co | Stav / poznámka |
|---|---|---|
| V1 | Tlačítko „sbalit vše“ ve stromu sestavy (záložky i podsestavy) | nové |
| V2 | Nápověda orientace vlevo dole u os XYZ → do Nastavení | nové |
| V3 | Tablet: dva prsty zoom, jeden prst rotace, dva prsty společně posun | `app.js` má ~14 míst s `touch` / `pointerType`: nejdřív ověřit, co už funguje |
| V4 | Tlačítko „kusovník“: pošle Claudovi příkaz na detailní BOM včetně odkazů na kupované díly | data z R2 (normy, kupované díly), výstup jako dokument / tabulka |
| V5 | McMaster-Carr (STEP kupovaných dílů) | prověřit podmínky použití a API; alternativa: vlastní katalog (`vendor`) |
| V6 | Knihovna obohacená o strojnické tabulky | z velké části hotovo (0.38–0.39, `strojtab`); zbývá N7 a funkční prvky Q4 |
| V7 | Načítání po tvarech a `InstancedMesh` | součást R1; dnes WASM parsuje celých 36 MB při každé změně |
| V9 | Save / Save As jen nativní formát; tlačítko Export (menu) vyrobí STEP; **Pack and Go** pro přenos na jiný PC | rozhodnuto 2026-11-30, součást R1 a F1; Export menu ve vieweru už existuje; Pack and Go z dnešního Save As projektu (`project.py`) |
| V8 | Výsledky pomalé vrstvy kontrol (R4) v okně Checks, mapa tloušťky (N3) a průchodů (N1/N2) na modelu | po R4 a N1–N3 |

---

## 9. Fáze (pořadí a měřítka)

### F0: opravy a měření (1–2 dny) — HOTOVO 2026-11-30 (větev `experiment/plan-vylepseni`)
- [x] R8 základ: `bench.py --cycle` (z `profile_cycle.py`, UTF-8 výstup) → `benchmark/cycle/cycle_results.jsonl`
- [x] B1 cache párů bez limitu v klíči (filtr podle přesné, nezaokrouhlené vzdálenosti)
- [x] B2 `apply_colors` po tvarech (62 → ~10,5 s; **cíl < 8 s nesplněn**, zbytek `thread_faces` a `addSubshape`)
- [x] B3 `after` na pozadí, doručení při dalším příkazu
- [x] B4 jen STEPy zapsané příkazem
- [x] B5 verze cache po nástroji
- [x] B7 libscan model = projekt
- [x] B9 `views` jedinečné jméno (hypotéza o starém obrázku neověřena, oprava neškodí)
- [x] B10 `@cached_part` hlídá obsah souborů, které funkce čte (importovaný STEP)
- [x] B11 `retain` po dílech s cache (nalezeno měřením)
- [x] U2, U3, U4, U5; U9 už v kódu bylo
- **Měřítko:** cyklus frézky z ~6 min na ≤ 90 s ✔ (68 s beze změny, 79 s upínka); hook nikdy timeout ✔ (čeká
  max. 25 s, pak pozadí); `pairs_reused` = vše při beze změny ✔ (3372/3372).

### F1: vlastní formát modelu (rozhodnuto 2026-11-30, viz R1)
Plán provedení: `docs/superpowers/plans/2026-11-30-native-format.md` (11 úkolů); R6, R9 a V7 přesunuty do F1b.
- [x] návrh formátu: přípona složky, verze, obsah a umístění vedlejších souborů
- [x] Pack and Go z nativní složky s volitelným STEPem, historií a použitými vlastními knihovními rodinami.
      `test_project_portable.py` ověřuje přestavbu s prázdným `CAD4AI_HOME` a načtení hlavní geometrie bez CadQuery.
- [x] R1 manifest + tvary + sítě; `core.load` z nativního formátu; B8
- [x] zápis ze skriptů (patch `cq.Assembly.export` / `save`); převod STEP → nativní pro skripty bez knihovny a cizí STEPy
- [x] viewer: nativní Open a Save, Pack and Go, Export do STEP, historie, obnovení verze a náhled parametrů (V9)
- [ ] věrnost Exportu STEP: porovnání se STEPem ze starého zápisu (díly, objemy, jména instancí, barvy, podsestavy) na frézce a formě
- [ ] R9 základ: import cizího STEPu jako zástavby (role `context`, jen pro čtení, převod jednou), kontroly bez párů uvnitř
      zástavby, odlišné zobrazení ve vieweru; ve F2–F3 pojmenované datumy (`iface`), diff revizí zástavby a `impact`
- [x] hooky a pokyny pro Clauda přepsat z „STEP“ na nativní formát (viz R1 bod 2 a 3)
- [ ] R6 cache párů podle relativní polohy
- [ ] V7 viewer po tvarech + instancování
- **Měřítko:** cyklus ≤ 15 s; změna upínky = 1 nový tvar; posun `X_POS` přepočítá jen páry přes rozhraní.

### F2: Claude čte málo, PC počítá na pozadí
- [ ] R3 původ dílů, `cad4ai where` (staví na `viewer/related.py`)
- [ ] R4 vrstvy kontrol a fronta; N6 `iterate`
- [ ] C1 skill `cad-change` (najdi → dopad → změň → ověř → zapiš) a C2 žebříček změn ve výstupu `impact` (sekce 13.4)
- [ ] N8 `map` a N9 dotazy na sestavu (`near`, `holds`, `region`, `same`, `path`, `impact`): jdou postavit **už nad STEPem**,
      data existují (kontakty, `parts.json`, `motion.json`), po F1 je index součástí nativní složky
- [ ] před stavbou N8 / N9 zjistit z `~/.CAD4Ai/cache/hook/log.jsonl` a přepisů session, **na co se Claude u sestav
      doopravdy ptá** a kolik volání nástrojů ho to stojí, a podle toho určit sadu dotazů
- **Měřítko:** úprava upínky < 3k tokenů čtení; Claude nikdy nečeká na pomalou vrstvu.

### F3: deník návrhu
- [ ] R2 deník z `place` / `cut` / `bolt_joint` / `strojtab`
- [ ] odvozené `parts.json`, `with`, držitelé; `retain` / `attach` z deníku
- [ ] Q4 první funkční prvky (`bearing_seat`, `circlip_seat`, `thread_end`)
- [ ] C3 stabilní odkazy (lint na selektory po booleanech, `doctor` hlásí „selektor chytá jiné hrany“), C4 šablona s kostrou
      a pojmenovanými rozhraními
- **Měřítko:** `parts.json` psaný Claudem < 1k tokenů; zanesené chyby (R8) ≥ 3/4.

### F4: montáž a průchody
- [ ] sweep/ray jádro → R5 montáž jako postup, N1 `demold`, N2 `pull`, `access` přepsat
- [ ] N5 `shots` → R7 list kritických detailů
- [ ] N3 `thick`
- [ ] C5 úrovně detailu (`DETAIL` jako standard, obálky jednotek pro vzdálené kontroly), C10 benchmark úprav
- **Měřítko:** zanesené chyby 4/4 z frézky; explode a montážní návod z postupu bez ruční práce.

### F5: formy, knihovna, proces
- [ ] N4 `cadtools.mould`, N7 díly (Elesa MCR, ISO 8734), benchmark forma
- [ ] Q1 etapy s branami, Q2 kostra a šablona, Q3 recenzent, Q5, Q6
- [ ] V1–V6
- [ ] C6 revize a vydání (A/B/C, zmrazení, STEP, kusovník, seznam změn), C7 konfigurace v jednom skriptu, C8 cizí geometrie
- [ ] později: C9 výkresy 2D
- **Měřítko:** forma znovu bez ručních skriptů (`vis.py`, `part_check*.py`, matplotlib renderery).

---

## 10. Rizika a otevřené otázky

1. **R1 kompatibilita:** skripty bez `cadtools` (čisté CadQuery) nativní formát nezapíšou → po jejich běhu se STEP
   jednou převede. Dokud převod a zápis nepokrývají všechno, ponechat dnešní čtení STEPu jako záložní cestu.
8. ~~Soubor, nebo složka?~~ **Rozhodnuto: složka** `<model>.cad4ai/`, přenos jinam přes Pack and Go.
   ~~Vedlejší soubory dovnitř, nebo vedle?~~ **Rozhodnuto (2026-11-30): zůstanou vedle** (`parts.json`, `motion.json`,
   `explode.json`, `context.md`), jako dnes; nástroje a viewer je čtou vedle modelu a dovnitř je dávat by znamenalo
   upravit všechna místa. Přestěhovat později jen když se objeví důvod. Pack and Go je do balíku přibalí.
9. **Jméno a přípona formátu** (např. `.cad4ai`): rozhodnout; kolize s názvem složky projektu a s `viewer-state.json`.
10. **Zpětná kompatibilita:** stávající modely a projekty (STEP + `*.parts.json`) se musí otevřít a jednorázově převést;
    verze formátu v souboru od prvního dne, ať se dá formát později rozšiřovat (deník R2, původ R3) bez rozbití.
11. **Co se ztratí vynecháním STEPu po buildu:** STEP byl zároveň „záloha po každé verzi“ a vstup pro jiné programy.
    Historii verzí (`history/`) a Export proto nechat funkční hned v F1, ne až později.
2. **Stabilita hashe tvaru:** BREP zápis nemusí být deterministický → hash brát z klíče `@cached_part`, jinak
   z kanonických vlastností (objem, plocha, bbox, počty ploch) a ověřit na benchmarku.
3. **R2 závisí na tom, že skripty používají knihovní volání.** Ruční `box()` + `cut()` deník nemají → lint navrhne
   knihovní volání (např. „válcová díra Ø4,2 = tap M5 → `bolt_joint`“).
4. **Windows a procesy:** `spawn` je drahý (import OCP v každém workeru) → pool držet teplý v serveru vieweru,
   ne v každém CLI volání. Tady má „teplý proces“ smysl, na rozdíl od buildu (2,5 s).
5. **Fronta na pozadí (R4):** výsledek pro starou verzi modelu nesmí přijít jako aktuální → každý report nese
   hash verze a hook ho přiloží, jen když verze sedí (jinak „zastaralé“).
6. **Tokeny vs. bezpečnost:** méně čtení (R3) nesmí znamenat, že Claude přehlédne souvislosti → `where` vrací
   i rozhraní a sousedy, recenzent (Q3) čte víc.
7. **Neověřeno:** B9 (příčina starého obrázku), stav tabletu (V3), podmínky McMaster (V5).

---

## 11. Deník

- **2026-11-30 (sekce 15 provedena):** cyklus beze změny 97,9 → 23,3 s, změna upínky 47,6 → 26,3 s; podrobně 15.5.
- **2026-11-30 (revize po F1):** profil stavby a kontrol frézky, nálezy a pořadí v sekci 15. Největší ceny: `apply_colors` 25 s ze 46 s stavby, přepočet obálek/objemů/ploch v `after` ~39 s z 95 s, i když je manifest už má.

- **2026-11-30 (jednobarevné šrouby):** závitová oblast šroubů a svorníků je jedna válcová plocha v barvě dílu.
  U částečného závitu ji od hladkého dříku odděluje jedna kruhová hrana. Hrana se zachovala v `.cad4ai`, v diváku
  i po exportu STEP. Na frézce se zjednodušilo 468 umístění šroubů a svorníků. Balík sítí klesl ze 133,16 na
  76,60 MiB, podklady pro barvení se zpracovaly za 9,5 s. Sestava prošla validitou, vykázala 0 kolizí a
  530 očekávaných závitových spojů.

- **2026-11-30 (měření F1 na frézce na žádost uživatele):** DETAIL 3, 1 129 těles, 133 unikátních tvarů,
  pracovní strom nad `6c3720a`. Testy běžely v samostatné kopii s vlastní cache.
  - `fidelity_router`: sestavení do STEP 44,4 s, do `.cad4ai` 31,5 s, zpětný export do STEP 9,4 s.
    Shodné názvy, cesty, barvy a instance. Největší relativní rozdíl objemu 6,60 × 10⁻¹⁴.
    Čtyři dvojice geometricky identických STEP produktů se sloučily. Porovnání na formě zůstává otevřené.
  - Geometrie přes `/api/meshcache`: první požadavek 17,7 s, opakovaný 1,9 s, odpověď 133,16 MiB.
    Všechny názvy a barvy se načetly, včetně 17 937 obarvených rozsahů stěn. Časy jsou za přípravu a přenos po localhostu.
    Nativní kopie z Plochy se v nové kartě Codexu zobrazila za 13,2 s od zahájení navigace.
  - Posun `WRENCH_ER20` o 60 mm přes Params: sestavení náhledu 24,4 s, uložení 0,37 s, nové načtení geometrie
    po uložení 4,8 s. Změnila se jen poloha klíče. Pět dalších hashů vzniklo opětovnou serializací z `@cached_part`
    na prvním teplém běhu. Rozdíly směrových hodnot byly nejvýše 1,11 × 10⁻¹⁶. Měřené vlastnosti zůstaly stejné.
  - Historie vrátila původní manifest i skript a poskytla geometrii uložené verze pro porovnání. Pack and Go s volitelným
    STEPem trval 56,6 s. Balík poskytl všech 1 129 dílů pod Pythonem `-S` a šel přestavět s čistým `CAD4AI_HOME`.
  - `bench.py --cycle`: první běh 369,6 s (sestavení 32,3, export 3,6, `after` 337,3). První opakování bez změny
    97,9 s (sestavení 25,9, export 1,3, `after` 72,0, 3 198 / 3 372 párů přepoužito, 5 tvarů přepsáno).
    Změna upínky 70 → 80 mm 47,6 s (sestavení 25,5, export 1,1, `after` 22,1, 3 356 / 3 372 párů přepoužito,
    právě 1 nový tvar). Ve všech třech případech 0 kolizí. Nativní data bez sítí 8,75 MB.
  - `bench.py --levels 3 --warm`: `summary` 68,5 s, `collide` 128,1 s, `verify` 2,7 s, `motion` 12,0 s,
    `section` 7,8 s, `mass` 11,0 s. Vše prošlo. 0 kolizí, 530 očekávaných závitových spojů a 10 kloubů.
  - Opraveny měřicí skripty, aby používaly `.cad4ai` a lokální revizi nástrojů. Sledování závislostí už nehlásí
    interní cache při vlastním `CAD4AI_HOME` jako závislost mimo projekt. Záznamy jsou pod `.CAD4Ai/f1-router-validation/`.

- **2026-11-30 (navázání v Codexu):** dokončeny úkoly 7–9 a ověření na malých modelech. Chromium vykreslil
  model s českými názvy a barvami. Ověřen posuv dílu v panelu Motion, nabídka Export a volba STEP v Pack and Go.
  Historie sdílí tvary, podporuje porovnání a obnovení včetně starších STEP verzí a přenáší se při přechodu na `.cad4ai`.
  Revize úkolů 5–9 našla a vedla k opravě výběru variant, průchodu parametrů, otevírání modelu z indexu skriptů
  a zachování zobrazení STEPů bez těles. Celá sada Python skončila 17/18 a testy JavaScriptu prošly. Stejný pád
  `test_motion.py` u osy `DVIRKA_SERVISNI` se potvrdil na výchozím commitu `6c3720a`.
  Pack and Go přenáší tvary odkazované přenesenými verzemi. Lokální úložiště zatím ponechává i tvary z odstraněných verzí.
  Podle R11 zůstává otevřené měření frézky a finální porovnání věrnosti na velkých sestavách.

- **2026-11-30 (F1 rozpracováno — KDE NAVÁZAT):**
  - **PRAVIDLO OD UŽIVATELE (R13): nejdřív rychle postavit PROTOTYP, testy a recenze až potom.** Pořadí: (1) dokončit úkol 7 (`native.pack`, `/api/meshcache`, `/api/stepcolors` pro složku), (2) úkol 8 (`app.js` ukáže nativní model), (3) ručně ověřit na malém demu v prohlížeči, že se model zobrazí, (4) úkol 9 (historie, Pack and Go, náhled; odstranit `CAD4AI_STEP=1` v `runner.py`), (5) až teď testy (`test_pack`, `test_server_native`, celá sada `viewer/test_*.py`), recenze úkolů 5+6 a 7–9 a závěrečná revize na Opusu. Implementéři bez TDD, jen ruční kontrola na malém modelu. Frézku neměřit (R11).
  - **Poznámka (nápad, mimo F1):** živé stavění modelu — skript by ukládal průběžně po krocích a prohlížeč by se po každém uložení překreslil; nativní formát to zlevňuje (přeuložení přeskočí nezměněné tvary), ale F1 to nedělá.
  - **NAVÁZÁNÍ (sezení ukončeno kvůli limitu):** přečíst ledger `.superpowers/sdd/2026-11-30-native-format/progress.md`
    (rozhodnutí R1–R12, odložené drobné nálezy pro závěrečnou revizi) a `git log`. Hotovo a zrecenzováno: úkoly
    1, 2, 3, 4, 10. **Úkoly 5+6** (nástroje, postranní soubory, hook) hotové a sloučené (9163f3e, testy
    `test_native_tools.py` 6/6 po sloučení), **recenze chybí** (rozsah 74690c4..024d115). **Úkol 7 jen část 1**
    (d1906e3: otevírání, seznam modelů, `current()`, varianty, hledání skriptu; recenze chybí, rozsah 467cce5..d1906e3
    bez PLAN.md). Zbývá z úkolu 7 (zpráva `task-7-report.md`, oddíl LEFT TO DO): `native.pack` (sRGB → lineární,
    cache `mesh/<h>-q<k>.bin`), `/api/meshcache` a `/api/stepcolors` pro složku, test `pack` — **bez toho prohlížeč
    nativní model nezobrazí**. **Dál:** (1) dokončit úkol 7; (2) recenze úkolů 5+6 a 7; (3) úkoly 8 (app.js, ověřit v prohlížeči na malém demu),
    9 (historie, Pack and Go, náhled; odstranit dočasné `CAD4AI_STEP=1` v `runner.py` — R8), 11 (celá sada
    `viewer/test_*.py`, bez frézky — R11); (5) závěrečná revize celé větve na Opusu. Frézka a `bench.py --cycle`
    se neměří (rozhodnutí uživatele), zůstávají otevřené.
  - **Rozhodnutí uživatele:** přechod na nativní formát **najednou (varianta A)**, ne postupně; návrh schválen;
    provedení **s agenty na úkoly** (skill `superpowers:subagent-driven-development`: implementér + recenzent na každý
    úkol, na konci revize celé větve na nejsilnějším modelu). R6, R9 a V7 přesunuty do **F1b**.
  - **Dokumenty (commitnuté na větvi `experiment/plan-vylepseni`):** návrh
    `docs/superpowers/specs/2026-11-30-native-format-design.md` (e70e94c), plán 11 úkolů
    `docs/superpowers/plans/2026-11-30-native-format.md` (d3a03e3).
  - **Záznam postupu (ledger):** `.superpowers/sdd/2026-11-30-native-format/progress.md` (lokální, git ho ignoruje přes
    `.git/info/exclude`); tamtéž zadání úkolů `task-N-brief.md` a zprávy `task-N-report.md`. Při navázání: přečíst
    ledger, `git log`, a pokračovat prvním úkolem bez řádku `Task N: complete`.
  - **Stav:** navázáno 2026-11-30 (stash vybalen). Hotovo a zrecenzováno: **úkol 1** (dfd0d62, `native.save` /
    `native.load`), **úkol 2** (2795848, převod STEP → nativní složka v cache, `core.load` čte nativně), **úkol 3**
    (5a89d33 + oprava c3163d0: export `.step` ve skriptu s cadtools zapíše `.cad4ai`, sandbox nikdy nesáhne na
    skutečný model, `expect` bral starý `.step` → opraveno), **úkol 4** (73d85cd + oprava 903ec62: `to_assembly`,
    `write_step` ze složky, `cad4ai export` / `convert`; `convert` už nesmaže existující model bez `--force`,
    víc kořenů sestavy drží cesty), **úkol 10** (f361cef, cd5e49d, 74690c4: systémový text, skilly, README,
    CHANGELOG 0.40.0, hlídání modelů v `register.tsx`, skripty skillů čtou `.cad4ai`). Běží: úkol 7 (server) a
    úkoly 5+6 (nástroje + hook, ve worktree `f1-task56`). Aktuální stav vždy v ledgeru.
  - **Zrychlení (rozhodnutí uživatele):** celá sada testů jen jednou na konci (úkol 11); **žádné běhy frézky**
    (R11) — jen malé modely; měření frézky a `bench.py --cycle` zůstávají otevřené na později. Úkol 10 běžel
    souběžně ve worktree, úkoly 5+6 sloučeny do jedné dávky a běží souběžně s úkolem 7.
  - **Věrnost exportu (úkol 4, jediný běh frézky před R11):** STEP z nativní složky vs. STEP cestou 0.39 —
    největší rozdíl objemu 6,6e-14 (relativně), jména/cesty/barvy shodné; 138 → 134 produktů, protože 4 dvojice
    shodných dílů motoru se sloučí podle obsahu (R12: přijato, sdílení jen přibude). Export frézky do STEP 8,4 s.
  - **Naměřeno (frézka, 1129 dílů):** nativní uložení 3,7 s poprvé / 1,0 s při přeuložení (STEP export 4,0 s);
    načtení 1,2 s (STEP 7,0 s); první převod STEP 10,2 s (dnes 7,15 s), převedený z cache 1,0 s; jména, vlastníci,
    cesty, materiály i barvy 1091/1091 shodné.
  - **Rozhodnutí při provedení:** R4 barvy v manifestu jsou sRGB tak, jak je uživatel píše do `cq.Color` (prohlížeč
    a `stepcolors` chtějí lineární → převádí úkol 7). R5 složka cache `native/<klíč modelu>-<sha>/`, nová verze STEPu
    nahradí starší převod. Známé: díly se skořepinou dostanou při každém sestavení nový hash (jen ztráta
    deduplikace, správnost ne); 12 dílů frézky se liší od čtení STEPu o ≤ 0,18 mm³ (ztráta je ve STEPu) → test
    věrnosti v úkolu 4 potřebuje toleranci.
  - **Ověřeno před plánem (pokusy):** `toCAF` (XCAF dokument CadQuery) padá v OCP při čtení jmen → formát se zapisuje
    průchodem stromu `cq.Assembly`; jména dílů vycházejí stejně jako ze STEPu, uzel s vlastním tvarem i potomky dává
    `<jméno>_part`; dnešní čtení STEPu dává podsestavám čísla místo jmen (nativní formát nese skutečná jména).
    Měření nativní složky na frézce: načtení 6,9 → 1,4 s, 36 → 7,6 MB, otisky dílů 9,8 s → zdarma.
  - **Rozhodnutí při kontrole plánu:** R1 přesměrování exportu STEP → `.cad4ai` platí při volání a jen mimo složku
    `viewer/` pluginu (testy a nástroje dál píšou skutečný STEP); `CAD4AI_STEP=1` ho vypne. R2 barvy v testech
    s tolerancí 1e-6. Modely: úkoly 1, 2, 7 Opus, ostatní Sonnet, recenzenti Sonnet, závěrečná revize Opus.

- **2026-11-30 (F0 hotová, větev `experiment/plan-vylepseni`):** cyklus frézky (DETAIL 3, 1129 dílů) změřen
  `bench.py --cycle`:

  | běh | build | z toho barvy | `after` | `collide` | cyklus (build + after) | před F0 |
  |---|---|---|---|---|---|---|
  | beze změny | 33,6 s | 10,5 s | 34,7 s (3372/3372 párů přepoužito) | 18,0 s | **68 s** | ~340 s |
  | upínka +10 mm | 33,9 s | 10,5 s | 45,5 s (3356/3372) | 17,1 s | **79 s** | ~330 s |
  | studený (nové verze kódu, nic v cache) | 34,9 s | 10,7 s | 324,5 s | 36,8 s | 359 s | 390 s |

  Studený běh (první kontrola modelu nebo po změně kódu kontrol) zůstává ~5 min, ale díky B3 Clauda neblokuje: hook
  čeká 25 s a výsledek přijde s dalším příkazem. Barvy STEPu po B2 ověřené jako shodné se starým kódem (4053 barevných
  záznamů, stejný histogram, stejné barvy 1091 dílů podle `stepcolors`).
  **Zjištění:** hypotéza z přílohy A, že kontroly po kolizích stojí „jednotky sekund“, neplatila. `retain` (0.39.0)
  bral 121 s z 163 s → B11. Pravidlo pro příště: měřit fáze stopkami (`after_phases`), ne odhadovat z cProfile
  (na Pythonu 3.13 dával cProfile nesmyslné kumulativní časy).
  **Co zůstává z F0:** B2 je ~10,5 s místo < 8 s (další krok: výška závitového kroužku z UV mezí místo plochy, nebo
  barvy zapisovat při `place()` v R2); `test_motion.py` padá na ose `DVIRKA_SERVISNI` už na výchozím commitu
  (nesouvisí s F0, neřešeno). Nový PreToolUse hook před každým Bash příkazem stojí ~0,1 s (start Pythonu).
  Testy: `viewer/test_cycle_f0.py` (13 testů, každý nejdřív padal); stávající sada beze změny (kromě `test_motion`).

- **2026-11-30 (rozhodnutí uživatele):** CAD4Ai dostane vlastní nativní formát 3D souboru (jako .sldprt / .ipt).
  Save a Save As pracují jen s ním (rychlý soubor); STEP vznikne jen tlačítkem Export. Zapsáno v R1 a F1.
  Doplnění téhož dne: formát bude **složka** (ne jednosouborový zip) a pro předání na jiný PC vznikne funkce
  **Pack and Go**, která vychází z dnešního Save As projektu (`viewer/project.py`). Vedlejší soubory (`parts.json`,
  `motion.json`, `explode.json`, `context.md`) zůstanou vedle složky modelu. Proč to nepadlo
  dřív: plugin byl od začátku postavený na STEPu; signál (43–55 s u 1080 dílů v `bench_results.csv` z 0.36.0) v repu byl,
  ale nikdo z něj nevyvodil závěr; změřeno až dnes. Pravidlo pro příště: u velkých sestav hned zkontrolovat, jestli nebrzdí
  formát nebo architektura, a říct to.
- **2026-11-30 (cizí STEP jako zástavba):** R9. Konstruovat kolem STEPu od firmy jde; nativní formát ho převede jednou
  a kontroly proti němu se počítají jen jednou. Klíčové jsou pojmenované datumy na cizí geometrii a převzetí nové revize
  od firmy s hlášením, co se posunulo. Při ověřování nalezena chyba B10: `@cached_part` nepozná změněný importovaný STEP.
- **2026-11-30 (rešerše cyklu modelování):** sekce 13. Většina práce konstruktéra je úprava a revize, ne první
  stavba. Pro Clauda z toho plyne: změna jako objekt s dopadem a záznamem (C1), žebříček změn (C2), stabilní odkazy
  místo selektorů po booleanech (C3), kostra s rozhraními (C4), úrovně detailu (C5), revize (C6). Zjištěno, že díl →
  parametry a řádky už umí `viewer/related.py` (R3 na něm staví) a nečekané změny hlídá `guard.py`.
- **2026-11-30 (závěr k formátu a Claudovi):** Claude nikdy nečetl STEP jako text (hook to zakazuje) a modeluje skriptem,
  takže formát souboru není kanál, kterým s ním model komunikuje. Pravdivý model: **skript = zdrojový kód** (jediný
  pravdivý zdroj, Claude upravuje jen ten), **nativní složka = přeložený výsledek** (rychlý, nese význam a otisky),
  **STEP = export**. Claude nativní složku nikdy nečte ani neupravuje přímo, jen přes `cad4ai` nástroje, které vrací
  krátké odpovědi. Největší přínos pro práci s Claudem tedy nepřinese samotný formát, ale R3 (`where`), R4 / N6 (rozdíly
  a fronta kontrol) a R2 (deník významu); formát je jejich rychlý a čistý základ.
- **2026-11-30:** vznik plánu. Měření frézky (sekce 1), chyby B1–B9, návrhy R1–R8.
  Opraveno proti dřívějším návrhům: `@cached_part` existuje; teplý daemon pro build se nevyplatí; inkrementální
  kolize existují, ale nefungují (B1); funkční graf generovat z deníku (R2), ne ručně.

## 12. Další nápady z prvních návrhů (zatím mimo fáze, prověřit až bude měření)

- **Paralelní přestavba nezávislých dílů** (multiprocessing při velké změně, např. kostry). Nejdřív změřit, kolik z 7 s
  stavby je paralelizovatelné; po B2 už build skoro nemá co zrychlit.
- **Varianty sdílejí cache:** `frezka@packa-A` / `@packa-B` počítají společný zbytek sestavy jednou (přirozeně
  vyplyne z R1 + R6).
- **Dotazová služba místo vlastních skriptů:** řez, vzdálenost, tloušťka v oblasti („Z>200“) jedním příkazem; spíš
  rozšíření `section` / `dist` / `thick` než nová služba.
- **Sledování parametrů:** `@cached_part` už sbírá, které globální hodnoty díl čte; zpřístupnit to R3 (`where`) a
  Parameters tabu ve vieweru (změna `HANDLE_R` zneplatní jen packu). Ověřit, že Parameters tab tohle už nedělá.
- **Hash sdílených helperů:** klíč `@cached_part` už rekurzivně bere zdroj volaných funkcí modulu; ověřit, že se
  zneplatní i při změně funkce v `cadtools` (verze pluginu v klíči).
- **Pořadí priorit z formy:** nejcennější N1–N3 (`demold`, `pull`, `thick`): šetří práci pokaždé, nejen u forem.
- **Omezit:** silný kandidát na odebrání není; jen těžké kontroly po exportu u velkých modelů volitelné / s limitem
  velikosti (řeší R4).
- **Poznámka k `dfm --process mould`:** dnes hledá jen plochy bez úkosu vůči jednomu směru (`--up`); neřeší
  nezakrytí z více směrů ani dělení na díly (to dělá N2).

## 13. Cyklus modelování a úprav (rešerše 2026-11-30) a jak ho naučit Clauda

Cíl: Claude má rozumět **celému životu modelu**, ne jen první stavbě. V praxi zabere většinu času **úprava a revize**:
změna požadavku, oprava po kontrole, záměna kupovaného dílu, varianta. Zdroje jsou na konci sekce; kde jde o můj
úsudek, je to napsané.

### 13.1 Cyklus, jak ho dělá konstruktér
1. **Zadání:** požadavky, omezení, rozhraní na okolí, normy, výroba, počet kusů.
2. **Koncepce:** varianty principu, schéma, silový tok, hlavní rozměry; výběr varianty.
3. **Layout / kostra (top-down):** hlavní náčrt nebo kostra s osami, rovinami, obálkami a rozhraními; jeden rozměr kostry
   řídí mnoho dílů (Onshape: layout sketch jako „driver“ sestavy).
4. **Detail:** díly z prvků (díra jako prvek díry, ne nakreslený kruh, protože prvek nese záměr; Autodesk), kupované
   díly z katalogu, spoje.
5. **Ověření:** kolize, funkce (co drží co, montáž), pevnost, vyrobitelnost.
6. **Dokumentace:** výkresy, kusovník, montážní návod.
7. **Vydání:** revize A, zmrazení, export pro výrobu.
8. **Změny (smyčka, kde se tráví nejvíc času):** požadavek na změnu (ECR) → **posouzení dopadu** (které díly, sestavy,
   výkresy a kusovníky to zasáhne) → schválená změna (ECO) → provedení → ověření → nová revize se záznamem, co a proč
   (Autodesk, PTC, Oracle). Dopad se hledá přes „where-used“: kde všude je díl použitý.
9. **Znovupoužití:** konfigurace a rodiny dílů (Onshape configurations, Inventor iParts), knihovna, odvozené varianty.

### 13.2 Co z praxe platí i pro kódové CAD (a tedy pro Clauda)
- **Odkazy jsou důležitější než prvky.** Model drží pohromadě tím, na co se prvky odkazují. Odkaz na původní náčrt
  nebo rovinu je stabilní, odkaz na hranu vzniklou z předchozí operace se při změně ztratí (Onshape).
- **Problém pojmenování topologie (topological naming).** Po změně parametru se plochy a hrany přečíslují a odkaz
  „Face12“ ukazuje jinam nebo nikam. Není to jen problém FreeCADu; obecně se nedá vyřešit algoritmem, proto se doporučují
  **explicitní referenční geometrie** (datumy, roviny, osy) (FreeCAD wiki, článek ČVUT o build123d, Springer).
  **V CadQuery** je to totéž: řetězce selektorů jako `.faces(">Z").edges("|X")` na tělese po booleovských operacích
  se po změně rozměru chytí jiné hrany (můj úsudek z praxe: to je zdroj chyb „fillet selhal“, „zkosení přidalo
  materiál“ z frézky).
- **Prvek se smí odkazovat jen na dřívější prvky** (Autodesk). Ve skriptu: pořadí funkcí a výpočtů = strom prvků.
- **Hledání chyby vrácením stromu** (rollback, Autodesk „Design Doctor“) = náš `cad4ai doctor` (bisekce).
- **Velké sestavy:** podsestavy, odlehčené načítání (lightweight), zjednodušené reprezentace bez detailů (závity,
  zaoblení, vzory), SpeedPak (obálka sestavy se zachovanými odkazy) (SOLIDWORKS help a blog, GoEngineer, Visiativ).
- **Historie vs. přímé úpravy:** historický model se dobře mění parametry, ale importovaná geometrie (cizí STEP) nemá
  historii; tam pomáhá přímá úprava ploch. Hybrid je běžný (Siemens Solid Edge, engineering.com; zdroje jsou převážně
  od výrobce).
- **Agenti pro CAD (2025–2026):** úspěšné postupy jsou smyčky „spusť → ověř geometrii / obraz / FEM → oprav kód“
  (CADSmith, FEA zpětná vazba, CADDesigner). **IterCAD** (06/2026) bere generování i úpravy jako jednu vícekolovou
  smyčku a má zvláštní sadu úloh na lokální úpravy (IterCAD-Edit). Úpravy existujícího modelu jsou zatím málo
  zkoumané (výsledky čísel z preprintů jsem neověřoval).

### 13.3 Co CAD4Ai má pro každou fázi a co chybí
| Fáze | Má | Chybí |
|---|---|---|
| 1 Zadání | skill `cad-sketch` (brief), plátno `cad-canvas` | strukturované požadavky, ze kterých vzniknou `expect()` |
| 2 Koncepce | plátno, varianty `@` | brána „schváleno“ (Q1) |
| 3 Kostra | parametry, frézka má vlastní rámce `GL/YL/ZL` | standard kostry a rozhraní (Q2), lint na odkazy mimo kostru |
| 4 Detail | knihovna `place/cut/bolt_joint`, `strojtab`, `@cached_part`, `lint`, `doctor` | deník významu (R2), funkční prvky (Q4) |
| 5 Ověření | `expect`, `collide`, `attach`, `access`, `retain`, `stack`, `fem`, `dfm`, `views` | rychlost (F0–F2), montáž jako postup (R5), list detailů (R7) |
| 6 Dokumentace | `explode`, `motion`, Export | **výkresy (2D)**, kusovník (V4) |
| 7 Vydání | historie verzí (`~/.CAD4Ai/history`, obnova), Save As projektu | **revize A/B/C s popisem**, zmrazení, balík k vydání |
| 8 Změny | poznámky z vieweru (`cad-annotate`, `locate.py`), `related.py` (díl → parametry a řádky), `guard` (nečekané změny), `diff`, Parameters tab s náhledem | **postup změny** (13.4), **dopad změny** (N9 `impact`), where-used napříč modely, záznam „co a proč“ |
| 9 Znovupoužití | varianty `@`, `variants`, rozmítání parametrů ve vieweru, vlastní knihovní rodiny, `find` (index skriptů) | konfigurace jako tabulka v jednom skriptu |

### 13.4 Návrh: jak to implementovat, aby tomu Claude rozuměl

**C1. Změna jako objekt, ne jako věta v chatu (skill `cad-change`).**
Každý požadavek na úpravu (z chatu nebo poznámky vieweru) projde stejným postupem a zanechá záznam:
1. **Najdi:** díl a místo v kódu (`where` / `related.py`, u poznámek `locate.py`).
2. **Dopad:** `cad4ai impact PART|PARAM` (N9): sousedé na rozhraní, parametry sdílené s jinými díly, kolik instancí
   tvaru, jiné modely se stejnou rodinou nebo modulem (where-used), které kontroly se musí přepočítat.
3. **Nejnižší příčka změny** (C2) a krátký plán; u změny rozhraní nebo kostry se zeptat uživatele.
4. **Proveď** a **ověř stejnou kontrolou**, která definuje cíl (každá změna dostane `expect()` řádek = přijímací
   podmínka), plus rychlá vrstva (R4) a `guard` (nic jiného se nezměnilo).
5. **Zapiš:** krátký záznam změny (co, proč, dotčené díly, výsledek kontrol) do historie verze a do `context.md`
   (sekce „Změny“); viewer ukáže porovnání verzí.

**C2. Žebříček změn (nejdřív nejnižší příčka).**
1. hodnota parametru → 2. vztah mezi parametry (vzorec) → 3. prvek v jednom dílu → 4. rozhraní / kostra (víc dílů)
→ 5. přestavba struktury.
`impact` řekne, kterou příčku změna potřebuje. Claude ji uvede v odpovědi („změna příčky 3, dotkne se 1 dílu a
4 šroubů“). Brání to tomu, aby drobná úprava přerostla v přepsání půlky skriptu.

**C3. Stabilní odkazy v kódu (náš „topological naming“).**
- Prvky polohovat z parametrů a z bodů / os kostry, ne ze selektorů na tělese po booleovských operacích.
- Selektory jen na čerstvém tělese téhož prvku; mezi díly a přes booleany jen pojmenované reference (CadQuery `tag()`,
  pojmenované pracovní roviny, body kostry).
- `lint`: varovat na řetězec selektorů po `cut` / `union` / `fillet`, na odkaz na plochu jiného dílu, na fillet bez
  omezení oblasti (už částečně hlídá „fillet without selector“).
- `doctor` už umí bisekci selhávajícího řádku; doplnit hlášení „selektor teď chytá jiné hrany než minule“ (porovnat
  počet a polohu vybraných hran mezi verzemi).

**C4. Kostra a rozhraní jako standard (rozšíření Q2).**
Šablona sestavy: `# --- Parameters ---` → **kostra** (rámce, osy, body rozhraní jako pojmenované objekty) → jednotky
(funkce) → díly → spoje → `expect()`. Rozhraní mezi jednotkami mají jména (`IF_TABLE_CLAMP`) a díly se na ně
odkazují. `impact` pak u změny rozhraní ví, které jednotky zasáhne.

**C5. Úrovně detailu pro práci ve velkých sestavách (obdoba lightweight / SpeedPak).**
- Standardní parametr `DETAIL` (frézka ho už má: 1 bez spojovacího materiálu, 2 + šrouby, 3 vše) pro všechny sestavy.
- **Obálka jednotky:** zjednodušený tvar (bbox nebo konvexní obal, bez závitů a malých prvků) pro rychlé kontroly
  vzdálených jednotek; plné tvary jen u jednotky, na které se pracuje a jejích sousedů.
- Claude pracuje na úrovni jednotky (mapa N8), detail rozbaluje, jen když je potřeba.

**C6. Revize a vydání.**
Vydání = tlačítko / příkaz: zmrazí verzi, přiřadí písmeno revize (A, B, C), vyexportuje STEP, uloží výsledky kontrol a
kusovník a vytvoří seznam změn od minulé revize (z diffů a záznamů C1). Mezi revizemi se dá porovnat geometrie (digest
diff) i záznamy změn.

**C7. Konfigurace v jednom skriptu.**
`CONFIGS = {"A-light": {"WALL": 2}, "B-ribbed": {"RIBS": 4}}` ve skriptu; plugin postaví všechny jako varianty `@`
(dnešní přepínač ve vieweru) a `variants` je porovná. Odpovídá konfiguracím / iParts a šetří kopírování skriptů.

**C8. Cizí geometrie (STEP od dodavatele).**
Nemá historii. Brát ji jako referenční těleso (`vendor` dává rozhraní) a úpravy na ní zapisovat do skriptu jako
operace (odebrat kapsu, přidat díru), aby byly opakovatelné. Přímé úpravy ploch bez záznamu nedělat.

**C9. Výkresy (2D) jako chybějící článek dokumentace.**
Pohledy a řezy z OCC (skryté hrany, HLR) do SVG / DXF, kóty z parametrů a z deníku (otvory, závity, uložení); začít
výrobním výkresem jednoho dílu. Velký kus práce, zařadit až po F4.

**C10. Benchmark úprav (obdoba IterCAD-Edit).**
Sada úloh na frézce a formě, které simulují reálné změny: upínka delší, HGR20 → HGR25, ložisko 6204 → 6205, posun
osy, jiný motor, tlustší stěna formy. Měří se: čas, tokeny, splnění přijímací podmínky, **nechtěné změny** (`guard`)
a počet kol oprav. Patří do R8.

### 13.5 Kam to patří ve fázích
- **F2:** C1 (skill `cad-change` v minimální podobě: najdi → dopad → změň → ověř → zapiš), C2 (žebříček, výstup `impact`).
- **F3:** C3 (lint a doctor pro stabilní odkazy), C4 (šablona s kostrou a rozhraními).
- **F4:** C5 (úrovně detailu a obálky jednotek), C10 (benchmark úprav, roste s každou fází).
- **F5:** C6 (revize a vydání), C7 (konfigurace v jednom skriptu), C8 (cizí geometrie).
- **Později:** C9 (výkresy).

### 13.6 Zdroje rešerše
- Změny a dopad: [Autodesk, engineering change management process](https://www.autodesk.com/blogs/design-and-manufacturing/engineering-change-management-process/),
  [Autodesk, guide](https://www.autodesk.com/blogs/design-and-manufacturing/engineering-change-management-guide/),
  [PTC, What is an ECO](https://www.ptc.com/en/blogs/plm/what-is-an-engineering-change-order),
  [Oracle JD Edwards, ECM](https://docs.oracle.com/en/applications/jd-edwards/supply-chain-manufacturing/9.2/eoapd/understanding-engineering-change-management.html),
  [SOLIDWORKS, ECM best practices](https://www.solidworks.com/solution/engineering-change-management-best-practices-tools)
- Záměr a odkazy: [Onshape, Iron clad dos and don'ts](https://www.onshape.com/cad-blog/the-iron-clad-dos-and-donts-for-parametric-modeling),
  [Onshape, flexible parametric models](https://www.onshape.com/en/blog/build-flexible-parametric-cad-models-adapt-change),
  [Onshape, configurations](https://www.onshape.com/en/blog/flexible-parametric-design-part-studio-configurations),
  [Autodesk University, Reliable modelling techniques (Inventor)](https://www.autodesk.com/autodesk-university/article/Reliable-Modelling-Techniques-Complex-Part-Design-Inventor)
- Pojmenování topologie: [FreeCAD wiki](https://wiki.freecad.org/Topological_naming_problem/en),
  [ČVUT, build123d a referenční geometrie (ECMR 2025)](https://comrob.fel.cvut.cz/papers/ecmr25cad.pdf),
  [Springer, teorie](https://link.springer.com/content/pdf/10.1007/978-0-387-35187-2_34.pdf)
- Velké sestavy: [SOLIDWORKS help, simplified representations](https://help.solidworks.com/2023/English/SolidWorks/Sldworks/t_simplified_representations_assemblies.htm),
  [SOLIDWORKS blog, large assembly tips](https://blogs.solidworks.com/tech/2017/04/large-assembly-tips-tricks.html),
  [GoEngineer, 7 ways](https://www.goengineer.com/blog/7-ways-improve-solidworks-large-assembly-drawing-performance),
  [Visiativ, Large Assembly Guide 2025](https://visiativ.co.uk/wp-content/uploads/2025/12/Visiativ-SolidWorks-Large-Assembly-Guide-2025.pdf)
- Historie vs. přímé úpravy: [Siemens Solid Edge](https://solidedge.siemens.com/pl/resource/%25resource-type%25/when-to-use-history-based-direct-and-synchronous-modeling),
  [engineering.com](https://www.engineering.com/?p=51169)
- Agenti pro CAD: [IterCAD (arXiv 2606.13368)](https://arxiv.org/html/2606.13368),
  [CADSmith (arXiv 2603.26512)](https://arxiv.org/abs/2603.26512),
  [FEA jako zpětná vazba (arXiv 2605.17448)](https://arxiv.org/pdf/2605.17448),
  [CADDesigner (arXiv 2508.01031)](https://arxiv.org/html/2508.01031v6)

## 15. Revize pluginu po F1 (2026-11-30, změřeno na frézce, 0.40.0)

Cíl: cyklus úpravy ≤ 15 s. Dnes stavba frézky 19–46 s a kontroly po uložení 22 s teplé / 95 s studené.
Měřeno cProfile na `frezka.py` (vše z cache, 17/17 `@cached_part` zásahů) a na `cad4ai after frezka.cad4ai`.

### 15.1 Výkon (podle změřené ceny, nejdřív to největší)
| # | Nález (měření) | Návrh | Odhad |
|---|---|---|---|
| P1 | `apply_colors` = **25 s ze 46 s stavby**. Pro každý uzel znovu hledá závity a malované plochy (plocha každé plochy, `MapShapesAndAncestors`), paměť jen podle `id(obj)`, takže 1 091 dílů = 1 091 výpočtů | Barvy jako vlastnost **tvaru**: počítat jednou na unikátní tvar (hash z uložení) a pamatovat na disku podle hashe; malování plochy při stavbě (jako teď u šroubů) místo hledání po stavbě | −20 s stavby |
| P2 | `after` přepočítává obálku (`AddOptimal` 20 s), plochu (11 s) a objem (8 s) každého dílu, přitom manifest je už má pro každý tvar | `core.Inst` ponese hash tvaru a matici; obálka, objem, plocha a těžiště se odvodí z manifestu transformací. OCC jen pro změněné tvary | −35 s studeně, −10 s teple |
| P3 | Čekání na workery kolizí 32 s (spawn + import OCP v každém) | Teplý proces („model service“) v serveru vieweru: drží načtený model po tvarech, slouží hooku, nástrojům i vieweru (riziko 4 v sekci 10) | −10 až −30 s |
| P4 | Každý proces importuje přes CadQuery i `vtk` a `ezdxf` (~2 s), procesů je v cyklu několik | Líný import / zástupné moduly pro `vtk` a `ezdxf`, když je nic nepotřebuje | −2 s na proces |
| P5 | `BRepTools.Write` u nezměněných tvarů jen kvůli hashi (1,4 s) | Hash z klíče `@cached_part` (riziko 2), zápis jen nových tvarů | −1 s |
| P6 | Viewer: balík sítí rozbaluje každé umístění (frézka 80 MB), stránka se ptá serveru každých 1,2 s (+ 3 s, 4 s) | V7: jedna síť na tvar + matice, `InstancedMesh`; změny tlačit přes SSE místo dotazování | 80 → ~10 MB, méně zátěže |

### 15.2 Spolehlivost vývoje (dnešní zkušenosti)
- **D1 kopie knihovny:** skripty berou `cadtools` z `~/.CAD4Ai/lib`, kterou `install.sync()` plní z **nainstalovaného** pluginu, ne z repa. Úprava v repu se do modelů nedostane (dnes: tmavé závity „nefungovaly“). Návrh: v `~/.CAD4Ai/lib` jen tenký zavaděč, který načte `cadtools` z aktivního zdroje (repo při vývoji, instalace jinak).
- **D2 starý server:** server vieweru běží dál se starým kódem i po aktualizaci (dnes 404 na nový formát). Návrh: server hlídá verzi / čas změny svých souborů a sám se restartuje; viewer to už detekuje („Running 0.40.0, installed 0.39.0“), jen nic neudělá.
- **D3 instalace pluginu kopíruje `STROJNICKÉ TABULKY.pdf` (1 GB)** do cache pluginu. Přesunout mimo repo, nebo vyloučit z instalace.
- **D4 CI je červené** od nahrání 0.40: `test_native` (barvy závitů, opraveno lokálně), `test_native_tools` (Windows úklid temp, opraveno lokálně), `test_cycle_f0` B4 jen v CI (lokálně prochází i s čistým domovem; prověřit časování hooku).

### 15.3 Úklid po STEPu
- Viewer: čtení STEPu v prohlížeči (`occt-import-js`, 7,4 MB WASM, `readStep`, `step_colors`, STEP větev `/api/meshcache`) je jen záloha. Cizí STEP už server umí převést do nativního formátu (`native=1`) → odstranit.
- `plugin.json`, README a skilly pořád popisují plugin jako „viewer pro STEP“: přepsat na `.cad4ai` (STEP = import/export).
- `core._load` ponechat převod STEP → nativní (cizí STEP, R9).

### 15.4 Pořadí
1. D1, D2, D4 (levné, bez nich se ladí naslepo).
2. P1 + P2 (největší změřená cena, společný princip: **vše počítat jednou na unikátní tvar, klíčem je hash tvaru**).
3. P4, P5, úklid 15.3.
4. P3 model service a P6 / V7 (větší přestavba; po P1–P2 znovu změřit, kolik zbývá do 15 s).

### 15.5 Stav po provedení (2026-11-30 večer, `bench.py --cycle --warm`, kontroly přes `checkd`)
| Běh | Stavba | z toho barvy | Kontroly | Cyklus | Předtím (Codex) |
|---|---|---|---|---|---|
| beze změny | 18,4 s | 1,5 s | 4,9 s | **23,3 s** | 97,9 s |
| změna upínky (1 nový tvar) | 18,0 s | 1,6 s | 8,3 s | **26,3 s** | 47,6 s |

- Hotovo: D1 (kopie knihovny se sama dorovná ze zdroje, +0,12 s na import), D2 (server se restartuje při změně
  kódu), D3 (PDF v `Documents\CAD4Ai-zdroje`), D4 (testy), P1 (barvy podle hashe tvaru: 21 → 1,5 s),
  P2 (obálka / objem / plocha jednou na TShape), P3 (`checkd.py`: teplý proces kontrol, tvary podle hashe v paměti;
  beze změny 0,8 s místo 8 s), P5 (BREP dílu se píše jednou pro barvy i uložení), P6 (balík sítí v2: 80 → 23,5 MB,
  0,2 s), úklid 15.3 (čtení STEPu v prohlížeči pryč, cizí STEP převádí server).
- **Nevyplatilo se / odloženo:** P4 (`vtk` a `ezdxf` importuje CadQuery natvrdo, obejít jde jen křehce; řeší to
  teplé procesy), SSE místo dotazování vieweru (na localhostu bez měřitelného přínosu).
- **Nález:** tvar pera DIN 6885 dává při každém běhu jiný BREP (jiný hash) → zbytečné přepisy a přepočty
  (riziko 2). Opravit stavbu pera, nebo hash z kanonických vlastností.
- **Zbývá do 15 s (změřeno):** stavba 18 s = importy 4 s + skript ~9 s + barvy 1,6 s + uložení 0,4 s.
  Skript pokaždé znovu staví knihovní díly (`std.part`, ~600 volání: šrouby, matice…), `@cached_part` je nekryje.
  **Další krok P7:** `std.part` pamatovat na disku podle kódu + parametrů + verze knihovny (jako `@cached_part`),
  a stavbu spouštět v teplém `runner.py` (importy 4 s pryč). Odhad stavby ~6 s → cyklus ~12–15 s.
- První kontrola v nové domovské složce trvá ~3 min (studené mezipaměti po změně kódu měřicích funkcí); jednou.

### 15.6 Pokusy se změnami v sestavě (2026-11-30 večer) a R6 provedena
Série jednotlivých změn frézky (posun portálu X_POS 500 → 650 → 800 → zpět), měřeno čas stavby a kontrol po uložení.
- **Příčina pomalého posunu osy:** klíč páru kolizí i klíč `retain` obsahoval absolutní polohu → posun portálu o 150 mm
  přepočítal 2 332 z 3 349 párů a celé `retain` (booleovské operace, přes minutu). Mezipaměť navíc držela jen poslední
  stav, takže vrácení zpět se počítalo znovu (stejně dlouho).
- **Oprava (R6):** klíč páru = tvar A, tvar B, natočení obou a posun mezi nimi; uložené body se posunou o změnu polohy.
  `retain` klíč relativně k dílu a staré výsledky se nemažou. Převzato 3 346 ze 3 349 párů (po posunu) a 3 373 ze 3 373
  (po návratu).
- **Výsledek:** kontroly po posunu portálu 122 s → 26 s, po návratu 125 s → 26 s; změna upínky kontroly 8,3 s → 7,2 s;
  cyklus se změnou upínky 26,3 s → **20,0 s** (stavba 12,8 + kontroly 7,2), beze změny **19,4 s**.
- **Správnost ověřena** proti studenému výpočtu v prázdné domovské složce: pod stejným klíčem 0 rozdílů z 2 231 párů,
  `retain` shodný, `collide` shodný.
- **Nalezená chyba v původním kódu:** „dotýkající se" pár se zařazoval podle přesného `vzdálenost <= 0.0`; dotýkající se
  díly ale měří 0 nebo šum (4e-31, 1e-15) podle polohy → počet se mezi běhy lišil (1 160 vs 1 173). Nyní tolerance 1e-6 mm.
- **Zbývá u posunu osy (~26 s kontrol):** výpočet nových ~376 párů přes rozhraní, `digest` a `motion` s absolutní polohou,
  čtení tvarů; další kandidát stejného typu jako R6 (klíč relativně k dílu).
- **Poznámka k měření:** `after` v dlouho běžícím procesu ukázal při profilu jen 21 s, i když trval 80+ s; hlavní vlákno
  bylo celou dobu v booleanech `retain` (OCC počítá na víc jádrech, 190 s CPU). cProfile tohle zkresluje, proto je v
  `checkd.py` vypis zásobníku `CAD4AI_CHECKD_TRACE`.

### 15.7 Pokus s vazbami: osa Z přepsaná na `Mount` (větev `experiment/vazby`, 2026-11-30)
**Stav: pokus ukončen a větev smazána 2026-11-30 na pokyn uživatele.** Kód `Mount` (`fz_mates.py`, převod osy Z a Y)
se nepřevzal; ostatní dávka z 15.8 (kontrola šroubů, tvary, `digest`, vysvětlení) je v `main`. Obnova, kdyby bylo
třeba: commit `d741c4c` (`git branch obnova d741c4c`, platí, dokud ho nesmaže úklid gitu, zhruba 90 dní).
Závěr pokusu: vazby přinesly spolehlivost (délka šroubu a hloubka děr sledují tloušťku), ne zkrácení zápisu ani
zrychlení; užitečné jen u velkých sestav, které se často mění.
Co: nový `fz_mates.py` (`Mount` = body vstupu šroubů, směr, tloušťka desky, velikost šroubu → díry v první části,
závity ve druhé části, šrouby včetně délky), použito na 3 spoje desky osy Z (držák vřetene, bloky vedení, matice šroubu).
Žádný řešič: pevná poloha se počítá přímo z bodů (řetěz, ne soustava rovnic; `cq.Assembly.constrain` je pro stovky
dílů pomalý).
- **Totožnost:** model sestavený z `Mount` je stejný jako dřív: 1 092 dílů, stejná jména, polohy, tvary (objem, plocha,
  počet ploch) i barvy, 0 rozdílů.
- **Změna tloušťky desky** (20 → 30 mm): staré psaní nechá šrouby M5x25 / M6x30 / M6x35 (zašroubování do bloku 0,5 mm
  u M5) a hloubku děr v desce napevno 20 mm; nové si vybere M5x35 / M6x40 / M6x45 a díry vedou celou deskou.
  **Oprava původního tvrzení:** chyba nebyla tichá. Stará verze hlásila 24 kolizí (slepé díry) se zavádějící příčinou
  (chybí díra), kontrola `attach` nehlásila nic. Nová kontrola zašroubování (15.8) hlásí krátké šrouby přímo.
- **Zápis:** řádků 64 → 65 (není kratší). Vzorec děr psaný vícekrát: `(-40, 40)` 3× → 1×, `(160, 180)` 2× → 1×;
  napsané kódy šroubů 4 → 1. Zbývá `(15, 45)` 4× a `(-18, 18)` 2× (jiné spoje osy Z: svorky držáku, matice, zatím nepřevedené).
- **Co vazby nezrychlí:** stavbu (~13 s je import + stavba knihovních dílů). Zrychlí hlavně počet oprav, protože chyba
  nevznikne, a mohou dát grafu závislostí (15.5) závislosti zdarma.
- **Nedořešeno / další krok:** (1) kontrola „zašroubování ≥ 1 d" jako `expect` (zachytila by starou verzi),
  (2) tytéž spoje v ostatních osách (X, Y, rám, stůl), (3) vazby mezi dílci (kolejnice na nosníku, vozík na kolejnici) místo
  souřadnic, (4) zápis `Mount` do `parts.json`, aby viewer věděl, co k čemu patří (tažení po vazbě).

### 15.8 Dávka z větve `experiment/vazby` (2026-11-30 večer), převzatá do `main`
| Co | Výsledek (změřeno / ověřeno) |
|---|---|
| **Kontrola zašroubování** (`collide.short_engagement`, v `after` jako `SHORT SCREWS`): šroub nebo svorník podle normy musí sahat aspoň 1 d do závitu | výchozí model: 48 nálezů (koncové šrouby bloků M3x16, zašroubování 2,4 z 3 mm), opraveno na M3x18, teď 0; stará verze s tlustou deskou: +20 (M5x25 0,54 z 5 mm), nová verze 0. Maznice, snímače a matice se neposuzují (26 falešných poplachů vyřazeno pravidlem podle normy). Test `test_engagement.py` |
| **Deterministické tvary:** selektory CadQuery `or` / `and` / odečtení skládaly hrany přes `set()` (pořadí podle adresy) | dvě studená sestavení frézky: 134 tvarů, 0 rozdílů (dřív se při každé přestavbě přepsalo 1 až 5). Test `test_determinism.py` |
| **`digest`:** jeden klasifikátor tělesa na díl místo na každou díru | 22,8 → 8,5 s na 141 tvarů, výsledky shodné |
| **`digest`:** díl, který se jen posunul, dostane uložený digest posunutý (šikmé roviny se měří znovu) | digest posunutého modelu shodný s čerstvým (0 rozdílů); posun portálu v kontrolách 41 s → **16 s** (nová poloha) / **6 s** (už viděná poloha) |
| **Vysvětlení příčiny** (`cadtools/explain.py`): změněné parametry, změněné díly, která strana dvojice se změnila | skutečný případ (karet Y +10 mm): Z_BLK_LLO se posunul o −10, Z_PLATE se nezměnil, hledej změnu Z_BLK_LLO. Test `test_explain.py` |
| **Vazby (`Mount`) navíc:** osa Y (bloky, adaptér matice, příruba) | model identický (1 092 dílů, 0 rozdílů); karet Y 30 → 40 mm: šrouby M5x45 / M6x50 samy, 0 krátkých šroubů |

**Nález vazeb:** po zesílení karetu Y zbyde 63 kolizí na ose Z (Z_BLK × Z_PLATE, Y_CARRIAGE × Z_Z_NUT_HOUSING).
Kolejnice Z sledují `CAR_X[0]`, ale rám osy Z `ZL` je zadaný pevnými čísly. Chyba je ve vazbách mezi dílci (kolejnice
na karetu, deska na bloky), ne ve spojích šroubů. To je další krok vazeb.

**Co v této dávce NENÍ hotové (a proč):**
- `motion` klíčované relativně: nepoměřeno; `digest` byl hlavní cena (21 z 39 s), `motion` je ~1 s a `retain` už relativní je.
- Graf dílů s automatickými závislostmi a přírůstkovou přestavbou: velký zásah do skriptů, nezačato.
- Další spoje na `Mount` (rám, stůl, X): zbývá ~35 míst; převod mezi rámy dílů vyžaduje přepočet souřadnic (nenaprogramováno).

## 14. Zdroje, které zůstaly mimo tento plán

- `frezka-kritika.txt`, `frezka-retro.txt` v kořeni repa: rozbor modelu frézky a retro postupu (P1–P3). Zůstávají,
  protože odkazuje `benchmark/frezka-project/model/frezka.context.md`; jejich závěry jsou v kapitole 2 a pravidlech
  `docs/design-rules.md`.
- `benchmark/frezka-project/LESSONS.md`, `model/frezka.context.md`, `docs/design-rules.md`.

---

## Příloha A: surové měření (2026-11-30, frézka DETAIL 3, plugin 0.39.0)

Tři buildy po sobě; `after` = `cad4ai after` jako hook, `collide` = samostatné `cad4ai collide` (výchozí limit 0,5).

```
build base:  80.3 s  imports 2.5 / build 10.1 / colors 57.8 / export 3.7
  after:    309.1 s  1129 dílů, 3372 párů, 0 přepoužito, 530 závitových záběrů
  collide:  118.8 s  pairs_checked 3545, pairs_reused 0
build base2: 77.8 s  imports 2.5 / build 9.4 / colors 56.1 / export 3.7
  after:    260.4 s  "no geometric change", ale 0 párů přepoužito
  collide:  120.1 s  pairs_reused 0
build clamp: 78.2 s  imports 2.5 / build 9.4 / colors 56.4 / export 3.8   (upínka 70 → 80 mm)
  after:    252.6 s  (výpis spadl na cp1250, čas platí)
collide --limit 0 (shodný limit s hookem): 18 s, pairs_reused 3372/3372
cad4ai after (cProfile, cache párů platná): 48 s celkem, z toho core.name() 6,8 s (čtení jmen z XCAF)
apply_colors samostatně: 63,9 s; 1091 uzlů, 137 unikátních objektů; _sig 49,7 s, thread_faces 11,0 s, addSubshape 1,4 s
```

Z profilu `after` s platnou cache: vlastní Python kód kontrol (digest, motion, scaffold, retain, libscan) dohromady
jednotky sekund. Zbytek z 48 s je mimo Python kód pluginu (volání OCP: čtení 36 MB STEPu, vlastnosti 1129 instancí).
To je **hypotéza z profilu, ne měření po fázích**; ověřit v F0 (časovat `core.load`, `digest`, `retain` zvlášť).

---

## Příloha B: původní UI poznámky uživatele (doslova, soubor `poznamky zmen.txt` byl smazán)

```
UI změny:
Přidat k sestavam tlačítko aby se všechny záložky a podsestavy minimalizovaly.
Smazat ze 3D okna jak je vlevo dole vedle xyz axis ta poučka orientace v preview, to by bylo v nastavení normalne.
Přidat podporu pro tablet pokud to jde, dva prsty od sebe zoom, jeden prst otačení, dva prsty jezdící společně pohyb modelu.
Přidat tlačítko co dá claudovy do chatu příkaz na vytvoření kusovníku ze seznamu včetně odkazů na kupované díly, prostě detailní výstup.

implementace McMasterr?
Naši knihovnu předvytvořených modelu upravit nebo obohatit o ty věci co byly součástí studia strojnických tabulek.
```

Zapracováno jako V1–V6.
