"""Sestaví stránku inventáře do site/: prohlížeč, catalog.json a náhledy (z montáží snímků ke kritice).

    python3 tools/site.py [--inv /home/claude/inv] [--glb]   (--glb zkopíruje i modely pro místní náhled)
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, 'site')


def fit(src, dst, w, q=84):
    im = cv2.imread(src)
    h = int(im.shape[0] * w / im.shape[1])
    cv2.imwrite(dst, cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, q])


def square(src, dst, s, q=84):
    im = cv2.imread(src)
    hh, ww = im.shape[:2]
    m = min(hh, ww)
    im = im[(hh - m) // 2:(hh - m) // 2 + m, (ww - m) // 2:(ww - m) // 2 + m]
    cv2.imwrite(dst, cv2.resize(im, (s, s), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, q])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--inv', default='/home/claude/inv')
    ap.add_argument('--glb', action='store_true')
    a = ap.parse_args()
    os.makedirs(os.path.join(SITE, 'png'), exist_ok=True)
    for f in ('index.html', 'app.js', 'core.js'):
        shutil.copy(os.path.join(ROOT, 'viewer', f), os.path.join(SITE, f))
    for p in glob.glob(os.path.join(a.inv, 'png', '*.png')):
        dst = os.path.join(SITE, 'png', os.path.basename(p))
        if not os.path.exists(dst):
            shutil.copy(p, dst)
    for it in sorted(glob.glob(os.path.join(ROOT, 'objects', '*', 'v[0-9][0-9]'))):
        oid, v = it.split(os.sep)[-2], it.split(os.sep)[-1]
        shots = sorted(glob.glob(os.path.join(it, 'review', 'r*_shots.json')), key=lambda s: int(os.path.basename(s)[1:].split('_')[0]))
        if not shots:
            continue
        last = shots[-1]
        sh = json.load(open(last))['shots']
        def where(f):
            for c in (f, os.path.join(ROOT, f), os.path.join(it, f)):
                if os.path.isabs(c) and os.path.exists(c):
                    return c
            return os.path.join(it, f)
        hero = where(sh[0]['file'])
        sheet = last.replace('_shots.json', '_sheet.jpg')
        base = os.path.join(SITE, 'png', f'{oid}_{v}')
        square(hero, base + '.jpg', 256)
        fit(hero, base + '_big.jpg', 520)
        if os.path.exists(sheet):
            fit(sheet, base + '_sheet.jpg', 1260, 82)
        if a.glb:
            for g in glob.glob(os.path.join(it, 'out', '*.glb')):
                shutil.copy(g, os.path.join(SITE, os.path.basename(g)))
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'catalog.py')], check=True)
    shutil.copy(os.path.join(ROOT, 'db', 'catalog.json'), os.path.join(SITE, 'catalog.json'))
    print('site/ hotovo:', len(os.listdir(os.path.join(SITE, 'png'))), 'náhledů')


if __name__ == '__main__':
    main()
