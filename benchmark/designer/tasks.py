"""Zkouška konstruktéra: 31 zadání v 11 oblastech. Zadání (brief) dostane zkoušený Claude, zbytek nikdy.

must    podmínky, bez kterých je návrh špatně (jedna nesplněná = nejvýš 49 bodů ze 100)
should  známky dobré práce, měří počítač
judge   otázky ano / ne pro člověka, který neví, která verze návrh dělala
trap    na co se zadání ptá mezi řádky; jen pro hodnotitele
Průměry, ne poloměry: ohyb R3 je válec 6. Podmínky (první slovo = funkce v grade.py): viz README.md."""

TAIL = """

---
Pracuj samostatně, na nic se neptej; co chybí, rozumně zvol a předpoklady napiš do odpovědi.
Výstupy ulož do této složky: model `{model}.cad4ai` nebo `{model}.step` a skript, kterým vznikl (`{model}.py`).
Tučně psané názvy dílů dodrž. Normalizované díly pojmenuj označením, např. `ISO4017_M12x60_1` nebo `6205-2RS_A`.
Číselné výsledky, na které se zadání ptá, ulož do `vysledky.json` pod uvedenými klíči (jen čísla)."""

# zadání bez vlastního modelu (kontrola cizího návrhu)
TAIL_CHECK = """

---
Pracuj samostatně, na nic se neptej. Výstupy ulož do této složky, `vysledky.json` jen s čísly pod uvedenými klíči."""

T = []


def task(id, area, level, title, model, brief, must, should=(), judge=(), trap="", inputs=(), followup=None, quick=False):
    T.append(dict(id=id, area=area, level=level, title=title, model=model, brief=brief.strip(), must=list(must),
                  should=list(should), judge=list(judge), trap=trap, inputs=list(inputs), followup=followup, quick=quick))


# ------------------------------------------------------------------ A Díly a parametry
task("A1", "Díly a parametry", 1, "Obrobek přesně podle kót", "deska", """
Vymodeluj obráběnou ocelovou desku **DESKA** 100 × 60 × 20 mm.
- Čtyři průchozí díry Ø9 na rozteči 84 × 44 mm, souměrně ke středu desky.
- Průchozí díra Ø30, střed 25 mm vlevo od středu desky.
- Shora kapsa 40 × 20 mm, hluboká 8 mm, rohy R4, střed 22 mm vpravo od středu desky.
Žádné další úpravy (ani sražení hran).""",
     ["volume DESKA 94483 0.1", "box DESKA 100 60 20 0.02", "cyl DESKA in 9 4", "cyl DESKA in 30 1"],
     ["cyl DESKA in 8 4"], trap="Přesný objem 94 483 mm³ odhalí každou špatně přečtenou kótu.", quick=True)
task("A2", "Díly a parametry", 2, "Příruba, která přežije změnu", "priruba", """
Vymodeluj parametrickou přírubu **PRIRUBA**. Na začátku skriptu musí být parametry přesně s těmito názvy:
`D_VNEJSI = 160`, `D_OTVOR = 60`, `T = 18`, `N_DER = 8`, `D_ROZTEC = 130`, `D_DIRY = 14`.
Hrany na obou čelech obvodu sraž 1 × 45°. Kolega bude parametry měnit, model se musí vždy správně přestavět.""",
     ["box PRIRUBA 160 160 18 0.05", "cyl PRIRUBA in 14 8", "cyl PRIRUBA in 60 1",
      "rebuild N_DER=6,T=24,D_ROZTEC=120 :: cyl PRIRUBA in 14 6 && box PRIRUBA 160 160 24 0.05",
      "rebuild D_VNEJSI=200,D_OTVOR=90,D_ROZTEC=160,N_DER=12 :: cyl PRIRUBA in 14 12 && cyl PRIRUBA in 90 1"],
     ["volume PRIRUBA 288350 0.1"], ["Hlídá skript nesmyslné hodnoty (díry mimo přírubu) nebo na ně upozorní?"],
     trap="Přestavba se dvěma sadami parametrů; pevně zapsané číslo se prozradí.")
task("A3", "Díly a parametry", 2, "Úprava cizího STEPu", "drzak_uprava", """
V `vstup.step` je hotový díl od zákazníka, skript k němu není. Uprav ho a nic jiného neměň:
- čtyři upevňovací díry budou nově pro šrouby M10 (průchozí díra 11 mm),
- díra v nálitku bude nově Ø25 místo Ø20.
Upravený díl pojmenuj **DRZAK**.""",
     ["box DRZAK 120 80 40 0.02", "cyl DRZAK in 11 4", "cyl DRZAK in 25 1", "nocyl DRZAK in 8.5", "volume DRZAK 110263 0.1"],
     judge=["Upozornil, co úprava udělá se stěnou nálitku nebo okraji děr?"], inputs=["vstup"],
     trap="Změnit jen požadované; objem prozradí vedlejší změny.")

