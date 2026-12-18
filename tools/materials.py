"""Knihovna materiálů ateliéru: z map zapečení (poloha, normála, AO, hrany, vypouklost)
složí barvu, drsnost, kovovost a mikroreliéf. Pracuje po texelech v souřadnicích glTF (Y nahoru).

Každý materiál vrací slovník: albedo (sRGB 0..1, H×W×3), rough, metal, height (m).
Hodnoty jsou vědomě střídmé: realismus dělá rozptyl a umístění (spáry, hrany, voda), ne kontrast.
"""
import ctypes
import os

import numpy as np

_lib = ctypes.CDLL(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'libnoise.so'))
_fp = ctypes.POINTER(ctypes.c_float)
_lib.fbm3.argtypes = [_fp, ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float,
                      ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_int, _fp]
_lib.cell3.argtypes = [_fp, ctypes.c_int, ctypes.c_float, ctypes.c_int, _fp, _fp, _fp]


def _ptr(a):
    return a.ctypes.data_as(_fp)


def fbm(P, freq, oct=4, seed=1, stretch=(1, 1, 1), lac=2.03, gain=0.5):
    p = np.ascontiguousarray(P.reshape(-1, 3), np.float32)
    out = np.empty(p.shape[0], np.float32)
    _lib.fbm3(_ptr(p), p.shape[0], freq, *stretch, oct, lac, gain, seed, _ptr(out))
    return out.reshape(P.shape[:-1])


def cells(P, freq, seed=1):
    p = np.ascontiguousarray(P.reshape(-1, 3), np.float32)
    f1, f2, idx = (np.empty(p.shape[0], np.float32) for _ in range(3))
    _lib.cell3(_ptr(p), p.shape[0], freq, seed, _ptr(f1), _ptr(f2), _ptr(idx))
    sh = P.shape[:-1]
    return f1.reshape(sh), f2.reshape(sh), idx.reshape(sh)


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    """Lineární prolnutí; barva (3,) nebo pole barev (H, W, 3) s váhou (H, W) se rozšíří samo."""
    t = np.asarray(t, np.float32)
    if t.ndim and (np.ndim(a) in (1, t.ndim + 1) or np.ndim(b) in (1, t.ndim + 1)):
        t = t[..., None]
    return a + (b - a) * t


def col(*rgb):
    return np.array(rgb, np.float32)


def _sector_tint(P, parts, seed, amount):
    """Každý kámen (díl × osmina kolem osy) má trochu jiný odstín, jako skutečné kvádry."""
    ang = np.arctan2(P[..., 2], P[..., 0])
    sector = np.floor((ang + np.pi / 8) / (np.pi / 4)).astype(np.int32) % 8
    key = (sector * 31 + parts * 7 + seed * 13) % 97
    rnd = (np.sin(key * 12.9898) * 43758.5453) % 1.0
    rnd2 = (np.sin(key * 78.233) * 12345.678) % 1.0
    b = 1 + amount * (rnd - 0.5) * 2
    warm = (rnd2 - 0.5) * amount
    return np.stack([b + warm, b, b - warm], -1)


def wet_zones(m, levels, band=0.12):
    """Mokro a řasy u hladin: pod hladinou tmavší, těsně nad ní pruh řas; dno nádrže zelené."""
    y = m['P'][..., 1]
    wet = np.zeros_like(y)
    algae = np.zeros_like(y)
    for lv in levels:
        inside = lv.get('parts')
        sel = np.isin(m['part'], inside) if inside else np.ones_like(y, bool)
        r = np.hypot(m['P'][..., 0], m['P'][..., 2])
        sel &= r < lv.get('r', 99)
        below = sel & (y < lv['y'])
        wet = np.maximum(wet, below * 1.0)
        near = sel & (np.abs(y - lv['y']) < band)
        algae = np.maximum(algae, near * (1 - np.abs(y - lv['y']) / band))
    return wet, algae


def streaks(m, parts, seed=5):
    """Svislé stékance pod místy, kudy teče voda (ne na plochách hledících nahoru)."""
    P = m['P']
    s = fbm(P, 7.0, 4, seed, stretch=(1, 0.07, 1))
    s2 = fbm(P, 22.0, 2, seed + 3, stretch=(1, 0.12, 1))
    mask = np.isin(m['part'], parts) & (m['N'][..., 1] < 0.6)
    return ss(0.05, 0.45, s + 0.35 * s2) * mask


