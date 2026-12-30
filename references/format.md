# Formáty JSON

- Závazná jsou schémata: [schema-cteni.json](schema-cteni.json), [schema-data.json](schema-data.json), [schema-review.json](schema-review.json), [schema-slovnik.json](schema-slovnik.json).
- Vyplněné vzory jsou v `assets/`. Kopíruj je a přepiš, nevymýšlej vlastní pole.
- Kontrola čehokoli z toho: `python scripts/zkontroluj_json.py SOUBOR`.
- Nezadané pole se vynechá. Prázdný text ani `null` se nepíše.

## Čtení (`matrika-cteni/1`)

- `sken`: `soubor`, `sirka`, `vyska` v pixelech, případně `snimek`, `url`, `stranka_pdf`.
- `strany`: `vlevo` a `vpravo`, nebo `cela`; u každé `folio` a `pocet`.
- `zaznamy`: v pořadí na skenu, `typ` je `narozeni`, `snatek`, nebo `umrti`.
- `hlaseni`: vzkazy koordinátorovi. `duvod`: proč je sken bez záznamů.

**Osoba** má všude stejná pole: `jmeno`, `prijmeni`, `rodne_prijmeni`, `alias`, `povolani`, `obec`, `cislo_domu`, `zemrel` (zápis říká, že už nežije), `pribuzni[]`.

**Příbuzný** je osoba zapsaná u jiné osoby, navíc má `id`, `vztah`, `vztah_zapis` a případně `stav`:

- `vztah` říká, **kým je té, u které stojí**. „Anna, Tochter des Johann“ → u Anny Johann, `otec`.
- Hodnoty, případně s `?`: `otec`, `matka`, `manzel`, `manzelka`, `syn`, `dcera`, `bratr`, `sestra`, `ded`, `babicka`, `vnuk`, `vnucka`, `stryc`, `teta`, `synovec`, `neter`, `zet`, `snacha`, `tchan`, `tchyne`, `svagr`, `svagrova`, `otcim`, `macecha`, `pastorek`, `pastorkyne`, `jiny` (poručník, pěstoun).
- `vztah_zapis` je doslovné znění (`Tochter des`, `Wittwe nach`).
- Bývalý manžel vdovy je `manzel` se `zemrel: true`. Prarodiče dítěte jsou příbuzní otce a matky.

| Typ | Osoby | Data | Navíc |
|---|---|---|---|
| `narozeni` | `dite`, `otec`, `matka`, `kmotri[]` | `datum_narozeni`, `datum_krtu` | `dite` má jen `jmeno`, `prijmeni`, `alias`, `pohlavi`, `manzelske`; `vicercata` |
| `snatek` | `zenich`, `nevesta`, `svedci[]` | `datum` | `zenich`, `nevesta`: `stav`, `vek` |
| `umrti` | `zemrely` | `datum_umrti`, `datum_pohrbu` | `zemrely`: `stav`, `vek`, `pohlavi`; `pricina_umrti` |

Společné: `id`, `strana`, `folio`, `vyrez`, `obec`, `cislo_domu`, `pripisky[]`, `poznamky[]`, `jina_cteni[]`, `stav_zapisu`.

- `vicercata` u narození: `pocet`, `sourozenci[]`, `zapis`, `nejiste`. Odkaz je `"3"` na témž skenu, `"0013-1"` na jiném; v hlavních datech vždy celé id.
- `vek`: `zapis` doslova a čísla `roky`, `mesice`, `dny`, `hodiny` (i `0.5`). Nejisté číslo je text: `{"zapis": "6? Jahr", "roky": "6?"}`.
- `stav` osoby: `svobodny`, `zenaty`, `vdana`, `vdovec`, `vdova`, `rozvedeny`.
- `pripisky`: `zapis` doslova a `datum` události, je-li uvedeno. `poznamky` jen pro to, co nemá vlastní pole.
- `stav_zapisu`: `{"druh": "skrtnuty", "duvod": "…"}`; druh je `skrtnuty`, `zdvojeny`, nebo `necitelny`. Je to vlastnost zápisu, `stav` u osoby je rodinný stav.

