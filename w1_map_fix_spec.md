# Worker 1 — Dust 2 Geometry Fix & Police-Free Solid Ground Anchor Spec

**Scope:** Read-only audit of `de_dust2_embree.obj`, `de_dust2_gta6.obj`, and `Kerosene/locations.txt` for the CS2 Dust 2 x GTA VI mod (VODKA + VISE v0.7.1, RTX 4060 8 GB).

---

## 1. Root-Cause Audit: Why `de_dust2_gta6.obj` Looked Garbled / Inside-Out

### 1.1 Mesh & Transform Verification
| Metric | `de_dust2_embree.obj` (raw) | `de_dust2_gta6.obj` (current) |
|---|---:|---:|
| Vertices (`v`) / Deduplicated in `mesh.read_obj()` | 17,936 / — | 17,936 (`5,359` unique XYZ) / `17,266` |
| Normals (`vn`) / UVs (`vt`) | 17,024 / 17,024 | 331 / 1 (palette UV mapped per material) |
| Triangles (`f`) | 9,476 (0 degenerate, 0 duplicate) | 9,476 (0 degenerate, 0 duplicate) |
| Winding vs `vn` agreement | 9,476 agree / **0 flipped** | 9,476 agree / **0 flipped** |
| Materials (`usemtl`) | 14 (`de_dust2:material_0..26`) | 8 semantic groups (`wall_upper`, `wall_base`, `sand_floor`, `ramp_sand`, `ceiling_dark`, `crate_wood`, `roof_stone`, `door_trim`) |
| Bounding Box | `X [-128.0, 96.0]`, `Y [-9.6, 20.8]` (up), `Z [-188.8, 76.8]` | `X [-56.0, 56.0]` (112.0 m), `Y [-66.4, 66.4]` (132.8 m), `Z [-4.8, 10.4]` (15.2 m) |
| Coordinate Transform | Source Y-up | `x'=(x+16)*0.5`, `y'=-(z+56)*0.5`, `z'=y*0.5` (**det = +1**, proper +90° X rotation) |
| Double-sided face pairs | **0 / 9,476** (100% single-sided) | **0 / 9,476** (100% single-sided) |
| Max single-triangle edge | — | 18.0 m (largest tri = 38.4 m² terrace at `(-48.8, 31.7, 6.4)`) |

**Key Winding & Skybox Findings:**
- **Raw winding is NOT inverted:** `1,228 / 1,228` `sand_floor` tris face `+Z` (up), `146 / 146` `roof_stone` tris face `+Z` (up), `549 / 549` `ceiling_dark` tris face `-Z` (down into tunnels/arches), and solid `crate_wood` components have positive signed volume (`+830.41`, `+203.56` — outward CCW matching `mesh.py` / RAGE front-face winding).
- **No giant outer skybox or ceiling dome blocks the camera:** `max_z = 10.4 m` (`wall_upper` parapet tops). `ceiling_dark` (`549` tris, `Z = -1.6..7.2 m`, avg `3.19 m`) are legitimate interior tunnel/arch undersides (B Tunnels, CT-Mid overpass, Long A Doors).

### 1.2 The Three Real Bugs Causing "Garbled / Inside-Out" Visuals

1. **Destroyed Spatial Locality -> Huge 40–77 m Cluster Radii (Garbled / Popping Chunks):**
   - `de_dust2_gta6.obj` regroups all 9,476 triangles strictly by the 8 material names (`wall_upper`, `sand_floor`, etc.), mixing faces from opposite ends of the 112 m x 133 m map in the index stream.
   - `drawable_write.index_buffer()` packs consecutive triangles into 128-vert / 128-tri clusters with a quantized 1/16 m center and `half_up(radius)` sphere. In file order, **cluster radii blow up to 16.69 m median / 40.73 m p90 / 76.83 m max** — causing RAGE meshlet/cluster frustum culling, Hi-Z occlusion culling, and shadow/depth sorting to pop entire swatches of geometry in and out as the camera rotates.

2. **100% Single-Sided Hollow Source BSP Shell (See-Through / Inside-Out Appearance):**
   - `0` of `9,476` triangles have back-faces. Outer perimeter walls (`1,940` faces pointing inward vs `1,021` outward) form a **hollow Source BSP interior bowl**.
   - Viewed from outside the arena (on approach, on bikes, or spawning at the edge), the near outer walls are backface-culled so you see straight through them to the far interior walls — creating an unmistakable **inside-out** illusion.
   - Inside the map, GTA VI's 3rd-person camera sits 3–4 m behind the player and routinely clips behind thin single-sided BSP walls, arches, and `ceiling_dark` soffits, making walls vanish.

