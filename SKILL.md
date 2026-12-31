---
name: indexace-matrik
description: Přepis skenů matrik (narození/křty, sňatky, úmrtí) do pevného JSON a Excelu. Použij vždy, když uživatel dá sken či snímek matriky nebo farní knihy k přepsání, indexaci či doplnění tabulky.
---

# Indexace matrik

- Hlavní výstup je **JSON** pevného formátu. Excel je jeden z odvozených výstupů, nic se v něm neopravuje.
- Rozhoduje **konzistence** (stejné jméno vždy stejně) a **poctivost** (nejisté má otazník). Sebejistá chyba je horší než otazník.
- Čte se **očima z obrazu, žádné OCR** ani rozpoznávání rukopisu, ani jako nápověda. Python a Pillow jen upravují obraz.
- **Nejdřív číst, potom převádět.** Čtenář opisuje doslova, převod na dnešní podoby dělá koordinátor najednou pro celou knihu.
- **Uživatel vidí průběh živě** v `prehled.html`. Chce-li ho, založ ho dřív, než se začne číst.

## Co dostane uživatel

Vždy tyto soubory, vždy pod těmito jmény, ve složce knihy:

| Výstup | K čemu je |
|---|---|
| `index_KNIHA.xlsx` | tabulka k prohlížení a práci |
| `data.json` | úplná data knihy, z nich se dá všechno ostatní vyrobit znovu |
| `prehled.html`, chtěl-li ho | skeny s výřezy vedle přepisu; potřebuje složku `prehled/` a skeny na svém místě |
| `slovnik.json` | slovník farnosti pro další knihy |
| `zprava.md` | co je hotové, co zůstalo nejisté a co se nekontrolovalo |

- Místo `KNIHA` patří `id` z `kniha.json`: `index_lhota-1234.xlsx`. Připojuje-li se k indexu uživatele, je tabulkou jeho soubor.
- Jen na přání: tabulka v Claude Sheets.
- Všechno ostatní jsou pracovní soubory. Kromě výřezů je nemaž, jsou potřeba k opravám, ale uživateli je nepředkládej.
- Do 3 skenů stačí tabulka a `data.json`, zprávu napiš rovnou do odpovědi.

## Role

- **Koordinátor** jsi ty: připraví knihu, rozdělí skeny, kontroluje, převádí a skládá výstup.
- **Čtenář** je subagent: čte přidělené skeny podle [references/ctenar.md](references/ctenar.md) a píše jen soubory `cteni/*.json`.
- **Skeny v souborech na disku a víc než 3:** čtenáře použij vždy, máš-li subagenty k dispozici. Nečekej, až o ně uživatel požádá.
- Do 3 skenů, nebo když subagenty nemáš, čti sám podle stejných pokynů pro čtenáře.
- **Online prohlížeč archivu** prochází jen jeden, lidským tempem, žádné hromadné stahování.
- Paralelně jen **uvnitř jedné knihy**. Další kniha začne, až je předchozí odevzdaná.

## Soubory knihy

Každá kniha má vlastní novou složku, pojmenovanou podle `id`. Neurčí-li uživatel kde, založ ji v pracovní složce, ne u skenů ani ve skillu. Skripty volej celou cestou.

| Soubor | Kdo píše | Co to je |
|---|---|---|
| `slovnik.json` | koordinátor | slovník farnosti, společný všem jejím knihám |
| `kniha.json` | koordinátor | údaje o knize |
| `cteni/0001.json`… | čtenář | doslovné čtení, jeden soubor = jeden sken |
| `postup.json` | skript | kdo co čte, zprávy, fáze; podle něj se dá kdykoli navázat |
| `zadani/` | skript | zadání pro jednotlivé čtenáře |
| `prehled.html`, `prehled/` | skript | živý přehled pro uživatele |
| `prevody.csv` | koordinátor | pracovní tabulka: zápis → dnešní podoba |
| `data.json` | skript | hlavní JSON knihy |
| `review.json` | kontrolor | schválení a opravy, přepis nemění |
| `opravy.csv` | skript | co se ve čtení opravilo, z čeho na co a proč |
| `index_KNIHA.xlsx` | skript | tabulka odvozená z `data.json` |
| `zprava.md` | koordinátor | závěrečná zpráva |

