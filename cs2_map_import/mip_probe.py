"""Diagnostic: paint each mip level of chosen map textures a different solid colour,
so the game shows which level it draws (and which one fails, as white).

  level 0 red, 1 green, 2 blue, 3 yellow, 4 magenta, 5 cyan, 6+ orange

usage: python mip_probe.py paint <build log> <texture index>...   (game closed)
       python mip_probe.py restore                                  (puts the map textures back)
"""
import json, os, re, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ttpf_patch
ROOT = 'C:/Users/USER/Downloads/GTA6.Xbox.v1.0.2.1-CYBERLEEK/data/ttdb/'
BACK = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backups', 'mip_probe')
COLS = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255), (0, 255, 255)]
ORANGE = (255, 128, 0)

def bc1_solid(rgb):
    r, g, b = rgb
    c = (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)
    return struct.pack('<HHI', c, c, 0)

PATTERNS = ['solid', 'vertical stripes', 'checker', 'horizontal stripes', 'big checker', 'dots']

def pattern(col, across, down, which):
    """Blocks (4x4 px) of the level colour and black, in a pattern per texture."""
    on, off = bc1_solid(col), bc1_solid((0, 0, 0))
    y, x = np.mgrid[0:down, 0:across]
    p = which % len(PATTERNS)
    lit = [np.ones_like(x, bool), x % 2 == 0, (x + y) % 2 == 0, y % 2 == 0,
           (x // 4 + y // 4) % 2 == 0, (x % 4 != 0) | (y % 4 != 0)][p]
    return b''.join(on if v else off for v in lit.ravel())

def paint(log, wanted):
    rows = {}
    for l in open(log):
        m = re.match(r'\s+texture\s+(\d+): .*-> (\S+\.ttpf) ([0-9a-f]{16})', l)
        if m:
            rows[int(m.group(1))] = (m.group(2), int(m.group(3), 16))
    os.makedirs(BACK, exist_ok=True)
    by_pool = {}
    for ti in wanted:
        by_pool.setdefault(rows[ti][0], []).append((ti, rows[ti][1]))
    for rel, items in by_pool.items():
        pool = ttpf_patch.Pool(ROOT + rel)
        reps = {}
        for ti, key in items:
            d, lay = pool.layout(key)
            if d['fmt'] not in (71, 72):
                raise SystemExit(f'texture {ti}: format {d["fmt"]} is not BC1')
            alloc = bytearray(pool.allocation(key))
            for i, lv in enumerate(lay.levels):
                col = COLS[i] if i < len(COLS) else ORANGE
                lay.tile_into(alloc, lv, pattern(col, lv.across, lv.down, wanted.index(ti)))
            reps[key] = bytes(alloc)
            print(f'texture {ti}: {d["width"]}x{d["height"]}, {len(lay.levels)} levels painted, pattern {PATTERNS[wanted.index(ti) % len(PATTERNS)]} ({rel})')
        n = len(os.listdir(BACK))
        ttpf_patch.patch(pool.path, reps, os.path.join(BACK, f'{n:02d}_{os.path.basename(rel)}.json'))

def restore():
    for f in sorted(os.listdir(BACK), reverse=True):
        if f.endswith('.json'):
            print(f, ttpf_patch.restore(os.path.join(BACK, f)), 'ranges restored')

if __name__ == '__main__':
    if len(sys.argv) >= 4 and sys.argv[1] == 'paint':
        paint(sys.argv[2], [int(a) for a in sys.argv[3:]])
    elif len(sys.argv) == 2 and sys.argv[1] == 'restore':
        restore()
    else:
        print(__doc__)