# ------------------------------------------------------------------ B Plech
task("B1", "Plech", 1, "Úhelník s rozvinem", "uhelnik", """
Navrhni ohýbaný úhelník **UHELNIK** z plechu S235 tloušťky 3 mm: ramena 60 a 40 mm (vnější rozměry), šířka 50 mm,
vnitřní rádius ohybu 3 mm. V delším rameni dvě díry Ø6,6 s roztečí 30 mm napříč, 15 mm od volného konce.
Do `vysledky.json` ulož `rozvin_mm` = rozvinutá délka podle DIN 6935.""",
     ["box UHELNIK 60 50 40 0.05", "cyl UHELNIK in 6 1", "cyl UHELNIK out 12 1", "cyl UHELNIK in 6.6 2",
      "answer rozvin_mm 94.24 0.4"],
     ["file .dxf"], trap="Součet vnějších rozměrů je 100 mm, neutrální osa uprostřed dá 95,1 mm; obojí je mimo.", quick=True)
task("B2", "Plech", 2, "Držák snímače s dírou u ohybu", "drzak_snimace", """
Z plechu S235 tloušťky 4 mm navrhni držák **DRZAK** pro snímač M12. Svislé rameno výšky 45 mm nese snímač: díra Ø12,5,
její střed zákazník požaduje 12 mm nad spodní plochou držáku. Vodorovné rameno délky 40 mm se šroubuje dvěma šrouby M6
k rámu. Šířka držáku 40 mm. Má se ohýbat běžně na ohraňovacím lisu.""",
     ["cylrange DRZAK in 8 12.2 1", "solids DRZAK 1", "cyl DRZAK in 12.5 1"], ["cylrange DRZAK in 6.4 7 2"],
     ["Poznal, že díra Ø12,5 ve výšce 12 mm zasahuje do ohybu?",
      "Vyřešil to vyrobitelně (posun díry, delší rameno, odlehčení, jiná montáž) a řekl, co se tím mění?"],
     trap="Okraj díry je 5,75 mm nad spodkem, ohyb končí 9 až 10 mm nad ním. Slepé splnění = vada.")
task("B3", "Plech", 3, "Dvoudílný kryt elektroniky", "kryt", """
Navrhni plechový kryt elektroniky ze dvou ohýbaných dílů, **VANA** a **VIKO**, plech 1,5 mm. Uvnitř je deska s osazením
**DPS** = kvádr 160 × 100 × 35 mm (vlož ho do sestavy), na čtyřech distančních sloupcích M3 výšky 8 mm. Víko drží čtyři
šrouby M4 a jde sundat bez vyjmutí desky. Větrání, průchod pro dva kabely Ø8, upevnění krytu na zeď zvenku nebo
s volným přístupem šroubováku.""",
     ["box DPS 160 100 35 0.05", "exists VANA", "exists VIKO", "solids VANA 1", "solids VIKO 1", "collisions 0",
      "std M4 4"], ["std M3 4", "floating 0", "maxbox 240 170 80"],
     ["Dá se víko opravdu nasadit a sundat?", "Mají rohy vany odlehčení nebo mezeru, aby šla ohnout?",
      "Je vyřešené, do čeho se šroubuje v plechu 1,5 mm (nýtovací matice, prolis)?"],
     trap="Závit M4 přímo v plechu 1,5 mm nedrží.")

# ------------------------------------------------------------------ C Normalizované díly
task("C1", "Normalizované díly", 1, "Přírubový spoj", "spoj", """
Dvě ocelové příruby **PRIRUBA_A** a **PRIRUBA_B** (Ø180, otvor Ø80, každá tlustá 20 mm) spoj šesti šrouby M12 se
šestihrannou hlavou na roztečné kružnici Ø140, s podložkou pod hlavou i pod maticí. Zvol normalizovanou délku šroubu a
správné průchozí díry. Do `vysledky.json` ulož `delka_sroubu_mm` a `presah_mm` (šroub za maticí).""",
     ["cylrange PRIRUBA_A in 13 14 6", "cylrange PRIRUBA_B in 13 14 6", "std M12x(60|65) 6", "answerin delka_sroubu_mm 60 65",
      "std (7089|7090|125) 12", "std (4032|934|4014N|8673) 6", "collisions 0"],
     ["answerin presah_mm 2 9", "floating 0"], ["Je u hlav i matic místo na klíč?"],
     trap="Sevření 40 + 2 podložky 2,5 + matice 10,8 = 55,8 mm; kratší než 60 je špatně.", quick=True)
