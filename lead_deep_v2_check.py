"""Deep-inspect why v2 cs2_dust2_custom.zdr did not render while v1 DID render!
Checks:
1. All 4 LODs VB/IB/desc/format/hashes/pointers in v2 vs v1.
2. Whether ANY cluster in v2 has bad bits (c0, c1, c2, c3, tri_words, ref_words).
3. Exact decoded vertex positions & triangle normals around (lx=0, ly=0) in v2.
4. Whether v2's `g.desc + 8` or `nc > 255` or `refs > 32767` or `ib_cnt > 32767` or `gfx > 2MB` differs from stock drawables.
"""
import math, os, struct, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
ZDR_V2 = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\addon\cs2_dust2_custom.zdr"
sys.path.insert(0, IMP)
import zdr, rsc8

raw = open(ZDR_V2, "rb").read()
magic, ver, sf, gf = struct.unpack_from("<4I", raw, 0)
ss = sf & rsc8.SYSTEM_SIZE_MASK
res = zdr.Resource(raw[16:], ss)
dr = zdr.Drawable(res)

g0 = dr.lods[0][0].geometries[0]
print(f"LOD0 g0: verts={g0.vertices} vb.data=0x{g0.vb.data:X} vb.count={g0.vb.count} ib.data=0x{g0.ib.data:X} ib.count={g0.ib.count}")

# Decode VB
vb = g0.vb.data
lo = struct.unpack_from("<3f", res.gfx, vb + 96)
axes = zdr.u32(res.gfx, vb + 108)
sc = struct.unpack_from("<3f", res.gfx, vb + 112)
pos_slot = [s for s in g0.slots if s[0] == 0][0]
nrm_slot = [s for s in g0.slots if s[0] == 4][0]
uv_slot = [s for s in g0.slots if s[0] == 28][0]
print("slots:", g0.slots)
verts = []
for i in range(g0.vertices):
    q = struct.unpack_from("<Q", res.gfx, vb + pos_slot[1] + i * 8)[0]
    parts = [(q >> 8) & 0xFFFFFF, (q & 0xFF) | (((q >> 32) & 0xFFFF) << 8), (q >> 48) & 0xFFFF]
    p = [lo[k] + sc[k] * parts[k] for k in range(3)]
    verts.append((p[2], p[1], p[0]))

# Decode IB & check EVERY cluster and EVERY tri word!
ib = g0.ib.data
h0, atris, arefs = struct.unpack_from("<3I", res.gfx, ib)
nc = h0 & 0xFFFF
print(f"IB: h0=0x{h0:08X} nc={nc} atris={atris} arefs={arefs}")
t_start = ib + 12 + nc * 16
r_start = t_start + atris * 4
ib_end_calc = r_start + arefs * 2
print(f"IB end calc={ib_end_calc - ib} bytes vs ib.count*4={g0.ib.count * 4} bytes (diff={(g0.ib.count*4) - (ib_end_calc - ib)})")

bad_ci = 0
bad_v = 0
near_origin_tris = 0
max_first_ref = 0
max_first_tri = 0
for ci in range(nc):
    c0, c1, c2, c3 = struct.unpack_from("<4I", res.gfx, ib + 12 + ci * 16)
    nv = (c0 & 0x7F) + 1
    nt = ((c0 >> 7) & 0x7F) + 1
    fref = c1 & 0xFFFF
    ftri = c1 >> 16
    max_first_ref = max(max_first_ref, fref)
    max_first_tri = max(max_first_tri, ftri)
    for ti in range(nt):
        tw = struct.unpack_from("<I", res.gfx, t_start + (ftri + ti) * 4)[0]
        a, b, c, tci = tw & 0x7F, (tw >> 7) & 0x7F, (tw >> 14) & 0x7F, (tw >> 21) & 0x7FF
        if tci != ci:
            bad_ci += 1
        if a >= nv or b >= nv or c >= nv:
            bad_v += 1
        va = struct.unpack_from("<H", res.gfx, r_start + (fref + a) * 2)[0]
        p = verts[va]
        if abs(p[0]) < 15 and abs(p[1]) < 15:
            near_origin_tris += 1

print(f"Cluster check: bad_ci={bad_ci} bad_v={bad_v} max_first_ref={max_first_ref} max_first_tri={max_first_tri} near_origin_tris={near_origin_tris}")

# Check ALL 4 LODs desc +0..+32 and model header bytes!
print("\n=== ALL 4 LODS g[0] DESC & MODEL BYTES ===")
for li, lod in enumerate(dr.lods):
    m = lod[0]
    g = m.geometries[0]
    dwords = struct.unpack_from("<8I", res.sys, g.desc)
    print(f"  LOD {li}: desc={[hex(x) for x in dwords]} hash64=0x{zdr.u64(res.sys, g.at+48):016X}")

# Check if any pointer in sys points outside gfx!
bad_ptrs = []
for o in range(0, len(res.sys) - 7, 8):
    v = zdr.u64(res.sys, o)
    if zdr.GFX <= v < zdr.GFX + 0x10000000:
        if v >= zdr.GFX + len(res.gfx):
            bad_ptrs.append((hex(o), hex(v)))
print(f"Out-of-bounds GFX ptrs: {bad_ptrs}")
