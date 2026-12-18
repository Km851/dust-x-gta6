"""Minimal GTA VI clip dictionary (.#cd) reader, for feasibility only.

Input: the decompressed system section as written by `openrage extract` (raw, base 0x50000000).
Layout follows OpenRAGE's clip6.rs / clip.rs (GPL) as summarised in FINDINGS.md.
Decodes channel kinds 0-5, 7, 8; kind 10 (packed) is reported but not decoded.

usage: python gta_cd_decode.py file.#cd [--dump CLIPNAME]
"""
import struct, sys, math, collections

BASE = 0x50000000
TRACK_KIND = {0xF791A95F: 'boneTranslation', 0x98E1750C: 'boneRotation', 0x7AAA9F60: 'boneScale',
              0x2DEEFADD: 'genericControl', 0xF5C3A5B6: 'genericTranslation', 0x6DDEF121: 'cameraTranslation'}
KIND_NAMES = ['static_quat', 'static_vec3', 'static_float', 'raw_float', 'quant_float', 'indirect_quant',
              'linear(V)', 'cached_quat_a', 'cached_quat_b', 'chunk(RDR2)', 'packed']


def joaat(s):
    h = 0
    for c in s.lower().encode():
        h = (h + c) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    return (h + (h << 15)) & 0xFFFFFFFF


class R:
    def __init__(self, b): self.b = b
    def off(self, p): return p - BASE
    def u8(self, o): return self.b[o]
    def u16(self, o): return struct.unpack_from('<H', self.b, o)[0]
    def u32(self, o): return struct.unpack_from('<I', self.b, o)[0]
    def u64(self, o): return struct.unpack_from('<Q', self.b, o)[0]
    def f32(self, o): return struct.unpack_from('<f', self.b, o)[0]
    def cstr(self, p):
        o = self.off(p); e = self.b.index(b'\0', o); return self.b[o:e].decode('latin1')


def bits(data, bitpos, n):
    v = 0
    for i in range(n):
        byte = data[(bitpos + i) >> 3]
        v |= ((byte >> ((bitpos + i) & 7)) & 1) << i
    return v


