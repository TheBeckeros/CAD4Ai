# Dashboard k SolidCraftu: prováděcí plán

> Provádí se v jedné relaci, úkol po úkolu (superpowers:executing-plans). Zaškrtávej hotové kroky.

**Cíl:** preview bez 3D jako okno vedle SolidCraftu (SC), propojené přes jedno trvalé spojení.

**Spec:** [2026-12-13-dashboard-solidcraft-design.md](../specs/2026-12-13-dashboard-solidcraft-design.md) (schváleno 2026-12-13)

## Platí pro všechny úkoly
- SC 0.62+, nejvýš 16 spojení najednou (změřeno: 8 klientů). Naše procesy drží dohromady jedno trvalé (`sc/serve.py`).
- Soubory měnit nástrojem Edit, ne skriptem. Texty v UI a kód anglicky.
- Testy proti oknu uživatele nic nemění: jen čtení. Vlastní testovací okno potřebuje vlastní `LOCALAPPDATA`.
- Hotový úkol: `python viewer/tests/run_all.py`, commit, push, vydání (oprava = patch, nová funkce = minor).

## Na co si dát pozor
- SC se zavře a znovu otevře, zatímco trvalé spojení žije: další použití se musí připojit znovu (úkol 1).
- Změna modelu přijde, když je SC plný: nesmí se ztratit, dožene se po uvolnění (úkol 1).
- Dashboard nad modelem STL/STEP bez `.cad4ai`: nabídnout běžné preview, ne prázdný seznam (úkol 2).
- Dva díly stejného tvaru i jména: výběr označí všechny výskyty, ne náhodný (úkol 3).
- Druhý klik na tlačítko Dashboard: neotevírat druhé okno (úkol 4).

## Úkol 1: pravdivá hláška a trvalé spojení
Soubory: `viewer/cadtools/sc/{client,bridge,serve,panel}.py`, test `viewer/tests/test_sc_bridge.py`

Rozhraní pro další úkoly:
- `client.Busy(Unavailable)`: SC běží, ale nemá volné spojení. `Client.alive() -> bool`.
- `client.Shared(opener=Client)`, `.use(folders)` (kontext, vrací Client), `.close()`.
- `bridge.pool`: `Shared` v procesu `serve`, jinde `None`. `bridge._connect(folder)` ho použije sám.
- `serve.request(key, do)`: předání práce procesu `serve`; `do` je `sync` nebo `show`.

**Hotovo 2026-12-13 (3.2.1).** Navíc ověřeno na odděleném okně SC: předání při plném SC, dohnání 1,8 s po uvolnění,
nové spojení po restartu SC; použití drženého spojení 0,04 s.

- [x] Testy: `test_connection` (jedno otevření pro víc použití, nová složka = nové spojení se všemi složkami, mrtvé
      spojení se obnoví, vnoření stejným vláknem) a `test_busy` (sync při plném SC předá `request-sync.json`; proces ho
      dožene; pauza roste 5 → 60 s; `resolve` při plném SC nepíše do souboru poznámek).
- [x] Spustit, musí selhat.
- [x] `Busy` poznat podle odpovědi SC („as many connections as it takes“), ne podle chybějícího `assistant_list`.
- [x] `Shared`, `pool`, předávání a dohánění; `save` v panelu přizná, že návrh neuložil.
- [x] Testy projdou; `Client()` proti plnému oknu uživatele vrátí `Busy`.

## Úkol 2: dashboard bez 3D
Soubory: `viewer/server.py` + `viewer/srv_base.py` (`/api/partslist`), nový `viewer/appjs/18-dash.js`, `01-core.js`,
`02-model.js`, `03-view.js`, `06-parts.js`, `viewer.html`, testy `test_partslist.py`, `test_viewer_smoke.py`

- `/api/partslist?path=` → `{parts: [{name, path, color, bbox: [6], vol, area, faces}]}` jen z `manifest.json`;
  `bbox` je ve světě (8 rohů tvaru přes matici instance). Cizí formát: 415 s textem.