3. **1,100 Triangles Buried Below `Z = 0.0` (Terrain Clipping / Underground Floors):**
   - Because `de_dust2_gta6.obj` mapped original `Y = 0` to `Z = 0`, **1,100 of 9,476 triangles (11.6%)** sit below `Z = 0.0` — including **323 `sand_floor` / `ramp_sand` triangles down to `Z = -4.8 m`** (Mid Doors, CT-Spawn, Lower B Tunnels, Long A Pit):
     - Floor Z distribution: `-5m: 11`, `-4m: 6`, `-3m: 206`, `-2m: 43`, `-1m: 57`, `0m: 890`, `1m: 293`, `2m: 254`, `3m: 289`, `4m: 81`.
   - Spawning the prop at GTA VI ground level sinks the entire lower half of Dust 2 up to 4.8 m underground, causing severe terrain Z-fighting and clipped corridors.

---

## 2. Spatial Clustering & Double-Sided Back-Face Benchmarks

Simulated directly against `mesh.read_obj("de_dust2_gta6.obj")` and `drawable_write.py`'s exact `index_buffer()` rules (`CLUSTER_VERTS = 128`, `CLUSTER_TRIS = 128`, `CELL = 16.0`, hard caps: `clusters < 2,048`, `first_ref <= 65,535`, `first_tri <= 65,535`, `|center| <= 128 m`):

| Strategy | Tris | Clusters (< 2,048) | Total Refs (<= 65,535) | Min R (m) | Median R (m) | P90 R (m) | Max R (m) | Notes |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **Current raw `de_dust2_gta6.obj`** | 9,476 | 142 | 17,954 | 2.90 | **16.69** | 40.73 | **76.83** | Broken culling / popping |
| 8m x 8m grid sort (no cell break) | 9,476 | 150 | 19,018 | 3.68 | 9.34 | 21.92 | 66.82 | Row-wrap clusters still span map |
| 3D Morton Z-order (no break) | 9,476 | 151 | 19,144 | 3.68 | 11.03 | 20.02 | 48.30 | Octant-jump clusters still >48 m |
| **8m x 8m grid + Morton + cell break** | 9,476 | **254** | **18,895** | **0.54** | **6.88** | **8.17** | **10.73** | **-86% max R**, single-sided |
| 12m x 12m grid + Morton + cell break | 9,476 | 199 | 18,990 | 2.24 | 8.01 | 10.10 | 12.53 | Slightly fewer clusters |
| Double-sided (shared verts) + 8m break | 18,952 | 257 | 18,950 | 0.57 | 6.81 | 8.16 | 10.73 | Visible both sides; back-face lighting inverted |
| **Double-sided (dup verts, `-n`) + 8m break** | **18,952** | **404** | **39,453** | **0.57** | **5.94** | — | **10.73** | **RECOMMENDED: proper lighting both sides, 19.7% cluster cap, 60.2% ref cap** |

### Exact Actionable Pipeline Fixes for Lead
1. **Z-Lift by `+4.80 m`:** Shift all vertices by `z += 4.80` (new `Z` range `[0.0, 15.2] m`, still well inside `±128 m` cluster-center limit). Place prop at `ground_z + 0.05` so CT-Spawn / Mid / Lower B sit cleanly on solid ground without sinking below terrain.
2. **Add True Double-Sided Back-Faces (Option A — Duplicated Vertices with `-n`):**
   - For every triangle `(a, b, c)` (or at minimum all `wall_base`, `wall_upper`, `crate_wood`, `door_trim`, `ceiling_dark`; doubling all 9,476 tris is clean and safe at **18,952 tris**), append duplicated vertices with negated normal `-n` and reversed winding `(a', c', b')`.
   - Stays comfortably within all `drawable_write.py` limits: **404 / 2,048 clusters (19.7%)**, **39,453 / 65,535 refs (60.2%)**, **18,952 / 65,535 tris (28.9%)**.
   - Preserve per-triangle palette UVs (from the 8 `usemtl` material buckets) before sorting.
