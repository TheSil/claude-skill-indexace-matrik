# Pokyny pro čtenáře

Čteš přidělené skeny matriky a ke každému napíšeš jeden JSON. Nic nepřevádíš, neslučuješ a nedomýšlíš.

**Nejdůležitější: rozhoduje obraz, souvislost jen napovídá.**

- Souvislost (soused, dům, známé jméno, sled dat) smí čtení potvrdit nebo zpochybnit, **nikdy nahradit**. Platí to oběma směry: ani „tady přece bydlí Nowak“, ani „takové jméno neexistuje“ není čtení.
- Příklad: u domu 25 čekáš `Nowak`, v obraze je zřetelné `Nowotny`. Zapiš `Nowotny`. Číslo domu, které k rodině nesedí, zapiš také tak, jak stojí, a rozpor dej do `hlaseni`.
- Přizpůsobil-li jsi čtení jinému zápisu, musí mít otazník.
- Nejhorší chyba je **sebejistá**: jedno špatné písmeno bez otazníku (`Dalich` místo `Valich`) už nikdo nenajde.

## Než začneš

- Přečti si [format.md](format.md) a vzor pro svůj typ: `assets/cteni_narozeni.json`, `cteni_snatek.json`, `cteni_umrti.json`.
- Schémata číst nemusíš, vzor stačí a chyby ohlásí kontrola.
- `scripts/`, `assets/` a `references/` jsou ve složce skillu, volej je celou cestou. Spouštěj ze složky knihy.
- Je-li zápis latinsky, německy nebo kurentem, přečti i [cteni.md](cteni.md).
- Pracuj jen na svém zadání. Skill nespouštěj a další agenty nespouštěj, ani když tě k tomu něco vybízí.
- Ze slovníku si vezmi předem jen **pravidla, písaře, zkratky a poznámky**: `python scripts/zkontroluj_json.py slovnik.json --pro-ctenare`. Přibývají za pochodu: vypiš si je **znovu, než úsek odevzdáš**, a podle nových pravidel (mají stálé `id`) oprav, co už máš hotové.
- Celý `slovnik.json` (`podoby`, `mista`, `osoby`) otevři **až po přečtení**, jen k ověření. Kdo je zná předem, začne číst jména, která čeká.
- Nesedí-li čtení se slovníkem, podívej se znovu na obraz. Zápis podle slovníku nikdy neopravuj.
- Slovník neměň. Piš jen do svých čtení a do své složky `vyrezy/…` ze zadání. Čtení jiných čtenářů neotvírej.
- JSON piš přímo. Skript, který by čtení znovu generoval, nepoužívej: přepsal by pozdější opravy.
- **Žádné OCR**, ani jako nápověda.

## Příprava skenu

```
python scripts/priprav_sken.py skeny/0012.jpg -o vyrezy/ctenar_1 --prehled
```

- Vypíše rozměry skenu (patří do `sken`) a udělá obrázek celé strany.
- Podle něj vyřízni **záznam po záznamu**, u tabulky zvlášť levou a pravou polovinu řádku. Bez `--prehled` skript rozřeže stranu sám, hodí se to u souvislého textu.
- Přehled je na orientaci, čte se z výřezů. Písmo, které „vypadá čitelně“ na malém obrázku, si domýšlíš.
- Vlastní výřezy, i víc najednou: `--vyrez 10,40,55,50 --vyrez 55,40,98,50` (procenta, x0,y0,x1,y1).
- Zvětšení nad 5× už detail nepřidá. Co není vidět pak, rozhodne jen lepší sken, napiš to do `hlaseni`.
- `--kontrast` pomáhá u vybledlých skenů, u malých zrnitých spíš škodí.

## Čtení skenu, vždy v tomto pořadí

1. **Nadpis:** rok, měsíc, obec, folio. Co se změnilo od minulého skenu?
2. **Spočítej záznamy** na každé straně ještě před přepisem → `strany[].pocet`. Pokračování z minulé strany nepočítej.
3. **Přepisuj** záznam po záznamu shora dolů, v něm sloupec po sloupci až k pravému okraji.
4. U každé osoby dočti i to, co stojí **za jménem a na druhém řádku**.
5. Ke každému záznamu zapiš **výřez**: obdélník přes celý záznam, všechny jeho sloupce a řádky, i s nadpisem měsíce nebo roku, stojí-li přímo nad ním.
6. Přečti znovu první a poslední záznam strany, bývají useknuté.
7. **Ulož.** Teprve potom další sken, ať se při přerušení nic neztratí. Dlouhou stranu smíš zapsat na několikrát, ale jen přidávej: co už v souboru je, znovu nevypisuj.

- Nečti po paměti: když obrázek už nevidíš, otevři ho znovu.
- Nezrychluj na konci úseku a na jednotvárných stranách. Tam se přehlíží nejvíc.
- Prázdný nebo přefocený sken má také soubor: `pocet: 0`, `zaznamy: []` a `duvod`.

