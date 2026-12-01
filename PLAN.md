# CAD4Ai: plán

Stav k 2026-12-01, plugin 1.4.0. Starý plán (0.40.0, ~350 řádků) je v historii gitu (`git show HEAD:PLAN.md`).
Vstupy nového plánu: `Audit-CAD4Ai-2026-12-01.md` (audit chyb nad 1.1.0, nálezy platí i v 1.4.0 – ověřeno u 5 z 7 P1)
a strukturální audit (zjednodušení, „co by stačilo 1/10 příkazů“), který běží po subsystémech.

## Pravidla
1. Nic kritického se nemaže bez výslovného potvrzení.
2. Před škrtáním zafixovat měřítka: testy (`viewer/tests/run_all.py`), benchmark chyb (14/17), čas cyklu.
3. Jedna sdílená funkce místo mnoha kopií; opravy dělat u společné příčiny, ne po nálezech.

## Strukturální audit, průběh

### Subsystém 1: kontroly a cache (hotovo mapování, opravy K1–K3 rozpracovány)
Mrtvého kódu je málo (jen `famreg.sizes_sorted`, `install.import_lines`). `lib_*` jsou katalogové rodiny, ne duplicita
`screws.py` / `motion.py`. Skutečný nález: stejné věci postavené mnohokrát.

| ID | Nález | Oprava | Řeší z auditu chyb |
|---|---|---|---|
| K1 | ~34 ručně psaných atomických zápisů (`os.replace` ve ~20 souborech); zámek jen v `core.lock` pro cache, ukládání modelu, historie a selflog bez zámku | jeden `atomic_write` + zámek na model (`cadtools/fsutil.py`), použít v `native`, historii, selflogu | P1 souběh `.cad4ai`, P1 restore historie, P2 selflog ID |
| K2 | klíč cache (`core.file_key`) nezná `.parts.json` / `.motion.json`; 4 nezávislé cache s vlastními klíči (`core.cached`, páry v `collide`, `digest.remember`, `cached_part`) | identita vstupů (model + parts + motion) v `file_key`; slití mechanismů až druhý krok | P2 stará hmotnost po změně materiálu, P2 `function` bez revize motion |
| K3 | selhání kontroly se změní na text `skipped…`, `ok` zůstane True a výsledek se uloží (`function.check`, `retain`, `joints`, `collide`, `fem`) | čtyřstavový výsledek `ok / fault / skipped / error`, `core.cached` neukládá `error` a `skipped` | P1 „OK po selhání výpočtu“, P1 kolize „bez kolize“, P1 FEM `NaN` |
| K4 | ~15 modulů si načítá model samostatně přes `core.load(step)` | změřit, zda to stojí čas; jen kandidát | |

Hotovo ve větvi `fix/checks-cache-contract`: K1 (zámek a `atomic_write` v native, selflog, restore), K2 (klíč cache), K3 (neúplný
výsledek v collide, function, joints, retain, access, expect, FEM, verify), bezpečné pořadí uložení parametrů.
Zbývá: slití čtyř cache (měřit nejdřív), K4, ruční `os.replace` v `canvas.py`, `motion.py`, `retain.py`, `cc_hook.py`.

### Subsystém 2: uložení a historie (mapování hotovo, opravy hotové)
Změřeno: historie na tomto PC 88 MB celkem, sdílený pool tvarů 1–14 MB na model, `history.keep` = 30.

| ID | Nález | Rozhodnutí |
|---|---|---|
| H1 | `snapshot_if_changed` kopíroval tvary bez zámku modelu; souběžné uložení ho mohlo tiše přeskočit (`FileNotFoundError` → `None`) | hotovo: nová verze se kopíruje pod zámkem modelu; neměnný stav se pozná bez zámku (poll) |
| H2 | pořadí zámků model → `LOCK` musí být všude stejné (restore drží zámek modelu a volá snapshot) | hotovo, test proti deadlocku |
| H3 | `write_json` psal do pevného `path + ".tmp"`: dvě vlákna si šlapala po souboru | hotovo: `atomic_write` s vlastním názvem |
| H4 | ruční kopie souboru s dočasným souborem v `project.copy_native_version` a `srv_runner.copy_preview_file` | hotovo: `fsutil.atomic_copy`, ~35 řádků pryč |
| H5 | sdílený pool tvarů historie se po mazání verzí neuvolňuje (P3 z auditu) | **neděláme**: při 88 MB celkem a limitu 30 verzí je přínos malý a úklid sdíleného poolu je riziko (souběh s rozpracovaným snapshotem). Vrátit se, až historie přeroste ~1 GB |

### Další subsystémy (nezačato)
viewer (`appjs/*`, `canvas`, `sketch`), hooky a pokyny (`register.tsx`, `cc_hook.py`, README, skill), katalogové knihovny
(`lib_*`, `strojtab`).

## Backlog z auditu chyb (pořadí podle návrhu)
1. `/CAD4Ai`: `context` z `register.tsx:868` jako seznam řetězců (+ test v CI).
2. K3 čtyřstavový kontrakt (včetně rozborky: ověřit celou dráhu, výjimka = neověřeno).
3. K1 zámek + oprava restore (zdroj ověřit před zálohou současného stavu).
4. Viewer: identitu modelu přepínat až po úspěšném načtení (`02-model.js:286`); atomické dávky plátna.
5. K2 klíče cache podle skutečných vstupů.
6. P2/P3 položky z `Audit-CAD4Ai-2026-12-01.md` sekce 2.
