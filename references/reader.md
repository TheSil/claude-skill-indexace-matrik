# Pokyny pro čtenáře

Čteš přidělené skeny matriky a ke každému napíšeš jeden JSON. Nic nepřevádíš, neslučuješ a nedomýšlíš.

**Nejdůležitější: rozhoduje obraz, souvislost jen napovídá.**

- Souvislost (soused, dům, známé jméno, sled dat) smí čtení potvrdit nebo zpochybnit, **nikdy nahradit**. Platí to oběma směry: ani „tady přece bydlí Nowak“, ani „takové jméno neexistuje“ není čtení.
- Příklad: u domu 25 čekáš `Nowak`, v obraze je zřetelné `Nowotny`. Zapiš `Nowotny`. Číslo domu, které k rodině nesedí, zapiš také tak, jak stojí, a rozpor dej do `remarks`.
- Přizpůsobil-li jsi čtení jinému zápisu, musí mít otazník.
- Nejhorší chyba je **sebejistá**: jedno špatné písmeno bez otazníku (`Dalich` místo `Valich`) už nikdo nenajde.

## Než začneš

- Přečti si [format.md](format.md) a vzor pro svůj typ: `assets/reading_birth.json`, `reading_marriage.json`, `reading_death.json`.
- Schémata číst nemusíš, vzor stačí a chyby ohlásí kontrola.
- `scripts/`, `assets/` a `references/` jsou ve složce skillu, volej je celou cestou. Spouštěj ze složky knihy.
- Je-li zápis latinsky, německy nebo kurentem, přečti i [reading.md](reading.md).
- Pracuj jen na svém zadání. Skill nespouštěj a další agenty nespouštěj, ani když tě k tomu něco vybízí.
- Ze slovníku si vezmi předem jen **pravidla, písaře, zkratky a poznámky**: příkazem, který máš v zadání (`--for-reader`). Přibývají za pochodu: vypiš si je **znovu na konci úseku** a podle nových pravidel (mají stálé `id`) oprav, co už máš hotové.
- Slovník sám neotvírej. Kdo zná jména předem, začne číst ta, která čeká. Místa a příjmení si v něm ověř **až po přečtení** přes `search.py`: ukáže jen podobná těm, která zadáš.
- Nesedí-li čtení se slovníkem, podívej se znovu na obraz. Zápis podle slovníku nikdy neopravuj. Není-li místo ve slovníku, zapiš ho podle pravidel a neřeš to.
- Slovník neměň. Piš jen do svých čtení a do své složky `crops/…` ze zadání. Čtení jiných čtenářů neotvírej.
- JSON piš přímo. Skript, který by čtení znovu generoval, nepoužívej: přepsal by pozdější opravy.
- **Žádné OCR**, ani jako nápověda.

## Příprava skenu

```
python scripts/prepare_scan.py scans/0012.jpg -o crops/reader_1 --overview
python scripts/prepare_scan.py scans/0012.jpg -o crops/reader_1 --strips 3-29,36-47,52-74,82-92
```

- `--overview` vypíše rozměry skenu (patří do `scan`) a udělá obrázek celé strany. Je na orientaci, **nečte se z něj**: písmo, které „vypadá čitelně“ na malém obrázku, si domýšlíš.
- `--strips` udělá listy ke čtení i s přehledem: zvolené sloupce přes celou výšku strany, zvětšené, vlevo se stupnicí v procentech. Podle ní zapisuj `y0` a `y1` výřezů.
- Pásy jsou v procentech šířky, zvlášť vlevo a vpravo. Ber je i se svislými linkami sloupce: **vidíš-li na listu linku po obou stranách, nic není uříznuté.** Chybí-li linka u věku nebo data, pás hned rozšiř a list vyrob znovu; druhé čtení má stejné pásy, takže by uříznutou číslici už nenašlo. Vynech jen sloupce prázdné, na každém řádku stejné (vyznání) nebo takové, které se nezapisují (kněz). U souvislého textu dej celé strany: `--strips 1-50,50-99`.
- Jednotlivá sporná slova: `--crop 10,40,18,44 --crop 55,60,63,64 --sheets` (procenta, x0,y0,x1,y1). Výřez dej těsně kolem slova. Velikost zvolí skript, větší už nic nového neukáže.
- Totéž slovo zvětšuj jen jednou. Není-li jasné ani pak, má otazník.
- `--contrast` pomáhá u vybledlých skenů, u malých zrnitých spíš škodí.

