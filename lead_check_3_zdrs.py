import os, struct, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
STREAM = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"
sys.path.insert(0, IMP)
import zdr, rsc8

for nm in ("cs2_dust2_custom", "cs2_dust2_dbl", "cs2_dust2_v1raw"):
    p = os.path.join(STREAM, "addon", nm + ".zdr")
    raw = open(p, "rb").read()
    magic, ver, sf, gf = struct.unpack_from("<4I", raw, 0)
    ss = sf & rsc8.SYSTEM_SIZE_MASK
    gs = gf & rsc8.GRAPHICS_SIZE_MASK
    res = zdr.Resource(raw[16:], ss)
    dr = zdr.Drawable(res)
    g0 = dr.lods[0][0].geometries[0]
    b0 = res.sp(0xB0)
    arr0 = res.sp(b0)
    b0_f = [round(struct.unpack_from("<f", res.sys, arr0 + k * 16)[0], 5) for k in range(3)]
    c8 = res.sp(0xC8)
    c8_r = round(struct.unpack_from("<f", res.sys, c8 + 20)[0], 4)
    d8, d12 = struct.unpack_from("<2I", res.sys, g0.desc + 8)
    print(f"{nm:18s}: size={len(raw):>9,d} sys={ss} gfx={gs:>9,d} (len_ok={len(raw)==16+ss+gs})")
    print(f"   verts={g0.vertices:5d} tris={d8>>16:5d} nc={d8&0xFFFF:3d} refs={d12>>8:5d} ib_cnt={g0.ib.count:5d} +0xB0={b0_f} +0xC8_r={c8_r}")
