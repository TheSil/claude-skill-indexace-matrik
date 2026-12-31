# Řádkový zápis čtení

Čtenář píše krátké řádky, `write_reading.py` z nich udělá JSON a hned ho zkontroluje:

```
python scripts/write_reading.py readings/0012.json <<'END'
page left | folio 48 | count 1 | x 3-49.5
#1 birth 18-31 | birth_date 1785-03-12 | place Lhota | house_number 7
child Johann | sex m
father Mathes / Nowak | occupation Schmied
mother Katharina | maiden_surname Czernin
godparent Joseph / Dworz?k {Dworzak; Dworzik} | occupation Müller | place Kanitz
godparent Barbara | wife_of_previous
godparent Karolina
- husband Thomas / Kapusta | relationship_text Ehegattin des
! Záznam 1: jméno prvního kmotra zčásti pod skvrnou
END
```

Údaje odděluje ` | `, každý začíná jménem pole. Co v zápisu není, vynech.

- **`page`** otevírá stranu (`left`, `right`, `full`): `folio`, `count` = kolik záznamů jsi napočítal, `x` = odkud kam sahají v procentech šířky. Prázdná strana má `count 0`, sken bez záznamů navíc řádek `reason proč`.
- **`#1 birth 18-31`** otevírá záznam: číslo na skenu, typ, výška výřezu v procentech. Jiná šířka: `3-40:18-31`. Víc částí oddělí čárka, část na jiném skenu má na konci `@jméno souboru`.
- **Osoba** je na vlastním řádku: role, křestní jméno `/` příjmení. Jen příjmení: `father / Nowak`.
- **Příbuzný** začíná pomlčkou a stojí pod osobou, ke které patří. První slovo říká, **kým jí je**: „Anna, Tochter des Johann“ → pod Annou `- father Johann | relationship_text Tochter des`. Příbuzný příbuzného má dvě pomlčky.
- **`{…}`** hned za hodnotou s otazníkem jsou další možná čtení, oddělená středníkem.
- **`!`** je vzkaz koordinátorovi (`remarks`).

| Typ | Osoby | Data |
|---|---|---|
| `birth` | `child`, `father`, `mother`, `godparent` | `birth_date`, `baptism_date` |
| `marriage` | `groom`, `bride`, `witness` | `date` |
| `death` | `deceased` | `death_date`, `burial_date` |

- **Záznam:** data, `place`, `house_number`, `cause_of_death`, `note text`, `annotation † 3. May = 1790-05-03`, `entry_state crossed_out = důvod` (nebo `duplicate`, `illegible`), `multiple_birth 2 = Zwillinge | siblings 3`, případně `| uncertain`.
- **Osoba:** `maiden_surname`, `alias`, `occupation`, `place`, `house_number`, `marital_status`, `age`, `sex` (`m`, `f`), `legitimate` (`true`, `false`), `relationship_text`. Bez hodnoty: `died`, `wife_of_previous`.
- **`age`** u ženicha, nevěsty a zemřelého: doslovný zápis `=` čísla: `age 62 Jahr 3 Mon. = 62y 3m`. Jednotky `y`, `m`, `d`, `h`, nejisté číslo `6?y`.
- **`marital_status`:** `single`, `married_man`, `married_woman`, `widower`, `widow`, `divorced`.
- **Příbuzenství**, nejisté s `?`: `father`, `mother`, `husband`, `wife`, `son`, `daughter`, `brother`, `sister`, `grandfather`, `grandmother`, `grandson`, `granddaughter`, `uncle`, `aunt`, `nephew`, `niece`, `son_in_law`, `daughter_in_law`, `father_in_law`, `mother_in_law`, `brother_in_law`, `sister_in_law`, `stepfather`, `stepmother`, `stepson`, `stepdaughter`, `other` (poručník, pěstoun).

## Opravy

- Jedno pole: `correct.py`. Kmotry, svědky a příbuzné čísluj podle pořadí: `godparents[2].surname`, `witnesses[1].place`, `bride.relatives[1].given_name`.
- Celý záznam znovu, nebo přehlédnutý: `write_reading.py readings/0012.json --update` a jen řádek `page` a ten záznam. Přehlédnutý dostane další volné číslo, ostatní se nepřečíslují.
- Ohlásí-li skript `ERROR` u řádku, uložil vše kromě toho záznamu. Pošli znovu jen jej s `--update`.
