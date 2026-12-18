"""Real de_dust2 for GTA VI, with triangle-perfect collision.

1. Reads CS2's de_dust2 mesh (cs2_map_import/de_dust2_embree.obj) and applies
   ONLY a rigid transform: CS units -> metres (x0.5, 1 unit = 1 inch at the
   export's scale), Y-up -> Z-up, centred, lowest floor at z = 0. No levelling,
   no edits: every floor, ramp, step, crate and wall stays where CS2 has it.
2. Writes the visual model with stream_prop.py (drawable cs2_dust2_custom.zdr
   + the archetype in am_electronics.ztyp), double-sided so walls never
   vanish behind the third-person camera.
3. Gives the drawable a real GTA VI triangle-mesh collision (bn6_write.py)
   built from the same triangles: peds, bikes and bullets hit exactly what
   you see.
4. Fixes the archetype copied from the donor camera prop: its own physics
   (physicsDictionary = itself, so the new collision is used), the map's
   bounding box and sphere, and long LOD distances.
"""
import math
import os
import struct
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
IMP = os.path.join(BASE, 'cs2_map_import')
SRC_OBJ = os.path.join(IMP, 'de_dust2_embree.obj')
VIS_OBJ = os.path.join(IMP, 'de_dust2_real_visual.obj')
COL_OBJ = os.path.join(IMP, 'de_dust2_real_collision.obj')
DONOR_DR = os.path.join(IMP, 'donor', 'Prop_Am_Camera_Action_01a.#dr')
DONOR_TYP = os.path.join(IMP, 'donor', 'am_electronics.#typ')
STREAM_OUT = os.path.join(os.path.dirname(BASE), '10_Vodka', 'mods', 'stream')
NAME = 'cs2_dust2_custom'

sys.path.insert(0, IMP)
import bn6_write  # noqa: E402
import map_types  # noqa: E402
import rsc8  # noqa: E402
from rhash import joaat  # noqa: E402

SCALE = 0.5


def load_source():
    vs, tris = [], []
    cur = 'default'
    for line in open(SRC_OBJ, errors='ignore'):
        if line.startswith('v '):
            a = line.split()
            vs.append((float(a[1]), float(a[2]), float(a[3])))
        elif line.startswith('usemtl '):
            cur = line[7:].strip()
        elif line.startswith('f '):
            idx = [int(p.split('/')[0]) - 1 for p in line.split()[1:]]
            for k in range(1, len(idx) - 1):
                tris.append((cur, (idx[0], idx[k], idx[k + 1])))
    xs, ys, zs = [v[0] for v in vs], [v[1] for v in vs], [v[2] for v in vs]
    cx, cz, ymin = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2, min(ys)
    # (x, y_up, z) -> (x, -z, y_up): a proper rotation (det +1), winding kept
    pos = [((x - cx) * SCALE, -(z - cz) * SCALE, (y - ymin) * SCALE) for x, y, z in vs]
    return pos, tris


def normal(p0, p1, p2):
    u = [p1[k] - p0[k] for k in range(3)]
    w = [p2[k] - p0[k] for k in range(3)]
    n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
    m = math.sqrt(sum(x * x for x in n))
    return None if m < 1e-9 else tuple(x / m for x in n)


def bucket(mat, n, cz):
    if mat == 'de_dust2:material_4':
        return 'crate_wood' if cz < 7.8 else 'roof_stone'
    if mat != 'de_dust2:material_0':
        return 'door_trim'
    if n[2] > 0.72:
        return 'sand_floor' if cz < 5.6 else ('ramp_sand' if cz < 9.3 else 'roof_stone')
    if n[2] < -0.72:
        return 'ceiling_dark'
    return 'wall_base' if cz < 7.0 else 'wall_upper'


def write_objs(pos, tris):
    faces = []
    for mat, (a, b, c) in tris:
        n = normal(pos[a], pos[b], pos[c])
        if n is None:
            continue
        cen = [(pos[a][k] + pos[b][k] + pos[c][k]) / 3 for k in range(3)]
        key = (int(math.floor(cen[1] / 8)), int(math.floor(cen[0] / 8)), cen[2])
        faces.append((key, bucket(mat, n, cen[2]), (a, b, c), n))
    faces.sort(key=lambda f: f[0])
    norms, nidx = [], {}

    def ni(n):
        n = tuple(round(x, 4) for x in n)
        if n not in nidx:
            nidx[n] = len(norms) + 1
            norms.append(n)
        return nidx[n]

    lines = []
    last = None
    for _, bk, (a, b, c), n in faces:
        if bk != last:
            lines.append(f'usemtl {bk}')
            last = bk
        f, r = ni(n), ni(tuple(-x for x in n))
        lines.append(f'f {a+1}/1/{f} {b+1}/1/{f} {c+1}/1/{f}')
        lines.append(f'f {a+1}/1/{r} {c+1}/1/{r} {b+1}/1/{r}')  # back face
    with open(VIS_OBJ, 'w') as fh:
        fh.write('# real de_dust2, rigid transform only, double-sided\n')
        fh.writelines(f'v {x:.4f} {y:.4f} {z:.4f}\n' for x, y, z in pos)
        fh.write('vt 0.5 0.5\n')
        fh.writelines(f'vn {x} {y} {z}\n' for x, y, z in norms)
        fh.write('\n'.join(lines) + '\n')
    with open(COL_OBJ, 'w') as fh:
        fh.write('# real de_dust2 collision, same space as the visual model\n')
        fh.writelines(f'v {x:.4f} {y:.4f} {z:.4f}\n' for x, y, z in pos)
        fh.writelines(f'f {a+1} {b+1} {c+1}\n' for _, _, (a, b, c), _ in faces)
    return [f[2] for f in faces]