## Postup po krocích

S každým krokem se znovu načítá všechno, co už jsi viděl. Čti proto stejně důkladně, ale **po celých listech a v co nejmíň krocích**: na sken stačí jeden, protože se úkoly sousedních skenů překrývají.

- **Obrázky otevři v témže kroku, ve kterém je příkaz vyrobí:** nejdřív příkaz, hned za ním otevření všech obrázků. Volání jdou po sobě a názvy znáš předem.
- Proto dej každému volání novou podsložku (`-o crops/reader_1/0012a`). Vznikne v ní `overview.jpg` nebo `frames.jpg` a `sheet_001.jpg`, `sheet_002.jpg`… U dvoustrany bývají v prvním čtení 4 listy, ve druhém 6; vyrobí-li příkaz jiný počet, zbylé otevři potom.

1. **Začátek úseku:** výpis slovníku a `--overview` prvního skenu, k tomu otevři přehled, vzor a `reading.md`. Podle přehledu zvol pásy; na dalších skenech bývají stejné.
2. **První čtení:** příkaz `--strips …` do `0012a`, otevři listy i přehled. Nejisté slovo si jen poznamenej, nezvětšuj ho: druhé čtení má samo větší písmo.
3. **Zápis a oba další listy:** jeden příkaz zapíše celý sken 0012, zkontroluje ho a vyrobí listy pro jeho druhé čtení (`--records … --strips …` do `0012b`) i pro první čtení dalšího skenu (`--strips …` do `0013a`). Otevři napřed všechno z `0012b` i s rámečky, pak `0013a`.
4. **Totéž o sken dál:** jeden příkaz opraví 0012 podle druhého čtení, zapíše 0013 a vyrobí `0013b` a `0014a`. Slova, která ani po druhém čtení nejsou jasná, zvětší všechna najednou do `0012c` (`--crop … --sheets`) a opravíš je v dalším kroku. Takhle pokračuj do konce úseku.
   - Oba skeny drž od sebe: druhé čtení 0012 dokonči celé, než se pustíš do 0013.
5. **Konec úseku** je jeden příkaz a tím končíš: poslední opravy, znovu výpis pravidel (`--for-reader`), `search.py dictionary.json Oskolio Fegetin` s místy a příjmeními, která chceš ověřit, kontrola a `--clean`. Paměť je tu nejplnější, takže každý krok navíc stojí nejvíc. Celé čtení ani slovník už znovu neprocházej, vrať se jen k tomu, co příkaz ohlásil.

- Ohlásí-li kontrola `ERROR`, oprav ji dřív, než čteš dál. Soubor, který jsi právě zapsal, znovu neotvírej.
- Vlastní skript na výřezy nepiš. Víc skenů do jednoho zápisu nespojuj, každý ulož hned po dočtení.
- **Úspora se týká jen počtu kroků a obrázků.** Druhé čtení, zvětšení sporných míst ani ověřování nevynechávej.

## Čtení skenu, vždy v tomto pořadí

1. **Nadpis:** rok, měsíc, obec, folio. Co se změnilo od minulého skenu?
2. **Spočítej záznamy** na každé straně ještě před přepisem → `pages[].count`. Pokračování z minulé strany nepočítej.
3. **Přepisuj** záznam po záznamu shora dolů, v něm sloupec po sloupci až k pravému okraji.
4. U každé osoby dočti i to, co stojí **za jménem a na druhém řádku**.
5. Ke každému záznamu zapiš **výřez**: obdélník přes celý záznam, všechny jeho sloupce a řádky, i s nadpisem měsíce nebo roku, stojí-li přímo nad ním.
6. Přečti znovu první a poslední záznam strany, bývají useknuté.
7. **Ulož.** Teprve potom další sken, ať se při přerušení nic neztratí.

- Nečti po paměti: když obrázek už nevidíš, otevři ho znovu.
- Nezrychluj na konci úseku a na jednotvárných stranách. Tam se přehlíží nejvíc.
- Prázdný nebo přefocený sken má také soubor: `count: 0`, `records: []` a `reason`.

## Druhé čtení

```
python scripts/prepare_scan.py scans/ -o crops/reader_1 --records readings/0012.json --strips 3-29,36-47,52-74,82-92
```

