# Dashboard k SolidCraftu: návrh

Stav: schváleno 2026-12-13. Postup: [prováděcí plán](../plans/2026-12-13-dashboard-solidcraft.md).

## Proč
SolidCraft (SC) je hlavní okno na model. Náš panel v něm neodpovídá CAD preview ikonami ani členěním a udělat to v něm
nejde: prvky panelu kreslí SC, záložky jsou jen text a posuvníky plugin s vlastním kódem nesmí. Preview to všechno má,
ale kreslí podruhé tentýž model a na velkých sestavách se seká.

## Cíl
Preview bez 3D jako úzké okno vedle SC: stejné ikony a členění jako dnes, žádné načítání sítě.

**Není cílem:** nahradit běžné preview (zůstává pro tablet, plátno a práci bez SC), kreslit do SC, měnit vzhled SC.
**Selhání by bylo:** dvě různá UI, která se musí udržovat zvlášť. Dashboard je proto režim téže stránky, ne nová stránka.

## Zvažované cesty
- A) Jen panel v SC s ikonami a ribbonem: nejmíň práce, ale bez posuvníků a bez našeho členění.
- **B) Dashboard + tlačítka v SC: vybráno uživatelem 2026-12-13.**
- C) Dashboard bez úprav SC: v SC by zůstal dnešní panel a dvě UI vedle sebe.

## Co uživatel uvidí

    ┌ SolidCraft ───────────────────────┐┌ CAD4Ai ──────────────┐
    │ Model │ … │ Plugins:              ││ Open Save Pack Export│
    │  [Dashboard] [Uložit] [Zpráva]    ││ hledat díl…        ▣ │
    │                                   ││ ▾ Rám              ⚙ │
    │            3D model               ││    BEAM_L          ◷ │
    │                                   ││    SCREW_XR  ◄ výběr ◉ │
    │                                   ││ ─── Parametry ───    │
    │                                   ││ GRIP_L  ──●──  80 mm │
    └───────────────────────────────────┘└──────────────────────┘

**Dashboard**
- Jeden sloupec a svislá lišta ikon z preview. Použitelný od šířky 360 px.
- Zůstává: díly, parametry s posuvníky, varianty, verze, poznámky, Checks, Compute, Insight, Self-enhance, nastavení,
  Open / Save / Pack and Go / Export, záložky modelů.
- Skryté, protože to dělá SC: pohledy a zobrazení, výběr, měření, řez, analýza ploch, značky a malování, snímek, pohyb;
  u dílu také oko, barva a průhlednost.
- Rozpad zůstává jako seznam kroků; krok se ukáže v SC, jako to dnes dělá panel.

**V SC**
- Tři tlačítka s vlastními ikonami ve skupině Plugins na kartě Model: **Dashboard**, **Uložit**, **Zpráva**.
- Oprava proti původnímu nápadu: žádné vlastní pracovní prostředí. Přepnutí do něj by schovalo karty Model a Inspect,
  tedy i měření a řez, kvůli kterým je SC otevřený.
- Dnešní panel zůstane beze změny, dokud se dashboard neosvědčí. Pak se zmenší na stav a parametry (samostatný krok).

**Propojení**
- Přepnutí návrhu v SC přepne dashboard. Návrh, který není z CAD4Ai, nechá dashboard na posledním modelu a řekne to.
- Klik na díl v dashboardu ho označí v SC; výběr v SC zvýrazní díl v seznamu a posune na něj.
- Bez spojení funguje dashboard dál, jen nahoře stojí důvod a co s ním.

## Překážka nalezená při návrhu: plná spojení
SC 0.62 přijme najednou 16 spojení. Každý otevřený chat Clauda (i Codex) se zapnutým MCP serverem SolidCraft drží místo
po celou dobu. Změřeno 2026-12-13: u uživatele obsazených všech 16, náš proces byl odmítnut; v testovacím okně se vešlo
8 klientů (jeden tedy zjevně bere dvě spojení). Důsledky dnes: nejde aktualizace
modelu v SC ani panel a naše hláška tvrdí „SolidCraft is not running“, což není pravda.

Návrh:
1. Pravdivá hláška: „SolidCraft má obsazená všechna spojení, zavři nepoužívané chaty“.
2. Proces `sc/serve.py` si drží **jedno trvalé spojení** pro dashboard i aktualizace, místo nového pro každou akci.
   Při výpadku ho obnovuje s prodlužující se pauzou.
3. Doporučení uživateli, ne zásah pluginu: vypnout MCP server SolidCraft v chatech, které ho nepotřebují. CAD4Ai ho
   nepoužívá, má vlastní klient.

## Jak (rozhodnutí)
1. **Režim stránky:** `viewer.html?dash=1`. Server ani běžná adresa se nemění.
2. **Díly bez sítě:** nová cesta serveru `/api/partslist` čte jen `manifest.json` (jméno, cesta v sestavě, barva, poloha,
   rozměry, objem, plocha). Stránka z ní postaví díly s prázdnou geometrií, takže seznam, hledání, hmotnost a Insight
   běží na stejném kódu. Modely STL a STEP bez `.cad4ai` v dashboardu nabídnou otevření v běžném preview.
3. **Bez vykreslování:** v režimu dash se nevytvoří WebGL a neběží smyčka snímků.
4. **Stav SC:** `serve.py` čte přes trvalé spojení `document.list` a `selection.get` (bez detailů) jednou za sekundu, jen
   když je dashboard otevřený, a výsledek dává serveru. Označení dílu jde opačně přes `select.set`.
5. **Okno:** tlačítko Dashboard zapíše požadavek jako dnešní tlačítka panelu; `serve.py` otevře Edge nebo Chrome v režimu
   aplikace (bez adresního řádku), jinak výchozí prohlížeč. Otevřené okno se znovu neotvírá. Vedle SC si ho uživatel
   přichytí sám.
6. **Tlačítka v SC:** sloty v `plugin.json`, ikony SVG v balíčku v paletě SC, bez dialogu (`x-solidcraft-dialog: false`).

## Pořadí
| krok | výsledek | hotovo, když |
|---|---|---|
| 1 | pravdivá hláška a trvalé spojení | test s plným SC; aktualizace i panel jedou přes jedno spojení |
| 2 | dashboard bez 3D | dům (4600 dílů) ukáže seznam do 2 s; žádný požadavek na síť modelu |
| 3 | sledování návrhu a výběr oběma směry | změna výběru v SC je v dashboardu do 1,5 s |
| 4 | tlačítka v SC a okno aplikace | plugin projde `plugin check` a vlastními testy, pak instalace u uživatele |

Po každém kroku `python viewer/tests/run_all.py`; stránka v režimu dash dostane vlastní kouřový test.

## Neověřené
- Výběr dílu, který je v sestavě víckrát nebo leží v odkazovaném souboru (dům): názvy těles v SC se mohou lišit od
  našich. Ověřit na začátku kroku 3; nepůjde-li to spolehlivě, označí se všechny výskyty.
- Vzhled našich ikon v ribbonu SC je vidět až po instalaci.
- Instalace nové verze pluginu chce souhlas uživatele v SC.
