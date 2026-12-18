"""Inspect:
1. What lives at +0x00D0..+0x0800 and +0xC8 and +0xB0 in Prop_Am_Camera_Action_01a.#dr vs prefab_am_chickee_part013.#dr!
2. Inspect de_dust2_embree.obj in detail:
   - Are there HUGE triangles, overlapping coplanar faces, inverted walls, or a 3D skybox?
   - Check why meshes looked messed up in GTA VI: check if `octahedral()` normals, vertex welding, or `read_obj()` fanning corrupted anything!
   - Test spatial sorting (by 3D grid / Morton code) to see cluster radii before & after!
"""
import math, os, struct, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import zdr, rsc8, mesh as mlib, drawable_write

DONOR_DR = os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr")
CUSTOM_ZDR = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\addon\cs2_dust2_custom.zdr"
OBJ = os.path.join(IMP, "de_dust2_gta6.obj")

# 1. Inspect every pointer in Prop_Am_Camera_Action_01a.#dr system part to map what struct is at 0x0100..0x0800 & 0x36A0
raw = open(DONOR_DR, "rb").read()
ss = 0x00005DAB & rsc8.SYSTEM_SIZE_MASK
res = zdr.Resource(raw, ss)
print("=== 1. POINTER MAP OF Prop_Am_Camera_Action_01a.#dr ===")
for off in range(0, 0xD8, 8):
    v = struct.unpack_from("<Q", res.sys, off)[0]
    if zdr.SYS <= v < zdr.SYS + ss:
        print(f"  drawable+0x{off:02X} -> sys 0x{v - zdr.SYS:04X}")

# What points into 0x00E0..0x0800?
ptrs_into_low = []
for off in range(0, ss - 7, 8):
    v = struct.unpack_from("<Q", res.sys, off)[0]
    if zdr.SYS + 0xD8 <= v < zdr.SYS + 0x1000:
        ptrs_into_low.append((off, v - zdr.SYS))
print("Pointers into sys 0x00D8..0x1000:", [(hex(a), hex(b)) for a, b in ptrs_into_low[:20]])

# Dump +0xC8 (0x36a0) more thoroughly (128 bytes)
c8 = res.sp(0xC8)
print(f"\n=== +0xC8 (0x{c8:04X}) 128 bytes ===")
for row in range(0, 128, 16):
    us = struct.unpack_from("<4I", res.sys, c8 + row)
    fs = struct.unpack_from("<4f", res.sys, c8 + row)
    fstr = [round(f, 4) if abs(f) < 1e4 else "big" for f in fs]
    print(f"  +{row:02X}: {[hex(u) for u in us]}  f={fstr}")

# Check +0xB0 (0x3e30) sub-arrays
b0 = res.sp(0xB0)
print(f"\n=== +0xB0 (0x{b0:04X}) ===")
for i in range(3):
    p = res.sp(b0 + i * 16)
    cnt = struct.unpack_from("<HH", res.sys, b0 + i * 16 + 8)
    print(f"  arr[{i}]: ptr={hex(p) if p is not None else None} cnt={cnt}")
    if p is not None:
        raw_b = res.sys[p : p + min(64, cnt[0] * 4)]
        print("    hex:", raw_b[:48].hex())

# 2. Check our CUSTOM_ZDR: compare ALL 17,870 decoded vertices & 9,476 triangles against de_dust2_gta6.obj!
print("\n=== 2. ROUND-TRIP VERIFY CUSTOM .zdr VERTICES & TRIANGLES ===")
cus = open(CUSTOM_ZDR, "rb").read()
_, _, sf, _ = struct.unpack_from("<4I", cus, 0)
res_c = zdr.Resource(cus[16:], sf & rsc8.SYSTEM_SIZE_MASK)
dr_c = zdr.Drawable(res_c)
g0 = dr_c.lods[0][0].geometries[0]
vb = g0.vb.data
lo = struct.unpack_from("<3f", res_c.gfx, vb + 96)
axes = struct.unpack_from("<I", res_c.gfx, vb + 108)[0]
sc = struct.unpack_from("<3f", res_c.gfx, vb + 112)
nverts = g0.vertices
dec_verts = []
for i in range(nverts):
    q = struct.unpack_from("<Q", res_c.gfx, vb + 128 + i * 8)[0]
    parts = [(q >> 8) & 0xFFFFFF, (q & 0xFF) | (((q >> 32) & 0xFFFF) << 8), (q >> 48) & 0xFFFF]
    p = [lo[k] + sc[k] * parts[k] for k in range(3)]
    dec_verts.append((p[2], p[1], p[0]))