- Pole a příklady jsou v [references/format.md](references/format.md), vzory v `assets/`.
- Vlastní pomocné soubory koordinátora patří do `pracovni/`, výřezy každého čtenáře do `vyrezy/jmeno/`.
- Formát neměň, nepřidávej pole a nevytvářej vlastní podobu výstupu. Co se nevejde, patří do `poznamky`.

## Každá kniha začíná načisto

- Platí jen to, co uživatel řekl v této konverzaci, a co je ve složce knihy a ve skenech.
- **Dřívější čtení téže knihy nepoužívej a neotvírej**: pokusné přepisy, tabulky, výsledky ani slovník z nich. Kdo ví, co tam minule vyšlo, čte to znovu, i když to v zápisu není.
- Nic nepřebírej ani z jiných konverzací a z paměti: údaje o knize, jména, počet čtenářů, jiné volby.
- **Slovník farnosti z jiné knihy použij**, máš-li ho. Ověř v něm `farnost` a `id` knih v dokladech: je-li mezi nimi tato kniha, pochází z dřívějšího pokusu a nepatří sem.
- Cokoli dalšího jen tehdy, když na to uživatel sám odkáže („navaž na…“, „porovnej s…“). Vezmi přesně to, nic víc.
- Je-li ve složce knihy rozdělaná práce a uživatel neřekl, že se má navázat, zeptej se: navázat, nebo číst znovu? Znovu znamená novou složku.
- Čtenáře spouštěj s čistým kontextem, ne jako kopii této konverzace. Stačí jim vypsané zadání.

## Otázky na začátku

Zeptej se na všechno najednou a **počkej na odpověď**, teprve pak zakládej knihu. Na co už uživatel odpověděl v zadání, na to se neptej. Máš-li nástroj na otázky, použij ho.

1. **Čí je to kniha?** Farnost, nebo jiný původce.
2. **Pod jakým označením se vede?** Obvykle signatura, jinak inventární číslo nebo jiné číslo, podle kterého se dá jednoznačně najít.
3. **Chceš živý přehled?** Stránka v prohlížeči, kde je vidět průběh a u každého skenu obraz vedle přepisu.
4. **Kolik čtenářů má číst najednou?** Víc čtenářů = dřív hotovo, ale rychleji se čerpá limit uživatele.

- U 1 a 2 se nejdřív podívej na název složky, názvy souborů a titulní list. Co z nich plyne, nabídni k potvrzení, sám to nerozhoduj.
- U 4 zjisti, kolik subagentů smí u uživatele běžet zároveň (popis nástroje, nastavení, tarif). Maximum mu řekni a víc nenabízej. Nejde-li zjistit, přiznej to a nabídni 2, 4 nebo 6. Doporuč 4, nebo maximum, je-li menší. Nechce-li uživatel čtenáře žádné, čti sám.
- Neví-li uživatel farnost, zjisti ji ze skenů. Neví-li označení, nech `signatura` prázdnou a do `id` dej roky (`lhota-1784-1790`). Obojí uveď ve zprávě.
- Odporuje-li odpověď tomu, co je na titulním listu, řekni to a nech uživatele rozhodnout.
- Python a knihovny ověř ještě před otázkami, ať se na případnou instalaci zeptáš zároveň.
- Otázky 3 a 4 vynech do 3 skenů, 4 také, když subagenty nemáš.
- Typ záznamů, roky, obsah, jazyk a rozvržení **zjisti sám ze skenů**, na ty se neptej.
- Navazuješ-li na rozdělanou knihu (`postup.json`), odpovědi jsou v něm a v `kniha.json`.
- Nemá-li kdo odpovědět (naplánovaný běh), použij, co plyne ze skenů, zapni přehled a dej 4 čtenáře. Napiš to do zprávy.

