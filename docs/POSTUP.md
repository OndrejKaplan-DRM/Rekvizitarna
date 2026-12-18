# Postup: jak vzniká jedna iterace

```text
objects/<id>/meta.json            jméno, kategorie, inspirace, stavy, pohyb (kouby, chování)
objects/<id>/vNN/model.py         profily a 2D tvary → gen/params_hi.sculta, gen/params_lo.sculta
objects/<id>/vNN/parts.sculta     díly společné detailnímu (hi) i úspornému (lo) modelu
objects/<id>/vNN/detail.sculta    jen hi: reliéf, kružby, spáry, odštěpky (jde do normálové mapy)
objects/<id>/vNN/place.sculta     poslední krok obou: posun na místo, stupně, pivoty
objects/<id>/vNN/recipe.json      zdroje, zapečení (velikost atlasu, klec a dosah po dílech), vzhledy, voda
objects/<id>/vNN/review.json      pohledy pro montáž ke kritice
objects/<id>/vNN/critique.json    známky podle docs/RUBRIKA.md a tři opravy pro další iteraci
objects/<id>/vNN/work.jsonl       každý běh build.py: čas a kroky (z toho UI počítá práci)
```

Jeden příkaz udělá všechno (`--from` začne od kroku):

```text
python3 tools/build.py objects/A05_kasna/v02
```

1. **model**: `model.py` vypočte husté profily (oblouky, splajny) a pro lo je zjednoduší Douglasovým–Peuckerovým
   postupem s povolenou odchylkou siluety (`TOL`, obvykle 6–15 mm). Body padnou tam, kde se křivka láme.
2. **sculta**: `sculta eval --strict --scene` pro hi i lo. Strict hlídá vodotěsnost a ruší nevyhovující krok.
   Pozor: `F` ve výpisu jsou plochy, ne trojúhelníky; trojúhelníky počítá až GLB.
3. **bake** (`tools/bl_bake.py`, Blender bpy): lo dostane svařené vrcholy, ostré hrany podle úhlu,
   smazané neviditelné plochy (dno na zemi, styky dílů; vzorky z více bodů plochy), UV švy
   na ostrých hranách a čtyřech polednících, rozvinutí ABF a jedno sdílené pole (atlas). Každý lo díl se peče jen ze svého hi dílu:
   normála se zaoblenými hranami (uzel Bevel), maska hran (1 − n_bevel · n) a AO ze všech hi dílů.
4. **compose** (`tools/compose.py`, `tools/materials.py`, šum v C `tools/noise.c`): úsporná síť se rasterizuje
   do UV (poloha, normála, díl), z normálové mapy se spočte vypouklost. Materiál (pískovec, mramor, bronz…)
   rozhodne po texelech barvu, drsnost, kovovost a mikroreliéf; reliéf se přimíchá k zapečené normále (RNM).
   Výstup: GLB po vzhledech a stupních kvality `hi` 2048, `mid` 1024, `low` 512 px (WebP, EXT_texture_webp),
   voda jako samostatné průhledné plochy.
5. **review** (`tools/review.mjs`): stejný prohlížeč jako UI (`viewer/core.js`) v Chromiu, pohledy z `review.json`,
   montáž `review/rN_sheet.jpg`. Teprve z ní se píše `critique.json`.

Nástroje: Sculta z npm (`sculta-3d`, ověřená verze 0.4.7), Blender jako Python modul (`pip install bpy`, 5.3),
Python 3 s numpy, opencv a Pillow, gcc, node s Playwrightem. Sculta i Blender se jen volají jako samostatné
programy: jejich licence (GPL) se repa netýká.
