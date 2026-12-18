import glob, os, re

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"

# 1. Verify weapon hashes in weapons.txt!
wtxt = open(os.path.join(VODKA, r"plugins\Kerosene\weapons.txt"), errors="ignore").read().splitlines()
print("=== 1. WEAPONS.TXT MATCH CHECK ===")
queries = ["kalinga", "pd-90", "pd90", "comshot", "kozlov", "kz-59", "duke", "556", "ff-50", "ff50", "frag", "grenade", "flash", "molotov", "c4", "sticky", "carbine", "sniper", "shotgun"]
for l in wtxt:
    ll = l.lower()
    if any(q in ll for q in queries):
        print(" ", l)

# 2. Check stock signatures for SET_ENTITY_AS_MISSION_ENTITY, SET_VEHICLE_ON_GROUND_PROPERLY, DELETE_OBJECT
print("\n=== 2. STOCK SIGNATURES ===")
scripts = os.path.join(VODKA, "scripts")
for target in ["SET_ENTITY_AS_MISSION_ENTITY", "SET_VEHICLE_ON_GROUND_PROPERLY", "DELETE_OBJECT", "DELETE_ENTITY"]:
    print(f"--- {target} ---")
    for p in glob.glob(os.path.join(scripts, "**", "*.luau"), recursive=True):
        if os.path.basename(p).startswith("cs2_"):
            continue
        lines = open(p, errors="ignore").read().splitlines()
        for i, l in enumerate(lines, 1):
            if target in l:
                ctx = " | ".join(x.strip() for x in lines[max(0, i-1):min(len(lines), i+3)])
                print(f"  {os.path.basename(p)}:{i}: {ctx[:180]}")

# 3. Inspect structure of cs2_dust2.luau, cs2_arena.luau, cs2_combat.luau
print("\n=== 3. CURRENT CS2 SCRIPT STRUCTURE (CHECK FOR DUPLICATES) ===")
for rel in [r"scripts\cs2_dust2.luau", r"scripts\lib\cs2_arena.luau", r"scripts\lib\cs2_combat.luau"]:
    p = os.path.join(VODKA, rel)
    ls = open(p, encoding="utf-8").read().splitlines()
    print(f"--- {os.path.basename(p)} ({len(ls)} lines) ---")
    for i, l in enumerate(ls, 1):
        if l.startswith("function ") or l.startswith("local function ") or l.startswith("return ") or "END_CS2" in l:
            print(f"  L{i:4d}: {l[:95]}")