## 1. Příprava knihy

- Ověř, že jde spustit `python` (3.10 a novější) s knihovnami Pillow a openpyxl, u PDF i PyMuPDF. Co chybí, nabídni doinstalovat a počkej na souhlas.
- Nejde-li Python nainstalovat: čtení do JSON zvládneš i bez něj. Výřezy, kontroly, sestavení a Excel počkají, řekni to uživateli hned. Bez zvětšených výřezů dávej otazník častěji.
- Do `kniha.json` patří odpovědi uživatele: `farnost` (nebo jiný původce) a `signatura`. `id` = farnost a signatura malými písmeny bez diakritiky (`lhota-1234`), `nazev` pro lidi (`Lhota, sign. 1234, křty 1784–1790`).
- Url a čísla snímků vyplň, jen když je uživatel dá. Jinak se na ně neptej.
- Projdi 3–5 skenů z různých míst: rozvržení, sloupce, jazyk, střídání písařů, číslování folií.
- Ověř čitelnost: přečti tři náhodná příjmení. Nejde-li to hladce, řež strany na víc dílů, v celé knize stejně.
- Založ `kniha.json` a `slovnik.json` podle vzorů v `assets/`. Ze vzoru slovníku nech jen `poznamky`, ostatní příklady smaž. Má-li farnost slovník z jiné knihy, začni s ním.
- Do slovníku zapiš místa farnosti a okolí (dobové zápisy do `podoby`), zkratky, písaře a jejich zvláštnosti, pravidla knihy.
- U více písařů udělej pro každého **vzorník písma**: `--porovnej` nad prvními jistě přečtenými záznamy, uložený do `pracovni/`. K písaři ve slovníku napiš, čím se plete (`k` jako `x`, `p` jako `z`), a cestu ke vzorníku dej čtenářům do `--poznamka`.
- Má-li kniha jediný sloupec data, zapiš do pravidel, co znamená (křest, pohřeb).
- Pojmenuj čtení čtyřmístně **v pořadí knihy** (podle folia a data), ne v pořadí, v jakém skeny přišly. Čísla už neměň, jsou součástí id záznamů.

### Postup práce a živý přehled

```
python scripts/postup.py zaloz --skeny skeny/ --ctenaru 4 --otevri
python scripts/postup.py sleduj
```

- `--ctenaru` je počet, který uživatel zvolil. Víc jich najednou nikdy nespouštěj. Nechce-li přehled, dej místo `--otevri` volbu `--bez-prehledu` a druhý příkaz vynech, ostatní platí stejně.
- Rozmyslí-li se: `postup.py nastav --ctenaru 6`, `--prehled ano`, `--prehled ne`.
- První příkaz založí `postup.json` a otevře přehled. Druhý spusť **na pozadí**: obnovuje stránku sám, jak čtenáři ukládají. Uživateli hned řekni, kde `prehled.html` je.
- Přehled ukazuje průběh, čas a odhad konce každého kroku, kdo na čem pracuje, a u každého skenu obraz s výřezy vedle přepisu.
- **Kvůli přehledu nikdo nedělá nic navíc.** Skript si všechno bere ze souborů čtení, které vznikají tak jako tak. Čtenáři o přehledu nevědí.
- Tvoje jsou jen příkazy `davka` a `uzavri` na začátku a konci dávky. Jednotlivé skeny ani čtenáře nehlas.
- **Každý další krok ohlas hned, jak začne**, i když v něm čtenáři nepracují. Od té chvíle uživatel vidí jeho čas: `postup.py faze kontrola` (`prevod`, `sestaveni`, `navrat`, `vzorek`, `vystupy`, `hotovo`).
- Nejde-li spustit nic na pozadí, přehled se obnoví při každém z těchto příkazů.
- **`prehled.html` neupravuj** a vlastní přehled nevyráběj. Je stejný pro všechny knihy, mění se jen data.
- Po přerušení začni tady: `postup.py` bez příkazu vypíše stav. Přečtené skeny už znovu nepřiděluj.

