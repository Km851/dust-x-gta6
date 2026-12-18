"""Checks GTA VI triangle-mesh collisions the way the game's own files are
built. Run on stock files (decoded, as `openrage extract` writes them) to
check the rules, and on our .zdr / .#bn to check the writer.

usage: bn6_check.py FILE...   (.zdr with RSC8 header, or extracted .#dr/.#bn)
"""
import struct
import sys

SYS = 0x50000000
RSC8 = 0x38435352


def load(path):
    d = open(path, 'rb').read()
    if struct.unpack_from('<I', d, 0)[0] == RSC8:
        ss = struct.unpack_from('<I', d, 8)[0] & 0x7FFFFFF0
        d = d[16:16 + ss]
    return d


def u16(d, o): return struct.unpack_from('<H', d, o)[0]
def u32(d, o): return struct.unpack_from('<I', d, o)[0]
def f3(d, o): return struct.unpack_from('<3f', d, o)
def ptr(d, o):
    p = struct.unpack_from('<Q', d, o)[0]
    if not (SYS <= p < SYS + len(d)):
        raise ValueError(f'pointer at {o:#x} leads nowhere ({p:#x})')
    return p - SYS


def geometries(d, at, out, depth=0):
    k = d[at + 16]
    if k == 6:
        n = u16(d, at + 0x98)
        ch = ptr(d, at + 0x70)
        for i in range(n):
            geometries(d, ptr(d, ch + i * 8), out, depth + 1)
    elif k == 5:
        out.append(at)


def check_geometry(d, at):
    errs = []
    nv, npl = u32(d, at + 0xD0), u32(d, at + 0xD4)
    q, c = f3(d, at + 0x90), f3(d, at + 0xA0)
    va, pa = ptr(d, at + 0xB0), ptr(d, at + 0x88)
    verts = [tuple(struct.unpack_from('<h', d, va + i * 6 + k * 2)[0] * q[k] + c[k] for k in range(3)) for i in range(nv)]
    polys = [d[pa + i * 16:pa + i * 16 + 16] for i in range(npl)]
    b = ptr(d, at + 0x130)
    bq, bc = f3(d, b + 0x40), f3(d, b + 0x20)
    na, nn = ptr(d, b + 0x50), u32(d, b + 0x58)
    nodes = [struct.unpack_from('<6h2H', d, na + i * 16) for i in range(nn)]
    # structure: depth first, leaves cover polygons in order
    nxt = 0
    stack = [(0, nn)]
    while stack:
        i, end = stack.pop()
        if i >= end:
            errs.append(f'node {i} outside its parent')
            break
        n = nodes[i]
        if n[7]:
            if n[7] > 4 or n[6] != nxt or end != i + 1:
                errs.append(f'leaf {i}: {n[6]}+{n[7]}, expected {nxt}, end {end}')
                break
            nxt += n[7]
            lo = [n[k] * bq[k] + bc[k] for k in range(3)]
            hi = [n[k + 3] * bq[k] + bc[k] for k in range(3)]
            for p in range(n[6], n[6] + n[7]):
                P = polys[p]
                if P[3] != 0:
                    continue
                for o in (4, 6, 8):
                    v = verts[u16(P, o) & 0x7FFF]
                    for k in range(3):
                        s = bq[k] * 2 + 1e-3
                        if v[k] < lo[k] - s or v[k] > hi[k] + s:
                            errs.append(f'polygon {p} outside leaf {i}')
                            break
            continue
        if i + n[6] != end or n[6] < 3:
            errs.append(f'node {i}: subtree {n[6]}, place ends at {end}')
            break
        left = 1 if nodes[i + 1][7] else nodes[i + 1][6]
        stack.append((i + 1 + left, end))
        stack.append((i + 1, i + 1 + left))
    if nxt != npl and not errs:
        errs.append(f'leaves cover {nxt} of {npl} polygons')
    # neighbours and edge bytes
    asym_n = asym_e = 0
    for i, P in enumerate(polys):
        if P[3] != 0:
            continue
        vi = [u16(P, o) for o in (4, 6, 8)]
        for k in range(3):
            j = struct.unpack_from('<h', P, 10 + 2 * k)[0]
            if j < 0:
                continue
            Q = polys[j]
            if Q[3] != 0:
                continue
            vj = [u16(Q, o) for o in (4, 6, 8)]
            e = {vi[k], vi[(k + 1) % 3]}
            m = [m for m in range(3) if {vj[m], vj[(m + 1) % 3]} == e]
            if not m:
                asym_n += 1
            elif P[k] != Q[m[0]]:
                asym_e += 1
    return errs, (nv, npl, nn, asym_n, asym_e)


def check(path):
    d = load(path)
    root = 0
    if d[16] not in (5, 6):  # a drawable: its bound at +0xC8
        root = ptr(d, 0xC8)
    gs = []
    geometries(d, root, gs)
    ok = True
    for at in gs:
        errs, (nv, npl, nn, an, ae) = check_geometry(d, at)
        state = 'OK ' if not errs else 'BAD'
        ok &= not errs
        print(f'  {state} geometry @{at:#x}: {nv} verts, {npl} polys, {nn} nodes, '
              f'one-way neighbours {an}, edge-byte mismatches {ae} {"; ".join(errs[:3])}')
    return ok


if __name__ == '__main__':
    allok = True
    for p in sys.argv[1:]:
        print(p)
        allok &= check(p)
    sys.exit(0 if allok else 1)
