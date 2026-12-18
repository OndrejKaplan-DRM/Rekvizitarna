"""Jednorázový převod inventáře v1 (13. 12. 2026, 50 rekvizit ze Sculty bez textur) do objects/<id>/v01."""
import json
import os
import shutil
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INV = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/inv'
cat = json.load(open(os.path.join(INV, 'catalog.json'), encoding='utf-8'))
urls = json.load(open(os.path.join(INV, 'log', 'glb_urls.json')))


def first_color(path):
    b = open(path, 'rb').read()
    n = struct.unpack_from('<I', b, 12)[0]
    js = json.loads(b[20:20 + n])
    for m in js.get('materials', []):
        c = m.get('pbrMetallicRoughness', {}).get('baseColorFactor')
        if c:
            return '#%02x%02x%02x' % tuple(int(255 * min(1, max(0, x)) ** (1 / 2.2)) for x in c[:3])
    return '#999999'


for it in cat:
    oid = it['id']
    od = os.path.join(ROOT, 'objects', oid)
    vd = os.path.join(od, 'v01')
    os.makedirs(vd, exist_ok=True)
    short = it['name'].split(' – ')[0]
    mp = os.path.join(od, 'meta.json')
    if not os.path.exists(mp):
        json.dump({'id': oid, 'name': short, 'category': it['area'], 'description': it['name'] + '.',
                   'inspiration': {'kind': 'vlastní nápad',
                                   'note': 'Rychlý test šíře jazyka Sculta 13. 12. 2026: bez předlohy, bez textur, bez iterace vzhledu.'},
                   'size_m': it['size'], 'dynamic': False, 'motion': 'Statický předmět.', 'states': [], 'joints': []},
                  open(mp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    shutil.copy(os.path.join(INV, 'src', f'{oid}.sculta'), os.path.join(vd, 'src.sculta'))
    geo = it['verts'] * 32 + it['tris'] * 3 * 4
    json.dump({'date': '2026-12-13', 'label': 'v1: rychlý test ve Scultě, geometrie s barvami materiálů, bez textur.',
               'tris': it['tris'], 'verts': it['verts'], 'draws': it['mats'],
               'skins': [{'id': 'v1', 'name': 'Barvy materiálů (bez textur)', 'swatch': first_color(os.path.join(INV, 'glb', f'{oid}.glb')),
                          'tiers': {'one': {'url': urls[oid], 'bytes': it['kb'] * 1024, 'gzip': None, 'gpu_textures': 0,
                                            'gpu_geometry': geo, 'cpu_decoded': 0}}}],
               'work': {'minutes': 2, 'estimate': True, 'runs': 1, 'build_s': round((it['ms'] + it['uvms']) / 1000, 2),
                        'source_chars': it['chars'],
                        'note': 'Celý inventář 50 kusů vznikl asi za 90 minut; čas na kus je průměr, ne měření.'}},
              open(os.path.join(vd, 'iteration.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(cat), 'předmětů v01')
