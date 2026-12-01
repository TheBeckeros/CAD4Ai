# CAD4Ai: plán (hlavní dokument)

Stav k 2026-12-01, plugin 0.40.0 (+ neuvolněné opravy v CHANGELOG „Unreleased“). CI zelené (Windows i Ubuntu).
Tento soubor je **jediný plán a jediné místo s poznámkami**. Hotové věci jsou zhuštěné v sekci 2, detaily jsou v historii
gitu a v `CHANGELOG.md`. Nové nápady, rozhodnutí a měření se připisují do Deníku (sekce 12).
Měřicí skripty: `benchmark/cycle/profile_cycle.py`, `benchmark/frezka-project/model/bench.py` (`--cycle`, `--levels`).

Značení: **B** chyby, **U** drobné úpravy, **N** nové nástroje, **R** architektura, **Q** kvalita konstrukce,
**V** viewer a UI, **C** cyklus úprav a revizí (sekce 11), **P** výkon, **F** fáze. Každá položka má ID pro commity.

---

## 0. Pravidla práce na pluginu

1. **Nejdřív měřit, pak navrhovat** (stopky po fázích, ne odhad z cProfile; cProfile na Pythonu 3.13 zkresluje).
2. **Těžkou práci dělá PC, ne Claude.** Claude dostává krátké výsledky a rozdíly, ne celé soubory a výpisy.
3. **Před návrhem přečíst kód** (`@cached_part`, `related.py`, `guard.py` už existovaly, když byly navrženy znovu).
4. **Mysli sám.** Návrhy uživatele i vlastní prověřit, oponovat, přinést řešení podložené měřením.
5. **Funkce, ne jen geometrie.** Kolize 0 neznamená, že to funguje (frézka: 4 funkční chyby prošly všemi kontrolami;
   legpress v1 a v2 byl „správně“ a přitom nereálný, viz Q7).
6. Každá chyba nalezená uživatelem = pravidlo v `docs/design-rules.md` + zanesený případ v benchmarku (R8).
7. **Prototyp nejdřív, testy a recenze potom** (pravidlo uživatele R13).
8. Skript je zdrojový kód (jediný pravdivý zdroj, Claude upravuje jen ten); nativní složka `.cad4ai` je přeložený
   výsledek, který Claude nečte ani neupravuje, jen přes `cad4ai` nástroje; STEP je export.

---

## 1. Kde jsme

**Cyklus úpravy frézky** (DETAIL 3, 1 129 dílů, stavba + kontroly po uložení; Claudův čas se nepočítá):

| Okamžik | Beze změny | Změna upínky (1 nový tvar) | Posun osy |
|---|---|---|---|
| před F0 (0.39.0) | ~340 s | ~330 s | |
| po F0 (hook na pozadí, cache párů, retain po dílech) | 68 s | 79 s | |
| po F1 + sekci 15 (nativní formát, barvy po tvarech, teplý proces `checkd`) | 23,3 s | 26,3 s | 122 s kontrol |
| po R6 (klíč párů relativně) | **19,4 s** | **20,0 s** | kontroly 26 s |

**Cíl ≤ 15 s.** Zbývá ~20 s: stavba ~13 s (importy 4 s + skript ~9 s, knihovní díly `std.part` ~600 volání se při každém
běhu staví znovu) + kontroly ~7 s. Studená první kontrola nového modelu ~3–5 min (jednou, na pozadí).

**Nativní formát** `<model>.cad4ai/` (složka: manifest, tvary `.brep` po hashi, sítě): načtení frézky 1,2–1,4 s (STEP 7 s),
uložení 1,0 s při přeuložení, STEP export zpět shodný (největší relativní rozdíl objemu 6,6·10⁻¹⁴, jména / cesty /
barvy / instance shodné; 138 → 134 produktů, 4 dvojice shodných dílů se sloučí). Balík sítí do vieweru 80 → 23,5 MB.

**Benchmarky:** frézka (`benchmark/frezka-project`, 1 129 dílů) a legpress v3 (`benchmark/legpress-project`, 575 těles,
reálné mechanismy; zatím bez `@cached_part`, viz P8).

---

## 2. Hotovo (stručně; podrobnosti v gitu a CHANGELOGu)

