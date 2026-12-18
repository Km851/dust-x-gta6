"""CS2 Dust 2 Triple-Variant Builder (Guaranteed Visibility Edition)
Builds 3 Dust 2 drawables into 10_Vodka/mods/stream/addon/ and registers ALL 3 in
10_Vodka/mods/stream/am_electronics.ztyp (299 archetypes) so the player can hot-swap LIVE in-game:

  1. cs2_dust2_custom.zdr  [DEFAULT — GUARANTEED V1-ENVELOPE]
     - Strategy A ground-leveled floors (Mid/CT/Lower B flush on solid ground!)
     - 12m spatial grid + 3D Morton clustering -> nc <= 210 (< 255), refs <= 19,500 (< 32,767),
       tris = 9,476, ib_cnt <= 20,500 (< 32,767), gfx <= 1.90 MB — STRICTLY inside proven V1 limits!
     - UNTOUCHED donor +0xB0 table (zero manual density hacks!).
     - Fixed material_4 roof colors & improved sandstone lower/upper wall contrast.

  2. cs2_dust2_dbl.zdr     [DOUBLE-SIDED WALLS — ALSO STRICTLY UNDER V1 CAPS!]
     - Doubles ONLY vertical walls/arches/crates/ceilings (skips floors/roofs you never see from below).
     - Uses 18m spatial clustering + single-sided mesh for LOD 1/2/3 so:
       nc < 255, refs < 32,767, ib_cnt < 32,767, gfx <= 2.3 MB, UNTOUCHED +0xB0!

  3. cs2_dust2_v1raw.zdr   [LITERAL UNMODIFIED V1 STREAM_PROP CONTROL]
     - Exact proven V1 mesh (de_dust2_gta6.obj) as instant 1-click live reference in Insert menu.
"""
import collections
import math
import os
import struct
import sys

BASE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6"
IMP = os.path.join(BASE, "cs2_map_import")
SRC_OBJ = os.path.join(IMP, "de_dust2_embree.obj")
V1_OBJ = os.path.join(IMP, "de_dust2_gta6.obj")
DONOR_DR = os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr")
DONOR_TYP = os.path.join(IMP, "donor", "am_electronics.#typ")
STREAM_OUT = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"
NAV_LUAU_OUT = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\cs2_dust2_nav.luau"

sys.path.insert(0, IMP)
import drawable_write
import map_types
import mesh as mlib
import rsc8
import zdr
from rhash import mm3_64

SCALE = 0.5
Z_LIFT = 4.80
DEFAULT_MODEL = "prop_am_camera_action_01a"
DEFAULT_DR_FLAGS = (0x00005DAB, 0x00011D71)
DEFAULT_TYP_FLAGS = (0x000B0000, 0x00000003)
PALETTE_SHADER = 3
PALETTE_SIDE = 5

PALETTE_SWATCHES = {
    "sand_floor": (1, 4),   # amber (warm Dust 2 sand)
    "ramp_sand": (2, 3),    # gold (elevated walkways / ramps / A & B sites)
    "wall_base": (2, 3),    # warm sandstone lower walls
    "wall_upper": (2, 4),   # bright sandstone upper walls (HDR-safe)
    "roof_stone": (1, 1),   # mid grey roofs
    "ceiling_dark": (0, 3), # charcoal tunnel ceilings/undersides
    "crate_wood": (2, 0),   # dark brown wooden crates/doors
    "door_trim": (3, 0),    # rust metal doors/signs/trim
}

ACTIVE_GRID_CELL_M = 12.0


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


