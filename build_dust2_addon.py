"""Analyze de_dust2_embree.obj geometry, build a clean +Z-up scaled/split OBJ,
compile cs2_dust2_custom.{zdr,ztyp} into 10_Vodka/mods/stream/addon/,
and patch CBaseArchetypeDef bounds + LOD distances so the huge map doesn't cull.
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
OUT_OBJ = os.path.join(IMP, "de_dust2_gta6.obj")
DONOR_DR = os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr")
DONOR_TYP = os.path.join(IMP, "donor", "am_electronics.#typ")
STREAM_OUT = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"

sys.path.insert(0, IMP)
import map_types
import rsc8

# Scale factor: 0.5 turns raw 3.2-unit crates into ~1.6m, 6.4-unit walls into ~3.2m,
# full arena from 224x265.6 units into ~112m x 132.8m.
SCALE = 0.5

def main():
    vs = []
    tris = []  # (mat, (i0, i1, i2))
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
                    tris.append((cur_mat, (idx[0], idx[k], idx[k + 1])))

    # Analyze original Y-up horizontal floor levels (weighted by area)
    floor_area = collections.Counter()
    for mat, (i0, i1, i2) in tris:
        p0, p1, p2 = vs[i0], vs[i1], vs[i2]
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        wx, wy, wz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx, ny, nz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
        mag = math.sqrt(nx * nx + ny * ny + nz * nz)
        if mag < 1e-6:
            continue
        if ny / mag > 0.85:  # up-facing horizontal floor
            y_avg = round((p0[1] + p1[1] + p2[1]) / 3.0, 1)
            floor_area[y_avg] += 0.5 * mag

    print("Top up-facing horizontal floor heights (raw Y, area):")
    for y, area in floor_area.most_common(12):
        print(f"  Y={y:6.1f}  area={area:10.1f}")

    # Pick dominant base floor Y = 0.0 (let's confirm) and center XY around Mid/map center
    xs = [v[0] for v in vs]
    zs = [v[2] for v in vs]
    cx_raw = 0.5 * (min(xs) + max(xs))  # -16.0
    cz_raw = 0.5 * (min(zs) + max(zs))  # -56.0
    base_y_raw = 0.0

    # Transform: Y-up (X, Y, Z) -> GTA VI +Z-up (X', Y', Z')
    # Right-handed rotation +90 deg around X:
    #   x' = (x - cx_raw) * SCALE
    #   y' = -(z - cz_raw) * SCALE   (or +(z - cz_raw), let's keep right-handed: (x, y, z) -> (x, -z, y) has det = +1!)
    #   z' = (y - base_y_raw) * SCALE
    tvs = []
    for x, y, z in vs:
        tvs.append((
            (x - cx_raw) * SCALE,
            -(z - cz_raw) * SCALE,
            (y - base_y_raw) * SCALE,
        ))

    txs = [v[0] for v in tvs]
    tys = [v[1] for v in tvs]
    tzs = [v[2] for v in tvs]
    print(f"\nTransformed (+Z-up, scale={SCALE}):")
    print(f"  X=[{min(txs):.2f}, {max(txs):.2f}]  span={max(txs)-min(txs):.2f}m")
    print(f"  Y=[{min(tys):.2f}, {max(tys):.2f}]  span={max(tys)-min(tys):.2f}m")
    print(f"  Z=[{min(tzs):.2f}, {max(tzs):.2f}]  span={max(tzs)-min(tzs):.2f}m")

    # Check open ground spots near center & corners (to pick safe flat spawn coords)
    def nearest_floor_z(wx, wy, rad=4.0):
        hits = []
        for mat, (i0, i1, i2) in tris:
            p0, p1, p2 = tvs[i0], tvs[i1], tvs[i2]
            cx = (p0[0] + p1[0] + p2[0]) / 3.0
            cy = (p0[1] + p1[1] + p2[1]) / 3.0
            cz = (p0[2] + p1[2] + p2[2]) / 3.0
            if (cx - wx) ** 2 + (cy - wy) ** 2 > rad * rad:
                continue
            ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            vx2, vy2, vz2 = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            nz = ux * vy2 - uy * vx2
            mag = math.sqrt((uy * vz2 - uz * vy2) ** 2 + (uz * vx2 - ux * vz2) ** 2 + nz * nz)
            if mag > 1e-6 and nz / mag > 0.8:
                hits.append(cz)
        return sorted(hits)

    print("\nProbe transformed floor Z on a coarse grid (for T-spawn/Mid/CT-spawn):")
    for wy in range(-60, 65, 20):
        row = []
        for wx in range(-50, 55, 20):
            hs = nearest_floor_z(wx, wy, 5.0)
            row.append(f"{hs[0]:5.1f}" if hs else "  ---")
        print(f"  Y={wy:4d}: " + " ".join(row))

    # Split faces cleanly into readable Dust 2 palette materials so it looks awesome!
    # We'll inspect exact vertex normals and output clean OBJ with vn + vt + f v/vt/vn
    # Note: Keep original winding so normals point outward (det = +1).
    grouped = collections.defaultdict(list)
    skipped = 0
    for mat, (i0, i1, i2) in tris:
        p0, p1, p2 = tvs[i0], tvs[i1], tvs[i2]
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        wx, wy, wz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx, ny, nz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
        mag = math.sqrt(nx * nx + ny * ny + nz * nz)
        if mag < 1e-6:
            skipped += 1
            continue
        nx, ny, nz = nx / mag, ny / mag, nz / mag
        cz = (p0[2] + p1[2] + p2[2]) / 3.0

        # Choose material bucket based on original material + normal + height
        if mat == "de_dust2:material_4":
            bucket = "crate_wood"
        elif mat != "de_dust2:material_0":
            bucket = "door_trim"
        elif nz > 0.72:
            if cz < 0.8:
                bucket = "sand_floor"
            elif cz < 4.5:
                bucket = "ramp_sand"
            else:
                bucket = "roof_stone"
        elif nz < -0.72:
            bucket = "ceiling_dark"
        else:
            # Vertical walls: give subtle warm sandstone vs trim variation by height
            if cz < 1.8:
                bucket = "wall_base"
            else:
                bucket = "wall_upper"
        grouped[bucket].append(((i0, i1, i2), (nx, ny, nz)))

    print(f"\nMaterial buckets (skipped degenerate={skipped}):")
    for k, items in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
        print(f"  {k:16s}: {len(items)} tris")

    # Write clean OBJ with per-face normals and dummy UVs (stream_prop --palette overrides UV per material)
    with open(OUT_OBJ, "w") as out:
        out.write("# de_dust2 transformed for GTA VI (+Z up, 0.5x scale, base floor Z=0)\n")
        for x, y, z in tvs:
            out.write(f"v {x:.4f} {y:.4f} {z:.4f}\n")
        out.write("vt 0.5 0.5\n")
        vn_list = []
        vn_map = {}
        face_lines = []
        for mat_name in sorted(grouped.keys()):
            face_lines.append(f"usemtl {mat_name}")
            for (i0, i1, i2), nrm in grouped[mat_name]:
                key = (round(nrm[0], 4), round(nrm[1], 4), round(nrm[2], 4))
                ni = vn_map.get(key)
                if ni is None:
                    vn_list.append(key)
                    ni = len(vn_list)
                    vn_map[key] = ni
                face_lines.append(f"f {i0+1}/1/{ni} {i1+1}/1/{ni} {i2+1}/1/{ni}")
        for nx, ny, nz in vn_list:
            out.write(f"vn {nx:.4f} {ny:.4f} {nz:.4f}\n")
        for fl in face_lines:
            out.write(fl + "\n")

    print(f"\nWrote {OUT_OBJ} ({os.path.getsize(OUT_OBJ)} bytes)")

    # Palette swatches (col,row) from custom-props.md:
    # 0,0 light grey | 2,0 dark brown | 3,0 rust | 0,1 near white | 1,1 mid grey
    # 0,3 charcoal   | 2,3 gold       | 0,4 yellow | 1,4 amber   | 2,4 white
    palette_args = [
        "sand_floor=1,4",   # amber (warm Dust 2 sand)
        "ramp_sand=2,3",    # gold (elevated walkways / ramps / A & B sites)
        "wall_base=2,4",    # white/warm sandstone lower walls
        "wall_upper=0,1",   # near white upper sandstone walls (contrast!)
        "roof_stone=1,1",   # mid grey roofs
        "ceiling_dark=0,3", # charcoal ceilings/undersides
        "crate_wood=2,0",   # dark brown wooden crates/doors
        "door_trim=3,0",    # rust metal doors/signs/trim
    ]

    cmd = [
        sys.executable, "-I", os.path.join(IMP, "stream_prop.py"),
        "--obj", OUT_OBJ,
        "--name", "cs2_dust2_custom",
        "--out", STREAM_OUT,
        "--donor-dr", DONOR_DR,
        "--donor-typ", DONOR_TYP,
        "--lod-dist", "250,450,700,9998",
        "--palette", *palette_args,
    ]
    print("\nRunning stream_prop.py...")
    r = subprocess.run(cmd, capture_output=True, text=True)
    print("stream_prop rc:", r.returncode)
    if r.stdout:
        print(r.stdout)
    if r.stderr:
        print("STDERR:", r.stderr)
    if r.returncode != 0:
        sys.exit(r.returncode)

    # Patch cs2_dust2_custom.ztyp CBaseArchetypeDef bounds & LOD distance so it NEVER culls!
    ztyp_path = os.path.join(STREAM_OUT, "addon", "cs2_dust2_custom.ztyp")
    ztyp_raw = open(ztyp_path, "rb").read()
    magic, ver, sys_flags, gfx_flags = struct.unpack_from("<4I", ztyp_raw, 0)
    sys_size = sys_flags & rsc8.SYSTEM_SIZE_MASK
    gfx_size = gfx_flags & rsc8.GRAPHICS_SIZE_MASK
    assert magic == rsc8.MAGIC, f"Bad magic: {magic:#x}"
    sys_data = bytearray(ztyp_raw[rsc8.HEADER_SIZE : rsc8.HEADER_SIZE + sys_size])
    gfx_data = ztyp_raw[rsc8.HEADER_SIZE + sys_size :]

    m = map_types.Meta(sys_data)
    arr, ptrs = map_types._archetypes(m)
    p = map_types._find(m, ptrs, "cs2_dust2_custom")
    assert p is not None, "cs2_dust2_custom archetype not found in generated .ztyp!"
    at = m.where(p)
    _, fields = m.structs[map_types.meta_hash("CBaseArchetypeDef")]

    bb_min = (min(txs) - 2.0, min(tys) - 2.0, min(tzs) - 2.0)
    bb_max = (max(txs) + 2.0, max(tys) + 2.0, max(tzs) + 2.0)
    bs_c = tuple(0.5 * (bb_min[k] + bb_max[k]) for k in range(3))
    bs_r = max(math.dist((x, y, z), bs_c) for x, y, z in [bb_min, bb_max])

    def set_f32(name, val):
        off = fields[map_types.meta_hash(name)][0]
        struct.pack_into("<f", m.s, at + off, val)

    def set_v3(name, val):
        off = fields[map_types.meta_hash(name)][0]
        struct.pack_into("<3f", m.s, at + off, *val)

    def set_u32(name, val):
        off = fields[map_types.meta_hash(name)][0]
        struct.pack_into("<I", m.s, at + off, val)

    set_v3("bbMin", bb_min)
    set_v3("bbMax", bb_max)
    set_v3("bsCentre", bs_c)
    set_f32("bsRadius", bs_r)
    set_f32("lodDist", 600.0)
    set_f32("hdTextureDist", 300.0)
    # Keep donor's valid physicsDictionary (all 295 stock archetypes are non-zero)

    patched_ztyp = rsc8.resource(bytes(m.s), gfx_data, sys_flags, gfx_flags)
    with open(ztyp_path, "wb") as f:
        f.write(patched_ztyp)

    print(f"\nPatched {ztyp_path} ({len(patched_ztyp)} bytes):")
    print(f"  bbMin={tuple(round(v,2) for v in bb_min)}")
    print(f"  bbMax={tuple(round(v,2) for v in bb_max)}")
    print(f"  bsCentre={tuple(round(v,2) for v in bs_c)} bsRadius={bs_r:.2f}m")
    print(f"  lodDist=600.0m, hdTextureDist=300.0m, physicsDictionary=0")

    zdr_path = os.path.join(STREAM_OUT, "addon", "cs2_dust2_custom.zdr")
    print(f"Final addon files: {os.path.basename(zdr_path)}={os.path.getsize(zdr_path)}B, {os.path.basename(ztyp_path)}={os.path.getsize(ztyp_path)}B")

if __name__ == "__main__":
    main()