def run_stream_prop():
    addon = os.path.join(STREAM_OUT, 'addon')
    for extra in ('cs2_dust2_dbl.zdr', 'cs2_dust2_v1raw.zdr', f'{NAME}.ztyp'):
        p = os.path.join(addon, extra)
        if os.path.exists(p):
            os.remove(p)
    palette = ['sand_floor=1,4', 'ramp_sand=2,3', 'wall_base=2,3', 'wall_upper=2,4',
               'roof_stone=1,1', 'ceiling_dark=0,3', 'crate_wood=2,0', 'door_trim=3,0']
    cmd = [sys.executable, '-I', os.path.join(IMP, 'stream_prop.py'), '--obj', VIS_OBJ, '--name', NAME,
           '--out', STREAM_OUT, '--donor-dr', DONOR_DR, '--donor-typ', DONOR_TYP,
           '--lod-dist', '300,500,800,9998', '--stock-typ', '--palette', *palette]
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode:
        print(r.stderr.strip())
        sys.exit(f'stream_prop.py failed ({r.returncode})')


def patch_archetype(lo, hi):
    path = os.path.join(STREAM_OUT, 'am_electronics.ztyp')
    raw = open(path, 'rb').read()
    _, _, sf, gf = struct.unpack_from('<4I', raw, 0)
    ss = sf & rsc8.SYSTEM_SIZE_MASK
    m = map_types.Meta(bytearray(raw[16:16 + ss]))
    _, ptrs = map_types._archetypes(m)
    at = m.where(map_types._find(m, ptrs, NAME))
    _, fields = m.structs[map_types.meta_hash('CBaseArchetypeDef')]
    F = lambda name: at + fields[map_types.meta_hash(name)][0]  # noqa: E731
    bmin = [lo[k] - 1 for k in range(3)]
    bmax = [hi[k] + 1 for k in range(3)]
    c = [(bmin[k] + bmax[k]) / 2 for k in range(3)]
    r = math.dist(bmin, c)
    struct.pack_into('<3f', m.s, F('bbMin'), *bmin)
    struct.pack_into('<3f', m.s, F('bbMax'), *bmax)
    struct.pack_into('<3f', m.s, F('bsCentre'), *c)
    struct.pack_into('<f', m.s, F('bsRadius'), r)
    struct.pack_into('<f', m.s, F('lodDist'), 1000.0)
    struct.pack_into('<f', m.s, F('hdTextureDist'), 400.0)
    old = struct.unpack_from('<I', m.s, F('physicsDictionary'))[0]
    struct.pack_into('<I', m.s, F('physicsDictionary'), joaat(NAME))
    open(path, 'wb').write(rsc8.resource(bytes(m.s), raw[16 + ss:], sf, gf))
    print(f'archetype: box {[round(x,1) for x in bmin]}..{[round(x,1) for x in bmax]} r={r:.1f} '
          f'lod=1000 physicsDictionary {old:08X} -> {joaat(NAME):08X}')


def main():
    pos, tris = load_source()
    col_tris = write_objs(pos, tris)
    print(f'source: {len(pos)} vertices, {len(tris)} triangles; '
          f'size {max(p[0] for p in pos)-min(p[0] for p in pos):.1f} x {max(p[1] for p in pos)-min(p[1] for p in pos):.1f} '
          f'x {max(p[2] for p in pos):.1f} m')
    run_stream_prop()
    zpath = os.path.join(STREAM_OUT, 'addon', f'{NAME}.zdr')
    data, g = bn6_write.patch_zdr(open(zpath, 'rb').read(), pos, col_tris)
    open(zpath, 'wb').write(data)
    print(f'collision: {len(g.verts)} vertices, {len(g.polys)} triangles, {len(g.nodes)} BVH nodes; '
          f'zdr {len(data):,} bytes')
    patch_archetype(g.lo, g.hi)


if __name__ == '__main__':
    main()