| ID | Co |
|---|---|
| B1 | cache párů kolizí nezávislá na limitu (3372/3372 přepoužito) |
| B2 / P1 | `apply_colors` po tvarech podle hashe BREP (62 s → 1,5 s) |
| B3 | `after` běží na pozadí, hook čeká max. 25 s (`CAD4AI_HOOK_WAIT`), pozdní report přijde s dalším příkazem nebo „zastaralé“ |
| B4 | hook kontroluje jen STEPy / modely zapsané příkazem (PreToolUse čas startu); viz B13 |
| B5 | verze cache po nástroji, ne po celém pluginu |
| B6 / R6 | klíč páru kolizí = tvar A, tvar B, natočení, posun; posun osy 122 s → 26 s |
| B7 | `libscan`: model = projekt |
| B8 | workery `collide` čtou z nativního formátu |
| B9 | `views` jedinečné jméno souboru (viz U14) |
| B10 | `@cached_part` hlídá obsah souborů, které funkce čte (importovaný STEP) |
| B11 | `retain` po dílech s cache (121 s z 163 s → pod 10 s) |
| B14 | `retain` nepadá na prázdném tvaru (`_fastbox`, 2026-12-01) |
| U2–U5, U7–U9 | `parts.json` motion klíče, `expect(match=…)`, `/api/open` s Windows cestou, rovnice rovin v `holes`, UTF-8 výstup |
| D1–D4 | kopie knihovny se sama dorovná ze zdroje; server vieweru se restartuje při změně kódu; PDF tabulek mimo plugin; CI zelené (včetně `test_cycle_f0` poslední pauzy, 2026-12-01) |
| P2, P3, P5, P6 | obálky / objemy jednou na TShape; teplý proces kontrol `checkd.py`; BREP dílu se píše jednou; balík sítí v2 (jedna síť na tvar, kopie dělá prohlížeč) |
| P4 | nevyplatilo se (CadQuery importuje `vtk` a `ezdxf` natvrdo); SSE místo dotazování viewerem také ne |
| R1 | vlastní formát `.cad4ai` (složka), Save / Save As jen nativní, Export → STEP, Pack and Go (volitelně se STEPem a historií), historie verzí, náhled parametrů, hooky a pokyny přepsané z „STEP“ |
| — | kontrola zašroubování (`short_engagement`, `SHORT SCREWS`), deterministické selektory CadQuery (`or`/`and`/odečtení), `digest` jeden klasifikátor na díl + posunutý digest, vysvětlení příčiny kolize (`explain.py`) |
| — | pokus s vazbami `Mount` (osa Z a Y frézky): spolehlivost šroubů ano, zkrácení zápisu ani zrychlení ne; kód nepřevzat, větev smazána (obnova `d741c4c`, 2026-11-30) |
| — | `docs/design-rules.md` sekce 17 (stroje pro lidi), legpress v3 jako benchmark, úklid repa (2026-12-01) |

---

## 3. Otevřené chyby a drobnosti

### Nové z legpressu a CI (2026-12-01)
| ID | Nález | Návrh |
|---|---|---|
| B12 | `cad4ai access` hlásí podložky a nástrčné pouzdra sevřené mezi hlavou / maticí a dílem jako „design“ (nikdy nevyjdou): na legpressu 128 z 255 „design“ případů je tenhle artefakt | podložku / pouzdro posuzovat spolu se šroubem, na kterém sedí (po jeho vyšroubování volné); hlásit jen skutečné; test s podložkou pod hlavou |
| B13 | hook pozná „export z tohoto příkazu“ podle 50 ms tolerance času souboru: na rychlém CI start příkazu spadl do tolerance po zápisu viewerem a soubor se považoval za export (test opraven pauzou, heuristika zůstala) | porovnávat stav souboru (mtime + velikost / hash) zaznamenaný v PreToolUse, ne časovou toleranci |
| U10 | `skills/cad-motion/scripts/test_joints.py` (řešiče zavřených smyček) prochází, ale CI ho nespouští | přidat do kroku „Server and tools“ nebo přesunout do `viewer/tests` |
| U11 | `retain` hlásí pružinové límce na hrdle jako „loose“ (drží předpětím pružiny, tření) | značka v `parts.json` (`"holds": "preload"`), kontrola ji přeskočí a vypíše jako předpoklad |
| U12 | CI varuje: akce `checkout@v4`, `setup-node@v4`, `setup-python@v5` běží vynuceně na Node 24 | zvednout verze akcí, až vyjdou |
| U13 | skript bez `@cached_part` na funkcích dílů staví vše při každém běhu (legpress: změna jednoho plechu = plná stavba); `cad4ai new` to nevynucuje | kostra `cad4ai new` s `@cached_part` na funkcích dílů a `lint` varování u velkého modelu bez cache |
| U14 | `cad4ai views` při dalším volání smaže předchozí PNG: cesta vrácená dřív zmizí (Read selhal na neexistující soubor) | držet posledních N souborů, nemazat hned |
| REL | opravy po 0.40.0 (retain, CI test, pravidla, úklid) jsou jen v „Unreleased“ | vydat 0.40.1 (`plugin.json`, CHANGELOG, tag) |

