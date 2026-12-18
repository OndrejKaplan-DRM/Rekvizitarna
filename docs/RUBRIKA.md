# Rubrika kritiky

Každou iteraci hodnotím po prohlédnutí montáže snímků (`review/rN_sheet.jpg`: tři čtvrtě, zezadu,
detaily zblízka, shora, nízký pohled, hlína bez textur, drátěný model). Známka 1–5, u každé věta proč.
Je to moje sebehodnocení; Ondřejova známka v UI ho přebíjí.

| Kritérium | 1 | 3 | 5 |
|---|---|---|---|
| **Silueta a proporce** | tvar čte jen jako hromádka primitiv | typ předmětu je jasný, proporce snesitelné | silueta poznatelná na první pohled i ve tmě, proporce jako u skutečné věci |
| **Detail a rytmus** | detail rovnoměrně všude nebo nikde | detail je, ale bez hierarchie | klidné plochy střídají husté pásy, oko vede hierarchie (hlavní tvar → římsy → reliéf) |
| **Materiál a stáří** | jednolitá barva | barva se mění, ale náhodně | stáří sedí na místech, kde vzniká: špína ve spárách, ošoupané hrany, stékance pod vodou, mech nahoře |
| **Hospodárnost** | trojúhelníky v hladkých plochách, silueta hranatá | rozpočet dodržen, něco plýtvá | trojúhelníky jen tam, kde tvoří siluetu; vše ploché je v normálové mapě |
| **Technická čistota** | švy, díry, chybné zapečení na první pohled | drobné vady zblízka | bez viditelných švů, bez artefaktů zapečení, správné stínování hran |
| **Pohyb a stavy** | nic | pohyb je, ale mechanický | pohyb má váhu (pružina, tlumení, zpoždění), stavy jsou užitečné ve hře |

Pravidla, která z rubriky plynou:

- Kritika se píše **z obrazu ve skutečném prohlížeči**, ne z čísel ani z dojmu ze zdrojáku.
- Každá iterace má nejvýš tři hlavní opravy (`next`): co zvedne nejnižší známku za nejmenší cenu.
- Známka u hospodárnosti se vztahuje k rozpočtu díla (`recipe.json` → `budget_tris`).