# Decode all triangles from IB
ib = g0.ib.data
h0, atris, arefs = struct.unpack_from("<3I", res_c.gfx, ib)
nc = h0 & 0xFFFF
t_start = ib + 12 + nc * 16
r_start = t_start + atris * 4
dec_tris = []
bad_tri_idx = 0
max_edge = 0.0
for ci in range(nc):
    c0, c1, c2, c3 = struct.unpack_from("<4I", res_c.gfx, ib + 12 + ci * 16)
    nv = (c0 & 0x7F) + 1
    nt = ((c0 >> 7) & 0x7F) + 1
    fref = c1 & 0xFFFF
    ftri = c1 >> 16
    for ti in range(nt):
        tw = struct.unpack_from("<I", res_c.gfx, t_start + (ftri + ti) * 4)[0]
        a, b, c = tw & 0x7F, (tw >> 7) & 0x7F, (tw >> 14) & 0x7F
        ci_w = (tw >> 21) & 0x7FF
        if ci_w != ci or a >= nv or b >= nv or c >= nv:
            bad_tri_idx += 1
            continue
        va = struct.unpack_from("<H", res_c.gfx, r_start + (fref + a) * 2)[0]
        vb_i = struct.unpack_from("<H", res_c.gfx, r_start + (fref + b) * 2)[0]
        vc = struct.unpack_from("<H", res_c.gfx, r_start + (fref + c) * 2)[0]
        p0, p1, p2 = dec_verts[va], dec_verts[vb_i], dec_verts[vc]
        e = max(math.dist(p0, p1), math.dist(p1, p2), math.dist(p2, p0))
        if e > max_edge:
            max_edge = e
        dec_tris.append((va, vb_i, vc))
print(f"Decoded {len(dec_verts)} verts, {len(dec_tris)} tris, bad_tri_idx={bad_tri_idx}, max_edge={max_edge:.2f}m")

# WAIT A SECOND! CHECK VERTEX FORMAT SLOT 0 ENCODING IN CUSTOM .zdr vs DONOR!
# AND CHECK `read_obj` VERTEX ORDER / `m.tri`!
m_obj = mlib.read_obj(OBJ)
print(f"read_obj(de_dust2_gta6.obj): verts={len(m_obj.pos)} tris={len(m_obj.tris)}")
max_err = max(math.dist(dec_verts[i], m_obj.pos[i]) for i in range(min(len(dec_verts), len(m_obj.pos))))
print(f"Max vertex position round-trip error: {max_err:.5f}m")

# 3. WAIT A SECOND! CHECK `tri_words` BIT LAYOUT IN STOCK `prefab_am_chickee_part013.#dr` vs `drawable_write.py`!!
p13 = open(os.path.join(IMP, "donor_big", "prefab_am_chickee_part013.#dr"), "rb").read()
r13 = zdr.Resource(p13, 87024)
dr13 = zdr.Drawable(r13)
g13 = dr13.lods[0][0].geometries[0]
ib13 = g13.ib.data
h0_13, atris13, arefs13 = struct.unpack_from("<3I", r13.gfx, ib13)
nc13 = h0_13 & 0xFFFF
t_start13 = ib13 + 12 + nc13 * 16
r_start13 = t_start13 + atris13 * 4
print(f"\n=== 3. CHECK STOCK part013 TRIANGLE WORDS & CLUSTER BITFIELDS (nc={nc13}) ===")
for ci in [0, 1, 2, 10, 28]:
    c0, c1, c2, c3 = struct.unpack_from("<4I", r13.gfx, ib13 + 12 + ci * 16)
    ftri = c1 >> 16
    tw = struct.unpack_from("<I", r13.gfx, t_start13 + ftri * 4)[0]
    print(f"  cl[{ci:2d}]: tw=0x{tw:08X} -> a={tw&0x7F} b={(tw>>7)&0x7F} c={(tw>>14)&0x7F} hi={(tw>>21)} (expected ci={ci})")

# 4. CHECK CLUSTER RADII IF WE SPATIALLY SORT TRIANGLES OF de_dust2_gta6.obj!
# Sort by (int(cx/8), int(cy/8), int(cz/4))
def sort_and_cluster_stats(m):
    def key(t):
        p0, p1, p2 = m.pos[t[0]], m.pos[t[1]], m.pos[t[2]]
        cx = (p0[0] + p1[0] + p2[0]) / 3.0
        cy = (p0[1] + p1[1] + p2[1]) / 3.0
        cz = (p0[2] + p1[2] + p2[2]) / 3.0
        # 2D Hilbert-like serpentine sort in 8m buckets
        bx = int(math.floor((cx + 64.0) / 8.0))
        by = int(math.floor((cy + 72.0) / 8.0))
        return (by, bx if (by % 2 == 0) else -bx, int(math.floor((cz + 8.0) / 4.0)))
    sorted_tris = sorted(m.tris, key=key)
    clusters = []
    refs, local, tris = [], {}, []
    for t in sorted_tris:
        new = {v for v in t if v not in local}
        if tris and (len(tris) >= 128 or len(refs) + len(new) > 128):
            clusters.append((refs, tris))
            refs, local, tris = [], {}, []
        for v in t:
            if v not in local:
                local[v] = len(refs)
                refs.append(v)
        tris.append(tuple(local[v] for v in t))
    if tris:
        clusters.append((refs, tris))
    rads = []
    for cr, ct in clusters:
        pts = [m.pos[v] for v in cr]
        lo = [min(p[k] for p in pts) for k in range(3)]
        hi = [max(p[k] for p in pts) for k in range(3)]
        mid = [(lo[k] + hi[k]) / 2.0 for k in range(3)]
        rads.append(max(math.dist(p, mid) for p in pts))
    rads.sort()
    print(f"\n=== 4. SPATIALLY SORTED CLUSTERS ===")
    print(f"  nc={len(clusters)} radii: min={rads[0]:.2f}m median={rads[len(rads)//2]:.2f}m p95={rads[int(len(rads)*0.95)]:.2f}m max={rads[-1]:.2f}m")

sort_and_cluster_stats(m_obj)
