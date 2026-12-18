"""Lead Track:
1. Extract exact 3D bounding boxes of ALL connected `crate_wood` clusters (climbable boxes!),
   key cover walls, and floor/ramp elevation zones in de_dust2_embree.obj (in our exact v2 coordinate frame).
2. Inspect real colliding GTA VI stock prop bounding boxes directly from GTA VI's #typ metadata using OpenRAGE
   (crates, barriers, containers, walls, ramps/platforms) so our invisible-collider hitboxes match Dust 2's
   exact dimensions down to centimeters!
3. Check `peds.txt` for tactical/SWAT/military CT models.
"""
import collections, math, os, subprocess, struct, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
SRC_OBJ = os.path.join(IMP, "de_dust2_embree.obj")
VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"
OR_EXE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
GAME = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"

SCALE = 0.5
Z_LIFT = 4.80

# 1. Parse OBJ and find connected components of crate_wood (de_dust2:material_4) and door_trim (other materials)
vs = []
raw_tris = []
cur_mat = "default"
for line in open(SRC_OBJ, errors="ignore"):
    if line.startswith("v "):
        a = line.split()
        vs.append((float(a[1]), float(a[2]), float(a[3])))
    elif line.startswith("usemtl "):
        cur_mat = line[7:].strip()
    elif line.startswith("f "):
        idx = [int(p.split("/")[0]) - 1 for p in line.split()[1:]]
        for k in range(1, len(idx) - 1):
            raw_tris.append((cur_mat, (idx[0], idx[k], idx[k + 1])))

xs, zs = [v[0] for v in vs], [v[2] for v in vs]
cx_raw, cz_raw = 0.5 * (min(xs) + max(xs)), 0.5 * (min(zs) + max(zs))
tvs = [((x - cx_raw) * SCALE, -(z - cz_raw) * SCALE, y * SCALE + Z_LIFT) for x, y, z in vs]

# Quantized vertex key for connectivity
def vkey(p):
    return (round(p[0], 2), round(p[1], 2), round(p[2], 2))

crate_tris = [t for m, t in raw_tris if m == "de_dust2:material_4"]
adj = collections.defaultdict(list)
v2t = collections.defaultdict(list)
for ti, (a, b, c) in enumerate(crate_tris):
    for vi in (a, b, c):
        v2t[vkey(tvs[vi])].append(ti)
for ts in v2t.values():
    for i in range(len(ts)):
        for j in range(i + 1, len(ts)):
            adj[ts[i]].append(ts[j])
            adj[ts[j]].append(ts[i])

seen = set()
crates = []
for ti in range(len(crate_tris)):
    if ti in seen:
        continue
    comp = []
    q = [ti]
    seen.add(ti)
    while q:
        cur = q.pop()
        comp.append(cur)
        for nb in adj[cur]:
            if nb not in seen:
                seen.add(nb)
                q.append(nb)
    pts = [tvs[v] for cti in comp for v in crate_tris[cti]]
    bx0, bx1 = min(p[0] for p in pts), max(p[0] for p in pts)
    by0, by1 = min(p[1] for p in pts), max(p[1] for p in pts)
    bz0, bz1 = min(p[2] for p in pts), max(p[2] for p in pts)
    crates.append((bx0, by0, bz0, bx1, by1, bz1, len(comp)))

print(f"=== 1. DUST 2 CRATES (material_4): {len(crates)} connected crate clusters ===")
for i, (x0, y0, z0, x1, y1, z1, nt) in enumerate(sorted(crates, key=lambda c: -(c[3]-c[0])*(c[4]-c[1]))):
    w, d, h = x1 - x0, y1 - y0, z1 - z0
    cx, cy = 0.5*(x0+x1), 0.5*(y0+y1)
    print(f"  crate[{i:2d}]: center=({cx:6.1f},{cy:6.1f}) z=[{z0:4.2f},{z1:4.2f}] size=({w:4.2f}x{d:4.2f}x{h:4.2f}m) tris={nt}")

# 2. Check floor Z histogram in our +4.80m lifted coordinates!
floor_zs = collections.Counter()
for m, (a, b, c) in raw_tris:
    p0, p1, p2 = tvs[a], tvs[b], tvs[c]
    ux, uy, uz = p1[0]-p0[0], p1[1]-p0[1], p1[2]-p0[2]
    wx, wy, wz = p2[0]-p0[0], p2[1]-p0[1], p2[2]-p0[2]
    nx, ny, nz = uy*wz-uz*wy, uz*wx-ux*wz, ux*wy-uy*wx
    mag = math.sqrt(nx*nx+ny*ny+nz*nz)
    if mag > 1e-6 and nz / mag > 0.72:
        cz = (p0[2]+p1[2]+p2[2])/3.0
        floor_zs[round(cz * 2) / 2.0] += 1
print("\n=== 2. FLOOR Z DISTRIBUTION (lifted +4.80m) ===")
for z in sorted(floor_zs):
    print(f"  z={z:5.1f}m : {floor_zs[z]:4d} tris")

# 3. Search Kerosene/objects.txt for crates, boxes, containers, concrete barriers, ramps, platforms!
objs = [l.strip() for l in open(os.path.join(VODKA, r"plugins\Kerosene\objects.txt"), errors="ignore") if l.strip()]
print(f"\n=== 3. KEROSENE objects.txt ({len(objs)} total) ===")
for kw in ["crate_wood", "cement_block", "jersey", "container_0", "ramp", "scaffold", "platform", "slab", "wall_plaster", "wall_concrete"]:
    hits = [o for o in objs if kw in o.lower()][:10]
    print(f"  [{kw}]: {hits}")

# 4. Search Kerosene/peds.txt for tactical / SWAT / military / masked peds!
peds = [l.strip() for l in open(os.path.join(VODKA, r"plugins\Kerosene\peds.txt"), errors="ignore") if l.strip()]
print(f"\n=== 4. KEROSENE peds.txt ({len(peds)} total) tactical/military/swat ===")
tac = [p for p in peds if any(k in p.lower() for k in ["swat", "tactical", "military", "army", "soldier", "mercenary", "commando", "armor", "riot", "noose", "fib", "cia", "guard", "combat", "marine"])]
print(f"  Found {len(tac)} tactical peds:")
for p in tac[:40]:
    print("   ", p)