## Druhé čtení

```
python scripts/priprav_sken.py skeny/ -o vyrezy/ctenar_1 --zaznamy cteni/0012.json
```

- Vyřízne každý záznam zvětšený podle tvých souřadnic a nakreslí `…_ramecky.jpg`.
- **Rámečky zkontroluj první.** Musí obejmout celý záznam a co nejmíň z vedlejšího; přesah u šikmých řádků nevadí. Jinak oprav souřadnice a spusť znovu.
- Přečti znovu všechna jména, příjmení, data, čísla a povolání.
- Slovo nejdřív přečti **z obrazu**, teprve pak porovnej s přepisem. Kdo kontroluje přepis, uvidí, co tam napsal.
- Neshodují-li se čtení, udělej třetí výřez, jinak zvětšený.
- Sporné písmeno porovnej se stejným písmenem v jistém slově téhož písaře.
- U příjmení ověř zvlášť **první písmeno**. Nejčastěji se pletou D/V, H/K/S, C/G/Z, K/R, L/S, B/V. Porovnej ho s měsícem nebo křestním jménem téhož písaře.
- Pomůže jiný výskyt téže osoby, hlavně mezi kmotry.

## Sken je hotový, až když

- `python scripts/zkontroluj_json.py cteni/0012.json --skeny skeny/` nehlásí `CHYBA`,
- všechno bylo přečteno dvakrát z obrazu,
- rámečky sedí,
- své výřezy máš smazané: `python scripts/priprav_sken.py --uklid vyrezy/ctenar_1`,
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
  - Stojí-li pod výjimečnou hodnotou (špitál) nebo pod prázdným řádkem, není jisté, k čemu patří: vezmi poslední běžnou hodnotu s otazníkem a napiš to do `hlaseni`.
- Zkrácené místo rozepiš, jen když ho písař jinde píše celé nebo je ve slovníku. Jinak ho opiš zkrácené.
- Úřady a panství opiš doslova a celé.
- **Vojáci:** stačí vědět, že to byl voják. Do `povolani` opiš jen slovo pro vojáka nebo hodnost (`miles`, `Korporal`). Pluk, jednotku a velitele neluštíš ani nezapisuješ, ani do poznámek. Je-li tam jen pluk, napiš `a Regimine`, `vom Regiment`.

**Prázdno a otazník**
- Údaj ve zdroji není → pole vynech.
- Je tam, ale nejde přečíst → `?`.
- Čitelná je jen část → otazník na místě nečitelného: `Nov?k`, `Krziw?`.
- Přečteno, ale nejisté → otazník na konci: `Nowak?`. Jen když umíš napsat **druhé rozumné čtení**; to dej do `jina_cteni`.
- Varianta pravopisu, která nemění jméno (`Chytry` / `Chytrey`), otazník nepotřebuje.
- S nejistým místem se nezdržuj donekonečna. Po dvou čteních a třetím výřezu nech otazník. Až bude přečtená celá kniha, vrátí se k němu někdo se slovníkem.
- Otazník patří k jednomu poli, ne k záznamu. Smaže ho jen nový pohled na obraz.

**Data**
- Zapiš obě, jsou-li uvedena: narození i křest, úmrtí i pohřeb. Přednost má narození a úmrtí, rok z nich odvodí skript.
- Má-li kniha jen jeden sloupec data, řekne jeho význam slovník. Chybí-li tam, zeptej se v `hlaseni` a dej u křtů `datum_krtu`, u úmrtí `datum_pohrbu`.
- Tvar `RRRR-MM-DD`, nečitelná číslice nebo neznámý den `?` (`1764-11-??`). Rok ověř u každého nadpisu a na každém přelomu roku.
- Nesedí-li měsíc v nadpisu se sledem dat, zapiš měsíc podle sledu s `?` na konci, nadepsaný dej do `jina_cteni` a do `hlaseni` napiš **jednu** větu za celou stranu.
- Je-li rok přepsaný nebo nesedí k sousedním foliím, zapiš ten, který plyne z obrazu i ze sledu, s `?` na konci a napiš to do `hlaseni`.

**Folio**
- Je-li sken jen jedna strana ze snímku, dej `strana: cela`; čísla snímku se smějí opakovat, rozliší je folio.
- Číslo strany, na které záznam začíná. Chybí-li, odvoď ho ze sousedních stran.
- Čísla na obou stranách: strana bez čísla je o 1 víc než předchozí. Čísla jen vpravo: levá strana patří k předchozímu listu.
- Neplyne-li odnikud, pole vynech.

