# Prompt: od promptu k obrazu za co nejkratší dobu

Text pod čarou se vloží jako první zpráva nové session v tomto repozitáři.

---

Zkrať na minimum pevnou režii mezi promptem uživatele a obrazem ve vieweru CAD4Ai. Do cíle se nepočítá přemýšlení
modelu nad konstrukcí. Počítá se všechno, co je u každé změny stejné: nalezení místa, zápis úpravy, spuštění skriptu,
přestavba, uložení, zpráva vieweru, načtení a vykreslení, háčky a kolečka nástrojů navíc.

Pracuj ve smyčce: změř, najdi největší položku, oprav ji, změř znovu. Pokračuj, dokud nejsou splněné cíle, nebo dokud
měřením nedoložíš, proč dál nejde.

## Nejdřív si přečti
- `CLAUDE.md`, `docs/DIRECTION.md` (pilíř P6 a oddíl 4, slepé uličky)
- `benchmark/change_speed/README.md` a `docs/design/2026-12-13-rychlost-zmen.md`: co je hotové a co nepomohlo
- `benchmark/storage/README.md`: binární BREP v SQLite se četl 3x rychleji, zatím nerozhodnuto

## Výchozí stav (2026-12-25, verze 3.35.0, dům V1, 3646 dílů)
Změna je nejmenší možná: `KRYCHLE_A` v `dum.py` (krychle na terase, s ničím nesouvisí).

| Úsek | Ostrý běh s Claudem | Kopie domu, nic jiného neběží |
|---|---|---|
| prompt -> zadaná úprava (3 kolečka nástrojů) | 14 s | - |
| skript, teplý proces | - | 7,4 až 7,5 s |
| skript, první běh | 18,9 s | 13,5 s |
| skript spouštěný z `page.mjs` (viewer běží) | 15 s | 8,2 až 12,2 s |
| uložení -> obraz | nezměřeno | 0,9 až 1,1 s |
| otevření celého domu | nezměřeno | 5,5 s |
| **prompt -> uložený model** | **60 s** | - |

Co je z ostrého běhu jisté:
- Asi 25 s stál export naprázdno. Úprava a spuštění skriptu šly v jedné zprávě jako dvě volání, úpravu pozdrželo
  schvalování, skript přesto proběhl se starou hodnotou a nic na to neupozornilo.
- Druhá přestavba trvala asi 15 s, dvakrát tolik co na kopii. Příčina není známá.
- Na snímku 35 s po uložení svítilo „Loading model…“. Uživatel v té době na stránku klikal, mohl tedy přepínat variantu.
  Neber to jako změřenou rychlost načítání.

## Cíle
| Případ | Teď | Cíl |
|---|---|---|
| dům, změna jednoho nezávislého dílu: spuštění -> obraz | 9 až 13 s | do 3 s |
| dům, širší okno: spuštění -> obraz | 10 až 12 s | do 5 s |
| dům, první změna po pauze: spuštění -> obraz | asi 14,5 s (13,5 + 1) | do 6 s |
| model o několika dílech: spuštění -> obraz | asi 1 s | do 0,5 s |
| režie v ostrém běhu nad tyto časy, bez přemýšlení | nezměřeno | do 2 s |

Cíle jsou odhad, ne změřená mez. Když některý nejde splnit, napiš, co přesně ho drží a kolik to stojí.

## Krok 1: měření, než cokoli zrychlíš
1. Zaveď jednu časovou osu změny: společné ID a časy úseků zadání, start skriptu, předání teplému procesu, import, každá
   fáze stavby, zápis, `expect`, oznámení serverem, stažení, sestavení scény, první snímek s novou geometrií, háček.
   Zapnutá osa nesmí běh znatelně zpomalit.
2. Rozšiř `benchmark/change_speed/` o jeden příkaz, který projde případy z tabulky cílů a vypíše úseky, medián a rozptyl
   aspoň z 5 běhů. Jednotlivé měření drž kolem minuty, případy půjdou spouštět zvlášť.
3. Přidej případ „ostrý provoz“: změna hned po předchozím exportu, kdy na pozadí ještě běží kontroly, viewer je otevřený
   a karta skrytá. Porovnej ho s klidným během.
4. Z přepisu session (`~/.claude/projects/.../*.jsonl`, pole `timestamp`) spočítej, kolik času připadá na nástroje a kolik
   na model. Tohle číslo ukáže, jestli pomáhá i práce na pokynech a háčcích.

