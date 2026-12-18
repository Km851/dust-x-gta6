"""Exhaustive structural diff between V1 (KNOWN VISIBLE) and V2 (INVISIBLE) .zdr & .ztyp!"""
import os, struct, subprocess, sys, tempfile

BASE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6"
IMP = os.path.join(BASE, "cs2_map_import")
STREAM = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"
sys.path.insert(0, IMP)
import zdr, rsc8, map_types

tmp = tempfile.mkdtemp(prefix="d2_cmp2_")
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

v1 = open(os.path.join(tmp, "addon", "cs2_dust2_custom.zdr"), "rb").read()
v2 = open(os.path.join(STREAM, "addon", "cs2_dust2_custom.zdr"), "rb").read()

_, _, sf1, gf1 = struct.unpack_from("<4I", v1, 0)
_, _, sf2, gf2 = struct.unpack_from("<4I", v2, 0)
s1, s2 = sf1 & rsc8.SYSTEM_SIZE_MASK, sf2 & rsc8.SYSTEM_SIZE_MASK
r1 = zdr.Resource(v1[16:], s1)
r2 = zdr.Resource(v2[16:], s2)

print(f"sys lengths: v1={len(r1.sys)} v2={len(r2.sys)} | gfx lengths: v1={len(r1.gfx)} v2={len(r2.gfx)}")

# Diff every 4-byte word in sys!
diffs = []
for off in range(0, min(len(r1.sys), len(r2.sys)), 4):
    w1 = struct.unpack_from("<I", r1.sys, off)[0]
    w2 = struct.unpack_from("<I", r2.sys, off)[0]
    if w1 != w2:
        diffs.append((off, w1, w2))
print(f"Total 4-byte sys diffs: {len(diffs)}")
for off, w1, w2 in diffs[:80]:
    f1 = struct.unpack("<f", struct.pack("<I", w1))[0]
    f2 = struct.unpack("<f", struct.pack("<I", w2))[0]
    print(f"  sys+0x{off:04X}: v1=0x{w1:08X} ({f1:10.4g})  ->  v2=0x{w2:08X} ({f2:10.4g})")

# Also inspect first 5 verts of LOD0 g[0] in V1 vs V2 (pos, nrm, color, uv)
for label, r in [("V1", r1), ("V2", r2)]:
    dr = zdr.Drawable(r)
    g0 = dr.lods[0][0].geometries[0]
    vb = g0.vb.data
    print(f"\n=== {label} LOD0 g0 VB header (first 128B) ===")
    print("  words 0..23:", [hex(zdr.u32(r.gfx, vb + k*4)) for k in range(24) if zdr.u32(r.gfx, vb + k*4) != 0])
    print("  slots:", g0.slots)
    for s, off, sz, enc in g0.slots:
        sample = r.gfx[vb + off : vb + off + min(sz * 3, 24)]
        print(f"    slot {s:2d} (off={off:6d} sz={sz} enc={enc}): {sample.hex()}")
    ib = g0.ib.data
    print(f"  IB first 3 cluster entries:")
    for ci in range(3):
        c0, c1, c2, c3 = struct.unpack_from("<4I", r.gfx, ib + 12 + ci * 16)
        rad = struct.unpack("<e", struct.pack("<H", c0 >> 16))[0]
        cx = ((c2 & 0xFFF) - 2048) / 16.0
        cy = (((c2 >> 12) & 0xFFF) - 2048) / 16.0
        cz = ((c3 & 0xFFF) - 2048) / 16.0
        print(f"    cl[{ci}]: nv={(c0&0x7F)+1} nt={((c0>>7)&0x7F)+1} r={rad:.2f} c=({cx:.2f},{cy:.2f},{cz:.2f}) fref={c1&0xFFFF} ftri={c1>>16}")
