# Tabulka v Claude Sheets

Sheets slouží k pohodlnému procházení a opravám vedle konverzace. Vycházej z hotového a zkontrolovaného xlsx; Sheet je soukromý, dokud ho uživatel sám nenasdílí.

Nástroje jsou ve dvou konektorech: artefakty (vytvoření Sheetu, nahrání souboru) a Claude Docs (`guide`, `read`, `update`). Před prvním voláním si od Claude Docs načti `guide` s `topic.sheets`, `topic.sheets-import` a `topic.sheets-conditional-formats` a řiď se jím, kdyby se lišil od postupu níže.

1. **Vytvoř Sheet** z typu „Sheets“ s názvem podle knihy (`Křty Lhota 1784–1790`). Výsledek vrátí `slug` a `workbook_node_id`.
2. **Nahraj xlsx** jako asset Sheetu a importuj ho: `update` s `{"kind":"importFile","asset":"<id>"}` a vlastním `opId`. Přenesou se hodnoty, šířky sloupců, ukotvení i vzorce věku.
3. **Nastav znovu červené pravidlo.** Import pravidlo hledající „?“ vynechá (ohlásí to v `notBroughtIn` jako `conditionalFormats`). Pro každý list:
   - `readConditionalFormats` → vezmi `fingerprint` a `revision`,
   - `applyEdits` s `replaceConditionalFormats`, kde poslední sloupec oblasti je `L` u narození, `X` u sňatků, `Q` u úmrtí a řádků je tolik, kolik jich má list:
   ```json
   {"kind":"replaceConditionalFormats","sheet":"Narození","inPlaceOf":"<fingerprint>","rules":[
     {"cells":["A2:L1000"],"effect":{"kind":"formatWhere",
       "allOf":[{"tested":{"kind":"theCellItself"},"condition":{"kind":"textContains","text":"?"}}],
       "format":{"fillColor":{"kind":"standard","hue":"red","shade":300}}}}]}
   ```
4. **Ověř** čtením několika řádků, že počet záznamů sedí, a dej uživateli odkaz.

**Dvě kopie.** Od importu žijí xlsx a Sheet odděleně. Když uživatel opravuje v Sheetu, ber ho od té chvíle za hlavní: další záznamy připisuj tam (`writeCells` pod poslední řádek, pokračuj v `id`, u úmrtí i se vzorcem věku) a xlsx si uživatel stáhne ze Sheetu. Nikdy nepřepisuj jeho opravy novým importem. Pokud si nejsi jistý, která kopie platí, zeptej se.
