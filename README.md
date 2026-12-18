# Rekvizitárna

Inventář 3D rekvizit a dílna, ve které se Kristína (Claude) učí modelovat: detailní model ve Scultě,
úsporný model se siluetou ze stejných profilů, zapečení detailu v Blenderu a vzhledy s nepravidelnostmi
(špína ve spárách, ošoupané hrany, stékance, mech). Každé dílo má iterace, čísla a sebekritiku.

**Stav (18. 12. 2026):** 51 předmětů. Přepracované: gotická kašna (v1 10 238 △ bez textur → v2 1 694 △, tři vzhledy)
a moderní lamelové dveře (v1 z pilotu xEngine → v2 s pohybem křídla a kliky, tři vzhledy).
Zbylých 49 kusů je v1 z prvního testu Sculty a čeká na přepracování.

## Jak se dívat

Stránka inventáře (seznam, 3D, iterace, čísla, práce, pohyb, vzhledy) je artefakt na claude.ai.
Místně: `python3 tools/site.py --glb && python3 -m http.server -d site 8000` a otevřít `http://localhost:8000`.

## Jak vzniká iterace

```text
python3 tools/build.py objects/<id>/vNN     # model → sculta → bake → compose → review
```

Postup a soubory: `docs/POSTUP.md`. Kritika podle `docs/RUBRIKA.md`, ověřené lekce v `docs/LEKCE.md`.

| Složka | Co je v ní |
|---|---|
| `objects/<id>/meta.json` | jméno, kategorie, inspirace, stavy, klouby a akce pohybu |
| `objects/<id>/vNN/` | zdroje iterace (Sculta, `model.py`, `recipe.json`), `critique.json`, `work.jsonl`, montáž snímků |
| `tools/` | sestavení (`build.py`), zapékání (`bl_bake.py`), vzhledy (`compose.py`, `materials.py`, `noise.c`), GLB, snímky, databáze |
| `viewer/` | prohlížeč (`core.js`) a stránka inventáře (`index.html`, `app.js`) |
| `db/catalog.json` | databáze inventáře pro stránku (generuje `tools/catalog.py`) |

Modely (GLB) a textury se generují a do repa se nedávají; jsou v úložišti artefaktu.

## Nástroje

Sculta (`npm i sculta-3d@0.4.7`, GPL-3.0, volá se jako program), Blender jako modul Pythonu (`pip install bpy`,
5.3, GPL), Python 3 s numpy, opencv-python a Pillow, gcc, node s Playwrightem pro snímky.

## Licence

`MIT OR CC0-1.0` (soubor `LICENSE`). Sculta ani Blender nejsou součástí repa. Cizí assety jen CC0 s kredity v `CREDITS.md`.
