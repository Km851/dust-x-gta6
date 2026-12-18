import re, subprocess
from pathlib import Path

vodka = Path(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka")
files = [
    vodka / "scripts/cs2_dust2.luau",
    vodka / "scripts/lib/cs2_arena.luau",
    vodka / "scripts/lib/cs2_combat.luau",
    vodka / "scripts/lib/cs2_hud.luau",
    vodka / "scripts/lib/cs2_dust2_nav.luau",
]

r = subprocess.run(["python", str(vodka / "tools/validate-luau-scripts.py"), "--strict"] + [str(f) for f in files], capture_output=True, text=True)
print("=== STRICT VALIDATOR ===", r.returncode)
print(r.stdout.strip())
if r.stderr.strip():
    print(r.stderr.strip())

txt = {f.name: f.read_text(encoding="utf-8") for f in files}
checks = [
    ("combat: 5 fixed weapon hashes", all(h in txt["cs2_combat.luau"] for h in ["0x29EB8AE0", "0x78F78BAD", "0x8A47693C", "0x298D4E30", "0xF6F083A9"])),
    ("combat: zero bogus hashes", not any(h in txt["cs2_combat.luau"] for h in ["0x83E01A9B", "0xE8200B5D", "0xF83634D3", "0xB4CEB6BD", "0xBD56DB74"])),
    ("combat: zero skater_01", "skater_01" not in txt["cs2_combat.luau"]),
    ("combat: SET_ENTITY_HEALTH 6-arg", "h,i32,u64,u64,b,b->" in txt["cs2_combat.luau"]),
    ("combat: GET_CLOSEST_PED fallback", "GET_CLOSEST_PED" in txt["cs2_combat.luau"]),
    ("combat: world_nav blips", "world_nav" in txt["cs2_combat.luau"]),
    ("arena: GET_CLOSEST_OBJECT_OF_TYPE u64,u64,b", "v3,f32,u64,u64,b->h" in txt["cs2_arena.luau"]),
    ("arena: TACTICAL_HITBOX_PACK", "TACTICAL_HITBOX_PACK" in txt["cs2_arena.luau"]),
    ("arena: SET_ENTITY_COLLISION 4-arg", "h,b,b,b->" in txt["cs2_arena.luau"]),
    ("arena: SET_VEHICLE_ON_GROUND_PROPERLY (true,0,true)", bool(re.search(r"SET_VEHICLE_ON_GROUND_PROPERLY.*true,\s*0,\s*true", txt["cs2_arena.luau"]))),
    ("arena: _tick_props safe if remove then", "if remove then" in txt["cs2_arena.luau"]),
    ("dust2: pending_venue_warp", "pending_venue_warp" in txt["cs2_dust2.luau"]),
    ("dust2: COMBO_MODIFIER_BLOCK_CONTROLS", "COMBO_MODIFIER_BLOCK_CONTROLS" in txt["cs2_dust2.luau"]),
    ("dust2: floor_clamp step cap", bool(re.search(r"<=\s*1\.[4-8]", txt["cs2_dust2.luau"]))),
]
print("\n=== 14-POINT CHECKLIST ===")
all_pass = (r.returncode == 0)
for name, ok in checks:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    if not ok:
        all_pass = False
print("\nOVERALL:", "14/14 ALL PASS" if all_pass else "FAILED")
