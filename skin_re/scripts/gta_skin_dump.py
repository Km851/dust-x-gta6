"""Dump a GTA VI skinned model (.#dd drawable dictionary / .#ft fragment) as OpenRAGE extracts it:
dictionary, drawables, skeleton (if any), models' bone-hash lists, vertex formats, skin data stats.
usage: python gta_skin_dump.py <file> <sys_size> [--bones out.json]"""
import sys, struct, json
sys.path.insert(0, r'C:/Users/USER/Downloads/GTA6_Ports/cs2_x_gta6/cs2_map_import')
import zdr
from zdr import u16, u32, u64, f32

def joaat(s):
    h = 0
    for ch in s.lower().encode():
        h = (h + ch) & 0xFFFFFFFF; h = (h + (h << 10)) & 0xFFFFFFFF; h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF; h ^= h >> 11; h = (h + (h << 15)) & 0xFFFFFFFF
    return h

def skeleton(r, drawable):
    at = r.sp(drawable + 24)
    if at is None: return None
    n = u16(r.sys, at + 108); lst = r.sp(at + 40)
    if lst is None or not (1 <= n <= 4096): return {'at': at, 'count': n, 'bones': []}
    bones = []
    for i in range(n):
        b = lst + i * 80
        q = struct.unpack_from('<4f', r.sys, b); t = struct.unpack_from('<3f', r.sys, b + 16)
        sc = struct.unpack_from('<3f', r.sys, b + 32)
        bones.append(dict(i=i, name=r.name(b + 48), hash=u32(r.sys, b + 28), sib=struct.unpack_from('<h', r.sys, b + 68)[0],
                          parent=struct.unpack_from('<h', r.sys, b + 70)[0], index=u16(r.sys, b + 72), tag=u16(r.sys, b + 74),
                          rot=q, pos=t, scale=sc, flags=u32(r.sys, b + 76), w28=u32(r.sys, b + 28)))
    hdr = r.sys[at:at + 112]
    return {'at': at, 'count': n, 'bones': bones, 'header': hdr.hex()}

def vtx_slots(r, g):
    out = []
    for s, off, size, enc in g.slots:
        out.append((s, off, size, enc))
    return out

def dump_drawable(r, at, label, out):
    d = zdr.Drawable(r, at)
    sk = skeleton(r, at)
    info = dict(label=label, name=d.name, at=at, bmin=d.bmin, bmax=d.bmax, shaders=[hex(x) for x in d.shader_names],
                skeleton=None if sk is None else dict(count=sk['count'], at=sk['at']), lods=[])
    print(f'-- drawable {label} {d.name!r} at {at:#x} bounds {tuple(round(v,3) for v in d.bmin)}..{tuple(round(v,3) for v in d.bmax)}')
    print(f'   skeleton ptr(+24): {"none" if sk is None else str(sk["count"])+" bones"}  shaders {info["shaders"]}')
    for li, lod in enumerate(d.lods):
        if lod is None: continue
        for mi, m in enumerate(lod):
            hl = r.sp(m.at + 40)
            hashes = [u32(r.sys, hl + i * 4) for i in range(m.bones)] if hl is not None else []
            print(f'   lod{li} model{mi}: geoms {len(m.geometries)} bones-used(+20) {m.bones} hashlist(+40) {"yes" if hashes else "no"}  model+18={u16(r.sys,m.at+18)} +22={u16(r.sys,m.at+22)}')
            for gi, g in enumerate(m.geometries):
                print(f'     geom{gi}: verts {g.vertices} vb count {g.vb.count} stride {g.vb.stride} ib count {g.ib.count} stride {g.ib.stride}')
                print(f'       slots (slot, off, size, enc): {vtx_slots(r, g)}  fmt flags {g.flags:#x}')
            info['lods'].append(dict(lod=li, model=mi, bones=m.bones, hashes=hashes,
                                     geoms=[dict(verts=g.vertices, slots=vtx_slots(r, g), fmt=g.format, vb_at=g.vb_at, data=g.vb.data, stride=g.vb.stride, count=g.vb.count) for g in m.geometries]))
    out.append((info, sk))

def main():
    path, ss = sys.argv[1], int(sys.argv[2])
    data = open(path, 'rb').read()
    r = zdr.Resource(data, ss)
    out = []
    # root kind: dictionary has drawable pointer list at 48
    p48 = r.sp(48); p24 = r.sp(24); p16 = r.sp(16)
    if p48 is not None and u16(r.sys, 56):
        n = u16(r.sys, 56); hl = r.sp(32)
        print(f'drawable dictionary: {n} drawables, counts 40:{u16(r.sys,40)} 42:{u16(r.sys,42)} 56:{n} 58:{u16(r.sys,58)}')
        for i in range(n):
            h = u32(r.sys, hl + i * 4) if hl is not None else 0
            dump_drawable(r, r.sp(p48 + i * 8), f'#{i} hash {h:#010x}', out)
    elif p24 is not None:
        print('fragment; drawable at', hex(p24), 'name', r.name(168))
        dump_drawable(r, p24, 'frag drawable', out)
    else:
        dump_drawable(r, 0, 'root', out)
    if '--bones' in sys.argv:
        dst = sys.argv[sys.argv.index('--bones') + 1]
        json.dump([{'info': i, 'skeleton': s} for i, s in out], open(dst, 'w'), indent=1, default=lambda o: o.hex() if isinstance(o, (bytes, bytearray)) else str(o))
    return out

if __name__ == '__main__':
    main()
