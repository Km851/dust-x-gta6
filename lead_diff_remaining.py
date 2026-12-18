import os, struct, subprocess, sys, tempfile

BASE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6"
IMP = os.path.join(BASE, "cs2_map_import")
STREAM = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"
sys.path.insert(0, IMP)
import zdr, rsc8, map_types

# 1. Rebuild V1 ztyp+zdr into temp using exact build_dust2_stock_typ.py logic
tmp = tempfile.mkdtemp(prefix="d2_v1_exact_")
subprocess.run([
    sys.executable, "-I", os.path.join(IMP, "stream_prop.py"),
    "--obj", os.path.join(IMP, "de_dust2_gta6.obj"),
    "--name", "cs2_dust2_custom",
    "--out", tmp,
    "--donor-dr", os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr"),
    "--donor-typ", os.path.join(IMP, "donor", "am_electronics.#typ"),
    "--lod-dist", "250,450,700,9998",
    "--stock-typ",
    "--palette", "sand_floor=1,4", "ramp_sand=2,3", "wall_base=2,4", "wall_upper=0,1",
    "roof_stone=1,1", "ceiling_dark=0,3", "crate_wood=2,0", "door_trim=3,0",
], check=True, capture_output=True)

# Compare V1 ZDR vs V2 ZDR remaining diffs (index 80..end)
v1 = open(os.path.join(tmp, "addon", "cs2_dust2_custom.zdr"), "rb").read()
v2 = open(os.path.join(STREAM, "addon", "cs2_dust2_custom.zdr"), "rb").read()
_, _, sf1, _ = struct.unpack_from("<4I", v1, 0)
_, _, sf2, _ = struct.unpack_from("<4I", v2, 0)
r1 = zdr.Resource(v1[16:], sf1 & rsc8.SYSTEM_SIZE_MASK)
r2 = zdr.Resource(v2[16:], sf2 & rsc8.SYSTEM_SIZE_MASK)

diffs = [(off, struct.unpack_from("<I", r1.sys, off)[0], struct.unpack_from("<I", r2.sys, off)[0])
         for off in range(0, len(r1.sys), 4)
         if struct.unpack_from("<I", r1.sys, off)[0] != struct.unpack_from("<I", r2.sys, off)[0]]
print(f"=== ZDR sys diffs 80..{len(diffs)} ===")
for off, w1, w2 in diffs[80:]:
    print(f"  sys+0x{off:04X}: v1=0x{w1:08X} -> v2=0x{w2:08X}")

# 2. Byte-diff V1 ztyp vs V2 ztyp!
zt1 = open(os.path.join(tmp, "am_electronics.ztyp"), "rb").read()
zt2 = open(os.path.join(STREAM, "am_electronics.ztyp"), "rb").read()
print(f"\n=== ZTYP byte diff: len1={len(zt1)} len2={len(zt2)} ===")
zdiffs = [(off, struct.unpack_from("<I", zt1, off)[0], struct.unpack_from("<I", zt2, off)[0])
          for off in range(0, min(len(zt1), len(zt2)), 4)
          if struct.unpack_from("<I", zt1, off)[0] != struct.unpack_from("<I", zt2, off)[0]]
print(f"Total 4-byte ZTYP diffs: {len(zdiffs)}")
for off, w1, w2 in zdiffs[:30]:
    f1 = struct.unpack("<f", struct.pack("<I", w1))[0]
    f2 = struct.unpack("<f", struct.pack("<I", w2))[0]
    print(f"  ztyp+0x{off:06X}: v1=0x{w1:08X} ({f1:8.3g}) -> v2=0x{w2:08X} ({f2:8.3g})")

# 3. Check ALL archetype fields of cs2_dust2_custom in V2 ZTYP
_, _, zsf, _ = struct.unpack_from("<4I", zt2, 0)
m = map_types.Meta(zt2[16:16+(zsf & rsc8.SYSTEM_SIZE_MASK)])
_, ptrs = map_types._archetypes(m)
p = map_types._find(m, ptrs, "cs2_dust2_custom")
at = m.where(p)
_, fields = m.structs[map_types.meta_hash("CBaseArchetypeDef")]
print("\n=== V2 ZTYP CBaseArchetypeDef for cs2_dust2_custom ===")
for fname in ["lodDist", "flags", "specialAttribute", "bbMin", "bbMax", "bsCentre", "bsRadius", "hdTextureDist", "name", "textureDictionary", "physicsDictionary", "assetName", "assetType"]:
    h = map_types.meta_hash(fname)
    if h in fields:
        foff, ftype = fields[h]
        if fname in ("bbMin", "bbMax", "bsCentre"):
            val = tuple(round(x, 2) for x in struct.unpack_from("<3f", m.s, at + foff))
        elif fname in ("lodDist", "bsRadius", "hdTextureDist"):
            val = round(struct.unpack_from("<f", m.s, at + foff)[0], 2)
        else:
            val = hex(struct.unpack_from("<I", m.s, at + foff)[0])
        print(f"  {fname:20s} (+0x{foff:02X}): {val}")
