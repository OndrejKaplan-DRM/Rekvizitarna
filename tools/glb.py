"""Čtení a zápis GLB bez závislostí (jen numpy): přístupové pole, obrázky, materiály, sítě."""
import json
import struct

import numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def read(path):
    b = open(path, 'rb').read()
    assert b[:4] == b'glTF', path
    off, js, bin_ = 12, None, b''
    while off < len(b):
        ln, kind = struct.unpack_from('<II', b, off)
        chunk = b[off + 8: off + 8 + ln]
        if kind == 0x4E4F534A:
            js = json.loads(chunk)
        elif kind == 0x004E4942:
            bin_ = bytes(chunk)
        off += 8 + ln
    return js, bin_


def accessor(js, bin_, i):
    a = js['accessors'][i]
    bv = js['bufferViews'][a['bufferView']]
    dt = np.dtype(CT[a['componentType']])
    nc = NC[a['type']]
    start = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride', 0) or dt.itemsize * nc
    if stride == dt.itemsize * nc:
        arr = np.frombuffer(bin_, dt, a['count'] * nc, start)
    else:
        raw = np.frombuffer(bin_, np.uint8, stride * (a['count'] - 1) + dt.itemsize * nc, start)
        arr = np.lib.stride_tricks.as_strided(raw, (a['count'], dt.itemsize * nc), (stride, 1)).copy().view(dt)
    return arr.reshape(a['count'], nc) if nc > 1 else arr.copy()


class Writer:
    """Doplňuje existující GLB: nové bufferView, accessor, obrázek, materiál, síť, uzel."""

    def __init__(self, js, bin_):
        self.js = js
        self.bin = bytearray(bin_)
        js.setdefault('bufferViews', [])
        js.setdefault('accessors', [])
        js['buffers'] = [{'byteLength': len(self.bin)}]

    def view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin += b'\0'
        bv = {'buffer': 0, 'byteOffset': len(self.bin), 'byteLength': len(data)}
        if target:
            bv['target'] = target
        self.bin += data
        self.js['bufferViews'].append(bv)
        return len(self.js['bufferViews']) - 1

    def acc(self, arr, kind, target=None, minmax=False):
        arr = np.ascontiguousarray(arr)
        ct = {np.dtype(np.float32): 5126, np.dtype(np.uint16): 5123, np.dtype(np.uint32): 5125}[arr.dtype]
        a = {'bufferView': self.view(arr.tobytes(), target), 'componentType': ct, 'count': int(arr.shape[0]), 'type': kind}
        if minmax:
            a['min'] = [float(x) for x in arr.min(0)]
            a['max'] = [float(x) for x in arr.max(0)]
        self.js['accessors'].append(a)
        return len(self.js['accessors']) - 1

    def image(self, data, mime, name):
        js = self.js
        js.setdefault('images', []).append({'bufferView': self.view(data), 'mimeType': mime, 'name': name})
        js.setdefault('samplers', [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497}])
        img = len(js['images']) - 1
        tex = {'sampler': 0}
        if mime == 'image/webp':
            tex['extensions'] = {'EXT_texture_webp': {'source': img}}
            for k in ('extensionsUsed', 'extensionsRequired'):
                js.setdefault(k, [])
                if 'EXT_texture_webp' not in js[k]:
                    js[k].append('EXT_texture_webp')
        else:
            tex['source'] = img
        js.setdefault('textures', []).append(tex)
        return len(js['textures']) - 1

    def material(self, m):
        self.js.setdefault('materials', []).append(m)
        return len(self.js['materials']) - 1

    def mesh(self, name, pos, nrm, uv, idx, mat, tan=None, translation=None, parent=None):
        attrs = {'POSITION': self.acc(pos.astype(np.float32), 'VEC3', 34962, True),
                 'NORMAL': self.acc(nrm.astype(np.float32), 'VEC3', 34962),
                 'TEXCOORD_0': self.acc(uv.astype(np.float32), 'VEC2', 34962)}
        if tan is not None:
            attrs['TANGENT'] = self.acc(tan.astype(np.float32), 'VEC4', 34962)
        it = np.uint16 if pos.shape[0] < 65536 else np.uint32
        prim = {'attributes': attrs, 'indices': self.acc(idx.astype(it).ravel(), 'SCALAR', 34963), 'material': mat}
        self.js['meshes'].append({'name': name, 'primitives': [prim]})
        node = {'name': name, 'mesh': len(self.js['meshes']) - 1}
        if translation is not None:
            node['translation'] = [float(x) for x in translation]
        self.js['nodes'].append(node)
        ni = len(self.js['nodes']) - 1
        par = next((k for k, n in enumerate(self.js['nodes']) if n.get('name') == parent), None) if parent else None
        if par is not None:
            self.js['nodes'][par].setdefault('children', []).append(ni)
            if translation is not None and 'translation' in self.js['nodes'][par]:
                pt = self.js['nodes'][par]['translation']
                node['translation'] = [float(a) - float(b) for a, b in zip(translation, pt)]
        else:
            self.js['scenes'][self.js.get('scene', 0)]['nodes'].append(ni)
        return ni

    def write(self, path):
        while len(self.bin) % 4:
            self.bin += b'\0'
        self.js['buffers'] = [{'byteLength': len(self.bin)}]
        j = json.dumps(self.js, separators=(',', ':')).encode()
        j += b' ' * ((4 - len(j) % 4) % 4)
        total = 12 + 8 + len(j) + 8 + len(self.bin)
        with open(path, 'wb') as h:
            h.write(struct.pack('<III', 0x46546C67, 2, total))
            h.write(struct.pack('<II', len(j), 0x4E4F534A) + j)
            h.write(struct.pack('<II', len(self.bin), 0x004E4942) + bytes(self.bin))
        return total


