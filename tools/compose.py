"""Ze zapečených map a úsporné sítě složí textury vzhledů a hotové GLB (po stupních kvality).

Volání: python3 compose.py <iterace_dir>   (čte recipe.json, gen/bake/*, píše out/)
"""
import gzip
import io
import json
import math
import os
import sys
import time

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb  # noqa: E402
import materials  # noqa: E402

TIERS = {'hi': 2048, 'mid': 1024, 'low': 512}


def raster(js, bin_, size):
    """Úsporná síť do prostoru UV: poloha, normála, díl a maska po texelech (řádky shora, jako glTF)."""
    P = np.zeros((size, size, 3), np.float32)
    N = np.zeros((size, size, 3), np.float32)
    part = np.full((size, size), -1, np.int32)
    names, texel = [], []
    for nd in js['nodes']:
        if 'mesh' not in nd:
            continue
        pid = len(names)
        names.append(nd['name'])
        for pr in js['meshes'][nd['mesh']]['primitives']:
            pos = glb.accessor(js, bin_, pr['attributes']['POSITION'])
            nrm = glb.accessor(js, bin_, pr['attributes']['NORMAL'])
            uv = glb.accessor(js, bin_, pr['attributes']['TEXCOORD_0'])
            idx = glb.accessor(js, bin_, pr['indices']).reshape(-1, 3)
            px = uv * size - 0.5
            for t in idx:
                a, b, c = px[t[0]], px[t[1]], px[t[2]]
                x0, y0 = np.floor(np.minimum(np.minimum(a, b), c)).astype(int)
                x1, y1 = np.ceil(np.maximum(np.maximum(a, b), c)).astype(int)
                x0, y0 = max(x0, 0), max(y0, 0)
                x1, y1 = min(x1, size - 1), min(y1, size - 1)
                if x1 < x0 or y1 < y0:
                    continue
                gy, gx = np.mgrid[y0:y1 + 1, x0:x1 + 1].astype(np.float32)
                d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
                if abs(d) < 1e-12:
                    continue
                w0 = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / d
                w1 = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / d
                w2 = 1 - w0 - w1
                ins = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
                if not ins.any():
                    continue
                yy, xx = gy[ins].astype(int), gx[ins].astype(int)
                W = np.stack([w0[ins], w1[ins], w2[ins]], 1)
                P[yy, xx] = W @ pos[t]
                nn = W @ nrm[t]
                N[yy, xx] = nn / np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
                part[yy, xx] = pid
                area_w = np.linalg.norm(np.cross(pos[t[1]] - pos[t[0]], pos[t[2]] - pos[t[0]])) / 2
                area_px = abs(d) / 2
                if area_px > 4:
                    texel.append(math.sqrt(area_w / area_px))
    return P, N, part, names, float(np.median(texel))


def dilate(arr, mask, iters=12):
    """Rozšíří hodnoty z ostrovů do mezer (aby filtrování a mipmapy nebraly cizí barvu)."""
    a = arr.astype(np.float32).copy()
    m = mask.astype(np.float32)
    for _ in range(iters):
        if m.min() > 0:
            break
        s = cv2.blur(a * (m[..., None] if a.ndim == 3 else m), (3, 3))
        w = cv2.blur(m, (3, 3))
        grow = (w > 0) & (m == 0)
        fill = s / np.maximum(w, 1e-6)[..., None] if a.ndim == 3 else s / np.maximum(w, 1e-6)
        a[grow] = fill[grow]
        m = np.maximum(m, grow.astype(np.float32))
    return a


def load_bake(bake_dir, key, size):
    a = np.load(os.path.join(bake_dir, key + '.npy'))[::-1, :, :3].copy()
    if a.shape[0] != size:
        a = cv2.resize(a, (size, size), interpolation=cv2.INTER_AREA)
    return a


def height_to_normal(h, texel):
    gx = cv2.Sobel(h, cv2.CV_32F, 1, 0, ksize=3) / 8.0 / texel
    gy = cv2.Sobel(h, cv2.CV_32F, 0, 1, ksize=3) / 8.0 / texel
    n = np.stack([-gx, gy, np.ones_like(h)], -1)   # řádky jdou dolů, v Blenderu v nahoru
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def rnm(base, detail):
    """Reoriented Normal Mapping: detail natočený podle zapečené normály."""
    t = base + np.array([0, 0, 1], np.float32)
    u = detail * np.array([-1, -1, 1], np.float32)
    r = t * (np.sum(t * u, -1, keepdims=True) / t[..., 2:3]) - u
    return r / np.linalg.norm(r, axis=-1, keepdims=True)


