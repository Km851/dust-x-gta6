import os, struct, sys

BASE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6"
IMP = os.path.join(BASE, "cs2_map_import")
VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"
STREAM = os.path.join(VODKA, "mods", "stream")
sys.path.insert(0, IMP)
import zdr, rsc8, map_types, drawable_write

# 1. Check play.log for any error/warn/dust2/zdr/ztyp/rsc8/am_electronics
print("=== 1. PLAY.LOG RELEVANT LINES ===")
plog = open(os.path.join(VODKA, "play.log"), errors="ignore").read().splitlines()
print(f"play.log lines: {len(plog)}")
for l in plog:
    ll = l.lower()
    if any(k in ll for k in ["dust2", "electronics", "zdr", "ztyp", "error", "assert", "corrupt", "rsc8", "invalid", "fail", "draw", "stream", "addon"]):
        print(" ", l[:160])

# 2. Check am_electronics.ztyp vs donor!
print("\n=== 2. AM_ELECTRONICS.ZTYP HEADER & FLAGS ===")
ztyp = open(os.path.join(STREAM, "am_electronics.ztyp"), "rb").read()
m, v, sf, gf = struct.unpack_from("<4I", ztyp, 0)
print(f"  magic=0x{m:08X} ver={v} sf=0x{sf:08X} (sys_size={sf & rsc8.SYSTEM_SIZE_MASK}) gf=0x{gf:08X} (gfx_size={gf & rsc8.GRAPHICS_SIZE_MASK}) total_len={len(ztyp)}")

# 3. Check cs2_dust2_custom.zdr RSC8 header & flags & EVERY field!
print("\n=== 3. CS2_DUST2_CUSTOM.ZDR HEADER, FLAGS, +0xB0, +0xC8 ===")
zdr_b = open(os.path.join(STREAM, "addon", "cs2_dust2_custom.zdr"), "rb").read()
m2, v2, sf2, gf2 = struct.unpack_from("<4I", zdr_b, 0)
sys_sz = sf2 & rsc8.SYSTEM_SIZE_MASK
gfx_sz = gf2 & rsc8.GRAPHICS_SIZE_MASK
print(f"  magic=0x{m2:08X} ver={v2} sf=0x{sf2:08X} (sys={sys_sz}) gf=0x{gf2:08X} (gfx={gfx_sz}) total={len(zdr_b)}")
print(f"  donor flags: sys=0x00005DAB gfx=0x00011D71")
print(f"  sf2 high bits=0x{sf2 & ~rsc8.SYSTEM_SIZE_MASK:08X} vs donor=0x{0x00005DAB & ~rsc8.SYSTEM_SIZE_MASK:08X}")
print(f"  gf2 high bits=0x{gf2 & ~rsc8.GRAPHICS_SIZE_MASK:08X} vs donor=0x{0x00011D71 & ~rsc8.GRAPHICS_SIZE_MASK:08X}")

# 4. Check what rsc8.py does for gfx_flags when gfx > 1 MiB or > 2 MiB!!
print("\n=== 4. rsc8.py SOURCE ===")
print(open(os.path.join(IMP, "rsc8.py"), errors="ignore").read())
