"""Sestavení jedné iterace díla: Sculta (hi a lo) → Blender (UV, zapečení) → vzhledy a GLB → snímky.

    python3 tools/build.py objects/<id>/vNN [--from sculta|bake|compose|review] [--only krok]

Každý běh připíše řádek do vNN/work.jsonl (čas, kroky, trvání): z něj UI počítá, kolik běhů
a kolik času iterace stála. Nástroje: SCULTA (výchozí `sculta` z PATH nebo npm sculta-3d),
BPY_PYTHON (Python s balíkem bpy), node + Playwright pro snímky.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
STEPS = ['model', 'sculta', 'bake', 'compose', 'review']


def sculta_bin():
    for c in (os.environ.get('SCULTA'), '/tmp/sculta_npm047/node_modules/.bin/sculta',
              os.path.join(ROOT, 'node_modules', '.bin', 'sculta')):
        if c and os.path.exists(c):
            return c
    return 'sculta'


def run(cmd, cwd, log):
    t = time.time()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    log.append({'cmd': ' '.join(os.path.basename(c) if i == 0 else c for i, c in enumerate(cmd))[:200],
                's': round(time.time() - t, 2), 'rc': p.returncode})
    if p.returncode != 0 or 'ERR' in out[:2000] and 'sculta' in cmd[0]:
        sys.stderr.write(out[-4000:])
        raise SystemExit(f'krok selhal: {cmd[:3]}')
    return out


def sculta_stats(out):
    parts = {}
    for m in re.finditer(r'^- (\w+): V=(\d+) F=(\d+) WT=(\w+) NM=(\d+)', out, re.M):
        parts[m.group(1)] = {'V': int(m.group(2)), 'F': int(m.group(3)), 'watertight': m.group(4) == 'ok',
                             'nonmanifold': int(m.group(5))}
    return parts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('it')
    ap.add_argument('--from', dest='frm', default='model', choices=STEPS)
    ap.add_argument('--only', choices=STEPS)
    a = ap.parse_args()
    it = os.path.abspath(a.it)
    R = json.load(open(os.path.join(it, 'recipe.json')))
    steps = [a.only] if a.only else STEPS[STEPS.index(a.frm):]
    gen = os.path.join(it, 'gen')
    os.makedirs(gen, exist_ok=True)
    log, info = [], {}
    t0 = time.time()
    started = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    if 'model' in steps and os.path.exists(os.path.join(it, 'model.py')):
        run([sys.executable, 'model.py'], it, log)
    if 'sculta' in steps:
        sc = sculta_bin()
        src = {}
        for kind in ('hi', 'lo'):
            files = R['sources'][kind]
            text = ''.join(open(os.path.join(it, f), encoding='utf-8').read() for f in files)
            open(os.path.join(gen, f'{kind}.sculta'), 'w', encoding='utf-8').write(text)
            out = run([sc, 'eval', '--strict', '--scene', f'gen/{kind}.sculta', '-o', f'gen/{kind}.glb'], it, log)
            src[kind] = {'parts': sculta_stats(out), 'chars': len(text)}
        info['sculta'] = src
        info['sculta_version'] = subprocess.run([sc, '--version'], capture_output=True, text=True).stdout.strip()
    if 'bake' in steps:
        py = os.environ.get('BPY_PYTHON', '/tmp/bpyenv/bin/python')
        os.makedirs(os.path.join(gen, 'bake'), exist_ok=True)
        run([py, os.path.join(TOOLS, 'bl_bake.py'), 'hi.glb', 'lo.glb', 'bake', '../recipe.json'], gen, log)
    if 'compose' in steps:
        lib = os.path.join(TOOLS, 'libnoise.so')
        if not os.path.exists(lib):
            run(['gcc', '-O3', '-march=native', '-ffast-math', '-shared', '-fPIC', '-o', lib,
                 os.path.join(TOOLS, 'noise.c'), '-lm'], TOOLS, log)
        run([sys.executable, os.path.join(TOOLS, 'compose.py'), it], it, log)
    if 'review' in steps and os.path.exists(os.path.join(it, 'review.json')):
        os.makedirs(os.path.join(it, 'review'), exist_ok=True)
        skin = R['skins'][0]['id']
        tier = R.get('review_tier', 'mid')
        glb = os.path.join(it, 'out', f"{R['id']}_v{R['iteration']:02d}_{skin}_{tier}.glb")
        meta = os.path.join(ROOT, 'objects', R['id'], 'meta.json')
        nums = [int(re.match(r'r(\d+)_', f).group(1)) for f in os.listdir(os.path.join(it, 'review')) if re.match(r'r\d+_', f)]
        n = max(nums, default=0) + 1
        pre = os.path.join(it, 'review', f'r{n}')
        run(['node', os.path.join(TOOLS, 'review.mjs'), glb, os.path.join(it, 'review.json'), pre, meta], it, log)
        run([sys.executable, os.path.join(TOOLS, 'sheet.py'), pre + '_shots.json', pre + '_sheet.jpg', '3', '560'], it, log)
        info['review'] = os.path.relpath(pre + '_sheet.jpg', it)
    rec = {'t': started, 's': round(time.time() - t0, 1), 'steps': steps, 'log': log, **info}
    with open(os.path.join(it, 'work.jsonl'), 'a', encoding='utf-8') as h:
        h.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(json.dumps({'s': rec['s'], 'steps': steps, 'review': info.get('review')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