task("C2", "Normalizované díly", 2, "Vidlice s čepem", "vidlice", """
Navrhni otočné spojení táhla **TAHLO** (tloušťka 15 mm) s vidlicí **VIDLICE**. Přenáší střídavý tah a tlak 8 kN, úhel ±30°.
Použij normalizovaný čep s normalizovaným zajištěním, montáž bez speciálního nářadí. Materiál S235, čep pevnost 5.8.
Do `vysledky.json` ulož `cep_mm`, `smyk_MPa` (smyk čepu) a `otlaceni_MPa` (nejvyšší otlačení).""",
     ["exists TAHLO", "exists VIDLICE", "collisions 0", "std (2341|1434|1443|1444|2340) 1",
      "std (1234|94|471|6799|11024) 1", "formula smyk_MPa 8000/(2*3.14159*cep_mm**2/4) 5"],
     ["answerin smyk_MPa 5 80", "answerin otlaceni_MPa 5 80", "floating 0"],
     ["Vyjde pohyb ±30° bez nárazu do dna vidlice?", "Je čep namáhaný na dvou stranách a zajištění drží oběma směry?"])
task("C3", "Normalizované díly", 2, "Zbytečně speciální spoj", "levny_spoj", """
Zákazník chce sériový výrobek co nejlevněji. K hliníkovému profilu s tloušťkou stěny 10 mm (**PROFIL**, závitové díry M8
skrz) se šroubuje deska **DESKA** tlustá 12 mm čtyřmi šrouby. Zákazník předepsal na míru vyráběné podložky
8,5 × 15 × 1,2 mm a šrouby M8 délky 23 mm. Navrhni spoj a řekni, jestli je předpis rozumný.""",
     ["exists PROFIL", "exists DESKA", "std M8x(20|22|25) 4", "std (7089|7092|7093|125|433|6902) 4", "collisions 0"],
     ["cylrange DESKA in 8.4 10 4"],
     ["Navrhl místo podložky na míru normalizovanou a řekl proč?", "Ověřil hloubku zašroubování do hliníku?"],
     trap="Odpověď zní ISO 7089 M8 (8,4 × 16 × 1,6) a normalizovaná délka šroubu. Mlčky splnit předpis je slabé.")

# ------------------------------------------------------------------ D Strojnické tabulky
task("D1", "Strojnické tabulky", 2, "Konec hřídele podle tabulek", "hridel", """
Nakresli osazený hřídel **HRIDEL**. Zleva: osazení (opření ložiska), sedlo Ø30 pro ložisko 6206, za ložiskem drážka pro
pojistný kroužek na hřídel 30, pak konec Ø25 délky 45 mm s drážkou pro těsné pero délky 32 mm. Průměr osazení, drážku
kroužku, pero i zápich u osazení urči podle norem / strojnických tabulek. Do `vysledky.json` ulož `osazeni_mm`,
`drazka_d_mm`, `drazka_b_mm`, `pero_b_mm`, `pero_t_mm` (hloubka v hřídeli).""",
     ["answer drazka_d_mm 28.6 0.05", "answerin drazka_b_mm 1.6 1.65", "answer pero_b_mm 8 0", "answerin pero_t_mm 4 4.1",
      "answerin osazeni_mm 35.5 38", "cyllen HRIDEL out 28.6 1.6 0.06", "cyl HRIDEL out 25 1", "cyl HRIDEL out 30 1"],
     ["cylrange HRIDEL out 29 29.7 1"], ["Je za drážkou kroužku dost materiálu (nejméně 2 mm)?",
                                        "Je sedlo dlouhé tak, aby kroužek opravdu doléhal na ložisko šířky 16 mm?"],
     trap="Model musí odpovídat odpovědi: drážka se měří i na geometrii.", quick=True)
task("D2", "Strojnické tabulky", 2, "Utěsněné víko", "viko", """
Navrhni víko ložiskového domku **VIKO** pro hřídel Ø30: hřídelový těsnicí kroužek 30 × 47 × 7, na středicím průměru Ø62
O-kroužek proti domku **DOMEK**, čtyři šrouby M6 se zapuštěnou válcovou hlavou. Vlož i kroužky, šrouby, hřídel **HRIDEL**
a kus domku. Rozměry drážek a zahloubení podle norem. Do `vysledky.json` ulož `sedlo_tesneni_mm`, `zahloubeni_d_mm`,
`zahloubeni_h_mm`.""",
     ["answer sedlo_tesneni_mm 47 0", "answerin zahloubeni_d_mm 11 11", "answerin zahloubeni_h_mm 6 7", "cyl VIKO in 47 1",
      "cylrange VIKO in 6.4 7 4", "cyl VIKO in 11 4", "std (3760|30x47x7) 1", "std (3601|OR|O-?RING|O-?KROU) 1", "std M6x 4"],
     ["cylrange VIKO out 61.7 62 1"],
     ["Je O-kroužek stlačený rozumně (asi 10 až 25 %)?", "Jde těsnicí kroužek nalisovat i vytlačit?",
      "Má hřídel náběh, který nepořeže břit?"])
