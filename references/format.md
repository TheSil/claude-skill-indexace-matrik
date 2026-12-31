# Formáty JSON

- Závazná jsou schémata: [schema-reading.json](schema-reading.json), [schema-data.json](schema-data.json), [schema-review.json](schema-review.json), [schema-dictionary.json](schema-dictionary.json).
- Vyplněné vzory jsou v `assets/`. Kopíruj je a přepiš, nevymýšlej vlastní pole.
- Kontrola čehokoli z toho: `python scripts/check_json.py SOUBOR`.
- Nezadané pole se vynechá. Prázdný text ani `null` se nepíše.

## Čtení (`register-reading/1`)

- `scan`: `file`, `width`, `height` v pixelech, případně `image_number`, `url`, `pdf_page`.
- `pages`: `left` a `right`, nebo `full`; u každé `folio` a `count`.
- `records`: v pořadí na skenu, `type` je `birth`, `marriage`, nebo `death`.
- `remarks`: vzkazy koordinátorovi. `reason`: proč je sken bez záznamů.

**Osoba** má všude stejná pole: `given_name`, `surname`, `maiden_surname`, `alias`, `occupation`, `place`, `house_number`, `died` (zápis říká, že už nežije), `relatives[]`.

**Příbuzný** je osoba zapsaná u jiné osoby, navíc má `id`, `relationship`, `relationship_text` a případně `marital_status`:

- `relationship` říká, **kým je té, u které stojí**. „Anna, Tochter des Johann“ → u Anny Johann, `father`.
- Hodnoty, případně s `?`: `father`, `mother`, `husband`, `wife`, `son`, `daughter`, `brother`, `sister`, `grandfather`, `grandmother`, `grandson`, `granddaughter`, `uncle`, `aunt`, `nephew`, `niece`, `son_in_law`, `daughter_in_law`, `father_in_law`, `mother_in_law`, `brother_in_law`, `sister_in_law`, `stepfather`, `stepmother`, `stepson`, `stepdaughter`, `other` (poručník, pěstoun).
- `relationship_text` je doslovné znění (`Tochter des`, `Wittwe nach`).
- Bývalý manžel vdovy je `husband` se `died: true`. Prarodiče dítěte jsou příbuzní otce a matky.

| Typ | Osoby | Data | Navíc |
|---|---|---|---|
| `birth` | `child`, `father`, `mother`, `godparents[]` | `birth_date`, `baptism_date` | `child` má jen `given_name`, `surname`, `alias`, `sex`, `legitimate`; `multiple_birth` |
| `marriage` | `groom`, `bride`, `witnesses[]` | `date` | `groom`, `bride`: `marital_status`, `age` |
| `death` | `deceased` | `death_date`, `burial_date` | `deceased`: `marital_status`, `age`, `sex`; `cause_of_death` |

Společné: `id`, `page`, `folio`, `crop`, `place`, `house_number`, `annotations[]`, `notes[]`, `other_readings[]`, `entry_state`.

- `multiple_birth` u narození: `count`, `siblings[]`, `written`, `uncertain`. Odkaz je `"3"` na témž skenu, `"0013-1"` na jiném; v hlavních datech vždy celé id.
- `age`: `written` doslova a čísla `years`, `months`, `days`, `hours` (i `0.5`). Nejisté číslo je text: `{"written": "6? Jahr", "years": "6?"}`.
- `marital_status` osoby: `single`, `married_man`, `married_woman`, `widower`, `widow`, `divorced`.
- `annotations`: `written` doslova a `date` události, je-li uvedeno. `notes` jen pro to, co nemá vlastní pole.
- `entry_state`: `{"kind": "crossed_out", "reason": "…"}`; druh je `crossed_out`, `duplicate`, nebo `illegible`. Je to vlastnost zápisu, `marital_status` u osoby je rodinný stav.

## Stálá čísla

- `id` záznamu na skenu i `id` kmotra či svědka se **nikdy nepřečíslovává**. Vložená osoba nebo záznam dostane další volné číslo a pořadí určí místo v seznamu.
- V hlavním JSON je id záznamu `0012-3` = čtení 0012, záznam 3.
- Cesta k poli má v závorce id osoby: `godparents[2].surname`, `bride.relatives[1].given_name`.

## Výřez

- `{"x0": 3, "y0": 18, "x1": 49.5, "y1": 31}` = procenta šířky a výšky původního skenu od levého horního rohu. Stejná čísla bere `--crop`.
- Obrázek se neukládá, jen souřadnice. Platí pro libovolné rozlišení téhož skenu.
- Záznam přes víc míst má víc výřezů. Část na jiném skenu má navíc `scan` = jméno souboru.
- Zobrazení: IIIF `pct:x0,y0,x1-x0,y1-y0`; jinde levý okraj `x0/100 × šířka`, šířka `(x1-x0)/100 × šířka` a stejně svisle.

## Hlavní data (`register-data/1`)

- Skládá je `build_json.py`: `book`, `scans[]`, `records[]`.
- Jméno, příjmení, povolání a obec jsou `{"orig": "Nowak", "norm": "Novák"}`.
  - `orig: null` = v zápisu není, doplněno (příjmení dítěte po otci, obec z kontextu).
  - `norm: null` = zápisu nerozumíme.
- `social_status` (domkář, láník, měšťan) se odděluje od `occupation` až při normalizaci. Čtenář píše obojí do `occupation`.
- `year` je odvozený: narození před křtem, úmrtí před pohřbem.

## Review (`register-review/1`)

- Každá položka: `record`, `status`, `who`, `when`, k opravě jednoho pole i `field`, `original`, `new`.
- `approved` bez `field` = schválen celý záznam. `corrected` = nová hodnota. `reread` = přečíst znovu.
- `original` je hodnota v `data.json`. Změní-li se přepis, oprava se nepoužije a nahlásí se.
- Pro stejné pole platí poslední položka, starší zůstávají jako historie.

## Slovník (`register-dictionary/1`)

- `forms`: jak se zápis převádí. Doplňuje je `build_json.py --save-dictionary`, jen jisté.
- `distinct`: podobná jména, která jsou ověřeně různá.
- `places`: dnešní `name`, dobové `spellings`, `relationship` (`parish`, `nearby`, `distant`), `part_of` (obec, okres, panství).
- `people`: lidé, kteří se opakují: `id`, `given_name`, `surname`, `maiden_surname`, `occupation[]` s `from` a `to`, `partners[]`, `place`, `house_number`.
  - `evidence[]`: `book`, `record`, `field`, případně `uncertain: true`. V hlavních datech z nich vznikne `person_id` a `person_uncertain`.
  - `spellings` u osob i míst doplňuje `--save-dictionary` z přečtených záznamů.
- `abbreviations`, `notes` (povolené znění), `scribes`, `rules`. S polem `book` platí jen pro ni.
- `scribes` a `rules` mají `from`: číslo čtení, od kterého platí.

## Postup práce (`progress.json`)

- Vede ho `scripts/progress.py`: seznam `scans` (`id`, `file`, `pdf_page`, `image_number`), přidělené `chunks`, `messages`, `phase` a volby uživatele `readers` a `dashboard`. Ručně se upravuje jen seznam `scans`, a to před přidělováním.
- `dashboard.html` a složka `dashboard/` jsou odvozené a dají se kdykoli smazat a obnovit. Jen `dashboard/activity/` (co má který čtenář právě zvětšené, píše `prepare_scan.py`) se neobnoví, platí ale jen pro živé sledování.
