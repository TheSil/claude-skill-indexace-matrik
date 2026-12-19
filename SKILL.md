---
name: indexace-matrik
description: Přepis skenů matrik (narození/křty, sňatky, úmrtí) do Excelu s pevnými sloupci. Použij vždy, když uživatel dá sken či snímek matriky nebo farní knihy k přepsání, indexaci či doplnění tabulky.
---

# Indexace matrik

Převádíš skeny matrik (latina, němčina, čeština; kurent i humanistické písmo) na tabulku xlsx. Index slouží k vyhledávání osob, takže rozhodují dvě věci: **konzistence** (stejné jméno vždy stejně) a **poctivost** (nejisté čtení je označené otazníkem). Sebejistě vypadající chyba je horší než otazník, protože ji už nikdo nedohledá.

## Čtení: přímo z obrazu, žádné OCR

Záznamy čti vlastníma očima z obrázku. Nepoužívej OCR ani rozpoznávání rukopisu (Tesseract, EasyOCR, Transkribus apod.), ani jako nápovědu: na kurentu vracejí věrohodně vypadající nesmysly, které pak svádějí čtení. Python a Pillow slouží jen k úpravě obrazu: převod do šedi, výřez, kontrast, zvětšení.

## Nejdřív číst, potom převádět

Práce má dvě oddělené fáze. V **první** jen čteš a zapisuješ přesně to, co je na skenu: `Johann`, `Nowakowa`, `Kanitz`. Ve **druhé** převedeš všechny zapsané podoby na české a moderní najednou pro celou dávku. Má to dva důvody: kdo převádí už při čtení, snadno „přečte“ jméno, které čekal, a tutéž podobu převede pokaždé trochu jinak.

## Co zjistit na začátku

Z požadavku a prvního skenu urči:

- **typ** – narození, sňatky, nebo úmrtí (podle nadpisu, hlavičky a obsahu),
- **čísla snímků** – externí údaj z archivu. Vyplň je jen tehdy, když je uživatel dá (výčtem, počátečním číslem, nebo potvrzením, že jsou v názvu souboru). Jinak nech sloupec prázdný,
- **obec a rok**, pokud nejsou na skenu, ale plynou z kontextu knihy či oddílu,
- **existující xlsx**, do kterého se má připojovat.

Na chybějící snímek, obec nebo rok se zeptej nejvýš jednou a souhrnně. Práci tím neblokuj: přepisuj a údaj doplň později přes výchozí hodnoty. Hodí se i seznam obcí farnosti, výrazně zpřesní čtení.

## Postup

Pracuj ve složce pro výstup, ne ve složce skillu; skripty volej celou cestou (`<složka skillu>/scripts/…`, v příkladech zkráceno).

1. **Prohlédni celou stranu.** Zjisti rozvržení: kolik stran je na snímku, jaké jsou sloupce, zda záznam běží přes obě strany, kde začíná nový rok nebo obec. Spočítej záznamy na straně.
2. **Nařež sken na výřezy**, protože celá dvoustrana se při zobrazení zmenší a detaily písma zmizí:
   ```
   python scripts/priprav_sken.py CESTA [CESTA...] -o PRACOVNI_SLOZKA
   ```
   Přijímá obrázky, PDF i složky. Vytvoří přehled a překrývající se výřezy. Přehled použij na orientaci, přepisuj z výřezů.