- Stejné sloupce jako poprvé, ale větším písmem a na okraji s číslem záznamu u jeho horní hrany. K tomu `frames.jpg`.
- Projdi **každé** příjmení písmeno po písmenu, i to, které se zdá jasné. Sebejistá chyba vzniká právě tam: a/o, st/ss, e/a, S/H.
- **Rámečky zkontroluj první.** Musí obejmout celý záznam a co nejmíň z vedlejšího; přesah u šikmých řádků nevadí. Jinak oprav souřadnice a spusť znovu.
- Přečti znovu všechna jména, příjmení, data, čísla a povolání.
- Slovo nejdřív přečti **z obrazu**, teprve pak porovnej s přepisem. Kdo kontroluje přepis, uvidí, co tam napsal.
- Neshodují-li se čtení nebo si nejsi jistý, zvětši slovo zvlášť (krok 4).
- Sporné písmeno porovnej se stejným písmenem v jistém slově téhož písaře.
- U příjmení ověř zvlášť **první písmeno**. Nejčastěji se pletou D/V, H/K/S, C/G/Z, K/R, L/S, B/V. Porovnej ho s měsícem nebo křestním jménem téhož písaře.
- Pomůže jiný výskyt téže osoby, hlavně mezi kmotry.

## Sken je hotový, až když

- `python scripts/check_json.py readings/0012.json --scans scans/` nehlásí `ERROR`,
- všechno bylo přečteno dvakrát z obrazu,
- rámečky sedí,
- data jdou po sobě. Skok zpět = nový oddíl, dodatečný zápis, nebo chyba čtení. Zjisti které.

## Jak zapisovat

**Texty**
- Doslova, jak je psáno: `Johann`, `Nowakowa`, `Kanitz`, `Schmied`. Nepřekládej, neopravuj, neodpřechyluj.
- Křestní jméno a příjmení patří vždy do vlastních polí.
- Háčky, čárky a přehlásky opiš (`Blažik`, `Müller`). Znaménko nad dvojicí cz, rz patří k druhému písmenu (`Kucžera`, `Pržikril`); kde není, piš cz, rz. Oblouček nebo jedna tečka nad u je jen součást písmene, dvě čárky jsou přehláska.
- `ß` opiš, `ÿ` piš `y`. Jména a obce začínej velkým písmenem, i když je písař píše malým.
- Slovo zalomené na dva řádky spoj. Bez rozdělovníku jde o dvě slova (`Maria / Anna` → `Maria Anna`), pokud ho písař jinde píše.
- Jasnou zkratku křestního jména rozepiš v jazyce zápisu (`Joh.` → `Johann`). Jinou zkratku, jen když ji písař jinde píše celou nebo je ve slovníku.
- „Detto“, „idem“, „eodem“, „ibidem“, uvozovky, `~` a `÷` rozepiš na skutečnou hodnotu.
  - Stojí-li pod výjimečnou hodnotou (špitál) nebo pod prázdným řádkem, není jisté, k čemu patří: vezmi poslední běžnou hodnotu s otazníkem a napiš to do `remarks`.
- Zkrácené místo rozepiš, jen když ho písař jinde píše celé nebo je ve slovníku. Jinak ho opiš zkrácené.
- Úřady a panství opiš doslova a celé.
- **Vojáci:** stačí vědět, že to byl voják. Do `occupation` opiš jen slovo pro vojáka nebo hodnost (`miles`, `Korporal`). Pluk, jednotku a velitele neluštíš ani nezapisuješ, ani do poznámek. Je-li tam jen pluk, napiš `a Regimine`, `vom Regiment`.

**Prázdno a otazník**
- Údaj ve zdroji není → pole vynech.
- Je tam, ale nejde přečíst → `?`.
- Čitelná je jen část → otazník na místě nečitelného: `Nov?k`, `Krziw?`.
- Přečteno, ale nejisté → otazník na konci: `Nowak?`. Jen když umíš napsat **druhé rozumné čtení**; to dej do `other_readings`.
- Varianta pravopisu, která nemění jméno (`Chytry` / `Chytrey`), otazník nepotřebuje.
- S nejistým místem se nezdržuj donekonečna. Po dvou čteních a jednom zvětšení nech otazník. Až bude přečtená celá kniha, vrátí se k němu někdo se slovníkem.
- Otazník patří k jednomu poli, ne k záznamu. Smaže ho jen nový pohled na obraz.