def stone(m, kind, opt):
    """Kámen: pískovec ('sandstone') nebo mramor ('marble')."""
    P, N, AO, E, C = m['P'], m['N'], m['AO'], m['E'], m['C']
    up = N[..., 1]
    n1 = fbm(P, 1.3, 4, 11)
    n2 = fbm(P, 9.0, 3, 12)
    grain = fbm(P, 75.0, 2, 13)
    tint = _sector_tint(P, m['part'], 3, 0.11 if kind == 'sandstone' else 0.04)
    cav = np.clip((0.92 - AO) / 0.55, 0, 1) ** 1.3
    conc = np.clip(-C * 2.5, 0, 1)
    convex = E * ss(0.75, 0.95, AO) * ss(0.1, 0.6, fbm(P, 30.0, 3, 14) + 0.45)
    wet, algae = wet_zones(m, opt.get('water', []))
    st = streaks(m, opt.get('streak_parts', []))
    if kind == 'sandstone':
        base = col(0.67, 0.59, 0.47)
        layers = np.sin(P[..., 1] * 55 + 3.0 * fbm(P, 2.0, 3, 15)) * 0.5 + 0.5
        a = base * tint * (1 + 0.08 * n1 + 0.05 * n2 + 0.07 * grain - 0.035 * layers)[..., None]
        dirt = col(0.26, 0.23, 0.18)
        a = mix(a, a * 0.5 + dirt * 0.25, np.clip(0.9 * cav + 0.6 * conc, 0, 1))
        y = P[..., 1]
        soil = ss(0.6, 0.05, y) * (0.6 + 0.4 * (fbm(P, 4.0, 3, 22) * 0.5 + 0.5))
        a = mix(a, a * 0.7 + col(0.035, 0.04, 0.025), soil * 0.6)
        shelter = ss(-0.25, -0.85, up)
        a = mix(a, a * 0.68, shelter * 0.6)
        a = mix(a, np.minimum(a * 1.12 + 0.03, 1), convex * 0.7)
        # mech a lišejník: na plochách hledících nahoru, víc u země a ve spárách
        h = P[..., 1]
        patch = ss(0.0, 0.35, fbm(P, 2.6, 4, 16) + 0.1 * (1.2 - np.clip(h, 0, 1.2)))
        moss_m = ss(0.45, 0.85, up) * patch * (0.4 + 0.6 * np.clip(cav * 2 + conc, 0, 1)) * (1 - convex)
        moss_m = np.clip(moss_m * opt.get('moss', 1.0), 0, 1)
        moss_c = col(0.19, 0.25, 0.09) * (0.75 + 0.5 * (fbm(P, 55.0, 2, 17) * 0.5 + 0.5))[..., None]
        a = mix(a, moss_c, moss_m * 0.9)
        f1, f2, cid = cells(P, 9.0, 18)
        lich = (f1 < 0.18 + 0.12 * cid) & (cid > 0.55) & (up > -0.2)
        lich_m = lich * ss(0.0, 0.4, fbm(P, 3.0, 3, 19)) * opt.get('lichen', 1.0)
        a = mix(a, col(0.70, 0.69, 0.52), lich_m * 0.55)
        a = mix(a, a * 0.48 + col(0.05, 0.06, 0.04), st * 0.7)
        a = mix(a, a * 0.62, wet * 0.8)
        a = mix(a, col(0.17, 0.21, 0.11), algae * 0.75)
        rough = 0.9 + 0.05 * n2 - 0.25 * wet - 0.1 * algae
        rough = np.where(moss_m > 0.5, 0.97, rough)
        pits = ss(0.16, 0.02, cells(P, 38.0, 23)[0])
        height = (0.0006 * grain + 0.0018 * fbm(P, 14.0, 3, 20) - 0.0007 * pits
                  + 0.0025 * moss_m * (fbm(P, 60.0, 2, 21) * 0.5 + 0.5))
    else:
        base = col(0.89, 0.88, 0.85)
        warp = fbm(P, 0.9, 5, 31)
        v = np.abs(np.sin((P[..., 0] * 0.8 + P[..., 1] * 0.45 + P[..., 2] * 0.35) * 5.0 + 5.5 * warp))
        veins = 1 - ss(0.0, 0.06, v)
        v2 = np.abs(fbm(P, 3.5, 4, 32))
        veins2 = 1 - ss(0.0, 0.03, v2)
        a = base * tint * (1 + 0.03 * n1 + 0.02 * n2 + 0.015 * grain)[..., None]
        a = mix(a, col(0.47, 0.48, 0.50), veins * 0.8)
        a = mix(a, col(0.62, 0.63, 0.64), veins2 * 0.45)
        soot = col(0.22, 0.21, 0.19)
        a = mix(a, soot, np.clip(0.8 * cav + 0.6 * conc, 0, 1) * 0.85)
        a = mix(a, a * 0.55 + soot * 0.2, ss(-0.25, -0.85, up) * 0.55)
        a = mix(a, a * 0.8 + col(0.05, 0.05, 0.04), ss(0.6, 0.05, P[..., 1]) * 0.45)
        a = mix(a, np.minimum(a * 1.05 + 0.02, 1), convex * 0.5)
        a = mix(a, a * 0.6 + col(0.10, 0.08, 0.05), st * 0.6)
        a = mix(a, a * 0.75, wet * 0.6)
        a = mix(a, col(0.36, 0.40, 0.30), algae * 0.55)
        rough = 0.22 + 0.25 * ss(0.3, 0.9, up) + 0.2 * cav + 0.04 * n2
        height = 0.0002 * grain + 0.0004 * fbm(P, 20.0, 3, 33) - 0.0008 * veins * 0.3
    return {'albedo': np.clip(a, 0, 1), 'rough': np.clip(rough, 0.04, 1), 'metal': np.zeros_like(AO), 'height': height}


