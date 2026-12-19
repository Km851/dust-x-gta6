"""Decode every mip level of patched pool textures exactly as stored (word pad,
strict zlib) and report each level's mean colour, to find levels that differ
from level 0 (white / black / garbage).

usage: python check_levels.py <build log> [stock N]
"""
import io, re, struct, sys, zlib, os
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ttpf_patch
ROOT = 'C:/Users/USER/Downloads/GTA6.Xbox.v1.0.2.1-CYBERLEEK/data/ttdb/'
pools = {}

def strict_chunks(pool, cs):
    out, notes = b'', []
    with open(pool.path, 'rb') as f:
        for c in cs:
            f.seek(c['off']); raw = f.read(c['packed'])
            if c['codec'] == 8:
                d = zlib.decompressobj(); u = d.decompress(raw)
                if not d.eof: notes.append('stream cut short')
                if d.unused_data.strip(b'\0'): notes.append('junk after stream')
                if len(d.unused_data): notes.append(f'{len(d.unused_data)}B after stream')
                if len(u) != c['size']: notes.append(f'unpacked {len(u)} != {c["size"]}')
                out += u
            else:
                out += raw
    return out, notes

def decode(fmt, across, down, blk, w, h):
    four = {71: b'DXT1', 72: b'DXT1', 77: b'DXT5', 78: b'DXT5'}[fmt]
    bw, bh = across * 4, down * 4
    hdr = struct.pack('<4s7I44x2I4s20xI16x', b'DDS ', 124, 0x1007, bh, bw, len(blk), 0, 1, 32, 4, four, 0x1000)
    im = Image.open(io.BytesIO(hdr + blk)).convert('RGB')
    return np.asarray(im)[:max(1, h), :max(1, w)].reshape(-1, 3).astype(float)

def check(path, key):
    pool = pools.get(path) or pools.setdefault(path, ttpf_patch.Pool(path))
    d, lay = pool.layout(key)
    cs = sorted(pool.chunks_for(d['base'], lay.size), key=lambda c: c['addr'])
    virt, notes = strict_chunks(pool, cs)
    alloc = virt[d['base'] - cs[0]['addr']:][:lay.size]
    res = []
    for i, lv in enumerate(lay.levels):
        stored = alloc[lv.offset:lv.offset + lv.region]
        blk = lay.untile(lv, stored)
        px = decode(d['fmt'], lv.across, lv.down, blk, max(1, d['width'] >> i), max(1, d['height'] >> i))
        res.append((px.mean(0), px.std(0).mean()))
    return d, lay, cs, notes, res

if __name__ == '__main__':
    rows = []
    for l in open(sys.argv[1]):
        m = re.match(r'\s+texture\s+(\d+): .*-> (\S+\.ttpf) ([0-9a-f]{16})', l)
        if m: rows.append((int(m.group(1)), m.group(2), int(m.group(3), 16)))
    if len(sys.argv) > 3 and sys.argv[2] == 'stock':  # control: neighbours that were never patched
        seen = {k for _, _, k in rows}; extra = []
        for _, p, _ in rows[:3]:
            pool = ttpf_patch.Pool(ROOT + p); pools[ROOT + p] = pool
            for k in pool.keys:
                dd = pool.describe(k)
                if k not in seen and dd['fmt'] in (71, 72) and dd['dim'] == 1 and dd['depth'] == 1 and dd['width'] >= 512:
                    extra.append((-1, p, k))
                if len(extra) >= int(sys.argv[3]): break
        rows = extra
    bad = 0
    for ti, p, k in rows:
        try:
            d, lay, cs, notes, res = check(ROOT + p, k)
        except SystemExit as e:
            print(ti, p, f'{k:016x}', 'ERR', e); continue
        m0 = res[0][0]
        worst = max(np.abs(r[0] - m0).max() for r in res)
        flag = worst > 40 or notes
        bad += bool(flag)
        print(f"{ti:4d} {p:32s} {k:016x} {d['width']}x{d['height']} f{d['fmt']} mips{d['mips']} tail@{lay.tail} chunks{len(cs)} "
              f"worst {worst:5.1f} {'!!' if flag else 'ok'} {' '.join(notes)}")
        if flag:
            for i, (m, s) in enumerate(res):
                print(f'        level {i}: mean {m.round(0)} spread {s:.0f}')
    print('flagged', bad, 'of', len(rows))