### Starší
| ID | Co | Návrh |
|---|---|---|
| U1 | `views`: falešné trojúhelníky u průhledné reference, u 50+ dílů nečitelné popisky (legpress 575: štítky se překrývají) | volby `--only`, `--legend` (čísla místo jmen), `--section`; řazení hloubky po trojúhelnících. Nahradí to N5 `shots` |
| U6 | velké návrhy: nejdřív koncepce, souhlas, pak detail | skill `cad-tools`, `design-rules.md` + Q1 |
| B2b | pero DIN 6885 dává při každém běhu jiný BREP (jiný hash): zbytečné přepisy | opravit stavbu pera, nebo hash z kanonických vlastností |
| — | R8 benchmark nemá zanesené funkční chyby (dnes 0 ze 4 záchytů na původní frézce) | viz R8 |
| — | B9: příčina „starého obrázku“ od `views` neověřena | po U14 znovu ověřit |

---

## 4. Rychlost úprav (cíl ≤ 15 s, operativní změna jednoho dílu)

Měřeno: kontroly jsou už přírůstkové (cache podle tvarů, polohy relativně, teplý proces); **stavba skriptu je úzké hrdlo**
(skript běží celý pokaždé, `.cad4ai` šetří jen zápis a kontroly). Příkazy `cad4ai` žádný „přepiš jeden díl v hotovém modelu“
nemají (a nemají mít: pravda je skript).

| ID | Co | Odhad |
|---|---|---|
| P7 | knihovní díly `std.part` (~600 volání) pamatovat na disku podle kódu + parametrů + verze knihovny (jako `@cached_part`); stavbu spouštět v teplém `runner.py` (importy 4 s pryč) | stavba 13 → ~6 s, cyklus ~12–15 s |
| P8 | `@cached_part` pro modely s registrem děr (legpress): klíč dílu musí zahrnout seznam děr, které se do něj řežou až na konci (`lp_hw.finalize`); nejdřív změřit jednořádkovou změnu před a po | změna nožičky = přestavba jednoho svařence |
| P9 | sdílet mezi frézkou a legpressem jeden registr děr + spoje v `cadtools` (viz N10), ať se P8 nedělá dvakrát | |
| V7b | `InstancedMesh` ve vieweru (dnes sdílená síť, kopie dělá JS): nízká priorita, balík je 23,5 MB | |
| — | skupiny změn: víc úprav v jednom běhu skriptu místo běhu na každou | pravidlo pro práci Clauda |

---

## 5. Nové nástroje

Všechny „průchodové“ nástroje (N1, N2, N3 a `access`) stojí na **jednom sweep/ray jádru** (BVH nad sítěmi tvarů, posun /
rotace dílu, první zásah, vzdálenost). Postavit jednou (F4), ne čtyřikrát.

