import os

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"

# 1. Exact lines in vise_helpers.luau around SET_ENTITY_HEALTH
ls = open(os.path.join(VODKA, r"scripts\lib\vise_helpers.luau"), errors="ignore").read().splitlines()
print("=== vise_helpers.luau SET_ENTITY_HEALTH ===")
for i in range(458, min(len(ls), 478)):
    print(f"  {i+1}: {ls[i]}")

# 2. Check world_nav.luau blip API
wn = open(os.path.join(VODKA, r"scripts\lib\world_nav.luau"), errors="ignore").read().splitlines()
print("\n=== world_nav.luau BLIP functions ===")
for i, l in enumerate(wn, 1):
    if "function " in l or "COLORS" in l or "BLIP_ADD" in l or "REMOVE_BLIP" in l:
        print(f"  {i}: {l}")

# 3. Verify EVERY proposed tactical ped in peds.txt
peds_set = {l.strip().split("|")[1].split("|")[0] for l in open(os.path.join(VODKA, r"plugins\Kerosene\peds.txt"), errors="ignore") if "|" in l}
proposed_peds = [
    "s_m_x_aa_armoredswat_00",
    "s_m_x_aa_navycombat_00",
    "s_m_x_vd_tacticalheavy_00",
    "s_m_x_aa_elitecoastguardheavy_00",
    "s_m_x_vd_policeairporttacticallight_00",
    "s_m_x_aa_lightarmoredswat_00",
    "s_m_x_lx_tacticalheavy_00",
    "s_m_x_vc_tacticallight_00",
    "s_m_x_ca_tacticalheavy_00",
    "s_m_x_kc_tacticalheavy_00",
    "s_m_x_lc_tacticalheavy_00",
    "s_m_x_mc_tacticalheavy_00",
]
print("\n=== VERIFY PROPOSED TACTICAL PEDS ===")
for p in proposed_peds:
    print(f"  {p:42s}: {'OK' if p in peds_set else 'MISSING!!'}")

# 4. Verify EVERY proposed hitbox prop in objects.txt
objs_set = {l.strip().split("|")[-1] for l in open(os.path.join(VODKA, r"plugins\Kerosene\objects.txt"), errors="ignore") if "|" in l}
proposed_props = [
    "prop_am_crate_wood_01a",
    "prop_am_crate_wood_02a",
    "prop_am_crate_wood_03a",
    "prop_am_crate_wood_05a",
    "prop_am_crate_wood_06a",
    "prop_am_crate_wood_07a",
    "prop_am_barrier_concrete_01a",
    "prop_am_barrier_concrete_02a",
    "prop_am_wall_plaster_clean_tall_mid_01b",
    "prop_am_wall_plaster_clean_med_mid_01a",
    "prop_am_container_01a",
    "prop_am_container_02a",
    "prop_am_container_03a",
    "sb_23_sj152_scaffolding_ramp",
]
print("\n=== VERIFY PROPOSED HITBOX PROPS ===")
for o in proposed_props:
    print(f"  {o:42s}: {'OK' if o in objs_set else 'MISSING!!'}")

# 5. Check if w1_code_review.md exists now
w1_path = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\w1_code_review.md"
print("\nw1_code_review.md exists:", os.path.exists(w1_path), os.path.getsize(w1_path) if os.path.exists(w1_path) else 0)
