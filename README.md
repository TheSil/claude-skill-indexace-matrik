# Indexace matrik

Skill pro Claude, který přepíše skeny matrik do Excelu a JSON.

## Kdo co dělá

Koordinátor (hlavní AI agent) rozdělí skeny, čtenáři (AI subagenti) je současně čtou a přepisy ukládají do společné složky.

![Uživatel, koordinátor, čtenáři a společná složka knihy](docs/overview.svg)

## Jak kniha postupuje

Barva ukazuje, kdo krok dělá: fialová koordinátor, zelená čtenáři. Některé kroky se mohou překrývat.

![Osm fází od přípravy po Excel a zprávu](docs/phases.svg)