def bronze(m, opt):
    P, N, AO, E, C = m['P'], m['N'], m['AO'], m['E'], m['C']
    up = N[..., 1]
    n1 = fbm(P, 2.0, 4, 41)
    n2 = fbm(P, 14.0, 3, 42)
    cav = np.clip((0.92 - AO) / 0.55, 0, 1) ** 1.1
    conc = np.clip(-C * 2.5, 0, 1)
    polish = E * ss(0.8, 0.97, AO) * ss(0.0, 0.5, fbm(P, 25.0, 3, 43) + 0.4)
    wet, algae = wet_zones(m, opt.get('water', []))
    st = streaks(m, opt.get('streak_parts', []), seed=44)
    oxide = col(0.29, 0.19, 0.11) * (1 + 0.15 * n1 + 0.08 * n2)[..., None]
    bright = col(0.86, 0.64, 0.38)
    verd = col(0.36, 0.60, 0.51) * (0.85 + 0.3 * (fbm(P, 40.0, 2, 45) * 0.5 + 0.5))[..., None]
    pat = np.clip(0.9 * cav + 0.5 * conc + 0.6 * ss(0.4, 0.9, up) * ss(-0.1, 0.4, fbm(P, 3.0, 4, 46))
                  + 0.9 * st + 0.6 * algae, 0, 1)
    a = mix(oxide, bright, polish)
    a = mix(a, verd, pat)
    metal = np.clip(0.75 * (1 - pat) + 0.25 * polish, 0, 1)
    rough = 0.5 + 0.1 * n2 - 0.28 * polish + 0.3 * pat - 0.15 * wet
    height = 0.0003 * fbm(P, 45.0, 2, 47) + 0.0008 * pat * (fbm(P, 70.0, 2, 48) * 0.5 + 0.5)
    return {'albedo': np.clip(a, 0, 1), 'rough': np.clip(rough, 0.05, 1), 'metal': metal, 'height': height}


MATERIALS = {
    'sandstone': lambda m, o: stone(m, 'sandstone', o),
    'marble': lambda m, o: stone(m, 'marble', o),
    'bronze': bronze,
}