def stats(path):
    """Počty a odhad paměti: trojúhelníky, vrcholy, volání kreslení, textury (s mipmapami)."""
    js, bin_ = read(path)
    tris = verts = vbytes = ibytes = 0
    draws = 0
    per_mat = {}
    for nd in js.get('nodes', []):
        if 'mesh' not in nd:
            continue
        for pr in js['meshes'][nd['mesh']]['primitives']:
            draws += 1
            a = js['accessors'][pr['attributes']['POSITION']]
            verts += a['count']
            for k, ai in pr['attributes'].items():
                acc = js['accessors'][ai]
                vbytes += acc['count'] * NC[acc['type']] * np.dtype(CT[acc['componentType']]).itemsize
            if 'indices' in pr:
                ia = js['accessors'][pr['indices']]
                t = ia['count'] // 3
                ibytes += ia['count'] * np.dtype(CT[ia['componentType']]).itemsize
            else:
                t = a['count'] // 3
            tris += t
            mn = js['materials'][pr['material']]['name'] if 'material' in pr else '-'
            per_mat[mn] = per_mat.get(mn, 0) + t
    texs = []
    for im in js.get('images', []):
        bv = js['bufferViews'][im['bufferView']]
        data = bin_[bv.get('byteOffset', 0): bv.get('byteOffset', 0) + bv['byteLength']]
        w, h = image_size(data)
        texs.append({'name': im.get('name', ''), 'mime': im.get('mimeType'), 'w': w, 'h': h, 'bytes': bv['byteLength'],
                     'gpu': int(w * h * 4 * 4 / 3)})
    return {'tris': tris, 'verts': verts, 'draws': draws, 'tris_by_material': per_mat, 'vertex_bytes': vbytes,
            'index_bytes': ibytes, 'textures': texs, 'animations': [a.get('name', '') for a in js.get('animations', [])],
            'nodes': [n.get('name', '') for n in js.get('nodes', [])]}


def image_size(data):
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return struct.unpack('>II', data[16:24])
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        if data[12:16] == b'VP8 ':
            w, h = struct.unpack('<HH', data[26:30])
            return w & 0x3fff, h & 0x3fff
        if data[12:16] == b'VP8L':
            b = int.from_bytes(data[21:25], 'little')
            return (b & 0x3fff) + 1, ((b >> 14) & 0x3fff) + 1
        if data[12:16] == b'VP8X':
            return int.from_bytes(data[24:27], 'little') + 1, int.from_bytes(data[27:30], 'little') + 1
    if data[:2] == b'\xff\xd8':
        i = 2
        while i < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            m = data[i + 1]
            if m in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack('>HH', data[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    return 0, 0
