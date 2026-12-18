"""Extract exact dimensions (bbMin, bbMax, physicsDictionary) of real GTA VI colliding props
from GTA VI's #typ metadata via OpenRAGE, AND detect actual Dust 2 cover boxes/walls/ramps
from de_dust2_embree.obj (by spatial geometry: 0.7m-2.5m elevated flat tops = climbable crates/boxes!).
"""
import math, os, struct, subprocess, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
OR_EXE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
GAME = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"
TMP_TYP = os.path.join(IMP, "donor_colliders")
os.makedirs(TMP_TYP, exist_ok=True)
sys.path.insert(0, IMP)
import map_types

# 1. Extract crates, containers, and building metadata #typ to get exact meters of stock colliding props!
typs = [
    ("levels.rpf/levels/americas/props/storage/am_crates_metadata.rpf/am_crates.#typ", [
        "prop_am_crate_wood_01a", "prop_am_crate_wood_02a", "prop_am_crate_wood_03a",
        "prop_am_crate_wood_04a", "prop_am_crate_wood_05a", "prop_am_crate_wood_06a",
        "prop_am_crate_wood_07a", "prop_am_crate_wood_09a", "prop_am_crate_wood_10a",
        "prop_am_con_crate_container_01a",
    ]),
    ("levels.rpf/levels/americas/props/storage/am_containers_metadata.rpf/am_containers.#typ", [
        "prop_am_container_01a", "prop_am_container_02a", "prop_am_container_03a",
        "prop_am_con_container_02a",
    ]),
    ("levels.rpf/levels/americas/props/roadside/am_roadworks_metadata.rpf/am_roadworks.#typ", [
        "prop_am_concrete_slabs_01a", "prop_am_cement_blocks_01a", "prop_am_cement_blocks_02a",
    ]),
]

print("=== 1. EXACT STOCK GTA VI COLLIDING PROP DIMENSIONS (from #typ) ===")
for rel, names in typs:
    r = subprocess.run([OR_EXE, "--game", GAME, "extract", rel, "-o", TMP_TYP], capture_output=True, text=True)
    fn = os.path.join(TMP_TYP, rel.split("/")[-1])
    if not os.path.exists(fn):
        print(f"  [skip] {rel}: {(r.stdout+r.stderr).strip()[:120]}")
        continue
    m = map_types.Meta(open(fn, "rb").read())
    _, ptrs = map_types._archetypes(m)
    _, fields = m.structs[map_types.meta_hash("CBaseArchetypeDef")]
    by_hash = {}
    for p in ptrs:
        at = m.where(p)
        nm = struct.unpack_from("<I", m.s, at + fields[map_types.meta_hash("name")][0])[0]
        by_hash[nm] = at
    print(f"--- {rel.split('/')[-1]} ({len(ptrs)} archetypes) ---")
    for n in names:
        h = map_types.joaat(n)
        if h in by_hash:
            at = by_hash[h]
            bmin = struct.unpack_from("<3f", m.s, at + fields[map_types.meta_hash("bbMin")][0])
            bmax = struct.unpack_from("<3f", m.s, at + fields[map_types.meta_hash("bbMax")][0])
            ph = struct.unpack_from("<I", m.s, at + fields[map_types.meta_hash("physicsDictionary")][0])[0]
            sx, sy, sz = bmax[0]-bmin[0], bmax[1]-bmin[1], bmax[2]-bmin[2]
            print(f"  {n:34s}: size=({sx:5.2f} x {sy:5.2f} x {sz:5.2f}m) z=[{bmin[2]:5.2f},{bmax[2]:5.2f}] phys=0x{ph:08X}")

# 2. Also list roadside / industrial / construction #typs for concrete slabs / walls / ramps
for folder in ["roadside", "building", "industrial"]:
    r = subprocess.run([OR_EXE, "--game", GAME, "ls", f"levels.rpf/levels/americas/props/{folder}"], capture_output=True, text=True)
    lines = [l.strip() for l in r.stdout.splitlines() if "metadata" in l.lower()]
    print(f"  props/{folder} metadata: {lines[:12]}")