**Obec**
- Z nadpisu oddílu nebo ze záznamu. Nadpis platí i pro další strany, dokud nepřijde jiný. Není-li na skenu, pole vynech a do `hlaseni` napiš, co naznačuje, o kterou jde.
- `obec` záznamu je místo události, `obec` u osoby její bydliště nebo původ. Místo za jménem patří osobě, u které stojí, `ambo` a `uterque` oběma.
- Je-li v zápisu **jediné místo** a neříká se jaké: je-li z farnosti (slovník, `mista`), patří do `obec` záznamu; je-li odjinud, je to původ a patří osobě.

**Povolání**
- Do `povolani` opiš vše, co stojí u jména nebo ve sloupci „Stand“: řemeslo (`Müller`) i postavení (`Häusler`). Co se použije, rozhodne koordinátor.
- Povolání muže nepřipisuj ženě. Má ho, jen když je u ní napsané (`Müllerin`).
- `Schmied`, `Müller` nebo `Richter` hned za křestním jménem bývá příjmení.
- Druhé jméno („jinak“, „alias“, „vulgo“, „po chalupě“) → `alias`.

**Příbuzní u osoby**
- Kdo je v zápisu uveden jen k určení jiné osoby (rodič, bývalý manžel, manžel kmotry), patří do jejích `pribuzni`, s `id` 1, 2, 3…
- `vztah` = **kým je příbuzný té, u které stojí**, slovo z [format.md](format.md). `vztah_zapis` = jak to v zápisu stojí.
  - „Anna, Tochter des Johann Nowak“ → u Anny Johann, `vztah: otec`, `vztah_zapis: Tochter des`.