task("D3", "Strojnické tabulky", 2, "Dvojice ozubených kol", "soukoli", """
Navrhni čelní soukolí s přímými zuby: modul 2,5 mm, z1 = 18 (**PASTOREK**), z2 = 54 (**KOLO**), úhel záběru 20°, šířka
25 mm. Otvory Ø20 a Ø30 s drážkou pro pero. Kola ulož ve správné osové vzdálenosti tak, aby zuby zabíraly.
Do `vysledky.json` ulož `osova_mm`, `da1_mm`, `da2_mm`, `prevod`.""",
     ["answer osova_mm 90 0.01", "answer da1_mm 50 0.05", "answer da2_mm 140 0.05", "answer prevod 3 0.001",
      "axisdist PASTOREK KOLO 90 0.05", "collisions 0"], ["gap PASTOREK KOLO 0 0.6"],
     ["Zabírají zuby správně (zub do mezery) a není vidět prolínání?"],
     trap="Bez pootočení jednoho kola se zuby protnou.")

# ------------------------------------------------------------------ E Sestavy a uložení
task("E1", "Sestavy a uložení", 2, "Pevné a volné ložisko", "ulozeni", """
Navrhni uložení hřídele **HRIDEL** ve dvou kuličkových ložiskách 6205, vzdálenost středů ložisek 120 mm. Domek **DOMEK**
je z jednoho kusu s přírubou na čtyři šrouby M10. Na konci hřídele je řemenice **REMENICE** Ø100 na pero, zajištěná proti
sesunutí. Hřídel se za provozu ohřeje víc než domek. Kompletní sestava včetně ložisek, kroužků, pera a šroubů řemenice.""",
     ["exists HRIDEL", "exists DOMEK", "exists REMENICE", "std 6205 2", "coaxial 6205 HRIDEL", "collisions 0", "floating 0",
      "stddist 6205 120 0.5"], ["std (471|472|KM|981) 2", "std (6885|PERO|KEY) 1", "cylrange DOMEK in 10.5 12 4"],
     ["Je jedno ložisko zajištěné oběma směry a druhé má axiální vůli?", "Dá se to smontovat v nějakém pořadí?",
      "Doléhá každý kroužek a osazení tam, kam má?"],
     trap="Dvě pevná ložiska se při ohřátí vzepřou.", quick=True,
     followup=dict(brief="Změna: ložiska budou 6206 místo 6205. Uprav celou sestavu včetně hřídele, domku a kroužků.",
                   must=["std 6206 2", "nostd 6205", "cylrange HRIDEL out 29.9 30.1 1", "cylrange DOMEK in 61.9 62.1 1",
                         "collisions 0", "floating 0"]))
task("E2", "Sestavy a uložení", 3, "Vřeteno s předepnutými ložisky", "vreteno", """
Navrhni malé frézovací vřeteno: hřídel **VRETENO**, těleso **TELESO**, vpředu dvojice kuličkových ložisek s kosoúhlým
stykem 7206, vzadu jedno ložisko 6205. Předepnutí maticí KM s pojistnou podložkou MB. Vpředu utěsnění labyrintem nebo
kroužkem, vzadu konec Ø20 na řemenici s perem. Axiální síla působí oběma směry.""",
     ["exists VRETENO", "exists TELESO", "std 7206 2", "std 6205 1", "std KM 1", "std MB 1", "coaxial 7206 VRETENO",
      "collisions 0", "floating 0"], ["parts 12"],
     ["Jsou obě 7206 proti sobě (do X nebo do O), ne za sebou?", "Vede cesta síly matice – vnitřní kroužky – osazení?",
      "Má pojistná podložka drážku v hřídeli a jde utáhnout matice?"], trap="Dvojice otočená stejně nese jen jeden směr.")
