"""Extract a large static structure drawable from coastline.rpf + coastline.#typ
and inspect how RAGE 9 stores bounds, culling, shaders, and clusters on a BIG building/structure prop!
Also inspect de_dust2_embree.obj thoroughly to check if the source OBJ itself has messed-up faces/winding/scales.
"""
import math, os, struct, subprocess, sys

OR_EXE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
GAME = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"
IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
DONOR_BIG = os.path.join(IMP, "donor_big")
os.makedirs(DONOR_BIG, exist_ok=True)

sys.path.insert(0, IMP)
import zdr, rsc8, map_types

# 1. Extract coastline.#typ and prefab_am_chickee_part009.#dr & prefab_am_chickee_part013.#dr
for rel in [
    "levels.rpf/levels/americas/props/structures/coastline_metadata.rpf/coastline.#typ",
    "levels.rpf/levels/americas/props/structures/coastline.rpf/prefab_am_chickee_part009.#dr",
    "levels.rpf/levels/americas/props/structures/coastline.rpf/prefab_am_chickee_part013.#dr",
]:
    r = subprocess.run([OR_EXE, "--game", GAME, "extract", rel, "-o", DONOR_BIG], capture_output=True, text=True)
    r2 = subprocess.run([OR_EXE, "--game", GAME, "info", rel], capture_output=True, text=True)
    print(f"=== {rel.split('/')[-1]} ===")
    print("extract:", (r.stdout + r.stderr).strip())
    print("info:", (r2.stdout + r2.stderr).strip())

# 2. Inspect coastline.#typ archetypes (find the largest one!)
typ_path = os.path.join(DONOR_BIG, "coastline.#typ")
typ_raw = open(typ_path, "rb").read()
m = map_types.Meta(typ_raw)
arr, ptrs = map_types._archetypes(m)
_, fields = m.structs[map_types.meta_hash("CBaseArchetypeDef")]
print(f"\n=== coastline.#typ ({len(ptrs)} archetypes) ===")
for idx, p in enumerate(ptrs):
    at = m.where(p)
    nm = struct.unpack_from("<I", m.s, at + fields[map_types.meta_hash("name")][0])[0]
    rad = struct.unpack_from("<f", m.s, at + fields[map_types.meta_hash("bsRadius")][0])[0]
    lod = struct.unpack_from("<f", m.s, at + fields[map_types.meta_hash("lodDist")][0])[0]
    bmin = struct.unpack_from("<3f", m.s, at + fields[map_types.meta_hash("bbMin")][0])
    bmax = struct.unpack_from("<3f", m.s, at + fields[map_types.meta_hash("bbMax")][0])
    flg = struct.unpack_from("<I", m.s, at + fields[map_types.meta_hash("flags")][0])[0]
    ph = struct.unpack_from("<I", m.s, at + fields[map_types.meta_hash("physicsDictionary")][0])[0]
    print(f"  [{idx:2d}] name=0x{nm:08X} r={rad:6.2f}m lod={lod:6.1f}m flags=0x{flg:08X} phys=0x{ph:08X} box=({bmin[0]:.1f},{bmin[1]:.1f},{bmin[2]:.1f})..({bmax[0]:.1f},{bmax[1]:.1f},{bmax[2]:.1f})")

# 3. Also check if Prop_Am_Camera_Action_01a's +0xC8 bound is a phBoundBox/BVH and inspect prefab_am_chickee_part009.#dr!
for fn in ["prefab_am_chickee_part009.#dr", "prefab_am_chickee_part013.#dr"]:
    fp = os.path.join(DONOR_BIG, fn)
    if not os.path.exists(fp):
        continue
    raw = open(fp, "rb").read()
    # We need exact sys_size from openrage info; parse or search? Let's inspect info output above first.
    print(f"\nFile {fn}: {len(raw)} bytes")
