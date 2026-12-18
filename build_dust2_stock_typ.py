"""Build de_dust2_gta6.obj -> mods/stream/addon/cs2_dust2_custom.zdr + mods/stream/am_electronics.ztyp
using VISE's --stock-typ mode (bypasses the failing MapTypesStore add-on request in VISE v0.7.1)
and patches cs2_dust2_custom's CBaseArchetypeDef bounds + LOD distances so the 112m x 133m map never culls.
"""
import math
import os
import struct
import subprocess
import sys

BASE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6"
IMP = os.path.join(BASE, "cs2_map_import")
OUT_OBJ = os.path.join(IMP, "de_dust2_gta6.obj")
DONOR_DR = os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr")
DONOR_TYP = os.path.join(IMP, "donor", "am_electronics.#typ")
STREAM_OUT = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"

sys.path.insert(0, IMP)
import map_types
import rsc8
import zdr


def main():
    assert os.path.exists(OUT_OBJ), f"Missing {OUT_OBJ}"
    assert os.path.exists(DONOR_DR), f"Missing {DONOR_DR}"
    assert os.path.exists(DONOR_TYP), f"Missing {DONOR_TYP}"

    # Remove old failing add-on .ztyp so vise-vfs doesn't try MapTypesStore add-on request
    old_addon_ztyp = os.path.join(STREAM_OUT, "addon", "cs2_dust2_custom.ztyp")
    if os.path.exists(old_addon_ztyp):
        os.remove(old_addon_ztyp)
        print("Removed old failing add-on ztyp:", old_addon_ztyp)

    # Read transformed OBJ bounds
    txs, tys, tzs = [], [], []
    with open(OUT_OBJ, "r", errors="ignore") as f:
        for line in f:
            if line.startswith("v "):
                a = line.split()
                txs.append(float(a[1]))
                tys.append(float(a[2]))
                tzs.append(float(a[3]))

    palette_args = [
        "sand_floor=1,4",
        "ramp_sand=2,3",
        "wall_base=2,4",
        "wall_upper=0,1",
        "roof_stone=1,1",
        "ceiling_dark=0,3",
        "crate_wood=2,0",
        "door_trim=3,0",
    ]

    # Run stream_prop.py with --stock-typ (writes mods/stream/am_electronics.ztyp + addon/cs2_dust2_custom.zdr)
    cmd = [
        sys.executable, "-I", os.path.join(IMP, "stream_prop.py"),
        "--obj", OUT_OBJ,
        "--name", "cs2_dust2_custom",
        "--out", STREAM_OUT,
        "--donor-dr", DONOR_DR,
        "--donor-typ", DONOR_TYP,
        "--lod-dist", "250,450,700,9998",
        "--stock-typ",
        "--palette", *palette_args,
    ]
    print("Running stream_prop.py --stock-typ ...")
    r = subprocess.run(cmd, capture_output=True, text=True)
    print("rc:", r.returncode)
    if r.stdout:
        print(r.stdout.strip())
    if r.stderr:
        print("STDERR:", r.stderr.strip())
    if r.returncode != 0:
        sys.exit(r.returncode)

    # Patch cs2_dust2_custom archetype bounds & LOD distances inside mods/stream/am_electronics.ztyp
    ztyp_path = os.path.join(STREAM_OUT, "am_electronics.ztyp")
    raw = open(ztyp_path, "rb").read()
    magic, ver, sys_flags, gfx_flags = struct.unpack_from("<4I", raw, 0)
    sys_size = sys_flags & rsc8.SYSTEM_SIZE_MASK
    assert magic == rsc8.MAGIC, f"Bad RSC8 magic: {magic:#x}"
    sys_data = bytearray(raw[rsc8.HEADER_SIZE : rsc8.HEADER_SIZE + sys_size])
    gfx_data = raw[rsc8.HEADER_SIZE + sys_size :]

    m = map_types.Meta(sys_data)
    arr, ptrs = map_types._archetypes(m)
    p = map_types._find(m, ptrs, "cs2_dust2_custom")
    assert p is not None, "cs2_dust2_custom not found in am_electronics.ztyp!"
    at = m.where(p)
    _, fields = m.structs[map_types.meta_hash("CBaseArchetypeDef")]

    bb_min = (min(txs) - 2.0, min(tys) - 2.0, min(tzs) - 2.0)
    bb_max = (max(txs) + 2.0, max(tys) + 2.0, max(tzs) + 2.0)
    bs_c = tuple(0.5 * (bb_min[k] + bb_max[k]) for k in range(3))
    bs_r = max(math.dist((x, y, z), bs_c) for x, y, z in [bb_min, bb_max])

    struct.pack_into("<3f", m.s, at + fields[map_types.meta_hash("bbMin")][0], *bb_min)
    struct.pack_into("<3f", m.s, at + fields[map_types.meta_hash("bbMax")][0], *bb_max)
    struct.pack_into("<3f", m.s, at + fields[map_types.meta_hash("bsCentre")][0], *bs_c)
    struct.pack_into("<f", m.s, at + fields[map_types.meta_hash("bsRadius")][0], bs_r)
    struct.pack_into("<f", m.s, at + fields[map_types.meta_hash("lodDist")][0], 600.0)
    struct.pack_into("<f", m.s, at + fields[map_types.meta_hash("hdTextureDist")][0], 300.0)

    patched = rsc8.resource(bytes(m.s), gfx_data, sys_flags, gfx_flags)
    with open(ztyp_path, "wb") as f:
        f.write(patched)

    # Verify round-trip parse of both am_electronics.ztyp and addon/cs2_dust2_custom.zdr
    zdr_path = os.path.join(STREAM_OUT, "addon", "cs2_dust2_custom.zdr")
    zp = open(ztyp_path, "rb").read()
    zd = open(zdr_path, "rb").read()
    _, _, sf1, _ = struct.unpack_from("<4I", zp, 0)
    _, _, sf2, _ = struct.unpack_from("<4I", zd, 0)
    s1 = sf1 & rsc8.SYSTEM_SIZE_MASK
    s2 = sf2 & rsc8.SYSTEM_SIZE_MASK
    m2 = map_types.Meta(zp[16 : 16 + s1])
    _, ptrs2 = map_types._archetypes(m2)
    found_custom = map_types._find(m2, ptrs2, "cs2_dust2_custom") is not None
    found_donor = map_types._find(m2, ptrs2, "prop_am_camera_action_01a") is not None
    dr = zdr.Drawable(zdr.Resource(zd[16:], s2))

    print("\n=== VERIFICATION ===")
    print(f"am_electronics.ztyp: {len(zp)} bytes, archetypes={len(ptrs2)}, custom={found_custom}, donor={found_donor}")
    print(f"addon/cs2_dust2_custom.zdr: {len(zd)} bytes, shaders={dr.shader_count}, lods={[len(l) if l else 0 for l in dr.lods]}")
    print(f"Patched bounds: bsCentre={tuple(round(v,2) for v in bs_c)} bsRadius={bs_r:.2f}m lodDist=600.0m")

    # List everything in mods/stream to make sure no stale files remain
    print("\n=== mods/stream tree ===")
    for root, _, files in os.walk(STREAM_OUT):
        for fn in files:
            fp = os.path.join(root, fn)
            print(" ", os.path.relpath(fp, STREAM_OUT), f"({os.path.getsize(fp)} B)")


if __name__ == "__main__":
    main()