## 2. Rozdělení čtenářům

```
python scripts/postup.py davka 0001-0048 --usek 4 --poznamka "roky 1764–1766, písař 1"
python scripts/postup.py davka 0049-0096 --druhe 0003,0011,0017
python scripts/postup.py uzavri
```

- `davka` rozdělí skeny na úseky, zadání uloží do `zadani/` a vypíše seznam čtenářů a **krátký text pro subagenta**. Předej ho beze změny, soubory se zadáním sám neotvírej.
- Rozděl vždy asi 3 úseky na každého souběžného čtenáře. Nové pravidlo ve slovníku tak dostanou už další úseky.
- **Skončí-li čtenář, spusť jedním krokem dalšího ze seznamu.** Bez komentáře, kontroly a otevírání jeho souborů: `CHYBA` si opravil sám a zbytek zkontroluješ najednou po dávce. Řeš jen to, co ohlásil k rozhodnutí.
- Dochází-li seznam, připrav další dávku, ať nikdo nečeká. Dej do ní i druhé čtení hotových skenů (`--druhe`).
- `uzavri` spusť, až dočtou všichni: ukončí úseky a vypíše nedočtené skeny. Pro jediný úsek stačí `postup.py prirad "Čtenář 1" 0001-0004`.
- **Každý úsek dostane nový čtenář** s novým jménem. V hotovém nepokračuj: nesl by s sebou všechno, co už viděl.
- Spouštěj typ agenta `ctenar-matrik`, je-li v nabídce: začíná s menším kontextem. Jinak obecného agenta a při předání uživateli napiš, že typ nainstaluje zkopírováním `assets/ctenar-matrik.md` do `~/.claude/agents/`. Model ani úroveň přemýšlení neměň.
- Nic dalšího k pravidlům nepřidávej. Co platí pro knihu, patří do slovníku, aby to měli všichni stejně.
- Úsek jsou asi **4 souvislé skeny**; hustých (nad 40 záznamů) 2, téměř prázdných až 8. Stejně u druhého čtení. Delší úsek přeroste čtenářovu paměť, stojí víc a hrozí, že část viděného ztratí.
- **Od začátku pusť plný počet čtenářů, který uživatel zvolil**, všechny naráz. Žádné zkušební kolo s menším počtem. Méně jich smí být, jen když prostředí dalšího odmítne spustit (řekni to) nebo když už není co přidělit.
- Nad 100 skenů řekni uživateli po prvních dokončených úsecích odhad celé knihy (záznamy, čas, kolik běhů subagentů: asi jeden na 4 skeny a k tomu druhé čtení a návrat k nejistým). Je to jen informace: čtení běží dál, dokud ho uživatel sám nezastaví.
- Nové pravidlo zapiš do slovníku s dalším volným `id` a projdi podle něj i hotové skeny. `id` pravidel neměň, čtenáři se na ně odkazují.

## 3. Kontrola čtení

