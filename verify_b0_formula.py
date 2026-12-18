"""Verify the EXACT formula for drawable +0xB0 arr0 across DONOR_CAM, PART009, and PART013!
Compute per-geometry 3D surface area, UV area, and sqrt(3D_area / UV_area) or 3D_area to see
which exact mathematical formula matches +0xB0 arr0[g] across all 3 stock GTA VI drawables!
"""
import math, os, struct, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import zdr, rsc8

def decode_geom(r, g):
    vb = g.vb.data
    lo = struct.unpack_from("<3f", r.gfx, vb + 96)
    axes = zdr.u32(r.gfx, vb + 108)
    sc = struct.unpack_from("<3f", r.gfx, vb + 112)
    uv_sc = zdr.f32(r.gfx, vb + 124) or 4.0
    pos_slot = [x for x in g.slots if x[0] == 0][0]
    uv_slot = [x for x in g.slots if x[0] == 28][0]
    nverts = g.vertices
    verts = []
    uvs = []
    for i in range(nverts):
        q = struct.unpack_from("<Q", r.gfx, vb + pos_slot[1] + i * 8)[0]
        parts = [(q >> 8) & 0xFFFFFF, (q & 0xFF) | (((q >> 32) & 0xFFFF) << 8), (q >> 48) & 0xFFFF]
        p = [lo[k] + sc[k] * parts[k] for k in range(3)]
        if axes == 0: verts.append((p[2], p[1], p[0]))
        elif axes == 1: verts.append((p[1], p[2], p[0]))
        else: verts.append((p[0], p[1], p[2]))
        if uv_slot[2] == 8:
            uvs.append(struct.unpack_from("<2f", r.gfx, vb + uv_slot[1] + i * 8))
        else:
            u, v = struct.unpack_from("<2h", r.gfx, vb + uv_slot[1] + i * 4)
            uvs.append((u / 32767.0 * uv_sc, v / 32767.0 * uv_sc))

    ib = g.ib.data
    h0, atris, arefs = struct.unpack_from("<3I", r.gfx, ib)
    nc = h0 & 0xFFFF
    t_start = ib + 12 + nc * 16
    r_start = t_start + atris * 4
    area3d = 0.0
    area_uv = 0.0
    for ci in range(nc):
        c0, c1, c2, c3 = struct.unpack_from("<4I", r.gfx, ib + 12 + ci * 16)
        nt = ((c0 >> 7) & 0x7F) + 1
        fref = c1 & 0xFFFF
        ftri = c1 >> 16
        for ti in range(nt):
            tw = struct.unpack_from("<I", r.gfx, t_start + (ftri + ti) * 4)[0]
            a, b, c = tw & 0x7F, (tw >> 7) & 0x7F, (tw >> 14) & 0x7F
            va = struct.unpack_from("<H", r.gfx, r_start + (fref + a) * 2)[0]
            vb_i = struct.unpack_from("<H", r.gfx, r_start + (fref + b) * 2)[0]
            vc = struct.unpack_from("<H", r.gfx, r_start + (fref + c) * 2)[0]
            p0, p1, p2 = verts[va], verts[vb_i], verts[vc]
            ux, uy, uz = p1[0]-p0[0], p1[1]-p0[1], p1[2]-p0[2]
            wx, wy, wz = p2[0]-p0[0], p2[1]-p0[1], p2[2]-p0[2]
            cx, cy, cz = uy*wz-uz*wy, uz*wx-ux*wz, ux*wy-uy*wx
            area3d += 0.5 * math.sqrt(cx*cx + cy*cy + cz*cz)
            u0, u1, u2 = uvs[va], uvs[vb_i], uvs[vc]
            area_uv += 0.5 * abs((u1[0]-u0[0])*(u2[1]-u0[1]) - (u1[1]-u0[1])*(u2[0]-u0[0]))
    return area3d, area_uv

for label, fp, ss in [
    ("DONOR_CAM", os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr"), 0x00005DAB & rsc8.SYSTEM_SIZE_MASK),
    ("PART009", os.path.join(IMP, "donor_big", "prefab_am_chickee_part009.#dr"), 21840),
    ("PART013", os.path.join(IMP, "donor_big", "prefab_am_chickee_part013.#dr"), 87024),
]:
    r = zdr.Resource(open(fp, "rb").read(), ss)
    dr = zdr.Drawable(r)
    b0 = r.sp(0xB0)
    arr0 = r.sp(b0)
    print(f"\n=== {label} (LOD 0 geometries) ===")
    for gi, g in enumerate(dr.lods[0][0].geometries):
        a3, auv = decode_geom(r, g)
        stored = struct.unpack_from("<f", r.sys, arr0 + gi * 16)[0]
        ratio = stored / a3 if a3 > 0 else 0
        texel = a3 / auv if auv > 1e-9 else 0
        print(f"  g[{gi}]: stored={stored:9.5f} | area3d={a3:9.5f} (stored/a3={ratio:.3f}) | area_uv={auv:9.5f} | a3/auv={texel:9.3f}")
