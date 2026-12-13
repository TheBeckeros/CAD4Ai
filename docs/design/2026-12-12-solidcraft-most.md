# Most CAD4Ai ↔ SolidCraft: návrh a plán

Podklad: `docs/research/2026-12-12-solidcraft.md`. Zadání: modelovat dál skripty do `.cad4ai`, model zobrazovat a
ovládat v SolidCraftu (SC), s pluginem podle jeho směrnic. Testy na malém modelu, dům se ladí až potom.

## Cíle
- Po exportu se model v SC sám aktualizuje; uživatelovy úpravy vzhledu, poznámky a rozpad vydrží.
- Panel CAD4Ai v SC: parametry skriptu, varianty, výsledky kontrol, „Poslat Claudovi“.
- Nikdy nezměnit jiný otevřený dokument než ten, který patří modelu.

Mimo rozsah teď: ladění velkého domu, kreslení perem, značky závitů. Náš viewer zůstává beze změny.

## Zvažované cesty
1. Import STEP po podsestavách: nový díl padá mimo strukturu, pomalý zápis. Ne.
2. Importér v pluginu (čte `.cad4ai`): BREP z OCCT by se musel ve WebAssembly převádět na STEP. Ne.
3. **Přímý zápis `.sc` + odkazy + tenký plugin.** Vybráno: ověřeno měřením.

## Soubory
Vedle modelu `X.cad4ai` vznikne složka `X_sc/`:

| | |
|---|---|
| `X.sc` | hlavní návrh, patří uživateli; vznikne jednou, pak se jen aktualizují odkazy |
| `parts/*.sc` | části, přepisuje je most |
| `bridge.json` | stálá čísla dílů, seznam částí, otisk posledního zápisu |

Existence `X_sc/bridge.json` zapíná automatickou aktualizaci po exportu (nic se nezakládá bez vyžádání).
STEP tvarů: `~/.CAD4Ai/cache/sc_step/<hash>.step`. Výměna s pluginem: `~/.CAD4Ai/sc-bridge/`.

## Moduly
- `viewer/cadtools/sc/writer.py`: `.cad4ai` → části. Bez SC, čistě soubory.
- `viewer/cadtools/sc/client.py`: spojení se SC přes oficiální `solidcraft-cli mcp --structured`.
- `viewer/cadtools/sc/bridge.py`: `show`, `sync`, `notes`, `selection`, obsluha požadavků pluginu.
- `viewer/cad4ai.py sc …`: příkazová řádka. `viewer/cc_hook.py`: aktualizace po exportu na pozadí.
- `solidcraft-plugin/`: zdroj pluginu v Rustu a sestavený balíček.

## Pravidla
- Každý příkaz měnící návrh nese id záložky hlavního souboru. Není-li otevřený, jen se zapíšou části.
- Formát `solidcraft/89` je konstanta; test soubor skutečně otevře v SC. Novější SC starší formát převádí.
- Plugin: `min_host_version`, jen nutné příkazy a oprávnění, žádná síť, `plugin check` a `plugin test --require-cases`.
- Instalaci pluginu do SC potvrzuje uživatel.

## Kroky
- [x] 1. `writer.py` + test (stálá čísla, barvy, umístění, víc těles, opakovaný díl, přidání a smazání)
- [x] 2. `client.py`, `bridge.show/sync` + test bez okna
- [x] 3. CLI a hook + test
- [x] 4. Zkouška v běžícím okně: aktualizace 0,4–0,6 s, kamera, výběr, skryté díly, barvy i poznámky zůstaly
- [x] 5. Plugin: panel parametrů, varianty, kontroly, „Poslat Claudovi“ + jeho testy (12 případů)
- [x] 6. Smyčka parametr → skript → SC (krabička 1,4–1,6 s); poznámky a výběr pro Clauda
- [x] 7. Pohyb a rozpad z `motion.json` / `explode.json` (mimo převody `drive`, klikové mechanismy a volné díly)
- [x] 8. Velký dům bez okna: založení 24 s, změna 2,5–3,5 s (dřív TZB 171 s)
- [ ] 9. Instalace pluginu do uživatelova SC a zkouška člověkem (viz níže)

## Stav a kde navázat (2026-12-13)