def to_u8(a):
    return (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)


def webp(arr, q, lossless=False):
    b = io.BytesIO()
    Image.fromarray(arr).save(b, 'WEBP', quality=q, lossless=lossless, method=4)
    return b.getvalue()


def read_parts(js, bin_):
    """Díly úsporné sítě z GLB po zapečení: jméno → (poloha, normála, tečna, UV, indexy)."""
    out = {}
    for nd in js['nodes']:
        if 'mesh' not in nd:
            continue
        acc = []
        for pr in js['meshes'][nd['mesh']]['primitives']:
            at = pr['attributes']
            acc.append((glb.accessor(js, bin_, at['POSITION']), glb.accessor(js, bin_, at['NORMAL']),
                        glb.accessor(js, bin_, at['TANGENT']) if 'TANGENT' in at else None,
                        glb.accessor(js, bin_, at['TEXCOORD_0']), glb.accessor(js, bin_, pr['indices']).reshape(-1, 3)))
        out[nd['name']] = acc[0] if len(acc) == 1 else merge(acc)
    return out


def merge(items):
    """Spojí sítě do jedné (jedno volání kreslení): posune indexy, tečny jen když je mají všechny."""
    pos, nrm, tan, uv, idx, base = [], [], [], [], [], 0
    has_t = all(it[2] is not None for it in items)
    for p, n, t, u, i in items:
        pos.append(p)
        nrm.append(n)
        uv.append(u)
        if has_t:
            tan.append(t)
        idx.append(i + base)
        base += len(p)
    return (np.concatenate(pos), np.concatenate(nrm), np.concatenate(tan) if has_t else None,
            np.concatenate(uv), np.concatenate(idx))


def water_meshes(spec):
    """Hladiny (mnohoúhelník) a proudy (dva zkřížené pásy po parabole) jako jednostranné plochy."""
    out = []
    g = 9.81
    for w in spec:
        if w['type'] == 'disk':
            n = w['segs']
            a0 = math.radians(w.get('rot', 0))
            ang = [a0 + 2 * math.pi * k / n for k in range(n)]
            pos = np.array([[w['r'] * math.cos(a), w['y'], -w['r'] * math.sin(a)] for a in ang], np.float32)
            idx = np.array([[0, k, k + 1] for k in range(1, n - 1)], np.uint32)
            uv = pos[:, [0, 2]] * w.get('uv', 1.0)
            out.append((w['name'], 'water_surface', pos, np.tile([0, 1, 0], (n, 1)), uv, idx))
        elif w['type'] == 'jets':
            for k, adeg in enumerate(w['angles']):
                a = math.radians(adeg)
                d = np.array([math.cos(a), 0, -math.sin(a)])
                side = np.array([-d[2], 0, d[0]])
                T = math.sqrt(2 * (w['y0'] - w['y1']) / g)
                S = w['segs']
                ts = np.linspace(0, T, S + 1)
                pts = np.array([d * (w['r0'] + w['v'] * t) + np.array([0, w['y0'] - 0.5 * g * t * t, 0]) for t in ts])
                vel = np.array([d * w['v'] - np.array([0, g * t, 0]) for t in ts])
                L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
                for ribbon in range(2):
                    pos, nrm, uv = [], [], []
                    for i in range(S + 1):
                        tv = vel[i] / np.linalg.norm(vel[i])
                        across = side if ribbon == 0 else np.cross(tv, side)
                        across = across / np.linalg.norm(across)
                        width = w['width'] * (1 + 0.9 * i / S)
                        nn = np.cross(across, tv)
                        for s in (-1, 1):
                            pos.append(pts[i] + across * s * width / 2)
                            nrm.append(nn)
                            uv.append([0.5 + 0.5 * s, L[i] / w.get('uv_len', 0.5)])
                    idx = []
                    for i in range(S):
                        q = 2 * i
                        idx += [[q, q + 2, q + 1], [q + 1, q + 2, q + 3]]
                    out.append((f"{w['name']}_{k}_{ribbon}", 'water_jet', np.array(pos, np.float32),
                                np.array(nrm, np.float32), np.array(uv, np.float32), np.array(idx, np.uint32)))
    return out