| ID | Nástroj | Co dělá |
|---|---|---|
| N1 | `cad4ai demold M` | každý díl posune po ose pohybu (1 / 5 / 20 / 80 mm), vypíše první náraz a pořadí rozebrání; v R5 = „montáž jako postup“ |
| N2 | `cad4ai pull M PART` | paprsky z povrchu do směrů → nejlepší směry vyjímání, zakryté plochy, úkos, návrh dělicí roviny |
| N3 | `cad4ai thick M PART` | tloušťka stěny: histogram, nejhorší místa, barevná mapa ve vieweru |
| N4 | `cadtools.mould` | poloprostory, konvexní kusy, odsazená skořepina s náhradou při selhání OCC offsetu, dělení rovinami |
| N5 | `cad4ai shots` | řezy + pohledy v jednom PNG, barvy podle dílů, obrys reference (nahradí U1; základ R7) |
| N6 | `cad4ai iterate S.py --checks …` | skript v sandboxu, vrátí jen změny proti minulému běhu |
| N7 | knihovna dílů: zámkové C-svorky (Elesa MCR), kolíky ISO 8734 jako díl | z katalogu, „unverified“ do kontroly |
| N8 | `cad4ai map M` — hierarchický přehled ~1–2k tokenů (jednotky, počty, hmotnosti, rozhraní, osy); `map JEDNOTKA` rozbalí | dnes `summary` ukáže 40 prvních dílů z 1 129 |
| N9 | `cad4ai q M …` dotazy: sousedé do X mm, držitel, oblast, sdílený tvar, díly s otvorem Ø…, cesta mezi díly, **dopad změny** | index nad kontaktním grafem + prostorový strom |
| N10 | **mechanické pomocníky do `cadtools`** (z legpressu): zaoblené jekly s pokosy (`rtube` + `trim`), ohýbané trubky, vinuté pružiny, pružinový límec, pilový hřeben, čalouněná podložka; registr děr + spoj se sleeve / mezerou (`lp_hw.joint`); `cut_all` s návratem na řezy po jednom a hlášením, který nástroj selhal | dnes duplicitní `lp_common` vs `fz_common`; z `bolt_joint` udělat jeden spoj pro duté profily |

Před stavbou N8 / N9 zjistit z `~/.CAD4Ai/cache/hook/log.jsonl` a přepisů session, **na co se Claude u sestav doopravdy
ptá**, a podle toho určit sadu dotazů.

---

## 6. Architektura

### R1. Nativní formát: hotovo (viz sekce 2); zbývá věrnost na formě a R9 základ (F1)
Rozhodnutí 2026-11-30: formát je **složka** `<model>.cad4ai/`, vedlejší soubory (`parts.json`, `motion.json`,
`explode.json`, `context.md`) zůstávají vedle; verze formátu v `manifest.json`; STEP jen jako Export a vstup cizích dat;
přenos jinam přes Pack and Go. Rizika (nikdo jiný formát nečte, údržba je naše, dvě cesty kódu, ztráta dat) se zmírňují
exportem STEP při důležitých verzích, historií verzí a testem načtení po zápisu.

### R2. Deník návrhu: význam zachycený při stavbě (F3)
Knihovní volání (`place`, `cut`, `bolt_joint`, `strojtab`, nový `joint`) zapisují fakta do manifestu (kroužek, host, drážka,
šroub svírá A, B, ložisko vnitřní kroužek na hřídeli…). Kontroly ověřují tvrzení místo odhadu z regexů (`retain.CIRCLIP`,
`attach.MOVING`, `core.FASTENER` zůstanou jen jako záloha). `parts.json` (typ, norma, `with`, držitel) se odvodí samo.
**Hotovo, když:** frézka vygeneruje `parts.json` bez ruční práce (kromě motion / materiálu) a `retain` i `attach` jedou z deníku.

### R3. Původ dílu: díl → řádek kódu (F2)
Základ je `viewer/related.py` (zpětný řez); zpřesnit zápisem při stavbě (soubor, řádek, funkce, čtené parametry) a přidat
`cad4ai where PART`. **Hotovo, když:** úprava upínky stojí Clauda < 3k tokenů čtení.

### R4. Kontroly jako fronta podle ceny a rozsahu změny (F2)
Rychlá vrstva v hooku (diff hashů, validita, `expect` změněných dílů, kolize změněných párů), pomalá na pozadí (plné
`attach`, `access`, `retain`, `motion`, FEM, DFM, `shots`); výsledek nese hash verze, doručí ho další příkaz nebo viewer.
Z poloviny hotovo (B3, `checkd`); chybí rozdělení na vrstvy a `iterate` (N6).

### R5. Montáž jako spustitelný postup (F4)
Skript deklaruje pořadí a směr nasazení (`with assemble(...)`), PC protáhne díly sweep jádrem. Jeden mechanismus místo
`access`, `retain` / `mount`, `demold`; zadarmo rozložený pohled a montážní návod.

### R7. List kritických detailů (F4)
Z deníku se vyrenderuje jeden PNG (N5): řez osou kroužků, uložení ložisek, stavěcí šrouby, spojky. Pravidlo „podívej se“
(design-rules 15) se tím vynutí.

