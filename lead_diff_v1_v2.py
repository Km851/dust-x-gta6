import os, struct, sys

BASE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6"
IMP = os.path.join(BASE, "cs2_map_import")
STREAM = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"
sys.path.insert(0, IMP)
import zdr, rsc8, map_types

# 1. Check current cs2_dust2_custom.zdr & am_electronics.ztyp
zdr_p = os.path.join(STREAM, "addon", "cs2_dust2_custom.zdr")
ztyp_p = os.path.join(STREAM, "am_electronics.ztyp")

raw = open(zdr_p, "rb").read()
magic, ver, sf, gf = struct.unpack_from("<4I", raw, 0)
res = zdr.Resource(raw[16:], sf & rsc8.SYSTEM_SIZE_MASK)
dr = zdr.Drawable(res)
print(f"CURRENT ZDR: size={len(raw)} sys={sf & rsc8.SYSTEM_SIZE_MASK} gfx={gf & rsc8.GRAPHICS_SIZE_MASK} (actual gfx={len(res.gfx)})")
print(f"  bmin={dr.bmin} bmax={dr.bmax} rad={dr.radius:.2f}")
for li, lod in enumerate(dr.lods):
    if lod:
        m0 = lod[0]
        for gi, g in enumerate(m0.geometries):
            print(f"  LOD {li} g[{gi}]: verts={g.vertices} ib_cnt={g.ib.count} vb_cnt={g.vb.count} shader={m0.shaders[gi]}")

# 2. Check stream_prop.py to see what v1 did differently!
print("\n=== stream_prop.py ===")
print(open(os.path.join(IMP, "stream_prop.py"), encoding="utf-8", errors="ignore").read())
