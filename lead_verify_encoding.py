"""Inspect:
1. Exact fixed_point_positions in OpenRAGE drawable6.rs AND check what happens when our cs2_dust2_custom.zdr is decoded by openrage-style formula!
2. Inspect props/storage/am_containers.rpf and props/structures/coastline.rpf to find a LARGE static prop donor (e.g. a 12m shipping container or coastline structure) and compare its +0xC8 bound, flags, and cluster table!
"""
import base64, json, os, struct, subprocess, sys

OR_EXE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
GAME = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"

# 1. Read drawable6.rs lines 570-615 and check +0xC8 in openrage
src = base64.b64decode(json.loads(subprocess.check_output(["gh", "api", "repos/Two-Play/openrage/contents/crates/rage-formats/src/model/drawable6.rs"]).decode())["content"]).decode("utf-8", errors="ignore")
lines = src.splitlines()
print("=== drawable6.rs L570..610 ===")
for i in range(569, min(610, len(lines))):
    print(f"  {i+1:4d}: {lines[i]}")

# 2. Check openrage ls on am_containers.rpf and coastline.rpf
for p in [
    "levels.rpf/levels/americas/props/storage/am_containers.rpf",
    "levels.rpf/levels/americas/props/storage/am_containers_metadata.rpf",
    "levels.rpf/levels/americas/props/structures/coastline.rpf",
    "levels.rpf/levels/americas/props/structures/coastline_metadata.rpf",
]:
    r = subprocess.run([OR_EXE, "--game", GAME, "ls", p], capture_output=True, text=True)
    print(f"\n=== LS {p.split('/')[-1]} ===")
    print((r.stdout + r.stderr)[:800])

# 3. Also check if cs2_dust2_custom.zdr passes openrage info/validate or if we can inspect its decoded vertices!
IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import zdr, rsc8
zd = open(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\addon\cs2_dust2_custom.zdr", "rb").read()
_, _, sf, gf = struct.unpack_from("<4I", zd, 0)
res = zdr.Resource(zd[16:], sf & rsc8.SYSTEM_SIZE_MASK)
dr = zdr.Drawable(res)
g0 = dr.lods[0][0].geometries[0]
vb = g0.vb.data
lo = struct.unpack_from("<3f", res.gfx, vb + 96)
axes = struct.unpack_from("<I", res.gfx, vb + 108)[0]
sc = struct.unpack_from("<3f", res.gfx, vb + 112)
print(f"\n=== CUSTOM .zdr VB HEADER ===")
print(f"lo={lo} axes={axes} sc={sc}")
# Decode first 5 vertices and compare against de_dust2_gta6.obj!
for i in range(5):
    q = struct.unpack_from("<Q", res.gfx, vb + 128 + i * 8)[0]
    p0 = (q >> 8) & 0xFFFFFF
    p1 = (q & 0xFF) | (((q >> 32) & 0xFFFF) << 8)
    p2 = (q >> 48) & 0xFFFF
    z = lo[0] + p0 * sc[0]
    y = lo[1] + p1 * sc[1]
    x = lo[2] + p2 * sc[2]
    print(f"  v[{i}]: decoded=(x={x:.3f}, y={y:.3f}, z={z:.3f})")
print("First 5 v lines in de_dust2_gta6.obj:")
for i, l in enumerate(open(os.path.join(IMP, "de_dust2_gta6.obj"))):
    if l.startswith("v "):
        print(" ", l.strip())
        if i > 6:
            break