### R8. Benchmark chytrosti, ne jen rychlosti (roste s fázemi)
Hotovo: `bench.py --cycle`, `--levels`. Chybí: **zanesené chyby** do frézky (kroužek na osazení, ložiska v tandemu, krátký
stavěcí šroub, nesmontovatelné BF, šroub bez díry, chybné `with`, KM bez drážky) a měření záchytu; **druhý benchmark** =
legpress v3 (stroj s mechanismy: západka, indexové kolíky, dvojitý střih), zanést do něj zkoušky z `design-rules` 17;
třetí, forma (N1–N4).

### R9. Cizí STEP jako zástavba / okolí (F1 základ, F2–F3 zbytek)
Dnes: cizí STEP jde vložit `importStep` a Pack and Go ho přibalí; `vendor` vytáhne rozhraní; **chybí** role `context`
(jen pro čtení, převod jednou), pojmenované datumy na cizí geometrii (`cad4ai iface`), převzetí nové revize s hlášením,
co se posunulo, a `impact`.
Návrh: (1) import `context("zastavba.step", at=…)` s ShapeFix, převod jednou do nativní podoby, hash původního STEPu;
(2) datumy (`ENV.MOUNT_PLANE_1`, `ENV.HOLES_A`) z montážních rovin, vzorů děr a os, skript se odkazuje na ně, ne na čísla
ploch; (3) nová revize: diff mezi revizemi, datumy se znovu najdou geometricky, ztracené se nahlásí, `impact` vypíše dotčené
naše díly; (4) kontroly naše díly × zástavba ano, páry uvnitř zástavby ne; (5) viewer: odlišně, zamčeno; (6) požadavek na
změnu cizího dílu = seznam požadavků pro firmu (C1), ne úprava jejich geometrie; (7) Pack and Go cizí data přibalí jen se
souhlasem.
Rizika: převod stovek MB STEPu (paměť, minuty), vadná cizí geometrie, re-match datumů je heuristika (vždy hlásit, co se
nenašlo). **Hotovo, když:** frézka jako cizí STEP se načte jako kontext, naše díly se k ní odkazují přes datumy a po náhradě
posunutou revizí plugin vypíše posunuté datumy a dotčené díly.

---

## 7. Kvalita konstrukce a práce Clauda

| ID | Co | Návrh |
|---|---|---|
| Q1 | Etapy návrhu s branami | zadání → koncepce (schéma na plátně, souhlas uživatele) → layout (kostra) → detail → ověření → dokumentace; viewer ukazuje etapu |
| Q2 | Kostra a rozhraní | díly se váží na body / osy kostry, ne na souřadnice jiného dílu; šablona `cad4ai new --assembly` + kontrola v `lint` |
| Q3 | Recenzent | po etapě detail nezávislý subagent (silný model, high) s checklistem z deníku R2 a `design-rules.md`; musí se podívat na R7 |
| Q4 | Funkční prvky | `bearing_seat`, `thread_end`, `clamp_joint`, `circlip_seat`… nad `strojtab` (geometrie + deník) |
| Q5 | Pravidla z chyb | každá chyba nalezená uživatelem → řádek v `design-rules.md` + zanesený případ v R8 |
| Q6 | Neověřená tvrzení | v `context.md` oddělovat „změřeno“ a „předpoklad“; hook varuje na „OK“ bez měření |
| Q7 | **Reálnost stroje před modelováním** | u stroje pro lidi nejdřív rešerše výrobců (manuály, rozpisky), pak koncepce; jedno nastavení = jeden prvek ovladatelný jednou rukou bez nářadí, bezpečnost zapadá sama, kloub páky = hřídel + pouzdra + kolík ve dvojitém střihu, rám z rovinných svařenců na pokos (zkušenost z legpressu v1/v2; pravidla jsou v `design-rules.md` 17) |

---

## 8. Viewer a UI