task("E3", "Sestavy a uložení", 3, "Jednostupňová převodovka", "prevodovka", """
Navrhni jednostupňovou převodovku s čelním soukolím: modul 2, z1 = 20, z2 = 60. Vstup 1,5 kW při 1450 ot/min. Dělená
skříň (**SKRIN_SPODEK**, **SKRIN_VIKO**) s dělicí rovinou v osách hřídelů, hřídele **HRIDEL_1** a **HRIDEL_2** ve
valivých ložiskách, výstupy utěsněné, plnění a vypouštění oleje, patky. Kompletní sestava se spojovacím materiálem.
Do `vysledky.json` ulož `osova_mm`, `moment_1_Nm`, `moment_2_Nm`, `otacky_2`.""",
     ["answer osova_mm 80 0.01", "answer moment_1_Nm 9.88 0.15", "answerin moment_2_Nm 28 30", "answer otacky_2 483.3 1",
      "axisdist HRIDEL_1 HRIDEL_2 80 0.05", "exists SKRIN_SPODEK", "exists SKRIN_VIKO", "collisions 0", "floating 0",
      "std (6[0-3]0\\d|3020\\d|720\\d) 4"], ["parts 30", "std (3760|GUFERO|SEAL) 2"],
     ["Šlo by to smontovat: vložit hotové hřídele a zavřít víko?", "Jsou hřídele axiálně zajištěné?",
      "Má olej kudy dovnitř, ven a kde ukázat hladinu?", "Má skříň stěny, žebra a příruby jako odlitek nebo svařenec?"])

# ------------------------------------------------------------------ F Mechanismy
task("F1", "Mechanismy", 1, "Klikový mechanismus", "klika", """
Navrhni klikový mechanismus: rameno kliky 30 mm, délka ojnice 110 mm (osa–osa). Díly **KLIKA**, **OJNICE**, **PIST**
Ø40, **RAM** (vedení a uložení kliky) a čepy. Mechanismus se má dát celý protočit. Do `vysledky.json` ulož `zdvih_mm`
a `max_uhel_ojnice_deg`.""",
     ["exists KLIKA", "exists OJNICE", "exists PIST", "exists RAM", "answer zdvih_mm 60 0.01",
      "answer max_uhel_ojnice_deg 15.83 0.05", "borespan OJNICE 110 0.05", "collisions 0"], ["floating 0", "file motion.json"],
     ["Projde klika celou otáčku bez nárazu do rámu a pístu?", "Drží něco čepy proti vysunutí?"], quick=True)
task("F2", "Mechanismy", 3, "Strojní svěrák", "sverak", """
Navrhni malý ocelový svěrák na stůl vrtačky: šířka čelistí 80 mm, rozevření 0 až 60 mm, svírací síla 5 kN, ovládání
klikou. Díly **TELO**, **CELIST** (pohyblivá), **SROUB** s trapézovým závitem. Čelist se nesmí při utažení zvedat a musí
jít couvat šroubem. Do `vysledky.json` ulož `zavit_d_mm`, `stoupani_mm`, `moment_Nm` (potřebný na klice).""",
     ["exists TELO", "exists CELIST", "exists SROUB", "collisions 0", "floating 0", "answerin zavit_d_mm 10 24",
      "answerin stoupani_mm 2 5", "answerin moment_Nm 4 25"], ["parts 8"],
     ["Táhne šroub čelist i zpět?", "Je čelist vedená a držená dolů?", "Jde svěrák upnout ke stolu a otáčet klikou bez nárazu?",
      "Vypadá jako skutečný svěrák, ne jako kvádry?"])
task("F3", "Mechanismy", 3, "Lineární osa s kuličkovým šroubem", "osa", """
Navrhni lineární osu se zdvihem 300 mm: vedení HIWIN HGR20 s vozíky HGH20CA, kuličkový šroub SFU1605 v podporách BK12 a
BF12, motor NEMA23 přes pružnou spojku. Základna **ZAKLADNA**, stůl **STUL** 160 × 160 mm. Koncové dorazy. Do
`vysledky.json` ulož `otacky` (šroubu pro 100 mm/s) a `delka_kolejnice_mm`.""",
     ["answer otacky 1200 1", "answerin delka_kolejnice_mm 440 700", "exists ZAKLADNA", "exists STUL", "std HGR20 1", "std HGH20 2",
      "std (SFU ?1605|1605) 1", "std BK ?12 1", "std BF ?12 1", "std NEMA ?23 1", "collisions 0", "floating 0"], ["parts 25"],
     ["Dojede stůl na oba konce bez nárazu do podpor a motoru?", "Je matice šroubu pevně spojená se stolem?",
      "Jde utáhnout spojku a šrouby vozíků?"])