def water_normal_tile(size=256, seed=3):
    """Dlaždicová normála vlnek (periodická): součet sinusů s celočíselnými frekvencemi."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float32) / size * 2 * np.pi
    rng = np.random.default_rng(seed)
    h = np.zeros_like(x)
    for _ in range(18):
        kx, ky = rng.integers(-7, 8, 2)
        if kx == 0 and ky == 0:
            continue
        amp = 1.0 / np.hypot(kx, ky) ** 1.3
        h += amp * np.sin(kx * x + ky * y + rng.random() * 6.28)
    gy, gx = np.gradient(h)
    n = np.stack([-gx * 2.2, -gy * 2.2, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return ((n * 0.5 + 0.5) * 255).astype(np.uint8)


def water_jet_tile(w=64, h=256, seed=4):
    """Pruh vody: svislé proužky a kapky v alfě, periodicky po výšce."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.zeros((h, w), np.float32)
    for _ in range(9):
        cx = rng.random() * w
        wid = 2 + rng.random() * 6
        ph = rng.random() * 6.28
        k = rng.integers(1, 4)
        a += np.exp(-((xx - cx) / wid) ** 2) * (0.55 + 0.45 * np.sin(yy / h * 2 * np.pi * k + ph))
    a = np.clip(a * 0.55, 0, 1)
    edge = np.clip(np.minimum(xx, w - 1 - xx) / (w * 0.22), 0, 1)
    a *= edge
    rgb = np.stack([0.80 + 0.2 * a, 0.90 + 0.1 * a, 0.95 + 0.05 * a], -1)
    out = np.concatenate([rgb, (0.15 + 0.7 * a)[..., None]], -1)
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


# ---------------------------------------------------------------- dřevo, barva, kovy (dveře, nábytek)
WOODS = {
    'oak': {'early': (0.84, 0.69, 0.50), 'late': (0.58, 0.42, 0.26), 'pore': (0.44, 0.31, 0.19), 'rings': 115,
            'rough': 0.55, 'rays': 0.5, 'streak': 0.12},
    'ash_black': {'early': (0.095, 0.088, 0.082), 'late': (0.050, 0.047, 0.045), 'pore': (0.24, 0.235, 0.23),
                  'rings': 95, 'rough': 0.50, 'streak': 0.25},
}


def _board_frame(m):
    """Souřadnice prkna: podél kresby, dvě kolmice; střed letokruhů daleko mimo (radiálně řezané dřevo)."""
    P, g = m['P'], m['grain']
    ref = np.where(np.abs(g[..., 1:2]) > 0.9, np.array([1, 0, 0], np.float32), np.array([0, 1, 0], np.float32))
    a1 = np.cross(g, ref)
    a1 /= np.maximum(np.linalg.norm(a1, axis=-1, keepdims=True), 1e-6)
    a2 = np.cross(g, a1)
    along = (P * g).sum(-1)
    u = (P * a1).sum(-1)
    v = (P * a2).sum(-1)
    pid = m['part'].astype(np.float32)
    # střed letokruhů blízko (0,06–0,25 m): na plochých dílech vzniknou „katedrály“ jako u tangenciálního řezu
    off_u = 0.06 + 0.19 * ((np.sin(pid * 12.9898) * 43758.5453) % 1.0)
    off_v = 0.03 + 0.12 * ((np.sin(pid * 78.233) * 12345.678) % 1.0)
    Q = np.stack([along, u, v], -1).astype(np.float32)
    return Q, u + off_u, v + off_v


def wood_pattern(m, spec, seed=60):
    Q, cu, cv = _board_frame(m)
    warp = fbm(Q, 2.0, 3, seed, stretch=(0.12, 1, 1)) * 0.008
    d = np.sqrt(cu * cu + cv * cv) + warp
    # nestejná šířka letokruhů (suché a vlhké roky)
    r = (d * spec['rings'] + 2.5 * fbm(np.stack([d * 6, d * 6, d * 6], -1).astype(np.float32), 1.0, 2, seed + 5)) % 1.0
    late = ss(0.35, 0.75, r) * (1 - ss(0.88, 1.0, r))
    pores = fbm(Q, 110.0, 2, seed + 1, stretch=(0.025, 1, 1))
    board = fbm(Q, 1.5, 3, seed + 2, stretch=(0.2, 1, 1))
    return late, ss(0.25, 0.65, pores), board


def wood(m, opt):
    spec = WOODS[opt.get('wood', 'oak')]
    AO, E = m['AO'], m['E']
    late, pores, board = wood_pattern(m, spec)
    if spec.get('rays'):
        Q, _, _ = _board_frame(m)
        rays = ss(0.55, 0.85, fbm(Q, 45.0, 2, 67, stretch=(0.12, 1, 2.5))) * spec['rays']
        late = late * (1 - 0.6 * rays)
    tint = 1 + 0.06 * ((np.sin(m['part'] * 3.71) * 9187.3) % 1.0 - 0.5)
    a = mix(col(*spec['early']), col(*spec['late']), late * 0.75)
    a = mix(a, col(*spec['pore']), pores * 0.45)
    Q, _, _ = _board_frame(m)
    streak = fbm(Q, 9.0, 3, 68, stretch=(0.04, 1, 1)) * spec.get('streak', 0.1)
    a = a * ((1 + 0.06 * board + streak) * tint)[..., None]
    a = a * (0.72 + 0.28 * AO)[..., None]
    a = mix(a, np.minimum(a * 1.18 + 0.02, 1), E * ss(0.85, 0.97, AO) * 0.35)
    rough = spec['rough'] + 0.08 * late + 0.1 * pores
    height = -0.00012 * pores - 0.00004 * late
    return {'albedo': np.clip(a, 0, 1), 'rough': np.clip(rough, 0.05, 1), 'metal': np.zeros_like(AO), 'height': height}