| ID | Co | Stav |
|---|---|---|
| V1 | tlačítko „sbalit vše“ ve stromu sestavy | nové |
| V2 | nápověda orientace u os XYZ přesunout do Nastavení | nové |
| V3 | tablet: dva prsty zoom, jeden rotace, dva společně posun | `app.js` má ~14 míst s `touch` / `pointerType`: nejdřív ověřit, co už funguje |
| V4 | tlačítko „kusovník“: příkaz Claudovi na detailní BOM včetně odkazů na kupované díly | data z R2 |
| V5 | McMaster-Carr (STEP kupovaných dílů) | prověřit podmínky použití a API; alternativa vlastní katalog (`vendor`) |
| V6 | knihovna se strojnickými tabulkami | z velké části hotovo (0.38–0.39, `strojtab`); zbývá N7 a Q4 |
| V8 | výsledky pomalé vrstvy (R4) v okně Checks, mapy tloušťky (N3) a průchodů (N1 / N2) na modelu | po R4 a N1–N3 |

---

## 9. Fáze

### F1: formát (dokončení)
- [ ] věrnost Exportu STEP na formě (na frézce hotovo: viz sekce 1)
- [ ] R9 základ: role `context`, převod jednou, kontroly bez párů uvnitř zástavby, odlišné zobrazení
- [ ] P7 (viz sekce 4)
- **Měřítko:** cyklus ≤ 15 s; změna upínky = 1 nový tvar; posun `X_POS` přepočítá jen páry přes rozhraní.

### F2: Claude čte málo, PC počítá na pozadí
- [ ] B12, B13, U10–U14, REL (sekce 3) — levné, nejdřív
- [ ] R3 `where`, R4 vrstvy kontrol + N6 `iterate`
- [ ] C1 skill `cad-change`, C2 žebříček změn (`impact`)
- [ ] N8 `map`, N9 dotazy (nejdřív zjistit, na co se Claude ptá)
- **Měřítko:** úprava upínky < 3k tokenů čtení; Claude nikdy nečeká na pomalou vrstvu.

### F3: deník návrhu
- [ ] R2 deník; odvozené `parts.json`, `with`, držitelé; `retain` / `attach` z deníku
- [ ] Q4 funkční prvky, N10 mechanické pomocníky v `cadtools`
- [ ] C3 stabilní odkazy (lint, `doctor`), C4 šablona s kostrou
- **Měřítko:** `parts.json` psaný Claudem < 1k tokenů; zanesené chyby (R8) ≥ 3/4.

### F4: montáž a průchody
- [ ] sweep/ray jádro → R5, N1 `demold`, N2 `pull`, přepsat `access`
- [ ] N5 `shots` → R7; N3 `thick`
- [ ] C5 úrovně detailu, C10 benchmark úprav
- **Měřítko:** zanesené chyby 4/4; explode a montážní návod z postupu bez ruční práce.

### F5: formy, knihovna, proces
- [ ] N4 `cadtools.mould`, N7, benchmark forma
- [ ] Q1–Q3, Q5–Q7
- [ ] V1–V5, V8
- [ ] C6 revize a vydání, C7 konfigurace v jednom skriptu, C8 cizí geometrie; později C9 výkresy 2D

---

## 10. Rizika a otevřené otázky

1. **Skripty bez `cadtools`** (čisté CadQuery) nativní formát nezapíšou: po běhu se STEP jednou převede; záložní čtení STEPu zůstává.
2. **R2 stojí na tom, že skripty používají knihovní volání.** Ruční `box()` + `cut()` deník nemají → lint navrhne knihovní volání.
3. **Fronta na pozadí (R4):** výsledek pro starou verzi nesmí přijít jako aktuální (každý report nese hash verze; hotovo u B3).
4. **Méně čtení (R3) nesmí znamenat přehlédnuté souvislosti:** `where` vrací i rozhraní a sousedy, recenzent (Q3) čte víc.
5. **Neověřeno:** B9 (příčina starého obrázku), stav tabletu (V3), podmínky McMaster (V5).
6. **Pevnost a životnost mechanismů** (legpress: čepy, kola, ložiska) se nepočítá; dimenze odpovídají komerčním strojům, ne výpočtu (FEM je na požádání).
7. **Dvě sady pomocníků** (`fz_common` vs `lp_common` / `lp_hw` / `lp_geo`) se rozcházejí; sloučit v N10.

---

## 11. Cyklus modelování a úprav (rešerše 2026-11-30)

Cíl: Claude rozumí celému životu modelu. Většina práce konstruktéra je **úprava a revize**: změna požadavku, oprava po
kontrole, záměna kupovaného dílu, varianta.

