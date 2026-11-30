# CAD4Ai a frézka — stav k navázání

## Co použít při dalším otevření

- Pracvní větev je `experiment/plan-vylepseni`. Výchozí commit je `6c3720a` a rozpracované změny jsou uložené v pracovním stromu.
- Projektová frézka je v `benchmark/frezka-project/model/frezka.cad4ai`. Její zdroj je vedle v `frezka.py` se soubory `fz_parts.py`, `fz_common.py` a `fz_chain.py`.
- Nativní formát otevírá divák CAD4Ai ze složky `viewer/`. V tomto chatu běžel lokálně na `http://127.0.0.1:18766/`. `~/Desktop/test/frezka-project` je samostatná kopie a má vlastní verzi geometrie.

## Ověřená práce

- F1 ukládá přesné tvary do `.cad4ai` a sdílí je mezi umístěními. Na frézce prošly přestavba, zobrazení, náhled parametrů, historie, export STEP i Pack and Go s otevřením bez CadQuery. Podrobné časy a odkazy na měření jsou v [PLAN.md](PLAN.md).
- Běžné šrouby a svorníky už mají jednu válcovou plochu na závitovou oblast, jednotnou barvu a u částečného závitu jednu kruhovou hranu u dříku. Ověření na frézce pokrylo 468 umístění. Datový balík pro divák klesl ze 133,16 na 76,60 MiB a plná kontrola sestavy našla 0 kolizí a 530 očekávaných závitových spojů.

## Kde navázat

- Snímek od uživatele ukázal zbývající prstence na kuličkovém šroubu a na těle snímače. Oprava těchto dvou cest probíhá v `benchmark/frezka-project/model/fz_parts.py` a `viewer/cadtools/lib_motion.py`. Po přestavbě porovnat válcové oblasti, modré čelo snímače, objemy a kontrolu celé sestavy, potom načíst nový manifest do diváku.
- Další výkonová práce je přenos jedné triangulace pro každý tvar a seznamu jeho umístění podle V7 v plánu. Nativní úložiště už tvary sdílí. Současný formát dat pro prohlížeč pořád rozbaluje sítě jednotlivých umístění.
- Cíl 15 s pro celý cyklus úpravy je otevřený. Před zjednodušením závitů dosáhl teplý cyklus změny upínky 47,6 s. Změřené fáze i zbývající práce F1b jsou v [PLAN.md](PLAN.md).
- Dříve známý pád `test_motion.py` pro osu `DVIRKA_SERVISNI` byl reprodukován na výchozím commitu. Frézka má samostatně ověřených 10 kloubů.