3. **Přečti [references/cteni.md](references/cteni.md)**, pokud je zápis latinsky, německy nebo kurentem. Jsou tam termíny, zkratky, záměny písmen a pravidla pro příjmení.
4. **Fáze čtení: přepisuj sken po skenu** do samostatných souborů `prepis/0001.jsonl`, `prepis/0002.jsonl`… (pořadí skenu, formát níže). Ukládej po každém skenu, aby se práce neztratila a šlo opravit jediný sken. Drž pořadí záznamů v knize. Jména, příjmení i obce piš tak, jak jsou zapsané, `příjmení (moderně)` vynech.
5. **Ověř každý sken druhým čtením.** Sedí počet záznamů? Nechybí první a poslední? Nejsou údaje posunuté o řádek? Pak si každé sporné místo (otazníky, neobvyklá příjmení, číslice) otevři zvětšené a v šedi se zvýrazněným inkoustem:
   ```
   python scripts/priprav_sken.py sken.jpg -o PRACOVNI_SLOZKA --vyrez 10,40,45,48 --kontrast
   ```
   Souřadnice jsou `x0,y0,x1,y1` v procentech celého snímku; rozsah každého výřezu skript vypisuje. Malý sken (strana pod 1500 px) řež na užší výřezy, třeba jen jméno otce. Porovnej slovo s čitelnějším výskytem jinde na snímku, hlavně mezi **kmotry**: rodiče z jednoho záznamu bývají kmotry v jiném, často i s jménem manželky a obcí. Když nejistota trvá, otazník zůstává.
6. **Fáze převodu.** Až je dávka přečtená a ověřená, nech si vypsat všechny zapsané podoby:
   ```
   python scripts/vytvor_xlsx.py prepis --typ narozeni --priprav-prevody prevody.csv
   ```
   Vznikne tabulka `druh;zápis;orig;moderně;výskyt`. Známá křestní jména jsou předvyplněná, zbytek doplň: u jmen a obcí jen *moderně*, u příjmení *moderně* a tam, kde je zápis přechýlený, i *orig* (`Nowakowa` → `Nowak`, `Novák`); prázdný *orig* znamená stejný jako zápis. Podoby vidíš pohromadě, takže varianty téhož příjmení sjednoť. Objeví-li se podezřele podobná dvojice, vrať se ke skenu: může to být chyba čtení, tu oprav v přepisu, ne převodem. Otazníky nepřenášej, skript je zachová sám. Po přidání dalších skenů spusť příkaz znovu, vyplněné řádky zůstanou.

   Potom **sestav xlsx** skriptem, nikdy ručně, aby sloupce, vzorce a podbarvení byly vždy stejné:
   ```
   python scripts/vytvor_xlsx.py prepis --typ narozeni --prevody prevody.csv -o krty_lhota_1784-1790.xlsx
   ```
   `--typ` je `narozeni`, `snatky` nebo `umrti`. `--kontrola` jen ověří data a nic nezapíše. `--pripojit` přidá záznamy do existujícího souboru (viz níže). Více typů může být v jednom sešitu, každý má svůj list.
7. **Zkontroluj hotový xlsx** a projdi výpis:
   ```
   python scripts/zkontroluj_xlsx.py krty_lhota_1784-1790.xlsx
   ```
   `CHYBA` znamená porušenou strukturu (sloupce, `id`, vzorec věku, červené pravidlo, číslo uložené jako text) a musí se opravit. `K OVĚŘENÍ` je podezřelý obsah: neznámé křestní jméno, jedno příjmení normalizované různě, rok mimo pořadí. O něm rozhoduje sken, ne skript.
8. **Nabídni tabulku v Claude Sheets**, pokud jsou k dispozici (typ artefaktu „Sheets“ a konektor Claude Docs): uživatel ji může hned procházet a opravovat vedle konverzace. Postup je v [references/claude-sheets.md](references/claude-sheets.md). Zdrojem je vždy hotový xlsx; nepřepisuj data do buněk ručně. Když Sheets k dispozici nejsou, stačí xlsx.

Na závěr uživateli stručně napiš: počet záznamů, počet nejistých buněk, zvolené normalizace příjmení, které stojí za kontrolu, a nová křestní jména mimo tabulku.

## Navázání na rozdělaný index

Uživatel už může mít index hotový do určitého snímku, vedený ručně nebo z dřívějška. Jeho řádky jsou jeho práce: neměň je, neřaď a nepřepisuj, ani když by podle pravidel výše vypadaly jinak. Najdeš-li v nich chybu, napiš mu ji.

