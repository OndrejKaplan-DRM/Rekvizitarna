"""Profily pro revolve a sweep: oblouky, splajny a úsporné zjednodušení.

Profil je seznam bodů (r, z). Detailní model bere hustý profil, úsporný model
stejnou křivku zjednodušenou tak, aby se body soustředily tam, kde se křivka
láme: trojúhelníky padnou do siluety, ne do rovných ploch.
"""
import math


def arc(cx, cz, r, a0, a1, n):
    """Oblouk kolem (cx, cz), úhly ve stupních, n úseků (n + 1 bodů)."""
    n = max(1, int(n))
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cz + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def spline(ctrl, n):
    """Centripetální Catmull-Rom přes řídicí body, n úseků mezi každou dvojicí."""
    pts = [ctrl[0]] + list(ctrl) + [ctrl[-1]]
    out = []
    for k in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[k - 1], pts[k], pts[k + 1], pts[k + 2]

        def tj(ti, a, b):
            return ti + max(1e-9, math.dist(a, b)) ** 0.5
        t0 = 0.0
        t1 = tj(t0, p0, p1)
        t2 = tj(t1, p1, p2)
        t3 = tj(t2, p2, p3)
        for i in range(n):
            t = t1 + (t2 - t1) * i / n
            def lerp(a, b, ta, tb):
                if tb - ta < 1e-12:
                    return a
                w = (t - ta) / (tb - ta)
                return (a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w)
            a1 = lerp(p0, p1, t0, t1)
            a2 = lerp(p1, p2, t1, t2)
            a3 = lerp(p2, p3, t2, t3)
            b1 = lerp(a1, a2, t0, t2)
            b2 = lerp(a2, a3, t1, t3)
            out.append(lerp(b1, b2, t1, t2))
    out.append(ctrl[-1])
    return out


def join(*parts):
    """Spojí úseky; stejný bod na styku nechá jen jednou. Úsek, který je jen
    bodem v n-tici ('roh', (r, z)), zůstane pevný i po zjednodušení."""
    out, hard = [], set()
    for part in parts:
        if isinstance(part, tuple) and part and part[0] == 'roh':
            part = [part[1]]
            mark = True
        else:
            mark = False
        for p in part:
            if out and math.dist(out[-1], p) < 1e-7:
                if mark:
                    hard.add(len(out) - 1)
                continue
            if mark:
                hard.add(len(out))
            out.append((float(p[0]), float(p[1])))
    return out, hard


def _seg_dist(p, a, b):
    ax, az = a
    bx, bz = b
    dx, dz = bx - ax, bz - az
    L = dx * dx + dz * dz
    if L < 1e-18:
        return math.dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - az) * dz) / L))
    return math.dist(p, (ax + t * dx, az + t * dz))


def simplify(pts, tol, hard=()):
    """Douglas-Peucker s pevnými body: chyba úsporné siluety nejvýš tol (m)."""
    keep = set(hard) | {0, len(pts) - 1}
    idx = sorted(keep)
    stack = list(zip(idx[:-1], idx[1:]))
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        dmax, kmax = -1.0, -1
        for k in range(i + 1, j):
            d = _seg_dist(pts[k], pts[i], pts[j])
            if d > dmax:
                dmax, kmax = d, k
        if dmax > tol:
            keep.add(kmax)
            stack += [(i, kmax), (kmax, j)]
    return [pts[k] for k in sorted(keep)]


def max_error(dense, simple):
    """Největší odchylka hustého profilu od zjednodušeného (m)."""
    return max(min(_seg_dist(p, simple[k], simple[k + 1]) for k in range(len(simple) - 1)) for p in dense)


def lit(pts, nd=4):
    """Seznam bodů jako literál jazyka Sculta."""
    return '[' + ', '.join(f'({round(x, nd):g}, {round(z, nd):g})' for x, z in pts) + ']'