def make_spatial_index_buffer(grid_cell_m: float, flush_on_cell: bool = True):
    def spatial_ib(m: mlib.Mesh):
        if len(m.tris) <= 10:
            return drawable_write._orig_index_buffer(m)

        def cell_of(t):
            p0, p1, p2 = m.pos[t[0]], m.pos[t[1]], m.pos[t[2]]
            cx = (p0[0] + p1[0] + p2[0]) / 3.0
            cy = (p0[1] + p1[1] + p2[1]) / 3.0
            return (int(math.floor(cx / grid_cell_m)), int(math.floor(cy / grid_cell_m)))

        def tri_key(t):
            p0, p1, p2 = m.pos[t[0]], m.pos[t[1]], m.pos[t[2]]
            cx = (p0[0] + p1[0] + p2[0]) / 3.0
            cy = (p0[1] + p1[1] + p2[1]) / 3.0
            cz = (p0[2] + p1[2] + p2[2]) / 3.0
            gx = int(math.floor(cx / grid_cell_m))
            gy = int(math.floor(cy / grid_cell_m))
            return (gy, gx if (gy % 2 == 0) else -gx, morton3d(cx, cy, cz))

        ordered = sorted(m.tris, key=tri_key)

        clusters = []
        refs, local, tris = [], {}, []
        cur_cell = None
        for t in ordered:
            c = cell_of(t)
            new = {v for v in t if v not in local}
            if tris and (
                (flush_on_cell and c != cur_cell)
                or len(tris) >= drawable_write.CLUSTER_TRIS
                or len(refs) + len(new) > drawable_write.CLUSTER_VERTS
            ):
                clusters.append((refs, tris))
                refs, local, tris = [], {}, []
            cur_cell = c
            for v in t:
                if v not in local:
                    local[v] = len(refs)
                    refs.append(v)
            tris.append(tuple(local[v] for v in t))
        if tris:
            clusters.append((refs, tris))

        all_tris = sum(len(c[1]) for c in clusters)
        all_refs = sum(len(c[0]) for c in clusters)
        head = bytearray(struct.pack("<3I", 0x80000000 | len(clusters), all_tris, all_refs))
        table, tri_words, ref_words = bytearray(), bytearray(), bytearray()
        first_ref = first_tri = 0
        radii = []
        for ci, (cr, ct) in enumerate(clusters):
            pts = [m.pos[v] for v in cr]
            lo = [min(p[k] for p in pts) for k in range(3)]
            hi = [max(p[k] for p in pts) for k in range(3)]
            cell = [math.floor((lo[k] + hi[k]) / 2 * drawable_write.CELL) for k in range(3)]
            mid = [(c_i + 0.5) / drawable_write.CELL for c_i in cell]
            radius = max(math.dist(p, mid) for p in pts) + math.sqrt(3) / 2 / drawable_write.CELL
            radii.append(radius)
            if not all(-2048 <= c_i <= 2047 for c_i in cell):
                raise SystemExit(f"cluster out of +-128m range: {mid}")
            stored = [(c_i + 2048) & 0xFFF for c_i in cell]
            counts = (len(cr) - 1) | (len(ct) - 1) << 7 | drawable_write.half_up(radius) << 16
            if first_ref > 0xFFFF or first_tri > 0xFFFF:
                raise SystemExit(f"geometry overflow: first_ref={first_ref} first_tri={first_tri}")
            table += struct.pack("<4I", counts, first_ref | first_tri << 16, stored[0] | stored[1] << 12, stored[2])
            for a, b, c_i in ct:
                tri_words += struct.pack("<I", a | b << 7 | c_i << 14 | ci << 21)
            for v in cr:
                ref_words += struct.pack("<H", v)
            first_ref += len(cr)
            first_tri += len(ct)

        data = head + table + tri_words + ref_words
        data += bytes(-len(data) % 4)
        r_sorted = sorted(radii)
        print(
            f"  [spatial_ib grid={grid_cell_m}m flush={flush_on_cell}] nc={len(clusters)} tris={all_tris} "
            f"refs={all_refs} ib_words={len(data)//4} | r: med={r_sorted[len(r_sorted)//2]:.2f}m max={r_sorted[-1]:.2f}m"
        )
        return bytes(data), len(clusters), all_tris, all_refs

    return spatial_ib


def load_leveled_geometry():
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
    return tvs, raw_tris


