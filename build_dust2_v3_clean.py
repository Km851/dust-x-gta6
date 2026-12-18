"""Clean, 100% Proven V1 Pipeline Builder (build_dust2_v3_clean.py)
Uses UNMODIFIED stream_prop.py --stock-typ (1 custom model ONLY -> 786 KB am_electronics.ztyp)
on a Strategy-A ground-leveled, spatially-sorted Wavefront OBJ (de_dust2_gta6_v3.obj).
Zero monkey-patching of drawable_write.py, zero +0xB0/+0xC8 hacks, zero chained map_types.add()!
"""
import collections
import math
import os
import struct
import subprocess
import sys

BASE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6"
IMP = os.path.join(BASE, "cs2_map_import")
SRC_OBJ = os.path.join(IMP, "de_dust2_embree.obj")
OUT_OBJ = os.path.join(IMP, "de_dust2_gta6_v3.obj")
DONOR_DR = os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr")
DONOR_TYP = os.path.join(IMP, "donor", "am_electronics.#typ")
STREAM_OUT = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"

sys.path.insert(0, IMP)
import map_types
import rsc8
import zdr

SCALE = 0.5
Z_LIFT = 4.80


def part1by2(n: int) -> int:
    n &= 0x3FF
    n = (n ^ (n << 16)) & 0x030000FF
    n = (n ^ (n << 8)) & 0x0300F00F
    n = (n ^ (n << 4)) & 0x030C30C3
    n = (n ^ (n << 2)) & 0x09249249
    return n


def morton3d(x: float, y: float, z: float) -> int:
    ix = max(0, min(1023, int((x + 64.0) * 4.0)))
    iy = max(0, min(1023, int((y + 72.0) * 4.0)))
    iz = max(0, min(1023, int((z + 4.0) * 8.0)))
    return part1by2(ix) | (part1by2(iy) << 1) | (part1by2(iz) << 2)