Postaveno a otestováno na PC, **nic není v commitu**. Testy: `python viewer/tests/run_all.py` celé prošlo před posledními
úpravami `writer.py` / `records.py`; po nich prošlo `sc_`, guards, conventions, native_tools, determinism, cycle_f0,
project_portable, viewer_smoke. Plugin: `python solidcraft-plugin/build.py --no-cargo` (12 případů).

Plugin 0.1.0 je od 2026-12-13 nainstalovaný v uživatelově SC (jen složka `~/.CAD4Ai/sc-bridge`) a smyčka parametru tam prošla
na `examples/krabicka`.

**První krok příště** (potřebuje uživatele): vyzkoušet rukou dvojklik na parametr (formulář), Message, přepínání záložek;
pak `python viewer/cad4ai.py sc show <dům>.cad4ai` a plynulost.

Pozor: testovací okno SC bez vlastního `LOCALAPPDATA` přepíše `SolidCraft\control\current.port` a uživatelovo okno pak žádný
klient sám nenajde (výchozí port je 27878). Stalo se 2026-12-12, hodnota je vrácená.

Claude na tomto PC spouští CAD4Ai přímo z tohoto repozitáře (cesta v úvodním řádku hooku), takže příkazy i aktualizace po
exportu by měly platit hned (ověřit prvním exportem, kopie v `~/.claude/plugins/cache` změny nemá); nový skill `cad-solidcraft` se načte až v novém chatu. Ostatní ji dostanou vydáním nové verze.

**Známé meze a nápady dál**
- Panel neví o přepnutí záložky, je potřeba Refresh: naslouchač změn nesmí číst soubory.
- Posuvníky: až SC dovolí panely verze 2 pluginům s vlastním kódem.
- Ruční úpravy na telefonu / tabletu a konstrukční plátno zůstávají v našem vieweru.
- Barvy jednotlivých ploch jdou přes STEP (pomalejší čtečka), vzhled v okně neověřen.
- Pohyb (od 3.4.0 u modelu libovolné velikosti): co se hýbe společně, má vlastní soubory (`writer.chunks(group)`), klouby
  jsou v návrhu mezi soubory (`bridge._release` / `_join`), značka v `document.metadata`. Články řetězů
  se od 3.8.0 odvalují (`motion._chain_rows`: posuvný kloub na pomocné komponentě bez těles + rovinný kloub, vazby
  na hnací osu ořezané mezemi kloubů); kabely v řetězu se zatím neohýbají (návrh: rozřezat je při převodu po článcích).
- Plynulé tažení (3.6.1): pohyblivé soubory jsou propojené bez struktury (`bridge._whole`), jinak SC počítá celý návrh
  v každém snímku. Měří se jen v okně: `--new-instance --control 19555`, `SOLIDCRAFT_PROFILE_FRAMES=1`, po kanálu `ui.drag`
  a `control.joint_pose` (čas mezi `generation`). Čas `joint.drive` bez okna o plynulosti nic neříká.
- `cadtools.motion.build` (3.7.0): kloub, kolem kterého se v dosahu nic nezměnilo, jde z cache (`~/.CAD4Ai/cache/motion`),
  studený běh dělí klouby mezi procesy. Dům: export 3 s, studený 22 s (dřív 78 s pokaždé). Nejpomalejší zbývá posuvné HS
  křídlo (15 s: 40 kroků po 35 mm, každý boolean proti rámu).
- „Message“ najde chat podle složky `.CAD4Ai/s-*` nad modelem; ověřeno testem, ne skutečným chatem.
- Klíč v `document.metadata` vzniká při založení; kopie `_sc` složky by sdílela klíč s originálem.

**Co stálo čas (ať se to neopakuje)**
- Výchozí čtečka STEP v SC každé těleso dlouho kontroluje. Rychlá (`cadmpeg`) potichu vynechá odsazené plochy
  a některá tělesa, proto `records.py` bere jen uzavřené těleso se správným objemem.
- `Volume()` z OCCT je u vyskořepených volných tvarů až o 2 % vedle (self-enhance 75).
- Testovací okno SC: `solidcraft.exe --new-instance --control 19555` s vlastním `LOCALAPPDATA` a `APPDATA`, klient s
  `CAD4AI_SC_CONNECT=127.0.0.1:19555`. Uživatelovo okno a nastavení zůstanou nedotčené.
