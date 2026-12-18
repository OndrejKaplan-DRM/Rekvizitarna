# Lekce z modelování (ověřené, s čísly)

Formát: pravidlo → důkaz (dílo, iterace, číslo). Lekce bez důkazu sem nepatří.

## Návrh a rozpočet

- **Trojúhelníky do siluety, plochý detail do normálové mapy.** Kašna v1 měla 10 238 △ skoro celé v hladkých
  rotačních profilech a vypadala amatérsky; v2 má 1 520 △ kamene + 174 △ vody a kružby, spáry, listy, kraby a odštěpky
  nestojí ani jeden trojúhelník (A05 v01 → v02).
- **Profil úsporného modelu zjednodušuj odchylkou, ne počtem bodů.** Douglas–Peucker s tolerancí 6–15 mm dal
  profil nádrže 63 → 18 bodů s chybou siluety 8,8 mm; body padly do říms a zaoblení (A05 v02, `model.py`, `TOL`).
- **Bez předlohy a bez kritiky obrazu vzniká béčko.** Inventář v1 (50 kusů za asi 90 minut) jsem posuzovala jen
  z plochých náhledů 512 px a bez iterace; Ondřej ho právem označil za amatérský (17. 12. 2026).

## Sculta

- **`F` ve výpisu `sculta eval` jsou plochy (i čtyřúhelníky), ne trojúhelníky.** Kašna lo: Sculta F = 984,
  GLB 1 816 △. Rozpočet počítej z GLB.
- **`mirror(y)` vyrobí dvojici (původní i zrcadlený díl), ne zrcadlo.** Obložky dveří měly V = 16 místo 8;
  zrcadlo udělá `rot(0, 0, 180)` nebo makro `def díl(s) = … move(x, s * y, z)` (K01 v02).
- **Sjednocení drobností s tělem stojí mnoho trojúhelníků.** Kříž kytky sjednocený s fiálou +88 △; jako samostatné
  překrývající se díly 24 △ (A05 v02).
- **Kopie dílu (`kytka2 = kytka | rot(…)`) přijde do Blenderu jako sdílená síť.** Před `transform_apply`
  je potřeba `make_single_user` (chyba „Cannot apply to a multi user“).
- **npm `sculta-3d` 0.4.7 funguje** (`union([...])`, `add([...])`, spojení seznamů); 0.4.6 ne.

## Zapékání (Blender bpy, Cycles)

- **Vypouklost po vrcholech na sítích z CSG nefunguje**: plochy nemají vnitřní vrcholy a hodnota z rohů se rozlije
  přes celou plochu (bílé ostrovy). Maska hran z uzlu Bevel (1 − n_bevel · n) je čistá a stejně rychlá.
- **Uzel Bevel v materiálu pro AO je drahý**: AO 35 s místo 12 s (1024 px); pro AO dávej prostý materiál.
- **Neviditelné plochy maž podle více bodů plochy, ne podle těžiště.** Vějířová horní plocha stupně měla těžiště pod
  nádrží a zmizela celá; s 9 vzorky na plochu zůstala (A05 v02, r1 → r2).
- **UV rotačních dílů: švy na ostrých hranách + 4 poledníky + ABF.** Chytrá projekce dala prstence s pokrytím 48 %,
  ABF pásy 62 % při stejném okraji (A05 v02).
- **Hustota texelu je vidět dřív než počet trojúhelníků.** Atlas 1 024 px na 3,6 m kašnu = 8,5 mm/texel a kružby
  se rozmazaly; 2 048 px = 4,3 mm (A05 v02, r1 → r2).
- **Schody na hranách reliéfu zblízka dělá AO pečené bez nadvzorkování**, ne normála: po 2× normále schody zůstaly,
  zmizí až s AO pečeným 2× a zmenšeným (A05 v02, r3 → r4).
- **Pravidelná síť prasklin (Worleyho hranice) vypadá jako bahno, ne kámen.** Pískovec dostal důlky a vrstvení.

## Materiály

- **Stáří patří tam, kde vzniká**: špína ve spárách (AO), ošoupané vypouklé hrany (maska hran × AO), stékance pod
  chrliči, mech na plochách hledících nahoru u země, řasy u hladiny. Náhodný šum přes celý povrch realismus nedělá.
- **Šum musí respektovat texel**: zrno pískovce 260 cyklů/m při texelu 4 mm aliasovalo; mez je asi 1/(4 · texel).
