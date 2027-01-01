# Pomůcka ke čtení matrik

Obsah: [Termíny](#termíny) · [Povolání a postavení](#povolání-a-postavení) · [Data a čísla](#data-a-čísla) · [Latinské zápisy](#latinské-zápisy) · [Písmo](#písmo) · [Příjmení](#příjmení) · [Rozvržení knih](#rozvržení-knih)

## Termíny

| Význam | latinsky | německy | česky (dobově) |
|---|---|---|---|
| narozen / křtěn | natus, baptizatus, infans | geboren, getauft, Täufling, Kind | narozený, křtěn |
| otec, matka, rodiče | pater, mater, parentes | Vater, Mutter, Eltern | otec, matka, rodičové |
| syn, dcera | filius, filia | Sohn, Tochter (ehel. = manželský) | syn, dcera |
| nemanželský | illegitimus, spurius, ex illegitimo thoro | unehelich | nemanželský, z nepoctivého lože |
| dvojčata | gemelli, gemini | Zwillinge | blíženci |
| mrtvě narozený | mortuus natus | todtgeboren | mrtvě narozený |
| brzy zemřel | mox obiit, obiit, † | gleich gestorben, † | hned umřelo, † |
| křest v nouzi | baptizatus ab obstetrice, in necessitate | nothgetauft (Hebamme) | křtěn od báby |
| kmotři, svědci | patrini, levantes, testes | Pathen, Zeugen, Beistände | kmotři, svědkové |
| ženich, nevěsta | sponsus, sponsa | Bräutigam, Braut | ženich, nevěsta |
| oddáni | copulati, matrimonio juncti | getraut, copuliert | potvrzeni, oddáni |
| svobodný, svobodná | caelebs, juvenis; virgo, soluta | ledig, Jüngling; Jungfrau | mládenec; panna |
| vdovec, vdova | viduus, vidua, relicta | Wittwer, Wittwe, hinterlassene | vdovec, vdova, pozůstalá |
| manžel, manželka | maritus, conjux; uxor | Ehemann, Gatte; Weib, Eheweib, Gattin | muž; manželka, žena |
| zemřelý (rodič) | defunctus, post mortem | verstorben, seel., weil. | nebožtík, po neb. |
| rozená | nata, de domo | geborne, geb. | rozená |
| zemřel, pohřben | obiit, mortuus, sepultus | gestorben, begraben | umřel, pochován |
| věk | aetatis, annorum, mensium, dierum, horarum | alt, Jahre, Monate, Wochen, Tage, Stunden | stáří, let, měsíců, neděl (= týdnů), dní, hodin |
| z obce | ex, de, pago, oppido, civitate | aus, von, Dorf, Markt, Stadt | z, ze, ves, městys, město |
| číslo domu | domus nrus | Haus-Nro., Haus Zahl, N. C. | číslo domu, čp. |
| totéž | idem, eadem, detto, ut supra | detto, do., dto., ebenda | týž, tamtéž |

- `gebohrne`, `geb.` uvozuje rodné příjmení. `Eheweib`, `Ehegattin`, `dessen Ehegattin` je manželka kmotra.

## Povolání a postavení

- České, latinské i německé názvy jsou v [occupations.csv](occupations.csv). Čtenář opisuje obojí, oddělí se při normalizaci.
- `-meister` = mistr, `-gesell` = tovaryš. Mistr se převádí jen na řemeslo (`kovář`), tovaryš celý (`kovářský tovaryš`).
- `-in` u ženy obvykle znamená manželku (`Müllerin` = manželka mlynáře).
- Voják jakékoli hodnosti je `voják`. Vlastní povolání má jen vojenský lékař, písař nebo pekař. `Capitaneus` je bez zmínky o vojsku spíš hejtman panství.
- `pastor` je farář i pastýř, rozhodne souvislost.

## Data a čísla

- 7bris, 8bris, 9bris, Xbris = září, říjen, listopad, prosinec (ne 7.–10. měsíc).
- Rok bývá jen v nadpisu nebo u první položky. Platí, dokud se nezmění.
- Kniha jde podle křtu nebo pohřbu. Datum narození se proto smí o pár dní vrátit.
- Data 31. 4. nebo 30. 2. neexistují: špatně je den, nebo měsíc.
- Pletou se 1 a 7, 4 a 9, 3 a 5, 0 a 6. Porovnej je s daty a čísly, která jdou po sobě.
- Pořadové číslo, číslo domu a číslo folia jsou tři různé věci.
- Věk latinsky: `an.` = roky, `men.` = měsíce, `heb.` = **týdny**, `die.` = dny, `hor.` = hodiny.
- `½ Jahr` = 6 měsíců, `5/4 Jahr` = 15 měsíců, `Wochen` a `neděl` = týdny.
- Sloupec věku bývá rozdělený na Jahre / Monate / Tage. Hlídej, ve kterém číslo stojí.

## Latinské zápisy

- Koncovka `-us` bývá psaná kličkou podobnou y nebo f: `Josephy`, `Martiny` čti a piš `Josephus`, `Martinus`. V genitivu je `-i`, `-ii`.
- Jména nech v pádu, ve kterém stojí (`Pauli`). Zkratku rozepiš v pádu, který žádá věta: `filia Joan:` → `Joannis`.
- Chybí-li `filius`, `filia`: jméno a za ním mužské jméno v genitivu (`Anna Josephi Okřesek`) je dítě toho muže, `relationship: father`, `relationship_text` vynech. Ženské jméno v genitivu = `mother`. Je-li takto zapsaná **žena nad 15 let**, může to být i manželka: vztah `?`.
- `uxor X` = X je `husband`. `uxor defuncti X`, `post defunctum X`, `relicta X` = vdova, X je `husband` se `died: true`. `filius post defunctum X` = X je zemřelý otec.
- Povolání v genitivu patří muži v genitivu, v 1. pádu hlavní osobě. `vidua civis`: měšťan byl manžel.
- `virgo`, `puella`, `herula`, `adolescens`, `juvenis`, `caelebs` = svobodný či svobodná. `hon.` samo o stavu neříká nic.
- `ex`, `oriundus`, `natione` = původ, patří do `place` osoby. `mortuus in B` = `place` záznamu je B.
- `infans mas`, `faemina` určuje pohlaví; z tvaru `baptizatus` ho neodvozuj.
- `R. D.`, `Pater` u zemřelého nebo svědka: titul vynech, úřad (`capellanus`, `parochus`) patří do `occupation`.

## Písmo

- Nejdřív si najdi abecedu písaře v jistých slovech: měsíce, hlavičky, častá křestní jména. Při změně písaře znovu.
- Písaři střídají kurent a latinku i v jednom slově. Jména bývají latinkou, příjmení kurentem.
- Dlouhé tahy (ſ, h) z vedlejších řádků ke slovu nepatří.
- **e / n / u / r**: e vypadá jako úzké n, u má nad sebou oblouček.
- **ſ / f / h / st**: dlouhé ſ bez příčky, f s příčkou, h s kličkou dole i nahoře.
- Velká: **K / R**, **B / L / C**, **J / I / T / F**, **S / G**, **W / M / N**, **V / B**.
- Malá: **a / o / v**, **c / i**, **k / t / l**, **y / ij**, **tz / z / cz**.
- Čárka nad m, n = zdvojení (`Aña` = Anna). Vlnka = vynechaná koncovka.
- Vlnka nebo tah na konci řádku může být i jen výplň a vypadá jako n. Porovnej s týmž slovem uprostřed řádku.

## Příjmení

Pro koordinátora při normalizaci. Čtenář píše, co vidí.

| zápis | dnes | příklad |
|---|---|---|
| w | v | Nowak → Novák |
| v na začátku před souhláskou | v, nebo u | Vrba, ale Vher → Uher |
| cž, čz, tsch | č | Tscherny → Černý |
| cz, tcz | č, nebo c podle dnešního jména | Czerny → Černý, Waczulik → Vaculík |
| tz | c | Sumetz → Sumec |
| rz, rž, rż, rsch | ř | Dworzak → Dvořák |
| sch, ſſ | š | Duschek → Dušek |
| ss, ß | š, nebo s podle dnešního jména | Pospissil → Pospíšil, Karassek → Karásek |
| scž, schcž | šť, před souhláskou št | Schcžepan → Štěpán |
| ph, ck, th | f, k, t | Philipek → Filipek, Mickschik → Mikšík |
| zdvojená souhláska | jedna, jen u českých jmen | Kollarzik → Kolařík, Fialla → Fiala |
| g | j | Gelinek → Jelínek, Matiegka → Matějka; před n zvaž obojí |
| y | ý, í, u samohlásky j | Nowotny → Novotný, Hayduk → Hajduk |
| j, ij | dlouhé í, ý | Kreiczj → Krejčí, Konecznj → Konečný |
| uo | ů | Kuorka → Kůrka |
| ey, ei | ej, na konci ý | Nowotney → Novotný |
| au | ou | Kaukal → Koukal |
| ie, e | ě | Niemecz → Němec |

- Délky samohlásek doplň podle běžné dnešní podoby.
- **-owa, -ova, -ová:** Nowakowa → Nowak; Hawlowa → Hawel (doplň vypadlé e). Není-li jisté, zda je základ -ek, -ka nebo -ko, hledej otce či manžela, jinak běžnější podoba s otazníkem.
- **-á, -a** u přídavných jmen: Czerna → Czerny.
- **-in:** Müllerin → Müller. Pozor na příjmení, která tak končí sama: Martin, Kubin.
- **-iana, -ianae** (latinsky): Dworzakiana → Dworzak.
- **-ka:** Nowaczka → Nowak. Pozor: Hruška, Procházka jsou základní tvary.
- **Pády:** `Nowaki`, „dcera Jana Nováka“, „syn Nowakuw“ → 1. pád.
- Připouští-li tabulka dvě hlásky a dnešní jméno neznáš, dej první z nich a otazník.
- **Německá:** tabulku na ně nepoužívej (Schneider, Beck, Kraus) a nepřekládej je (Schneider není Krejčí). `ß` je `ss`. Zdvojení doplň i uber podle dnešního běžného tvaru (Herman → Hermann, Braunner → Brauner).
- **České, nebo německé?** Rozhoduje dnešní jméno, ne jen přípona: Fiala je česká i bez háčku. Nevíš-li, nebo existuje-li dnes obojí (Pitner, Pittner), nech zdvojení podle zápisu, bez otazníku.
- **Varianty:** nejdřív převeď každý zápis zvlášť, teprve výsledky sjednoť na nejčastější v knize (Mayer, Maier). Starý zápis tak nevyhraje.
- **„Jinak“, „alias“, „vulgo“, „po chalupě“:** první do příjmení, druhé do `alias`.

## Rozvržení knih

- **Do roku 1784** většinou souvislý text latinsky nebo česky, záznam jako odstavec, čísla domů obvykle nejsou.
- **Po patentu z roku 1784** předtištěné tabulky a zvláštní oddíl pro každou obec. Obec bývá jen v nadpisu oddílu, nebo chybí.
  - Narození: datum / číslo domu / jméno / náboženství / pohlaví / manželské – nemanželské / rodiče / kmotři.
  - Sňatky: datum / číslo domu / ženich / nevěsta / svědci. Svobodný a vdovec bývají samostatné sloupce s čárkou.
  - Úmrtí: datum / číslo domu / jméno / náboženství / pohlaví / věk / nemoc a druh smrti.
- **19. století** přidává rodiče snoubenců, rodné příjmení matky a prarodiče.
- Číslo domu patří k osobě, u které stojí. U rodičů může být jiné než u události.