## Krok 2: domněnky k ověření, řazené podle očekávaného přínosu
Každou nejdřív potvrď nebo vyvrať měřením.
1. **Skript běží vždy celý.** I s teplým procesem je to nejdelší úsek. Zkus dílčí přestavbu: zjistit, které funkce čtou
   změněný parametr nebo soubor, a ostatním vrátit výsledek z minula. Závislosti sleduj za běhu, nehádej je z textu.
   Při jakékoli nejistotě postav vše.
2. **Úprava a stavba nejsou jeden krok.** Zvaž příkaz, který nastaví parametr skriptu, ověří zápis, spustí stavbu a vrátí
   změněné díly s časem. Odpadne závod mezi úpravou a spuštěním i jedno kolečko. Dnešní `cad4ai set` mění jen
   `parts.json` a `motion.json`. Pro úpravy kódu musí platit totéž: neprovedená úprava nesmí spustit stavbu.
3. **Kontroly předchozího exportu brzdí další stavbu.** Možné vysvětlení 15 s místo 7,4 s. Kontrola domu trvá 60 až 95 s.
   Když ano, ať se při nové stavbě pozastaví nebo zruší a pak doběhne pro nejnovější stav.
4. **Obraz čeká na uložení celého modelu.** Pošli do vieweru změněné díly hned, jak jsou hotové, zápis a historii nech
   doběhnout potom. Náhled musí být poznat od uloženého stavu.
5. **První běh po pauze.** Zahřej teplý proces i data domu už při otevření modelu ve vieweru.
6. **Skrytá stránka se ptá jen jednou za 1,2 s** (`poll()` ve `viewer/appjs/02-model.js`). Ověř, zda to platí i pro panel
   prohlížeče v aplikaci Claude a kolik to přidá.
7. **Kolečka nástrojů.** Může `where` vrátit rovnou soubor, řádek, současnou hodnotu a příkaz ke spuštění, aby
   následovala hned úprava?

## Co se nesmí pokazit
- Výsledek zrychlené stavby je stejný jako výsledek plné: počet dílů, objemy, obálky, umístění, barvy, metadata. Ověř to
  automatickým porovnáním na domě, na `benchmark/models/frezka` a na malém modelu, i pro změnu, která zasáhne mnoho dílů
  (`X_LIVING`).
- Žádná kontrola se nevynechá ani nezeslabí. Smí běžet později. Zpráva musí říct, že ještě neskončila.
- Žádný starý obraz vydávaný za nový: když stavba selže nebo úprava neproběhne, uživatel i Claude to hned vidí.
- Měř na kopii modelu, nikdy na originálu. Soubory domu v `benchmark/models/dum` měň jen po souhlasu uživatele.
- Schvalování a oprávnění v Claude Code neobcházej ani neuvolňuj, i když stojí čas.
- V repozitáři pracují i jiné session: před commitem `git status`, commituj jen svoje soubory.

## Jak pracovat
- Jedna změna, jedno měření před a po, ze stejné chvíle a bez jiné zátěže. Rozdíl menší než rozptyl není zlepšení.
- Co nepomohlo, vrať zpět a zapiš i s číslem do `benchmark/change_speed/README.md`.
- Každá zrychlená cesta má vypínač, jako `CAD4AI_WARM=0`, a test stejného výsledku. Opravená chyba má regresní test.
- Přidej test, který hlídá, že se rychlost nevrátí zpět. Raději ať počítá práci (kolik dílů se stavělo, kolik se
  stáhlo) než sekundy, ty na zatíženém počítači kolísají.
- Testy podle `CLAUDE.md`. Změna sdíleného jádra znamená celou sadu, na pozadí a ne souběžně s měřením.

## Hotovo je, když
- tabulka cílů má u každého řádku změřené číslo před a po a splněno, nebo doložený důvod, proč ne,
- porovnání s plnou stavbou nemá rozdíly a testy procházejí,
- čísla, postup měření a slepé uličky jsou v `benchmark/change_speed/README.md` a pilíř P6 v `docs/DIRECTION.md` je aktuální,
- proběhla jedna ostrá změna zadaná uživatelem a její časová osa je v závěrečné zprávě.

Začni krokem 1 a ukaž uživateli tabulku úseků dřív, než začneš cokoli přepisovat.