1. Spusť na soubor `zkontroluj_xlsx.py`. Nesedí-li sloupce, domluv se s uživatelem, než budeš pokračovat. Ostatní nálezy ve starých řádcích jen shrň na konci.
2. Přečti si posledních asi 30 řádků a přehled použitých obcí, příjmení a poznámek. Zjisti, **kde index končí** (snímek, folio, poslední záznam), a **jak je veden**: jakou podobu mají obce a moderní příjmení a jak zní poznámky. Stávající zvyklost má přednost před tím, co bys zvolil sám, jinak se stejná rodina rozpadne na dvě.
3. První nový sken porovnej s posledními řádky. Je-li strana přepsaná zčásti, pokračuj až za posledním zapsaným záznamem.
4. Čti a převáděj ve dvou fázích jako jinde. Když při přípravě převodů uvedeš i index, předvyplní se příjmení a obce podle něj. Připoj jen nové přepisy:
   ```
   python scripts/vytvor_xlsx.py prepis/0069.jsonl --typ narozeni --priprav-prevody prevody.csv -o index.xlsx
   python scripts/vytvor_xlsx.py prepis/0069.jsonl --typ narozeni --prevody prevody.csv -o index.xlsx --pripojit
   ```
   List se pozná podle hlavičky, ať se jmenuje jakkoli; je-li vhodných víc, vyber ho přes `--list`. Skript pokračuje v `id`, převezme písmo a ohraničení, roztáhne excelovou tabulku, doplní chybějící červené pravidlo a předchozí stav uloží vedle jako `index_zaloha.xlsx` (vždy jen stav před posledním připojením). Soubor nesmí být otevřený v Excelu.
5. Projdi upozornění: příjmení dosud modernizované jinak, nová obec, snímek, který už v indexu je.

Vede-li uživatel index v Claude Sheets, připisuj přímo tam, viz [references/claude-sheets.md](references/claude-sheets.md).

## Šablony pro ruční zápis

Chce-li uživatel prázdnou tabulku k ručnímu vyplňování, zkopíruj mu `assets/sablona_narozeni.xlsx`, `assets/sablona_snatky.xlsx` nebo `assets/sablona_umrti.xlsx`. Mají hlavičky, červené pravidlo i vzorec věku a záznamy do nich jde i připojit přes `--pripojit`. Vytváří je `vytvor_xlsx.py --sablona`, takže je neupravuj ručně: po změně sloupců ve skriptu je znovu vygeneruj.

## Formát přepisu (JSONL)

Na každém řádku jeden objekt. Klíče jsou přesné názvy sloupců; uváděj jen vyplněné. `id` a `věk total` nepiš, doplní je skript. `příjmení (moderně)` uveď, jen když se má v jediném záznamu odchýlit od tabulky převodů. Jasnou zkratku jména rozepiš v jazyce zápisu (`Joh.` u chlapce → `Johann`), aby se při převodu nepletla s jinou. Řádek s `_výchozí` nastaví hodnoty pro všechny následující záznamy v souboru, dokud je další takový řádek nezmění (`null` hodnotu zruší):

```json
{"_výchozí": {"snímek": 12, "folio": 48, "rok": 1785, "obec": "Lhota"}}
{"jméno dítěte": "Johann", "příjmení (orig)": "Nowak", "jméno otce": "Mathes", "jméno matky": "Katharina", "číslo domu": 7}
{"jméno dítěte": "Maria Anna", "příjmení (orig)": "Dworz?k", "jméno otce": "?", "jméno matky": "Anna", "číslo domu": "1?", "poznámka": "dvojče"}
{"_výchozí": {"folio": 49}}
```

## Společná pravidla

**Prázdno a otazník**

| Situace | Hodnota |
|---|---|
| Údaj na skenu není | prázdná buňka (klíč vynech) |
| Údaj tam je, ale nejde přečíst | `?` |
| Čitelná je jen část | `Nov?k`, `1?` |
| Přečteno, ale nejisté | `Novák?` |

Koncový otazník kryje i nečitelný konec (`R?`, `2?`). Je-li příčina fyzická, napiš ji do poznámky (`jméno matky zakryté skvrnou`).

