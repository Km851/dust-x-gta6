import collections, math, os, re, sys

# 1. Check INPUT_NAMED_KEYS in validate-luau-scripts.py
vp = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\tools\validate-luau-scripts.py"
txt = open(vp, "r", errors="ignore").read()
m = re.search(r"INPUT_NAMED_KEYS[^=]*=\s*frozenset\(\{([^}]+)\}\)", txt)
print("=== INPUT_NAMED_KEYS ===")
print(m.group(1) if m else "NOT FOUND")

# 2. Check de_dust2_gta6.obj elevation distribution by XY quadrant & ASCII top-down heightmap
obj = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import\de_dust2_gta6.obj"
vs = []
floors = []
with open(obj, "r") as f:
    for line in f:
        if line.startswith("v "):
            a = line.split()
            vs.append((float(a[1]), float(a[2]), float(a[3])))
        elif line.startswith("f "):
            pts = [int(p.split("/")[0]) - 1 for p in line.split()[1:]]
            p0, p1, p2 = vs[pts[0]], vs[pts[1]], vs[pts[2]]
            ux, uy, uz = p1[0]-p0[0], p1[1]-p0[1], p1[2]-p0[2]
            wx, wy, wz = p2[0]-p0[0], p2[1]-p0[1], p2[2]-p0[2]
            nx, ny, nz = uy*wz-uz*wy, uz*wx-ux*wz, ux*wy-uy*wx
            mag = math.sqrt(nx*nx + ny*ny + nz*nz)
            if mag > 1e-6 and nz/mag > 0.8:
                floors.append(((p0[0]+p1[0]+p2[0])/3, (p0[1]+p1[1]+p2[1])/3, (p0[2]+p1[2]+p2[2])/3, 0.5*mag))

print(f"\n=== DUST2 FLOOR HEIGHT ASCII MAP (28x28 cells, X=[-56..56], Y=[66..-66]) ===")
print("Legend: '.' = ~0m, ':' = +0.5..+2.5m, '+' = +2.5..+5m, '#' = >+5m, 'v' = -2..-0.5m, 'V' = <-2m, ' ' = empty")
W, H = 28, 28
for iy in range(H):
    y_hi = 66.4 - iy * (132.8 / H)
    y_lo = 66.4 - (iy + 1) * (132.8 / H)
    row = []
    for ix in range(W):
        x_lo = -56.0 + ix * (112.0 / W)
        x_hi = -56.0 + (ix + 1) * (112.0 / W)
        pts = [z for x, y, z, a in floors if x_lo <= x < x_hi and y_lo <= y < y_hi]
        if not pts:
            row.append(" ")
        else:
            # use median floor height
            pts.sort()
            mz = pts[len(pts)//2]
            if mz < -2.0: row.append("V")
            elif mz < -0.5: row.append("v")
            elif mz <= 0.5: row.append(".")
            elif mz <= 2.5: row.append(":")
            elif mz <= 5.0: row.append("+")
            else: row.append("#")
    print(f"Y={0.5*(y_hi+y_lo):5.1f} |{''.join(row)}|")

# Print key Z levels area share in transformed meters
bins = collections.Counter()
for x, y, z, a in floors:
    bins[round(z * 2) / 2] += a
print("\n=== FLOOR AREA BY Z (meters, transformed) ===")
total = sum(bins.values())
for z, a in sorted(bins.items()):
    if a > 20:
        print(f"  Z={z:5.1f}m : {a:7.1f} m^2 ({100*a/total:4.1f}%)")
print(f"Total up-facing floor area: {total:.1f} m^2")

# 3. Also check if vise-vfs handles addon/*.ztyp when physicsDictionary=0, check vise-vfs docs/source
print("\n=== CHECK cs2_dust2_custom.zdr & .ztyp EXISTENCE ===")
for p in [
    r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\addon\cs2_dust2_custom.zdr",
    r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\addon\cs2_dust2_custom.ztyp",
]:
    print(p, "exists=", os.path.exists(p), "bytes=", os.path.getsize(p) if os.path.exists(p) else 0)
