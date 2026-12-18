"""Extract exact dimensions of GTA VI walls & barriers from am_walls.#typ & am_barriers.#typ,
AND analyze Dust 2 geometry in de_dust2_embree.obj to locate real climbable boxes,
cover walls, and ramps around our key gameplay areas (Long A, Site A, Mid, Site B, T-Spawn, CT-Spawn).
"""
import collections, math, os, struct, subprocess, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
OR_EXE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
GAME = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"
TMP_TYP = os.path.join(IMP, "donor_colliders")
sys.path.insert(0, IMP)
import map_types

for rel, names in [
    ("levels.rpf/levels/americas/props/building/am_walls_metadata.rpf/am_walls.#typ", [
        "prop_am_wall_plaster_clean_med_mid_01a",
        "prop_am_wall_plaster_clean_tall_mid_01b",
        "prop_am_wall_plaster_clean_sml_mid_01a",
        "prop_am_wall_brick_01a_right",
    ]),
    ("levels.rpf/levels/americas/props/roadside/am_barriers_metadata.rpf/am_barriers.#typ", [
        "prop_am_barrier_conc_01a",
        "prop_am_barrier_conc_02a",
        "prop_am_barrier_conc_03a",
        "prop_am_concrete_slabs_01a",
    ]),
]:
    subprocess.run([OR_EXE, "--game", GAME, "extract", rel, "-o", TMP_TYP], capture_output=True, text=True)
    fn = os.path.join(TMP_TYP, rel.split("/")[-1])
    if not os.path.exists(fn):
        continue
    m = map_types.Meta(open(fn, "rb").read())
    _, ptrs = map_types._archetypes(m)
    _, fields = m.structs[map_types.meta_hash("CBaseArchetypeDef")]
    by_hash = {struct.unpack_from("<I", m.s, m.where(p) + fields[map_types.meta_hash("name")][0])[0]: m.where(p) for p in ptrs}
    print(f"--- {rel.split('/')[-1]} ({len(ptrs)} archetypes) ---")
    for n in names:
        h = map_types.joaat(n)
        if h in by_hash:
            at = by_hash[h]
            bmin = struct.unpack_from("<3f", m.s, at + fields[map_types.meta_hash("bbMin")][0])
            bmax = struct.unpack_from("<3f", m.s, at + fields[map_types.meta_hash("bbMax")][0])
            ph = struct.unpack_from("<I", m.s, at + fields[map_types.meta_hash("physicsDictionary")][0])[0]
            print(f"  {n:40s}: size=({bmax[0]-bmin[0]:5.2f}x{bmax[1]-bmin[1]:5.2f}x{bmax[2]-bmin[2]:5.2f}m) z=[{bmin[2]:5.2f},{bmax[2]:5.2f}] phys=0x{ph:08X}")

# Also search Kerosene/objects.txt for ALL barrier_conc / ramp / bridge / floor / road props
objs = [l.strip().split("|")[-1] for l in open(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\plugins\Kerosene\objects.txt", errors="ignore") if "|" in l]
print("\n=== ROAD / BARRIER / WALL / RAMP CANDIDATES IN objects.txt ===")
for kw in ["barrier_conc", "barrier_0", "ramp", "plank", "pallet", "stair", "deck", "pier"]:
    hits = [o for o in objs if kw in o.lower()][:10]
    if hits:
        print(f"  [{kw}]: {hits}")
