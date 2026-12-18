"""Check:
1. Exact donor IB cluster words (c0,c1,c2,c3) vs what drawable_write writes (especially sign/offset of stored[0..2]!).
2. Check openrage for a LARGE stock prop donor (like a wall, platform, or container) to compare its CBaseArchetypeDef flags & drawable fields!
3. Check de_dust2_gta6.obj for huge skybox shells, inverted normals, or bad triangles.
"""
import math
import os
import struct
import subprocess
import sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import zdr, rsc8

DONOR_DR = os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr")
CUSTOM_ZDR = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\addon\cs2_dust2_custom.zdr"
OR_EXE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
GAME = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"

print("=== 1. RAW DONOR CLUSTER TABLE vs CUSTOM CLUSTER TABLE ===")
def dump_ib(label, raw, is_rsc8):
    if is_rsc8:
        _, _, sf, _ = struct.unpack_from("<4I", raw, 0)
        res = zdr.Resource(raw[16:], sf & rsc8.SYSTEM_SIZE_MASK)
    else:
        res = zdr.Resource(raw, 0x00005DAB & rsc8.SYSTEM_SIZE_MASK)
    dr = zdr.Drawable(res)
    g0 = dr.lods[0][0].geometries[0]
    ib = g0.ib.data
    h0, atris, arefs = struct.unpack_from("<3I", res.gfx, ib)
    nc = h0 & 0x7FFFFFFF
    print(f"[{label}] nc={nc} tris={atris} refs={arefs} geom_desc_words={[hex(x) for x in struct.unpack_from('<8I', res.sys, g0.desc)]}")
    for ci in range(min(nc, 6)):
        c0, c1, c2, c3 = struct.unpack_from("<4I", res.gfx, ib + 12 + ci * 16)
        nverts = (c0 & 0x7F) + 1
        ntris = ((c0 >> 7) & 0x7F) + 1
        rad = struct.unpack("<e", struct.pack("<H", c0 >> 16))[0]
        fref = c1 & 0xFFFF
        ftri = c1 >> 16
        print(f"  cl[{ci}]: nv={nverts} nt={ntris} rad={rad:.3f} fref={fref} ftri={ftri} c2=0x{c2:08X} c3=0x{c3:08X}")
    # Also dump geometry header (first 0x100 bytes around g0.at)
    print(f"  g0.at={g0.at:#x} g0.format={g0.format:#x} g0.desc={g0.desc:#x}")

dump_ib("DONOR", open(DONOR_DR, "rb").read(), False)
dump_ib("CUSTOM", open(CUSTOM_ZDR, "rb").read(), True)

print("\n=== 2. CHECK DONOR DRAWABLE +0xB0 TABLE AND ALL FLOATS IN SYS ===")
raw = open(DONOR_DR, "rb").read()
res = zdr.Resource(raw, 0x00005DAB & rsc8.SYSTEM_SIZE_MASK)
dr = zdr.Drawable(res)
print("Drawable header bytes 0x00..0x90 (as f32 / u32):")
for off in range(0, 0x90, 4):
    u = struct.unpack_from("<I", res.sys, off)[0]
    f = struct.unpack_from("<f", res.sys, off)[0]
    print(f"  +{off:02x}: 0x{u:08X} (f={f:.4f})" if (-1e5 < f < 1e5 and u != 0) else f"  +{off:02x}: 0x{u:08X}")

print("\n=== 3. SEARCH OPENRAGE FOR A LARGE STATIC PROP DONOR (container / platform / wall) ===")
r = subprocess.run([OR_EXE, "--game", GAME, "search", "prop_am_con_container"], capture_output=True, text=True)
print("search prop_am_con_container:", (r.stdout + r.stderr)[:800])
r2 = subprocess.run([OR_EXE, "--game", GAME, "search", "prop_am_platform_01a"], capture_output=True, text=True)
print("search prop_am_platform_01a:", (r2.stdout + r2.stderr)[:800])

print("\n=== 4. CHECK de_dust2_gta6.obj TRIANGLE EDGE LENGTHS & BOUNDING SHELL ===")
obj = os.path.join(IMP, "de_dust2_gta6.obj")
vs = []
edge_lens = []
big_tris = []
for line in open(obj):
    if line.startswith("v "):
        vs.append(tuple(map(float, line.split()[1:4])))
    elif line.startswith("f "):
        pts = [int(p.split("/")[0]) - 1 for p in line.split()[1:]]
        p0, p1, p2 = vs[pts[0]], vs[pts[1]], vs[pts[2]]
        e = max(math.dist(p0, p1), math.dist(p1, p2), math.dist(p2, p0))
        edge_lens.append(e)
        if e > 25.0:
            big_tris.append((e, p0, p1, p2))
edge_lens.sort()
print(f"Triangle max edge: median={edge_lens[len(edge_lens)//2]:.2f}m p95={edge_lens[int(len(edge_lens)*0.95)]:.2f}m max={edge_lens[-1]:.2f}m, >25m count={len(big_tris)}")
for e, p0, p1, p2 in big_tris[:5]:
    print(f"  big tri edge={e:.1f}m z=({p0[2]:.1f},{p1[2]:.1f},{p2[2]:.1f})")