- Ověř soubory: `python scripts/zkontroluj_json.py cteni --skeny skeny/`. `CHYBA` se vrací čtenáři.
- Projdi `hlaseni` čtenářů. Rozhodnutí zapiš do slovníku jako pravidlo s příkladem.
- **Druhé čtení dělá vždy někdo jiný** než první: `postup.py davka --druhe 0003,0011`. Aspoň desetina skenů z každého úseku, i prázdné; má-li ověřený úsek víc než jednu chybu na 20 záznamů, celý. Skeny z více úseků skript spojí do zadání asi po 100 záznamech.
- Po každé dávce hledej **sebejisté chyby**: `python scripts/hledej.py cteni --podezrele`. Vypíše vzácná příjmení, která se od častého liší písmenem a sedí k nim obec nebo křestní jméno. Rozhoduje obraz, ne četnost.
- Hlášené záznamy z různých skenů si dej pod sebe: `priprav_sken.py skeny/ -o pracovni/porovnani --zaznamy cteni/ --porovnej 0012-3,0044-1`.
- Jedno pole opravuj přes `python scripts/oprav.py`, zůstane po něm záznam v `opravy.csv`.
- Má-li písař součty (na straně, na konci roku), porovnej je s `pocet`.
- Žádný zápis nemaž ani nevyřazuj. Škrtnutý, zdvojený a nečitelný má `stav_zapisu` s důvodem a do počtu se započítává.

## 4. Převod

```
python scripts/sestav_json.py cteni --slovnik slovnik.json --priprav-prevody prevody.csv
```

- Vznikne `druh;zápis;orig;moderně;výskyt;návrh`. Známé podoby jsou předvyplněné ze slovníku a z tabulek.
- Příjmení a povolání, která tabulky neznají, skript **odhadne** podle pravopisu a označí slovem `návrh`. Projdi je všechna, varianty stojí pod sebou. Co je dobře, tomu značku smaž; zbytek oprav nebo doplň.
  - Asi polovina odhadů příjmení potřebuje opravu, hlavně délky samohlásek a německá jména.
  - U ženského tvaru odhadne i mužský `orig`. Ověř ho podle otce nebo manžela.
- **Jméno:** normalizovaná česká podoba podle [krestni-jmena.csv](references/krestni-jmena.csv). `Johanna` → `Jana`, `Marianna` → `Marie`, dvě slova `Maria Anna` → `Marie Anna`.
- **Příjmení, moderně:** dnešní česká podoba (`Nowak` → `Novák`). U německých jedna běžná podoba pro všechny varianty (`Schmied`, `Schmid` → `Schmidt`), nepřekládat.
- **Příjmení, orig:** vyplň, jen když je zápis přechýlený nebo v jiném pádu (`Nowakowa` → `Nowak`). Prázdné = stejné jako zápis.
- **Příjmení jsou vždy nepřechýlená** a nikdy se nespojují s křestním jménem.
- **Povolání:** české podstatné jméno malým písmenem (`kovář`). Žena označená povoláním muže: `manželka mlynáře`.
  - Postavení (domkář, láník, měšťan) zapiš jako `postavení: domkář`, obojí jako `kovář; postavení: domkář`. Do Excelu jde jen povolání, v JSON zůstane obojí.
  - Voják jakékoli hodnosti je `voják`, bez pluku a jednotky.
  - `-` dostane jen text, který není ani jedno (omylem opsaná obec).
  - Nerozumíš-li slovu, dej `?`. Nepřekládej odhadem a nevybírej nejbližší známé.
- **Obec:** dnešní název, jen když je jistá. Při více možnostech (Újezd, Lhota) nech zápis.
- `orig` se podle slovníku **nikdy neopravuje**. Zdá-li se čtení chybné, vrať se ke skenu a oprav čtení.
- Otazník ze zápisu nepřenášej, skript ho zachová. Přidej ho, jen když je nejistý sám převod (`Hálek?`).

## 5. Sestavení

```
python scripts/sestav_json.py cteni --slovnik slovnik.json --prevody prevody.csv --kniha kniha.json -o data.json --uloz-slovnik
```