Otazník dej vždy, když si umíš představit i jiné rozumné čtení. Nedomýšlej si častější jméno místo toho, co je napsáno. Co ale bezpečně plyne z kontextu, vyplň bez otazníku: folio 49 mezi 48 a 50, rok z nadpisu oddílu, „detto“ / „idem“ / uvozovky z předchozího řádku. Buňky s `?` se v Excelu samy obarví červeně, proto otazník nepoužívej k ničemu jinému, ani v poznámce.

Pravidla pro jména, příjmení a obec níže popisují výsledek v xlsx, tedy fázi převodu.

**Křestní jména** jsou jen v normalizované české podobě podle [references/krestni-jmena.csv](references/krestni-jmena.csv) (Johann, Joannes → Jan; Wenzel → Václav). Pohlaví pomáhá rozlišit zkratky. U více jmen normalizuj každé (Franz Xaver → František Xaver). `Marianna` psaná jako jedno slovo je `Marie`; `Maria Anna` psaná jako dvě slova jsou dvě křestní jména, `Marie Anna`. Při čtení proto rozlišuj, zda jde o jedno slovo, nebo dvě. Jméno mimo tabulku převeď na běžnou českou podobu, drž se jí v celé knize a na konci ho uveď uživateli. Schválí-li ho, přidej ho do tabulky na správné místo; řádky jsou seřazené podle prvního sloupce v české abecedě (č za c, ch za h, ř za r…), muži i ženy dohromady.

**Příjmení** jsou dvojí:
- *(orig)* zachovává zapsaný pravopis (`Nowak`, `Schmidt`, `Dworzak`),
- *(moderně)* je dnešní česká podoba (`Novák`, `Dvořák`). U německých příjmení jedna zvolená běžná podoba pro všechny varianty v knize (Schmied, Schmidt, Schmid → `Schmidt`).

Obě jsou **vždy nepřechýlená**, stejná pro muže i ženu: `Nowakowa` → orig `Nowak`, moderně `Novák`; `Novotná` → `Novotný`; německé `Müllerin` → `Müller`.

**Jméno bez přívlastku = křestní.** Sloupce jako otec, rodič, partner nebo bývalý manžel obsahují jen křestní jméno. Příjmení a křestní jméno nikdy nespojuj do jedné buňky.

**Folio** je číslo strany, na které záznam začíná. Nejdřív urči, jak je kniha číslovaná:
- *po stranách* (čísla jsou i na levých stranách): strana bez čísla je o 1 víc než předchozí, o 1 míň než následující. Levá 48 a pravá bez čísla → 49, bez otazníku.
- *po listech* (čísla jen na pravých stranách): levá strana je rub předchozího listu. Pravá 48 → levá 47. Písmena r/v nepřidávej, pokud v knize nejsou.
- Není-li na snímku žádné číslo a neplyne ani ze sousedních snímků, nech prázdné. Otazník dej, jen když si čísla odporují nebo nejde poznat způsob číslování.

**Obec** piš dnešním českým názvem, jde-li jistě určit, jinak jak je zapsána. V celé knize jednotně. Chybí-li nadpis oddílu, zkus ji odvodit: když jsou rodiče jinde na snímku uvedeni jako kmotři „von Kanitz“, jde o oddíl Kanic. Jedna shoda nestačí; obec odvozenou takto uveď v závěrečné zprávě s důvodem. Obec kmotrů sama o sobě obcí záznamu není.

**Poznámka** je pro věci mimo běžný vzorec. Piš krátce, česky a ustálenými výrazy, ať se v nich dá filtrovat; víc poznámek odděl středníkem: `nemanželské`, `dvojče`, `mrtvě narozené`, `brzy zemřelo`, `pokřtěno v nouzi`, `legitimizováno`, `rozvedený`, `škrtnutý záznam`, `pozdější přípisek: …`, `alias …`. Patří sem i násilná smrt, epidemie a výjimečné postavení (šlechtic, voják, učitel, úředník, tulák). Rutinní údaje vynech, pokud si o ně uživatel neřekne: přesné datum, kmotry, svědky, kněze, rodné příjmení matky, běžná povolání (sedlák, chalupník, podruh, řemeslník, mlynář).

