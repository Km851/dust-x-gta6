"""Replace the pixels of textures already in a GTA VI texture pool, in place.

The game finds textures only by keys its pools already list, so new map
textures take over existing ones: same key, size, format and mip count; the
chunk(s) holding the texture are unpacked, the texture's bytes swapped,
packed again and written back into their own file range (nothing moves). The
original bytes of every range written are saved first, so `restore` undoes it.

usage: python ttpf_patch.py restore <backup.json>
"""
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gpu_tiles  # noqa: E402

ALIGN = 256


class Pool:
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            head = f.read(24)
            if head[:4] != b'RDS5':
                raise SystemExit('not an RDS5 pool')
            count = struct.unpack_from('<I', head, 4)[0]
            self.words = list(struct.unpack(f'<{count - 1}Q', f.read((count - 1) * 8)))
            e = (24 + (count - 1) * 8 + ALIGN - 1) // ALIGN * ALIGN
            f.seek(e)
            E = f.read(16)
            n = struct.unpack_from('<I', E, 8)[0]
            recs = f.read(n * 16)
            self.keys = list(struct.unpack(f'<{n}Q', f.read(n * 8)))
        self.recs = [struct.unpack_from('<4I', recs, i * 16) for i in range(n)]
        self.index = {k: i for i, k in enumerate(self.keys)}
        self.chunks = []
        for w, nxt in zip(self.words, self.words[1:]):
            off, codec, page, pad = (w & 0x3FFFFFF) * ALIGN, w >> 26 & 15, w >> 30 & 0x3FFFFF, w >> 52
            end = (nxt & 0x3FFFFFF) * ALIGN
            self.chunks.append(dict(addr=page * 4096, size=((nxt >> 30 & 0x3FFFFF) - page) * 4096,
                                    off=off, end=end, packed=end - off - pad, codec=codec))

    def describe(self, key):
        a, b, c, _ = self.recs[self.index[key]]
        return dict(width=(a & 0x3FFF) + 1, height=(a >> 14 & 0x3FFF) + 1, mips=(a >> 28) + (b & 7),
                    fmt=b >> 3 & 0x7F, depth=(b >> 10 & 0x7FF) + 1, dim=b >> 21 & 3, mode=b >> 23,
                    base=(c & 0x1FFFFF) * 4096)

    def layout(self, key):
        d = self.describe(key)
        if d['dim'] != 1 or d['depth'] != 1:
            raise SystemExit(f'{key:016x} is not a plain 2D texture')
        tile = 65536 if (d['mode'] >> 1 & 0xF) == 0 else 4096
        return d, gpu_tiles.Layout(d['width'], d['height'], d['mips'], d['fmt'], tile)

    def chunks_for(self, start, size):
        return [c for c in self.chunks if c['addr'] < start + size and c['addr'] + c['size'] > start]


    def allocation(self, key):
        """The texture's tiled bytes, as the game unpacks them."""
        d, lay = self.layout(key)
        cs = sorted(self.chunks_for(d['base'], lay.size), key=lambda c: c['addr'])
        virt = b''
        with open(self.path, 'rb') as f:
            for c in cs:
                if c['codec'] not in (0, 8):
                    raise SystemExit(f'{key:016x}: codec {c["codec"]} chunks are not read here')
                f.seek(c['off'])
                raw = f.read(c['packed'])
                virt += zlib.decompress(raw) if c['codec'] == 8 else raw
        return virt[d['base'] - cs[0]['addr']:][:lay.size]

    def image(self, key):
        """Level 0 as a Pillow image (BC1/BC3 only)."""
        import io
        from PIL import Image
        d, lay = self.layout(key)
        lv = lay.levels[0]
        blk = lay.untile(lv, self.allocation(key)[lv.offset:lv.offset + lv.region])
        four = {71: b'DXT1', 72: b'DXT1', 77: b'DXT5', 78: b'DXT5'}[d['fmt']]
        across, down = -(-d['width'] // 4), -(-d['height'] // 4)
        blk = blk[:across * down * (8 if four == b'DXT1' else 16)]
        hdr = struct.pack('<4s7I44x2I4s20xI16x', b'DDS ', 124, 0x1007, d['height'], d['width'], len(blk), 0, 1,
                          32, 4, four, 0x1000)
        return Image.open(io.BytesIO(hdr + blk))


def fill_stream(unpacked, room):
    """A zlib stream of `unpacked` that ends within 4 bytes of `room`.

    The chunk word can only mark up to 4095 bytes of a range as padding, so a
    much shorter stream than the old one would leave the game reading zero
    bytes after the stream's end (stock chunks never have any). Instead the
    stream itself is lengthened with empty stored deflate blocks (5 bytes
    each, no output), so the game reads exactly a valid stream."""
    c = zlib.compressobj(9, zlib.DEFLATED, 15)
    head = c.compress(unpacked) + c.flush(zlib.Z_SYNC_FLUSH)  # byte aligned, not final
    tail = b'\x01\x00\x00\xff\xff' + struct.pack('>I', zlib.adler32(unpacked))  # final empty block + checksum
    k = (room - len(head) - len(tail)) // 5
    if k < 0:
        return zlib.compress(unpacked, 9)
    out = head + b'\x00\x00\x00\xff\xff' * k + tail
    d = zlib.decompressobj()
    if d.decompress(out) != unpacked or not d.eof or d.unused_data:
        raise SystemExit('filled zlib stream does not read back')
    return out


def patch(path, replacements, backup_path):
    """replacements: {key: allocation bytes (the texture's whole tiled data)}.
    Writes in place; saves the original file ranges to backup_path (json)."""
    pool = Pool(path)
    edits = {}  # chunk index -> unpacked bytearray
    for key, data in replacements.items():
        d, lay = pool.layout(key)
        if len(data) != lay.size:
            raise SystemExit(f'{key:016x}: {len(data)} bytes, the texture takes {lay.size}')
        for c in pool.chunks_for(d['base'], lay.size):
            ci = pool.chunks.index(c)
            if c['codec'] not in (0, 8):
                raise SystemExit(f'{key:016x}: its chunk is packed with codec {c["codec"]} (BCPack), not zlib')
            if ci not in edits:
                with open(path, 'rb') as f:
                    f.seek(c['off'])
                    raw = f.read(c['packed'])
                edits[ci] = bytearray(zlib.decompress(raw) if c['codec'] == 8 else raw)
            lo = max(d['base'], c['addr'])
            hi = min(d['base'] + lay.size, c['addr'] + c['size'])
            edits[ci][lo - c['addr']:hi - c['addr']] = data[lo - d['base']:hi - d['base']]
    writes = []
    for ci, unpacked in edits.items():
        c = pool.chunks[ci]
        packed = zlib.compress(bytes(unpacked), 9) if c['codec'] == 8 else bytes(unpacked)
        room = c['end'] - c['off']
        if len(packed) > room:
            raise SystemExit(f'chunk at {c["off"]:#x}: packed {len(packed)} bytes, room {room}; nothing written')
        if c['codec'] == 8 and room - len(packed) > 255:
            packed = fill_stream(bytes(unpacked), room)
        writes.append((c['off'], packed + bytes(room - len(packed))))
        # the chunk's word says how much of its range is padding: the game (and Pool) read
        # range - padding bytes, so a longer stream than the old one needs a smaller number
        w = pool.words[ci]
        pad = min(room - len(packed), 0xFFF)
        writes.append((24 + 8 * ci, struct.pack('<Q', (w & ~(0xFFF << 52)) | pad << 52)))
    if os.path.exists(backup_path):
        raise SystemExit(f'{backup_path} exists: restore it first')
    with open(path, 'r+b') as f:
        ranges, old = [], bytearray()
        for off, blob in writes:
            f.seek(off)
            ranges.append((off, len(blob)))
            old += f.read(len(blob))
        with open(backup_path + '.bin', 'wb') as b:
            b.write(old)
        with open(backup_path, 'w') as b:
            json.dump(dict(path=path, ranges=ranges, data=os.path.basename(backup_path) + '.bin'), b)
        for off, blob in writes:
            f.seek(off)
            f.write(blob)
    return len(writes)


def restore(backup_path):
    b = json.load(open(backup_path))
    with open(b['path'], 'r+b') as f:
        if 'data' in b:  # binary copy beside the json
            old = open(os.path.join(os.path.dirname(backup_path), b['data']), 'rb').read()
            at = 0
            for off, n in b['ranges']:
                f.seek(off)
                f.write(old[at:at + n])
                at += n
        else:
            for off, hexdata in b['ranges']:
                f.seek(off)
                f.write(bytes.fromhex(hexdata))
    os.replace(backup_path, backup_path + '.restored')
    return len(b['ranges'])


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'restore':
        print(f'restored {restore(sys.argv[2])} range(s)')
    else:
        print(__doc__)