def read_block(r, p, ntracks):
    o = r.off(p)
    hdr = dict(h0=r.u32(o), data_len=r.u32(o + 4), u08=r.u32(o + 8), frame_offset=r.u32(o + 0xC),
               end_off=r.u32(o + 0x10), u14=r.u16(o + 0x14), frames=r.u16(o + 0x16),
               frame_len=r.u16(o + 0x18), u1a=r.u16(o + 0x1A), u1c=r.u8(o + 0x1C), u1d=r.u8(o + 0x1D),
               nkinds=r.u8(o + 0x1E), u1f=r.u8(o + 0x1F))
    data = r.b[o + 0x20: o + 0x20 + hdr['data_len'] + 64]
    lst = hdr['frame_offset'] + hdr['frame_len'] * hdr['frames']
    nk = hdr['nkinds']
    counts = [struct.unpack_from('<H', data, lst + 2 * k)[0] for k in range(nk)]
    cur = lst + 2 * nk
    chans = []  # (kind, track, slot)
    for k in range(nk):
        n = counts[k]
        for i in range(n):
            raw = struct.unpack_from('<H', data, cur + 2 * i)[0]
            chans.append((k, raw >> 2, raw & 3))
        cur += 2 * n
        if n % 4: cur += (4 - n % 4) * 2
    # parameters + per-frame bits
    pc = 0; fb = 0
    vals = {}  # (track,slot) -> list per frame ; quat static etc
    F = hdr['frames']; FO = hdr['frame_offset']; FL = hdr['frame_len']
    cached = []
    unsupported = collections.Counter()
    for (k, t, s) in chans:
        if k == 0:
            x, y, z = struct.unpack_from('<3f', data, pc); pc += 12
            w = math.sqrt(max(0.0, 1 - (x * x + y * y + z * z)))
            for i, v in enumerate((x, y, z, w)): vals[(t, i)] = [v] * F
        elif k == 1:
            v3 = struct.unpack_from('<3f', data, pc); pc += 12
            for i, v in enumerate(v3): vals[(t, i)] = [v] * F
        elif k == 2:
            vals[(t, s)] = [struct.unpack_from('<f', data, pc)[0]] * F; pc += 4
        elif k == 3:
            vals[(t, s)] = [struct.unpack('<f', struct.pack('<I', bits(data, (FO + FL * f) * 8 + fb, 32)))[0] for f in range(F)]
            fb += 32
        elif k == 4:
            nb, q, ofs = struct.unpack_from('<Iff', data, pc); pc += 12; nb = min(nb, 32)
            vals[(t, s)] = [bits(data, (FO + FL * f) * 8 + fb, nb) * q + ofs for f in range(F)]
            fb += nb
        elif k == 5:
            fbits, vbits, nints, q, ofs = struct.unpack_from('<IIIff', data, pc); pc += 20
            fbits = min(fbits, 32); vbits = max(1, min(vbits, 32))
            n = min((nints * 32) // vbits, (1 << min(fbits, 20)) - 1)
            table = [bits(data, pc * 8 + i * vbits, vbits) * q + ofs for i in range(n)]
            pc += nints * 4
            idx = [bits(data, (FO + FL * f) * 8 + fb, fbits) for f in range(F)]
            vals[(t, s)] = [table[i] if i < n else 0.0 for i in idx]
            fb += fbits
        elif k in (7, 8):
            cached.append((t, s))
        elif k == 10:
            nints = struct.unpack_from('<I', data, pc)[0]
            pc += max(nints * 4, 16)
            unsupported['packed'] += 1
            vals[(t, s)] = None
        else:
            unsupported[k] += 1
    return hdr, counts, chans, vals, cached, unsupported, pc


def load(path):
    r = R(open(path, 'rb').read())
    name = r.cstr(r.u64(0x38))
    # anim dictionaries
    adp, adn = r.u64(0x70), r.u16(0x78)
    out = dict(name=name, anims=[], clips=[])
    for i in range(adn):
        e = r.off(adp) + 16 * i
        dp, dh = r.u64(e), r.u32(e + 8)
        if not dp:
            out['anims'].append(('external', hex(dh))); continue
        d = r.off(dp)
        bp, bn = r.u64(d + 0x48), r.u16(d + 0x50)
        for bi in range(bn):
            ep = r.u64(r.off(bp) + 8 * bi)
            while ep:
                eo = r.off(ep)
                ah, ap, ep = r.u32(eo), r.u64(eo + 8), r.u64(eo + 0x10)
                ao = r.off(ap)
                a = dict(hash=ah, frames=r.u16(ao + 0x24), fpb=r.u16(ao + 0x26), dur=r.f32(ao + 0x28),
                         flags=r.u32(ao + 0x20), path=r.cstr(r.u64(ao + 0x30)) if r.u64(ao + 0x30) else '',
                         blocks=[r.u64(r.off(r.u64(ao + 0x50)) + 8 * j) for j in range(r.u16(ao + 0x58))])
                tp, tn = r.u64(ao + 0x60), r.u16(ao + 0x68)
                a['tracks'] = [(r.u32(r.off(tp) + 12 * j), r.u32(r.off(tp) + 12 * j + 4), r.u32(r.off(tp) + 12 * j + 8)) for j in range(tn)]
                a['ptr'] = ap
                out['anims'].append(a)
    cbp, cbn = r.u64(0x48), r.u16(0x50)
    for bi in range(cbn):
        ep = r.u64(r.off(cbp) + 8 * bi)
        while ep:
            eo = r.off(ep)
            ch, cp, ep = r.u32(eo), r.u64(eo + 8), r.u64(eo + 0x10)
            co = r.off(cp)
            kind = r.u32(co + 0x20)
            np_ = r.u64(co + 0x28)
            cname = r.cstr(np_) if BASE <= np_ < BASE + len(r.b) else r.b[co + 0x28:co + 0x40].split(b'\0')[0].decode('latin1')
            parts = []
            for pi in range(r.u16(co + 0x70)):
                po = r.off(r.u64(co + 0x68)) + 0x18 * pi
                layers = []
                for li in range(r.u16(po + 8)):
                    lo = r.off(r.u64(po)) + 0x38 * li
                    layers.append(dict(anim=r.u64(lo), hash=r.u32(lo + 8), start=r.f32(lo + 0x28), end=r.f32(lo + 0x2C), rate=r.f32(lo + 0x30)))
                parts.append(dict(dur=r.f32(po + 0x10), layers=layers))
            out['clips'].append(dict(hash=ch, kind=kind, name=cname, parts=parts))
    return r, out


def main():
    path = sys.argv[1]
    r, d = load(path)
    print('dict', d['name'], 'clips', len(d['clips']), 'anims', len(d['anims']))
    kinds_total = collections.Counter(); tk = collections.Counter(); fmt = collections.Counter(); bones = set()
    for a in d['anims']:
        if isinstance(a, tuple): print('  external anim dict', a); continue
        fps = (a['frames'] - 1) / a['dur'] if a['dur'] else 0
        print(f"  anim {a['hash']:08x} frames={a['frames']} fpb={a['fpb']} dur={a['dur']:.4f}s fps={fps:.2f} blocks={len(a['blocks'])} tracks={len(a['tracks'])} flags={a['flags']:#x} path={a['path']}")
        for (bh, kh, fc) in a['tracks']:
            tk[TRACK_KIND.get(kh, f'{kh:08x}')] += 1; fmt[fc] += 1
            if kh in (0xF791A95F, 0x98E1750C): bones.add(bh)
        for bp in a['blocks']:
            hdr, counts, chans, vals, cached, uns, pc = read_block(r, bp, len(a['tracks']))
            for k, c in enumerate(counts): kinds_total[KIND_NAMES[k] if k < len(KIND_NAMES) else k] += c
            ok = pc == hdr['frame_offset']
            print(f"    block hdr {dict((k, (hex(v) if k == 'h0' else v)) for k, v in hdr.items())} params_end_ok={ok} unsupported={dict(uns)}")
    print('channel kinds used:', dict(kinds_total))
    print('track kinds:', dict(tk), 'format codes:', dict(fmt))
    print('distinct animated bone hashes:', len(bones))
    for c in d['clips']:
        print('  clip', c['name'], 'kind', c['kind'], [(round(p['dur'], 4), [(hex(l['anim']), round(l['start'], 4), round(l['end'], 4), l['rate']) for l in p['layers']]) for p in c['parts']])
    if '--bones' in sys.argv:
        for b in sorted(bones): print(f'    bone {b:08x}')


if __name__ == '__main__':
    main()