- `const DASH = new URLSearchParams(location.search).has('dash')` v `01-core.js`.
- `buildLightPart(src, i)` vrátí stejná pole jako `buildPart` s prázdnou geometrií a `an = {faces: {length}, edges: [],
  volume, area}`; `loadModel` si podle `DASH` vybere zdroj.
- `DASH`: žádný `WebGLRenderer`, žádná smyčka snímků; CSS třída `dash` skryje prvky, které dělá SC.
**Hotovo 2026-12-13 (3.3.0).** Proti plánu: rozměry dílů prověřuje vlastní malý model v `test_partslist.py`; STEP se
jednou převede a ukáže také (415 jen pro STL); velké modely začínají se sbalenými podsestavami.

- [x] Test serveru (`test_partslist.py`): jména jako ve 3D, rozměry po otočení, součet objemů, STEP, STL, chybějící model.
- [x] Kouřový test `?dash=1`: díly a okno System bez chyby v konzoli, žádný dotaz `/api/meshcache`. Šířka 360 px,
      náhled a uložení parametru, poznámka, Checks a Compute vyzkoušené ručně v prohlížeči.
- [x] Měření na domě (3173 dílů): 1,4–1,6 s. První dotaz na nikdy neotevřený model trvá déle (dům s prázdnou historií
      39 s): server ukládá jeho verzi do historie, stejně jako pro běžné preview.

## Úkol 3: sledování SC
Soubory: `sc/serve.py`, `sc/bridge.py`, `viewer/server.py`, `appjs/18-dash.js`, `test_sc_bridge.py`

**Hotovo 2026-12-13 (3.5.0), kód v `sc/dash.py`.** Dashboard má vlastní server na portu 8768 a stav ve složce
`~/.CAD4Ai/sc-live/`. SC tají cestu návrhu mimo složky povolené spojení (`path: null`), proto se povolují složky všech
modelů ze `sc-models.json`.

- [x] Měřeno na frézce (1130 dílů, 33 souborů) místo domu: jména těles v SC jsou 1:1 naše, i u stejnojmenných dílů
      (`SROUB~2`). Výběr a jeho čtení kolem 0,1 s. Na domě neměřeno.
- `GET /api/sc/state` → `{ok, reason?, model?, selected: [jméno dílu]}`; dotaz označí, že dashboard žije (platí 10 s).
- `POST /api/sc/select {parts: [jméno]}`.
- `serve` čte `document.list` a `selection.get {detail: false}` jednou za sekundu, jen když dashboard žije; stav píše do
  `~/.CAD4Ai/sc-live.json` (mimo složku, do které smí plugin).
- [x] Testy s bezokenním SC (`test_sc_dash.py`): výběr → jméno dílu a zpět, cizí návrh, plný SC.

## Úkol 4: tlačítka v SC a okno
Soubory: `solidcraft-plugin/src/src/lib.rs`, `cad4ai/plugin.json`, `cad4ai/icons/*.svg`, `sc/panel.py`, `README.md`,
`skills/cad-solidcraft/SKILL.md`

- [x] `panel.dashboard(key, model, req)`: otevře model na serveru preview a okno `msedge|chrome --app=<url>`, jinak
      výchozí prohlížeč; když dashboard žije (`sc-live`), jen přepne model.
- [x] Vstup `dashboard` (bez dialogu) + sloty `ribbon`/`Model` a SVG ikony. Popisky „CAD4Ai window“, „Save model“
      („Dashboard“ se na tlačítko nevešel). Kvůli limitu 32 vstupů je `step-row` součástí `step-next`.
- [x] `python solidcraft-plugin/build.py` (RUST_TOOLCHAIN=+1.99.1; 38 testů), snímek ribbonu v odděleném profilu.
- [ ] Přeinstalace panelu 0.3.0 u uživatele s jeho souhlasem.