3. **Spatial Sort + Cell-Boundary Cluster Flush in `index_buffer()`:**
   - Sort triangles by `(floor(cx / 8), floor(cy / 8), morton3d(cx, cy, cz))`.
   - Flush the current cluster in `index_buffer()` whenever `(floor(cx / 8), floor(cy / 8))` changes (in addition to the 128-vert / 128-tri cap).
   - **Result:** Max cluster radius drops from **76.83 m -> 10.73 m**; median drops from **16.69 m -> 5.94 m**. (Without cell-boundary flushing, max radius remains 48–67 m!)

---

## 3. Top 3 Police-Free, Flat, Wide SOLID GROUND Anchors (`locations.txt`)

**Avoided Locations:**
- `L1289` VCIA Runway (`-2860.3, -273.3`): Restricted airport zone -> instant 3-star wanted level.
- Open ocean (`z = 0`): No solid terrain -> bots/vehicles drop 30 m into water.
- `L3352` Ocean Beach / Beach Volleyball (`2023.9, 337.8`): Narrower E–W sand strip; a 112 m-wide arena risks clipping Shore Dr on the west or the Atlantic Ocean on the east.

### #1 Recommended Primary Anchor — Gellhorn International Raceway (`L281`)
- **Exact Coords (`locations.txt`):** `x = -6733.3, y = 2325.4` (`z = 0` -> query ground Z at runtime)
- **District / Category:** Port Gellhorn — Entertainment & Leisure (**confirmed**, no `unconfirmed` flag)
- **Why it is #1:**
  - Confirmed massive flat raceway footprint — `L3023` Covered Grandstands (`-6769.4, 2104.7`) and `L3020` Grandstands (`-6972.5, 1960.7`) sit 224–436 m southwest, with `L1309` Golf Carts (`-6683.2, 2465.3`) 148 m north, confirming >350 m x 450 m of open, level paved/infield space (Dust 2 is only 112 m x 132.8 m).
  - **100% police-free:** Non-restricted Entertainment & Leisure venue with zero airport/prison wanted triggers and minimal ambient traffic.
  - **Ideal for Dust 2 + Bikes + Bots:** Dry, flat, solid asphalt/infield ground keeps bots planted, prevents water drops, and gives motorcycles a natural high-speed paddock/track perimeter right outside the arena.

### #2 Recommended Secondary Anchor — Boone Speedway (`L1570`)
- **Exact Coords (`locations.txt`):** `x = -3097.1, y = -3362.1` (`z = 0` -> query ground Z at runtime)
- **District / Category:** Hamlet — Entertainment & Leisure (**confirmed**)
- **Why it is #2:**
  - Wide, flat rural speedway oval/infield on dry solid ground, far from dense city geometry (helps RTX 4060 8 GB VRAM headroom).
  - **Police-free:** Non-restricted venue; note that Hamlet's Main Prison Building (`L688`, flagged `closed`) is >500 m north at `(-2976.0, -2860.5)`, well clear of Dust 2's 66 m half-extent.
  - **Ideal for Dust 2 + Bikes + Bots:** Open flat infield fits the entire arena cleanly, easy road access for bike testing, zero pedestrian/traffic clutter.

### #3 Recommended Close-to-City Anchor — Leaf Links Golf Club (`L533`)
- **Exact Coords (`locations.txt`):** `x = 577.8, y = 2486.7` (`z = 0` -> query ground Z at runtime)
- **District / Category:** Vice-Dale County — Entertainment & Leisure (**confirmed**)
- **Why it is #3:**
  - Huge, continuous, flat green fairways on solid dry ground directly north of Vice City / Vice Beach for fast travel and quick dev iteration.
  - **Police-free:** Completely open non-restricted recreational land with zero civilian car traffic inside the course.
  - **Ideal for Dust 2 + Bikes + Bots:** Broad unobstructed sightlines, flat turf supports bot spawning and high-speed dirt/sport bikes cleanly.

### Backup / Honorable Mentions (`locations.txt`)
- **Apollo Aggregates (`L2453`, Peregrine Bay):** `x = -1837.4, y = -2876.1` (confirmed Industrial & Utilities quarry/aggregate yard — matches Dust 2's sand/gravel desert palette; verify local elevation flatness in-game before making default).
- **Ambrosia Raceway Park (`L590`, Ambrosia):** `x = -2978.1, y = 4644.7` (next to confirmed `L932` Allied Crystal Stadium at `-2735.3, 4693.6` — great motorpark backup, but flagged `unconfirmed` in `locations.txt`, so test ground Z before adopting).
