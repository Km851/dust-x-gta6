"""Catalogue the plain 2D BC1 textures of all GTA VI pools that can take new
pixels in place (zlib chunks only): -> tex_re/hijack/candidates.json"""
import glob, json, os, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ttpf_patch

def scan(root, out):
    seen = Counter()
    rows = []
    for f in sorted(glob.glob(root + '/**/*.ttpf', recursive=True)):
        try:
            p = ttpf_patch.Pool(f)
        except SystemExit:
            continue
        for k in p.keys:
            seen[k] += 1
        addr = [c['addr'] for c in p.chunks]
        for k in p.keys:
            d = p.describe(k)
            if d['fmt'] not in (71, 72) or d['dim'] != 1 or d['depth'] != 1 or d['width'] != d['height'] or d['width'] < 256:
                continue
            d, lay = p.layout(k)
            cs = p.chunks_for(d['base'], lay.size)
            if any(c['codec'] != 8 for c in cs):
                continue
            # chunks wholly inside this texture's allocation: nobody else's data in them
            own = all(c['addr'] >= d['base'] and c['addr'] + c['size'] <= d['base'] + lay.size for c in cs)
            rows.append(dict(pool=os.path.relpath(f, root).replace('\\', '/'), key=k, size=d['width'], fmt=d['fmt'],
                             mips=d['mips'], mode=d['mode'], own=own, nchunks=len(cs),
                             room=sum(c['end'] - c['off'] for c in cs), alloc=lay.size,
                             unpacked=sum(c['size'] for c in cs)))
    for r in rows:
        r['unique'] = seen[r['key']] == 1
    json.dump(rows, open(out, 'w'))
    return rows

if __name__ == '__main__':
    rows = scan(sys.argv[1], sys.argv[2])
    c = Counter((r['size'], r['fmt'], r['own'] and r['unique']) for r in rows)
    for k, v in sorted(c.items()): print(k, v)