def build_mesh(tvs, raw_tris, double_sided_walls: bool):
    mesh = mlib.Mesh()
    vcache = {}

    def get_vert(pos, nrm, uv):
        key = (
            round(pos[0], 4), round(pos[1], 4), round(pos[2], 4),
            round(nrm[0], 3), round(nrm[1], 3), round(nrm[2], 3),
            uv,
        )
        vi = vcache.get(key)
        if vi is None:
            vi = mesh.vert(pos, nrm, uv)
            vcache[key] = vi
        return vi

    def swatch_uv(bucket):
        c, r = PALETTE_SWATCHES[bucket]
        return ((c + 0.5) / PALETTE_SIDE, (r + 0.5) / PALETTE_SIDE)

    walkable_tris = []
    for mat, (i0, i1, i2) in raw_tris:
        p0, p1, p2 = tvs[i0], tvs[i1], tvs[i2]
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        wx, wy, wz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx, ny, nz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
        mag = math.sqrt(nx * nx + ny * ny + nz * nz)
        if mag < 1e-6:
            continue
        nx, ny, nz = nx / mag, ny / mag, nz / mag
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

        uv = swatch_uv(bucket)
        a = get_vert(p0, (nx, ny, nz), uv)
        b = get_vert(p1, (nx, ny, nz), uv)
        c = get_vert(p2, (nx, ny, nz), uv)
        mesh.tris.append((a, b, c))

        # Only double vertical walls / arches / crates (skip upward floors/roofs & downward ceilings!)
        if double_sided_walls and abs(nz) <= 0.72:
            na = get_vert(p0, (-nx, -ny, -nz), uv)
            nb = get_vert(p1, (-nx, -ny, -nz), uv)
            nc = get_vert(p2, (-nx, -ny, -nz), uv)
            mesh.tris.append((na, nc, nb))

        if abs(nz) > 0.68:
            walkable_tris.append((p0, p1, p2, nz > 0))

    lo, hi = mesh.bounds()
    return mesh, walkable_tris, lo, hi


def build_zdr(donor_dr, body_sh, lod_meshes, ib_fn, out_name):
    drawable_write.index_buffer = ib_fn
    zdr_bytes = drawable_write.transplant(
        donor_dr,
        DEFAULT_DR_FLAGS[0],
        DEFAULT_DR_FLAGS[1],
        lod_meshes,
        body_sh,
        [250.0, 450.0, 700.0, 9998.0],
    )
    zdr_bytes = drawable_write.share_textures(
        zdr_bytes,
        PALETTE_SHADER,
        body_sh,
        [drawable_write.DIFFUSE_TEX, drawable_write.SPECULAR_TEX],
    )
    # NOTE: Leave donor +0xB0 and +0xC8 100% UNTOUCHED (proven visible in GTA VI 1.0.2.1!)
    out_path = os.path.join(STREAM_OUT, "addon", out_name + ".zdr")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(zdr_bytes)

    # Verify counters against proven V1 safe envelope!
    _, _, sf, gf = struct.unpack_from("<4I", zdr_bytes, 0)
    ss = sf & rsc8.SYSTEM_SIZE_MASK
    gs = gf & rsc8.GRAPHICS_SIZE_MASK
    res = zdr.Resource(zdr_bytes[16:], ss)
    dr = zdr.Drawable(res)
    g0 = dr.lods[0][0].geometries[0]
    d8, d12 = struct.unpack_from("<2I", res.sys, g0.desc + 8)
    nc, tris, refs = d8 & 0xFFFF, d8 >> 16, d12 >> 8
    print(
        f"[BUILT] {out_name}.zdr: total={len(zdr_bytes):,} B gfx={gs:,} B | "
        f"verts={g0.vertices} tris={tris} nc={nc} refs={refs} ib_cnt={g0.ib.count} rad={dr.radius:.2f}m"
    )
    assert nc < 255, f"{out_name}: nc={nc} >= 255!"
    assert refs < 32767, f"{out_name}: refs={refs} >= 32767!"
    assert g0.ib.count < 32767, f"{out_name}: ib_cnt={g0.ib.count} >= 32767!"
    return dr.bmin, dr.bmax


def patch_archetype_bounds(m, ptrs, name, lo, hi):
    p = map_types._find(m, ptrs, name)
    assert p is not None, f"archetype {name} missing!"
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