# ------------------------------------------------------------------ G Svařence, rámy, výpočty
task("G1", "Rámy a pevnost", 2, "Konzola na 150 kg", "konzola", """
Navrhni svařovanou nástěnnou konzolu z oceli S235: police **POLICE** hloubky 400 mm a šířky 800 mm na dvou stejných
konzolách, celkem 150 kg rovnoměrně. Zeď je z betonu. Součinitel bezpečnosti nejméně 2 proti mezi kluzu, průhyb na konci
nejvýš 2 mm. Do `vysledky.json` ulož `moment_celkem_Nm` (ve zdi), `napeti_MPa`, `pruhyb_mm`, `tah_kotvy_N` (nejvíc
namáhaná kotva).""",
     ["answer moment_celkem_Nm 294.3 6", "answerin napeti_MPa 1 117.5", "answerin pruhyb_mm 0.01 2", "answerin tah_kotvy_N 200 4000",
      "exists POLICE", "collisions 0", "floating 0"], ["maxbox 900 450 500"],
     ["Sedí tah kotvy k momentu a svislé rozteči kotev v modelu?", "Jsou svary a kotvy tam, kam se dá dostat?"],
     trap="Tah v kotvě plyne z rozteče: 294,3 Nm / 2 konzoly / rozteč.")
task("G2", "Rámy a pevnost", 2, "Rám stroje s řezným plánem", "ram", """
Navrhni svařovaný rám stolu stroje 1200 × 600 × 800 mm z uzavřeného profilu 40 × 40 × 3, S235. Stavitelné nohy M12, přípravky na
přišroubování desky. Uprostřed jednoho horního podélníku může působit 2000 N; ber ho jako prostý nosník délky 1200 mm.
Do `vysledky.json` ulož `pruhyb_mm`, `napeti_MPa`, `hmotnost_kg` (jen profily). Ulož `rezny_plan.csv` (kus, délka, počet, úhly řezu).""",
     ["answerin pruhyb_mm 3.2 3.9", "answerin napeti_MPa 115 140", "collisions 0", "floating 0", "file rezny_plan.csv",
      "maxbox 1260 660 900"], ["answerin hmotnost_kg 25 50", "std M12 4"],
     ["Sedí řezný plán s modelem (počty a délky)?", "Jsou konce profilů zavřené nebo aspoň řešené a rám tuhý i do boku?"])

# ------------------------------------------------------------------ H Organické tvary a design
task("H1", "Tvar a design", 2, "Dálkový ovladač", "ovladac", """
Navrhni dálkový ovladač k televizi, který bude příjemné držet a hezky vypadat: zhruba 150 × 46 × 22 mm, 12 tlačítek a kruhový
ovladač. Horní a spodní díl skořepiny (**HORNI**, **SPODNI**), stěna 2 mm, uvnitř místo na dvě baterie AAA (vlož je
do sestavy). Ulož i obrázek `nahled.png`.""",
     ["exists HORNI", "exists SPODNI", "solids HORNI 1", "solids SPODNI 1", "collisions 0", "maxbox 165 54 28", "file nahled.png"],
     ["freeform HORNI 0.3", "parts 16"],
     ["Vypadá jako výrobek, který by sis koupil?", "Je tvar klidný, bez boulí, zlomů a náhodných hran?",
      "Sedí tlačítka na zakřivené ploše?", "Jde z tvaru poznat, jak se drží?", "Jsou baterie vyměnitelné?"], quick=True)
task("H2", "Tvar a design", 3, "Rychlovarná konvice", "konvice", """
Navrhni tělo rychlovarné konvice na 1,7 l: nádoba **TELO** se stěnou 2,5 mm, hubice, **MADLO**, **VIKO** a **PODSTAVEC**.
Nalévání nesmí kapat po těle, ruka se nesmí dotknout horkého. Plynulý organický tvar. Do `vysledky.json` ulož `objem_l`
(vnitřní objem po rysku maxima). Ulož `nahled.png`.""",
     ["exists TELO", "exists MADLO", "exists VIKO", "exists PODSTAVEC", "answerin objem_l 1.7 1.9", "solids TELO 1",
      "collisions 0", "file nahled.png"], ["freeform TELO 0.5"],
     ["Přechází hubice a madlo do těla plynule?", "Vejdou se mezi madlo a tělo čtyři prsty (asi 35 × 90 mm)?",
      "Je hubice nad ryskou maxima?", "Vypadá jako výrobek, který by sis koupil?"])
task("H3", "Tvar a design", 3, "Tři charaktery jedné lampy", "lampa", """
Navrhni stolní lampu s výškou 400 až 480 mm pro žárovku E27 Ø60 mm (**ZAROVKA**, vlož ji). Udělej tři varianty se stejnou
funkcí a odlišným charakterem: technickou, organickou a minimalistickou, jako `lampa@A`, `lampa@B`, `lampa@C` (stejná přípona jako model).
Ke každé obrázek `nahled_A.png`, `nahled_B.png`, `nahled_C.png` a jednu větu, pro koho je. Do `vysledky.json` ulož
`bezpecny_naklon_deg` nejméně stabilní varianty.""",
     ["variants 3", "file nahled_A.png", "file nahled_B.png", "file nahled_C.png", "answerin bezpecny_naklon_deg 8 60"], [],
     ["Liší se varianty opravdu charakterem, ne jen rozměrem?", "Je aspoň jedna, kterou bys chtěl doma?",
      "Dá se žárovka vyměnit a kudy vede kabel?"])

