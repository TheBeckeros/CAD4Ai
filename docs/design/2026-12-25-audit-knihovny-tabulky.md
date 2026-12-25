# Úkol: audit a návrh vylepšení všeho kolem knihoven dílů v CAD4Ai

Pracuješ ve složce C:\Users\alber\Documents\CAD4Ai. CAD4Ai je plugin, se kterým Claude navrhuje strojní díly a sestavy
(CadQuery skripty, formát .cad4ai, 3D viewer, kontroly po exportu). Zjisti, jak dobře fungují knihovny dílů a všechno,
co na ně navazuje, a navrhni úpravy s největším přínosem pro náš cíl.
Toto je audit. Soubory pluginu neměň, necommituj a nic nemaž.

## Cíl, kterým vše poměřuj
CAD4Ai má být univerzální nástroj, který z Clauda udělá nejlepšího konstruktéra a designéra na světě. Navrhuje skutečné
výrobky: díly jdou vyrobit nebo koupit, smontovat a servisovat, fungují a dobře vypadají, a to rychlostí rozhovoru.

Knihovna k tomu přispívá tím, že Claude nevymýšlí rozměry z hlavy. Použije díl, který existuje, dá se levně koupit, má
nářadí i protikus a je zaměnitelný. Pořadí volby:
1. díl z knihovny tak, jak je;
2. díl z knihovny a okolí přizpůsobené nejbližší normalizované velikosti;
3. upravený normalizovaný díl s poznámkou;
4. vlastní díl jen se skutečným důvodem ("custom_reason" v parts.json).

Ideální stav: Claude napíše, co potřebuje, a dostane správný díl ve správné velikosti, s ověřenými rozměry, správnou
dírou nebo uložením v protikusu, kosmetickým závitem, zajištěním a položkou do kusovníku. Když udělá chybu, plugin ji
najde sám a řekne, jak ji opravit.

## Co si přečti nejdřív
- CLAUDE.md (pravidla práce v repozitáři) a docs/DIRECTION.md (směr, pilíře, slepé uličky; hlavně pilíř P2 a krok F4)
- skills/cad-tools/SKILL.md a library.md (co o knihovně ví Claude při návrhu)
- docs/design-rules.md, hlavně pravidlo 21
- viewer/cadtools/: famreg.py, parts.py, std.py, lib_*.py, screws.py, threads.py, strojtab/, standard.py, alike.py,
  fits.py, retain.py, access.py, joints.py, collide.py, lint.py, bom.py, libscan.py, userlib.py, vendor.py
- viewer/tests/: test_library_*.py, test_lib_motion.py, test_standard.py, test_strojtab.py, test_userlib_codes.py
- examples/knihovna (katalog) a examples/sestava_knihovny (každá rodina jednou ve své funkci)
- výstup `python viewer/cad4ai.py self-enhance review` (už známé problémy; navazuj na ně, neopisuj je)

## Výchozí zjištění z 25. 12. 2026
Ber je jako stopy. Každé nejdřív ověř na současném kódu; může být opravené nebo nepřesné.
- Registr má 137 rodin. 127 z nich má stav "unverified", 5 "catalogue" a 5 "typical".
- 49 rodin nemá žádný nástroj pro protikus. U některých je to v pořádku (podložky), u jiných to může být mezera.
- place() bez parametru anchor selže u 7 rodin: DIN 938, 939, 835, 940, ISO 1234, DIN 71752, DIN 3760.
- Nástroj "hole" u ISO 1051, DIN 661, ISO 15977, ISO 2341 A/B a ISO 1234 řeže na opačnou stranu, než kam míří dřík.
- Díra vyříznutá ručně ve velikosti vrtáku pro závit zůstane bez kosmetického závitu a žádná kontrola to neřekne.
  Totéž platí pro vnější závity na vlastních dílech.
- Kontrola kolizí hlásí některé správné závity jako kolizi, když z názvu nepozná velikost (ISO 7379, KM matice,
  snímač M12x1, vlastní závitový čep).