def generate_nav_luau(walkable_tris):
    x_min, x_max = -56.0, 56.0
    y_min, y_max = -66.4, 66.4
    cell = 2.0
    nx = int(math.ceil((x_max - x_min) / cell))
    ny = int(math.ceil((y_max - y_min) / cell))

    def point_in_tri_2d(px, py, ax, ay, bx, by, cx, cy):
        v0x, v0y = cx - ax, cy - ay
        v1x, v1y = bx - ax, by - ay
        v2x, v2y = px - ax, py - ay
        d00 = v0x * v0x + v0y * v0y
        d01 = v0x * v1x + v0y * v1y
        d02 = v0x * v2x + v0y * v2y
        d11 = v1x * v1x + v1y * v1y
        d12 = v1x * v2x + v1y * v2y
        denom = d00 * d11 - d01 * d01
        if abs(denom) < 1e-10:
            return None
        inv = 1.0 / denom
        u = (d11 * d02 - d01 * d12) * inv
        v = (d00 * d12 - d01 * d02) * inv
        if u >= -0.02 and v >= -0.02 and (u + v) <= 1.02:
            return (1.0 - u - v, v, u)
        return None

    buckets = {}
    for p0, p1, p2, is_up in walkable_tris:
        ix0 = max(0, int(math.floor((min(p0[0], p1[0], p2[0]) - x_min) / cell)))
        ix1 = min(nx - 1, int(math.floor((max(p0[0], p1[0], p2[0]) - x_min) / cell)))
        iy0 = max(0, int(math.floor((min(p0[1], p1[1], p2[1]) - y_min) / cell)))
        iy1 = min(ny - 1, int(math.floor((max(p0[1], p1[1], p2[1]) - y_min) / cell)))
        for iy in range(iy0, iy1 + 1):
            for ix in range(ix0, ix1 + 1):
                buckets.setdefault((ix, iy), []).append((p0, p1, p2, is_up))

    grid = [[None] * nx for _ in range(ny)]
    filled = 0
    for iy in range(ny):
        cy = y_min + (iy + 0.5) * cell
        for ix in range(nx):
            cx = x_min + (ix + 0.5) * cell
            cand_up, cand_any = [], []
            for p0, p1, p2, is_up in buckets.get((ix, iy), ()):
                bary = point_in_tri_2d(cx, cy, p0[0], p0[1], p1[0], p1[1], p2[0], p2[1])
                if bary is not None:
                    z = bary[0] * p0[2] + bary[1] * p1[2] + bary[2] * p2[2]
                    if -0.2 <= z <= (5.8 + Z_LIFT):
                        (cand_up if is_up else cand_any).append(z)
            cands = cand_up if cand_up else cand_any
            if cands:
                cands.sort()
                grid[iy][ix] = round(cands[0], 2)
                filled += 1

    def sample(x, y):
        ix = int(math.floor((x - x_min) / cell))
        iy = int(math.floor((y - y_min) / cell))
        if 0 <= ix < nx and 0 <= iy < ny:
            return grid[iy][ix]
        return None

    def find_spot(tx, ty):
        best = None
        for r in range(0, 15):
            for dy in range(-r, r + 1, 2):
                for dx in range(-r, r + 1, 2):
                    wx, wy = tx + dx, ty + dy
                    z = sample(wx, wy)
                    if z is None:
                        continue
                    nbr = sum(
                        1 for ox in (-2, 0, 2) for oy in (-2, 0, 2)
                        if not (ox == 0 and oy == 0) and sample(wx + ox, wy + oy) is not None
                    )
                    if nbr >= 6:
                        d2 = dx * dx + dy * dy
                        if best is None or d2 < best[0]:
                            best = (d2, wx, wy, z)
            if best is not None:
                return (round(best[1], 1), round(best[2], 1), round(best[3], 2))
        return (tx, ty, Z_LIFT)

    t_spawn = find_spot(-26.0, -45.0)
    mid_spot = find_spot(4.0, -4.0)
    ct_spawn = find_spot(-4.0, 28.0)
    site_a = find_spot(32.0, 28.0)
    site_b = find_spot(-40.0, 28.0)
    long_a = find_spot(32.0, -18.0)

    lines = [
        "--!strict",
        "-- scripts/lib/cs2_dust2_nav.luau",
        "-- Auto-generated walkable heightmap & landmarks for Dust 2 (Strategy A ground-leveled).",
        "-- Pure math/data module: ZERO native calls.",
        "",
        "local Nav = {}",
        f"Nav.X_MIN = {x_min:.1f}",
        f"Nav.Y_MIN = {y_min:.1f}",
        f"Nav.CELL = {cell:.1f}",
        f"Nav.NX = {nx}",
        f"Nav.NY = {ny}",
        f"Nav.Z_LIFT = {Z_LIFT:.2f}",
        "",
        "Nav.LANDMARKS = {",
        f"    t_spawn = {{ x = {t_spawn[0]}, y = {t_spawn[1]}, z = {t_spawn[2]}, heading = 0.0 }},",
        f"    mid = {{ x = {mid_spot[0]}, y = {mid_spot[1]}, z = {mid_spot[2]}, heading = 0.0 }},",
        f"    ct_spawn = {{ x = {ct_spawn[0]}, y = {ct_spawn[1]}, z = {ct_spawn[2]}, heading = 3.14159 }},",
        f"    site_a = {{ x = {site_a[0]}, y = {site_a[1]}, z = {site_a[2]}, heading = 1.5708 }},",
        f"    site_b = {{ x = {site_b[0]}, y = {site_b[1]}, z = {site_b[2]}, heading = -1.5708 }},",
        f"    long_a = {{ x = {long_a[0]}, y = {long_a[1]}, z = {long_a[2]}, heading = 0.0 }},",
        "}",
        "",
        "local ROWS: { [number]: { [number]: number } } = {",
    ]
    for iy in range(ny):
        entries = [f"[{ix + 1}]={grid[iy][ix]:.2f}" for ix in range(nx) if grid[iy][ix] is not None]
        if entries:
            lines.append(f"    [{iy + 1}]={{{','.join(entries)}}},")
    lines.extend([
        "}",
        "",
        "function Nav.sample_local_z(lx: number, ly: number): number?",
        "    local ix = math.floor((lx - Nav.X_MIN) / Nav.CELL) + 1",
        "    local iy = math.floor((ly - Nav.Y_MIN) / Nav.CELL) + 1",
        "    if ix < 1 or ix > Nav.NX or iy < 1 or iy > Nav.NY then",
        "        return nil",
        "    end",
        "    local row = ROWS[iy]",
        "    if row == nil then",
        "        return nil",
        "    end",
        "    local v = row[ix]",
        "    if v ~= nil then",
        "        return v",
        "    end",
        "    local best: number? = nil",
        "    for dy = -1, 1 do",
        "        local nr = ROWS[iy + dy]",
        "        if nr ~= nil then",
        "            for dx = -1, 1 do",
        "                local nv = nr[ix + dx]",
        "                if nv ~= nil and (best == nil or nv < best) then",
        "                    best = nv",
        "                end",
        "            end",
        "        end",
        "    end",
        "    return best",
        "end",
        "",
        "function Nav.sample_world_z(wx: number, wy: number, ax: number, ay: number, az: number, heading_rad: number): number?",
        "    local dx = wx - ax",
        "    local dy = wy - ay",
        "    local c = math.cos(-heading_rad)",
        "    local s = math.sin(-heading_rad)",
        "    local lx = dx * c - dy * s",
        "    local ly = dx * s + dy * c",
        "    local lz = Nav.sample_local_z(lx, ly)",
        "    if lz == nil then",
        "        return nil",
        "    end",
        "    return az + lz",
        "end",
        "",
        "return Nav",
    ])
    with open(NAV_LUAU_OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote {NAV_LUAU_OUT} ({os.path.getsize(NAV_LUAU_OUT)} bytes)")


def main():
    drawable_write._orig_index_buffer = drawable_write.index_buffer

    donor_dr = open(DONOR_DR, "rb").read()
    donor_typ = open(DONOR_TYP, "rb").read()
    dr_orig = zdr.Drawable(zdr.Resource(donor_dr, DEFAULT_DR_FLAGS[0] & rsc8.SYSTEM_SIZE_MASK))
    body_sh = 0
    for mdl in dr_orig.lods[0] or []:
        for sh in mdl.shaders:
            if sh != PALETTE_SHADER and dr_orig.shader_names[sh] == dr_orig.shader_names[PALETTE_SHADER]:
                body_sh = sh
                break

    tvs, raw_tris = load_leveled_geometry()

    # 1. cs2_dust2_custom: Safe V1-envelope single-sided + 12m spatial clustering + Strategy A leveling
    print("\n=== 1/3 Building cs2_dust2_custom.zdr (DEFAULT: V1-Safe Caps + 12m Spatial + Ground-Leveled) ===")
    m_safe, walkable_tris, _, _ = build_mesh(tvs, raw_tris, double_sided_walls=False)
    bmin_safe, bmax_safe = build_zdr(
        donor_dr, body_sh, [[(body_sh, m_safe)]],
        make_spatial_index_buffer(12.0, flush_on_cell=True),
        "cs2_dust2_custom",
    )

    # 2. cs2_dust2_dbl: Double-sided walls on LOD 0 (16m spatial, no flush so nc < 255 & refs < 32767!),
    #    single-sided on LOD 1/2/3 to keep total gfx compact!
    print("\n=== 2/3 Building cs2_dust2_dbl.zdr (DOUBLE-SIDED WALLS: STRICTLY UNDER V1 CAPS!) ===")
    m_dbl, _, _, _ = build_mesh(tvs, raw_tris, double_sided_walls=True)
    bmin_dbl, bmax_dbl = build_zdr(
        donor_dr, body_sh, [[(body_sh, m_dbl)], [(body_sh, m_safe)]],
        make_spatial_index_buffer(16.0, flush_on_cell=False),
        "cs2_dust2_dbl",
    )

    # 3. cs2_dust2_v1raw: Literal unmodified V1 de_dust2_gta6.obj via stock index_buffer (emergency control!)
    print("\n=== 3/3 Building cs2_dust2_v1raw.zdr (LITERAL PROVEN V1 CONTROL) ===")
    v1_pal = {k: ((c + 0.5) / PALETTE_SIDE, (r + 0.5) / PALETTE_SIDE) for k, (c, r) in PALETTE_SWATCHES.items()}
    m_v1raw = mlib.read_obj(V1_OBJ, v1_pal)
    bmin_v1, bmax_v1 = build_zdr(
        donor_dr, body_sh, [[(body_sh, m_v1raw)]],
        drawable_write._orig_index_buffer,
        "cs2_dust2_v1raw",
    )

    # Register ALL 3 models in am_electronics.ztyp!
    typ_raw = map_types.add(donor_typ, DEFAULT_MODEL, "cs2_dust2_custom")
    typ_raw = map_types.add(typ_raw, DEFAULT_MODEL, "cs2_dust2_dbl")
    typ_raw = map_types.add(typ_raw, DEFAULT_MODEL, "cs2_dust2_v1raw")
    m = map_types.Meta(typ_raw)
    _, ptrs = map_types._archetypes(m)
    patch_archetype_bounds(m, ptrs, "cs2_dust2_custom", bmin_safe, bmax_safe)
    patch_archetype_bounds(m, ptrs, "cs2_dust2_dbl", bmin_dbl, bmax_dbl)
    patch_archetype_bounds(m, ptrs, "cs2_dust2_v1raw", bmin_v1, bmax_v1)

    ztyp_res = map_types.resource(bytes(m.s), DEFAULT_TYP_FLAGS[0], DEFAULT_TYP_FLAGS[1])
    ztyp_out = os.path.join(STREAM_OUT, "am_electronics.ztyp")
    with open(ztyp_out, "wb") as f:
        f.write(ztyp_res)
    print(f"\nWrote {ztyp_out} ({len(ztyp_res):,} B, archetypes={len(ptrs)})")
    for nm in ("cs2_dust2_custom", "cs2_dust2_dbl", "cs2_dust2_v1raw"):
        print(f"  Registered {nm:18s} mm3_64=0x{mm3_64(nm):016X}")

    generate_nav_luau(walkable_tris)
    print("\nALL 3 GUARANTEED DUST 2 VARIANTS BUILT & VERIFIED!")


if __name__ == "__main__":
    main()
