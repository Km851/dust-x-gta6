"""Dump a GTA VI collision (.#bn as `openrage extract` writes it: system part only)
or the bound inside a drawable, field by field, for reverse engineering."""
import struct
import sys

SYS = 0x50000000


def u8(d, o): return d[o]
def u16(d, o): return struct.unpack_from('<H', d, o)[0]
def i16(d, o): return struct.unpack_from('<h', d, o)[0]
def u32(d, o): return struct.unpack_from('<I', d, o)[0]
def u64(d, o): return struct.unpack_from('<Q', d, o)[0]
def f32(d, o): return struct.unpack_from('<f', d, o)[0]
def v3(d, o): return struct.unpack_from('<3f', d, o)


def ptr(d, o):
    p = u64(d, o)
    return p - SYS if SYS <= p < SYS + len(d) else None


def hexrow(d, o, n=16):
    return ' '.join(f'{b:02x}' for b in d[o:o + n])


def header(d, at, size):
    for o in range(0, size, 16):
        row = d[at + o:at + o + 16]
        fl = ' '.join(f'{x:11.4g}' for x in struct.unpack('<4f', row))
        ps = [ptr(d, at + o), ptr(d, at + o + 8)]
        pp = ' '.join(f'->{p:#x}' if p is not None else '' for p in ps)
        print(f'  +{o:#05x}: {hexrow(d, at + o)} | {fl} {pp}')


def bound(d, at, depth=0, seen=None, verbose=True):
    seen = seen if seen is not None else set()
    ind = '  ' * depth
    kind = d[at + 16]
    print(f'{ind}BOUND @{at:#x} kind={kind} flags17={d[at+17]:#x} radius={f32(d,at+0x14):.3f} margin={f32(d,at+0x2C):.4f}')
    print(f'{ind}  max={v3(d,at+0x20)} min={v3(d,at+0x30)} refcnt={u32(d,at+0x3C)}')
    if at in seen:
        print(f'{ind}  (already dumped)')
        return
    seen.add(at)
    if kind == 6:
        if verbose:
            header(d, at, 0xC0)
        n = u16(d, at + 0x98)
        ch = ptr(d, at + 0x70)
        print(f'{ind}  composite children={n} n2={u16(d,at+0x9A)} 0x9c={u32(d,at+0x9C)} '
              f'tr={ptr(d,at+0x78)} tr2={ptr(d,at+0x80)} aabb={ptr(d,at+0x88)} flags={ptr(d,at+0x90)} 0xA0={ptr(d,at+0xA0)}')
        aab = ptr(d, at + 0x88)
        fl = ptr(d, at + 0x90)
        for i in range(n):
            c = ptr(d, ch + i * 8)
            if aab is not None:
                print(f'{ind}  child {i} aabb: {hexrow(d, aab + i*32, 32)}')
            if fl is not None:
                print(f'{ind}  child {i} flags: {hexrow(d, fl + i*8, 8)}')
            if c is not None:
                bound(d, c, depth + 1, seen, verbose)
    elif kind == 5:
        if verbose:
            header(d, at, 0x150)
        nv, npl = u32(d, at + 0xD0), u32(d, at + 0xD4)
        print(f'{ind}  geometry verts={nv} polys={npl} 0x84={u32(d,at+0x84)} q={v3(d,at+0x90)} c={v3(d,at+0xA0)} '
              f'mats={d[at+0x120]} 0x130={ptr(d,at+0x130)}')
        pl = ptr(d, at + 0x88)
        kinds = {}
        for i in range(npl):
            k = d[pl + i * 16 + 3]
            kinds[k] = kinds.get(k, 0) + 1
        print(f'{ind}  poly kinds {kinds}')
        for i in range(min(npl, 6)):
            print(f'{ind}   poly{i}: {hexrow(d, pl + i*16)}')
        mt = ptr(d, at + 0xF0)
        if mt is not None:
            print(f'{ind}  materials: {hexrow(d, mt, 8 * max(1, d[at+0x120]))}')
        b = ptr(d, at + 0x130)
        if b is not None:
            print(f'{ind}  BVH struct @{b:#x}:')
            header(d, b, 0x80)


def main():
    path = sys.argv[1]
    d = open(path, 'rb').read()
    verbose = '-q' not in sys.argv
    if path.endswith('#dr') or path.endswith('.zdr'):
        # find the bound pointer: try every pointer in the drawable header
        for o in range(0, 0x100, 8):
            p = ptr(d, o)
            if p is not None and p + 17 < len(d) and d[p + 16] in (5, 6) and u64(d, p) == 0:
                print(f'drawable +{o:#x} -> bound candidate @{p:#x}')
                bound(d, p, 0, None, verbose)
        return
    bound(d, 0, 0, None, verbose)


if __name__ == '__main__':
    main()
