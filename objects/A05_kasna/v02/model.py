"""Gotická kašna v02: profily a kružby pro detailní (hi) a úsporný (lo) model.

Píše gen/params_hi.sculta a gen/params_lo.sculta. Geometrie je v parts.sculta
(společná), detail jen pro hi v detail.sculta. Rozměry v metrech, osa Z nahoru,
přední strana k -Y.
"""
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
from prof import arc, spline, join, simplify, max_error, lit

HERE = os.path.dirname(os.path.abspath(__file__))
# povolená odchylka úsporné siluety od detailní (m); vnitřky pod vodou snesou víc
TOL = {'BASIN': 0.009, 'COL': 0.016, 'B1': 0.011, 'SH2': 0.015, 'B2': 0.009, 'FIA': 0.006, 'STEP': 0.004}


def profiles(n, ns):
    """n = úseků na oblouk, ns = úseků na splajn mezi řídicími body."""
    P = {}
    P['BASIN'] = join(
        [(0, 0)], ('roh', (1.63, 0)), [(1.63, 0.10)], arc(1.61, 0.10, 0.02, 0, 90, n),
        ('roh', (1.61, 0.12)), [(1.585, 0.12)], [(1.55, 0.175)], ('roh', (1.55, 0.18)), [(1.55, 0.78)],
        arc(1.575, 0.78, 0.025, 180, 90, n), [(1.60, 0.805)], arc(1.60, 0.845, 0.04, -90, 90, n),
        [(1.585, 0.885)], ('roh', (1.54, 0.93)), [(1.42, 0.935)], arc(1.42, 0.905, 0.03, 90, 180, n),
        [(1.39, 0.26)], arc(1.36, 0.26, 0.03, 0, -90, n), ('roh', (1.36, 0.23)), [(0, 0.23)])
    P['COL'] = join(
        [(0, 0.23)], ('roh', (0.36, 0.23)), ('roh', (0.36, 0.33)), ('roh', (0.33, 0.35)), [(0.30, 0.35)],
        arc(0.30, 0.38, 0.03, -90, 90, n), [(0.26, 0.42)], [(0.235, 0.44)], ('roh', (0.215, 0.455)),
        ('roh', (0.20, 0.47)), ('roh', (0.20, 1.12)), [(0.215, 1.13)], arc(0.215, 1.15, 0.02, -90, 90, n),
        ('roh', (0.20, 1.18)), ('roh', (0.20, 1.38)), arc(0.205, 1.395, 0.015, -90, 90, n),
        spline([(0.20, 1.41), (0.215, 1.46), (0.26, 1.52), (0.33, 1.56)], ns),
        ('roh', (0.36, 1.57)), ('roh', (0.36, 1.62)), [(0, 1.62)])
    P['B1'] = join(
        [(0, 1.62)], ('roh', (0.30, 1.62)),
        spline([(0.30, 1.62), (0.42, 1.635), (0.60, 1.68), (0.78, 1.75), (0.86, 1.79)], ns),
        arc(0.87, 1.81, 0.025, -110, 90, n), [(0.83, 1.835)], arc(0.83, 1.82, 0.015, 90, 180, n),
        spline([(0.815, 1.82), (0.74, 1.77), (0.55, 1.72), (0.30, 1.70), (0.10, 1.695)], ns), [(0, 1.695)])
    P['SH2'] = join(
        [(0, 1.68)], ('roh', (0.14, 1.68)), ('roh', (0.14, 1.76)), [(0.12, 1.78)],
        arc(0.12, 1.80, 0.02, -90, 90, n), ('roh', (0.10, 1.83)), ('roh', (0.10, 2.12)),
        arc(0.105, 2.132, 0.012, -90, 90, n),
        spline([(0.10, 2.145), (0.11, 2.18), (0.14, 2.22), (0.17, 2.245)], ns),
        ('roh', (0.18, 2.25)), ('roh', (0.18, 2.28)), [(0, 2.28)])
    P['B2'] = join(
        [(0, 2.28)], ('roh', (0.16, 2.28)),
        spline([(0.16, 2.28), (0.25, 2.295), (0.36, 2.33), (0.44, 2.37)], ns),
        arc(0.45, 2.385, 0.018, -110, 90, n), [(0.42, 2.403)], arc(0.42, 2.393, 0.01, 90, 180, n),
        spline([(0.41, 2.393), (0.33, 2.36), (0.20, 2.345), (0.08, 2.34)], ns), [(0, 2.34)])
    P['FIA'] = join(
        [(0, 2.32)], ('roh', (0.17, 2.32)), ('roh', (0.17, 2.40)), ('roh', (0.15, 2.42)), ('roh', (0.15, 2.70)),
        [(0.17, 2.71)], arc(0.17, 2.735, 0.025, -90, 90, n), ('roh', (0.16, 2.77)), ('roh', (0.14, 2.78)),
        ('roh', (0.025, 3.19)), [(0.04, 3.21)], arc(0.03, 3.235, 0.025, -30, 90, n), [(0, 3.26)])
    P['STEP'] = join(
        [(0, 0)], ('roh', (1.95, 0)), [(1.95, 0.12)], arc(1.92, 0.12, 0.03, 0, 90, n), ('roh', (1.90, 0.15)), [(0, 0.15)])
    return P