**Co platí z praxe i pro kódové CAD:** odkazy jsou důležitější než prvky; po změně parametru se plochy a hrany přečíslují
(„topological naming“), proto explicitní referenční geometrie (datumy, osy, body kostry), ne řetězce selektorů po
booleanech (v CadQuery zdroj chyb „fillet selhal“, „zkosení přidalo materiál“); prvek se odkazuje jen na dřívější prvky
(pořadí funkcí = strom prvků); velké sestavy = podsestavy, odlehčení, obálky jednotek; agenti pro CAD fungují jako smyčka
„spusť → ověř geometrii / obraz / FEM → oprav kód“; úpravy existujícího modelu jsou zatím málo zkoumané.

**C1. Změna jako objekt (skill `cad-change`).** Najdi (`where`) → dopad (`impact`: sousedé, sdílené parametry, instance,
kontroly k přepočtu) → nejnižší příčka změny (C2) → proveď a ověř stejnou kontrolou, která definuje cíl (`expect()` jako
přijímací podmínka) + rychlá vrstva a `guard` → zapiš co a proč do historie verze a `context.md`.
**C2. Žebříček změn:** hodnota parametru → vztah parametrů → prvek v jednom dílu → rozhraní / kostra → přestavba struktury;
`impact` řekne příčku, Claude ji uvede v odpovědi.
**C3. Stabilní odkazy:** polohovat z parametrů a bodů kostry; `lint` varuje na selektor po `cut` / `union` / `fillet`; `doctor`
hlásí „selektor chytá jiné hrany než minule“.
**C4. Kostra a rozhraní jako standard** (šablona: parametry → kostra → jednotky → díly → spoje → `expect()`; rozhraní mají jména).
**C5. Úrovně detailu:** standardní `DETAIL` (1 bez spojů, 2 + šrouby, 3 vše), obálky jednotek pro vzdálené kontroly.
**C6. Revize a vydání:** zmrazení verze, písmeno revize, STEP, kusovník, seznam změn z diffů a záznamů C1.
**C7. Konfigurace v jednom skriptu** (`CONFIGS = {...}` → varianty `@`).
**C8. Cizí geometrie** jako referenční těleso, úpravy na ní zapisovat jako opakovatelné operace (viz R9).
**C9. Výkresy 2D** (HLR do SVG / DXF, kóty z parametrů): velký kus práce, až po F4.
**C10. Benchmark úprav:** upínka delší, HGR20 → HGR25, ložisko 6204 → 6205, posun osy, jiný motor; měří čas, tokeny, splnění
přijímací podmínky, nechtěné změny (`guard`), počet kol oprav (patří do R8).

