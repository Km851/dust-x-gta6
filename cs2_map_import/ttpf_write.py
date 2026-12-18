"""Add textures to a GTA VI texture pool (data/ttdb/**/*.ttpf, magic RDS5).

GTA VI models find every texture by a 64-bit key in these pools (see
docs in OpenRAGE crates/rage-formats/src/ttpf and ttpf-studio FORMATS.md):

- RDS5, word count (chunk words + 1), virtual size | 22 << 56, u32 (kept), 0
- from 24: per chunk a u64: file offset / 256 (26 bits), codec (4; 8 = zlib),
  virtual page (22), padding bytes at the end of its file range (12); a last
  word marks the end of the file and of the virtual space. A chunk spans the
  virtual space up to the next one.
- next multiple of 256: ETPF, 634, texture count, record bytes; 16-byte
  records, 64-bit keys (ascending), 24 bytes per texture (unknown, maybe a
  hash: written as sha256 of the data), then the rest of the record bytes.
- the chunks: zlib streams, each at a multiple of 256.

Existing textures and their data are kept; new ones get one chunk each at
the end of the virtual space, laid out in 4 KiB GPU tiles (mode 2).
"""
import hashlib
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rhash import mm3_64  # noqa: E402

ALIGN = 256


def read(data):
    if data[:4] != b'RDS5':
        raise SystemExit('not an RDS5 texture pool')
    count, size_word = struct.unpack_from('<IQ', data, 4)
    unk16 = struct.unpack_from('<I', data, 16)[0]
    words = struct.unpack_from(f'<{count - 1}Q', data, 24)
    vsize = size_word & 0x00FFFFFFFFFFFFFF
    chunks = []
    for w, nxt in zip(words, words[1:]):
        off, codec, page, pad = (w & 0x3FFFFFF) * ALIGN, w >> 26 & 15, w >> 30 & 0x3FFFFF, w >> 52
        end = (nxt & 0x3FFFFFF) * ALIGN
        chunks.append(dict(page=page, codec=codec, stream=data[off:end - pad]))
    e = (24 + (count - 1) * 8 + ALIGN - 1) // ALIGN * ALIGN
    if data[e:e + 4] != b'ETPF' or struct.unpack_from('<I', data, e + 4)[0] != 634:
        raise SystemExit('unknown texture list')
    n, rec_bytes = struct.unpack_from('<II', data, e + 8)
    recs = [data[e + 16 + i * 16:e + 32 + i * 16] for i in range(n)]
    k0 = e + 16 + n * 16
    keys = list(struct.unpack_from(f'<{n}Q', data, k0))
    x0 = k0 + n * 8
    extra = [data[x0 + i * 24:x0 + i * 24 + 24] for i in range(n)]
    rest = data[x0 + n * 24:x0 + n * 24 + (rec_bytes - n * 16)]
    return dict(unk16=unk16, vsize=vsize, chunks=chunks, recs=recs, keys=keys, extra=extra, rest=rest)


def record(t, page):
    """The 16-byte descriptor of a td_write.Texture at virtual page `page`."""
    if t.mips > 15:
        raise SystemExit('too many mip levels')
    a = (t.width - 1) | (t.height - 1) << 14 | t.mips << 28
    b = t.fmt << 3 | 0 << 10 | 1 << 21 | 2 << 23  # one slice, 2D, 4 KiB tiles
    return struct.pack('<4I', a, b, page, 0)


def add(pool_bytes, textures):
    """The pool with these td_write.Texture objects added (keyed by name)."""
    p = read(pool_bytes)
    old_keys = set(p['keys'])
    new = sorted(textures, key=lambda t: mm3_64(t.name))
    if min(mm3_64(t.name) for t in new) <= max(p['keys']):
        raise SystemExit('a new key sorts before an existing one: pick other names')
    page = -(-p['vsize'] // 4096)
    vsize_pages = page
    for t in new:
        if mm3_64(t.name) in old_keys:
            raise SystemExit(f'{t.name} is already in the pool')
        p['recs'].append(record(t, page))
        p['keys'].append(mm3_64(t.name))
        p['extra'].append(hashlib.sha256(t.data).digest()[:24])
        p['chunks'].append(dict(page=page, codec=8, stream=zlib.compress(t.data, 6)))
        page += len(t.data) // 4096
        if len(t.data) % 4096:
            raise SystemExit('texture data is not whole pages')
    vsize = page * 4096
    if vsize_pages * 4096 > p['vsize']:  # a gap before the first new chunk: the last old one covers it
        pass
    n = len(p['recs'])
    nwords = len(p['chunks']) + 1
    etpf = (24 + nwords * 8 + ALIGN - 1) // ALIGN * ALIGN
    rec_bytes = n * 16 + len(p['rest'])
    body = b'ETPF' + struct.pack('<III', 634, n, rec_bytes) + b''.join(p['recs']) + \
        struct.pack(f'<{n}Q', *p['keys']) + b''.join(p['extra']) + p['rest']
    off = (etpf + len(body) + ALIGN - 1) // ALIGN * ALIGN
    off = max(off, 4352 if len(p['chunks']) else off)
    words, blobs = [], []
    for c in p['chunks']:
        rng = -(-len(c['stream']) // ALIGN) * ALIGN
        pad = rng - len(c['stream'])
        words.append((off // ALIGN) | c['codec'] << 26 | c['page'] << 30 | pad << 52)
        blobs.append((off, c['stream'] + bytes(pad)))
        off += rng
    words.append((off // ALIGN) | (vsize // 4096) << 30)
    out = bytearray(off)
    struct.pack_into('<4sIQII', out, 0, b'RDS5', nwords + 1, vsize | 22 << 56, p['unk16'], 0)
    struct.pack_into(f'<{nwords}Q', out, 24, *words)
    out[etpf:etpf + len(body)] = body
    for o, b in blobs:
        out[o:o + len(b)] = b
    return bytes(out)
