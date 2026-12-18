"""Kontroly sestavených iterací (data, ne obraz): rozpočet, díly, pokrytí UV, stupně, stráže chyb.

    python3 tests/run.py            → vrací 1, když něco selže
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails, oks = [], 0


def check(cond, msg):
    global oks
    if cond:
        oks += 1
    else:
        fails.append(msg)


for it in sorted(glob.glob(os.path.join(ROOT, 'objects', '*', 'v[0-9][0-9]'))):
    comp = os.path.join(it, 'out', 'compose.json')
    rec = os.path.join(it, 'recipe.json')
    if not (os.path.exists(comp) and os.path.exists(rec)):
        continue
    name = os.path.relpath(it, ROOT)
    c, r = json.load(open(comp)), json.load(open(rec))
    b = json.load(open(os.path.join(it, 'gen', 'bake', 'bake.json')))
    check(c['model']['tris'] <= r.get('budget_tris', 10 ** 9), f"{name}: {c['model']['tris']} △ nad rozpočet {r.get('budget_tris')}")
    check(c['coverage'] >= 0.55, f"{name}: pokrytí UV {c['coverage']} < 0,55")
    check(all(set(s['tiers']) >= {'mid', 'low'} for s in c['skins'].values()), f'{name}: chybí stupeň mid nebo low')
    kept = sum(x['lo_faces'] for x in b['parts'].values())
    # stráž: zakrývání ploch smí ubrat nejvýš polovinu (u kašny r1 smazalo celou horní plochu stupně)
    check(b['culled_faces'] <= 0.5 * (kept + b['culled_faces']), f"{name}: zakrývání smazalo {b['culled_faces']} z {kept + b['culled_faces']} △")
    check(all(x['lo_faces'] > 0 for x in b['parts'].values()), f'{name}: některý díl zmizel celý')
    work = [json.loads(l) for l in open(os.path.join(it, 'work.jsonl')) if l.strip()]
    sc = [w['sculta'] for w in work if 'sculta' in w]
    if sc:
        bad = [p for k in ('hi', 'lo') for p, s in sc[-1][k]['parts'].items() if not s['watertight'] or s['nonmanifold']]
        check(not bad, f'{name}: nevodotěsné díly {bad}')
    if os.path.basename(os.path.dirname(it)) == 'A05_kasna':
        check(b['parts'].get('step', {}).get('lo_faces', 0) >= 40, f"{name}: stupeň kašny přišel o horní plochu")
print(f'{oks} prošlo, {len(fails)} selhalo')
for f in fails:
    print('  ✗', f)
sys.exit(1 if fails else 0)