def write_clean_obj():
    vs = []
    raw_tris = []
    cur_mat = "default"
    with open(SRC_OBJ, "r", errors="ignore") as f:
        for line in f:
            if line.startswith("v "):
                a = line.split()
                vs.append((float(a[1]), float(a[2]), float(a[3])))
            elif line.startswith("usemtl "):
                cur_mat = line[7:].strip()
            elif line.startswith("f "):
                pts = line.split()[1:]
                idx = [int(p.split("/")[0]) - 1 for p in pts]
                for k in range(1, len(idx) - 1):
                    raw_tris.append((cur_mat, (idx[0], idx[k], idx[k + 1])))

    xs = [v[0] for v in vs]
    zs = [v[2] for v in vs]
    cx_raw = 0.5 * (min(xs) + max(xs))
    cz_raw = 0.5 * (min(zs) + max(zs))

    tvs_raw = [
        ((x - cx_raw) * SCALE, -(z - cz_raw) * SCALE, y * SCALE + Z_LIFT)
        for x, y, z in vs
    ]

    # Strategy A: Smooth lower-floor ground-leveling so Mid/CT/Lower B/Pit sit flush on ground
    gx_min, gy_min, gcell = -60.0, -70.0, 2.0
    gnx, gny = 60, 70
    min_floor = {}
    for _mat, (i0, i1, i2) in raw_tris:
        p0, p1, p2 = tvs_raw[i0], tvs_raw[i1], tvs_raw[i2]
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        wx, wy, wz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx, ny, nz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
        mag = math.sqrt(nx * nx + ny * ny + nz * nz)
        if mag > 1e-6 and (nz / mag) > 0.72:
            cx_t = (p0[0] + p1[0] + p2[0]) / 3.0
            cy_t = (p0[1] + p1[1] + p2[1]) / 3.0
            cz_t = (p0[2] + p1[2] + p2[2]) / 3.0
            if cz_t <= 9.2:
                ix = max(0, min(gnx - 1, int(math.floor((cx_t - gx_min) / gcell))))
                iy = max(0, min(gny - 1, int(math.floor((cy_t - gy_min) / gcell))))
                prev = min_floor.get((ix, iy))
                if prev is None or cz_t < prev:
                    min_floor[(ix, iy)] = cz_t

    raw_lift = {k: max(0.0, Z_LIFT - fz) for k, fz in min_floor.items()}
    lift_grid = dict(raw_lift)
    frontier = collections.deque(raw_lift.keys())
    while frontier:
        cx_i, cy_i = frontier.popleft()
        cur_v = lift_grid[(cx_i, cy_i)]
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                if ox == 0 and oy == 0:
                    continue
                nk = (cx_i + ox, cy_i + oy)
                if 0 <= nk[0] < gnx and 0 <= nk[1] < gny and nk not in lift_grid:
                    lift_grid[nk] = cur_v
                    frontier.append(nk)

    for _ in range(2):
        nxt = {}
        for ix in range(gnx):
            for iy in range(gny):
                acc, cnt = 0.0, 0
                for ox in (-1, 0, 1):
                    for oy in (-1, 0, 1):
                        v = lift_grid.get((ix + ox, iy + oy))
                        if v is not None:
                            acc += v
                            cnt += 1
                sm = (acc / cnt) if cnt > 0 else 0.0
                nxt[(ix, iy)] = max(raw_lift.get((ix, iy), 0.0), sm)
        lift_grid = nxt

    def sample_lift(vx: float, vy: float) -> float:
        fx = (vx - gx_min) / gcell - 0.5
        fy = (vy - gy_min) / gcell - 0.5
        ix0 = max(0, min(gnx - 1, int(math.floor(fx))))
        iy0 = max(0, min(gny - 1, int(math.floor(fy))))
        ix1 = min(gnx - 1, ix0 + 1)
        iy1 = min(gny - 1, iy0 + 1)
        tx = max(0.0, min(1.0, fx - ix0))
        ty = max(0.0, min(1.0, fy - iy0))
        v00 = lift_grid.get((ix0, iy0), 0.0)
        v10 = lift_grid.get((ix1, iy0), 0.0)
        v01 = lift_grid.get((ix0, iy1), 0.0)
        v11 = lift_grid.get((ix1, iy1), 0.0)
        return (v00 * (1 - tx) + v10 * tx) * (1 - ty) + (v01 * (1 - tx) + v11 * tx) * ty

    tvs = [(vx, vy, vz + sample_lift(vx, vy)) for vx, vy, vz in tvs_raw]

    # Classify & spatially sort triangles so stream_prop.py's STOCK index_buffer gets tight spatial clusters!
    faces = []
    for mat, (i0, i1, i2) in raw_tris:
        p0, p1, p2 = tvs[i0], tvs[i1], tvs[i2]
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        wx, wy, wz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx, ny, nz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
        mag = math.sqrt(nx * nx + ny * ny + nz * nz)
        if mag < 1e-6:
            continue
        nx, ny, nz = nx / mag, ny / mag, nz / mag
        cx = (p0[0] + p1[0] + p2[0]) / 3.0
        cy = (p0[1] + p1[1] + p2[1]) / 3.0
        cz = (p0[2] + p1[2] + p2[2]) / 3.0
        cz_orig = cz - Z_LIFT
        if mat == "de_dust2:material_4":
            bucket = "crate_wood" if cz < 7.8 else "roof_stone"
        elif mat != "de_dust2:material_0":
            bucket = "door_trim"
        elif nz > 0.72:
            if cz_orig < 0.8:
                bucket = "sand_floor"
            elif cz_orig < 4.5:
                bucket = "ramp_sand"
            else:
                bucket = "roof_stone"
        elif nz < -0.72:
            bucket = "ceiling_dark"
        else:
            bucket = "wall_base" if cz_orig < 2.2 else "wall_upper"
        gx = int(math.floor(cx / 12.0))
        gy = int(math.floor(cy / 12.0))
        key = (gy, gx if (gy % 2 == 0) else -gx, morton3d(cx, cy, cz))
        faces.append((key, bucket, (i0 + 1, i1 + 1, i2 + 1), (round(nx, 4), round(ny, 4), round(nz, 4))))

    faces.sort(key=lambda x: x[0])

    # Deduplicate normals
    nrm_map = {}
    nrms = []
    out_faces = []
    for _k, bucket, (a, b, c), n in faces:
        ni = nrm_map.get(n)
        if ni is None:
            ni = len(nrms) + 1
            nrm_map[n] = ni
            nrms.append(n)
        out_faces.append((bucket, a, b, c, ni))

    with open(OUT_OBJ, "w", encoding="utf-8") as f:
        f.write("# de_dust2_gta6_v3.obj — Strategy A leveled + spatially sorted for stock stream_prop.py\n")
        for x, y, z in tvs:
            f.write(f"v {x:.4f} {y:.4f} {z:.4f}\n")
        f.write("vt 0.5 0.5\n")
        for nx, ny, nz in nrms:
            f.write(f"vn {nx:.4f} {ny:.4f} {nz:.4f}\n")
        last_mat = None
        for bucket, a, b, c, ni in out_faces:
            if bucket != last_mat:
                f.write(f"usemtl {bucket}\n")
                last_mat = bucket
            f.write(f"f {a}/1/{ni} {b}/1/{ni} {c}/1/{ni}\n")

    xs2 = [v[0] for v in tvs]
    ys2 = [v[1] for v in tvs]
    zs2 = [v[2] for v in tvs]
    print(f"Wrote {OUT_OBJ} ({os.path.getsize(OUT_OBJ):,} B): verts={len(tvs)} tris={len(out_faces)}")
    return (min(xs2), min(ys2), min(zs2)), (max(xs2), max(ys2), max(zs2))