Škrtnuté a nedokončené záznamy přepiš také a uveď to v poznámce.

## Sloupce podle typu

Pořadí a názvy jsou pevné a hlídá je skript. Každý výstup má všechny sloupce, i úplně prázdné: xlsx, Sheets **i tabulka vypsaná v odpovědi**. Zkrácená tabulka v chatu vypadá, jako by sloupce chyběly i v souboru; když se celá nehodí, nevypisuj žádnou a odkaž na soubor. Nepřidávej ani nepřejmenovávej sloupce; co se nevejde, patří do poznámky.

### Narození / křty (`narozeni`)

`id, snímek, folio, rok, jméno dítěte, příjmení (orig), příjmení (moderně), jméno otce, jméno matky, obec, číslo domu, poznámka`

- *jméno dítěte* – všechna křestní jména, jsou-li uvedena.
- *příjmení* – příjmení otce. U nemanželského dítěte příjmení matky, otec prázdný (není-li zapsán), v poznámce `nemanželské`.
- Řádek pod záznamem (`Hebamme …`, `Hebamme dieselbe`) je porodní bába a sloupec „Hat getauft“ křtící kněz, ne rodiče. Datum ve tvaru zlomku (`1/2`) je den narození a den křtu.
- Prázdný nebo proškrtnutý otec a značka v posledním sloupci „Unehelich“ znamenají nemanželské dítě. Rozporné značky v kolonkách (dívka označená jako chlapec) patří do poznámky.
- Dvojčata jsou dva záznamy, oba s poznámkou `dvojče`. Písař často označí až druhé dítě, proto se vrať a doplň i první.

### Sňatky (`snatky`)

`id, snímek, folio, rok, příjmení (orig) (ž), příjmení (moderně) (ž), jméno (ž), otec (ž), stav (ž), obec (ž), číslo domu (ž), příjmení (orig) (n), příjmení (moderně) (n), jméno (n), rodič (n), stav (n), rodné příjmení (orig) (n), rodné příjmení (moderně) (n), bývalý manžel (n), obec (n), číslo domu (n), obec, číslo domu, poznámka`

(ž) = ženich, (n) = nevěsta.

- *stav* – jen `vdovec` / `vdova`. Prázdno znamená svobodný/á, nevypisuj to.
- *rodič (n)* – otec nevěsty; jen když není uveden, tak matka.
- U vdovy je *příjmení (n)* po zemřelém manželovi a *rodné příjmení (n)* za svobodna, pokud ho zápis uvádí. U svobodné nevěsty vyplň jen *příjmení (n)*; *rodné příjmení* nech prázdné, neopakuj ho.
  „Anna, vdova po Janu Novákovi, dcera Martina Dvořáka“ → příjmení `Novák`, rodné příjmení `Dvořák`, rodič `Martin`, bývalý manžel `Jan`, stav `vdova`.
- *obec* bez přívlastku – obec, ke které zápis přísluší (bývá společná pro knihu nebo oddíl). *číslo domu* bez přívlastku – jen když není jasné, komu z dvojice patří; jinak ho dej k ženichovi či nevěstě.

### Úmrtí / pohřby (`umrti`)

`id, snímek, folio, rok, jméno, příjmení (orig), příjmení (moderně), rodič/partner, R, M, D, H, věk total, obec, číslo domu, místo pohřbení, poznámka`

- *rodič/partner* – křestní jméno uvedené osoby. Je-li jich víc, u dítěte a svobodného otec, u vdaných a ovdovělých partner.
- *R, M, D, H* – roky, měsíce, dny a hodiny věku, jen čísla a jen to, co je zapsáno: „2 roky 3 měsíce“ → R 2, M 3. Převody: půl roku → M 6, ¾ roku → M 9, 3 týdny → D 21. Žádné nuly navíc.
- *věk total* – počítá vzorec (věk v letech).
- *místo pohřbení* – jen je-li výslovně uvedeno.
- Mrtvě narozené dítě: jméno a věk prázdné, v poznámce `mrtvě narozené`.
