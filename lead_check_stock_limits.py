"""Test WHY cs2_dust2_custom.zdr v2 drew 0 triangles by checking:
1. Live entity inspection? No, check the EXACT binary differences between V1 (rendered!) and V2 (0 tris!).
2. Extract 3 large stock drawables from GTA VI using openrage to check max cluster count (nc), max refs, max verts, max gfx size, and +0xB0!
"""
import os, struct, subprocess, sys

OR_EXE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
GAME = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"
IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import zdr

# Check if we have any large #dr in am_containers or am_walls or am_building_materials
r = subprocess.run([OR_EXE, "--game", GAME, "ls", "levels.rpf/levels/americas/props/"], capture_output=True, text=True)
print("=== props dirs ===")
print((r.stdout or r.stderr)[:1500])

# Also inspect our existing donor_colliders or check am_electronics.rpf largest drawables
r2 = subprocess.run([OR_EXE, "--game", GAME, "ls", "levels.rpf/levels/americas/props/electronics/am_electronics.rpf"], capture_output=True, text=True)
lines = [l for l in (r2.stdout or "").splitlines() if ".#dr" in l.lower()]
print(f"\n=== am_electronics.rpf .#dr count: {len(lines)} (first 15) ===")
for l in lines[:15]:
    print(" ", l)