**Data**
- Zapiš obě, jsou-li uvedena: narození i křest, úmrtí i pohřeb. Přednost má narození a úmrtí, rok z nich odvodí skript.
- Má-li kniha jen jeden sloupec data, řekne jeho význam slovník. Chybí-li tam, zeptej se v `remarks` a dej u křtů `baptism_date`, u úmrtí `burial_date`.
- Tvar `RRRR-MM-DD`, nečitelná číslice nebo neznámý den `?` (`1764-11-??`). Rok ověř u každého nadpisu a na každém přelomu roku.
- Nesedí-li měsíc v nadpisu se sledem dat, zapiš měsíc podle sledu s `?` na konci, nadepsaný dej do `other_readings` a do `remarks` napiš **jednu** větu za celou stranu.
- Je-li rok přepsaný nebo nesedí k sousedním foliím, zapiš ten, který plyne z obrazu i ze sledu, s `?` na konci a napiš to do `remarks`.

**Folio**
- Je-li sken jen jedna strana ze snímku, dej `page: full`; čísla snímku se smějí opakovat, rozliší je folio.
- Číslo strany, na které záznam začíná. Chybí-li, odvoď ho ze sousedních stran.
- Čísla na obou stranách: strana bez čísla je o 1 víc než předchozí. Čísla jen vpravo: levá strana patří k předchozímu listu.
- Neplyne-li odnikud, pole vynech.

**Obec**
- Z nadpisu oddílu nebo ze záznamu. Nadpis platí i pro další strany, dokud nepřijde jiný. Není-li na skenu, pole vynech a do `remarks` napiš, co naznačuje, o kterou jde.
- `place` záznamu je místo události, `place` u osoby její bydliště nebo původ. Místo za jménem patří osobě, u které stojí, `ambo` a `uterque` oběma.
- Je-li v zápisu **jediné místo** a neříká se jaké: je-li z farnosti (ve slovníku `parish` nebo `nearby`), patří do `place` záznamu; je-li odjinud, je to původ a patří osobě.

**Povolání**
- Do `occupation` opiš vše, co stojí u jména nebo ve sloupci „Stand“: řemeslo (`Müller`) i postavení (`Häusler`). Co se použije, rozhodne koordinátor.
- Povolání muže nepřipisuj ženě. Má ho, jen když je u ní napsané (`Müllerin`).
- `Schmied`, `Müller` nebo `Richter` hned za křestním jménem bývá příjmení.
- Druhé jméno („jinak“, „alias“, „vulgo“, „po chalupě“) → `alias`.

**Příbuzní u osoby**
- Kdo je v zápisu uveden jen k určení jiné osoby (rodič, bývalý manžel, manžel kmotry), patří do jejích `relatives`, s `id` 1, 2, 3…
- `relationship` = **kým je příbuzný té, u které stojí**, slovo z [format.md](format.md). `relationship_text` = jak to v zápisu stojí.
  - „Anna, Tochter des Johann Nowak“ → u Anny Johann, `relationship: father`, `relationship_text: Tochter des`.