- **Podobná dvojice** (Korber / Körber): chybu čtení oprav ve čtení, stejné příjmení sjednoť v převodech, dvě různá potvrď řádkem `dvojice;Korber / Körber;;různá;`.
- **Možná přehlédnuté písmeno:** podívej se na obraz. Je-li čtení správné, potvrď ho řádkem `dvojice`.
- **Možná zdvojené zápisy:** stejná osoba a datum na dvou skenech. Rozhodni podle obrazu, zdvojenému dej `stav_zapisu`, nic nemaž.
- **Datum, rok, chybějící snímek, místo nebo poznámka mimo slovník:** ověř ve skenu, pak oprav nebo doplň slovník.
- **Obec, která na skenu není:** doplň ji přes `doplnit_obec` v `kniha.json`, jen se dvěma a více shodami (rodiče jsou jinde kmotry „von Kanitz“). V datech má `orig: null`, aby bylo vidět, že je odvozená. Důvod uveď ve zprávě.
- **Dvojčata:** skript hlídá, že odkazy vedou oběma směry a rodiče i datum sedí. Sourozence na jiném skenu doplň do obou čtení (`"0013-1"`). Hlásí-li stejné rodiče a datum bez odkazu, rozhodni podle obrazu, zda jde o dvojčata, nebo zdvojený zápis.
- Opravuj čtení, převody a slovník a pak sestav znovu. `data.json` ručně neupravuj.

## Opakující se osoby

- Kdo se objevuje víckrát (kmotři, svědci, učitel, rychtář), toho zapiš do `osoby` ve slovníku: stálé `id`, dnešní jméno, povolání s roky, manželka, obec.
- Výskyty patří do `doklady`: kniha, záznam a pole (`kmotri[1]`). Skript podle nich doplní do dat `osoba_id` a doslovné zápisy do slovníku.
- Stejné jméno nestačí. Musí sedět ještě manželka (nejlepší znak), povolání nebo obec.
- Nejistá totožnost má `nejiste: true`. Je to jen odkaz, **záznamy se nikdy neslučují**.

## 6. Návrat k nejistým místům

Až je přečtená **celá kniha** a slovník obsahuje její jména, místa a osoby, vrať se ke všem otazníkům.

```
python scripts/priprav_sken.py skeny/ -o nejiste --zaznamy data.json --nejiste --list
```

