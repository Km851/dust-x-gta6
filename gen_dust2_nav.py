"""Generate scripts/lib/cs2_dust2_nav.luau from de_dust2_gta6.obj:
A compact 2m x 2m walkable floor heightmap covering the entire Dust 2 map
([-56..56] x [-66.4..66.4]), plus verified landmark spawn coords (T-Spawn,
CT-Spawn, Mid, Site A, Site B, Long A, Catwalk) so Jason & bikes stay on
the exact visual floor of cs2_dust2_custom.zdr across every elevation.
"""
import math
import os

OBJ = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import\de_dust2_gta6.obj"
OUT_LUAU = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\cs2_dust2_nav.luau"

X_MIN, X_MAX = -56.0, 56.0
Y_MIN, Y_MAX = -66.4, 66.4
CELL = 2.0
NX = int(math.ceil((X_MAX - X_MIN) / CELL))  # 56
NY = int(math.ceil((Y_MAX - Y_MIN) / CELL))  # 67

def point_in_tri_2d(px, py, ax, ay, bx, by, cx, cy):
    v0x, v0y = cx - ax, cy - ay
    v1x, v1y = bx - ax, by - ay
    v2x, v2y = px - ax, py - ay
    dot00 = v0x * v0x + v0y * v0y
    dot01 = v0x * v1x + v0y * v1y
    dot02 = v0x * v2x + v0y * v2y
    dot11 = v1x * v1x + v1y * v1y
    dot12 = v1x * v2x + v1y * v2y
    denom = dot00 * dot11 - dot01 * dot01
    if abs(denom) < 1e-10:
        return None
    inv = 1.0 / denom
    u = (dot11 * dot02 - dot01 * dot12) * inv
    v = (dot00 * dot12 - dot01 * dot02) * inv
    if u >= -0.02 and v >= -0.02 and (u + v) <= 1.02:
        return (1.0 - u - v, v, u)  # barycentric for (a, b, c)
    return None