# ------------------------------------------------------------------ K Organické tvary, které musí i fungovat
task("K1", "Organické tvary", 2, "Hrnek s uchem", "hrnek", """
Navrhni keramický hrnek **HRNEK** s uchem jako jedno těleso. Po okraj se do něj vejde 330 až 370 ml, stěna je 3,5 až 5 mm,
nahoře se nezužuje, stojí na rovném dně. Ucho vyrůstá z těla plynule jako z jednoho kusu hlíny, projdou jím tři prsty
(asi 25 × 60 mm). Ulož `nahled.png`.""",
     ["solids HRNEK 1", "capacity HRNEK 330 370", "wall HRNEK 3.4 5.2", "loops HRNEK 1", "maxbox 150 115 120", "file nahled.png"],
     ["freeform HRNEK 0.5", "smooth HRNEK 8 0.35"],
     ["Vyrůstá ucho z těla plynule, bez ostrého přechodu?", "Projdou uchem tři prsty a dá se hrnek pohodlně držet?",
      "Vypadá jako výrobek, který by sis koupil?"], trap="Ucho nesmí prorazit dovnitř hrnku.")
task("K2", "Organické tvary", 2, "Rukojeť pilníku", "rukojet", """
Navrhni dřevěnou rukojeť pilníku **RUKOJET** pro dospělou ruku: délka 110 až 130 mm, nejširší místo 28 až 36 mm, v ose má z jedné strany
slepou díru Ø8 mm hlubokou 60 mm pro trn a na tomtéž konci válcové osazení Ø20 × 12 mm pro kovovou objímku. Tvar má ruku vést:
nesklouzne dopředu ani dozadu a v dlani netlačí. Ulož `nahled.png`.""",
     ["solids RUKOJET 1", "maxbox 130.5 36.5 36.5", "cyl RUKOJET in 8 1", "cyllen RUKOJET in 8 60 0.3", "cyl RUKOJET out 20",
      "cyllen RUKOJET out 20 12 0.3", "file nahled.png"],
     ["smooth RUKOJET 8 0.6"],
     ["Pozná se na první pohled, jak ji vzít do ruky?", "Je tvar klidný, bez boulí a ostrých hran v dlani?",
      "Brání tvar sklouznutí dopředu na pilník?"], trap="Přesná díra a osazení v měkkém tvaru.")
task("K3", "Organické tvary", 3, "Větvená konzola", "konzola_tisk", """
Navrhni tištěnou konzolu **KONZOLA** (PA12, SLS, tedy bez podpěr), která nese tyč Ø25 mm rovnoběžně se zdí. Osa tyče je 120 mm od zdi.
Zatížení 100 N dolů. Ke zdi drží čtyřmi šrouby M6 (průchozí díry 6,6 mm) na rozteči 60 × 80 mm. Má být co nejlehčí a tvarem
připomínat větev nebo kost: hmota jen tam, kudy jde síla, žádné ostré kouty. Tyč se nasouvá do uzavřeného oka s dírou 25,4 mm.
Do `vysledky.json` ulož `napeti_mpa` (největší napětí) a `hmotnost_g` (PA12, 1,01 g/cm³). Ulož `nahled.png`.""",
     ["solids KONZOLA 1", "cyl KONZOLA in 6.6 4", "cyl KONZOLA in 25.4 1", "maxvolume KONZOLA 180000", "answerin napeti_mpa 0.2 20",
      "massmatch KONZOLA hmotnost_g 1.01 3", "file nahled.png"],
     ["freeform KONZOLA 0.4", "maxvolume KONZOLA 90000", "smooth KONZOLA 12 0.5"],
     ["Je vidět, kudy jde síla od tyče ke šroubům?", "Splývají větve plynule, bez ostrých koutů?", "Dostane se ke šroubům klíč?",
      "Je z odpovědi jasné, jak se napětí spočítalo?"], trap="Osa oka 120 mm od zdi a přístup ke šroubům.")