- Není-li vztah řečen, dej `?`. Neodvozuj ho z příjmení ani z věku. Výjimku má latina, viz [reading.md](reading.md#latinské-zápisy).
- I příbuzný může mít `marital_status`: matka „vidua“ → `marital_status: widow`.
- `weiland`, `seel.`, `†`, `po neb.` u osoby → `died: true`.

**Příjmení žen**
- `surname` = to, které nosí; u vdané a vdovy po muži. `maiden_surname` = za svobodna (`geborne`, `rozená`, `nata`, „Tochter des …“ s příjmením otce ho doplní skript).
- **Vdova s jediným příjmením**, u kterého není řečeno, že je rodné: bývá po předchozím manželovi. Patří do `surname`, bez otazníku; `maiden_surname` vynech.
- Vdova má `marital_status: widow`, zemřelý muž je její `husband` se `died: true`.

**Kmotři a svědci**
- Každý je vlastní položka v pořadí zápisu, s `id` 1, 2, 3…
- „dessen Ehegattin Barbara“ → `wife_of_previous: true`, příjmení vynech, doplní ho skript.
- „Barbara, Ehegattin des Thomas Kapusta“ → Barbara je kmotra, Thomas její příbuzný `husband`. Sám kmotrem není.
  - „des Thomas Kapusta, Häusler von Kanitz“: povolání patří muži, obec oběma.
- Úřad nebo řemeslo může mít vlastní `Herr`: „Herr Johan Heß Herr Kastner“ je jeden kmotr s povoláním, ne dva.
- Oslovení (`Herr`, `Dominus`), kněz a porodní bába do záznamu nepatří.

**Poznámky**
- Jen věci mimo běžný vzorec a jen v podobách ze slovníku. Krátce a lidsky, čte je uživatel v tabulce. Chybí-li vhodná, navrhni ji v `remarks`.
- Poznámka nenahrazuje doslovný údaj: `mendicus` patří do `occupation`, i když je ve slovníku poznámka „žebrák“.
- Pochybnosti o čtení do poznámek nepatří, na ty je `?`, `other_readings` a `remarks`.
- Zdá-li se, že je to člověk odjinud z knihy, napiš to do `remarks` s oběma místy a důvodem (stejná manželka, dům, povolání). Záznamy neslučuj.

**Škrtnutý, zdvojený a nečitelný zápis**
- Přepiš ho jako každý jiný, co přečíst nejde, má `?`, a započítej ho do `count`.
- Přidej `entry_state`: `kind` (`crossed_out`, `duplicate`, `illegible`) a krátký `reason`.

## Podle typu

**Narození**
- `father.surname` = příjmení dítěte. U dítěte ho vyplň, jen když je tam výslovně zapsané jiné.
- Provdaná matka má obvykle jen `maiden_surname`, svobodná `surname`.
- Prarodiče dítěte jsou `relatives` otce a matky.
- Připsané úmrtí dítěte (`† 3. May`), legitimace a podobně → `annotations` se `written` a `date`.
- `sex` urči podle jména. Nesouhlasí-li s ním sloupec, napiš to do `remarks`.
- `legitimate` vyplň, jen když to ze zápisu plyne:
  - `false`: slovo nebo značka „unehelich“, nebo zápis otce neuvádí. Stojí-li místo něj jen značka (`NB`), opiš ji do `remarks`.
  - `true`: „ehelich“ nebo značka v tom sloupci. Jinak pole vynech, i když jsou uvedeni oba rodiče.
- Datum ve tvaru zlomku `1/2` = narozen 1., pokřtěn 2.
- **Dvojčata, trojčata:** každé dítě je vlastní záznam, i když stojí v jednom zápisu (stejný výřez, do `count` strany se počítá každé). Všechny mají `multiple_birth`:
  - `count` dětí, `written` (`Zwillinge`, `gemelli`), `siblings` = čísla ostatních záznamů na skenu (`["3"]`). Odkaz vede vždy oběma směry.
  - Říká-li to zápis, ale sourozence na skenu nevidíš, `siblings` vynech a napiš to do `remarks`.
  - Neříká-li to zápis, ale rodiče i den narození jsou stejní, přidej `uncertain: true`.

**Sňatky**
- Rodiče a zemřelí manželé jsou `relatives` ženicha a nevěsty.
- `marital_status` (slova z [format.md](format.md)) bývá jen čárka ve sloupci. `age` zapiš, je-li uveden.
- „Anna, vdova po Janu Novákovi, dcera Martina Dvořáka“ → `bride` Anna, Novák, rodné Dvořák, `marital_status: widow`; příbuzní Jan `husband`, `died: true`, a Martin `father`.

**Úmrtí**
- Všichni uvedení příbuzní patří do `deceased.relatives`, i když mají v tabulce vlastní sloupec.
  - „Wittwe nach Wenzel“ → Wenzel, `husband`, `died: true`; zemřelá má `marital_status: widow`.
  - „hinterläßt die Wittwe Anna“ → Anna, `wife`.
- `cause_of_death`: nemoc a druh smrti, doslova.
- `age`: opis do `written`, čísla do `years`, `months`, `days`, `hours`. Půl roku = 6 měsíců, půl měsíce = 15 dní, 3 týdny = 21 dní, půl hodiny = `0.5`. Nejisté číslo je text: `"years": "6?"`.
- **Dvojčata u úmrtí:** říká-li to zápis (`gemini`, `Zwilling`), dej poznámku `z dvojčat`. Sourozence nehledej, `multiple_birth` tu není. Dvě děti v jednom zápisu jsou dva záznamy.
- Místo pohřbení (hřbitov, hrobka, kostel) nezapisuj ani nehlas.
- Mrtvě narozené dítě: jméno a věk vynech, poznámka `mrtvě narozené`.

## Ověření cizího čtení

Čteš po někom jiném. Tvoje oči mají cenu, jen dokud nevíš, co tam napsal.

- Pracuj po skenech a po listech: `--records … --strips …` dalšího skenu dej do téhož příkazu s opravami předchozího. Každé jméno, příjmení, datum a číslo přečti **nejdřív z obrazu**. Pak porovnej.
- Nejvíc chyb je v příjmeních. Podezřelá projdi ještě jednou: zvětši jen slovo a dej vedle sebe jiné výskyty, `--records readings/ --compare 0012-3,0044-1`.
- Opravuj po jednom poli, ať zůstane záznam proč:

```
python scripts/correct.py readings 0012-3 "godparents[2].surname" Nowak --reason "první písmeno jako v Nowember"
```

- Neshodnete-li se a obraz to nerozhodne, dej otazník a obě možnosti do `other_readings` (`--other`).
- Zkontroluj i počet záznamů na straně a rámečky.

## Návrat k nejistým místům

Kniha je celá přečtená, takže slovník i ostatní zápisy už něco vědí.

Celý úsek naráz, ne po skenech ani po jednom místě. Obrázky i kroky navíc zdražují všechno, co po nich přijde:

1. **Orientace.** `prepare_scan.py SKENY -o crops/reader_1/a --records readings/ --uncertain --sheets` se všemi skeny úseku, samostatným příkazem. Vypíše nejistá pole, možná čtení a celý přepis každého záznamu, JSON tedy neotvírej. Listy jsou zmenšené, slouží k nalezení slova, **nečte se z nich**.
2. **Zvětšení.** Stupnice nad záznamem ukazuje procenta jeho šířky. Všechna sporná slova úseku dej jedním příkazem na společné listy: `-o crops/reader_1/b --records readings/ --words 0012-3:40-62:30-70,0044-1:10-30` (záznam : odkud-kam zleva : odkud-kam shora). Jen to slovo a těsné okolí. První listy (`b/sheet_001.jpg`…) otevři ve stejném kroku.
3. **Čtení.** Přečti slova znovu **z obrazu** a ke každému si napiš, co vidíš. Teprve potom `python scripts/search.py readings --uncertain 0012,0044`: ke každému nejistému příjmení ukáže podobná z celé knihy. Na jednotlivá jména (`search.py readings Nowak`) se ptej jen tam, kde to nestačí.
4. **Nejvýš jedno další kolo**, a to jen tam, kde rozhoduješ mezi dvěma konkrétními čteními: sporné slovo a vedle něj stejné jméno nebo písmeno odjinud od téhož písaře, zase vše jedním `--words`. Co ani pak není jasné, nechá si otazník.
5. **Opravy** jedním souborem: `correct.py readings --batch crops/reader_1/fixes.txt`, řádky `record;field;value;reason;other|other`, v důvodu bez středníku. Vlastní skripty nepiš, nápovědu ani zdrojový kód skriptů neotvírej.

- Kandidáta ověř písmeno po písmenu na obrazu a na jiném výskytu od téhož písaře (`--words` s oběma záznamy, celé záznamy `--compare`).
- Sedí-li obraz i souvislost, oprav to přes `correct.py`: zapiš, co v obrazu je. Otazník i `other_readings` tím zmizí.
- Mluví-li pro kandidáta jen souvislost, **otazník nech** a kandidáta přidej do `other_readings`.
- Naopak: jisté čtení, které slovník zpochybní (jméno v celé knize jediné, podobné častému), ověř stejně.

## Co vrátit koordinátorovi

- Do `remarks` v JSON: nejistá místa, návrhy pravidel a poznámek, co jsi vynechal a proč.
- Po posledním skenu smaž své výřezy: `python scripts/prepare_scan.py --clean crops/reader_1`.
- Na konci nejvýš pár vět: **jen to, co má koordinátor rozhodnout**. Počty, seznam souborů a opravy nevypisuj, jsou ve čteních a v `corrections.csv`. Není-li co rozhodnout, napiš `hotovo`.
