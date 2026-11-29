# Revize frézky: co bylo špatně a jak to příště udělat napoprvé

## Co bylo špatně

| Problém | Příčina | Oprava |
|---|---|---|
| Ve vieweru se po tažení osy většina dílů nehýbala | occt-import-js pojmenuje každou instanci podle tvaru, který používá. 40 šroubů M5x20 se pak jmenovalo jako první z nich (`X_RAIL_L_M5x20_01`), všech 12 vozíků vedení `G_XBLK_LF`. Každý díl se tak připojil k celku podle cizího jména (946 z 1108 dílů). | `viewer/stepcolors.py` vrací jméno instance každého tělesa v pořadí čtečky, `viewer/app.js` přejmenuje díly, jejichž jméno se opakuje. |
| Vnořené osy (vozík Y na portálu) přes `with` | `cad4ai motion` zahodí kloub dílu, který jiný pohyblivý díl nese přes `with`. | Osy jsou zřetězené přes `on`, prefix `with` celku nesmí zahrnout díl, který má vlastní kloub. |
| Řetězy neměly koncové úchyty, kabely trčely do vzduchu | Řetěz jsem chápal jako „pásek po dráze“, ne jako díl, který je na obou koncích přišroubovaný. | Koncový úchyt na každém konci (čep / otvor do článku, příruba se šrouby do žlabu, patky portálu, nosníku, ramene vozíku, závěsu, desky Z), kabely končí v úchytu. |
| Ložiska stála na místě | Díl z více těles se v `motion.json` jmenuje `LOZISKO#1`, `#2`…, viewer má všechna tělesa pod jedním jménem a `#k` nenašel. | `findPart` ve vieweru bere `jméno#k` jako k-té těleso dílu. |
| Řetězy při tažení os „visely ve vzduchu“ | Pohyby ve vieweru byly jen tuhé, ohebný řetěz nešel. | Nový druh pohybu `chains` (z `parts.json` → `motion.json`): viewer po každém posunu osy znovu rozloží články po dráze se stálým počtem článků a ohne kabely. Nosná osa (`carrier`) nese celý řetěz, hnací osa (`drive`) posouvá jeho pohyblivý konec. |
| Tažení za vřeteno hýbalo jen jednou osou | Táhl se jen kloub uchopeného dílu. | Díl na řetězu lineárních os (vřeteno na Z na Y na X) teď táhne všechny osy najednou, uchopený bod zůstává pod kurzorem; Shift = jen jedna osa. |
| Délka řetězu „spojitá“ | Při změně polohy osy se měnil počet článků a konec nedosedl na úchyt. | Stálý počet článků; poloha ohybu se dopočítá tak, aby poslední čep seděl přesně na pohyblivém konci. |

## Pravidla pro sestavu (příště už při návrhu)

1. **Každý díl má „držitele“.** Ke každému dílu musí jít říct, čím je držený (šroub, sevření, čep, uložení). Díl, který se ničeho nedotýká, je chyba, výjimkou jsou jen volné díly (`free`).
2. **Každý díl patří do stejného pohybového celku jako jeho držitel.** Šroub patří k dílu, který drží (hlava), ne k dílu se závitem; vozík vedení patří k desce, na které je přišroubovaný, ne ke kolejnici.
3. **Rozhraní mezi celky jsou jen pohybová:** kolejnice ↔ vozík, šroub ↔ matice, hřídel ↔ ložisko, rotor ↔ těleso. Jakýkoli jiný kontakt dvou dílů z různých celků je chyba přiřazení.
4. **Ohebné díly (řetěz, kabel, hadice) mají oba konce pevně uchycené:** jeden k pevnému, druhý k pohyblivému celku. Na kontrolu to znamená: koncový díl řetězu sdílí šroub s celkem, ke kterému patří.
5. **Jména:** celek = prefix (`G_` portál, `Y_` vozík, `Z_` osa Z, `SPR_` rotor). Šrouby a podložky dostávají prefix celku, ke kterému patří podle pravidla 2. Díl s vlastním kloubem nesmí začínat prefixem `with` jiného celku.
6. **Instance ve STEP:** opakované díly jako instance (menší soubor), ale jméno má každá instance vlastní.

## Algoritmus kontroly (`model/attach_audit.py`)

