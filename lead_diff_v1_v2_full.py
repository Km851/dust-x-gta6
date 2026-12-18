"""Diff v1 (known-visible stream_prop.py build) vs v2 (currently invisible build_dust2_v2.py)
at EVERY level: RSC8 header, Drawable header, Model, Geometry desc, VB header, IB header, +0xB0, +0xC8, ztyp!
"""
import os, struct, subprocess, sys, tempfile

BASE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6"
IMP = os.path.join(BASE, "cs2_map_import")
STREAM = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"
sys.path.insert(0, IMP)
import zdr, rsc8, map_types

# Build v1 into a temp folder (read-only on live mods/stream!)
tmp = tempfile.mkdtemp(prefix="d2_v1_cmp_")
cmd = [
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
]
r = subprocess.run(cmd, capture_output=True, text=True)
print("v1 build rc:", r.returncode)
if r.returncode != 0:
    print(r.stdout, r.stderr)
    sys.exit(1)

def inspect_zdr(label, path):
    raw = open(path, "rb").read()
    magic, ver, sf, gf = struct.unpack_from("<4I", raw, 0)
    ss = sf & rsc8.SYSTEM_SIZE_MASK
    gs = gf & rsc8.GRAPHICS_SIZE_MASK
    res = zdr.Resource(raw[16:], ss)
    dr = zdr.Drawable(res)
    print(f"\n=== {label} ({len(raw):,} B) ===")
    print(f"  RSC8: ver={ver} sf=0x{sf:08X} (sys={ss}) gf=0x{gf:08X} (gfx={gs})")
    print(f"  Drawable: bmin={tuple(round(x,2) for x in dr.bmin)} bmax={tuple(round(x,2) for x in dr.bmax)} rad={dr.radius:.2f}")
    print(f"  LOD dists: {struct.unpack_from('<4f', res.sys, 112)}")
    g0 = dr.lods[0][0].geometries[0]
    fmt = g0.format
    fword = zdr.u32(res.sys, fmt + 0x138)
    d8, d12 = struct.unpack_from("<2I", res.sys, g0.desc + 8)
    print(f"  LOD0 g[0]: verts={g0.vertices} fmt+0x138=0x{fword:08X} (v={fword>>10}, w={(fword>>4)&0x3F}, fl={fword&0xF})")
    print(f"    desc+8=0x{d8:08X} (nc={d8&0xFFFF}, tris={d8>>16}) desc+12=0x{d12:08X} (refs={d12>>8})")
    print(f"    vb_cnt={g0.vb.count} ib_cnt={g0.ib.count} shader={dr.lods[0][0].shaders[0]}")
    # IB header
    ib0, ib1, ib2 = struct.unpack_from("<3I", res.gfx, g0.ib.data)
    print(f"    IB head: 0x{ib0:08X} (nc={ib0&0xFFFF}) tris={ib1} refs={ib2}")
    # VB header
    lo = struct.unpack_from("<3f", res.gfx, g0.vb.data + 96)
    axes = zdr.u32(res.gfx, g0.vb.data + 108)
    sc = struct.unpack_from("<3f", res.gfx, g0.vb.data + 112)
    uv_sc = zdr.f32(res.gfx, g0.vb.data + 124)
    print(f"    VB lo={tuple(round(x,3) for x in lo)} axes={axes} sc={tuple(round(x,6) for x in sc)} uv_sc={uv_sc}")
    # +0xB0
    b0 = res.sp(0xB0)
    arr0 = res.sp(b0)
    print(f"    +0xB0 arr0[0..3]: {[round(struct.unpack_from('<f', res.sys, arr0 + k*16)[0], 5) for k in range(4)]}")
    # Shader 0 texture keys
    sh0 = res.sp(res.sp(dr.group + 16))
    tl = res.sp(sh0 + 16)
    print(f"    shader0 records: {[(hex(k), hex(zdr.u64(res.sys, v+8)) if v else None) for k, v in __import__('drawable_write').texture_records(res, sh0).items()]}")

inspect_zdr("V1 (KNOWN VISIBLE)", os.path.join(tmp, "addon", "cs2_dust2_custom.zdr"))
inspect_zdr("V2 (CURRENTLY INVISIBLE!)", os.path.join(STREAM, "addon", "cs2_dust2_custom.zdr"))

# Also diff ztyp flags/fields!
for label, zp in [("V1 ZTYP", os.path.join(tmp, "am_electronics.ztyp")), ("V2 ZTYP", os.path.join(STREAM, "am_electronics.ztyp"))]:
    raw = open(zp, "rb").read()
    _, v, sf, gf = struct.unpack_from("<4I", raw, 0)
    ss = sf & rsc8.SYSTEM_SIZE_MASK
    m = map_types.Meta(raw[16:16+ss])
    _, ptrs = map_types._archetypes(m)
    p = map_types._find(m, ptrs, "cs2_dust2_custom")
    at = m.where(p)
    _, fields = m.structs[map_types.meta_hash("CBaseArchetypeDef")]
    bbmin = struct.unpack_from("<3f", m.s, at + fields[map_types.meta_hash("bbMin")][0])
    bbmax = struct.unpack_from("<3f", m.s, at + fields[map_types.meta_hash("bbMax")][0])
    bsr = struct.unpack_from("<f", m.s, at + fields[map_types.meta_hash("bsRadius")][0])[0]
    ld = struct.unpack_from("<f", m.s, at + fields[map_types.meta_hash("lodDist")][0])[0]
    flags = struct.unpack_from("<I", m.s, at + fields[map_types.meta_hash("flags")][0])[0]
    print(f"\n=== {label} ===")
    print(f"  ver={v} sf=0x{sf:08X} gf=0x{gf:08X} len={len(raw)} archetypes={len(ptrs)}")
    print(f"  flags=0x{flags:08X} bbMin={tuple(round(x,1) for x in bbmin)} bbMax={tuple(round(x,1) for x in bbmax)} r={bsr:.2f} lod={ld:.1f}")
