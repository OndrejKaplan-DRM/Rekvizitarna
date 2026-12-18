"""Databáze inventáře pro UI: objects/*/meta.json + iterace → db/catalog.json (a kopie do site/).

    python3 tools/catalog.py [--urls db/urls.json] [--out db/catalog.json]

URL modelů (GLB) jsou mimo repo (úložiště artefaktu); db/urls.json mapuje jméno souboru → URL.
"""
import argparse
import datetime
import json
import os
import glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def work_summary(it_dir, src_chars):
    """Z work.jsonl: počet běhů, čas práce (spojené úseky, mezera nad 30 min = přestávka), čas strojů."""
    path = os.path.join(it_dir, 'work.jsonl')
    if not os.path.exists(path):
        return {}
    recs = [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]
    spans = []
    runs = 0
    steps, build_s = {}, 0.0
    notes = []
    for r in recs:
        t0 = datetime.datetime.fromisoformat(r['t']).timestamp()
        spans.append((t0, t0 + r.get('s', 0)))
        if r.get('manual'):
            notes.append(r.get('note', ''))
            runs += r.get('runs', 0)
            continue
        runs += 1
        full = 'bake' in r.get('steps', [])
        if full or not steps:
            build_s = r.get('s', 0)
            steps = {}
        else:
            build_s += r.get('s', 0)
        for x in r.get('log', []):
            cmd = x['cmd']
            k = next((n for key, n in (('bl_bake', 'zapékání'), ('compose', 'vzhledy'), ('review', 'snímky'),
                                        ('sheet', 'snímky'), ('sculta', 'sculta'), ('model.py', 'model')) if key in cmd), 'jiné')
            steps[k] = round(steps.get(k, 0) + x['s'], 1)
    spans.sort()
    total, cur = 0.0, None
    for a, b in spans:
        if cur and a - cur[1] < 1800:
            cur[1] = max(cur[1], b)
        else:
            if cur:
                total += cur[1] - cur[0]
            cur = [a, b]
    if cur:
        total += cur[1] - cur[0]
    return {'minutes': round(total / 60), 'runs': runs, 'source_chars': src_chars, 'build_s': build_s,
            'steps': steps, 'note': ' '.join(n for n in notes if n)}


def iteration(obj_dir, it_dir, urls):
    v = int(os.path.basename(it_dir)[1:])
    rec = json.load(open(os.path.join(it_dir, 'recipe.json'))) if os.path.exists(os.path.join(it_dir, 'recipe.json')) else {}
    info = {'v': v}
    meta_it = os.path.join(it_dir, 'iteration.json')
    if os.path.exists(meta_it):
        info.update(json.load(open(meta_it, encoding='utf-8')))
        for sk in info.get('skins', []):
            for t in sk['tiers'].values():
                t['url'] = urls.get(t['url'], t['url'])
    comp = os.path.join(it_dir, 'out', 'compose.json')
    if os.path.exists(comp):
        c = json.load(open(comp, encoding='utf-8'))
        info.update({k: c['model'][k] for k in ('tris', 'verts', 'draws', 'tris_by_material')})
        info.update({'atlas': c['atlas'], 'texel_mm': c['texel_mm'], 'coverage': c['coverage']})
        names = {s['id']: s for s in rec.get('skins', [])}
        info['skins'] = []
        for sid, s in c['skins'].items():
            tiers = {}
            for t, x in s['tiers'].items():
                tiers[t] = {**{k: x[k] for k in ('bytes', 'gzip', 'gpu_textures', 'gpu_geometry', 'cpu_decoded')},
                            'url': urls.get(x['file'], x['file'])}
            info['skins'].append({'id': sid, 'name': names.get(sid, {}).get('name', s['name']), 'swatch': s.get('swatch'),
                                  'compose_s': s.get('compose_s'), 'tiers': tiers})
    srcs = [f for f in glob.glob(os.path.join(it_dir, '*.sculta')) + glob.glob(os.path.join(it_dir, 'model.py'))]
    chars = sum(len(open(f, encoding='utf-8').read()) for f in srcs)
    w = work_summary(it_dir, chars)
    if w:
        info['work'] = {**info.get('work', {}), **w}
    crit = os.path.join(it_dir, 'critique.json')
    if os.path.exists(crit):
        info['critique'] = json.load(open(crit, encoding='utf-8'))
    for key, pat in (('sheet', f'{os.path.basename(obj_dir)}_v{v:02d}_sheet.jpg'), ('thumb_big', f'{os.path.basename(obj_dir)}_v{v:02d}_big.jpg')):
        if os.path.exists(os.path.join(ROOT, 'site', 'png', pat)):
            info[key] = 'png/' + pat
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--urls', default=os.path.join(ROOT, 'db', 'urls.json'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'db', 'catalog.json'))
    a = ap.parse_args()
    urls = json.load(open(a.urls)) if os.path.exists(a.urls) else {}
    objs = []
    for od in sorted(glob.glob(os.path.join(ROOT, 'objects', '*'))):
        mp = os.path.join(od, 'meta.json')
        if not os.path.exists(mp):
            continue
        meta = json.load(open(mp, encoding='utf-8'))
        its = [iteration(od, d, urls) for d in sorted(glob.glob(os.path.join(od, 'v[0-9][0-9]')))]
        its = [i for i in its if i.get('skins')]
        if not its:
            continue
        oid = meta['id']
        last = its[-1]['v']
        thumb = f'png/{oid}_v{last:02d}.jpg'
        meta['thumb'] = thumb if os.path.exists(os.path.join(ROOT, 'site', thumb)) else f'png/{oid}.png'
        meta['iterations'] = its
        objs.append(meta)
    objs.sort(key=lambda o: (-len(o['iterations']), o['id']))
    out = {'generated': datetime.datetime.now().astimezone().isoformat(timespec='seconds'), 'objects': objs}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(out, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'{len(objs)} předmětů, {sum(len(o["iterations"]) for o in objs)} iterací → {os.path.relpath(a.out, ROOT)}')


if __name__ == '__main__':
    main()
