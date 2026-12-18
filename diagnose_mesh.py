"""Diagnose:
1. Why cs2_dust2_custom only shows when looking in a certain direction (check ALL bounds/fields in .ztyp and .zdr).
2. Why meshes look messed up (check donor vs dust2 winding order, vertex encoding, cluster radii, OBJ sanity).
"""
import math
import os
import struct
import sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import zdr
import rsc8
import map_types

DONOR_DR = os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr")
CUSTOM_ZDR = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\addon\cs2_dust2_custom.zdr"
CUSTOM_ZTYP = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\am_electronics.ztyp"
OBJ = os.path.join(IMP, "de_dust2_gta6.obj")
RAW_OBJ = os.path.join(IMP, "de_dust2_embree.obj")

print("=== 1. INSPECT EVERY FIELD OF cs2_dust2_custom IN am_electronics.ztyp ===")
zp = open(CUSTOM_ZTYP, "rb").read()
_, _, sf1, _ = struct.unpack_from("<4I", zp, 0)
s1 = sf1 & rsc8.SYSTEM_SIZE_MASK
m = map_types.Meta(zp[16 : 16 + s1])
_, ptrs = map_types._archetypes(m)
p_cust = map_types._find(m, ptrs, "cs2_dust2_custom")
p_don = map_types._find(m, ptrs, "prop_am_camera_action_01a")
at_c = m.where(p_cust)
at_d = m.where(p_don)
size, fields = m.structs[map_types.meta_hash("CBaseArchetypeDef")]

# Dump ALL 184 bytes of custom vs donor archetype as float/u32 diffs
print(f"CBaseArchetypeDef size={size} bytes")
for off in range(0, size, 4):
    vc = struct.unpack_from("<I", m.s, at_c + off)[0]
    vd = struct.unpack_from("<I", m.s, at_d + off)[0]
    fc = struct.unpack_from("<f", m.s, at_c + off)[0]
    fd = struct.unpack_from("<f", m.s, at_d + off)[0]
    diff = " <-- DIFF" if vc != vd else ""
    fstr = f"f={fc:.4f} (don={fd:.4f})" if (-1e5 < fc < 1e5 and -1e5 < fd < 1e5) else ""
    print(f"  +0x{off:02x} ({off:3d}): cust=0x{vc:08X} don=0x{vd:08X} {fstr}{diff}")

