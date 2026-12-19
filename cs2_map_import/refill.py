"""Re-pack the map's texture chunks so each zlib stream fills its range exactly
(no zero bytes read after the stream end; stock chunks never have any).

Reads the texture keys from a build log, finds every chunk they touch, and for
chunks where the game would read bytes past the stream end, rewrites the
stream with ttpf_patch.fill_stream and sets the chunk word's padding to match.
Writes only inside ranges the build already wrote (its backups still restore
the stock bytes). The game must be closed.

usage: python refill.py <build log> [--dry]
"""
import re, struct, sys, os, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ttpf_patch
ROOT = 'C:/Users/USER/Downloads/GTA6.Xbox.v1.0.2.1-CYBERLEEK/data/ttdb/'

def main(log, dry):
    by_pool = {}
    for l in open(log):
        m = re.match(r'\s+texture\s+\d+: .*-> (\S+\.ttpf) ([0-9a-f]{16})', l)
        if m:
            by_pool.setdefault(m.group(1), set()).add(int(m.group(2), 16))
    fixed = total = 0
    for rel, keys in sorted(by_pool.items()):
        pool = ttpf_patch.Pool(ROOT + rel)
        chunks = set()
        for k in keys:
            d, lay = pool.layout(k)
            chunks |= {pool.chunks.index(c) for c in pool.chunks_for(d['base'], lay.size)}
        writes = []
        with open(pool.path, 'rb') as f:
            for ci in sorted(chunks):
                c = pool.chunks[ci]
                total += 1
                if c['codec'] != 8:
                    continue
                room = c['end'] - c['off']
                f.seek(c['off'])
                raw = f.read(room)
                dz = zlib.decompressobj()
                unpacked = dz.decompress(raw)
                stream = room - len(dz.unused_data)
                if c['packed'] - stream <= 0:
                    continue  # the game reads exactly the stream already
                if len(unpacked) != c['size']:
                    raise SystemExit(f'{rel} chunk {ci}: unpacked {len(unpacked)} != {c["size"]}')
                out = ttpf_patch.fill_stream(unpacked, room)
                pad = room - len(out)
                if pad > 0xFFF:
                    raise SystemExit(f'{rel} chunk {ci}: could not fill ({pad} left)')
                w = pool.words[ci]
                writes.append((c['off'], out + bytes(pad)))
                writes.append((24 + 8 * ci, struct.pack('<Q', (w & ~(0xFFF << 52)) | pad << 52)))
                fixed += 1
        print(f'{rel}: {len(writes) // 2} of {len(chunks)} chunks refilled')
        if writes and not dry:
            with open(pool.path, 'r+b') as f:
                for off, blob in writes:
                    f.seek(off)
                    f.write(blob)
    print(f'{fixed} of {total} chunks refilled' + (' (dry run, nothing written)' if dry else ''))

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
    else:
        main(sys.argv[1], '--dry' in sys.argv)