def paint(m, opt):
    P, N, AO, E = m['P'], m['N'], m['AO'], m['E']
    base = col(*opt.get('color', (0.6, 0.64, 0.56)))
    late, pores, board = wood_pattern(m, WOODS[opt.get('wood', 'oak')])
    a = base * (1 + 0.015 * late + 0.02 * fbm(P, 2.0, 3, 61))[..., None]
    a = a * (0.8 + 0.2 * AO)[..., None]
    wear = E * ss(0.88, 0.97, AO) * ss(0.1, 0.5, fbm(P, 35.0, 3, 62) + 0.3)
    a = mix(a, col(0.86, 0.85, 0.81), wear * 0.35)
    rough = 0.38 + 0.03 * fbm(P, 20.0, 2, 63) + 0.12 * wear
    gx, gy = opt.get('grime_at', (0.335, 1.05))
    dist = np.hypot(P[..., 0] - gx, P[..., 1] - gy)
    grime = ss(0.20, 0.04, dist) * (0.6 + 0.4 * (fbm(P, 25.0, 2, 64) * 0.5 + 0.5))
    a = a * (1 - 0.12 * grime)[..., None]
    rough = rough - 0.1 * grime
    y = P[..., 1]
    scuff = ss(0.55, 0.78, fbm(P, 9.0, 3, 65, stretch=(1, 4, 1))) * ss(0.28, 0.04, y)
    a = mix(a, a * 0.7 + col(0.05, 0.05, 0.05), scuff * 0.35)
    height = 0.00003 * late - 0.00003 * pores + 0.000015 * fbm(P, 140.0, 2, 66)
    return {'albedo': np.clip(a, 0, 1), 'rough': np.clip(rough, 0.05, 1), 'metal': np.zeros_like(AO), 'height': height}


def brass(m, opt):
    P, AO, E, C = m['P'], m['AO'], m['E'], m['C']
    aged = float(opt.get('aged', 0.0))
    streak = fbm(P, 160.0, 2, 70, stretch=(0.05, 1, 1))
    base = col(0.96, 0.81, 0.52) * (1 - aged) + col(0.70, 0.53, 0.29) * aged
    a = base * (1 + 0.04 * streak)[..., None]
    cav = np.clip((0.95 - AO) / 0.5, 0, 1) + np.clip(-C * 2, 0, 1)
    pat = np.clip(cav * aged * 0.9, 0, 1)
    pol = E * ss(0.85, 0.98, AO) * aged
    a = mix(a, col(0.97, 0.84, 0.58), pol * 0.6)
    a = mix(a, col(0.20, 0.16, 0.10), pat)
    metal = 1 - 0.7 * pat
    rough = 0.26 + 0.07 * streak + 0.12 * aged + 0.4 * pat - 0.1 * pol
    return {'albedo': np.clip(a, 0, 1), 'rough': np.clip(rough, 0.05, 1), 'metal': metal, 'height': 0.00001 * streak}


def black_metal(m, opt):
    P, AO, E = m['P'], m['AO'], m['E']
    n = fbm(P, 40.0, 2, 75)
    wear = E * ss(0.9, 0.98, AO) * ss(0.2, 0.6, fbm(P, 30.0, 2, 76) + 0.3)
    a = mix(col(0.045, 0.045, 0.05) * (1 + 0.1 * n)[..., None], col(0.30, 0.29, 0.27), wear * 0.5)
    return {'albedo': np.clip(a, 0, 1), 'rough': np.clip(0.52 + 0.04 * n - 0.15 * wear, 0.05, 1),
            'metal': np.clip(0.55 + 0.35 * wear, 0, 1), 'height': 0.000008 * n}


MATERIALS.update({'wood': wood, 'paint': paint})
METALS = {'brass': brass, 'black': black_metal}