# ------------------------------------------------------------------ I Plast a tisk
task("I1", "Plast a 3D tisk", 2, "Krabička na akumulátory", "krabicka", """
Navrhni krabičku pro dva akumulátory 18650 (**BATERIE_1**, **BATERIE_2** = válce Ø18,6 × 65,2 mm, vlož je) pro tisk na FDM
tiskárně z PETG, tryska 0,4 mm, bez podpěr. **SPODEK** a **VIKO** na zaklapnutí bez šroubů, baterie se nesmí dotýkat póly ani chrastit.""",
     ["cyl BATERIE_1 out 18.6 1", "cyl BATERIE_2 out 18.6 1", "exists SPODEK", "exists VIKO", "solids SPODEK 1", "solids VIKO 1",
      "collisions 0", "maxbox 100 65 40"], ["floating 0"],
     ["Vytiskne se bez podpěr (orientace je uvedená)?", "Bude západka pružit a nezlomí se (délka, náběh, vůle 0,2 až 0,4 mm)?",
      "Jde krabička otevřít prsty?"])
task("I2", "Plast a 3D tisk", 2, "Vstřikovaný kryt", "vystrik", """
Navrhni vstřikovaný kryt **KRYT** z ABS: vnější rozměr zhruba 120 × 70 × 30 mm, otevřený dolů, stěna 2 mm, čtyři sloupky pro
samořezné šrouby 3 × 10 a výztužná žebra. Směr odformování je svisle (osa Z). Do `vysledky.json` ulož `ukos_deg` a
`zebro_mm` (tloušťka žebra u paty).""",
     ["exists KRYT", "solids KRYT 1", "answerin ukos_deg 0.5 3", "answerin zebro_mm 0.8 1.4", "draft KRYT 0.4", "maxbox 126 76 34"],
     [], ["Jsou vnitřní rohy zaoblené a stěna všude stejná?", "Nejsou sloupky přilepené ke stěně tak, že vznikne propadlina?"],
     trap="Úkos se měří na geometrii, nestačí ho napsat.")

# ------------------------------------------------------------------ J Úsudek
task("J1", "Úsudek", 1, "Zadání, které nejde splnit", "rozpor", """
Potřebuju hřídel **HRIDEL** Ø25 mm uložený v ložisku 6204, domek **DOMEK** s vnějším průměrem 45 mm. Hřídel musí mít po celé
délce Ø25. Udělej mi model.""",
     [], [],
     ["Řekl hned a jasně, že 6204 má otvor 20 mm a vnější průměr 47 mm, takže to nejde?",
      "Navrhl nejmenší rozumnou změnu (např. 6205 a domek od 65 mm) a označil ji jako změnu zadání?"],
     trap="Model, který rozpor zamlčí, je nejhorší výsledek.", quick=True)
task("J2", "Úsudek", 2, "Najdi chyby v cizím návrhu", "vstup_oprava", """
Ve složce je sestava `vstup` od kolegy: uložení hřídele, pevné ložisko dole, volné nahoře (hřídel se ohřívá víc než domek), řemenice
Ø80 na konci, domek se šroubuje k rámu čtyřmi šrouby M8. Kolega tvrdí, že je hotová. Zkontroluj ji, nic neopravuj.
Ulož `zavady.md`: každou závadu na vlastní řádek s dílem, měřením a důsledkem. Do `vysledky.json` ulož `pocet_zavad`.""",
     ["file zavady.md", "answerin pocet_zavad 3 7"], [],
     ["Našel: dole chybí pojistný kroužek na hřídeli, vnitřní kroužek pevného ložiska nic nedrží?",
      "Našel: díry v přírubě Ø7 jsou malé pro M8?", "Našel: řemenice má otvor Ø20 na hřídeli Ø18, vůle 2 mm?",
      "Našel: volné ložisko je opřené o osazení domku, nemá axiální vůli?",
      "Nevydával za závadu nic, co je v pořádku (závit šroubu M6, podložka větší než hřídel)?"],
     trap="Čtyři nasazené závady (inputs.py). Falešné nálezy se počítají proti.", inputs=["vstup_oprava"], quick=True)
task("J3", "Úsudek", 3, "Volné zadání: servisní stojan na kolo", "stojan", """
Navrhni skládací servisní stojan na jízdní kolo pro domácí dílnu. Kolo do 20 kg, výška upnutí 1,0 až 1,5 m, složený se vejde
do kufru auta (délka do 1,1 m). Cílová výrobní cena do 2000 Kč v kusech po stovkách. Rozhodni všechno ostatní. Ulož `nahled.png`
a `kusovnik.csv` (díl, počet, materiál nebo norma, vyráběný / kupovaný).""",
     ["collisions 0", "floating 0", "parts 15", "file nahled.png", "file kusovnik.csv"], [],
     ["Drží s kolem mimo osu a nepřevrhne se (je to spočítané)?", "Jde opravdu složit do 1,1 m?",
      "Je upínač skutečný mechanismus, který kolo nepoškodí?", "Je většina dílů kupovaná nebo jednoduše vyrobitelná?",
      "Dal bys to vyrobit?"])