def main():
    # 1. Remove extra addon .zdr files so ONLY cs2_dust2_custom.zdr exists (exact proven V1 layout!)
    addon_dir = os.path.join(STREAM_OUT, "addon")
    for extra in ("cs2_dust2_dbl.zdr", "cs2_dust2_v1raw.zdr", "cs2_dust2_custom.ztyp"):
        ep = os.path.join(addon_dir, extra)
        if os.path.exists(ep):
            os.remove(ep)
            print("Removed extra stream file:", extra)

    lo, hi = write_clean_obj()

    # 2. Run 100% UNMODIFIED stream_prop.py --stock-typ (exact proven V1 pipeline!)
    palette_args = [
        "sand_floor=1,4",
        "ramp_sand=2,3",
        "wall_base=2,3",
        "wall_upper=2,4",
        "roof_stone=1,1",
        "ceiling_dark=0,3",
        "crate_wood=2,0",
        "door_trim=3,0",
    ]
    cmd = [
        sys.executable, "-I", os.path.join(IMP, "stream_prop.py"),
        "--obj", OUT_OBJ,
        "--name", "cs2_dust2_custom",
        "--out", STREAM_OUT,
        "--donor-dr", DONOR_DR,
        "--donor-typ", DONOR_TYP,
        "--lod-dist", "250,450,700,9998",
        "--stock-typ",
        "--palette", *palette_args,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    print("stream_prop.py rc:", r.returncode)
    if r.stdout:
        print(r.stdout.strip())
    if r.stderr:
        print("STDERR:", r.stderr.strip())
    if r.returncode != 0:
        sys.exit(r.returncode)

    # 3. Patch ONLY cs2_dust2_custom's archetype bounds in am_electronics.ztyp (exact V1 build_dust2_stock_typ.py!)
    ztyp_path = os.path.join(STREAM_OUT, "am_electronics.ztyp")
    raw = open(ztyp_path, "rb").read()
    magic, ver, sys_flags, gfx_flags = struct.unpack_from("<4I", raw, 0)
    sys_size = sys_flags & rsc8.SYSTEM_SIZE_MASK
    assert magic == rsc8.MAGIC
    m = map_types.Meta(bytearray(raw[16 : 16 + sys_size]))
    _, ptrs = map_types._archetypes(m)
    p = map_types._find(m, ptrs, "cs2_dust2_custom")
    assert p is not None
    at = m.where(p)
    _, fields = m.structs[map_types.meta_hash("CBaseArchetypeDef")]

    bb_min = (lo[0] - 2.0, lo[1] - 2.0, lo[2] - 2.0)
    bb_max = (hi[0] + 2.0, hi[1] + 2.0, hi[2] + 2.0)
    bs_c = tuple(0.5 * (bb_min[k] + bb_max[k]) for k in range(3))
    bs_r = max(math.dist(pt, bs_c) for pt in (bb_min, bb_max))

    struct.pack_into("<3f", m.s, at + fields[map_types.meta_hash("bbMin")][0], *bb_min)
    struct.pack_into("<3f", m.s, at + fields[map_types.meta_hash("bbMax")][0], *bb_max)
    struct.pack_into("<3f", m.s, at + fields[map_types.meta_hash("bsCentre")][0], *bs_c)
    struct.pack_into("<f", m.s, at + fields[map_types.meta_hash("bsRadius")][0], bs_r)
    struct.pack_into("<f", m.s, at + fields[map_types.meta_hash("lodDist")][0], 600.0)
    struct.pack_into("<f", m.s, at + fields[map_types.meta_hash("hdTextureDist")][0], 300.0)

    patched = rsc8.resource(bytes(m.s), raw[16 + sys_size :], sys_flags, gfx_flags)
    with open(ztyp_path, "wb") as f:
        f.write(patched)

    # 4. Verify both files!
    zd = open(os.path.join(addon_dir, "cs2_dust2_custom.zdr"), "rb").read()
    _, _, sf2, gf2 = struct.unpack_from("<4I", zd, 0)
    dr = zdr.Drawable(zdr.Resource(zd[16:], sf2 & rsc8.SYSTEM_SIZE_MASK))
    g0 = dr.lods[0][0].geometries[0]
    d8, d12 = struct.unpack_from("<2I", dr.r.sys, g0.desc + 8)
    print(f"\n[VERIFY] am_electronics.ztyp: {len(patched):,} B (archetypes={len(ptrs)})")
    print(
        f"[VERIFY] cs2_dust2_custom.zdr: {len(zd):,} B (gfx={gf2 & rsc8.GRAPHICS_SIZE_MASK:,} B) | "
        f"verts={g0.vertices} tris={d8>>16} nc={d8&0xFFFF} refs={d12>>8} ib_cnt={g0.ib.count} rad={dr.radius:.2f}m"
    )


if __name__ == "__main__":
    main()