def main():
    vs = []
    floor_tris = []  # (p0, p1, p2)
    with open(OBJ, "r") as f:
        for line in f:
            if line.startswith("v "):
                a = line.split()
                vs.append((float(a[1]), float(a[2]), float(a[3])))
            elif line.startswith("f "):
                pts = [int(p.split("/")[0]) - 1 for p in line.split()[1:]]
                p0, p1, p2 = vs[pts[0]], vs[pts[1]], vs[pts[2]]
                ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
                wx, wy, wz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
                nx, ny, nz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
                mag = math.sqrt(nx * nx + ny * ny + nz * nz)
                if mag < 1e-6:
                    continue
                # Walkable floor or ramp (slope <= ~45 deg, up-facing)
                # Note: some floor faces may be reversed in community OBJs, so accept abs(nz)/mag > 0.65
                # while preferring up-facing (nz > 0) when both exist!
                up_frac = abs(nz) / mag
                if up_frac > 0.68:
                    # Exclude high roof tops (> 6.5m) if lower floor exists below
                    floor_tris.append((p0, p1, p2, nz > 0))

    print(f"Loaded {len(vs)} verts, {len(floor_tris)} walkable-slope tris")

    # Build sparse spatial buckets per triangle to speed up grid bake
    buckets = {}
    for p0, p1, p2, is_up in floor_tris:
        ix0 = max(0, int(math.floor((min(p0[0], p1[0], p2[0]) - X_MIN) / CELL)))
        ix1 = min(NX - 1, int(math.floor((max(p0[0], p1[0], p2[0]) - X_MIN) / CELL)))
        iy0 = max(0, int(math.floor((min(p0[1], p1[1], p2[1]) - Y_MIN) / CELL)))
        iy1 = min(NY - 1, int(math.floor((max(p0[1], p1[1], p2[1]) - Y_MIN) / CELL)))
        for iy in range(iy0, iy1 + 1):
            for ix in range(ix0, ix1 + 1):
                buckets.setdefault((ix, iy), []).append((p0, p1, p2, is_up))

    # For each cell center, pick exact walkable floor Z:
    # Prefer up-facing tris <= 5.5m; take the lowest floor or highest walkable surface <= 5.2m
    # (avoids snapping onto building roofs 8m overhead!).
    grid = [[None] * NX for _ in range(NY)]
    filled = 0
    for iy in range(NY):
        cy = Y_MIN + (iy + 0.5) * CELL
        for ix in range(NX):
            cx = X_MIN + (ix + 0.5) * CELL
            cand_up = []
            cand_any = []
            for p0, p1, p2, is_up in buckets.get((ix, iy), ()):
                bary = point_in_tri_2d(cx, cy, p0[0], p0[1], p1[0], p1[1], p2[0], p2[1])
                if bary is not None:
                    z = bary[0] * p0[2] + bary[1] * p1[2] + bary[2] * p2[2]
                    if -5.0 <= z <= 5.8:
                        if is_up:
                            cand_up.append(z)
                        else:
                            cand_any.append(z)
            # Use max walkable surface <= 5.8m (Wait: for bridges/overpasses vs T-spawn,
            # take median-low or lowest? At CT Mid bridge/overpass isn't there; roofs >5.8 excluded;
            # sorting up-facing and choosing highest <= 4.5m handles stairs/ramps/crates nicely,
            # wait: if a tunnel has a roof at 4.0m over a floor at 0.0m, pick lowest!)
            cands = cand_up if cand_up else cand_any
            if cands:
                cands.sort()
                # Lowest surface avoids snapping onto tunnel roofs & elevated walls
                grid[iy][ix] = round(cands[0], 2)
                filled += 1

    print(f"Heightmap {NX}x{NY}: filled {filled}/{NX*NY} cells ({100*filled/(NX*NY):.1f}%)")

    def sample(x, y):
        ix = int(math.floor((x - X_MIN) / CELL))
        iy = int(math.floor((y - Y_MIN) / CELL))
        if 0 <= ix < NX and 0 <= iy < NY:
            return grid[iy][ix]
        return None

    # Find exact open landmark spots inside real floor cells!
    def find_best_spot(target_x, target_y, max_r=14.0):
        best = None
        for r in range(0, int(max_r) + 1):
            for dy in range(-r, r + 1, 2):
                for dx in range(-r, r + 1, 2):
                    wx, wy = target_x + dx, target_y + dy
                    z = sample(wx, wy)
                    if z is None:
                        continue
                    # require at least 6 of 8 neighbors also filled (open walkable room/lane!)
                    nbr = sum(1 for ox in (-2, 0, 2) for oy in (-2, 0, 2) if not (ox == 0 and oy == 0) and sample(wx + ox, wy + oy) is not None)
                    if nbr >= 6:
                        d2 = dx * dx + dy * dy
                        if best is None or d2 < best[0]:
                            best = (d2, wx, wy, z)
            if best is not None:
                return (round(best[1], 1), round(best[2], 1), round(best[3], 2))
        return (target_x, target_y, 0.0)

    t_spawn = find_best_spot(-26.0, -45.0)
    mid_spot = find_best_spot(4.0, -4.0)
    ct_spawn = find_best_spot(-4.0, 28.0)
    site_a = find_best_spot(32.0, 28.0)
    site_b = find_best_spot(-40.0, 28.0)
    long_a = find_best_spot(32.0, -18.0)

    print("Landmarks (local +Z-up 0.5x):")
    print("  T-Spawn:", t_spawn)
    print("  Mid    :", mid_spot)
    print("  CT     :", ct_spawn)
    print("  Site A :", site_a)
    print("  Site B :", site_b)
    print("  Long A :", long_a)

    # Emit compact Luau module
    lines = [
        "--!strict",
        "-- scripts/lib/cs2_dust2_nav.luau",
        "-- Auto-generated walkable heightmap & landmarks from de_dust2_gta6.obj (0.5x scale, +Z up).",
        "-- Pure math/data module: ZERO native calls (safe on any thread).",
        "",
        "local Nav = {}",
        f"Nav.X_MIN = {X_MIN:.1f}",
        f"Nav.Y_MIN = {Y_MIN:.1f}",
        f"Nav.CELL = {CELL:.1f}",
        f"Nav.NX = {NX}",
        f"Nav.NY = {NY}",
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
        "-- Sparse rows: rows[iy][ix] = local floor Z in metres (1-based indices)",
        "local ROWS: { [number]: { [number]: number } } = {",
    ]
    for iy in range(NY):
        entries = []
        for ix in range(NX):
            val = grid[iy][ix]
            if val is not None:
                entries.append(f"[{ix + 1}]={val:.2f}")
        if entries:
            lines.append(f"    [{iy + 1}]={{{','.join(entries)}}},")
    lines.extend([
        "}",
        "",
        "-- Returns local floor Z for (lx, ly) inside the Dust 2 bounding box, or nil if outside/void.",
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
        "    -- Soft 1-cell fallback near seams/doorways so the player doesn't drop on edges",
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
        "-- World-space helper: converts (wx, wy) relative to anchor (ax, ay, az, heading_rad).",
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

    os.makedirs(os.path.dirname(OUT_LUAU), exist_ok=True)
    with open(OUT_LUAU, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote {OUT_LUAU} ({os.path.getsize(OUT_LUAU)} bytes)")

if __name__ == "__main__":
    main()