def head(w, ys, ratio, cx, n=24):
    """Hlava lomeného oblouku nad čárou náběhu (pro trojlist), mírně pod náběh."""
    hw = w / 2.0
    R = ratio * w
    c = R - hw
    apex = math.sqrt(R * R - c * c)
    a_end = math.degrees(math.atan2(apex, c))
    pts = [(cx - hw, ys - 0.004), (cx + hw, ys - 0.004)]
    for i in range(n + 1):
        a = math.radians(a_end * i / n)
        pts.append((cx - c + R * math.cos(a), ys + R * math.sin(a)))
    for i in range(1, n + 1):
        a = math.radians(180 - a_end + a_end * i / n)
        pts.append((cx + c + R * math.cos(a), ys + R * math.sin(a)))
    return pts


def lancet(w, h_straight, ratio, y0, cx=0.0, n=12):
    """Lomený oblouk (hrot nahoře): šířka w, rovná část h_straight od y0, poloměr ratio * w."""
    hw = w / 2.0
    R = ratio * w
    c = R - hw
    ys = y0 + h_straight
    apex = math.sqrt(R * R - c * c)
    a_end = math.degrees(math.atan2(apex, c))
    pts = [(cx - hw, y0), (cx + hw, y0)]
    for i in range(n + 1):
        a = math.radians(a_end * i / n)
        pts.append((cx - c + R * math.cos(a), ys + R * math.sin(a)))
    for i in range(1, n + 1):
        a = math.radians(180 - a_end + a_end * i / n)
        pts.append((cx + c + R * math.cos(a), ys + R * math.sin(a)))
    return pts


def quatrefoil(cx, cy, d, r, n=64):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        u = (math.cos(t), math.sin(t))
        best = 0.0
        for k in range(4):
            c = (d * math.cos(k * math.pi / 2), d * math.sin(k * math.pi / 2))
            cu = c[0] * u[0] + c[1] * u[1]
            disc = r * r - (c[0] ** 2 + c[1] ** 2) + cu * cu
            if disc >= 0:
                best = max(best, cu + math.sqrt(disc))
        pts.append((cx + best * u[0], cy + best * u[1]))
    return pts


def ccw(pts):
    a = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    return pts if a > 0 else pts[::-1]


def write(kind):
    hi = kind == 'hi'
    dense = profiles(10, 12)
    out = [f'# generováno z model.py ({kind}); neupravovat ručně']
    report = {}
    for name, (pts, hard) in dense.items():
        if hi:
            use = pts
        else:
            use = simplify(pts, TOL[name], hard)
        report[name] = (len(pts), len(use), max_error(pts, use))
        out.append(f'P_{name} = {lit(use)}')
    out.append(f'S_B1 = {128 if hi else 16}')
    out.append(f'S_B2 = {96 if hi else 12}')
    out.append(f'S_COLN = {24 if hi else 6}')
    if hi:
        out.append(f'TR_OUT = {lit(ccw([(-0.455, -0.245), (0.455, -0.245), (0.455, 0.245), (-0.455, 0.245)]))}')
        out.append(f'TR_L = {lit(ccw(lancet(0.25, 0.195, 1.0, -0.215, cx=-0.17, n=16)))}')
        out.append(f'TR_R = {lit(ccw(lancet(0.25, 0.195, 1.0, -0.215, cx=0.17, n=16)))}')
        out.append(f'TR_HL = {lit(ccw(head(0.25, -0.02, 1.0, -0.17)))}')
        out.append(f'TR_HR = {lit(ccw(head(0.25, -0.02, 1.0, 0.17)))}')
        out.append(f'TR_Q = {lit(ccw(quatrefoil(0.0, 0.155, 0.034, 0.036)))}')
        out.append(f'FI_ARCH = {lit(ccw(lancet(0.064, 0.13, 0.7, -0.09)))}')
    os.makedirs(os.path.join(HERE, 'gen'), exist_ok=True)
    with open(os.path.join(HERE, 'gen', f'params_{kind}.sculta'), 'w') as h:
        h.write('\n'.join(out) + '\n')
    return report


if __name__ == '__main__':
    for k in ('hi', 'lo'):
        r = write(k)
        print(k, ' '.join(f'{n}:{a}->{b}({e*1000:.1f}mm)' for n, (a, b, e) in r.items()))