## Stálá čísla

- `id` záznamu na skenu i `id` kmotra či svědka se **nikdy nepřečíslovává**. Vložená osoba nebo záznam dostane další volné číslo a pořadí určí místo v seznamu.
- V hlavním JSON je id záznamu `0012-3` = čtení 0012, záznam 3.
- Cesta k poli má v závorce id osoby: `kmotri[2].prijmeni`, `nevesta.pribuzni[1].jmeno`.

## Výřez

- `{"x0": 3, "y0": 18, "x1": 49.5, "y1": 31}` = procenta šířky a výšky původního skenu od levého horního rohu. Stejná čísla bere `--vyrez`.
- Obrázek se neukládá, jen souřadnice. Platí pro libovolné rozlišení téhož skenu.
- Záznam přes víc míst má víc výřezů. Část na jiném skenu má navíc `sken` = jméno souboru.
- Zobrazení: IIIF `pct:x0,y0,x1-x0,y1-y0`; jinde levý okraj `x0/100 × šířka`, šířka `(x1-x0)/100 × šířka` a stejně svisle.

## Hlavní data (`matrika-data/1`)

- Skládá je `sestav_json.py`: `kniha`, `skeny[]`, `zaznamy[]`.
- Jméno, příjmení, povolání a obec jsou `{"orig": "Nowak", "norm": "Novák"}`.
  - `orig: null` = v zápisu není, doplněno (příjmení dítěte po otci, obec z kontextu).
  - `norm: null` = zápisu nerozumíme.
- `postaveni` (domkář, láník, měšťan) se odděluje od `povolani` až při převodu. Čtenář píše obojí do `povolani`.
- `rok` je odvozený: narození před křtem, úmrtí před pohřbem.

## Review (`matrika-review/1`)

- Každá položka: `zaznam`, `stav`, `kdo`, `kdy`, k opravě jednoho pole i `pole`, `puvodni`, `nova`.
- `schvaleno` bez `pole` = schválen celý záznam. `opraveno` = nová hodnota. `vratit` = přečíst znovu.
- `puvodni` je hodnota v `data.json`. Změní-li se přepis, oprava se nepoužije a nahlásí se.
- Pro stejné pole platí poslední položka, starší zůstávají jako historie.

## Slovník (`matrika-slovnik/1`)

- `podoby`: jak se zápis převádí. Doplňuje je `sestav_json.py --uloz-slovnik`, jen jisté.
- `ruzne`: podobná jména, která jsou ověřeně různá.
- `mista`: dnešní `nazev`, dobové `zapisy`, `vztah` (`farnost`, `okoli`, `vzdalene`), `nadrazene` (obec, okres, panství).
- `osoby`: lidé, kteří se opakují: `id`, `jmeno`, `prijmeni`, `rodne_prijmeni`, `povolani[]` s `od` a `do`, `partneri[]`, `obec`, `cislo_domu`.
  - `doklady[]`: `kniha`, `zaznam`, `pole`, případně `nejiste: true`. V hlavních datech z nich vznikne `osoba_id` a `osoba_nejista`.
  - `zapisy` u osob i míst doplňuje `--uloz-slovnik` z přečtených záznamů.
- `zkratky`, `poznamky` (povolené znění), `pisari`, `pravidla`. S polem `kniha` platí jen pro ni.
- `pisari` a `pravidla` mají `od`: číslo čtení, od kterého platí.

## Postup práce (`postup.json`)

- Vede ho `scripts/postup.py`: seznam `skeny` (`id`, `soubor`, `stranka_pdf`, `snimek`), přidělené `useky`, `zpravy`, `faze` a volby uživatele `ctenaru` a `prehled`. Ručně se upravuje jen seznam `skeny`, a to před přidělováním.
- `prehled.html` a složka `prehled/` jsou z něj odvozené a dají se kdykoli smazat a obnovit.
