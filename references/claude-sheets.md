# Tabulka v Claude Sheets

- Vychází z hotového a zkontrolovaného xlsx. Data nepřepisuj do buněk ručně.
- Sheet je soukromý, dokud ho uživatel sám nenasdílí.
- Nástroje: konektor artefaktů (vytvoření, nahrání) a Claude Docs (`guide`, `read`, `update`).
- Nejdřív načti `guide` s `topic.sheets`, `topic.sheets-import` a `topic.sheets-conditional-formats`. Liší-li se od postupu níže, platí guide.

## Postup

1. **Vytvoř Sheet** typu „Sheets“ s názvem podle knihy. Vrátí `slug` a `workbook_node_id`.
2. **Nahraj xlsx** jako asset a importuj: `update` s `{"kind":"importFile","asset":"<id>"}` a vlastním `opId`.
3. **Obnov červené pravidlo.** Import ho vynechá (`notBroughtIn`: `conditionalFormats`). Pro každý list:
   - `readConditionalFormats` → `fingerprint` a `revision`,
   - `applyEdits` s `replaceConditionalFormats`; rozsah vezmi od `A2` po poslední sloupec listu (u prázdné šablony `AB` u narození, `AK` u sňatků, `Q` u úmrtí):
   ```json
   {"kind":"replaceConditionalFormats","sheet":"Narození","inPlaceOf":"<fingerprint>","rules":[
     {"cells":["A2:AB1000"],"effect":{"kind":"formatWhere",
       "allOf":[{"tested":{"kind":"theCellItself"},"condition":{"kind":"textContains","text":"?"}}],
       "format":{"fillColor":{"kind":"standard","hue":"red","shade":300}}}}]}
   ```
4. **Ověř** počet řádků čtením a dej uživateli odkaz.

## Dvě kopie

- Od importu žijí xlsx a Sheet odděleně.
- Opravuje-li uživatel v Sheetu, je hlavní tabulkou on. Nové záznamy připisuj tam (`writeCells` pod poslední řádek, pokračuj v `id`).
- Opravy uživatele nikdy nepřepisuj novým importem. Opravy hodnot přenes do `review.json`, aby se neztratily z dat.
- Nevíš-li, která kopie platí, zeptej se.