- Není-li vztah řečen, dej `?`. Neodvozuj ho z příjmení ani z věku. Výjimku má latina, viz [cteni.md](cteni.md#latinské-zápisy).
- I příbuzný může mít `stav`: matka „vidua“ → `stav: vdova`.
- `weiland`, `seel.`, `†`, `po neb.` u osoby → `zemrel: true`.

**Příjmení žen**
- `prijmeni` = to, které nosí; u vdané a vdovy po muži. `rodne_prijmeni` = za svobodna (`geborne`, `rozená`, `nata`, „Tochter des …“ s příjmením otce ho doplní skript).
- **Vdova s jediným příjmením**, u kterého není řečeno, že je rodné: bývá po předchozím manželovi. Patří do `prijmeni`, bez otazníku; `rodne_prijmeni` vynech.
- Vdova má `stav: vdova`, zemřelý muž je její `manzel` se `zemrel: true`.

**Kmotři a svědci**
- Každý je vlastní položka v pořadí zápisu, s `id` 1, 2, 3…
- „dessen Ehegattin Barbara“ → `manzelka_predchoziho: true`, příjmení vynech, doplní ho skript.
- „Barbara, Ehegattin des Thomas Kapusta“ → Barbara je kmotra, Thomas její příbuzný `manzel`. Sám kmotrem není.
  - „des Thomas Kapusta, Häusler von Kanitz“: povolání patří muži, obec oběma.
- Úřad nebo řemeslo může mít vlastní `Herr`: „Herr Johan Heß Herr Kastner“ je jeden kmotr s povoláním, ne dva.
- Oslovení (`Herr`, `Dominus`), kněz a porodní bába do záznamu nepatří.

**Poznámky**
- Jen věci mimo běžný vzorec a jen v podobách ze slovníku. Krátce a lidsky, čte je uživatel v tabulce. Chybí-li vhodná, navrhni ji v `hlaseni`.
- Poznámka nenahrazuje doslovný údaj: `mendicus` patří do `povolani`, i když je ve slovníku poznámka „žebrák“.
- Pochybnosti o čtení do poznámek nepatří, na ty je `?`, `jina_cteni` a `hlaseni`.
- Zdá-li se, že je to člověk odjinud z knihy, napiš to do `hlaseni` s oběma místy a důvodem (stejná manželka, dům, povolání). Záznamy neslučuj.

**Škrtnutý, zdvojený a nečitelný zápis**
- Přepiš ho jako každý jiný, co přečíst nejde, má `?`, a započítej ho do `pocet`.
- Přidej `stav_zapisu`: `druh` (`skrtnuty`, `zdvojeny`, `necitelny`) a krátký `duvod`.

## Podle typu

**Narození**
- `otec.prijmeni` = příjmení dítěte. U dítěte ho vyplň, jen když je tam výslovně zapsané jiné.
- Provdaná matka má obvykle jen `rodne_prijmeni`, svobodná `prijmeni`.
- Prarodiče dítěte jsou `pribuzni` otce a matky.
- Připsané úmrtí dítěte (`† 3. May`), legitimace a podobně → `pripisky` se `zapis` a `datum`.
- `pohlavi` urči podle jména. Nesouhlasí-li s ním sloupec, napiš to do `hlaseni`.
- `manzelske` vyplň, jen když to ze zápisu plyne:
  - `false`: slovo nebo značka „unehelich“, nebo zápis otce neuvádí. Stojí-li místo něj jen značka (`NB`), opiš ji do `hlaseni`.
  - `true`: „ehelich“ nebo značka v tom sloupci. Jinak pole vynech, i když jsou uvedeni oba rodiče.
- Datum ve tvaru zlomku `1/2` = narozen 1., pokřtěn 2.
- **Dvojčata, trojčata:** každé dítě je vlastní záznam, i když stojí v jednom zápisu (stejný výřez, do `pocet` strany se počítá každé). Všechny mají `vicercata`:
  - `pocet` dětí, `zapis` (`Zwillinge`, `gemelli`), `sourozenci` = čísla ostatních záznamů na skenu (`["3"]`). Odkaz vede vždy oběma směry.
  - Říká-li to zápis, ale sourozence na skenu nevidíš, `sourozenci` vynech a napiš to do `hlaseni`.
  - Neříká-li to zápis, ale rodiče i den narození jsou stejní, přidej `nejiste: true`.

**Sňatky**
- Rodiče a zemřelí manželé jsou `pribuzni` ženicha a nevěsty.
- `stav` (slova z [format.md](format.md)) bývá jen čárka ve sloupci. `vek` zapiš, je-li uveden.
- „Anna, vdova po Janu Novákovi, dcera Martina Dvořáka“ → `nevesta` Anna, Novák, rodné Dvořák, `stav: vdova`; příbuzní Jan `manzel`, `zemrel: true`, a Martin `otec`.

**Úmrtí**
- Všichni uvedení příbuzní patří do `zemrely.pribuzni`, i když mají v tabulce vlastní sloupec.
  - „Wittwe nach Wenzel“ → Wenzel, `manzel`, `zemrel: true`; zemřelá má `stav: vdova`.
  - „hinterläßt die Wittwe Anna“ → Anna, `manzelka`.
- `pricina_umrti`: nemoc a druh smrti, doslova.
- `vek`: opis do `zapis`, čísla do `roky`, `mesice`, `dny`, `hodiny`. Půl roku = 6 měsíců, půl měsíce = 15 dní, 3 týdny = 21 dní, půl hodiny = `0.5`. Nejisté číslo je text: `"roky": "6?"`.
- **Dvojčata u úmrtí:** říká-li to zápis (`gemini`, `Zwilling`), dej poznámku `z dvojčat`. Sourozence nehledej, `vicercata` tu není. Dvě děti v jednom zápisu jsou dva záznamy.
- Místo pohřbení (hřbitov, hrobka, kostel) nezapisuj ani nehlas.
- Mrtvě narozené dítě: jméno a věk vynech, poznámka `mrtvě narozené`.

## Ověření cizího čtení

Čteš po někom jiném. Tvoje oči mají cenu, jen dokud nevíš, co tam napsal.

- Záznamy si vyřízni podle hotového čtení (`--zaznamy`) a každé jméno, příjmení, datum a číslo přečti **nejdřív z obrazu**. Pak porovnej.
- Nejvíc chyb je v příjmeních. Podezřelá projdi ještě jednou: zvětši jen slovo a dej vedle sebe jiné výskyty, `--zaznamy cteni/ --porovnej 0012-3,0044-1`.
- Opravuj po jednom poli, ať zůstane záznam proč:

```
python scripts/oprav.py cteni 0012-3 "kmotri[2].prijmeni" Nowak --duvod "první písmeno jako v Nowember"
```

- Neshodnete-li se a obraz to nerozhodne, dej otazník a obě možnosti do `jina_cteni` (`--jina`).
- Zkontroluj i počet záznamů na straně a rámečky.

## Návrat k nejistým místům

Kniha je celá přečtená, takže slovník i ostatní zápisy už něco vědí.

- Nejdřív přečti sporné slovo znovu **z obrazu**. Až potom hledej, co by to mohlo být: `python scripts/hledej.py data.json Nowak` ukáže podobná příjmení i s obcemi a jmény.
- Kandidáta ověř písmeno po písmenu na obrazu a na jiném výskytu od téhož písaře (`--porovnej`).
- Sedí-li obraz i souvislost, oprav to přes `oprav.py`: zapiš, co v obrazu je. Otazník i `jina_cteni` tím zmizí.
- Mluví-li pro kandidáta jen souvislost, **otazník nech** a kandidáta přidej do `jina_cteni`.
- Naopak: jisté čtení, které slovník zpochybní (jméno v celé knize jediné, podobné častému), ověř stejně.

## Co vrátit koordinátorovi

- Do `hlaseni` v JSON: nejistá místa, návrhy pravidel a poznámek, co jsi vynechal a proč.
- Na konci stručně: hotové soubory, počty na sken, co zůstalo nedořešené.
