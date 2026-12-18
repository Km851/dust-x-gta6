"""Correlate the 3 per-edge bytes of GTA VI collision triangles with geometry."""
import math
import struct
import sys
from collections import defaultdict

sys.path.insert(0, __file__.rsplit('\\', 1)[0])
from bn6_dump import ptr, u32, v3  # noqa: E402


def sub(a, b): return [a[i] - b[i] for i in range(3)]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def cross(a, b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def norm(a):
    l = math.sqrt(dot(a, a)) or 1
    return [x / l for x in a]


def geoms(d, at, out):
    k = d[at + 16]
    if k == 6:
        n = struct.unpack_from('<H', d, at + 0x98)[0]
        ch = ptr(d, at + 0x70)
        for i in range(n):
            c = ptr(d, ch + i * 8)
            if c is not None:
                geoms(d, c, out)
    elif k == 5:
        out.append(at)


def study(d, at, stats):
    nv, npl = u32(d, at + 0xD0), u32(d, at + 0xD4)
    q, c = v3(d, at + 0x90), v3(d, at + 0xA0)
    va = ptr(d, at + 0xB0)
    verts = [[struct.unpack_from('<h', d, va + i*6 + k*2)[0] * q[k] + c[k] for k in range(3)] for i in range(nv)]
    pa = ptr(d, at + 0x88)
    polys = []
    for i in range(npl):
        p = d[pa + i*16: pa + i*16 + 16]
        if p[3] != 0:
            polys.append(None)
            continue
        vi = [struct.unpack_from('<H', p, 4 + 2*k)[0] for k in range(3)]
        nb = [struct.unpack_from('<h', p, 10 + 2*k)[0] for k in range(3)]
        polys.append((p[0:3], vi, nb))
    for i, P in enumerate(polys):
        if P is None:
            continue
        eb, vi, nb = P
        if max(vi) & 0x8000:
            stats['highbit'] += 1
        a, b, cc = (verts[v & 0x7FFF] for v in vi)
        n1 = norm(cross(sub(b, a), sub(cc, a)))
        for k in range(3):
            j = nb[k]
            if j < 0 or j >= len(polys) or polys[j] is None:
                stats['open'][eb[k]] += 1
                continue
            _, vj, _ = polys[j]
            a2, b2, c2 = (verts[v & 0x7FFF] for v in vj)
            n2 = norm(cross(sub(b2, a2), sub(c2, a2)))
            ang = math.degrees(math.acos(max(-1, min(1, dot(n1, n2)))))
            # convex or concave: is the other triangle's far vertex below our plane?
            far = [v for v in vj if v not in vi]
            conv = 0
            if far:
                conv = dot(n1, sub(verts[far[0] & 0x7FFF], a))
            stats['pairs'].append((eb[k], ang, conv))


def main():
    stats = {'open': defaultdict(int), 'pairs': [], 'highbit': 0}
    for path in sys.argv[1:]:
        d = open(path, 'rb').read()
        roots = []
        if path.endswith('#dr'):
            r = ptr(d, 0xC8)
            if r is not None:
                roots.append(r)
        else:
            roots.append(0)
        for r in roots:
            g = []
            geoms(d, r, g)
            for at in g:
                study(d, at, stats)
    print('open-edge byte values', dict(stats['open']))
    print('vertex index high bit set in', stats['highbit'])
    byb = defaultdict(list)
    for b, ang, conv in stats['pairs']:
        byb[b].append((ang, conv))
    for b in sorted(byb):
        L = byb[b]
        angs = sorted(a for a, _ in L)
        cv = sum(1 for _, c in L if c < -1e-4)
        cc = sum(1 for _, c in L if c > 1e-4)
        print(f'byte {b:3d} (0x{b:02x}) n={len(L):5d} angle min={angs[0]:6.1f} med={angs[len(angs)//2]:6.1f} max={angs[-1]:6.1f}  convex={cv} concave={cc}')


if __name__ == '__main__':
    main()
