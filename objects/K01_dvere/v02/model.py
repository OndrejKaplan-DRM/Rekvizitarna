"""Moderní lamelové dveře v02: průřez lamelového jádra a 2D tvary pro hi a lo.

Křídlo 800 × 1970 × 40 mm, 33 půlkulatých lamel po 20 mm na obou stranách, rámeček 60/68/102 mm.
Píše gen/params_hi.sculta a gen/params_lo.sculta. Osa Z nahoru, předek k -Y, metry.
"""
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
from prof import lit

HERE = os.path.dirname(os.path.abspath(__file__))
N, PITCH, R = 33, 0.020, 0.0098          # lamely: počet, rozteč, poloměr (dotýkají se)
X0 = -N * PITCH / 2                       # levý okraj pole lamel
T2 = 0.0194                               # vrchol lamely 0,6 mm pod lícem rámečku (bez souběžných ploch)


def face(seg, sign):
    """Líc s lamelami zleva doprava; sign -1 předek (y < 0), +1 zadek."""
    pts = [(-0.345, sign * (T2 - R))]
    for k in range(N):
        cx = X0 + PITCH * (k + 0.5)
        for i in range(seg + 1):
            a = math.pi * i / seg
            x = cx - R * math.cos(a)
            y = sign * (T2 - R + R * math.sin(a))
            if pts and abs(pts[-1][0] - x) < 1e-6 and abs(pts[-1][1] - y) < 1e-6:
                continue
            pts.append((x, y))
    pts.append((0.345, sign * (T2 - R)))
    return pts


def core(seg):
    front = face(seg, -1)
    back = face(seg, 1)[::-1]
    return front + back          # předek zleva doprava, zadek zprava doleva = proti směru hodin


def keyhole(n=24):
    """Klíčová dírka: kruh nahoře a lichoběžník dolů (v rovině x-z štítku)."""
    pts = []
    r = 0.0045
    for i in range(n + 1):
        a = math.radians(-60 + 300 * i / n)
        pts.append((r * math.cos(a), 0.004 + r * math.sin(a)))
    pts += [(-0.0026, -0.0085), (0.0026, -0.0085)]
    return pts


def write(kind):
    hi = kind == 'hi'
    out = [f'# generováno z model.py ({kind}); neupravovat ručně',
           f'CORE = {lit(core(12 if hi else 2), 5)}',
           f'S_ROS = {64 if hi else 12}',
           f'S_LEV = {32 if hi else 8}']
    if hi:
        out.append(f'KEYHOLE = {lit(keyhole(), 5)}')
    os.makedirs(os.path.join(HERE, 'gen'), exist_ok=True)
    open(os.path.join(HERE, 'gen', f'params_{kind}.sculta'), 'w').write('\n'.join(out) + '\n')
    return len(core(12 if hi else 2))


if __name__ == '__main__':
    print({k: write(k) for k in ('hi', 'lo')})