print("\n=== 2. INSPECT DONOR vs CUSTOM .zdr DRAWABLE HEADER & BOUNDS ===")
def dump_zdr(label, raw, is_rsc8):
    if is_rsc8:
        _, _, sf, gf = struct.unpack_from("<4I", raw, 0)
        ss = sf & rsc8.SYSTEM_SIZE_MASK
        res = zdr.Resource(raw[16:], ss)
    else:
        ss = 0x00005DAB & rsc8.SYSTEM_SIZE_MASK
        res = zdr.Resource(raw, ss)
    dr = zdr.Drawable(res)
    S = res.sys
    cx, cy, cz, rad = struct.unpack_from("<4f", S, 32)
    bx0, by0, bz0, bx1, by1, bz1 = struct.unpack_from("<6f", S, 48)
    lods_d = struct.unpack_from("<4f", S, 112)
    print(f"[{label}] sphere=({cx:.2f},{cy:.2f},{cz:.2f}) r={rad:.2f} box=({bx0:.2f},{by0:.2f},{bz0:.2f})..({bx1:.2f},{by1:.2f},{bz1:.2f}) lodDist={lods_d}")
    # Inspect model 0 geometry 0 vertex buffer header & first 3 triangles winding
    mdl = dr.lods[0][0]
    ball = res.sp(mdl.at + 24)
    if ball:
        print(f"  model ball @ +{ball:#x}:", [round(x, 2) for x in struct.unpack_from("<8f", S, ball)])
    g0 = mdl.geometries[0]
    vb_off = g0.vb.data
    lo = struct.unpack_from("<3f", res.gfx, vb_off + 96)
    sc = struct.unpack_from("<3f", res.gfx, vb_off + 112)
    uv_sc = struct.unpack_from("<f", res.gfx, vb_off + 124)[0]
    print(f"  g0 slots={g0.slots}")
    print(f"  g0 vb_lo={tuple(round(x,4) for x in lo)} vb_scale={tuple(round(x,6) for x in sc)} uv_scale={uv_sc}")
    # Check IB cluster header
    ib_off = g0.ib.data
    h0, all_tris, all_refs = struct.unpack_from("<3I", res.gfx, ib_off)
    nc = h0 & 0x7FFFFFFF
    print(f"  g0 ib: nc={nc} all_tris={all_tris} all_refs={all_refs}")
    # Check cluster radii distribution
    radii = []
    cells_x, cells_y, cells_z = [], [], []
    for ci in range(min(nc, 200)):
        c0, c1, c2, c3 = struct.unpack_from("<4I", res.gfx, ib_off + 12 + ci * 16)
        r_half = struct.unpack("<e", struct.pack("<H", (c0 >> 16) & 0xFFFF))[0]
        cx_i = (c2 & 0xFFF) - 2048
        cy_i = ((c2 >> 12) & 0xFFF) - 2048
        cz_i = (c3 & 0xFFF) - 2048
        radii.append(r_half)
        cells_x.append(cx_i / 16.0)
        cells_y.append(cy_i / 16.0)
        cells_z.append(cz_i / 16.0)
    if radii:
        print(f"  cluster radii: min={min(radii):.2f}m median={sorted(radii)[len(radii)//2]:.2f}m max={max(radii):.2f}m")
        print(f"  cluster centers: X=[{min(cells_x):.1f},{max(cells_x):.1f}] Y=[{min(cells_y):.1f},{max(cells_y):.1f}] Z=[{min(cells_z):.1f},{max(cells_z):.1f}]")

    # Decode vertices of donor g0 to verify axis_of_part & winding!
    if label == "DONOR":
        # Decode first 10 verts from vb
        pos_slot = [x for x in g0.slots if x[0] == 0][0]
        nrm_slot = [x for x in g0.slots if x[0] == 4][0]
        nverts = (zdr.u32(S, g0.format + 0x138) >> 10) & 0x3FFFFF
        print(f"  DONOR nverts={nverts} pos_off={pos_slot[1]} nrm_off={nrm_slot[1]}")
        verts = []
        for i in range(nverts):
            q = struct.unpack_from("<Q", res.gfx, vb_off + pos_slot[1] + i * 8)[0]
            pz = (q >> 8) & 0xFFFFFF
            py = (q & 0xFF) | (((q >> 32) & 0xFFFF) << 8)
            px = (q >> 48) & 0xFFFF
            # Wait: let's print raw decoded (x, y, z) using drawable_write's formula!
            z = lo[0] + pz * sc[0]
            y = lo[1] + py * sc[1]
            x = lo[2] + px * sc[2]
            verts.append((x, y, z))
        xs, ys, zs = zip(*verts)
        print(f"  DONOR decoded bounds: X=[{min(xs):.4f},{max(xs):.4f}] Y=[{min(ys):.4f},{max(ys):.4f}] Z=[{min(zs):.4f},{max(zs):.4f}]")
        # Check winding vs outward from centroid!
        cent = (sum(xs)/len(xs), sum(ys)/len(ys), sum(zs)/len(zs))
        # Read first cluster tris
        c0, c1, c2, c3 = struct.unpack_from("<4I", res.gfx, ib_off + 12)
        nt0 = ((c0 >> 7) & 0x7F) + 1
        t_start = ib_off + 12 + nc * 16
        r_start = t_start + all_tris * 4
        out_pos = 0
        out_neg = 0
        for ti in range(min(nt0, 50)):
            tw = struct.unpack_from("<I", res.gfx, t_start + ti * 4)[0]
            a, b, c = tw & 0x7F, (tw >> 7) & 0x7F, (tw >> 14) & 0x7F
            va = struct.unpack_from("<H", res.gfx, r_start + a * 2)[0]
            vb = struct.unpack_from("<H", res.gfx, r_start + b * 2)[0]
            vc = struct.unpack_from("<H", res.gfx, r_start + c * 2)[0]
            p0, p1, p2 = verts[va], verts[vb], verts[vc]
            ux, uy, uz = p1[0]-p0[0], p1[1]-p0[1], p1[2]-p0[2]
            wx, wy, wz = p2[0]-p0[0], p2[1]-p0[1], p2[2]-p0[2]
            nx, ny, nz = uy*wz-uz*wy, uz*wx-ux*wz, ux*wy-uy*wx
            tx, ty, tz = (p0[0]+p1[0]+p2[0])/3 - cent[0], (p0[1]+p1[1]+p2[1])/3 - cent[1], (p0[2]+p1[2]+p2[2])/3 - cent[2]
            if nx*tx + ny*ty + nz*tz > 0:
                out_pos += 1
            else:
                out_neg += 1
        print(f"  DONOR winding check (dot(cross(e1,e2), outward)): pos(CCW)={out_pos}, neg(CW)={out_neg}")

dump_zdr("DONOR", open(DONOR_DR, "rb").read(), False)
dump_zdr("CUSTOM", open(CUSTOM_ZDR, "rb").read(), True)

print("\n=== 3. CHECK de_dust2_embree.obj ORIGINAL NORMALS VS FACE WINDING ===")
vs, vns = [], []
agree, oppose = 0, 0
floor_up, floor_down = 0, 0
for line in open(RAW_OBJ, "r", errors="ignore"):
    if line.startswith("v "):
        vs.append(tuple(map(float, line.split()[1:4])))
    elif line.startswith("vn "):
        vns.append(tuple(map(float, line.split()[1:4])))
    elif line.startswith("f "):
        pts = line.split()[1:]
        vids = [int(p.split("/")[0]) - 1 for p in pts]
        nids = [int(p.split("/")[2]) - 1 for p in pts if len(p.split("/")) >= 3 and p.split("/")[2]]
        p0, p1, p2 = vs[vids[0]], vs[vids[1]], vs[vids[2]]
        ux, uy, uz = p1[0]-p0[0], p1[1]-p0[1], p1[2]-p0[2]
        wx, wy, wz = p2[0]-p0[0], p2[1]-p0[1], p2[2]-p0[2]
        nx, ny, nz = uy*wz-uz*wy, uz*wx-ux*wz, ux*wy-uy*wx
        mag = math.sqrt(nx*nx + ny*ny + nz*nz)
        if mag > 1e-6:
            if abs(ny)/mag > 0.8:
                if ny > 0: floor_up += 1
                else: floor_down += 1
            if nids:
                on = vns[nids[0]]
                if nx*on[0] + ny*on[1] + nz*on[2] >= 0: agree += 1
                else: oppose += 1
print(f"Raw OBJ winding vs vn: agree={agree}, oppose={oppose} | horiz faces: up(+Y)={floor_up}, down(-Y)={floor_down}")