1. Graf kontaktů: dvojice dílů, které se dotýkají nebo mají závitový záběr (výstup `cad4ai collide`, vzdálenost ≤ 0,05 mm).
2. Každému dílu přiřadit celek z `motion.json` (nejhlubší kloub, který ho uvádí, jinak FIXED).
3. Hlásit:
   - **floating:** díl bez jediného kontaktu (kromě `free`),
   - **misgroup:** díl, jehož všechny kontakty jsou v jednom jiném celku (jede na něm, ale nehýbe se s ním),
   - **cross:** kontakty mezi celky, které nejsou pohybové rozhraní podle pravidla 3.
4. Výsledek na této frézce: 0 misgroup, 0 cross mimo ložisko / pouzdro, floating jen kabely (ohebné, leží v řetězu).

Návrh do pluginu: z tohohle udělat příkaz `cad4ai attach M.step` a spouštět ho v hooku po každém exportu, který má `motion` v `parts.json`, stejně jako kontrolu kolizí.

## Postup příště (na první dobrou)

1. Rozvrh celků a jejich rozhraní dřív než geometrie (tabulka: celek, prefix, nese ho, rozhraní).
2. Každý díl stavět s funkcí, která rovnou umístí i jeho upevnění (díra + šroub + matice / drážková matice) a zapíše držitele.
3. Po každé části sestavy spustit export + `collide` + `attach` a opravit hned, ne až na konci.
4. Ohebné díly až nakonec, vždy s oběma úchyty a stálým počtem článků.
5. Ve vieweru jednou potáhnout každou osu na obě krajní polohy.
6. Kontrola po pohybu (udělaná na téhle frézce přes `window.__cad`): po posunu všech os musí mít každá dvojice dílů,
   které se doma dotýkají nebo jsou sešroubované, stejnou vzájemnou polohu (kromě pohyblivých spojů), a sousední
   články řetězu i koncové úchyty musí mít společný čep. Výsledek: 0 z 1744 spojů se nerozešlo, mezera v čepech 0,000 mm.
7. Model postavit i v krajních polohách os (`X_POS/Y_POS/Z_POS` 0 a max) a pustit na něj kontrolu kolizí.

## Celkové shrnutí (2026-11-29) a co se změnilo v pluginu

| Co nebylo napoprvé | Příčina | Co je teď v pluginu |
|---|---|---|
| 139 kolizí v prvním exportu (díry a šrouby se rozjely, drážky v jiné výšce) | díry a šrouby dělané zvlášť, souřadnice z hlavy | pravidlo 3 v `docs/design-rules.md`: spoj (díry + šroub) jedním voláním |
| Vrtání přidávalo tělesa, zkosení přidalo materiál | překrývající se nástroje v jednom compoundu; zkosení na sjednoceném tělese | poučení v `frezka.context.md` |
| Řetězy bez úchytů, kabely ve vzduchu, proměnný počet článků | řetěz brán jako dráha | `cadtools.echain` (pevný počet článků, oba úchyty, kabely) + rodina `ECHAIN` |
| Díly se ve vieweru hýbaly se špatným celkem | jména instancí ve vieweru, `#k` u ložisek | opraveno ve vieweru |
| Vnořené osy zmizely | `with` pohltil kloub | `cad4ai motion` varuje; pravidlo `on` ve skillu |
| Řetězy se při pohybu os nehýbaly, tažení jen v jedné ose | viewer uměl jen tuhé pohyby | `chains` v `motion.json`, tažení po všech lineárních osách |
| 3 konstrukční chyby montáže zjištěné až rozložením | montovatelnost nebyla součástí návrhu | `cad4ai access` (šrouby, které nejdou ven), `cad4ai attach`, pravidlo 4 |
| Hmotnost 390 kg (hliník počítán jako ocel) | tabulka hustot neznala EN AW | doplněno |
| Motor z knihovny byl kvádr, čidla a BF neodpovídaly katalogu | vlastní tvary místo katalogových | knihovna `lib_motion` z katalogů HIWIN, aluflex, SYK |
| Rozložení velké sestavy by běželo dny | plánovač po jednotlivých dílech, kontrola „do nekonečna“ | `sequence.py` v cad-explode (po celcích, místní kontrola) |

Rešerše kupovaných dílů (zdroje): HIWIN HG series G99TE17-1306 (HGH/HGL/HGW/HGR), aluflex ball screws
(SFS/SFU, DIN 69051 B), SYK support units BK/BF. Miniaturní vedení MGN se z katalogu načíst nepodařilo
(PDF nad 10 MB), v knihovně zatím chybí.