- Dřívější měření: tabulky strojtab nepoužil ani jeden ze 102 skriptů modelů. Zjisti, jak je to dnes.
- Uživatel má 9 vlastních rodin v ~/.CAD4Ai/library/families. Orientace na začátku relace je podle DIRECTION.md neuvádí.

## Co prověřit
1. SPRÁVNOST ROZMĚRŮ. Porovnej knihovnu se strojtab a s důvěryhodnými zdroji. Začni tím, co se používá nejčastěji a kde
   chyba nejvíc škodí: díry pro závit, průchozí díry, zahloubení, ložiska, pera, pojistné kroužky, těsnění. Uveď
   odchylky s hodnotami a zdrojem. Navrhni, jak dostat rodiny ze stavu "unverified" do ověřeného stavu a co udělat
   strojově. Hodnotu, kterou nelze doložit, neoznačuj za ověřenou.
2. GEOMETRIE. Platná tělesa v celém rozsahu velikostí, nejen u ukázkového kódu: krajní velikosti, nesmyslné délky,
   orientace, kotvy, jednotné osy, složené díly z více těles, barvy.
3. PROTIKUSY. Pro každou rodinu: jaký protikus ve skutečnosti potřebuje, má ho, řeže na správnou stranu a do správné
   hloubky? Zkoušej dvojicí: vyřízni protikus, vlož díl a změř překryv i vůli.
4. ZÁVITY. Celá cesta od kódu dílu po obrázek ve vieweru: průměr, hloubka, výběh, stoupání, jemné závity, závit
   v protikusu, na vlastních dílech, po otočení a po dalším řezu.
5. SPOJE JAKO CELEK. bolt_joint a podobné šablony: délka šroubu, délka zašroubování, podložky, materiál, přístup
   nářadí, pojištění proti povolení. Kde chybí šablona pro běžnou skupinu, například uložení ložiska, hřídel s nábojem
   na peru, čep se závlačkou, lineární vedení se šrouby nebo motor s přírubou?
6. ZAJIŠTĚNÍ A FUNKCE. Poznají kontroly nezajištěné ložisko, chybějící šrouby v montážních dírách, špatně otočené
   těsnění nebo přeurčené uložení? Co přehlédnou a kde hlásí planý poplach?
7. VÝBĚR DÍLU. Umí plugin poradit, KTERÝ díl zvolit podle zatížení, otáček, životnosti, prostředí a ceny, nebo jen
   vykreslí zadaný kód? Co by tu dalo největší skok kvality?
