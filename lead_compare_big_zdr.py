"""Inspect prefab_am_chickee_part009.#dr & prefab_am_chickee_part013.#dr:
Verify EXACT RAGE 9 multi-meter prop format:
- +0xC8 bound struct
- +0xB0 table
- IB cluster table (c0, c1, c2, c3) vs actual decoded cluster vertex centers & radii!
This will immediately reveal why our 112m map only rendered when looking one way and looked garbled!
"""
import math, os, struct, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
DONOR_BIG = os.path.join(IMP, "donor_big")
sys.path.insert(0, IMP)
import zdr

def decode_verts(res, g):
    vb = g.vb.data
    lo = struct.unpack_from("<3f", res.gfx, vb + 96)
    axes = struct.unpack_from("<I", res.gfx, vb + 108)[0]
    sc = struct.unpack_from("<3f", res.gfx, vb + 112)
    pos_slot = [x for x in g.slots if x[0] == 0][0]
    nverts = g.vertices
    verts = []
    if pos_slot[2] == 12 and pos_slot[3] == 6:
        for i in range(nverts):
            verts.append(struct.unpack_from("<3f", res.gfx, vb + pos_slot[1] + i * 12))
    else:
        for i in range(nverts):
            q = struct.unpack_from("<Q", res.gfx, vb + pos_slot[1] + i * 8)[0]
            parts = [(q >> 8) & 0xFFFFFF, (q & 0xFF) | (((q >> 32) & 0xFFFF) << 8), (q >> 48) & 0xFFFF]
            p = [lo[k] + sc[k] * parts[k] for k in range(3)]
            if axes == 0:
                verts.append((p[2], p[1], p[0]))
            elif axes == 1:
                verts.append((p[1], p[2], p[0]))
            else:
                verts.append((p[0], p[1], p[2]))
    return verts

for fn, sys_sz in [("prefab_am_chickee_part009.#dr", 21811), ("prefab_am_chickee_part013.#dr", 87040)]:
    fp = os.path.join(DONOR_BIG, fn)
    raw = open(fp, "rb").read()
    # Find exact sys_size: drawable.name or page size multiple (multiples of 4096 or 256, or match exact info: 21.3K / 85.0K)
    # Actually openrage info printed "21.3K system, 120.4K graphics" -> 21.3*1024 = 21811 -> try exact sys size from first 0x60000000 pointer?
    # Let's detect exact sys_size by finding where gfx starts (aligned to 4096 or 1024 or 512)
    # Wait: total len(raw) = 145168 for part009. 145168 - 21.3*1024 -> 145168 = 0x23710 -> 21808? Wait 21808 + 123360 = 145168.
    # Let's check exact RSC8 sizes via openrage! Actually sys_size is always a multiple of 16; wait: let's scan for exact sys_size using `zdr.Drawable`!
    found_ss = None
    for cand in range(4096, len(raw), 16):
        if abs(cand - sys_sz) > 2048:
            continue
        try:
            r = zdr.Resource(raw, cand)
            dr = zdr.Drawable(r)
            if dr.lods[0] and len(dr.lods[0][0].geometries) > 0:
                g0 = dr.lods[0][0].geometries[0]
                if g0.ib.data is not None and g0.ib.data + 12 <= len(r.gfx):
                    h0 = struct.unpack_from("<I", r.gfx, g0.ib.data)[0]
                    if (h0 & 0x80000000) and (h0 & 0xFFFF) < 5000:
                        found_ss = cand
                        break
        except Exception:
            pass
    print(f"\n================ {fn} (len={len(raw)}, detected sys_size={found_ss}) ================")
    if found_ss is None:
        continue
    r = zdr.Resource(raw, found_ss)
    dr = zdr.Drawable(r)
    S = r.sys
    print(f"name={dr.name} bmin={tuple(round(x,2) for x in dr.bmin)} bmax={tuple(round(x,2) for x in dr.bmax)} rad={dr.radius:.2f}")
    print(f"lodDist={struct.unpack_from('<4f', S, 112)} shader_count={dr.shader_count}")
    for ptr_off in [0x08, 0x18, 0xA8, 0xB0, 0xC8]:
        tgt = r.sp(ptr_off)
        print(f"  +0x{ptr_off:02X} -> {hex(tgt) if tgt is not None else 'None'}")
        if ptr_off == 0xC8 and tgt is not None:
            print("    +0xC8 u32:", [hex(x) for x in struct.unpack_from("<16I", S, tgt)])
            print("    +0xC8 f32:", [round(x, 3) if abs(x) < 1e4 else "big" for x in struct.unpack_from("<16f", S, tgt)])
    g0 = dr.lods[0][0].geometries[0]
    verts = decode_verts(r, g0)
    xs, ys, zs = zip(*verts)
    print(f"  g0 nverts={len(verts)} decoded X=[{min(xs):.2f},{max(xs):.2f}] Y=[{min(ys):.2f},{max(ys):.2f}] Z=[{min(zs):.2f},{max(zs):.2f}]")
    ib = g0.ib.data
    h0, atris, arefs = struct.unpack_from("<3I", r.gfx, ib)
    nc = h0 & 0xFFFF
    print(f"  g0 IB: flags=0x{h0:08X} nc={nc} tris={atris} refs={arefs}")
    r_start = ib + 12 + nc * 16 + atris * 4
    for ci in range(min(nc, 8)):
        c0, c1, c2, c3 = struct.unpack_from("<4I", r.gfx, ib + 12 + ci * 16)
        nv = (c0 & 0x7F) + 1
        nt = ((c0 >> 7) & 0x7F) + 1
        rad_h = struct.unpack("<e", struct.pack("<H", c0 >> 16))[0]
        fref = c1 & 0xFFFF
        # Compute ACTUAL bounding center & radius of vertices referenced by this cluster!
        pts = [verts[struct.unpack_from("<H", r.gfx, r_start + (fref + k) * 2)[0]] for k in range(nv)]
        lo = [min(p[k] for p in pts) for k in range(3)]
        hi = [max(p[k] for p in pts) for k in range(3)]
        mid = [(lo[k] + hi[k]) / 2.0 for k in range(3)]
        real_rad = max(math.dist(p, mid) for p in pts)
        # Decode c2, c3 as 12-bit ints
        s0 = (c2 & 0xFFF) - 2048
        s1 = ((c2 >> 12) & 0xFFF) - 2048
        s2 = (c3 & 0xFFF) - 2048
        print(f"  cl[{ci}]: nv={nv} nt={nt} stored_r={rad_h:.3f} real_r={real_rad:.3f} | real_mid=({mid[0]:6.2f},{mid[1]:6.2f},{mid[2]:6.2f}) | c2=0x{c2:08X} c3=0x{c3:08X} -> s/16=({s0/16:6.2f},{s1/16:6.2f},{s2/16:6.2f}) c2_hi={(c2>>24):02x} c3_hi={(c3>>12):05x}")