Zdroje: [Autodesk, engineering change management](https://www.autodesk.com/blogs/design-and-manufacturing/engineering-change-management-process/),
[PTC, ECO](https://www.ptc.com/en/blogs/plm/what-is-an-engineering-change-order),
[Onshape, parametric dos and don'ts](https://www.onshape.com/cad-blog/the-iron-clad-dos-and-donts-for-parametric-modeling),
[FreeCAD, topological naming](https://wiki.freecad.org/Topological_naming_problem/en),
[ČVUT, build123d a referenční geometrie (ECMR 2025)](https://comrob.fel.cvut.cz/papers/ecmr25cad.pdf),
[SOLIDWORKS, simplified representations](https://help.solidworks.com/2023/English/SolidWorks/Sldworks/t_simplified_representations_assemblies.htm),
[Siemens Solid Edge, history vs direct](https://solidedge.siemens.com/pl/resource/%25resource-type%25/when-to-use-history-based-direct-and-synchronous-modeling),
[IterCAD (arXiv 2606.13368)](https://arxiv.org/html/2606.13368), [CADSmith (arXiv 2603.26512)](https://arxiv.org/abs/2603.26512).

---

## 12. Deník

- **2026-12-01 (legpress, CI, úklid, plán):** legpress v1 (lineární vedení, rozevřené spoje) a v2 (kolečka) uživatel
  odmítl jako nereálné; v3 podle rešerše výrobců (RitFit BLP02 manuál: pérová bezpečnostní madla, Force USA / Legend:
  pop-pin; kolečka po profilu): západka v pilovém hřebenu uvolňovaná dvěma madly u kolen, stupačka a opěrka po jednom
  indexovém kolíku, hřídel + bronzová pouzdra, pružinové límce, čalouněné podložky, rámy z rovinných svařenců na pokos.
  575 těles, 0 kolizí i v 6 krajních polohách. Zjištěno: jedno řádkové změně předchází plná stavba (U13 / P8), `access`
  má falešná „design“ hlášení (B12), `retain` padal na prázdném tvaru (B14, opraveno), hook má heuristiku 50 ms (B13).
  CI červené od 0.40 opraveno (poslední pauza v `test_cycle_f0.test_hook`, 41 s lokálně, zelené na obou systémech).
  Úklid repa: tři staré specifikace v `docs/specs/`, vygenerovaný `katalog.parts.json` z gitu, větev `experiment/plan-vylepseni`
  (sloučená), lokální `.superpowers`. Tento plán přepsán: hotové zhuštěno, zastaralé smazáno, nové nálezy doplněny.
- **2026-11-30 (sekce 15, R6, dávka vazeb):** barvy po tvarech 21 → 1,5 s, teplý proces `checkd`, balík sítí v2, klíč párů
  relativně (posun osy 122 → 26 s), kontrola zašroubování, deterministické selektory, explain. Cyklus 97,9 → 23,3 → 19,4 s.
  Pokus s vazbami `Mount` ukončen (kód nepřevzat).
- **2026-11-30 (F1 nativní formát):** úkoly 1–11 hotové (agenti: implementér + recenzent na úkol, závěrečná revize na
  nejsilnějším modelu); uživatel rozhodl přechod najednou a pravidla R11 (jen malé modely při vývoji) a R13 (prototyp
  první). Měření na frézce: viz sekce 1. Test `test_motion` (osa `DVIRKA_SERVISNI`) padal už na výchozím commitu, dnes prochází.
- **2026-11-30 (F0):** hook na pozadí, cache párů bez limitu, `retain` po dílech (z 121 s), cyklus ~340 → 68 s. Poučení:
  měřit fáze stopkami; hypotéza z cProfile („kontroly stojí jednotky sekund“) byla mylná.
- **2026-11-30 (rozhodnutí):** vlastní nativní formát (složka), Save jen nativní, STEP jen Export, Pack and Go pro předání na jiný
  PC; vedlejší soubory vedle složky. Poučení: u velkých sestav hned zkontrolovat, jestli nebrzdí formát nebo architektura.
- **2026-11-30 (R9 a cyklus úprav):** konstruovat kolem cizího STEPu jde (převod jednou, datumy, převzetí nové revize);
  nalezena B10 (`@cached_part` nepoznal změněný importovaný STEP, opraveno). Většina práce je úprava a revize (sekce 11).
- **2026-11-30:** vznik plánu: měření frézky, chyby B1–B9, návrhy R1–R8. `@cached_part` existuje; teplý daemon pro stavbu
  se nevyplatí, pro kontroly ano.

---

## 13. Nápady mimo fáze

- **Živé stavění modelu:** skript ukládá průběžně po krocích, prohlížeč se po každém uložení překreslí; nativní formát to
  zlevňuje (přeuložení přeskočí nezměněné tvary).
- **Varianty sdílejí cache:** `frezka@packa-A` / `@packa-B` počítají společný zbytek jednou (plyne z R1 + R6).
- **Sledování parametrů:** `@cached_part` už zná čtené globální hodnoty; zpřístupnit to R3 (`where`) a Parameters tabu
  (změna `HANDLE_R` zneplatní jen packu). Ověřit, že to Parameters tab ještě nedělá.
- **Hash sdílených helperů:** ověřit, že se klíč `@cached_part` zneplatní i při změně funkce v `cadtools` (verze v klíči).
- **`dfm --process mould`** hledá jen plochy bez úkosu vůči jednomu směru; nezakrytí z více směrů a dělení řeší N2.
- **Nejcennější z formy:** N1–N3 (`demold`, `pull`, `thick`) šetří práci pokaždé, nejen u forem.

---

## 14. Související soubory

`CHANGELOG.md`, `docs/design-rules.md` (pravidla z chyb, sekce 17 stroje pro lidi), `docs/plans/2026-11-30-native-format.md` a
`docs/specs/2026-11-30-native-format-design.md` (provedení formátu), `benchmark/frezka-project/` (`LESSONS.md`, `notes/` rozbor
a retro frézky, `model/frezka.context.md`), `benchmark/legpress-project/model/legpress.context.md`, `benchmark/cycle/`.