- Skript vypíše nejistá pole a vyřízne jejich záznamy. Postup je v [ctenar.md](references/ctenar.md#návrat-k-nejistým-místům), platí i pro tebe.
- Při větším počtu je rozděl čtenářům, jiným než poprvé: `postup.py davka --nejiste 0001-0345`. Skript vybere skeny s otazníky a dá nejvýš asi 50 polí na čtenáře.
- Pak sestav data znovu. Vyřešená místa pomohou dalším, proto opakuj, dokud otazníků ubývá, nejvýš třikrát.

## 7. Vzorek

```
python scripts/priprav_sken.py skeny/ -o vzorek --zaznamy data.json --vzorek 20
```

- Skript vybere náhodné záznamy, vypíše je a vyřízne ze skenu. Otevři výřezy a porovnej pole po poli.
- Chyba ve víc než jednom záznamu z dvaceti = projít celý úsek znovu.
- Má-li kniha méně než 50 záznamů, stačí pětina, aspoň 5.

## 8. Výstupy

```
python scripts/vytvor_xlsx.py data.json -o index_lhota-1234.xlsx
python scripts/zkontroluj_xlsx.py index_lhota-1234.xlsx
```

- Je-li `review.json`, přidej `--review review.json`. Opravy se promítnou jen do výstupu. Záznamy se stavem `vratit` přečti znovu.
- `CHYBA` = porušená struktura, musí se opravit. `K OVĚŘENÍ` = rozhoduje sken.
- Kmotři a svědci mají každý vlastní sloupce (jméno, příjmení, povolání). `datum`, `záznam` (id v JSON) a `sken` ukazují, odkud řádek je.
- Věk zemřelého je jediný sloupec v rocích, spočítaný při exportu (`věk total`: 6 měsíců = 0,5). Roky, měsíce, dny a hodiny zvlášť zůstávají v JSON.
- Poznámky v tabulce jsou krátké a pro člověka. Podrobnosti (důvod škrtnutí, vzkazy čtenářů) zůstávají v JSON.
- Tabulka má vždy všechny sloupce, i prázdné, **i když ji vypisuješ v odpovědi**. Nevejde-li se celá, nevypisuj žádnou a odkaž na soubor.
- Věk ženicha a nevěsty, postavení a příčina úmrtí nemají v tabulce sloupec, zůstávají v JSON.
- Buňky s `?` červení pravidlo v Excelu. Ručně nic nebarvi.
- Jsou-li k dispozici Claude Sheets, nabídni tabulku i tam: [references/claude-sheets.md](references/claude-sheets.md).
- Prázdná tabulka k ručnímu psaní: `assets/sablona_narozeni.xlsx`, `sablona_snatky.xlsx`, `sablona_umrti.xlsx`.

## Navázání na rozdělaný index v Excelu

- Řádky uživatele neměň, neřaď a nepřepisuj. Najdeš-li v nich chybu, napiš mu ji.
- Spusť na něj `zkontroluj_xlsx.py`. „Starší index bez sloupců“ je v pořádku, sloupce se doplní samy na konec. Má-li všechny kmotry v jedné buňce, zůstane to tak. Nesedí-li sloupce jinak, domluv se.
- Přečti posledních 30 řádků: kde index končí a jak je veden. Jeho zvyklost má přednost před pravidly výše.
- Je-li strana přepsaná zčásti, čti jen chybějící záznamy a do `pocet` dej jen je.
- Převody předvyplň i z indexu: k `sestav_json.py` přidej `--index index.xlsx`.
- Připoj jen nové: `python scripts/vytvor_xlsx.py nove.json -o index.xlsx --pripojit`. Pokračuje v `id`, předchozí stav uloží jako `index_zaloha.xlsx`. Soubor nesmí být otevřený v Excelu.

## Před odevzdáním

- [ ] Každý sken má soubor čtení a počet; žádný nechybí ani není dvakrát.
- [ ] Všechny kontroly prošly bez `CHYBA`, o podobných dvojicích je rozhodnuto.
- [ ] Po přečtení celé knihy proběhl návrat ke všem otazníkům.
- [ ] Vzorek je porovnaný s obrazem.
- [ ] Rámečky výřezů sedí na záznamech.
- [ ] V převodech nezbyla značka `návrh`, kterou nikdo neviděl.
- [ ] Pracovní výřezy jsou uklizené (`priprav_sken.py --uklid SLOŽKA` po jednotlivých složkách). Skeny, `cteni/` a `prehled/` zůstávají.
- [ ] `postup.py faze hotovo`; je-li přehled, ukazuje celou knihu.
- [ ] Všechny výstupy z oddílu [Co dostane uživatel](#co-dostane-uživatel) existují a jsou z posledního sestavení.

## Předání

Napiš `zprava.md`, česky a stručně, bez technických výrazů. Obsahuje:

- počet skenů a záznamů, prázdné, přefocené a chybějící snímky,
- kolik otazníků návrat vyřešil a co zůstalo nejisté: snímek, strana, o co jde,
- převody příjmení, které stojí za kontrolu, a nová křestní jména,
- odvozené obce s důvodem, škrtnuté, zdvojené a nečitelné zápisy, výsledek vzorku,
- co se nekontrolovalo.

Potom uživateli výstupy **předej**:

- Vypiš je všechny s odkazem a jednou větou, k čemu jsou. Umíš-li soubory poslat, pošli tabulku a zprávu; přehled, je-li, otevři.
- K tomu jen to hlavní ze zprávy: počty, kolik je nejistých míst a co má uživatel rozhodnout.
- Který výstup chybí, řekni výslovně i s důvodem.
- Po každé pozdější opravě obnov všechny výstupy najednou, ať spolu souhlasí.