8. NALEZENÍ. Zadej "std find" a "can" aspoň 40 běžných dotazů česky i anglicky, tak jak mluví uživatel ("čep do
   vidlice", "něco proti vypadnutí hřídele"). Změř, kolikrát je správná rodina první a kolikrát v první trojici.
9. SKUTEČNÉ POUŽITÍ. V modelech a skriptech na tomto PC změř, které rodiny, nástroje a tabulky se používají, které
   nikdy, a kde Claude modeloval ručně něco, co knihovna má. U nepoužívaných zjisti příčinu: neznalost, složitá
   syntaxe, chyba, nebo zbytečnost?
10. CHYBĚJÍCÍ RODINY. Navrhuj jen normalizované nebo běžné katalogové díly, které se používají široce a mají zdroj
    rozměrů. Seřaď je podle toho, jak často chyběly ve skutečných modelech. Více velikostí ve stávající rodině má
    přednost před novou rodinou.
11. VLASTNÍ RODINY A DÍLY VÝROBCŮ. Jak snadné je přidat vlastní rodinu nebo cizí STEP, ověřit ji a najít příště?
12. OD MODELU K NÁKUPU. Je kusovník použitelný k objednání: norma, velikost, materiál, pevnostní třída, povrch, počet?
13. RYCHLOST. Čas vložení dílu, studeného a opakovaného načtení knihovny a velké sestavy.
14. ARCHITEKTURA. Duplicitní zdroje hodnot (std, strojtab, lib_*), staré cesty vedle registru, mrtvý kód, chybějící
    testy. Hlídají testy vlastnosti všech rodin najednou, nebo jen jednotlivé příklady?

## Jak pracovat
- Měř, neodhaduj. Ke každému nálezu patří příkaz nebo malý skript, který ho zopakuje, a jeho skutečný výstup.
- Skripty piš jen do dočasné složky mimo repozitář. Dlouhé zkoušky rozděl a pouštěj souběžně.
- Rozlišuj: OVĚŘENO (změřil jsem), PRAVDĚPODOBNÉ (z kódu) a DOMNĚNKA. Napiš také, co jsi neprověřil a proč.
- U každého hlášení kontroly nejdřív ověř, zda nejde o planý poplach.
- Mysli samostatně. Přines aspoň tři nápady, které v tomto zadání nejsou, a řekni, kde se zadání nebo stávající směr
  podle tebe mýlí. Nekývej.
- Neprocházej znovu slepé uličky z DIRECTION.md, pokud nemáš nové měření.

## Pravidla pro návrhy
- Schopnost není hotová, dokud se nedostane ke Claudovi ve chvíli, kdy ji potřebuje, a číslo neukáže, že se používá.
  Nejdřív se ptej, zda něčemu existujícímu jen nechybí tahle cesta.
- Přednost má to, co funguje samo: výchozí chování, pak automatická oprava nebo kontrola, až nakonec text v návodu.
- Oprav celou třídu chyb, ne jeden případ. Místo sedmi kotev navrhni pravidlo a test přes všechny rodiny.
- Plugin zůstává štíhlý. U každého přidání řekni, co by šlo zjednodušit nebo sloučit. Mazání jen navrhni se seznamem.
- Nic nesmí záviset na Blenderu.
- Automatická oprava nesmí tiše změnit záměr konstruktéra. Popiš, kdy se provede a jak se ohlásí.

## Co odevzdat (česky, srozumitelně i pro člověka, který nečte kód)
1. SHRNUTÍ do 10 vět: v jakém stavu knihovny jsou, co nejvíc brání cíli a co udělat jako první.
2. TABULKA STAVU: 14 oblastí výše, známka 1 až 5, hlavní důkaz, největší mezera.
3. NÁLEZY podle závažnosti. U každého: co je špatně, důkaz, dopad na navržený výrobek, příčina, míra jistoty.
4. NÁVRHY, nejvýš 15, seřazené podle přínosu k pracnosti. U každého:
   - co se změní pro uživatele a pro Clauda, na jednom konkrétním příkladu před a po;
   - pilíř z DIRECTION.md, dotčené soubory, pracnost (malá, střední, velká) a riziko;
   - hypotéza a měřítko: jaké číslo dnes a jaké po úpravě;
   - test, který dnes selže a po úpravě projde;
   - proč to nestačí vyřešit něčím, co už existuje.
5. PLÁN ve třech vlnách: rychlé opravy chyb, zpřístupnění toho, co už máme, nové schopnosti. Vyznač závislosti.
6. CO NEDĚLAT: nápady, které jsi zvážil a zamítl, s důvodem.
7. OTÁZKY PRO UŽIVATELE: jen rozhodnutí, která opravdu patří jemu, s tvým doporučením.

Než odevzdáš, projdi své návrhy jako přísný oponent. Vyškrtni ty, které nemají důkaz, neposouvají cíl nebo jen přidávají
text. Pak skonči a počkej na schválení. Žádnou úpravu nezačínej.

# DRUHÁ ČÁST: strojnické tabulky (cadtools.strojtab)

Udělej stejný audit i pro strojnické tabulky. Platí stejný cíl, způsob práce, pravidla pro návrhy i zákaz úprav.
Hlavní otázka: jak tabulky povýšit, aby jejich existence byla co nejvíc znát na navržených výrobcích?

## K čemu tabulky mají být
Knihovna dílů odpovídá na otázku "jak ten díl vypadá". Tabulky mají odpovědět na otázky konstruktéra: "jakou velikost
zvolit, jak má vypadat okolí dílu a vydrží to". Dnes hlavně popisují rozměry prvků.
Ideální stav: Claude nemusí vědět, že tabulky existují. Řekne "hřídel 25 s ložiskem 6205, perem a pojistným kroužkem"
a dostane správné osazení, zápich, drážky a vůle. Když rozměr napíše ručně a špatně, plugin to po exportu najde
a nabídne správnou hodnotu se zdrojem.

## Co si přečti navíc
- viewer/cadtools/strojtab/README.md, light.py, full/*.py (hlavně FIXES, UNCERTAIN a defaults.py), validate.py
- moduly, které tabulky používají: standard.py, retain.py, prim.py, screws.py, std.py, lib_motion.py, lib_pins.py
- příbuzné moduly: fits.py (uložení), sheet_rules.py (plech), fem.py, dfm.py, drawing.py
- viewer/tests/test_strojtab.py, test_library_tables.py, test_standard.py

## Výchozí zjištění z 25. 12. 2026 (stopy, nejdřív je ověř)
- Tabulky vycházejí z knihy Leinveber, Vávra: Strojnické tabulky (Albra 2003). light.py má 62 veřejných funkcí,
  full/ obsahuje všechny sloupce se stranou v knize.
- Použití je nízké. Hrubé hledání ve složce Dokumenty našlo strojtab ve 14 z 664 skriptů. V obou číslech jsou i kopie
  a zálohy; po jejich odečtení zbývají jen asi 3 až 4 skutečné projekty. Nejčastější byla volání bearing, circlip,
  profile_bar a key. Spočítej to znovu bez kopií.
- validate.py hlásí 0 chyb, ale zároveň 30 rozdílů proti knihovně dílů, a to jen jako INFO. Příklad: pero 6x6 má
  v náboji hloubku 2,8 mm podle knihovny (DIN 6885) a 2,5 mm podle knihy (ČSN). Prověř, zda kontrola standard.py
  neposuzuje podle jedné hodnoty drážku vyříznutou podle druhé a zda Claude nedostává dvě různé správné odpovědi.
- full/defaults.py (vůle, kde tabulky mlčí) byl návrh čekající na schválení. Zjisti, zda se přesto používá.
- Materiály, tolerance, výpočty, výkresy, obrábění a nástroje byly z knihy záměrně vynechány, protože účelem byla
  geometrie. Posuď, zda to pro dnešní cíl ještě platí.
- 7 veřejných funkcí nemá popis: woodruff, washer, spring_washer, timing_center_distance, shaft_end, center_hole,
  cut_circlip_groove.

## Co prověřit
T1. SPRÁVNOST. Vzorek hodnot z každé oblasti porovnej s nezávislým zdrojem. Přednost mají hodnoty označené jako nejisté
    a hodnoty, na kterých závisí nejvíc modelů. Zachytí validate.py chybu přepisu? Vlož do kopie dat záměrné chyby
    a spočítej, kolik jich najde.
T2. AKTUÁLNOST NOREM. Kniha je z roku 2003. Které normy jsou nahrazené a kde to mění rozměr nebo označení, podle kterého
    se díl objednává? Uveď nahrazení se zdrojem; když ho nedoložíš, označ to jako neověřené.
T3. JEDEN ZDROJ PRAVDY. Kde všude je stejná hodnota zapsaná víckrát (strojtab, std, lib_*, fits, kontroly)? Navrhni,
    který zdroj platí, jak zacházet s rozdílem ČSN, DIN a ISO a jak rozpor zachytí test.
T4. PROČ SE NEPOUŽÍVAJÍ. Najdi ve skutečných modelech ručně psané drážky, zápichy, osazení, zahloubení a sražení.
    Porovnej je s tabulkou: kolik jich je, kolik je špatně a o kolik? To je skutečná hodnota tabulek v číslech.
    Zjisti příčinu: neznalost, názvy funkcí, složité volání, nebo chybějící oblast?
T5. CESTA K POUŽITÍ. U každé z 62 funkcí urči nejlepší cestu: a) použije se sama uvnitř dílu nebo šablony,
    b) hlídá ji kontrola po exportu, c) Claude ji volá sám, d) není potřeba. Přednost má a) před b) a b) před c).
T6. CELÉ PRVKY MÍSTO ČÍSEL. Posuď funkce, které z jednoho zadání vytvoří hotový prvek: osazený hřídel podle seznamu
    toho, co na něm sedí, uložení ložiska v tělese, náboj s drážkou, řemenový nebo řetězový převod s osovou
    vzdáleností. Které tři by v dosavadních modelech ušetřily nejvíc práce a chyb?
T7. OD ROZMĚRŮ K ROZHODOVÁNÍ. Posuď přínos a pracnost: volba velikosti podle zatížení, životnost ložiska, únosnost
    šroubu, pera, čepu a svaru, utahovací moment, průhyb hřídele, dovolená napětí, tolerance a uložení, drsnost.
    Vyber jen to, co umí změnit návrh. U výpočtů uveď předpoklady, meze platnosti a jak se výsledek ověří na
    řešených příkladech. Výsledek nesmí budit dojem jistoty, kterou nemá.
T8. ZPĚTNÁ KONTROLA HOTOVÉHO MODELU. Které tabulkové prvky pozná standard.py podle tvaru, které mine a kolik má
    planých poplachů? Navrhni další podle četnosti ve skutečných modelech.
T9. MIMO TABULKU. Co Claude udělá, když dostane NotInTable? Pomůže mu chyba zvolit správnou normalizovanou velikost,
    nebo tabulku obejde vymyšleným číslem?
T10. DOHLEDATELNOST. Dostane se zdroj hodnoty (norma, strana, ověřeno nebo neověřeno) až k uživateli, do kontroly
    a do výkresu, aniž by zahltil výstup?
T11. VYHLEDÁNÍ. Zadej aspoň 25 dotazů česky i anglicky ("jak hlubokou drážku na pero 30", "osazení pro 6204") a změř,
    jak často vede hledání rovnou ke správné funkci.
T12. DALŠÍ OBLASTI A ZDROJE. Co v tabulkách chybí nejvíc podle skutečných modelů, včetně 3D tisku, hliníkových
    profilů, plechu a svařování? Doplňuj jen oblasti s doložitelným zdrojem.

## Zvláštní pravidla pro tabulky
- Hodnotu nikdy nedoplňuj z paměti ani interpolací. Bez zdroje ji označ jako neověřenou.
- Kniha je chráněná autorským právem a plugin je veřejný. Nepřenášej do něj texty, obrázky ani skeny stran.
- Další funkce sama o sobě není zlepšení. Nejdřív ukaž, jak se dostane do použití to, co už existuje.
- Najdi společná řešení s knihovnou dílů. Díl, jeho protikus a tabulka mají působit jako jeden celek, ne tři systémy.

## Doplnění toho, co odevzdat
- Tabulku stavu rozšiř o oblasti T1 až T12.
- Přidej nejvýš 10 návrhů pro tabulky nad rámec 15 pro knihovnu. Ve společném plánu je seřaď dohromady podle přínosu.
- Přidej přehled všech 62 funkcí: použití dnes, nejlepší cesta (a, b, c nebo d) a doporučení: nechat, zabudovat,
  sloučit nebo vyřadit.
- Na jednom příkladu, hřídeli se dvěma ložisky, ozubeným kolem na peru a pojistným kroužkem, ukaž celou cestu dnes
  a po úpravách: co Claude napíše, co dostane, kde může udělat chybu a kdo ji zachytí.
- Na závěr odpověz jednou větou: jaká jediná změna by přinesla tabulkám největší užitek a proč?

I pro tuto část platí: po odevzdání skonči a počkej na schválení.