def main(it_dir):
    T0 = time.time()
    R = json.load(open(os.path.join(it_dir, 'recipe.json')))
    bake_dir = os.path.join(it_dir, 'gen', 'bake')
    out_dir = os.path.join(it_dir, 'out')
    os.makedirs(out_dir, exist_ok=True)
    js0, bin0 = glb.read(os.path.join(bake_dir, 'lo_uv.glb'))
    S = R['bake']['size']
    P, N, part, names, texel = raster(js0, bin0, S)
    mask = part >= 0
    t_r = time.time() - T0
    P = dilate(P, mask)
    N = dilate(N, mask)
    part = np.where(mask, part, cv2.dilate((part + 1).astype(np.uint16), np.ones((3, 3), np.uint8), iterations=12).astype(np.int32) - 1)
    # mírné rozostření zapečených map (σ 0,7 texelu): hrany reliéfu bez schodů z rasterizace zapečení
    nb = cv2.GaussianBlur(load_bake(bake_dir, 'normal', S), (0, 0), 0.7) * 2 - 1
    nb /= np.maximum(np.linalg.norm(nb, axis=-1, keepdims=True), 1e-6)
    AO = load_bake(bake_dir, 'ao', S)[..., 0]
    E = cv2.GaussianBlur(load_bake(bake_dir, 'edge', S)[..., 0], (0, 0), 0.8)
    div = cv2.Sobel(nb[..., 0], cv2.CV_32F, 1, 0, ksize=3) / 8 - cv2.Sobel(nb[..., 1], cv2.CV_32F, 0, 1, ksize=3) / 8
    C = np.clip(cv2.GaussianBlur(div, (0, 0), 1.2) * 4, -1, 1) * mask
    pid = {n: i for i, n in enumerate(names)}
    parts = read_parts(js0, bin0)
    groups = R.get('groups') or [{'name': R['id'], 'parts': names}]
    gr = R.get('grain', {})
    gtab = np.array([gr.get(n, gr.get('default', [0, 1, 0])) for n in names], np.float32)
    gtab /= np.linalg.norm(gtab, axis=1, keepdims=True)
    grain = gtab[np.clip(part, 0, len(names) - 1)]
    m = {'P': P, 'N': N, 'AO': AO, 'E': E, 'C': C, 'part': part, 'texel': texel, 'grain': grain}
    metal_ids = [pid[n] for n in R.get('metal_parts', []) if n in pid]
    info = {'texel_mm': round(texel * 1000, 2), 'atlas': S, 'parts': names, 'coverage': round(float(mask.mean()), 3),
            'skins': {}, 'tiers': TIERS}
    water = water_meshes(R.get('water', []))
    wn = webp(materials.water_normal_tile(), 92)
    wj = webp(materials.water_jet_tile(), 92)
    for skin in R['skins']:
        t0 = time.time()
        opt = dict(skin.get('opt', {}))
        for key in ('water', 'streak_parts'):
            if key in opt:
                for lv in (opt[key] if key == 'water' else []):
                    lv['parts'] = [pid[p] for p in lv.get('parts', []) if p in pid]
                if key == 'streak_parts':
                    opt[key] = [pid[p] for p in opt[key] if p in pid]
        res = materials.MATERIALS[skin['material']](m, opt)
        if skin.get('metal') and metal_ids:
            mres = materials.METALS[skin['metal']](m, skin.get('metal_opt', {}))
            sel = np.isin(part, metal_ids)
            for k in res:
                res[k] = np.where(sel[..., None] if np.ndim(res[k]) == 3 else sel, mres[k], res[k])
        h = dilate(res['height'].astype(np.float32), mask, 4)
        nfin = rnm(nb, height_to_normal(h, texel))
        aoc = 1 - skin.get('ao_strength', 0.85) * (1 - AO)
        maps = {'albedo': to_u8(res['albedo']),
                'normal': to_u8(nfin * 0.5 + 0.5),
                'orm': to_u8(np.stack([aoc, res['rough'], res['metal']], -1))}
        for k in maps:
            maps[k] = to_u8(dilate(maps[k].astype(np.float32) / 255, mask, 16))
        med = np.median(maps['albedo'][mask], axis=0).astype(int)
        sk = {'name': skin['name'], 'compose_s': round(time.time() - t0, 1), 'tiers': {},
              'swatch': '#%02x%02x%02x' % tuple(med[:3])}
        for tier, ts in TIERS.items():
            if ts > S:
                continue
            ims = {k: (v if ts == S else cv2.resize(v, (ts, ts), interpolation=cv2.INTER_AREA)) for k, v in maps.items()}
            enc = {'albedo': webp(ims['albedo'], 86), 'normal': webp(ims['normal'], 90), 'orm': webp(ims['orm'], 86)}
            if tier == 'mid':
                for k, v in ims.items():
                    cv2.imwrite(os.path.join(out_dir, f"{skin['id']}_{k}.jpg"), cv2.cvtColor(v, cv2.COLOR_RGB2BGR),
                                [cv2.IMWRITE_JPEG_QUALITY, 80])
            js = {'asset': {'version': '2.0', 'generator': 'Rekvizitarna compose.py'}, 'scene': 0,
                  'scenes': [{'nodes': []}], 'nodes': [], 'meshes': []}
            W = glb.Writer(js, b'')
            ta = W.image(enc['albedo'], 'image/webp', 'albedo')
            tn = W.image(enc['normal'], 'image/webp', 'normal')
            to = W.image(enc['orm'], 'image/webp', 'orm')
            mat = W.material({'name': skin['id'], 'pbrMetallicRoughness': {
                'baseColorTexture': {'index': ta}, 'metallicRoughnessTexture': {'index': to},
                'metallicFactor': 1.0, 'roughnessFactor': 1.0},
                'normalTexture': {'index': tn}, 'occlusionTexture': {'index': to}})
            for g in groups:
                sel = [parts[n] for n in g['parts'] if n in parts]
                if not sel:
                    continue
                pos, nrm, tan, uv, idx = merge(sel)
                piv = np.array(g.get('pivot', [0, 0, 0]), np.float32)
                W.mesh(g['name'], pos - piv, nrm, uv, idx, mat, tan=tan, translation=g.get('pivot'),
                       parent=g.get('parent'))
            if water:
                twn = W.image(wn, 'image/webp', 'water_normal')
                twj = W.image(wj, 'image/webp', 'water_jet')
                for k in ('extensionsUsed',):
                    js.setdefault(k, [])
                    if 'KHR_texture_transform' not in js[k]:
                        js[k].append('KHR_texture_transform')
                m_s = W.material({'name': 'water_surface', 'alphaMode': 'BLEND', 'doubleSided': False,
                                  'pbrMetallicRoughness': {'baseColorFactor': [0.12, 0.20, 0.19, 0.52],
                                                           'metallicFactor': 0.0, 'roughnessFactor': 0.04},
                                  'normalTexture': {'index': twn, 'scale': 0.6,
                                                    'extensions': {'KHR_texture_transform': {'scale': [1.6, 1.6]}}}})
                m_j = W.material({'name': 'water_jet', 'alphaMode': 'BLEND', 'doubleSided': True,
                                  'pbrMetallicRoughness': {'baseColorTexture': {'index': twj}, 'metallicFactor': 0.0,
                                                           'roughnessFactor': 0.1},
                                  'emissiveFactor': [0.05, 0.06, 0.065]})
                for kind, m_w, nm in (('water_surface', m_s, 'w_hladiny'), ('water_jet', m_j, 'w_proudy')):
                    sel = [(p, n_, None, u, i) for _, k, p, n_, u, i in water if k == kind]
                    if sel:
                        pos, nrm, _, uv, idx = merge(sel)
                        W.mesh(nm, pos, nrm, uv, idx, m_w)
            path = os.path.join(out_dir, f"{R['id']}_v{R['iteration']:02d}_{skin['id']}_{tier}.glb")
            size_b = W.write(path)
            st = glb.stats(path)
            raw = open(path, 'rb').read()
            sk['tiers'][tier] = {'file': os.path.basename(path), 'bytes': size_b,
                                 'gzip': len(gzip.compress(raw, 6)),
                                 'gpu_textures': sum(t['gpu'] for t in st['textures']),
                                 'gpu_geometry': st['vertex_bytes'] + st['index_bytes'],
                                 'cpu_decoded': sum(t['w'] * t['h'] * 4 for t in st['textures'])}
            if 'model' not in info:
                info['model'] = {k: st[k] for k in ('tris', 'verts', 'draws', 'tris_by_material', 'nodes')}
        info['skins'][skin['id']] = sk
        print(f"[compose] {skin['id']}: {sk['compose_s']} s", flush=True)
    info['raster_s'] = round(t_r, 1)
    info['total_s'] = round(time.time() - T0, 1)
    json.dump(info, open(os.path.join(out_dir, 'compose.json'), 'w'), indent=1, ensure_ascii=False)
    print('[compose] hotovo', info['total_s'], 's; texel', info['texel_mm'], 'mm; pokrytí', info['coverage'])


if __name__ == '__main__':
    main(sys.argv[1])
